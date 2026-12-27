#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
history_store.py —— 离线战绩缓存 + 隐藏分共享缓存 + ELO 匹配机制分析引擎

核心目标（对标 LeagueAkari）：
1. 本地持久化缓存（match_history_cache.json）：同步一次后无需开启游戏客户端即可
   随时翻看自己、队友、对手的历史战绩，点谁看谁。
2. 隐藏分共享缓存：对局页 / 战绩查询 / 赛后复盘共用同一份 6 小时有效的评分缓存，
   避免重复消耗查分额度。
3. ELO 机制与对局深度分析：
   - 个人 ELO 诊断：统计连胜后敌我均分差、劣势局占比、尽力局（SVP）占比、预期胜率。
   - 单局深度复盘：结合 10 人隐藏分与战局表现，计算蓝红预期胜率、段位跨度/炸鱼预警，
     并输出 MVP / SVP / 低分高能 / 高分低能等战术标签。
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
import threading
import time
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_PATH = os.path.join(HERE, "match_history_cache.json")

MAX_GAMES = 1000

# 隐藏分缓存的两档有效期
# ────────────────────────────────────────────────────────────────
# ready 是终态（服务端已经把分算出来了），6 小时足够。
#
# 但 collecting_data / hidden 不是终态，只是「服务端现在还没算完」。
# 以前两种状态共用 6 小时，结果是一次查询撞上服务端回补数据，就会把
# 「样本不足」这个中间态锁死 6 小时 —— 实测有 50 条这样的记录，
# 20 分钟后重查全部变成 ready，却被缓存挡了 6 小时。
SCORE_TTL = 6 * 3600
NEGATIVE_TTL = 20 * 60          # collecting_data / hidden / 其他非 ready

# 这些 status 视为「终态」，可以吃长 TTL
SCORE_TERMINAL_STATUS = ("ready", "hidden")

TIER_COLOR = {
    "王者": "#E84057", "宗师": "#FF7A45", "大师": "#FF9B4A",
    "钻石": "#C586FF", "翡翠": "#2EC4B6", "铂金": "#2EE59D",
    "黄金": "#E8B84B", "白银": "#C4D0DC", "青铜": "#C48A5A",
}

QUEUE_NAMES = {
    450: "极地大乱斗",
    2400: "海克斯大乱斗",
    1700: "斗魂竞技场",
    1750: "斗魂竞技场",
    1900: "无限火力",
    420: "单双排位",
    440: "灵活组排",
    400: "征召匹配",
    430: "匹配模式",
    480: "迅捷模式",
    490: "快速匹配",
}

CUSTOM_QUEUE_IDS = {0, -1, 3220, 3270}
REMAKE_MAX_SECONDS = 240  # < 4 分钟视为重开局（有人挂机提前结束）
HEX_ARAM_QUEUE = 2400
ARENA_QUEUES = {1700, 1750}
AUGMENT_QUEUES = {HEX_ARAM_QUEUE, *ARENA_QUEUES}
AUGMENT_RARITY_COLOR = {
    "棱彩": "#E27CFF",
    "黄金": "#F0B941",
    "金色": "#F0B941",
    "白银": "#C4D0DC",
    "银色": "#C4D0DC",
    "青铜": "#C48A5A",
}
REVIEW_STATS = {
    "kills": "kills",
    "deaths": "deaths",
    "assists": "assists",
    "damage": "totalDamageDealtToChampions",
    "physDamage": "physicalDamageDealtToChampions",
    "magicDamage": "magicDamageDealtToChampions",
    "trueDamage": "trueDamageDealtToChampions",
    "allDamage": "totalDamageDealt",
    "damageTaken": "totalDamageTaken",
    "damageMitigated": "damageSelfMitigated",
    "heal": "totalHeal",
    "healTeam": "totalHealsOnTeammates",
    "shieldTeam": "totalDamageShieldedOnTeammates",
    "ccTime": "timeCCingOthers",
    "ccTotal": "totalTimeCrowdControlDealt",
    "gold": "goldEarned",
}
CONTRIBUTION_STATS = ("damage", "damageTaken", "healTeam", "shieldTeam", "ccTime")


def _review_stat(value):
    if type(value) in (int, float) and value >= 0 and math.isfinite(value):
        return int(value)
    return None


def _review_asset_url(asset_url_fn, path):
    return asset_url_fn(path) if asset_url_fn and path else ""


def _review_percent(numerator, denominator):
    if numerator is None or not denominator:
        return None
    return round(100 * numerator / denominator, 1)


def is_valid_match(g):
    """排除自定义对局（含单人/自定义房）及重开局（有人挂机提前结束）。"""
    if not isinstance(g, dict):
        return False
    if g.get("source") == "demo":
        return False
    gtype = str(g.get("gameType") or "").upper()
    if gtype in ("CUSTOM_GAME", "TUTORIAL_GAME"):
        return False
    qid = g.get("queueId")
    if qid in CUSTOM_QUEUE_IDS or qid is None:
        return False
    parts = g.get("participants") or []
    if len(parts) < 4:
        return False
    if g.get("isRemake"):
        return False
    dur = int(g.get("durationSeconds") or 0)
    if dur < REMAKE_MAX_SECONDS:
        return False
    return True

REGION_NAMES = {
    "HN1": "艾欧尼亚", "HN2": "祖安", "HN3": "诺克萨斯", "HN4": "班德尔城",
    "HN5": "皮尔特沃夫", "HN6": "战争学院", "HN7": "巨神峰", "HN8": "雷瑟守备",
    "HN9": "裁决之地", "HN10": "黑色玫瑰", "HN11": "暗影岛", "HN12": "钢铁烈阳",
    "HN13": "水晶之痕", "HN14": "均衡教派", "HN15": "影流", "HN16": "守望之海",
    "HN17": "征服之海", "HN18": "卡拉曼达", "HN19": "皮城警备",
    "WT1": "比尔吉沃特", "WT2": "德玛西亚", "WT3": "弗雷尔卓德", "WT4": "无畏先锋",
    "WT5": "恕瑞玛", "WT6": "扭曲丛林", "WT7": "巨龙之巢",
    "NJ100": "联盟一区", "GZ100": "联盟二区", "CQ100": "联盟三区",
    "TJ100": "联盟四区", "TJ101": "联盟五区",
    "BGP1": "男爵领域", "BGP2": "峡谷之巅", "EDU1": "教育网专区",
}

_PRIORITY_REGIONS = ["HN1", "HN10", "NJ100", "GZ100", "CQ100", "TJ100", "TJ101", "BGP2", "EDU1"]
REGION_OPTIONS = [
    {"code": c, "name": REGION_NAMES[c], "label": "%s (%s)" % (REGION_NAMES[c], c)}
    for c in (_PRIORITY_REGIONS + [k for k in REGION_NAMES if k not in _PRIORITY_REGIONS])
]

RANK_TIER_CN = {
    "CHALLENGER": "王者",
    "GRANDMASTER": "宗师",
    "MASTER": "大师",
    "DIAMOND": "钻石",
    "EMERALD": "翡翠",
    "PLATINUM": "铂金",
    "GOLD": "黄金",
    "SILVER": "白银",
    "BRONZE": "青铜",
    "IRON": "黑铁",
    "NONE": "未定级",
    "": "未定级",
}


def normalize_region(code):
    if not code:
        return ""
    s = str(code).strip().upper()
    if s.startswith("TENCENT_"):
        s = s[8:]
    return s


def region_label(code):
    c = normalize_region(code)
    if not c:
        return "未知大区"
    nm = REGION_NAMES.get(c)
    return ("%s (%s)" % (nm, c)) if nm else c


def detect_lcu_platform(core, port, token):
    """从 LCU 多个端点自动解析当前登录大区代码（如 HN1 / TJ101）。"""
    for path, field in (
        ("/lol-rso-auth/v1/authorization", "currentPlatformId"),
        ("/lol-chat/v1/me", "platformId"),
        ("/lol-login/v1/session", "platformId"),
    ):
        try:
            d = core.lcu_get(port, token, path, timeout=2)
            if isinstance(d, dict):
                cand = normalize_region(d.get(field) or "")
                if cand in REGION_NAMES:
                    return cand
        except Exception:
            pass
    return None


def _empty_store():
    return {
        "version": 1,
        "selfPuuid": "",
        "lastSync": 0,
        "summoners": {},
        "scores": {},
        "playerMatches": {},
        "games": {},
    }


class HistoryStore:
    def __init__(self, cache_path=CACHE_PATH):
        self.path = cache_path
        self._lock = threading.RLock()
        # 仅保留在内存中的临时查询缓存（查别人的战绩不落盘，避免本地文件膨胀）
        self._ephemeral_games = {}
        self._ephemeral_pm = {}
        self._ephemeral_summoners = {}
        self.data = self._load()
        self.purge_demo()
        self.prune_non_self()

    def prune_non_self(self):
        """清理历史遗留的非本人对局与无关玩家缓存，仅持久化保留自己的战绩。"""
        with self._lock:
            spu = self.data.get("selfPuuid") or ""
            if not spu or str(spu).startswith("demo_"):
                return
            games = self.data.get("games") or {}
            pm = self.data.get("playerMatches") or {}
            self_gids = set(pm.get(spu) or [])
            if not self_gids:
                self_gids = {
                    gid for gid, g in games.items()
                    if any(p.get("puuid") == spu for p in (g.get("participants") or []))
                }
            if not self_gids:
                return
            del_gids = [gid for gid in list(games.keys()) if gid not in self_gids]
            changed = False
            for gid in del_gids:
                games.pop(gid, None)
                changed = True
            keep_pus = {spu}
            for gid, g in games.items():
                for p in (g.get("participants") or []):
                    if p.get("puuid"):
                        keep_pus.add(p["puuid"])
            for pu in list(pm.keys()):
                if pu not in keep_pus:
                    pm.pop(pu, None)
                    changed = True
                else:
                    filtered = [gid for gid in (pm[pu] or []) if gid in games]
                    if len(filtered) != len(pm[pu] or []):
                        changed = True
                    if filtered:
                        pm[pu] = filtered
                    else:
                        pm.pop(pu, None)
            sums = self.data.get("summoners") or {}
            for pu in list(sums.keys()):
                if pu not in keep_pus:
                    sums.pop(pu, None)
                    changed = True
            if changed:
                self._save()

    def purge_demo(self):
        """清除所有历史演示数据，仅保留真实对局与玩家缓存。"""
        with self._lock:
            changed = False
            games = self.data.get("games") or {}
            del_gids = {
                gid for gid, g in games.items()
                if not isinstance(g, dict) or g.get("source") == "demo" or str(gid).startswith("DEMO-")
            }
            if del_gids:
                for gid in del_gids:
                    games.pop(gid, None)
                changed = True

            for key in ("summoners", "scores", "playerMatches"):
                mp = self.data.get(key) or {}
                bad_keys = [k for k in mp if str(k).startswith("demo_")]
                if bad_keys:
                    for k in bad_keys:
                        mp.pop(k, None)
                    changed = True

            pm = self.data.get("playerMatches") or {}
            for pu in list(pm.keys()):
                old_list = pm[pu] or []
                new_list = [g for g in old_list if g not in del_gids and g in games]
                if len(new_list) != len(old_list):
                    changed = True
                if new_list:
                    pm[pu] = new_list
                else:
                    del pm[pu]
                    changed = True

            spu = self.data.get("selfPuuid") or ""
            if str(spu).startswith("demo_") or not spu:
                best_pu = ""
                if pm:
                    best_pu = max(pm.keys(), key=lambda p: len(pm.get(p) or []))
                if best_pu != spu:
                    self.data["selfPuuid"] = best_pu
                    changed = True

            if changed:
                self._save()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    obj = json.load(f)
                if isinstance(obj, dict):
                    base = _empty_store()
                    for k in base:
                        if k in obj and obj[k] is not None:
                            base[k] = obj[k]
                    return base
            except Exception:
                pass
        return _empty_store()

    def _save(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.path)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass

    def stats(self):
        with self._lock:
            return {
                "selfPuuid": self.data.get("selfPuuid") or "",
                "lastSync": self.data.get("lastSync") or 0,
                "gamesCount": len(self.data.get("games") or {}),
                "summonersCount": len(self.data.get("summoners") or {}),
                "scoresCount": len(self.data.get("scores") or {}),
            }

    # ---------------------------------------------------------- 隐藏分缓存
    def save_score_entries(self, entries):
        """entries: dict[puuid -> {score, tier, ...}] 或 list[dict]"""
        if not entries:
            return
        now = int(time.time())
        with self._lock:
            sc_map = self.data.setdefault("scores", {})
            if isinstance(entries, dict):
                items = entries.items()
            else:
                items = ((e.get("puuid"), e) for e in entries if isinstance(e, dict))
            for pu, val in items:
                if not pu or not isinstance(val, dict):
                    continue
                old = sc_map.get(pu)
                if (isinstance(old, dict)
                        and old.get("status") == "ready"
                        and isinstance(old.get("score"), (int, float))
                        and val.get("score") is None
                        and val.get("status") != "hidden"):
                    # 永不降级：已有有效隐藏分时，不因无凭证/网络失败/中间态覆盖为空
                    continue
                rec = dict(val)
                rec["puuid"] = pu
                rec.setdefault("updated", now)
                sc_map[pu] = rec
            self._save()

    def get_cached_score(self, puuid, max_age=SCORE_TTL):
        """取缓存的隐藏分。按 status 分两档 TTL：
        ready / hidden → SCORE_TTL（6 小时）
        collecting_data 等中间态 → NEGATIVE_TTL（20 分钟），到期自动重查
        """
        if not puuid:
            return None
        with self._lock:
            rec = (self.data.get("scores") or {}).get(puuid)
            if not rec:
                return None
            age = time.time() - (rec.get("updated") or 0)
            status = rec.get("status") or ""
            # 调用方显式传了 max_age=None 表示「不判过期」
            if max_age is None:
                return dict(rec)
            ttl = SCORE_TTL if status in SCORE_TERMINAL_STATUS else NEGATIVE_TTL
            # 允许调用方用更严格的 max_age 收窄，但不允许放宽
            ttl = min(ttl, max_age) if max_age else ttl
            if age > ttl:
                return None
            return dict(rec)

    def all_scores_map(self):
        with self._lock:
            return {k: dict(v) for k, v in (self.data.get("scores") or {}).items()}

    def fetch_scores_cached(self, core, cred, puuids, region="HN1", force=False):
        """纯本地模式：仅返回本地已有评分缓存，不发起外部查分请求。"""
        clean = []
        seen = set()
        for p in (puuids or []):
            if p and p not in seen:
                seen.add(p)
                clean.append(p)
        result = {}
        for pu in clean:
            hit = self.get_cached_score(pu)
            if hit:
                result[pu] = hit
        return {
            "ok": True,
            "scores": result,
            "queriedCount": 0,
            "cachedCount": len(result),
            "preservedCount": 0,
            "error": None,
        }

    # ---------------------------------------------------------- 对局存储与索引
    def _upsert_game(self, game, persist=True):
        gid = str(game.get("gameId") or "")
        if not gid:
            return
        with self._lock:
            if persist:
                games = self.data.setdefault("games", {})
                pm = self.data.setdefault("playerMatches", {})
                sums = self.data.setdefault("summoners", {})
            else:
                games = self._ephemeral_games
                pm = self._ephemeral_pm
                sums = self._ephemeral_summoners
            existing = games.get(gid)
            # 真实对局永远覆盖演示对局
            if existing and existing.get("source") != "demo" and game.get("source") == "demo":
                return
            games[gid] = game
            ts = game.get("gameCreation") or 0
            for p in (game.get("participants") or []):
                pu = p.get("puuid")
                if not pu:
                    continue
                arr = pm.setdefault(pu, [])
                if gid not in arr:
                    arr.append(gid)
                # 按时间倒序重排该玩家的对局列表
                arr.sort(key=lambda g: (games.get(g) or {}).get("gameCreation") or 0, reverse=True)
                old_s = sums.get(pu) or {}
                sums[pu] = {
                    "puuid": pu,
                    "name": p.get("name") or old_s.get("name") or "",
                    "tagLine": p.get("tagLine") or old_s.get("tagLine") or "",
                    "level": old_s.get("level") or 0,
                    "profileIconId": p.get("profileIconId") or old_s.get("profileIconId") or 0,
                    "updated": max(old_s.get("updated") or 0, int(ts / 1000) if ts > 1e12 else int(ts)),
                }

    def _prune_if_needed(self):
        with self._lock:
            games = self.data.get("games") or {}
            if len(games) <= MAX_GAMES:
                return
            ordered = sorted(
                games.items(),
                key=lambda kv: (kv[1].get("source") != "demo", kv[1].get("gameCreation") or 0),
                reverse=True,
            )[:MAX_GAMES]
            keep_ids = {k for k, _ in ordered}
            self.data["games"] = dict(ordered)
            pm = self.data.get("playerMatches") or {}
            for pu in list(pm.keys()):
                pm[pu] = [g for g in pm[pu] if g in keep_ids]
                if not pm[pu]:
                    del pm[pu]

    def get_game(self, game_id):
        with self._lock:
            gid = str(game_id)
            g = (self.data.get("games") or {}).get(gid) or self._ephemeral_games.get(gid)
            return dict(g) if g else None

    def _review_games(self, puuid):
        if not puuid:
            return []
        with self._lock:
            history = self.data.get("playerMatches") or {}
            games = self.data.get("games") or {}
            gids = dict.fromkeys([*history.get(puuid, []), *self._ephemeral_pm.get(puuid, [])])
            cached = [games.get(gid) or self._ephemeral_games.get(gid) for gid in gids]
        matches = []
        for game in cached:
            if is_valid_match(game):
                me = next((p for p in game["participants"] if p.get("puuid") == puuid), None)
                if me is not None:
                    matches.append((game, me))
        return sorted(matches, key=lambda pair: pair[0].get("gameCreation") or 0, reverse=True)

    @staticmethod
    def _review_match_entry(game, player, assets_mod, asset_url_fn):
        cid = player.get("championId")
        return {
            "gameId": game["gameId"],
            "gameCreation": game.get("gameCreation") or 0,
            "queueName": game.get("queueName") or "未知模式",
            "championId": cid,
            "championName": (assets_mod.hero_name(cid) if assets_mod and cid else "")
                            or player.get("championName") or str(cid or "未知英雄"),
            "iconUrl": _review_asset_url(asset_url_fn, assets_mod.hero_icon(cid)) if assets_mod and cid else "",
            "win": player.get("win"),
        }

    def list_match_reviews(self, puuid, assets_mod=None, asset_url_fn=None):
        return [
            self._review_match_entry(game, player, assets_mod, asset_url_fn)
            for game, player in self._review_games(puuid)
        ]

    def build_match_review(self, game_id, assets_mod=None, asset_url_fn=None):
        game = self.get_game(game_id)
        if not game:
            return {"ok": False, "error": "本地缓存中未找到该对局"}
        parts = game.get("participants") or []
        if not parts:
            return {"ok": False, "error": "本局没有玩家结算数据"}

        scores_map = self.all_scores_map()
        team_ids = {p.get("teamId") for p in parts}
        qid = game.get("queueId")
        is_arena = qid in ARENA_QUEUES
        has_teams = team_ids == {100, 200} and not is_arena
        seconds = game.get("durationSeconds") or 0

        rows = []
        for p in parts:
            identity = self._review_match_entry(game, p, assets_mod, asset_url_fn)
            cid = p.get("championId")
            pu = p.get("puuid") or ""
            sc = scores_map.get(pu)
            stats = {key: _review_stat(p.get(key)) for key in (*REVIEW_STATS, "cs")}
            k, d, a = stats["kills"], stats["deaths"], stats["assists"]
            dmg = stats["damage"]
            gold = stats["gold"]
            taken = stats["damageTaken"]
            mitigated = stats["damageMitigated"]
            heal = stats["heal"]
            shield_team = stats["shieldTeam"]

            augs_out = []
            for aid in dict.fromkeys(p.get("augments") or []):
                if not aid:
                    continue
                info = (assets_mod.augment(aid) or {}) if assets_mod else {}
                rarity = info.get("rarity") or ""
                local_icon = _review_asset_url(asset_url_fn, assets_mod.augment_icon(aid)) if assets_mod else ""
                augs_out.append({
                    "id": aid,
                    "name": info.get("name") or f"强化 #{aid}",
                    "rarity": rarity,
                    "rarityColor": AUGMENT_RARITY_COLOR.get(rarity, "#C8AA6E"),
                    "desc": info.get("desc") or "",
                    "iconUrl": local_icon or info.get("iconUrl") or "",
                })

            spells = []
            if assets_mod:
                for sid in (p.get("spell1Id"), p.get("spell2Id")):
                    if sid:
                        u = _review_asset_url(asset_url_fn, assets_mod.spell_icon(sid))
                        if u:
                            spells.append(u)

            heal_shield = (
                (heal or 0) + (shield_team or 0)
                if (heal is not None or shield_team is not None) else None
            )
            effective_tank = (
                (taken or 0) + (mitigated or 0)
                if taken is not None else None
            )

            rows.append({
                "teamId": p.get("teamId") if has_teams else None,
                "puuid": pu,
                "name": p.get("name") or "未知玩家",
                "tagLine": p.get("tagLine") or "",
                "championId": cid,
                "championName": identity["championName"],
                "iconUrl": identity["iconUrl"],
                "splashUrl": _review_asset_url(asset_url_fn, assets_mod.hero_splash(cid)) if (assets_mod and cid) else "",
                "spells": spells,
                "win": identity["win"],
                "subteamPlacement": p.get("subteamPlacement"),
                "score": sc.get("score") if sc else None,
                "tier": sc.get("tier") if sc else "",
                "tierColor": sc.get("tierColor") if sc else "#A8A294",
                "stats": stats,
                "kda": round((k + a) / max(1, d), 2) if None not in (k, d, a) else None,
                "goldPerMinute": round(gold * 60 / seconds) if (gold is not None and seconds > 0) else None,
                "damagePer1kGold": round(dmg * 1000 / gold) if (dmg is not None and gold and gold > 0) else None,
                "healShield": heal_shield,
                "effectiveTank": effective_tank,
                "items": [
                    {"id": iid, "iconUrl": _review_asset_url(asset_url_fn, assets_mod.item_icon(iid)) if assets_mod else ""}
                    for iid in (p.get("items") or []) if iid
                ],
                "augments": augs_out,
            })

        teams = {}
        if has_teams:
            for tid in sorted(team_ids):
                members = [row for row in rows if row["teamId"] == tid]
                totals = {}
                for key in (*CONTRIBUTION_STATS, "kills", "deaths", "assists", "gold", "damageMitigated", "heal"):
                    vals = [row["stats"][key] for row in members]
                    totals[key] = sum(vals) if None not in vals else None
                hs_vals = [row["healShield"] for row in members]
                totals["healShield"] = sum(hs_vals) if None not in hs_vals else None
                scs = [row["score"] for row in members if isinstance(row["score"], (int, float))]
                totals["avgScore"] = round(sum(scs) / len(scs)) if scs else None
                results = {row["win"] for row in members}
                teams[tid] = {"teamId": tid, "win": results.pop() if len(results) == 1 else None, "totals": totals}

        t_totals_map = self._team_totals(parts) if has_teams else {}
        if not has_teams:
            scale = max(1.0, len(parts) / 2.0)
            all_totals_scaled = {
                "kills": max(1, round(sum(int(p.get("kills") or 0) for p in parts) / scale)),
                "dmg": max(1, round(sum(int(p.get("damage") or 0) for p in parts) / scale)),
                "tank": max(1, round(sum(int(p.get("damageTaken") or 0) + 0.5 * int(p.get("damageMitigated") or 0) for p in parts) / scale)),
                "heal_shield": round(sum(int(p.get("heal") or 0) + 1.5 * int(p.get("shieldTeam") or 0) for p in parts) / scale),
                "cc": round(sum(int(p.get("ccTime") or 0) for p in parts) / scale),
            }

        for idx, row in enumerate(rows):
            totals = (teams.get(row["teamId"]) or {}).get("totals") or {}
            stats = row["stats"]
            row["contribution"] = {key: _review_percent(stats[key], totals.get(key)) for key in CONTRIBUTION_STATS}
            kp = stats["kills"] + stats["assists"] if None not in (stats["kills"], stats["assists"]) else None
            row["contribution"]["killParticipation"] = _review_percent(kp, totals.get("kills"))
            row["contribution"]["healShield"] = _review_percent(row["healShield"], totals.get("healShield"))
            row["damagePerMinute"] = round(stats["damage"] * 60 / seconds) if stats["damage"] is not None and seconds > 0 else None
            p_raw = parts[idx]
            perf_tot = (t_totals_map.get(row["teamId"]) or {}) if has_teams else all_totals_scaled
            row["perfScore"] = self._calc_perf_score(p_raw, perf_tot)
            row["eloTag"] = ""
            row["eloTagColor"] = "#A8A294"

        if has_teams:
            for tid in (100, 200):
                t_rows = sorted([r for r in rows if r["teamId"] == tid], key=lambda r: -r["perfScore"])
                t_avg = (teams.get(tid) or {}).get("totals", {}).get("avgScore")
                for rank_idx, r in enumerate(t_rows):
                    mmr = r["score"]
                    win = bool(r["win"])
                    if rank_idx == 0 and win:
                        r["eloTag"], r["eloTagColor"] = "MVP 绝对核心", "#F0B941"
                    elif rank_idx == 0 and not win:
                        r["eloTag"], r["eloTagColor"] = "SVP 尽力局", "#C586FF"
                    elif mmr and t_avg and mmr <= t_avg - 70 and rank_idx <= 1:
                        r["eloTag"], r["eloTagColor"] = "低分高能", "#2EE59D"
                    elif mmr and t_avg and mmr >= t_avg + 70 and rank_idx >= 3:
                        r["eloTag"], r["eloTagColor"] = "高分低能", "#E84057"
                    elif rank_idx <= 2:
                        r["eloTag"], r["eloTagColor"] = "稳健贡献", "#0AC8B9"
                    else:
                        r["eloTag"], r["eloTagColor"] = "承压位", "#A8A294"
        else:
            for r in rows:
                pl = r.get("subteamPlacement")
                if pl == 1:
                    r["eloTag"], r["eloTagColor"] = "第一名", "#F0B941"
                elif pl == 2:
                    r["eloTag"], r["eloTagColor"] = "前二晋级", "#2EE59D"

        missing_score_puuids = list(dict.fromkeys(r["puuid"] for r in rows if r["puuid"] and r["score"] is None))

        elo_summary = None
        if has_teams:
            b_scs = [r["score"] for r in rows if r["teamId"] == 100 and isinstance(r["score"], (int, float))]
            r_scs = [r["score"] for r in rows if r["teamId"] == 200 and isinstance(r["score"], (int, float))]
            b_avg = round(sum(b_scs) / len(b_scs)) if b_scs else None
            r_avg = round(sum(r_scs) / len(r_scs)) if r_scs else None
            diff = (b_avg - r_avg) if (b_avg is not None and r_avg is not None) else None
            blue_exp = round(100.0 / (1.0 + math.pow(10.0, -diff / 400.0)), 1) if diff is not None else None
            b_spread = (max(b_scs) - min(b_scs)) if len(b_scs) >= 2 else 0
            r_spread = (max(r_scs) - min(r_scs)) if len(r_scs) >= 2 else 0
            max_spread = max(b_spread, r_spread)
            smurf_alert = f"队内最大分差 {max_spread} 分（可能存在高分段带低分车队或炸鱼号）" if max_spread >= 320 else ""
            if diff is None:
                fair_label = "仅公开战绩模式"
                fair_desc = "开源版不包含第三方隐藏分数据源，当前展示完整战局评分与贡献度分析。"
                fair_sev = "dim"
            elif abs(diff) >= 85:
                strong = "蓝方" if diff > 0 else "红方"
                fair_label = f"明显失衡局（{strong}均分领先 {abs(diff)} 分）"
                fair_desc = f"按 Elo 模型计算蓝方赛前预期胜率 {blue_exp:.1f}%，属于强弱分明对局。"
                fair_sev = "bad"
            elif abs(diff) >= 40:
                strong = "蓝方" if diff > 0 else "红方"
                fair_label = f"轻度倾斜局（{strong}均分占优 {abs(diff)} 分）"
                fair_desc = f"蓝方赛前预期胜率 {blue_exp:.1f}%，阵容与个人发挥足以左右胜负。"
                fair_sev = "warn"
            else:
                fair_label = f"势均力敌（均分仅差 {abs(diff)} 分）"
                fair_desc = f"蓝方赛前预期胜率 {blue_exp:.1f}%，双方纸面实力接近。"
                fair_sev = "ok"
            elo_summary = {
                "blueAvg": b_avg,
                "redAvg": r_avg,
                "blueScoredCount": len(b_scs),
                "redScoredCount": len(r_scs),
                "diff": diff,
                "blueExpectedWin": blue_exp,
                "fairnessLabel": fair_label,
                "fairnessDesc": fair_desc,
                "fairnessSeverity": fair_sev,
                "smurfAlert": smurf_alert,
            }

        awards = []
        award_specs = [
            ("damage", "输出之王", lambda r: r["stats"]["damage"], lambda v: f"{v:,}"),
            ("tank", "承伤铁壁", lambda r: r["effectiveTank"] if r["effectiveTank"] is not None else r["stats"]["damageTaken"], lambda v: f"{v:,}"),
            ("cc", "控制核心", lambda r: r["stats"]["ccTime"], lambda v: f"{v:,} 秒"),
            ("support", "奶盾核心", lambda r: ((r["stats"]["healTeam"] or 0) + (r["stats"]["shieldTeam"] or 0)) if (r["stats"]["healTeam"] is not None or r["stats"]["shieldTeam"] is not None) else (r["stats"]["heal"] if (r["stats"]["heal"] or 0) >= 2000 else None), lambda v: f"{v:,}"),
            ("efficiency", "伤转之王", lambda r: r["damagePer1kGold"] if (r["stats"]["gold"] or 0) >= 3000 else None, lambda v: f"{v:,} /千金"),
        ]
        for akey, alabel, val_fn, fmt_fn in award_specs:
            best_idx, best_val = None, 0
            for idx, r in enumerate(rows):
                v = val_fn(r)
                if v is not None and v > best_val:
                    best_val = v
                    best_idx = idx
            if best_idx is not None:
                br = rows[best_idx]
                awards.append({
                    "key": akey,
                    "label": alabel,
                    "playerIndex": best_idx,
                    "championName": br["championName"],
                    "iconUrl": br["iconUrl"],
                    "teamId": br["teamId"],
                    "valueText": fmt_fn(best_val),
                })

        supports_augments = (qid in AUGMENT_QUEUES) or any(bool(r["augments"]) for r in rows)
        return {
            "ok": True,
            "match": {
                "matchId": game["gameId"],
                "gameCreation": game.get("gameCreation") or 0,
                "durationSeconds": seconds,
                "gameMode": game.get("queueName") or "未知模式",
                "queueId": qid,
                "isArena": is_arena,
                "supportsAugments": supports_augments,
            },
            "teams": list(teams.values()),
            "rows": rows,
            "elo": elo_summary,
            "awards": awards,
            "missingScorePuuids": missing_score_puuids,
        }

    # ---------------------------------------------------------- LCU 战绩同步
    def _norm_lcu_game(self, d, assets_mod=None):
        if not isinstance(d, dict) or not d.get("gameId"):
            return None
        ident_map = {}
        for ident in (d.get("participantIdentities") or []):
            if not isinstance(ident, dict):
                continue
            pl = ident.get("player") or {}
            pid = ident.get("participantId")
            if pid is not None:
                ident_map[pid] = pl

        parts = []
        for p in (d.get("participants") or []):
            pid = p.get("participantId")
            pl = ident_map.get(pid) or {}
            st = p.get("stats") or {}
            cid = p.get("championId")
            cname = (assets_mod.hero_name(cid) if assets_mod and cid else "") or str(cid or "")
            items = [int(st.get("item%d" % i) or 0) for i in range(6)]
            augs = [int(st.get("playerAugment%d" % i) or 0) for i in range(1, 7) if st.get("playerAugment%d" % i)]
            pu = pl.get("puuid") or p.get("puuid") or ""
            lane_cs = _review_stat(st.get("totalMinionsKilled"))
            jungle_cs = _review_stat(st.get("neutralMinionsKilled"))
            parts.append({
                "participantId": pid,
                "teamId": p.get("teamId"),
                "win": st.get("win") if isinstance(st.get("win"), bool) else None,
                "puuid": pu,
                "name": pl.get("gameName") or pl.get("summonerName") or p.get("summonerName") or "",
                "tagLine": pl.get("tagLine") or "",
                "championId": cid,
                "championName": cname,
                "profileIconId": int(pl.get("profileIcon") or pl.get("profileIconId") or p.get("profileIconId") or 0),
                "spell1Id": p.get("spell1Id"),
                "spell2Id": p.get("spell2Id"),
                **{key: _review_stat(st.get(field)) for key, field in REVIEW_STATS.items()},
                "cs": lane_cs + jungle_cs if None not in (lane_cs, jungle_cs) else None,
                "items": items,
                "augments": augs,
            })
        if not parts:
            return None
        qid = d.get("queueId")
        is_remake = any(
            bool((p.get("stats") or {}).get("gameEndedInEarlySurrender"))
            for p in (d.get("participants") or [])
        )
        return {
            "gameId": str(d.get("gameId")),
            "platformId": normalize_region(d.get("platformId") or ""),
            "gameCreation": d.get("gameCreation") or int(time.time() * 1000),
            "durationSeconds": int(d.get("gameDuration") or 0),
            "queueId": qid,
            "queueName": QUEUE_NAMES.get(qid) or d.get("gameMode") or "未知模式",
            "gameMode": d.get("gameMode") or "",
            "gameType": d.get("gameType") or "",
            "gameVersion": d.get("gameVersion") or "",
            "isRemake": is_remake,
            "source": "lcu",
            "participants": parts,
        }

    @staticmethod
    def _resolve_sgp_host(core, port, token, region):
        try:
            cfg = core.lcu_get(port, token, "/lol-platform-config/v1/namespaces", timeout=4)
            if isinstance(cfg, dict):
                pp = cfg.get("PlayerPreferences") or {}
                ep = (pp.get("ServiceEndpoint") or "").strip().rstrip("/")
                if ep.startswith("http"):
                    return ep
        except Exception:
            pass
        code = normalize_region(region or "")
        if code:
            return f"https://{code.lower()}-k8s-sgp.lol.qq.com:21019"
        return ""

    @staticmethod
    def _fetch_sgp_games(core, port, token, puuid, count, region, tag=None, timeout=8, max_retries=3):
        import ssl
        import urllib.error
        import urllib.request

        tok = core.lcu_get(port, token, "/lol-league-session/v1/league-session-token", timeout=4)
        if not isinstance(tok, str):
            return None
        tok = tok.strip().strip('"')
        if len(tok) < 20:
            return None

        host = HistoryStore._resolve_sgp_host(core, port, token, region)
        if not host:
            return None

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        games_out = []
        had_ok_resp = False
        start = 0
        target = max(1, min(800, int(count or 40)))
        while len(games_out) < target:
            page_sz = min(40, target - len(games_out))
            qs = f"startIndex={start}&count={page_sz}"
            if tag:
                qs += f"&tag={quote(str(tag), safe='')}"
            url = f"{host}/match-history-query/v1/products/lol/player/{quote(puuid, safe='')}/SUMMARY?{qs}"

            chunk = None
            retries = max(1, int(max_retries or 1))
            req_timeout = max(1.0, float(timeout or 8))
            for attempt in range(retries):
                try:
                    req = urllib.request.Request(url, headers={
                        "Authorization": f"Bearer {tok}",
                        "User-Agent": "LeagueOfLegendsClient",
                        "Accept": "application/json",
                    })
                    with urllib.request.urlopen(req, timeout=req_timeout, context=ctx) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    chunk = body.get("games") or []
                    had_ok_resp = True
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                        time.sleep(0.8 * (attempt + 1))
                        continue
                    chunk = None
                    break
                except Exception:
                    if attempt < retries - 1:
                        time.sleep(0.5)
                        continue
                    chunk = None
                    break

            if not isinstance(chunk, list) or not chunk:
                break
            games_out.extend(chunk)
            if len(chunk) < page_sz:
                break
            start += len(chunk)
            if len(games_out) < target:
                time.sleep(0.25)

        if games_out:
            return games_out
        return [] if (had_ok_resp and tag) else None

    def _norm_sgp_game(self, raw_entry, assets_mod=None):
        if not isinstance(raw_entry, dict):
            return None
        d = raw_entry.get("json") if isinstance(raw_entry.get("json"), dict) else raw_entry
        if not isinstance(d, dict) or not d.get("gameId"):
            return None

        parts = []
        for p in (d.get("participants") or []):
            if not isinstance(p, dict):
                continue
            cid = p.get("championId")
            cname = (assets_mod.hero_name(cid) if assets_mod and cid else "") or p.get("championName") or str(cid or "")
            items = [int(p.get(f"item{i}") or 0) for i in range(6)]
            augs = [int(p.get(f"playerAugment{i}") or 0) for i in range(1, 7) if p.get(f"playerAugment{i}")]
            lane_cs = _review_stat(p.get("totalMinionsKilled"))
            jungle_cs = _review_stat(p.get("neutralMinionsKilled"))
            pl_raw = p.get("subteamPlacement")
            placement = int(pl_raw) if isinstance(pl_raw, (int, float)) and pl_raw > 0 else None
            parts.append({
                "participantId": p.get("participantId"),
                "teamId": p.get("teamId"),
                "win": p.get("win") if isinstance(p.get("win"), bool) else None,
                "puuid": p.get("puuid") or "",
                "name": p.get("riotIdGameName") or p.get("summonerName") or "",
                "tagLine": p.get("riotIdTagline") or "",
                "championId": cid,
                "championName": cname,
                "profileIconId": int(p.get("profileIcon") or 0),
                "spell1Id": p.get("summoner1Id"),
                "spell2Id": p.get("summoner2Id"),
                "kills": _review_stat(p.get("kills")),
                "deaths": _review_stat(p.get("deaths")),
                "assists": _review_stat(p.get("assists")),
                "damage": _review_stat(p.get("totalDamageDealtToChampions")),
                "physDamage": _review_stat(p.get("physicalDamageDealtToChampions")),
                "magicDamage": _review_stat(p.get("magicDamageDealtToChampions")),
                "trueDamage": _review_stat(p.get("trueDamageDealtToChampions")),
                "allDamage": _review_stat(p.get("totalDamageDealt")),
                "damageTaken": _review_stat(p.get("totalDamageTaken")),
                "damageMitigated": _review_stat(p.get("damageSelfMitigated")),
                "heal": _review_stat(p.get("totalHeal")),
                "healTeam": _review_stat(p.get("totalHealsOnTeammates")),
                "shieldTeam": _review_stat(p.get("totalDamageShieldedOnTeammates")),
                "ccTime": _review_stat(p.get("timeCCingOthers")),
                "ccTotal": _review_stat(p.get("totalTimeCCDealt")),
                "gold": _review_stat(p.get("goldEarned")),
                "cs": lane_cs + jungle_cs if None not in (lane_cs, jungle_cs) else None,
                "items": items,
                "augments": augs,
                "subteamPlacement": placement,
            })
        if not parts:
            return None
        qid = d.get("queueId")
        is_remake = any(bool(p.get("gameEndedInEarlySurrender")) for p in (d.get("participants") or []) if isinstance(p, dict))
        return {
            "gameId": str(d.get("gameId")),
            "platformId": normalize_region(d.get("platformId") or ""),
            "gameCreation": d.get("gameCreation") or int(time.time() * 1000),
            "durationSeconds": int(d.get("gameDuration") or 0),
            "queueId": qid,
            "queueName": QUEUE_NAMES.get(qid) or d.get("gameMode") or "未知模式",
            "gameMode": d.get("gameMode") or "",
            "gameType": d.get("gameType") or "",
            "gameVersion": d.get("gameVersion") or "",
            "isRemake": is_remake,
            "source": "sgp",
            "participants": parts,
        }

    @staticmethod
    def _has_rich_stats(g):
        if not isinstance(g, dict):
            return False
        parts = g.get("participants") or []
        if not parts or not isinstance(parts[0], dict):
            return False
        return {"ccTime", "physDamage"}.issubset(parts[0])

    @staticmethod
    def _team_totals(parts):
        by_tid = {}
        for tid in (100, 200):
            arr = [p for p in parts if p.get("teamId") == tid]
            by_tid[tid] = {
                "kills": sum(int(p.get("kills") or 0) for p in arr),
                "dmg": sum(int(p.get("damage") or 0) for p in arr),
                "tank": sum(int(p.get("damageTaken") or 0) + 0.5 * int(p.get("damageMitigated") or 0) for p in arr),
                "heal_shield": sum(int(p.get("heal") or 0) + 1.5 * int(p.get("shieldTeam") or 0) for p in arr),
                "cc": sum(int(p.get("ccTime") or 0) for p in arr),
            }
        return by_tid

    @staticmethod
    def _calc_perf_score(p, totals):
        k = int(p.get("kills") or 0)
        d = int(p.get("deaths") or 0)
        a = int(p.get("assists") or 0)
        dmg = int(p.get("damage") or 0)
        taken = int(p.get("damageTaken") or 0)
        mitigated = int(p.get("damageMitigated") or 0)
        heal = int(p.get("heal") or 0)
        shield_team = int(p.get("shieldTeam") or 0)
        cc = int(p.get("ccTime") or 0)

        kda = (k + a) / max(1, d)
        kp = (k + a) / max(1, totals.get("kills") or 0)
        dmg_share = dmg / max(1, totals.get("dmg") or 0)
        tank_share = (taken + 0.5 * mitigated) / max(1, totals.get("tank") or 0)
        th_tot = totals.get("heal_shield") or 0
        sup_share = (heal + 1.5 * shield_team) / max(1, th_tot) if th_tot >= 2000 else 0.0
        cc_tot = totals.get("cc") or 0
        cc_share = cc / max(1, cc_tot) if cc_tot >= 15 else 0.0

        kda_pts = min(26.0, kda * 4.8)
        kp_pts = kp * 20.0
        dmg_pts = min(28.0, dmg_share * 92.0)
        utility_pts = max(min(20.0, tank_share * 56.0), min(20.0, sup_share * 52.0))
        cc_pts = min(16.0, cc_share * 44.0)
        perf = min(100.0, max(10.0, kda_pts + kp_pts + dmg_pts + utility_pts + cc_pts - d * 0.7))
        return round(perf, 1)

    def fetch_ranked_stats(self, core, puuid, port=None, token=None):
        """从 LCU 获取单双排/灵活组排段位并写入本地玩家缓存。"""
        if not puuid:
            return None
        if port is None or token is None:
            got = core.find_lcu()
            if not got:
                return None
            port, token = got
        raw = core.lcu_get(port, token, "/lol-ranked/v1/ranked-stats/%s" % quote(puuid, safe=""), timeout=4)
        if not isinstance(raw, dict):
            return None
        qmap = raw.get("queueMap") if isinstance(raw.get("queueMap"), dict) else {}
        if not qmap and isinstance(raw.get("queues"), list):
            for q in raw["queues"]:
                if isinstance(q, dict) and q.get("queueType"):
                    qmap[q["queueType"]] = q

        def _fmt_q(q):
            if not isinstance(q, dict):
                return None
            tier_en = str(q.get("tier") or "").upper()
            cn = RANK_TIER_CN.get(tier_en, tier_en or "未定级")
            div = str(q.get("division") or "")
            if div in ("NA", "NONE"):
                div = ""
            lp = int(q.get("leaguePoints") or 0)
            wins = int(q.get("wins") or 0)
            losses = int(q.get("losses") or 0)
            if cn == "未定级":
                lbl = "未定级"
            elif cn in ("王者", "宗师", "大师"):
                lbl = "%s %d胜点" % (cn, lp)
            else:
                lbl = "%s%s %d胜点" % (cn, div, lp)
            return {
                "tier": cn,
                "tierEn": tier_en,
                "division": div,
                "lp": lp,
                "wins": wins,
                "losses": losses,
                "label": lbl,
                "color": TIER_COLOR.get(cn, "#A8A294"),
            }

        ranked = {
            "solo": _fmt_q(qmap.get("RANKED_SOLO_5x5")),
            "flex": _fmt_q(qmap.get("RANKED_FLEX_SR")),
            "updated": int(time.time()),
        }
        with self._lock:
            is_self = puuid == (self.data.get("selfPuuid") or "")
            target_map = self.data.setdefault("summoners", {}) if is_self else self._ephemeral_summoners
            s = target_map.setdefault(puuid, {"puuid": puuid})
            s["ranked"] = ranked
            if is_self:
                self._save()
        return ranked

    def sync_summoner_history(self, core, puuid=None, count=20, region="HN1", assets_mod=None, tag=None):
        got = core.find_lcu()
        if not got:
            target = puuid or self.data.get("selfPuuid") or ""
            return {
                "ok": True,
                "offline": True,
                "puuid": target,
                "added": 0,
                "detectedRegion": None,
                "stats": self.stats(),
            }
        port, token = got
        detected = detect_lcu_platform(core, port, token)
        use_region = detected or normalize_region(region) or "HN1"

        if not puuid:
            me = core.lcu_get(port, token, "/lol-summoner/v1/current-summoner", timeout=6)
            if not isinstance(me, dict) or not me.get("puuid"):
                return {"ok": False, "error": "无法读取当前登录召唤师"}
            puuid = me["puuid"]
            with self._lock:
                self.data["selfPuuid"] = puuid
                old_s = (self.data.get("summoners") or {}).get(puuid) or {}
                self.data.setdefault("summoners", {})[puuid] = {
                    "puuid": puuid,
                    "name": me.get("gameName") or me.get("displayName") or old_s.get("name") or "",
                    "tagLine": me.get("tagLine") or old_s.get("tagLine") or "",
                    "level": me.get("summonerLevel") or old_s.get("level") or 0,
                    "profileIconId": me.get("profileIconId") or old_s.get("profileIconId") or 0,
                    "region": use_region,
                    "ranked": old_s.get("ranked"),
                    "updated": int(time.time()),
                }

        target_count = max(1, min(800, int(count or 40)))
        is_self = (not puuid) or (puuid == (self.data.get("selfPuuid") or ""))
        added = 0
        newest_platform = ""
        sync_source = "lcu"

        if tag == "arena":
            sgp_1750 = self._fetch_sgp_games(core, port, token, puuid, target_count, use_region, tag="q_1750") or []
            sgp_1700 = self._fetch_sgp_games(core, port, token, puuid, target_count, use_region, tag="q_1700") or []
            sgp_raw = sgp_1750 + sgp_1700
        else:
            sgp_raw = self._fetch_sgp_games(core, port, token, puuid, target_count, use_region, tag=tag)

        if sgp_raw is not None and (sgp_raw or tag):
            sync_source = "sgp"
            for entry in sgp_raw:
                norm = self._norm_sgp_game(entry, assets_mod=assets_mod)
                if not norm:
                    continue
                gid = norm["gameId"]
                with self._lock:
                    existing = self.data.get("games") or {}
                    cached_g = existing.get(gid) or (None if is_self else self._ephemeral_games.get(gid))
                    need_write = (
                        not self._has_rich_stats(cached_g)
                        or "allDamage" not in cached_g["participants"][0]
                        or (norm["participants"][0].get("subteamPlacement") is not None and cached_g["participants"][0].get("subteamPlacement") is None)
                    )
                if need_write:
                    if not newest_platform and norm.get("platformId"):
                        newest_platform = norm["platformId"]
                    self._upsert_game(norm, persist=is_self)
                    added += 1
        else:
            games_raw = []
            beg = 0
            while len(games_raw) < target_count:
                page_sz = min(20, target_count - len(games_raw))
                end = beg + page_sz - 1
                url = "/lol-match-history/v1/products/lol/%s/matches?begIndex=%d&endIndex=%d" % (
                    quote(puuid, safe=""), beg, end)
                hist = core.lcu_get(port, token, url, timeout=10)
                chunk = ((hist or {}).get("games") or {})
                if isinstance(chunk, dict):
                    chunk = chunk.get("games") or []
                if not isinstance(chunk, list) or not chunk:
                    break
                games_raw.extend(chunk)
                if len(chunk) < page_sz:
                    break
                beg += len(chunk)

            missing_ids = []
            seen_gids = set()
            with self._lock:
                existing = self.data.get("games") or {}
                for g in games_raw:
                    gid = str((g or {}).get("gameId") or "")
                    if gid and gid not in seen_gids:
                        cached_g = existing.get(gid) or (None if is_self else self._ephemeral_games.get(gid))
                        if not self._has_rich_stats(cached_g) or "allDamage" not in cached_g["participants"][0]:
                            seen_gids.add(gid)
                            missing_ids.append(gid)

            if missing_ids:
                def _fetch(gid):
                    d = core.lcu_get(port, token, "/lol-match-history/v1/games/%s" % gid, timeout=6)
                    return self._norm_lcu_game(d, assets_mod=assets_mod)

                with ThreadPoolExecutor(max_workers=8) as ex:
                    futs = [ex.submit(_fetch, gid) for gid in missing_ids[:target_count]]
                    for fu in as_completed(futs):
                        try:
                            norm = fu.result()
                            if norm:
                                if not newest_platform and norm.get("platformId"):
                                    newest_platform = norm["platformId"]
                                self._upsert_game(norm, persist=is_self)
                                added += 1
                        except Exception:
                            pass

        final_region = detected or newest_platform or use_region
        try:
            self.fetch_ranked_stats(core, puuid, port=port, token=token)
        except Exception:
            pass

        with self._lock:
            if is_self:
                if puuid and puuid in (self.data.get("summoners") or {}):
                    self.data["summoners"][puuid]["region"] = final_region
                self.data["lastSync"] = int(time.time())
                self._prune_if_needed()
                self._save()
            else:
                self._ephemeral_summoners.setdefault(puuid, {"puuid": puuid})["region"] = final_region

        return {
            "ok": True,
            "offline": False,
            "puuid": puuid,
            "added": added,
            "source": sync_source,
            "detectedRegion": detected or newest_platform or None,
            "stats": self.stats(),
        }

    def lookup_summoner(self, core, query):
        kw = (query or "").strip()
        if not kw:
            return {"ok": False, "error": "请输入召唤师名称（如 玩家#1234）"}

        kl = kw.lower()
        matches = []
        with self._lock:
            for pu, s in (self.data.get("summoners") or {}).items():
                full = ("%s#%s" % (s.get("name") or "", s.get("tagLine") or "")).strip("#").lower()
                if kl == pu.lower() or kl in (s.get("name") or "").lower() or kl in full:
                    matches.append(dict(s))

        # 完整 Riot ID 或 PUUID 唯一命中时，无需等待客户端。
        exact = [
            entry for entry in matches
            if str(entry.get("puuid") or "").lower() == kl
            or ("#" in kw and entry.get("tagLine") and
                ("%s#%s" % (entry.get("name") or "", entry["tagLine"])).lower() == kl)
        ]
        if len(exact) == 1:
            return {"ok": True, "matches": exact}

        # 若客户端在线，尝试 Riot ID / 召唤师名实时查询
        got = core.find_lcu()
        if got:
            port, token = got
            live = None
            if "#" in kw:
                gn, tl = kw.split("#", 1)
                res = core.lcu_get(
                    port, token,
                    "/lol-summoner/v1/alias/lookup?gameName=%s&tagLine=%s" % (
                        quote(gn.strip(), safe=""), quote(tl.strip(), safe="")),
                    timeout=5,
                )
                if isinstance(res, dict) and res.get("puuid"):
                    live = res
            elif len(kw) >= 32 and "-" in kw:
                res = core.lcu_get(port, token, "/lol-summoner/v2/summoners/puuid/%s" % quote(kw, safe=""), timeout=5)
                if isinstance(res, dict) and res.get("puuid"):
                    live = res
            else:
                res = core.lcu_get(port, token, "/lol-summoner/v1/summoners?name=%s" % quote(kw, safe=""), timeout=5)
                if isinstance(res, dict) and res.get("puuid"):
                    live = res

            if live and live.get("puuid"):
                with self._lock:
                    old_s = (self.data.get("summoners") or {}).get(live["puuid"]) or {}
                    rec = {
                        "puuid": live["puuid"],
                        "name": live.get("gameName") or live.get("displayName") or old_s.get("name") or kw,
                        "tagLine": live.get("tagLine") or old_s.get("tagLine") or "",
                        "level": live.get("summonerLevel") or old_s.get("level") or 0,
                        "profileIconId": live.get("profileIconId") or old_s.get("profileIconId") or 0,
                        "region": old_s.get("region") or "",
                        "ranked": old_s.get("ranked"),
                        "updated": int(time.time()),
                    }
                    self.data.setdefault("summoners", {})[rec["puuid"]] = rec
                    self._save()
                matches = [rec] + [m for m in matches if m.get("puuid") != rec["puuid"]]

        if not matches and len(kw) >= 32:
            matches.append({"puuid": kw, "name": kw[:12] + "…", "tagLine": "", "level": 0})

        return {"ok": True, "matches": matches[:20]}

    def ensure_summoner_meta(self, core, puuid, port=None, token=None):
        """若召唤师缺少头像/等级且客户端在线，从 LCU 补全并缓存。"""
        if not puuid:
            return
        with self._lock:
            s = (self.data.get("summoners") or {}).get(puuid) or self._ephemeral_summoners.get(puuid) or {}
            if s.get("profileIconId") and s.get("level"):
                return
        if port is None or token is None:
            got = core.find_lcu()
            if not got:
                return
            port, token = got
        res = core.lcu_get(port, token, "/lol-summoner/v2/summoners/puuid/%s" % quote(puuid, safe=""), timeout=3)
        if not isinstance(res, dict) or not res.get("puuid"):
            return
        with self._lock:
            is_self = puuid == (self.data.get("selfPuuid") or "")
            target_map = self.data.setdefault("summoners", {}) if is_self else self._ephemeral_summoners
            cur = target_map.setdefault(puuid, {"puuid": puuid})
            if res.get("profileIconId"):
                cur["profileIconId"] = int(res["profileIconId"])
            if res.get("summonerLevel"):
                cur["level"] = int(res["summonerLevel"])
            if res.get("gameName") or res.get("displayName"):
                cur["name"] = res.get("gameName") or res.get("displayName")
            if res.get("tagLine"):
                cur["tagLine"] = res.get("tagLine")
            if is_self:
                self._save()

    # ---------------------------------------------------------- 快速状态（浮窗/对局用）
    def get_player_quick_form(self, puuid):
        if not puuid:
            return None
        with self._lock:
            gids = (self.data.get("playerMatches") or {}).get(puuid) or []
            if not gids:
                return None
            games = self.data.get("games") or {}
            recs = []
            for gid in gids:
                g = games.get(gid)
                if not is_valid_match(g):
                    continue
                for p in (g.get("participants") or []):
                    if p.get("puuid") == puuid:
                        recs.append(p)
                        break
                if len(recs) >= 15:
                    break
        if not recs:
            return None
        wins = sum(1 for r in recs if r.get("win"))
        first_win = bool(recs[0].get("win"))
        streak = 0
        for r in recs:
            if bool(r.get("win")) == first_win:
                streak += 1
            else:
                break
        if not first_win:
            streak = -streak
        kda_sum = sum((r["kills"] + r["assists"]) / max(1, r["deaths"]) for r in recs)
        return {
            "games": len(recs),
            "wins": wins,
            "winRate": round(wins * 100.0 / len(recs), 1),
            "streak": streak,
            "avgKda": round(kda_sum / len(recs), 2),
        }

    # ---------------------------------------------------------- 个人档案与 ELO 诊断
    def build_profile(self, puuid, assets_mod=None, asset_url_fn=None, limit=500, *, compact=False):
        def _u(local_p):
            return asset_url_fn(local_p) if (asset_url_fn and local_p) else ""

        with self._lock:
            summ = dict((self.data.get("summoners") or {}).get(puuid) or {})
            eph_s = self._ephemeral_summoners.get(puuid) or {}
            for k, v in eph_s.items():
                if v or k not in summ:
                    summ[k] = v
            if not summ:
                summ = {"puuid": puuid, "name": puuid[:12], "tagLine": ""}
            gids_disk = list((self.data.get("playerMatches") or {}).get(puuid) or [])
            gids_mem = list(self._ephemeral_pm.get(puuid) or [])
            gids = list(dict.fromkeys(gids_mem + gids_disk))
            games_disk = self.data.get("games") or {}
            scores_map = {k: dict(v) for k, v in (self.data.get("scores") or {}).items()}
            raw_games = []
            for g in gids:
                obj = self._ephemeral_games.get(g) or games_disk.get(g)
                if obj and is_valid_match(obj):
                    raw_games.append(obj)

        raw_games.sort(key=lambda g: g.get("gameCreation") or 0, reverse=True)
        my_score = scores_map.get(puuid)
        plat = summ.get("region") or next((g.get("platformId") for g in raw_games if g.get("platformId")), "")
        if plat:
            summ["region"] = normalize_region(plat)
            summ["regionLabel"] = region_label(plat)
        else:
            summ["regionLabel"] = ""
        ic_id = int(summ.get("profileIconId") or 0)
        summ["profileIconId"] = ic_id
        summ["iconUrl"] = ("/__profileicon/%d" % ic_id) if ic_id > 0 else ""

        # 聚合统计（最多近 limit 局）
        recent = raw_games[:max(1, int(limit or 500))]
        wins = k_sum = d_sum = a_sum = dmg_sum = taken_sum = heal_sum = kp_sum = cc_sum = 0
        champ_agg = {}
        co_agg = {}
        matches_out = []
        elo_rows = []  # 按时间从旧到新用于检测连胜后匹配变化

        for g in recent:
            parts = g.get("participants") or []
            me = next((p for p in parts if p.get("puuid") == puuid), None)
            if not me:
                continue
            my_tid = me.get("teamId")
            team_dmg = sum((p.get("damage") or 0) for p in parts if p.get("teamId") == my_tid)
            team_kills = sum((p.get("kills") or 0) for p in parts if p.get("teamId") == my_tid)
            my_kp = round(((me.get("kills") or 0) + (me.get("assists") or 0)) * 100 / max(1, team_kills))
            win = bool(me.get("win"))
            if win:
                wins += 1
            k_sum += me.get("kills") or 0
            d_sum += me.get("deaths") or 0
            a_sum += me.get("assists") or 0
            dmg_sum += me.get("damage") or 0
            taken_sum += me.get("damageTaken") or 0
            heal_sum += me.get("heal") or 0
            kp_sum += my_kp
            cc_sum += me.get("ccTime") or 0

            cid = me.get("championId")
            if cid:
                ca = champ_agg.setdefault(cid, {
                    "id": cid,
                    "name": me.get("championName") or (assets_mod.hero_name(cid) if assets_mod else str(cid)),
                    "iconUrl": _u(assets_mod.hero_icon(cid)) if assets_mod else "",
                    "games": 0, "wins": 0, "kdaSum": 0.0,
                })
                ca["games"] += 1
                if win:
                    ca["wins"] += 1
                ca["kdaSum"] += (me["kills"] + me["assists"]) / max(1, me["deaths"])

            # 同场玩家统计
            for p in parts:
                opu = p.get("puuid")
                if not opu or opu == puuid:
                    continue
                co = co_agg.setdefault(opu, {
                    "puuid": opu,
                    "name": p.get("name") or opu[:8],
                    "tagLine": p.get("tagLine") or "",
                    "games": 0, "sameTeamGames": 0, "sameTeamWins": 0,
                })
                co["games"] += 1
                if p.get("teamId") == my_tid:
                    co["sameTeamGames"] += 1
                    if win:
                        co["sameTeamWins"] += 1

            # 队伍隐藏分分析
            my_sc = [scores_map[p["puuid"]]["score"] for p in parts
                     if p.get("teamId") == my_tid and (scores_map.get(p.get("puuid")) or {}).get("score")]
            th_sc = [scores_map[p["puuid"]]["score"] for p in parts
                     if p.get("teamId") != my_tid and (scores_map.get(p.get("puuid")) or {}).get("score")]
            my_avg = round(sum(my_sc) / len(my_sc)) if my_sc else None
            th_avg = round(sum(th_sc) / len(th_sc)) if th_sc else None
            diff = (my_avg - th_avg) if (my_avg is not None and th_avg is not None) else None
            exp_win = round(100.0 / (1.0 + math.pow(10.0, -diff / 400.0)), 1) if diff is not None else None

            # 是否为尽力局（输了但本队伤害前2或KDA>=3.0）
            team_sorted = sorted([p for p in parts if p.get("teamId") == my_tid], key=lambda x: -(x.get("damage") or 0))
            dmg_rank = next((idx + 1 for idx, x in enumerate(team_sorted) if x.get("puuid") == puuid), 5)
            kda_val = round((me["kills"] + me["assists"]) / max(1, me["deaths"]), 2)
            hard_carry_loss = (not win) and (dmg_rank <= 2 or kda_val >= 3.0)

            if diff is not None:
                elo_rows.append({
                    "gameId": g["gameId"],
                    "win": win,
                    "myAvg": my_avg,
                    "theirAvg": th_avg,
                    "diff": diff,
                    "expectedWin": exp_win,
                    "hardCarryLoss": hard_carry_loss,
                    "heroName": me.get("championName") or "",
                })

            t_totals = self._team_totals(parts)
            my_perf = self._calc_perf_score(me, t_totals.get(my_tid) or {})
            rich_ok = self._has_rich_stats(g)
            if compact:
                # Keep clickable names and IDs for collapsed rows and batch score lookups.
                detail = {"roster": [
                    {"puuid": p.get("puuid") or "", "teamId": p.get("teamId"),
                     "name": p.get("name") or "",
                     "iconUrl": _u(assets_mod.hero_icon(p["championId"])) if assets_mod and p.get("championId") else ""}
                    for p in parts
                ]}
            else:
                detail = self._build_match_detail(parts, scores_map, assets_mod, _u, t_totals)

            c_meta_raw = assets_mod.champion(cid) if (assets_mod and cid and hasattr(assets_mod, "champion")) else None
            c_meta = c_meta_raw if isinstance(c_meta_raw, dict) else {}
            matches_out.append({
                "gameId": g["gameId"],
                "gameCreation": g.get("gameCreation") or 0,
                "durationSeconds": g.get("durationSeconds") or 0,
                "queueId": g.get("queueId"),
                "queueName": QUEUE_NAMES.get(g.get("queueId")) or g.get("queueName") or "未知模式",
                "source": g.get("source") or "lcu",
                "hasRichStats": rich_ok,
                "win": win,
                "championId": cid,
                "championName": c_meta.get("name") or me.get("championName") or "",
                "championTitle": c_meta.get("title") or "",
                "championAlias": c_meta.get("alias") or "",
                "iconUrl": _u(assets_mod.hero_icon(cid)) if (assets_mod and cid) else "",
                "spells": [
                    _u(assets_mod.spell_icon(sid)) if (assets_mod and sid) else ""
                    for sid in (me.get("spell1Id"), me.get("spell2Id")) if sid
                ],
                "kills": me.get("kills") or 0,
                "deaths": me.get("deaths") or 0,
                "assists": me.get("assists") or 0,
                "kda": kda_val,
                "killParticipation": my_kp,
                "perfScore": my_perf,
                "damage": me.get("damage") or 0,
                "damageShare": round((me.get("damage") or 0) * 100.0 / max(1, team_dmg), 1),
                "damageTaken": me.get("damageTaken") or 0,
                "heal": me.get("heal") or 0,
                "ccTime": int(me.get("ccTime") or 0),
                "gold": me.get("gold") or 0,
                "items": [
                    {"id": iid, "iconUrl": _u(assets_mod.item_icon(iid)) if (assets_mod and iid) else ""}
                    for iid in (me.get("items") or [])
                ],
                "subteamPlacement": me.get("subteamPlacement"),
                "augments": [
                    {
                        "id": aid,
                        "name": ((assets_mod.augment(aid) or {}).get("name") if assets_mod else "") or f"旧版符文 #{aid}",
                        "rarity": ((assets_mod.augment(aid) or {}).get("rarity") if assets_mod else "") or "",
                        "iconUrl": (_u(assets_mod.augment_icon(aid)) if assets_mod else "") or (((assets_mod.augment(aid) or {}).get("iconUrl") if assets_mod else "") or ""),
                    }
                    for aid in (me.get("augments") or []) if aid
                ],
                "myTeamAvg": my_avg,
                "theirTeamAvg": th_avg,
                "eloDiff": diff,
                "expectedWin": exp_win,
                "hardCarryLoss": hard_carry_loss,
                **detail,
            })

        n_games = len(matches_out)
        qf = self.get_player_quick_form(puuid) or {"streak": 0}
        top_champs = sorted(champ_agg.values(), key=lambda x: (-x["games"], -x["wins"]))[:6]
        for ch in top_champs:
            ch["winRate"] = round(ch["wins"] * 100.0 / max(1, ch["games"]), 1)
            ch["avgKda"] = round(ch["kdaSum"] / max(1, ch["games"]), 2)

        co_list = sorted(co_agg.values(), key=lambda x: (-x["games"], -x["sameTeamGames"]))[:8]
        for co in co_list:
            co["sameTeamWinRate"] = round(co["sameTeamWins"] * 100.0 / max(1, co["sameTeamGames"]), 1) if co["sameTeamGames"] else 0
            sc = scores_map.get(co["puuid"])
            co["score"] = sc.get("score") if sc else None
            co["tierColor"] = sc.get("tierColor") if sc else "#A8A294"

        # 个人 ELO 匹配机制诊断
        elo_summary = self._summarize_player_elo(elo_rows)

        return {
            "ok": True,
            "summoner": summ,
            "score": my_score,
            "totalGames": len(raw_games),
            "summary": {
                "games": n_games,
                "wins": wins,
                "losses": n_games - wins,
                "winRate": round(wins * 100.0 / max(1, n_games), 1) if n_games else 0.0,
                "avgKills": round(k_sum / max(1, n_games), 1),
                "avgDeaths": round(d_sum / max(1, n_games), 1),
                "avgAssists": round(a_sum / max(1, n_games), 1),
                "avgKda": round((k_sum + a_sum) / max(1, d_sum), 2) if n_games else 0.0,
                "avgDamage": round(dmg_sum / max(1, n_games)),
                "avgDamageTaken": round(taken_sum / max(1, n_games)),
                "avgHeal": round(heal_sum / max(1, n_games)),
                "avgKp": round(kp_sum / max(1, n_games)) if n_games else 0,
                "avgCc": round(cc_sum / max(1, n_games), 1) if n_games else 0.0,
                "streak": qf.get("streak") or 0,
            },
            "eloSummary": elo_summary,
            "topChamps": top_champs,
            "coPlayers": co_list,
            "matches": matches_out,
        }

    def build_match_detail(self, game_id, assets_mod=None, asset_url_fn=None):
        # A single local cache lookup; expanding a card never triggers client sync.
        key = str(game_id or "")
        with self._lock:
            game = self._ephemeral_games.get(key) or (self.data.get("games") or {}).get(key)
            if not is_valid_match(game):
                return None
            parts = game.get("participants") or []
            all_scores = self.data.get("scores") or {}
            scores = {p["puuid"]: dict(all_scores[p["puuid"]]) for p in parts if p.get("puuid") in all_scores}

        def icon(path):
            return asset_url_fn(path) if asset_url_fn and path else ""

        return self._build_match_detail(parts, scores, assets_mod, icon, self._team_totals(parts))

    def _build_match_detail(self, parts, scores_map, assets_mod, _u, t_totals):
        max_dmg = max([p.get("damage") or 0 for p in parts] or [1]) or 1
        max_taken = max([p.get("damageTaken") or 0 for p in parts] or [1]) or 1
        max_heal = max([p.get("heal") or 0 for p in parts] or [1]) or 1
        max_cc = max([p.get("ccTime") or 0 for p in parts] or [1]) or 1
        roster = []
        for p in parts:
            pcid = p.get("championId")
            psc = scores_map.get(p.get("puuid") or "")
            ptid = p.get("teamId")
            pt_dmg = sum((x.get("damage") or 0) for x in parts if x.get("teamId") == ptid)
            pt_taken = sum((x.get("damageTaken") or 0) for x in parts if x.get("teamId") == ptid)
            pt_kills = sum((x.get("kills") or 0) for x in parts if x.get("teamId") == ptid)
            pd = int(p.get("physDamage") or 0)
            md = int(p.get("magicDamage") or 0)
            td = int(p.get("trueDamage") or 0)
            dsum = pd + md + td
            pk = p.get("kills") or 0
            pa = p.get("assists") or 0
            roster.append({
                "puuid": p.get("puuid") or "",
                "teamId": ptid,
                "win": bool(p.get("win")),
                "name": p.get("name") or "",
                "tagLine": p.get("tagLine") or "",
                "championId": pcid,
                "championName": p.get("championName") or "",
                "iconUrl": _u(assets_mod.hero_icon(pcid)) if (assets_mod and pcid) else "",
                "kills": pk,
                "deaths": p.get("deaths") or 0,
                "assists": pa,
                "kda": round((pk + pa) / max(1, p.get("deaths") or 0), 2),
                "killParticipation": round((pk + pa) * 100 / max(1, pt_kills)),
                "perfScore": self._calc_perf_score(p, t_totals.get(ptid) or {}),
                "damage": p.get("damage") or 0,
                "damageShare": round((p.get("damage") or 0) * 100.0 / max(1, pt_dmg), 1),
                "physDamage": pd,
                "magicDamage": md,
                "trueDamage": td,
                "physPct": round(pd * 100.0 / dsum, 1) if dsum else 0.0,
                "magicPct": round(md * 100.0 / dsum, 1) if dsum else 0.0,
                "truePct": round(td * 100.0 / dsum, 1) if dsum else 0.0,
                "damageTaken": p.get("damageTaken") or 0,
                "damageTakenShare": round((p.get("damageTaken") or 0) * 100.0 / max(1, pt_taken), 1),
                "damageMitigated": p.get("damageMitigated") or 0,
                "heal": p.get("heal") or 0,
                "healTeam": p.get("healTeam") or 0,
                "shieldTeam": p.get("shieldTeam") or 0,
                "ccTime": int(p.get("ccTime") or 0),
                "ccTotal": int(p.get("ccTotal") or 0),
                "gold": p.get("gold") or 0,
                "score": psc.get("score") if psc else None,
                "tier": psc.get("tier") if psc else "",
                "tierColor": psc.get("tierColor") if psc else "#A8A294",
                "items": [
                    {"id": iid, "iconUrl": _u(assets_mod.item_icon(iid)) if (assets_mod and iid) else ""}
                    for iid in (p.get("items") or []) if iid
                ],
            })

        return {"roster": roster, "maxDamage": max_dmg, "maxTaken": max_taken,
                "maxHeal": max_heal, "maxCc": max_cc}

    def _summarize_player_elo(self, elo_rows):
        if not elo_rows:
            return {
                "analyzedGames": 0,
                "verdictTitle": "公开战绩模式",
                "verdictDesc": "开源版不包含第三方隐藏分数据源，当前仅基于本地公开战绩统计表现与胜率。",
                "severity": "dim",
                "avgDiff": 0,
                "unfavoredGames": 0,
                "hardCarryLosses": 0,
                "afterWinStreakDiff": None,
                "trend": [],
            }
        # elo_rows 目前是新到旧，反转为旧到新计算连胜后匹配分差
        chrono = list(reversed(elo_rows))
        after_streak = []
        cur_streak = 0
        for row in chrono:
            if cur_streak >= 2:
                after_streak.append(row["diff"])
            cur_streak = (cur_streak + 1) if row["win"] else 0

        avg_diff = round(sum(r["diff"] for r in elo_rows) / len(elo_rows), 1)
        unfavored = sum(1 for r in elo_rows if r["diff"] <= -40)
        losses = sum(1 for r in elo_rows if not r["win"])
        hc_losses = sum(1 for r in elo_rows if r["hardCarryLoss"])
        after_diff = round(sum(after_streak) / len(after_streak), 1) if after_streak else None

        if avg_diff <= -45 or (after_diff is not None and after_diff <= -60):
            sev = "bad"
            title = "高强度 ELO 平衡中（逆风局偏多）"
            desc = "近 %d 局平均队伍分差 %+.0f，%d 局处于明显劣势匹配%s。" % (
                len(elo_rows), avg_diff, unfavored,
                ("，连胜后均分差 %+.0f" % after_diff) if after_diff is not None else "")
        elif hc_losses >= max(2, losses // 2) and losses >= 2:
            sev = "warn"
            title = "尽力局偏多 · 队友承载波动大"
            desc = "败局中有 %d/%d 场打出队内核心输出或高 KDA，存在典型 ELO 补位压力。" % (hc_losses, losses)
        elif avg_diff >= 35:
            sev = "ok"
            title = "匹配环境友好（均分占优）"
            desc = "近 %d 局我方平均隐藏分高于对面 %+.0f 分，整体对局节奏舒适。" % (len(elo_rows), avg_diff)
        else:
            sev = "ok"
            title = "匹配分差均衡"
            desc = "近 %d 局双方平均隐藏分差 %+.0f 分，符合正常 ELO 区间。" % (len(elo_rows), avg_diff)

        return {
            "analyzedGames": len(elo_rows),
            "verdictTitle": title,
            "verdictDesc": desc,
            "severity": sev,
            "avgDiff": avg_diff,
            "unfavoredGames": unfavored,
            "hardCarryLosses": hc_losses,
            "afterWinStreakDiff": after_diff,
            "trend": elo_rows[:15],
        }

    # ---------------------------------------------------------- 单局深度复盘与 ELO 裁决
    def analyze_match_elo(self, game, scores_map=None, assets_mod=None, asset_url_fn=None):
        def _u(local_p):
            return asset_url_fn(local_p) if (asset_url_fn and local_p) else ""

        smap = scores_map if scores_map is not None else self.all_scores_map()
        parts = game.get("participants") or []
        by_team = {100: [], 200: []}
        for p in parts:
            tid = 100 if p.get("teamId") == 100 else 200
            by_team[tid].append(p)

        team_stats = {}
        for tid in (100, 200):
            arr = by_team[tid]
            scs = [(smap.get(p.get("puuid") or "") or {}).get("score") for p in arr]
            scs = [x for x in scs if isinstance(x, (int, float))]
            team_stats[tid] = {
                "teamId": tid,
                "avgScore": round(sum(scs) / len(scs)) if scs else None,
                "minScore": min(scs) if scs else None,
                "maxScore": max(scs) if scs else None,
                "spread": (max(scs) - min(scs)) if len(scs) >= 2 else 0,
                "scoredCount": len(scs),
                "totalDamage": sum((p.get("damage") or 0) for p in arr),
            }

        b_avg = team_stats[100]["avgScore"]
        r_avg = team_stats[200]["avgScore"]
        diff = (b_avg - r_avg) if (b_avg is not None and r_avg is not None) else None
        blue_exp = round(100.0 / (1.0 + math.pow(10.0, -diff / 400.0)), 1) if diff is not None else None

        max_spread = max(team_stats[100]["spread"], team_stats[200]["spread"])
        smurf_alert = ""
        if max_spread >= 320:
            smurf_alert = "队内最大分差 %d 分（可能存在高分段带低分车队或炸鱼号）" % max_spread

        if diff is None:
            fair_label = "仅公开战绩模式"
            fair_desc = "当前仅展示了基础战局数据（开源版不含第三方隐藏分数据源）。"
            fair_sev = "dim"
        elif abs(diff) >= 85:
            strong = "蓝方" if diff > 0 else "红方"
            fair_label = "明显失衡局（%s均分领先 %d 分）" % (strong, abs(diff))
            fair_desc = "按 Elo 模型计算蓝方赛前预期胜率 %.1f%%，属于强弱分明对局。" % blue_exp
            fair_sev = "bad"
        elif abs(diff) >= 40:
            strong = "蓝方" if diff > 0 else "红方"
            fair_label = "轻度倾斜局（%s均分占优 %d 分）" % (strong, abs(diff))
            fair_desc = "蓝方赛前预期胜率 %.1f%%，阵容与个人发挥足以左右胜负。" % blue_exp
            fair_sev = "warn"
        else:
            fair_label = "势均力敌（均分仅差 %d 分）" % abs(diff)
            fair_desc = "蓝方赛前预期胜率 %.1f%%，双方纸面实力非常接近。" % blue_exp
            fair_sev = "ok"

        # 计算每位玩家综合表现分（0~100，综合 KDA/参团/输出/承伤/治疗护盾/控制）并评出 MVP / SVP
        t_totals_map = self._team_totals(parts)
        players_out = []
        for tid in (100, 200):
            arr = by_team[tid]
            tot_dmg = max(1, team_stats[tid]["totalDamage"])
            t_avg = team_stats[tid]["avgScore"]
            t_tot = t_totals_map.get(tid) or {}
            scored_rows = []
            for p in arr:
                k = p.get("kills") or 0
                d = p.get("deaths") or 0
                a = p.get("assists") or 0
                dmg = p.get("damage") or 0
                kda = (k + a) / max(1, d)
                share = dmg / tot_dmg
                perf = self._calc_perf_score(p, t_tot)
                scored_rows.append((perf, p, kda, share))
            scored_rows.sort(key=lambda x: -x[0])

            for rank_idx, (perf, p, kda, share) in enumerate(scored_rows):
                pu = p.get("puuid") or ""
                sc = smap.get(pu)
                mmr = sc.get("score") if sc else None
                win = bool(p.get("win"))
                if rank_idx == 0 and win:
                    tag, tcol = "MVP 绝对核心", "#F0B941"
                elif rank_idx == 0 and not win:
                    tag, tcol = "SVP 尽力局", "#C586FF"
                elif mmr and t_avg and mmr <= t_avg - 70 and rank_idx <= 1:
                    tag, tcol = "低分高能", "#2EE59D"
                elif mmr and t_avg and mmr >= t_avg + 70 and rank_idx >= 3:
                    tag, tcol = "高分低能", "#E84057"
                elif rank_idx <= 2:
                    tag, tcol = "稳健贡献", "#0AC8B9"
                else:
                    tag, tcol = "承压位", "#A8A294"

                cid = p.get("championId")
                if not cid and assets_mod and p.get("championName"):
                    cid = assets_mod.champion_id(p["championName"])
                players_out.append({
                    "puuid": pu,
                    "teamId": tid,
                    "side": "蓝" if tid == 100 else "红",
                    "win": win,
                    "playerName": p.get("name") or p.get("playerName") or "",
                    "tagLine": p.get("tagLine") or "",
                    "championId": cid,
                    "championName": p.get("championName") or (assets_mod.hero_name(cid) if assets_mod and cid else ""),
                    "iconUrl": _u(assets_mod.hero_icon(cid)) if (assets_mod and cid) else "",
                    "kills": p.get("kills") or 0,
                    "deaths": p.get("deaths") or 0,
                    "assists": p.get("assists") or 0,
                    "kda": round(kda, 2),
                    "damage": p.get("damage") or 0,
                    "damageShare": round(share * 100.0, 1),
                    "gold": p.get("gold") or 0,
                    "score": mmr,
                    "tier": sc.get("tier") if sc else "",
                    "tierColor": sc.get("tierColor") if sc else "#A8A294",
                    "perfScore": round(perf, 1),
                    "eloTag": tag,
                    "eloTagColor": tcol,
                    "items": [
                        {"id": iid, "iconUrl": _u(assets_mod.item_icon(iid)) if (assets_mod and iid) else ""}
                        for iid in (p.get("items") or []) if iid
                    ],
                })

        return {
            "blue": team_stats[100],
            "red": team_stats[200],
            "diff": diff,
            "blueExpectedWin": blue_exp,
            "fairnessLabel": fair_label,
            "fairnessDesc": fair_desc,
            "fairnessSeverity": fair_sev,
            "smurfAlert": smurf_alert,
            "players": players_out,
        }

    # ---------------------------------------------------------- 近期状态与表现分析（纯本地）
    def build_self_review(self, puuid, window=10, mode="all", assets_mod=None, asset_url_fn=None, score_limit=10):
        queue_id = {"hex_aram": HEX_ARAM_QUEUE, "aram": 450}.get(mode)
        available = [
            (game, player) for game, player in self._review_games(puuid)
            if isinstance(player.get("win"), bool) and (queue_id is None or game.get("queueId") == queue_id)
        ]
        selected = available[:window] if window > 0 else available
        with self._lock:
            summoner = dict((self.data.get("summoners") or {}).get(puuid) or {})

        matches = []
        heroes = {}
        augments = {}
        hex_count = augment_recorded = 0
        mvp_count = svp_count = 0
        perf_scores = []
        perf_deltas = []
        kdas = []
        kps = []
        dmg_shares = []

        for game, player in selected:
            entry = self._review_match_entry(game, player, assets_mod, asset_url_fn)
            participants = game.get("participants") or []
            our_team = player.get("teamId")
            totals_by_tid = self._team_totals(participants) if participants else {}
            team_totals = totals_by_tid.get(our_team) or {}

            k = int(player.get("kills") or 0)
            d = int(player.get("deaths") or 0)
            a = int(player.get("assists") or 0)
            dmg = int(player.get("damage") or 0)
            kda_val = round((k + a) / max(1, d), 2)
            kp_val = round(100.0 * (k + a) / team_totals["kills"], 1) if (team_totals.get("kills") or 0) > 0 else None
            dmg_share_val = round(100.0 * dmg / team_totals["dmg"], 1) if (team_totals.get("dmg") or 0) > 0 else None

            perf_score = None
            team_avg_perf = None
            perf_delta = None
            is_mvp = False
            is_svp = False
            allies = [p for p in participants if p.get("teamId") == our_team] if our_team in (100, 200) else []
            if allies and team_totals:
                ally_perfs = [
                    (p, self._calc_perf_score(p, team_totals))
                    for p in allies
                ]
                my_perf = next((sc for p, sc in ally_perfs if p is player or p.get("puuid") == puuid), None)
                if my_perf is None:
                    my_perf = self._calc_perf_score(player, team_totals)
                perf_score = my_perf
                team_avg_perf = round(sum(sc for _, sc in ally_perfs) / len(ally_perfs), 1)
                perf_delta = round(perf_score - team_avg_perf, 1)
                best_perf = max(sc for _, sc in ally_perfs)
                if perf_score >= best_perf:
                    if entry["win"]:
                        is_mvp = True
                        mvp_count += 1
                    else:
                        is_svp = True
                        svp_count += 1

            entry.update(
                kills=k,
                deaths=d,
                assists=a,
                kdaText=f"{k}/{d}/{a}",
                kda=kda_val,
                kp=kp_val,
                dmgShare=dmg_share_val,
                perfScore=perf_score,
                teamAvgPerf=team_avg_perf,
                perfDelta=perf_delta,
                isMvp=is_mvp,
                isSvp=is_svp,
            )
            matches.append(entry)

            kdas.append(kda_val)
            if kp_val is not None:
                kps.append(kp_val)
            if dmg_share_val is not None:
                dmg_shares.append(dmg_share_val)
            if perf_score is not None:
                perf_scores.append(perf_score)
            if perf_delta is not None:
                perf_deltas.append(perf_delta)

            cid = entry["championId"]
            if cid:
                hero = heroes.setdefault(cid, {
                    "id": cid, "name": entry["championName"], "iconUrl": entry["iconUrl"], "games": 0, "wins": 0,
                })
                hero["games"] += 1
                hero["wins"] += entry["win"]

            if game.get("queueId") != HEX_ARAM_QUEUE:
                continue
            hex_count += 1
            ids = {aid for aid in player.get("augments") or [] if aid}
            augment_recorded += bool(ids)
            for aid in sorted(ids):
                augment = augments.get(aid)
                if augment is None:
                    info = (assets_mod.augment(aid) or {}) if assets_mod else {}
                    augment = augments[aid] = {
                        "id": aid, "name": info.get("name") or f"强化 #{aid}", "games": 0, "wins": 0,
                        "iconUrl": _review_asset_url(asset_url_fn, assets_mod.augment_icon(aid)) if assets_mod else "",
                    }
                augment["games"] += 1
                augment["wins"] += entry["win"]

        streak = 0
        if matches:
            first_win = bool(matches[0]["win"])
            for m in matches:
                if bool(m["win"]) == first_win:
                    streak += 1 if first_win else -1
                else:
                    break

        series = list(reversed(matches))
        for idx, entry in enumerate(series):
            recent = series[max(0, idx - 9):idx + 1]
            entry["idx"] = idx + 1
            entry["rollingGames"] = len(recent)
            entry["rollingWinRate"] = _review_percent(sum(point["win"] for point in recent), len(recent))

        def win_rate_rows(aggregate):
            rows = sorted(aggregate.values(), key=lambda x: (-x["games"], x["name"], x["id"]))
            return [{**row, "winRate": _review_percent(row["wins"], row["games"])} for row in rows]

        wins = sum(entry["win"] for entry in matches)
        n_games = len(matches)
        return {
            "ok": True,
            "empty": not matches,
            "summoner": summoner,
            "window": window,
            "mode": mode,
            "totalCachedGames": len(available),
            "gamesCount": n_games,
            "hexGamesCount": hex_count,
            "augmentRecordedGamesCount": augment_recorded,
            "champStats": win_rate_rows(heroes),
            "topAugments": win_rate_rows(augments),
            "metrics": {
                "wins": wins,
                "losses": n_games - wins,
                "winRate": _review_percent(wins, n_games),
                "currentStreak": streak,
                "avgPerfScore": round(sum(perf_scores) / len(perf_scores), 1) if perf_scores else None,
                "avgPerfDelta": round(sum(perf_deltas) / len(perf_deltas), 1) if perf_deltas else None,
                "avgKda": round(sum(kdas) / len(kdas), 2) if kdas else None,
                "avgKp": round(sum(kps) / len(kps), 1) if kps else None,
                "avgDmgShare": round(sum(dmg_shares) / len(dmg_shares), 1) if dmg_shares else None,
                "mvpCount": mvp_count,
                "svpCount": svp_count,
                "mvpRate": _review_percent(mvp_count, wins) if wins else 0.0,
                "svpRate": _review_percent(svp_count, n_games - wins) if (n_games - wins) else 0.0,
            },
            "series": series,
        }


_singleton = None
_lock = threading.Lock()


def get(cache_path=CACHE_PATH):
    global _singleton
    with _lock:
        if _singleton is None:
            _singleton = HistoryStore(cache_path=cache_path)
        return _singleton
