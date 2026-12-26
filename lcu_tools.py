#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lcu_tools.py —— LCU 客户端扩展工具集

提供：
1. 个人主页背景皮肤切换 & 好友列表在线状态/伪装段位设置
2. 选人界面聊天室一键播报（支持自定义模板）
3. 推荐符文一键套用 & 召唤师技能一键套用（D/F 闪现自适应）
"""
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import automation
import paths

FLASH_ID = 4
SNOWBALL_ID = 32
IGNITE_ID = 14
HEAL_ID = 7
GHOST_ID = 6
SMITE_ID = 11
BARRIER_ID = 21
EXHAUST_ID = 3
CLEANSE_ID = 1

SPELL_NAMES = {
    1: "净化", 3: "虚弱", 4: "闪现", 6: "疾跑", 7: "治疗",
    11: "惩戒", 12: "传送", 14: "点燃", 21: "屏障", 32: "雪球",
}

DEFAULT_CHAT_TEMPLATES = [
    {
        "id": "team_brief",
        "name": "队友战绩速报",
        "text": "【HaidouKit Open】{name} ({hero}) | 近期胜率 {winRate}% | KDA {kda}",
    },
    {
        "id": "premade_warn",
        "name": "开黑提示",
        "text": "【开黑探测】{side}发现组排：{premade}",
    },
    {
        "id": "enemy_alert",
        "name": "对手重点关注",
        "text": "【对手预警】{name} ({hero}) 近期胜率 {winRate}%，注意针对！",
    },
]


def _lcu_req(core, path, method="GET", body=None, timeout=4.0):
    got = core.find_lcu()
    if not got:
        try:
            got = core.find_lcu(force=True)
        except TypeError:
            got = core.find_lcu()
    if not got:
        return False, None, 0, "客户端未连接"
    port, token = got
    ok, data, code = automation._req(port, token, path, method=method, body=body, timeout=timeout)
    if not ok and code == 0:
        inv = getattr(core, "invalidate_lcu_cache", None)
        if callable(inv):
            inv()
        try:
            got2 = core.find_lcu(force=True)
        except TypeError:
            got2 = core.find_lcu()
        if got2:
            port2, token2 = got2
            ok, data, code = automation._req(port2, token2, path, method=method, body=body, timeout=timeout)
    return ok, data, code, None


# ------------------------------------------------------------------ A. 主页背景 & 伪装状态
def get_champion_skins(core, champion_id):
    try:
        cid = int(champion_id)
    except Exception:
        return {"ok": False, "error": "无效英雄 ID"}
    ok, data, code, err = _lcu_req(core, f"/lol-game-data/assets/v1/champions/{cid}.json", timeout=5.0)
    if err:
        return {"ok": False, "error": err}
    if not ok or not isinstance(data, dict):
        return {"ok": False, "error": f"获取皮肤列表失败 (HTTP {code})"}
    skins = []
    for sk in (data.get("skins") or []):
        if not isinstance(sk, dict) or not sk.get("id"):
            continue
        skins.append({
            "id": int(sk["id"]),
            "name": sk.get("name") or str(sk["id"]),
            "isBase": bool(sk.get("isBase")),
        })
    return {"ok": True, "championId": cid, "skins": skins}


def set_profile_background(core, skin_id):
    try:
        sid = int(skin_id)
    except Exception:
        return {"ok": False, "error": "无效皮肤 ID"}
    ok, data, code, err = _lcu_req(
        core,
        "/lol-summoner/v1/current-summoner/summoner-profile",
        method="POST",
        body={"key": "backgroundSkinId", "value": sid},
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": f"设置背景失败 (HTTP {code})"}
    return {"ok": True, "skinId": sid}


def set_presence(core, status_msg=None, availability=None, tier=None, division=None, queue="RANKED_SOLO_5x5", fake_ingame_hours=None):
    ok, me, code, err = _lcu_req(core, "/lol-chat/v1/me", method="GET")
    if err:
        return {"ok": False, "error": err}
    if not ok or not isinstance(me, dict):
        return {"ok": False, "error": f"读取在线状态失败 (HTTP {code})"}

    payload = {}
    if status_msg is not None:
        payload["statusMessage"] = str(status_msg)
    if availability in ("chat", "away", "dnd", "offline", "mobile"):
        payload["availability"] = availability

    lol_meta = dict(me.get("lol") or {})
    changed_lol = False
    if tier is not None:
        t = str(tier).strip().upper()
        if t in ("", "NONE", "UNRANKED"):
            lol_meta.pop("rankedLeagueTier", None)
            lol_meta.pop("rankedLeagueDivision", None)
        else:
            lol_meta["rankedLeagueTier"] = t
            lol_meta["rankedLeagueQueue"] = queue or "RANKED_SOLO_5x5"
            if t in ("CHALLENGER", "GRANDMASTER", "MASTER"):
                lol_meta["rankedLeagueDivision"] = "NA"
            elif division:
                lol_meta["rankedLeagueDivision"] = str(division).upper()
        changed_lol = True

    if fake_ingame_hours is not None:
        try:
            hrs = float(fake_ingame_hours)
        except (TypeError, ValueError):
            hrs = 0.0
        if hrs > 0:
            hrs = min(hrs, 9999.0)
            lol_meta["gameStatus"] = "inGame"
            lol_meta["timeStamp"] = str(int((time.time() - hrs * 3600.0) * 1000))
            if payload.get("availability") != "offline":
                payload["availability"] = "dnd"
        else:
            lol_meta["gameStatus"] = "outOfGame"
            lol_meta.pop("timeStamp", None)
        changed_lol = True

    if changed_lol:
        payload["lol"] = lol_meta

    ok2, _d2, code2, err2 = _lcu_req(core, "/lol-chat/v1/me", method="PUT", body=payload)
    if err2:
        return {"ok": False, "error": err2}
    if not ok2:
        return {"ok": False, "error": f"修改状态失败 (HTTP {code2})"}
    return {"ok": True}


# ------------------------------------------------------------------ B. 选人聊天室播报
def send_champ_select_chat(core, message):
    msg = str(message or "").strip()
    if not msg:
        return {"ok": False, "error": "播报内容为空"}
    ok, convs, code, err = _lcu_req(core, "/lol-chat/v1/conversations", method="GET")
    if err:
        return {"ok": False, "error": err}
    if not ok or not isinstance(convs, list):
        return {"ok": False, "error": f"读取聊天室失败 (HTTP {code})"}

    target_id = None
    for c in convs:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "championSelect" or "champ-select" in str(c.get("id") or ""):
            target_id = c.get("id")
            break
    if not target_id:
        return {"ok": False, "error": "当前不在选人界面或未找到队伍聊天室"}

    ok2, _d2, code2, err2 = _lcu_req(
        core,
        f"/lol-chat/v1/conversations/{quote(str(target_id), safe='')}/messages",
        method="POST",
        body={"body": msg, "type": "chat"},
    )
    if err2:
        return {"ok": False, "error": err2}
    if not ok2:
        return {"ok": False, "error": f"发送失败 (HTTP {code2})"}
    return {"ok": True}


# ------------------------------------------------------------------ C. 符文 & 召唤师技能一键套用
def _fetch_recommended_pages(core, cid, map_id=12, position="NONE"):
    tried = []
    for mid in (map_id, 12 if map_id != 12 else 11):
        for pos in (position, "NONE", "MIDDLE"):
            key = (mid, pos)
            if key in tried:
                continue
            tried.append(key)
            ok, pages, _code, err = _lcu_req(
                core,
                f"/lol-perks/v1/recommended-pages/champion/{cid}/position/{pos}/map/{mid}",
                method="GET",
            )
            if err:
                return None, err
            if ok and isinstance(pages, list) and pages:
                return pages, None
    return [], None


def apply_recommended_runes(core, champion_id, map_id=12, position="NONE", hero_name=""):
    try:
        cid = int(champion_id)
    except Exception:
        return {"ok": False, "error": "未选中英雄"}

    pages, err = _fetch_recommended_pages(core, cid, map_id=int(map_id or 12), position=position or "NONE")
    if err:
        return {"ok": False, "error": err}
    if not pages:
        return {"ok": False, "error": "未获取到该英雄的官方推荐符文"}

    rec = pages[0] if isinstance(pages[0], dict) else {}
    primary = rec.get("primaryStyleId")
    sub = rec.get("subStyleId")
    perks = [int(x) for x in (rec.get("selectedPerkIds") or []) if x]
    if not primary or not sub or len(perks) < 6:
        return {"ok": False, "error": "推荐符文数据不完整"}

    page_name = f"HaidouKit · {hero_name or cid}"

    ok_inv, inv, _c_inv, err_inv = _lcu_req(core, "/lol-perks/v1/pages", method="GET")
    if err_inv:
        return {"ok": False, "error": err_inv}

    if isinstance(inv, list):
        # 优先覆盖旧的 HaidouKit 页，其次覆盖最后一个可编辑页
        editable = [p for p in inv if isinstance(p, dict) and p.get("isDeletable")]
        haidou_pages = [p for p in editable if str(p.get("name") or "").startswith("HaidouKit")]
        target_del = haidou_pages[0] if haidou_pages else (editable[-1] if len(inv) >= 5 and editable else None)
        if target_del and target_del.get("id"):
            _lcu_req(core, f"/lol-perks/v1/pages/{target_del['id']}", method="DELETE")

    body = {
        "name": page_name,
        "primaryStyleId": int(primary),
        "subStyleId": int(sub),
        "selectedPerkIds": perks[:9],
        "current": True,
    }
    ok_post, created, code_post, err_post = _lcu_req(core, "/lol-perks/v1/pages", method="POST", body=body)
    if err_post:
        return {"ok": False, "error": err_post}
    if not ok_post or not isinstance(created, dict):
        return {"ok": False, "error": f"写入符文页失败 (HTTP {code_post})"}

    if created.get("id"):
        _lcu_req(core, "/lol-perks/v1/currentpage", method="PUT", body=int(created["id"]))
    return {"ok": True, "pageName": page_name, "primaryStyleId": primary, "subStyleId": sub}


def apply_recommended_spells(core, champion_id=None, map_id=12, position="NONE", flash_pos="auto"):
    ok_cs, cs, code_cs, err_cs = _lcu_req(core, "/lol-champ-select/v1/session", method="GET")
    if err_cs:
        return {"ok": False, "error": err_cs}
    if not ok_cs or not isinstance(cs, dict):
        return {"ok": False, "error": f"当前不在选人阶段 (HTTP {code_cs})"}

    local_cell = cs.get("localPlayerCellId")
    me = None
    for p in (cs.get("myTeam") or []):
        if isinstance(p, dict) and p.get("cellId") == local_cell:
            me = p
            break
    if not me:
        return {"ok": False, "error": "未找到本地玩家选人槽位"}

    cid = int(champion_id or me.get("championId") or me.get("championPickIntent") or 0)
    cur_s1 = int(me.get("spell1Id") or 0)
    cur_s2 = int(me.get("spell2Id") or 0)
    fp = str(flash_pos or "auto").upper()
    if fp == "D":
        flash_on_f = False
    elif fp == "F":
        flash_on_f = True
    else:
        # D/F 闪现自适应：保持玩家原本闪现所在的按键位置
        flash_on_f = (cur_s2 == FLASH_ID and cur_s1 != FLASH_ID)

    rec_spells = []
    if cid:
        pages, _ = _fetch_recommended_pages(core, cid, map_id=int(map_id or 12), position=position or "NONE")
        if pages and isinstance(pages[0], dict):
            rec_spells = [int(x) for x in (pages[0].get("summonerSpellIds") or []) if x]

    if len(rec_spells) < 2:
        rec_spells = [FLASH_ID, SNOWBALL_ID if int(map_id or 12) == 12 else IGNITE_ID]

    s_a, s_b = rec_spells[0], rec_spells[1]
    if FLASH_ID in (s_a, s_b):
        other = s_b if s_a == FLASH_ID else s_a
        new_s1, new_s2 = (other, FLASH_ID) if flash_on_f else (FLASH_ID, other)
    else:
        new_s1, new_s2 = s_a, s_b

    ok_p, _d, code_p, err_p = _lcu_req(
        core,
        "/lol-champ-select/v1/session/my-selection",
        method="PATCH",
        body={"spell1Id": new_s1, "spell2Id": new_s2},
    )
    if err_p:
        return {"ok": False, "error": err_p}
    if not ok_p:
        return {"ok": False, "error": f"设置召唤师技能失败 (HTTP {code_p})"}
    return {
        "ok": True,
        "spell1Id": new_s1,
        "spell2Id": new_s2,
        "spell1Name": SPELL_NAMES.get(new_s1, str(new_s1)),
        "spell2Name": SPELL_NAMES.get(new_s2, str(new_s2)),
        "flashKey": "F" if flash_on_f else "D",
    }


# ------------------------------------------------------------------ D. 创建对局与房间工具
CUSTOM_MUTATORS = {
    1: "自选模式",
    2: "征召模式",
    4: "全随机",
    6: "竞技征召 (5 Ban)",
}

SPECTATOR_POLICIES = ("AllAllowed", "LobbyAllowed", "DropInOnly", "NotAllowed")
GAME_MODES = ("PRACTICETOOL", "CLASSIC", "ARAM", "URF", "CHERRY")

BOT_DIFFICULTY_FALLBACK = {
    "INTRO": ["RSINTRO", "EASY", "RSBEGINNER"],
    "EASY": ["EASY", "RSBEGINNER", "RSINTRO"],
    "MEDIUM": ["MEDIUM", "RSINTERMEDIATE", "EASY", "RSBEGINNER"],
    "RSINTRO": ["RSINTRO", "EASY"],
    "RSBEGINNER": ["RSBEGINNER", "EASY"],
    "RSINTERMEDIATE": ["RSINTERMEDIATE", "MEDIUM"],
}

POPULAR_QUEUE_PRESETS = [
    (2400, "海克斯大乱斗", "aram", True),
    (450, "极地大乱斗", "aram", False),
    (420, "单双排位", "sr", False),
    (440, "灵活组排", "sr", False),
    (430, "匹配模式", "sr", False),
    (480, "快速模式", "sr", False),
    (1700, "斗魂竞技场", "fun", False),
    (900, "无限乱斗", "fun", False),
    (1900, "无限火力", "fun", False),
    (1090, "云顶匹配", "tft", False),
    (1100, "云顶排位", "tft", False),
    (1160, "云顶双人", "tft", False),
    (870, "人机·入门", "bot", False),
    (880, "人机·新手", "bot", False),
    (890, "人机·一般", "bot", False),
]

MAP_NAMES = {
    11: "召唤师峡谷",
    12: "嚎哭深渊",
    21: "极限闪击",
    22: "云顶之弈",
    30: "斗魂竞技场",
    33: "无尽狂潮",
    35: "班德尔森林",
}

QUEUE_GROUP_META = [
    ("aram", "大乱斗"),
    ("sr", "召唤师峡谷"),
    ("fun", "娱乐轮换"),
    ("tft", "云顶之弈"),
    ("bot", "人机对抗"),
    ("other", "其他模式"),
]

POSITION_PREFS = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY", "FILL", "UNSELECTED")

RESTRICTION_CN = {
    "QueueDisabled": "当前大区暂未开放",
    "QueueUnsupported": "当前客户端不支持",
    "PlayerLevelRestriction": "召唤师等级不足",
    "AccountLevelRestriction": "账号等级不足",
    "NotEnoughChampions": "可用英雄数量不足",
    "PartySizeRestriction": "队伍人数不符合要求",
    "MaxPartySizeRestriction": "超出最大组队人数",
    "MinPartySizeRestriction": "未达到最小组队人数",
    "QueueDodgerRestriction": "秒退惩罚冷却中",
    "DodgePenalty": "秒退惩罚冷却中",
    "RankedRestriction": "当前受排位限制",
    "RankedTierRestriction": "队伍段位差距过大",
    "LeaverBusterRestriction": "裁决之镰惩罚中",
    "InGameRestriction": "有成员正在对局中",
    "TimeRestriction": "当前不在开放时段",
    "GatekeeperRestriction": "需先完成前置条件",
}

FALLBACK_BOT_IDS = [1, 22, 86, 99, 11, 25, 18, 53, 17, 21, 51, 81, 45, 54]


def _translate_restrictions(restrictions):
    out = []
    seen = set()
    for r in (restrictions or []):
        if isinstance(r, dict):
            code = str(r.get("restrictionCode") or r.get("code") or "").strip()
            msg = str(r.get("message") or "").strip()
        else:
            code = str(r or "").strip()
            msg = ""
        text = RESTRICTION_CN.get(code)
        if not text:
            for k, v in RESTRICTION_CN.items():
                if k.lower() in code.lower():
                    text = v
                    break
        if not text:
            text = msg or code
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _availability_cn(avail_str):
    s = str(avail_str or "").strip()
    mapping = {
        "Available": "当前可用",
        "PlatformDisabled": "当前大区暂未开放",
        "DoesntMeetRequirements": "暂不满足开启条件",
    }
    return mapping.get(s, "暂未开放" if s else "暂不可用")


def _classify_queue(q, qid, name, game_mode, map_id):
    gm = str(game_mode or "").upper()
    cat = str(q.get("category") or "")
    qtype = str(q.get("type") or "").upper()
    nm = str(name or "")
    try:
        mid = int(map_id) if map_id is not None else 0
    except Exception:
        mid = 0

    if qid in (2400, 450, 930) or gm in ("ARAM", "KIWI", "FIRSTBLOOD") or mid == 12:
        return "aram"
    if "TFT" in gm or mid == 22 or "云顶" in nm or qid in (1090, 1100, 1110, 1130, 1150, 1160, 1210, 1220):
        return "tft"
    if cat == "VersusAi" or "BOT" in qtype or "人机" in nm or qid in (830, 840, 850, 870, 880, 890):
        return "bot"
    if (
        gm in ("CHERRY", "URF", "ARURF", "ONEFORALL", "ULTBOOK", "NEXUSBLITZ", "STRAWBERRY", "BRAWL", "RUBY")
        or mid in (21, 30, 33, 35)
        or qid in (1700, 1710, 1750, 900, 1020, 1300, 1400, 1900, 2300)
    ):
        return "fun"
    if gm in ("CLASSIC", "SWIFTPLAY", "QUICKPLAY") or mid == 11:
        return "sr"
    return "other"


def _parse_lcu_err(data, code, default_msg="操作失败"):
    msg = ""
    err_code = ""
    if isinstance(data, dict):
        msg = str(data.get("message") or "")
        err_code = str(data.get("errorCode") or "")
    elif isinstance(data, str) and data.strip():
        s = data.strip()
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                msg = str(obj.get("message") or "")
                err_code = str(obj.get("errorCode") or "")
            else:
                msg = s
        except Exception:
            msg = s

    upper_all = f"{err_code} {msg}".upper()
    if "ALREADY_IN_GAME" in upper_all or "IN_GAME" in upper_all:
        return "当前正在对局中，无法创建新房间"
    if "QUEUE_NOT_ENABLED" in upper_all or "NOT_AVAILABLE" in upper_all or "UNAVAILABLE" in upper_all:
        return "该模式当前大区未开放或暂不可用"
    if "QUEUE_DODGER" in upper_all:
        return "当前处于秒退惩罚冷却中"
    if "NOT_ENOUGH_CHAMPIONS" in upper_all:
        return "可用英雄数量不足，无法进入该模式"
    if "NOT_LEADER" in upper_all or "LEADER" in upper_all:
        return "仅房主可执行该操作"
    if "PARTY_SIZE" in upper_all:
        return "队伍人数不符合模式要求"
    if "LEAVER" in upper_all:
        return "当前处于裁决之镰惩罚中"
    if "INVALID_LOBBY" in upper_all:
        return "当前房间状态无效"
    if "LOBBY_NOT_FOUND" in upper_all or code == 404:
        return "当前未在房间中"
    if msg:
        return f"{default_msg} (HTTP {code}: {msg})"
    return f"{default_msg} (HTTP {code})"


def _hero_media(assets_mod, cid, asset_url_fn=None):
    info = {"name": "", "title": "", "alias": "", "iconUrl": "", "splashUrl": ""}
    if not cid or cid <= 0 or assets_mod is None:
        return info
    try:
        info["name"] = assets_mod.hero_name(cid) or ""
    except Exception:
        pass
    try:
        champ = assets_mod.champion(cid) if hasattr(assets_mod, "champion") else None
        if isinstance(champ, dict):
            info["title"] = champ.get("title") or ""
            info["alias"] = champ.get("alias") or ""
    except Exception:
        pass
    if callable(asset_url_fn):
        try:
            if hasattr(assets_mod, "hero_icon"):
                info["iconUrl"] = asset_url_fn(assets_mod.hero_icon(cid)) or ""
        except Exception:
            pass
        try:
            if hasattr(assets_mod, "hero_splash"):
                info["splashUrl"] = asset_url_fn(assets_mod.hero_splash(cid)) or ""
        except Exception:
            pass
    return info


def _format_custom_member(m, assets_mod=None, asset_url_fn=None):
    if not isinstance(m, dict):
        return None
    is_bot = bool(m.get("isBot"))
    cid = int(m.get("botChampionId") or 0)
    media = _hero_media(assets_mod, cid, asset_url_fn=asset_url_fn) if (is_bot and cid > 0) else {}
    hero_name = media.get("name") or ""
    sname = m.get("summonerName") or m.get("summonerInternalName") or ""
    if is_bot and hero_name:
        sname = f"{hero_name} (AI)"
    try:
        s_icon_id = int(m.get("summonerIconId") or 0)
    except Exception:
        s_icon_id = 0
    s_icon_url = f"/__profileicon/{s_icon_id}" if (not is_bot and s_icon_id > 0) else ""
    return {
        "summonerId": m.get("summonerId"),
        "summonerName": sname,
        "summonerInternalName": m.get("summonerInternalName") or "",
        "summonerIconId": s_icon_id,
        "summonerIconUrl": s_icon_url,
        "puuid": m.get("puuid") or "",
        "isLeader": bool(m.get("isLeader")),
        "ready": bool(m.get("ready")),
        "isBot": is_bot,
        "botChampionId": cid,
        "botDifficulty": m.get("botDifficulty") or "",
        "heroName": hero_name,
        "heroTitle": media.get("title") or "",
        "championIconUrl": media.get("iconUrl") or "",
        "championSplashUrl": media.get("splashUrl") or "",
        "teamId": m.get("teamId"),
        "firstPositionPreference": m.get("firstPositionPreference") or "",
        "secondPositionPreference": m.get("secondPositionPreference") or "",
    }


def _summarize_lobby(raw, assets_mod=None, asset_url_fn=None):
    if not isinstance(raw, dict):
        return None
    gc = raw.get("gameConfig") if isinstance(raw.get("gameConfig"), dict) else {}
    members = []
    for m in (raw.get("members") or []):
        fm = _format_custom_member(m, assets_mod=assets_mod, asset_url_fn=asset_url_fn)
        if fm:
            members.append(fm)

    team100 = []
    for m in (gc.get("customTeam100") or []):
        fm = _format_custom_member(m, assets_mod=assets_mod, asset_url_fn=asset_url_fn)
        if fm:
            team100.append(fm)

    team200 = []
    for m in (gc.get("customTeam200") or []):
        fm = _format_custom_member(m, assets_mod=assets_mod, asset_url_fn=asset_url_fn)
        if fm:
            team200.append(fm)

    max_team = int(gc.get("maxTeamSize") or 5)
    is_custom = bool(gc.get("isCustom"))
    max_lobby = int(gc.get("maxLobbySize") or (max_team * 2 if is_custom else max_team))

    return {
        "inLobby": True,
        "queueId": gc.get("queueId"),
        "gameMode": gc.get("gameMode") or "",
        "mapId": gc.get("mapId"),
        "isCustom": is_custom,
        "lobbyName": gc.get("customLobbyName") or "",
        "maxTeamSize": max_team,
        "maxLobbySize": max_lobby,
        "spectatorPolicy": gc.get("customSpectatorPolicy") or "",
        "pickType": gc.get("pickType") or "",
        "showPositionSelector": bool(gc.get("showPositionSelector")),
        "hasPassword": bool(gc.get("customLobbyPassword")),
        "partyType": str(raw.get("partyType") or ""),
        "localMember": _format_custom_member(raw.get("localMember"), assets_mod=assets_mod, asset_url_fn=asset_url_fn),
        "restrictions": _translate_restrictions(raw.get("restrictions") or []),
        "invitationsCount": len(raw.get("invitations") or []),
        "canStartActivity": bool(raw.get("canStartActivity")),
        "members": members,
        "team100": team100,
        "team200": team200,
    }


def get_lobby_state(core, assets_mod=None, asset_url_fn=None):
    ok_ph, ph_data, code_ph, err_ph = _lcu_req(core, "/lol-gameflow/v1/gameflow-phase", method="GET", timeout=2.5)
    if err_ph or (not ok_ph and code_ph == 0):
        return {"ok": True, "connected": False, "phase": None, "inLobby": False, "lobby": None}
    phase = str(ph_data).strip('"') if ok_ph and ph_data is not None else None

    ok, data, code, err = _lcu_req(core, "/lol-lobby/v2/lobby", method="GET", timeout=3.0)
    if err or (not ok and code == 0):
        return {"ok": True, "connected": False, "phase": None, "inLobby": False, "lobby": None}
    if not ok or not isinstance(data, dict):
        if code == 404:
            return {"ok": True, "connected": True, "phase": phase, "inLobby": False, "lobby": None}
        return {"ok": True, "connected": True, "phase": phase, "inLobby": False, "lobby": None}

    return {
        "ok": True,
        "connected": True,
        "phase": phase,
        "inLobby": True,
        "lobby": _summarize_lobby(data, assets_mod=assets_mod, asset_url_fn=asset_url_fn),
    }


def get_queues(core):
    with ThreadPoolExecutor(max_workers=5) as pool:
        f_queues = pool.submit(_lcu_req, core, "/lol-game-queues/v1/queues", "GET", None, 4.0)
        f_gd = pool.submit(_lcu_req, core, "/lol-game-data/assets/v1/queues.json", "GET", None, 4.0)
        f_maps = pool.submit(_lcu_req, core, "/lol-game-data/assets/v1/maps.json", "GET", None, 4.0)
        f_self = pool.submit(_lcu_req, core, "/lol-lobby/v2/eligibility/self", "POST", None, 3.5)
        f_party = pool.submit(_lcu_req, core, "/lol-lobby/v2/eligibility/party", "POST", None, 3.5)

        ok_q, q_list, code_q, err_q = f_queues.result()
        ok_gd, gd_queues, _c_gd, _e_gd = f_gd.result()
        ok_maps, raw_maps, _c_mp, _e_mp = f_maps.result()
        ok_self, self_elig, _cs, _es = f_self.result()
        ok_party, party_elig, _cp, _ep = f_party.result()

    if err_q:
        return {"ok": False, "connected": False, "error": err_q}
    if not ok_q or not isinstance(q_list, list):
        return {"ok": False, "connected": True, "error": _parse_lcu_err(q_list, code_q, "获取队列列表失败")}

    live_maps = dict(MAP_NAMES)
    if ok_maps:
        map_items = raw_maps if isinstance(raw_maps, list) else (list(raw_maps.values()) if isinstance(raw_maps, dict) else [])
        for mp in map_items:
            if isinstance(mp, dict) and mp.get("id") is not None:
                try:
                    mid = int(mp["id"])
                    mname = str(mp.get("name") or "").strip()
                    if mid > 0 and mname:
                        live_maps[mid] = mname
                except Exception:
                    pass

    gd_meta = {}
    if ok_gd:
        items = gd_queues if isinstance(gd_queues, list) else (list(gd_queues.values()) if isinstance(gd_queues, dict) else [])
        for it in items:
            if isinstance(it, dict) and it.get("id"):
                try:
                    qid_g = int(it["id"])
                    gd_meta[qid_g] = {
                        "name": str(it.get("name") or "").strip(),
                        "shortName": str(it.get("shortName") or "").strip(),
                        "description": str(it.get("description") or it.get("detailedDescription") or "").strip(),
                    }
                except Exception:
                    pass

    self_map = {}
    if ok_self and isinstance(self_elig, list):
        for e in self_elig:
            if isinstance(e, dict) and e.get("queueId") is not None:
                try:
                    self_map[int(e["queueId"])] = {
                        "eligible": bool(e.get("eligible")),
                        "restrictions": e.get("restrictions") or [],
                    }
                except Exception:
                    pass

    party_map = {}
    if ok_party and isinstance(party_elig, list):
        for e in party_elig:
            if isinstance(e, dict) and e.get("queueId") is not None:
                try:
                    party_map[int(e["queueId"])] = {
                        "eligible": bool(e.get("eligible")),
                        "restrictions": e.get("restrictions") or [],
                    }
                except Exception:
                    pass

    preset_names = {qid: name for qid, name, _grp, _feat in POPULAR_QUEUE_PRESETS}
    preset_rank = {qid: idx for idx, (qid, _name, _grp, _feat) in enumerate(POPULAR_QUEUE_PRESETS)}
    group_labels = dict(QUEUE_GROUP_META)
    group_order = {k: idx for idx, (k, _lbl) in enumerate(QUEUE_GROUP_META)}

    available = []
    unavailable = []
    seen = set()

    for q in q_list:
        if not isinstance(q, dict):
            continue
        try:
            qid = int(q.get("id") or 0)
        except Exception:
            continue
        if qid <= 0 or qid in seen:
            continue
        if bool(q.get("isCustom")) or str(q.get("category") or "") == "Custom":
            continue
        seen.add(qid)

        game_mode = str(q.get("gameMode") or "")
        qtype = str(q.get("type") or "")
        gd = gd_meta.get(qid) or {}
        raw_name = str(q.get("name") or "").strip()
        if raw_name and raw_name.upper() not in (qtype.upper(), game_mode.upper()):
            name = raw_name
        else:
            name = gd.get("name") or str(q.get("shortName") or "").strip() or gd.get("shortName") or preset_names.get(qid) or raw_name or f"队列 {qid}"

        avail_str = str(q.get("queueAvailability") or "")
        is_visible = bool(q.get("isVisible", True))
        raw_restr = []
        if qid in self_map:
            raw_restr.extend(self_map[qid]["restrictions"])
        if qid in party_map:
            raw_restr.extend(party_map[qid]["restrictions"])
        restrictions = _translate_restrictions(raw_restr)

        if avail_str == "PlatformDisabled":
            is_elig = False
            if not restrictions:
                restrictions = ["当前大区暂未开放"]
        elif qid in self_map or qid in party_map:
            s_ok = self_map[qid]["eligible"] if qid in self_map else True
            p_ok = party_map[qid]["eligible"] if qid in party_map else True
            is_elig = bool(s_ok and p_ok)
        else:
            is_elig = (avail_str == "Available") and is_visible

        map_id = q.get("mapId")
        try:
            mid_int = int(map_id) if map_id is not None else None
        except Exception:
            mid_int = None
        map_name = live_maps.get(mid_int, f"地图 {mid_int}" if mid_int else "未知地图")
        grp = _classify_queue(q, qid, name, game_mode, mid_int)

        try:
            team_size = int(q.get("numPlayersPerTeam") or 0)
        except Exception:
            team_size = 0
        try:
            max_party = int(q.get("maximumParticipantListSize") or team_size or 0)
        except Exception:
            max_party = team_size

        desc = str(q.get("description") or q.get("detailedDescription") or gd.get("description") or "").strip()
        restriction_text = restrictions[0] if restrictions else ("" if is_elig else _availability_cn(avail_str))

        entry = {
            "id": qid,
            "name": str(name),
            "shortName": str(q.get("shortName") or gd.get("shortName") or name),
            "description": desc,
            "gameMode": game_mode,
            "category": str(q.get("category") or ""),
            "mapId": mid_int,
            "mapName": map_name,
            "group": grp,
            "groupLabel": group_labels.get(grp, "其他模式"),
            "teamSize": team_size,
            "maxPartySize": max_party,
            "isRanked": bool(q.get("isRanked")),
            "isVisible": is_visible,
            "isFeatured": (qid == 2400 or game_mode.upper() == "KIWI"),
            "eligible": is_elig,
            "availability": avail_str,
            "restrictions": restrictions,
            "restrictionText": restriction_text,
        }
        if is_elig:
            available.append(entry)
        else:
            unavailable.append(entry)

    available.sort(key=lambda x: (preset_rank.get(x["id"], 999), group_order.get(x["group"], 99), x["id"]))
    unavailable.sort(key=lambda x: (0 if x["isVisible"] else 1, preset_rank.get(x["id"], 999), x["id"]))

    groups = [{
        "key": "all",
        "label": "全部开放",
        "availableCount": len(available),
        "totalCount": len(available) + len(unavailable),
    }]
    for gkey, glabel in QUEUE_GROUP_META:
        ac = sum(1 for x in available if x["group"] == gkey)
        tc = ac + sum(1 for x in unavailable if x["group"] == gkey)
        if tc > 0:
            groups.append({
                "key": gkey,
                "label": glabel,
                "availableCount": ac,
                "totalCount": tc,
            })

    return {
        "ok": True,
        "connected": True,
        "source": "lcu_live",
        "fetchedAt": int(time.time()),
        "totalCount": len(available) + len(unavailable),
        "availableCount": len(available),
        "available": available,
        "unavailable": unavailable,
        "availableIds": [x["id"] for x in available],
        "groups": groups,
        "maps": live_maps,
    }


def _post_lobby_with_retry(core, payload):
    ok, data, code, err = _lcu_req(core, "/lol-lobby/v2/lobby", method="POST", body=payload, timeout=5.0)
    if err:
        return False, None, 0, err
    if ok:
        return True, data, code, None

    if code in (400, 409):
        ok_ph, ph_data, _cph, _eph = _lcu_req(core, "/lol-gameflow/v1/gameflow-phase", method="GET", timeout=2.5)
        phase = str(ph_data).strip('"') if ok_ph and ph_data is not None else ""
        if phase == "Matchmaking":
            _lcu_req(core, "/lol-lobby/v2/lobby/matchmaking/search", method="DELETE", timeout=3.0)
            time.sleep(0.15)
            _lcu_req(core, "/lol-lobby/v2/lobby", method="DELETE", timeout=3.5)
            time.sleep(0.25)
            ok2, data2, code2, err2 = _lcu_req(core, "/lol-lobby/v2/lobby", method="POST", body=payload, timeout=5.0)
            if err2:
                return False, None, 0, err2
            if ok2:
                return True, data2, code2, None
            return False, data2, code2, None
        if phase == "Lobby":
            _lcu_req(core, "/lol-lobby/v2/lobby", method="DELETE", timeout=3.5)
            time.sleep(0.25)
            ok2, data2, code2, err2 = _lcu_req(core, "/lol-lobby/v2/lobby", method="POST", body=payload, timeout=5.0)
            if err2:
                return False, None, 0, err2
            if ok2:
                return True, data2, code2, None
            return False, data2, code2, None

    return False, data, code, None


def create_queue_lobby(core, queue_id, assets_mod=None, asset_url_fn=None):
    try:
        qid = int(queue_id)
    except Exception:
        return {"ok": False, "error": "无效的队列 ID"}
    if qid <= 0:
        return {"ok": False, "error": "队列 ID 必须大于 0"}

    ok, data, code, err = _post_lobby_with_retry(core, {"queueId": qid})
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "创建对局房间失败")}
    return {
        "ok": True,
        "queueId": qid,
        "phase": "Lobby",
        "lobby": _summarize_lobby(data, assets_mod=assets_mod, asset_url_fn=asset_url_fn),
    }


_CUSTOM_QUEUE_ID_MAP = {
    ("PRACTICETOOL", 11, 1): 3140,
    ("CLASSIC", 11, 1): 3100,
    ("CLASSIC", 11, 2): 3110,
    ("CLASSIC", 11, 4): 3120,
    ("CLASSIC", 11, 6): 3130,
    ("ARAM", 12, 1): 3200,
    ("ARAM", 12, 2): 3210,
    ("ARAM", 12, 4): 3220,
    ("ARAM", 12, 6): 3230,
    ("KIWI", 12, 4): 3270,
}


def _resolve_custom_queue_id(mode, map_id, mutator_id):
    if mode == "PRACTICETOOL":
        return 3140
    if mode == "KIWI":
        return 3270
    qid = _CUSTOM_QUEUE_ID_MAP.get((mode, map_id, mutator_id))
    if qid:
        return qid
    if mode == "ARAM":
        return 3220 if mutator_id == 4 else (3230 if mutator_id == 6 else (3210 if mutator_id == 2 else 3200))
    return 3120 if mutator_id == 4 else (3130 if mutator_id == 6 else (3110 if mutator_id == 2 else 3100))


def create_custom_lobby(
    core,
    lobby_name="",
    password="",
    game_mode="PRACTICETOOL",
    map_id=11,
    team_size=5,
    mutator_id=1,
    spectator_policy="AllAllowed",
    assets_mod=None,
    asset_url_fn=None,
):
    mode = str(game_mode or "PRACTICETOOL").strip().upper()
    if mode not in GAME_MODES and mode != "KIWI":
        mode = "CLASSIC"
    if mode == "PRACTICETOOL":
        mid = 11
        mut = 1
    elif mode == "KIWI":
        mid = 12
        mut = 4
    elif mode == "ARAM":
        mid = 12
        try:
            mut = int(mutator_id or 4)
        except Exception:
            mut = 4
    else:
        mid = 11
        try:
            mut = int(mutator_id or 1)
        except Exception:
            mut = 1

    try:
        tsize = max(1, min(5, int(team_size or 5)))
    except Exception:
        tsize = 5

    spec = spectator_policy if spectator_policy in SPECTATOR_POLICIES else "AllAllowed"
    default_name = "HaidouKit 5v5 训练模式" if mode == "PRACTICETOOL" else "HaidouKit 自定义房"
    name = (str(lobby_name or "").strip() or default_name)[:40]
    pwd = str(password or "").strip()
    queue_id = _resolve_custom_queue_id(mode, mid, mut)

    payload = {
        "queueId": queue_id,
        "customGameLobby": {
            "configuration": {
                "gameMode": mode,
                "gameMutator": "",
                "gameServerRegion": "",
                "mapId": mid,
                "mutators": {"id": mut},
                "spectatorPolicy": spec,
                "teamSize": tsize,
            },
            "lobbyName": name,
            "lobbyPassword": pwd,
        },
        "isCustom": True,
    }

    ok, data, code, err = _post_lobby_with_retry(core, payload)
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "创建自定义房间失败")}
    return {
        "ok": True,
        "queueId": queue_id,
        "lobby": _summarize_lobby(data, assets_mod=assets_mod, asset_url_fn=asset_url_fn),
    }


def leave_lobby(core):
    ok, data, code, err = _lcu_req(core, "/lol-lobby/v2/lobby", method="DELETE", timeout=4.0)
    if err:
        return {"ok": False, "error": err}
    if not ok and code != 404:
        return {"ok": False, "error": _parse_lcu_err(data, code, "退出房间失败")}
    return {"ok": True}


def lobby_action(core, action):
    act = str(action or "").strip()
    routes = {
        "search": ("POST", "/lol-lobby/v2/lobby/matchmaking/search", "开始匹配失败"),
        "cancel_search": ("DELETE", "/lol-lobby/v2/lobby/matchmaking/search", "取消匹配失败"),
        "switch_teams": ("POST", "/lol-lobby/v1/lobby/custom/switch-teams", "切换阵营失败"),
        "start_champ_select": ("POST", "/lol-lobby/v1/lobby/custom/start-champ-select", "开始选人失败"),
        "play_again": ("POST", "/lol-lobby/v2/play-again", "再来一局失败"),
    }
    if act not in routes:
        return {"ok": False, "error": f"未知房间操作: {act}"}
    method, path, err_label = routes[act]
    ok, data, code, err = _lcu_req(core, path, method=method, timeout=4.5)
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, err_label)}
    return {"ok": True, "action": act}


def get_available_bots(core, assets_mod=None, asset_url_fn=None):
    ok, data, _code, err = _lcu_req(core, "/lol-lobby/v2/lobby/custom/available-bots", method="GET", timeout=4.0)
    bots = []
    if not err and ok and isinstance(data, list) and data:
        seen = set()
        for b in data:
            if not isinstance(b, dict):
                continue
            if b.get("active") is False:
                continue
            try:
                cid = int(b.get("id") or 0)
            except Exception:
                continue
            if cid <= 0 or cid in seen:
                continue
            seen.add(cid)
            media = _hero_media(assets_mod, cid, asset_url_fn=asset_url_fn)
            bots.append({
                "id": cid,
                "name": media["name"] or str(b.get("name") or cid),
                "title": media["title"],
                "alias": media["alias"],
                "iconUrl": media["iconUrl"],
                "splashUrl": media["splashUrl"],
                "botDifficulties": list(b.get("botDifficulties") or ["EASY", "MEDIUM"]),
            })
        if bots:
            bots.sort(key=lambda x: x["id"])
            return {"ok": True, "fromLcu": True, "bots": bots}

    for cid in FALLBACK_BOT_IDS:
        media = _hero_media(assets_mod, cid, asset_url_fn=asset_url_fn)
        bots.append({
            "id": cid,
            "name": media["name"] or f"英雄 {cid}",
            "title": media["title"],
            "alias": media["alias"],
            "iconUrl": media["iconUrl"],
            "splashUrl": media["splashUrl"],
            "botDifficulties": ["EASY", "MEDIUM", "RSBEGINNER", "RSINTERMEDIATE"],
        })
    return {"ok": True, "fromLcu": False, "bots": bots}


def add_custom_bot(core, champion_id, team_id="200", difficulty="MEDIUM", available_bots=None, position="MIDDLE"):
    try:
        cid = int(champion_id)
    except Exception:
        return {"ok": False, "error": "无效的英雄 ID"}
    if cid <= 0:
        return {"ok": False, "error": "无效的英雄 ID"}

    tid = "100" if str(team_id) == "100" else "200"
    pos = str(position or "MIDDLE").strip().upper()
    if pos not in ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"):
        pos = "MIDDLE"
    diff_key = str(difficulty or "MEDIUM").strip().upper()
    candidates = list(BOT_DIFFICULTY_FALLBACK.get(diff_key, [diff_key, "RSINTERMEDIATE", "MEDIUM", "RSBEGINNER", "EASY"]))
    if diff_key not in candidates:
        candidates.insert(0, diff_key)

    if isinstance(available_bots, list):
        for b in available_bots:
            if isinstance(b, dict) and int(b.get("id") or 0) == cid:
                supported = [str(d).upper() for d in (b.get("botDifficulties") or []) if d]
                if supported:
                    preferred = [d for d in candidates if d in supported]
                    others = [d for d in supported if d not in preferred]
                    candidates = preferred + others
                break

    last_err = "添加人机失败"
    for diff in candidates:
        payload = {
            "championId": cid,
            "botDifficulty": diff,
            "teamId": tid,
            "position": pos,
            "botUuid": "",
        }
        ok, data, code, err = _lcu_req(core, "/lol-lobby/v1/lobby/custom/bots", method="POST", body=payload, timeout=4.0)
        if err:
            return {"ok": False, "error": err}
        if ok:
            return {"ok": True, "championId": cid, "teamId": tid, "difficulty": diff, "position": pos}
        last_err = _parse_lcu_err(data, code, "添加人机失败")
        if code not in (400, 500):
            break

    return {"ok": False, "error": last_err}


def remove_custom_bot(core, bot_internal_name):
    name = str(bot_internal_name or "").strip()
    if not name:
        return {"ok": False, "error": "缺少人机标识"}
    ok, data, code, err = _lcu_req(
        core,
        f"/lol-lobby/v1/lobby/custom/bots/{quote(name, safe='')}",
        method="DELETE",
        timeout=4.0,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "移除人机失败")}
    return {"ok": True}


def fill_custom_bots(core, side="200", difficulty="MEDIUM", assets_mod=None, asset_url_fn=None):
    ok, raw, code, err = _lcu_req(core, "/lol-lobby/v2/lobby", method="GET", timeout=3.5)
    if err:
        return {"ok": False, "error": err}
    if not ok or not isinstance(raw, dict):
        return {"ok": False, "error": _parse_lcu_err(raw, code, "读取当前房间失败")}

    gc = raw.get("gameConfig") if isinstance(raw.get("gameConfig"), dict) else {}
    if not gc.get("isCustom"):
        return {"ok": False, "error": "当前不是自定义房间，无法添加人机"}

    max_team = max(1, min(5, int(gc.get("maxTeamSize") or 5)))
    t100 = gc.get("customTeam100") or []
    t200 = gc.get("customTeam200") or []

    used_cids = set()
    for m in list(t100) + list(t200):
        if isinstance(m, dict) and m.get("botChampionId"):
            try:
                used_cids.add(int(m["botChampionId"]))
            except Exception:
                pass

    avail_res = get_available_bots(core, assets_mod=assets_mod)
    avail_list = list(avail_res.get("bots") or [])
    pool = [b for b in avail_list if int(b.get("id") or 0) not in used_cids]
    random.shuffle(pool)

    side_str = str(side or "200").strip().lower()
    targets = []
    if side_str in ("100", "both"):
        need100 = max(0, max_team - len(t100))
        targets.extend(["100"] * need100)
    if side_str in ("200", "both"):
        need200 = max(0, max_team - len(t200))
        targets.extend(["200"] * need200)

    added = 0
    failed = 0
    for tid in targets:
        if not pool:
            failed += 1
            continue
        bot = pool.pop(0)
        res = add_custom_bot(core, bot["id"], team_id=tid, difficulty=difficulty, available_bots=avail_list)
        if res.get("ok"):
            added += 1
        else:
            failed += 1

    st = get_lobby_state(core, assets_mod=assets_mod, asset_url_fn=asset_url_fn)
    return {
        "ok": True,
        "added": added,
        "failed": failed,
        "lobby": st.get("lobby"),
    }


def set_lobby_party_type(core, party_type):
    ptype = str(party_type or "").strip().lower()
    if ptype not in ("open", "closed"):
        return {"ok": False, "error": "无效的房间公开状态"}
    ok, data, code, err = _lcu_req(
        core,
        "/lol-lobby/v2/lobby/partyType",
        method="PUT",
        body=ptype,
        timeout=3.5,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "切换房间公开状态失败")}
    return {"ok": True, "partyType": ptype}


def set_position_preferences(core, first_pref="FILL", second_pref="FILL"):
    f1 = str(first_pref or "FILL").strip().upper()
    f2 = str(second_pref or "FILL").strip().upper()
    if f1 not in POSITION_PREFS or f2 not in POSITION_PREFS:
        return {"ok": False, "error": "无效的分路偏好"}
    ok, data, code, err = _lcu_req(
        core,
        "/lol-lobby/v2/lobby/members/localMember/position-preferences",
        method="PUT",
        body={"firstPreference": f1, "secondPreference": f2},
        timeout=3.5,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "设置分路偏好失败")}
    return {"ok": True, "firstPreference": f1, "secondPreference": f2}


def get_quickplay_player_slots(core):
    ok, data, code, err = _lcu_req(
        core,
        "/lol-lobby/v1/lobby/members/localMember/player-slots",
        method="GET",
        timeout=4.0,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "读取快速模式预设槽位失败")}
    slots = data if isinstance(data, list) else []
    cleaned = []
    for s in slots:
        if not isinstance(s, dict):
            continue
        cleaned.append({
            "championId": int(s.get("championId") or 0),
            "skinId": int(s.get("skinId") or 0),
            "positionPreference": str(s.get("positionPreference") or "UNSELECTED").upper(),
            "perks": str(s.get("perks") or ""),
            "spell1": int(s.get("spell1") or 4),
            "spell2": int(s.get("spell2") or 14),
        })
    return {"ok": True, "slots": cleaned}


def set_quickplay_player_slots(core, slots):
    if not isinstance(slots, list) or not slots:
        return {"ok": False, "error": "预设槽位列表为空"}
    valid_pos = {"TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY", "FILL", "UNSELECTED"}
    payload = []
    for s in slots[:2]:
        if not isinstance(s, dict):
            continue
        try:
            cid = int(s.get("championId") or 0)
        except Exception:
            cid = 0
        pos = str(s.get("positionPreference") or "FILL").upper()
        if pos not in valid_pos:
            pos = "FILL"
        payload.append({
            "championId": cid,
            "skinId": int(s.get("skinId") or 0),
            "positionPreference": pos,
            "perks": str(s.get("perks") or ""),
            "spell1": int(s.get("spell1") or 4),
            "spell2": int(s.get("spell2") or 14),
        })
    if not payload:
        return {"ok": False, "error": "没有有效的预设槽位"}
    ok, data, code, err = _lcu_req(
        core,
        "/lol-lobby/v1/lobby/members/localMember/player-slots",
        method="PUT",
        body=payload,
        timeout=4.5,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "保存快速模式预设槽位失败")}
    return {"ok": True, "slots": payload}


def clear_custom_bots(core, side="both", assets_mod=None, asset_url_fn=None):
    ok, raw, code, err = _lcu_req(core, "/lol-lobby/v2/lobby", method="GET", timeout=3.5)
    if err:
        return {"ok": False, "error": err}
    if not ok or not isinstance(raw, dict):
        return {"ok": False, "error": _parse_lcu_err(raw, code, "读取当前房间失败")}

    gc = raw.get("gameConfig") if isinstance(raw.get("gameConfig"), dict) else {}
    if not gc.get("isCustom"):
        return {"ok": False, "error": "当前不是自定义房间，无法清理人机"}

    side_str = str(side or "both").strip().lower()
    targets = []
    if side_str in ("100", "both"):
        targets.extend(gc.get("customTeam100") or [])
    if side_str in ("200", "both"):
        targets.extend(gc.get("customTeam200") or [])

    removed = 0
    failed = 0
    for m in targets:
        if not isinstance(m, dict) or not m.get("isBot"):
            continue
        bname = str(m.get("summonerInternalName") or "").strip()
        if not bname:
            failed += 1
            continue
        res = remove_custom_bot(core, bname)
        if res.get("ok"):
            removed += 1
        else:
            failed += 1

    st = get_lobby_state(core, assets_mod=assets_mod, asset_url_fn=asset_url_fn)
    return {
        "ok": True,
        "removed": removed,
        "failed": failed,
        "lobby": st.get("lobby"),
    }


# ------------------------------------------------------------------ E. 局内出装同步 / 随机换肤 / 战利品分解 / 客户端热重启
def _extract_item_ids(raw_list):
    out = []
    seen = set()
    for it in (raw_list or []):
        raw_id = it.get("id") if isinstance(it, dict) else it
        try:
            iid = int(raw_id)
        except Exception:
            continue
        if iid <= 0 or iid in seen:
            continue
        seen.add(iid)
        out.append(iid)
    return out


def apply_recommended_item_set(core, champion_id, build_dict, hero_name="", map_id=12, custom_blocks=None):
    try:
        cid = int(champion_id)
    except Exception:
        return {"ok": False, "error": "未选中英雄"}
    if cid <= 0:
        return {"ok": False, "error": "无效的英雄 ID"}

    blocks = []
    total_items = 0
    if isinstance(custom_blocks, list) and custom_blocks:
        for blk in custom_blocks:
            if not isinstance(blk, dict):
                continue
            label = str(blk.get("type") or "").strip()
            raw_items = blk.get("items") or []
            clean_items = []
            seen = set()
            for it in raw_items:
                iid = str(it.get("id") if isinstance(it, dict) else it or "").strip()
                if not iid or not iid.isdigit() or iid in seen:
                    continue
                seen.add(iid)
                clean_items.append({"id": iid, "count": 1})
            if label and clean_items:
                blocks.append({"type": label, "items": clean_items})
                total_items += len(clean_items)

    if not blocks:
        if not isinstance(build_dict, dict):
            return {"ok": False, "error": "该英雄暂无可写入的推荐出装"}

        for key, label in (
            ("starter", "出门装备"),
            ("core", "核心装备"),
            ("boots", "鞋子推荐"),
            ("optional", "可选 / 针对装"),
        ):
            ids = _extract_item_ids(build_dict.get(key))
            if ids:
                blocks.append({
                    "type": label,
                    "items": [{"id": str(iid), "count": 1} for iid in ids],
                })
                total_items += len(ids)

    if not blocks:
        return {"ok": False, "error": "该英雄暂无可写入的推荐出装"}

    ok_sum, sum_data, code_sum, err_sum = _lcu_req(core, "/lol-summoner/v1/current-summoner", method="GET", timeout=4.0)
    if err_sum:
        return {"ok": False, "error": err_sum}
    if not ok_sum or not isinstance(sum_data, dict) or not sum_data.get("summonerId"):
        return {"ok": False, "error": _parse_lcu_err(sum_data, code_sum, "读取当前召唤师信息失败")}

    summoner_id = sum_data["summonerId"]
    account_id = sum_data.get("accountId") or summoner_id

    ok_sets, sets_data, code_sets, err_sets = _lcu_req(
        core, f"/lol-item-sets/v1/item-sets/{summoner_id}/sets", method="GET", timeout=4.0
    )
    if err_sets:
        return {"ok": False, "error": err_sets}

    if not ok_sets or not isinstance(sets_data, dict):
        if code_sets not in (200, 404):
            return {"ok": False, "error": _parse_lcu_err(sets_data, code_sets, "读取局内装备方案失败")}
        sets_data = {"accountId": account_id, "itemSets": [], "timestamp": 0}

    existing = list(sets_data.get("itemSets") or [])
    uid = f"haidoukit-hero-{cid}"
    title = f"HaidouKit · {hero_name or cid} 推荐出装"
    new_set = {
        "uid": uid,
        "title": title,
        "type": "custom",
        "map": "any",
        "mode": "any",
        "associatedChampions": [cid],
        "associatedMaps": [12, 11] if int(map_id or 12) == 12 else [11, 12],
        "blocks": blocks,
        "preferredItemSlots": [],
        "sortrank": 0,
    }

    user_sets = [
        s for s in existing
        if isinstance(s, dict) and not str(s.get("uid") or "").startswith("haidoukit-hero-")
    ]
    other_haidou = [
        s for s in existing
        if isinstance(s, dict)
        and str(s.get("uid") or "").startswith("haidoukit-hero-")
        and str(s.get("uid") or "") != uid
    ]
    haidou_sets = [new_set] + other_haidou[:7]

    payload = {
        "accountId": sets_data.get("accountId") or account_id,
        "itemSets": user_sets + haidou_sets,
        "timestamp": int(time.time() * 1000),
    }
    ok_put, put_data, code_put, err_put = _lcu_req(
        core, f"/lol-item-sets/v1/item-sets/{summoner_id}/sets", method="PUT", body=payload, timeout=5.0
    )
    if err_put:
        return {"ok": False, "error": err_put}
    if not ok_put:
        return {"ok": False, "error": _parse_lcu_err(put_data, code_put, "写入局内装备方案失败")}

    return {
        "ok": True,
        "championId": cid,
        "title": title,
        "blockCount": len(blocks),
        "itemCount": total_items,
    }


def _is_owned_usable_skin(obj):
    if not isinstance(obj, dict) or obj.get("disabled"):
        return False
    if obj.get("unlocked"):
        return True
    own = obj.get("ownership")
    return isinstance(own, dict) and bool(own.get("owned"))


def randomize_champ_select_skin(core, mode="chroma_first"):
    m = str(mode or "chroma_first").strip().lower()
    if m not in ("chroma_first", "all_owned", "chroma_only"):
        m = "chroma_first"

    ok_cs, cs, code_cs, err_cs = _lcu_req(core, "/lol-champ-select/v1/session", method="GET", timeout=3.5)
    if err_cs:
        return {"ok": False, "error": err_cs}
    if not ok_cs or not isinstance(cs, dict):
        return {"ok": False, "error": _parse_lcu_err(cs, code_cs, "当前不在选人阶段")}

    local_cell = cs.get("localPlayerCellId")
    me = None
    for p in (cs.get("myTeam") or []):
        if isinstance(p, dict) and p.get("cellId") == local_cell:
            me = p
            break
    if not me:
        return {"ok": False, "error": "未找到本地玩家选人槽位"}
    current_skin_id = int(me.get("selectedSkinId") or 0)

    ok_sk, skins, code_sk, err_sk = _lcu_req(
        core, "/lol-champ-select/v1/skin-carousel-skins", method="GET", timeout=4.0
    )
    if err_sk:
        return {"ok": False, "error": err_sk}
    if not ok_sk or not isinstance(skins, list):
        return {"ok": False, "error": _parse_lcu_err(skins, code_sk, "获取可用皮肤列表失败")}

    chromas = []
    non_base_skins = []
    all_skins = []
    for sk in skins:
        if not isinstance(sk, dict):
            continue
        sk_id = int(sk.get("id") or 0)
        sk_name = str(sk.get("name") or sk_id)
        if sk_id > 0 and _is_owned_usable_skin(sk):
            entry = {"id": sk_id, "name": sk_name, "isChroma": False}
            all_skins.append(entry)
            if not sk.get("isBase"):
                non_base_skins.append(entry)
        for ch in (sk.get("childSkins") or []):
            if not isinstance(ch, dict):
                continue
            ch_id = int(ch.get("id") or 0)
            if ch_id > 0 and _is_owned_usable_skin(ch):
                chromas.append({
                    "id": ch_id,
                    "name": str(ch.get("name") or sk_name or ch_id),
                    "isChroma": True,
                })

    if m == "chroma_only":
        if not chromas:
            return {"ok": False, "skipped": True, "error": "该英雄暂无已拥有炫彩"}
        pool = chromas
    elif m == "all_owned":
        pool = (non_base_skins + chromas) if (non_base_skins or chromas) else all_skins
    else:  # chroma_first
        pool = chromas if chromas else (non_base_skins if non_base_skins else all_skins)

    if not pool:
        return {"ok": False, "skipped": True, "error": "未获取到可用皮肤列表"}

    candidates = [x for x in pool if x["id"] != current_skin_id] if len(pool) > 1 else pool
    if not candidates:
        candidates = pool
    chosen = random.choice(candidates)

    ok_p, d_p, code_p, err_p = _lcu_req(
        core,
        "/lol-champ-select/v1/session/my-selection",
        method="PATCH",
        body={"selectedSkinId": chosen["id"]},
        timeout=3.5,
    )
    if err_p:
        return {"ok": False, "error": err_p}
    if not ok_p:
        return {"ok": False, "error": _parse_lcu_err(d_p, code_p, "切换皮肤失败")}

    return {
        "ok": True,
        "skinId": chosen["id"],
        "skinName": chosen["name"],
        "isChroma": chosen["isChroma"],
        "poolSize": len(pool),
        "mode": m,
    }


def get_loot_disenchant_summary(core, assets_mod=None):
    ok_l, loot_raw, code_l, err_l = _lcu_req(core, "/lol-loot/v1/player-loot", method="GET", timeout=8.0)
    if err_l:
        return {"ok": False, "error": err_l}
    if not ok_l or not isinstance(loot_raw, list):
        return {"ok": False, "error": _parse_lcu_err(loot_raw, code_l, "读取战利品背包失败")}

    ok_w, wallet, _cw, _ew = _lcu_req(
        core,
        "/lol-inventory/v1/wallet?currencyTypes=" + quote('["IP","RP"]', safe=""),
        method="GET",
        timeout=5.0,
    )
    wallet_be = 0
    if ok_w and isinstance(wallet, dict):
        wallet_be = int(wallet.get("IP") or wallet.get("lol_blue_essence") or 0)

    shards = []
    key_frags = 0
    for x in loot_raw:
        if not isinstance(x, dict):
            continue
        lname = str(x.get("lootName") or "").strip()
        cnt = int(x.get("count") or 0)
        if cnt <= 0:
            continue
        if lname == "MATERIAL_key_fragment":
            key_frags += cnt
            continue
        if not (lname.startswith("CHAMPION_RENTAL_") or str(x.get("type") or "") == "CHAMPION_RENTAL"):
            continue
        cid = int(x.get("storeItemId") or 0)
        name = ""
        if assets_mod is not None and cid > 0:
            try:
                name = assets_mod.hero_name(cid) or ""
            except Exception:
                name = ""
        if not name:
            name = str(x.get("itemDesc") or x.get("localizedName") or lname)
        val = int(x.get("disenchantValue") or 0)
        owned = str(x.get("itemStatus") or "").upper() == "OWNED"
        shards.append({
            "lootName": lname,
            "championId": cid,
            "name": name,
            "count": cnt,
            "disenchantValue": val,
            "totalValue": cnt * val,
            "owned": owned,
            "tilePath": str(x.get("tilePath") or ""),
        })

    shards.sort(key=lambda s: (not s["owned"], -s["totalValue"], -s["count"], s["championId"]))
    total_shard_count = sum(s["count"] for s in shards)
    total_be_value = sum(s["totalValue"] for s in shards)
    owned_shard_count = sum(s["count"] for s in shards if s["owned"])
    owned_be_value = sum(s["totalValue"] for s in shards if s["owned"])

    return {
        "ok": True,
        "walletBe": wallet_be,
        "shards": shards,
        "totalShardCount": total_shard_count,
        "totalBeValue": total_be_value,
        "ownedShardCount": owned_shard_count,
        "ownedBeValue": owned_be_value,
        "keyFragments": key_frags,
        "craftableKeys": key_frags // 3,
    }


def disenchant_champion_shards(core, items):
    if not isinstance(items, list) or not items:
        return {"ok": False, "error": "未选择要分解的英雄碎片"}

    succeeded = 0
    failed = 0
    total_shards = 0
    total_be = 0
    results = []

    for it in items:
        if not isinstance(it, dict):
            continue
        lname = str(it.get("lootName") or "").strip()
        try:
            qty = int(it.get("count") or 0)
        except Exception:
            qty = 0
        try:
            unit_val = int(it.get("disenchantValue") or 0)
        except Exception:
            unit_val = 0

        if not lname.startswith("CHAMPION_RENTAL_") or qty < 1 or qty > 999:
            failed += 1
            results.append({"lootName": lname, "ok": False, "error": "仅支持分解英雄碎片 (CHAMPION_RENTAL_*)"})
            continue

        ok, data, code, err = _lcu_req(
            core,
            f"/lol-loot/v1/recipes/CHAMPION_RENTAL_disenchant/craft?repeat={qty}",
            method="POST",
            body=[lname],
            timeout=6.0,
        )
        if err:
            failed += 1
            results.append({"lootName": lname, "ok": False, "error": err})
            continue
        if ok:
            succeeded += 1
            total_shards += qty
            total_be += qty * max(0, unit_val)
            results.append({"lootName": lname, "ok": True, "count": qty, "beGained": qty * max(0, unit_val)})
        else:
            failed += 1
            results.append({"lootName": lname, "ok": False, "error": _parse_lcu_err(data, code, "分解失败")})

    wallet_be = None
    ok_w, wallet, _cw, _ew = _lcu_req(
        core,
        "/lol-inventory/v1/wallet?currencyTypes=" + quote('["IP"]', safe=""),
        method="GET",
        timeout=4.0,
    )
    if ok_w and isinstance(wallet, dict):
        wallet_be = int(wallet.get("IP") or wallet.get("lol_blue_essence") or 0)

    return {
        "ok": True,
        "succeededCount": succeeded,
        "failedCount": failed,
        "totalShards": total_shards,
        "totalBeGained": total_be,
        "walletBe": wallet_be,
        "results": results,
    }


def forge_key_fragments(core, count=None):
    ok_l, loot_raw, code_l, err_l = _lcu_req(core, "/lol-loot/v1/player-loot", method="GET", timeout=6.0)
    if err_l:
        return {"ok": False, "error": err_l}
    if not ok_l or not isinstance(loot_raw, list):
        return {"ok": False, "error": _parse_lcu_err(loot_raw, code_l, "读取符石碎片失败")}

    frags = 0
    for x in loot_raw:
        if isinstance(x, dict) and str(x.get("lootName") or "") == "MATERIAL_key_fragment":
            frags += int(x.get("count") or 0)

    max_keys = frags // 3
    if max_keys <= 0:
        return {"ok": False, "error": "符石碎片不足 3 个，无法合成"}

    if count is None:
        craft_n = max_keys
    else:
        try:
            craft_n = max(1, min(max_keys, int(count)))
        except Exception:
            craft_n = max_keys

    ok_c, data_c, code_c, err_c = _lcu_req(
        core,
        f"/lol-loot/v1/recipes/MATERIAL_key_fragment_forge/craft?repeat={craft_n}",
        method="POST",
        body=["MATERIAL_key_fragment"],
        timeout=6.0,
    )
    if err_c:
        return {"ok": False, "error": err_c}
    if not ok_c:
        return {"ok": False, "error": _parse_lcu_err(data_c, code_c, "合成海克斯符石失败")}

    return {
        "ok": True,
        "keysForged": craft_n,
        "remainingFragments": max(0, frags - craft_n * 3),
    }


def restart_client_ux(core):
    ok, data, code, err = _lcu_req(core, "/riotclient/kill-and-restart-ux", method="POST", timeout=5.0)
    if err:
        return {"ok": False, "error": err}
    if not ok and code not in (200, 204):
        return {"ok": False, "error": _parse_lcu_err(data, code, "热重启客户端 UX 失败")}
    return {"ok": True}


# ------------------------------------------------------------------ F. 勋章整活 / 经典头像 / 多号键位同步 / 好友观战 / 选人秒退
DEFAULT_SETTINGS_PRESETS_PATH = os.path.join(paths.STATE_DIR, "lcu_settings_presets.json")

_CHALLENGE_LEVEL_RANK = {
    "CHALLENGER": 9,
    "GRANDMASTER": 8,
    "MASTER": 7,
    "DIAMOND": 6,
    "EMERALD": 5,
    "PLATINUM": 4,
    "GOLD": 3,
    "SILVER": 2,
    "BRONZE": 1,
    "IRON": 0,
}


def get_player_challenges(core):
    ok_c, ch_raw, code_c, err_c = _lcu_req(core, "/lol-challenges/v1/challenges/local-player", method="GET", timeout=5.0)
    if err_c:
        return {"ok": False, "error": err_c}
    if not ok_c or not isinstance(ch_raw, (dict, list)):
        return {"ok": False, "error": _parse_lcu_err(ch_raw, code_c, "读取成就勋章失败")}

    ok_s, sum_raw, _cs, _es = _lcu_req(core, "/lol-challenges/v1/summary-player-data/local-player", method="GET", timeout=4.0)
    equipped_ids = []
    if ok_s and isinstance(sum_raw, dict):
        for tc in (sum_raw.get("topChallenges") or []):
            if isinstance(tc, dict) and tc.get("id"):
                try:
                    equipped_ids.append(int(tc["id"]))
                except Exception:
                    pass
            elif isinstance(tc, (int, float)):
                equipped_ids.append(int(tc))

    items = list(ch_raw.values()) if isinstance(ch_raw, dict) else list(ch_raw)
    tokens = []
    for ch in items:
        if not isinstance(ch, dict):
            continue
        try:
            cid = int(ch.get("id") or 0)
        except Exception:
            continue
        lvl = str(ch.get("currentLevel") or "").strip().upper()
        if cid <= 0 or lvl in ("", "NONE"):
            continue
        tokens.append({
            "id": cid,
            "name": str(ch.get("name") or f"勋章 {cid}"),
            "description": str(ch.get("description") or ch.get("shortDescription") or ""),
            "level": lvl,
        })

    tokens.sort(key=lambda t: (-_CHALLENGE_LEVEL_RANK.get(t["level"], -1), t["id"]))
    return {
        "ok": True,
        "tokens": tokens[:120],
        "equippedIds": equipped_ids[:3],
    }


def set_challenge_tokens(core, challenge_ids, title=None):
    if not isinstance(challenge_ids, list) or len(challenge_ids) > 3:
        return {"ok": False, "error": "勋章数量必须为 0 到 3 个"}
    clean_ids = []
    for x in challenge_ids:
        try:
            v = int(x)
        except Exception:
            return {"ok": False, "error": "无效的勋章 ID"}
        if v <= 0:
            return {"ok": False, "error": "勋章 ID 必须大于 0"}
        clean_ids.append(v)

    body = {"challengeIds": clean_ids}
    if title is not None:
        body["title"] = str(title)

    ok, data, code, err = _lcu_req(
        core, "/lol-challenges/v1/update-player-preferences", method="POST", body=body, timeout=4.5
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "设置成就勋章失败")}
    return {"ok": True, "challengeIds": clean_ids}


def set_profile_icon(core, icon_id):
    try:
        iid = int(icon_id)
    except Exception:
        return {"ok": False, "error": "无效的头像 ID"}
    if iid < 0:
        return {"ok": False, "error": "头像 ID 不能为负数"}

    ok, data, code, err = _lcu_req(
        core,
        "/lol-summoner/v1/current-summoner/icon",
        method="PUT",
        body={"profileIconId": iid},
        timeout=4.0,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "修改召唤师头像失败")}
    return {"ok": True, "iconId": iid}


def _load_presets_file(store_path=None):
    path = store_path or DEFAULT_SETTINGS_PRESETS_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict)]
    except Exception:
        pass
    return []


def _save_presets_file(presets, store_path=None):
    path = store_path or DEFAULT_SETTINGS_PRESETS_PATH
    paths.ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(presets, f, ensure_ascii=False, indent=2)


def _summarize_presets(presets):
    return [
        {
            "id": str(p.get("id") or ""),
            "name": str(p.get("name") or ""),
            "savedAt": int(p.get("savedAt") or 0),
            "hasGame": isinstance(p.get("gameSettings"), dict) and bool(p.get("gameSettings")),
            "hasInput": isinstance(p.get("inputSettings"), dict) and bool(p.get("inputSettings")),
        }
        for p in presets
        if isinstance(p, dict)
    ]


def list_settings_presets(store_path=None):
    presets = _load_presets_file(store_path=store_path)
    return {"ok": True, "presets": _summarize_presets(presets)}


def save_settings_preset(core, name, store_path=None):
    pname = str(name or "").strip()[:40]
    if not pname:
        return {"ok": False, "error": "请输入预设名称"}

    ok_g, g_data, code_g, err_g = _lcu_req(core, "/lol-game-settings/v1/game-settings", method="GET", timeout=4.5)
    ok_i, i_data, code_i, err_i = _lcu_req(core, "/lol-game-settings/v1/input-settings", method="GET", timeout=4.5)

    if err_g and err_i:
        return {"ok": False, "error": err_g}
    game_cfg = g_data if (ok_g and isinstance(g_data, dict)) else None
    input_cfg = i_data if (ok_i and isinstance(i_data, dict)) else None
    if not game_cfg and not input_cfg:
        return {"ok": False, "error": _parse_lcu_err(g_data or i_data, code_g or code_i, "读取客户端键位与游戏设置失败")}

    presets = _load_presets_file(store_path=store_path)
    now_ts = int(time.time())
    existing = next((p for p in presets if str(p.get("name") or "") == pname), None)
    if existing is not None:
        existing["savedAt"] = now_ts
        existing["gameSettings"] = game_cfg
        existing["inputSettings"] = input_cfg
        entry = existing
    else:
        entry = {
            "id": f"preset_{now_ts}_{random.randint(100, 999)}",
            "name": pname,
            "savedAt": now_ts,
            "gameSettings": game_cfg,
            "inputSettings": input_cfg,
        }
        presets.insert(0, entry)

    _save_presets_file(presets, store_path=store_path)
    return {
        "ok": True,
        "preset": _summarize_presets([entry])[0],
        "presets": _summarize_presets(presets),
    }


def apply_settings_preset(core, preset_id, store_path=None):
    key = str(preset_id or "").strip()
    if not key:
        return {"ok": False, "error": "缺少预设标识"}
    presets = _load_presets_file(store_path=store_path)
    target = next((p for p in presets if str(p.get("id") or "") == key or str(p.get("name") or "") == key), None)
    if not target:
        return {"ok": False, "error": "未找到指定的键位预设"}

    applied_game = False
    applied_input = False
    if isinstance(target.get("gameSettings"), dict) and target["gameSettings"]:
        ok_g, d_g, c_g, err_g = _lcu_req(
            core, "/lol-game-settings/v1/game-settings", method="PATCH", body=target["gameSettings"], timeout=4.5
        )
        if err_g:
            return {"ok": False, "error": err_g}
        if not ok_g:
            return {"ok": False, "error": _parse_lcu_err(d_g, c_g, "套用游戏设置失败")}
        applied_game = True

    if isinstance(target.get("inputSettings"), dict) and target["inputSettings"]:
        ok_i, d_i, c_i, err_i = _lcu_req(
            core, "/lol-game-settings/v1/input-settings", method="PATCH", body=target["inputSettings"], timeout=4.5
        )
        if err_i:
            return {"ok": False, "error": err_i}
        if not ok_i:
            return {"ok": False, "error": _parse_lcu_err(d_i, c_i, "套用按键设置失败")}
        applied_input = True

    if applied_game or applied_input:
        _lcu_req(core, "/lol-game-settings/v1/save", method="POST", timeout=3.5)

    return {
        "ok": True,
        "name": str(target.get("name") or ""),
        "appliedGame": applied_game,
        "appliedInput": applied_input,
    }


def delete_settings_preset(preset_id, store_path=None):
    key = str(preset_id or "").strip()
    presets = _load_presets_file(store_path=store_path)
    filtered = [p for p in presets if str(p.get("id") or "") != key]
    _save_presets_file(filtered, store_path=store_path)
    return {"ok": True, "presets": _summarize_presets(filtered)}


_AVAIL_SORT = {"chat": 0, "dnd": 1, "away": 2, "mobile": 3, "offline": 4}


def get_friends(core):
    ok, raw, code, err = _lcu_req(core, "/lol-chat/v1/friends", method="GET", timeout=5.0)
    if err:
        return {"ok": False, "error": err}
    if not ok or not isinstance(raw, list):
        return {"ok": False, "error": _parse_lcu_err(raw, code, "读取好友列表失败")}

    friends = []
    for f in raw:
        if not isinstance(f, dict):
            continue
        avail = str(f.get("availability") or "offline").lower()
        lol_meta = f.get("lol") if isinstance(f.get("lol"), dict) else {}
        game_status = str(lol_meta.get("gameStatus") or "")
        game_queue_type = str(lol_meta.get("gameQueueType") or "")
        gname = str(f.get("gameName") or "").strip()
        gtag = str(f.get("gameTag") or "").strip()
        display_name = f"{gname}#{gtag}" if (gname and gtag) else (gname or str(f.get("name") or ""))
        can_spectate = (game_status == "inGame") or (avail == "dnd" and bool(lol_meta.get("gameId")))
        is_online = avail in ("chat", "dnd", "away")
        friends.append({
            "summonerId": f.get("summonerId"),
            "puuid": str(f.get("puuid") or ""),
            "pid": str(f.get("pid") or ""),
            "name": display_name,
            "gameName": gname,
            "gameTag": gtag,
            "availability": avail,
            "statusMessage": str(f.get("statusMessage") or ""),
            "icon": f.get("icon"),
            "groupName": str(f.get("groupName") or ""),
            "gameStatus": game_status,
            "gameQueueType": game_queue_type,
            "canSpectate": bool(can_spectate and f.get("puuid")),
            "isOnline": is_online,
        })

    friends.sort(key=lambda x: (_AVAIL_SORT.get(x["availability"], 5), x["name"].lower()))
    return {
        "ok": True,
        "friends": friends,
        "onlineCount": sum(1 for x in friends if x["isOnline"]),
        "inGameCount": sum(1 for x in friends if x["canSpectate"]),
    }


def invite_friends_to_lobby(core, summoner_ids):
    ids = []
    seen = set()
    for raw_id in (summoner_ids or []):
        try:
            sid = int(raw_id)
        except Exception:
            continue
        if sid > 0 and sid not in seen:
            seen.add(sid)
            ids.append(sid)
    if not ids:
        return {"ok": False, "error": "请先选择要邀请的好友"}

    payload = [{"toSummonerId": sid} for sid in ids]
    ok, data, code, err = _lcu_req(core, "/lol-lobby/v2/lobby/invitations", method="POST", body=payload, timeout=4.5)
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "发送房间邀请失败")}
    return {"ok": True, "invitedCount": len(ids)}


def spectate_player(core, puuid="", game_queue_type=""):
    pu = str(puuid or "").strip()
    if not pu:
        return {"ok": False, "error": "缺少好友 PUUID，无法观战"}

    payload = {
        "allowObserveMode": "ALL",
        "dropInSpectateGameId": "",
        "gameQueueType": str(game_queue_type or ""),
        "puuid": pu,
    }
    ok, data, code, err = _lcu_req(core, "/lol-spectator/v1/spectate/launch", method="POST", body=payload, timeout=5.0)
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "拉起观战失败")}
    return {"ok": True, "puuid": pu}


def dodge_champ_select(core):
    ok_ph, ph_data, _cph, err_ph = _lcu_req(core, "/lol-gameflow/v1/gameflow-phase", method="GET", timeout=2.5)
    if err_ph:
        return {"ok": False, "error": err_ph}
    phase = str(ph_data).strip('"') if ok_ph and ph_data is not None else ""
    if phase != "ChampSelect":
        return {"ok": False, "error": "当前不在选人阶段，无需秒退"}

    path = "/lol-login/v1/session/invoke?destination=lcdsServiceProxy&method=call&args=%5B%22%22%2C%22teambuilder-draft%22%2C%22quitV2%22%2C%22%22%5D"
    ok, data, code, err = _lcu_req(core, path, method="POST", timeout=5.0)
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "选人秒退失败")}
    return {"ok": True}


def pick_subset_champion(core, champion_id):
    """在海克斯/大乱斗 2选1 或 3选1 阶段通过 LCU 直接选中并锁定指定英雄卡片。"""
    try:
        cid = int(champion_id)
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效英雄 ID"}
    if cid <= 0:
        return {"ok": False, "error": "无效英雄 ID"}

    ok_cs, cs, code_cs, err_cs = _lcu_req(core, "/lol-champ-select/v1/session", method="GET", timeout=3.0)
    if err_cs:
        return {"ok": False, "error": err_cs}
    if not ok_cs or not isinstance(cs, dict):
        return {"ok": False, "error": f"当前不在选人阶段 (HTTP {code_cs})"}

    local_cell = cs.get("localPlayerCellId")
    target_action = None
    for group in (cs.get("actions") or []):
        if not isinstance(group, list):
            continue
        for act in group:
            if not isinstance(act, dict):
                continue
            if (
                act.get("actorCellId") == local_cell
                and str(act.get("type") or "").lower() == "pick"
                and not act.get("completed")
            ):
                target_action = act
                break
        if target_action is not None:
            break

    if not target_action or target_action.get("id") is None:
        return {"ok": False, "error": "未找到本地玩家的待选人 Action"}

    aid = int(target_action["id"])
    ok_p, d_p, code_p, err_p = _lcu_req(
        core,
        f"/lol-champ-select/v1/session/actions/{aid}",
        method="PATCH",
        body={"championId": cid, "completed": True},
        timeout=3.0,
    )
    if err_p:
        return {"ok": False, "error": err_p}
    if not ok_p:
        return {"ok": False, "error": _parse_lcu_err(d_p, code_p, "选卡失败")}

    # 兜底显式调用 complete，兼容部分客户端版本 PATCH 不自动锁定的情况
    _lcu_req(core, f"/lol-champ-select/v1/session/actions/{aid}/complete", method="POST", timeout=2.5)
    return {"ok": True, "championId": cid, "actionId": aid}


# ------------------------------------------------------------------ 活动与奖励聚合查询 & 领取
def _group_mission_rewards(mission):
    """按 rewardGroup 聚合任务奖励选项，便于前端展示与判断是否可一键领取。"""
    groups_map = {}
    order = []
    for rw in (mission.get("rewards") or []):
        if not isinstance(rw, dict):
            continue
        gid = str(rw.get("rewardGroup") or "default").strip() or "default"
        if gid not in groups_map:
            groups_map[gid] = []
            order.append(gid)
        desc = str(rw.get("description") or rw.get("uniqueName") or "").strip()
        qty = int(rw.get("quantity") or 1)
        if desc:
            label = f"{desc} ×{qty}" if qty > 1 else desc
            groups_map[gid].append(label)
    return [{"groupId": gid, "items": groups_map[gid]} for gid in order]


def _parse_reward_grant(grant, groups_by_id=None):
    """解析 /lol-rewards/v1/grants 单条记录。"""
    if not isinstance(grant, dict):
        return None
    info = grant.get("info") if isinstance(grant.get("info"), dict) else grant
    status = str(info.get("status") or "").upper()
    if status in ("FULFILLED", "REJECTED", "EXPIRED", "CANCELLED"):
        return None
    gid = str(info.get("id") or "").strip()
    if not gid:
        return None
    rg_obj = grant.get("rewardGroup") if isinstance(grant.get("rewardGroup"), dict) else None
    rg_id = str(info.get("rewardGroupId") or (rg_obj or {}).get("id") or "").strip()
    if rg_obj is None and groups_by_id and rg_id:
        rg_obj = groups_by_id.get(rg_id)
    title = ""
    if isinstance(rg_obj, dict):
        loc = rg_obj.get("localizations") if isinstance(rg_obj.get("localizations"), dict) else {}
        title = str(loc.get("title") or loc.get("name") or "").strip()
    if not title:
        title = str(info.get("title") or info.get("messageId") or rg_id or gid)
    rewards = (rg_obj or {}).get("rewards") if isinstance(rg_obj, dict) else []
    options = []
    for rw in (rewards or []):
        if not isinstance(rw, dict):
            continue
        rid = str(rw.get("id") or "").strip()
        rloc = rw.get("localizations") if isinstance(rw.get("localizations"), dict) else {}
        rname = str(rloc.get("title") or rloc.get("description") or rw.get("itemId") or rid).strip()
        if rid:
            options.append({"id": rid, "label": rname})
    sel_cfg = (rg_obj or {}).get("selectionStrategyConfig") if isinstance(rg_obj, dict) else None
    if not isinstance(sel_cfg, dict):
        sel_cfg = {}
    try:
        min_sel = int(sel_cfg.get("minSelectionsAllowed") or 0)
    except Exception:
        min_sel = 0
    try:
        max_sel = int(sel_cfg.get("maxSelectionsAllowed") or len(options))
    except Exception:
        max_sel = len(options)
    strategy = str((rg_obj or {}).get("rewardStrategy") or "").upper()
    auto_claimable = (
        status in ("PENDING_SELECTION", "PENDING", "")
        and (strategy == "ALL" or len(options) == 0 or (min_sel == len(options) and max_sel >= len(options)))
    )
    default_selections = [o["id"] for o in options] if auto_claimable and strategy != "ALL" else []
    return {
        "grantId": gid,
        "rewardGroupId": rg_id,
        "status": status or "PENDING",
        "title": title,
        "rewardStrategy": strategy,
        "minSelections": min_sel,
        "maxSelections": max_sel,
        "options": options,
        "autoClaimable": auto_claimable,
        "defaultSelections": default_selections,
    }


def get_unclaimed_rewards_summary(core):
    """聚合查询客户端当前的活动轨道、待领任务与通用奖励 grant。"""
    ok_ev, ev_data, _cev, err_ev = _lcu_req(core, "/lol-event-hub/v1/events", timeout=5.0)
    if err_ev:
        return {"ok": False, "error": err_ev}

    events = []
    if ok_ev and isinstance(ev_data, list):
        for raw_ev in ev_data:
            if not isinstance(raw_ev, dict):
                continue
            eid = str(raw_ev.get("eventId") or "").strip()
            if not eid:
                continue
            ok_i, info, _, _ = _lcu_req(core, f"/lol-event-hub/v1/events/{quote(eid, safe='')}/info", timeout=4.0)
            ok_u, unclaimed, _, _ = _lcu_req(
                core, f"/lol-event-hub/v1/events/{quote(eid, safe='')}/reward-track/unclaimed-rewards", timeout=4.0
            )
            ok_p, prog, _, _ = _lcu_req(
                core, f"/lol-event-hub/v1/events/{quote(eid, safe='')}/reward-track/progress", timeout=4.0
            )
            info = info if (ok_i and isinstance(info, dict)) else {}
            unclaimed = unclaimed if (ok_u and isinstance(unclaimed, dict)) else {}
            prog = prog if (ok_p and isinstance(prog, dict)) else {}
            events.append({
                "eventId": eid,
                "name": str(info.get("eventName") or eid),
                "eventType": str(info.get("eventType") or ""),
                "progressEndDate": str(info.get("progressEndDate") or ""),
                "level": int(prog.get("level") or 0),
                "totalLevels": int(prog.get("totalLevels") or 0),
                "unclaimedCount": int(unclaimed.get("rewardsCount") or 0),
                "lockedTokensCount": int(unclaimed.get("lockedTokensCount") or 0),
            })

    ok_m, m_data, _, _ = _lcu_req(core, "/lol-missions/v1/missions", timeout=5.0)
    missions = []
    mission_stats = {"pending": 0, "completed": 0, "selectRewards": 0}
    if ok_m and isinstance(m_data, list):
        for m in m_data:
            if not isinstance(m, dict):
                continue
            st = str(m.get("status") or "").upper()
            if st == "PENDING":
                mission_stats["pending"] += 1
            elif st == "COMPLETED":
                mission_stats["completed"] += 1
            elif st == "SELECT_REWARDS":
                mission_stats["selectRewards"] += 1
                groups = _group_mission_rewards(m)
                strat = m.get("rewardStrategy") if isinstance(m.get("rewardStrategy"), dict) else {}
                try:
                    min_cnt = int(strat.get("selectMinGroupCount") or 1)
                except Exception:
                    min_cnt = 1
                try:
                    max_cnt = int(strat.get("selectMaxGroupCount") or len(groups) or 1)
                except Exception:
                    max_cnt = len(groups) or 1
                auto_ok = len(groups) == 1 or (len(groups) > 0 and min_cnt == len(groups) and max_cnt >= len(groups))
                missions.append({
                    "id": str(m.get("id") or ""),
                    "title": str(m.get("title") or m.get("id") or "未命名任务"),
                    "description": str(m.get("description") or ""),
                    "status": st,
                    "selectMinGroupCount": min_cnt,
                    "selectMaxGroupCount": max_cnt,
                    "rewardGroups": groups,
                    "autoClaimable": auto_ok,
                    "endTime": int(m.get("endTime") or 0),
                })

    ok_g, g_data, _, _ = _lcu_req(core, "/lol-rewards/v1/grants", timeout=5.0)
    grants = []
    if ok_g and isinstance(g_data, list) and g_data:
        groups_by_id = {}
        ok_gr, gr_data, _, _ = _lcu_req(core, "/lol-rewards/v1/groups", timeout=6.0)
        if ok_gr and isinstance(gr_data, list):
            for rg in gr_data:
                if isinstance(rg, dict) and rg.get("id"):
                    groups_by_id[str(rg["id"])] = rg
        for g in g_data:
            parsed = _parse_reward_grant(g, groups_by_id=groups_by_id)
            if parsed:
                grants.append(parsed)

    ok_cm, cm_data, _, _ = _lcu_req(core, "/lol-champion-mastery/v1/reward-grants", timeout=4.0)
    mastery_grant_count = len(cm_data) if (ok_cm and isinstance(cm_data, list)) else 0
    ok_lg, lg_data, _, _ = _lcu_req(core, "/lol-loot/v1/loot-grants", timeout=4.0)
    loot_grant_count = len(lg_data) if (ok_lg and isinstance(lg_data, list)) else 0

    event_claimable = sum(1 for ev in events if ev["unclaimedCount"] > 0)
    total_claimable = event_claimable + len(missions) + len(grants)
    return {
        "ok": True,
        "events": events,
        "missions": missions,
        "missionStats": mission_stats,
        "grants": grants,
        "masteryGrantCount": mastery_grant_count,
        "lootGrantCount": loot_grant_count,
        "eventClaimableCount": event_claimable,
        "totalClaimable": total_claimable,
    }


def claim_mission_reward(core, mission_id, reward_groups):
    mid = str(mission_id or "").strip()
    if not mid:
        return {"ok": False, "error": "缺少任务 ID"}
    groups = [str(g).strip() for g in (reward_groups or []) if str(g).strip()]
    if not groups:
        return {"ok": False, "error": "请先选择要领取的奖励分组"}
    ok, data, code, err = _lcu_req(
        core,
        f"/lol-missions/v1/player/{quote(mid, safe='')}",
        method="PUT",
        body={"rewardGroups": groups},
        timeout=5.0,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "领取任务奖励失败")}
    return {"ok": True, "missionId": mid, "rewardGroups": groups}


def claim_event_hub_rewards(core, event_id):
    eid = str(event_id or "").strip()
    if not eid:
        return {"ok": False, "error": "缺少活动 ID"}
    ok, data, code, err = _lcu_req(
        core,
        f"/lol-event-hub/v1/events/{quote(eid, safe='')}/reward-track/claim-all",
        method="POST",
        timeout=6.0,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "领取通行证奖励失败")}
    return {"ok": True, "eventId": eid}


def claim_reward_grant(core, grant_id, reward_group_id="", selections=None):
    gid = str(grant_id or "").strip()
    if not gid:
        return {"ok": False, "error": "缺少奖励 Grant ID"}
    payload = {
        "grantId": gid,
        "rewardGroupId": str(reward_group_id or "").strip(),
        "selections": [str(s).strip() for s in (selections or []) if str(s).strip()],
    }
    ok, data, code, err = _lcu_req(
        core,
        f"/lol-rewards/v1/grants/{quote(gid, safe='')}/select",
        method="POST",
        body=payload,
        timeout=6.0,
    )
    if err:
        return {"ok": False, "error": err}
    if not ok:
        return {"ok": False, "error": _parse_lcu_err(data, code, "领取奖励 Grant 失败")}
    return {"ok": True, "grantId": gid}


def claim_all_rewards(core, delay_sec=0.35):
    """一键领取当前所有可自动领取的活动轨道、单选唯一任务与无需自选的 grant。"""
    summary = get_unclaimed_rewards_summary(core)
    if not summary.get("ok"):
        return summary

    claimed_events = []
    claimed_missions = []
    claimed_grants = []
    skipped = []
    errors = []

    def _pause():
        if delay_sec and delay_sec > 0:
            time.sleep(float(delay_sec))

    for ev in summary.get("events") or []:
        if int(ev.get("unclaimedCount") or 0) <= 0:
            continue
        res = claim_event_hub_rewards(core, ev["eventId"])
        if res.get("ok"):
            claimed_events.append(ev.get("name") or ev["eventId"])
        else:
            errors.append(f"活动「{ev.get('name') or ev['eventId']}」：{res.get('error')}")
        _pause()

    for m in summary.get("missions") or []:
        groups = [g["groupId"] for g in (m.get("rewardGroups") or []) if g.get("groupId")]
        if not m.get("autoClaimable") or not groups:
            skipped.append(f"任务「{m.get('title')}」需手动选择")
            continue
        res = claim_mission_reward(core, m["id"], groups)
        if res.get("ok"):
            claimed_missions.append(m.get("title") or m["id"])
        else:
            errors.append(f"任务「{m.get('title')}」：{res.get('error')}")
        _pause()

    for g in summary.get("grants") or []:
        if not g.get("autoClaimable"):
            skipped.append(f"奖励「{g.get('title')}」需手动选择")
            continue
        res = claim_reward_grant(core, g["grantId"], g.get("rewardGroupId") or "", g.get("defaultSelections") or [])
        if res.get("ok"):
            claimed_grants.append(g.get("title") or g["grantId"])
        else:
            errors.append(f"奖励「{g.get('title')}」：{res.get('error')}")
        _pause()

    after = get_unclaimed_rewards_summary(core)
    return {
        "ok": True,
        "claimedEvents": claimed_events,
        "claimedMissions": claimed_missions,
        "claimedGrants": claimed_grants,
        "claimedCount": len(claimed_events) + len(claimed_missions) + len(claimed_grants),
        "skipped": skipped,
        "errors": errors,
        "summary": after if after.get("ok") else summary,
    }
