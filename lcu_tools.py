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
import random
import time
from urllib.parse import quote

import automation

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
        "text": "【HaidouKit】{name} ({hero}) | 近期胜率 {winRate}% | KDA {kda} | 隐藏分 {score}",
    },
    {
        "id": "premade_warn",
        "name": "开黑提示",
        "text": "【开黑探测】{side}发现组排：{premade}",
    },
    {
        "id": "enemy_alert",
        "name": "对手重点关注",
        "text": "【对手预警】{name} ({hero}) 近期胜率 {winRate}% ({score})，注意针对！",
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


def set_presence(core, status_msg=None, availability=None, tier=None, division=None, queue="RANKED_SOLO_5x5"):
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

FALLBACK_BOT_IDS = [1, 22, 86, 99, 11, 25, 18, 53, 17, 21, 51, 81, 45, 54]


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
    if "LOBBY_NOT_FOUND" in upper_all or code == 404:
        return "当前未在房间中"
    if msg:
        return f"{default_msg} (HTTP {code}: {msg})"
    return f"{default_msg} (HTTP {code})"


def _format_custom_member(m, assets_mod=None):
    if not isinstance(m, dict):
        return None
    is_bot = bool(m.get("isBot"))
    cid = int(m.get("botChampionId") or 0)
    hero_name = ""
    if is_bot and cid > 0 and assets_mod is not None:
        try:
            hero_name = assets_mod.hero_name(cid) or ""
        except Exception:
            hero_name = ""
    sname = m.get("summonerName") or m.get("summonerInternalName") or ""
    if is_bot and hero_name:
        sname = f"{hero_name} (AI)"
    return {
        "summonerId": m.get("summonerId"),
        "summonerName": sname,
        "summonerInternalName": m.get("summonerInternalName") or "",
        "puuid": m.get("puuid") or "",
        "isLeader": bool(m.get("isLeader")),
        "ready": bool(m.get("ready")),
        "isBot": is_bot,
        "botChampionId": cid,
        "botDifficulty": m.get("botDifficulty") or "",
        "heroName": hero_name,
        "teamId": m.get("teamId"),
    }


def _summarize_lobby(raw, assets_mod=None):
    if not isinstance(raw, dict):
        return None
    gc = raw.get("gameConfig") if isinstance(raw.get("gameConfig"), dict) else {}
    members = []
    for m in (raw.get("members") or []):
        fm = _format_custom_member(m, assets_mod=assets_mod)
        if fm:
            members.append(fm)

    team100 = []
    for m in (gc.get("customTeam100") or []):
        fm = _format_custom_member(m, assets_mod=assets_mod)
        if fm:
            team100.append(fm)

    team200 = []
    for m in (gc.get("customTeam200") or []):
        fm = _format_custom_member(m, assets_mod=assets_mod)
        if fm:
            team200.append(fm)

    return {
        "inLobby": True,
        "queueId": gc.get("queueId"),
        "gameMode": gc.get("gameMode") or "",
        "mapId": gc.get("mapId"),
        "isCustom": bool(gc.get("isCustom")),
        "lobbyName": gc.get("customLobbyName") or "",
        "maxTeamSize": int(gc.get("maxTeamSize") or 5),
        "spectatorPolicy": gc.get("customSpectatorPolicy") or "",
        "pickType": gc.get("pickType") or "",
        "canStartActivity": bool(raw.get("canStartActivity")),
        "members": members,
        "team100": team100,
        "team200": team200,
    }


def get_lobby_state(core, assets_mod=None):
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
        "lobby": _summarize_lobby(data, assets_mod=assets_mod),
    }


def get_queues(core):
    ok_q, q_list, code_q, err_q = _lcu_req(core, "/lol-game-queues/v1/queues", method="GET", timeout=4.0)
    if err_q:
        return {"ok": False, "error": err_q}
    if not ok_q or not isinstance(q_list, list):
        return {"ok": False, "error": _parse_lcu_err(q_list, code_q, "获取队列列表失败")}

    ok_gd, gd_queues, _c_gd, _e_gd = _lcu_req(core, "/lol-game-data/assets/v1/queues.json", method="GET", timeout=4.0)
    gd_names = {}
    if ok_gd:
        items = gd_queues if isinstance(gd_queues, list) else (list(gd_queues.values()) if isinstance(gd_queues, dict) else [])
        for it in items:
            if isinstance(it, dict) and it.get("id"):
                try:
                    gd_names[int(it["id"])] = it.get("name") or it.get("shortName") or ""
                except Exception:
                    pass

    ok_self, self_elig, _cs, _es = _lcu_req(core, "/lol-lobby/v2/eligibility/self", method="POST", timeout=3.5)
    ok_party, party_elig, _cp, _ep = _lcu_req(core, "/lol-lobby/v2/eligibility/party", method="POST", timeout=3.5)

    self_map = {}
    if ok_self and isinstance(self_elig, list):
        for e in self_elig:
            if isinstance(e, dict) and e.get("queueId") is not None:
                self_map[int(e["queueId"])] = bool(e.get("eligible"))

    party_map = {}
    if ok_party and isinstance(party_elig, list):
        for e in party_elig:
            if isinstance(e, dict) and e.get("queueId") is not None:
                party_map[int(e["queueId"])] = bool(e.get("eligible"))

    has_elig = bool(self_map or party_map)
    preset_names = {qid: name for qid, name, _grp, _feat in POPULAR_QUEUE_PRESETS}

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
        seen.add(qid)

        avail_str = str(q.get("queueAvailability") or "")
        if has_elig:
            s_ok = self_map.get(qid, False) if self_map else True
            p_ok = party_map.get(qid, False) if party_map else True
            is_elig = bool(s_ok and p_ok)
        else:
            is_elig = (avail_str == "Available")

        name = q.get("name") or gd_names.get(qid) or preset_names.get(qid) or f"队列 {qid}"
        entry = {
            "id": qid,
            "name": str(name),
            "gameMode": q.get("gameMode") or "",
            "mapId": q.get("mapId"),
            "eligible": is_elig,
            "availability": avail_str,
        }
        if is_elig:
            available.append(entry)
        else:
            unavailable.append(entry)

    available.sort(key=lambda x: x["id"])
    unavailable.sort(key=lambda x: x["id"])
    return {
        "ok": True,
        "available": available,
        "unavailable": unavailable,
        "availableIds": [x["id"] for x in available],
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


def create_queue_lobby(core, queue_id, assets_mod=None):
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
        "lobby": _summarize_lobby(data, assets_mod=assets_mod),
    }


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
):
    mode = str(game_mode or "PRACTICETOOL").strip().upper()
    if mode not in GAME_MODES:
        mode = "CLASSIC"
    try:
        mid = int(map_id or (12 if mode == "ARAM" else 11))
    except Exception:
        mid = 12 if mode == "ARAM" else 11
    try:
        tsize = max(1, min(5, int(team_size or 5)))
    except Exception:
        tsize = 5
    try:
        mut = int(mutator_id or (4 if mode == "ARAM" else 1))
    except Exception:
        mut = 4 if mode == "ARAM" else 1

    spec = spectator_policy if spectator_policy in SPECTATOR_POLICIES else "AllAllowed"
    default_name = "HaidouKit 5v5 训练模式" if mode == "PRACTICETOOL" else "HaidouKit 自定义房"
    name = (str(lobby_name or "").strip() or default_name)[:40]
    pwd = str(password or "").strip()

    payload = {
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
        "lobby": _summarize_lobby(data, assets_mod=assets_mod),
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


def get_available_bots(core, assets_mod=None):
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
            cname = ""
            if assets_mod is not None:
                try:
                    cname = assets_mod.hero_name(cid) or ""
                except Exception:
                    cname = ""
            bots.append({
                "id": cid,
                "name": cname or str(b.get("name") or cid),
                "botDifficulties": list(b.get("botDifficulties") or ["EASY", "MEDIUM"]),
            })
        if bots:
            bots.sort(key=lambda x: x["id"])
            return {"ok": True, "fromLcu": True, "bots": bots}

    for cid in FALLBACK_BOT_IDS:
        cname = ""
        if assets_mod is not None:
            try:
                cname = assets_mod.hero_name(cid) or ""
            except Exception:
                cname = ""
        bots.append({
            "id": cid,
            "name": cname or f"英雄 {cid}",
            "botDifficulties": ["EASY", "MEDIUM", "RSBEGINNER", "RSINTERMEDIATE"],
        })
    return {"ok": True, "fromLcu": False, "bots": bots}


def add_custom_bot(core, champion_id, team_id="200", difficulty="MEDIUM", available_bots=None):
    try:
        cid = int(champion_id)
    except Exception:
        return {"ok": False, "error": "无效的英雄 ID"}
    if cid <= 0:
        return {"ok": False, "error": "无效的英雄 ID"}

    tid = "100" if str(team_id) == "100" else "200"
    diff_key = str(difficulty or "MEDIUM").strip().upper()
    candidates = list(BOT_DIFFICULTY_FALLBACK.get(diff_key, [diff_key, "MEDIUM", "EASY"]))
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
        }
        ok, data, code, err = _lcu_req(core, "/lol-lobby/v1/lobby/custom/bots", method="POST", body=payload, timeout=4.0)
        if err:
            return {"ok": False, "error": err}
        if ok:
            return {"ok": True, "championId": cid, "teamId": tid, "difficulty": diff}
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


def fill_custom_bots(core, side="200", difficulty="MEDIUM", assets_mod=None):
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

    st = get_lobby_state(core, assets_mod=assets_mod)
    return {
        "ok": True,
        "added": added,
        "failed": failed,
        "lobby": st.get("lobby"),
    }
