#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
live_winrate.py —— 局内实时动态胜率 & 「8 分钟投降指数」引擎（零注入、只读官方 2999 接口）

数据来源：
1. 官方 Live Client Data API: https://127.0.0.1:2999/liveclientdata/allgamedata
   - 仅使用 100% 精确字段：10 人装备、等级、KDA、阵亡、推塔事件、游戏时间
   - 不猜测撞图标的敌方海克斯
2. lineup_model.py 的 5v5 阵容先验胜率（可选）
3. 自己已选海克斯的 deltaWinRate（可选，选卡界面可 100% 准确获知）
4. 本地 item_metadata.json（来自 czgreat/aramhex-data）提供装备价格
"""
import glob
import json
import math
import os
import ssl
import threading
import urllib.request

try:
    import paths as _paths
except ImportError:
    _paths = None

LIVE_DATA_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"
FF8_SECONDS = 480.0

# 经验 Log-Odds 权重（面向大乱斗 5v5 节奏，便于后续用真实结算样本校准）
W_GOLD_PER_1K = 0.11       # 每 1000 装备经济差
W_LEVEL = 0.18             # 每 1 级平均等级差
W_TURRET = 0.28            # 每 1 座防御塔差
W_INHIB = 0.55             # 每 1 座水晶差
W_ACE = 0.16               # 每 1 次团灭差
MAX_ACE_LOGIT = 0.48       # 团灭累计上限
W_RECENT_KILL = 0.04       # 近 2 分钟每 1 个人头差动量
MAX_MOMENTUM_LOGIT = 0.36  # 动量修正上限
MOMENTUM_WINDOW_SEC = 120.0
UNSPENT_GOLD_FACTOR = 0.75 # 自己未花金币折算系数
W_KILL = 0.03              # 每 1 个人头差（小权重，避免和装备经济重复计权）
W_MY_AUG_SCALE = 1.6       # 自己海克斯胜率增量 -> 团队 logit 的缩放（温和）
MAX_MY_AUG_LOGIT = 0.45    # 单人海克斯对 5v5 胜率修正上限

VERDICT_META = {
    "waiting": "未满 8 分钟",
    "ff8": "建议 8 投开下一把",
    "behind": "明显逆风，看关键团",
    "even": "五五开，继续打",
    "winning": "优势很大，稳住推",
}


def _logit(p):
    p = max(0.05, min(0.95, float(p)))
    return math.log(p / (1.0 - p))


def _sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def _fmt_time(seconds):
    sec = max(0, int(seconds or 0))
    return f"{sec // 60:02d}:{sec % 60:02d}"


_ITEM_PRICE_CACHE = {}
_ITEM_PRICE_LOCK = threading.Lock()
_INSECURE_SSL_CTX = ssl.create_default_context()
_INSECURE_SSL_CTX.check_hostname = False
_INSECURE_SSL_CTX.verify_mode = ssl.CERT_NONE


def load_item_prices(assets_dir=None):
    """读取本地 item_metadata.json 构建 {itemId(int): totalPrice(int)}（带 mtime 缓存）。"""
    if assets_dir is None:
        assets_dir = (
            _paths.ASSETS_DIR
            if _paths is not None and hasattr(_paths, "ASSETS_DIR")
            else os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
        )
    key = os.path.abspath(assets_dir)
    candidates = sorted(
        glob.glob(os.path.join(assets_dir, "synergy_raw", "v*", "item_metadata.json")),
        reverse=True,
    )
    candidates.append(os.path.join(assets_dir, "item_metadata.json"))
    chosen = next((fp for fp in candidates if os.path.isfile(fp)), None)
    if not chosen:
        return {}
    try:
        mt = os.path.getmtime(chosen)
    except OSError:
        mt = None
    with _ITEM_PRICE_LOCK:
        hit = _ITEM_PRICE_CACHE.get(key)
        if hit and hit[0] == chosen and hit[1] == mt:
            return hit[2]
    prices = {}
    try:
        with open(chosen, "r", encoding="utf-8") as f:
            raw = json.load(f)
        for k, v in (raw or {}).items():
            if not str(k).isdigit() or not isinstance(v, dict):
                continue
            total = int(v.get("total") or 0)
            if total > 0:
                prices[int(k)] = total
    except Exception:
        prices = {}
    with _ITEM_PRICE_LOCK:
        _ITEM_PRICE_CACHE[key] = (chosen, mt, prices)
    return prices


def fetch_allgamedata(timeout=1.8):
    """只读请求官方 Live Client Data API；不在对局中或失败时返回 None。"""
    req = urllib.request.Request(LIVE_DATA_URL, headers={"User-Agent": "HaidouKit/5"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_INSECURE_SSL_CTX) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _player_name_keys(player):
    out = set()
    for field in ("riotId", "summonerName", "riotIdGameName"):
        val = str(player.get(field) or "").strip()
        if val:
            out.add(val.lower())
    return out


def _empty_team():
    return {
        "count": 0,
        "itemGold": 0,
        "kills": 0,
        "deaths": 0,
        "assists": 0,
        "levelSum": 0,
        "alive": 0,
        "turretsDestroyed": 0,
        "inhibsDestroyed": 0,
        "aces": 0,
        "recentKills": 0,
    }


def _infer_structure_team(struct_name, killer_name, player_team_map):
    """从建筑摧毁事件推断是哪方得分（返回 'ORDER' / 'CHAOS' / None）。"""
    sname = str(struct_name or "")
    # 官方命名通常含 T100/T200 或 I100/I200（100=ORDER 蓝方，200=CHAOS 红方）
    if "T100" in sname or "I100" in sname or "_100_" in sname:
        return "CHAOS"  # 蓝方建筑被推 -> 红方得分
    if "T200" in sname or "I200" in sname or "_200_" in sname:
        return "ORDER"  # 红方建筑被推 -> 蓝方得分
    killer = str(killer_name or "").strip().lower()
    if killer in player_team_map:
        return player_team_map[killer]
    return None


def parse_allgamedata(data, item_prices=None):
    """将官方 allgamedata 解析为可供胜率模型消费的精确局势快照。"""
    if not isinstance(data, dict):
        return None
    players = data.get("allPlayers") or []
    if not players:
        return None

    item_prices = item_prices or {}
    game_data = data.get("gameData") or {}
    active = data.get("activePlayer") or {}
    active_keys = _player_name_keys(active)

    player_team_map = {}
    my_team = None
    teams = {"ORDER": _empty_team(), "CHAOS": _empty_team()}

    for p in players:
        team = str(p.get("team") or "").upper()
        if team not in teams:
            continue
        keys = _player_name_keys(p)
        for k in keys:
            player_team_map[k] = team
        if my_team is None and (keys & active_keys):
            my_team = team

        t = teams[team]
        t["count"] += 1
        t["levelSum"] += int(p.get("level") or 0)
        if not p.get("isDead", False):
            t["alive"] += 1

        scores = p.get("scores") or {}
        t["kills"] += int(scores.get("kills") or 0)
        t["deaths"] += int(scores.get("deaths") or 0)
        t["assists"] += int(scores.get("assists") or 0)

        for it in (p.get("items") or []):
            try:
                iid = int(it.get("itemID") or 0)
                cnt = max(1, int(it.get("count") or 1))
            except (TypeError, ValueError):
                continue
            # 忽略免费饰品（魄罗佳肴 2052 等无价格项）
            price = int(it.get("price") or 0) or int(item_prices.get(iid) or 0)
            if price > 0:
                t["itemGold"] += price * cnt

    if my_team is None:
        my_team = "ORDER"
    enemy_team = "CHAOS" if my_team == "ORDER" else "ORDER"

    game_time_sec = float(game_data.get("gameTime") or 0.0)
    my_unspent_gold = float(active.get("currentGold") or 0.0)
    events = (data.get("events") or {}).get("Events") or []
    for ev in events:
        ename = ev.get("EventName")
        if ename == "TurretKilled":
            scorer = _infer_structure_team(ev.get("TurretName"), ev.get("KillerName"), player_team_map)
            if scorer in teams:
                teams[scorer]["turretsDestroyed"] += 1
        elif ename == "InhibKilled":
            scorer = _infer_structure_team(ev.get("InhibName"), ev.get("KillerName"), player_team_map)
            if scorer in teams:
                teams[scorer]["inhibsDestroyed"] += 1
        elif ename == "Ace":
            acing = str(ev.get("AcingTeam") or "").strip().upper()
            if acing in teams:
                teams[acing]["aces"] += 1
        elif ename == "ChampionKill":
            ev_t = float(ev.get("EventTime") or 0.0)
            if game_time_sec - ev_t <= MOMENTUM_WINDOW_SEC:
                killer = str(ev.get("KillerName") or "").strip().lower()
                if killer in player_team_map:
                    teams[player_team_map[killer]]["recentKills"] += 1

    mine = teams[my_team]
    enemy = teams[enemy_team]
    my_avg_lv = (mine["levelSum"] / mine["count"]) if mine["count"] else 0.0
    en_avg_lv = (enemy["levelSum"] / enemy["count"]) if enemy["count"] else 0.0
    level_diff = round(my_avg_lv - en_avg_lv, 2) if (mine["count"] and enemy["count"]) else 0.0
    item_gold_diff = mine["itemGold"] - enemy["itemGold"]
    eff_gold_diff = item_gold_diff + (my_unspent_gold * UNSPENT_GOLD_FACTOR if enemy["count"] > 0 else 0.0)

    return {
        "gameTimeSec": game_time_sec,
        "gameMode": str(game_data.get("gameMode") or ""),
        "myTeam": my_team,
        "my": {**mine, "avgLevel": round(my_avg_lv, 2), "unspentGold": int(round(my_unspent_gold))},
        "enemy": {**enemy, "avgLevel": round(en_avg_lv, 2)},
        "goldDiff": item_gold_diff,
        "myUnspentGold": int(round(my_unspent_gold)),
        "effectiveGoldDiff": int(round(eff_gold_diff)),
        "levelDiff": level_diff,
        "killDiff": mine["kills"] - enemy["kills"],
        "turretDiff": mine["turretsDestroyed"] - enemy["turretsDestroyed"],
        "inhibDiff": mine["inhibsDestroyed"] - enemy["inhibsDestroyed"],
        "aceDiff": mine["aces"] - enemy["aces"],
        "recentKillDiff": mine["recentKills"] - enemy["recentKills"],
    }


def estimate_live_winrate(state, prior_winrate=0.50, my_augment_deltas=None):
    """
    基于 Log-Odds 空间计算实时动态胜率与「8 分钟投降指数」。
    """
    if not isinstance(state, dict):
        return None

    gt = float(state.get("gameTimeSec") or 0.0)
    # 随游戏时间推移，逐步降低阵容先验权重（0min: 1.0 -> 15min: 0.55）
    progress = max(0.0, min(1.0, gt / 900.0))
    prior_weight = 1.0 - 0.45 * progress
    prior_logit = _logit(prior_winrate) * prior_weight

    # 自己已选海克斯（精确值，不猜敌方撞图标的卡）
    raw_aug_delta = sum(float(x) for x in (my_augment_deltas or ()) if x is not None)
    my_aug_logit = max(-MAX_MY_AUG_LOGIT, min(MAX_MY_AUG_LOGIT, raw_aug_delta * W_MY_AUG_SCALE))

    eff_gold = state.get("effectiveGoldDiff")
    gold_diff = float(eff_gold if eff_gold is not None else (state.get("goldDiff") or 0.0))
    level_diff = float(state.get("levelDiff") or 0.0)
    turret_diff = float(state.get("turretDiff") or 0.0)
    inhib_diff = float(state.get("inhibDiff") or 0.0)
    ace_diff = float(state.get("aceDiff") or 0.0)
    recent_kill_diff = float(state.get("recentKillDiff") or 0.0)
    kill_diff = float(state.get("killDiff") or 0.0)

    gold_logit = (gold_diff / 1000.0) * W_GOLD_PER_1K
    level_logit = level_diff * W_LEVEL
    turret_logit = turret_diff * W_TURRET
    inhib_logit = inhib_diff * W_INHIB
    ace_logit = max(-MAX_ACE_LOGIT, min(MAX_ACE_LOGIT, ace_diff * W_ACE))
    momentum_logit = max(-MAX_MOMENTUM_LOGIT, min(MAX_MOMENTUM_LOGIT, recent_kill_diff * W_RECENT_KILL))
    kill_logit = kill_diff * W_KILL

    total_logit = (
        prior_logit + my_aug_logit + gold_logit + level_logit
        + turret_logit + inhib_logit + ace_logit + momentum_logit + kill_logit
    )
    win_rate = _sigmoid(total_logit)

    ff8_ready = gt >= FF8_SECONDS
    if not ff8_ready:
        verdict = "waiting"
        should_ff8 = False
    elif win_rate < 0.28:
        verdict = "ff8"
        should_ff8 = True
    elif win_rate < 0.40:
        verdict = "behind"
        should_ff8 = False
    elif win_rate > 0.65:
        verdict = "winning"
        should_ff8 = False
    else:
        verdict = "even"
        should_ff8 = False

    return {
        "winRate": round(win_rate, 4),
        "winRatePct": round(win_rate * 100.0, 1),
        "gameTimeSec": round(gt, 1),
        "gameTimeText": _fmt_time(gt),
        "ff8Ready": ff8_ready,
        "secondsToFF8": max(0, int(round(FF8_SECONDS - gt))),
        "shouldFF8": should_ff8,
        "verdict": verdict,
        "verdictLabel": VERDICT_META[verdict],
        "goldDiff": int(round(gold_diff)),
        "myUnspentGold": int(state.get("myUnspentGold") or 0),
        "effectiveGoldDiff": int(round(gold_diff)),
        "levelDiff": round(level_diff, 2),
        "killDiff": int(round(kill_diff)),
        "turretDiff": int(round(turret_diff)),
        "inhibDiff": int(round(inhib_diff)),
        "aceDiff": int(round(ace_diff)),
        "recentKillDiff": int(round(recent_kill_diff)),
        "breakdown": {
            "priorLogit": round(prior_logit, 3),
            "myAugLogit": round(my_aug_logit, 3),
            "goldLogit": round(gold_logit, 3),
            "levelLogit": round(level_logit, 3),
            "turretLogit": round(turret_logit, 3),
            "inhibLogit": round(inhib_logit, 3),
            "aceLogit": round(ace_logit, 3),
            "momentumLogit": round(momentum_logit, 3),
            "killLogit": round(kill_logit, 3),
        },
    }


def snapshot_live_winrate(prior_winrate=0.50, my_augment_deltas=None, item_prices=None):
    """一步拉取 2999 实时数据并返回动态胜率结果（不在局内返回 None）。"""
    raw = fetch_allgamedata()
    if not raw:
        return None
    prices = item_prices if item_prices is not None else load_item_prices()
    state = parse_allgamedata(raw, item_prices=prices)
    return estimate_live_winrate(
        state,
        prior_winrate=prior_winrate,
        my_augment_deltas=my_augment_deltas,
    )
