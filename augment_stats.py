#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
augment_stats.py —— 海克斯推荐数据层

胜率优先使用国服 AramHex，HexMayhem 用于交叉参考及补缺。腾讯 101
保留独立的统计同步接口。前端约定的 source="mayhem" 表示英雄胜率类统计，
真实来源见 dataSource。

数据源说明
--------
主胜率使用国服 AramHex，HexMayhem 用于交叉参考及补缺，腾讯 101 站点的 odp_proxy
是公开无鉴权的补充接口，按天更新，ID 体系与本地 `assets/augment_map.json` 一致。

三个端点
--------
1. fuwen_hero_rank?championid=N
     → 单英雄：三品级海克斯排行 + 出装 + 加点 + 同位置英雄榜
2. fuwen_aram_rune_rank_v2?augmentid_level=255
     → 全海克斯胜率榜
3. fuwen_aram_hero_rank_v2?dtstatdate=YYYYMMDD
     → 英雄胜率榜

必须带 `Referer: https://101.qq.com/`，否则可能被拒。

返回格式（augment_json）
------------------------
    kGold:1|22|1373|kGold|0.1643#2|22|1068|kGold|0.1404&kPrismatic:...
          ~    ~   ~~~   ~       ~~~~~~
          |    |    |    |        └ pickRate
          |    |    |    └ 品级 key
          |    |    └ augmentId（与本地 augment_map 的 key 一致）
          |    └ championId
          └ 该品级内排名
"""
import json
import os
import queue
import re
import tempfile
import threading
import time
import urllib.request

try:
    import paths as _paths
    CACHE_DIR = _paths.ensure_dir(_paths.TENCENT_DIR)
    WINRATE_DIR = os.path.join(_paths.ASSETS_DIR, "augment_stats")
except Exception:
    CACHE_DIR = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "assets", "tencent")
    WINRATE_DIR = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "assets", "augment_stats")

BASE = "https://mlol.qt.qq.com/go/battle_info/odp_proxy"
REFERER = "https://101.qq.com/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0 Safari/537.36"

WINRATE_CACHE_VERSION = 2
ARAMHEX_REFRESH_INTERVAL = 6 * 3600
HEXMAYHEM_TTL = 24 * 3600
REFRESH_RETRY_INTERVAL = 15 * 60
BAYES_K = 300.0
BAYES_K_WITHHELD = 500.0
_slug_cache = {"data": None}
_slug_lock = threading.Lock()

# 腾讯品级 key → 本地 rarity 字段
TIER_MAP = {
    "kSilver": "白银",
    "kGold": "黄金",
    "kPrismatic": "棱彩",
    "kEventChoice": "事件",
}
TIER_ORDER = ["棱彩", "黄金", "白银", "事件"]

HERO_TTL = 7 * 24 * 3600     # 单英雄数据缓存 7 天
GLOBAL_TTL = 24 * 3600       # 全局榜缓存 1 天
CACHE_VERSION = 2            # 解析结构版本（byTierFull 上线后 +1）

_n2i_cache = {"data": None}


# ---------------------------------------------------------------- 底层请求
def _get(path, timeout=15, retries=3):
    url = BASE + path
    last = None
    for i in range(retries):
        req = urllib.request.Request(url)
        req.add_header("Referer", REFERER)
        req.add_header("User-Agent", UA)
        req.add_header("Accept", "application/json, text/plain, */*")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            return json.loads(raw)
        except Exception as e:
            last = e
            if i < retries - 1:
                time.sleep(0.6 * (i + 1))
    raise RuntimeError("腾讯接口请求失败（%s）：%s" % (path, last))


def _unwrap(d):
    """腾讯回包是 {code, data:{result: <json string>}}，剥两层。"""
    if not isinstance(d, dict):
        return None
    if d.get("code") not in (0, None):
        return None
    data = d.get("data") or {}
    res = data.get("result")
    if isinstance(res, str):
        try:
            return json.loads(res)
        except Exception:
            return None
    if isinstance(res, dict):
        return res
    # fuwen_aram_rune_rank_v2 把内容塞在 _fieldValues 里
    fv = data.get("_fieldValues") or {}
    for v in fv.values():
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                continue
    return None


# ---------------------------------------------------------------- 缓存
def _cache_path(name):
    return os.path.join(CACHE_DIR, name)


def _read_cache(path, ttl, version=CACHE_VERSION, ignore_ttl=False):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("v") != version:      # 解析结构升级 → 旧缓存作废
            return None
        if not ignore_ttl and ttl is not None and time.time() - (d.get("fetchedAt") or 0) > ttl:
            return None
        return d.get("data")
    except Exception:
        return None


def _write_cache(path, data, version=CACHE_VERSION):
    tmp = None
    try:
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        payload = {"v": version, "fetchedAt": int(time.time()), "data": data}
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                                         suffix=".tmp", delete=False) as f:
            tmp = f.name
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp, path)
        tmp = None
        return True
    except OSError:
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


# ---------------------------------------------------------------- 解析
def parse_hero_rank(payload):
    """把 fuwen_hero_rank 的 result 解析成结构化数据。

    返回：
        {
          "championId": 22,
          "dtstatdate": "20261128",
          "byTier": {"黄金": [{rank, augmentId, pickRate}, ...], ...},
          "byAugmentAll": [...],       # augment_json_irank，带 S 评级
          "items": {...},              # 出装（原始串，供上层按需解析）
          "skill": {...},
          "peerHeroes": [{championId, winRate, pickRate, rank}],
        }
    """
    if not isinstance(payload, dict):
        return None
    out = {
        "championId": None,
        "dtstatdate": payload.get("dtstatdate") or "",
        "byTier": {},         # 每品级只取前 10（v1 兼容，UI 概览用）
        "byTierFull": {},     # 每品级**全量**（黄金 52 / 棱彩 45 / 白银 39）
        "byAugmentAll": [],   # 255 全量（不带品级归属，仅兼容旧调用）
        "items": {},
        "skill": {},
        "peerHeroes": [],
    }

    # 三品级分组：kGold:1|22|1373|kGold|0.1643#2|...
    aj = payload.get("augment_json") or ""
    for seg in aj.split("&"):
        if ":" not in seg:
            continue
        tkey, body = seg.split(":", 1)
        tier_cn = TIER_MAP.get(tkey.strip(), tkey.strip())
        rows = []
        for item in body.split("#"):
            f = item.split("|")
            if len(f) < 5:
                continue
            try:
                rows.append({
                    "rank": int(f[0]),
                    "championId": int(f[1]),
                    "augmentId": int(f[2]),
                    "tier": tier_cn,
                    "pickRate": float(f[4]),
                })
                out["championId"] = out["championId"] or int(f[1])
            except ValueError:
                continue
        if rows:
            out["byTier"][tier_cn] = rows

    # augment_json_irank 是**多段**结构（这点极易看错）：
    #   255:1|22|1373|255|0.1643|S#...        ← 全海克斯混排（136 条）
    #   &kGold:1|22|1373|kGold|0.1643|S#...    ← 黄金品级全量（52 条）
    #   &kPrismatic:...                        ← 棱彩全量（45 条）
    #   &kSilver:...                           ← 白银全量（39 条）
    # v1 只解析了第一段，导致「每品级 11 名之后」全部丢失，
    # 三选一里但凡有冷门海克斯就查不到名次——这是必须修的 bug。
    air = payload.get("augment_json_irank") or ""
    section_of = {}          # augmentId -> 品级（由分品级段反查，最可靠）
    for seg in air.split("&"):
        if ":" not in seg:
            continue
        tkey, body = seg.split(":", 1)
        tkey = tkey.strip()
        is_all = (tkey == "255")
        tier_cn = "" if is_all else TIER_MAP.get(tkey, tkey)
        rows = []
        for item in body.split("#"):
            f = item.split("|")
            if len(f) < 6:
                continue
            try:
                aid = int(f[2])
                row = {
                    "rank": int(f[0]),
                    "championId": int(f[1]),
                    "augmentId": aid,
                    "pickRate": float(f[4]),
                    "grade": f[5].strip(),
                    "tier": tier_cn,
                }
            except ValueError:
                # 上游偶发把下个 segment 粘在 grade 里（"C&kGold:1"），此处丢弃即可
                continue
            rows.append(row)
            out["championId"] = out["championId"] or int(f[1])
            if not is_all:
                section_of.setdefault(aid, tier_cn)
        if not rows:
            continue
        if is_all:
            out["byAugmentAll"] = rows
        else:
            out["byTierFull"][tier_cn] = rows

    # 补品级归属：255 段自己没写品级，用分品级段的交集反查
    for r in out["byAugmentAll"]:
        r["tier"] = section_of.get(r["augmentId"], "")
    # 分品级段缺失时（极端情况）退回按 255 段的 grade 粗分
    if not out["byTierFull"] and out["byAugmentAll"]:
        for r in out["byAugmentAll"]:
            t = r.get("tier") or ""
            if t:
                out["byTierFull"].setdefault(t, []).append(r)

    # byTier 缺失但有 byTierFull → 从前 10 补齐
    for t, rows in out["byTierFull"].items():
        if t not in out["byTier"]:
            out["byTier"][t] = rows[:10]

    out["items"] = {
        "shoes": payload.get("itemshoes") or "",
        "core": payload.get("itemcore_json") or "",
        "one": payload.get("itemone_json") or "",
        "over": payload.get("itemover_rec") or "",
    }
    out["skill"] = {"raw": payload.get("skill_json") or ""}

    # 同位置英雄榜：157|0.5415|0.0343|1#200|...
    for item in (payload.get("championid_json") or "").split("#"):
        f = item.split("|")
        if len(f) < 4:
            continue
        try:
            out["peerHeroes"].append({
                "championId": int(f[0]),
                "winRate": float(f[1]),
                "pickRate": float(f[2]),
                "rank": int(f[3]),
            })
        except ValueError:
            continue

    return out


def parse_global_rank(payload):
    """把 fuwen_aram_rune_rank_v2 解析成全海克斯榜。

    augmentlist 格式：
        1001_255_0.1954_78_3_0.5092_139_6_223,50,36,412,5,875#1002_...
        ~~~ ~  ~~~~~~ ~~ ~ ~~~~~~ ~~~ ~~~~~~~~~~~~~~~~~
        |   |    |     |  |    |    |      └ top6 英雄
        |   |    |     |  |    |    └ winRankDelta
        |   |    |     |  |    └ winRate
        |   |    |     |  └ winRank
        |   |    |     └ pickRankDelta
        |   |    └ pickRank
        |   └ pickRate
        └ augmentId
    """
    if not isinstance(payload, dict):
        return []
    raw = payload.get("augmentlist") or ""
    out = []
    for seg in raw.split("#"):
        f = seg.split("_")
        if len(f) < 7:
            continue
        try:
            out.append({
                "augmentId": int(f[0]),
                "pickRate": float(f[2]),
                "pickRank": int(f[3]) if f[3] else None,
                "winRate": float(f[5]),
                "winRank": int(f[6]) if f[6] else None,
                "topHeroes": [int(x) for x in f[7].split(",") if x.isdigit()] if len(f) > 7 else [],
            })
        except ValueError:
            continue
    return out


# ---------------------------------------------------------------- 对外接口
def fetch_hero(champion_id, force=False, ttl=HERO_TTL):
    """取单英雄的海克斯排行（带本地缓存）。"""
    cid = int(champion_id)
    path = _cache_path("hero_%d.json" % cid)
    if not force:
        hit = _read_cache(path, ttl)
        if hit:
            return hit
    d = _get("/fuwen_hero_rank?championid=%d" % cid)
    payload = _unwrap(d)
    parsed = parse_hero_rank(payload)
    if parsed:
        _write_cache(path, parsed)
    return parsed


def fetch_global(force=False, ttl=GLOBAL_TTL):
    """取全海克斯胜率榜（带本地缓存）。"""
    path = _cache_path("_global_augments.json")
    if not force:
        hit = _read_cache(path, ttl)
        if hit:
            return hit
    d = _get("/fuwen_aram_rune_rank_v2?augmentid_level=255")
    payload = _unwrap(d)
    rows = parse_global_rank(payload)
    if rows:
        _write_cache(path, rows)
    return rows


def fetch_all(log=None, force=False, sleep=0.05):
    """把本地能拿到的英雄全部拉一遍。约 170 次请求 / 30 秒 / 6 MB。

    英雄 ID 来源优先级：
      1. assets.get().champion_list（有 id 字段，且过滤掉 >999 的皮肤变体）
      2. hexdata 的英雄名 → champion_id() 反查
    """
    ids = []
    # 1) assets 的 champion_list 最可靠（含 id）
    try:
        import assets as AS
        ids = sorted({c.get("id") for c in AS.get().champion_list
                      if c.get("id") and 1 <= int(c.get("id")) <= 999})
    except Exception:
        ids = []
    # 2) 兜底：hexdata 的键是英雄名，反查 id
    if not ids:
        try:
            import hexdata as HX
            hx = HX.load()
            for name in (getattr(hx, "heroes", {}) or {}):
                cid = hx.champion_id(name)
                if cid and 1 <= int(cid) <= 999:
                    ids.append(int(cid))
            ids = sorted(set(ids))
        except Exception:
            ids = []

    ok = fail = 0
    for i, cid in enumerate(ids):
        try:
            r = fetch_hero(int(cid), force=force)
            if r:
                ok += 1
            else:
                fail += 1
        except Exception as e:
            fail += 1
            if log:
                log("英雄 %s 拉取失败：%s" % (cid, e))
        if log and (i % 20 == 0):
            log("进度 %d/%d（成功 %d）" % (i + 1, len(ids), ok))
        time.sleep(sleep)
    return {"total": len(ids), "ok": ok, "fail": fail}


def _name2id():
    """name -> augmentId 反查表（本地 augment_map.json）。"""
    if _n2i_cache["data"] is not None:
        return _n2i_cache["data"]
    m = {}
    try:
        for k, v in _aug_map().items():
            nm = (v or {}).get("name")
            if nm and nm not in m and str(k).isdigit():
                m[nm] = int(k)
    except Exception:
        m = {}
    _n2i_cache["data"] = m
    return m


# ---------------------------------------------------------------- 英雄胜率数据
def _champion_slug_map():
    """本地 championId -> 英雄英文别名（1~999）。"""
    with _slug_lock:
        if _slug_cache["data"] is not None:
            return _slug_cache["data"]
        m = {}
        try:
            import paths as _p
            cp = os.path.join(_p.ASSETS_DIR, "champions.json")
        except Exception:
            cp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "champions.json")
        try:
            with open(cp, "r", encoding="utf-8") as f:
                raw = json.load(f)
            rows = raw.get("hero", raw) if isinstance(raw, dict) else raw
            if isinstance(rows, dict):
                rows = rows.values()
            for c in rows or []:
                cid_raw = c.get("heroId") if c.get("heroId") is not None else c.get("id")
                alias = (c.get("alias") or "").strip().lower()
                if not cid_raw or not alias:
                    continue
                try:
                    cid = int(cid_raw)
                except (TypeError, ValueError):
                    continue
                if 1 <= cid <= 999:
                    m[cid] = alias
        except Exception:
            m = {}
        _slug_cache["data"] = m
        return m


_aramhex_memory = {}
_aramhex_read_lock = threading.Lock()
_aramhex_refresh_lock = threading.Lock()
_background_lock = threading.Lock()
_background_thread = None

_hex_lock = threading.Lock()
_hex_pending = set()
_hex_retry_after = {}
_hex_jobs = queue.SimpleQueue()
_hex_workers_started = False
_HEX_CONCURRENT_REQUESTS = 3


def _fetch_aramhex(previous_seq):
    from augment_sources import fetch_aramhex
    return fetch_aramhex(previous_seq)


def _aramhex_path():
    return os.path.join(WINRATE_DIR, "aramhex.json")


def _cached_aramhex():
    path = _aramhex_path()
    with _aramhex_read_lock:
        if path not in _aramhex_memory:
            _aramhex_memory[path] = _read_cache(
                path, None, version=WINRATE_CACHE_VERSION)
        return _aramhex_memory[path]


def _refresh_aramhex():
    with _aramhex_refresh_lock:
        current = _cached_aramhex()
        try:
            snapshot = _fetch_aramhex(current["seq"] if current else None)
        except Exception as exc:
            return current, False, str(exc)
        if snapshot is None:
            return current, False, None
        path = _aramhex_path()
        if not _write_cache(path, snapshot, version=WINRATE_CACHE_VERSION):
            return current, False, "无法保存快照到 %s" % path
        with _aramhex_read_lock:
            _aramhex_memory[path] = snapshot
        return snapshot, True, None


def start_background_refresh():
    """应用运行期间定期检查常规模式的新数据，查询可继续使用本地快照。"""
    def update():
        while True:
            _, _, error = _refresh_aramhex()
            if error:
                print("[augment] AramHex 更新失败:", error)
            time.sleep(REFRESH_RETRY_INTERVAL if error else ARAMHEX_REFRESH_INTERVAL)

    global _background_thread
    with _background_lock:
        if _background_thread is None or not _background_thread.is_alive():
            _background_thread = threading.Thread(
                target=update, name="aramhex-refresh", daemon=True)
            _background_thread.start()


def _hexmayhem_path(cid):
    return os.path.join(WINRATE_DIR, "hexmayhem_%d.json" % cid)


def _cached_hexmayhem(cid):
    return _read_cache(_hexmayhem_path(cid), None, version=WINRATE_CACHE_VERSION)


def _submit_hex_refresh(update):
    def work():
        while True:
            _hex_jobs.get()()

    global _hex_workers_started
    with _hex_lock:
        if not _hex_workers_started:
            for i in range(_HEX_CONCURRENT_REQUESTS):
                threading.Thread(target=work, name="hexmayhem-%d" % i, daemon=True).start()
            _hex_workers_started = True
        _hex_jobs.put(update)


def _queue_hexmayhem_refresh(cid, force=False, expected_patch=None):
    """按英雄查询触发，合并重复请求，并限制同时访问的页面数量。"""
    slug = _champion_slug_map().get(cid)
    if not slug:
        return
    path = _hexmayhem_path(cid)
    with _hex_lock:
        if path in _hex_pending:
            return
        if not force and time.monotonic() < _hex_retry_after.get(path, 0):
            return
        fresh = None if force else _read_cache(
            path, HEXMAYHEM_TTL, version=WINRATE_CACHE_VERSION)
        if fresh and _patch_number(fresh.get("patch")) >= _patch_number(expected_patch):
            return
        _hex_pending.add(path)

    def update():
        retry = REFRESH_RETRY_INTERVAL
        try:
            from augment_sources import fetch_hexmayhem
            hero = fetch_hexmayhem(cid, slug)
            if hero and _patch_number(hero.get("patch")) >= _patch_number(expected_patch):
                old = _cached_hexmayhem(cid)
                if not old or (_patch_number(hero.get("patch")), hero.get("snapshotAt") or "") >= (
                        _patch_number(old.get("patch")), old.get("snapshotAt") or ""):
                    if not _write_cache(path, hero, version=WINRATE_CACHE_VERSION):
                        raise OSError("无法保存快照到 %s" % path)
                retry = 0
        except Exception as exc:
            print("[augment] HexMayhem 英雄 %d 更新失败: %s" % (cid, exc))
        finally:
            with _hex_lock:
                _hex_pending.discard(path)
                _hex_retry_after[path] = time.monotonic() + retry

    _submit_hex_refresh(update)


def _patch_number(patch):
    match = re.fullmatch(r"(\d+)\.(\d+)", patch or "")
    if not match:
        return (0, 0)
    major, minor = map(int, match.groups())
    # 2026 对局数据为 16.xx，Riot 公告有时显示为 26.xx。
    return (major - 10 if 26 <= major <= 29 else major, minor)


def _merge_winrate_heroes(primary, secondary):
    """同版本优先采用 AramHex，同一组合保留两个来源的独立样本。"""
    if primary and secondary:
        primary_patch = _patch_number(primary.get("patch"))
        secondary_patch = _patch_number(secondary.get("patch"))
        if primary_patch < secondary_patch:
            primary, secondary = secondary, None
        elif primary_patch != secondary_patch:
            secondary = None
    first = primary or secondary
    if not first:
        return None

    tiers = {}
    by_id = {}
    for hero in (first, secondary if primary else None):
        if not hero:
            continue
        details = {k: hero.get(k) for k in ("patch", "snapshotAt")}
        details["dataSource"] = hero["source"]
        for tier, rows in hero["byTierFull"].items():
            for row in rows:
                aid = row["augmentId"]
                if aid in by_id:
                    by_id[aid]["comparison"] = {
                        **details, "games": row["games"], "winRate": row["winRate"],
                    }
                else:
                    normalized = {**row, **details}
                    tiers.setdefault(tier, []).append(normalized)
                    by_id[aid] = normalized
    return {**first, "byTierFull": tiers, "totalAugments": len(by_id)}


def fetch_mayhem_hero(champion_id, force=False, cache_only=False):
    """兼容原接口，返回新数据源的英雄统计。"""
    try:
        cid = int(champion_id)
    except (TypeError, ValueError):
        return None
    if not 1 <= cid <= 999:
        return None

    snapshot = _cached_aramhex()
    if not cache_only:
        start_background_refresh()
        _queue_hexmayhem_refresh(cid, force=force, expected_patch=(snapshot or {}).get("patch"))
    primary = (snapshot or {}).get("heroes", {}).get(str(cid))
    return _merge_winrate_heroes(primary, _cached_hexmayhem(cid))


def fetch_all_mayhem(log=None, force=False, workers=6):
    """保留同步按钮和 CLI 的接口，一次检查国服全量快照。"""
    t0 = time.time()
    snapshot = _cached_aramhex()
    if snapshot and not force and _read_cache(
            _aramhex_path(), ARAMHEX_REFRESH_INTERVAL, version=WINRATE_CACHE_VERSION):
        changed, error = False, None
    else:
        snapshot, changed, error = _refresh_aramhex()
    if error and not snapshot:
        raise RuntimeError("AramHex 更新失败: %s" % error)
    heroes = (snapshot or {}).get("heroes", {})
    ids = _champion_slug_map().keys()
    failed_ids = sorted(cid for cid in ids if str(cid) not in heroes)
    if log:
        log("AramHex 已缓存 %d 个英雄%s" % (
            len(heroes), "，更新失败，继续使用缓存" if error else ""))
    return {
        "total": len(heroes) + len(failed_ids),
        "ok": len(heroes),
        "fail": len(failed_ids),
        "skipped": 0 if changed else len(heroes),
        "failedIds": failed_ids,
        "elapsedSeconds": round(time.time() - t0, 1),
        "refreshError": error,
    }


def _score_mayhem_rows(rows, tier):
    """按相对同源英雄基准的平滑胜率差排名，低样本向基准收缩。"""
    out = []
    for r in rows:
        games = r["games"]
        wr = r["winRate"]
        base = r["baselineWinRate"]
        k = BAYES_K_WITHHELD if r.get("withheld") else BAYES_K
        smooth_delta = (wr - base) * games / (games + k)
        out.append({
            **r,
            "rarity": r.get("tier") or tier,
            "pickRate": r.get("pickRate") or 0,
            "smoothWinRate": round(base + smooth_delta, 4),
            "deltaWinRate": round(wr - base, 4),
            "smoothDelta": round(smooth_delta, 4),
            "withheld": bool(r.get("withheld")),
            "score": smooth_delta,
            "source": "mayhem",
        })

    out.sort(key=lambda x: (-x["score"], -x["games"], x["augmentId"]))
    n = len(out)
    for i, item in enumerate(out, 1):
        item["rank"] = i
        item["total"] = n
        pct_pos = i / n if n else 1.0
        sd = item["smoothDelta"]
        if pct_pos <= 0.08 and sd >= 0.025:
            grade = "S+"
        elif pct_pos <= 0.20 and sd >= 0.010:
            grade = "S"
        elif pct_pos <= 0.45 and sd >= 0.0:
            grade = "A"
        elif pct_pos <= 0.70:
            grade = "B"
        elif pct_pos <= 0.90:
            grade = "C"
        else:
            grade = "D"
        item["grade"] = grade
    return out


def _decorate_rows(rows):
    """补本地名称/品级/图标。"""
    try:
        import assets as AS
        a = AS.get()
        for r in rows:
            key = str(r["augmentId"])
            info = a.augment(key) or {}
            r["name"] = info.get("name") or ("海克斯 %s" % key)
            r["rarity"] = r.get("rarity") or info.get("rarity") or ""
            r["iconPath"] = a.augment_icon(key) or ""
    except Exception:
        for r in rows:
            r.setdefault("name", "海克斯 %s" % r["augmentId"])
    return rows


def _attach_synergy_items(rows, hero):
    syn_map = (hero or {}).get("synergyItems") or {}
    if not syn_map:
        return rows
    for r in rows:
        items = syn_map.get(str(r.get("augmentId")))
        if items:
            r["synergyItems"] = items[:3]
    return rows


def synergy_items(champion_id, augment_id, limit=3, cache_only=True):
    """返回指定英雄+海克斯的国服联动出装推荐。"""
    hero = fetch_mayhem_hero(champion_id, cache_only=cache_only)
    if not hero:
        return []
    items = (hero.get("synergyItems") or {}).get(str(augment_id)) or []
    return list(items[:max(1, int(limit))])


def core_builds(champion_id, limit=4, cache_only=True):
    """返回指定英雄的国服热门三件套出装组合。"""
    hero = fetch_mayhem_hero(champion_id, cache_only=cache_only)
    if not hero:
        return []
    builds = hero.get("coreBuilds") or []
    return list(builds[:max(1, int(limit))])


def recommend(champion_id, tier=None, limit=6, cache_only=False):
    """给某英雄按品级返回胜率推荐。"""
    hero = fetch_mayhem_hero(champion_id, cache_only=cache_only)
    if not hero:
        return []
    by_tier = hero["byTierFull"]
    per_tier = max(1, int(limit))
    out = []
    for name in (tier,) if tier else TIER_ORDER:
        out.extend(_score_mayhem_rows(by_tier.get(name, []), name)[:per_tier])
    return _attach_synergy_items(_decorate_rows(out), hero)


def recommend_top(champion_id, limit=3, cache_only=True):
    """跨品级精选增益最高的海克斯（默认仅读缓存，供英雄排行榜列使用）。"""
    try:
        mhero = fetch_mayhem_hero(champion_id, cache_only=cache_only)
    except Exception:
        mhero = None
    if mhero and mhero.get("byTierFull"):
        scored_all = []
        for t in TIER_ORDER:
            rows = mhero["byTierFull"].get(t) or []
            if rows:
                scored_all.extend(_score_mayhem_rows(rows, t))
        if scored_all:
            viable = [r for r in scored_all if (r.get("games") or 0) >= 150] or scored_all
            viable.sort(key=lambda x: (-x["smoothDelta"], -x["score"], -x["games"]))
            return _attach_synergy_items(_decorate_rows(viable[:max(1, int(limit))]), mhero)
    return []


def avoid(champion_id, limit=4, cache_only=False):
    """返回该英雄实测胜率明显低于基准的慎选/陷阱海克斯。"""
    try:
        mhero = fetch_mayhem_hero(champion_id, cache_only=cache_only)
    except Exception:
        mhero = None
    if not (mhero and mhero.get("byTierFull")):
        return []
    scored_all = []
    for t in TIER_ORDER:
        rows = mhero["byTierFull"].get(t) or []
        if rows:
            scored_all.extend(_score_mayhem_rows(rows, t))
    traps = [r for r in scored_all if (r.get("games") or 0) >= 150 and (r.get("smoothDelta") or 0) <= -0.008]
    traps.sort(key=lambda x: (x["smoothDelta"], -x["games"]))
    return _decorate_rows(traps[:max(1, int(limit))])


def rank_of(champion_id, names, limit_per_tier=None, cache_only=False):
    """给定若干海克斯名，查它们在该英雄各品级里的名次 + 真实胜率 + 得分。

    若单英雄 Mayhem 数据缺失 / withheld（或 champion_id 为空），自动回退到国服单英雄榜 + 全服胜率榜，
    确保不会只显示海克斯名字却没有胜率。
    """
    want = [n for n in (names or []) if n]
    if not want:
        return {}

    out = {}
    n2i = _name2id()

    # 1) 优先查 AramHex / HexMayhem 单英雄胜率
    try:
        mhero = fetch_mayhem_hero(champion_id, cache_only=cache_only) if champion_id else None
    except Exception:
        mhero = None
    if mhero and mhero.get("byTierFull"):
        for t in TIER_ORDER:
            rows = mhero["byTierFull"].get(t) or []
            if not rows:
                continue
            scored = _score_mayhem_rows(rows, t)
            byid = {r["augmentId"]: r for r in scored}
            for nm in want:
                if nm in out:
                    continue
                aid = n2i.get(nm)
                if aid is None or aid not in byid:
                    continue
                s = byid[aid]
                out[nm] = {
                    "tier": t,
                    "rank": s["rank"],
                    "total": s["total"],
                    "pickRate": s.get("pickRate") or 0,
                    "winRate": s.get("winRate"),
                    "smoothWinRate": s.get("smoothWinRate"),
                    "baselineWinRate": s.get("baselineWinRate"),
                    "deltaWinRate": s.get("deltaWinRate"),
                    "smoothDelta": s.get("smoothDelta"),
                    "games": s.get("games"),
                    "withheld": s.get("withheld"),
                    "score": s.get("score"),
                    "grade": s.get("grade") or "",
                    "source": "mayhem",
                    "dataSource": s.get("dataSource"),
                    "patch": s.get("patch"),
                    "snapshotAt": s.get("snapshotAt"),
                    "comparison": s.get("comparison"),
                }

    # 2) 对尚未命中 rank 的卡，回退查 Tencent 单英雄品级榜
    need_hero = [nm for nm in want if nm not in out]
    if need_hero and champion_id and not cache_only:
        try:
            hero = fetch_hero(champion_id)
        except Exception:
            hero = None
        if hero and hero.get("byTierFull"):
            for t in TIER_ORDER:
                rows = hero["byTierFull"].get(t) or []
                if not rows:
                    continue
                byid = {r["augmentId"]: r for r in rows if r.get("augmentId") is not None}
                total = len(rows)
                for nm in need_hero:
                    if nm in out:
                        continue
                    aid = n2i.get(nm)
                    if aid is None or aid not in byid:
                        continue
                    r = byid[aid]
                    out[nm] = {
                        "tier": t,
                        "rank": r.get("rank"),
                        "total": total,
                        "pickRate": r.get("pickRate") or 0,
                        "winRate": None,
                        "grade": r.get("grade") or "",
                        "source": "tencent",
                    }

    # 3) 对缺少 winRate（或无 champion_id）的卡，在非 cache_only 模式（如局内 OCR）下补充全服真实胜率与排名
    need_wr = [nm for nm in want if (nm not in out) or (out[nm].get("winRate") is None)]
    if need_wr and not cache_only:
        try:
            g_rows = _read_cache(_cache_path("_global_augments.json"), GLOBAL_TTL, ignore_ttl=True)
            if not g_rows:
                g_rows = fetch_global()
        except Exception:
            g_rows = None
        if g_rows:
            g_byid = {r["augmentId"]: r for r in g_rows if isinstance(r, dict) and r.get("augmentId") is not None}
            for nm in need_wr:
                aid = n2i.get(nm)
                gr = g_byid.get(aid) if aid is not None else None
                if not gr:
                    continue
                if nm in out:
                    if out[nm].get("winRate") is None and gr.get("winRate") is not None:
                        out[nm]["winRate"] = gr.get("winRate")
                    if not out[nm].get("pickRate") and gr.get("pickRate"):
                        out[nm]["pickRate"] = gr.get("pickRate")
                    if out[nm].get("winRank") is None and gr.get("winRank") is not None:
                        out[nm]["winRank"] = gr.get("winRank")
                else:
                    out[nm] = {
                        "tier": None,
                        "rank": None,
                        "total": len(g_rows),
                        "winRank": gr.get("winRank"),
                        "pickRate": gr.get("pickRate") or 0,
                        "winRate": gr.get("winRate"),
                        "grade": "",
                        "source": "global",
                    }

    return out


_aug_map_cache = {"data": None}


def _aug_map():
    if _aug_map_cache["data"] is None:
        try:
            import json as _json
            import paths as _paths
            with open(os.path.join(_paths.ASSETS_DIR, "augment_map.json"), encoding="utf-8") as f:
                _aug_map_cache["data"] = _json.load(f)
        except Exception:
            _aug_map_cache["data"] = {}
    return _aug_map_cache["data"]


def recommend_grouped(champion_id, per_tier=3, cache_only=False):
    """按品级分组返回，专门给 UI 用。

    返回 {"棱彩": [...], "黄金": [...], "白银": [...]}，每组最多 per_tier 条。
    """
    out = {}
    for row in recommend(champion_id, limit=per_tier, cache_only=cache_only):
        out.setdefault(row["rarity"], []).append(row)
    return out


def summary():
    """给 UI / 诊断用：本地缓存了多少英雄数据。"""
    files = []
    try:
        files = [f for f in os.listdir(CACHE_DIR) if f.startswith("hero_")]
    except OSError:
        pass
    snapshot = _cached_aramhex() or {}
    return {
        "cacheDir": CACHE_DIR,
        "heroCached": len(files),
        "hasGlobal": os.path.exists(_cache_path("_global_augments.json")),
        "mayhemDir": WINRATE_DIR,
        "mayhemCached": len(snapshot.get("heroes", {})),
        "mayhemTotal": len(_champion_slug_map()),
        "dataSource": "aramhex",
        "patch": snapshot.get("patch"),
        "snapshotAt": snapshot.get("snapshotAt"),
    }


if __name__ == "__main__":
    import sys
    if "--mayhem-all" in sys.argv:
        print(fetch_all_mayhem(log=print, force=True))
    elif "--mayhem-missing" in sys.argv:
        print(fetch_all_mayhem(log=print, force=False))
    elif "--all" in sys.argv:
        print(fetch_all(log=print, force=True))
    else:
        print(json.dumps(summary(), ensure_ascii=False, indent=2))
        cid = int(sys.argv[1]) if len(sys.argv) > 1 else 22
        for r in recommend(cid, limit=4):
            print("%-14s %-4s wr=%5.1f%% (%+5.1f%%) [%s] score=%.3f [%s]" % (
                r.get("name"), r.get("rarity"),
                (r.get("winRate") or 0) * 100, (r.get("deltaWinRate") or 0) * 100,
                r.get("grade") or "-", r.get("score") or 0, r.get("source")))
