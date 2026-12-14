#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
balance_buffs.py —— 大乱斗/轮换模式英雄平衡系数自动同步与格式化
"""

import json
import os
import re
import tempfile
import threading
import time
import urllib.request

try:
    import paths as _paths
    _ASSETS_DIR = _paths.ensure_dir(_paths.ASSETS_DIR)
except Exception:
    _ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

CACHE_PATH = os.path.join(_ASSETS_DIR, "balance_buffs.json")
TTL_SECONDS = 6 * 3600

SOURCES = (
    "https://cdn.jsdelivr.net/npm/balance-buff-viewer-plugin@latest/dist/balance.json",
    "https://unpkg.com/balance-buff-viewer-plugin@latest/dist/balance.json",
)

# 按重要程度排序的平衡字段定义：(key, 全称, 紧凑短称, 是否为百分比系数)
STAT_DEFS = (
    ("dmg_dealt", "造成伤害", "伤", True),
    ("dmg_taken", "承受伤害", "承", True),
    ("healing", "治疗效果", "疗", True),
    ("shielding", "护盾效果", "盾", True),
    ("ability_haste", "技能急速", "急", False),
    ("tenacity", "韧性", "韧", True),
    ("attack_speed", "攻速", "速", True),
    ("movement_speed", "移速", "移", True),
    ("mana_regen", "回蓝", "蓝", True),
    ("energy_regen", "回能", "能", True),
)

_LOCK = threading.RLock()
_MEM_CACHE = None
_REFRESH_THREAD = None
_REFRESHING = False


def normalize_mode(mode):
    m = (mode or "aram").strip().lower()
    if m in ("aram", "kiwi", "howling_abyss", "aram_hex"):
        return "aram"
    if m in ("cherry", "arena", "ar"):
        return "ar"
    if m in ("urf", "arurf"):
        return "urf"
    if m in ("nexusblitz", "nb"):
        return "nb"
    return "aram"


def _is_buff(key, value):
    if key == "ability_haste":
        return value > 0
    if key == "dmg_taken":
        return value < 1.0
    return value > 1.0


def _format_value(value, is_ratio):
    if not is_ratio:
        return f"{value:+g}"
    pct = (value - 1.0) * 100.0
    rounded = round(pct, 1)
    if abs(rounded - round(rounded)) < 1e-6:
        return f"{int(round(rounded)):+d}%"
    return f"{rounded:+.1f}%"


def _load_cache_locked():
    global _MEM_CACHE
    if _MEM_CACHE is not None:
        return _MEM_CACHE
    if not os.path.isfile(CACHE_PATH):
        return None
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if isinstance(obj, dict) and isinstance(obj.get("data"), dict):
            _MEM_CACHE = obj
            return obj
    except Exception:
        pass
    return None


def _save_cache_locked(obj):
    global _MEM_CACHE
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".balance_", suffix=".tmp", dir=os.path.dirname(CACHE_PATH))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp_path, CACHE_PATH)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise
    _MEM_CACHE = obj


def _download_balance():
    last_err = None
    for url in SOURCES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HaidouKit/5"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            if isinstance(raw, dict) and ("_gamePatch" in raw or any(k.isdigit() for k in raw.keys())):
                return raw
        except Exception as e:
            last_err = e
    if last_err is not None:
        raise last_err
    raise ValueError("无法拉取平衡系数数据")


def refresh(force=False):
    """同步拉取平衡系数并写入本地缓存。"""
    with _LOCK:
        cached = _load_cache_locked()
        if not force and cached:
            fetched_at = float(cached.get("fetchedAt") or 0)
            if time.time() - fetched_at < TTL_SECONDS:
                return cached

    raw = _download_balance()
    wrapper = {
        "fetchedAt": time.time(),
        "patch": str(raw.get("_gamePatch") or ""),
        "data": raw,
    }
    with _LOCK:
        _save_cache_locked(wrapper)
    return wrapper


def _bg_worker(force=False):
    global _REFRESHING
    try:
        refresh(force=force)
    except Exception:
        pass
    finally:
        with _LOCK:
            _REFRESHING = False


def start_background_refresh(force=False):
    """在后台守护线程检查并刷新过期缓存，不阻塞主界面。"""
    global _REFRESH_THREAD, _REFRESHING
    with _LOCK:
        if _REFRESHING:
            return False
        if not force:
            cached = _load_cache_locked()
            if cached and (time.time() - float(cached.get("fetchedAt") or 0) < TTL_SECONDS):
                return False
        _REFRESHING = True
        _REFRESH_THREAD = threading.Thread(target=_bg_worker, args=(force,), daemon=True)
        _REFRESH_THREAD.start()
        return True


def _extract_minor(patch_str):
    m = re.match(r"^\s*\d+\.(\d+)", str(patch_str or ""))
    return m.group(1) if m else None


def ensure_fresh(lcu_patch=None):
    """若 LCU 补丁小版本与缓存不一致，或缓存过期，触发异步刷新。"""
    with _LOCK:
        cached = _load_cache_locked()
    if not cached:
        return start_background_refresh(force=True)
    if lcu_patch:
        lcu_minor = _extract_minor(lcu_patch)
        cached_minor = _extract_minor(cached.get("patch"))
        if lcu_minor and cached_minor and lcu_minor != cached_minor:
            return start_background_refresh(force=True)
    if time.time() - float(cached.get("fetchedAt") or 0) >= TTL_SECONDS:
        return start_background_refresh(force=False)
    return False


def patch():
    with _LOCK:
        cached = _load_cache_locked()
        return str((cached or {}).get("patch") or "")


def get_buffs(champion_id, mode="aram"):
    """获取指定英雄在指定模式下的平衡特调详情。"""
    norm_mode = normalize_mode(mode)
    with _LOCK:
        cached = _load_cache_locked()
    if not cached:
        return {"patch": "", "mode": norm_mode, "items": [], "bias": "neutral"}

    data = cached.get("data") or {}
    cur_patch = str(cached.get("patch") or data.get("_gamePatch") or "")
    entry = data.get(str(champion_id)) if champion_id is not None else None
    stats = ((entry or {}).get("stats") or {}).get(norm_mode) or {}

    items = []
    for key, label, short, is_ratio in STAT_DEFS:
        val = stats.get(key)
        if not isinstance(val, (int, float)):
            continue
        fval = float(val)
        if is_ratio:
            if abs(fval - 1.0) < 1e-6:
                continue
        else:
            if abs(fval) < 1e-6:
                continue
        items.append({
            "key": key,
            "label": label,
            "short": short,
            "value": fval,
            "text": _format_value(fval, is_ratio),
            "isBuff": _is_buff(key, fval),
        })

    if not items:
        bias = "neutral"
    elif all(it["isBuff"] for it in items):
        bias = "buff"
    elif all(not it["isBuff"] for it in items):
        bias = "nerf"
    else:
        bias = "mixed"

    return {
        "patch": cur_patch,
        "mode": norm_mode,
        "items": items,
        "bias": bias,
    }
