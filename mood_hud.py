#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mood_hud.py —— 纯 Win32 分层鼠标穿透 HUD（连败降血压 / 连胜氛围提示）

特点：
1. 纯 UpdateLayeredWindow + WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE，
   全程鼠标穿透、不抢焦点、无边框、不加 SetWindowDisplayAffinity。
2. 平滑淡入 → 停留 → 平滑淡出 → 自动销毁窗口与 GDI 资源。
"""

import ctypes
import ctypes.wintypes as wt
import os
import random
import threading
import time

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

ULW_ALPHA = 0x00000002
AC_SRC_ALPHA = 0x01
BI_RGB = 0
DIB_RGB_COLORS = 0
SPI_GETWORKAREA = 0x0030

_TILT_TIPS = (
    "建议喝口水、站起来伸个懒腰，缓 2 分钟再开下一把",
    "连败定律：越急越容易排到奇行种，先歇一口气",
    "下把选个快乐英雄放松一下，胜负随缘",
    "深呼吸一次，把这把的锅甩给发牌员，下把重新开始",
)

_TILT_HEAVY_TIPS = (
    "血压监测偏高！强烈建议先离开电脑 5 分钟透透气",
    "连续逆风局辛苦了，今天手气欠佳，不如先换个心情",
)

_HOT_TIPS = (
    "状态拉满，趁热打铁继续连胜！",
    "今天大乱斗指定主角，手感滚烫冲起来！",
    "发牌员正在偏爱你，稳住节奏拿下下一局！",
)


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BITMAPINFOHEADER),
        ("bmiColors", wt.DWORD * 3),
    ]


_WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


_U32 = ctypes.windll.user32 if os.name == "nt" else None
_G32 = ctypes.windll.gdi32 if os.name == "nt" else None
_K32 = ctypes.windll.kernel32 if os.name == "nt" else None

if _U32 is not None:
    _U32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    _U32.DefWindowProcW.restype = ctypes.c_ssize_t
    _U32.UpdateLayeredWindow.argtypes = [
        wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
        wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
        ctypes.POINTER(_BLENDFUNCTION), wt.DWORD,
    ]
    _U32.UpdateLayeredWindow.restype = wt.BOOL

_LOCK = threading.Lock()
_ACTIVE_STOP = None
_ACTIVE_THREAD = None
_SEQ = 0


def evaluate_streak(streak, loss_threshold=3, win_threshold=4):
    """根据连胜/连败数生成提示文案；未达阈值返回 None。"""
    try:
        s = int(streak or 0)
    except (TypeError, ValueError):
        return None
    lt = max(2, int(loss_threshold or 3))
    wt_num = max(2, int(win_threshold or 4))

    if s <= -lt:
        n = abs(s)
        pool = _TILT_HEAVY_TIPS if n >= lt + 2 else _TILT_TIPS
        return {
            "mood": "tilt",
            "title": f"血压监测 · {n} 连败",
            "subtitle": random.choice(pool),
        }
    if s >= wt_num:
        return {
            "mood": "hot",
            "title": f"手感火热 · {s} 连胜",
            "subtitle": random.choice(_HOT_TIPS),
        }
    return None


def _get_font(size, bold=True):
    from PIL import ImageFont

    candidates = (
        ("C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf")
        if bold else
        ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf")
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _fit_text(draw, text, max_w, base_sz, bold):
    sz = base_sz
    while sz >= 11:
        f = _get_font(sz, bold=bold)
        box = draw.textbbox((0, 0), text, font=f)
        if (box[2] - box[0]) <= max_w:
            return f
        sz -= 2
    return _get_font(11, bold=bold)


def render_hud_rgba(w, h, mood, title, subtitle, scale=2):
    """使用 Pillow 2x 超采样渲染海克斯磨砂玻璃 HUD，返回 (w, h) RGBA Image。"""
    from PIL import Image, ImageDraw

    ss = max(1, int(scale))
    cw, ch = max(80, int(w)) * ss, max(36, int(h)) * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    is_hot = mood == "hot"
    if is_hot:
        bg_col = (24, 18, 10, 232)
        border_col = (224, 182, 92, 210)
        accent_col = (245, 206, 118, 255)
        title_col = (248, 224, 165, 255)
        sub_col = (214, 204, 184, 240)
        badge_bg = (245, 206, 118, 36)
        glyph = "▲"
    else:
        bg_col = (8, 20, 38, 232)
        border_col = (64, 198, 226, 200)
        accent_col = (94, 224, 244, 255)
        title_col = (165, 242, 252, 255)
        sub_col = (196, 214, 230, 240)
        badge_bg = (94, 224, 244, 34)
        glyph = "❄"

    radius = 12 * ss
    pad = 2 * ss
    draw.rounded_rectangle(
        (pad, pad, cw - pad - 1, ch - pad - 1),
        radius=radius, fill=bg_col, outline=border_col, width=max(1, int(1.5 * ss)),
    )

    # 左侧竖向能量条
    bar_x0 = pad + 8 * ss
    bar_y0 = pad + 11 * ss
    bar_y1 = ch - pad - 11 * ss
    draw.rounded_rectangle(
        (bar_x0, bar_y0, bar_x0 + 4 * ss, bar_y1),
        radius=2 * ss, fill=accent_col,
    )

    # 左侧徽标圆圈
    ic_cx = bar_x0 + 22 * ss
    ic_cy = ch // 2
    ic_r = 14 * ss
    draw.ellipse(
        (ic_cx - ic_r, ic_cy - ic_r, ic_cx + ic_r, ic_cy + ic_r),
        fill=badge_bg, outline=border_col, width=max(1, ss),
    )
    gf = _get_font(15 * ss, bold=True)
    gbox = draw.textbbox((0, 0), glyph, font=gf)
    gw, gh = gbox[2] - gbox[0], gbox[3] - gbox[1]
    draw.text((ic_cx - gw / 2, ic_cy - gh / 2 - 1 * ss), glyph, font=gf, fill=accent_col)

    text_x = ic_cx + ic_r + 12 * ss
    max_tw = max(40, cw - text_x - 16 * ss)

    tf = _fit_text(draw, title, max_tw, 16 * ss, bold=True)
    sf = _fit_text(draw, subtitle, max_tw, 12 * ss, bold=False)

    draw.text((text_x, 14 * ss), title, font=tf, fill=title_col)
    draw.text((text_x, 40 * ss), subtitle, font=sf, fill=sub_col)

    if ss > 1:
        canvas = canvas.resize((int(w), int(h)), Image.LANCZOS)
    return canvas


def _work_area():
    if _U32 is None:
        return (0, 0, 1920, 1080)
    rect = wt.RECT()
    if _U32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return (rect.left, rect.top, rect.right, rect.bottom)
    return (0, 0, _U32.GetSystemMetrics(0), _U32.GetSystemMetrics(1))


def _dpi_scale():
    try:
        import augment_overlay as AO
        return float(AO.dpi_scale() or 1.0)
    except Exception:
        return 1.0


def _compute_rect(position, w_phys, h_phys, pad=24):
    left, top, right, bottom = _work_area()
    pos = (position or "top_right").strip().lower()
    if pos == "top_center":
        x = left + max(0, (right - left - w_phys) // 2)
        y = top + pad
    elif pos == "bottom_right":
        x = max(left, right - w_phys - pad)
        y = max(top, bottom - h_phys - pad)
    else:  # top_right
        x = max(left, right - w_phys - pad)
        y = top + pad
    return x, y


def _run_banner_thread(stop_ev, mood, title, subtitle, position, duration):
    global _SEQ
    if os.name != "nt" or _U32 is None or _G32 is None or _K32 is None:
        return

    scale = _dpi_scale()
    w_phys = max(300, int(round(396 * scale)))
    h_phys = max(64, int(round(74 * scale)))
    x, y = _compute_rect(position, w_phys, h_phys, pad=max(16, int(round(24 * scale))))

    img = render_hud_rgba(w_phys, h_phys, mood, title, subtitle, scale=2)

    import numpy as np
    rgba = np.array(img, dtype=np.uint16)
    a = rgba[:, :, 3:4]
    rgb_pre = ((rgba[:, :, :3] * a + 127) // 255).astype(np.uint8)
    bgra = np.empty((h_phys, w_phys, 4), dtype=np.uint8)
    bgra[:, :, 0] = rgb_pre[:, :, 2]
    bgra[:, :, 1] = rgb_pre[:, :, 1]
    bgra[:, :, 2] = rgb_pre[:, :, 0]
    bgra[:, :, 3] = a[:, :, 0].astype(np.uint8)

    _SEQ += 1
    cls = f"HaidouMoodHUD_{_SEQ}"

    def _proc(hwnd, msg, wp, lp):
        return _U32.DefWindowProcW(hwnd, msg, wt.WPARAM(wp), wt.LPARAM(lp))

    wndproc = _WNDPROC(_proc)
    hinst = _K32.GetModuleHandleW(None)
    wc = _WNDCLASSW()
    wc.lpfnWndProc = wndproc
    wc.hInstance = hinst
    wc.lpszClassName = cls
    _U32.RegisterClassW(ctypes.byref(wc))

    hwnd = None
    hdc_s = None
    hdc_m = None
    bmp = None
    old_bmp = None
    try:
        ex = (WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TRANSPARENT
              | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        hwnd = _U32.CreateWindowExW(
            ex, cls, "HaidouMoodHUD", WS_POPUP,
            x, y, w_phys, h_phys, None, None, hinst, None,
        )
        if not hwnd:
            return

        hdc_s = _U32.GetDC(None)
        hdc_m = _G32.CreateCompatibleDC(hdc_s)

        bi = _BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = w_phys
        bi.bmiHeader.biHeight = -h_phys
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = BI_RGB
        bits = ctypes.c_void_p()
        bmp = _G32.CreateDIBSection(
            hdc_s, ctypes.byref(bi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0
        )
        if not bmp or not bits:
            return
        old_bmp = _G32.SelectObject(hdc_m, bmp)
        raw_bytes = bgra.tobytes()
        ctypes.memmove(bits.value, raw_bytes, len(raw_bytes))

        ps = wt.POINT(0, 0)
        pd = wt.POINT(x, y)
        sz = wt.SIZE(w_phys, h_phys)

        def _paint(alpha):
            bf = _BLENDFUNCTION(0, 0, max(0, min(255, int(alpha))), AC_SRC_ALPHA)
            _U32.UpdateLayeredWindow(
                hwnd, hdc_s, ctypes.byref(pd), ctypes.byref(sz),
                hdc_m, ctypes.byref(ps), 0, ctypes.byref(bf), ULW_ALPHA,
            )

        _paint(0)
        _U32.SetWindowPos(
            hwnd, HWND_TOPMOST, x, y, w_phys, h_phys,
            SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW,
        )
        _U32.ShowWindow(hwnd, 5)

        def _pump():
            msg = wt.MSG()
            while _U32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                _U32.TranslateMessage(ctypes.byref(msg))
                _U32.DispatchMessageW(ctypes.byref(msg))

        # Fade in (~0.32s)
        for step in range(1, 9):
            if stop_ev.is_set():
                return
            _paint(int(242 * step / 8))
            _pump()
            stop_ev.wait(0.04)

        # Hold
        hold_end = time.monotonic() + max(0.5, float(duration))
        while not stop_ev.is_set() and time.monotonic() < hold_end:
            _pump()
            stop_ev.wait(0.05)

        # Fade out (~0.5s)
        for step in range(9, -1, -1):
            if stop_ev.is_set():
                return
            _paint(int(242 * step / 10))
            _pump()
            stop_ev.wait(0.05)
    finally:
        if old_bmp and hdc_m:
            try:
                _G32.SelectObject(hdc_m, old_bmp)
            except Exception:
                pass
        if bmp:
            try:
                _G32.DeleteObject(bmp)
            except Exception:
                pass
        if hdc_m:
            try:
                _G32.DeleteDC(hdc_m)
            except Exception:
                pass
        if hdc_s:
            try:
                _u32_rel = _U32.ReleaseDC(None, hdc_s)
            except Exception:
                pass
        if hwnd:
            try:
                _U32.DestroyWindow(hwnd)
            except Exception:
                pass
        try:
            _U32.UnregisterClassW(cls, hinst)
        except Exception:
            pass


def close():
    """立即关闭并销毁当前正在显示的穿透 HUD。"""
    global _ACTIVE_STOP, _ACTIVE_THREAD
    with _LOCK:
        ev = _ACTIVE_STOP
        th = _ACTIVE_THREAD
        _ACTIVE_STOP = None
        _ACTIVE_THREAD = None
    if ev is not None:
        ev.set()
    if th is not None and th.is_alive() and threading.current_thread() is not th:
        th.join(timeout=1.0)


def show_banner(mood, title, subtitle, position="top_right", duration=5.5):
    """在后台线程弹出无打扰鼠标穿透 HUD 横幅。"""
    global _ACTIVE_STOP, _ACTIVE_THREAD
    close()
    ev = threading.Event()
    th = threading.Thread(
        target=_run_banner_thread,
        args=(ev, mood, title, subtitle, position, duration),
        daemon=True,
    )
    with _LOCK:
        _ACTIVE_STOP = ev
        _ACTIVE_THREAD = th
    th.start()
    return True


def maybe_notify_streak(streak, enabled=True, position="top_right", loss_threshold=3, win_threshold=4, duration=5.5):
    """若开启且连胜/连败达到阈值，弹出穿透提示；返回评估结果 dict 或 None。"""
    if not enabled:
        return None
    info = evaluate_streak(streak, loss_threshold=loss_threshold, win_threshold=win_threshold)
    if not info:
        return None
    show_banner(info["mood"], info["title"], info["subtitle"], position=position, duration=duration)
    return info
