#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hexdata.py —— 公开数据源适配器（兼容原有 HexData 查询接口）

全部数据均来自公开缓存，零私有数据源依赖：
- 英雄目录与定位：assets/champions.json（Riot DataDragon）
- 英雄胜率与出装：assets/augment_stats/aramhex.json（AramHex）
- 腾讯 101 备选出装/加点：assets/tencent/hero_<cid>.json
- 海克斯字典：assets/augment_map.json（GTimg）+ assets/cdragon_augments.json（CDragon）
- 装备与价格：assets/items.json（Riot DataDragon）
"""
import difflib
import json
import os
import re
import threading
import unicodedata

try:
    import paths as _paths
except ImportError:
    _paths = None

try:
    import assets as _assets
except ImportError:
    _assets = None

try:
    import augment_stats as _augment_stats
except ImportError:
    _augment_stats = None

RARITY_CN = {
    "silver": "银色", "gold": "金色", "prism": "棱彩", "prismatic": "棱彩",
    "银": "银色", "金": "金色", "棱彩": "棱彩", "白银": "银色", "黄金": "金色",
}
RARITY_RANK = {"银色": 1, "金色": 2, "棱彩": 3}


def _norm(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    return re.sub(r"[\s\u3000]+", "", s).lower()


def _read_json(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _damage_profile(c):
    info = c.get("info") or {}
    roles = set(c.get("roles") or [])
    atk = float(info.get("attack") or 5.0)
    mag = float(info.get("magic") or 5.0)
    if "marksman" in roles and mag <= atk:
        atk += 2.0
    if "assassin" in roles and mag < atk:
        atk += 1.5
    if "mage" in roles and atk < mag:
        mag += 2.0
    tot = max(1.0, atk + mag)
    return {
        "name": c.get("name") or "",
        "physical": round(atk / tot, 4),
        "magic": round(mag / tot, 4),
    }


class HexData:
    def __init__(self, data_dir=None):
        if data_dir:
            self.dir = data_dir
        elif _paths is not None:
            self.dir = _paths.ASSETS_DIR
        else:
            self.dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
        self._lock = threading.Lock()
        self.heroes = {}
        self.hero_list = []
        self.augments = {}
        self.augment_list = []
        self.aliases = {}
        self.builds = {}
        self.builds_by_name = {}
        self.skill_orders = {}
        self.matchup = {}
        self.hero_damage = {}
        self.stage_value = {}
        self.items = {}
        self.item_prices = {}
        self.benchmarks = {}
        self.insights = {}
        self._name_to_id = {}
        self._cache = {}
        self.patch = "?"
        self.loaded = False
        self.errors = []

    def load(self):
        with self._lock:
            if self.loaded:
                return self

            self.heroes = {}
            self.hero_list = []
            self.augments = {}
            self.augment_list = []
            self.builds = {}
            self.builds_by_name = {}
            self.skill_orders = {}
            self.hero_damage = {}
            self.items = {}
            self.item_prices = {}
            self._name_to_id = {}
            self._cache = {}

            a = _assets.get(self.dir) if _assets is not None else None
            if a is not None:
                a.reload() if a.loaded else a.load()

            # 1) 读 DataDragon patch
            meta = _read_json(os.path.join(self.dir, "ddragon_meta.json")) or {}
            if meta.get("patch"):
                self.patch = str(meta["patch"])

            # 2) 读 AramHex 胜率与核心出装
            ah_wrs = {}
            ah_builds = {}
            ah_raw = _read_json(os.path.join(self.dir, "augment_stats", "aramhex.json"))
            if isinstance(ah_raw, dict):
                ah_data = ah_raw.get("data") if isinstance(ah_raw.get("data"), dict) else ah_raw
                if ah_data.get("patch"):
                    self.patch = str(ah_data["patch"])
                for k, h in (ah_data.get("heroes") or {}).items():
                    try:
                        cid = int(k)
                    except (TypeError, ValueError):
                        continue
                    if not (1 <= cid <= 999) or not isinstance(h, dict):
                        continue
                    for rows in (h.get("byTierFull") or {}).values():
                        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                            wr = rows[0].get("baselineWinRate")
                            if isinstance(wr, (int, float)) and 0.05 <= wr <= 0.95:
                                ah_wrs[cid] = float(wr)
                                break
                    cbuilds = h.get("coreBuilds") or []
                    if isinstance(cbuilds, list) and cbuilds:
                        ah_builds[cid] = cbuilds[0].get("items") or []

            # 3) 读装备与价格（DataDragon items.json）
            items_raw = _read_json(os.path.join(self.dir, "items.json")) or {}
            if isinstance(items_raw, dict):
                for iid, info in items_raw.items():
                    if isinstance(info, dict) and info.get("name"):
                        self.items[str(iid)] = info["name"]
                        self.item_prices[str(iid)] = info.get("price") or 0

            # 4) 读英雄目录（DataDragon champions.json）
            champ_rows = _read_json(os.path.join(self.dir, "champions.json")) or []
            for c in champ_rows:
                if not isinstance(c, dict):
                    continue
                cid = c.get("id")
                nm = c.get("name")
                if not isinstance(cid, int) or not (1 <= cid <= 999) or not nm:
                    continue
                wr = ah_wrs.get(cid)
                if wr is None and isinstance(c.get("win_rate"), (int, float)):
                    wr = float(c["win_rate"])
                self._name_to_id[_norm(nm)] = cid
                if c.get("title"):
                    self._name_to_id.setdefault(_norm(c["title"]), cid)
                if c.get("alias"):
                    self._name_to_id.setdefault(_norm(c["alias"]), cid)
                self.heroes[nm] = {
                    "name": nm,
                    "id": cid,
                    "win_rate": wr,
                    "pick_rate": c.get("pick_rate"),
                    "games": c.get("games"),
                    "wins": c.get("wins"),
                }
                self.hero_damage[str(cid)] = _damage_profile(c)

                core_ids = ah_builds.get(cid) or []
                if core_ids:
                    core_objs = [{"id": int(iid), "name": self.items.get(str(iid), str(iid))} for iid in core_ids]
                    b = {
                        "heroId": cid,
                        "heroName": nm,
                        "label": "AramHex",
                        "starter": [],
                        "core": core_objs,
                        "boots": [],
                        "optional": [],
                        "skills": [],
                    }
                    self.builds[str(cid)] = b
                    self.builds_by_name[_norm(nm)] = b

            self.hero_list = list(self.heroes.values())

            # 5) 读海克斯字典（GTimg + CDragon）
            aug_map = _read_json(os.path.join(self.dir, "augment_map.json")) or {}
            if isinstance(aug_map, dict):
                for _aid, v in aug_map.items():
                    if not isinstance(v, dict):
                        continue
                    nm = v.get("name")
                    if not nm or nm in self.augments:
                        continue
                    self.augments[nm] = {
                        "name": nm,
                        "rarity": v.get("rarity") or "",
                        "tier": None,
                        "source": v.get("source") or "gtimg",
                    }
            self.augment_list = list(self.augments.values())

            self.loaded = True
        return self

    def hero(self, key):
        if key is None:
            return None
        k = str(key)
        if k.isdigit():
            cid = int(k)
            for h in self.hero_list:
                if h.get("id") == cid:
                    return h
        if k in self.heroes:
            return self.heroes[k]
        return None

    def _rank_tables(self):
        rmap = self._cache.get("hero_rank_map")
        tmap = self._cache.get("hero_tier_map")
        if rmap is not None and tmap is not None:
            return rmap, tmap, self._cache.get("hero_rank_total", 0)
        ranked = sorted(
            (x for x in self.hero_list if x.get("name")),
            key=lambda x: -(x.get("win_rate") or 0.0),
        )
        n = len(ranked)
        rmap = {}
        tmap = {}
        for idx, item in enumerate(ranked, 1):
            nm = item["name"]
            rmap[nm] = idx
            if idx <= n * 0.06:
                t = "T0"
            elif idx <= n * 0.18:
                t = "T1"
            elif idx <= n * 0.42:
                t = "T2"
            elif idx <= n * 0.75:
                t = "T3"
            else:
                t = "T4"
            tmap[nm] = t
        self._cache["hero_rank_map"] = rmap
        self._cache["hero_tier_map"] = tmap
        self._cache["hero_rank_total"] = n
        return rmap, tmap, n

    def hero_rank(self, cid_or_name):
        """按全服大乱斗胜率返回 (rank, total)，未知返回 (None, 0)。"""
        h = self.hero(cid_or_name)
        if not h or not h.get("name"):
            return None, 0
        rmap, _tmap, total = self._rank_tables()
        rk = rmap.get(h["name"])
        return (rk, total) if rk else (None, 0)

    def hero_tier(self, cid_or_name):
        """按全服大乱斗胜率分位返回英雄梯度 ('T0'..'T4')，未知返回 ''。"""
        h = self.hero(cid_or_name)
        if not h or not h.get("name"):
            return ""
        _rmap, tmap, _total = self._rank_tables()
        return tmap.get(h["name"], "")

    def champion_id(self, name):
        if name is None:
            return None
        return self._name_to_id.get(_norm(name))

    def build(self, key):
        if key is None:
            return None
        k = str(key)
        if k in self.builds:
            return self.builds[k]
        return self.builds_by_name.get(_norm(key))

    def skill_order(self, key):
        k = str(key) if key is not None else ""
        return self.skill_orders.get(k)

    def augment(self, name):
        if not name:
            return None
        if name in self.augments:
            return self.augments[name]
        fixed = self.resolve(name)
        return self.augments.get(fixed) if fixed else None

    def augment_stage(self, name):
        return []

    def item_name(self, iid):
        return self.items.get(str(iid))

    def item_price(self, iid):
        return self.item_prices.get(str(iid))

    def matchup_for(self, cid):
        if _augment_stats is None:
            return None
        try:
            good = _augment_stats.recommend_top(int(cid), limit=6, cache_only=True) or []
            bad = _augment_stats.traps_for(int(cid), cache_only=True) or []
            if not good and not bad:
                return None
            return {"good": good, "bad": bad}
        except Exception:
            return None

    def resolve(self, name):
        if not name:
            return None
        if name in self.augments:
            return name
        n = _norm(name)
        norm_map = {_norm(k): k for k in self.augments}
        if n in norm_map:
            return norm_map[n]
        hits = difflib.get_close_matches(n, list(norm_map.keys()), n=1, cutoff=0.65)
        return norm_map[hits[0]] if hits else None

    def stats(self):
        return {
            "patch": self.patch,
            "heroes": len(self.hero_list),
            "augments": len(self.augment_list),
            "items": len(self.items),
        }


_singleton = None
_lock = threading.Lock()


def load(data_dir=None):
    global _singleton
    with _lock:
        if _singleton is None:
            _singleton = HexData(data_dir=data_dir).load()
        return _singleton
