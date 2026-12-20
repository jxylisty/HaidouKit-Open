#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
recap_engine.py —— 「海斗回顾」年度总结与分享卡片数据聚合引擎

从本地 match_history_cache.json 离线聚合玩家的完整海斗年度档案：
- 时空坐标、总场次/时长、最长连胜/连败、24 小时作息波谱、活跃热力日历
- 灵魂人格画像（动态称号 + 英文副标 + 6 维雷达 + 专属评语 + 个性标签）
- 本命英雄殿堂（Top 5 含原画、胜率战神、执念黑洞、英雄池广度）
- 海克斯强化羁绊（棱彩/黄金/白银品级占比、高频天命强化、胜率福星）
- 宿命车友 & 劲敌档案（同队场次/胜率最高搭子、最常相遇对手）
- 封神名场面战绩碑（单局最高输出/击杀/承伤/控制/治疗护盾/最快平推/最久鏖战）
- 高清 PNG 落盘与 Windows 剪贴板写入（CF_DIB）
"""

import base64
from collections import Counter, defaultdict
import datetime
import hashlib
import io
import json
import math
import os
import time
from urllib.parse import quote, urlsplit
import urllib.request

import hexdata
import history_store as HS
import paths

OWNED_SKINS_CACHE_PATH = os.path.join(paths.STATE_DIR, "owned_skins_cache.json")
REMOTE_IMG_CACHE_DIR = os.path.join(paths.STATE_DIR, "remote_img_cache")
REMOTE_IMG_TTL = 7 * 86400
_ALLOWED_REMOTE_HOSTS = frozenset({
    "ddragon.leagueoflegends.com",
    "raw.communitydragon.org",
    "game.gtimg.cn",
})
_ALLOWED_REMOTE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
_OWNED_SKIN_MEM = {"ts": 0.0, "puuid": "", "by_champ": {}}
_OWNED_SKIN_TTL = 180.0
_RECENT_PROFILE_ICONS = {}

_FALLBACK_QUEUE_NAMES = {
    890: "无尽狂潮",
    900: "无限火力",
    1020: "克隆大作战",
    1300: "极限闪击",
    1400: "终极魔典",
    1900: "自选无限火力",
    2450: "海克斯大乱斗",
}


def _queue_name(qid, fallback=""):
    return HS.QUEUE_NAMES.get(qid) or _FALLBACK_QUEUE_NAMES.get(qid) or fallback or f"模式 #{qid}"


def is_allowed_remote_asset_url(url):
    try:
        u = urlsplit(str(url or "").strip())
    except Exception:
        return False
    if u.scheme.lower() != "https":
        return False
    host = (u.hostname or "").lower()
    if host not in _ALLOWED_REMOTE_HOSTS:
        return False
    path_l = (u.path or "").lower()
    return any(path_l.endswith(ext) for ext in _ALLOWED_REMOTE_EXTS)


def fetch_remote_asset_bytes(url, timeout=12.0):
    raw_url = str(url or "").strip()
    if not is_allowed_remote_asset_url(raw_url):
        return None, ""
    u = urlsplit(raw_url)
    path_l = (u.path or "").lower()
    ext = next((e for e in _ALLOWED_REMOTE_EXTS if path_l.endswith(e)), ".png")
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    mime = mime_map.get(ext, "image/png")
    key = hashlib.sha256(raw_url.encode("utf-8")).hexdigest()
    cache_path = os.path.join(REMOTE_IMG_CACHE_DIR, f"{key}{ext}")
    try:
        if os.path.isfile(cache_path) and (time.time() - os.path.getmtime(cache_path)) < REMOTE_IMG_TTL:
            with open(cache_path, "rb") as f:
                data = f.read()
            if data:
                return data, mime
    except OSError:
        pass
    try:
        req = urllib.request.Request(raw_url, headers={"User-Agent": "Mozilla/5.0 (HaidouKit)"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        if not data:
            return None, ""
        try:
            paths.ensure_dir(REMOTE_IMG_CACHE_DIR)
            tmp_path = cache_path + ".tmp"
            with open(tmp_path, "wb") as f:
                f.write(data)
            os.replace(tmp_path, cache_path)
        except OSError:
            pass
        return data, mime
    except Exception:
        return None, ""


def _lcu_asset_url(path):
    p = str(path or "").strip()
    if not p or not p.startswith("/lol-game-data/assets/"):
        return ""
    return "/__lcu_asset?path=" + quote(p, safe="")


def load_owned_skins_map(core=None, target_puuid="", force=False):
    """读取当前客户端已拥有的非基础皮肤列表，并落盘缓存支持离线浏览。"""
    now = time.time()
    if (
        not force
        and _OWNED_SKIN_MEM["by_champ"]
        and (now - _OWNED_SKIN_MEM["ts"]) < _OWNED_SKIN_TTL
        and (not target_puuid or _OWNED_SKIN_MEM["puuid"] == target_puuid)
    ):
        return _OWNED_SKIN_MEM["by_champ"], True

    # 1) 客户端在线时直接读取真实已拥有皮肤
    if core is not None:
        try:
            got = core.find_lcu()
            if got:
                port, tok = got
                me = core.lcu_get(port, tok, "/lol-summoner/v1/current-summoner", timeout=4.0)
                if isinstance(me, dict) and me.get("summonerId"):
                    cur_pu = str(me.get("puuid") or "")
                    if not target_puuid or cur_pu == target_puuid:
                        sid = me["summonerId"]
                        champs = core.lcu_get(
                            port, tok, f"/lol-champions/v1/inventories/{sid}/champions", timeout=10.0
                        )
                        if isinstance(champs, list):
                            by_champ = {}
                            for c in champs:
                                if not isinstance(c, dict):
                                    continue
                                cid = _safe_int(c.get("id"))
                                if cid <= 0:
                                    continue
                                cname = str(c.get("name") or "")
                                owned_list = []
                                for sk in c.get("skins") or []:
                                    if not isinstance(sk, dict) or sk.get("isBase"):
                                        continue
                                    own = sk.get("ownership") or {}
                                    rented = (own.get("rental") or {}).get("rented")
                                    if not own.get("owned") or rented:
                                        continue
                                    splash_p = str(sk.get("uncenteredSplashPath") or sk.get("splashPath") or "")
                                    load_p = str(sk.get("loadScreenPath") or sk.get("splashPath") or splash_p)
                                    tile_p = str(sk.get("tilePath") or "")
                                    if not splash_p and not load_p:
                                        continue
                                    owned_list.append({
                                        "id": _safe_int(sk.get("id")),
                                        "championId": cid,
                                        "championName": cname,
                                        "skinName": str(sk.get("name") or cname),
                                        "lastSelected": bool(sk.get("lastSelected")),
                                        "splashPath": splash_p,
                                        "loadScreenPath": load_p,
                                        "tilePath": tile_p,
                                    })
                                if owned_list:
                                    owned_list.sort(key=lambda x: (not x["lastSelected"], -x["id"]))
                                    by_champ[str(cid)] = owned_list
                            _OWNED_SKIN_MEM.update(ts=now, puuid=cur_pu, by_champ=by_champ)
                            try:
                                paths.ensure_dir(os.path.dirname(OWNED_SKINS_CACHE_PATH))
                                disk = {}
                                if os.path.isfile(OWNED_SKINS_CACHE_PATH):
                                    with open(OWNED_SKINS_CACHE_PATH, "r", encoding="utf-8") as f:
                                        disk = json.load(f) or {}
                                disk[cur_pu] = {"updated": int(now), "byChamp": by_champ}
                                with open(OWNED_SKINS_CACHE_PATH, "w", encoding="utf-8") as f:
                                    json.dump(disk, f, ensure_ascii=False)
                            except Exception:
                                pass
                            return by_champ, True
        except Exception:
            pass

    # 2) 离线时读取历史持久化快照
    try:
        if os.path.isfile(OWNED_SKINS_CACHE_PATH):
            with open(OWNED_SKINS_CACHE_PATH, "r", encoding="utf-8") as f:
                disk = json.load(f) or {}
            entry = disk.get(target_puuid) if target_puuid else None
            if isinstance(entry, dict) and isinstance(entry.get("byChamp"), dict):
                return entry["byChamp"], False
    except Exception:
        pass
    return {}, False


PERIOD_LABELS = {
    "all": "全部生涯记录",
    "year": "2026 年度回顾",
    "90d": "近 90 天回顾",
    "30d": "近 30 天回顾",
}

MODE_LABELS = {
    "all": "全部海斗模式",
    "hex_aram": "海克斯大乱斗",
    "arena": "斗魂竞技场",
    "aram": "极地大乱斗",
}

ROLE_CN = {
    "fighter": "战士",
    "assassin": "刺客",
    "mage": "法师",
    "marksman": "射手",
    "tank": "坦克",
    "support": "辅助",
}

RARITY_NORM = {
    "棱彩": ("prismatic", "棱彩", "#E27CFF"),
    "黄金": ("gold", "黄金", "#F0B941"),
    "金色": ("gold", "黄金", "#F0B941"),
    "白银": ("silver", "白银", "#C4D0DC"),
    "银色": ("silver", "白银", "#C4D0DC"),
    "青铜": ("other", "青铜", "#C48A5A"),
}


def _ts_sec(raw):
    try:
        v = float(raw or 0)
    except (TypeError, ValueError):
        return 0.0
    if v > 1e12:
        v /= 1000.0
    return v


def _safe_int(val, default=0):
    try:
        if val is None or isinstance(val, bool):
            return default
        f = float(val)
        return int(f) if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def _pct(num, den, digits=1):
    if not den:
        return 0.0
    return round(100.0 * float(num) / float(den), digits)


def _clamp(val, lo=0.0, hi=100.0):
    return max(lo, min(hi, float(val)))


def _asset_url(fn, path):
    return fn(path) if (fn and path) else ""


def _profile_url(fn, icon_id):
    return fn(icon_id) if (fn and icon_id) else ""


def _match_mode(queue_id, mode):
    if mode == "hex_aram":
        return queue_id == HS.HEX_ARAM_QUEUE
    if mode == "arena":
        return queue_id in HS.ARENA_QUEUES
    if mode == "aram":
        return queue_id == 450
    return True


def _match_period(ts, period, now_ts, target_year):
    if period == "all":
        return True
    if not ts:
        return False
    if period == "90d":
        return (now_ts - ts) <= 90 * 86400
    if period == "30d":
        return (now_ts - ts) <= 30 * 86400
    if period == "year":
        return datetime.datetime.fromtimestamp(ts).year == target_year
    if period.startswith("year_"):
        try:
            y = int(period.split("_", 1)[1])
            return datetime.datetime.fromtimestamp(ts).year == y
        except ValueError:
            return True
    return True


def _resolve_target_year(pairs):
    years = Counter()
    for g, _ in pairs:
        ts = _ts_sec(g.get("gameCreation"))
        if ts > 0:
            years[datetime.datetime.fromtimestamp(ts).year] += 1
    if not years:
        return datetime.datetime.now().year
    # Prefer the most recent year that has games
    return max(years.keys())


def _compute_chronotype(hours_list, night_ratio, peak_hour):
    if night_ratio >= 45 or peak_hour in (23, 0, 1, 2, 3):
        return {
            "title": "午夜海斗原住民",
            "enTitle": "MIDNIGHT ABYSS DWELLER",
            "badge": "深夜战神",
            "desc": f"{peak_hour:02d}:00 是你最锋利的时刻，深夜局占比高达 {night_ratio:.0f}%，越夜越上头。",
        }
    if peak_hour in (19, 20, 21, 22):
        return {
            "title": "黄金晚场收割者",
            "enTitle": "PRIME-TIME CONTENDER",
            "badge": "晚间主力",
            "desc": f"每晚 {peak_hour:02d}:00 准时上线报道，把下班放学后的夜晚全交给了嚎哭深渊。",
        }
    if peak_hour in (12, 13, 14, 15, 16, 17, 18):
        return {
            "title": "午后乱斗艺术家",
            "enTitle": "AFTERNOON BRAWLER",
            "badge": "午后狂人",
            "desc": f"别人午休摸鱼，你在 {peak_hour:02d}:00 已经开启三连海克斯强化爽局。",
        }
    return {
        "title": "晨光破晓先驱",
        "enTitle": "DAWNBREAKER",
        "badge": "早鸟玩家",
        "desc": f"{peak_hour:02d}:00 的第一缕阳光照在防御塔上，你已经先一步开启了海斗的一天。",
    }


def _compute_persona(overview, radar_map, rhythm, augments, social, champions, role_breakdown):
    games = overview["games"]
    wr = overview["winRate"]
    kda = overview["kda"]
    night_ratio = rhythm["nightRatio"]
    prismatic_rate = augments["prismaticRate"]
    best_duo = social.get("bestDuo")
    top_role = role_breakdown[0]["role"] if role_breakdown else ""

    tags = []
    if night_ratio >= 40:
        tags.append("深夜战神")
    if best_duo and best_duo["games"] >= max(10, int(games * 0.25)):
        tags.append("铁杆双排")
    if wr >= 55:
        tags.append("胜率收割机")
    elif wr <= 46 and games >= 20:
        tags.append("快乐至上")
    if overview["maxWinStreak"] >= 7:
        tags.append(f"{overview['maxWinStreak']}连胜传说")
    if prismatic_rate >= 30:
        tags.append("棱彩天选")
    if champions["uniqueCount"] >= 50:
        tags.append("英雄海")
    elif champions["oneTrickRatio"] >= 18:
        tags.append("绝活本命")
    if radar_map["offense"] >= 78:
        tags.append("伤害大核")
    if radar_map["survival"] >= 78:
        tags.append("不死战神")
    if radar_map["utility"] >= 76:
        tags.append("团战引擎")
    if overview["avgDeaths"] >= 9.5:
        tags.append("莽夫美学")
    if len(tags) < 3:
        for fallback in ("海克斯信徒", "深渊常驻", "乱斗灵魂"):
            if fallback not in tags:
                tags.append(fallback)
            if len(tags) >= 4:
                break
    tags = tags[:4]

    # Dynamic Archetype Selection
    if night_ratio >= 50 and (top_role in ("assassin", "fighter") or radar_map["execution"] >= 72):
        archetype = {
            "code": "midnight_reaper",
            "title": "午夜刀锋行者",
            "enTitle": "MIDNIGHT REAPER",
            "rarity": "PRISMATIC",
            "accentColor": "#E27CFF",
            "tagline": "霓虹熄灭之后，才是你的斩杀时刻。",
        }
    elif wr >= 57 and kda >= 3.3:
        archetype = {
            "code": "abyss_sovereign",
            "title": "深渊统治者",
            "enTitle": "ABYSS SOVEREIGN",
            "rarity": "MYTHIC",
            "accentColor": "#F0B941",
            "tagline": "数值与操作双重碾压，每一把都是降维打击。",
        }
    elif radar_map["offense"] >= 78 and radar_map["efficiency"] >= 72:
        archetype = {
            "code": "damage_architect",
            "title": "暴力美学大师",
            "enTitle": "DAMAGE ARCHITECT",
            "rarity": "PRISMATIC",
            "accentColor": "#FF3B5C",
            "tagline": "经济转化拉满，团战只要站着就是毁天灭地的输出核心。",
        }
    elif best_duo and best_duo["games"] >= max(20, int(games * 0.45)):
        archetype = {
            "code": "fated_vanguard",
            "title": "双星羁绊战神",
            "enTitle": "TWIN-STAR VANGUARD",
            "rarity": "PRISMATIC",
            "accentColor": "#0BC6E3",
            "tagline": f"与 {best_duo['name']} 并肩 {best_duo['games']} 局，默契早已刻进肌肉记忆。",
        }
    elif prismatic_rate >= 33:
        archetype = {
            "code": "prismatic_gambler",
            "title": "海克斯棱彩赌神",
            "enTitle": "PRISMATIC GAMBLER",
            "rarity": "PRISMATIC",
            "accentColor": "#E27CFF",
            "tagline": "别人玩的是大乱斗，你玩的是海克斯成神模拟器。",
        }
    elif radar_map["survival"] >= 75 and radar_map["utility"] >= 70:
        archetype = {
            "code": "iron_bastion",
            "title": "铁壁团战基石",
            "enTitle": "IRON BASTION",
            "rarity": "GOLD",
            "accentColor": "#2EE59D",
            "tagline": "扛下成吨伤害仍岿然不动，队友最安心的前排灯塔。",
        }
    elif champions["uniqueCount"] >= 60:
        archetype = {
            "code": "infinite_arsenal",
            "title": "千面海斗收藏家",
            "enTitle": "INFINITE ARSENAL",
            "rarity": "DIAMOND",
            "accentColor": "#0BC6E3",
            "tagline": f"驾驭 {champions['uniqueCount']} 位英雄纵横深渊，随机骰子永远困不住你。",
        }
    else:
        archetype = {
            "code": "hextech_maverick",
            "title": "海克斯狂想家",
            "enTitle": "HEXTECH MAVERICK",
            "rarity": "GOLD",
            "accentColor": "#C8AA6E",
            "tagline": "在混沌与奇观之间自由穿梭，每一张强化卡都藏着翻盘剧本。",
        }

    top_champ_name = champions["top5"][0]["name"] if champions["top5"] else "神秘英雄"
    duo_note = (
        f"和 {best_duo['name']} 联手出击 {best_duo['games']} 场，"
        if best_duo and best_duo["games"] >= 5
        else f"足迹踏遍 {champions['uniqueCount']} 位英雄，"
    )
    bio = (
        f"累计征战 {games} 场（{overview['totalHours']:.1f} 小时），场均 {overview['avgKills']:.1f}/{overview['avgDeaths']:.1f}/{overview['avgAssists']:.1f}，"
        f"{duo_note}最信赖 {top_champ_name}，并在 {rhythm['peakHour']:02d}:00 达到最高战意峰值。"
    )
    archetype["bio"] = bio
    archetype["tags"] = tags
    return archetype


def _build_heatmap(day_buckets, end_dt):
    """生成最近 26 周（182 天）GitHub 风格活跃热力矩阵。"""
    # Align end_dt to Sunday (or keep today as last day, start on Monday 26 weeks prior)
    end_day = end_dt.date()
    days_back = 26 * 7 - 1
    start_day = end_day - datetime.timedelta(days=days_back)
    # Shift start_day back to Monday for clean 7-row columns
    start_day = start_day - datetime.timedelta(days=start_day.weekday())
    counts = [v["games"] for v in day_buckets.values() if v["games"] > 0]
    max_c = max(counts) if counts else 1
    cells = []
    cur = start_day
    while cur <= end_day:
        key = cur.strftime("%Y-%m-%d")
        info = day_buckets.get(key)
        cnt = info["games"] if info else 0
        wins = info["wins"] if info else 0
        if cnt <= 0:
            lvl = 0
        elif cnt <= max(1, max_c * 0.25):
            lvl = 1
        elif cnt <= max(2, max_c * 0.5):
            lvl = 2
        elif cnt <= max(3, max_c * 0.75):
            lvl = 3
        else:
            lvl = 4
        cells.append({
            "date": key,
            "weekday": cur.weekday(),
            "games": cnt,
            "wins": wins,
            "level": lvl,
        })
        cur += datetime.timedelta(days=1)
    return {
        "startDate": start_day.strftime("%Y-%m-%d"),
        "endDate": end_day.strftime("%Y-%m-%d"),
        "maxGames": max_c,
        "cells": cells,
    }


def list_recap_players(hs, profile_url_fn=None, min_games=3):
    """列出本地缓存中可供生成回顾的召唤师列表（默认本人在最前）。"""
    with hs._lock:
        self_puuid = hs.data.get("selfPuuid") or ""
        summoners = {
            key: dict(value) if isinstance(value, dict) else {}
            for key, value in (hs.data.get("summoners") or {}).items()
        }
        player_matches = dict(hs.data.get("playerMatches") or {})
        games_map = dict(hs.data.get("games") or {})

    # Count valid games per puuid across cached games
    counts = Counter()
    names = {}
    icons = {}
    for g in games_map.values():
        if not HS.is_valid_match(g):
            continue
        for p in g.get("participants") or []:
            pu = p.get("puuid")
            if not pu:
                continue
            counts[pu] += 1
            if p.get("name"):
                names[pu] = (p.get("name"), p.get("tagLine") or "")
            if p.get("profileIconId"):
                icons[pu] = p.get("profileIconId")

    out = []
    for pu, cnt in counts.most_common(30):
        if pu != self_puuid and cnt < min_games:
            continue
        s = summoners.get(pu) or {}
        name = s.get("name") or (names.get(pu)[0] if pu in names else "未知召唤师")
        tag = s.get("tagLine") or (names.get(pu)[1] if pu in names else "")
        icon_id = s.get("profileIconId") or icons.get(pu) or 0
        out.append({
            "puuid": pu,
            "name": name,
            "tagLine": tag,
            "games": cnt,
            "isSelf": pu == self_puuid,
            "profileIconUrl": _profile_url(profile_url_fn, icon_id),
        })
    out.sort(key=lambda x: (not x["isSelf"], -x["games"], x["name"]))
    return out[:16]


def _lcu_profile_icon(core, port, token, puuid=None, expected_puuid=None):
    """读取指定召唤师的最新头像 ID。调用仅用于回顾中的本人或最佳搭子。"""
    if not core or not port or not token:
        return 0
    path = "/lol-summoner/v1/current-summoner" if not puuid else (
        "/lol-summoner/v2/summoners/puuid/%s" % quote(str(puuid), safe="")
    )
    try:
        info = core.lcu_get(port, token, path, timeout=2.0)
        expected = puuid or expected_puuid
        if isinstance(info, dict) and (not expected or info.get("puuid") == expected):
            return _safe_int(info.get("profileIconId"))
    except Exception:
        pass
    return 0


def _cache_profile_icon(assets_mod, icon_id, port, token):
    if icon_id > 0 and assets_mod and hasattr(assets_mod, "profile_icon_bytes"):
        try:
            assets_mod.profile_icon_bytes(icon_id, port=port, token=token)
        except Exception:
            pass


def _recap_augments(p, assets_mod, asset_url_fn):
    """按该玩家结算顺序保留具名强化，排除系统槽位和替换操作。"""
    for aid in dict.fromkeys(p.get("augments") or []):
        if not aid or not assets_mod:
            continue
        info = assets_mod.augment(aid) or {}
        raw = info.get("rarity") or ""
        name = info.get("name") or ""
        if not name or raw == "技能" or "栏位" in name or name.startswith(("海克斯 ", "强化 #")):
            continue
        key, label, color = RARITY_NORM.get(raw, ("other", raw or "海克斯", "#0BC6E3"))
        path = assets_mod.augment_icon(aid) or assets_mod.augment_icon(name)
        yield {
            "id": aid, "name": name, "iconUrl": _asset_url(asset_url_fn, path),
            "rarity": label, "rarityColor": color,
        }, key, (info.get("desc") or "")[:90]


def _recap_item(iid, assets_mod, asset_url_fn, hx):
    name = hx.item_name(iid)
    if not name and str(iid).startswith("22") and len(str(iid)) == 6:
        name = hx.item_name(str(iid)[2:])
    icon = getattr(assets_mod, "item_icon", None)
    return {"id": iid, "name": name or f"装备 #{iid}",
            "iconUrl": _asset_url(asset_url_fn, icon(iid)) if icon else ""}


def _recap_spotlight(g, p, assets_mod, asset_url_fn, hx):
    cid = _safe_int(p.get("championId"))
    champion = (assets_mod.champion(cid) or {}) if assets_mod else {}
    ts = _ts_sec(g.get("gameCreation"))
    duration = _safe_int(g.get("durationSeconds"))
    items = [_recap_item(iid, assets_mod, asset_url_fn, hx) for iid in (p.get("items") or [])[:6] if iid]
    return {
        "puuid": p.get("puuid") or "", "championId": cid,
        "name": p.get("name") or "神秘队友",
        "championName": champion.get("name") or p.get("championName") or f"英雄 #{cid}",
        "iconUrl": _asset_url(asset_url_fn, assets_mod.hero_icon(cid)) if assets_mod else "",
        "splashUrl": _asset_url(asset_url_fn, assets_mod.hero_splash(cid)) if assets_mod else "",
        "gameId": str(g.get("gameId") or ""),
        "mode": g.get("queueName") or _queue_name(g.get("queueId"), ""),
        "durationText": f"{duration // 60}:{duration % 60:02d}",
        "damage": _safe_int(p.get("damage")) if p.get("damage") is not None else None,
        "augments": [a for a, _, _ in _recap_augments(p, assets_mod, asset_url_fn)],
        "items": items,
        "date": datetime.datetime.fromtimestamp(ts).strftime("%Y.%m.%d") if ts else "",
        "kda": "/".join(str(_safe_int(p.get(k))) for k in ("kills", "deaths", "assists")),
        "win": p.get("win"),
    }


def _match_awards(pairs, assets_mod, asset_url_fn, peak_record):
    """只在可以确认两支五人队的对局里评 MVP 和队友，避免把竞技场大队当队友。"""
    hx = hexdata.load()
    mvp = Counter()
    scored = Counter()
    lowest = None
    appearances = Counter()
    builds = defaultdict(Counter)
    candidates = []
    conversions = Counter()
    # 终局装备按人次计数，一人多件同款只计一次。
    utility = {3033: "heal", 6695: "shieldTeam"}
    samples = defaultdict(list)
    hex_games = 0
    fun = {}
    svp_rows = Counter()
    svp_best = {}
    kp_best = None
    fun_candidates = {}

    def add_fun(key, title, value, note, game, player):
        if not game.get("gameId"):
            return
        fun[key] = {**spotlight(game, player), "key": key, "title": title,
                    "value": str(value), "note": note}

    def item_info(iid):
        return _recap_item(iid, assets_mod, asset_url_fn, hx)

    def spotlight(g, p):
        return _recap_spotlight(g, p, assets_mod, asset_url_fn, hx)

    # 连败后下一场仍开局，才获得深夜不信邪提名。
    streak = 0
    night_key = None
    longest_night = None
    for game, player in pairs:
        ts = _ts_sec(game.get("gameCreation"))
        dt = datetime.datetime.fromtimestamp(ts) if ts else None
        key = (dt - datetime.timedelta(hours=4)).date() if dt else None
        night = bool(dt and (dt.hour >= 22 or dt.hour <= 3))
        if not night or key != night_key:
            streak = 0
        if streak >= 2 and game.get("gameId") and (not longest_night or streak > longest_night[0]):
            longest_night = streak, game, player
        streak = streak + 1 if night and player.get("win") is False else 0
        night_key = key

        if not game.get("gameId"):
            continue
        deaths, taken = _safe_int(player.get("deaths")), _safe_int(player.get("damageTaken"))
        support = _safe_int(player.get("healTeam")) + _safe_int(player.get("shieldTeam"))
        for kind, value in (("deaths", deaths), ("tank", taken), ("support", support)):
            if value > 0 and (kind not in fun_candidates or value > fun_candidates[kind][0]):
                fun_candidates[kind] = value, game, player
    if longest_night:
        losses, game, player = longest_night
        add_fun("night", "深夜不信邪", f"{losses} 连败后再开", "同一晚 22 点至次日 4 点，连败后的下一局", game, player)

    for g, me in pairs:
        qid, team = g.get("queueId"), me.get("teamId")
        parts = g["participants"]
        if qid in HS.ARENA_QUEUES or team not in (100, 200) or len(parts) != 10:
            continue
        groups = {tid: [p for p in parts if p.get("teamId") == tid] for tid in (100, 200)}
        if any(len(side) != 5 for side in groups.values()):
            continue
        allies = groups[team]
        if all(p.get(k) is not None for p in allies for k in ("kills", "deaths", "assists", "damage")):
            totals = HS.HistoryStore._team_totals(parts)[team]
            ranked = [(HS.HistoryStore._calc_perf_score(p, totals), p) for p in allies]
            cid = _safe_int(me.get("championId"))
            scored[cid] += 1
            top_score, top_player = max(ranked, key=lambda row: row[0])
            if top_player is me:
                if me["win"]:
                    mvp[cid] += 1
                elif cid and g.get("gameId"):
                    svp_rows[cid] += 1
                    if cid not in svp_best or top_score > svp_best[cid][0]:
                        svp_best[cid] = (top_score, g, me)
            for score, p in ranked:
                if p is me or (lowest and score >= lowest[0]):
                    continue
                lowest = score, g, p
            team_kills = totals.get("kills") or 0
            if team_kills >= 10 and g.get("gameId"):
                participation = (_safe_int(me.get("kills")) + _safe_int(me.get("assists"))) / team_kills
                if kp_best is None or participation < kp_best[0]:
                    kp_best = (participation, g, me, team_kills)

        if qid != HS.HEX_ARAM_QUEUE:
            continue
        hex_games += 1
        for tid, side in groups.items():
            opponents = groups[300 - tid]
            pressure = {}
            for iid, key in utility.items():
                if all(p.get(key) is not None for p in opponents):
                    pressure[iid] = sum(_safe_int(p[key]) for p in opponents) * 60 / int(g["durationSeconds"])
            for p in side:
                items = {_safe_int(i) for i in p.get("items") or []} - {0}
                if not items or not isinstance(p.get("win"), bool):
                    continue
                for iid in utility:
                    samples[iid, iid in items].append((p is me, p["win"], pressure.get(iid)))
                cid = _safe_int(p.get("championId"))
                aug = {_safe_int(i) for i in p.get("augments") or []} - {0}
                if not cid or not aug:
                    continue
                # 物理转魔法、魔法转物理都能改变出装路径，候选和参照同时排除。
                converted = aug & {1205, 205, 1206, 206}
                if converted:
                    if tid == team and p is not me:
                        conversions["toMagic" if converted & {1205, 205} else "toPhysical"] += 1
                    continue
                finished = {i for i in items if (hx.item_price(i) or 0) >= 2200 or i in (3040, 3042, 126697)}
                if len(finished) < 2:
                    continue
                appearances[cid] += 1
                builds[cid].update(finished)
                if tid == team and p is not me:
                    candidates.append((g, p, cid, finished))

    # 留出当局，用其余同英雄记录估计装备频次。针对性出装不参与评选。
    unusual = None
    for g, p, cid, items in candidates:
        n = appearances[cid] - 1
        if n < 10:
            continue
        rare = sorted(i for i in items - {3033, 6695, 3075, 3165, 6609}
                      if (builds[cid][i] - 1) / n <= 0.05)
        if len(rare) < 2:
            continue
        rank = len(rare), -sum(builds[cid][i] - 1 for i in rare) / n, n
        if unusual is None or rank > unusual[0]:
            unusual = rank, g, p, cid, rare, n

    awards = {"scoredGames": sum(scored.values()), "hexGames": hex_games,
              "lowest": None, "unusual": None, "peak": None,
              "conversions": dict(conversions), "utility": []}
    for key, title, suffix, note in (
        ("deaths", "泉水常驻嘉宾", "次死亡", "本人单局死亡最多"),
        ("tank", "人形防御塔", "承伤", "本人单局承伤最多"),
        ("support", "慈善基金会", "治疗与护盾", "本人单局队友治疗与护盾最多"),
    ):
        if key in fun_candidates:
            value, game, player = fun_candidates[key]
            add_fun(key, title, f"{value:,} {suffix}", note, game, player)
            if key == "tank":
                fun[key]["damageTaken"] = value
            elif key == "support":
                fun[key]["healShield"] = value
    if lowest:
        score, g, p = lowest
        awards["lowest"] = {**spotlight(g, p), "score": score}
    if svp_rows:
        cid = max(svp_rows, key=lambda key: (svp_rows[key], -key))
        score, game, player = svp_best[cid]
        add_fun("svp", "尽力局局长", f"{svp_rows[cid]} 次 SVP", f"该英雄最高一次评分 {score:.1f}", game, player)
    if kp_best:
        ratio, game, player, kills = kp_best
        add_fun("kp", "正方形打野", f"{ratio:.1%} 参团率", f"队伍击杀 {kills}，本人参团率最低", game, player)
    if unusual:
        _, g, p, cid, rare, n = unusual
        awards["unusual"] = {
            **spotlight(g, p), "referenceGames": n,
            "rareItems": [{**item_info(i), "count": builds[cid][i] - 1} for i in rare],
        }
        add_fun("unusual", "商店行为艺术家", f"{len(rare)} 件罕见成装", f"同英雄 {n} 局对照，每件出场率不超过 5%", g, p)
        if peak_record and peak_record["gameId"]:
            for game, player in pairs:
                if str(game.get("gameId")) == peak_record["gameId"]:
                    awards["peak"] = spotlight(game, player)
                    break

    def summarize(rows):
        wins = sum(win for _, win, _ in rows)
        values = [v for _, _, v in rows if v is not None]
        return {"games": len(rows), "wins": wins, "winRate": _pct(wins, len(rows)),
                "perMinute": round(sum(values) / len(values)) if values else None}

    if hex_games:
        for iid in utility:
            with_item, without = samples[iid, True], samples[iid, False]
            awards["utility"].append({
                **item_info(iid), "personal": summarize([row for row in with_item if row[0]]),
                "withItem": summarize(with_item), "withoutItem": summarize(without),
            })
    awards["fun"] = list(fun.values())
    return mvp, scored, awards


def build_recap(
    hs,
    puuid=None,
    period="all",
    mode="all",
    assets_mod=None,
    asset_url_fn=None,
    profile_url_fn=None,
    default_region="HN1",
    core=None,
):
    """聚合完整的「海斗回顾」年度/阶段总结数据对象。"""
    with hs._lock:
        self_puuid = hs.data.get("selfPuuid") or ""
        target_puuid = puuid or self_puuid
        summoners = {
            key: dict(value) if isinstance(value, dict) else {}
            for key, value in (hs.data.get("summoners") or {}).items()
        }
        scores = hs.all_scores_map()
        games_map = dict(hs.data.get("games") or {})

    lcu = None
    if core and target_puuid and target_puuid == self_puuid:
        try:
            lcu = core.find_lcu()
        except Exception:
            lcu = None
    lcu_port, lcu_token = lcu if lcu else (None, None)
    live_self_icon = _lcu_profile_icon(core, lcu_port, lcu_token, expected_puuid=target_puuid) if lcu else 0
    if live_self_icon:
        _RECENT_PROFILE_ICONS[target_puuid] = live_self_icon
        _cache_profile_icon(assets_mod, live_self_icon, lcu_port, lcu_token)
    recent_self_icon = _RECENT_PROFILE_ICONS.get(target_puuid, 0)
    if recent_self_icon:
        summoners.setdefault(target_puuid, {})["profileIconId"] = recent_self_icon

    available_players = list_recap_players(hs, profile_url_fn=profile_url_fn, min_games=5)
    if recent_self_icon:
        for player in available_players:
            if player["puuid"] == target_puuid:
                player["profileIconUrl"] = _profile_url(profile_url_fn, recent_self_icon)
                break
    if not target_puuid and available_players:
        target_puuid = available_players[0]["puuid"]

    # Collect all valid games where target_puuid participated (works for both self and duo friends!)
    all_pairs = []
    for g in games_map.values():
        if not HS.is_valid_match(g):
            continue
        me = next((p for p in (g.get("participants") or []) if p.get("puuid") == target_puuid), None)
        if not me or not isinstance(me.get("win"), bool):
            continue
        all_pairs.append((g, me))
    all_pairs.sort(key=lambda pair: _ts_sec(pair[0].get("gameCreation")))

    target_year = _resolve_target_year(all_pairs)
    now_ts = max(
        [time.time()] + [_ts_sec(g.get("gameCreation")) for g, _ in all_pairs]
    )

    # Available years in data
    year_counts = Counter()
    for g, _ in all_pairs:
        ts = _ts_sec(g.get("gameCreation"))
        if ts > 0:
            year_counts[datetime.datetime.fromtimestamp(ts).year] += 1

    # Filter by period & mode
    filtered = [
        (g, me) for g, me in all_pairs
        if _match_mode(g.get("queueId"), mode)
        and _match_period(_ts_sec(g.get("gameCreation")), period, now_ts, target_year)
    ]

    # Resolve summoner profile
    summ = summoners.get(target_puuid) or {}
    last_me = filtered[-1][1] if filtered else (all_pairs[-1][1] if all_pairs else {})
    s_name = summ.get("name") or last_me.get("name") or "海斗召唤师"
    s_tag = summ.get("tagLine") or last_me.get("tagLine") or ""
    s_level = _safe_int(summ.get("level"), 0)
    s_icon_id = _safe_int(summ.get("profileIconId") or last_me.get("profileIconId"), 0)
    s_region = summ.get("region") or default_region or "HN1"
    s_region_name = HS.REGION_NAMES.get(s_region, s_region)

    score_rec = scores.get(target_puuid) or {}
    elo_info = None
    if score_rec.get("status") == "ready" and _safe_int(score_rec.get("score")) > 0:
        elo_info = {
            "score": _safe_int(score_rec.get("score")),
            "tier": score_rec.get("tier") or score_rec.get("tierName") or "",
            "tierName": score_rec.get("tierName") or "",
            "tierColor": score_rec.get("tierColor") or "#C8AA6E",
            "topPercent": round(float(score_rec.get("topPercent")), 1)
            if isinstance(score_rec.get("topPercent"), (int, float))
            else None,
        }

    period_label = (
        f"{target_year} 年度回顾" if period == "year"
        else PERIOD_LABELS.get(period, f"{period.replace('year_', '')} 年度回顾" if period.startswith("year_") else "全部生涯记录")
    )
    mode_label = MODE_LABELS.get(mode, "全部海斗模式")

    meta = {
        "puuid": target_puuid,
        "isSelf": target_puuid == self_puuid,
        "name": s_name,
        "tagLine": s_tag,
        "level": s_level,
        "regionCode": s_region,
        "regionName": s_region_name,
        "profileIconUrl": _profile_url(profile_url_fn, s_icon_id),
        "elo": elo_info,
        "period": period,
        "periodLabel": period_label,
        "mode": mode,
        "modeLabel": mode_label,
        "targetYear": target_year,
        "availableYears": sorted(year_counts.keys(), reverse=True),
        "availablePlayers": available_players,
        "totalCachedGames": len(all_pairs),
        "generatedAt": datetime.datetime.now().strftime("%Y.%m.%d"),
    }

    if not filtered:
        return {
            "ok": True,
            "empty": True,
            "meta": meta,
            "message": "当前筛选条件下暂无对局记录，试试切换「全部生涯记录」或「全部海斗模式」，或先同步战绩。",
        }

    # --- Core aggregations ---
    games_n = len(filtered)
    wins_n = 0
    total_sec = 0
    total_k = total_d = total_a = 0
    total_dmg = total_taken = total_heal_shield = total_cc = total_gold = 0
    dmg_per_1k_sum = 0.0
    dmg_per_1k_cnt = 0

    max_win_streak = cur_win = 0
    max_loss_streak = cur_loss = 0

    queue_agg = defaultdict(lambda: {"games": 0, "wins": 0})
    role_counter = Counter()
    hour_agg = [{"hour": h, "games": 0, "wins": 0} for h in range(24)]
    month_agg = defaultdict(lambda: {"games": 0, "wins": 0})
    month_champs = defaultdict(Counter)
    month_peak_damage = Counter()
    month_streaks = {}
    month_streak = 0
    month_streak_key = ""
    day_agg = defaultdict(lambda: {"games": 0, "wins": 0})
    night_games = 0
    weekend_games = 0

    champ_agg = {}
    aug_agg = {}
    aug_games_count = 0
    aug_total_picked = 0
    rarity_counts = {"prismatic": 0, "gold": 0, "silver": 0, "other": 0}

    ally_agg = {}
    enemy_agg = {}
    games_with_recurring_mate = 0

    # Records trackers
    records = {}
    current_game_augments = []

    def _consider_record(key, label, score_val, value_text, sub_text, g, me, c_info, higher=True):
        if score_val is None or not math.isfinite(score_val):
            return
        prev = records.get(key)
        better = (prev is None) or (score_val > prev["_score"] if higher else score_val < prev["_score"])
        if not better:
            return
        ts = _ts_sec(g.get("gameCreation"))
        dt_str = datetime.datetime.fromtimestamp(ts).strftime("%m/%d") if ts > 0 else ""
        cid = _safe_int(me.get("championId"))
        duration_seconds = max(0, _safe_int(g.get("durationSeconds"), _safe_int(me.get("gameDuration"), 0)))
        records[key] = {
            "_score": score_val,
            "key": key,
            "label": label,
            "valueText": value_text,
            "subText": sub_text,
            "championId": cid,
            "championName": c_info["name"],
            "championIconUrl": c_info["iconUrl"],
            "championSplashUrl": c_info["splashUrl"],
            "kdaText": f"{_safe_int(me.get('kills'))}/{_safe_int(me.get('deaths'))}/{_safe_int(me.get('assists'))}",
            "date": dt_str,
            "durationText": f"{duration_seconds // 60}:{duration_seconds % 60:02d}" if duration_seconds else "",
            "augments": list(current_game_augments),
            "win": bool(me.get("win")),
            "gameId": str(g.get("gameId") or ""),
        }

    # Pre-scan ally frequency to compute duo vs solo ratio cleanly
    ally_freq_prescan = Counter()
    for g, me in filtered:
        my_team = me.get("teamId")
        for p in g.get("participants") or []:
            pu = p.get("puuid")
            if pu and pu != target_puuid and p.get("teamId") == my_team:
                ally_freq_prescan[pu] += 1
    recurring_allies = {pu for pu, c in ally_freq_prescan.items() if c >= 3}

    champ_meta_cache = {}

    def _champ_info(cid, fallback_name=""):
        if cid in champ_meta_cache:
            return champ_meta_cache[cid]
        c = (assets_mod.champion(cid) or {}) if assets_mod else {}
        info = {
            "id": cid,
            "name": c.get("name") or fallback_name or f"英雄 #{cid}",
            "title": c.get("title") or "",
            "alias": c.get("alias") or "",
            "roles": list(c.get("roles") or []),
            "iconUrl": _asset_url(asset_url_fn, assets_mod.hero_icon(cid)) if assets_mod else "",
            "splashUrl": _asset_url(asset_url_fn, assets_mod.hero_splash(cid)) if assets_mod else "",
        }
        champ_meta_cache[cid] = info
        return info

    first_ts = None
    last_ts = None

    for g, me in filtered:
        win = bool(me.get("win"))
        if win:
            wins_n += 1
            cur_win += 1
            cur_loss = 0
            if cur_win > max_win_streak:
                max_win_streak = cur_win
        else:
            cur_loss += 1
            cur_win = 0
            if cur_loss > max_loss_streak:
                max_loss_streak = cur_loss

        dur = _safe_int(g.get("durationSeconds"), 0)
        total_sec += dur
        k = _safe_int(me.get("kills"))
        d = _safe_int(me.get("deaths"))
        a = _safe_int(me.get("assists"))
        dmg = _safe_int(me.get("damage"))
        taken = _safe_int(me.get("damageTaken"))
        heal_team = _safe_int(me.get("healTeam"))
        shield_team = _safe_int(me.get("shieldTeam"))
        heal_self = _safe_int(me.get("heal"))
        hs_val = heal_team + shield_team
        cc = _safe_int(me.get("ccTime"))
        gold = _safe_int(me.get("gold"))

        total_k += k
        total_d += d
        total_a += a
        total_dmg += dmg
        total_taken += taken
        total_heal_shield += hs_val
        total_cc += cc
        total_gold += gold
        if gold >= 3000 and dmg > 0:
            dpg = dmg / (gold / 1000.0)
            dmg_per_1k_sum += dpg
            dmg_per_1k_cnt += 1
        else:
            dpg = 0.0

        qid = _safe_int(g.get("queueId"), 0)
        queue_agg[qid]["games"] += 1
        queue_agg[qid]["wins"] += int(win)

        ts = _ts_sec(g.get("gameCreation"))
        if ts > 0:
            if first_ts is None or ts < first_ts:
                first_ts = ts
            if last_ts is None or ts > last_ts:
                last_ts = ts
            dt = datetime.datetime.fromtimestamp(ts)
            hour_agg[dt.hour]["games"] += 1
            hour_agg[dt.hour]["wins"] += int(win)
            if dt.hour >= 22 or dt.hour <= 3:
                night_games += 1
            if dt.weekday() >= 5:
                weekend_games += 1
            mkey = dt.strftime("%Y-%m")
            if month_streak and month_streak_key != mkey:
                month_streak = 0
            month_streak_key = mkey
            month_agg[mkey]["games"] += 1
            month_agg[mkey]["wins"] += int(win)
            cid = _safe_int(me.get("championId"))
            month_champs[mkey][cid] += 1
            month_peak_damage[mkey] = max(dmg, month_peak_damage[mkey])
            month_streak = month_streak + 1 if win else 0
            month_streaks[mkey] = max(month_streaks.get(mkey, 0), month_streak)
            dkey = dt.strftime("%Y-%m-%d")
            day_agg[dkey]["games"] += 1
            day_agg[dkey]["wins"] += int(win)

        cid = _safe_int(me.get("championId"))
        c_info = _champ_info(cid, me.get("championName") or "")
        for r in c_info["roles"][:1]:
            role_counter[r] += 1

        ce = champ_agg.get(cid)
        if ce is None:
            ce = champ_agg[cid] = {
                "id": cid,
                "name": c_info["name"],
                "title": c_info["title"],
                "alias": c_info["alias"],
                "roles": c_info["roles"],
                "iconUrl": c_info["iconUrl"],
                "splashUrl": c_info["splashUrl"],
                "games": 0, "wins": 0, "kills": 0, "deaths": 0, "assists": 0, "damage": 0,
                "bestScore": -1, "bestGame": "",
            }
        ce["games"] += 1
        ce["wins"] += int(win)
        ce["kills"] += k
        ce["deaths"] += d
        ce["assists"] += a
        ce["damage"] += dmg
        perf_score = (k * 2 + a) / max(1, d) + (dmg / 15000.0)
        if perf_score > ce["bestScore"]:
            ce["bestScore"] = perf_score
            ce["bestGame"] = f"{k}/{d}/{a} · {dmg/1000:.1f}k 伤害"

        # Augments
        game_augments = []
        champion_augments = ce.setdefault("augmentCounts", {})
        if any(me.get("augments") or []):
            aug_games_count += 1
            for augment_row, rk, desc in _recap_augments(me, assets_mod, asset_url_fn):
                aug_name = augment_row["name"]
                aug_total_picked += 1
                game_augments.append(augment_row)
                counted = champion_augments.get(aug_name)
                if counted is None:
                    counted = champion_augments[aug_name] = {**augment_row, "games": 0}
                counted["games"] += 1
                rarity_counts[rk] += 1
                # 按中文名称合并 Arena(48) 与 Mayhem(1048) 的同名强化，并回落按名称取图标
                ae = aug_agg.get(aug_name)
                if ae is None:
                    ae = aug_agg[aug_name] = {
                        **augment_row,
                        "rarityKey": rk,
                        "desc": desc,
                        "games": 0, "wins": 0,
                    }
                elif not ae["iconUrl"]:
                    ae["iconUrl"] = augment_row["iconUrl"]
                ae["games"] += 1
                ae["wins"] += int(win)
        current_game_augments = game_augments

        # Social: allies & enemies
        my_team = me.get("teamId")
        game_ts = _ts_sec(g.get("gameCreation"))
        game_month = datetime.datetime.fromtimestamp(game_ts).strftime("%Y-%m") if game_ts > 0 else ""
        has_rec_mate = False
        for p in g.get("participants") or []:
            pu = p.get("puuid")
            if not pu or pu == target_puuid:
                continue
            pname = p.get("name") or "神秘玩家"
            ptag = p.get("tagLine") or ""
            picon = _safe_int(p.get("profileIconId"))
            if p.get("teamId") == my_team:
                if pu in recurring_allies:
                    has_rec_mate = True
                row = ally_agg.get(pu)
                if row is None:
                    row = ally_agg[pu] = {
                        "puuid": pu, "name": pname, "tagLine": ptag,
                        "iconId": picon, "games": 0, "wins": 0, "monthly": defaultdict(lambda: {"games": 0, "wins": 0}),
                    }
                row["games"] += 1
                row["wins"] += int(win)
                if game_month:
                    row["monthly"][game_month]["games"] += 1
                    row["monthly"][game_month]["wins"] += int(win)
                if pname and pname != "神秘玩家":
                    row["name"] = pname
                if ptag:
                    row["tagLine"] = ptag
                if picon:
                    row["iconId"] = picon
            else:
                row = enemy_agg.get(pu)
                if row is None:
                    row = enemy_agg[pu] = {
                        "puuid": pu, "name": pname, "tagLine": ptag,
                        "iconId": picon, "games": 0, "wins": 0,
                    }
                row["games"] += 1
                row["wins"] += int(win)
                if pname and pname != "神秘玩家":
                    row["name"] = pname
                if picon:
                    row["iconId"] = picon
        if has_rec_mate:
            games_with_recurring_mate += 1

        # Records
        _consider_record("maxDamage", "单局最高输出", dmg, f"{dmg:,}", f"{dmg/1000:.1f}k 对英雄伤害", g, me, c_info)
        _consider_record("maxKills", "单局最高击杀", k + a * 0.01, f"{k} 杀", f"战绩 {k}/{d}/{a}", g, me, c_info)
        kda_game = (k + a) / max(1, d)
        if k + a >= 12:
            _consider_record("bestKda", "神级 KDA 局", kda_game, f"{kda_game:.1f}", f"{k}/{d}/{a} 统治级表现", g, me, c_info)
        _consider_record("maxDamageTaken", "不灭肉山承伤", taken, f"{taken:,}", f"{taken/1000:.1f}k 承受伤害", g, me, c_info)
        if hs_val > 0 or heal_self > 0:
            hs_metric = hs_val if hs_val >= 3000 else heal_self
            hs_sub = f"{hs_val/1000:.1f}k 队友护疗" if hs_val >= 3000 else f"{heal_self/1000:.1f}k 总治疗"
            _consider_record("maxHealShield", "妙手回春护疗", hs_metric, f"{hs_metric:,}", hs_sub, g, me, c_info)
        if cc > 0:
            _consider_record("maxCc", "最强控制时长", cc, f"{cc} 秒", f"整局硬控对手 {cc} 秒", g, me, c_info)
        if dur >= 240:
            _consider_record("longestGame", "最持久鏖战", dur, f"{dur//60}分{dur%60:02d}秒", f"拉锯血战 · {'险胜' if win else '惜败'}", g, me, c_info)
        if win and dur >= 300:
            _consider_record("fastestWin", "最快极速平推", dur, f"{dur//60}分{dur%60:02d}秒", "一气呵成速通局", g, me, c_info, higher=False)
        if dpg > 0 and dur >= 420:
            _consider_record("maxDmgPer1kGold", "极致经济转化", dpg, f"{int(dpg):,}", "每千金币打出伤害", g, me, c_info)

    # --- Post-process Overview ---
    win_rate = _pct(wins_n, games_n)
    avg_k = round(total_k / games_n, 1)
    avg_d = round(total_d / games_n, 1)
    avg_a = round(total_a / games_n, 1)
    kda_total = round((total_k + total_a) / max(1, total_d), 2)
    avg_dmg = int(round(total_dmg / games_n))
    avg_dpg = int(round(dmg_per_1k_sum / dmg_per_1k_cnt)) if dmg_per_1k_cnt else 0
    total_minutes = round(total_sec / 60.0, 1)
    total_hours = round(total_sec / 3600.0, 1)

    # Active days & longest consecutive active day streak
    sorted_days = sorted(day_agg.keys())
    max_day_streak = cur_day_streak = 0
    prev_d = None
    busiest = None
    for dkey in sorted_days:
        info = day_agg[dkey]
        if busiest is None or info["games"] > busiest["games"]:
            busiest = {"date": dkey, "games": info["games"], "wins": info["wins"]}
        dt_obj = datetime.datetime.strptime(dkey, "%Y-%m-%d").date()
        if prev_d and (dt_obj - prev_d).days == 1:
            cur_day_streak += 1
        else:
            cur_day_streak = 1
        if cur_day_streak > max_day_streak:
            max_day_streak = cur_day_streak
        prev_d = dt_obj

    first_dt = datetime.datetime.fromtimestamp(first_ts) if first_ts else datetime.datetime.now()
    last_dt = datetime.datetime.fromtimestamp(last_ts) if last_ts else datetime.datetime.now()
    span_days = max(1, (last_dt.date() - first_dt.date()).days + 1)

    mode_by_name = defaultdict(lambda: {"queueId": 0, "games": 0, "wins": 0})
    for qid, qd in queue_agg.items():
        mname = _queue_name(qid)
        slot = mode_by_name[mname]
        if not slot["queueId"]:
            slot["queueId"] = qid
        slot["games"] += qd["games"]
        slot["wins"] += qd["wins"]
    mode_breakdown = []
    for mname, qd in sorted(mode_by_name.items(), key=lambda kv: -kv[1]["games"]):
        mode_breakdown.append({
            "queueId": qd["queueId"],
            "name": mname,
            "games": qd["games"],
            "wins": qd["wins"],
            "winRate": _pct(qd["wins"], qd["games"]),
            "share": _pct(qd["games"], games_n),
        })

    role_total = sum(role_counter.values()) or 1
    role_breakdown = [
        {
            "role": r,
            "name": ROLE_CN.get(r, r),
            "games": c,
            "share": _pct(c, role_total),
        }
        for r, c in role_counter.most_common()
    ]

    overview = {
        "games": games_n,
        "wins": wins_n,
        "losses": games_n - wins_n,
        "winRate": win_rate,
        "totalMinutes": total_minutes,
        "totalHours": total_hours,
        "avgMinutes": round(total_minutes / games_n, 1),
        "totalKills": total_k,
        "totalDeaths": total_d,
        "totalAssists": total_a,
        "avgKills": avg_k,
        "avgDeaths": avg_d,
        "avgAssists": avg_a,
        "kda": kda_total,
        "totalDamage": total_dmg,
        "avgDamage": avg_dmg,
        "totalDamageTaken": total_taken,
        "avgDamageTaken": int(round(total_taken / games_n)),
        "totalHealShield": total_heal_shield,
        "totalCcSeconds": total_cc,
        "totalGold": total_gold,
        "avgDmgPer1kGold": avg_dpg,
        "firstGameDate": first_dt.strftime("%Y.%m.%d"),
        "lastGameDate": last_dt.strftime("%Y.%m.%d"),
        "spanDays": span_days,
        "activeDays": len(sorted_days),
        "maxActiveDayStreak": max_day_streak,
        "busiestDay": busiest,
        "maxWinStreak": max_win_streak,
        "maxLossStreak": max_loss_streak,
        "currentStreak": {"type": "win" if cur_win > 0 else "loss", "count": cur_win or cur_loss},
        "modeBreakdown": mode_breakdown,
        "roleBreakdown": role_breakdown,
    }

    # --- Post-process Rhythm ---
    for h in hour_agg:
        h["winRate"] = _pct(h["wins"], h["games"])
    peak_entry = max(hour_agg, key=lambda x: x["games"])
    peak_hour = peak_entry["hour"]
    night_ratio = _pct(night_games, games_n)
    weekend_ratio = _pct(weekend_games, games_n)

    monthly = []
    for mk in sorted(month_agg.keys()):
        md = month_agg[mk]
        m_num = int(mk.split("-")[1])
        fav_id, fav_games = month_champs[mk].most_common(1)[0]
        fav = _champ_info(fav_id)
        monthly.append({
            "month": mk,
            "label": f"{m_num}月",
            "games": md["games"],
            "wins": md["wins"],
            "winRate": _pct(md["wins"], md["games"]),
            "favorite": {"name": fav["name"], "games": fav_games, "iconUrl": fav["iconUrl"]},
            "peakDamage": month_peak_damage[mk],
            "maxWinStreak": month_streaks.get(mk, 0),
        })

    rhythm = {
        "hours": hour_agg,
        "peakHour": peak_hour,
        "peakHourLabel": f"{peak_hour:02d}:00 - {(peak_hour + 1) % 24:02d}:00",
        "peakHourGames": peak_entry["games"],
        "nightGames": night_games,
        "nightRatio": night_ratio,
        "weekendRatio": weekend_ratio,
        "monthly": monthly,
        "daily": [
            {"date": date, "games": day_agg[date]["games"], "wins": day_agg[date]["wins"]}
            for date in sorted(day_agg)
        ],
        "heatmap": _build_heatmap(day_agg, last_dt),
        "chronotype": _compute_chronotype(hour_agg, night_ratio, peak_hour),
    }

    # --- Post-process Champions ---
    mvp, scored, awards = _match_awards(filtered, assets_mod, asset_url_fn, records.get("maxDamage"))
    champ_rows = []
    for ce in champ_agg.values():
        g_c = ce["games"]
        champ_rows.append({
            "id": ce["id"],
            "name": ce["name"],
            "title": ce["title"],
            "alias": ce["alias"],
            "roles": ce["roles"],
            "iconUrl": ce["iconUrl"],
            "splashUrl": ce["splashUrl"],
            "games": g_c,
            "mvp": mvp[ce["id"]],
            "scoredGames": scored[ce["id"]],
            "wins": ce["wins"],
            "winRate": _pct(ce["wins"], g_c),
            "kda": round((ce["kills"] + ce["assists"]) / max(1, ce["deaths"]), 2),
            "avgKills": round(ce["kills"] / g_c, 1),
            "avgDeaths": round(ce["deaths"] / g_c, 1),
            "avgAssists": round(ce["assists"] / g_c, 1),
            "avgDamage": int(round(ce["damage"] / g_c)),
            "bestGame": ce["bestGame"],
            "topAugment": (
                {k: v for k, v in min(ce.get("augmentCounts", {}).values(),
                                      key=lambda a: (-a["games"], a["name"]), default={}).items()
                 if k in ("id", "name", "iconUrl", "rarity", "rarityColor", "games")}
                or None
            ),
        })
    champ_rows.sort(key=lambda x: (-x["games"], -x["winRate"], x["id"]))
    damage_record = records.get("maxDamage")
    damage_champ = None
    if damage_record and damage_record["_score"] > 0:
        damage_champ = next(({**row, "peakDamage": damage_record["_score"]} for row in champ_rows
                             if row["id"] == damage_record["championId"]), None)
    galaxy = [{"id": row["id"], "iconUrl": row["iconUrl"]} for row in champ_rows]

    # --- Owned Skins Wardrobe (优先匹配已游玩高频英雄的已拥有皮肤) ---
    owned_by_champ, skins_live = load_owned_skins_map(core=core, target_puuid=target_puuid)

    def _enrich_skin(sk, games_played=0, wr_played=0.0):
        return {
            "id": sk["id"],
            "championId": sk["championId"],
            "championName": sk.get("championName") or "",
            "skinName": sk.get("skinName") or "",
            "lastSelected": bool(sk.get("lastSelected")),
            "games": games_played,
            "winRate": wr_played,
            "splashUrl": _lcu_asset_url(sk.get("splashPath")),
            "portraitUrl": _lcu_asset_url(sk.get("loadScreenPath") or sk.get("splashPath")),
            "tileUrl": _lcu_asset_url(sk.get("tilePath") or sk.get("loadScreenPath")),
        }

    for row in champ_rows:
        sks = owned_by_champ.get(str(row["id"])) or []
        enriched = [_enrich_skin(s, row["games"], row["winRate"]) for s in sks[:6]]
        row["ownedSkins"] = enriched
        if enriched:
            row["preferredSplashUrl"] = enriched[0]["portraitUrl"] or row["splashUrl"]
            row["preferredWideUrl"] = enriched[0]["splashUrl"] or row["splashUrl"]
            row["preferredSkinName"] = enriched[0]["skinName"]
        else:
            row["preferredSplashUrl"] = row["splashUrl"]
            row["preferredWideUrl"] = row["splashUrl"]
            row["preferredSkinName"] = ""

    top5 = champ_rows[:5]

    featured_skins = []
    seen_skin_ids = set()
    for row in champ_rows:
        for sk in row.get("ownedSkins") or []:
            if sk["id"] in seen_skin_ids:
                continue
            seen_skin_ids.add(sk["id"])
            featured_skins.append(sk)
            if len(featured_skins) >= 16:
                break
        if len(featured_skins) >= 16:
            break

    total_owned_skins = sum(len(v) for v in owned_by_champ.values())
    wardrobe = {
        "live": bool(skins_live and total_owned_skins > 0),
        "totalOwnedSkins": total_owned_skins,
        "ownedChampionCount": len(owned_by_champ),
        "featuredSkins": featured_skins,
    }

    min_qual = 4 if games_n >= 40 else 2
    qual_champs = sorted((c for c in champ_rows if c["id"] and c["games"] >= min_qual),
                         key=lambda c: (-c["wins"] / c["games"], -c["games"], c["id"]))
    win_rate_god = qual_champs[0] if qual_champs else None
    mvp_leaders = sorted((c for c in champ_rows if c["id"] and c["mvp"]),
                         key=lambda c: (-c["mvp"], c["scoredGames"], c["id"]))
    obsession_candidates = [c for c in qual_champs if c["winRate"] < 50]
    obsession = min(obsession_candidates, key=lambda x: (x["winRate"], -x["games"])) if obsession_candidates else None
    if obsession:
        loss = next(((g, p) for g, p in reversed(filtered)
                     if g.get("gameId") and _safe_int(p.get("championId")) == obsession["id"] and not p.get("win")), None)
        if loss:
            g, player = loss
            awards["fun"].append({
                **_recap_spotlight(g, player, assets_mod, asset_url_fn, hexdata.load()),
                "key": "obsession", "title": "嘴硬的绝活哥",
                "value": f'{obsession["games"]} 局 · {obsession["winRate"]:.1f}% 胜率',
                "note": "达到出场门槛但胜率低于 50%，代表局为该英雄败局",
            })

    champions = {
        "uniqueCount": len(champ_rows),
        "top5": top5,
        "signature": top5[0] if top5 else None,
        "winRateGod": win_rate_god,
        "minGames": min_qual,
        "winLeaders": qual_champs[:3],
        "mvpLeaders": mvp_leaders[:3],
        "galaxy": galaxy,
        "damageKing": damage_champ,
        "obsession": obsession,
        "oneTrickRatio": _pct(top5[0]["games"], games_n) if top5 else 0.0,
    }

    # --- Post-process Augments ---
    aug_rows = []
    for ae in aug_agg.values():
        aug_rows.append({
            **ae,
            "winRate": _pct(ae["wins"], ae["games"]),
        })
    aug_rows.sort(key=lambda x: (-x["games"], -x["winRate"], x["id"]))
    aug_qual = [a for a in aug_rows if a["games"] >= (3 if aug_games_count >= 30 else 2)]
    lucky_augs = sorted(aug_qual, key=lambda x: (-x["winRate"], -x["games"]))[:4]

    augments = {
        "totalPicked": aug_total_picked,
        "uniqueCount": len(aug_rows),
        "gamesWithAugments": aug_games_count,
        "rarityCounts": rarity_counts,
        "prismaticRate": _pct(rarity_counts["prismatic"], aug_total_picked),
        "goldRate": _pct(rarity_counts["gold"], aug_total_picked),
        "silverRate": _pct(rarity_counts["silver"], aug_total_picked),
        "topAugments": aug_rows[:8],
        "luckyAugments": lucky_augs,
    }

    # --- Post-process Social ---
    ally_rows = []
    for row in ally_agg.values():
        wr_a = _pct(row["wins"], row["games"])
        if row["games"] >= 50:
            syn = "生死之交 · 灵魂搭子"
        elif row["games"] >= 15:
            syn = "固定车队 · 默契战友"
        elif row["games"] >= 5:
            syn = "常驻伙伴"
        else:
            syn = "缘分队友"
        ally_rows.append({
            "puuid": row["puuid"],
            "name": row["name"],
            "tagLine": row["tagLine"],
            "profileIconUrl": _profile_url(profile_url_fn, row["iconId"]),
            "games": row["games"],
            "wins": row["wins"],
            "winRate": wr_a,
            "share": _pct(row["games"], games_n),
            "synergyLabel": syn,
        })
    ally_rows.sort(key=lambda x: (-x["games"], -x["winRate"]))
    best_duo = ally_rows[0] if (ally_rows and ally_rows[0]["games"] >= 2) else None
    if best_duo:
        duo_puuid = best_duo["puuid"]
        live_duo_icon = _lcu_profile_icon(core, lcu_port, lcu_token, duo_puuid) if lcu else 0
        if live_duo_icon:
            _RECENT_PROFILE_ICONS[duo_puuid] = live_duo_icon
            _cache_profile_icon(assets_mod, live_duo_icon, lcu_port, lcu_token)
        duo_icon = live_duo_icon or _RECENT_PROFILE_ICONS.get(duo_puuid, 0)
        if duo_icon:
            best_duo["profileIconUrl"] = _profile_url(profile_url_fn, duo_icon)
        counts = ally_agg[best_duo["puuid"]]["monthly"]
        best_duo["monthly"] = [
            {"month": month, "games": counts[month]["games"], "wins": counts[month]["wins"]}
            for month in sorted(counts)
        ]

    enemy_rows = []
    for row in enemy_agg.values():
        if row["games"] < 2:
            continue
        enemy_rows.append({
            "puuid": row["puuid"],
            "name": row["name"],
            "tagLine": row["tagLine"],
            "profileIconUrl": _profile_url(profile_url_fn, row["iconId"]),
            "games": row["games"],
            "winsAgainst": row["wins"],
            "lossesAgainst": row["games"] - row["wins"],
            "winRateAgainst": _pct(row["wins"], row["games"]),
        })
    enemy_rows.sort(key=lambda x: (-x["games"], -x["winsAgainst"]))

    social = {
        "bestDuo": best_duo,
        "topTeammates": ally_rows[:5],
        "topNemesis": enemy_rows[0] if enemy_rows else None,
        "partyRatio": _pct(games_with_recurring_mate, games_n),
        "soloRatio": round(100.0 - _pct(games_with_recurring_mate, games_n), 1),
    }

    # --- 6-Axis Radar (calibrated for ARAM/Mayhem/Arena scale) ---
    avg_taken = overview["avgDamageTaken"]
    avg_cc = total_cc / games_n
    avg_hs = total_heal_shield / games_n

    radar_map = {
        "offense": round(_clamp(avg_dmg / 420.0, 22, 99)),
        "execution": round(_clamp(avg_k * 7.4, 20, 99)),
        "teamplay": round(_clamp((avg_a * 4.5) + (win_rate - 45) * 0.8, 25, 99)),
        "survival": round(_clamp((avg_taken / 430.0) * 0.55 + (14.5 - min(14.5, avg_d)) * 5.2, 22, 99)),
        "utility": round(_clamp((avg_cc * 2.2) + (avg_hs / 140.0) + (avg_a * 1.6), 20, 99)),
        "efficiency": round(_clamp((avg_dpg / 34.0) if avg_dpg else 55, 22, 99)),
    }
    radar = [
        {"key": "offense", "label": "输出火力", "value": radar_map["offense"], "rawText": f"场均 {avg_dmg/1000:.1f}k"},
        {"key": "execution", "label": "终结收割", "value": radar_map["execution"], "rawText": f"场均 {avg_k:.1f} 杀"},
        {"key": "teamplay", "label": "团战协同", "value": radar_map["teamplay"], "rawText": f"场均 {avg_a:.1f} 助"},
        {"key": "survival", "label": "生存韧性", "value": radar_map["survival"], "rawText": f"场均承伤 {avg_taken/1000:.1f}k"},
        {"key": "utility", "label": "控制护疗", "value": radar_map["utility"], "rawText": f"场均控 {avg_cc:.0f}s"},
        {"key": "efficiency", "label": "经济转化", "value": radar_map["efficiency"], "rawText": f"{avg_dpg}/千金"},
    ]

    persona = _compute_persona(overview, radar_map, rhythm, augments, social, champions, role_breakdown)
    persona["radar"] = radar

    # Clean records list (strip internal _score)
    record_order = [
        "maxDamage", "maxKills", "bestKda", "maxDamageTaken",
        "maxHealShield", "maxCc", "maxDmgPer1kGold", "fastestWin", "longestGame",
    ]
    records_list = []
    for k in record_order:
        if k in records:
            r = dict(records[k])
            r.pop("_score", None)
            records_list.append(r)

    return {
        "ok": True,
        "empty": False,
        "meta": meta,
        "overview": overview,
        "rhythm": rhythm,
        "persona": persona,
        "champions": champions,
        "awards": awards,
        "wardrobe": wardrobe,
        "augments": augments,
        "social": social,
        "records": records_list,
    }


def decode_data_url_png(data_url):
    """解码前端 Canvas 导出的 data:image/png;base64,... 字符串。"""
    if not isinstance(data_url, str) or not data_url:
        raise ValueError("图片数据为空")
    if "," in data_url:
        _, b64 = data_url.split(",", 1)
    else:
        b64 = data_url
    raw = base64.b64decode(b64)
    if len(raw) < 64 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("无效的 PNG 图片数据")
    return raw


def save_recap_png(data_url, filename=None, target_dir=None):
    """把 PNG 字节落盘到 exports/recap 目录或指定路径。"""
    raw = decode_data_url_png(data_url)
    out_dir = target_dir or os.path.join(paths.APP_ROOT, "exports", "recap")
    paths.ensure_dir(out_dir)
    safe_name = os.path.basename(str(filename or "")).strip()
    if not safe_name:
        safe_name = f"HaidouRecap_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    if not safe_name.lower().endswith(".png"):
        safe_name += ".png"
    # Strip Windows invalid filename chars
    for ch in '<>:"/\\|?*':
        safe_name = safe_name.replace(ch, "_")
    full_path = os.path.join(out_dir, safe_name)
    with open(full_path, "wb") as f:
        f.write(raw)
    return {"ok": True, "path": full_path, "dir": out_dir, "bytes": len(raw)}


def copy_png_to_clipboard_win(data_url):
    """在 Windows 下将 PNG 以 CF_DIB 写入系统剪贴板，支持微信/QQ 直接 Ctrl+V。"""
    raw = decode_data_url_png(data_url)
    from PIL import Image
    import ctypes
    from ctypes import wintypes

    img = Image.open(io.BytesIO(raw)).convert("RGB")
    bmp_buf = io.BytesIO()
    img.save(bmp_buf, "BMP")
    dib_bytes = bmp_buf.getvalue()[14:]  # Strip 14-byte BITMAPFILEHEADER -> CF_DIB

    CF_DIB = 8
    GMEM_MOVEABLE = 0x0002

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL

    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_bytes))
    if not h_mem:
        raise RuntimeError("系统内存分配失败")
    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        raise RuntimeError("剪贴板内存锁定失败")
    ctypes.memmove(ptr, dib_bytes, len(dib_bytes))
    kernel32.GlobalUnlock(h_mem)

    opened = False
    for _ in range(5):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.05)
    if not opened:
        kernel32.GlobalFree(h_mem)
        raise RuntimeError("剪贴板被其他程序占用，请重试")

    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_DIB, h_mem):
            kernel32.GlobalFree(h_mem)
            raise RuntimeError("写入剪贴板失败")
    finally:
        user32.CloseClipboard()

    return {"ok": True, "width": img.width, "height": img.height}
