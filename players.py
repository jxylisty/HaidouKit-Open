#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""players.py —— 玩家档案：标记 / 最近遇到 / 预组队侦查

三层数据，全部只存在本地：

1. 标记（players.json）
   手动给玩家打标签（大腿 / 熟人 / 坑 / 演员 / 挂机）和备注。

2. 遭遇记录（encounters.json）
   每次读到一局（gameId 存在时）就把 10 个人的 puuid / 英雄 / 阵营记下来，
   用于「第几次遇到」「他最近玩什么」。同一局只记一次。

3. 客户端战绩（scout_cache.json）
   通过 LCU /lol-match-history 读每个玩家最近几局：
   - 两个人在最近几局里同队出现过 ≥2 次 → 疑似预组队
   - 每个人最近玩过的英雄 / 胜场 → 英雄使用记录
   战绩详情的 gameId 是全局缓存，不重复拉。

三个文件都已经写进 .gitignore，不会进仓库。
"""
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import combinations
from urllib.parse import quote

import paths

HERE = paths.APP_ROOT
TAGS_PATH = os.path.join(HERE, "players.json")
LOG_PATH = os.path.join(HERE, "encounters.json")
CACHE_PATH = os.path.join(HERE, "scout_cache.json")

PRESET_TAGS = ("大腿", "熟人", "坑", "演员", "挂机")

# 遭遇记录保留局数 / 战绩缓存保留场数
MAX_MATCHES = 150
MAX_CACHED_GAMES = 400
# 最近战绩读几局（每人）
SCOUT_GAMES = 10
# 最多拉多少场对局详情（10 个人去重后）
MAX_DETAIL_GAMES = 60
# 同一对玩家在最近战绩里同队 ≥ 这个次数才算预组队
PREMADE_MIN_SHARED = 2

_LOCK = threading.RLock()
_tags = None
_log = None
_cache = None
_SGP_SCOUT_CACHE = {}
_SGP_SCOUT_TTL = 300.0


# ---------------------------------------------------------------- 存储
def _load(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else default
    except Exception:
        return default


def _save(path, obj):
    """原子写：先写 .tmp 再 os.replace，避免半截文件。"""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def _tag_store():
    global _tags
    with _LOCK:
        if _tags is None:
            _tags = _load(TAGS_PATH, {"version": 1, "players": {}})
            _tags.setdefault("version", 1)
            _tags.setdefault("players", {})
        return _tags


def _log_store():
    global _log
    with _LOCK:
        if _log is None:
            _log = _load(LOG_PATH, {"version": 1, "matches": {}, "players": {}})
            _log.setdefault("version", 1)
            _log.setdefault("matches", {})
            _log.setdefault("players", {})
        return _log


def _cache_store():
    global _cache
    with _LOCK:
        if _cache is None:
            _cache = _load(CACHE_PATH, {"version": 1, "games": {}})
            _cache.setdefault("version", 1)
            _cache.setdefault("games", {})
        return _cache


# ---------------------------------------------------------------- 标记
def get_tag(puuid):
    if not puuid:
        return {}
    with _LOCK:
        rec = _tag_store()["players"].get(puuid) or {}
        return dict(rec)


def set_tag(puuid, tag=None, note=None, name=None):
    """写入标记。tag/note 传 None 表示不改这一项，传 "" 表示清空。"""
    if not puuid:
        return {}
    with _LOCK:
        store = _tag_store()
        rec = store["players"].get(puuid) or {}
        if tag is not None:
            rec["tag"] = str(tag)
        if note is not None:
            rec["note"] = str(note)
        if name:
            rec["name"] = str(name)
        rec["updated"] = time.time()
        store["players"][puuid] = rec
        _save(TAGS_PATH, store)
        return dict(rec)


def clear_tag(puuid):
    if not puuid:
        return
    with _LOCK:
        store = _tag_store()
        if store["players"].pop(puuid, None) is not None:
            _save(TAGS_PATH, store)


def tag_index():
    with _LOCK:
        return {k: dict(v) for k, v in _tag_store()["players"].items()}


# ---------------------------------------------------------------- 遭遇记录
def _ctx_players(ctx):
    out, seen = [], set()
    for side, team in (("my", getattr(ctx, "my_team", []) or []),
                       ("their", getattr(ctx, "their_team", []) or [])):
        for p in team:
            pu = p.get("puuid")
            if not pu or pu in seen:
                continue
            seen.add(pu)
            out.append({
                "puuid": pu,
                "name": p.get("name") or "",
                "tagLine": p.get("tagLine") or "",
                "championId": p.get("championId"),
                "side": side,
            })
    return out


def _match_key(ctx):
    gid = getattr(ctx, "game_id", None)
    if gid:
        return "g:%s" % gid
    puuids = sorted(p["puuid"] for p in _ctx_players(ctx))
    if not puuids:
        return None
    raw = "|".join(puuids).encode("utf-8")
    return "p:" + hashlib.sha1(raw).hexdigest()[:16]


def record_match(ctx):
    """记录一局。只有 gameId 存在时记，避免选人阶段同一局重复计数。"""
    gid = getattr(ctx, "game_id", None)
    if not gid:
        return {"new": False, "repeat": [], "known": 0, "total": 0}
    players_now = _ctx_players(ctx)
    if len(players_now) < 2:
        return {"new": False, "repeat": [], "known": 0, "total": 0}

    key = _match_key(ctx)
    now = time.time()
    with _LOCK:
        log = _log_store()
        if key in log["matches"]:
            return {"new": False, "repeat": [], "known": 0, "total": len(players_now)}

        repeat, known = [], 0
        for p in players_now:
            pu = p["puuid"]
            rec = log["players"].get(pu)
            if rec and (rec.get("times") or 0) > 0:
                known += 1
                repeat.append(pu)

        for p in players_now:
            pu = p["puuid"]
            rec = log["players"].setdefault(
                pu, {"name": "", "times": 0, "last": 0, "champions": {}})
            rec["times"] = int(rec.get("times") or 0) + 1
            rec["last"] = now
            if p.get("name"):
                rec["name"] = p["name"]
            cid = p.get("championId")
            if cid:
                ch = rec.setdefault("champions", {}).setdefault(
                    str(cid), {"games": 0, "last": 0})
                ch["games"] = int(ch.get("games") or 0) + 1
                ch["last"] = now

        log["matches"][key] = {
            "ts": now,
            "gameId": gid,
            "queue": getattr(ctx, "queue_name", "") or getattr(ctx, "queue_id", ""),
            "players": [{"puuid": p["puuid"], "name": p["name"],
                         "championId": p.get("championId"),
                         "side": p["side"]} for p in players_now],
        }
        # 只保留最近的 N 局
        if len(log["matches"]) > MAX_MATCHES:
            ordered = sorted(log["matches"].items(),
                             key=lambda kv: kv[1].get("ts") or 0, reverse=True)
            log["matches"] = dict(ordered[:MAX_MATCHES])
        _save(LOG_PATH, log)

    return {"new": True, "repeat": repeat, "known": known,
            "total": len(players_now)}


def profile(puuid):
    """本地遭遇档案：次数 / 上次 / 用过的英雄。"""
    with _LOCK:
        rec = _log_store()["players"].get(puuid) or {}
        champs = []
        for cid, v in (rec.get("champions") or {}).items():
            champs.append({"championId": int(cid) if str(cid).isdigit() else cid,
                           "games": int(v.get("games") or 0),
                           "last": v.get("last") or 0})
        champs.sort(key=lambda x: (-x["games"], -x["last"]))
        return {"name": rec.get("name") or "", "times": int(rec.get("times") or 0),
                "last": rec.get("last") or 0, "champions": champs}


def annotate_tags(ctx):
    """只刷新标记/备注，不动遇到次数。"""
    for team in (getattr(ctx, "my_team", []) or [],
                 getattr(ctx, "their_team", []) or []):
        for p in team:
            pu = p.get("puuid")
            if not pu:
                continue
            tag = get_tag(pu)
            p["_tag"] = tag.get("tag") or ""
            p["_note"] = tag.get("note") or ""
    return ctx


def annotate(ctx):
    """把标记 / 遭遇次数 / 本地英雄记录挂到 ctx 的每个玩家上。

    必须在 record_match 之前调用，_seen 才是「这局之前遇到过几次」。
    """
    annotate_tags(ctx)
    for team in (getattr(ctx, "my_team", []) or [],
                 getattr(ctx, "their_team", []) or []):
        for p in team:
            pu = p.get("puuid")
            if not pu:
                continue
            prof = profile(pu)
            p["_seen"] = prof["times"]
            p["_lastSeen"] = prof["last"]
            p["_champHistory"] = prof["champions"]
    return ctx


def recent_players(limit=300):
    """最近遇到的玩家（标记 + 遭遇记录合并），按上次遇到时间倒序。"""
    with _LOCK:
        log = _log_store()["players"]
        tags = _tag_store()["players"]
        keys = set(log) | set(tags)
        rows = []
        for pu in keys:
            rec = log.get(pu) or {}
            tag = tags.get(pu) or {}
            champs = []
            for cid, v in (rec.get("champions") or {}).items():
                champs.append({"championId": int(cid) if str(cid).isdigit() else cid,
                               "games": int(v.get("games") or 0),
                               "last": v.get("last") or 0})
            champs.sort(key=lambda x: (-x["games"], -x["last"]))
            rows.append({
                "puuid": pu,
                "name": rec.get("name") or tag.get("name") or "",
                "tag": tag.get("tag") or "",
                "note": tag.get("note") or "",
                "times": int(rec.get("times") or 0),
                "last": max(rec.get("last") or 0, tag.get("updated") or 0),
                "champions": champs,
            })
    rows.sort(key=lambda x: (-(x["last"] or 0), -x["times"]))
    return rows[:limit]


def stats():
    with _LOCK:
        return {"tagged": len(_tag_store()["players"]),
                "players": len(_log_store()["players"]),
                "matches": len(_log_store()["matches"])}


# ---------------------------------------------------------------- 本地组合
def _local_pairs(puuids):
    """从我们自己的遭遇记录里找「这两人以前同队过几次」。"""
    want = set(puuids)
    pairs = {}
    with _LOCK:
        matches = list(_log_store()["matches"].values())
    for m in matches:
        by_side = {}
        for p in (m.get("players") or []):
            pu = p.get("puuid")
            if pu in want:
                by_side.setdefault(p.get("side"), []).append(pu)
        for arr in by_side.values():
            for a, b in combinations(sorted(set(arr)), 2):
                pairs[(a, b)] = pairs.get((a, b), 0) + 1
    return pairs


# ---------------------------------------------------------------- LCU 战绩
def _lobby_members(core, port, token):
    """当前房间成员（只覆盖我方队伍）。"""
    mem = core.lcu_get(port, token, "/lol-lobby/v2/lobby/members", timeout=2)
    if isinstance(mem, dict):
        mem = mem.get("members")
    if not isinstance(mem, list):
        lob = core.lcu_get(port, token, "/lol-lobby/v2/lobby", timeout=2)
        mem = (lob or {}).get("members") if isinstance(lob, dict) else None
    out = []
    for p in mem or []:
        if isinstance(p, dict) and p.get("puuid"):
            out.append(p["puuid"])
    return out


_CUSTOM_QUEUES = {0, -1, 3220, 3270}
_REMAKE_MAX_SECONDS = 240


def _is_excluded_lcu_game(g):
    if not isinstance(g, dict):
        return True
    gtype = str(g.get("gameType") or "").upper()
    if gtype in ("CUSTOM_GAME", "TUTORIAL_GAME"):
        return True
    qid = g.get("queueId")
    if qid in _CUSTOM_QUEUES or qid is None:
        return True
    dur = int(g.get("gameDuration") or 0)
    if 0 < dur < _REMAKE_MAX_SECONDS:
        return True
    return False


def _match_list(core, port, token, puuid, n):
    fetch_n = min(40, max(n * 2, n + 6))
    path = ("/lol-match-history/v1/products/lol/%s/matches?begIndex=0&endIndex=%d"
            % (quote(puuid, safe=""), max(0, fetch_n - 1)))
    resp = core.lcu_get(port, token, path, timeout=4)
    if not isinstance(resp, dict):
        return None
    games = (resp.get("games") or {})
    if isinstance(games, dict):
        games = games.get("games") or []
    if not isinstance(games, list):
        return None
    rows = []
    for g in games:
        if _is_excluded_lcu_game(g):
            continue
        gid = g.get("gameId") if isinstance(g, dict) else None
        if gid:
            row = {"gameId": gid, "ts": g.get("gameCreation") or 0,
                   "queue": g.get("queueId")}
            parts = g.get("participants") or []
            if isinstance(parts, list) and parts and isinstance(parts[0], dict):
                p0 = parts[0]
                st0 = p0.get("stats") or {}
                row["championId"] = p0.get("championId")
                row["spell1Id"] = p0.get("spell1Id")
                row["spell2Id"] = p0.get("spell2Id")
                if "win" in st0:
                    row["win"] = bool(st0.get("win"))
                row["kills"] = int(st0.get("kills") or 0)
                row["deaths"] = int(st0.get("deaths") or 0)
                row["assists"] = int(st0.get("assists") or 0)
            rows.append(row)
            if len(rows) >= n:
                break
    return rows


def _norm_detail(d):
    if not isinstance(d, dict):
        return None
    if _is_excluded_lcu_game(d):
        return None
    dur = int(d.get("gameDuration") or 0)
    if dur < _REMAKE_MAX_SECONDS:
        return None
    stats = {}
    for p in d.get("participants") or []:
        if (p.get("stats") or {}).get("gameEndedInEarlySurrender"):
            return None
        pid = p.get("participantId")
        if pid is not None:
            stats[pid] = p
    any_surrender = any(
        bool((p.get("stats") or {}).get("gameEndedInSurrender"))
        for p in (d.get("participants") or [])
    )
    players = {}
    for ident in d.get("participantIdentities") or []:
        if not isinstance(ident, dict):
            continue
        pl = ident.get("player") or {}
        pu = pl.get("puuid")
        pid = ident.get("participantId")
        if not pu:
            continue
        p = stats.get(pid) or {}
        st = p.get("stats") or {}
        players[pu] = {
            "team": p.get("teamId"),
            "championId": p.get("championId"),
            "spell1Id": p.get("spell1Id"),
            "spell2Id": p.get("spell2Id"),
            "win": bool(st.get("win")),
            "kills": int(st.get("kills") or 0),
            "deaths": int(st.get("deaths") or 0),
            "assists": int(st.get("assists") or 0),
            "damage": int(st.get("totalDamageDealtToChampions") or 0),
            "surrender": bool(st.get("gameEndedInSurrender")),
            "name": pl.get("gameName") or pl.get("summonerName") or "",
        }
    if len(players) < 4:
        return None
    return {"ts": d.get("gameCreation") or 0, "queue": d.get("queueId"),
            "duration": dur, "surrender": any_surrender,
            "players": players}


def _flush_cache():
    with _LOCK:
        store = _cache_store()
        if len(store["games"]) > MAX_CACHED_GAMES:
            ordered = sorted(store["games"].items(),
                             key=lambda kv: kv[1].get("ts") or 0,
                             reverse=True)
            store["games"] = dict(ordered[:MAX_CACHED_GAMES])
        _save(CACHE_PATH, store)


def _game_detail(core, port, token, gid, save=True):
    with _LOCK:
        hit = _cache_store()["games"].get(str(gid))
        if hit:
            return hit, False
    d = core.lcu_get(port, token, "/lol-match-history/v1/games/%s" % gid, timeout=4)
    norm = _norm_detail(d)
    dirty = False
    if norm:
        with _LOCK:
            store = _cache_store()
            store["games"][str(gid)] = norm
            dirty = True
            if save:
                if len(store["games"]) > MAX_CACHED_GAMES:
                    ordered = sorted(store["games"].items(),
                                     key=lambda kv: kv[1].get("ts") or 0,
                                     reverse=True)
                    store["games"] = dict(ordered[:MAX_CACHED_GAMES])
                _save(CACHE_PATH, store)
    return norm, dirty


def _sgp_game_to_detail(ng):
    """把 SGP 归一化对局转成 _norm_detail 格式，直接复用到预组队检测与英雄统计。"""
    if not isinstance(ng, dict) or ng.get("isRemake"):
        return None
    qid = ng.get("queueId")
    if qid in _CUSTOM_QUEUES:
        return None
    dur = int(ng.get("durationSeconds") or ng.get("duration") or 0)
    if 0 < dur < _REMAKE_MAX_SECONDS:
        return None
    parts = ng.get("participants")
    if not isinstance(parts, list) or len(parts) < 4:
        return None
    players_map = {}
    for p in parts:
        if not isinstance(p, dict):
            continue
        pu = p.get("puuid")
        if not pu:
            continue
        players_map[pu] = {
            "team": p.get("teamId"),
            "championId": p.get("championId"),
            "spell1Id": p.get("spell1Id"),
            "spell2Id": p.get("spell2Id"),
            "win": bool(p.get("win")),
            "kills": int(p.get("kills") or 0),
            "deaths": int(p.get("deaths") or 0),
            "assists": int(p.get("assists") or 0),
            "damage": int(p.get("damage") or 0),
            "surrender": False,
            "name": p.get("gameName") or p.get("summonerName") or "",
        }
    if len(players_map) < 4:
        return None
    return {
        "ts": int(ng.get("gameCreation") or ng.get("ts") or 0),
        "queue": qid,
        "duration": dur,
        "surrender": False,
        "players": players_map,
    }


def _sgp_games_to_summary(pu, normed_games, limit=SCOUT_GAMES):
    rows = []
    for ng in (normed_games or []):
        if not isinstance(ng, dict) or ng.get("isRemake"):
            continue
        qid = ng.get("queueId")
        if qid in _CUSTOM_QUEUES:
            continue
        dur = int(ng.get("durationSeconds") or ng.get("duration") or 0)
        if 0 < dur < _REMAKE_MAX_SECONDS:
            continue
        gid = ng.get("gameId")
        if gid is None:
            continue
        try:
            gid_key = int(gid) if str(gid).isdigit() else gid
        except Exception:
            gid_key = gid
        me_p = next(
            (p for p in (ng.get("participants") or []) if isinstance(p, dict) and p.get("puuid") == pu),
            None,
        )
        if not me_p:
            continue
        row = {
            "gameId": gid_key,
            "ts": int(ng.get("gameCreation") or ng.get("ts") or 0),
            "queue": qid,
            "championId": me_p.get("championId"),
            "spell1Id": me_p.get("spell1Id"),
            "spell2Id": me_p.get("spell2Id"),
            "kills": int(me_p.get("kills") or 0),
            "deaths": int(me_p.get("deaths") or 0),
            "assists": int(me_p.get("assists") or 0),
        }
        if me_p.get("win") is not None:
            row["win"] = bool(me_p.get("win"))
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def _norm_name(p):
    nm = p.get("name") or ""
    if p.get("tagLine"):
        nm = "%s#%s" % (nm, p["tagLine"])
    return nm


def _side_of(puuid, my_set):
    return "my" if puuid in my_set else "their"


def _build_groups(ctx, pair_shared, lobby_set):
    """把成对的共享次数并成组（并查集）。"""
    puuids, my_set = [], set()
    names = {}
    for side, team in (("my", getattr(ctx, "my_team", []) or []),
                       ("their", getattr(ctx, "their_team", []) or [])):
        for p in team:
            pu = p.get("puuid")
            if not pu:
                continue
            names[pu] = _norm_name(p) or pu[:8]
            if pu not in set(puuids):
                puuids.append(pu)
            if side == "my":
                my_set.add(pu)
    parent = {pu: pu for pu in puuids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for (a, b), n in pair_shared.items():
        if a in parent and b in parent and n >= PREMADE_MIN_SHARED:
            union(a, b)
    # 同一个房间的人一定是组队，直接连起来
    lobby_now = [pu for pu in puuids if pu in lobby_set]
    for a, b in combinations(lobby_now, 2):
        union(a, b)

    comps = {}
    for pu in puuids:
        comps.setdefault(find(pu), []).append(pu)

    groups = []
    for members in comps.values():
        if len(members) < 2:
            continue
        sides = {_side_of(pu, my_set) for pu in members}
        if len(sides) != 1:
            # 历史同队但当前在对面，不算当前预组队
            continue
        shared = 0
        for a, b in combinations(sorted(members), 2):
            shared = max(shared, pair_shared.get((a, b), 0))
        in_lobby = all(pu in lobby_set for pu in members)
        if in_lobby and shared < PREMADE_MIN_SHARED:
            source = "lobby"
        elif in_lobby:
            source = "lobby+history"
        else:
            source = "history"
        groups.append({
            "side": sides.pop(),
            "puuids": sorted(members),
            "names": [names.get(pu, pu[:8]) for pu in members],
            "size": len(members),
            "shared": shared,
            "source": source,
        })
    groups.sort(key=lambda g: (-g["size"], -g["shared"]))
    return groups


def _usage_from_games(puuids, games, limit=5):
    out = {}
    for pu in puuids:
        cnt = {}
        for game in games.values():
            rec = (game.get("players") or {}).get(pu)
            if not rec:
                continue
            cid = rec.get("championId")
            if not cid:
                continue
            c = cnt.setdefault(cid, {"championId": cid, "games": 0,
                                     "wins": 0, "last": 0})
            c["games"] += 1
            if rec.get("win"):
                c["wins"] += 1
            c["last"] = max(c["last"], game.get("ts") or 0)
        out[pu] = sorted(cnt.values(),
                         key=lambda x: (-x["games"], -x["last"]))[:limit]
    return out


def _flash_key(s1, s2):
    """4 = SummonerFlash：返回 'D' / 'F' 或 None。"""
    if s1 == 4:
        return "D"
    if s2 == 4:
        return "F"
    return None


def _analyze_player_intel(pu, cur_player, summary_rows, detail_games):
    """分析单名玩家的近期战绩、连胜、闪现习惯与闪现易位（疑似代练）。"""
    merged = []
    seen_gid = set()
    for row in (summary_rows or [])[:SCOUT_GAMES]:
        gid = row.get("gameId")
        if gid in seen_gid:
            continue
        seen_gid.add(gid)
        det = (detail_games or {}).get(gid) or {}
        dp = (det.get("players") or {}).get(pu) or {}
        win = row.get("win") if row.get("win") is not None else dp.get("win")
        s1 = row.get("spell1Id") or dp.get("spell1Id")
        s2 = row.get("spell2Id") or dp.get("spell2Id")
        k = row.get("kills") if row.get("kills") is not None else dp.get("kills")
        d = row.get("deaths") if row.get("deaths") is not None else dp.get("deaths")
        a = row.get("assists") if row.get("assists") is not None else dp.get("assists")
        merged.append({
            "ts": row.get("ts") or det.get("ts") or 0,
            "win": win,
            "s1": s1,
            "s2": s2,
            "k": int(k or 0),
            "d": int(d or 0),
            "a": int(a or 0),
        })

    if not merged and detail_games:
        for det in sorted(detail_games.values(), key=lambda x: x.get("ts") or 0, reverse=True):
            dp = (det.get("players") or {}).get(pu)
            if not dp:
                continue
            merged.append({
                "ts": det.get("ts") or 0,
                "win": dp.get("win"),
                "s1": dp.get("spell1Id"),
                "s2": dp.get("spell2Id"),
                "k": int(dp.get("kills") or 0),
                "d": int(dp.get("deaths") or 0),
                "a": int(dp.get("assists") or 0),
            })
            if len(merged) >= SCOUT_GAMES:
                break

    win_games = [g for g in merged if g.get("win") is not None]
    games_cnt = len(win_games)
    wins_cnt = sum(1 for g in win_games if g["win"])
    win_rate = round(wins_cnt * 100 / games_cnt) if games_cnt else 0
    tot_k = sum(g["k"] for g in merged)
    tot_d = sum(g["d"] for g in merged)
    tot_a = sum(g["a"] for g in merged)
    kda = round((tot_k + tot_a) / max(1, tot_d), 1) if merged else 0.0

    streak = 0
    if win_games:
        first_w = bool(win_games[0]["win"])
        for g in win_games:
            if bool(g["win"]) == first_w:
                streak += 1
            else:
                break
        if not first_w:
            streak = -streak

    flash_seq = []
    for g in merged:
        fk = _flash_key(g.get("s1"), g.get("s2"))
        if fk:
            flash_seq.append(fk)

    cur_flash = _flash_key((cur_player or {}).get("spell1Id"), (cur_player or {}).get("spell2Id"))
    flash_habit = None
    if len(flash_seq) >= 3:
        d_cnt = flash_seq.count("D")
        f_cnt = flash_seq.count("F")
        maj_k = "D" if d_cnt >= f_cnt else "F"
        maj_n = max(d_cnt, f_cnt)
        if maj_n / len(flash_seq) >= 0.7:
            flash_habit = maj_k

    flash_swap = None
    if cur_flash and len(flash_seq) >= 4:
        d_cnt = flash_seq.count("D")
        f_cnt = flash_seq.count("F")
        maj_k = "D" if d_cnt >= f_cnt else "F"
        maj_n = max(d_cnt, f_cnt)
        if maj_n / len(flash_seq) >= 0.75 and maj_k != cur_flash:
            flash_swap = {
                "kind": "current",
                "habit": maj_k,
                "now": cur_flash,
                "label": f"闪现易位({maj_k}→{cur_flash})",
                "detail": f"近{len(flash_seq)}场闪现中{maj_n}场{maj_k}闪，本局改{cur_flash}闪",
            }

    if not flash_swap and len(flash_seq) >= 5:
        for k in (1, 2, 3):
            if len(flash_seq) - k < 4:
                continue
            head = flash_seq[:k]
            tail = flash_seq[k:]
            new_k = head[0]
            if all(x == new_k for x in head):
                old_k = "F" if new_k == "D" else "D"
                old_maj = tail.count(old_k)
                if old_maj / len(tail) >= 0.75:
                    flash_swap = {
                        "kind": "recent",
                        "habit": old_k,
                        "now": new_k,
                        "label": f"近期易位({old_k}→{new_k})",
                        "detail": f"此前{len(tail)}场中{old_maj}场{old_k}闪，近{k}场全改{new_k}闪",
                    }
                    break

    is_suspect = bool(flash_swap) and (
        streak >= 3 or (games_cnt >= 5 and win_rate >= 70) or kda >= 4.5
    )

    return {
        "games": games_cnt,
        "wins": wins_cnt,
        "winRate": win_rate,
        "kda": kda,
        "streak": streak,
        "curFlash": cur_flash,
        "flashHabit": flash_habit,
        "flashSwap": flash_swap,
        "isSuspectBooster": is_suspect,
    }


def _detect_special_premade(group, games_dict):
    """识别 3~5 人车队的「皇帝局/控温车」与「伤害局/红包局（8分钟速投）」。"""
    if not group or (group.get("size") or 0) < 3 or not games_dict:
        return None, None

    m_set = set(group.get("puuids") or [])
    min_here = min(len(m_set), 3)
    shared_cnt = 0
    emperor_games = 0
    lead_surrenders = 0
    boss_counts = {}
    fast_surrenders = 0
    dmg_rush_games = 0
    fast_durs = []
    dpm_samples = []

    for gm in games_dict.values():
        ps = gm.get("players") or {}
        grp_pairs = [(pu, ps[pu]) for pu in m_set if pu in ps]
        if len(grp_pairs) < min_here:
            continue
        teams = {rec.get("team") for _, rec in grp_pairs if rec.get("team") is not None}
        if len(teams) != 1:
            continue
        shared_cnt += 1
        team_id = teams.pop()
        all_allies = [rec for rec in ps.values() if rec.get("team") == team_id]
        all_enemies = [rec for rec in ps.values() if rec.get("team") != team_id]
        grp_allies = [rec for _, rec in grp_pairs]

        dur = int(gm.get("duration") or 0)
        dur_min = (dur / 60.0) if dur > 0 else 0.0
        team_kills = sum(int(x.get("kills") or 0) for x in all_allies)
        enemy_kills = sum(int(x.get("kills") or 0) for x in all_enemies)
        surrendered = bool(gm.get("surrender")) or any(bool(x.get("surrender")) for x in all_allies)
        group_lost = not any(bool(x.get("win")) for x in grp_allies)

        # 1) 皇帝局 / 控温车检测：1人包揽≥48%人头，其余多人低人头送死，或优势高杀投降
        boss_pu, boss_rec = max(grp_pairs, key=lambda kv: int(kv[1].get("kills") or 0))
        boss_k = int(boss_rec.get("kills") or 0)
        other_allies = [rec for pu, rec in grp_pairs if pu != boss_pu]
        low_kill_cnt = sum(1 for x in other_allies if int(x.get("kills") or 0) <= max(5, boss_k * 0.25))
        is_kill_funnel = (
            boss_k >= 18
            and team_kills >= 24
            and (boss_k / max(1, team_kills)) >= 0.48
            and low_kill_cnt >= min(len(other_allies), 3)
        )
        is_lead_surrender = bool(surrendered and group_lost and (team_kills >= enemy_kills or boss_k >= 18))
        if is_kill_funnel:
            emperor_games += 1
            boss_counts[boss_pu] = boss_counts.get(boss_pu, 0) + 1
        if is_lead_surrender:
            lead_surrenders += 1

        # 2) 伤害局 / 红包局检测：7~10.5 分钟速投 + 高分均伤害/高死亡
        is_fast_surrender = bool(surrendered and 420 <= dur <= 630)
        if is_fast_surrender:
            fast_surrenders += 1
            fast_durs.append(dur_min)
        if dur_min >= 4.0:
            avg_dpm = sum(int(x.get("damage") or 0) for x in grp_allies) / len(grp_allies) / dur_min
            avg_death_pm = sum(int(x.get("deaths") or 0) for x in grp_allies) / len(grp_allies) / dur_min
            dpm_samples.append(avg_dpm)
            if (avg_dpm >= 2200 and avg_death_pm >= 0.95) or (is_fast_surrender and avg_death_pm >= 0.75):
                dmg_rush_games += 1

    emperor_team = None
    if emperor_games >= 2 or (emperor_games >= 1 and lead_surrenders >= 1):
        emperor_pu = max(boss_counts.items(), key=lambda kv: kv[1])[0] if boss_counts else None
        emperor_team = {
            "games": emperor_games,
            "leadSurrenders": lead_surrenders,
            "emperorPuuid": emperor_pu,
            "detail": (
                f"近{shared_cnt}场同队中{emperor_games}场单人包揽≥48%人头"
                + (f"，{lead_surrenders}场优势/高杀投降控温" if lead_surrenders else "")
            ),
        }

    damage_team = None
    if fast_surrenders >= 2 or (fast_surrenders >= 1 and dmg_rush_games >= 2):
        avg_dur = (sum(fast_durs) / len(fast_durs)) if fast_durs else 8.5
        avg_dpm_all = (sum(dpm_samples) / len(dpm_samples)) if dpm_samples else 0
        damage_team = {
            "fastSurrenders": fast_surrenders,
            "avgDurMin": round(avg_dur, 1),
            "avgDpm": round(avg_dpm_all),
            "detail": (
                f"近{shared_cnt}场同队中{fast_surrenders}场8~10分速投"
                + (f"，队均伤{round(avg_dpm_all)}/分" if avg_dpm_all else "")
            ),
        }

    return emperor_team, damage_team


def _extract_player_game_records(puuid, recent_games, limit=10):
    """把 SGP / LCU 对局列表归一化为统一的单场表现记录。"""
    if not puuid or not recent_games:
        return []
    try:
        import history_store as _hs_mod
        _HS = _hs_mod.HistoryStore
    except Exception:
        _HS = None

    records = []
    seen_gid = set()
    for g in recent_games:
        if not isinstance(g, dict):
            continue
        gid = g.get("gameId")
        if gid is not None:
            sgid = str(gid)
            if sgid in seen_gid:
                continue
            seen_gid.add(sgid)

        # Case 1: SGP normalized game dict (has participants list)
        if isinstance(g.get("participants"), list):
            if g.get("isRemake"):
                continue
            qid = g.get("queueId")
            if qid in _CUSTOM_QUEUES:
                continue
            dur = int(g.get("durationSeconds") or g.get("duration") or 0)
            if 0 < dur < _REMAKE_MAX_SECONDS:
                continue
            parts = g["participants"]
            me_part = next((p for p in parts if isinstance(p, dict) and p.get("puuid") == puuid), None)
            if not me_part:
                continue
            tid = me_part.get("teamId")
            k = int(me_part.get("kills") or 0)
            d = int(me_part.get("deaths") or 0)
            a = int(me_part.get("assists") or 0)
            win = me_part.get("win")
            if win is None:
                continue
            kda = (k + a) / max(1, d)
            dur_min = max(1.0, dur / 60.0) if dur > 0 else 15.0
            dpm = d / dur_min

            totals = None
            has_rich = any(
                me_part.get(field) is not None
                for field in ("damageTaken", "heal", "shieldTeam", "ccTime")
            )
            if _HS is not None and has_rich and tid is not None:
                by_tid = _HS._team_totals(parts)
                totals = by_tid.get(tid)
                perf = float(_HS._calc_perf_score(me_part, totals or {}))
            else:
                team_kills = sum(int(p.get("kills") or 0) for p in parts if isinstance(p, dict) and p.get("teamId") == tid)
                totals = {"kills": team_kills} if team_kills > 0 else None
                perf = min(92.0, max(15.0, kda * 11.5 + (14.0 if win else 0.0) - d * 1.1))

            tk = (totals or {}).get("kills") or 0
            kp = ((k + a) / tk) if tk > 0 else None
            records.append({
                "ts": int(g.get("gameCreation") or g.get("ts") or 0),
                "championId": me_part.get("championId"),
                "win": bool(win),
                "kills": k,
                "deaths": d,
                "assists": a,
                "kda": kda,
                "deathsPerMin": dpm,
                "kp": kp,
                "perf": perf,
            })

        # Case 2: LCU _norm_detail game dict (has players dict)
        elif isinstance(g.get("players"), dict):
            qid = g.get("queue")
            if qid in _CUSTOM_QUEUES:
                continue
            dur = int(g.get("duration") or 0)
            if 0 < dur < _REMAKE_MAX_SECONDS:
                continue
            ps = g["players"]
            me_part = ps.get(puuid)
            if not isinstance(me_part, dict) or me_part.get("win") is None:
                continue
            tid = me_part.get("team")
            k = int(me_part.get("kills") or 0)
            d = int(me_part.get("deaths") or 0)
            a = int(me_part.get("assists") or 0)
            win = bool(me_part.get("win"))
            kda = (k + a) / max(1, d)
            dur_min = max(1.0, dur / 60.0) if dur > 0 else 15.0
            dpm = d / dur_min
            team_kills = sum(int(p.get("kills") or 0) for p in ps.values() if isinstance(p, dict) and p.get("team") == tid)
            kp = ((k + a) / team_kills) if team_kills > 0 else None
            perf = min(92.0, max(15.0, kda * 11.5 + (14.0 if win else 0.0) - d * 1.1))
            records.append({
                "ts": int(g.get("ts") or 0),
                "championId": me_part.get("championId"),
                "win": win,
                "kills": k,
                "deaths": d,
                "assists": a,
                "kda": kda,
                "deathsPerMin": dpm,
                "kp": kp,
                "perf": perf,
            })

        # Case 3: Flat summary row
        elif g.get("win") is not None:
            k = int(g.get("kills") or 0)
            d = int(g.get("deaths") or 0)
            a = int(g.get("assists") or 0)
            win = bool(g.get("win"))
            kda = (k + a) / max(1, d)
            perf = min(92.0, max(15.0, kda * 11.5 + (14.0 if win else 0.0) - d * 1.1))
            records.append({
                "ts": int(g.get("ts") or 0),
                "championId": g.get("championId"),
                "win": win,
                "kills": k,
                "deaths": d,
                "assists": a,
                "kda": kda,
                "deathsPerMin": d / 15.0,
                "kp": None,
                "perf": perf,
            })

        if len(records) >= limit:
            break

    records.sort(key=lambda r: r.get("ts") or 0, reverse=True)
    return records[:limit]


def evaluate_teammate_risk(
    puuid,
    cur_player=None,
    recent_games=None,
    intel=None,
    score=None,
    team_avg_score=None,
    manual_tag="",
    manual_note="",
    seen_count=0,
):
    """综合近期表现评估队友状态（坑货 / 红温 / 大腿 / 稳健），输出纯中文标签（无 emoji）。"""
    records = _extract_player_game_records(puuid, recent_games, limit=10)
    n = len(records)

    wins = sum(1 for r in records if r["win"])
    win_rate = round(wins * 100.0 / n) if n else 0
    r5 = records[:5]
    r5_wr = round(sum(1 for r in r5 if r["win"]) * 100.0 / len(r5)) if r5 else 0
    weighted_wr = 0.5 * win_rate + 0.5 * r5_wr

    avg_perf = round(sum(r["perf"] for r in records) / n, 1) if n else 0.0
    tot_k = sum(r["kills"] for r in records)
    tot_d = sum(r["deaths"] for r in records)
    tot_a = sum(r["assists"] for r in records)
    avg_kda = round((tot_k + tot_a) / max(1, tot_d), 1) if n else 0.0
    avg_dpm = round(sum(r["deathsPerMin"] for r in records) / n, 2) if n else 0.0
    kp_vals = [r["kp"] for r in records if r.get("kp") is not None]
    avg_kp = round(sum(kp_vals) / len(kp_vals), 3) if kp_vals else None
    low_perf_ratio = round(sum(1 for r in records if r["perf"] < 38.0) / n, 3) if n else 0.0

    streak = 0
    if records:
        first_w = bool(records[0]["win"])
        for r in records:
            if bool(r["win"]) == first_w:
                streak += 1
            else:
                break
        if not first_w:
            streak = -streak
    elif isinstance(intel, dict) and intel.get("streak"):
        streak = int(intel["streak"] or 0)

    cur_cid = (cur_player or {}).get("championId")
    cur_champ_games, cur_champ_wins = 0, 0
    if cur_cid:
        for r in records:
            if r.get("championId") == cur_cid:
                cur_champ_games += 1
                if r["win"]:
                    cur_champ_wins += 1

    state_score = None
    reasons = []
    if n >= 4:
        perf_part = avg_perf * 0.45
        wr_part = weighted_wr * 0.30
        if isinstance(score, (int, float)) and isinstance(team_avg_score, (int, float)):
            elo_delta = max(-7.5, min(7.5, (float(score) - float(team_avg_score)) / 25.0))
            elo_part = 12.5 + elo_delta
        else:
            elo_part = 12.5

        penalty = 0.0
        if avg_kp is not None and avg_kp < 0.48:
            penalty += 18.0
            reasons.append(f"参团偏低 {round(avg_kp * 100)}%")
        if avg_dpm >= 0.85 and avg_perf < 48.0:
            penalty += 15.0
            reasons.append(f"无效死亡偏多 {avg_dpm:.2f}/分")
        if low_perf_ratio >= 0.40:
            penalty += 14.0
            reasons.append(f"低效局占比 {round(low_perf_ratio * 100)}%")
        stability_part = 12.5 - penalty
        state_score = round(max(0.0, min(100.0, perf_part + wr_part + elo_part + stability_part)), 1)

    mtag = str(manual_tag or "").strip()
    manual_badge = mtag if mtag in ("大腿", "熟人") else ""

    if mtag in ("坑", "演员", "挂机"):
        tier, badge, tone = "blacklist", f"标记·{mtag}", "danger"
        if manual_note:
            reasons.insert(0, str(manual_note).strip())
        else:
            reasons.insert(0, f"本地黑名单标记为「{mtag}」")
    elif n < 4:
        tier, badge, tone = "unknown", "样本不足", "muted"
    elif isinstance(intel, dict) and intel.get("isSuspectBooster"):
        tier, badge, tone = "smurf", "疑似代练", "warn"
        fs = intel.get("flashSwap") or {}
        if fs.get("label"):
            reasons.append(fs["label"])
    elif (
        (state_score is not None and state_score < 42.0)
        or (win_rate <= 30 and avg_perf < 48.0)
        or low_perf_ratio >= 0.40
        or (avg_kp is not None and avg_kp < 0.45 and avg_perf < 50.0)
    ):
        tier, badge, tone = "pitfall", "坑货预警", "danger"
        if win_rate <= 35:
            reasons.append(f"近{n}场胜率仅{win_rate}%")
        if avg_perf < 48.0:
            reasons.append(f"局均表现分{round(avg_perf)}")
    elif streak <= -3 and (r5_wr <= 35 or avg_perf < 52.0):
        tier, badge, tone = "tilt", f"{abs(streak)}连败红温", "warn"
        reasons.append(f"近期{abs(streak)}连败")
    elif (
        (state_score is not None and state_score >= 74.0)
        or (win_rate >= 65 and avg_perf >= 64.0)
        or (streak >= 4 and avg_perf >= 60.0)
    ):
        tier, badge, tone = "carry", "大腿", "gold"
        reasons.append(f"近{n}场胜率{win_rate}% · 评分{round(avg_perf)}")
    else:
        tier, badge, tone = "steady", "稳健", "normal"

    # 拼装紧凑证据行（适配原生绘制宽度，无 emoji）
    if tier == "blacklist" and manual_note:
        evidence = str(manual_note).strip()[:22]
    elif n >= 4:
        parts_ev = []
        if cur_champ_games >= 2:
            cw_pct = round(cur_champ_wins * 100 / cur_champ_games)
            parts_ev.append(f"本英雄{cur_champ_games}场{cw_pct}%")
        else:
            parts_ev.append(f"近{n}场{win_rate}%")
        parts_ev.append(f"评分{round(avg_perf)}")
        if avg_kp is not None and avg_kp < 0.48:
            parts_ev.append(f"参团{round(avg_kp * 100)}%")
        elif streak <= -3:
            parts_ev.append(f"{abs(streak)}连败")
        elif streak >= 3:
            parts_ev.append(f"{streak}连胜")
        else:
            parts_ev.append(f"KDA {avg_kda:.1f}")
        evidence = " · ".join(parts_ev[:3])
    elif isinstance(score, (int, float)):
        evidence = f"隐藏分 {int(round(score))} · 近期样本少"
    elif seen_count > 0:
        evidence = f"遇到过 {seen_count} 次 · 样本不足"
    else:
        evidence = "近期对局样本不足"

    return {
        "tier": tier,
        "badge": badge,
        "tone": tone,
        "manualBadge": manual_badge,
        "stateScore": state_score,
        "games": n,
        "wins": wins,
        "winRate": win_rate,
        "recent5WR": r5_wr,
        "avgPerf": avg_perf,
        "avgKda": avg_kda,
        "avgDeathsPerMin": avg_dpm,
        "avgKP": avg_kp,
        "lowPerfRatio": low_perf_ratio,
        "streak": streak,
        "curChampGames": cur_champ_games,
        "curChampWins": cur_champ_wins,
        "evidence": evidence,
        "reasons": reasons,
    }


def analyze(ctx, core, max_games=SCOUT_GAMES, region="HN1", on_partial=None):
    """侦查当前对局：预组队 + 英雄使用记录 + 队友状态评估。

    返回 dict：
      status: ok / partial / local / unavailable / empty
      groups: [{side, puuids, names, size, shared, source}]
      premade: {puuid: group}
      usage: {puuid: [{championId, games, wins, last}]}
      risk: {puuid: {...}}
      fetched: {...}
    """
    my_list = (getattr(ctx, "my_slots", None) or getattr(ctx, "my_team", []) or [])
    puuids, seen = [], set()
    for team in (my_list, getattr(ctx, "their_team", []) or []):
        for p in team:
            pu = p.get("puuid")
            if pu and pu not in seen:
                seen.add(pu)
                puuids.append(pu)

    local_pairs = _local_pairs(puuids)
    out = {"status": "empty", "groups": [], "premade": {}, "usage": {},
           "intel": {}, "risk": {}, "alerts": [],
           "fetched": {"players_ok": 0, "players_fail": 0, "games": 0},
           "local_pairs": len(local_pairs)}
    if len(puuids) < 2:
        return out

    player_meta = {}
    for side, team in (("my", my_list),
                       ("their", getattr(ctx, "their_team", []) or [])):
        for p in team:
            pu = p.get("puuid")
            if pu:
                player_meta[pu] = {**p, "side": side}

    def _enrich_groups_and_alerts(groups, intel_map, games_dict):
        by_side = {"my": [], "their": []}
        for g in groups:
            by_side.setdefault(g["side"], []).append(g)
        for side_list in by_side.values():
            multi = len(side_list) >= 2
            for idx, g in enumerate(side_list):
                g["groupId"] = idx + 1
                g["colorIdx"] = idx % 4
                g["multiOnSide"] = multi

                # 组队共同场次胜率 + 成员近期总胜率
                m_set = set(g["puuids"])
                sh_games, sh_wins = 0, 0
                for gm in (games_dict or {}).values():
                    ps = gm.get("players") or {}
                    in_gm = [pu for pu in m_set if pu in ps]
                    if len(in_gm) >= 2:
                        teams = {ps[pu].get("team") for pu in in_gm if ps[pu].get("team") is not None}
                        if len(teams) == 1:
                            sh_games += 1
                            if any(ps[pu].get("win") for pu in in_gm):
                                sh_wins += 1
                comb_g = sum((intel_map.get(pu) or {}).get("games", 0) for pu in m_set)
                comb_w = sum((intel_map.get(pu) or {}).get("wins", 0) for pu in m_set)
                sh_wr = round(sh_wins * 100 / sh_games) if sh_games else None
                comb_wr = round(comb_w * 100 / comb_g) if comb_g else None
                g["winRate"] = sh_wr if sh_games >= 2 else comb_wr
                g["isWinrateTeam"] = bool(
                    g["size"] >= 2 and (
                        (sh_games >= 3 and (sh_wr or 0) >= 75)
                        or (comb_g >= 10 and (comb_wr or 0) >= 72)
                    )
                )
                emp_team, dmg_team = _detect_special_premade(g, games_dict)
                g["emperorTeam"] = emp_team
                g["damageTeam"] = dmg_team
                if emp_team and emp_team.get("emperorPuuid") in (intel_map or {}):
                    intel_map[emp_team["emperorPuuid"]]["isEmperor"] = True

        alerts = []
        for g in groups:
            heroes = [
                (player_meta.get(pu) or {}).get("heroName")
                or (player_meta.get(pu) or {}).get("name")
                or pu[:6]
                for pu in g["puuids"]
            ]
            lbl = premade_text(g)
            emp = g.get("emperorTeam")
            dmg = g.get("damageTeam")
            if emp:
                alerts.append({
                    "side": g["side"],
                    "level": "danger",
                    "kind": "emperor_team",
                    "text": f"👑疑似皇帝局/控温车（{lbl} · {emp['games']}场包揽人头" + (f" · {emp['leadSurrenders']}场控温投降" if emp["leadSurrenders"] else "") + "）",
                })
            if dmg:
                alerts.append({
                    "side": g["side"],
                    "level": "danger",
                    "kind": "damage_team",
                    "text": f"🧧疑似伤害/红包局（{lbl} · {dmg['fastSurrenders']}场8分速投" + (f" · 均伤{dmg['avgDpm']}/分" if dmg["avgDpm"] else "") + "）",
                })
            if g.get("isWinrateTeam"):
                alerts.append({
                    "side": g["side"],
                    "level": "danger",
                    "kind": "winrate_team",
                    "text": f"胜率车队（{lbl} {g['winRate']}%：{'、'.join(heroes)}）",
                })
            elif g["size"] >= 4 and not emp and not dmg:
                alerts.append({
                    "side": g["side"],
                    "level": "warn",
                    "kind": "big_premade",
                    "text": f"{lbl}开黑（{'、'.join(heroes)}）",
                })

        for pu, it in (intel_map or {}).items():
            pm = player_meta.get(pu) or {}
            side = pm.get("side") or "their"
            hero = pm.get("heroName") or pm.get("name") or pu[:6]
            fs = it.get("flashSwap")
            if fs:
                alerts.append({
                    "side": side,
                    "level": "danger" if it.get("isSuspectBooster") else "warn",
                    "kind": "flash_swap",
                    "text": f"{hero} {fs['label']}" + (" · 疑似代练" if it.get("isSuspectBooster") else ""),
                })
            elif (it.get("streak") or 0) >= 5:
                alerts.append({
                    "side": side,
                    "level": "warn",
                    "kind": "streak",
                    "text": f"{hero} {it['streak']}连胜",
                })

        kind_rank = {"emperor_team": 0, "damage_team": 1, "winrate_team": 2, "flash_swap": 3}
        alerts.sort(key=lambda a: (0 if a["side"] == "their" else 1, 0 if a["level"] == "danger" else 1, kind_rank.get(a.get("kind"), 9)))
        return alerts

    got = None
    try:
        got = core.find_lcu()
    except Exception:
        got = None

    if not got:
        groups = _build_groups(ctx, local_pairs, set())
        alerts = _enrich_groups_and_alerts(groups, {}, {})
        risk_map = {}
        for pu in puuids:
            pm = player_meta.get(pu) or {}
            risk_map[pu] = evaluate_teammate_risk(
                pu,
                cur_player=pm,
                recent_games=None,
                intel={},
                score=pm.get("score"),
                manual_tag=pm.get("_tag") or "",
                manual_note=pm.get("_note") or "",
                seen_count=pm.get("_seen") or 0,
            )
        out.update(status="local", groups=groups, alerts=alerts, risk=risk_map,
                   premade={pu: g for g in groups for pu in g["puuids"]})
        out["usage"] = _usage_from_log(puuids)
        return out

    port, token = got
    try:
        lobby = set(_lobby_members(core, port, token))
    except Exception:
        lobby = set()
    # 只保留当前对局里的人（房间可能还留着上一把的人）
    lobby &= set(puuids)

    # 优先走 SGP 批量拉取我方成员近期完整战绩（带 5 分钟短缓存 + 侦查专用快超时）
    # 拿到的对局含全 10 人数据，直接复用到 games 与 summaries，避免重复打 LCU！
    sgp_games_by_pu = {}
    sgp_details = {}
    sgp_summaries = {}
    my_puuids = [
        p.get("puuid")
        for p in my_list
        if isinstance(p, dict) and p.get("puuid")
    ]
    now_ts = time.time()
    to_fetch_sgp = []
    with _LOCK:
        for pu in my_puuids:
            ck = (str(region or "HN1").upper(), pu)
            hit = _SGP_SCOUT_CACHE.get(ck)
            if hit and (now_ts - hit[0]) < _SGP_SCOUT_TTL:
                sgp_games_by_pu[pu] = hit[1]
            else:
                to_fetch_sgp.append(pu)

    if to_fetch_sgp:
        try:
            import history_store as _hs_mod
            hs_inst = _hs_mod.get() if hasattr(_hs_mod, "get") else _hs_mod.HistoryStore()

            def _fetch_sgp_one(pu):
                try:
                    raw_list = _hs_mod.HistoryStore._fetch_sgp_games(
                        core, port, token, pu, max(12, int(max_games)), region,
                        timeout=3.5, max_retries=1,
                    )
                except TypeError:
                    raw_list = _hs_mod.HistoryStore._fetch_sgp_games(
                        core, port, token, pu, max(12, int(max_games)), region
                    )
                if raw_list is None:
                    return None
                normed = []
                for rg in raw_list:
                    ng = hs_inst._norm_sgp_game(rg)
                    if ng:
                        normed.append(ng)
                return normed

            with ThreadPoolExecutor(max_workers=min(5, len(to_fetch_sgp))) as ex:
                futs = {ex.submit(_fetch_sgp_one, pu): pu for pu in to_fetch_sgp}
                for fut in as_completed(futs):
                    pu = futs[fut]
                    try:
                        res = fut.result()
                        if res is not None:
                            sgp_games_by_pu[pu] = res
                            with _LOCK:
                                _SGP_SCOUT_CACHE[(str(region or "HN1").upper(), pu)] = (time.time(), res)
                                if len(_SGP_SCOUT_CACHE) > 200:
                                    oldest = sorted(_SGP_SCOUT_CACHE.items(), key=lambda kv: kv[1][0])[:80]
                                    for ok_k, _ in oldest:
                                        _SGP_SCOUT_CACHE.pop(ok_k, None)
                    except Exception:
                        pass
        except Exception:
            pass

    # 把 SGP 已拉到的对局直接归一化进 sgp_details / sgp_summaries
    for pu, normed in sgp_games_by_pu.items():
        if not normed:
            continue
        srows = _sgp_games_to_summary(pu, normed, limit=max_games)
        if srows:
            sgp_summaries[pu] = srows
        for ng in normed:
            gid = ng.get("gameId")
            if gid is None:
                continue
            try:
                gid_key = int(gid) if str(gid).isdigit() else gid
            except Exception:
                gid_key = gid
            if gid_key not in sgp_details:
                det = _sgp_game_to_detail(ng)
                if det:
                    sgp_details[gid_key] = det

    # 预计算我方得分均值，用于渐进回调
    my_scores = [
        float(p["score"])
        for p in (getattr(ctx, "my_team", []) or [])
        if isinstance(p, dict) and isinstance(p.get("score"), (int, float))
    ]
    team_avg_score = (sum(my_scores) / len(my_scores)) if my_scores else None

    # 阶段 1 一旦完成，立刻通过 on_partial 把我方队友画像推给选人叠加层（无需等待敌方与 LCU 详情）
    if callable(on_partial) and sgp_games_by_pu:
        try:
            p_intel, p_risk = {}, {}
            for pu in puuids:
                pm = player_meta.get(pu) or {}
                src = sgp_games_by_pu.get(pu)
                it = _analyze_player_intel(pu, pm, sgp_summaries.get(pu), sgp_details) if src else {}
                rk = evaluate_teammate_risk(
                    pu,
                    cur_player=pm,
                    recent_games=src,
                    intel=it,
                    score=pm.get("score"),
                    team_avg_score=team_avg_score,
                    manual_tag=pm.get("_tag") or "",
                    manual_note=pm.get("_note") or "",
                    seen_count=pm.get("_seen") or 0,
                )
                it["risk"] = rk
                p_intel[pu] = it
                p_risk[pu] = rk
            p_groups = _build_groups(ctx, local_pairs, lobby)
            p_out = dict(out)
            p_out.update(
                status="partial",
                groups=p_groups,
                premade={pu: g for g in p_groups for pu in g["puuids"]},
                intel=p_intel,
                risk=p_risk,
                fetched={"players_ok": len(sgp_summaries), "players_fail": 0,
                         "games": len(sgp_details), "game_ids": len(sgp_details),
                         "sgp_ok": len(sgp_games_by_pu)},
            )
            on_partial(p_out)
        except Exception:
            pass

    # 只对 SGP 未覆盖到的玩家（通常是敌方 5 人 + SGP 失败的队友）拉 LCU /matches
    summaries = dict(sgp_summaries)
    ok = len(sgp_summaries)
    fail = 0
    lcu_list_targets = [pu for pu in puuids if pu not in sgp_summaries]
    if lcu_list_targets:
        try:
            with ThreadPoolExecutor(max_workers=min(6, len(lcu_list_targets))) as ex:
                futs = {ex.submit(_match_list, core, port, token, pu, max_games): pu
                        for pu in lcu_list_targets}
                for fut in as_completed(futs):
                    pu = futs[fut]
                    try:
                        rows = fut.result()
                    except Exception:
                        rows = None
                    if rows is None:
                        fail += 1
                    else:
                        summaries[pu] = rows
                        ok += 1
        except Exception:
            fail = len(puuids) - ok

    gids = {}
    for rows in summaries.values():
        for g in rows:
            gid = g["gameId"]
            if gid not in gids or (g.get("ts") or 0) > (gids[gid].get("ts") or 0):
                gids[gid] = g
    ordered = sorted(gids.values(), key=lambda g: g.get("ts") or 0,
                     reverse=True)[:MAX_DETAIL_GAMES]

    # 复用 SGP 对局详情，仅对缺失的 gid 拉取 LCU /games/{gid}；批量结束后只写盘一次！
    games = dict(sgp_details)
    missing_gids = [
        g["gameId"] for g in ordered
        if g["gameId"] not in games and str(g["gameId"]) not in games
    ]
    cache_dirty = False
    if missing_gids:
        try:
            with ThreadPoolExecutor(max_workers=min(8, len(missing_gids))) as ex:
                futs = {ex.submit(_game_detail, core, port, token, gid, False): gid
                        for gid in missing_gids}
                for fut in as_completed(futs):
                    try:
                        d, dirty = fut.result()
                    except Exception:
                        d, dirty = None, False
                    if d:
                        games[futs[fut]] = d
                    if dirty:
                        cache_dirty = True
        except Exception:
            pass
    if cache_dirty:
        _flush_cache()

    hist_pairs = {}
    for game in games.values():
        ps = game.get("players") or {}
        here = [pu for pu in puuids if pu in ps]
        for a, b in combinations(sorted(here), 2):
            if ps[a].get("team") is not None and ps[a].get("team") == ps[b].get("team"):
                hist_pairs[(a, b)] = hist_pairs.get((a, b), 0) + 1

    pair_shared = {}
    for k in set(hist_pairs) | set(local_pairs):
        pair_shared[k] = max(hist_pairs.get(k, 0), local_pairs.get(k, 0))

    groups = _build_groups(ctx, pair_shared, lobby)
    usage = _usage_from_games(puuids, games)
    if not any(usage.values()):
        usage = _usage_from_log(puuids)

    intel_map = {}
    risk_map = {}
    for pu in puuids:
        it = _analyze_player_intel(pu, player_meta.get(pu), summaries.get(pu), games)
        pm = player_meta.get(pu) or {}
        # 优先使用 SGP 完整对局数据，缺失时退回 LCU 详情与摘要
        src_games = sgp_games_by_pu.get(pu)
        if not src_games:
            lcu_list = []
            for row in (summaries.get(pu) or []):
                gid = row.get("gameId")
                if gid in games:
                    lcu_list.append(games[gid])
                else:
                    lcu_list.append(row)
            src_games = lcu_list
        rk = evaluate_teammate_risk(
            pu,
            cur_player=pm,
            recent_games=src_games,
            intel=it,
            score=pm.get("score"),
            team_avg_score=team_avg_score,
            manual_tag=pm.get("_tag") or "",
            manual_note=pm.get("_note") or "",
            seen_count=pm.get("_seen") or 0,
        )
        it["risk"] = rk
        intel_map[pu] = it
        risk_map[pu] = rk

    alerts = _enrich_groups_and_alerts(groups, intel_map, games)

    if ok == 0 and not sgp_games_by_pu:
        status = "local" if groups else "unavailable"
    elif fail or len(games) == 0:
        status = "partial"
    else:
        status = "ok"

    out.update(status=status, groups=groups,
               premade={pu: g for g in groups for pu in g["puuids"]},
               usage=usage, intel=intel_map, risk=risk_map, alerts=alerts,
               fetched={"players_ok": ok, "players_fail": fail,
                        "games": len(games), "game_ids": len(ordered),
                        "sgp_ok": len(sgp_games_by_pu)})
    return out


def _usage_from_log(puuids, limit=5):
    out = {}
    for pu in puuids:
        prof = profile(pu)
        rows = []
        for c in prof["champions"][:limit]:
            rows.append({"championId": c["championId"], "games": c["games"],
                         "wins": None, "last": c["last"]})
        out[pu] = rows
    return out


def premade_text(group):
    if not group:
        return ""
    n = group.get("size") or 0
    labels = {2: "双排", 3: "三排", 4: "四排", 5: "五排"}
    base = labels.get(n, "%d人队" % n)
    if group.get("multiOnSide"):
        circ = ("①", "②", "③", "④")
        gid = int(group.get("groupId") or 1)
        return base + circ[(gid - 1) % len(circ)]
    return base
