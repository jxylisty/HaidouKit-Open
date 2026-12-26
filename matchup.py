#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
matchup.py —— 对局感知 + 阵容分析

数据源
------
1. LCU /lol-gameflow/v1/session
   - phase, gameId, queueId
   - gameData.teamOne / teamTwo   各 5 人，含 puuid + championId
   - gameData.playerChampionSelections

2. LCU /lol-champ-select/v1/session
   - myTeam / theirTeam（选人阶段）

3. 本地 hexdata（英雄胜率、出装、海克斯对位）

分析产出
--------
- 双方阵容 + 每个英雄的胜率/选取率
- 我方阵容强度（按胜率加权）
- 阵容伤害类型分布（物理/魔法）
- 每个英雄的出装建议
- 我方英雄适合的海克斯
"""
import sys

try:
    import hexdata
except ImportError:
    hexdata = None


def _pct(x):
    try:
        return round(float(x) * 100, 1)
    except (TypeError, ValueError):
        return None


class MatchContext:
    """一次对局的完整上下文。"""

    def __init__(self, phase, game_id, queue_id, queue_name,
                 my_team, their_team, me_puuid=None,
                 bench_enabled=False, bench_champions=None,
                 local_cell_id=None, my_slots=None,
                 allow_subset_picks=False, subset_champions=None):
        self.phase = phase
        self.game_id = game_id
        self.queue_id = queue_id
        self.queue_name = queue_name
        self.my_team = my_team          # [{puuid, championId, name, ...}]
        self.their_team = their_team
        self.me_puuid = me_puuid
        self.bench_enabled = bool(bench_enabled)
        self.bench_champions = list(bench_champions or [])
        self.local_cell_id = local_cell_id
        self.my_slots = list(my_slots) if my_slots is not None else list(my_team)
        self.allow_subset_picks = bool(allow_subset_picks)
        self.subset_champions = list(subset_champions or [])

    @property
    def all_puuids(self):
        seen, out = set(), []
        for p in self.my_team + self.their_team:
            pu = p.get("puuid")
            if pu and pu not in seen:
                seen.add(pu)
                out.append(pu)
        return out

    @property
    def roster_key(self):
        return self.game_id, tuple(sorted(self.all_puuids))

    @property
    def lineup_key(self):
        """阵容 + 每人当前英雄的分配。

        选人阶段换英雄（备战席交换、和队友对换）时 puuid 一个都不变，
        roster_key 会认为「还是这一局」，但出装/海克斯已经该换了。
        """

        def cid_of(p):
            try:
                return int(p.get("championId") or 0)
            except (TypeError, ValueError):
                return 0

        pairs = tuple(sorted(
            (str(p.get("puuid") or ""), cid_of(p))
            for p in self.my_team + self.their_team
        ))
        return self.game_id, pairs

    @property
    def overlay_key(self):
        """原生选人叠加层刷新键：覆盖阵容、备战席顺序、双招与分路变更。"""
        slots = tuple(
            (
                str(p.get("puuid") or ""),
                int(p.get("championId") or 0),
                int(p.get("pickIntent") or 0),
                int(p.get("spell1Id") or 0),
                int(p.get("spell2Id") or 0),
                str(p.get("assignedPosition") or ""),
            )
            for p in (self.my_slots or self.my_team)
        )
        return (
            self.lineup_key,
            self.bench_enabled,
            tuple(self.bench_champions),
            self.allow_subset_picks,
            tuple(self.subset_champions),
            slots,
        )

    def my_player(self):
        """按 me_puuid 精确定位「我」。

        找不到就返回 None —— 绝不拿 my_team 里的其他人顶替，
        否则会把队友的出装 / 海克斯当成自己的展示出去。
        """
        if not self.me_puuid:
            return None
        for p in self.my_team:
            if p.get("puuid") == self.me_puuid:
                return p
        return None

    def to_dict(self):
        return {
            "phase": self.phase,
            "gameId": self.game_id,
            "queueId": self.queue_id,
            "queueName": self.queue_name,
            "myTeam": self.my_team,
            "theirTeam": self.their_team,
            "mePuuid": self.me_puuid,
        }


# ---------------------------------------------------------------- LCU 解析
# 大乱斗相关队列
QUEUE_NAMES = {
    2400: "大乱斗",
    1750: "斗魂竞技场",
    1700: "斗魂竞技场",
    1900: "无限火力",
    450: "极地大乱斗",
    2400: "海克斯大乱斗",
    3270: "海克斯大乱斗",
    720: "克隆大作战",
    1300: "终极魔典",
    1400: "终极魔典",
}


def _queue_name(qid, desc=None):
    if qid in QUEUE_NAMES:
        return QUEUE_NAMES[qid]
    return desc or ("队列 %s" % qid if qid else "未知")


def _complete_5v5_roster(team_one, team_two, selections):
    """同一份快照里只有一边缺人时，用完整的十人选角记录补齐。"""
    sizes = (len(team_one), len(team_two))
    if max(sizes) != 5 or min(sizes) == 5:
        return team_one, team_two

    roster = team_one + team_two
    roster_ids = {player.get("puuid") for player in roster if isinstance(player, dict) and player.get("puuid")}
    if len(roster_ids) != len(roster):
        return team_one, team_two
    by_id = {p["puuid"]: p for p in selections if isinstance(p, dict) and p.get("puuid") and p.get("championId")}
    if len(by_id) != 10 or not roster_ids.issubset(by_id):
        return team_one, team_two

    missing = [player for puuid, player in by_id.items() if puuid not in roster_ids]
    if len(team_one) == 5:
        return team_one, team_two + missing
    return team_one + missing, team_two


def local_champ_select_player(session, me_puuid=None):
    if not isinstance(session, dict):
        return None
    team = session.get("myTeam") or []
    cell = session.get("localPlayerCellId")
    if isinstance(cell, int) and cell >= 0:
        for player in team:
            if player.get("cellId") == cell:
                return player
    if me_puuid:
        return next((player for player in team if player.get("puuid") == me_puuid), None)
    return None


def champ_select_context(session, me_puuid=None, queue_id=None, subset_champions=None):
    if not isinstance(session, dict):
        return None
    me = local_champ_select_player(session, me_puuid)
    if me:
        me_puuid = me.get("puuid") or me_puuid
    raw_my = list(session.get("myTeam") or [])
    raw_my.sort(key=lambda p: (p.get("cellId") is None, p.get("cellId") or 0) if isinstance(p, dict) else (True, 0))
    mine = []
    my_slots = []
    for player in raw_my:
        if not isinstance(player, dict):
            continue
        normalized = _norm_player(player)
        if player is me and me_puuid:
            normalized["puuid"] = me_puuid
        if player.get("championId") or player.get("championPickIntent") or player.get("puuid") or player is me:
            my_slots.append(normalized)
        if player.get("championId"):
            mine.append(normalized)
    theirs = [_norm_player(p) for p in session.get("theirTeam") or [] if isinstance(p, dict) and p.get("championId")]
    if not (mine or theirs or my_slots):
        return None
    bench_enabled = bool(session.get("benchEnabled"))
    bench_champions = []
    for bc in (session.get("benchChampions") or []):
        bcid = bc.get("championId") if isinstance(bc, dict) else bc
        try:
            bcid_int = int(bcid)
        except (TypeError, ValueError):
            continue
        if bcid_int > 0:
            bench_champions.append(bcid_int)

    allow_subset = bool(session.get("allowSubsetChampionPicks"))
    subset_ids = []
    me_unpicked = bool(me is not None and not int(me.get("championId") or 0))
    if allow_subset and me_unpicked and isinstance(subset_champions, list):
        seen_sub = set()
        for raw_id in subset_champions:
            try:
                cid_int = int(raw_id)
            except (TypeError, ValueError):
                continue
            if cid_int > 0 and cid_int not in seen_sub:
                seen_sub.add(cid_int)
                subset_ids.append(cid_int)
        if not (2 <= len(subset_ids) <= 4):
            subset_ids = []

    queue = session.get("queue")
    qid = (queue.get("id") if isinstance(queue, dict) else None) or queue_id
    return MatchContext(
        "ChampSelect", None, qid, _queue_name(qid), mine, theirs, me_puuid,
        bench_enabled=bench_enabled,
        bench_champions=bench_champions,
        local_cell_id=session.get("localPlayerCellId"),
        my_slots=my_slots,
        allow_subset_picks=allow_subset,
        subset_champions=subset_ids,
    )


def read_from_lcu(core, *, timeout=None):
    """从 LCU 读当前对局。返回 MatchContext 或 None。"""
    got = core.find_lcu()
    if not got:
        return None
    port, token = got

    def read_my_puuid():
        me = core.lcu_get(port, token, "/lol-summoner/v1/current-summoner", timeout=timeout or 8)
        return me.get("puuid") if isinstance(me, dict) else None

    # 1) gameflow —— 匹配/对局阶段最完整
    gf = core.lcu_get(port, token, "/lol-gameflow/v1/session", timeout=timeout or 10)
    phase = gf.get("phase") if isinstance(gf, dict) else None
    if phase in ("None", "Lobby", "Matchmaking", "ReadyCheck"):
        return None
    queue_id = None
    if isinstance(gf, dict):
        gd = gf.get("gameData") or {}
        q = gd.get("queue") or {}
        queue_id = q.get("id")
        t1 = gd.get("teamOne") or []
        t2 = gd.get("teamTwo") or []
        if phase != "ChampSelect" and (t1 or t2):
            me_puuid = read_my_puuid()
            if phase in ("GameStart", "InProgress", "Reconnect") and q.get("numPlayersPerTeam") == 5:
                t1, t2 = _complete_5v5_roster(t1, t2, gd.get("playerChampionSelections") or [])
            my, their = t1, t2
            # 判断哪边是我
            if me_puuid:
                in1 = any(p.get("puuid") == me_puuid for p in t1)
                if not in1 and any(p.get("puuid") == me_puuid for p in t2):
                    my, their = t2, t1
            return MatchContext(
                phase=phase or "InGame",
                game_id=gd.get("gameId"),
                queue_id=queue_id,
                queue_name=_queue_name(queue_id, q.get("description")),
                my_team=[_norm_player(p) for p in my],
                their_team=[_norm_player(p) for p in their],
                me_puuid=me_puuid,
            )

    # 2) champ select
    cs = core.lcu_get(port, token, "/lol-champ-select/v1/session", timeout=timeout or 8)
    if isinstance(cs, dict):
        me_puuid = read_my_puuid()
        subset_list = None
        if cs.get("allowSubsetChampionPicks"):
            me_cs = local_champ_select_player(cs, me_puuid)
            if me_cs is not None and not int(me_cs.get("championId") or 0):
                sub = core.lcu_get(port, token, "/lol-lobby-team-builder/champ-select/v1/subset-champion-list", timeout=timeout or 4)
                if not (isinstance(sub, list) and 2 <= len(sub) <= 4):
                    sub2 = core.lcu_get(port, token, "/lol-champ-select/v1/pickable-champion-ids", timeout=timeout or 4)
                    if isinstance(sub2, list) and 2 <= len(sub2) <= 4:
                        sub = sub2
                if isinstance(sub, list):
                    subset_list = sub
        return champ_select_context(cs, me_puuid, queue_id, subset_champions=subset_list)

    return None


def _norm_player(p):
    if not isinstance(p, dict):
        return {}
    return {
        "puuid": p.get("puuid"),
        "championId": p.get("championId"),
        "cellId": p.get("cellId"),
        "summonerId": p.get("summonerId"),
        "name": p.get("summonerName") or p.get("gameName") or "",
        "tagLine": p.get("tagLine") or "",
        "profileIconId": p.get("profileIconId"),
        "teamParticipantId": p.get("teamParticipantId"),
        "spell1Id": p.get("spell1Id"),
        "spell2Id": p.get("spell2Id"),
        "assignedPosition": str(p.get("assignedPosition") or "").lower(),
        "pickIntent": int(p.get("championPickIntent") or 0),
    }


# ---------------------------------------------------------------- 分析
def enrich(ctx, hx=None):
    """给每个玩家补上英雄数据、出装、海克斯建议。"""
    if hx is None and hexdata is not None:
        hx = hexdata.load()
    if hx is None:
        return ctx

    for side, team in (("my", ctx.my_team), ("their", ctx.their_team)):
        for p in team:
            cid = p.get("championId")
            if not cid:
                p["heroName"] = "未选"
                continue
            b = hx.build(cid)
            h = hx.hero(cid)
            dmg = (hx.hero_damage or {}).get(str(cid)) or {}
            p["heroName"] = (b or {}).get("heroName") or (h or {}).get("name") or str(cid)
            p["winRate"] = _pct((h or {}).get("win_rate"))
            p["pickRate"] = _pct((h or {}).get("pick_rate"))
            p["games"] = (h or {}).get("games")
            p["damageType"] = (
                "魔法" if (dmg.get("magic") or 0) >= 0.5 else "物理"
            ) if dmg else None
            p["magicRatio"] = _pct(dmg.get("magic")) if dmg else None
            if b:
                p["build"] = {
                    "starter": [x.get("name") for x in b.get("starter") or []],
                    "core": [x.get("name") for x in b.get("core") or []],
                    "boots": [x.get("name") for x in b.get("boots") or []],
                    "optional": [x.get("name") for x in b.get("optional") or []],
                }
            mu = hx.matchup_for(cid)
            if mu:
                p["goodAugments"] = [x["name"] for x in mu["good"][:5]]
                p["badAugments"] = [x["name"] for x in mu["bad"][:3]]
    return ctx


def team_summary(team):
    """阵容汇总：平均胜率、伤害类型分布。"""
    ws = [p["winRate"] for p in team if p.get("winRate") is not None]
    magic = sum(1 for p in team if p.get("damageType") == "魔法")
    phys = sum(1 for p in team if p.get("damageType") == "物理")
    return {
        "count": len(team),
        "avgWinRate": round(sum(ws) / len(ws), 1) if ws else None,
        "maxWinRate": max(ws) if ws else None,
        "minWinRate": min(ws) if ws else None,
        "magic": magic,
        "physical": phys,
        "unknown": len(team) - magic - phys,
    }


def analyze(ctx, hx=None):
    """完整分析。"""
    enrich(ctx, hx)
    return {
        "ctx": ctx,
        "my": team_summary(ctx.my_team),
        "their": team_summary(ctx.their_team),
        "verdict": _verdict(ctx),
    }


def _verdict(ctx):
    """给一句人话结论。"""
    my = team_summary(ctx.my_team)
    th = team_summary(ctx.their_team)
    if my["avgWinRate"] is None or th["avgWinRate"] is None:
        return "数据不足"
    diff = my["avgWinRate"] - th["avgWinRate"]
    if diff >= 3:
        s = "阵容占优"
    elif diff <= -3:
        s = "阵容劣势"
    else:
        s = "阵容持平"
    tip = ""
    if my["magic"] > 0 and th["magic"] == 0 and my["physical"] > 0:
        tip = "（我方混合伤害，对面全物理）"
    elif th["magic"] > 0 and my["magic"] == 0:
        tip = "（对面有魔法伤害，注意魔抗）"
    return "%s  %+.1f%%%s" % (s, diff, tip)
