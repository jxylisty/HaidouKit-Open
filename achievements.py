#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
achievements.py —— 多模式个人英雄成就墙（斗魂竞技场第一名 / 大乱斗 S- / 本地本命与克星统计）
"""

import json
import os
import tempfile
import threading
import time

try:
    import paths as _paths
    _STATE_DIR = _paths.ensure_dir(_paths.STATE_DIR)
except Exception:
    _STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")

CACHE_PATH = os.path.join(_STATE_DIR, "achievements_cache.json")

TRACKED_CHALLENGES = (
    "602002",  # 万变不离其宗：斗魂竞技场不同英雄夺得第一名
    "602001",  # 竞技场英雄海：斗魂竞技场不同英雄对局
    "101301",  # 全随机全英雄：大乱斗不同英雄 S- 及以上
    "401106",  # 全英雄能手：不同英雄首胜
    "101106",  # 极地五杀
    "101307",  # 乱斗狂人（胜场）
    "101302",  # 极地无瑕（S及以上）
    "101103",  # 极地传说（超神）
    "601001",  # 出类拔萃（斗魂输出第一）
    "601003",  # 好事成双（斗魂双杀）
    "601005",  # 以寡翻众
)

_LOCK = threading.RLock()
_MEM_CACHE = None


def _load_cache_locked():
    global _MEM_CACHE
    if _MEM_CACHE is not None:
        return _MEM_CACHE
    if not os.path.isfile(CACHE_PATH):
        _MEM_CACHE = {"byPuuid": {}}
        return _MEM_CACHE
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if isinstance(obj, dict) and isinstance(obj.get("byPuuid"), dict):
            _MEM_CACHE = obj
            return _MEM_CACHE
    except Exception:
        pass
    _MEM_CACHE = {"byPuuid": {}}
    return _MEM_CACHE


def _save_cache_locked(obj):
    global _MEM_CACHE
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".ach_", suffix=".tmp", dir=os.path.dirname(CACHE_PATH))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp_path, CACHE_PATH)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise
    _MEM_CACHE = obj


def _extract_challenges(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for cid in TRACKED_CHALLENGES:
        entry = raw.get(cid)
        if not isinstance(entry, dict):
            continue
        ids = []
        for x in (entry.get("completedIds") or []):
            try:
                ids.append(int(x))
            except (TypeError, ValueError):
                continue
        out[cid] = {
            "name": str(entry.get("name") or ""),
            "level": str(entry.get("currentLevel") or "NONE"),
            "value": float(entry.get("currentValue") or 0.0),
            "completedIds": ids,
        }
    return out


def sync_from_lcu(core, puuid=None):
    """从运行中的 LCU 同步当前账号的挑战成就进度，并写入本地缓存。"""
    if core is None:
        return None
    found = core.find_lcu()
    if not found:
        return None
    port, token = found
    if not puuid:
        me = core.lcu_get(port, token, "/lol-summoner/v1/current-summoner")
        if isinstance(me, dict):
            puuid = me.get("puuid") or ""
    if not puuid:
        return None

    raw = core.lcu_get(port, token, "/lol-challenges/v1/challenges/local-player")
    if not isinstance(raw, dict) or not raw:
        return None
    parsed = _extract_challenges(raw)
    if not parsed:
        return None

    rec = {"syncedAt": time.time(), "challenges": parsed}
    with _LOCK:
        cache = _load_cache_locked()
        by_puuid = dict(cache.get("byPuuid") or {})
        by_puuid[puuid] = rec
        _save_cache_locked({"byPuuid": by_puuid})
    return {"puuid": puuid, **rec}


def _get_cached_record(puuid=None):
    with _LOCK:
        cache = _load_cache_locked()
        by_puuid = cache.get("byPuuid") or {}
        if puuid and puuid in by_puuid:
            return puuid, by_puuid[puuid]
        if not puuid and by_puuid:
            first_k = next(iter(by_puuid))
            return first_k, by_puuid[first_k]
    return puuid or "", None


def _match_mode(game, mode):
    qid = game.get("queueId")
    gmode = str(game.get("gameMode") or "").upper()
    if mode == "arena":
        return qid in (1700, 1750) or gmode == "CHERRY"
    if mode == "hex_aram":
        return qid == 2400 or gmode == "KIWI"
    if mode == "aram":
        return qid == 450 or (gmode == "ARAM" and qid != 2400)
    return True


def _aggregate_local_history(hs_store, puuid, mode):
    per_hero = {}
    enemy_hero = {}
    if not hs_store or not puuid:
        return per_hero, [], []
    games = ((getattr(hs_store, "data", None) or {}).get("games") or {}).values()

    for g in games:
        if not isinstance(g, dict) or g.get("isRemake"):
            continue
        if not _match_mode(g, mode):
            continue
        parts = g.get("participants") or []
        me = next((p for p in parts if isinstance(p, dict) and p.get("puuid") == puuid), None)
        if not me:
            continue
        try:
            my_cid = int(me.get("championId") or 0)
        except (TypeError, ValueError):
            my_cid = 0
        if my_cid <= 0:
            continue

        won = bool(me.get("win"))
        k = int(me.get("kills") or 0)
        d = int(me.get("deaths") or 0)
        a = int(me.get("assists") or 0)

        h = per_hero.setdefault(my_cid, {"games": 0, "wins": 0, "kills": 0, "deaths": 0, "assists": 0})
        h["games"] += 1
        if won:
            h["wins"] += 1
        h["kills"] += k
        h["deaths"] += d
        h["assists"] += a

        my_team = me.get("teamId")
        seen_enemy = set()
        for op in parts:
            if not isinstance(op, dict) or op.get("teamId") == my_team:
                continue
            try:
                ecid = int(op.get("championId") or 0)
            except (TypeError, ValueError):
                ecid = 0
            if ecid <= 0 or ecid in seen_enemy:
                continue
            seen_enemy.add(ecid)
            eh = enemy_hero.setdefault(ecid, {"games": 0, "wins": 0})
            eh["games"] += 1
            if won:
                eh["wins"] += 1

    for cid, h in per_hero.items():
        g_cnt = h["games"]
        h["winRate"] = round(h["wins"] / g_cnt * 100.0, 1) if g_cnt else 0.0
        h["kda"] = round((h["kills"] + h["assists"]) / max(1, h["deaths"]), 2)

    best_candidates = [
        {"id": cid, **h} for cid, h in per_hero.items() if h["games"] >= 2
    ]
    if len(best_candidates) < 3:
        best_candidates = [{"id": cid, **h} for cid, h in per_hero.items() if h["games"] >= 1]
    best_candidates.sort(key=lambda x: (-x["winRate"], -x["games"], -x["kda"]))

    nemesis_candidates = [
        {
            "id": cid,
            "games": eh["games"],
            "wins": eh["wins"],
            "winRate": round(eh["wins"] / eh["games"] * 100.0, 1),
        }
        for cid, eh in enemy_hero.items()
        if eh["games"] >= 2
    ]
    nemesis_candidates.sort(key=lambda x: (x["winRate"], -x["games"]))

    return per_hero, best_candidates[:5], nemesis_candidates[:5]


def build_wall(assets_mod, hs_store, puuid=None, mode="arena", core=None, force_sync=False):
    """构建指定模式的个人英雄成就墙、里程碑与本命/克星统计。"""
    norm_mode = mode if mode in ("arena", "aram", "hex_aram") else "arena"
    lcu_online = False

    resolved_puuid, cached = _get_cached_record(puuid)
    if force_sync or cached is None:
        try:
            synced = sync_from_lcu(core, puuid=resolved_puuid or puuid)
            if synced:
                resolved_puuid = synced["puuid"]
                cached = synced
                lcu_online = True
        except Exception:
            pass
    elif core is not None:
        try:
            lcu_online = bool(core.find_lcu())
        except Exception:
            lcu_online = False

    challenges = (cached or {}).get("challenges") or {}
    synced_at = (cached or {}).get("syncedAt")

    arena_first = set((challenges.get("602002") or {}).get("completedIds") or [])
    arena_played = set((challenges.get("602001") or {}).get("completedIds") or [])
    aram_s = set((challenges.get("101301") or {}).get("completedIds") or [])

    per_hero, best_list, nemesis_list = _aggregate_local_history(hs_store, resolved_puuid, norm_mode)

    champ_rows = []
    gold_cnt = 0
    silver_cnt = 0
    none_cnt = 0

    champ_map = {}
    for c in (getattr(assets_mod, "champion_list", None) or []):
        try:
            cid = int(c.get("id"))
        except (TypeError, ValueError):
            continue
        if cid <= 0:
            continue
        champ_map[cid] = c
        st = per_hero.get(cid) or {}
        lg = int(st.get("games") or 0)
        lw = int(st.get("wins") or 0)

        if norm_mode == "arena":
            if cid in arena_first:
                status = "gold"
            elif cid in arena_played or lg > 0:
                status = "silver"
            else:
                status = "none"
        else:  # aram (纯450) & hex_aram (纯2400) 严格按 SGP/本地对应队列分开
            if lw > 0:
                status = "gold"
            elif lg > 0:
                status = "silver"
            else:
                status = "none"

        if status == "gold":
            gold_cnt += 1
        elif status == "silver":
            silver_cnt += 1
        else:
            none_cnt += 1

        champ_rows.append({
            "id": cid,
            "name": c.get("name") or str(cid),
            "title": c.get("title") or "",
            "alias": c.get("alias") or "",
            "roles": c.get("roles") or [],
            "status": status,
            "localGames": lg,
            "localWins": lw,
            "localWinRate": st.get("winRate"),
            "localKda": st.get("kda"),
        })

    status_rank = {"gold": 0, "silver": 1, "none": 2}
    champ_rows.sort(key=lambda x: (status_rank[x["status"]], -x["localGames"], x["id"]))

    def _enrich_insight(items):
        out = []
        for it in items:
            c = champ_map.get(it["id"]) or {}
            out.append({
                **it,
                "name": c.get("name") or str(it["id"]),
                "title": c.get("title") or "",
            })
        return out

    total = len(champ_rows)
    pct = round(gold_cnt / total * 100.0, 1) if total else 0.0

    def _val(ch_id):
        v = (challenges.get(ch_id) or {}).get("value")
        return int(round(v)) if isinstance(v, (int, float)) else 0

    if norm_mode == "arena":
        milestones = [
            {"label": "第一名英雄", "value": f"{gold_cnt}/{total}"},
            {"label": "已玩过英雄", "value": f"{len(arena_played)}/{total}"},
            {"label": "输出第一", "value": _val("601001")},
            {"label": "双杀次数", "value": _val("601003")},
            {"label": "以寡翻众", "value": _val("601005")},
        ]
    elif norm_mode == "aram":
        local_games_total = sum(h["games"] for h in per_hero.values())
        local_wins_total = sum(h["wins"] for h in per_hero.values())
        milestones = [
            {"label": "极地首胜英雄", "value": f"{gold_cnt}/{total}"},
            {"label": "极地记录场次", "value": local_games_total},
            {"label": "极地胜率", "value": f"{round(local_wins_total / local_games_total * 100.0, 1)}%" if local_games_total else "—"},
            {"label": "官方乱斗混计 S-", "value": f"{len(aram_s)}/{total}"},
        ]
    else:
        local_games_total = sum(h["games"] for h in per_hero.values())
        local_wins_total = sum(h["wins"] for h in per_hero.values())
        milestones = [
            {"label": "海斗首胜英雄", "value": f"{gold_cnt}/{total}"},
            {"label": "海斗记录场次", "value": local_games_total},
            {"label": "海斗胜率", "value": f"{round(local_wins_total / local_games_total * 100.0, 1)}%" if local_games_total else "—"},
            {"label": "官方乱斗混计 S-", "value": f"{len(aram_s)}/{total}"},
        ]

    return {
        "ok": True,
        "mode": norm_mode,
        "puuid": resolved_puuid,
        "summary": {
            "total": total,
            "goldCount": gold_cnt,
            "silverCount": silver_cnt,
            "noneCount": none_cnt,
            "pct": pct,
            "syncedAt": synced_at,
            "lcuOnline": lcu_online,
            "hasChallenges": bool(challenges),
            "milestones": milestones,
        },
        "champions": champ_rows,
        "bestChampions": _enrich_insight(best_list),
        "nemesisChampions": _enrich_insight(nemesis_list),
    }


def badge_for(champion_id, mode, puuid=None):
    """选人阶段快速角标提示（仅读本地缓存，零 I/O 阻塞）。"""
    try:
        cid = int(champion_id)
    except (TypeError, ValueError):
        return None
    if cid <= 0:
        return None
    _, cached = _get_cached_record(puuid)
    if not cached:
        return None
    challenges = cached.get("challenges") or {}
    m = (mode or "").strip().lower()
    if m in ("ar", "arena", "cherry"):
        c = challenges.get("602002")
        if c and cid not in set(c.get("completedIds") or []):
            return {"text": "☆未吃鸡", "tip": "斗魂竞技场尚未用该英雄夺得第一名"}
    elif m in ("aram", "kiwi", "hex_aram"):
        c = challenges.get("101301")
        if c and cid not in set(c.get("completedIds") or []):
            return {"text": "☆待S-", "tip": "极地大乱斗尚未用该英雄拿到 S- 及以上评级"}
    return None


def get_hero_matches(assets_mod, hs_store, champion_id, puuid=None, mode="arena", as_enemy=False, asset_url_fn=None):
    """查询本账号在指定模式下使用（或对位）某英雄的全部本地对局记录。"""
    def _u(local_p):
        return asset_url_fn(local_p) if (asset_url_fn and local_p) else ""

    try:
        target_cid = int(champion_id)
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效英雄 ID"}

    resolved_puuid = puuid or ((getattr(hs_store, "data", None) or {}).get("selfPuuid") or "")
    norm_mode = mode if mode in ("arena", "aram", "hex_aram", "all") else "arena"

    c_meta_raw = assets_mod.champion(target_cid) if (assets_mod and hasattr(assets_mod, "champion")) else None
    c_meta = c_meta_raw if isinstance(c_meta_raw, dict) else {}
    h_name_fn = getattr(assets_mod, "hero_name", None) if assets_mod else None
    h_icon_fn = getattr(assets_mod, "hero_icon", None) if assets_mod else None
    i_icon_fn = getattr(assets_mod, "item_icon", None) if assets_mod else None
    a_info_fn = getattr(assets_mod, "augment", None) if assets_mod else None
    a_icon_fn = getattr(assets_mod, "augment_icon", None) if assets_mod else None
    hero_info = {
        "id": target_cid,
        "name": c_meta.get("name") or (h_name_fn(target_cid) if callable(h_name_fn) else "") or str(target_cid),
        "title": c_meta.get("title") or "",
        "alias": c_meta.get("alias") or "",
        "iconUrl": _u(h_icon_fn(target_cid)) if callable(h_icon_fn) else "",
    }

    games = ((getattr(hs_store, "data", None) or {}).get("games") or {}).values()
    matched = []
    wins = k_sum = d_sum = a_sum = dmg_sum = first_places = 0

    for g in games:
        if not isinstance(g, dict) or g.get("isRemake"):
            continue
        if norm_mode != "all" and not _match_mode(g, norm_mode):
            continue
        parts = g.get("participants") or []
        me = next((p for p in parts if isinstance(p, dict) and p.get("puuid") == resolved_puuid), None)
        if not me:
            continue

        if as_enemy:
            my_tid = me.get("teamId")
            has_enemy = any(
                isinstance(op, dict) and op.get("teamId") != my_tid and int(op.get("championId") or 0) == target_cid
                for op in parts
            )
            if not has_enemy:
                continue
        else:
            if int(me.get("championId") or 0) != target_cid:
                continue

        won = bool(me.get("win"))
        k = int(me.get("kills") or 0)
        d = int(me.get("deaths") or 0)
        a = int(me.get("assists") or 0)
        dmg = int(me.get("damage") or 0)
        pl = me.get("subteamPlacement")

        if won:
            wins += 1
        if pl == 1:
            first_places += 1
        k_sum += k
        d_sum += d
        a_sum += a
        dmg_sum += dmg

        my_cid = int(me.get("championId") or 0)
        my_meta_raw = assets_mod.champion(my_cid) if (assets_mod and my_cid and hasattr(assets_mod, "champion")) else None
        my_meta = my_meta_raw if isinstance(my_meta_raw, dict) else {}
        augs_out = []
        for aid in (me.get("augments") or []):
            if not aid:
                continue
            ag_raw = a_info_fn(aid) if callable(a_info_fn) else None
            ag = ag_raw if isinstance(ag_raw, dict) else {}
            ic = (_u(a_icon_fn(aid)) if callable(a_icon_fn) else "") or (ag.get("iconUrl") or "")
            augs_out.append({
                "id": aid,
                "name": ag.get("name") or f"旧版符文 #{aid}",
                "iconUrl": ic,
            })

        matched.append({
            "gameId": str(g.get("gameId") or ""),
            "gameCreation": g.get("gameCreation") or 0,
            "durationSeconds": g.get("durationSeconds") or 0,
            "queueId": g.get("queueId"),
            "queueName": g.get("queueName") or "未知模式",
            "win": won,
            "subteamPlacement": pl,
            "myChampId": my_cid,
            "myChampName": my_meta.get("title") or my_meta.get("name") or me.get("championName") or str(my_cid),
            "myChampIconUrl": _u(h_icon_fn(my_cid)) if (callable(h_icon_fn) and my_cid) else "",
            "kills": k,
            "deaths": d,
            "assists": a,
            "kda": round((k + a) / max(1, d), 2),
            "damage": dmg,
            "items": [
                {"id": iid, "iconUrl": _u(i_icon_fn(iid)) if (callable(i_icon_fn) and iid) else ""}
                for iid in (me.get("items") or []) if iid
            ],
            "augments": augs_out,
        })

    matched.sort(key=lambda x: -(x.get("gameCreation") or 0))
    n = len(matched)
    return {
        "ok": True,
        "mode": norm_mode,
        "asEnemy": bool(as_enemy),
        "puuid": resolved_puuid,
        "hero": hero_info,
        "summary": {
            "games": n,
            "wins": wins,
            "losses": n - wins,
            "winRate": round(wins * 100.0 / max(1, n), 1) if n else 0.0,
            "avgKda": round((k_sum + a_sum) / max(1, d_sum), 2) if n else 0.0,
            "avgDamage": round(dmg_sum / max(1, n)) if n else 0,
            "firstPlaces": first_places,
        },
        "matches": matched,
    }
