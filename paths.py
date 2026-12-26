#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
paths.py —— HaidouKit Open 统一路径管理（兼容源码运行与 PyInstaller 便携打包）
"""
import os
import sys

IS_FROZEN = bool(getattr(sys, "frozen", False))

# 只读内嵌资源目录（web_ui / 应用图标）
BUNDLE_ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

# 可写运行根目录（打包后位于 exe 同级目录，源码运行时位于仓库根目录）
APP_ROOT = (
    os.path.dirname(os.path.abspath(sys.executable))
    if IS_FROZEN
    else os.path.dirname(os.path.abspath(__file__))
)

_EXT_WEB_DIR = os.path.join(APP_ROOT, "web_ui")
WEB_DIR = (
    _EXT_WEB_DIR
    if os.path.isfile(os.path.join(_EXT_WEB_DIR, "index.html"))
    else os.path.join(BUNDLE_ROOT, "web_ui")
)
APP_ICON_PATH = os.path.join(BUNDLE_ROOT, "assets", "haidoukit.ico")
if not os.path.exists(APP_ICON_PATH):
    APP_ICON_PATH = os.path.join(APP_ROOT, "assets", "haidoukit.ico")

ASSETS_DIR = os.path.join(APP_ROOT, "assets")
DATA_DIR = os.path.join(APP_ROOT, "data")
STATE_DIR = os.path.join(APP_ROOT, "state")
TENCENT_DIR = os.path.join(ASSETS_DIR, "tencent")
AUGMENT_STATS_DIR = os.path.join(ASSETS_DIR, "augment_stats")
MAYHEMMETA_DIR = os.path.join(ASSETS_DIR, "mayhemmeta")

SETTINGS_PATH = os.path.join(APP_ROOT, "settings.json")
OVERLAY_POS_PATH = os.path.join(APP_ROOT, "overlay_pos.json")
AUTOMATION_PATH = os.path.join(APP_ROOT, "automation.json")
CACHE_PATH = os.path.join(APP_ROOT, "match_history_cache.json")
PLAYERS_PATH = os.path.join(APP_ROOT, "players.json")
ENCOUNTERS_PATH = os.path.join(APP_ROOT, "encounters.json")
SCOUT_CACHE_PATH = os.path.join(APP_ROOT, "scout_cache.json")


def ensure_dir(p):
    """确保目录存在，返回该路径。"""
    if p and not os.path.isdir(p):
        try:
            os.makedirs(p, exist_ok=True)
        except OSError:
            pass
    return p


def summary():
    """给启动日志 / 诊断用的一行摘要。"""
    def _n(p):
        try:
            return len([x for x in os.listdir(p) if os.path.isfile(os.path.join(p, x))])
        except OSError:
            return 0

    return {
        "root": APP_ROOT,
        "bundleRoot": BUNDLE_ROOT,
        "frozen": IS_FROZEN,
        "assetsDir": ASSETS_DIR,
        "assetsFiles": _n(ASSETS_DIR),
        "stateDir": STATE_DIR,
    }


if __name__ == "__main__":
    import json
    for d in (ASSETS_DIR, DATA_DIR, STATE_DIR, TENCENT_DIR, AUGMENT_STATS_DIR, MAYHEMMETA_DIR):
        ensure_dir(d)
    print(json.dumps(summary(), ensure_ascii=False, indent=2))
