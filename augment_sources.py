"""海克斯大乱斗的公开胜率数据。

国服数据来源：海克斯大乱斗统计数据（https://github.com/czgreat/aramhex-data），
CC BY-NC 4.0。对照数据来自 https://hexmayhem.com/。
"""

import gzip
import hashlib
import json
import re
import urllib.request
from datetime import datetime


ARAMHEX_URL = "https://raw.githubusercontent.com/czgreat/aramhex-data"
HEXMAYHEM_URL = "https://hexmayhem.com"
RARITIES = {"prismatic": "棱彩", "gold": "黄金", "silver": "白银"}
HEXMAYHEM_SLUGS = {"wukong": "monkeyking", "renataglasc": "renata"}
_PATCH = r"\d{2}\.\d{1,2}"
_HEX_METADATA = re.compile(r"Patch\s*(" + _PATCH + r")\s*\((\d{4}-\d{2}-\d{2})\)")
_FLIGHT_CHUNK = re.compile(r'<script(?:\s[^>]*)?>self\.__next_f\.push\((\[1,.*?\])\)</script>', re.S)
_HEX_TABLE = re.compile(r'\{\s*"champId"\s*:\s*(\d+)\s*,\s*"all"\s*:\s*\[')


def _download(url):
    headers = {"User-Agent": "HaidouKit/5", "Accept-Encoding": "gzip"}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=12) as response:
        body = response.read()
        return gzip.decompress(body) if response.headers.get("Content-Encoding") == "gzip" else body


def _hero(champion_id, patch, snapshot, source, tiers, synergy_items=None, core_builds=None):
    out = {
        "championId": int(champion_id),
        "patch": patch,
        "snapshotAt": snapshot,
        "source": source,
        "byTierFull": tiers,
        "totalAugments": sum(map(len, tiers.values())),
    }
    if synergy_items:
        out["synergyItems"] = synergy_items
    if core_builds:
        out["coreBuilds"] = core_builds
    return out


def _extract_synergy_items(hero_aug_items, default_baseline):
    if not isinstance(hero_aug_items, dict):
        return {}
    out = {}
    for aid, entry in hero_aug_items.items():
        if not isinstance(entry, dict):
            continue
        base_info = entry.get("baseline") or {}
        base_g = int(base_info.get("games") or 0)
        base_w = int(base_info.get("wins") or 0)
        base_wr = (base_w / base_g) if base_g > 0 else default_baseline
        candidates = []
        for it in (entry.get("items") or []):
            if not isinstance(it, dict):
                continue
            try:
                iid = int(it.get("item") or 0)
                ig = int(it.get("games") or 0)
                iw = int(it.get("wins") or 0)
            except (TypeError, ValueError):
                continue
            if iid <= 0 or ig <= 0 or not (0 <= iw <= ig):
                continue
            iwr = iw / ig
            ctrl = it.get("control") or {}
            cg = int(ctrl.get("games") or 0)
            cw = int(ctrl.get("wins") or 0)
            ctrl_wr = (cw / cg) if cg > 0 and 0 <= cw <= cg else None
            delta_vs_base = iwr - base_wr
            delta_ctrl = (iwr - ctrl_wr) if ctrl_wr is not None else delta_vs_base
            smooth = delta_ctrl * ig / (ig + 300.0)
            candidates.append({
                "itemId": iid,
                "name": str(it.get("name") or ""),
                "games": ig,
                "winRate": round(iwr, 4),
                "deltaWinRate": round(delta_ctrl, 4),
                "deltaVsControl": round(delta_ctrl, 4),
                "_low": bool(it.get("low_sample")),
                "_smooth": smooth,
            })
        if not candidates:
            continue
        viable = [c for c in candidates if not c["_low"] and c["games"] >= 100] or candidates
        viable.sort(key=lambda x: (-x["_smooth"], -x["games"], x["itemId"]))
        out[str(aid)] = [
            {k: v for k, v in c.items() if not k.startswith("_")}
            for c in viable[:3]
        ]
    return out


def _extract_core_builds(rows):
    if not isinstance(rows, list):
        return []
    out = []
    for b in rows:
        if not isinstance(b, dict):
            continue
        try:
            bg = int(b.get("games") or 0)
            bwr = float(b.get("win") or 0.0)
            bpr = float(b.get("pick") or 0.0)
            item_ids = [int(x) for x in (b.get("items") or []) if str(x).isdigit()]
        except (TypeError, ValueError):
            continue
        if bg < 50 or not item_ids or not (0.0 <= bwr <= 1.0):
            continue
        out.append({
            "items": item_ids,
            "games": bg,
            "winRate": round(bwr, 4),
            "pickRate": round(bpr, 4),
        })
    out.sort(key=lambda x: (-x["winRate"], -x["games"]))
    return out[:4]


def _read_verified_file(base, files, name):
    data = _download(f"{base}/{name}")
    if hashlib.sha256(data).hexdigest() != files[name]["sha256"]:
        raise ValueError(f"AramHex {name} SHA-256 校验失败")
    result = json.loads(data)
    if not isinstance(result, dict) or not result:
        raise ValueError(f"AramHex {name} 没有可用记录")
    return result


def fetch_aramhex(previous_seq=None):
    """读取常规模式全量快照，所有数据文件固定在清单指定的发行序号。"""
    manifest = json.loads(_download(f"{ARAMHEX_URL}/main/latest.json"))
    seq = int(manifest["seq"])
    if previous_seq is not None and seq <= previous_seq:
        return None
    patch = manifest["patch"]
    directory = manifest["path"]
    snapshot = manifest["snapshot_at"]
    datetime.fromisoformat(snapshot)
    if (seq <= 0 or manifest["mode"] != "normal" or not re.fullmatch(_PATCH, patch)
            or directory != f"patches/{patch}/normal"):
        raise ValueError("AramHex 最新快照的版本或模式无效")

    base = f"{ARAMHEX_URL}/data-v{seq}/{directory}"
    files = manifest["files"]
    heroes = _read_verified_file(base, files, "heroes.json")
    stats = _read_verified_file(base, files, "hero_augments.json")
    augments = _read_verified_file(base, files, "augments.json")
    aug_items_all = _read_verified_file(base, files, "hero_augment_items.json") if "hero_augment_items.json" in files else {}
    core_builds_all = _read_verified_file(base, files, "core_builds.json") if "core_builds.json" in files else {}

    out = {}
    for champion_id, rows in stats.items():
        hero = heroes[champion_id]
        hero_games, hero_wins = int(hero["games"]), int(hero["wins"])
        if not (hero_games > 0 and 0 <= hero_wins <= hero_games):
            raise ValueError(f"AramHex 英雄 {champion_id} 胜场异常")
        baseline = hero_wins / hero_games
        tiers = {}
        for aid, row in rows.items():
            rarity = RARITIES.get(augments[aid]["rarity"])
            if not rarity:
                continue
            games, wins = int(row["games"]), int(row["wins"])
            if not (0 <= wins <= games <= hero_games):
                raise ValueError(f"AramHex 英雄 {champion_id} 海克斯 {aid} 胜场异常")
            if games:
                tiers.setdefault(rarity, []).append({
                    "augmentId": int(aid), "tier": rarity, "games": games,
                    "winRate": wins / games, "pickRate": games / hero_games,
                    "baselineWinRate": baseline, "withheld": bool(row.get("low_sample")),
                })
        if tiers:
            syn_items = _extract_synergy_items(aug_items_all.get(champion_id), baseline)
            c_builds = _extract_core_builds(core_builds_all.get(champion_id))
            out[champion_id] = _hero(
                champion_id, patch, snapshot, "aramhex", tiers,
                synergy_items=syn_items, core_builds=c_builds,
            )
    if not out:
        raise ValueError("AramHex 快照没有可用于排名的英雄")
    return {"patch": patch, "snapshotAt": snapshot, "seq": seq, "heroes": out}


def parse_hexmayhem(html, champion_id):
    """从英雄详情读取全轮次聚合表，选取轮次明细使用不同分母。"""
    footer = re.search(r"<footer\b[^>]*>(.*?)</footer>", html, re.S)
    metadata = _HEX_METADATA.search(re.sub(r"<[^>]*>", "", footer[1])) if footer else None
    if not metadata:
        raise ValueError("HexMayhem 英雄页缺少版本或数据日期")
    patch, snapshot = metadata.groups()
    datetime.fromisoformat(snapshot)

    flight = "".join(json.loads(m[1])[1] for m in _FLIGHT_CHUNK.finditer(html))
    match = next((m for m in _HEX_TABLE.finditer(flight) if int(m[1]) == champion_id), None)
    if not match:
        raise ValueError(f"HexMayhem 未返回英雄 {champion_id} 的海克斯数据")
    payload, _ = json.JSONDecoder().raw_decode(flight, match.start())

    tiers = {}
    for row in payload["all"]:
        rarity = RARITIES.get(row.get("rarity"))
        if not rarity:
            continue
        aid, games = int(row["id"]), int(row["n"])
        wr, pick = float(row["wr"]) / 100, float(row["pr"]) / 100
        baseline = wr - float(row["lift"]) / 100
        if aid > 0 and games > 0 and all(0 <= value <= 1 for value in (wr, pick, baseline)):
            tiers.setdefault(rarity, []).append({
                "augmentId": aid, "tier": rarity, "games": games,
                "winRate": wr, "pickRate": pick, "baselineWinRate": baseline,
                "withheld": games < 200,
            })
    if not tiers:
        raise ValueError(f"HexMayhem 英雄 {champion_id} 没有可用于排名的海克斯")
    return _hero(champion_id, patch, snapshot, "hexmayhem", tiers)


def fetch_hexmayhem(champion_id, slug):
    slug = HEXMAYHEM_SLUGS.get(slug, slug)
    if not re.fullmatch(r"[a-z0-9]+", slug):
        raise ValueError(f"HexMayhem 英雄别名无效：{slug}")
    page = _download(f"{HEXMAYHEM_URL}/champions/{slug}")
    return parse_hexmayhem(page.decode("utf-8"), int(champion_id))
