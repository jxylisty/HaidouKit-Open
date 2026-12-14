#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
chroma_store.py —— 英雄联盟蓝色精粹炫彩商店后端模块

提供：
1. LCU 静态资源本地代理与 LRU 缓存（/__lcu_asset）
2. 炫彩色卡分类（黑/白/粉/红/金/绿/蓝/紫）
3. 商店目录、已拥有皮肤/英雄、熟练度、战利品皮肤碎片聚合扫描（按原皮分组）
4. 智能选货策略（颜色优先 + 每皮肤轮换 + 预算/上限控制）
5. 线程安全的蓝精粹逐单购买任务管理器与 JSONL 审计日志（严禁走点券 RP）
"""
from collections import OrderedDict
import base64
import colorsys
import json
import os
import random
import ssl
import threading
import time
import urllib.error
from urllib.parse import quote
import urllib.request

import automation

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(HERE, "state")
PURCHASE_LOG_PATH = os.path.join(STATE_DIR, "chroma_purchases.jsonl")

_ASSET_MAX_ENTRIES = 260
_ASSET_MAX_BYTES = 28 * 1024 * 1024
_STATIC_CACHE_TTL = 600.0
_SCAN_CACHE_TTL = 45.0

COLOR_META = {
    "black": {"label": "黑曜", "swatch": "#1f232b"},
    "white": {"label": "珍珠白", "swatch": "#eef2f7"},
    "pink": {"label": "粉红", "swatch": "#f472b6"},
    "red": {"label": "绯红", "swatch": "#ef4444"},
    "gold": {"label": "流金", "swatch": "#f59e0b"},
    "green": {"label": "翡翠", "swatch": "#22c55e"},
    "blue": {"label": "苍蓝", "swatch": "#38bdf8"},
    "purple": {"label": "魅紫", "swatch": "#a855f7"},
    "other": {"label": "其他", "swatch": "#94a3b8"},
}

_PINK_KEYWORDS = ("玫瑰", "粉", "樱", "桃")

_ASSET_LOCK = threading.Lock()
_ASSET_CACHE = OrderedDict()  # (port, path) -> (bytes, mime)
_ASSET_BYTES = 0
_ASSET_SEM = threading.Semaphore(4)

_SCAN_LOCK = threading.Lock()
_STATIC_CACHE = {"port": None, "ts": 0.0, "skins": None, "skinlines": None, "champs": None}
_SCAN_CACHE = {"port": None, "ts": 0.0, "data": None}


def _lcu_req(core, path, method="GET", body=None, timeout=12.0):
    got = core.find_lcu()
    if not got:
        try:
            got = core.find_lcu(force=True)
        except TypeError:
            got = core.find_lcu()
    if not got:
        return False, None, 0, "英雄联盟客户端未连接，请先登录游戏客户端"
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


# ------------------------------------------------------------------ 1. LCU 资源代理
def is_valid_lcu_asset_path(asset_path):
    """校验 LCU 游戏资源路径，只允许 /lol-game-data/assets/ 前缀且无路径穿越或控制字符。"""
    if not isinstance(asset_path, str) or not asset_path.startswith("/lol-game-data/assets/"):
        return False
    if ".." in asset_path or "\\" in asset_path or "?" in asset_path or "#" in asset_path:
        return False
    for ch in asset_path:
        if ord(ch) < 32 or ch in ("\r", "\n", "\t"):
            return False
    return len(asset_path) > len("/lol-game-data/assets/")


def _infer_mime(asset_path, header_mime=""):
    if header_mime:
        return str(header_mime).split(";")[0].strip()
    low = asset_path.lower()
    if low.endswith(".jpg") or low.endswith(".jpeg"):
        return "image/jpeg"
    if low.endswith(".webp"):
        return "image/webp"
    if low.endswith(".svg"):
        return "image/svg+xml"
    return "image/png"


def fetch_lcu_asset(core, asset_path):
    """从本地 LCU 拉取游戏资源二进制数据，带线程安全有界 LRU 缓存。"""
    if not is_valid_lcu_asset_path(asset_path):
        return None, ""
    got = core.find_lcu()
    if not got:
        try:
            got = core.find_lcu(force=True)
        except TypeError:
            got = core.find_lcu()
    if not got:
        return None, ""
    port, token = got
    cache_key = (int(port), asset_path)

    with _ASSET_LOCK:
        cached = _ASSET_CACHE.get(cache_key)
        if cached is not None:
            _ASSET_CACHE.move_to_end(cache_key)
            return cached

    url = "https://127.0.0.1:%d%s" % (int(port), quote(asset_path, safe="/"))
    req = urllib.request.Request(url, method="GET")
    req.add_header("Authorization", "Basic " + base64.b64encode(("riot:" + token).encode()).decode())
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with _ASSET_SEM:
            with urllib.request.urlopen(req, timeout=5.0, context=ctx) as resp:
                raw = resp.read()
                mime = _infer_mime(asset_path, resp.headers.get("Content-Type", ""))
    except Exception:
        return None, ""

    if not raw:
        return None, ""

    global _ASSET_BYTES
    with _ASSET_LOCK:
        if cache_key not in _ASSET_CACHE and len(raw) <= _ASSET_MAX_BYTES:
            _ASSET_CACHE[cache_key] = (raw, mime)
            _ASSET_BYTES += len(raw)
            while len(_ASSET_CACHE) > _ASSET_MAX_ENTRIES or _ASSET_BYTES > _ASSET_MAX_BYTES:
                _, (old_raw, _) = _ASSET_CACHE.popitem(last=False)
                _ASSET_BYTES = max(0, _ASSET_BYTES - len(old_raw))
    return raw, mime


# ------------------------------------------------------------------ 2. 颜色分类
def classify_chroma_color(hex_colors, chroma_name=""):
    """按色卡 RGB -> HSV 将炫彩归入 black/white/pink/red/gold/green/blue/purple/other。"""
    name_str = str(chroma_name or "")
    vals = []
    for hx in (hex_colors or []):
        s = str(hx or "").strip()
        if len(s) == 7 and s.startswith("#"):
            try:
                r = int(s[1:3], 16) / 255.0
                g = int(s[3:5], 16) / 255.0
                b = int(s[5:7], 16) / 255.0
            except ValueError:
                continue
            h, sat, v = colorsys.rgb_to_hsv(r, g, b)
            vals.append((h * 360.0, sat, v))

    if not vals:
        if any(kw in name_str for kw in _PINK_KEYWORDS):
            return "pink"
        return "other"

    avg_v = sum(v for _, _, v in vals) / len(vals)
    avg_s = sum(s for _, s, _ in vals) / len(vals)
    if avg_v <= 0.24:
        return "black"
    if avg_v >= 0.78 and avg_s <= 0.20:
        return "white"

    for h, sat, v in vals:
        if sat <= 0.20:
            continue
        if (295.0 <= h <= 345.0) or (h >= 345.0 and sat < 0.65 and v > 0.65):
            return "pink"
        if any(kw in name_str for kw in _PINK_KEYWORDS) and (h >= 295.0 or h <= 20.0):
            return "pink"
        if h >= 345.0 or h < 18.0:
            return "red"
        if 18.0 <= h < 65.0:
            return "gold"
        if 65.0 <= h < 168.0:
            return "green"
        if 168.0 <= h < 252.0:
            return "blue"
        if 252.0 <= h < 295.0:
            return "purple"

    if any(kw in name_str for kw in _PINK_KEYWORDS):
        return "pink"
    return "other"


# ------------------------------------------------------------------ 3. 商店扫描与聚合
def invalidate_scan_cache():
    with _SCAN_LOCK:
        _SCAN_CACHE["port"] = None
        _SCAN_CACHE["ts"] = 0.0
        _SCAN_CACHE["data"] = None


def _extract_prices(item):
    ip_price = None
    rp_price = None
    for pr in (item.get("prices") or []):
        if not isinstance(pr, dict):
            continue
        cur = pr.get("currency")
        try:
            cost = int(pr.get("cost") or 0)
        except (TypeError, ValueError):
            cost = 0
        if cost <= 0:
            continue
        if cur == "IP" and ip_price is None:
            ip_price = cost
        elif cur == "RP" and rp_price is None:
            rp_price = cost
    return ip_price, rp_price


def _extract_reqs(item):
    champ_id = None
    base_skin_id = None
    for r in (item.get("itemRequirements") or []):
        if not isinstance(r, dict):
            continue
        rtype = r.get("inventoryType")
        try:
            rid = int(r.get("itemId"))
        except (TypeError, ValueError):
            continue
        if rtype == "CHAMPION":
            champ_id = rid
        elif rtype == "CHAMPION_SKIN":
            base_skin_id = rid
    return champ_id, base_skin_id


def _load_static_game_data(core, port):
    now = time.time()
    with _SCAN_LOCK:
        if (
            _STATIC_CACHE["port"] == port
            and (now - _STATIC_CACHE["ts"]) < _STATIC_CACHE_TTL
            and _STATIC_CACHE["skins"] is not None
        ):
            return _STATIC_CACHE["skins"], _STATIC_CACHE["skinlines"], _STATIC_CACHE["champs"], None

    ok_s, skins, code_s, err_s = _lcu_req(core, "/lol-game-data/assets/v1/skins.json", timeout=20.0)
    if err_s:
        return None, None, None, err_s
    if not ok_s or not isinstance(skins, dict):
        return None, None, None, f"读取皮肤元数据失败 (HTTP {code_s})"

    ok_sl, skinlines, _c_sl, _e_sl = _lcu_req(core, "/lol-game-data/assets/v1/skinlines.json", timeout=10.0)
    ok_cs, champs, _c_cs, _e_cs = _lcu_req(core, "/lol-game-data/assets/v1/champion-summary.json", timeout=10.0)

    sl_map = {}
    if ok_sl and isinstance(skinlines, list):
        for sl in skinlines:
            if isinstance(sl, dict) and sl.get("id") is not None:
                sl_map[int(sl["id"])] = str(sl.get("name") or "")

    champ_map = {}
    if ok_cs and isinstance(champs, list):
        for ch in champs:
            if isinstance(ch, dict) and ch.get("id") is not None:
                cid = int(ch["id"])
                if cid <= 0:
                    continue
                champ_map[cid] = {
                    "name": str(ch.get("name") or ch.get("alias") or cid),
                    "alias": str(ch.get("alias") or ""),
                    "iconPath": str(ch.get("squarePortraitPath") or ""),
                }

    with _SCAN_LOCK:
        _STATIC_CACHE["port"] = port
        _STATIC_CACHE["ts"] = now
        _STATIC_CACHE["skins"] = skins
        _STATIC_CACHE["skinlines"] = sl_map
        _STATIC_CACHE["champs"] = champ_map
    return skins, sl_map, champ_map, None


def _fetch_owned_sets(core):
    ok_sk, inv_sk, code_sk, err_sk = _lcu_req(
        core, "/lol-inventory/v1/inventory?inventoryTypes=" + quote('["CHAMPION_SKIN"]'), timeout=10.0
    )
    if err_sk:
        return None, None, err_sk
    if not ok_sk or not isinstance(inv_sk, list):
        return None, None, f"读取已拥有皮肤失败 (HTTP {code_sk})"
    owned_skins = {
        int(x["itemId"])
        for x in inv_sk
        if isinstance(x, dict) and x.get("itemId") is not None and x.get("owned") is True and not x.get("rental")
    }

    owned_champs = set()
    ok_ch, inv_ch, _c_ch, _e_ch = _lcu_req(
        core, "/lol-inventory/v1/inventory?inventoryTypes=" + quote('["CHAMPION"]'), timeout=10.0
    )
    if ok_ch and isinstance(inv_ch, list):
        owned_champs = {
            int(x["itemId"])
            for x in inv_ch
            if isinstance(x, dict) and x.get("itemId") is not None and x.get("owned") is True and not x.get("rental")
        }
    else:
        ok_min, min_ch, code_min, err_min = _lcu_req(core, "/lol-champions/v1/owned-champions-minimal", timeout=10.0)
        if err_min:
            return None, None, err_min
        if not ok_min or not isinstance(min_ch, list):
            return None, None, f"读取已拥有英雄失败 (HTTP {code_min})"
        for c in min_ch:
            if not isinstance(c, dict) or c.get("id") is None:
                continue
            own = c.get("ownership") or {}
            rented = (own.get("rental") or {}).get("rented")
            if own.get("owned") is True and not rented:
                owned_champs.add(int(c["id"]))

    return owned_skins, owned_champs, None


def _parse_wallet(wallet_data):
    if not isinstance(wallet_data, dict):
        return {"blueEssence": 0, "rp": 0, "orangeEssence": 0, "mythicEssence": 0}
    return {
        "blueEssence": int(wallet_data.get("lol_blue_essence") or wallet_data.get("IP") or 0),
        "rp": int(wallet_data.get("RP") or 0),
        "orangeEssence": int(wallet_data.get("lol_orange_essence") or 0),
        "mythicEssence": int(wallet_data.get("lol_mythic_essence") or 0),
    }


def _short_chroma_name(chroma_name, base_skin_name):
    cn = str(chroma_name or "").strip()
    bn = str(base_skin_name or "").strip()
    if bn and cn.startswith(bn):
        rest = cn[len(bn):].strip()
        if rest:
            return rest
    return cn


def scan_chroma_store(core, force=False):
    """扫描 LCU 商店、库存、熟练度与战利品碎片，返回按原皮聚合的炫彩商店数据。"""
    got = core.find_lcu()
    if not got:
        try:
            got = core.find_lcu(force=True)
        except TypeError:
            got = core.find_lcu()
    if not got:
        return {"ok": False, "connected": False, "error": "英雄联盟客户端未连接，请先登录游戏客户端"}
    port, _ = got

    now = time.time()
    if not force:
        with _SCAN_LOCK:
            if (
                _SCAN_CACHE["port"] == port
                and (now - _SCAN_CACHE["ts"]) < _SCAN_CACHE_TTL
                and _SCAN_CACHE["data"] is not None
            ):
                return _SCAN_CACHE["data"]

    ok_w, wallet_raw, code_w, err_w = _lcu_req(
        core, "/lol-inventory/v1/wallet?currencyTypes=" + quote('["IP","RP"]'), timeout=8.0
    )
    if err_w:
        return {"ok": False, "connected": False, "error": err_w}
    if not ok_w:
        return {"ok": False, "connected": True, "error": f"读取钱包余额失败 (HTTP {code_w})"}
    wallet = _parse_wallet(wallet_raw)

    ok_cat, catalog, code_cat, err_cat = _lcu_req(core, "/lol-store/v1/catalog", timeout=20.0)
    if err_cat:
        return {"ok": False, "connected": False, "error": err_cat}
    if not ok_cat or not isinstance(catalog, list):
        return {"ok": False, "connected": True, "error": f"读取商店目录失败 (HTTP {code_cat})"}

    owned_skins, owned_champs, err_own = _fetch_owned_sets(core)
    if err_own:
        return {"ok": False, "connected": True, "error": err_own}

    skins_meta, skinline_map, champ_map, err_meta = _load_static_game_data(core, port)
    if err_meta:
        return {"ok": False, "connected": True, "error": err_meta}

    # 非关键辅助数据：熟练度 & 战利品碎片
    mastery_map = {}
    ok_m, m_raw, _cm, _em = _lcu_req(core, "/lol-champion-mastery/v1/local-player/champion-mastery", timeout=8.0)
    if ok_m and isinstance(m_raw, list):
        for m in m_raw:
            if isinstance(m, dict) and m.get("championId") is not None:
                mastery_map[int(m["championId"])] = {
                    "points": int(m.get("championPoints") or 0),
                    "level": int(m.get("championLevel") or 0),
                }

    loot_shards = {}
    ok_l, loot_raw, _cl, _el = _lcu_req(core, "/lol-loot/v1/player-loot", timeout=8.0)
    if ok_l and isinstance(loot_raw, list):
        for x in loot_raw:
            if not isinstance(x, dict):
                continue
            if x.get("type") == "SKIN_RENTAL" or str(x.get("displayCategories") or "") == "SKIN":
                sid = x.get("storeItemId")
                if sid is None:
                    continue
                try:
                    sid_int = int(sid)
                except (TypeError, ValueError):
                    continue
                loot_shards[sid_int] = {
                    "count": int(x.get("count") or 1),
                    "itemDesc": str(x.get("itemDesc") or ""),
                    "upgradeEssenceValue": int(x.get("upgradeEssenceValue") or 0),
                    "lootName": str(x.get("lootName") or ""),
                }

    # 建立目录中所有活跃炫彩索引
    cat_chromas = {}  # chroma_id -> catalog entry
    ip_base_skins = {}  # base_skin_id -> {"champ_id": int, "chromas": [cat_entry, ...]}
    total_catalog_ip_chromas = 0
    already_owned_ip_count = 0

    for it in catalog:
        if not isinstance(it, dict):
            continue
        if it.get("inventoryType") != "CHAMPION_SKIN" or it.get("subInventoryType") != "RECOLOR":
            continue
        if not it.get("active", True):
            continue
        try:
            iid = int(it["itemId"])
        except (TypeError, ValueError, KeyError):
            continue
        ip_p, rp_p = _extract_prices(it)
        req_champ_id, req_base_skin_id = _extract_reqs(it)
        cat_chromas[iid] = {
            "raw": it,
            "ipPrice": ip_p,
            "rpPrice": rp_p,
            "champId": req_champ_id,
            "baseSkinId": req_base_skin_id,
            "releaseDate": str(it.get("releaseDate") or ""),
            "zhName": str(((it.get("localizations") or {}).get("zh_CN") or {}).get("name") or ""),
        }
        if ip_p is not None and ip_p > 0:
            total_catalog_ip_chromas += 1
            if iid in owned_skins:
                already_owned_ip_count += 1
            bs_id = req_base_skin_id if req_base_skin_id is not None else (iid // 1000) * 1000
            grp = ip_base_skins.setdefault(bs_id, {"champ_id": req_champ_id, "extra_ids": []})
            if grp["champ_id"] is None and req_champ_id is not None:
                grp["champ_id"] = req_champ_id
            grp["extra_ids"].append(iid)

    skin_groups = []
    loot_opportunities = []
    owned_base_skin_count = 0
    buyable_2k_total = 0
    buyable_10k_total = 0

    for bs_id, grp in ip_base_skins.items():
        skin_meta = skins_meta.get(str(bs_id)) or {}
        champ_id = grp["champ_id"]
        if champ_id is None:
            champ_id = int(bs_id // 1000)
        cmeta = champ_map.get(champ_id) or {}
        champ_name = cmeta.get("name") or f"英雄 {champ_id}"
        champ_alias = cmeta.get("alias") or ""
        champ_icon_path = cmeta.get("iconPath") or ""
        base_skin_name = str(skin_meta.get("name") or f"皮肤 {bs_id}")

        owned_champ = champ_id in owned_champs
        owned_base = bs_id in owned_skins
        m_info = mastery_map.get(champ_id) or {"points": 0, "level": 0}

        skinline_names = []
        for sl in (skin_meta.get("skinLines") or []):
            if isinstance(sl, dict) and sl.get("id") is not None:
                sl_name = skinline_map.get(int(sl["id"]))
                if sl_name:
                    skinline_names.append(sl_name)

        # 合并 skins.json 中的全部炫彩与目录里的兜底条目
        meta_chromas = {}
        ordered_cids = []
        for ch in (skin_meta.get("chromas") or []):
            if not isinstance(ch, dict) or ch.get("id") is None:
                continue
            cid = int(ch["id"])
            meta_chromas[cid] = ch
            ordered_cids.append(cid)
        for cid in grp["extra_ids"]:
            if cid not in meta_chromas:
                ordered_cids.append(cid)

        chromas_dto = []
        owned_cnt = 0
        buyable_2k_cnt = 0
        buyable_10k_cnt = 0
        ip_chromas_cnt = 0
        latest_rel = ""

        for cid in ordered_cids:
            ch_meta = meta_chromas.get(cid) or {}
            cat_info = cat_chromas.get(cid) or {}
            ip_p = cat_info.get("ipPrice")
            rp_p = cat_info.get("rpPrice")
            zh_name = cat_info.get("zhName") or str(ch_meta.get("name") or f"炫彩 {cid}")
            colors = [str(c) for c in (ch_meta.get("colors") or []) if c]
            chroma_path = str(ch_meta.get("chromaPath") or ch_meta.get("tilePath") or "")
            desc = str(ch_meta.get("description") or "")
            rel = str(cat_info.get("releaseDate") or "")
            if rel > latest_rel:
                latest_rel = rel

            is_owned = cid in owned_skins
            is_tenk = bool(ip_p is not None and ip_p > 2000)
            is_buyable = bool(ip_p is not None and ip_p > 0 and not is_owned and owned_base and owned_champ)

            if is_owned:
                status = "owned"
                owned_cnt += 1
            elif is_buyable:
                status = "buyable"
            elif ip_p is not None and ip_p > 0:
                status = "missing_base"
            elif rp_p is not None and rp_p > 0:
                status = "rp_only"
            else:
                status = "unavailable"

            if ip_p is not None and ip_p > 0:
                ip_chromas_cnt += 1
            if is_buyable:
                if is_tenk:
                    buyable_10k_cnt += 1
                else:
                    buyable_2k_cnt += 1

            chromas_dto.append({
                "id": cid,
                "name": zh_name,
                "shortName": _short_chroma_name(zh_name, base_skin_name),
                "colors": colors,
                "primaryColor": colors[0] if colors else "#888888",
                "colorGroup": classify_chroma_color(colors, zh_name),
                "chromaPath": chroma_path,
                "description": desc,
                "ipPrice": ip_p,
                "rpPrice": rp_p,
                "isTenK": is_tenk,
                "owned": is_owned,
                "buyable": is_buyable,
                "status": status,
                "releaseDate": rel,
            })

        if owned_base and owned_champ and (buyable_2k_cnt + buyable_10k_cnt) > 0:
            owned_base_skin_count += 1
        buyable_2k_total += buyable_2k_cnt
        buyable_10k_total += buyable_10k_cnt

        shard = loot_shards.get(bs_id)
        tile_path = str(skin_meta.get("tilePath") or skin_meta.get("splashPath") or "")
        splash_path = str(skin_meta.get("splashPath") or skin_meta.get("uncenteredSplashPath") or tile_path)

        dto = {
            "baseSkinId": bs_id,
            "baseSkinName": base_skin_name,
            "championId": champ_id,
            "championName": champ_name,
            "championAlias": champ_alias,
            "championIconPath": champ_icon_path,
            "tilePath": tile_path,
            "splashPath": splash_path,
            "rarity": str(skin_meta.get("rarity") or ""),
            "skinlineNames": skinline_names,
            "masteryPoints": m_info["points"],
            "masteryLevel": m_info["level"],
            "ownedChampion": owned_champ,
            "ownedBaseSkin": owned_base,
            "hasLootShard": shard is not None,
            "lootShard": shard,
            "totalChromas": len(chromas_dto),
            "ownedCount": owned_cnt,
            "buyable2kCount": buyable_2k_cnt,
            "buyable10kCount": buyable_10k_cnt,
            "ipChromasCount": ip_chromas_cnt,
            "latestRelease": latest_rel,
            "chromas": chromas_dto,
        }
        skin_groups.append(dto)
        if not owned_base and shard is not None and ip_chromas_cnt > 0:
            loot_opportunities.append(dto)

    skin_groups.sort(key=lambda g: (-g["masteryPoints"], g["championId"], g["baseSkinId"]))
    loot_opportunities.sort(key=lambda g: (-g["masteryPoints"], -g["ipChromasCount"], g["baseSkinId"]))

    res = {
        "ok": True,
        "connected": True,
        "emporiumOpen": total_catalog_ip_chromas > 0,
        "wallet": wallet,
        "summary": {
            "totalCatalogIpChromas": total_catalog_ip_chromas,
            "ownedBaseSkinCount": owned_base_skin_count,
            "buyable2kCount": buyable_2k_total,
            "buyable10kCount": buyable_10k_total,
            "buyableTotalCount": buyable_2k_total + buyable_10k_total,
            "alreadyOwnedIpCount": already_owned_ip_count,
            "lootOpportunityCount": len(loot_opportunities),
        },
        "skins": skin_groups,
        "lootOpportunities": loot_opportunities,
        "fetchedAt": int(now),
    }
    with _SCAN_LOCK:
        _SCAN_CACHE["port"] = port
        _SCAN_CACHE["ts"] = now
        _SCAN_CACHE["data"] = res
    return res


# ------------------------------------------------------------------ 4. 智能选货策略
def build_strategy_selection(skin_groups, balance, max_price=2000, colors=None, limit=0, round_robin=True, budget=0):
    """按熟练度 + 颜色优先 + 每皮肤轮换生成待购清单，受预算与件数上限约束。"""
    color_set = {str(c).strip() for c in (colors or []) if str(c).strip()}
    eff_budget = int(balance) if int(budget or 0) <= 0 else min(int(balance), int(budget))
    max_p = int(max_price or 2000)
    lim = int(limit or 0)

    cands = []
    for g in (skin_groups or []):
        if not (g.get("ownedBaseSkin") and g.get("ownedChampion")):
            continue
        mp = int(g.get("masteryPoints") or 0)
        cid = int(g.get("championId") or 0)
        bs_id = int(g.get("baseSkinId") or 0)
        for ch in (g.get("chromas") or []):
            if not ch.get("buyable"):
                continue
            price = ch.get("ipPrice")
            if price is None or price <= 0 or price > max_p:
                continue
            cands.append({
                "id": int(ch["id"]),
                "price": int(price),
                "colorGroup": ch.get("colorGroup") or "other",
                "masteryPoints": mp,
                "championId": cid,
                "baseSkinId": bs_id,
            })

    if color_set:
        phase1 = [c for c in cands if c["colorGroup"] in color_set]
        phase1.sort(key=lambda c: (-c["masteryPoints"], c["championId"], c["id"]))
        p1_ids = {c["id"] for c in phase1}
        rest = [c for c in cands if c["id"] not in p1_ids]
    else:
        phase1 = []
        rest = cands

    if round_robin:
        by_skin = {}
        for c in sorted(rest, key=lambda x: x["id"]):
            by_skin.setdefault(c["baseSkinId"], []).append(c)
        skin_order = sorted(
            by_skin.keys(),
            key=lambda sid: (-by_skin[sid][0]["masteryPoints"], by_skin[sid][0]["championId"], sid),
        )
        phase2 = []
        while any(by_skin[s] for s in skin_order):
            for s in skin_order:
                if by_skin[s]:
                    phase2.append(by_skin[s].pop(0))
    else:
        phase2 = sorted(rest, key=lambda c: (-c["masteryPoints"], c["championId"], c["baseSkinId"], c["id"]))

    ordered = phase1 + phase2
    selected_ids = []
    total_cost = 0
    for item in ordered:
        if lim > 0 and len(selected_ids) >= lim:
            break
        if total_cost + item["price"] > eff_budget:
            continue
        selected_ids.append(item["id"])
        total_cost += item["price"]

    return {"selectedIds": selected_ids, "count": len(selected_ids), "totalCost": total_cost}


# ------------------------------------------------------------------ 5. 蓝精粹逐单购买管理器
class ChromaPurchaseManager:
    def __init__(self, log_path=PURCHASE_LOG_PATH):
        self._lock = threading.Lock()
        self._log_path = log_path
        self._stop_event = threading.Event()
        self._thread = None
        self._state = {
            "running": False,
            "stopped": False,
            "phase": "idle",
            "total": 0,
            "completed": 0,
            "succeeded": 0,
            "failed": 0,
            "skipped": 0,
            "balance": 0,
            "current": None,
            "results": [],
            "error": "",
        }

    def _append_log(self, entry):
        try:
            os.makedirs(os.path.dirname(self._log_path), exist_ok=True)
            with open(self._log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def status(self):
        with self._lock:
            snap = dict(self._state)
            snap["results"] = list(self._state["results"])
            return snap

    def stop(self):
        self._stop_event.set()
        return self.status()

    def history(self, limit=50):
        lim = max(1, min(200, int(limit or 50)))
        if not os.path.exists(self._log_path):
            return {"ok": True, "items": []}
        rows = []
        try:
            with open(self._log_path, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        rows.append(json.loads(s))
                    except Exception:
                        continue
        except Exception as e:
            return {"ok": False, "error": str(e), "items": []}
        rows.reverse()
        return {"ok": True, "items": rows[:lim]}

    def start(self, core, items, min_interval=0.8, max_interval=1.5):
        if not isinstance(items, list) or not items:
            return {"ok": False, "error": "待购清单为空"}

        got = core.find_lcu()
        if not got:
            try:
                got = core.find_lcu(force=True)
            except TypeError:
                got = core.find_lcu()
        if not got:
            return {"ok": False, "error": "英雄联盟客户端未连接，请先登录游戏客户端"}

        raw_items = []
        seen_ids = set()
        for req_it in items:
            if not isinstance(req_it, dict) or req_it.get("id") is None:
                continue
            try:
                iid = int(req_it["id"])
            except (TypeError, ValueError):
                continue
            if iid in seen_ids:
                continue
            seen_ids.add(iid)
            raw_items.append({
                "id": iid,
                "name": str(req_it.get("name") or f"炫彩 {iid}"),
                "championName": str(req_it.get("championName") or ""),
                "baseSkinName": str(req_it.get("baseSkinName") or ""),
            })
        if not raw_items:
            return {"ok": False, "error": "待购清单为空"}

        with self._lock:
            if self._state["running"]:
                return {"ok": False, "error": "已有购买任务正在执行"}
            self._stop_event.clear()
            self._state = {
                "running": True,
                "stopped": False,
                "phase": "verifying",
                "total": len(raw_items),
                "completed": 0,
                "succeeded": 0,
                "failed": 0,
                "skipped": 0,
                "balance": 0,
                "current": None,
                "results": [],
                "error": "",
            }

        def _worker():
            try:
                # 实时前置校验放在后台线程执行，避免阻塞前端点击「立即购买」
                ok_w, wallet_raw, code_w, err_w = _lcu_req(
                    core, "/lol-inventory/v1/wallet?currencyTypes=" + quote('["IP","RP"]'), timeout=8.0
                )
                if err_w or not ok_w:
                    with self._lock:
                        self._state["error"] = err_w or f"读取钱包余额失败 (HTTP {code_w})"
                    return
                balance = _parse_wallet(wallet_raw)["blueEssence"]

                ok_cat, catalog, code_cat, err_cat = _lcu_req(core, "/lol-store/v1/catalog", timeout=20.0)
                if err_cat or not ok_cat or not isinstance(catalog, list):
                    with self._lock:
                        self._state["error"] = err_cat or f"读取商店目录失败 (HTTP {code_cat})"
                    return

                owned_skins, owned_champs, err_own = _fetch_owned_sets(core)
                if err_own:
                    with self._lock:
                        self._state["error"] = err_own
                    return

                cat_by_id = {}
                for it in catalog:
                    if (
                        isinstance(it, dict)
                        and it.get("inventoryType") == "CHAMPION_SKIN"
                        and it.get("subInventoryType") == "RECOLOR"
                        and it.get("active", True)
                        and it.get("itemId") is not None
                    ):
                        cat_by_id[int(it["itemId"])] = it

                verified_queue = []
                pre_skipped = []
                for req_it in raw_items:
                    iid = req_it["id"]
                    name = req_it["name"]
                    cat_it = cat_by_id.get(iid)
                    if not cat_it:
                        pre_skipped.append({"id": iid, "name": name, "status": "skipped", "detail": "商店目录中未找到该炫彩"})
                        continue
                    ip_p, _ = _extract_prices(cat_it)
                    if ip_p is None or ip_p <= 0:
                        pre_skipped.append({"id": iid, "name": name, "status": "skipped", "detail": "非蓝色精粹标价，已拦截"})
                        continue
                    if iid in owned_skins:
                        pre_skipped.append({"id": iid, "name": name, "status": "skipped", "detail": "已拥有该炫彩"})
                        continue
                    req_champ, req_base = _extract_reqs(cat_it)
                    if (req_champ is not None and req_champ not in owned_champs) or (
                        req_base is not None and req_base not in owned_skins
                    ):
                        pre_skipped.append({"id": iid, "name": name, "status": "skipped", "detail": "未拥有对应英雄或原皮肤"})
                        continue
                    zh_name = str(((cat_it.get("localizations") or {}).get("zh_CN") or {}).get("name") or name)
                    verified_queue.append({
                        "id": iid,
                        "price": ip_p,
                        "name": zh_name,
                        "championName": req_it["championName"],
                        "baseSkinName": req_it["baseSkinName"],
                    })

                with self._lock:
                    self._state["phase"] = "purchasing" if verified_queue else "done"
                    self._state["balance"] = balance
                    self._state["total"] = len(verified_queue) + len(pre_skipped)
                    self._state["completed"] = len(pre_skipped)
                    self._state["skipped"] = len(pre_skipped)
                    self._state["results"] = list(pre_skipped)

                if not verified_queue:
                    return

                cur_balance = balance
                for idx, item in enumerate(verified_queue, 1):
                    if self._stop_event.is_set():
                        with self._lock:
                            self._state["stopped"] = True
                            self._state["current"] = None
                        break

                    if cur_balance < item["price"]:
                        rem = verified_queue[idx - 1:]
                        with self._lock:
                            for r_it in rem:
                                self._state["results"].append({
                                    "id": r_it["id"],
                                    "name": r_it["name"],
                                    "price": r_it["price"],
                                    "status": "skipped",
                                    "detail": f"蓝精粹余额不足 ({cur_balance:,} < {r_it['price']:,})",
                                })
                                self._state["completed"] += 1
                                self._state["skipped"] += 1
                            self._state["current"] = None
                        break

                    with self._lock:
                        self._state["current"] = {
                            "id": item["id"],
                            "name": item["name"],
                            "price": item["price"],
                        }

                    payload = {
                        "items": [{
                            "itemKey": {"inventoryType": "CHAMPION_SKIN", "itemId": item["id"]},
                            "purchaseCurrencyInfo": {
                                "currencyType": "IP",
                                "price": item["price"],
                                "purchasable": True,
                            },
                            "quantity": 1,
                            "source": "cdp",
                        }]
                    }
                    ok_p, resp_p, code_p, err_p = _lcu_req(
                        core, "/lol-purchase-widget/v2/purchaseItems", method="POST", body=payload, timeout=15.0
                    )
                    txs = resp_p.get("transactions") if isinstance(resp_p, dict) else None
                    is_ok = bool(ok_p and code_p == 200 and txs)

                    if is_ok:
                        cur_balance = max(0, cur_balance - item["price"])
                        detail = "购买成功"
                        status_tag = "ok"
                    else:
                        detail = err_p or f"HTTP {code_p} {str(resp_p or '')[:160]}"
                        status_tag = "fail"

                    log_entry = {
                        "ts": int(time.time()),
                        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "id": item["id"],
                        "name": item["name"],
                        "championName": item["championName"],
                        "baseSkinName": item["baseSkinName"],
                        "price": item["price"],
                        "status": status_tag,
                        "balanceAfter": cur_balance,
                        "detail": detail,
                    }
                    self._append_log(log_entry)

                    with self._lock:
                        self._state["balance"] = cur_balance
                        self._state["completed"] += 1
                        if is_ok:
                            self._state["succeeded"] += 1
                        else:
                            self._state["failed"] += 1
                        self._state["results"].append({
                            "id": item["id"],
                            "name": item["name"],
                            "price": item["price"],
                            "status": status_tag,
                            "detail": detail,
                        })

                    if idx % 10 == 0 and idx < len(verified_queue):
                        ok_w2, w2, _c2, _e2 = _lcu_req(
                            core, "/lol-inventory/v1/wallet?currencyTypes=" + quote('["IP","RP"]'), timeout=6.0
                        )
                        if ok_w2 and isinstance(w2, dict):
                            cur_balance = _parse_wallet(w2)["blueEssence"]
                            with self._lock:
                                self._state["balance"] = cur_balance

                    if idx < len(verified_queue) and max_interval > 0:
                        wait_s = random.uniform(max(0.0, min_interval), max(min_interval, max_interval))
                        if self._stop_event.wait(wait_s):
                            with self._lock:
                                self._state["stopped"] = True
                                self._state["current"] = None
                            break
            except Exception as e:
                with self._lock:
                    self._state["error"] = str(e)
            finally:
                invalidate_scan_cache()
                with self._lock:
                    self._state["running"] = False
                    self._state["phase"] = "done"
                    self._state["current"] = None

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()
        return {"ok": True, "status": self.status()}


PURCHASE_MGR = ChromaPurchaseManager()


def start_purchase(core, items, min_interval=0.8, max_interval=1.5):
    return PURCHASE_MGR.start(core, items, min_interval=min_interval, max_interval=max_interval)


def stop_purchase():
    return PURCHASE_MGR.stop()


def purchase_status():
    return PURCHASE_MGR.status()


def purchase_history(limit=50):
    return PURCHASE_MGR.history(limit=limit)
