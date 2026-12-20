#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
assets.py —— 纯公开源素材层（图片 / 图标 / 英雄与装备目录）

三级回落，零私有数据源依赖：
    1. 本地缓存    <APP_ROOT>/assets/             （按需落盘）
    2. LCU 客户端  https://127.0.0.1:PORT/lol-game-data/assets/...
    3. 公共 CDN    DataDragon / CommunityDragon / GTimg
"""
import json
import os
import threading
import time
import urllib.request

try:
    import paths as _paths
    ROOT = _paths.ASSETS_DIR
except Exception:
    ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

CACHE_TTL = 7 * 86400
CDRAGON = "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default"
DDRAGON = "https://ddragon.leagueoflegends.com/cdn"
DD_VER = "16.22.1"

GTIMG_AUGMENTS = "https://game.gtimg.cn/images/lol/act/img/js/kiwi/kiwi_augments.json"
GTIMG_ICON_DIR = "gtimg"
LEVEL_CN = {
    "kSilver": "白银", "kGold": "黄金", "kPrismatic": "棱彩",
    "kBronze": "青铜", "kEventChoice": "技能",
}
SPELL_KEY_MAP = {
    1: "SummonerBoost",
    3: "SummonerExhaust",
    4: "SummonerFlash",
    6: "SummonerHaste",
    7: "SummonerHeal",
    11: "SummonerSmite",
    12: "SummonerTeleport",
    13: "SummonerMana",
    14: "SummonerDot",
    21: "SummonerBarrier",
    32: "SummonerSnowball",
}

UA = {"User-Agent": "Mozilla/5.0 (HaidouKit-Open)"}


def _exists(p):
    return bool(p) and os.path.exists(p)


def _fresh(p):
    try:
        return time.time() - os.path.getmtime(p) < CACHE_TTL
    except OSError:
        return False


def _fetch(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _ver_key(name):
    try:
        a, b = str(name).split(".")[:2]
        return (int(a), int(b))
    except Exception:
        return (0, 0)


def _slug_from_url(url):
    name = os.path.basename(str(url or "").split("?")[0])
    for suf in ("_small.png", "_large.png", ".png"):
        if name.lower().endswith(suf):
            name = name[:-len(suf)]
            break
    return name.lower()


def _atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


class Assets:
    def __init__(self, root=ROOT):
        self.root = root
        self.dd_ver = DD_VER
        self.champions = {}
        self.champion_list = []
        self.by_name = {}
        self.by_alias = {}
        self.items = {}
        self.augments = {}
        self.aug_by_name = {}
        self.cdragon_augments = {}
        self._lock = threading.Lock()
        self.loaded = False
        self.stats = {}

    def _load_locked(self):
        self.champions = {}
        self.champion_list = []
        self.by_name = {}
        self.by_alias = {}
        self.items = {}
        self.augments = {}
        self.aug_by_name = {}
        self.cdragon_augments = {}

        meta_p = os.path.join(self.root, "ddragon_meta.json")
        if _exists(meta_p):
            try:
                with open(meta_p, "r", encoding="utf-8") as f:
                    meta = json.load(f) or {}
                if meta.get("version"):
                    self.dd_ver = str(meta["version"])
            except Exception:
                pass

        p = os.path.join(self.root, "champions.json")
        if _exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    rows = json.load(f)
            except Exception:
                rows = []
            for c in rows or []:
                cid = c.get("id")
                if not isinstance(cid, int) or cid <= 0 or cid > 999:
                    continue
                self.champions[cid] = c
                self.champion_list.append(c)
                if c.get("name"):
                    self.by_name.setdefault(c["name"], c)
                if c.get("title"):
                    self.by_name.setdefault(c["title"], c)
                if c.get("alias"):
                    self.by_alias.setdefault(c["alias"].lower(), c)

        ip = os.path.join(self.root, "items.json")
        if _exists(ip):
            try:
                with open(ip, "r", encoding="utf-8") as f:
                    raw_items = json.load(f) or {}
                if isinstance(raw_items, dict):
                    self.items = {str(k): v for k, v in raw_items.items() if isinstance(v, dict)}
            except Exception:
                self.items = {}

        ap = os.path.join(self.root, "augment_map.json")
        if _exists(ap):
            try:
                with open(ap, "r", encoding="utf-8") as f:
                    self.augments = json.load(f) or {}
            except Exception:
                self.augments = {}
            for aid, v in self.augments.items():
                if isinstance(v, dict) and v.get("name"):
                    self.aug_by_name[v["name"]] = dict(v, id=aid)

        cp = os.path.join(self.root, "cdragon_augments.json")
        if _exists(cp):
            try:
                with open(cp, "r", encoding="utf-8") as f:
                    cd = json.load(f)
                if isinstance(cd, dict):
                    self.cdragon_augments = cd
            except Exception:
                self.cdragon_augments = {}

        self.loaded = True

    def load(self):
        with self._lock:
            if self.loaded:
                return self
            self._load_locked()
        self.stats = self.recount()
        return self

    def reload(self):
        with self._lock:
            self._load_locked()
        self.stats = self.recount()
        return self

    def recount(self):
        def n(sub, ext=None):
            d = os.path.join(self.root, sub)
            if not os.path.isdir(d):
                return 0
            c = 0
            for _, _, files in os.walk(d):
                for f in files:
                    if ext is None or f.lower().endswith(ext):
                        c += 1
            return c

        return {
            "champions": len(self.champions),
            "augments": len(self.augments),
            "items_meta": len(self.items),
            "hero_icons": n("heroes", ".png"),
            "hero_splash": n("heroes", ".jpg"),
            "items": n("items", ".png"),
            "augment_icons": n("augments", ".png"),
            "runes": n("runes", ".png"),
            "spells": n("spells", ".png"),
        }

    # ---------------------------------------------------------------- 英雄与装备
    def champion(self, cid):
        try:
            return self.champions.get(int(cid))
        except (TypeError, ValueError):
            return None

    def champion_by_name(self, name):
        if not name:
            return None
        s = str(name).strip()
        if s in self.by_name:
            return self.by_name[s]
        return self.by_alias.get(s.lower())

    def champion_id(self, name):
        c = self.champion_by_name(name)
        return c.get("id") if c else None

    def hero_name(self, cid):
        c = self.champion(cid)
        return c.get("name") if c else ""

    def item_info(self, iid):
        if iid is None:
            return None
        return self.items.get(str(iid))

    def item_name(self, iid):
        it = self.item_info(iid)
        return (it or {}).get("name") or ""

    def item_price(self, iid):
        it = self.item_info(iid)
        return (it or {}).get("price")

    # ---------------------------------------------------------------- 路径与 CDN 回落
    def _local(self, *parts):
        p = os.path.join(self.root, *parts)
        return p if _exists(p) else ""

    def _icon_path(self, p):
        if not p:
            return ""
        s = str(p).replace("\\", "/")
        if s.startswith("http://") or s.startswith("https://"):
            return s
        if os.path.isabs(s) and _exists(s):
            return s
        rel = s.lstrip("/")
        if rel.startswith("assets/"):
            rel = rel[len("assets/"):]
        cand = os.path.join(self.root, rel)
        return cand if _exists(cand) else ""

    def hero_icon(self, cid):
        try:
            cid = int(cid)
        except (TypeError, ValueError):
            return ""
        p = self._local("heroes", "%d.png" % cid)
        if p:
            return p
        c = self.champion(cid)
        if c and c.get("alias"):
            return "%s/%s/img/champion/%s.png" % (DDRAGON, self.dd_ver, c["alias"])
        return "%s/v1/champion-icons/%d.png" % (CDRAGON, cid)

    def hero_splash(self, cid):
        try:
            cid = int(cid)
        except (TypeError, ValueError):
            return ""
        p = self._local("heroes", "%d_splash.jpg" % cid)
        if p:
            return p
        c = self.champion(cid)
        if c and c.get("alias"):
            return "%s/img/champion/loading/%s_0.jpg" % (DDRAGON, c["alias"])
        return ""

    def item_icon(self, iid):
        try:
            iid = int(iid)
        except (TypeError, ValueError):
            return ""
        for ver in (self.dd_ver, DD_VER):
            p = self._local("items", ver, "%d.png" % iid)
            if p:
                return p
        s = str(iid)
        for cut in (s[1:], s[2:]):
            if cut:
                for ver in (self.dd_ver, DD_VER):
                    p = self._local("items", ver, cut + ".png")
                    if p:
                        return p
        return "%s/%s/img/item/%d.png" % (DDRAGON, self.dd_ver, iid)

    def augment(self, key):
        if key is None:
            return None
        k = str(key)
        if k in self.augments:
            return dict(self.augments[k], id=k)
        if key in self.aug_by_name:
            return self.aug_by_name[key]
        if k in self.cdragon_augments:
            return dict(self.cdragon_augments[k], id=k)
        return None

    def augment_icon(self, key):
        a = self.augment(key)
        if not a:
            return ""
        d = os.path.join(self.root, "augments", "icons")
        slug = (a.get("slug") or "") + "_small.png"
        if slug != "_small.png" and os.path.isdir(d):
            for ver in sorted(os.listdir(d), key=_ver_key, reverse=True):
                p = os.path.join(d, ver, slug)
                if _exists(p):
                    return p
        local = self._icon_path(a.get("icon"))
        if local:
            return local
        if a.get("iconUrl"):
            return a["iconUrl"]
        if a.get("slug"):
            return "https://game.gtimg.cn/images/lol/act/img/kiwi/%s_small.png" % a["slug"]
        return ""

    def augment_icon_by_name(self, name, patch=None):
        a = self.augment(name)
        if not a:
            return ""
        d = os.path.join(self.root, "augments", "icons")
        slug = (a.get("slug") or "") + "_small.png"
        if patch and slug != "_small.png":
            p = os.path.join(d, patch, slug)
            if _exists(p):
                return p
        return self.augment_icon(name)

    # ---------------------------------------------------------------- GTimg
    def should_sync_gtimg(self, max_age=24 * 3600):
        marker = os.path.join(self.root, "augments", "icons", GTIMG_ICON_DIR, ".last_sync")
        try:
            return time.time() - os.path.getmtime(marker) > max_age
        except OSError:
            return True

    def _save_augments(self, data=None):
        p = os.path.join(self.root, "augment_map.json")
        return _atomic_write_json(p, self.augments if data is None else data)

    def _fetch_gtimg_icon(self, url, slug, large=False):
        if not url or not slug:
            return ""
        d = os.path.join(self.root, "augments", "icons", GTIMG_ICON_DIR)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "%s_%s.png" % (slug, "large" if large else "small"))
        if _exists(p) and os.path.getsize(p) > 0:
            return p
        try:
            data = _fetch(url, timeout=20)
            if data and len(data) > 100:
                with open(p, "wb") as f:
                    f.write(data)
                return p
        except Exception:
            pass
        return ""

    def sync_gtimg_augments(self, force=False, max_age=24 * 3600):
        """同步腾讯 GTimg 的 kiwi_augments.json 与缺失海克斯图标。"""
        marker = os.path.join(self.root, "augments", "icons", GTIMG_ICON_DIR, ".last_sync")
        if not force and _exists(marker):
            try:
                if time.time() - os.path.getmtime(marker) < max_age:
                    return {"skipped": True, "total": len(self.augments)}
            except OSError:
                pass

        try:
            raw = _fetch(GTIMG_AUGMENTS, timeout=30)
            rows = json.loads(raw.decode("utf-8-sig"))
        except Exception as e:
            return {"error": "%s: %s" % (type(e).__name__, e)}
        if not isinstance(rows, list):
            return {"error": "GTimg 返回格式不是数组"}

        merged = {str(k): dict(v) for k, v in self.augments.items()}
        added = updated = 0
        new_keys = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                aid = int(row.get("augmentID"))
            except (TypeError, ValueError):
                continue
            key = str(aid)
            name = str(row.get("name_cn") or "").strip()
            if not name or not any("\u4e00" <= ch <= "\u9fff" for ch in name):
                continue
            slug = _slug_from_url(row.get("small_Icon") or row.get("large_Icon") or "")
            if not slug:
                slug = str(row.get("name_en") or "").lower().replace("aram_", "")
            rarity = LEVEL_CN.get(str(row.get("level") or ""), "技能")
            ent = merged.get(key)
            if ent is None:
                merged[key] = {
                    "name": name,
                    "slug": slug,
                    "rarity": rarity,
                    "icon": "",
                    "iconUrl": row.get("small_Icon") or "",
                    "desc": row.get("desc") or "",
                    "tooltip": row.get("tooltip") or "",
                    "source": "gtimg",
                }
                new_keys.add(key)
                added += 1
            else:
                changed = False
                if not ent.get("slug") and slug:
                    ent["slug"] = slug
                    changed = True
                if not ent.get("rarity") and rarity:
                    ent["rarity"] = rarity
                    changed = True
                if not ent.get("iconUrl") and row.get("small_Icon"):
                    ent["iconUrl"] = row.get("small_Icon")
                    changed = True
                if changed:
                    updated += 1

        merged = dict(sorted(merged.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 10 ** 9))
        with self._lock:
            self.augments = merged
            self.aug_by_name = {}
            for aid, v in merged.items():
                if v.get("name"):
                    self.aug_by_name[v["name"]] = dict(v, id=aid)
        self._save_augments(merged)

        by_id = {}
        for row in rows:
            try:
                by_id[str(int(row.get("augmentID")))] = row
            except (TypeError, ValueError):
                continue
        icons_ok = icons_fail = 0
        for key, row in by_id.items():
            ent = self.augments.get(key)
            if not ent:
                continue
            cur = self.augment_icon(key)
            if cur and not cur.startswith("http"):
                continue
            slug = ent.get("slug") or _slug_from_url(row.get("small_Icon") or "")
            p = self._fetch_gtimg_icon(row.get("small_Icon"), slug, large=False)
            if p:
                ent["icon"] = "augments/icons/%s/%s_small.png" % (GTIMG_ICON_DIR, slug)
                icons_ok += 1
            else:
                icons_fail += 1
            if key in new_keys:
                self._fetch_gtimg_icon(row.get("large_Icon"), slug, large=True)

        self._save_augments(self.augments)
        self.stats = self.recount()
        try:
            os.makedirs(os.path.dirname(marker), exist_ok=True)
            with open(marker, "w", encoding="utf-8") as f:
                f.write(str(int(time.time())))
        except OSError:
            pass
        return {
            "added": added,
            "updated": updated,
            "icons_ok": icons_ok,
            "icons_fail": icons_fail,
            "total": len(self.augments),
        }

    def rune_icon(self, rid):
        try:
            rid = int(rid)
        except (TypeError, ValueError):
            return ""
        return self._local("runes", "%d.png" % rid)

    def spell_icon(self, sid):
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            return ""
        p = self._local("spells", "%d.png" % sid)
        if p:
            return p
        key = SPELL_KEY_MAP.get(sid)
        if key:
            return "%s/%s/img/spell/%s.png" % (DDRAGON, self.dd_ver, key)
        return ""

    def profile_icon_path(self, icon_id):
        try:
            iid = int(icon_id)
        except (TypeError, ValueError):
            return ""
        if iid < 0:
            return ""
        for ext in ("jpg", "png"):
            p = os.path.join(self.root, "profileicons", "%d.%s" % (iid, ext))
            if _exists(p) and os.path.getsize(p) > 0:
                return p
        return ""

    def profile_icon_bytes(self, icon_id, port=None, token=None):
        """按 磁盘缓存 -> LCU 客户端 -> CDragon/GTimg 顺序获取召唤师头像字节。"""
        try:
            iid = int(icon_id)
        except (TypeError, ValueError):
            return None, ""
        if iid < 0:
            return None, ""

        hit = self.profile_icon_path(iid)
        if hit:
            try:
                with open(hit, "rb") as f:
                    mime = "image/png" if hit.lower().endswith(".png") else "image/jpeg"
                    return f.read(), mime
            except OSError:
                pass

        d_dir = os.path.join(self.root, "profileicons")
        os.makedirs(d_dir, exist_ok=True)

        if port and token:
            import base64
            import ssl
            for ext, mime in (("jpg", "image/jpeg"), ("png", "image/png")):
                url = "https://127.0.0.1:%d/lol-game-data/assets/v1/profile-icons/%d.%s" % (int(port), iid, ext)
                req = urllib.request.Request(url)
                req.add_header("Authorization", "Basic " + base64.b64encode(("riot:" + token).encode()).decode())
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                try:
                    with urllib.request.urlopen(req, timeout=3.5, context=ctx) as r:
                        data = r.read()
                    if data and len(data) > 200:
                        dst = os.path.join(d_dir, "%d.%s" % (iid, ext))
                        with open(dst, "wb") as f:
                            f.write(data)
                        return data, mime
                except Exception:
                    pass

        for url, ext, mime in (
            ("https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/profile-icons/%d.jpg" % iid, "jpg", "image/jpeg"),
            ("https://game.gtimg.cn/images/lol/act/img/profileicon/%d.png" % iid, "png", "image/png"),
        ):
            try:
                data = _fetch(url, timeout=8)
                if data and len(data) > 200:
                    dst = os.path.join(d_dir, "%d.%s" % (iid, ext))
                    with open(dst, "wb") as f:
                        f.write(data)
                    return data, mime
            except Exception:
                continue
        return None, ""

    # ---------------------------------------------------------------- 补图
    def fetch_hero_icon(self, cid, force=False):
        try:
            cid = int(cid)
        except (TypeError, ValueError):
            return ""
        p = os.path.join(self.root, "heroes", "%d.png" % cid)
        if _exists(p) and _fresh(p) and not force:
            return p
        os.makedirs(os.path.dirname(p), exist_ok=True)
        c = self.champion(cid)
        urls = []
        if c and c.get("alias"):
            urls.append("%s/%s/img/champion/%s.png" % (DDRAGON, self.dd_ver, c["alias"]))
        urls.append("%s/v1/champion-icons/%d.png" % (CDRAGON, cid))
        for url in urls:
            try:
                data = _fetch(url)
                if data and len(data) > 200:
                    with open(p, "wb") as f:
                        f.write(data)
                    return p
            except Exception:
                continue
        return p if _exists(p) else ""

    def fetch_hero_splash(self, cid, force=False):
        c = self.champion(cid)
        if not c or not c.get("alias"):
            return ""
        p = os.path.join(self.root, "heroes", "%d_splash.jpg" % int(cid))
        if _exists(p) and _fresh(p) and not force:
            return p
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            data = _fetch("%s/img/champion/loading/%s_0.jpg" % (DDRAGON, c["alias"]))
            with open(p, "wb") as f:
                f.write(data)
            return p
        except Exception:
            return p if _exists(p) else ""

    def prefetch(self, ids, splash=False, log=None):
        n = 0
        for cid in ids:
            got = self.fetch_hero_icon(cid)
            if got:
                n += 1
            if splash and self.fetch_hero_splash(cid):
                n += 1
            if log and n % 20 == 0:
                log("已补 %d 张" % n)
        return n

    def lcu_icon(self, cid, port=None, token=None):
        if not port or not token:
            return ""
        import base64
        import ssl
        url = "https://127.0.0.1:%d/lol-game-data/assets/v1/champion-icons/%d.png" % (port, int(cid))
        req = urllib.request.Request(url)
        req.add_header("Authorization", "Basic " + base64.b64encode(("riot:" + token).encode()).decode())
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        try:
            with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
                p = os.path.join(self.root, "heroes", "%d.png" % int(cid))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(r.read())
                return p
        except Exception:
            return ""

    def summary(self):
        s = self.stats or self.recount()
        return (
            "素材 %d 英雄 / %d 海克斯 / 头像 %d / 原画 %d / 装备 %d / 海克斯图 %d"
            % (s["champions"], s["augments"], s["hero_icons"], s["hero_splash"], s["items"], s["augment_icons"])
        )


_singleton = None
_lock = threading.Lock()


def get(root=ROOT):
    global _singleton
    with _lock:
        if _singleton is None:
            _singleton = Assets(root).load()
        return _singleton


def sync_ddragon_catalog(force=False, root=None, max_age=24 * 3600):
    """从 Riot DataDragon 同步最新英雄目录与装备目录（纯公开数据源）。"""
    root = root or ROOT
    champ_p = os.path.join(root, "champions.json")
    item_p = os.path.join(root, "items.json")
    meta_p = os.path.join(root, "ddragon_meta.json")

    if not force and _exists(champ_p) and _exists(item_p) and _exists(meta_p):
        try:
            if time.time() - os.path.getmtime(meta_p) < max_age:
                return {"ok": True, "skipped": True}
        except OSError:
            pass

    ver = DD_VER
    try:
        vers = json.loads(_fetch("https://ddragon.leagueoflegends.com/api/versions.json", timeout=15).decode("utf-8"))
        if isinstance(vers, list) and vers:
            ver = str(vers[0])
    except Exception:
        pass

    champs_raw = json.loads(
        _fetch("%s/%s/data/zh_CN/champion.json" % (DDRAGON, ver), timeout=25).decode("utf-8")
    )
    items_raw = json.loads(
        _fetch("%s/%s/data/zh_CN/item.json" % (DDRAGON, ver), timeout=25).decode("utf-8")
    )

    champions = []
    for key_str, row in (champs_raw.get("data") or {}).items():
        if not isinstance(row, dict):
            continue
        try:
            cid = int(row.get("key") or 0)
        except (TypeError, ValueError):
            continue
        if not (1 <= cid <= 999):
            continue
        champions.append({
            "id": cid,
            "name": str(row.get("name") or key_str),
            "title": str(row.get("title") or ""),
            "alias": str(row.get("id") or key_str),
            "roles": [str(t).lower() for t in (row.get("tags") or []) if t],
            "info": row.get("info") or {},
            "stats": {
                "hp": (row.get("stats") or {}).get("hp"),
                "hpperlevel": (row.get("stats") or {}).get("hpperlevel"),
                "armor": (row.get("stats") or {}).get("armor"),
                "armorperlevel": (row.get("stats") or {}).get("armorperlevel"),
                "attackrange": (row.get("stats") or {}).get("attackrange"),
            },
        })
    champions.sort(key=lambda x: x["id"])

    items = {}
    for iid_str, row in (items_raw.get("data") or {}).items():
        if not isinstance(row, dict):
            continue
        try:
            iid = int(iid_str)
        except (TypeError, ValueError):
            continue
        gold = row.get("gold") or {}
        items[str(iid)] = {
            "id": iid,
            "name": str(row.get("name") or iid_str),
            "price": int(gold.get("total") or 0),
            "purchasable": bool(gold.get("purchasable", True)),
        }

    patch = ".".join(ver.split(".")[:2])
    _atomic_write_json(champ_p, champions)
    _atomic_write_json(item_p, items)
    _atomic_write_json(meta_p, {
        "version": ver,
        "patch": patch,
        "fetchedAt": int(time.time()),
        "champions": len(champions),
        "items": len(items),
    })

    with _lock:
        if _singleton is not None and os.path.abspath(_singleton.root) == os.path.abspath(root):
            _singleton._load_locked()
            _singleton.stats = _singleton.recount()

    return {"ok": True, "version": ver, "patch": patch, "champions": len(champions), "items": len(items)}


def sync_cdragon_augments(force=False, root=ROOT, max_age=7 * 86400):
    """补充斗魂与海克斯大乱斗全量中文字典及图标 URL（来自 CommunityDragon zh_cn cherry-augments）。"""
    dst = os.path.join(root, "cdragon_augments.json")
    if not force and _exists(dst) and os.path.getsize(dst) > 100:
        try:
            if time.time() - os.path.getmtime(dst) < max_age:
                with open(dst, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                if isinstance(cached, dict) and len(cached) >= 300:
                    return {"ok": True, "skipped": True}
        except Exception:
            pass
    url = "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/zh_cn/v1/cherry-augments.json"
    raw = json.loads(_fetch(url, timeout=20).decode("utf-8"))
    rows = raw if isinstance(raw, list) else (raw.get("augments") or [])
    out = {}
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        aid = str(int(row["id"]))
        name = (row.get("nameTRA") or row.get("simpleNameTRA") or row.get("name") or row.get("augmentNameId") or "").strip()
        ic = (row.get("augmentSmallIconPath") or row.get("iconSmall") or "").replace("/lol-game-data/assets/", "").lstrip("/").lower()
        if ic:
            icon_url = f"{CDRAGON}/{ic}" if "augmentSmallIconPath" in row else f"https://raw.communitydragon.org/latest/game/{ic}"
        else:
            icon_url = ""
        rarity = LEVEL_CN.get(str(row.get("rarity") or ""), "")
        out[aid] = {
            "name": name or f"海克斯 {aid}",
            "rarity": rarity,
            "desc": (row.get("summaryDescription") or "").strip(),
            "iconUrl": icon_url,
        }
    _atomic_write_json(dst, out)
    with _lock:
        if _singleton is not None and os.path.abspath(_singleton.root) == os.path.abspath(root):
            _singleton.cdragon_augments = out
    return {"ok": True, "count": len(out)}


def ensure_public_catalog(root=None):
    """首次运行缺失公开目录时自动补齐 DataDragon 与 GTimg。"""
    root = root or ROOT
    out = {}
    if not (_exists(os.path.join(root, "champions.json")) and _exists(os.path.join(root, "items.json"))):
        try:
            out["ddragon"] = sync_ddragon_catalog(force=False, root=root)
        except Exception as e:
            out["ddragon"] = {"ok": False, "error": str(e)}
    a = get(root)
    if not _exists(os.path.join(root, "augment_map.json")):
        try:
            out["gtimg"] = a.sync_gtimg_augments(force=False)
        except Exception as e:
            out["gtimg"] = {"error": str(e)}
    return out
