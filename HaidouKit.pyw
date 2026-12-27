#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HaidouKit.pyw —— Edge WebView2 (pywebview) + HTML5/CSS3 海克斯大乱斗开源助手

特点：
1. 纯本地 + 100% 公开数据源（DataDragon / GTimg / AramHex / HexMayhem / 腾讯 101 / LCU & SGP）。
2. 彻底修复 pywebview 悬浮窗在 Windows DPI 缩放下的 (12323232, 0) 飞出 bug：
   - 禁用 easy_drag=False，绝不调用 pywebview 自带的 BrowserForm.move()
   - 拖动走原生 Win32 GetCursorPos + SetWindowPos（纯物理像素）
   - 硬性边界钳制 clamp_pos()，任何异常坐标自动归位
3. 内存：系统内置 Edge WebView2 渲染。**实测（2026-11-29，本机 24 线程）**：
   主窗口 + 悬浮窗共 8 个进程，Workingset 689 MB / Private 570 MB。
   其中 gpu-process 单进程 Private 373 MB（占 65%，主因是 4 处 backdrop-filter blur
   加全屏 canvas 每帧重绘）。
   对照：v4（customtkinter）同机 1 进程 69 MB。
   测法：Get-CimInstance Win32_Process 过滤
   msedgewebview2 的 --user-data-dir 含本程序临时目录，
   不要按进程名统计（会混入 Widgets / SearchHost / Clash 的 WebView2）。
   （旧注释写的「约 110–160 MB」是错的，已按实测更正。）
"""
import ctypes
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import multiprocessing
import os
import platform
import posixpath
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit

import webview

import achievements as ACH
import assets as AS
import automation
import balance_buffs as BB
import chroma_store
import haidou_core as core
import hexdata
import history_store as HS
import lcu_tools
import lineup_model as LM
import matchup as MU
import mood_hud as MH
import paths as _paths
import players
import recap_engine
import updater as UPD

HERE = _paths.APP_ROOT
WEB_DIR = _paths.WEB_DIR
ASSETS_DIR = _paths.ASSETS_DIR
APP_ICON_PATH = _paths.APP_ICON_PATH
CONFIG_PATH = _paths.SETTINGS_PATH
OVERLAY_POS_PATH = _paths.OVERLAY_POS_PATH

TIER_COLOR = {
    "王者": "#E84057", "宗师": "#FF7A45", "大师": "#FF9B4A",
    "钻石": "#C586FF", "翡翠": "#2EC4B6", "铂金": "#2EE59D",
    "黄金": "#E8B84B", "白银": "#C4D0DC", "青铜": "#C48A5A",
}

RARITY_COLOR = {
    "棱彩": "#E27CFF", "黄金": "#F0B941", "金色": "#F0B941",
    "白银": "#C4D0DC", "银色": "#C4D0DC", "青铜": "#C48A5A",
    "技能": "#0BC6E3",
}


def _load_json(p, default):
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default


def _save_json(p, obj):
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def asset_url(local_path):
    """把本地 assets 路径转为 HTTP 服务相对 URL，或直接透传公共 CDN URL。"""
    if not local_path:
        return ""
    s = str(local_path)
    if s.startswith("http://") or s.startswith("https://"):
        return s
    try:
        abs_p = os.path.abspath(s)
        abs_root = os.path.abspath(ASSETS_DIR)
        if not abs_p.lower().startswith(abs_root.lower()):
            return ""
        rel = os.path.relpath(abs_p, abs_root).replace("\\", "/")
        return "/assets/" + rel.lstrip("/")
    except Exception:
        return ""


def profile_icon_url(icon_id):
    """把召唤师头像 ID 转为按需缓存路由 /__profileicon/<id>。"""
    try:
        iid = int(icon_id)
        return "/__profileicon/%d" % iid if iid > 0 else ""
    except (TypeError, ValueError):
        return ""


def _aram_spells_for(roles):
    rset = {str(r).lower() for r in (roles or [])}
    if "marksman" in rset:
        return [(4, "闪现"), (21, "屏障"), (6, "疾跑")]
    if "mage" in rset or "support" in rset:
        return [(4, "闪现"), (13, "清晰术"), (3, "虚弱")]
    return [(4, "闪现"), (32, "雪球"), (7, "治疗")]


# ==================================================================== Win32 Guard
class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long), ("top", ctypes.c_long),
        ("right", ctypes.c_long), ("bottom", ctypes.c_long),
    ]


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def ram_mb():
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.K32GetProcessMemoryInfo.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_ulong
        ]
        k32.K32GetProcessMemoryInfo.restype = ctypes.c_bool
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(pmc)
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / (1024.0 * 1024.0), 1)
    except Exception:
        pass
    return 0.0


_U32 = ctypes.WinDLL("user32", use_last_error=True)
_DWM = ctypes.WinDLL("dwmapi")

_U32.GetSystemMetrics.argtypes = [ctypes.c_int]
_U32.GetSystemMetrics.restype = ctypes.c_int
_U32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
_U32.FindWindowW.restype = ctypes.c_void_p
_U32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
_U32.MonitorFromWindow.restype = ctypes.c_void_p
_U32.SystemParametersInfoW.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
_U32.SystemParametersInfoW.restype = ctypes.c_int
_U32.SetWindowPos.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32,
]
_U32.SetWindowPos.restype = ctypes.c_int
_U32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
_U32.GetWindowRect.restype = ctypes.c_int
_U32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
_U32.GetCursorPos.restype = ctypes.c_int
_U32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_U32.GetAsyncKeyState.restype = ctypes.c_short
_U32.GetDpiForWindow.argtypes = [ctypes.c_void_p]
_U32.GetDpiForWindow.restype = ctypes.c_uint32
_U32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_U32.GetWindowLongW.restype = ctypes.c_int32
_U32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int32]
_U32.SetWindowLongW.restype = ctypes.c_int32
_U32.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint8, ctypes.c_uint32]
_U32.SetLayeredWindowAttributes.restype = ctypes.c_int
_U32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
_U32.ShowWindow.restype = ctypes.c_int
_U32.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
_U32.SetWindowRgn.restype = ctypes.c_int
_U32.SetProcessDPIAware.argtypes = []
_U32.SetProcessDPIAware.restype = ctypes.c_int
_DWM.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
_DWM.DwmSetWindowAttribute.restype = ctypes.c_long

_DRAG_SEQ = {}
_DRAG_SEQ_LOCK = threading.Lock()


def _enable_dpi_awareness():
    """在创建窗口和读取屏幕指标前启用 DPI 感知，确保物理像素口径一致。"""
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness.restype = ctypes.c_long
        shcore.SetProcessDpiAwareness(1)  # PROCESS_SYSTEM_DPI_AWARE（与 WinForms/EdgeChromium 一致）
        return
    except Exception:
        pass
    try:
        _U32.SetProcessDPIAware()
    except Exception:
        pass


def _primary_scale_factor():
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.GetScaleFactorForDevice.argtypes = [ctypes.c_int]
        shcore.GetScaleFactorForDevice.restype = ctypes.c_int
        sf = shcore.GetScaleFactorForDevice(0)
        if sf and sf >= 100:
            return float(sf) / 100.0
    except Exception:
        pass
    return 1.0


def virtual_screen_rect():
    """返回虚拟桌面边界 (vx, vy, vw, vh)。"""
    try:
        vx = _U32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
        vy = _U32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
        vw = _U32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
        vh = _U32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
        if vw > 200 and vh > 200:
            return (int(vx), int(vy), int(vw), int(vh))
    except Exception:
        pass
    return (0, 0, 1920, 1080)


def clamp_pos(x, y, w=400, h=560):
    """硬性钳制坐标：拦截 (12323232, 0) 等溢出值并确保标题栏至少 80px 在屏内。"""
    vx, vy, vw, vh = virtual_screen_rect()
    safe_x = vx + max(20, vw - w - 36)
    safe_y = vy + 90
    try:
        if x is None or y is None:
            return (safe_x, safe_y)
        fx, fy = float(x), float(y)
        if abs(fx) > 10000 or abs(fy) > 10000:
            return (safe_x, safe_y)
        cx = int(max(vx - w + 80, min(vx + vw - 80, fx)))
        cy = int(max(vy, min(vy + vh - 48, fy)))
        return (cx, cy)
    except Exception:
        return (safe_x, safe_y)


def get_hwnd(win):
    if not win:
        return 0
    try:
        nat = getattr(win, "native", None)
        if nat is not None:
            h = getattr(nat, "Handle", None)
            if h is not None:
                try:
                    return int(h.ToInt64())
                except Exception:
                    return int(h.ToInt32())
    except Exception:
        pass
    try:
        return int(_U32.FindWindowW(None, win.title) or 0)
    except Exception:
        return 0


def dark_titlebar(hwnd):
    if not hwnd:
        return
    try:
        val = ctypes.c_int(1)
        _DWM.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), 20, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def round_window_corners(hwnd):
    """Windows 11 原生圆角与阴影（DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2）。"""
    if not hwnd:
        return
    try:
        val = ctypes.c_int(2)
        _DWM.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), 33, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", ctypes.c_uint32),
    ]


_U32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFO)]
_U32.GetMonitorInfoW.restype = ctypes.c_int
_U32.MonitorFromRect.argtypes = [ctypes.POINTER(_RECT), ctypes.c_uint32]
_U32.MonitorFromRect.restype = ctypes.c_void_p
_U32.IsWindowVisible.argtypes = [ctypes.c_void_p]
_U32.IsWindowVisible.restype = ctypes.c_int


def get_monitor_work_area(hwnd):
    """获取窗口所在显示器的工作区（不含任务栏）。"""
    try:
        hmon = _U32.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)  # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if hmon and _U32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi)):
            r = mi.rcWork
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    except Exception:
        pass
    rc = _RECT()
    _U32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)  # SPI_GETWORKAREA
    return (rc.left, rc.top, max(800, rc.right - rc.left), max(600, rc.bottom - rc.top))


def get_rect_work_area(x, y, w, h):
    """获取指定矩形所在显示器的工作区（不含任务栏）。"""
    try:
        rc = _RECT(int(x), int(y), int(x + max(1, w)), int(y + max(1, h)))
        hmon = _U32.MonitorFromRect(ctypes.byref(rc), 2)  # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if hmon and _U32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi)):
            r = mi.rcWork
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    except Exception:
        pass
    rc = _RECT()
    _U32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
    return (rc.left, rc.top, max(800, rc.right - rc.left), max(600, rc.bottom - rc.top))


def clamp_overlay_pos(x, y, w, h, pad=12):
    """以真实物理像素尺寸将悬浮窗严格钳制在显示器工作区内，不溢出屏幕与任务栏。"""
    rc_pri = _RECT()
    _U32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc_pri), 0)
    pwx, pwy = rc_pri.left, rc_pri.top
    pww = max(800, rc_pri.right - rc_pri.left)
    pwh = max(600, rc_pri.bottom - rc_pri.top)
    safe_x = pwx + max(pad, pww - w - 20)
    safe_y = pwy + max(pad, min(110, max(pad, (pwh - h) // 3)))
    try:
        if x is None or y is None:
            return (safe_x, safe_y)
        fx, fy = float(x), float(y)
        if abs(fx) > 10000 or abs(fy) > 10000:
            return (safe_x, safe_y)
        wx, wy, ww, wh = get_rect_work_area(fx, fy, w, h)
        min_x = wx + pad
        max_x = max(min_x, wx + ww - w - pad)
        min_y = wy + pad
        max_y = max(min_y, wy + wh - h - pad)
        cx = int(max(min_x, min(max_x, fx)))
        cy = int(max(min_y, min(max_y, fy)))
        return (cx, cy)
    except Exception:
        return (safe_x, safe_y)


def _find_lol_client_rect():
    """查找可见且未最小化的英雄联盟客户端窗口物理矩形 (left, top, right, bottom)。"""
    for cls, title in (("RCLIENT", None), (None, "League of Legends")):
        try:
            hwnd = _U32.FindWindowW(cls, title)
            if not hwnd or not _U32.IsWindowVisible(ctypes.c_void_p(hwnd)):
                continue
            rc = _RECT()
            if _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
                if rc.left > -10000 and (rc.right - rc.left) >= 600 and (rc.bottom - rc.top) >= 400:
                    return (rc.left, rc.top, rc.right, rc.bottom)
        except Exception:
            pass
    return None


def set_hwnd_rect(hwnd, x, y, w, h):
    if not hwnd:
        return
    try:
        _U32.SetWindowPos(
            ctypes.c_void_p(hwnd), ctypes.c_void_p(0),
            int(x), int(y), int(w), int(h),
            0x0004 | 0x0010,  # SWP_NOZORDER | SWP_NOACTIVATE
        )
    except Exception:
        pass


def move_hwnd(hwnd, x, y, topmost=False):
    """纯物理像素移动窗口，绝不经过 pywebview 的 scale_factor 乘法。"""
    if not hwnd:
        return
    try:
        z = ctypes.c_void_p(-1 if topmost else 0)
        flags = 0x0001 | 0x0010  # SWP_NOSIZE | SWP_NOACTIVATE
        if not topmost:
            flags |= 0x0004      # SWP_NOZORDER
        _U32.SetWindowPos(ctypes.c_void_p(hwnd), z, int(x), int(y), 0, 0, flags)
    except Exception:
        pass


def overlay_dock_rect(rect, work, scale, compact=False, side=None):
    x, y, w, h = rect
    wx, wy, ww, wh = work
    left_gap, right_gap = x - wx, wx + ww - (x + w)
    if compact:
        size = min(round(56 * scale), ww, wh)
        pad = max(0, min(round(10 * scale), (ww - size) // 2, (wh - size) // 2))
        dock_left = (side == "left") if side in ("left", "right") else (left_gap <= right_gap)
        dock_x = wx + pad if dock_left else wx + ww - size - pad
        return dock_x, min(max(y, wy + pad), wy + wh - size - pad), size, size
    if min(left_gap, right_gap) <= round(24 * scale):
        x = wx if left_gap <= right_gap else max(wx, wx + ww - w)
    return x, y, w, h


def overlay_edge_collapse_side(raw_x, w, work, scale, cursor_x=None):
    """判断拖动悬浮窗是否越出当前显示器工作区左/右边缘并触发缩球。"""
    wx, _wy, ww, _wh = work
    threshold = max(44, round(52 * scale))
    cursor_edge = max(4, round(6 * scale))
    push_left = wx - raw_x
    push_right = (raw_x + w) - (wx + ww)
    if push_left >= threshold or (cursor_x is not None and cursor_x <= wx + cursor_edge and push_left >= threshold // 2):
        return "left"
    if push_right >= threshold or (cursor_x is not None and cursor_x >= wx + ww - cursor_edge and push_right >= threshold // 2):
        return "right"
    return ""


def set_overlay_native_rect(hwnd, rect, round_shape=False):
    """Resize the native overlay and remove its rectangular system backdrop in orb mode."""
    window = ctypes.c_void_p(hwnd)
    x, y, w, h = map(int, rect)
    if not _U32.SetWindowPos(window, ctypes.c_void_p(-1), x, y, w, h, 0x0010):
        return False
    if not round_shape:
        ok = bool(_U32.SetWindowRgn(window, None, 1))
        try:
            ncp = ctypes.c_int(0)      # DWMNCRP_USEWINDOWSTYLE
            corner = ctypes.c_int(2)   # DWMWCP_ROUND
            backdrop = ctypes.c_int(0)  # DWMSBT_AUTO
            _DWM.DwmSetWindowAttribute(window, 2, ctypes.byref(ncp), ctypes.sizeof(ncp))
            _DWM.DwmSetWindowAttribute(window, 33, ctypes.byref(corner), ctypes.sizeof(corner))
            _DWM.DwmSetWindowAttribute(window, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
        except Exception:
            pass
        return ok
    try:
        ncp = ctypes.c_int(1)             # DWMNCRP_DISABLED
        corner = ctypes.c_int(1)          # DWMWCP_DONOTROUND
        border = ctypes.c_uint32(0xFFFFFFFE)  # DWMWA_COLOR_NONE
        backdrop = ctypes.c_int(1)        # DWMSBT_NONE
        _DWM.DwmSetWindowAttribute(window, 2, ctypes.byref(ncp), ctypes.sizeof(ncp))
        _DWM.DwmSetWindowAttribute(window, 33, ctypes.byref(corner), ctypes.sizeof(corner))
        _DWM.DwmSetWindowAttribute(window, 34, ctypes.byref(border), ctypes.sizeof(border))
        _DWM.DwmSetWindowAttribute(window, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
    except Exception:
        pass
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    gdi.CreateEllipticRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    gdi.CreateEllipticRgn.restype = ctypes.c_void_p
    gdi.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi.DeleteObject.restype = ctypes.c_int
    region = gdi.CreateEllipticRgn(1, 1, w, h)
    if not region:
        return False
    if _U32.SetWindowRgn(window, ctypes.c_void_p(region), 1):
        return True  # Windows owns the region after a successful call.
    gdi.DeleteObject(ctypes.c_void_p(region))
    return False


def _get_dpi_scale(hwnd):
    if not hwnd:
        return 1.0
    try:
        dpi = _U32.GetDpiForWindow(ctypes.c_void_p(hwnd))
        if dpi and dpi > 0:
            return float(dpi) / 96.0
    except Exception:
        pass
    return 1.0


def _set_overlay_layered_alpha(hwnd, alpha=255):
    if not hwnd:
        return
    try:
        GWL_EXSTYLE, WS_EX_LAYERED, LWA_ALPHA = -20, 0x80000, 0x02
        style = _U32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE)
        if not (style & WS_EX_LAYERED):
            _U32.SetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE, style | WS_EX_LAYERED)
        _U32.SetLayeredWindowAttributes(ctypes.c_void_p(hwnd), 0, int(max(60, min(255, alpha))), LWA_ALPHA)
    except Exception:
        pass


def set_click_through(hwnd, enabled):
    if not hwnd:
        return False
    try:
        GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT = -20, 0x80000, 0x20
        style = _U32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE)
        if enabled:
            style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        _U32.SetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE, style)
        return True
    except Exception:
        return False


def start_native_drag(hwnd, on_done=None, on_start=None, topmost=True, strict_workarea=False, edge_collapse=False, on_edge_hint=None):
    """原生 Win32 120Hz 物理拖动循环（独立 WinDLL，彻底隔离外部 argtypes 污染）。"""
    if not hwnd:
        if on_done:
            try:
                if edge_collapse:
                    on_done(None, None, "", None, False)
                else:
                    on_done(None, None)
            except Exception:
                pass
        return
    pt0 = _POINT()
    rc0 = _RECT()
    if not _U32.GetCursorPos(ctypes.byref(pt0)) or not _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc0)):
        if on_done:
            try:
                if edge_collapse:
                    on_done(None, None, "", None, False)
                else:
                    on_done(None, None)
            except Exception:
                pass
        return
    w = max(48, rc0.right - rc0.left)
    h = max(48, rc0.bottom - rc0.top)
    wx0, wy0 = rc0.left, rc0.top
    cx0, cy0 = pt0.x, pt0.y
    scale = _get_dpi_scale(hwnd)
    vk = 0x02 if _U32.GetSystemMetrics(23) else 0x01  # 兼容左手鼠标主键交换
    with _DRAG_SEQ_LOCK:
        seq = _DRAG_SEQ.get(hwnd, 0) + 1
        _DRAG_SEQ[hwnd] = seq
    if on_start:
        try:
            on_start()
        except Exception:
            pass

    def _loop():
        last_x, last_y = wx0, wy0
        moved = False
        edge_side = ""
        last_pt_y = cy0
        try:
            while _DRAG_SEQ.get(hwnd) == seq and (_U32.GetAsyncKeyState(vk) & 0x8000) != 0:
                pt = _POINT()
                if _U32.GetCursorPos(ctypes.byref(pt)):
                    last_pt_y = pt.y
                    dx, dy = pt.x - cx0, pt.y - cy0
                    if moved or abs(dx) >= 3 or abs(dy) >= 3:
                        moved = True
                        raw_x, raw_y = wx0 + dx, wy0 + dy
                        if edge_collapse:
                            work = get_rect_work_area(pt.x, pt.y, 1, 1)
                            wx, wy, ww, wh = work
                            max_peek = max(round(w * 0.38), round(120 * scale))
                            nx = int(max(wx - max_peek, min(wx + ww - w + max_peek, raw_x)))
                            ny = int(max(wy, min(max(wy, wy + wh - h), raw_y)))
                            new_side = overlay_edge_collapse_side(raw_x, w, work, scale, cursor_x=pt.x)
                            if new_side != edge_side:
                                edge_side = new_side
                                if on_edge_hint:
                                    try:
                                        on_edge_hint(edge_side)
                                    except Exception:
                                        pass
                        elif strict_workarea:
                            nx, ny = clamp_overlay_pos(raw_x, raw_y, w, h, pad=0)
                        else:
                            nx, ny = clamp_pos(raw_x, raw_y, w, h)
                        if nx != last_x or ny != last_y:
                            move_hwnd(hwnd, nx, ny, topmost=topmost)
                            last_x, last_y = nx, ny
                time.sleep(0.008)
        finally:
            if on_done:
                try:
                    if edge_collapse:
                        on_done(last_x, last_y, edge_side, last_pt_y, moved)
                    else:
                        on_done(last_x, last_y)
                except Exception:
                    pass

    threading.Thread(target=_loop, daemon=True).start()


def start_native_resize(hwnd, edge, min_w=1060, min_h=680):
    """无边框主窗口的 Win32 边缘/角点缩放循环。"""
    if not hwnd or not edge:
        return
    pt0 = _POINT()
    rc0 = _RECT()
    if not _U32.GetCursorPos(ctypes.byref(pt0)):
        return
    if not _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc0)):
        return
    scale = _get_dpi_scale(hwnd)
    mw = int(min_w * scale)
    mh = int(min_h * scale)
    l0, t0, r0, b0 = rc0.left, rc0.top, rc0.right, rc0.bottom
    cx0, cy0 = pt0.x, pt0.y
    vk = 0x02 if _U32.GetSystemMetrics(23) else 0x01

    def _loop():
        last = (l0, t0, r0 - l0, b0 - t0)
        while (_U32.GetAsyncKeyState(vk) & 0x8000) != 0:
            pt = _POINT()
            if _U32.GetCursorPos(ctypes.byref(pt)):
                dx, dy = pt.x - cx0, pt.y - cy0
                nl, nt, nr, nb = l0, t0, r0, b0
                if "w" in edge:
                    nl = min(r0 - mw, l0 + dx)
                if "e" in edge:
                    nr = max(l0 + mw, r0 + dx)
                if "n" in edge:
                    nt = min(b0 - mh, t0 + dy)
                if "s" in edge:
                    nb = max(t0 + mh, b0 + dy)
                cur = (nl, nt, nr - nl, nb - nt)
                if cur != last:
                    set_hwnd_rect(hwnd, *cur)
                    last = cur
            time.sleep(0.008)

    threading.Thread(target=_loop, daemon=True).start()


# ==================================================================== 本地 HTTP 静态服务
class _AssetHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        raw = unquote(path.split("?", 1)[0].split("#", 1)[0])
        if raw.startswith("/assets/"):
            rel = posixpath.normpath(raw[len("/assets/"):]).lstrip("/")
            if rel.startswith("..") or rel == "..":
                return os.path.join(ASSETS_DIR, "__forbidden__")
            cand = os.path.join(ASSETS_DIR, *rel.split("/"))
            if not os.path.exists(cand):
                bundled = os.path.join(_paths.BUNDLE_ROOT, "assets", *rel.split("/"))
                if os.path.exists(bundled):
                    return bundled
            return cand
        if raw in ("", "/"):
            return os.path.join(WEB_DIR, "index.html")
        rel = posixpath.normpath(raw.lstrip("/"))
        if rel.startswith("..") or rel == "..":
            return os.path.join(WEB_DIR, "__forbidden__")
        return os.path.join(WEB_DIR, *rel.split("/"))

    def end_headers(self):
        if self.path.startswith("/assets/"):
            self.send_header("Cache-Control", "public, max-age=604800, immutable")
        else:
            self.send_header("Cache-Control", "no-cache" if self.path.endswith((".html", ".js", ".css")) else "public, max-age=86400")
        super().end_headers()

    def guess_type(self, path):
        if path.endswith(".js"):
            return "application/javascript; charset=utf-8"
        if path.endswith(".css"):
            return "text/css; charset=utf-8"
        if path.endswith(".html"):
            return "text/html; charset=utf-8"
        t, _ = mimetypes.guess_type(path)
        return t or "application/octet-stream"

    def do_GET(self):
        raw = unquote(self.path.split("?", 1)[0].split("#", 1)[0])
        if raw == "/__lcu_asset":
            qs = parse_qs(urlsplit(self.path).query)
            asset_path = (qs.get("path") or [""])[0]
            if not chroma_store.is_valid_lcu_asset_path(asset_path):
                self.send_error(400)
                return
            data, mime = chroma_store.fetch_lcu_asset(core, asset_path)
            if not data:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime or "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=604800, immutable")
            self.end_headers()
            self.wfile.write(data)
            return
        if raw == "/__remote_asset":
            qs = parse_qs(urlsplit(self.path).query)
            remote_url = (qs.get("url") or [""])[0]
            if not recap_engine.is_allowed_remote_asset_url(remote_url):
                self.send_error(400)
                return
            data, mime = recap_engine.fetch_remote_asset_bytes(remote_url)
            if not data:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime or "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=604800")
            self.end_headers()
            self.wfile.write(data)
            return
        if raw.startswith("/__profileicon/"):
            sid = raw[len("/__profileicon/"):].strip("/")
            if not sid.isdigit():
                self.send_error(404)
                return
            port = tok = None
            try:
                got = core.find_lcu()
                if got:
                    port, tok = got
            except Exception:
                pass
            data, mime = AS.get().profile_icon_bytes(int(sid), port=port, token=tok)
            if not data:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime or "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=604800")
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def do_POST(self):
        raw = unquote(self.path.split("?", 1)[0].split("#", 1)[0])
        if raw.startswith("/__api/"):
            method_name = raw[len("/__api/"):].strip("/")
            api_obj = getattr(self.server, "_bridge_api", None)
            if not api_obj or method_name.startswith("_") or not hasattr(api_obj, method_name):
                self._send_json(404, {"ok": False, "error": f"未知接口: {method_name}"})
                return
            fn = getattr(api_obj, method_name)
            if not callable(fn):
                self._send_json(400, {"ok": False, "error": f"不可调用: {method_name}"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(body.decode("utf-8") or "{}")
                args = payload.get("args") if isinstance(payload, dict) else []
                if not isinstance(args, list):
                    args = []
                res = fn(*args)
                self._send_json(200, res)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return
        self.send_error(404)

    def _send_json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        pass


def start_http_server(bridge_api=None):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _AssetHandler)
    srv._bridge_api = bridge_api
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


# ==================================================================== 后端桥接 API
class BridgeAPI:
    def __init__(self, base_url=""):
        self.base_url = base_url
        self.cfg = _load_json(CONFIG_PATH, {
            "region": "HN1", "games": 5, "auto": True,
            "overlay_auto_start": True, "overlay_hide_ingame": True,
        })
        self.cfg["region"] = HS.normalize_region(self.cfg.get("region") or "HN1") or "HN1"
        self.cfg.setdefault("overlay_auto_start", True)
        self.cfg.setdefault("overlay_hide_ingame", True)
        self.cfg.setdefault("auto_jump_match", True)
        self.cfg.setdefault("active_chat_tpl_idx", 0)
        # 局内海克斯识别：**默认关闭**。原因见 docs/AUGMENT_OCR.md：
        # 国服 ACE 有因「叠加层 + 截图隐藏」终止游戏的先例（aramhex issue #4），
        # 所以做成显式开启，并且不给叠加层加 SetWindowDisplayAffinity。
        self.cfg.setdefault("augment_ocr_enabled", False)
        self.cfg.setdefault("augment_overlay_enabled", False)
        self.cfg.setdefault("tab_hud_enabled", False)
        self.cfg.setdefault("mood_hud_enabled", True)
        self.cfg.setdefault("mood_hud_pos", "client_center")
        self.cfg.setdefault("mood_hud_every_win", True)
        self.cfg.setdefault("mood_hud_loss_threshold", 3)
        self.cfg.setdefault("mood_hud_win_threshold", 4)
        self.cfg.setdefault("champ_select_overlay_enabled", True)
        self.cfg.setdefault("champ_select_overlay_bench", True)
        self.cfg.setdefault("champ_select_overlay_team", True)
        self.cfg.setdefault("champ_select_overlay_spells", True)
        self.cfg.setdefault("champ_select_overlay_offset_x", 0)
        self.cfg.setdefault("champ_select_overlay_offset_y", 0)
        self._cs_overlay = None
        self._cs_overlay_key = None
        self._cs_preview_until = 0.0
        self._last_mood_game_id = None
        self._manual_catalog_cache = None
        self._aug_ocr = None
        self._aug_bar = None
        self._aug_last = {}
        self._aug_state = {"state": "off", "detail": ""}
        self._picked_augments = []
        self._last_aug_cards = []
        self._last_aug_geo = None
        self._tab_hud_bar = None
        self._tab_hud_stop = threading.Event()
        self._tab_hud_thread = None
        self._live_cache = {"ts": 0.0, "raw": None}
        self._offer_active = False
        self._pending_pick = None
        self._pick_watch_stop = threading.Event()
        self._pick_watch_thread = None
        self._last_live_game_time = 0.0
        self._tab_preview_seq = 0
        self.me = None
        self.hx = None
        self.ctx = None
        self.auto = automation.Automation()
        self.auto.app = self
        self._scout_key = None
        self._score_dirty = False
        self._sync_endgame_ts = 0.0
        self._closing = threading.Event()
        self._main_win = None
        self._overlay_win = None
        self._overlay_visible = False
        self._overlay_ct = False
        self._overlay_ct_temp_unlocked = False
        self._overlay_dragging = False
        self._overlay_compact = False
        self._overlay_resume_rect = None
        self._overlay_orb_rect = None
        self._overlay_orb_side = "right"
        self._main_maximized = False
        self._main_restore_rect = None
        self._overlay_user_closed = False
        self._overlay_hidden_for_game = False
        self._last_phase = None
        self._lcu_connected = False
        self._lcu_port = None
        self._lcu_phase = None
        self._lcu_miss_streak = 0
        self._overlay_lock = threading.Lock()
        self._fx_enabled = False
        threading.Thread(target=self._overlay_ct_watcher, daemon=True).start()

    def set_main_window(self, win):
        self._main_win = win

    def _ensure_hx(self):
        if self.hx is None or not self.hx.loaded:
            self.hx = hexdata.load()
        return self.hx

    # ---------------------------------------------------------- 启动 & 状态
    def _probe_lcu_global(self, force=False):
        got = core.find_lcu(force=force)
        ph = None
        if got:
            port, tok = got
            ph = core.lcu_get(port, tok, "/lol-gameflow/v1/gameflow-phase", timeout=3.5)
            if ph is None:
                core.invalidate_lcu_cache()
                got = core.find_lcu(force=True)
                if got:
                    port, tok = got
                    ph = core.lcu_get(port, tok, "/lol-gameflow/v1/gameflow-phase", timeout=3.5)

        if got and ph is not None:
            self._lcu_miss_streak = 0
            port, tok = got
            connected = True
            phase = ph.strip('"') if isinstance(ph, str) else "None"
            prev_puuid = (self.me or {}).get("puuid") if isinstance(self.me, dict) else None
            if force or not (isinstance(self.me, dict) and self.me.get("name")) or self.me.get("port") != port:
                try:
                    m_now = core.lcu_self()
                    if isinstance(m_now, dict) and m_now.get("name"):
                        if m_now.get("icon"):
                            m_now["iconUrl"] = profile_icon_url(m_now.get("icon"))
                        self.me = m_now
                except Exception:
                    pass
            cur_puuid = (self.me or {}).get("puuid") if isinstance(self.me, dict) else None
            if cur_puuid and cur_puuid != prev_puuid:
                try:
                    det_reg = HS.detect_lcu_platform(core, port, tok)
                    if det_reg and det_reg != self.cfg.get("region"):
                        self.cfg["region"] = det_reg
                        _save_json(CONFIG_PATH, self.cfg)
                except Exception:
                    pass
        else:
            self._lcu_miss_streak = getattr(self, "_lcu_miss_streak", 0) + 1
            # 购买炫彩/拉目录期间 LCU 偶发短暂无响应时，容忍 1 次瞬时超时，不立即闪断顶栏状态
            if not force and self._lcu_connected and self._lcu_miss_streak < 2 and core._lcu_process_running():
                connected = True
                phase = self._lcu_phase
                port = self._lcu_port
            else:
                connected = False
                phase = None
                port = None
                self.me = None

        self._lcu_connected = connected
        self._lcu_port = port
        self._lcu_phase = phase
        return {
            "connected": connected,
            "phase": phase,
            "phaseCn": automation.PHASE_CN.get(phase, phase or ("大厅空闲" if connected else "未连接")),
            "port": port,
            "me": self.me,
        }

    def lcu_reconnect(self):
        lcu = self._probe_lcu_global(force=True)
        return {"ok": True, "lcu": lcu}

    def boot(self):
        try:
            hx = self._ensure_hx()
            try:
                BB.start_background_refresh()
            except Exception:
                pass
            try:
                def _init_public_catalog():
                    res = AS.ensure_public_catalog()
                    if res:
                        self.hx = hexdata.HexData().load()
                        self._manual_catalog_cache = None
                threading.Thread(target=_init_public_catalog, daemon=True).start()
            except Exception:
                pass
            try:
                threading.Thread(target=lambda: ACH.sync_from_lcu(core), daemon=True).start()
            except Exception:
                pass
            try:
                threading.Thread(target=lambda: AS.sync_cdragon_augments(force=False), daemon=True).start()
            except Exception:
                pass
            lcu = self._probe_lcu_global(force=True)
            got_lcu = core.find_lcu()
            if got_lcu:
                det_reg = HS.detect_lcu_platform(core, got_lcu[0], got_lcu[1])
                if det_reg and det_reg != self.cfg.get("region"):
                    self.cfg["region"] = det_reg
                    _save_json(CONFIG_PATH, self.cfg)
            try:
                self.auto.restart_if_enabled()
            except Exception:
                pass
            try:
                if self.cfg.get("augment_ocr_enabled"):
                    self.set_augment_ocr(True)
            except Exception:
                pass
            reg_code = self.cfg.get("region", "HN1")
            return {
                "ok": True,
                "me": self.me,
                "lcu": lcu,
                "cfg": self.cfg,
                "region": reg_code,
                "regionLabel": HS.region_label(reg_code),
                "regionOptions": HS.REGION_OPTIONS,
                "hxStats": hx.stats() if hx else {},
                "ramMb": ram_mb(),
                "fxEnabled": self._fx_enabled,
                "autoJumpMatch": bool(self.cfg.get("auto_jump_match", True)),
                "overlay": {"open": self._overlay_visible, "clickThrough": self._overlay_ct},
            }
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def poll_state(self):
        if self._closing.is_set():
            return {"ok": False}
        try:
            snap = self.auto.snapshot()
            prev_phase = self._last_phase
            lcu = self._probe_lcu_global(force=False)
            phase = lcu.get("phase")
            changed = False
            if lcu.get("connected"):
                self._apply_phase_overlay_policy(phase)
            else:
                self._last_phase = None
                self._hide_champ_select_overlay()
            if self.cfg.get("auto", True) and lcu.get("connected"):
                ctx = MU.read_from_lcu(core)
                if ctx:
                    phase = ctx.phase
                    # 除了「是不是同一局这些人」，还要看「谁拿了哪个英雄」：
                    # 选人阶段换英雄时 puuid 不变，只看 roster_key 会漏掉英雄变更，
                    # 浮窗就会一直显示换人前那套出装 / 海克斯。
                    same = (self.ctx and self.ctx.roster_key == ctx.roster_key
                            and self.ctx.lineup_key == ctx.lineup_key
                            and self.ctx.phase == ctx.phase
                            and len(self.ctx.my_team) == len(ctx.my_team)
                            and len(self.ctx.their_team) == len(ctx.their_team))
                    if not same:
                        self._prepare_ctx(ctx)
                        changed = True
                    elif phase == "ChampSelect" and self.ctx:
                        # 备战席/召唤师技能/分路/可选卡变更时同步刷新原生叠加层，不重跑侦查
                        self.ctx.bench_enabled = ctx.bench_enabled
                        self.ctx.bench_champions = ctx.bench_champions
                        self.ctx.my_slots = ctx.my_slots
                        self.ctx.local_cell_id = ctx.local_cell_id
                        self.ctx.allow_subset_picks = ctx.allow_subset_picks
                        self.ctx.subset_champions = ctx.subset_champions
                elif phase != "ChampSelect":
                    self._hide_champ_select_overlay()
            # 结算阶段自动后台同步战绩到离线缓存
            phase_changed = bool(phase and phase != prev_phase)
            if not self._closing.is_set() and phase_changed and phase in ("WaitingForStats", "PreEndOfGame", "EndOfGame"):
                now = time.time()
                if now - self._sync_endgame_ts > 15.0:
                    self._sync_endgame_ts = now
                    threading.Thread(
                        target=lambda: HS.get().sync_summoner_history(
                            core, puuid=None, count=15,
                            region=self.cfg.get("region", "HN1"), assets_mod=AS.get()),
                        daemon=True,
                    ).start()
            # 自动查分完成（或缓存先回填）后，把新数据推给前端与悬浮窗
            if self._score_dirty and self.ctx:
                self._score_dirty = False
                changed = True
            if lcu.get("connected") and phase == "ChampSelect" and self.ctx and self.ctx.phase == "ChampSelect":
                self._push_champ_select_overlay(self.ctx, force=changed)
            elif phase != "ChampSelect":
                self._hide_champ_select_overlay()
            return {
                "ok": True,
                "me": self.me if lcu.get("connected") else {"offline": True},
                "lcu": lcu,
                "region": self.cfg.get("region", "HN1"),
                "regionLabel": HS.region_label(self.cfg.get("region", "HN1")),
                "phase": phase,
                "prevPhase": prev_phase,
                "phaseChanged": phase_changed,
                "auto": snap,
                "ramMb": ram_mb(),
                "matchChanged": changed,
                "match": self._serialize_ctx(self.ctx) if changed else None,
                "overlay": {
                    "open": self._overlay_visible,
                    "clickThrough": self._overlay_ct,
                    "hiddenInGame": self._overlay_hidden_for_game,
                },
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def set_region(self, region):
        code = HS.normalize_region(region or "HN1") or "HN1"
        self.cfg["region"] = code
        _save_json(CONFIG_PATH, self.cfg)
        return {"ok": True, "region": code, "regionLabel": HS.region_label(code)}

    def set_fx(self, enabled):
        self._fx_enabled = bool(enabled)
        return {"ok": True, "fxEnabled": self._fx_enabled}

    def set_auto_jump(self, enabled):
        self.cfg["auto_jump_match"] = bool(enabled)
        _save_json(CONFIG_PATH, self.cfg)
        return {"ok": True, "autoJumpMatch": self.cfg["auto_jump_match"]}

    # ---------------------------------------------------------- 对局
    def _prepare_ctx(self, ctx):
        hx = self._ensure_hx()
        MU.enrich(ctx, hx)
        try:
            players.annotate(ctx)
        except Exception:
            pass
        try:
            players.record_match(ctx)
        except Exception:
            pass
        self.ctx = ctx
        self._maybe_scout(ctx)
        return ctx

    def _maybe_scout(self, ctx):
        puuids = ctx.all_puuids
        if len(puuids) < 2:
            return
        key = ctx.roster_key
        if key == self._scout_key:
            return
        self._scout_key = key

        def _apply_scout(out):
            if isinstance(out, dict) and out.get("status") in ("ok", "partial", "local"):
                if ctx is self.ctx:
                    ctx.scout = out
                    # 侦查（预组队 / 英雄使用 / 坑货评估）完成，立即推给前端与原生叠加层
                    self._score_dirty = True
                    if getattr(ctx, "phase", None) == "ChampSelect":
                        try:
                            self._push_champ_select_overlay(ctx, force=True)
                        except Exception:
                            pass

        def _w():
            try:
                out = players.analyze(
                    ctx, core,
                    region=self.cfg.get("region", "HN1"),
                    on_partial=_apply_scout,
                )
                _apply_scout(out)
            except Exception:
                pass

        threading.Thread(target=_w, daemon=True).start()

    def _serialize_ctx(self, ctx):
        if not ctx:
            return None
        a = AS.get()
        scout = getattr(ctx, "scout", None) or {}
        premade = scout.get("premade") or {}
        intel_map = scout.get("intel") or {}
        # 缓存兜底：玩家记录里没分，但缓存里有（比如上次查过、这次没重查），
        # 就直接用缓存值显示，避免「明明查过却显示 —」
        try:
            hs_obj = HS.get()
            score_map = hs_obj.all_scores_map()
            sums_map = hs_obj.data.get("summoners") or {}
        except Exception:
            score_map = {}
            sums_map = {}

        qid_bb = getattr(ctx, "queue_id", None)
        qnm_bb = getattr(ctx, "queue_name", "") or ""
        if qid_bb == 1700 or "竞技场" in qnm_bb:
            bb_mode = "ar"
        elif qid_bb in (900, 1900) or "无限火力" in qnm_bb or "乱斗" in qnm_bb and "无限" in qnm_bb:
            bb_mode = "urf"
        else:
            bb_mode = "aram"

        def fmt_team(team):
            out = []
            for p in team:
                cid = p.get("championId")
                pu = p.get("puuid") or ""
                g = premade.get(pu) if pu else None
                sc = p.get("score")
                tier = p.get("tier") or ""
                tcol = p.get("_tiercolor") or ""
                if sc is None and pu:
                    cs = score_map.get(pu) or {}
                    if isinstance(cs.get("score"), (int, float)):
                        sc = cs["score"]
                        tier = cs.get("tier") or tier
                        tcol = cs.get("tierColor") or tcol
                s_ic = p.get("profileIconId") or ((sums_map.get(pu) or {}).get("profileIconId") if pu else 0) or (self.me.get("icon") if (isinstance(self.me, dict) and ctx.me_puuid and pu == ctx.me_puuid) else 0)
                out.append({
                    "puuid": pu,
                    "championId": cid,
                    "heroName": p.get("heroName") or a.hero_name(cid) or "-",
                    "iconUrl": asset_url(a.hero_icon(cid)) if cid else "",
                    "summonerIconId": int(s_ic or 0),
                    "summonerIconUrl": profile_icon_url(s_ic),
                    "name": p.get("name") or pu[:10],
                    "tagLine": p.get("tagLine") or "",
                    "isMe": bool(ctx.me_puuid and pu == ctx.me_puuid),
                    "tag": p.get("_tag") or "",
                    "note": p.get("_note") or "",
                    "seen": p.get("_seen") or 0,
                    "premade": players.premade_text(g) if g else "",
                    "premadeGroup": g.get("groupId", 0) if g else 0,
                    "premadeColorIdx": g.get("colorIdx", 0) if g else 0,
                    "premadeWinRateTeam": bool(g.get("isWinrateTeam")) if g else False,
                    "premadeTeamWinRate": g.get("winRate") if g else None,
                    "premadeEmperorTeam": g.get("emperorTeam") if g else None,
                    "premadeDamageTeam": g.get("damageTeam") if g else None,
                    "premadeMates": g.get("names") or [] if g else [],
                    "intel": intel_map.get(pu) or None,
                    "score": sc,
                    "tier": tier,
                    "tierColor": tcol or "#A8A294",
                    "winRate": p.get("winRate"),
                    "pickRate": p.get("pickRate"),
                    "games": p.get("games"),
                    "damageType": p.get("damageType") or "",
                    "balanceBuffs": BB.get_buffs(cid, bb_mode) if cid else None,
                    "achieveBadge": ACH.badge_for(cid, bb_mode, ctx.me_puuid) if (cid and ctx.phase == "ChampSelect" and ctx.me_puuid and pu == ctx.me_puuid) else None,
                    "spell1Id": p.get("spell1Id"),
                    "spell2Id": p.get("spell2Id"),
                })
            return out

        return {
            "phase": ctx.phase,
            "gameId": ctx.game_id,
            "queueId": ctx.queue_id,
            "queueName": ctx.queue_name,
            "verdict": MU._verdict(ctx),
            "myTeam": fmt_team(ctx.my_team),
            "theirTeam": fmt_team(ctx.their_team),
            "alerts": scout.get("alerts") or [],
            "scoutStatus": scout.get("status") or "",
            "groupsCount": len(scout.get("groups") or []),
        }

    def detect_match(self):
        try:
            self._scout_key = None
            ctx = MU.read_from_lcu(core)
            if not ctx:
                return {"ok": False, "empty": True, "message": "当前未处于选人或对局中，请进入客户端对局后再读取"}
            self._prepare_ctx(ctx)
            return {"ok": True, "match": self._serialize_ctx(ctx)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 英雄 / 玩家详情
    def get_hero_detail(self, cid, puuid=None):
        try:
            cid = int(cid)
        except Exception:
            return {"ok": False, "error": "无效英雄 ID"}
        a = AS.get()
        hx = self._ensure_hx()
        c = a.champion(cid) or {}
        hd = hx.hero(cid) or {}

        # 出装带图标
        bb = hx.build(cid) or {}
        build_out = {}
        for key in ("starter", "core", "boots", "optional"):
            arr = []
            for it in (bb.get(key) or []):
                iid = it.get("id")
                arr.append({
                    "id": iid,
                    "name": it.get("name") or str(iid),
                    "price": it.get("price") or hx.item_price(iid) or "",
                    "iconUrl": asset_url(a.item_icon(iid)) if iid else "",
                })
            if arr:
                build_out[key] = arr

        # 海克斯带图标
        mu = hx.matchup_for(cid) or {}
        def fmt_aug(items):
            res = []
            for r in (items or []):
                rar = r.get("rarity") or ""
                p = a.augment_icon(r.get("id")) or a.augment_icon(r.get("name"))
                res.append({
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "coef": r.get("coef"),
                    "rarity": rar,
                    "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                    "iconUrl": asset_url(p),
                })
            return res

        # 单英雄海克斯推荐（优先 AramHex，HexMayhem 补缺）
        tencent_rec = {}
        bad_aug_out = []
        core_builds_out = []
        recommended_items_out = []
        try:
            import augment_stats as AGS
            import synergy_runtime as SYNR
            syn_hero = SYNR.hero_synergy(cid) or {}
            _, syn_aug_by_id, _ = SYNR.load_synergy_data()
            syn_aug_items = syn_hero.get("augmentItems") or {}
            syn_pairs = syn_hero.get("derivedPairs") or {}
            syn_gems = {str(g.get("augmentId")) for g in (syn_hero.get("bandGems") or [])}
            for ri in (syn_hero.get("recommendedItems") or [])[:8]:
                ri_id = ri.get("itemId")
                recommended_items_out.append({
                    "id": ri_id,
                    "name": ri.get("name") or hx.item_name(ri_id) or str(ri_id),
                    "games": ri.get("games") or 0,
                    "winRate": ri.get("winRate"),
                    "deltaWinRate": ri.get("deltaWinRate"),
                    "iconUrl": asset_url(a.item_icon(ri_id)) if ri_id else "",
                })
            grouped = AGS.recommend_grouped(cid, per_tier=4)
            for tname, rows in grouped.items():
                formatted_rows = []
                for r in rows:
                    aid_str = str(r.get("augmentId") or "")
                    syn_list = syn_aug_items.get(aid_str) or (r.get("synergyItems") or [])
                    pair_list = []
                    for pe in (syn_pairs.get(aid_str) or [])[:3]:
                        pid_str = str(pe.get("augmentId") or "")
                        pair_list.append({
                            "id": pe.get("augmentId"),
                            "name": (syn_aug_by_id.get(pid_str) or {}).get("name") or pid_str,
                            "reasons": pe.get("reasons") or [],
                            "score": pe.get("score"),
                            "kind": pe.get("kind") or "derived",
                        })
                    formatted_rows.append({
                        "id": r.get("augmentId"),
                        "name": r.get("name") or "",
                        "rarity": r.get("rarity") or tname,
                        "rarityColor": RARITY_COLOR.get(r.get("rarity") or tname, "#C8AA6E"),
                        "pickRate": r.get("pickRate") or 0,
                        "winRate": r.get("winRate"),
                        "deltaWinRate": r.get("deltaWinRate"),
                        "smoothDelta": r.get("smoothDelta"),
                        "games": r.get("games"),
                        "grade": r.get("grade") or "",
                        "source": r.get("source") or "hero",
                        "score": r.get("score"),
                        "rank": r.get("rank"),
                        "isBandGem": aid_str in syn_gems,
                        "derivedPairs": pair_list,
                        "iconUrl": asset_url(r.get("iconPath")) if r.get("iconPath") else "",
                        "synergyItems": [{
                            "id": si.get("itemId"),
                            "name": si.get("name") or hx.item_name(si.get("itemId")) or str(si.get("itemId")),
                            "games": si.get("games") or 0,
                            "winRate": si.get("winRate"),
                            "deltaWinRate": si.get("deltaVsControl") if si.get("deltaVsControl") is not None else si.get("deltaWinRate"),
                            "deltaVsControl": si.get("deltaVsControl"),
                            "iconUrl": asset_url(a.item_icon(si.get("itemId"))) if si.get("itemId") else "",
                        } for si in syn_list[:3]],
                    })
                tencent_rec[tname] = formatted_rows
            for r in AGS.avoid(cid, limit=4):
                rar = r.get("rarity") or ""
                bad_aug_out.append({
                    "id": r.get("augmentId"),
                    "name": r.get("name") or "",
                    "rarity": rar,
                    "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                    "winRate": r.get("winRate"),
                    "deltaWinRate": r.get("deltaWinRate"),
                    "games": r.get("games"),
                    "grade": r.get("grade") or "",
                    "coef": r.get("deltaWinRate") or 0,
                    "source": r.get("source") or "mayhem",
                    "iconUrl": asset_url(r.get("iconPath")) if r.get("iconPath") else "",
                })
            for cb in AGS.core_builds(cid, limit=4, cache_only=True):
                c_items = []
                for iid in (cb.get("items") or []):
                    c_items.append({
                        "id": iid,
                        "name": hx.item_name(iid) or str(iid),
                        "iconUrl": asset_url(a.item_icon(iid)) if iid else "",
                    })
                if c_items:
                    core_builds_out.append({
                        "items": c_items,
                        "games": cb.get("games") or 0,
                        "winRate": cb.get("winRate"),
                        "pickRate": cb.get("pickRate"),
                    })
        except Exception:
            tencent_rec = {}
            bad_aug_out = []
            core_builds_out = []

        # 技能
        spells = []
        player_obj = None
        if self.ctx:
            for p in (self.ctx.my_team + self.ctx.their_team):
                if (puuid and p.get("puuid") == puuid) or (not puuid and p.get("championId") == cid):
                    player_obj = p
                    break
        if player_obj and (player_obj.get("spell1Id") or player_obj.get("spell2Id")):
            for sid in (player_obj.get("spell1Id"), player_obj.get("spell2Id")):
                if sid:
                    spells.append({"id": sid, "name": "", "iconUrl": asset_url(a.spell_icon(sid))})
        else:
            for sid, snm in _aram_spells_for(c.get("roles")):
                spells.append({"id": sid, "name": snm, "iconUrl": asset_url(a.spell_icon(sid))})

        dmg = (hx.hero_damage or {}).get(str(cid)) or {}
        so = hx.skill_order(cid)

        prof = None
        if puuid:
            tg = players.get_tag(puuid)
            scout = getattr(self.ctx, "scout", None) or {}
            usage_raw = (scout.get("usage") or {}).get(puuid) or []
            usage = []
            for u in usage_raw[:5]:
                ucid = u.get("championId")
                usage.append({
                    "championId": ucid,
                    "heroName": a.hero_name(ucid) or str(ucid),
                    "iconUrl": asset_url(a.hero_icon(ucid)) if ucid else "",
                    "games": u.get("games") or 0,
                    "wins": u.get("wins"),
                })
            prof = {
                "puuid": puuid,
                "name": (player_obj or {}).get("name") or "",
                "tagLine": (player_obj or {}).get("tagLine") or "",
                "tag": tg.get("tag") or "",
                "note": tg.get("note") or "",
                "seen": (player_obj or {}).get("_seen") or 0,
                "score": (player_obj or {}).get("score"),
                "tier": (player_obj or {}).get("tier") or "",
                "usage": usage,
            }

        return {
            "ok": True,
            "id": cid,
            "name": c.get("name") or hd.get("name") or str(cid),
            "title": c.get("title") or "",
            "roles": c.get("roles") or [],
            "iconUrl": asset_url(a.hero_icon(cid)),
            "splashUrl": asset_url(a.hero_splash(cid)),
            "winRate": c.get("win_rate") if c.get("win_rate") is not None else hd.get("win_rate"),
            "pickRate": c.get("pick_rate") if c.get("pick_rate") is not None else hd.get("pick_rate"),
            "games": c.get("games") or hd.get("games") or 0,
            "damage": {
                "physical": round((dmg.get("physical") or 0) * 100),
                "magic": round((dmg.get("magic") or 0) * 100),
                "dpm": round(dmg["damagePerMinute"]) if dmg.get("damagePerMinute") else 0,
            } if dmg else None,
            "spells": spells,
            "build": build_out,
            "coreBuilds": core_builds_out,
            "recommendedItems": recommended_items_out,
            "balanceBuffs": BB.get_buffs(cid, "aram"),
            "skillOrder": so,
            "goodAugments": fmt_aug(mu.get("good")),
            "badAugments": bad_aug_out or fmt_aug(mu.get("bad")),
            "recommendedAugments": tencent_rec,
            "player": prof,
        }

    # ---------------------------------------------------------- 玩家标记
    def save_tag(self, puuid, name, tag, note):
        players.set_tag(puuid, tag=tag or "", note=note or "", name=name or "")
        if self.ctx:
            try:
                players.annotate_tags(self.ctx)
            except Exception:
                pass
        return {"ok": True, "match": self._serialize_ctx(self.ctx) if self.ctx else None}

    def clear_tag(self, puuid):
        players.clear_tag(puuid)
        if self.ctx:
            try:
                players.annotate_tags(self.ctx)
            except Exception:
                pass
        return {"ok": True, "match": self._serialize_ctx(self.ctx) if self.ctx else None}

    def get_encounters(self, q=""):
        rows = players.recent_players(200)
        kw = (q or "").strip().lower()
        if kw:
            rows = [
                r for r in rows
                if kw in (r.get("name") or "").lower()
                or kw in (r.get("tag") or "").lower()
                or kw in (r.get("note") or "").lower()
            ]
        a = AS.get()
        out = []
        for r in rows:
            champs = []
            for ch in (r.get("champions") or [])[:4]:
                cid = ch.get("championId")
                champs.append({
                    "id": cid,
                    "name": a.hero_name(cid) or str(cid),
                    "iconUrl": asset_url(a.hero_icon(cid)) if cid else "",
                    "games": ch.get("games") or 0,
                })
            out.append({
                "puuid": r.get("puuid"),
                "name": r.get("name") or (r.get("puuid") or "")[:10],
                "tag": r.get("tag") or "",
                "note": r.get("note") or "",
                "times": r.get("times") or 0,
                "last": r.get("last"),
                "champions": champs,
            })
        return {"ok": True, "rows": out, "stats": players.stats()}

    # ---------------------------------------------------------- 查询页
    # ---------------------------------------------------------- 图鉴 / 预测 / 实时数据
    def get_codex_list(self, q=""):
        a = AS.get()
        kw = (q or "").strip().lower()
        rows = []
        for c in a.champion_list:
            nm = c.get("name") or ""
            al = c.get("alias") or ""
            if kw and kw not in nm.lower() and kw not in al.lower():
                continue
            rows.append({
                "id": c["id"],
                "name": nm,
                "title": c.get("title") or "",
                "alias": al,
                "iconUrl": asset_url(a.hero_icon(c["id"])),
                "winRate": c.get("win_rate"),
                "pickRate": c.get("pick_rate"),
                "games": c.get("games") or 0,
                "roles": c.get("roles") or [],
            })
        return {"ok": True, "champions": rows}

    def predict_lineup(self, blue_ids, red_ids, prefer_local=True):
        try:
            blue = [int(x) for x in (blue_ids or []) if x]
            red = [int(x) for x in (red_ids or []) if x]
            if len(blue) != 5 or len(red) != 5 or len(set(blue + red)) != 10:
                return {"ok": False, "error": "蓝红双方需各选 5 个不重复英雄"}
            return LM.predict(blue, red, ally_side="blue")
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def predict_current(self, prefer_local=True):
        if not self.ctx:
            return {"ok": False, "error": "当前无对局，请先读取对局或手动选择 10 名英雄"}
        blue = [x.get("championId") for x in self.ctx.my_team if x.get("championId")]
        red = [x.get("championId") for x in self.ctx.their_team if x.get("championId")]
        return self.predict_lineup(blue, red, prefer_local=prefer_local)

    # ---------------------------------------------------------- 手册（全量目录 + 筛选）
    def get_manual_catalog(self):
        try:
            import augment_stats as AGS
            mayhem_sum = AGS.summary()
        except Exception:
            mayhem_sum = {}
        cache_key = (BB.patch(), mayhem_sum.get("snapshotAt"))
        if self._manual_catalog_cache and self._manual_catalog_cache[0] == cache_key:
            return self._manual_catalog_cache[1]

        hx = self._ensure_hx()
        a = AS.get()
        heroes = []
        for h in (hx.hero_list or []):
            nm = h.get("name") or ""
            cid = hx.champion_id(nm) or a.champion_id(nm)
            c = (a.champion(cid) if cid else None) or {}
            heroes.append({
                "id": cid,
                "name": nm,
                "title": c.get("title") or "",
                "alias": c.get("alias") or "",
                "roles": c.get("roles") or [],
                "iconUrl": asset_url(a.hero_icon(cid)) if cid else "",
                "winRate": h.get("win_rate") if h.get("win_rate") is not None else c.get("win_rate"),
                "pickRate": h.get("pick_rate") if h.get("pick_rate") is not None else c.get("pick_rate"),
                "games": h.get("games") or c.get("games") or 0,
            })
        heroes.sort(key=lambda x: -(x.get("winRate") or 0))
        n_heroes = max(1, len(heroes))
        for idx, hr in enumerate(heroes, 1):
            hr["rank"] = idx
            hr["tier"] = 1 if idx <= n_heroes * 0.15 else (2 if idx <= n_heroes * 0.40 else (3 if idx <= n_heroes * 0.75 else 4))
            cid = hr.get("id")
            top_items = []
            top_augs = []
            if cid:
                bb = hx.build(cid) or {}
                for it in (bb.get("core") or [])[:4]:
                    iid = it.get("id")
                    top_items.append({
                        "id": iid,
                        "name": it.get("name") or str(iid),
                        "iconUrl": asset_url(a.item_icon(iid)) if iid else "",
                    })
                try:
                    import augment_stats as AGS
                    for ag in AGS.recommend_top(cid, limit=3, cache_only=True):
                        rar = ag.get("rarity") or ""
                        top_augs.append({
                            "name": ag.get("name") or "",
                            "rarity": rar,
                            "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                            "winRate": ag.get("winRate"),
                            "deltaWinRate": ag.get("deltaWinRate"),
                            "grade": ag.get("grade") or "",
                            "source": ag.get("source") or "mayhem",
                            "iconUrl": asset_url(ag.get("iconPath")) if ag.get("iconPath") else "",
                        })
                except Exception:
                    top_augs = []
                if not top_augs:
                    mu = hx.matchup_for(cid) or {}
                    for ag in (mu.get("good") or [])[:2]:
                        rar = ag.get("rarity") or ""
                        p = a.augment_icon(ag.get("id")) or a.augment_icon(ag.get("name"))
                        top_augs.append({
                            "name": ag.get("name") or "",
                            "coef": ag.get("coef") or 0,
                            "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                            "iconUrl": asset_url(p) if p else "",
                        })
            hr["topItems"] = top_items
            hr["topAugments"] = top_augs
            hr["balanceBuffs"] = BB.get_buffs(cid, "aram") if cid else None

        rar_order = {"棱彩": 3, "黄金": 2, "金色": 2, "白银": 1, "银色": 1}
        augments = []
        for ag in (hx.augment_list or []):
            nm = ag.get("name") or ""
            rar = ag.get("rarity") or ""
            p = a.augment_icon(nm)
            augments.append({
                "name": nm,
                "rarity": rar or "未知",
                "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                "tier": ag.get("tier"),
                "winRate": None,
                "pickRate": None,
                "delta": None,
                "cov": None,
                "iconUrl": asset_url(p) if p else "",
                "stages": hx.augment_stage(nm) or [],
            })
        augments.sort(key=lambda x: (-rar_order.get(x["rarity"], 0), x["tier"] if x["tier"] is not None else 99, x["name"]))

        items = []
        for iid, nm2 in (hx.items or {}).items():
            if not nm2:
                continue
            pr = hx.item_price(iid)
            try:
                pr_num = int(pr) if pr not in (None, "") else 0
            except Exception:
                pr_num = 0
            items.append({
                "id": iid,
                "name": nm2,
                "price": pr_num,
                "iconUrl": asset_url(a.item_icon(iid)),
            })
        items.sort(key=lambda x: (-x["price"], x["name"]))

        try:
            import augment_stats as AGS
            mayhem_sum = AGS.summary()
        except Exception:
            mayhem_sum = {}
        stats_out = dict(hx.stats() or {})
        stats_out["balancePatch"] = BB.patch()
        payload = {
            "ok": True,
            "stats": stats_out,
            "liveMeta": {},
            "mayhemSummary": mayhem_sum,
            "heroes": heroes,
            "augments": augments,
            "items": items,
        }
        self._manual_catalog_cache = (cache_key, payload)
        return payload

    def refresh_balance_buffs(self):
        try:
            res = BB.refresh(force=True)
            self._manual_catalog_cache = None
            return {"ok": True, "patch": res.get("patch") or ""}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_achievement_wall(self, mode="arena", force_sync=False):
        try:
            hs = HS.get()
            puuid = (self.me or {}).get("puuid") or (hs.data or {}).get("selfPuuid") or ""
            if force_sync and core.find_lcu():
                try:
                    if mode == "hex_aram":
                        hs.sync_summoner_history(core, puuid=None, count=200, region=self.cfg.get("region", "HN1"), assets_mod=AS.get(), tag="q_2400")
                    elif mode == "aram":
                        hs.sync_summoner_history(core, puuid=None, count=100, region=self.cfg.get("region", "HN1"), assets_mod=AS.get(), tag="q_450")
                    elif mode == "arena":
                        hs.sync_summoner_history(core, puuid=None, count=120, region=self.cfg.get("region", "HN1"), assets_mod=AS.get(), tag="arena")
                    puuid = (self.me or {}).get("puuid") or (hs.data or {}).get("selfPuuid") or puuid
                except Exception:
                    pass
            res = ACH.build_wall(AS.get(), hs, puuid=puuid, mode=mode, core=core, force_sync=bool(force_sync))
            a = AS.get()
            for grp in ("champions", "bestChampions", "nemesisChampions"):
                for item in (res.get(grp) or []):
                    cid = item.get("id")
                    item["iconUrl"] = asset_url(a.hero_icon(cid)) if cid else ""
            return res
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def get_hero_mode_matches(self, cid, mode="arena", as_enemy=False):
        try:
            hs = HS.get()
            puuid = (self.me or {}).get("puuid") or (hs.data or {}).get("selfPuuid") or ""
            return ACH.get_hero_matches(
                AS.get(), hs, cid, puuid=puuid, mode=mode, as_enemy=bool(as_enemy), asset_url_fn=asset_url
            )
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def manual_search(self, q=""):
        hx = self._ensure_hx()
        a = AS.get()
        kw = (q or "").strip()
        if not kw:
            top = sorted([h for h in hx.hero_list if h.get("games")], key=lambda x: -(x.get("win_rate") or 0))[:12]
            top_rows = []
            for i, h in enumerate(top, 1):
                cid = hx.champion_id(h["name"])
                top_rows.append({
                    "rank": i, "id": cid, "name": h["name"],
                    "iconUrl": asset_url(a.hero_icon(cid)) if cid else "",
                    "winRate": h.get("win_rate") or 0,
                    "pickRate": h.get("pick_rate") or 0,
                    "games": h.get("games") or 0,
                })
            return {"ok": True, "mode": "overview", "stats": hx.stats(), "topHeroes": top_rows}

        cid = hx.champion_id(kw)
        if cid or hx.hero(kw) or hx.build(kw):
            if not cid:
                cm = hx.hero(kw)
                cid = hx.champion_id((cm or {}).get("name") or kw)
            if cid:
                return {"ok": True, "mode": "hero", "hero": self.get_hero_detail(cid)}

        aug = hx.augment(kw)
        if aug:
            nm = aug["name"]
            st = hx.augment_stage(nm) or []
            return {
                "ok": True, "mode": "augment",
                "augment": {
                    "name": nm,
                    "rarity": aug.get("rarity") or "?",
                    "rarityColor": RARITY_COLOR.get(aug.get("rarity"), "#C8AA6E"),
                    "tier": aug.get("tier"),
                    "iconUrl": asset_url(a.augment_icon(nm)),
                    "stages": st,
                },
            }

        fixed = hx.resolve(kw)
        if fixed and fixed != kw:
            return {"ok": True, "mode": "corrected", "from": kw, "to": fixed}

        for iid, nm2 in (hx.items or {}).items():
            if nm2 and kw in nm2:
                return {
                    "ok": True, "mode": "item",
                    "item": {
                        "id": iid, "name": nm2,
                        "price": hx.item_price(iid) or "",
                        "iconUrl": asset_url(a.item_icon(iid)),
                    },
                }
        return {"ok": False, "error": "未找到「%s」" % kw}

    # ---------------------------------------------------------- 自动化
    def get_automation(self):
        snap = self.auto.snapshot()
        cfg = dict(getattr(self.auto, "cfg", {}) or {})
        snap["cfg"] = cfg
        hx = self._ensure_hx()
        a = AS.get()
        prio = []
        for cid in (cfg.get("bench_priority") or []):
            prio.append({
                "id": cid,
                "name": a.hero_name(cid) or (hx.hero(cid) or {}).get("name") or ("#%s" % cid),
                "iconUrl": asset_url(a.hero_icon(cid)),
            })
        return {"ok": True, "snapshot": snap, "benchList": prio}

    def set_automation(self, key, val):
        self.auto.update(key, val)
        return self.get_automation()

    def set_bench_priority(self, cids):
        clean = []
        for x in (cids or []):
            try:
                cid = int(x)
                if 1 <= cid <= 999 and cid not in clean:
                    clean.append(cid)
            except Exception:
                pass
        self.auto.update("bench_priority", clean[:20])
        return self.get_automation()

    # ---------------------------------------------------------- 离线战绩缓存 & ELO 分析（LeagueAkari 风格）
    def history_init(self):
        try:
            hs = HS.get()
            st = hs.stats()
            pu = (self.me or {}).get("puuid") or st.get("selfPuuid") or ""
            prof = hs.build_profile(pu, AS.get(), asset_url, limit=800, compact=True) if pu else None
            if isinstance(self.me, dict) and self.me.get("puuid") == pu and isinstance(prof, dict):
                s = prof.setdefault("summoner", {})
                if not s.get("name"):
                    s["name"] = self.me.get("name") or ""
                    s["tagLine"] = self.me.get("tagLine") or ""
                    if self.me.get("iconUrl"):
                        s["iconUrl"] = self.me["iconUrl"]
                    s["region"] = self.cfg.get("region", "HN1")
                    s["regionLabel"] = HS.region_label(s["region"])
            return {"ok": True, "stats": st, "selfPuuid": pu, "profile": prof}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def history_sync(self, puuid=None, count=40, tag=None):
        try:
            hs = HS.get()
            if not puuid and core.find_lcu():
                try:
                    m_now = core.lcu_self()
                    if isinstance(m_now, dict) and m_now.get("name"):
                        if m_now.get("icon"):
                            m_now["iconUrl"] = profile_icon_url(m_now.get("icon"))
                        self.me = m_now
                except Exception:
                    pass
            res = hs.sync_summoner_history(
                core, puuid=puuid, count=count,
                region=self.cfg.get("region", "HN1"), assets_mod=AS.get(), tag=tag)
            if not res.get("ok"):
                return res
            if res.get("detectedRegion") and res["detectedRegion"] != self.cfg.get("region"):
                self.cfg["region"] = res["detectedRegion"]
                _save_json(CONFIG_PATH, self.cfg)
            target = res.get("puuid") or puuid or hs.stats().get("selfPuuid") or ""
            prof = hs.build_profile(target, AS.get(), asset_url, limit=800, compact=True) if target else None
            return {
                "ok": True, "offline": res.get("offline", False),
                "added": res.get("added", 0), "puuid": target,
                "source": res.get("source") or "lcu",
                "detectedRegion": res.get("detectedRegion"),
                "regionLabel": HS.region_label(self.cfg.get("region", "HN1")),
                "stats": res.get("stats"), "profile": prof,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def history_get_profile(self, puuid, sync_if_online=True):
        try:
            hs = HS.get()
            if not sync_if_online:
                profile = hs.build_profile(puuid, AS.get(), asset_url, limit=800, compact=True)
                return {"ok": True, "profile": profile, "stats": hs.stats()}
            if core.find_lcu():
                try:
                    hs.ensure_summoner_meta(core, puuid)
                except Exception:
                    pass
            prof = hs.build_profile(puuid, AS.get(), asset_url, limit=800, compact=True)
            if sync_if_online and len(prof.get("matches") or []) < 20:
                res = hs.sync_summoner_history(
                    core, puuid=puuid, count=40,
                    region=self.cfg.get("region", "HN1"), assets_mod=AS.get())
                if res.get("detectedRegion") and res["detectedRegion"] != self.cfg.get("region"):
                    self.cfg["region"] = res["detectedRegion"]
                    _save_json(CONFIG_PATH, self.cfg)
                prof = hs.build_profile(puuid, AS.get(), asset_url, limit=800, compact=True)
            else:
                rk = (prof.get("summoner") or {}).get("ranked") or {}
                if not rk or (time.time() - (rk.get("updated") or 0) > 1800):
                    if core.find_lcu():
                        hs.fetch_ranked_stats(core, puuid)
                        prof = hs.build_profile(puuid, AS.get(), asset_url, limit=800, compact=True)
            return {"ok": True, "profile": prof, "stats": hs.stats()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def history_get_match_detail(self, game_id):
        try:
            detail = HS.get().build_match_detail(game_id, AS.get(), asset_url)
            if detail is None:
                return {"ok": False, "error": "本地没有这局的详细战绩"}
            return {"ok": True, "detail": detail}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def history_refresh_ranked(self, puuid=None):
        try:
            hs = HS.get()
            target = puuid or hs.stats().get("selfPuuid") or (self.me or {}).get("puuid") or ""
            if not target:
                return {"ok": False, "error": "未指定召唤师"}
            if not core.find_lcu():
                return {"ok": False, "error": "客户端未运行，无法实时查询排位段位"}
            ranked = hs.fetch_ranked_stats(core, target)
            if not ranked:
                return {"ok": False, "error": "暂未获取到该玩家的排位段位"}
            prof = hs.build_profile(target, AS.get(), asset_url, limit=800, compact=True)
            return {"ok": True, "ranked": ranked, "profile": prof}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def history_search_player(self, query):
        try:
            return HS.get().lookup_summoner(core, query)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 近期状态与表现分析
    def review_self_summary(self, window=10, mode="all"):
        try:
            hs = HS.get()
            pu = (self.me or {}).get("puuid") or hs.stats().get("selfPuuid")
            res = hs.build_self_review(pu, window=int(window), mode=str(mode or "all"),
                                       assets_mod=AS.get(), asset_url_fn=asset_url)
            res["regionLabel"] = HS.region_label(self.cfg.get("region", "HN1"))
            return res
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def review_sync_deep(self, count=100):
        try:
            hs = HS.get()
            res = hs.sync_summoner_history(
                core, puuid=None, count=int(count or 100),
                region=self.cfg.get("region", "HN1"), assets_mod=AS.get())
            if not res.get("ok"):
                return res
            if res.get("detectedRegion") and res["detectedRegion"] != self.cfg.get("region"):
                self.cfg["region"] = res["detectedRegion"]
                _save_json(CONFIG_PATH, self.cfg)
            return {
                "ok": True,
                "offline": res.get("offline", False),
                "added": res.get("added", 0),
                "stats": res.get("stats"),
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 单局复盘
    def review_recent_games(self):
        try:
            hs = HS.get()
            puuid = (self.me or {}).get("puuid") or hs.stats().get("selfPuuid") or ""
            return {"ok": True, "puuid": puuid, "matches": hs.list_match_reviews(puuid, AS.get(), asset_url)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def review_from_game(self, game_id):
        try:
            return HS.get().build_match_review(game_id, AS.get(), asset_url)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 海斗回顾 & 分享卡片
    def recap_build(self, period="all", mode="all", puuid=None):
        try:
            hs = HS.get()
            target_pu = puuid or (self.me or {}).get("puuid") or hs.stats().get("selfPuuid") or ""
            return recap_engine.build_recap(
                hs,
                puuid=target_pu,
                period=str(period or "all"),
                mode=str(mode or "all"),
                assets_mod=AS.get(),
                asset_url_fn=asset_url,
                profile_url_fn=profile_icon_url,
                default_region=self.cfg.get("region", "HN1"),
                core=core,
            )
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def recap_save_png(self, data_url, filename=None, use_dialog=False):
        try:
            win = getattr(self, "_main_win", None)
            if use_dialog and win is not None:
                try:
                    import webview
                    save_name = os.path.basename(str(filename or "HaidouRecap.png"))
                    if not save_name.lower().endswith(".png"):
                        save_name += ".png"
                    default_dir = os.path.join(_paths.APP_ROOT, "exports", "recap")
                    _paths.ensure_dir(default_dir)
                    chosen = win.create_file_dialog(
                        webview.SAVE_DIALOG,
                        directory=default_dir,
                        save_filename=save_name,
                        file_types=("PNG 图片 (*.png)",),
                    )
                    if not chosen:
                        return {"ok": False, "cancelled": True}
                    out_path = chosen[0] if isinstance(chosen, (list, tuple)) else str(chosen)
                    raw = recap_engine.decode_data_url_png(data_url)
                    with open(out_path, "wb") as f:
                        f.write(raw)
                    return {"ok": True, "path": out_path, "dir": os.path.dirname(out_path), "bytes": len(raw)}
                except Exception:
                    pass
            return recap_engine.save_recap_png(data_url, filename=filename)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def recap_copy_png(self, data_url):
        try:
            return recap_engine.copy_png_to_clipboard_win(data_url)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def recap_open_exports(self):
        try:
            out_dir = os.path.join(_paths.APP_ROOT, "exports", "recap")
            _paths.ensure_dir(out_dir)
            os.startfile(out_dir)
            return {"ok": True, "dir": out_dir}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- GitHub 版本检查
    def check_update(self, force=False):
        try:
            cache_p = os.path.join(_paths.STATE_DIR, "update_check.json")
            return UPD.check_for_update(
                current_version=UPD.APP_VERSION,
                cache_path=cache_p,
                force=bool(force),
            )
        except Exception as e:
            return {"ok": False, "hasUpdate": False, "currentVersion": UPD.APP_VERSION, "error": str(e)}

    def open_release_url(self, url=None):
        import webbrowser
        target = str(url or UPD.RELEASES_URL).strip()
        if not target.startswith("https://github.com/"):
            target = UPD.RELEASES_URL
        try:
            webbrowser.open(target)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 公开数据同步
    def sync_all(self):
        try:
            out = {}
            out["ddragon"] = AS.sync_ddragon_catalog(force=True)
            out["gtimg"] = AS.get().sync_gtimg_augments(force=True)
            try:
                out["cdragon"] = AS.sync_cdragon_augments(force=True)
            except Exception as e:
                out["cdragon"] = {"ok": False, "error": str(e)}
            try:
                import augment_stats as AGS
                out["aramhex"] = AGS.fetch_all_mayhem(force=True, workers=6)
            except Exception as e:
                out["aramhex"] = {"ok": False, "error": str(e)}
            try:
                out["balance"] = BB.refresh(force=True)
            except Exception as e:
                out["balance"] = {"ok": False, "error": str(e)}
            self.hx = hexdata.HexData().load()
            self._manual_catalog_cache = None
            return {"ok": True, "result": out}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def sync_augments(self):
        try:
            out = AS.get().sync_gtimg_augments(force=True)
            self.hx = hexdata.load()
            return {"ok": True, "result": out}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def sync_tencent_stats(self, force=True):
        """拉腾讯官方的英雄×海克斯统计（173 英雄 / 约 24 秒 / 5 MB）。

        这是「官方统计推荐」的数据源；不拉也能用，只是推荐会退回本地对位系数。
        """
        try:
            import augment_stats as AGS
            t0 = time.time()
            res = AGS.fetch_all(force=bool(force), sleep=0.02)
            try:
                AGS.fetch_global(force=bool(force))
            except Exception:
                pass
            res["elapsedSeconds"] = round(time.time() - t0, 1)
            res["summary"] = AGS.summary()
            return {"ok": True, "result": res}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def sync_mayhem_stats(self, force=False):
        """检查 AramHex 全量胜率快照并缓存本地。"""
        try:
            import augment_stats as AGS
            res = AGS.fetch_all_mayhem(force=bool(force), workers=6)
            if res.get("refreshError"):
                return {"ok": False, "error": "AramHex 更新失败，继续使用本地快照：" + res["refreshError"]}
            res["summary"] = AGS.summary()
            return {"ok": True, "result": res}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_tencent_stats_status(self):
        try:
            import augment_stats as AGS
            return {"ok": True, "summary": AGS.summary()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 局内海克斯识别（OCR + 叠加层）
    def _aug_current_champion(self):
        """当前对局里我的英雄 ID，拿不到返回 None（ctx -> LCU session -> LiveClientData）。"""
        # 1) 内存 ctx
        try:
            if self.ctx and self.ctx.my_team:
                p = self.ctx.my_player()
                if p and p.get("championId"):
                    return int(p["championId"])
        except Exception:
            pass

        # 2) LCU 实时会话兜底
        try:
            got = core.find_lcu()
            if got:
                port, tok = got
                me = core.lcu_get(port, tok, "/lol-summoner/v1/current-summoner", timeout=2)
                me_pu = (me or {}).get("puuid") if isinstance(me, dict) else None
                gf = core.lcu_get(port, tok, "/lol-gameflow/v1/session", timeout=2)
                if isinstance(gf, dict) and me_pu:
                    gd = gf.get("gameData") or {}
                    for k in ("playerChampionSelections", "teamOne", "teamTwo"):
                        for p in (gd.get(k) or []):
                            if isinstance(p, dict) and p.get("puuid") == me_pu and p.get("championId"):
                                return int(p["championId"])
        except Exception:
            pass

        # 3) LiveClientData 兜底（同时比对 rawChampionName 与 championName）
        try:
            import ssl
            import urllib.request
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

            def _lcd(path):
                with urllib.request.urlopen("https://127.0.0.1:2999" + path, timeout=1.5, context=ctx) as r:
                    return json.loads(r.read())

            act = _lcd("/liveclientdata/activeplayer")
            all_p = _lcd("/liveclientdata/allplayers")
            cand_names = []
            if isinstance(act, dict):
                me_id = act.get("riotId") or act.get("summonerName") or ""
                if isinstance(all_p, list):
                    for pl in all_p:
                        if not isinstance(pl, dict):
                            continue
                        if me_id and (pl.get("riotId") == me_id or pl.get("summonerName") == me_id):
                            raw_nm = str(pl.get("rawChampionName") or "")
                            if raw_nm:
                                for pref in ("game_character_displayname_", "game_character_"):
                                    if raw_nm.lower().startswith(pref):
                                        raw_nm = raw_nm[len(pref):]
                                cand_names.append(raw_nm)
                            if pl.get("championName"):
                                cand_names.append(str(pl["championName"]))
                            break
                if act.get("championName"):
                    cand_names.append(str(act["championName"]))

            if cand_names:
                a = AS.get()
                cand_low = {x.strip().lower() for x in cand_names if x and x.strip()}
                for c in a.champion_list:
                    al = str(c.get("alias") or "").strip().lower()
                    nm = str(c.get("name") or "").strip().lower()
                    if (al and al in cand_low) or (nm and nm in cand_low):
                        return int(c.get("id"))
        except Exception:
            pass
        return None

    def _aug_on_result(self, cards, geo):
        """OCR 线程回调：查排名 + 画原生浮层推荐。"""
        try:
            names = [c.get("name") for c in cards if c.get("name")]
            info = {}
            cid = self._aug_current_champion()
            if names:
                try:
                    import augment_stats as AGS
                    info = AGS.rank_of(cid, names)
                    import live_winrate as LW
                    import synergy_runtime as SYNR
                    now = time.time()
                    if now - self._live_cache["ts"] >= 1.5 or self._live_cache["raw"] is None:
                        self._live_cache["raw"] = LW.fetch_allgamedata(timeout=0.8)
                        self._live_cache["ts"] = now
                    self._reset_picked_on_new_game(self._live_cache["raw"])
                    owned_items = SYNR.extract_my_owned_items(self._live_cache["raw"])
                    info = SYNR.enrich_augment_ranks(
                        cid, info,
                        picked_augments=self._picked_augments,
                        owned_items=owned_items,
                    )
                except Exception:
                    info = info or {}
            tier_rank = {}
            for nm, d in info.items():
                if d.get("rank"):
                    tier_rank[nm] = d["rank"]
            self._last_aug_cards = list(cards or [])
            self._last_aug_geo = dict(geo or {}) if isinstance(geo, dict) else None
            self._offer_active = any(c.get("matched") for c in (cards or ()))
            self._aug_last = {"cards": cards, "rank": tier_rank, "info": info,
                              "championId": cid, "picked": list(self._picked_augments),
                              "ts": time.time()}
            if self.cfg.get("augment_overlay_enabled"):
                box_list = [c.get("box") for c in cards if c.get("box")]
                cbox_list = [c.get("cardBox") for c in cards if c.get("cardBox")]
                if not cbox_list and isinstance(geo, dict):
                    cbox_list = geo.get("cardBoxes") or []
                origin = (geo or {}).get("origin") or (0, 0)
                if len(box_list) >= 3 or len(cbox_list) >= 3:
                    if self._aug_bar is None:
                        import augment_overlay as AOV
                        self._aug_bar = AOV.AugmentBar()
                    self._aug_bar.show(
                        box_list, cards, info=info,
                        card_boxes=cbox_list or None, origin=origin,
                    )
        except Exception as e:
            print("[augment] on_result 失败:", e)

    @staticmethod
    def _hit_test_card_at(cards, geo, px, py):
        """判断物理屏幕坐标 (px, py) 是否命中候选海克斯卡或卡底选择按钮。"""
        if not cards:
            return None
        ox, oy = ((geo or {}).get("origin") or (0, 0))
        lx, ly = px - ox, py - oy
        cboxes = (geo or {}).get("cardBoxes") or []
        for idx, c in enumerate(cards):
            bx = c.get("cardBox") or (cboxes[idx] if idx < len(cboxes) else None) or c.get("box")
            if not bx or len(bx) < 4:
                continue
            x, y, w, h = bx
            if x <= lx <= x + w and y <= ly <= y + int(h * 1.15):
                nm = str(c.get("name") or "").strip()
                if nm:
                    return nm
        return None

    def _capture_pending_pick(self, px=None, py=None):
        """左键点击瞬间记录候选海克斯（不直接入库，等选卡界面消失确认）。"""
        if not self._offer_active or not self._last_aug_cards:
            return None
        try:
            if px is None or py is None:
                pt = _POINT()
                if not _U32.GetCursorPos(ctypes.byref(pt)):
                    return None
                px, py = pt.x, pt.y
            hit = self._hit_test_card_at(self._last_aug_cards, self._last_aug_geo, px, py)
            if hit:
                self._pending_pick = {"name": hit, "ts": time.time()}
                return hit
        except Exception:
            pass
        return None

    def _start_pick_click_watcher(self):
        if self._pick_watch_thread is not None and self._pick_watch_thread.is_alive():
            return
        self._pick_watch_stop.clear()

        def _loop():
            VK_LBUTTON = 0x01
            was_down = False
            while not self._pick_watch_stop.is_set() and not self._closing.is_set():
                if not self._offer_active:
                    was_down = False
                    self._pick_watch_stop.wait(0.15)
                    continue
                down = bool(_U32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
                if down and not was_down:
                    self._capture_pending_pick()
                was_down = down
                self._pick_watch_stop.wait(0.025)

        self._pick_watch_thread = threading.Thread(target=_loop, daemon=True)
        self._pick_watch_thread.start()

    def _stop_pick_click_watcher(self):
        self._pick_watch_stop.set()
        self._offer_active = False
        self._pending_pick = None

    def _aug_on_state(self, st):
        prev_state = (self._aug_state or {}).get("state")
        self._aug_state = st
        cur_state = st.get("state")
        if cur_state == "no_game":
            self._picked_augments = []
            self._last_aug_cards = []
            self._pending_pick = None
            self._offer_active = False
        elif prev_state == "hit" and cur_state in ("scanning", "miss", "idle"):
            self._offer_active = False
            pend = self._pending_pick
            self._pending_pick = None
            if pend and (time.time() - float(pend.get("ts") or 0.0)) <= 2.5:
                nm = pend.get("name")
                if nm and nm not in self._picked_augments:
                    self._picked_augments.append(nm)
                    self._picked_augments = self._picked_augments[:4]
        elif cur_state != "hit":
            self._offer_active = False
        # 界面消失 -> 收起 badge
        if cur_state in ("scanning", "no_game", "no_wgc", "miss", "idle"):
            if self._aug_bar is not None:
                try:
                    self._aug_bar.hide_all()
                except Exception:
                    pass

    def set_picked_augments(self, items):
        """手动同步本局已选海克斯（ID 或中文名列表，最多 4 张）。"""
        clean = []
        for x in (items or ()):
            s = str(x or "").strip()
            if s and s not in clean:
                clean.append(s)
        self._picked_augments = clean[:4]
        return {"ok": True, "picked": list(self._picked_augments)}

    def _reset_picked_on_new_game(self, live_raw):
        """检测到 2999 游戏时间回退时判定为新对局，自动清空上局已选海克斯。"""
        if not isinstance(live_raw, dict):
            return False
        try:
            gt = float(((live_raw.get("gameData") or {}).get("gameTime")) or 0.0)
        except (TypeError, ValueError):
            return False
        reset = False
        if gt > 0 and gt < 25.0 and self._last_live_game_time > 60.0:
            self._picked_augments = []
            self._pending_pick = None
            reset = True
        if gt > 0:
            self._last_live_game_time = gt
        return reset

    def get_live_tab_hud(self):
        """获取当前局内动态胜率 + 8 投指数 + 连携出装数据。"""
        try:
            import live_winrate as LW
            import synergy_runtime as SYNR
            cid = self._aug_current_champion()
            now = time.time()
            if now - self._live_cache["ts"] >= 1.5 or self._live_cache["raw"] is None:
                self._live_cache["raw"] = LW.fetch_allgamedata()
                self._live_cache["ts"] = now
            raw = self._live_cache["raw"]
            self._reset_picked_on_new_game(raw)
            prior = 0.50
            try:
                if self.ctx and getattr(self.ctx, "lineup", None):
                    p = self.ctx.lineup.get("myWinProb")
                    if p is not None:
                        prior = float(p)
            except Exception:
                pass
            payload = SYNR.build_tab_hud_payload(
                cid,
                picked_augments=self._picked_augments,
                prior_winrate=prior,
                live_raw=raw,
            )
            return {"ok": True, **payload}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _is_game_foreground(self):
        """检查游戏主窗口是否处于前台，返回 (is_fg, origin, win_size)。"""
        try:
            hwnd = _U32.GetForegroundWindow()
            if not hwnd:
                return False, None, None
            cls_buf = ctypes.create_unicode_buffer(128)
            ttl_buf = ctypes.create_unicode_buffer(256)
            _U32.GetClassNameW(ctypes.c_void_p(hwnd), cls_buf, 128)
            _U32.GetWindowTextW(ctypes.c_void_p(hwnd), ttl_buf, 256)
            if cls_buf.value != "RiotWindowClass" and "League of Legends (TM) Client" not in ttl_buf.value:
                return False, None, None
            rc = _RECT()
            if not _U32.GetClientRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
                return True, None, None
            pt = _POINT(0, 0)
            _U32.ClientToScreen(ctypes.c_void_p(hwnd), ctypes.byref(pt))
            return True, (int(pt.x), int(pt.y)), (int(rc.right - rc.left), int(rc.bottom - rc.top))
        except Exception:
            return False, None, None

    def _start_tab_hud_watcher(self):
        if self._tab_hud_thread is not None and self._tab_hud_thread.is_alive():
            return
        self._tab_hud_stop.clear()

        def _loop():
            VK_TAB = 0x09
            shown = False
            while not self._tab_hud_stop.is_set() and not self._closing.is_set():
                if not self.cfg.get("tab_hud_enabled"):
                    if shown and self._tab_hud_bar is not None:
                        self._tab_hud_bar.hide()
                        shown = False
                    self._tab_hud_stop.wait(1.0)
                    continue

                is_fg, origin, win_size = self._is_game_foreground()
                if not is_fg:
                    if shown and self._tab_hud_bar is not None:
                        self._tab_hud_bar.hide()
                        shown = False
                    self._tab_hud_stop.wait(0.4)
                    continue

                pressed = bool(_U32.GetAsyncKeyState(VK_TAB) & 0x8000)
                if pressed:
                    res = self.get_live_tab_hud()
                    if res.get("ok") and (res.get("live") or res.get("synergyItems") or res.get("nextCoreItems")):
                        if self._tab_hud_bar is None:
                            import augment_overlay as AOV
                            self._tab_hud_bar = AOV.TabHudBar()
                        self._tab_hud_bar.show(res, origin=origin, win_size=win_size)
                        shown = True
                    self._tab_hud_stop.wait(0.25)
                else:
                    if shown and self._tab_hud_bar is not None:
                        self._tab_hud_bar.hide()
                        shown = False
                    self._tab_hud_stop.wait(0.06)

        self._tab_hud_thread = threading.Thread(target=_loop, daemon=True)
        self._tab_hud_thread.start()

    def _stop_tab_hud_watcher(self):
        self._tab_hud_stop.set()
        if self._tab_hud_bar is not None:
            try:
                self._tab_hud_bar.hide()
                self._tab_hud_bar.destroy()
            except Exception:
                pass
            self._tab_hud_bar = None

    def set_augment_ocr(self, enabled, overlay=None):
        """开关局内海克斯识别。overlay 不传则沿用配置。"""
        try:
            enabled = bool(enabled)
            if overlay is not None:
                self.cfg["augment_overlay_enabled"] = bool(overlay)
            self.cfg["augment_ocr_enabled"] = enabled
            _save_json(CONFIG_PATH, self.cfg)

            if enabled:
                if self._aug_ocr is None:
                    import augment_ocr as AO
                    hx = self._ensure_hx()
                    self._aug_ocr = AO.AugmentOCR(
                        hx, on_result=self._aug_on_result,
                        on_state=self._aug_on_state,
                        save_debug=False)
                self._aug_ocr.start()
                self._start_pick_click_watcher()
                if not self.cfg.get("augment_overlay_enabled") and self._aug_bar is not None:
                    try:
                        self._aug_bar.hide_all()
                    except Exception:
                        pass
            else:
                self._stop_pick_click_watcher()
                if self._aug_ocr is not None:
                    self._aug_ocr.stop()
                if self._aug_bar is not None:
                    try:
                        self._aug_bar.hide_all()
                        self._aug_bar.destroy()
                    except Exception:
                        pass
                    self._aug_bar = None
            return {"ok": True,
                    "ocr": bool(self.cfg.get("augment_ocr_enabled")),
                    "overlay": bool(self.cfg.get("augment_overlay_enabled"))}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def set_tab_hud(self, enabled):
        """独立开关按住 Tab 显示的动态胜率与连携出装浮层。"""
        try:
            enabled = bool(enabled)
            self.cfg["tab_hud_enabled"] = enabled
            _save_json(CONFIG_PATH, self.cfg)
            if enabled:
                self._start_tab_hud_watcher()
            else:
                self._stop_tab_hud_watcher()
            return {"ok": True, "tabHud": enabled}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def preview_tab_hud(self, seconds=4.0):
        """在屏幕上预览 Hextech Tab 扩展条（默认 4 秒，无需进对局即可检查样式与位置）。"""
        try:
            dur = max(1.5, min(10.0, float(seconds or 4.0)))
            import augment_overlay as AOV
            import live_winrate as LW
            import synergy_runtime as SYNR

            raw = LW.fetch_allgamedata(timeout=1.0)
            cid = self._aug_current_champion() if raw else None
            picked = list(self._picked_augments)
            if not raw:
                cid = cid or 157
                picked = picked or ["3081"]
                raw = {
                    "activePlayer": {"riotId": "Preview#CN1", "currentGold": 1850.0},
                    "allPlayers": [
                        {"riotId": "Preview#CN1", "team": "ORDER", "level": 10, "isDead": False,
                         "scores": {"kills": 6, "deaths": 3, "assists": 8}, "items": [{"itemID": 3032, "count": 1}]},
                        {"riotId": "Enemy#CN1", "team": "CHAOS", "level": 9, "isDead": False,
                         "scores": {"kills": 3, "deaths": 6, "assists": 4}, "items": [{"itemID": 3032, "count": 1}]},
                    ],
                    "gameData": {"gameTime": 495.0, "gameMode": "KIWI"},
                    "events": {"Events": []},
                }
            payload = SYNR.build_tab_hud_payload(cid, picked_augments=picked, prior_winrate=0.52, live_raw=raw)
            is_fg, origin, win_size = self._is_game_foreground()
            self._tab_preview_seq += 1
            my_seq = self._tab_preview_seq

            def _run():
                if self._tab_hud_bar is None:
                    self._tab_hud_bar = AOV.TabHudBar()
                self._tab_hud_bar.show(
                    payload,
                    origin=origin if is_fg else None,
                    win_size=win_size if is_fg else None,
                )
                self._closing.wait(dur)
                if self._tab_hud_bar is not None and my_seq == self._tab_preview_seq:
                    fg_now, _, _ = self._is_game_foreground()
                    tab_down = bool(self.cfg.get("tab_hud_enabled") and fg_now and (_U32.GetAsyncKeyState(0x09) & 0x8000))
                    if not tab_down:
                        self._tab_hud_bar.hide()

            threading.Thread(target=_run, daemon=True).start()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_synergy_summary(self):
        """读取本地海克斯协同与装备联动库 manifest 摘要。"""
        try:
            mp = os.path.join(_paths.ASSETS_DIR, "synergy_data", "manifest.json")
            if not os.path.isfile(mp):
                return {"ok": True, "exists": False}
            with open(mp, "r", encoding="utf-8") as f:
                m = json.load(f)
            return {"ok": True, "exists": True, **m}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def sync_synergy_data(self):
        """拉取最新 AramHex 公开表并重新生成本地海克斯协同与装备联动库。"""
        try:
            import preprocess_synergy as PS
            cache_dir = os.path.join(_paths.ASSETS_DIR, "synergy_raw")
            out_dir = os.path.join(_paths.ASSETS_DIR, "synergy_data")
            PS.run(cache_dir=cache_dir, out_dir=out_dir)
            return self.get_synergy_summary()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_augment_status(self):
        try:
            snap = self._aug_ocr.snapshot() if self._aug_ocr else {}
            return {
                "ok": True,
                "enabled": bool(self.cfg.get("augment_ocr_enabled")),
                "overlay": bool(self.cfg.get("augment_overlay_enabled")),
                "tabHud": bool(self.cfg.get("tab_hud_enabled")),
                "pickedAugments": list(self._picked_augments),
                "running": bool(self._aug_ocr and self._aug_ocr.is_running()),
                "state": self._aug_state.get("state") or "off",
                "detail": self._aug_state.get("detail") or "",
                "frames": snap.get("frames", 0),
                "hits": snap.get("hits", 0),
                "errors": snap.get("errors") or [],
                "last": self._aug_last or {},
                "dpiScale": self._aug_dpi_scale(),
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _aug_dpi_scale(self):
        """物理/逻辑缩放，给前端显示（150% 屏上叠加层依赖它换算坐标）。"""
        try:
            import augment_overlay as AOV
            return round(AOV.dpi_scale(), 4)
        except Exception:
            return 1.0

    # ---------------------------------------------------------- 悬浮窗（防飞出 + 自启 + 游戏内自动隐藏）
    def set_overlay_window(self, win):
        self._overlay_win = win

    def set_overlay_prefs(self, auto_start, hide_ingame):
        self.cfg["overlay_auto_start"] = bool(auto_start)
        self.cfg["overlay_hide_ingame"] = bool(hide_ingame)
        _save_json(CONFIG_PATH, self.cfg)
        return {
            "ok": True,
            "overlay_auto_start": self.cfg["overlay_auto_start"],
            "overlay_hide_ingame": self.cfg["overlay_hide_ingame"],
        }

    def set_mood_hud(self, enabled, position=None, every_win=None):
        self.cfg["mood_hud_enabled"] = bool(enabled)
        if position in MH.VALID_POSITIONS:
            self.cfg["mood_hud_pos"] = position
        if every_win is not None:
            self.cfg["mood_hud_every_win"] = bool(every_win)
        _save_json(CONFIG_PATH, self.cfg)
        return {
            "ok": True,
            "mood_hud_enabled": self.cfg["mood_hud_enabled"],
            "mood_hud_pos": self.cfg["mood_hud_pos"],
            "mood_hud_every_win": bool(self.cfg.get("mood_hud_every_win", True)),
        }

    def preview_mood_hud(self, kind="win"):
        try:
            pos = self.cfg.get("mood_hud_pos", "client_center")
            if kind == "hot":
                MH.maybe_notify_streak(5, enabled=True, position=pos, win_threshold=4, every_win=True, kda_text="金克丝 16/4/19")
            elif kind == "win":
                MH.maybe_notify_streak(1, enabled=True, position=pos, every_win=True, kda_text="亚索 12/2/16")
            else:
                MH.maybe_notify_streak(-3, enabled=True, position=pos, loss_threshold=3)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 选人阶段原生绘制
    def _ensure_cs_overlay(self):
        if self._cs_overlay is None:
            import champ_select_overlay as CSO
            ov = CSO.ChampSelectOverlay()
            ov.set_options(
                enabled=bool(self.cfg.get("champ_select_overlay_enabled", True)),
                bench=bool(self.cfg.get("champ_select_overlay_bench", True)),
                team=bool(self.cfg.get("champ_select_overlay_team", True)),
                spells=bool(self.cfg.get("champ_select_overlay_spells", True)),
                offset_x=int(self.cfg.get("champ_select_overlay_offset_x") or 0),
                offset_y=int(self.cfg.get("champ_select_overlay_offset_y") or 0),
            )
            self._cs_overlay = ov
        return self._cs_overlay

    def _hide_champ_select_overlay(self):
        if time.time() < getattr(self, "_cs_preview_until", 0.0):
            return
        self._cs_overlay_key = None
        if self._cs_overlay is not None:
            try:
                self._cs_overlay.hide_all()
            except Exception:
                pass

    def _build_cs_overlay_payload(self, ctx):
        import spell_stats as SPS

        a = AS.get()
        hx = self._ensure_hx()
        mode = SPS.mode_from_queue(
            getattr(ctx, "queue_id", None),
            getattr(ctx, "queue_name", "") or "",
            bench_enabled=bool(getattr(ctx, "bench_enabled", False)),
            allow_subset_picks=bool(getattr(ctx, "allow_subset_picks", False)),
        )
        prio_set = set((getattr(self.auto, "cfg", {}) or {}).get("bench_priority") or [])

        # 1) 顶部备战席（严格保持 LCU 原始下标顺序，绝不排序）
        bench_items = []
        if mode == "aram" and getattr(ctx, "bench_enabled", False):
            for bcid in (getattr(ctx, "bench_champions", None) or [])[:10]:
                cinfo = a.champion(bcid) or {}
                hinfo = (hx.hero(bcid) or {}) if hx else {}
                wr = cinfo.get("win_rate") if cinfo.get("win_rate") is not None else hinfo.get("win_rate")
                wr_pct = round(float(wr) * 100.0, 1) if isinstance(wr, (int, float)) else SPS.hero_win_rate(bcid, mode="aram")
                bb = BB.get_buffs(bcid, "aram") if bcid else None
                buff_tag = ""
                if isinstance(bb, dict):
                    dd = bb.get("dmg_dealt") or 0
                    if abs(dd) >= 5:
                        buff_tag = f"{dd:+d}%"
                rk, tot = hx.hero_rank(bcid) if (hx and bcid) else (None, 0)
                bench_items.append({
                    "championId": bcid,
                    "winRate": wr_pct,
                    "rank": rk,
                    "total": tot,
                    "inPriority": bcid in prio_set,
                    "buffTag": buff_tag,
                })

        # 2) 左侧队友英雄胜率 + 近期状态画像
        scout = getattr(ctx, "scout", None) or {}
        risk_map = scout.get("risk") or {}
        premade = scout.get("premade") or {}
        try:
            score_map = HS.get().all_scores_map()
        except Exception:
            score_map = {}

        team_rows = []
        slots = getattr(ctx, "my_slots", None) or getattr(ctx, "my_team", []) or []
        for p in slots[:5]:
            cid = int(p.get("championId") or p.get("pickIntent") or 0)
            pu = p.get("puuid") or ""
            pos = p.get("assignedPosition") or ""
            lane = SPS.map_position_to_lane(pos) if mode == "sr" else None
            lane_label = SPS.LANE_CN.get(lane, "") if lane else ""

            hero_name = a.hero_name(cid) or p.get("heroName") or ("未选" if not cid else str(cid))
            hero_wr = None
            if cid:
                if mode == "sr":
                    hero_wr = SPS.hero_win_rate(cid, mode="sr", position=pos)
                if hero_wr is None:
                    hero_wr = p.get("winRate")
                if hero_wr is None:
                    cinfo = a.champion(cid) or {}
                    hinfo = (hx.hero(cid) or {}) if hx else {}
                    raw_wr = cinfo.get("win_rate") if cinfo.get("win_rate") is not None else hinfo.get("win_rate")
                    if isinstance(raw_wr, (int, float)):
                        hero_wr = round(float(raw_wr) * 100.0, 1)

            sc = p.get("score")
            if sc is None and pu:
                cs = score_map.get(pu) or {}
                if isinstance(cs.get("score"), (int, float)):
                    sc = cs["score"]

            g = premade.get(pu) if pu else None
            extra = players.premade_text(g) if g else ""
            if not extra and (p.get("_seen") or 0) > 0:
                extra = f"遇{p['_seen']}次"

            is_bot = (not pu) or pu.startswith("00000000-0000")
            rk = risk_map.get(pu) if pu else None
            if is_bot:
                has_detail = False
                tone, badge, evidence, compact_suffix = "muted", "", "", ""
            elif rk:
                if rk.get("tier") == "unknown" and not isinstance(sc, (int, float)) and not extra:
                    has_detail = False
                    tone, badge, evidence, compact_suffix = "muted", "", "", ""
                elif rk.get("tier") == "unknown" and isinstance(sc, (int, float)) and not extra:
                    has_detail = False
                    tone, badge, evidence = "muted", "", ""
                    compact_suffix = f"{int(round(sc))}分"
                else:
                    has_detail = True
                    tone = rk.get("tone") or "normal"
                    badge = rk.get("badge") or ""
                    evidence = rk.get("evidence") or ""
                    compact_suffix = ""
            else:
                mtag = p.get("_tag") or ""
                if mtag in ("坑", "演员", "挂机"):
                    has_detail = True
                    tone, badge, evidence, compact_suffix = "danger", f"标记·{mtag}", "本地黑名单标记", ""
                elif isinstance(sc, (int, float)) or extra:
                    has_detail = True
                    tone, badge = "muted", "侦查中"
                    evidence = f"隐藏分 {int(round(sc))}" if isinstance(sc, (int, float)) else "正在分析近期战绩..."
                    compact_suffix = ""
                else:
                    has_detail = False
                    tone, badge, evidence, compact_suffix = "muted", "", "", ""

            rk_h, tot_h = hx.hero_rank(cid) if (mode == "aram" and hx and cid) else (None, 0)
            team_rows.append({
                "laneLabel": lane_label,
                "heroName": hero_name,
                "heroWinRate": hero_wr,
                "rank": rk_h,
                "total": tot_h,
                "isBot": is_bot,
                "hasDetail": has_detail,
                "compactSuffix": compact_suffix,
                "tone": tone,
                "badge": badge,
                "extraBadge": extra,
                "evidence": evidence,
            })

        # 3) 底部召唤师技能推荐与胜率对比
        me = ctx.my_player()
        spell_info = None
        if me and me.get("championId"):
            mcid = int(me["championId"])
            cinfo = a.champion(mcid) or {}
            spell_info = SPS.recommend_spells(
                mcid,
                mode=mode,
                position=me.get("assignedPosition"),
                current_spells=[me.get("spell1Id"), me.get("spell2Id")],
                core=core,
                roles=cinfo.get("roles"),
            )

        # 4) 2选1 / 3选1 可选英雄卡片
        card_items = []
        if mode == "aram" and getattr(ctx, "allow_subset_picks", False):
            for scid in (getattr(ctx, "subset_champions", None) or [])[:4]:
                cinfo = a.champion(scid) or {}
                hinfo = (hx.hero(scid) or {}) if hx else {}
                wr = cinfo.get("win_rate") if cinfo.get("win_rate") is not None else hinfo.get("win_rate")
                wr_pct = round(float(wr) * 100.0, 1) if isinstance(wr, (int, float)) else SPS.hero_win_rate(scid, mode="aram")
                dmg = (hx.hero_damage or {}).get(str(scid)) or {} if hx else {}
                dtype = ("魔法" if (dmg.get("magic") or 0) >= 0.5 else "物理") if dmg else ""
                bb = BB.get_buffs(scid, "aram") if scid else None
                buff_bits = []
                if isinstance(bb, dict):
                    dd = bb.get("dmg_dealt") or 0
                    dt = bb.get("dmg_taken") or 0
                    if dd:
                        buff_bits.append(f"输出{dd:+d}%")
                    if dt:
                        buff_bits.append(f"承伤{dt:+d}%")
                tier_str = (hx.hero_tier(scid) if hx else "") or SPS.hero_tier(scid, mode="aram")
                rk_c, tot_c = hx.hero_rank(scid) if (hx and scid) else (None, 0)
                card_items.append({
                    "championId": scid,
                    "heroName": a.hero_name(scid) or hinfo.get("name") or str(scid),
                    "winRate": wr_pct,
                    "rank": rk_c,
                    "total": tot_c,
                    "tier": tier_str,
                    "damageType": dtype,
                    "buffText": " ".join(buff_bits),
                    "inPriority": scid in prio_set,
                })

        return {
            "mode": mode,
            "benchEnabled": bool(getattr(ctx, "bench_enabled", False)),
            "bench": bench_items,
            "cards": card_items,
            "team": team_rows,
            "spells": spell_info,
        }

    def _push_champ_select_overlay(self, ctx, force=False):
        if not self.cfg.get("champ_select_overlay_enabled", True):
            self._hide_champ_select_overlay()
            return
        if time.time() < getattr(self, "_cs_preview_until", 0.0):
            return
        key = (
            getattr(ctx, "overlay_key", None),
            bool(getattr(ctx, "scout", None)),
            bool(self.cfg.get("champ_select_overlay_bench", True)),
            bool(self.cfg.get("champ_select_overlay_team", True)),
            bool(self.cfg.get("champ_select_overlay_spells", True)),
        )
        if not force and key == self._cs_overlay_key:
            return
        self._cs_overlay_key = key
        try:
            payload = self._build_cs_overlay_payload(ctx)
            self._ensure_cs_overlay().update(payload)
        except Exception as e:
            self._cs_last_error = f"{type(e).__name__}: {e}"
            try:
                sys.stderr.write(f"[cs_overlay] push failed: {self._cs_last_error}\n")
            except Exception:
                pass

    def set_champ_select_overlay(self, enabled, bench=None, team=None, spells=None, offset_x=None, offset_y=None):
        self.cfg["champ_select_overlay_enabled"] = bool(enabled)
        if bench is not None:
            self.cfg["champ_select_overlay_bench"] = bool(bench)
        if team is not None:
            self.cfg["champ_select_overlay_team"] = bool(team)
        if spells is not None:
            self.cfg["champ_select_overlay_spells"] = bool(spells)
        if offset_x is not None:
            self.cfg["champ_select_overlay_offset_x"] = int(offset_x)
        if offset_y is not None:
            self.cfg["champ_select_overlay_offset_y"] = int(offset_y)
        _save_json(CONFIG_PATH, self.cfg)
        if self._cs_overlay is not None or self.cfg["champ_select_overlay_enabled"]:
            ov = self._ensure_cs_overlay()
            ov.set_options(
                enabled=self.cfg["champ_select_overlay_enabled"],
                bench=self.cfg["champ_select_overlay_bench"],
                team=self.cfg["champ_select_overlay_team"],
                spells=self.cfg["champ_select_overlay_spells"],
                offset_x=self.cfg["champ_select_overlay_offset_x"],
                offset_y=self.cfg["champ_select_overlay_offset_y"],
            )
            if self.ctx and self.ctx.phase == "ChampSelect" and self.cfg["champ_select_overlay_enabled"]:
                self._push_champ_select_overlay(self.ctx, force=True)
        return {
            "ok": True,
            "champ_select_overlay_enabled": self.cfg["champ_select_overlay_enabled"],
            "champ_select_overlay_bench": self.cfg["champ_select_overlay_bench"],
            "champ_select_overlay_team": self.cfg["champ_select_overlay_team"],
            "champ_select_overlay_spells": self.cfg["champ_select_overlay_spells"],
        }

    def preview_champ_select_overlay(self, mode="aram"):
        try:
            import champ_select_overlay as CSO
            _hwnd, rect = CSO.find_client_window()
            if not rect:
                return {"ok": False, "error": "未检测到可见的 LOL 客户端窗口，请先打开客户端"}
            ov = self._ensure_cs_overlay()
            ov.set_options(
                enabled=True,
                bench=True,
                team=True,
                spells=True,
                offset_x=int(self.cfg.get("champ_select_overlay_offset_x") or 0),
                offset_y=int(self.cfg.get("champ_select_overlay_offset_y") or 0),
            )
            self._cs_preview_until = time.time() + 6.0
            ov.update(CSO.sample_payload(mode=mode))

            def _clear():
                time.sleep(6.0)
                if time.time() >= getattr(self, "_cs_preview_until", 0.0):
                    if not (self.ctx and self.ctx.phase == "ChampSelect"):
                        self._hide_champ_select_overlay()
                    else:
                        self._push_champ_select_overlay(self.ctx, force=True)

            threading.Thread(target=_clear, daemon=True).start()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def sync_spell_stats_now(self):
        try:
            import sync_spell_stats as SSS
            res = SSS.sync_all()
            return res
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _check_mood_hud_async(self):
        if not self.cfg.get("mood_hud_enabled", True):
            return
        def _worker():
            try:
                hs = HS.get()
                puuid = (self.me or {}).get("puuid") or (hs.data or {}).get("selfPuuid") or ""
                if not puuid:
                    return
                time.sleep(0.8)
                region = self.cfg.get("region", "HN1")
                assets_mod = AS.get()
                for attempt in range(2):
                    if core.find_lcu():
                        try:
                            hs.sync_summoner_history(core, puuid=puuid, count=10, region=region, assets_mod=assets_mod)
                        except Exception:
                            pass
                    prof = hs.build_profile(puuid, assets_mod=assets_mod, limit=5, compact=True) or {}
                    matches = prof.get("matches") or []
                    latest = matches[0] if matches else {}
                    latest_gid = latest.get("gameId")
                    if latest_gid and latest_gid != self._last_mood_game_id:
                        break
                    if attempt == 0:
                        time.sleep(1.5)
                else:
                    if latest_gid and latest_gid == self._last_mood_game_id:
                        return

                if latest_gid:
                    self._last_mood_game_id = latest_gid

                kda_text = ""
                if latest and latest.get("heroName"):
                    k = int(latest.get("kills") or 0)
                    d = int(latest.get("deaths") or 0)
                    a = int(latest.get("assists") or 0)
                    kda_text = f"{latest['heroName']} {k}/{d}/{a}"

                streak = ((prof.get("summary") or {}).get("streak")) or 0
                MH.maybe_notify_streak(
                    streak,
                    enabled=bool(self.cfg.get("mood_hud_enabled", True)),
                    position=self.cfg.get("mood_hud_pos", "client_center"),
                    loss_threshold=int(self.cfg.get("mood_hud_loss_threshold") or 3),
                    win_threshold=int(self.cfg.get("mood_hud_win_threshold") or 4),
                    every_win=bool(self.cfg.get("mood_hud_every_win", True)),
                    kda_text=kda_text,
                )
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def open_player_in_main(self, puuid):
        if not puuid or not self._main_win:
            return {"ok": False}
        try:
            self._main_win.show()
            self._main_win.evaluate_js("window.jumpToPlayerHistory && window.jumpToPlayerHistory(%s)" % json.dumps(str(puuid)))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _overlay_ct_watcher(self):
        """穿透模式下智能解锁：鼠标移至顶栏 / 按住 Alt / 拖动中临时恢复交互，Alt+F9 全局切换穿透。"""
        prev_hotkey = False
        while True:
            try:
                alt_down = (_U32.GetAsyncKeyState(0x12) & 0x8000) != 0
                f9_down = (_U32.GetAsyncKeyState(0x78) & 0x8000) != 0
                hotkey = alt_down and f9_down
                if hotkey and not prev_hotkey and self._overlay_win is not None:
                    self.toggle_overlay_click_through()
                prev_hotkey = hotkey

                if self._overlay_visible and self._overlay_ct and self._overlay_win is not None:
                    hwnd = get_hwnd(self._overlay_win)
                    if hwnd:
                        pt = _POINT()
                        rc = _RECT()
                        in_header = False
                        if _U32.GetCursorPos(ctypes.byref(pt)) and _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
                            scale = _get_dpi_scale(hwnd)
                            header_h = (rc.bottom - rc.top) if self._overlay_compact else int(46 * scale)
                            in_header = (rc.left <= pt.x <= rc.right) and (rc.top <= pt.y <= rc.top + header_h)
                        should_unlock = in_header or alt_down or self._overlay_dragging
                        if should_unlock and not self._overlay_ct_temp_unlocked:
                            set_click_through(hwnd, False)
                            if not self._overlay_dragging:
                                _set_overlay_layered_alpha(hwnd, 255)
                            self._overlay_ct_temp_unlocked = True
                        elif (not should_unlock) and self._overlay_ct_temp_unlocked:
                            set_click_through(hwnd, True)
                            _set_overlay_layered_alpha(hwnd, 232)
                            self._overlay_ct_temp_unlocked = False
                    time.sleep(0.04)
                else:
                    if self._overlay_ct_temp_unlocked and self._overlay_win is not None and not self._overlay_ct:
                        self._overlay_ct_temp_unlocked = False
                    time.sleep(0.15)
            except Exception:
                time.sleep(0.25)

    def _show_overlay_now(self):
        with self._overlay_lock:
            if self._closing.is_set() or self._overlay_win is None:
                return
            if self._overlay_compact and self._overlay_orb_rect:
                try:
                    self._overlay_win.show()
                    hwnd = get_hwnd(self._overlay_win)
                    if hwnd:
                        set_overlay_native_rect(hwnd, self._overlay_orb_rect, True)
                        set_click_through(hwnd, self._overlay_ct)
                        _set_overlay_layered_alpha(hwnd, 232 if self._overlay_ct else 255)
                    self._overlay_ct_temp_unlocked = False
                    self._overlay_visible = True
                except Exception:
                    pass
                return
            x, y = self._ensure_overlay_pos()
            try:
                self._overlay_win.show()
                hwnd = get_hwnd(self._overlay_win)
                ow, oh = self._get_overlay_phys_size()
                x, y = clamp_overlay_pos(x, y, ow, oh, pad=0)
                move_hwnd(hwnd, x, y, topmost=True)
                self._overlay_ct_temp_unlocked = False
                if self._overlay_ct:
                    set_click_through(hwnd, True)
                    _set_overlay_layered_alpha(hwnd, 232)
                else:
                    set_click_through(hwnd, False)
                    _set_overlay_layered_alpha(hwnd, 255)
                self._overlay_visible = True

                def _recheck():
                    time.sleep(0.08)
                    if self._closing.is_set() or not self._overlay_visible or self._overlay_dragging or self._overlay_compact:
                        return
                    h2 = get_hwnd(self._overlay_win)
                    if not h2:
                        return
                    rc2 = _RECT()
                    if _U32.GetWindowRect(ctypes.c_void_p(h2), ctypes.byref(rc2)):
                        w2 = max(120, rc2.right - rc2.left)
                        h2_px = max(120, rc2.bottom - rc2.top)
                        cx, cy = clamp_overlay_pos(rc2.left, rc2.top, w2, h2_px, pad=0)
                        if abs(rc2.left - x) > 4 or abs(rc2.top - y) > 4 or cx != rc2.left or cy != rc2.top:
                            fx, fy = clamp_overlay_pos(x, y, w2, h2_px, pad=0)
                            move_hwnd(h2, fx, fy, topmost=True)

                threading.Thread(target=_recheck, daemon=True).start()
            except Exception:
                pass

    def _hide_overlay_now(self):
        with self._overlay_lock:
            if self._overlay_win is None:
                return
            try:
                self._overlay_win.hide()
                self._overlay_visible = False
            except Exception:
                pass

    def _apply_phase_overlay_policy(self, phase):
        ingame = ("GameStart", "InProgress", "Reconnect")
        hide_ig = self.cfg.get("overlay_hide_ingame", True)
        if hide_ig:
            if phase in ingame and self._overlay_visible:
                self._overlay_hidden_for_game = True
                self._hide_overlay_now()
            elif phase not in ingame and self._overlay_hidden_for_game and not self._overlay_user_closed:
                self._overlay_hidden_for_game = False
                self._show_overlay_now()
        if phase == "ChampSelect" and self._last_phase != "ChampSelect":
            self._overlay_user_closed = False
            if self.cfg.get("overlay_auto_start", True) and not self._overlay_visible:
                self._show_overlay_now()
        end_from = ("GameStart", "InProgress", "Reconnect", "WaitingForStats", "PreEndOfGame")
        if self._last_phase in end_from and phase in ("EndOfGame", "Lobby", "None"):
            self._check_mood_hud_async()
        self._last_phase = phase

    def _get_overlay_phys_size(self):
        if self._overlay_compact and self._overlay_resume_rect:
            return self._overlay_resume_rect[2:]
        if self._overlay_win is not None:
            hwnd = get_hwnd(self._overlay_win)
            if hwnd:
                rc = _RECT()
                if _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
                    w = rc.right - rc.left
                    h = rc.bottom - rc.top
                    if w > 120 and h > 120:
                        return (w, h)
        sf = _primary_scale_factor()
        return (int(round(410 * sf)), int(round(600 * sf)))

    def _default_overlay_pos(self):
        ow, oh = self._get_overlay_phys_size()
        lol_rc = _find_lol_client_rect()
        if lol_rc:
            lx, ly, lr, _lb = lol_rc
            wx, wy, ww, wh = get_rect_work_area(lx, ly, lr - lx, _lb - ly)
            if lr + 12 + ow <= wx + ww - 12:
                return clamp_overlay_pos(lr + 12, ly, ow, oh, pad=12)
            if lx - ow - 12 >= wx + 12:
                return clamp_overlay_pos(lx - ow - 12, ly, ow, oh, pad=12)

        main_hwnd = get_hwnd(self._main_win) if self._main_win else 0
        if main_hwnd:
            wx, wy, ww, wh = get_monitor_work_area(main_hwnd)
        else:
            rc = _RECT()
            _U32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
            wx, wy = rc.left, rc.top
            ww = max(800, rc.right - rc.left)
            wh = max(600, rc.bottom - rc.top)

        dx = wx + ww - ow - 20
        dy = wy + max(24, min(110, max(24, (wh - oh) // 3)))
        return clamp_overlay_pos(dx, dy, ow, oh, pad=12)

    def _ensure_overlay_pos(self):
        pos = _load_json(OVERLAY_POS_PATH, {})
        ow, oh = self._get_overlay_phys_size()
        if not isinstance(pos, dict) or pos.get("v") != 2 or pos.get("x") is None or pos.get("y") is None:
            x, y = self._default_overlay_pos()
            _save_json(OVERLAY_POS_PATH, {"x": x, "y": y, "v": 2})
            return (x, y)
        cx, cy = clamp_overlay_pos(pos.get("x"), pos.get("y"), ow, oh, pad=0)
        if cx != pos.get("x") or cy != pos.get("y"):
            _save_json(OVERLAY_POS_PATH, {"x": cx, "y": cy, "v": 2})
        return (cx, cy)

    def _save_overlay_pos(self, x, y):
        ow, oh = self._get_overlay_phys_size()
        cx, cy = clamp_overlay_pos(x, y, ow, oh, pad=0)
        _save_json(OVERLAY_POS_PATH, {"x": cx, "y": cy, "v": 2})

    def toggle_overlay(self):
        if self._overlay_win is None:
            return {"ok": False, "error": "悬浮窗未初始化"}
        if self._overlay_visible:
            self._overlay_user_closed = True
            self._overlay_hidden_for_game = False
            self._hide_overlay_now()
            return {"ok": True, "open": False, "clickThrough": self._overlay_ct}
        self._overlay_user_closed = False
        self._overlay_hidden_for_game = False
        self._show_overlay_now()
        return {"ok": True, "open": True, "clickThrough": self._overlay_ct}

    def close_overlay(self):
        self._overlay_user_closed = True
        self._overlay_hidden_for_game = False
        self._hide_overlay_now()
        return {"ok": True, "open": False}

    def reset_overlay_pos(self):
        x, y = self._default_overlay_pos()
        self._save_overlay_pos(x, y)
        if self._overlay_compact and self._overlay_resume_rect:
            self._overlay_resume_rect = (x, y, *self._overlay_resume_rect[2:])
        elif self._overlay_win and self._overlay_visible:
            hwnd = get_hwnd(self._overlay_win)
            move_hwnd(hwnd, x, y, topmost=True)
        return {"ok": True, "x": x, "y": y}

    def toggle_overlay_click_through(self):
        self._overlay_ct = not self._overlay_ct
        self._overlay_ct_temp_unlocked = False
        if self._overlay_win:
            hwnd = get_hwnd(self._overlay_win)
            set_click_through(hwnd, self._overlay_ct and not self._overlay_dragging)
            _set_overlay_layered_alpha(hwnd, 150 if self._overlay_dragging else (232 if self._overlay_ct else 255))
        return {"ok": True, "clickThrough": self._overlay_ct}

    def _notify_overlay_compact_ui(self, compact, side=""):
        if not self._overlay_win:
            return
        try:
            self._overlay_win.evaluate_js(
                "window.syncCompactUi && window.syncCompactUi(%s, %s)"
                % ("true" if compact else "false", json.dumps(str(side or "")))
            )
        except Exception:
            pass

    def _notify_overlay_edge_hint(self, side=""):
        if not self._overlay_win:
            return
        try:
            self._overlay_win.evaluate_js(
                "window.setEdgeHint && window.setEdgeHint(%s)" % json.dumps(str(side or ""))
            )
        except Exception:
            pass

    def _collapse_to_orb_locked(self, hwnd, resume_rect, side=None, orb_y=None):
        scale = _get_dpi_scale(hwnd)
        rx, ry, rw, rh = resume_rect
        dock_src = (rx, ry if orb_y is None else orb_y, rw, rh)
        work = get_rect_work_area(rx, ry, rw, rh)
        target = overlay_dock_rect(dock_src, work, scale, compact=True, side=side)
        if not set_overlay_native_rect(hwnd, target, True):
            return False, None
        chosen_side = side if side in ("left", "right") else ("left" if (target[0] - work[0]) <= (work[0] + work[2] - target[0] - target[2]) else "right")
        self._overlay_resume_rect = resume_rect
        self._overlay_orb_rect = target
        self._overlay_orb_side = chosen_side
        self._overlay_compact = True
        set_click_through(hwnd, self._overlay_ct)
        _set_overlay_layered_alpha(hwnd, 232 if self._overlay_ct else 255)
        return True, target

    def set_overlay_compact(self, compact, side=None):
        if not isinstance(compact, bool):
            return {"ok": False, "error": "无效的悬浮窗状态"}
        with self._overlay_lock:
            if compact == self._overlay_compact:
                return {"ok": True, "compact": compact, "side": self._overlay_orb_side}
            if not self._overlay_win or not self._overlay_visible or self._overlay_dragging:
                return {"ok": False, "error": "悬浮窗尚未就绪"}
            hwnd = get_hwnd(self._overlay_win)
            rc = _RECT()
            if not hwnd or not _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
                return {"ok": False, "error": "无法读取悬浮窗位置"}
            rect = (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)
            if compact:
                ok, _target = self._collapse_to_orb_locked(hwnd, rect, side=side)
                if not ok:
                    set_overlay_native_rect(hwnd, rect, self._overlay_compact)
                    return {"ok": False, "error": "Windows 未能切换悬浮窗尺寸"}
                return {"ok": True, "compact": True, "side": self._overlay_orb_side}

            rx, ry, rw, rh = self._overlay_resume_rect or (rect[0], rect[1], *self._get_overlay_phys_size())
            if self._overlay_orb_rect:
                ox, oy, ow_orb, oh_orb = self._overlay_orb_rect
                work = get_rect_work_area(ox, oy, ow_orb, oh_orb)
                wx, wy, ww, wh = work
                pad = 12
                if self._overlay_orb_side == "left":
                    rx = wx + pad
                elif self._overlay_orb_side == "right":
                    rx = wx + ww - rw - pad
                ry = oy - max(0, (rh - oh_orb) // 4)
            fx, fy = clamp_overlay_pos(rx, ry, rw, rh, pad=12)
            target = (fx, fy, rw, rh)
            if not set_overlay_native_rect(hwnd, target, False):
                set_overlay_native_rect(hwnd, rect, self._overlay_compact)
                return {"ok": False, "error": "Windows 未能切换悬浮窗尺寸"}
            self._overlay_resume_rect = None
            self._overlay_orb_rect = None
            self._overlay_compact = False
            self._save_overlay_pos(fx, fy)
            return {"ok": True, "compact": False, "side": ""}

    def overlay_drag_start(self):
        if not self._overlay_win or not self._overlay_visible or self._overlay_compact or self._overlay_dragging:
            return {"ok": False}
        hwnd = get_hwnd(self._overlay_win)
        if not hwnd:
            return {"ok": False}
        self._overlay_dragging = True
        if self._overlay_ct:
            set_click_through(hwnd, False)
            self._overlay_ct_temp_unlocked = True
        _set_overlay_layered_alpha(hwnd, 168)
        initial = _RECT()
        initial_ok = _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(initial))

        def _on_hint(side):
            _set_overlay_layered_alpha(hwnd, 132 if side else 168)
            self._notify_overlay_edge_hint(side)

        def _done(x, y, edge_side="", pt_y=None, moved=False):
            collapsed = False
            try:
                self._notify_overlay_edge_hint("")
                if not moved or x is None or y is None:
                    return
                w, h = self._get_overlay_phys_size()
                scale = _get_dpi_scale(hwnd)
                if edge_side in ("left", "right"):
                    work = get_rect_work_area(x, y, w, h)
                    wx, wy, ww, wh = work
                    rx = wx + 12 if edge_side == "left" else max(wx + 12, wx + ww - w - 12)
                    ry = clamp_overlay_pos(rx, y, w, h, pad=12)[1]
                    resume_rect = (rx, ry, w, h)
                    orb_y = (pt_y - round(28 * scale)) if pt_y is not None else y
                    with self._overlay_lock:
                        ok, _target = self._collapse_to_orb_locked(hwnd, resume_rect, side=edge_side, orb_y=orb_y)
                    if ok:
                        collapsed = True
                        self._save_overlay_pos(rx, ry)
                        self._notify_overlay_compact_ui(True, edge_side)
                        return

                if initial_ok and (x, y) != (initial.left, initial.top):
                    cx, cy = clamp_overlay_pos(x, y, w, h, pad=0)
                    rect = (cx, cy, w, h)
                    fx, fy, _, _ = overlay_dock_rect(rect, get_rect_work_area(*rect), scale)
                    move_hwnd(hwnd, fx, fy, topmost=True)
                    self._save_overlay_pos(fx, fy)
            finally:
                if not collapsed:
                    _set_overlay_layered_alpha(hwnd, 232 if self._overlay_ct else 255)
                self._overlay_dragging = False

        try:
            start_native_drag(hwnd, on_done=_done, strict_workarea=True, edge_collapse=True, on_edge_hint=_on_hint)
        except Exception:
            _done(None, None, "", None, False)
            return {"ok": False}
        return {"ok": True}

    def overlay_orb_drag_start(self):
        if not self._overlay_win or not self._overlay_visible or not self._overlay_compact or self._overlay_dragging:
            return {"ok": False}
        hwnd = get_hwnd(self._overlay_win)
        if not hwnd:
            return {"ok": False}
        self._overlay_dragging = True
        pt0 = _POINT()
        rc0 = _RECT()
        if not _U32.GetCursorPos(ctypes.byref(pt0)) or not _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc0)):
            self._overlay_dragging = False
            return {"ok": False}
        cx0, cy0 = pt0.x, pt0.y
        wx0, wy0 = rc0.left, rc0.top
        ow = max(36, rc0.right - rc0.left)
        oh = max(36, rc0.bottom - rc0.top)
        vk = 0x02 if _U32.GetSystemMetrics(23) else 0x01
        with _DRAG_SEQ_LOCK:
            seq = _DRAG_SEQ.get(hwnd, 0) + 1
            _DRAG_SEQ[hwnd] = seq

        def _orb_loop():
            last_x, last_y = wx0, wy0
            moved = False
            try:
                while _DRAG_SEQ.get(hwnd) == seq and (_U32.GetAsyncKeyState(vk) & 0x8000) != 0:
                    pt = _POINT()
                    if _U32.GetCursorPos(ctypes.byref(pt)):
                        dx, dy = pt.x - cx0, pt.y - cy0
                        if moved or abs(dx) >= 5 or abs(dy) >= 5:
                            moved = True
                            work = get_rect_work_area(pt.x, pt.y, 1, 1)
                            wwx, wwy, www, wwh = work
                            pad = 6
                            nx = int(max(wwx + pad, min(wwx + www - ow - pad, wx0 + dx)))
                            ny = int(max(wwy + pad, min(wwy + wwh - oh - pad, wy0 + dy)))
                            if nx != last_x or ny != last_y:
                                move_hwnd(hwnd, nx, ny, topmost=True)
                                last_x, last_y = nx, ny
                    time.sleep(0.008)
            finally:
                self._overlay_dragging = False

            if not moved:
                res = self.set_overlay_compact(False)
                if res.get("ok"):
                    self._notify_overlay_compact_ui(False, "")
                return

            work = get_rect_work_area(last_x, last_y, ow, oh)
            scale = _get_dpi_scale(hwnd)
            docked = overlay_dock_rect((last_x, last_y, ow, oh), work, scale, compact=True)
            dx, dy, dw, dh = docked
            move_hwnd(hwnd, dx, dy, topmost=True)
            side = "left" if (dx - work[0]) <= (work[0] + work[2] - dx - dw) else "right"
            with self._overlay_lock:
                self._overlay_orb_rect = docked
                self._overlay_orb_side = side
                if self._overlay_resume_rect:
                    _rx, _ry, rw, rh = self._overlay_resume_rect
                    new_rx = work[0] + 12 if side == "left" else max(work[0] + 12, work[0] + work[2] - rw - 12)
                    new_ry = clamp_overlay_pos(new_rx, dy, rw, rh, pad=12)[1]
                    self._overlay_resume_rect = (new_rx, new_ry, rw, rh)
                    self._save_overlay_pos(new_rx, new_ry)

        threading.Thread(target=_orb_loop, daemon=True).start()
        return {"ok": True}

    # ---- 主窗口无边框控制 ----
    def win_drag_start(self):
        if not self._main_win:
            return {"ok": False}
        hwnd = get_hwnd(self._main_win)
        if not hwnd:
            return {"ok": False}
        if self._main_maximized and self._main_restore_rect:
            pt = _POINT()
            _U32.GetCursorPos(ctypes.byref(pt))
            _rx, _ry, rw, rh = self._main_restore_rect
            wx, wy, ww, _wh = get_monitor_work_area(hwnd)
            nx = max(wx, min(wx + ww - rw, pt.x - rw // 2))
            ny = max(wy, pt.y - 16)
            set_hwnd_rect(hwnd, nx, ny, rw, rh)
            self._main_maximized = False
        start_native_drag(hwnd, topmost=False)
        return {"ok": True, "maximized": self._main_maximized}

    def win_resize_start(self, edge):
        if not self._main_win or self._main_maximized:
            return {"ok": False}
        hwnd = get_hwnd(self._main_win)
        if not hwnd:
            return {"ok": False}
        start_native_resize(hwnd, str(edge or ""), min_w=1060, min_h=680)
        return {"ok": True}

    def win_minimize(self):
        if not self._main_win:
            return {"ok": False}
        hwnd = get_hwnd(self._main_win)
        if hwnd:
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 6)  # SW_MINIMIZE
        return {"ok": True}

    def win_toggle_maximize(self):
        if not self._main_win:
            return {"ok": False, "maximized": False}
        hwnd = get_hwnd(self._main_win)
        if not hwnd:
            return {"ok": False, "maximized": False}
        u32 = ctypes.windll.user32
        wx, wy, ww, wh = get_monitor_work_area(hwnd)
        rc = _RECT()
        is_currently_max = False
        if u32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
            cur_w = rc.right - rc.left
            cur_h = rc.bottom - rc.top
            is_currently_max = (abs(cur_w - ww) <= 8 and abs(cur_h - wh) <= 8)
        if not is_currently_max:
            if rc.right > rc.left and rc.bottom > rc.top:
                self._main_restore_rect = (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)
            set_hwnd_rect(hwnd, wx, wy, ww, wh)
            self._main_maximized = True
        else:
            if self._main_restore_rect:
                set_hwnd_rect(hwnd, *self._main_restore_rect)
            else:
                rw, rh = min(1360, int(ww * 0.88)), min(820, int(wh * 0.88))
                set_hwnd_rect(hwnd, wx + (ww - rw) // 2, wy + (wh - rh) // 2, rw, rh)
            self._main_maximized = False
        return {"ok": True, "maximized": self._main_maximized}

    def win_close(self):
        if self._main_win:
            threading.Thread(target=self._main_win.destroy, daemon=True).start()
        return {"ok": True}

    # ---- LCU 工具箱（背景皮肤 / 伪装状态 / 聊天室播报 / 一键符文技能） ----
    def lcu_get_hero_skins(self, champion_id):
        return lcu_tools.get_champion_skins(core, champion_id)

    def lcu_set_profile_bg(self, skin_id):
        return lcu_tools.set_profile_background(core, skin_id)

    def lcu_set_presence(self, status_msg=None, availability=None, tier=None, division="I", queue="RANKED_SOLO_5x5", fake_ingame_hours=None):
        return lcu_tools.set_presence(
            core,
            status_msg=status_msg,
            availability=availability,
            tier=tier,
            division=division,
            queue=queue,
            fake_ingame_hours=fake_ingame_hours,
        )

    def lcu_get_challenges(self):
        return lcu_tools.get_player_challenges(core)

    def lcu_set_challenge_tokens(self, challenge_ids, title=None):
        return lcu_tools.set_challenge_tokens(core, challenge_ids, title=title)

    def lcu_set_profile_icon(self, icon_id):
        return lcu_tools.set_profile_icon(core, icon_id)

    def lcu_list_settings_presets(self):
        return lcu_tools.list_settings_presets()

    def lcu_save_settings_preset(self, name):
        return lcu_tools.save_settings_preset(core, name)

    def lcu_apply_settings_preset(self, preset_id):
        return lcu_tools.apply_settings_preset(core, preset_id)

    def lcu_delete_settings_preset(self, preset_id):
        return lcu_tools.delete_settings_preset(preset_id)

    def lcu_get_friends(self):
        return lcu_tools.get_friends(core)

    def lcu_invite_friends(self, summoner_ids):
        return lcu_tools.invite_friends_to_lobby(core, summoner_ids)

    def lcu_spectate_player(self, puuid="", game_queue_type=""):
        return lcu_tools.spectate_player(core, puuid=puuid, game_queue_type=game_queue_type)

    def lcu_dodge_champ_select(self):
        return lcu_tools.dodge_champ_select(core)

    # ---- 创建对局与房间工具 (LCU Lobby) ----
    def lcu_get_lobby_state(self):
        return lcu_tools.get_lobby_state(core, assets_mod=AS.get())

    def lcu_get_queues(self):
        return lcu_tools.get_queues(core)

    def lcu_create_queue_lobby(self, queue_id):
        return lcu_tools.create_queue_lobby(core, queue_id, assets_mod=AS.get())

    def lcu_create_custom_lobby(
        self,
        lobby_name="",
        password="",
        game_mode="PRACTICETOOL",
        map_id=11,
        team_size=5,
        mutator_id=1,
        spectator_policy="AllAllowed",
    ):
        return lcu_tools.create_custom_lobby(
            core,
            lobby_name=lobby_name,
            password=password,
            game_mode=game_mode,
            map_id=map_id,
            team_size=team_size,
            mutator_id=mutator_id,
            spectator_policy=spectator_policy,
            assets_mod=AS.get(),
        )

    def lcu_leave_lobby(self):
        return lcu_tools.leave_lobby(core)

    def lcu_lobby_action(self, action):
        return lcu_tools.lobby_action(core, action)

    def lcu_get_available_bots(self):
        return lcu_tools.get_available_bots(core, assets_mod=AS.get())

    def lcu_add_custom_bot(self, champion_id, team_id="200", difficulty="MEDIUM"):
        return lcu_tools.add_custom_bot(core, champion_id, team_id=team_id, difficulty=difficulty)

    def lcu_remove_custom_bot(self, bot_internal_name):
        return lcu_tools.remove_custom_bot(core, bot_internal_name)

    def lcu_fill_custom_bots(self, side="200", difficulty="MEDIUM"):
        return lcu_tools.fill_custom_bots(core, side=side, difficulty=difficulty, assets_mod=AS.get())

    def lcu_set_party_type(self, party_type):
        return lcu_tools.set_lobby_party_type(core, party_type)

    def lcu_set_position_preferences(self, first_pref="FILL", second_pref="FILL"):
        return lcu_tools.set_position_preferences(core, first_pref=first_pref, second_pref=second_pref)

    def lcu_get_quickplay_slots(self):
        return lcu_tools.get_quickplay_player_slots(core)

    def lcu_set_quickplay_slots(self, slots):
        return lcu_tools.set_quickplay_player_slots(core, slots)

    def lcu_clear_custom_bots(self, side="both"):
        return lcu_tools.clear_custom_bots(core, side=side, assets_mod=AS.get())

    def lobby_send_chat(self, message):
        return lcu_tools.send_champ_select_chat(core, message)

    def lcu_get_loot_disenchant(self):
        return lcu_tools.get_loot_disenchant_summary(core, assets_mod=AS.get())

    def lcu_disenchant_shards(self, items):
        return lcu_tools.disenchant_champion_shards(core, items)

    def lcu_forge_key_fragments(self, count=None):
        return lcu_tools.forge_key_fragments(core, count=count)

    def lcu_get_rewards_summary(self):
        return lcu_tools.get_unclaimed_rewards_summary(core)

    def lcu_claim_mission_reward(self, mission_id, reward_groups):
        return lcu_tools.claim_mission_reward(core, mission_id, reward_groups)

    def lcu_claim_event_rewards(self, event_id):
        return lcu_tools.claim_event_hub_rewards(core, event_id)

    def lcu_claim_reward_grant(self, grant_id, reward_group_id="", selections=None):
        return lcu_tools.claim_reward_grant(core, grant_id, reward_group_id, selections)

    def lcu_claim_all_rewards(self):
        return lcu_tools.claim_all_rewards(core)

    def lcu_restart_ux(self):
        return lcu_tools.restart_client_ux(core)

    # ---- 蓝色精粹炫彩商店 ----
    def chroma_scan(self, force=False):
        return chroma_store.scan_chroma_store(core, force=bool(force))

    def chroma_start_purchase(self, items):
        return chroma_store.start_purchase(core, items)

    def chroma_stop_purchase(self):
        return chroma_store.stop_purchase()

    def chroma_purchase_status(self):
        return chroma_store.purchase_status()

    def chroma_purchase_history(self, limit=50):
        return chroma_store.purchase_history(limit=limit)

    def get_chat_templates(self):
        tpls = self.cfg.get("chat_templates")
        if not isinstance(tpls, list) or not tpls:
            tpls = [dict(x) for x in lcu_tools.DEFAULT_CHAT_TEMPLATES]
        active_idx = int(self.cfg.get("active_chat_tpl_idx") or 0)
        if active_idx < 0 or active_idx >= len(tpls):
            active_idx = 0
        return {"ok": True, "templates": tpls, "activeIdx": active_idx}

    def save_chat_templates(self, tpls, active_idx=None):
        if not isinstance(tpls, list):
            return {"ok": False, "error": "模板格式无效"}
        cleaned = []
        for t in tpls[:12]:
            if isinstance(t, dict) and str(t.get("text") or "").strip():
                cleaned.append({
                    "id": str(t.get("id") or f"tpl_{len(cleaned)+1}"),
                    "name": str(t.get("name") or f"模板 {len(cleaned)+1}")[:24],
                    "text": str(t.get("text") or "")[:300],
                })
        if not cleaned:
            cleaned = [dict(x) for x in lcu_tools.DEFAULT_CHAT_TEMPLATES]
        self.cfg["chat_templates"] = cleaned
        if active_idx is not None:
            try:
                ai = int(active_idx)
            except (TypeError, ValueError):
                ai = 0
        else:
            ai = int(self.cfg.get("active_chat_tpl_idx") or 0)
        if ai < 0 or ai >= len(cleaned):
            ai = 0
        self.cfg["active_chat_tpl_idx"] = ai
        _save_json(CONFIG_PATH, self.cfg)
        return {"ok": True, "templates": cleaned, "activeIdx": ai}

    def reset_chat_templates(self):
        cleaned = [dict(x) for x in lcu_tools.DEFAULT_CHAT_TEMPLATES]
        self.cfg["chat_templates"] = cleaned
        self.cfg["active_chat_tpl_idx"] = 0
        _save_json(CONFIG_PATH, self.cfg)
        return {"ok": True, "templates": cleaned, "activeIdx": 0}

    def set_active_chat_template(self, active_idx):
        tpls = self.cfg.get("chat_templates") or lcu_tools.DEFAULT_CHAT_TEMPLATES
        try:
            ai = int(active_idx)
        except (TypeError, ValueError):
            ai = 0
        if ai < 0 or ai >= len(tpls):
            ai = 0
        self.cfg["active_chat_tpl_idx"] = ai
        _save_json(CONFIG_PATH, self.cfg)
        return {"ok": True, "activeIdx": ai}

    def auto_broadcast_champ_select(self):
        """自动化触发：进入选人聊天室后按当前自定义模板发送队内播报。"""
        ctx = self.ctx or MU.read_from_lcu(core)
        if not ctx or not ctx.my_team:
            return False
        data = self._serialize_ctx(ctx)
        if not data:
            return False
        my_team = data.get("myTeam") or []
        tpls = (self.get_chat_templates() or {}).get("templates") or lcu_tools.DEFAULT_CHAT_TEMPLATES
        idx = int(self.cfg.get("active_chat_tpl_idx") or 0)
        tpl = tpls[idx] if 0 <= idx < len(tpls) else tpls[0]
        raw_tpl = str((tpl or {}).get("text") or "")

        # 挑选我方高分段或首位关键队友代入模板，多人群发精简播报
        lines = []
        for p in my_team[:5]:
            msg = (raw_tpl
                   .replace("{name}", f"{p.get('name') or ''}{'#' + p['tagLine'] if p.get('tagLine') else ''}")
                   .replace("{hero}", p.get("heroName") or "-")
                   .replace("{winRate}", f"{p['winRate']:.1f}" if p.get("winRate") is not None else "-")
                   .replace("{kda}", str(p.get("kda")) if p.get("kda") is not None else "-")
                   .replace("{score}", str(p.get("score")) if p.get("score") is not None else "未查")
                   .replace("{tier}", p.get("tier") or "未定级")
                   .replace("{premade}", p.get("premade") or "单排")
                   .replace("{side}", "我方"))
            lines.append(msg)
        if not lines:
            return False
        # 控制消息长度避免客户端刷屏被限流：优先发含隐藏分的前 2 条或汇总
        summary_msg = " | ".join(lines[:2])
        res = lcu_tools.send_champ_select_chat(core, summary_msg[:300])
        return bool(res and res.get("ok"))

    def apply_recommended_runes(self, champion_id=None, map_id=12, position="NONE"):
        cid = champion_id
        if not cid and self.ctx:
            p = self.ctx.my_player()
            cid = p.get("championId") if p else None
        a = AS.get()
        hname = a.hero_name(cid) if cid else ""
        return lcu_tools.apply_recommended_runes(core, cid, map_id=map_id, position=position, hero_name=hname)

    def apply_recommended_spells(self, champion_id=None, map_id=12, position="NONE"):
        flash_pos = (self.auto.cfg or {}).get("flash_pos", "auto")
        return lcu_tools.apply_recommended_spells(core, champion_id=champion_id, map_id=map_id, position=position, flash_pos=flash_pos)

    def apply_recommended_item_set(self, champion_id=None, map_id=12):
        cid = champion_id
        if not cid and self.ctx:
            p = self.ctx.my_player()
            cid = p.get("championId") if p else None
        if not cid:
            return {"ok": False, "error": "未选中英雄"}
        hx = self._ensure_hx()
        bb = hx.build(cid) if hx else None
        a = AS.get()
        hname = a.hero_name(cid) if cid else ""
        custom_blocks = None
        try:
            import synergy_runtime as SYNR
            custom_blocks = SYNR.build_item_set_blocks(cid, fallback_build=bb)
        except Exception:
            custom_blocks = None
        return lcu_tools.apply_recommended_item_set(
            core, cid, bb, hero_name=hname, map_id=map_id, custom_blocks=custom_blocks,
        )

    def randomize_champ_select_skin(self, mode=None):
        m = mode or (self.auto.cfg or {}).get("skin_random_mode", "chroma_first")
        return lcu_tools.randomize_champ_select_skin(core, mode=m)

    def _build_overlay_hero_pack(self, cid, hx, a, asset_url):
        if not cid:
            return None, [], []
        bb = hx.build(cid)
        build_icons = []
        build_groups = {}
        if bb:
            for it in ((bb.get("starter") or [])[:2] + (bb.get("core") or [])[:4]):
                iid = it.get("id")
                build_icons.append({
                    "name": it.get("name") or "",
                    "iconUrl": asset_url(a.item_icon(iid)) if iid else "",
                })
            for grp in ("starter", "core", "boots", "optional"):
                arr = []
                for it in (bb.get(grp) or [])[:6]:
                    iid = it.get("id")
                    arr.append({
                        "id": iid,
                        "name": it.get("name") or str(iid),
                        "price": it.get("price") or hx.item_price(iid) or "",
                        "iconUrl": asset_url(a.item_icon(iid)) if iid else "",
                    })
                if arr:
                    build_groups[grp] = arr

        dmg = (hx.hero_damage or {}).get(str(cid)) or {}
        so = hx.skill_order(cid)
        cinfo = a.champion(cid) or {}
        hinfo = hx.hero(cid) or {}
        wr = cinfo.get("win_rate") if cinfo.get("win_rate") is not None else hinfo.get("win_rate")
        wr_pct = round(float(wr) * 100.0, 1) if isinstance(wr, (int, float)) else None
        hero_obj = {
            "id": cid,
            "name": a.hero_name(cid) or hinfo.get("name") or str(cid),
            "iconUrl": asset_url(a.hero_icon(cid)),
            "winRate": wr_pct,
            "buildIcons": build_icons,
            "build": build_groups,
            "skillOrder": so,
            "damage": {
                "physical": round((dmg.get("physical") or 0) * 100),
                "magic": round((dmg.get("magic") or 0) * 100),
            } if dmg else None,
            "coreText": " · ".join(x.get("name") or "" for x in ((bb or {}).get("core") or [])[:4]),
        }

        augs = []
        bad_augs = []
        mu = hx.matchup_for(cid)
        tried_tencent = False
        try:
            import augment_stats as AGS
            grouped = AGS.recommend_grouped(cid, per_tier=2, cache_only=True)
            for tier_name in ("棱彩", "黄金", "白银"):
                for r in (grouped.get(tier_name) or [])[:2]:
                    augs.append({
                        "name": r.get("name") or "",
                        "rarity": r.get("rarity") or tier_name,
                        "rarityColor": RARITY_COLOR.get(r.get("rarity") or tier_name, "#C8AA6E"),
                        "pickRate": r.get("pickRate") or 0,
                        "winRate": r.get("winRate"),
                        "deltaWinRate": r.get("deltaWinRate"),
                        "games": r.get("games"),
                        "grade": r.get("grade") or "",
                        "score": r.get("score"),
                        "coef": r.get("deltaWinRate") if r.get("deltaWinRate") is not None else (r.get("score") or r.get("pickRate") or 0),
                        "source": r.get("source") or "tencent",
                        "iconUrl": asset_url(r.get("iconPath")) if r.get("iconPath") else "",
                    })
            for r in AGS.avoid(cid, limit=3, cache_only=True):
                rar = r.get("rarity") or ""
                bad_augs.append({
                    "name": r.get("name") or "",
                    "rarity": rar,
                    "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                    "winRate": r.get("winRate"),
                    "deltaWinRate": r.get("deltaWinRate"),
                    "grade": r.get("grade") or "",
                    "coef": r.get("deltaWinRate") or 0,
                    "source": r.get("source") or "mayhem",
                    "iconUrl": asset_url(r.get("iconPath")) if r.get("iconPath") else "",
                })
            tried_tencent = bool(augs)
        except Exception:
            tried_tencent = False
        if not tried_tencent:
            for r in ((mu or {}).get("good") or [])[:6]:
                rar = r.get("rarity") or ""
                p = a.augment_icon(r.get("id")) or a.augment_icon(r.get("name"))
                augs.append({
                    "name": r["name"],
                    "rarity": rar,
                    "rarityColor": RARITY_COLOR.get(rar, "#C8AA6E"),
                    "coef": r.get("coef") or 0,
                    "source": "matchup",
                    "iconUrl": asset_url(p) if p else "",
                })
        if not bad_augs:
            for r in ((mu or {}).get("bad") or [])[:4]:
                p = a.augment_icon(r.get("id")) or a.augment_icon(r.get("name"))
                bad_augs.append({
                    "name": r["name"],
                    "rarity": r.get("rarity") or "",
                    "coef": r.get("coef") or 0,
                    "iconUrl": asset_url(p) if p else "",
                })
        return hero_obj, augs, bad_augs

    def overlay_preview_hero(self, champion_id):
        try:
            cid = int(champion_id)
        except Exception:
            return {"ok": False, "error": "无效英雄 ID"}
        a = AS.get()
        hx = hexdata.load()
        hero_obj, augs, bad_augs = self._build_overlay_hero_pack(cid, hx, a, asset_url)
        if not hero_obj:
            return {"ok": False, "error": "未找到英雄数据"}
        return {"ok": True, "hero": hero_obj, "augments": augs, "badAugments": bad_augs}

    def overlay_bench_swap(self, champion_id):
        """悬浮窗一键抢备战席英雄（直连 LCU bench swap）。"""
        try:
            cid = int(champion_id)
        except Exception:
            return {"ok": False, "error": "无效英雄 ID"}
        got = core.find_lcu()
        if not got:
            return {"ok": False, "error": "客户端未运行"}
        port, token = got
        ok, _data, code = automation._req(
            port, token, "/lol-champ-select/v1/session/bench/swap/%d" % cid, "POST", timeout=2.5)
        a = AS.get()
        nm = a.hero_name(cid) or str(cid)
        if ok:
            return {"ok": True, "championId": cid, "name": nm, "code": code}
        return {"ok": False, "championId": cid, "name": nm, "code": code, "error": "交换失败 HTTP %s" % code}

    def get_overlay_state(self):
        a = AS.get()
        hx = self._ensure_hx()
        hs = HS.get()
        snap = self.auto.snapshot()
        auto_txt = "自动化：关" if not snap["enabled"] else (
            "等待客户端" if not snap["client"] else self.auto.status_text())

        # 悬浮窗独立轮询，主窗口没开启自动读局时也要跟随客户端。
        connected = core.find_lcu()
        phase = core.lcu_get(*connected, "/lol-gameflow/v1/gameflow-phase", timeout=1.5) if connected else ""
        phase = phase.strip('"') if isinstance(phase, str) else ""
        cs_data = None
        selected = None
        ctx = None
        if phase == "ChampSelect":
            mode = "champ_select"
            cs_data = core.lcu_get(*connected, "/lol-champ-select/v1/session", timeout=1.5)
            me_puuid = (self.me or {}).get("puuid")
            selected = MU.local_champ_select_player(cs_data, me_puuid)
            ctx = MU.champ_select_context(cs_data, me_puuid)
        elif phase in ("GameStart", "InProgress", "Reconnect"):
            mode = "in_game"
            current = MU.read_from_lcu(core, timeout=1.5)
            if current and current.phase in ("GameStart", "InProgress", "Reconnect"):
                ctx = current
                selected = ctx.my_player()
        else:
            mode = "idle"

        if ctx is not None:
            cached = self.ctx
            if (cached and cached.phase == ctx.phase and cached.lineup_key == ctx.lineup_key
                    and cached.me_puuid == ctx.me_puuid):
                ctx = cached
            else:
                MU.enrich(ctx, hx)

        bench_enabled = False
        rerolls_left = 0
        bench_list = []
        if mode == "champ_select":
            if isinstance(cs_data, dict):
                bench_enabled = bool(cs_data.get("benchEnabled"))
                rerolls_left = int(cs_data.get("rerollsRemaining") or 0)
                prio_set = set((getattr(self.auto, "cfg", {}) or {}).get("bench_priority") or [])
                for bc in (cs_data.get("benchChampions") or []):
                    bcid = bc.get("championId") if isinstance(bc, dict) else bc
                    try:
                        bcid = int(bcid)
                    except Exception:
                        continue
                    if not bcid:
                        continue
                    cinfo = a.champion(bcid) or {}
                    hinfo = hx.hero(bcid) or {}
                    wr = cinfo.get("win_rate") if cinfo.get("win_rate") is not None else hinfo.get("win_rate")
                    wr_pct = round(float(wr) * 100.0, 1) if isinstance(wr, (int, float)) else None
                    raw_tier = cinfo.get("tier") or hinfo.get("tier")
                    if raw_tier:
                        b_tier = str(raw_tier) if str(raw_tier).upper().startswith("T") else f"T{raw_tier}"
                    elif wr_pct is not None:
                        b_tier = "T1" if wr_pct >= 53.5 else "T2" if wr_pct >= 51.5 else "T3" if wr_pct >= 49.0 else "T4" if wr_pct >= 46.5 else "T5"
                    else:
                        b_tier = ""
                    bdmg = (hx.hero_damage or {}).get(str(bcid)) or {}
                    if bdmg:
                        b_phys = float(bdmg.get("physical") or 0)
                        b_mag = float(bdmg.get("magic") or 0)
                        b_dtype = "物理" if b_phys >= 0.6 else ("魔法" if b_mag >= 0.6 else "混合")
                    else:
                        b_dtype = ""
                    bench_list.append({
                        "id": bcid,
                        "name": a.hero_name(bcid) or hinfo.get("name") or str(bcid),
                        "iconUrl": asset_url(a.hero_icon(bcid)),
                        "winRate": wr_pct,
                        "tier": b_tier,
                        "damageType": b_dtype,
                        "balanceBuffs": BB.get_buffs(bcid, "aram") if bcid else None,
                        "achieveBadge": ACH.badge_for(bcid, "aram", getattr(ctx, "me_puuid", None)) if bcid else None,
                        "inPriority": bcid in prio_set,
                    })
                bench_list.sort(key=lambda x: (not x["inPriority"], -(x["winRate"] or 0)))

        if not ctx:
            return {
                "ok": True, "hasMatch": False,
                "phase": phase, "mode": mode,
                "benchEnabled": bench_enabled, "rerollsRemaining": rerolls_left, "bench": bench_list,
                "autoText": auto_txt, "clickThrough": self._overlay_ct,
                "hideInGame": bool(self.cfg.get("overlay_hide_ingame", True)),
                "compact": bool(self._overlay_compact),
                "orbSide": self._overlay_orb_side,
            }

        cid = (selected or {}).get("championId")
        my_hero, augs, bad_augs = self._build_overlay_hero_pack(cid, hx, a, asset_url)
        me = ctx.my_player()

        scout = getattr(ctx, "scout", None) or {}
        premade = scout.get("premade") or {}
        intel_map = scout.get("intel") or {}

        def mini_team(team):
            out, scs = [], []
            for p in team[:5]:
                cid = p.get("championId")
                pu = p.get("puuid") or ""
                tier = (p.get("tier") or "").split(" ")[0]
                sc = p.get("score")
                tcol = TIER_COLOR.get(tier, "#A8A294")
                if sc is None and pu:
                    cached_sc = hs.get_cached_score(pu)
                    if cached_sc and isinstance(cached_sc.get("score"), (int, float)):
                        sc = cached_sc["score"]
                        tcol = cached_sc.get("tierColor") or tcol
                if isinstance(sc, (int, float)):
                    scs.append(sc)
                g = premade.get(pu) if pu else None
                it = (intel_map.get(pu) or {}) if pu else {}
                rf = hs.get_player_quick_form(pu) if pu else None
                if rf is None and it.get("games", 0) >= 3:
                    rf = {"winRate": it.get("winRate", 0), "streak": it.get("streak", 0)}
                out.append({
                    "puuid": pu,
                    "name": p.get("heroName") or a.hero_name(cid) or "-",
                    "playerName": p.get("name") or "",
                    "iconUrl": asset_url(a.hero_icon(cid)) if cid else "",
                    "score": sc,
                    "tierColor": tcol,
                    "recentForm": rf,
                    "premade": players.premade_text(g) if g else "",
                    "winRateTeam": bool(g.get("isWinrateTeam")) if g else False,
                    "emperorTeam": bool(g.get("emperorTeam")) if g else False,
                    "damageTeam": bool(g.get("damageTeam")) if g else False,
                    "isEmperor": bool(it.get("isEmperor")),
                    "flashSwap": (it.get("flashSwap") or {}).get("label") or "",
                    "tag": p.get("_tag") or "",
                    "balanceBuffs": BB.get_buffs(cid, "aram") if cid else None,
                })
            return out, (round(sum(scs) / len(scs)) if scs else None)

        my_t, my_avg = mini_team(ctx.my_team)
        th_t, th_avg = mini_team(ctx.their_team)
        diff = (my_avg - th_avg) if (my_avg is not None and th_avg is not None) else None
        exp_win = round(100.0 / (1.0 + (10.0 ** (-diff / 400.0))), 1) if diff is not None else None

        qid = getattr(ctx, "queue_id", None)
        qname = getattr(ctx, "queue_name", "") or ""
        has_runes = not (qid in (2400, 1700) or "海克斯" in qname or "竞技场" in qname)

        phys_cnt = sum(1 for p in ctx.my_team if p.get("damageType") == "物理")
        magic_cnt = sum(1 for p in ctx.my_team if p.get("damageType") == "魔法")
        need_dmg = ""
        team_dmg_hint = ""
        if magic_cnt >= 3 and phys_cnt <= 1:
            need_dmg = "物理"
            team_dmg_hint = f"我方偏AP {magic_cnt}:{phys_cnt} · 缺物理"
        elif phys_cnt >= 3 and magic_cnt <= 1:
            need_dmg = "魔法"
            team_dmg_hint = f"我方偏AD {phys_cnt}:{magic_cnt} · 缺魔法"
        elif phys_cnt + magic_cnt >= 2:
            team_dmg_hint = f"物理{phys_cnt} / 魔法{magic_cnt}"

        my_wr = None
        if me:
            raw_mwr = me.get("winRate")
            if isinstance(raw_mwr, (int, float)):
                my_wr = round(float(raw_mwr) * 100.0, 1) if raw_mwr <= 1.0 else round(float(raw_mwr), 1)
            elif me.get("championId"):
                mh_info = hx.hero(me.get("championId")) or {}
                if isinstance(mh_info.get("win_rate"), (int, float)):
                    my_wr = round(float(mh_info["win_rate"]) * 100.0, 1)

        best_idx = None
        best_wr = -1.0
        for idx, b in enumerate(bench_list):
            bwr = b.get("winRate")
            b["deltaWinRate"] = round(bwr - my_wr, 1) if (bwr is not None and my_wr is not None) else None
            b["fillsNeed"] = bool(need_dmg and b.get("damageType") == need_dmg)
            b["recommended"] = False
            if bwr is not None:
                qualifies = (b["deltaWinRate"] is not None and b["deltaWinRate"] >= 2.0) or (my_wr is None and bwr >= 53.5)
                if qualifies and bwr > best_wr:
                    best_wr = bwr
                    best_idx = idx
        if best_idx is not None:
            bench_list[best_idx]["recommended"] = True

        map_id = 11 if qid in (400, 420, 430, 440, 490) else 12
        return {
            "ok": True,
            "hasMatch": True,
            "phase": phase,
            "mode": mode,
            "queueId": qid,
            "mapId": map_id,
            "hasRunes": has_runes,
            "teamDmgHint": team_dmg_hint,
            "benchEnabled": bench_enabled,
            "rerollsRemaining": rerolls_left,
            "bench": bench_list,
            "autoText": auto_txt,
            "clickThrough": self._overlay_ct,
            "hideInGame": bool(self.cfg.get("overlay_hide_ingame", True)),
            "compact": bool(self._overlay_compact),
            "orbSide": self._overlay_orb_side,
            "myHero": my_hero,
            "augments": augs,
            "badAugments": bad_augs,
            "myTeam": my_t,
            "theirTeam": th_t,
            "alerts": (scout.get("alerts") or [])[:3],
            "teamElo": {"myAvg": my_avg, "theirAvg": th_avg, "diff": diff, "expectedWin": exp_win},
        }


def _prime_windows_platform():
    """让 pywebview 使用 Python 的 Windows 版本缓存，避免启动时等待 WMI。"""
    wmi_query = getattr(platform, "_wmi_query", None)
    if os.name != "nt" or wmi_query is None:
        return

    def unavailable(*args, **kwargs):
        raise OSError("Use the Windows version API during startup")

    # Python 3.12+ 会先查 WMI。触发标准库的本地回退，再恢复正常探测函数。
    platform._wmi_query = unavailable
    try:
        platform.system()
    finally:
        platform._wmi_query = wmi_query


def main():
    _prime_windows_platform()
    _enable_dpi_awareness()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HaidouKit.Desktop")
    import augment_stats as AGS
    AGS.start_background_refresh()
    api = BridgeAPI(base_url="")
    srv, port = start_http_server(bridge_api=api)
    base_url = "http://127.0.0.1:%d" % port
    api.base_url = base_url

    win = webview.create_window(
        "HaidouKit Open · 海克斯大乱斗开源助手",
        url=base_url + "/",
        js_api=api,
        width=1540,
        height=920,
        min_size=(960, 620),
        background_color="#010A13",
        text_select=True,
        frameless=True,
        easy_drag=False,
    )
    api.set_main_window(win)

    ox, oy = api._ensure_overlay_pos()
    sf = _primary_scale_factor()
    ov_win = webview.create_window(
        "HaidouKit Overlay",
        url=base_url + "/overlay.html",
        js_api=api,
        width=410,
        height=600,
        min_size=(42, 42),
        x=int(round(ox / sf)),
        y=int(round(oy / sf)),
        resizable=False,
        frameless=True,
        shadow=False,
        easy_drag=False,
        on_top=True,
        hidden=True,
        background_color="#050F1E",
    )
    api.set_overlay_window(ov_win)

    def _set_window_icon(window):
        # pywebview's start(icon=...) is ignored by the Windows backend;
        # use BeginInvoke so we never deadlock WinForms UI thread inside on_shown.
        if not window or not os.path.exists(APP_ICON_PATH):
            return
        try:
            nat = getattr(window, "native", None)
            if not nat:
                return
            from System import Action
            from System.Drawing import Icon

            def _apply():
                try:
                    nat.Icon = Icon(APP_ICON_PATH)
                except Exception:
                    pass

            if getattr(nat, "InvokeRequired", False):
                nat.BeginInvoke(Action(_apply))
            else:
                _apply()
        except Exception:
            pass

    def _on_shown():
        _set_window_icon(win)
        hwnd = get_hwnd(win)
        dark_titlebar(hwnd)
        round_window_corners(hwnd)
        if hwnd:
            try:
                wx, wy, ww, wh = get_monitor_work_area(hwnd)
                rc = _RECT()
                _U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc))
                cur_w = max(960, rc.right - rc.left)
                cur_h = max(620, rc.bottom - rc.top)
                fit_w = min(cur_w, int(ww * 0.94))
                fit_h = min(cur_h, int(wh * 0.94))
                cx = wx + max(0, (ww - fit_w) // 2)
                cy = wy + max(0, (wh - fit_h) // 2)
                set_hwnd_rect(hwnd, cx, cy, fit_w, fit_h)
            except Exception:
                pass

        def _boot_bg():
            if api._closing.wait(0.35):
                return
            # 1) 静默同步当前账号战绩到离线缓存
            try:
                HS.get().sync_summoner_history(
                    core, puuid=None, count=15,
                    region=api.cfg.get("region", "HN1"), assets_mod=AS.get())
            except Exception:
                pass
            # 2) 悬浮窗自启（若当前已在对局内且开启了游戏内隐藏，则暂不弹出）
            if not api._closing.is_set() and api.cfg.get("overlay_auto_start", True):
                phase = None
                got = core.find_lcu()
                if got:
                    ph = core.lcu_get(got[0], got[1], "/lol-gameflow/v1/gameflow-phase", timeout=2)
                    if isinstance(ph, str):
                        phase = ph.strip('"')
                if not (api.cfg.get("overlay_hide_ingame", True) and phase in ("GameStart", "InProgress", "Reconnect")):
                    api._show_overlay_now()
            # 3) 若独立开启了按住 Tab 胜率/出装 HUD，则后台挂载监听器
            if not api._closing.is_set() and api.cfg.get("tab_hud_enabled"):
                api._start_tab_hud_watcher()
            # 4) 后台预热海克斯协同库，消除首次选卡或按 Tab 时的冷启动延迟
            if not api._closing.is_set():
                try:
                    import synergy_runtime as SYNR
                    SYNR.load_synergy_data()
                except Exception:
                    pass

        threading.Thread(target=_boot_bg, daemon=True).start()

    def _on_closing():
        api._closing.set()

    def _on_closed():
        overlay = api._overlay_win
        api._overlay_win = None
        if overlay is not None:
            try:
                overlay.destroy()
            except Exception:
                pass
        cs_ov = getattr(api, "_cs_overlay", None)
        api._cs_overlay = None
        if cs_ov is not None:
            try:
                cs_ov.destroy()
            except Exception:
                pass

    def _stop_app_tasks():
        def _stop_augment():
            try:
                MH.close()
            except Exception:
                pass
            try:
                api._stop_pick_click_watcher()
                api._stop_tab_hud_watcher()
                if api._aug_ocr is not None:
                    api._aug_ocr.stop()
            finally:
                if api._aug_bar is not None:
                    api._aug_bar.destroy()
                    api._aug_bar = None

        def _stop_server():
            try:
                srv.shutdown()
            finally:
                srv.server_close()

        def _run_cleanup(stop):
            try:
                stop()
            except Exception:
                pass

        jobs = [threading.Thread(target=_run_cleanup, args=(stop,))
                for stop in (api.auto.stop, _stop_augment, _stop_server)]
        for job in jobs:
            job.start()
        for job in jobs:
            job.join()

    win.events.shown += _on_shown
    ov_win.events.shown += lambda: _set_window_icon(ov_win)
    win.events.closing += _on_closing
    win.events.closed += _on_closed
    try:
        webview.start(gui="edgechromium", debug=False)
    finally:
        api._closing.set()
        _stop_app_tasks()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
