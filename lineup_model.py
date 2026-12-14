#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lineup_model.py —— 本地 5v5 海斗阵容胜率预测引擎（100% 公开数据源，零私有依赖）

数据来源：
1. assets/augment_stats/aramhex.json（AramHex 公开英雄基准胜率与版本）
2. assets/champions.json（Riot DataDragon 英雄定位标签、攻防属性与基础面板）
"""
import json
import math
import os
import threading

try:
    import paths as _paths
except ImportError:
    _paths = None

HERE = os.path.dirname(os.path.abspath(__file__))

_DEFAULT_HERO = {
    "id": 0,
    "name": "未知英雄",
    "winRate": 0.50,
    "roles": [],
    "physical": 0.5,
    "magic": 0.5,
    "frontline": 0.0,
    "isCarry": False,
    "isSustain": False,
    "isLowDmgSupport": False,
}


def _logit(p):
    p = max(0.30, min(0.70, float(p)))
    return math.log(p / (1.0 - p))


def _sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def _read_json(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _valid_wr(val):
    try:
        v = float(val)
        if 0.05 <= v <= 0.95:
            return v
    except (TypeError, ValueError):
        pass
    return None


def _derive_traits(roles, info, stats):
    role_set = set(roles or [])
    atk = float((info or {}).get("attack") or 5.0)
    mag = float((info or {}).get("magic") or 5.0)
    defense = float((info or {}).get("defense") or 4.0)
    rng = float((stats or {}).get("attackrange") or 300.0)

    # 物理 / 魔法倾向权重
    p_score = atk + (2.0 if ("marksman" in role_set and mag <= atk) else 0.0) + (1.5 if ("assassin" in role_set and mag < atk) else 0.0)
    m_score = mag + (2.0 if ("mage" in role_set and atk < mag) else 0.0)
    tot = max(1.0, p_score + m_score)
    phys = p_score / tot
    magic = m_score / tot

    # 前排权重
    if "tank" in role_set or defense >= 7.0:
        frontline = 1.0
    elif "fighter" in role_set and (defense >= 5.0 or rng <= 250.0):
        frontline = 0.6
    else:
        frontline = 0.0

    is_carry = bool("marksman" in role_set or "mage" in role_set or atk >= 7.0 or mag >= 7.0)
    is_sustain = bool("support" in role_set)
    is_low_dmg_support = bool("support" in role_set and "mage" not in role_set and atk <= 3.0 and mag <= 6.0)

    return {
        "physical": phys,
        "magic": magic,
        "frontline": frontline,
        "isCarry": is_carry,
        "isSustain": is_sustain,
        "isLowDmgSupport": is_low_dmg_support,
    }


class LineupModel:
    """线程安全的本地 5v5 阵容胜率预测器。"""

    def __init__(self, root_dir=None):
        self.root = root_dir or (_paths.APP_ROOT if _paths is not None else HERE)
        self._lock = threading.Lock()
        self._loaded = False
        self._aramhex_mtime = None
        self.patch = "?"
        self.heroes = {}
        self.mean_logit = 0.0

    def _assets_path(self, *parts):
        if _paths is not None and self.root == _paths.APP_ROOT:
            return os.path.join(_paths.ASSETS_DIR, *parts)
        return os.path.join(self.root, "assets", *parts)

    def _aramhex_path(self):
        return self._assets_path("augment_stats", "aramhex.json")

    def _needs_reload(self):
        if not self._loaded:
            return True
        ap = self._aramhex_path()
        try:
            mt = os.path.getmtime(ap) if os.path.exists(ap) else None
        except OSError:
            mt = None
        return mt != self._aramhex_mtime

    def ensure_loaded(self):
        with self._lock:
            if not self._needs_reload():
                return self
            self._load_locked()
            return self

    def _load_locked(self):
        ap = self._aramhex_path()
        try:
            self._aramhex_mtime = os.path.getmtime(ap) if os.path.exists(ap) else None
        except OSError:
            self._aramhex_mtime = None

        heroes = {}
        patch = "?"

        def ensure_hero(cid):
            if cid not in heroes:
                heroes[cid] = dict(_DEFAULT_HERO, id=cid, name=str(cid), winRate=None, roles=[])
            return heroes[cid]

        # 1) AramHex 公开分英雄基准胜率
        ah_raw = _read_json(ap)
        if isinstance(ah_raw, dict):
            ah_data = ah_raw.get("data") if isinstance(ah_raw.get("data"), dict) else ah_raw
            if ah_data.get("patch"):
                patch = str(ah_data["patch"])
            for k, h in (ah_data.get("heroes") or {}).items():
                try:
                    cid = int(k)
                except (TypeError, ValueError):
                    continue
                if not (1 <= cid <= 999) or not isinstance(h, dict):
                    continue
                wr = None
                for rows in (h.get("byTierFull") or {}).values():
                    if not isinstance(rows, list):
                        continue
                    for r in rows:
                        if isinstance(r, dict):
                            wr = _valid_wr(r.get("baselineWinRate"))
                            if wr is not None:
                                break
                    if wr is not None:
                        break
                if wr is not None:
                    ensure_hero(cid)["winRate"] = wr

        # 2) DataDragon 版本元信息
        dd_meta = _read_json(self._assets_path("ddragon_meta.json"))
        if patch == "?" and isinstance(dd_meta, dict) and dd_meta.get("patch"):
            patch = str(dd_meta["patch"])

        # 3) DataDragon 英雄目录（roles + info + stats + 兜底 win_rate）
        ch_raw = _read_json(self._assets_path("champions.json"))
        if isinstance(ch_raw, list):
            for c in ch_raw:
                if not isinstance(c, dict):
                    continue
                try:
                    cid = int(c.get("id") or 0)
                except (TypeError, ValueError):
                    continue
                if not (1 <= cid <= 999):
                    continue
                entry = ensure_hero(cid)
                if c.get("name"):
                    entry["name"] = str(c["name"])
                roles = [str(r).lower() for r in (c.get("roles") or []) if r]
                entry["roles"] = roles
                entry.update(_derive_traits(roles, c.get("info") or {}, c.get("stats") or {}))
                if entry["winRate"] is None:
                    wr = _valid_wr(c.get("win_rate"))
                    if wr is not None:
                        entry["winRate"] = wr

        logits = []
        for entry in heroes.values():
            if entry["winRate"] is None:
                entry["winRate"] = 0.50
            else:
                logits.append(_logit(entry["winRate"]))

        self.heroes = heroes
        self.patch = patch
        self.mean_logit = (sum(logits) / len(logits)) if logits else 0.0
        self._loaded = True

    def _hero(self, cid):
        return self.heroes.get(int(cid)) or _DEFAULT_HERO

    def _team_profile(self, ids):
        wrs = []
        phys_w = 0.0
        mag_w = 0.0
        tot_w = 0.0
        frontline = 0.0
        carries = 0
        sustain = 0
        low_dmg_supports = 0

        for cid in ids:
            h = self._hero(cid)
            wrs.append(h["winRate"])
            weight = 1.25 if h["isCarry"] else (0.75 if h["isLowDmgSupport"] else 1.0)
            phys_w += weight * h["physical"]
            mag_w += weight * h["magic"]
            tot_w += weight * max(0.01, h["physical"] + h["magic"])
            frontline += h["frontline"]
            if h["isCarry"]:
                carries += 1
            if h["isSustain"]:
                sustain += 1
            if h["isLowDmgSupport"]:
                low_dmg_supports += 1

        phys_share = (phys_w / tot_w) if tot_w > 0 else 0.5
        mag_share = (mag_w / tot_w) if tot_w > 0 else 0.5
        avg_wr = sum(wrs) / len(wrs) if wrs else 0.5

        return {
            "avgWinRate": round(avg_wr * 100.0, 1),
            "physShare": round(phys_share, 3),
            "magicShare": round(mag_share, 3),
            "frontline": round(frontline, 2),
            "carries": carries,
            "sustain": sustain,
            "lowDmgSupports": low_dmg_supports,
        }

    @staticmethod
    def _structure_score(team, opp):
        score = 0.0
        items = []

        phys = team["physShare"]
        mag = team["magicShare"]
        if phys >= 0.78:
            score -= 0.14
            items.append(("全物理伤害", -0.14))
        elif mag >= 0.78:
            score -= 0.14
            items.append(("全魔法伤害", -0.14))
        elif phys >= 0.70 or mag >= 0.70:
            score -= 0.05
            items.append(("伤害偏单一", -0.05))
        elif phys >= 0.30 and mag >= 0.30:
            score += 0.04
            items.append(("混合伤害均衡", 0.04))

        fl = team["frontline"]
        carries = team["carries"]
        if fl < 0.5:
            score -= 0.14
            items.append(("缺少前排", -0.14))
        elif 0.8 <= fl <= 2.6:
            score += 0.05
            items.append(("前排结构合理", 0.05))
        elif fl >= 4.0 and carries <= 1:
            score -= 0.08
            items.append(("前排过多缺输出", -0.08))

        if carries == 0:
            score -= 0.12
            items.append(("缺少核心输出", -0.12))

        if 1 <= team["sustain"] <= 2:
            score += 0.04
            items.append(("具备回复/保护", 0.04))

        if team["lowDmgSupports"] >= 3:
            score -= 0.10
            items.append(("纯辅助过多缺伤害", -0.10))

        if opp["physShare"] >= 0.76 and fl >= 1.5:
            score += 0.08
            items.append(("前排克制全物理", 0.08))
        if opp["magicShare"] >= 0.76 and fl >= 1.5:
            score += 0.08
            items.append(("前排克制全法伤", 0.08))

        return score, items

    @staticmethod
    def _build_factors(ally_items, enemy_items):
        ally_map = {lbl: val for lbl, val in ally_items}
        enemy_map = {lbl: val for lbl, val in enemy_items}

        factors = []
        for lbl, val in ally_items:
            if enemy_map.get(lbl) == val:
                continue
            factors.append({
                "side": "ally",
                "label": "我方" + lbl,
                "impact": "pos" if val > 0 else "neg",
                "deltaLogit": round(val, 4),
            })

        for lbl, val in enemy_items:
            if ally_map.get(lbl) == val:
                continue
            factors.append({
                "side": "enemy",
                "label": "对方" + lbl,
                "impact": "pos" if val < 0 else "neg",
                "deltaLogit": round(-val, 4),
            })

        factors.sort(key=lambda x: (-abs(x["deltaLogit"]), x["side"], x["label"]))
        return factors[:4]

    def predict(self, blue_ids, red_ids, ally_side="blue"):
        self.ensure_loaded()
        try:
            blue = [int(x) for x in (blue_ids or []) if x is not None]
            red = [int(x) for x in (red_ids or []) if x is not None]
        except (TypeError, ValueError):
            raise ValueError("蓝红双方需各选 5 个不重复英雄")

        if len(blue) != 5 or len(red) != 5 or len(set(blue + red)) != 10:
            raise ValueError("蓝红双方需各选 5 个不重复英雄")

        raw_diff = (
            sum(_logit(self._hero(cid)["winRate"]) - self.mean_logit for cid in blue)
            - sum(_logit(self._hero(cid)["winRate"]) - self.mean_logit for cid in red)
        )
        base_logit = 0.85 * raw_diff
        base_blue = _sigmoid(base_logit)

        blue_prof = self._team_profile(blue)
        red_prof = self._team_profile(red)

        score_blue, items_blue = self._structure_score(blue_prof, red_prof)
        score_red, items_red = self._structure_score(red_prof, blue_prof)

        struct_diff = max(-0.45, min(0.45, score_blue - score_red))
        adj_blue = max(0.15, min(0.85, _sigmoid(base_logit + struct_diff)))

        if ally_side == "red":
            base_prob = 1.0 - base_blue
            adj_prob = 1.0 - adj_blue
            ally_prof, enemy_prof = red_prof, blue_prof
            factors = self._build_factors(items_red, items_blue)
        else:
            base_prob = base_blue
            adj_prob = adj_blue
            ally_prof, enemy_prof = blue_prof, red_prof
            factors = self._build_factors(items_blue, items_red)

        base_pct = round(base_prob * 100.0, 1)
        adj_pct = round(adj_prob * 100.0, 1)

        return {
            "ok": True,
            "source": "local",
            "sourceLabel": "本地模型",
            "patch": self.patch,
            "side": [
                {
                    "mode": "general",
                    "modelVersion": "local-v1",
                    "base": base_pct,
                    "adjusted": adj_pct,
                    "correction": round((adj_prob - base_prob) * 100.0, 1),
                },
                {
                    "mode": "base",
                    "modelVersion": "local-v1",
                    "base": base_pct,
                    "adjusted": base_pct,
                    "correction": 0.0,
                },
            ],
            "factors": factors,
            "summary": {
                "ally": ally_prof,
                "enemy": enemy_prof,
            },
        }


_MODEL = None
_MODEL_LOCK = threading.Lock()


def get_model():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            _MODEL = LineupModel()
        return _MODEL.ensure_loaded()


def predict(blue_ids, red_ids, ally_side="blue"):
    return get_model().predict(blue_ids, red_ids, ally_side=ally_side)
