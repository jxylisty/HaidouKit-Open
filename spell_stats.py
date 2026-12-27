#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
spell_stats.py —— 召唤师技能胜率读取与推荐引擎（支持大乱斗与召唤师峡谷）

数据优先级：
1. 本地 data/hero_spell_stats.json（由 sync_spell_stats.py 同步，支持 mtime 热重载）
2. 本地 match_history_cache.json 历史对局聚合统计
3. LCU 官方推荐 /lol-perks/v1/recommended-pages（仅作组合参考，不虚标胜率）
4. 英雄定位规则兜底
"""
import json
import os
import threading

try:
    import paths as _paths
except ImportError:
    _paths = None

try:
    import lcu_tools as _lcu_tools
except ImportError:
    _lcu_tools = None

HERE = _paths.APP_ROOT if _paths is not None else os.path.dirname(os.path.abspath(__file__))
DEFAULT_STATS_PATH = (
    os.path.join(_paths.DATA_DIR, "hero_spell_stats.json")
    if _paths is not None
    else os.path.join(HERE, "data", "hero_spell_stats.json")
)
DEFAULT_HISTORY_CACHE = os.path.join(HERE, "match_history_cache.json")

SPELL_NAMES = {
    1: "净化",
    3: "虚弱",
    4: "闪现",
    6: "疾跑",
    7: "治疗",
    11: "惩戒",
    12: "传送",
    13: "清晰术",
    14: "点燃",
    21: "屏障",
    32: "雪球",
}
if _lcu_tools is not None and isinstance(getattr(_lcu_tools, "SPELL_NAMES", None), dict):
    for _k, _v in _lcu_tools.SPELL_NAMES.items():
        SPELL_NAMES.setdefault(int(_k), str(_v))

_LANE_MAP = {
    "top": "top",
    "jungle": "jungle",
    "middle": "mid",
    "mid": "mid",
    "bottom": "adc",
    "adc": "adc",
    "utility": "support",
    "support": "support",
}

LANE_CN = {
    "top": "上单",
    "jungle": "打野",
    "mid": "中单",
    "adc": "下路",
    "support": "辅助",
}

_LOCK = threading.RLock()
_CACHE = {"path": None, "mtime": None, "data": None}
_HIST_CACHE = {"path": None, "mtime": None, "index": {}}


def spell_name(sid):
    try:
        return SPELL_NAMES.get(int(sid), str(sid))
    except (TypeError, ValueError):
        return str(sid or "")


def format_spell_pair(ids):
    if not isinstance(ids, (list, tuple)) or len(ids) < 2:
        return ""
    s1, s2 = int(ids[0]), int(ids[1])
    # 展示时闪现放前面更符合中文习惯
    if s2 == 4 and s1 != 4:
        s1, s2 = s2, s1
    return f"{spell_name(s1)}+{spell_name(s2)}"


def map_position_to_lane(position):
    if not position:
        return None
    return _LANE_MAP.get(str(position).strip().lower())


def mode_from_queue(queue_id, queue_name="", bench_enabled=False, allow_subset_picks=False, game_mode="", map_id=None):
    try:
        qid = int(queue_id) if queue_id is not None else None
    except (TypeError, ValueError):
        qid = None
    gm = str(game_mode or "").strip().upper()
    if (
        qid in (450, 2400, 3270)
        or bench_enabled
        or allow_subset_picks
        or gm in ("ARAM", "KIWI")
        or map_id == 12
        or "乱斗" in str(queue_name or "")
    ):
        return "aram"
    return "sr"


def _load_stats(stats_path=None):
    path = stats_path or DEFAULT_STATS_PATH
    with _LOCK:
        try:
            mt = os.path.getmtime(path) if os.path.exists(path) else None
        except OSError:
            mt = None
        if _CACHE["path"] == path and _CACHE["mtime"] == mt and _CACHE["data"] is not None:
            return _CACHE["data"]
        data = {}
        if mt is not None:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    data = raw
            except Exception:
                data = {}
        _CACHE["path"] = path
        _CACHE["mtime"] = mt
        _CACHE["data"] = data
        return data


def _resolve_sr_lane_entry(hero_sr, position=None):
    if not isinstance(hero_sr, dict):
        return None, None
    lanes = hero_sr.get("lanes") or {}
    if not isinstance(lanes, dict) or not lanes:
        return None, None
    mapped = map_position_to_lane(position)
    if mapped and mapped in lanes:
        return mapped, lanes[mapped]
    dl = hero_sr.get("defaultLane")
    if dl and dl in lanes:
        return dl, lanes[dl]
    first_lane = next(iter(lanes))
    return first_lane, lanes[first_lane]


def hero_win_rate(champion_id, mode="aram", position=None, stats_path=None):
    if not champion_id:
        return None
    data = _load_stats(stats_path=stats_path)
    key = str(int(champion_id))
    if mode == "aram":
        entry = (data.get("aram") or {}).get(key) or {}
        wr = entry.get("winRate")
    else:
        hero_sr = (data.get("sr") or {}).get(key)
        _lane, entry = _resolve_sr_lane_entry(hero_sr, position=position)
        wr = (entry or {}).get("winRate")
    try:
        v = float(wr)
        if 0.05 <= v <= 0.95:
            return round(v * 100.0, 1)
    except (TypeError, ValueError):
        pass
    return None


def hero_tier(champion_id, mode="aram", position=None, stats_path=None):
    """从 OP.GG 统计库读取英雄梯度 ('T0'..'T5')，无数据时返回 ''。"""
    if not champion_id:
        return ""
    data = _load_stats(stats_path=stats_path)
    key = str(int(champion_id))
    if mode == "aram":
        entry = (data.get("aram") or {}).get(key) or {}
    else:
        hero_sr = (data.get("sr") or {}).get(key)
        _lane, entry = _resolve_sr_lane_entry(hero_sr, position=position)
    t = (entry or {}).get("tier")
    try:
        ti = int(t)
        if 0 <= ti <= 5:
            return f"T{ti}"
    except (TypeError, ValueError):
        pass
    return ""


def _local_history_index(history_path=None):
    """按 (path, mtime) 缓存 match_history_cache.json 的双招聚合索引，避免反复解析数 MB JSON。"""
    path = history_path or DEFAULT_HISTORY_CACHE
    if not path or not os.path.exists(path):
        return {}
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return {}
    with _LOCK:
        if _HIST_CACHE["path"] == path and _HIST_CACHE["mtime"] == mt:
            return _HIST_CACHE["index"]
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {}
    games = (raw or {}).get("games") if isinstance(raw, dict) else None
    if not isinstance(games, dict):
        return {}

    agg = {}
    for g in games.values():
        if not isinstance(g, dict) or g.get("isRemake"):
            continue
        gmode = mode_from_queue(g.get("queueId"), g.get("queueName") or "")
        for p in (g.get("participants") or []):
            if not isinstance(p, dict):
                continue
            cid_raw = p.get("championId")
            s1, s2 = p.get("spell1Id"), p.get("spell2Id")
            win = p.get("win")
            if not (cid_raw and s1 and s2 and isinstance(win, bool)):
                continue
            try:
                key = (gmode, int(cid_raw))
                pair = tuple(sorted((int(s1), int(s2))))
            except (TypeError, ValueError):
                continue
            bucket = agg.setdefault(key, {"tot_g": 0, "tot_w": 0, "combos": {}})
            rec = bucket["combos"].setdefault(pair, {"ids": list(pair), "win": 0, "play": 0})
            rec["play"] += 1
            bucket["tot_g"] += 1
            if win:
                rec["win"] += 1
                bucket["tot_w"] += 1

    index = {}
    for key, bucket in agg.items():
        tot_g = bucket["tot_g"]
        if tot_g < 3:
            continue
        prior = bucket["tot_w"] / tot_g
        out = []
        for rec in bucket["combos"].values():
            play = rec["play"]
            out.append({
                "ids": rec["ids"],
                "win": rec["win"],
                "play": play,
                "winRate": round(rec["win"] / play, 4),
                "pickRate": round(play / tot_g, 4),
            })
        out.sort(key=lambda x: (-x["play"], -x["winRate"]))
        index[key] = (out, prior)

    with _LOCK:
        _HIST_CACHE["path"] = path
        _HIST_CACHE["mtime"] = mt
        _HIST_CACHE["index"] = index
    return index


def _local_history_spells(champion_id, mode="aram", history_path=None):
    if not champion_id:
        return [], None
    try:
        cid = int(champion_id)
    except (TypeError, ValueError):
        return [], None
    idx = _local_history_index(history_path=history_path)
    return idx.get((mode, cid), ([], None))


def _select_best_and_alt(combos, prior=0.50):
    if not combos:
        return None, None
    prior = max(0.30, min(0.70, float(prior or 0.50)))
    enriched = []
    for c in combos:
        play = int(c.get("play") or 0)
        win = int(c.get("win") or 0)
        pr = float(c.get("pickRate") or 0.0)
        if play <= 0:
            continue
        raw_wr = float(c.get("winRate") if c.get("winRate") is not None else (win / play))
        smooth = (win + 25.0 * prior) / (play + 25.0)
        enriched.append({
            "ids": [int(c["ids"][0]), int(c["ids"][1])],
            "key": tuple(sorted((int(c["ids"][0]), int(c["ids"][1])))),
            "winRate": round(raw_wr * 100.0, 1),
            "smoothWR": smooth,
            "pickRate": round(pr * 100.0, 1),
            "games": play,
            "label": format_spell_pair(c["ids"]),
        })
    if not enriched:
        return None, None

    viable = [x for x in enriched if x["pickRate"] >= 8.0 and x["games"] >= 15]
    if not viable:
        viable = [x for x in enriched if x["pickRate"] >= 3.0 or x["games"] >= 20]
    if not viable:
        viable = enriched

    viable.sort(key=lambda x: (-x["smoothWR"], -x["pickRate"], -x["games"]))
    top = viable[0]

    alt = None
    others = [x for x in enriched if x["key"] != top["key"] and (x["pickRate"] >= 3.0 or x["games"] >= 15)]
    others.sort(key=lambda x: (-x["pickRate"], -x["smoothWR"]))
    if others:
        alt = others[0]
    return top, alt


def _heuristic_pair(mode="aram", roles=None, position=None):
    lane = map_position_to_lane(position)
    if mode == "sr":
        if lane == "jungle":
            return [4, 11]
        if lane == "top":
            return [4, 12]
        if lane == "adc":
            return [4, 7]
        if lane == "support":
            return [4, 14]
        return [4, 12]
    rset = {str(r).lower() for r in (roles or [])}
    if "marksman" in rset:
        return [4, 21]
    if "mage" in rset or "support" in rset:
        return [4, 3]
    return [4, 32]


def recommend_spells(
    champion_id,
    mode="aram",
    position=None,
    current_spells=None,
    core=None,
    roles=None,
    stats_path=None,
    history_path=None,
):
    """返回指定英雄的双招推荐与当前搭配对比（无任何 emoji）。"""
    if not champion_id:
        return {"ok": False, "source": "none", "mode": mode}

    cid = int(champion_id)
    cur_pair = None
    if isinstance(current_spells, (list, tuple)) and len(current_spells) >= 2:
        try:
            s1, s2 = int(current_spells[0] or 0), int(current_spells[1] or 0)
            if s1 > 0 and s2 > 0:
                cur_pair = tuple(sorted((s1, s2)))
        except (TypeError, ValueError):
            cur_pair = None

    data = _load_stats(stats_path=stats_path)
    lane = None
    combos = []
    prior = 0.50
    source = "opgg"

    if mode == "aram":
        entry = (data.get("aram") or {}).get(str(cid)) or {}
        combos = entry.get("spells") or []
        if entry.get("winRate") is not None:
            prior = float(entry["winRate"])
    else:
        hero_sr = (data.get("sr") or {}).get(str(cid))
        lane, entry = _resolve_sr_lane_entry(hero_sr, position=position)
        combos = (entry or {}).get("spells") or []
        if (entry or {}).get("winRate") is not None:
            prior = float(entry["winRate"])

    if not combos:
        combos, hist_prior = _local_history_spells(cid, mode=mode, history_path=history_path)
        if combos:
            source = "local_history"
            if hist_prior is not None:
                prior = hist_prior

    if combos:
        top, alt = _select_best_and_alt(combos, prior=prior)
        if top:
            cur_info = None
            status = "info"
            delta = None
            line1 = f"推荐 {top['label']} {top['winRate']:.1f}%"

            if cur_pair is not None:
                if cur_pair == top["key"]:
                    status = "optimal"
                    cur_info = {
                        "ids": list(cur_pair),
                        "label": top["label"],
                        "winRate": top["winRate"],
                    }
                    line2 = f"当前最优 · 选率 {top['pickRate']:.1f}%"
                else:
                    matched = None
                    for c in combos:
                        ck = tuple(sorted((int(c["ids"][0]), int(c["ids"][1]))))
                        if ck == cur_pair:
                            matched = c
                            break
                    cur_wr = round(float(matched["winRate"]) * 100.0, 1) if matched else None
                    cur_info = {
                        "ids": list(cur_pair),
                        "label": format_spell_pair(cur_pair),
                        "winRate": cur_wr,
                    }
                    # 找出与当前差异较大的那个推荐技能做简明提示
                    cur_set = set(cur_pair)
                    diff_ids = [x for x in top["ids"] if x not in cur_set]
                    diff_nm = spell_name(diff_ids[0]) if diff_ids else top["label"]
                    if cur_wr is not None:
                        delta = round(top["winRate"] - cur_wr, 1)
                        if delta >= 0.5:
                            status = "upgrade"
                            line2 = f"建议换{diff_nm} (+{delta:.1f}%)"
                        else:
                            status = "optimal"
                            line2 = f"当前 {cur_wr:.1f}% · 与推荐接近"
                    else:
                        status = "upgrade"
                        line2 = f"建议换{diff_nm} · 选率 {top['pickRate']:.1f}%"
            else:
                if alt:
                    line2 = f"备选 {alt['label']} {alt['winRate']:.1f}%"
                else:
                    line2 = f"选率 {top['pickRate']:.1f}% · 样本 {top['games']}"

            return {
                "ok": True,
                "source": source,
                "mode": mode,
                "lane": lane,
                "status": status,
                "top": top,
                "alt": alt,
                "current": cur_info,
                "delta": delta,
                "line1": line1,
                "line2": line2,
            }

    # 3) LCU 官方推荐兜底
    if core is not None and _lcu_tools is not None:
        try:
            map_id = 12 if mode == "aram" else 11
            pos_arg = str(position or "NONE").upper()
            pages, err = _lcu_tools._fetch_recommended_pages(core, cid, map_id=map_id, position=pos_arg)
            if not err and pages and isinstance(pages[0], dict):
                sids = [int(x) for x in (pages[0].get("summonerSpellIds") or []) if x]
                if len(sids) >= 2:
                    lbl = format_spell_pair(sids[:2])
                    key_rec = tuple(sorted((sids[0], sids[1])))
                    is_opt = (cur_pair == key_rec) if cur_pair else False
                    return {
                        "ok": True,
                        "source": "lcu_recommended",
                        "mode": mode,
                        "lane": lane,
                        "status": "optimal" if is_opt else "info",
                        "top": {"ids": sids[:2], "label": lbl, "winRate": None, "pickRate": None, "games": 0},
                        "alt": None,
                        "current": {"ids": list(cur_pair), "label": format_spell_pair(cur_pair), "winRate": None} if cur_pair else None,
                        "delta": None,
                        "line1": f"官方推荐 {lbl}",
                        "line2": "与当前一致" if is_opt else "暂无胜率样本",
                    }
        except Exception:
            pass

    # 4) 职业规则兜底
    h_ids = _heuristic_pair(mode=mode, roles=roles, position=position)
    lbl = format_spell_pair(h_ids)
    key_h = tuple(sorted((h_ids[0], h_ids[1])))
    is_opt = (cur_pair == key_h) if cur_pair else False
    return {
        "ok": True,
        "source": "heuristic",
        "mode": mode,
        "lane": lane,
        "status": "optimal" if is_opt else "info",
        "top": {"ids": h_ids, "label": lbl, "winRate": None, "pickRate": None, "games": 0},
        "alt": None,
        "current": {"ids": list(cur_pair), "label": format_spell_pair(cur_pair), "winRate": None} if cur_pair else None,
        "delta": None,
        "line1": f"常规推荐 {lbl}",
        "line2": "与当前一致" if is_opt else "暂无胜率样本",
    }
