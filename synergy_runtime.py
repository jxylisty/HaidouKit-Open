#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
synergy_runtime.py —— 预处理海克斯/装备协同数据与实时胜率的运行时桥梁

职责：
1. 懒加载并按 mtime 缓存 assets/synergy_data/{heroes_synergy.json, augments_summary.json}
2. enrich_augment_ranks(): 为局内/选卡推荐补充已选海克斯协同加权、原因标签、联动装备、高分标记
3. build_item_set_blocks(): 为 LCU 一键写入商店构建「核心三件套 + 高胜率单件 + 海克斯联动装」分组方案
4. build_tab_hud_payload(): 聚合 2999 实时胜率、8 投提示与剔除已买装备后的动态出装建议
"""
import json
import os
import threading

import live_winrate

try:
    import paths as _paths
except ImportError:
    _paths = None

_LOCK = threading.Lock()
_CACHE = {}


def _default_data_dir():
    if _paths is not None and hasattr(_paths, "ASSETS_DIR"):
        return os.path.join(_paths.ASSETS_DIR, "synergy_data")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "synergy_data")


def _read_json_if_exists(path):
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_synergy_data(data_dir=None):
    """读取并按 mtime 缓存 heroes_synergy.json 与 augments_summary.json。"""
    ddir = os.path.abspath(data_dir or _default_data_dir())
    h_path = os.path.join(ddir, "heroes_synergy.json")
    a_path = os.path.join(ddir, "augments_summary.json")
    try:
        hm = os.path.getmtime(h_path) if os.path.isfile(h_path) else None
        am = os.path.getmtime(a_path) if os.path.isfile(a_path) else None
    except OSError:
        hm = am = None

    with _LOCK:
        entry = _CACHE.get(ddir)
        if entry and entry["hm"] == hm and entry["am"] == am:
            return entry["heroes"], entry["aug_by_id"], entry["aug_name_to_id"]

    heroes_raw = _read_json_if_exists(h_path)
    heroes_map = heroes_raw if isinstance(heroes_raw, dict) else {}

    augs_raw = _read_json_if_exists(a_path)
    aug_by_id = {}
    aug_name_to_id = {}
    if isinstance(augs_raw, list):
        for row in augs_raw:
            if not isinstance(row, dict) or row.get("augmentId") is None:
                continue
            aid = str(row["augmentId"])
            aug_by_id[aid] = row
            nm = str(row.get("name") or "").strip()
            if nm:
                aug_name_to_id[nm] = aid

    with _LOCK:
        _CACHE[ddir] = {
            "hm": hm,
            "am": am,
            "heroes": heroes_map,
            "aug_by_id": aug_by_id,
            "aug_name_to_id": aug_name_to_id,
        }
    return heroes_map, aug_by_id, aug_name_to_id


def hero_synergy(champion_id, data_dir=None):
    """返回指定英雄的预处理协同数据 dict；缺失时返回 None。"""
    if champion_id is None:
        return None
    heroes_map, _, _ = load_synergy_data(data_dir=data_dir)
    return heroes_map.get(str(champion_id))


def _resolve_aug_id(token, name_to_id=None, fallback_n2i=None):
    if token is None:
        return None
    s = str(token).strip()
    if not s:
        return None
    if s.isdigit():
        return s
    if name_to_id and s in name_to_id:
        return str(name_to_id[s])
    if fallback_n2i and s in fallback_n2i:
        return str(fallback_n2i[s])
    return None


def enrich_augment_ranks(champion_id, rank_info, picked_augments=None, owned_items=None, name_to_id=None, data_dir=None):
    """
    为 rank_of 返回的 {name: dict} 补充协同加权、高分标、联动装备、已买装备反向匹配与中文协同原因。
    返回新的字典副本，不修改原始 rank_info。
    """
    if not isinstance(rank_info, dict) or not rank_info:
        return {}

    heroes_map, _aug_by_id, aug_n2i = load_synergy_data(data_dir=data_dir)
    hero = heroes_map.get(str(champion_id)) if champion_id is not None else None
    if not hero:
        return {k: dict(v) for k, v in rank_info.items()}

    aug_items_map = hero.get("augmentItems") or {}
    derived_pairs = hero.get("derivedPairs") or {}
    band_gems = {str(g.get("augmentId")): g for g in (hero.get("bandGems") or []) if g.get("augmentId") is not None}
    owned_set = {str(x).strip() for x in (owned_items or ()) if x is not None and str(x).strip()}

    picked_ids = []
    for p in (picked_augments or ()):
        pid = _resolve_aug_id(p, name_to_id=name_to_id, fallback_n2i=aug_n2i)
        if pid and pid not in picked_ids:
            picked_ids.append(pid)

    out = {}
    for nm, orig in rank_info.items():
        d = dict(orig or {})
        aid = _resolve_aug_id(d.get("augmentId") or nm, name_to_id=name_to_id, fallback_n2i=aug_n2i)
        if aid is not None:
            d["augmentId"] = int(aid) if aid.isdigit() else aid

        # 1) 联动装备（优先非低样本、正对照增益）+ 已买装备反向匹配
        matched_owned = []
        if aid and aid in aug_items_map:
            items = [it for it in aug_items_map[aid] if not it.get("lowSample")] or aug_items_map[aid]
            pos = [it for it in items if float(it.get("deltaVsControl") or 0) > 0]
            if owned_set:
                owned_hits = [
                    dict(it) for it in pos
                    if str(it.get("itemId") or "") in owned_set
                ]
                owned_hits.sort(key=lambda x: -float(x.get("deltaVsControl") or 0))
                matched_owned = owned_hits[:2]
                if matched_owned:
                    d["matchedOwnedItems"] = matched_owned
            unowned_pos = [it for it in pos if str(it.get("itemId") or "") not in owned_set]
            chosen = unowned_pos[:2] if unowned_pos else (pos[:2] if pos else items[:2])
            if chosen:
                d["synergyItems"] = [dict(it) for it in chosen]

        # 2) 高分段明显更强（前 5% vs 全体）
        if aid and aid in band_gems:
            d["isBandGem"] = True
            d["bandGap"] = band_gems[aid].get("gap")

        # 3) 已选海克斯协同加权（derivedPairs） + 已买装备反向加权
        syn_score_sum = 0.0
        reasons = []
        if aid and picked_ids:
            for pid in picked_ids:
                if pid == aid:
                    continue
                for edge in (derived_pairs.get(pid) or ()):
                    if str(edge.get("augmentId")) == aid:
                        syn_score_sum += float(edge.get("synergyScore") or 0.0)
                        for r in (edge.get("reasons") or ()):
                            if r and r not in reasons:
                                reasons.append(r)
                        break

        base_score = d.get("score")
        is_weak = base_score is not None and float(base_score) <= -0.008
        aug_boost = 0.0
        if syn_score_sum > 0:
            d["synergyReasons"] = reasons[:2]
            d["synergyKind"] = "derived"
            if not is_weak:
                aug_boost = min(0.012, 0.004 * syn_score_sum)
            d["synergyBoost"] = round(aug_boost, 4)

        item_boost = 0.0
        if matched_owned and not is_weak:
            best_delta = float(matched_owned[0].get("deltaVsControl") or 0.0)
            item_boost = min(0.015, max(0.0, best_delta * 0.35))
            d["itemSynergyBoost"] = round(item_boost, 4)

        total_boost = min(0.018, aug_boost + item_boost)
        if base_score is not None:
            d["effectiveScore"] = round(float(base_score) + total_boost, 5) if total_boost > 0 else float(base_score)

        out[nm] = d
    return out


def _dedup_item_ids(ids):
    seen = set()
    out = []
    for x in (ids or ()):
        sx = str(x or "").strip()
        if not sx or not sx.isdigit() or sx in seen:
            continue
        seen.add(sx)
        out.append(sx)
    return out


def build_item_set_blocks(champion_id, fallback_build=None, data_dir=None):
    """
    为 LCU 客户端商店生成分组装备方案 blocks：
    1. 出门 / 鞋子（来自 fallback_build）
    2. 核心三件套 #1 / #2
    3. 高胜率单件 / 命运之武器
    4. 海克斯联动装（按海克斯分组）
    若预处理数据不可用或无有效项，返回 None。
    """
    heroes_map, aug_by_id, _ = load_synergy_data(data_dir=data_dir)
    hero = heroes_map.get(str(champion_id)) if champion_id is not None else None
    if not hero:
        return None

    blocks = []

    if isinstance(fallback_build, dict):
        starter = _dedup_item_ids(fallback_build.get("starter"))
        if starter:
            blocks.append({"type": "出门装备", "items": [{"id": iid, "count": 1} for iid in starter]})
        boots = _dedup_item_ids(fallback_build.get("boots"))
        if boots:
            blocks.append({"type": "鞋子推荐", "items": [{"id": iid, "count": 1} for iid in boots]})

    for idx, b in enumerate((hero.get("topBuilds") or [])[:2], 1):
        ids = _dedup_item_ids(b.get("items"))
        if ids:
            wr_pct = round(float(b.get("winRate") or 0) * 100, 1)
            blocks.append({
                "type": f"核心三件套 #{idx} (胜率 {wr_pct}%)",
                "items": [{"id": iid, "count": 1} for iid in ids],
            })

    rec_ids = _dedup_item_ids(it.get("itemId") for it in (hero.get("recommendedItems") or [])[:8])
    if rec_ids:
        blocks.append({
            "type": "高胜率单件 / 命运之武器",
            "items": [{"id": iid, "count": 1} for iid in rec_ids],
        })

    aug_items_map = hero.get("augmentItems") or {}
    aug_blocks_added = 0
    for aid, rows in aug_items_map.items():
        pos_ids = _dedup_item_ids(
            it.get("itemId")
            for it in (rows or [])
            if not it.get("lowSample") and float(it.get("deltaVsControl") or 0) > 0
        )
        if not pos_ids:
            continue
        aname = (aug_by_id.get(str(aid)) or {}).get("name") or f"海克斯 {aid}"
        blocks.append({
            "type": f"海克斯联动 · {aname}",
            "items": [{"id": iid, "count": 1} for iid in pos_ids[:4]],
        })
        aug_blocks_added += 1
        if aug_blocks_added >= 4:
            break

    return blocks or None


def extract_my_owned_items(live_raw):
    if not isinstance(live_raw, dict):
        return set()
    active = live_raw.get("activePlayer") or {}
    akeys = {
        str(active.get(f) or "").strip().lower()
        for f in ("riotId", "summonerName", "riotIdGameName")
        if active.get(f)
    }
    for p in (live_raw.get("allPlayers") or []):
        pkeys = {
            str(p.get(f) or "").strip().lower()
            for f in ("riotId", "summonerName", "riotIdGameName")
            if p.get(f)
        }
        if akeys and (akeys & pkeys):
            return {
                str(it.get("itemID"))
                for it in (p.get("items") or [])
                if it.get("itemID") is not None
            }
    return set()


_extract_my_owned_items = extract_my_owned_items


def build_tab_hud_payload(
    champion_id,
    picked_augments=None,
    prior_winrate=0.50,
    live_raw=None,
    item_prices=None,
    data_dir=None,
):
    """组装 Tab/P 键原生连携出装 + 8 投实时胜率条的完整展示数据。"""
    heroes_map, aug_by_id, aug_n2i = load_synergy_data(data_dir=data_dir)
    hero = heroes_map.get(str(champion_id)) if champion_id is not None else None
    owned = _extract_my_owned_items(live_raw)

    picked_ids = []
    for p in (picked_augments or ()):
        pid = _resolve_aug_id(p, fallback_n2i=aug_n2i)
        if pid and pid not in picked_ids:
            picked_ids.append(pid)

    # 1) 实时胜率与 8 投判定
    live_res = None
    if live_raw:
        prices = item_prices if item_prices is not None else live_winrate.load_item_prices()
        state = live_winrate.parse_allgamedata(live_raw, item_prices=prices)
        if state:
            my_deltas = []
            # 从 augment_stats 或全局汇总中估一个轻量增量（如有）
            for pid in picked_ids:
                row = aug_by_id.get(pid)
                if row and row.get("winRateDelta") is not None:
                    my_deltas.append(float(row["winRateDelta"]))
            live_res = live_winrate.estimate_live_winrate(
                state, prior_winrate=prior_winrate, my_augment_deltas=my_deltas
            )

    # 2) 已选海克斯专属联动装（剔除已买装备）
    synergy_items = []
    shown_ids = set(owned)
    if hero:
        aug_items_map = hero.get("augmentItems") or {}
        candidates = []
        for pid in picked_ids:
            aname = (aug_by_id.get(pid) or {}).get("name") or f"海克斯{pid}"
            for it in (aug_items_map.get(pid) or []):
                iid = str(it.get("itemId") or "")
                if not iid or iid in shown_ids:
                    continue
                candidates.append({
                    "itemId": it.get("itemId"),
                    "name": it.get("name") or iid,
                    "augmentId": int(pid) if pid.isdigit() else pid,
                    "augmentName": aname,
                    "deltaVsControl": float(it.get("deltaVsControl") or 0.0),
                    "winRate": float(it.get("winRate") or 0.0),
                    "games": int(it.get("games") or 0),
                })
        candidates.sort(key=lambda x: (-x["deltaVsControl"], -x["games"]))
        for c in candidates:
            sid = str(c["itemId"])
            if sid in shown_ids:
                continue
            shown_ids.add(sid)
            synergy_items.append(c)
            if len(synergy_items) >= 3:
                break

    # 3) 核心三件套下一步缺件
    next_core = []
    if hero and hero.get("topBuilds"):
        top_b = hero["topBuilds"][0]
        names = top_b.get("names") or []
        for idx, iid in enumerate(top_b.get("items") or []):
            sid = str(iid)
            if sid in shown_ids:
                continue
            shown_ids.add(sid)
            nm = names[idx] if idx < len(names) else sid
            next_core.append({
                "itemId": iid,
                "name": nm,
                "buildWinRate": top_b.get("winRate"),
            })

    # 4) 常规高胜率单件补充
    rec_items = []
    if hero:
        for it in (hero.get("recommendedItems") or []):
            sid = str(it.get("itemId") or "")
            if not sid or sid in shown_ids:
                continue
            shown_ids.add(sid)
            rec_items.append({
                "itemId": it.get("itemId"),
                "name": it.get("name") or sid,
                "winRate": float(it.get("winRate") or 0.0),
                "deltaWinRate": float(it.get("deltaWinRate") or 0.0),
            })
            if len(rec_items) >= 4:
                break

    return {
        "championId": champion_id,
        "pickedAugments": [
            {"id": pid, "name": (aug_by_id.get(pid) or {}).get("name") or pid}
            for pid in picked_ids
        ],
        "live": live_res,
        "synergyItems": synergy_items,
        "nextCoreItems": next_core,
        "recommendedItems": rec_items,
    }
