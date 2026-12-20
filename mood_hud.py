#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mood_hud.py —— 纯 Win32 分层鼠标穿透 HUD（锚定 LOL 客户端的胜利庆贺 / 连败降血压横幅）

特点：
1. 纯 UpdateLayeredWindow + WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE，
   全程鼠标穿透、不抢焦点、无边框、不注入任何客户端进程。
2. 支持精准锚定 LeagueClientUx (RCLIENT) 或无边框局内窗口 (RiotWindowClass)，
   跟随客户端移动，并带平滑滑入、流光扫过与淡出动效。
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
DWMWA_EXTENDED_FRAME_BOUNDS = 9

VALID_POSITIONS = (
    "client_center",
    "client_top",
    "top_center",
    "top_right",
    "bottom_right",
)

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

_WIN_TIPS = (
    "漂亮！这把发挥稳健，保持手感继续冲！",
    "干得漂亮！赢下这一局，下把继续拿捏！",
    "轻松拿下胜利！好状态已经点亮，再来一局？",
    "这局表现太帅了，海克斯能量已充满！",
)

_WIN_STREAK_TIPS = (
    "连胜势头已起！节奏拉满，继续扩大战果！",
    "连战连捷！发牌员和队友都在状态，乘胜追击！",
    "手感越来越烫了，下一把直接起飞！",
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
_DWM = getattr(ctypes.windll, "dwmapi", None) if os.name == "nt" else None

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


def evaluate_streak(streak, loss_threshold=3, win_threshold=4, every_win=False, kda_text=""):
    """根据连胜/连败数生成提示文案；未达阈值返回 None。"""
    try:
        s = int(streak or 0)
    except (TypeError, ValueError):
        return None
    lt = max(2, int(loss_threshold or 3))
    wt_num = max(2, int(win_threshold or 4))
    kda = str(kda_text or "").strip()

    if s <= -lt:
        n = abs(s)
        pool = _TILT_HEAVY_TIPS if n >= lt + 2 else _TILT_TIPS
        return {
            "mood": "tilt",
            "tier": "heavy" if n >= lt + 2 else "tilt",
            "badge": f"{n}L",
            "title": f"血压监测 · {n} 连败",
            "subtitle": random.choice(pool),
        }
    if s >= wt_num:
        tip = random.choice(_HOT_TIPS)
        return {
            "mood": "hot",
            "tier": "legend" if s >= wt_num + 2 else "hot",
            "badge": f"{s}W",
            "title": f"手感火热 · {s} 连胜",
            "subtitle": f"{kda} · {tip}" if kda else tip,
        }
    if every_win and s >= 1:
        if s == 1:
            tip = random.choice(_WIN_TIPS)
            return {
                "mood": "win",
                "tier": "win",
                "badge": "WIN",
                "title": "漂亮拿下 · 本局胜利",
                "subtitle": f"{kda} · {tip}" if kda else tip,
            }
        tip = random.choice(_WIN_STREAK_TIPS)
        return {
            "mood": "win",
            "tier": "streak",
            "badge": f"{s}W",
            "title": f"连战连捷 · {s} 连胜",
            "subtitle": f"{kda} · {tip}" if kda else tip,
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


def _lerp_col(c0, c1, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c0, c1))


def _composite_sheen_rgba(base_rgba, sheen_pos):
    """在 RGBA numpy 数组上快速叠加一条斜向流光扫过效果。"""
    import numpy as np

    if sheen_pos is None:
        return base_rgba
    t = float(sheen_pos)
    if t < -0.25 or t > 1.25:
        return base_rgba

    h, w, _ = base_rgba.shape
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    diag = xs - ys * 0.28
    dist = np.abs(diag - t)
    band = np.clip(1.0 - dist / 0.14, 0.0, 1.0)
    band = (band * band) * 0.34

    out = base_rgba.copy()
    alpha_mask = (out[:, :, 3:4].astype(np.float32) / 255.0)
    boost = (band[:, :, None] * alpha_mask * 255.0)
    rgb = out[:, :, :3].astype(np.float32)
    rgb = np.clip(rgb + boost, 0.0, 255.0)
    out[:, :, :3] = rgb.astype(np.uint8)
    return out


def render_hud_rgba(w, h, mood, title, subtitle, scale=2, badge="", sheen_pos=None):
    """使用 Pillow 2x 超采样渲染高存在感海克斯横幅，返回 (w, h) RGBA Image。"""
    from PIL import Image, ImageDraw
    import numpy as np

    ss = max(1, int(scale))
    cw, ch = max(120, int(w)) * ss, max(48, int(h)) * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    m = str(mood or "tilt").lower()
    if m == "hot":
        top_col = (44, 29, 10, 242)
        bot_col = (20, 13, 6, 246)
        glow_col = (248, 206, 98)
        border_col = (245, 205, 108, 240)
        inner_border = (255, 236, 175, 130)
        accent_col = (252, 214, 118, 255)
        title_col = (255, 236, 178, 255)
        sub_col = (228, 216, 192, 245)
        badge_bg = (248, 206, 98, 46)
        default_glyph = "★"
    elif m == "win":
        top_col = (10, 38, 62, 242)
        bot_col = (6, 20, 38, 246)
        glow_col = (11, 198, 227)
        border_col = (222, 186, 106, 235)
        inner_border = (11, 210, 235, 140)
        accent_col = (42, 226, 244, 255)
        title_col = (246, 234, 196, 255)
        sub_col = (202, 228, 240, 245)
        badge_bg = (11, 198, 227, 42)
        default_glyph = "✦"
    else:
        top_col = (8, 26, 48, 242)
        bot_col = (5, 14, 28, 246)
        glow_col = (64, 198, 226)
        border_col = (74, 206, 232, 225)
        inner_border = (140, 235, 248, 105)
        accent_col = (94, 224, 244, 255)
        title_col = (175, 244, 252, 255)
        sub_col = (196, 216, 232, 242)
        badge_bg = (94, 224, 244, 36)
        default_glyph = "❄"

    margin = max(4, int(round(min(cw, ch) * 0.06)))
    radius = max(8 * ss, int(round(min(cw, ch) * 0.14)))

    # 外发光光晕层
    for step, alpha_val in ((3, 24), (2, 46), (1, 80)):
        off = max(1, step * ss)
        x0 = max(0, margin - off)
        y0 = max(0, margin - off)
        x1 = min(cw - 1, cw - margin - 1 + off)
        y1 = min(ch - 1, ch - margin - 1 + off)
        draw.rounded_rectangle(
            (x0, y0, x1, y1),
            radius=radius + off,
            outline=(*glow_col, alpha_val),
            width=max(1, ss),
        )

    # 主卡圆角渐变背景
    card_x0, card_y0 = margin, margin
    card_x1, card_y1 = cw - margin - 1, ch - margin - 1
    card_w = max(1, card_x1 - card_x0 + 1)
    card_h = max(1, card_y1 - card_y0 + 1)

    grad = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for py in range(card_y0, card_y1 + 1):
        t = (py - card_y0) / max(1, card_h - 1)
        gdraw.line([(card_x0, py), (card_x1, py)], fill=_lerp_col(top_col, bot_col, t))

    mask = Image.new("L", (cw, ch), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((card_x0, card_y0, card_x1, card_y1), radius=radius, fill=255)
    canvas = Image.composite(grad, canvas, mask)
    draw = ImageDraw.Draw(canvas)

    # 双层海克斯边框
    draw.rounded_rectangle(
        (card_x0, card_y0, card_x1, card_y1),
        radius=radius,
        outline=border_col,
        width=max(1, int(round(1.6 * ss))),
    )
    inset = max(2, int(round(2.5 * ss)))
    if card_w > 20 * ss and card_h > 20 * ss:
        draw.rounded_rectangle(
            (card_x0 + inset, card_y0 + inset, card_x1 - inset, card_y1 - inset),
            radius=max(4 * ss, radius - inset),
            outline=inner_border,
            width=max(1, ss // 2 or 1),
        )

    # 顶部中央高光灯带
    bar_w = max(24 * ss, int(card_w * 0.34))
    bar_x0 = (cw - bar_w) // 2
    draw.rounded_rectangle(
        (bar_x0, card_y0, bar_x0 + bar_w, card_y0 + max(2, int(2.5 * ss))),
        radius=max(1, ss),
        fill=accent_col,
    )

    # 左侧竖向能量柱
    ebar_x0 = card_x0 + max(6 * ss, int(card_w * 0.02))
    ebar_y0 = card_y0 + max(8 * ss, int(card_h * 0.16))
    ebar_y1 = card_y1 - max(8 * ss, int(card_h * 0.16))
    draw.rounded_rectangle(
        (ebar_x0, ebar_y0, ebar_x0 + max(3 * ss, int(round(3.5 * ss))), ebar_y1),
        radius=max(1, 2 * ss),
        fill=accent_col,
    )

    # 左侧徽章圆环
    ic_r = max(12 * ss, min(int(card_h * 0.29), int(card_w * 0.08)))
    ic_cx = ebar_x0 + max(8 * ss, int(card_w * 0.025)) + ic_r
    ic_cy = ch // 2
    draw.ellipse(
        (ic_cx - ic_r, ic_cy - ic_r, ic_cx + ic_r, ic_cy + ic_r),
        fill=badge_bg,
        outline=border_col,
        width=max(1, int(round(1.5 * ss))),
    )
    badge_txt = str(badge or "").strip() or default_glyph
    badge_sz = max(10 * ss, int(round(ic_r * (0.72 if len(badge_txt) >= 3 else 0.92))))
    gf = _fit_text(draw, badge_txt, int(ic_r * 1.65), badge_sz, bold=True)
    gbox = draw.textbbox((0, 0), badge_txt, font=gf)
    gw, gh = gbox[2] - gbox[0], gbox[3] - gbox[1]
    draw.text((ic_cx - gw / 2 - gbox[0], ic_cy - gh / 2 - gbox[1]), badge_txt, font=gf, fill=accent_col)

    # 右侧装饰星芒点缀
    if card_w >= 260 * ss:
        sx = card_x1 - max(14 * ss, int(card_w * 0.04))
        sy = card_y0 + max(12 * ss, int(card_h * 0.24))
        sr = max(3 * ss, int(round(4 * ss)))
        draw.line([(sx - sr, sy), (sx + sr, sy)], fill=(*glow_col, 190), width=max(1, ss))
        draw.line([(sx, sy - sr), (sx, sy + sr)], fill=(*glow_col, 190), width=max(1, ss))

    # 主标题 & 副标题（带轻量暗底投影保证高可读性）
    text_x = ic_cx + ic_r + max(10 * ss, int(card_w * 0.025))
    max_tw = max(40, card_x1 - text_x - max(14 * ss, int(card_w * 0.035)))

    base_t_sz = max(14 * ss, int(round(card_h * 0.235)))
    base_s_sz = max(11 * ss, int(round(card_h * 0.148)))
    tf = _fit_text(draw, title, max_tw, base_t_sz, bold=True)
    sf = _fit_text(draw, subtitle, max_tw, base_s_sz, bold=False)

    tbox = draw.textbbox((0, 0), title, font=tf)
    sbox = draw.textbbox((0, 0), subtitle, font=sf)
    th = tbox[3] - tbox[1]
    sh = sbox[3] - sbox[1]
    gap = max(4 * ss, int(card_h * 0.08))
    total_th = th + gap + sh
    ty = card_y0 + max(6 * ss, (card_h - total_th) // 2) - tbox[1]
    sy = ty + tbox[1] + th + gap - sbox[1]

    shadow_off = max(1, ss)
    draw.text((text_x + shadow_off, ty + shadow_off), title, font=tf, fill=(0, 0, 0, 175))
    draw.text((text_x, ty), title, font=tf, fill=title_col)
    draw.text((text_x + shadow_off, sy + shadow_off), subtitle, font=sf, fill=(0, 0, 0, 150))
    draw.text((text_x, sy), subtitle, font=sf, fill=sub_col)

    if sheen_pos is not None:
        arr = np.array(canvas, dtype=np.uint8)
        arr = _composite_sheen_rgba(arr, sheen_pos)
        canvas = Image.fromarray(arr, mode="RGBA")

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


def _get_hwnd_rect(hwnd):
    if _U32 is None or not hwnd:
        return None
    try:
        if not _U32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            return None
        if _U32.IsIconic(ctypes.c_void_p(hwnd)):
            return None
        rc = wt.RECT()
        got = False
        if _DWM is not None:
            try:
                hr = _DWM.DwmGetWindowAttribute(
                    ctypes.c_void_p(hwnd),
                    DWMWA_EXTENDED_FRAME_BOUNDS,
                    ctypes.byref(rc),
                    ctypes.sizeof(rc),
                )
                got = (hr == 0)
            except Exception:
                got = False
        if not got:
            got = bool(_U32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)))
        if not got:
            return None
        if rc.left <= -10000 or (rc.right - rc.left) < 500 or (rc.bottom - rc.top) < 320:
            return None
        return (int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))
    except Exception:
        return None


def find_lol_target_rect():
    """查找可见且未最小化的 LOL 客户端或无边框局内窗口，返回 (kind, hwnd, rect)。"""
    if os.name != "nt" or _U32 is None:
        return (None, None, None)

    for cls, title in (("RCLIENT", None), (None, "League of Legends")):
        try:
            hwnd = _U32.FindWindowW(cls, title)
            rc = _get_hwnd_rect(hwnd)
            if rc:
                return ("client", hwnd, rc)
        except Exception:
            pass

    try:
        hwnd = _U32.FindWindowW("RiotWindowClass", None)
        rc = _get_hwnd_rect(hwnd)
        if rc:
            return ("game", hwnd, rc)
    except Exception:
        pass

    return (None, None, None)


def _dpi_scale():
    try:
        import augment_overlay as AO
        return float(AO.dpi_scale() or 1.0)
    except Exception:
        return 1.0


def _dpi_scale_for_hwnd(hwnd=None):
    if _U32 is not None and hwnd and hasattr(_U32, "GetDpiForWindow"):
        try:
            dpi = int(_U32.GetDpiForWindow(ctypes.c_void_p(hwnd)) or 0)
            if dpi >= 96:
                return max(1.0, min(2.5, dpi / 96.0))
        except Exception:
            pass
    return max(1.0, min(2.5, _dpi_scale()))


def _compute_rect(position, w_phys, h_phys, pad=24, target_rect=None):
    pos = (position or "client_center").strip().lower()
    if pos in ("client_center", "client_top"):
        left, top, right, bottom = target_rect if target_rect else _work_area()
        rw = max(w_phys, right - left)
        rh = max(h_phys, bottom - top)
        x = left + max(0, (rw - w_phys) // 2)
        if pos == "client_top":
            y = top + max(12, int(round(rh * 0.045)))
        else:
            y = top + max(pad, int(round(rh * 0.16)))
        return int(x), int(y)

    left, top, right, bottom = _work_area()
    if pos == "top_center":
        x = left + max(0, (right - left - w_phys) // 2)
        y = top + pad
    elif pos == "bottom_right":
        x = max(left, right - w_phys - pad)
        y = max(top, bottom - h_phys - pad)
    else:  # top_right
        x = max(left, right - w_phys - pad)
        y = top + pad
    return int(x), int(y)


def _rgba_to_premul_bgra(rgba):
    import numpy as np

    r16 = rgba.astype(np.uint16)
    a = r16[:, :, 3:4]
    rgb_pre = ((r16[:, :, :3] * a + 127) // 255).astype(np.uint8)
    bgra = np.empty_like(rgba)
    bgra[:, :, 0] = rgb_pre[:, :, 2]
    bgra[:, :, 1] = rgb_pre[:, :, 1]
    bgra[:, :, 2] = rgb_pre[:, :, 0]
    bgra[:, :, 3] = a[:, :, 0].astype(np.uint8)
    return bgra


def _run_banner_thread(stop_ev, mood, title, subtitle, position, duration, badge=""):
    global _SEQ
    if os.name != "nt" or _U32 is None or _G32 is None or _K32 is None:
        return

    import numpy as np

    pos_norm = (position or "client_center").strip().lower()
    use_client = pos_norm in ("client_center", "client_top")
    _kind, target_hwnd, target_rect = find_lol_target_rect() if use_client else (None, None, None)

    scale = _dpi_scale_for_hwnd(target_hwnd)
    w_phys = max(380, int(round(540 * scale)))
    h_phys = max(88, int(round(116 * scale)))
    if target_rect is not None:
        cw = target_rect[2] - target_rect[0]
        if cw > 400 and w_phys > int(cw * 0.72):
            ratio = max(0.7, (cw * 0.72) / w_phys)
            w_phys = max(360, int(round(w_phys * ratio)))
            h_phys = max(84, int(round(h_phys * ratio)))

    pad = max(16, int(round(24 * scale)))
    x, y = _compute_rect(pos_norm, w_phys, h_phys, pad=pad, target_rect=target_rect)

    base_img = render_hud_rgba(w_phys, h_phys, mood, title, subtitle, scale=2, badge=badge)
    base_rgba = np.array(base_img, dtype=np.uint8)
    base_bgra_bytes = _rgba_to_premul_bgra(base_rgba).tobytes()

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
        ctypes.memmove(bits.value, base_bgra_bytes, len(base_bgra_bytes))

        ps = wt.POINT(0, 0)
        sz = wt.SIZE(w_phys, h_phys)

        def _paint(alpha, px, py, raw_bytes=None):
            if raw_bytes is not None:
                ctypes.memmove(bits.value, raw_bytes, len(raw_bytes))
            pd = wt.POINT(int(px), int(py))
            bf = _BLENDFUNCTION(0, 0, max(0, min(255, int(alpha))), AC_SRC_ALPHA)
            _U32.UpdateLayeredWindow(
                hwnd, hdc_s, ctypes.byref(pd), ctypes.byref(sz),
                hdc_m, ctypes.byref(ps), 0, ctypes.byref(bf), ULW_ALPHA,
            )

        slide_px = max(14, int(round(28 * scale)))
        _paint(0, x, y - slide_px)
        _U32.SetWindowPos(
            hwnd, HWND_TOPMOST, x, y - slide_px, w_phys, h_phys,
            SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW,
        )
        _U32.ShowWindow(hwnd, 5)

        def _pump():
            msg = wt.MSG()
            while _U32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                _U32.TranslateMessage(ctypes.byref(msg))
                _U32.DispatchMessageW(ctypes.byref(msg))

        # 1. Slide in + Fade in (~0.42s)
        in_frames = 14
        for step in range(1, in_frames + 1):
            if stop_ev.is_set():
                return
            t = step / in_frames
            ease = 1.0 - (1.0 - t) ** 3
            cur_y = int(round((y - slide_px) + slide_px * ease))
            _paint(int(round(252 * ease)), x, cur_y)
            _pump()
            stop_ev.wait(0.03)

        # 2. Hold + Live Client Tracking + Two Diagonal Specular Sweeps
        hold_secs = max(0.8, float(duration))
        t0 = time.monotonic()
        last_track = t0
        had_sheen = False
        while not stop_ev.is_set():
            elapsed = time.monotonic() - t0
            if elapsed >= hold_secs:
                break

            now = time.monotonic()
            if use_client and (now - last_track) >= 0.18:
                last_track = now
                _, _, new_rc = find_lol_target_rect()
                if new_rc is not None:
                    x, y = _compute_rect(pos_norm, w_phys, h_phys, pad=pad, target_rect=new_rc)

            sheen_t = None
            if 0.25 <= elapsed <= 1.35:
                sheen_t = -0.2 + 1.4 * ((elapsed - 0.25) / 1.10)
            elif 2.9 <= elapsed <= 4.0:
                sheen_t = -0.2 + 1.4 * ((elapsed - 2.9) / 1.10)

            if sheen_t is not None:
                had_sheen = True
                swept = _rgba_to_premul_bgra(_composite_sheen_rgba(base_rgba, sheen_t)).tobytes()
                _paint(252, x, y, raw_bytes=swept)
            elif had_sheen:
                had_sheen = False
                _paint(252, x, y, raw_bytes=base_bgra_bytes)
            else:
                _paint(252, x, y)

            _pump()
            stop_ev.wait(0.033)

        if had_sheen:
            _paint(252, x, y, raw_bytes=base_bgra_bytes)

        # 3. Gentle Drift Up + Fade out (~0.48s)
        out_frames = 15
        drift_px = max(6, int(round(12 * scale)))
        for step in range(1, out_frames + 1):
            if stop_ev.is_set():
                return
            t = step / out_frames
            cur_y = int(round(y - drift_px * t))
            _paint(int(round(252 * (1.0 - t))), x, cur_y)
            _pump()
            stop_ev.wait(0.032)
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
                _U32.ReleaseDC(None, hdc_s)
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


def show_banner(mood, title, subtitle, position="client_center", duration=6.5, badge=""):
    """在后台线程弹出无打扰鼠标穿透 HUD 横幅。"""
    global _ACTIVE_STOP, _ACTIVE_THREAD
    close()
    ev = threading.Event()
    th = threading.Thread(
        target=_run_banner_thread,
        args=(ev, mood, title, subtitle, position, duration, badge),
        daemon=True,
    )
    with _LOCK:
        _ACTIVE_STOP = ev
        _ACTIVE_THREAD = th
    th.start()
    return True


def maybe_notify_streak(
    streak,
    enabled=True,
    position="client_center",
    loss_threshold=3,
    win_threshold=4,
    duration=6.5,
    every_win=False,
    kda_text="",
):
    """若开启且达到提醒条件，弹出客户端锚定穿透横幅；返回评估结果 dict 或 None。"""
    if not enabled:
        return None
    info = evaluate_streak(
        streak,
        loss_threshold=loss_threshold,
        win_threshold=win_threshold,
        every_win=every_win,
        kda_text=kda_text,
    )
    if not info:
        return None
    show_banner(
        info["mood"],
        info["title"],
        info["subtitle"],
        position=position,
        duration=duration,
        badge=info.get("badge", ""),
    )
    return info
