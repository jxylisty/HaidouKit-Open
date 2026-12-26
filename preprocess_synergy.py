#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
preprocess_synergy.py —— 海克斯大乱斗公开数据预处理与协同图谱构建

数据来源：czgreat/aramhex-data（CC BY-NC 4.0，纯公开开源国服统计快照）
目的：为原生绘制（海克斯选卡协同徽章 + Tab 键连携推荐出装）准备轻量、秒读的本地 JSON。

注意：
- aramhex-data 提供的是「英雄 × 单海克斯」「海克斯 × 装备（含对照组）」「核心三件套」「推荐装备」「四档分段」。
- 它不包含双海克斯联合胜率 P(Win | A, B)。
- 因此 derivedPairs 仅基于「海克斯↔装备二部图共现」与「描述机制标签」生成【机制/出装协同分与中文原因】，
  明确标记 kind="derived"，绝不伪造实测组合胜率百分比。

用法：
    python preprocess_synergy.py
    python preprocess_synergy.py --cache-dir assets/synergy_raw --out-dir assets/synergy_data
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import re
import urllib.request
from collections import defaultdict
from datetime import datetime

ARAMHEX_URL = "https://raw.githubusercontent.com/czgreat/aramhex-data"
RARITIES = {"prismatic": "棱彩", "gold": "黄金", "silver": "白银"}
DEFAULT_RAW_FILES = (
    "heroes.json",
    "augments.json",
    "hero_augments.json",
    "hero_augment_items.json",
    "core_builds.json",
    "hero_item_recommendations.json",
    "item_metadata.json",
    "bands/top/hero_augments.json",
    "bands/top/heroes.json",
)

# 机制标签关键词（基于中文描述自动抽取，用于无联合样本时的可解释机制协同）
MECH_RULES = [
    ("heal_shield", "治疗/护盾", ("治疗", "护盾", "回复", "生命回复", "再生")),
    ("crit", "暴击体系", ("暴击", "暴击几率", "暴击伤害")),
    ("onhit", "攻击特效", ("攻击特效", "附带效果", "特效")),
    ("auto_atk", "普攻联动", ("普攻", "攻击速度", "攻速")),
    ("cc", "控制/定身", ("定身", "禁锢", "眩晕", "击飞", "嘲讽", "恐惧", "压制", "减速")),
    ("item_cd", "装备冷却", ("装备急速", "装备冷却", "主动装备")),
    ("max_hp", "生命值缩放", ("最大生命值", "额外生命值", "生命值")),
    ("burn_dot", "持续灼烧", ("灼烧", "持续伤害", "流血", "中毒", "点燃")),
    ("ability_haste", "技能急速", ("技能急速", "冷却缩减", "刷新")),
    ("move_dash", "机动/位移", ("移动速度", "移速", "冲刺", "闪现", "突进")),
    ("summon", "召唤/自动", ("召唤", "自动施放", "导弹", "蜜蜂", "炮台")),
    ("vamp_pen", "吸血/穿透", ("全能吸血", "生命偷取", "护甲穿透", "法术穿透", "穿甲")),
]

# 明确强协同的机制标签对：(tagA, tagB, 权重, 中文原因)
MECH_SYNERGIES = [
    ("heal_shield", "max_hp", 1.2, "高额生命与回复放大"),
    ("crit", "auto_atk", 1.4, "攻速放大暴击收益"),
    ("onhit", "auto_atk", 1.5, "攻速高频触发特效"),
    ("onhit", "ability_haste", 1.1, "技能与特效联动"),
    ("cc", "max_hp", 1.1, "坦度支撑持续控制"),
    ("item_cd", "max_hp", 1.2, "高频触发防御/缩放装"),
    ("item_cd", "heal_shield", 1.1, "高频触发回复/护盾装"),
    ("burn_dot", "ability_haste", 1.3, "高频续杯持续伤害"),
    ("burn_dot", "cc", 1.0, "控制延长灼烧覆盖"),
    ("vamp_pen", "crit", 1.1, "高暴击放大吸血"),
    ("vamp_pen", "onhit", 1.0, "特效流续航穿透"),
    ("move_dash", "auto_atk", 0.9, "机动性拉满输出环境"),
]


def _download(url, timeout=30):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "HaidouKit/5", "Accept-Encoding": "gzip"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return raw


def _fetch_verified(base, files, rel_name, cache_dir, expected_sha=None):
    cache_path = os.path.join(cache_dir, rel_name.replace("/", os.sep))
    if os.path.isfile(cache_path):
        with open(cache_path, "rb") as f:
            raw = f.read()
        if not expected_sha or hashlib.sha256(raw).hexdigest() == expected_sha:
            return json.loads(raw.decode("utf-8"))

    raw = _download(f"{base}/{rel_name}")
    actual_sha = hashlib.sha256(raw).hexdigest()
    if expected_sha and actual_sha != expected_sha:
        raise ValueError(f"SHA-256 校验失败: {rel_name}")
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "wb") as f:
        f.write(raw)
    return json.loads(raw.decode("utf-8"))


SLUG_MECH_RULES = [
    ("heal_shield", ("heal", "shield", "windspeaker", "warmog", "vital", "protein", "restoration", "circleofdeath")),
    ("crit", ("crit", "jeweled", "vulnerability", "critical")),
    ("onhit", ("onhit", "ethereal", "botrk", "blade", "mysticpunch")),
    ("auto_atk", ("attack", "attackspeed", "dualwield", "tapdancer", "deft", "typhoon", "symphony")),
    ("cc", ("stun", "root", "slow", "cc", "immob", "courage", "slap")),
    ("item_cd", ("item", "apex", "inventor")),
    ("max_hp", ("health", "goliath", "heartsteel", "tank", "colossus", "giant")),
    ("burn_dot", ("burn", "infernal", "dot", "bleed", "ignite", "firebrand")),
    ("ability_haste", ("haste", "eureka", "bread", "recursion", "ability", "archmage")),
    ("move_dash", ("dash", "flash", "speed", "move", "fleet", "escape")),
    ("summon", ("missile", "bee", "turret", "summon", "auto", "dive")),
    ("vamp_pen", ("vamp", "lifesteal", "pen", "lethality")),
]

DISPLAY_TAG_FALLBACK = {
    "kResilience": "max_hp",
    "kSpeed": "move_dash",
    "kAlly": "heal_shield",
}


def _load_cached_json(url, cache_path, timeout=25):
    if os.path.isfile(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    try:
        raw = _download(url, timeout=timeout)
        data = json.loads(raw.decode("utf-8"))
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "wb") as f:
            f.write(raw)
        return data
    except Exception:
        return None


def _load_descriptions(cache_dir):
    """从 CommunityDragon 公开源拉取并缓存海克斯中文描述 + cherry-augments slug/displayTags。"""
    arena_data = _load_cached_json(
        "https://raw.communitydragon.org/latest/cdragon/arena/zh_cn.json",
        os.path.join(cache_dir, "cdragon_arena_zh_cn.json"),
    ) or {}
    cherry_data = _load_cached_json(
        "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/zh_cn/v1/cherry-augments.json",
        os.path.join(cache_dir, "cdragon_cherry_augments_zh_cn.json"),
    ) or []

    by_id = {}
    by_name = {}
    for entry in (arena_data.get("augments") or []):
        if not isinstance(entry, dict):
            continue
        txt = re.sub(r"<[^>]+>", "", str(entry.get("desc") or ""))
        txt = re.sub(r"@[^@]+@", "", txt).strip()
        if not txt:
            continue
        if entry.get("id") is not None:
            by_id[str(entry["id"])] = txt
        nm = str(entry.get("name") or "").strip()
        if nm:
            by_name[nm] = txt

    cherry_by_id = {}
    cherry_by_name = {}
    for entry in cherry_data:
        if not isinstance(entry, dict):
            continue
        meta = {
            "slug": str(entry.get("augmentNameId") or "").strip().lower(),
            "displayTags": list(entry.get("augmentDisplayTags") or []),
        }
        if entry.get("id") is not None:
            cherry_by_id[str(entry["id"])] = meta
        nm = str(entry.get("nameTRA") or entry.get("simpleNameTRA") or "").strip()
        if nm:
            cherry_by_name[nm] = meta

    return by_id, by_name, cherry_by_id, cherry_by_name


def _extract_tags(name, desc, slug="", display_tags=None):
    blob = f"{name} {desc}"
    slug_low = str(slug or "").lower()
    tags = []
    seen = set()
    for key, _label, kws in MECH_RULES:
        if any(kw in blob for kw in kws):
            tags.append(key)
            seen.add(key)
    if slug_low:
        for key, kws in SLUG_MECH_RULES:
            if key not in seen and any(kw in slug_low for kw in kws):
                tags.append(key)
                seen.add(key)
    if not tags and display_tags:
        for dt in display_tags:
            fb = DISPLAY_TAG_FALLBACK.get(dt)
            if fb and fb not in seen:
                tags.append(fb)
                seen.add(fb)
    return tags


def _tag_label(key):
    for k, label, _ in MECH_RULES:
        if k == key:
            return label
    return key


def _smooth_delta(delta, games, k=300.0):
    return delta * games / (games + k) if games > 0 else 0.0


def _build_augment_items(hero_aug_items, item_meta, hero_baseline):
    out = {}
    for aid, entry in (hero_aug_items or {}).items():
        if not isinstance(entry, dict):
            continue
        base_info = entry.get("baseline") or {}
        bg = int(base_info.get("games") or 0)
        bw = int(base_info.get("wins") or 0)
        aug_wr = (bw / bg) if bg > 0 else hero_baseline
        rows = []
        for it in (entry.get("items") or []):
            if not isinstance(it, dict):
                continue
            iid = str(it.get("item") or "").strip()
            ig = int(it.get("games") or 0)
            iw = int(it.get("wins") or 0)
            if not iid or ig <= 0 or not (0 <= iw <= ig):
                continue
            wr = iw / ig
            ctrl = it.get("control") or {}
            cg = int(ctrl.get("games") or 0)
            cw = int(ctrl.get("wins") or 0)
            ctrl_wr = (cw / cg) if cg > 0 and 0 <= cw <= cg else None
            delta_vs_aug = wr - aug_wr
            delta_vs_ctrl = (wr - ctrl_wr) if ctrl_wr is not None else delta_vs_aug
            meta = item_meta.get(iid) or {}
            rows.append({
                "itemId": int(iid) if iid.isdigit() else iid,
                "name": str(it.get("name") or meta.get("name") or iid),
                "games": ig,
                "winRate": round(wr, 4),
                "deltaVsAug": round(delta_vs_aug, 4),
                "deltaVsControl": round(delta_vs_ctrl, 4),
                "lowSample": bool(it.get("low_sample")),
                "score": round(_smooth_delta(delta_vs_ctrl, ig), 5),
            })
        if rows:
            rows.sort(key=lambda r: (-r["score"], -r["games"]))
            out[str(aid)] = rows[:6]
    return out


def _build_recommended_items(rec_items, item_meta, hero_baseline):
    rows = []
    for iid, st in (rec_items or {}).items():
        if not isinstance(st, dict):
            continue
        ig = int(st.get("games") or 0)
        if ig <= 0 or st.get("low_sample"):
            continue
        wr = float(st.get("win_rate") or 0.0)
        delta = wr - hero_baseline
        meta = item_meta.get(str(iid)) or {}
        rows.append({
            "itemId": int(iid) if str(iid).isdigit() else iid,
            "name": str(meta.get("name") or iid),
            "total": int(meta.get("total") or 0),
            "games": ig,
            "winRate": round(wr, 4),
            "deltaWinRate": round(delta, 4),
            "score": round(_smooth_delta(delta, ig, k=500.0), 5),
        })
    rows.sort(key=lambda r: (-r["score"], -r["games"]))
    return rows[:12]


def _build_core_builds(builds, item_meta):
    out = []
    for b in (builds or []):
        if not isinstance(b, dict):
            continue
        items = [str(x) for x in (b.get("items") or [])]
        bg = int(b.get("games") or 0)
        if not items or bg < 50:
            continue
        out.append({
            "items": [int(x) if x.isdigit() else x for x in items],
            "names": [str((item_meta.get(x) or {}).get("name") or x) for x in items],
            "ordered": bool(b.get("ordered")),
            "games": bg,
            "winRate": round(float(b.get("win") or 0.0), 4),
            "pickRate": round(float(b.get("pick") or 0.0), 4),
        })
    out.sort(key=lambda r: (-r["winRate"], -r["games"]))
    return out[:4]


def _derive_pairs(hero_aug_rows, aug_items, aug_tags, hero_baseline):
    """
    基于两路公开信号估算海克斯协同搭配（非实测 P(Win|A,B)）：
    1. 装备二部图共现（共享同一件高协同装备）
    2. 机制标签图谱（同机制强化 / 互补机制强边）
    """
    viable = []
    for aid, row in hero_aug_rows.items():
        if row.get("low_sample"):
            continue
        g = int(row.get("games") or 0)
        w = int(row.get("wins") or 0)
        if g < 500:
            continue
        wr = w / g
        viable.append((str(aid), wr, wr - hero_baseline, g))

    # 建立每个海克斯的正协同装备向量 {itemId: weight}
    item_vecs = {}
    for aid, items in aug_items.items():
        vec = {}
        for it in items:
            if it["deltaVsControl"] > 0.005 and not it["lowSample"]:
                vec[str(it["itemId"])] = min(0.08, it["deltaVsControl"]) * math.log1p(it["games"])
        if vec:
            item_vecs[str(aid)] = vec

    # 计算两两协同
    adj = defaultdict(list)
    pair_lookup = {}
    for i in range(len(viable)):
        a, wr_a, d_a, _ = viable[i]
        ta = set(aug_tags.get(a) or ())
        va = item_vecs.get(a) or {}
        for j in range(i + 1, len(viable)):
            b, wr_b, d_b, _ = viable[j]
            tb = set(aug_tags.get(b) or ())
            vb = item_vecs.get(b) or {}

            reasons = []
            syn_score = 0.0

            # 1) 共享协同装备（二部图）
            shared_items = set(va) & set(vb)
            if shared_items:
                item_sim = sum(min(va[k], vb[k]) for k in shared_items)
                syn_score += min(2.0, item_sim * 2.5)
                reasons.append(f"同出装体系({len(shared_items)}件)")

            # 2) 机制标签共鸣
            shared_tags = ta & tb
            if shared_tags:
                syn_score += min(1.5, 0.7 * len(shared_tags))
                reasons.append("同机制:" + _tag_label(sorted(shared_tags)[0]))

            # 3) 机制互补强边
            for t1, t2, wt, label in MECH_SYNERGIES:
                if (t1 in ta and t2 in tb) or (t2 in ta and t1 in tb):
                    syn_score += wt
                    reasons.append(label)
                    break

            if syn_score < 0.8 or not reasons:
                continue

            # 综合推荐分 = 协同强度 + 双方平滑单卡强度
            total_score = round(syn_score + 6.0 * (d_a + d_b), 3)
            rec = {
                "score": total_score,
                "synergyScore": round(syn_score, 3),
                "reasons": reasons[:2],
                "kind": "derived",
            }
            adj[a].append((b, rec))
            adj[b].append((a, rec))
            pair_lookup[(a, b)] = rec

    out = {}
    for aid, nbrs in adj.items():
        nbrs.sort(key=lambda x: (-x[1]["score"], -x[1]["synergyScore"]))
        out[aid] = [
            {"augmentId": int(bid) if bid.isdigit() else bid, **info}
            for bid, info in nbrs[:5]
        ]
    return out, len(pair_lookup)


def run(cache_dir, out_dir):
    print("[1/4] 拉取 aramhex-data 最新清单...")
    manifest = json.loads(_download(f"{ARAMHEX_URL}/main/latest.json").decode("utf-8"))
    seq = int(manifest["seq"])
    patch = manifest["patch"]
    directory = manifest["path"]
    snapshot = manifest["snapshot_at"]
    files = manifest["files"]
    base = f"{ARAMHEX_URL}/data-v{seq}/{directory}"
    print(f"      seq={seq}, patch={patch}, snapshot={snapshot}")

    print("[2/4] 下载并 SHA-256 校验原始表...")
    raw = {}
    for name in DEFAULT_RAW_FILES:
        if name not in files:
            print(f"      [跳过] 清单中不存在 {name}")
            continue
        raw[name] = _fetch_verified(
            base, files, name,
            cache_dir=os.path.join(cache_dir, f"v{seq}"),
            expected_sha=files[name]["sha256"],
        )

    heroes = raw["heroes.json"]
    augments = raw["augments.json"]
    hero_augs = raw["hero_augments.json"]
    hero_aug_items = raw.get("hero_augment_items.json") or {}
    core_builds = raw.get("core_builds.json") or {}
    rec_items_all = raw.get("hero_item_recommendations.json") or {}
    item_meta = raw.get("item_metadata.json") or {}
    top_hero_augs = raw.get("bands/top/hero_augments.json") or {}
    top_heroes = raw.get("bands/top/heroes.json") or {}

    print("[3/4] 构建海克斯机制标签、连携出装表与隐含协同图谱...")
    desc_by_id, desc_by_name, cherry_by_id, cherry_by_name = _load_descriptions(cache_dir)
    aug_tags = {}
    matched_desc = 0
    tagged_count = 0
    for aid, info in augments.items():
        name = str(info.get("name_zh") or info.get("name") or "").strip()
        desc = desc_by_id.get(str(aid)) or desc_by_name.get(name) or str(info.get("description") or "")
        if desc:
            matched_desc += 1
        cmeta = cherry_by_id.get(str(aid)) or cherry_by_name.get(name) or {}
        tags = _extract_tags(
            name, desc,
            slug=cmeta.get("slug") or "",
            display_tags=cmeta.get("displayTags"),
        )
        if tags:
            tagged_count += 1
        aug_tags[str(aid)] = tags

    # 聚合跨英雄海克斯总表
    aug_agg = defaultdict(lambda: {"games": 0, "wins": 0, "weighted_delta": 0.0, "heroes": []})
    heroes_out = {}
    total_aug_item_links = 0
    total_derived_pairs = 0

    for cid, rows in hero_augs.items():
        h = heroes.get(cid)
        if not h:
            continue
        hg = int(h.get("games") or 0)
        hw = int(h.get("wins") or 0)
        if hg <= 0:
            continue
        baseline = hw / hg

        # 跨英雄汇总
        for aid, st in rows.items():
            g = int(st.get("games") or 0)
            w = int(st.get("wins") or 0)
            if g <= 0:
                continue
            wr = w / g
            delta = wr - baseline
            a = aug_agg[str(aid)]
            a["games"] += g
            a["wins"] += w
            a["weighted_delta"] += delta * g
            if not st.get("low_sample") and g >= 3000:
                a["heroes"].append({
                    "championId": int(cid) if cid.isdigit() else cid,
                    "games": g,
                    "winRate": round(wr, 4),
                    "delta": round(delta, 4),
                })

        # 单英雄：海克斯 × 装备连携
        aug_items = _build_augment_items(hero_aug_items.get(cid), item_meta, baseline)
        total_aug_item_links += sum(len(v) for v in aug_items.values())

        # 单英雄：推荐装备 & 三件套
        rec_items = _build_recommended_items(rec_items_all.get(cid), item_meta, baseline)
        c_builds = _build_core_builds(core_builds.get(cid), item_meta)

        # 单英雄：高分段（前 5%）相对全体增益明显的海克斯
        band_gems = []
        th = top_heroes.get(cid)
        trows = top_hero_augs.get(cid) or {}
        if th and int(th.get("games") or 0) > 0:
            t_base = int(th["wins"]) / int(th["games"])
            for aid, tst in trows.items():
                tg = int(tst.get("games") or 0)
                if tg < 500 or tst.get("low_sample"):
                    continue
                ast = rows.get(aid)
                if not ast or int(ast.get("games") or 0) < 1000:
                    continue
                t_delta = (int(tst["wins"]) / tg) - t_base
                a_delta = (int(ast["wins"]) / int(ast["games"])) - baseline
                gap = t_delta - a_delta
                if gap >= 0.015:
                    band_gems.append({
                        "augmentId": int(aid) if str(aid).isdigit() else aid,
                        "topDelta": round(t_delta, 4),
                        "allDelta": round(a_delta, 4),
                        "gap": round(gap, 4),
                        "topGames": tg,
                    })
            band_gems.sort(key=lambda x: (-x["gap"], -x["topGames"]))
            band_gems = band_gems[:6]

        # 单英雄：隐含协同图谱（明确标注 kind="derived"）
        derived_pairs, n_pairs = _derive_pairs(rows, aug_items, aug_tags, baseline)
        total_derived_pairs += n_pairs

        heroes_out[str(cid)] = {
            "championId": int(cid) if cid.isdigit() else cid,
            "games": hg,
            "baselineWinRate": round(baseline, 4),
            "topBuilds": c_builds,
            "recommendedItems": rec_items,
            "augmentItems": aug_items,
            "bandGems": band_gems,
            "derivedPairs": derived_pairs,
        }

    # 生成全局海克斯汇总
    augments_summary = []
    for aid, info in augments.items():
        a = aug_agg.get(str(aid))
        if not a or a["games"] <= 0:
            continue
        rarity_en = str(info.get("rarity") or "")
        hs = sorted(a["heroes"], key=lambda x: -x["delta"])
        augments_summary.append({
            "augmentId": int(aid) if str(aid).isdigit() else aid,
            "name": str(info.get("name_zh") or info.get("name") or aid),
            "rarity": RARITIES.get(rarity_en, rarity_en),
            "tags": aug_tags.get(str(aid)) or [],
            "tagLabels": [_tag_label(t) for t in (aug_tags.get(str(aid)) or [])],
            "games": a["games"],
            "winRate": round(a["wins"] / a["games"], 4),
            "winRateDelta": round(a["weighted_delta"] / a["games"], 4),
            "heroCount": len(hs),
            "bestHeroes": hs[:3],
            "worstHeroes": hs[-3:][::-1] if len(hs) >= 3 else [],
        })
    augments_summary.sort(key=lambda x: (-x["winRateDelta"], -x["games"]))

    print("[4/4] 写入预处理产物...")
    os.makedirs(out_dir, exist_ok=True)
    out_manifest = {
        "source": "czgreat/aramhex-data",
        "license": "CC BY-NC 4.0",
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "seq": seq,
        "patch": patch,
        "snapshotAt": snapshot,
        "heroCount": len(heroes_out),
        "augmentCount": len(augments_summary),
        "augmentItemLinks": total_aug_item_links,
        "derivedPairEdges": total_derived_pairs,
        "descriptionsLoaded": matched_desc,
        "taggedAugmentCount": tagged_count,
        "notes": "derivedPairs 由装备共现与描述机制标签计算，非实测联合胜率 P(Win|A,B)",
    }
    for fn, payload in (
        ("manifest.json", out_manifest),
        ("augments_summary.json", augments_summary),
        ("heroes_synergy.json", heroes_out),
    ):
        fp = os.path.join(out_dir, fn)
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        print(f"      -> {fp} ({os.path.getsize(fp):,} bytes)")

    print("\n完成！摘要：")
    print(json.dumps(out_manifest, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser(description="海克斯大乱斗公开数据预处理与协同图谱构建")
    p.add_argument("--cache-dir", default="assets/synergy_raw", help="原始数据缓存目录")
    p.add_argument("--out-dir", default="assets/synergy_data", help="预处理产物输出目录")
    args = p.parse_args()
    run(args.cache_dir, args.out_dir)


if __name__ == "__main__":
    main()
