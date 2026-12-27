#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
champ_select_overlay.py —— LOL 选人阶段原生风格 Win32 分层叠加层

三大模块（三个独立鼠标穿透透明 HWND，零注入客户端）：
1. 顶部备战席英雄胜率（仅大乱斗/海克斯大乱斗，严格按 LCU 原始槽位 0..9 对齐）
2. 左侧队友英雄胜率 + 近期状态画像（坑货预警 / 连败红温 / 大腿 / 稳健 / 黑名单）
3. 底部召唤师技能推荐与胜率对比（推荐组合 + 当前是否最优/换技能收益）

设计铁律：
- 严禁使用任何 Emoji，全部采用 Pillow 2x 超采样几何微标（细金线、菱形、渐隐底带）
- 不使用 SetWindowDisplayAffinity（规避 ACE 风险）
- 仅在 ChampSelect 且客户端未被其他窗口遮挡时显示，切屏/进局自动隐藏
"""
import collections
import ctypes
import collections
import ctypes.wintypes as wt
import hashlib
import json
import os
import threading
import time

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

HWND_TOP = 0
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SW_HIDE = 0
SW_SHOWNA = 8
GW_HWNDPREV = 3
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

ULW_ALPHA = 0x00000002
AC_SRC_ALPHA = 0x01
BI_RGB = 0
DIB_RGB_COLORS = 0

if os.name == "nt":
    _U32 = ctypes.WinDLL("user32")
    _G32 = ctypes.WinDLL("gdi32")
    _K32 = ctypes.WinDLL("kernel32")
    _DWM = getattr(ctypes.windll, "dwmapi", None)

    _HDC = ctypes.c_void_p
    _HBITMAP = ctypes.c_void_p
    _HGDIOBJ = ctypes.c_void_p
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, ctypes.c_uint, wt.WPARAM, wt.LPARAM)
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    _U32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
    _U32.EnumWindows.restype = wt.BOOL
    _U32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _U32.GetClassNameW.restype = ctypes.c_int
    _U32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _U32.GetWindowTextW.restype = ctypes.c_int
    _U32.IsWindowVisible.argtypes = [wt.HWND]
    _U32.IsWindowVisible.restype = wt.BOOL
    _U32.IsIconic.argtypes = [wt.HWND]
    _U32.IsIconic.restype = wt.BOOL
    _U32.IsWindow.argtypes = [wt.HWND]
    _U32.IsWindow.restype = wt.BOOL
    _U32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    _U32.GetWindowRect.restype = wt.BOOL
    _U32.GetDC.argtypes = [wt.HWND]
    _U32.GetDC.restype = _HDC
    _U32.ReleaseDC.argtypes = [wt.HWND, _HDC]
    _U32.ReleaseDC.restype = ctypes.c_int
    _U32.CreateWindowExW.argtypes = [
        ctypes.c_uint, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_uint,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
    ]
    _U32.CreateWindowExW.restype = wt.HWND
    _U32.DestroyWindow.argtypes = [wt.HWND]
    _U32.DestroyWindow.restype = wt.BOOL
    _U32.UnregisterClassW.argtypes = [wt.LPCWSTR, wt.HINSTANCE]
    _U32.UnregisterClassW.restype = wt.BOOL
    _U32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    _U32.ShowWindow.restype = wt.BOOL
    _U32.PeekMessageW.argtypes = [
        ctypes.POINTER(wt.MSG), wt.HWND, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
    ]
    _U32.PeekMessageW.restype = wt.BOOL
    _U32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
    _U32.TranslateMessage.restype = wt.BOOL
    _U32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
    _U32.DispatchMessageW.restype = LRESULT
    _U32.DefWindowProcW.argtypes = [wt.HWND, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
    _U32.DefWindowProcW.restype = LRESULT
    _U32.SetWindowPos.argtypes = [
        wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_uint,
    ]
    _U32.SetWindowPos.restype = wt.BOOL
    _U32.UpdateLayeredWindow.argtypes = [
        wt.HWND, _HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
        _HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
        ctypes.c_void_p, ctypes.c_uint,
    ]
    _U32.UpdateLayeredWindow.restype = wt.BOOL
    _U32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    _U32.GetClientRect.restype = wt.BOOL
    _U32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    _U32.ClientToScreen.restype = wt.BOOL
    _U32.GetWindow.argtypes = [wt.HWND, ctypes.c_uint]
    _U32.GetWindow.restype = wt.HWND
    _U32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    _U32.GetWindowLongW.restype = ctypes.c_long
    _U32.GetForegroundWindow.argtypes = []
    _U32.GetForegroundWindow.restype = wt.HWND

    _G32.CreateCompatibleDC.argtypes = [_HDC]
    _G32.CreateCompatibleDC.restype = _HDC
    _G32.DeleteDC.argtypes = [_HDC]
    _G32.DeleteDC.restype = wt.BOOL
    _G32.SelectObject.argtypes = [_HDC, _HGDIOBJ]
    _G32.SelectObject.restype = _HGDIOBJ
    _G32.DeleteObject.argtypes = [_HGDIOBJ]
    _G32.DeleteObject.restype = wt.BOOL
    _G32.CreateDIBSection.argtypes = [
        _HDC, ctypes.c_void_p, ctypes.c_uint,
        ctypes.POINTER(ctypes.c_void_p), _HBITMAP, ctypes.c_uint32,
    ]
    _G32.CreateDIBSection.restype = _HBITMAP
else:
    _U32 = _G32 = _K32 = _DWM = None
    WNDPROC = None


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


if os.name == "nt":
    class _WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", ctypes.c_uint), ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
            ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
            ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
            ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
        ]
    _U32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    _U32.RegisterClassW.restype = wt.ATOM


# ---- 16:9 归一化布局表（基于 2000x1128 / 2000x1132 实测校准） ---
LAYOUT_ARAM = {
    "bench_layer": (0.268, 0.008, 0.468, 0.098),
    "bench_slot_x0": 0.2755,
    "bench_slot_dx": 0.0459,
    "bench_slot_w": 0.0380,
    "bench_slot_y": 0.0186,
    "bench_slot_h": 0.0674,
    "team_layer": (0.090, 0.115, 0.255, 0.600),
    "team_cy": 0.4105,
    "team_dy": 0.1111,
    "text_x": 0.1005,
    "hero_wr_dy": -0.0092,
    "hero_wr_dy_bot": 0.0135,
    "sub_dy": 0.0365,
    "spell_layer": (0.576, 0.904, 0.228, 0.086),
    "cards_layer": (0.200, 0.585, 0.600, 0.135),
    "card_cx": 0.5000,
    "card_dx": 0.1690,
    "card_w": 0.1380,
    "card_line1_y": 0.6350,
    "card_below_y": 0.6840,
}

LAYOUT_SR = {
    "team_layer": (0.090, 0.115, 0.255, 0.600),
    "team_cy": 0.4105,
    "team_dy": 0.1111,
    "text_x": 0.1005,
    "hero_wr_dy": -0.0092,
    "hero_wr_dy_bot": 0.0135,
    "sub_dy": 0.0365,
    "spell_layer": (0.602, 0.904, 0.184, 0.086),
}


# ---- 字体缓存（思源黑体 NotoSansSC-VF + 几何数字体 Bahnschrift） ----------------
import re as _re

_FONT_CACHE = {}
_FONT_LOCK = threading.Lock()
_NOTO_SC_PATH = r"C:\Windows\Fonts\NotoSansSC-VF.ttf"
_BAHN_PATH = r"C:\Windows\Fonts\bahnschrift.ttf"
_CJK_FALLBACK_BOLD = (
    r"C:\Windows\Fonts\Dengb.ttf",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
)
_CJK_FALLBACK_REG = (
    r"C:\Windows\Fonts\Deng.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
)
_NUM_FALLBACK = (
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\seguisb.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
)
_ASCII_NUM_RE = _re.compile(r"([0-9A-Za-z.%+\-:/]+)")


def _get_cjk_font(size, weight=600):
    from PIL import ImageFont

    sz = max(8, int(round(size)))
    w = max(100, min(900, int(round(weight))))
    key = ("cjk", sz, w)
    with _FONT_LOCK:
        hit = _FONT_CACHE.get(key)
        if hit is not None:
            return hit
        fnt = None
        if os.path.exists(_NOTO_SC_PATH):
            try:
                fnt = ImageFont.truetype(_NOTO_SC_PATH, sz)
                try:
                    fnt.set_variation_by_axes([w])
                except Exception:
                    pass
            except Exception:
                fnt = None
        if fnt is None:
            cands = _CJK_FALLBACK_BOLD if w >= 600 else _CJK_FALLBACK_REG
            for p in cands:
                if os.path.exists(p):
                    try:
                        fnt = ImageFont.truetype(p, sz)
                        break
                    except Exception:
                        continue
        if fnt is None:
            fnt = ImageFont.load_default()
        _FONT_CACHE[key] = fnt
        return fnt


def _get_num_font(size, weight=680, width=90):
    from PIL import ImageFont

    sz = max(8, int(round(size)))
    w = max(300, min(700, int(round(weight))))
    wd = max(75, min(100, int(round(width))))
    key = ("num", sz, w, wd)
    with _FONT_LOCK:
        hit = _FONT_CACHE.get(key)
        if hit is not None:
            return hit
        fnt = None
        if os.path.exists(_BAHN_PATH):
            try:
                fnt = ImageFont.truetype(_BAHN_PATH, sz)
                try:
                    fnt.set_variation_by_axes([w, wd])
                except Exception:
                    pass
            except Exception:
                fnt = None
        if fnt is None:
            for p in _NUM_FALLBACK:
                if os.path.exists(p):
                    try:
                        fnt = ImageFont.truetype(p, sz)
                        break
                    except Exception:
                        continue
        if fnt is None:
            fnt = _get_cjk_font(sz, weight=w)
        _FONT_CACHE[key] = fnt
        return fnt


def _get_font(size, bold=True):
    return _get_cjk_font(size, weight=650 if bold else 450)


def _fit_font(draw, text, max_w, base_sz, bold=True, min_sz=10):
    sz = max(min_sz, int(round(base_sz)))
    while sz > min_sz:
        f = _get_font(sz, bold=bold)
        try:
            box = draw.textbbox((0, 0), text, font=f)
            tw = box[2] - box[0]
        except Exception:
            tw = len(text) * sz
        if tw <= max_w:
            return f
        sz -= 2
    return _get_font(min_sz, bold=bold)


def _split_mixed_runs(text):
    """将中英混排字符串拆分为 [(run, is_num), ...]：数字/字母/百分号用 Bahnschrift，其余用 NotoSansSC。"""
    s = str(text or "")
    if not s:
        return []
    out = []
    for part in _ASCII_NUM_RE.split(s):
        if not part:
            continue
        is_num = bool(_ASCII_NUM_RE.fullmatch(part))
        out.append((part, is_num))
    return out


def _measure_mixed(draw, text, cjk_sz, cjk_w=600, num_w=680, num_width=90, num_scale=1.10):
    runs = _split_mixed_runs(text)
    if not runs:
        return 0
    f_cjk = _get_cjk_font(cjk_sz, weight=cjk_w)
    f_num = _get_num_font(max(8, int(round(cjk_sz * num_scale))), weight=num_w, width=num_width)
    tot = 0
    for part, is_num in runs:
        fnt = f_num if is_num else f_cjk
        try:
            tot += int(round(draw.textlength(part, font=fnt)))
        except Exception:
            tb = draw.textbbox((0, 0), part, font=fnt)
            tot += tb[2] - tb[0]
    return tot


def _fit_mixed_size(draw, text, max_w, base_sz, min_sz=10, cjk_w=600, num_w=680, num_width=90, num_scale=1.10):
    sz = max(min_sz, int(round(base_sz)))
    while sz > min_sz:
        if _measure_mixed(draw, text, sz, cjk_w=cjk_w, num_w=num_w, num_width=num_width, num_scale=num_scale) <= max_w:
            return sz
        sz -= max(1, (sz - min_sz) // 8 or 1)
    return min_sz


def _norm_rect_to_px(client_rect, norm_rect, offset=(0, 0)):
    cx, cy, cw, ch = client_rect
    rx, ry, rw, rh = norm_rect
    ox, oy = offset or (0, 0)
    return (
        int(round(cx + cw * rx + ox)),
        int(round(cy + ch * ry + oy)),
        max(16, int(round(cw * rw))),
        max(16, int(round(ch * rh))),
    )


def _wr_color(wr):
    """官方羊皮纸象牙白 / 磨砂香槟金 / 冷钢蓝 / 绯红配色（无廉价霓虹渐变）。"""
    if wr is None:
        return (164, 174, 186, 235)
    if wr >= 53.0:
        return (235, 208, 132, 255)   # 磨砂香槟金 #EBD084
    if wr >= 50.0:
        return (240, 230, 210, 255)   # 官方羊皮纸象牙白 #F0E6D2
    if wr >= 47.0:
        return (168, 188, 207, 250)   # 冷静钢蓝 #A8BCCF
    return (240, 96, 114, 255)       # 绯红警示 #F06072


def _estimate_hero_name_norm_w(name):
    """估算客户端左侧名牌上英雄名的归一化宽度（16:9 客户端下实测）。"""
    w = 0.0
    for c in str(name or ""):
        if ord(c) > 0x2E7F:
            w += 0.0115
        elif c in " ·'-\"":
            w += 0.0050
        else:
            w += 0.0068
    return w


def _rank_color(rank=None, total=173, wr=None):
    """按排名分位或胜率返回克制高级配色（翡翠绿 / 香槟金 / 羊皮纸白 / 珊瑚红）。"""
    if isinstance(rank, int) and rank > 0 and isinstance(total, int) and total > 0:
        ratio = rank / float(total)
        if ratio <= 0.20:
            return (78, 227, 154, 255)   # 翡翠绿 #4EE39A
        if ratio <= 0.45:
            return (240, 207, 122, 255)  # 香槟金 #F0CF7A
        if ratio <= 0.72:
            return (240, 230, 210, 255)  # 羊皮纸象牙白 #F0E6D2
        return (240, 106, 120, 255)      # 珊瑚红 #F06A78
    if isinstance(wr, (int, float)):
        if wr >= 52.5:
            return (78, 227, 154, 255)
        if wr >= 50.2:
            return (240, 207, 122, 255)
        if wr >= 47.8:
            return (240, 230, 210, 255)
        return (240, 106, 120, 255)
    return (164, 174, 186, 235)


def _draw_stroked_runs(canvas, xy, runs, anchor="lm", scale=2, stroke_mul=1.15, stroke_fill=(12, 14, 22, 232)):
    """极简实心描边基线排版（参考海斗小抄：零模糊阴影、大小字号共享同一基线）。"""
    from PIL import ImageDraw

    if not runs:
        return canvas
    ss = max(1, int(scale))
    stroke = max(1, int(round(ss * stroke_mul)))
    draw = ImageDraw.Draw(canvas)
    x, y = int(round(xy[0])), int(round(xy[1]))

    valid = [(str(txt), fnt, col, int(round(gap))) for txt, fnt, col, gap in runs if txt]
    if not valid:
        return canvas

    ink_tops = []
    ink_bots = []
    advs = []
    for txt, fnt, _col, gap in valid:
        try:
            bb = draw.textbbox((0, 0), txt, font=fnt, anchor="ls", stroke_width=stroke)
            ink_tops.append(bb[1])
            ink_bots.append(bb[3])
        except Exception:
            ink_tops.append(-getattr(fnt, "size", 16))
            ink_bots.append(2)
        try:
            adv = int(round(draw.textlength(txt, font=fnt)))
        except Exception:
            tb = draw.textbbox((0, 0), txt, font=fnt)
            adv = tb[2] - tb[0]
        advs.append(adv + gap)

    tot_w = sum(advs)
    min_top = min(ink_tops)
    max_bot = max(ink_bots)
    h_anc = anchor[0] if anchor else "l"
    v_anc = anchor[1] if len(anchor) > 1 else "m"

    if h_anc == "m":
        cursor = x - tot_w // 2
    elif h_anc == "r":
        cursor = x - tot_w
    else:
        cursor = x

    if v_anc == "t":
        baseline = y - min_top
    elif v_anc == "b":
        baseline = y - max_bot
    elif v_anc == "s":
        baseline = y
    else:
        baseline = int(round(y - (min_top + max_bot) / 2.0))

    for (txt, fnt, col, gap), adv in zip(valid, advs):
        draw.text(
            (cursor + gap, baseline),
            txt,
            font=fnt,
            fill=col,
            anchor="ls",
            stroke_width=stroke,
            stroke_fill=stroke_fill,
        )
        cursor += adv
    return canvas


def _draw_stroked_mixed(
    canvas,
    xy,
    text,
    size,
    fill,
    anchor="lm",
    cjk_w=600,
    num_w=680,
    num_width=90,
    num_scale=1.08,
    num_fill=None,
    scale=2,
    stroke_mul=1.15,
):
    """思源黑体 + Bahnschrift 混排极简描边渲染（零模糊阴影）。"""
    s = str(text or "")
    if not s:
        return canvas
    runs_raw = _split_mixed_runs(s)
    f_cjk = _get_cjk_font(size, weight=cjk_w)
    f_num = _get_num_font(max(8, int(round(size * num_scale))), weight=num_w, width=num_width)
    nf = num_fill or fill
    runs = [(part, f_num if is_num else f_cjk, nf if is_num else fill, 0) for part, is_num in runs_raw]
    return _draw_stroked_runs(canvas, xy, runs, anchor=anchor, scale=scale, stroke_mul=stroke_mul)


def _draw_crisp_text(
    canvas,
    xy,
    text,
    size,
    fill,
    anchor="lm",
    font_mode="mixed",
    cjk_w=600,
    num_w=680,
    num_width=90,
    num_scale=1.10,
    num_fill=None,
    scale=2,
    halo_alpha=175,
):
    """锐利哑光排版渲染（思源黑体 + Bahnschrift 混排，紧密微影无霓虹糊边）。"""
    from PIL import Image, ImageDraw, ImageFilter

    s = str(text or "")
    if not s:
        return canvas
    ss = max(1, int(scale))
    cw, ch = canvas.size
    x, y = int(round(xy[0])), int(round(xy[1]))

    if font_mode == "num":
        runs = [(s, True)]
        num_scale = 1.0
    elif font_mode == "cjk":
        runs = [(s, False)]
    else:
        runs = _split_mixed_runs(s)

    f_cjk = _get_cjk_font(size, weight=cjk_w)
    f_num = _get_num_font(max(8, int(round(size * num_scale))), weight=num_w, width=num_width)

    tmp_d = ImageDraw.Draw(canvas)
    advs = []
    tot_w = 0
    for part, is_num in runs:
        fnt = f_num if is_num else f_cjk
        try:
            adv = int(round(tmp_d.textlength(part, font=fnt)))
        except Exception:
            tb = tmp_d.textbbox((0, 0), part, font=fnt)
            adv = tb[2] - tb[0]
        advs.append(adv)
        tot_w += adv

    h_anc = anchor[0] if anchor else "l"
    v_anc = anchor[1] if len(anchor) > 1 else "m"
    if h_anc == "m":
        start_x = x - tot_w // 2
    elif h_anc == "r":
        start_x = x - tot_w
    else:
        start_x = x

    y_cjk = y
    y_num = y + max(1, int(round(size * 0.03)))

    def _emit_runs(draw_obj, dx, dy, col_cjk, col_num):
        cx_r = start_x + dx
        for (part, is_num), adv in zip(runs, advs):
            fnt = f_num if is_num else f_cjk
            ry = (y_num if is_num else y_cjk) + dy
            draw_obj.text((cx_r, ry), part, font=fnt, fill=(col_num if is_num else col_cjk), anchor="l" + v_anc)
            cx_r += adv

    # 1) 轻量紧密暗色底影，只为保证亮原画可读性，不做重度外发光
    out = canvas
    if halo_alpha > 0:
        sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        _emit_runs(sd, 0, max(1, ss // 2), (0, 4, 10, halo_alpha), (0, 4, 10, halo_alpha))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=max(0.8, 0.9 * ss)))
        out = Image.alpha_composite(out, sh)

    # 2) 1px 锐利投影 + 正文
    td = ImageDraw.Draw(out)
    drop = max(1, ss // 2)
    _emit_runs(td, 0, drop, (0, 3, 9, 230), (0, 3, 9, 230))
    _emit_runs(td, 0, 0, fill, num_fill or fill)
    return out


def _draw_hex_diamond(draw, cx, cy, r, fill, outline=None):
    """绘制四点海克斯菱形微标。"""
    r = max(2, int(round(r)))
    cx, cy = int(round(cx)), int(round(cy))
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    draw.polygon(pts, fill=fill, outline=outline)


def _draw_matte_tag(canvas, x0, y0, x1, y1, bg_col, border_col, accent_col=None, accent_side="left", cut=0, scale=2):
    """绘制哑光黑曜石玻璃徽章：干净发丝细边框 + 锐利单侧色条（无廉价霓虹发光）。"""
    from PIL import Image, ImageDraw

    ss = max(1, int(scale))
    cw, ch = canvas.size
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    if x1 <= x0 + 4 or y1 <= y0 + 4:
        return canvas

    pw = x1 - x0
    ph = y1 - y0
    c = max(0, min(int(round(cut)), pw // 3, ph // 2))
    if c > 0:
        pts = [
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ]
    else:
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    patch = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch)
    pd.polygon(pts, fill=bg_col)
    bw = max(1, int(round(1.0 * ss)))
    pd.line(pts + [pts[0]], fill=border_col, width=bw)

    if accent_col is not None:
        bar = max(2, int(round(2.4 * ss)))
        if accent_side == "left":
            pd.rectangle((x0, y0 + c, min(x1, x0 + bar), y1 - c), fill=accent_col)
        elif accent_side == "top":
            pd.rectangle((x0 + c, y0, x1 - c, min(y1, y0 + bar)), fill=accent_col)

    return Image.alpha_composite(canvas, patch)


def _draw_hex_brackets(canvas, x0, y0, x1, y1, color, glow_col=None, arm=16, thickness=2, scale=2):
    """绘制锐利磨砂金 L 形角标（建筑级细线，无模糊光晕）。"""
    from PIL import Image, ImageDraw

    cw, ch = canvas.size
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    if x1 <= x0 + 6 or y1 <= y0 + 6:
        return canvas
    a = max(4, min(int(round(arm)), (x1 - x0) // 3, (y1 - y0) // 3))
    th = max(1, int(round(thickness)))

    fg = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    corners = [
        [(x0, y0 + a), (x0, y0), (x0 + a, y0)],
        [(x1 - a, y0), (x1, y0), (x1, y0 + a)],
        [(x0, y1 - a), (x0, y1), (x0 + a, y1)],
        [(x1 - a, y1), (x1, y1), (x1, y1 - a)],
    ]
    for seq in corners:
        fd.line(seq, fill=color, width=th)
    return Image.alpha_composite(canvas, fg)


def _draw_fade_underline(canvas, x0, y, x1, color, glow_col=None, thickness=2, diamond_r=0, scale=2):
    """绘制两端渐隐的磨砂金发丝分割线，可选居中极细菱形。"""
    import numpy as np
    from PIL import Image, ImageDraw

    cw, ch = canvas.size
    x0, x1 = max(0, int(round(x0))), min(cw, int(round(x1)))
    y = int(round(y))
    lw = x1 - x0
    th = max(1, int(round(thickness)))
    if lw < 8 or y < 0 or y >= ch:
        return canvas

    tx = np.linspace(0.0, np.pi, lw, dtype=np.float32)
    alpha_prof = np.power(np.maximum(0.0, np.sin(tx)), 1.35)[None, :]
    arr = np.zeros((th, lw, 4), dtype=np.uint8)
    arr[:, :, 0] = color[0]
    arr[:, :, 1] = color[1]
    arr[:, :, 2] = color[2]
    arr[:, :, 3] = np.clip(np.round(alpha_prof * color[3]), 0, 255).astype(np.uint8)
    line_img = Image.fromarray(arr, "RGBA")

    patch = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    patch.paste(line_img, (x0, max(0, y - th // 2)))
    if diamond_r > 0:
        pd = ImageDraw.Draw(patch)
        _draw_hex_diamond(pd, (x0 + x1) // 2, y, diamond_r, fill=color)
    return Image.alpha_composite(canvas, patch)


# ---- 四大模块 RGBA 渲染器（2x 超采样） ------------------------------------------
def render_bench_rgba(w, h, bench_items, layout=None, scale=2):
    """渲染顶部备战席 10 格胜率叠加层。bench_items 为长度<=10的有序列表。"""
    import numpy as np
    from PIL import Image, ImageDraw

    lay = layout or LAYOUT_ARAM
    ss = max(1, int(scale))
    cw, ch = max(16, int(w)) * ss, max(16, int(h)) * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    lx, ly, lw, lh = lay["bench_layer"]
    x0_norm = lay["bench_slot_x0"]
    dx_norm = lay["bench_slot_dx"]
    sw_norm = lay["bench_slot_w"]
    sy_norm = lay["bench_slot_y"]
    sh_norm = lay["bench_slot_h"]

    items = (bench_items or [])[:10]

    for idx, item in enumerate(items):
        if not isinstance(item, dict) or not item.get("championId"):
            continue
        wr = item.get("winRate")
        rk = item.get("rank")
        tot = item.get("total") or 173
        in_prio = bool(item.get("inPriority"))
        buff_tag = str(item.get("buffTag") or "").strip()

        sx_n = x0_norm + idx * dx_norm
        rel_x = int(round(((sx_n - lx) / lw) * cw))
        rel_y = int(round(((sy_norm - ly) / lh) * ch))
        slot_w = max(12 * ss, int(round((sw_norm / lw) * cw)))
        slot_h = max(12 * ss, int(round((sh_norm / lh) * ch)))
        rel_x = max(0, min(cw - slot_w, rel_x))
        rel_y = max(0, min(ch - slot_h, rel_y))

        # 底部 36% 轻柔暗色渐变，不遮英雄头像主体
        bar_h = max(10 * ss, int(round(slot_h * 0.36)))
        bar_y0 = rel_y + slot_h - bar_h
        grad = np.zeros((bar_h, slot_w, 4), dtype=np.uint8)
        ty = np.linspace(0.0, 1.0, bar_h, dtype=np.float32)[:, None]
        alpha_row = np.round(np.power(ty, 0.80) * 185.0).astype(np.uint8)
        grad[:, :, 0] = 6
        grad[:, :, 1] = 10
        grad[:, :, 2] = 17
        grad[:, :, 3] = alpha_row
        grad_img = Image.fromarray(grad, "RGBA")
        canvas.paste(grad_img, (rel_x, bar_y0), grad_img)

        draw = ImageDraw.Draw(canvas)
        # 优先池英雄：顶部一条 2px 极简香槟金细线（无角标盒）
        if in_prio:
            line_h = max(2, int(round(1.6 * ss)))
            draw.rectangle(
                (rel_x + ss, rel_y, rel_x + slot_w - ss, rel_y + line_h),
                fill=(240, 207, 122, 235),
            )

        # 右上角平衡性增减伤：纯描边微字（零底盒）
        if buff_tag:
            bf_sz = max(9 * ss, int(round(slot_h * 0.21)))
            while bf_sz > 8 * ss and draw.textlength(buff_tag, font=_get_num_font(bf_sz, weight=700, width=88)) > slot_w * 0.72:
                bf_sz -= ss
            b_col = (92, 227, 166, 255) if buff_tag.startswith("+") else (242, 116, 130, 255)
            _draw_stroked_runs(
                canvas,
                (rel_x + slot_w - 3 * ss, rel_y + 2 * ss),
                [(buff_tag, _get_num_font(bf_sz, weight=700, width=88), b_col, 0)],
                anchor="rt",
                scale=ss,
                stroke_mul=1.0,
            )

        # 左下角极大号全英雄排名数字（海斗小抄同款），无排名时居中显示胜率
        col_r = _rank_color(rank=rk, total=tot, wr=wr)
        if isinstance(rk, int) and rk > 0:
            rk_txt = str(rk)
            rk_sz = max(13 * ss, int(round(slot_h * 0.38)))
            _draw_stroked_runs(
                canvas,
                (rel_x + 4 * ss, rel_y + slot_h - 3 * ss),
                [(rk_txt, _get_num_font(rk_sz, weight=700, width=88), col_r, 0)],
                anchor="lb",
                scale=ss,
                stroke_mul=1.2,
            )
            if isinstance(wr, (int, float)):
                wr_txt = f"{wr:.1f}%"
                wr_sz = max(9 * ss, int(round(slot_h * 0.21)))
                while wr_sz > 8 * ss and draw.textlength(wr_txt, font=_get_num_font(wr_sz, weight=640, width=88)) > slot_w * 0.96:
                    wr_sz -= ss
                below_y = min(ch - 3 * ss, rel_y + slot_h + max(2 * ss, int(round(slot_h * 0.14))))
                _draw_stroked_runs(
                    canvas,
                    (rel_x + slot_w // 2, below_y),
                    [(wr_txt, _get_num_font(wr_sz, weight=640, width=88), (224, 218, 204, 238), 0)],
                    anchor="mm",
                    scale=ss,
                    stroke_mul=0.95,
                )
        elif isinstance(wr, (int, float)):
            wr_txt = f"{wr:.1f}%"
            wr_sz = max(11 * ss, int(round(slot_h * 0.32)))
            while wr_sz > 9 * ss and draw.textlength(wr_txt, font=_get_num_font(wr_sz, weight=700, width=86)) > slot_w * 0.92:
                wr_sz -= ss
            _draw_stroked_runs(
                canvas,
                (rel_x + slot_w // 2, rel_y + slot_h - 4 * ss),
                [(wr_txt, _get_num_font(wr_sz, weight=700, width=86), col_r, 0)],
                anchor="mb",
                scale=ss,
                stroke_mul=1.1,
            )

    if ss > 1:
        canvas = canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS)
    return canvas


def render_team_rgba(w, h, team_rows, mode="aram", layout=None, scale=2):
    """极简无边框原生嵌入：竖线分隔+Bahnschrift 英雄胜率/排名，纯描边队友画像与战绩（零底盒、零模糊）。"""
    from PIL import Image, ImageDraw

    lay = layout or (LAYOUT_ARAM if mode == "aram" else LAYOUT_SR)
    ss = max(1, int(scale))
    cw, ch = max(16, int(w)) * ss, max(16, int(h)) * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    rows = (team_rows or [])[:5]
    n = len(rows)
    if n == 0:
        return canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS) if ss > 1 else canvas

    lx, ly, lw, lh = lay["team_layer"]
    cy_base = lay.get("team_cy", 0.4105)
    dy_step = lay.get("team_dy", 0.1111)
    tx_n = lay.get("text_x", 0.1005)
    wr_dy = lay.get("hero_wr_dy", -0.0092)
    wr_dy_bot = lay.get("hero_wr_dy_bot", 0.0135)
    sub_dy = lay.get("sub_dy", 0.0365)

    px_tx = int(round(((tx_n - lx) / lw) * cw))
    row_h_px = int(round((dy_step / lh) * ch))

    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        y_norm = cy_base + (i - (n - 1) / 2.0) * dy_step
        sub_y = int(round(((y_norm + sub_dy - ly) / lh) * ch))

        # A) 极简竖线分隔 + Bahnschrift Bold 英雄胜率 (+ 大乱斗排名)
        hero_wr = row.get("heroWinRate")
        hero_name = str(row.get("heroName") or "").strip()
        rk = row.get("rank")
        tot = row.get("total") or 173
        if isinstance(hero_wr, (int, float)) and hero_name and hero_name != "未选":
            wr_x_n = tx_n + _estimate_hero_name_norm_w(hero_name) + 0.0075
            wr_y_n = y_norm + (wr_dy_bot if (mode == "sr" and row.get("isBot")) else wr_dy)
            px_wr_x = int(round(((wr_x_n - lx) / lw) * cw))
            px_wr_y = int(round(((wr_y_n - ly) / lh) * ch))
            wr_txt = f"{hero_wr:.1f}%"
            wr_sz = max(13 * ss, int(round(row_h_px * 0.20)))

            bar_h_div = max(7 * ss, int(round(row_h_px * 0.13)))
            bar_w_div = max(1, int(round(1.3 * ss)))
            dd = ImageDraw.Draw(canvas)
            dd.rectangle(
                (px_wr_x, px_wr_y - bar_h_div // 2, px_wr_x + bar_w_div, px_wr_y + bar_h_div // 2),
                fill=(184, 162, 114, 185),
            )

            runs = [
                (wr_txt, _get_num_font(wr_sz, weight=680, width=90), _rank_color(rank=rk, total=tot, wr=hero_wr), 0),
            ]
            if isinstance(rk, int) and rk > 0:
                rk_sz = max(10 * ss, int(round(row_h_px * 0.135)))
                runs.append((f"#{rk}", _get_num_font(rk_sz, weight=640, width=90), (200, 190, 168, 235), 5 * ss))
            _draw_stroked_runs(canvas, (px_wr_x + bar_w_div + 5 * ss, px_wr_y), runs, anchor="lm", scale=ss, stroke_mul=1.15)

        # B) 名字下方纯描边队友画像 + 战绩证据（零方框、人机不刷屏）
        badge = str(row.get("badge") or "").strip()
        extra_tag = str(row.get("extraBadge") or "").strip()
        ev = str(row.get("evidence") or "").strip()
        if "hasDetail" in row:
            has_detail = bool(row.get("hasDetail"))
        else:
            has_detail = bool(
                (badge and badge not in ("样本不足", "侦查中"))
                or extra_tag
                or (ev and ev not in ("近期对局样本不足", "正在分析近期战绩..."))
            )

        if not has_detail:
            suffix = str(row.get("compactSuffix") or "").strip()
            if suffix:
                sf_sz = max(10 * ss, int(round(row_h_px * 0.135)))
                _draw_stroked_mixed(
                    canvas,
                    (px_tx, sub_y),
                    suffix,
                    size=sf_sz,
                    fill=(184, 198, 214, 232),
                    anchor="lm",
                    cjk_w=500,
                    num_w=620,
                    scale=ss,
                    stroke_mul=1.05,
                )
            continue

        tone = str(row.get("tone") or "normal").lower()
        if tone == "gold":
            badge_col = (240, 207, 122, 255)
        elif tone == "danger":
            badge_col = (242, 102, 120, 255)
        elif tone == "warn":
            badge_col = (242, 168, 82, 255)
        elif tone == "muted":
            badge_col = (176, 190, 204, 235)
        else:
            badge_col = (108, 224, 212, 255)

        parts = []
        if badge:
            parts.append((badge, badge_col, True))
        if extra_tag:
            parts.append((extra_tag, (158, 200, 245, 255), True))
        if ev:
            parts.append((ev, (242, 210, 216, 250) if tone == "danger" else (223, 218, 208, 245), False))

        if not parts:
            continue

        draw = ImageDraw.Draw(canvas)
        avail_w = max(56 * ss, cw - px_tx - 8 * ss)
        base_sz = max(10 * ss, int(round(row_h_px * 0.148)))
        min_sz = max(9 * ss, int(round(row_h_px * 0.114)))
        full_str = " · ".join(t for t, _, _ in parts)
        sz = _fit_mixed_size(draw, full_str, avail_w, base_sz, min_sz=min_sz, cjk_w=600, num_w=660, num_scale=1.08)

        runs = []
        f_sep = _get_cjk_font(max(9 * ss, int(round(sz * 0.92))), weight=500)
        for idx_p, (txt_p, col_p, is_b) in enumerate(parts):
            if idx_p > 0:
                runs.append((" · ", f_sep, (164, 158, 146, 210), 0))
            f_c = _get_cjk_font(sz, weight=680 if is_b else 520)
            f_n = _get_num_font(max(8, int(round(sz * 1.08))), weight=680 if is_b else 640, width=90)
            n_col = (255, 224, 228, 255) if (not is_b and tone == "danger") else ((248, 242, 228, 255) if not is_b else col_p)
            for seg, is_num in _split_mixed_runs(txt_p):
                runs.append((seg, f_n if is_num else f_c, n_col if is_num else col_p, 0))

        _draw_stroked_runs(canvas, (px_tx, sub_y), runs, anchor="lm", scale=ss, stroke_mul=1.15)

    if ss > 1:
        canvas = canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS)
    return canvas


def _normalize_tier(tier, wr=None):
    """规范化英雄梯度文本为 'T0'..'T5'；缺失时按胜率兜底分级。"""
    if isinstance(tier, int) and 0 <= tier <= 5:
        return f"T{tier}"
    s = str(tier or "").strip().upper()
    if s in ("T0", "T1", "T2", "T3", "T4", "T5"):
        return s
    if s.isdigit() and 0 <= int(s) <= 5:
        return f"T{s}"
    if isinstance(wr, (int, float)):
        if wr >= 53.5:
            return "T0"
        if wr >= 51.8:
            return "T1"
        if wr >= 50.2:
            return "T2"
        if wr >= 48.0:
            return "T3"
        return "T4"
    return ""


def _tier_style(tier):
    """按梯度返回哑光配色 (bg_col, border_col, accent_col, text_col)。"""
    t = str(tier or "").upper()
    if t == "T0":
        return (18, 12, 16, 232), (229, 194, 104, 210), (232, 75, 95, 255), (246, 223, 150, 255)
    if t == "T1":
        return (16, 14, 11, 230), (200, 170, 110, 200), (229, 194, 104, 250), (243, 220, 150, 255)
    if t == "T2":
        return (10, 18, 24, 228), (76, 184, 180, 190), (30, 194, 182, 250), (142, 234, 228, 255)
    if t == "T3":
        return (12, 17, 26, 226), (90, 130, 184, 185), (111, 163, 224, 245), (196, 220, 250, 255)
    return (18, 13, 17, 226), (142, 84, 96, 175), (184, 107, 120, 240), (226, 180, 188, 255)


def render_cards_rgba(w, h, card_items, layout=None, scale=2):
    """海斗小抄风极简初选卡：英雄名下方一行基准线对齐（胜率 · 大号排名 / 总数 · 梯度），卡底一行克制属性微字。"""
    from PIL import Image, ImageDraw

    lay = layout or LAYOUT_ARAM
    ss = max(1, int(scale))
    cw, ch = max(16, int(w)) * ss, max(16, int(h)) * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    items = [c for c in (card_items or []) if isinstance(c, dict) and c.get("championId")][:4]
    n = len(items)
    if n < 2 or "cards_layer" not in lay:
        return canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS) if ss > 1 else canvas

    lx, ly, lw, lh = lay["cards_layer"]
    cx_base = lay["card_cx"]
    dx = lay["card_dx"]
    card_w_px = max(40 * ss, int(round((lay["card_w"] / lw) * cw)))

    y_line1 = min(ch - 14 * ss, max(10 * ss, int(round(((lay.get("card_line1_y", 0.6350) - ly) / lh) * ch))))
    y_below = min(ch - 8 * ss, max(y_line1 + 14 * ss, int(round(((lay.get("card_below_y", 0.6840) - ly) / lh) * ch))))

    wrs = [(idx, c.get("winRate")) for idx, c in enumerate(items) if isinstance(c.get("winRate"), (int, float))]
    best_idx = -1
    if len(wrs) >= 2:
        wrs_sorted = sorted(wrs, key=lambda x: x[1], reverse=True)
        if wrs_sorted[0][1] - wrs_sorted[1][1] >= 0.5:
            best_idx = wrs_sorted[0][0]
    if best_idx < 0:
        prio_hits = [idx for idx, c in enumerate(items) if c.get("inPriority")]
        if len(prio_hits) == 1:
            best_idx = prio_hits[0]

    draw = ImageDraw.Draw(canvas)
    for i, item in enumerate(items):
        cx_n = cx_base + (i - (n - 1) / 2.0) * dx
        px_cx = int(round(((cx_n - lx) / lw) * cw))
        wr = item.get("winRate")
        rk = item.get("rank")
        tot = item.get("total") or 173
        tier_label = _normalize_tier(item.get("tier"), wr=wr)
        is_best = (i == best_idx)
        in_prio = bool(item.get("inPriority"))

        col_main = (240, 207, 122, 255) if is_best else _rank_color(rank=rk, total=tot, wr=wr)
        # 1) 卡内底行：胜率 · 排名 / 总数 · 梯度（基线严格对齐）
        sz_wr = max(12 * ss, int(round(card_w_px * 0.088)))
        sz_rk = max(15 * ss, int(round(card_w_px * 0.122)))
        sz_sm = max(9 * ss, int(round(card_w_px * 0.064)))

        def _build_line1(s_wr, s_rk, s_sm):
            r_list = []
            if isinstance(wr, (int, float)):
                r_list.append((f"{wr:.1f}%", _get_num_font(s_wr, weight=680, width=90), col_main, 0))
            if isinstance(rk, int) and rk > 0:
                if r_list:
                    r_list.append(("·", _get_cjk_font(s_sm, weight=500), (179, 155, 121, 230), 6 * ss))
                r_list.append((str(rk), _get_num_font(s_rk, weight=700, width=88), col_main, 6 * ss if r_list else 0))
                if isinstance(tot, int) and tot >= rk:
                    r_list.append((f"/{tot}", _get_num_font(s_sm, weight=550, width=90), (192, 174, 146, 225), 3 * ss))
            if tier_label:
                if r_list:
                    r_list.append(("·", _get_cjk_font(s_sm, weight=500), (179, 155, 121, 230), 6 * ss))
                t_col = (240, 207, 122, 255) if tier_label in ("T0", "T1") else ((108, 224, 212, 255) if tier_label == "T2" else (188, 204, 222, 240))
                r_list.append((tier_label, _get_num_font(s_wr, weight=700, width=90), t_col, 5 * ss if r_list else 0))
            return r_list

        runs1 = _build_line1(sz_wr, sz_rk, sz_sm)
        while runs1 and sum(int(round(draw.textlength(t, font=f))) + g for t, f, _, g in runs1) > card_w_px * 0.92 and sz_wr > 10 * ss:
            sz_wr -= ss
            sz_rk = max(12 * ss, int(round(sz_rk * 0.90)))
            sz_sm = max(8 * ss, int(round(sz_sm * 0.90)))
            runs1 = _build_line1(sz_wr, sz_rk, sz_sm)

        if runs1:
            _draw_stroked_runs(canvas, (px_cx, y_line1), runs1, anchor="mm", scale=ss, stroke_mul=1.15)

        # 2) 卡片正下方：纯描边微字（推荐 · 优先池 · 增减伤 · 伤害类型，零底盒）
        sub_parts = []
        if is_best:
            sub_parts.append(("推荐", (240, 207, 122, 255)))
        if in_prio:
            sub_parts.append(("优先池", (92, 227, 166, 255)))
        buff = str(item.get("buffText") or "").strip()
        for tok in buff.split():
            if tok:
                sub_parts.append((tok, (92, 227, 166, 255) if "+" in tok else (242, 116, 130, 255)))
        dtype = str(item.get("damageType") or "").strip()
        if dtype:
            sub_parts.append((dtype, (200, 194, 180, 235)))

        if sub_parts:
            sub_sz = max(10 * ss, int(round(card_w_px * 0.062)))
            sub_str = " · ".join(t for t, _ in sub_parts)
            sub_sz = _fit_mixed_size(draw, sub_str, card_w_px * 0.96, sub_sz, min_sz=9 * ss, cjk_w=560, num_w=640, num_scale=1.06)
            f_c = _get_cjk_font(sub_sz, weight=580)
            f_n = _get_num_font(max(8, int(round(sub_sz * 1.06))), weight=660, width=90)
            f_sep = _get_cjk_font(sub_sz, weight=500)
            runs2 = []
            for idx_s, (tok_s, col_s) in enumerate(sub_parts):
                if idx_s > 0:
                    runs2.append((" · ", f_sep, (156, 150, 138, 200), 0))
                for seg, is_num in _split_mixed_runs(tok_s):
                    runs2.append((seg, f_n if is_num else f_c, col_s, 0))
            _draw_stroked_runs(canvas, (px_cx, y_below), runs2, anchor="mm", scale=ss, stroke_mul=1.05)

    if ss > 1:
        canvas = canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS)
    return canvas


def render_spells_rgba(w, h, spell_info, scale=2):
    """渲染底部召唤师技能推荐：纯描边极简排版 + 极细磨砂金分割线（零底盒、零 Emoji）。"""
    from PIL import Image, ImageDraw

    ss = max(1, int(scale))
    cw, ch = max(16, int(w)) * ss, max(16, int(h)) * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if not isinstance(spell_info, dict) or not spell_info.get("ok"):
        return canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS) if ss > 1 else canvas

    line1 = str(spell_info.get("line1") or "").strip()
    line2 = str(spell_info.get("line2") or "").strip()
    status = str(spell_info.get("status") or "info").lower()

    draw = ImageDraw.Draw(canvas)
    y1 = int(ch * 0.31) if line2 else (ch // 2)
    y_div = int(ch * 0.53)
    y2 = int(ch * 0.75)

    if line1:
        base_sz1 = max(12 * ss, int(round(ch * 0.30)))
        sz1 = _fit_mixed_size(draw, line1, cw * 0.94, base_sz1, min_sz=10 * ss, cjk_w=640, num_w=700, num_scale=1.10)
        m_sp = _re.match(r"^(推荐\s+)(.+?)(\s+\d+(?:\.\d+)?%)$", line1)
        if m_sp:
            p1, p2, p3 = m_sp.group(1), m_sp.group(2), m_sp.group(3)
            runs1 = [
                (p1, _get_cjk_font(sz1, weight=540), (200, 170, 110, 240), 0),
                (p2, _get_cjk_font(sz1, weight=660), (240, 230, 210, 255), 0),
                (p3, _get_num_font(int(round(sz1 * 1.12)), weight=700, width=90), (240, 207, 122, 255), 0),
            ]
            _draw_stroked_runs(canvas, (cw // 2, y1), runs1, anchor="mm", scale=ss, stroke_mul=1.15)
        else:
            _draw_stroked_mixed(
                canvas, (cw // 2, y1), line1, size=sz1,
                fill=(240, 230, 210, 255), num_fill=(240, 207, 122, 255),
                anchor="mm", cjk_w=640, num_w=700, num_scale=1.10, scale=ss, stroke_mul=1.15,
            )

    if line1 and line2:
        div_col = (92, 196, 176, 145) if status == "optimal" else (200, 170, 110, 145)
        canvas = _draw_fade_underline(
            canvas,
            int(cw * 0.16), y_div, int(cw * 0.84),
            color=div_col,
            thickness=max(1, int(round(1.0 * ss))),
            diamond_r=0,
            scale=ss,
        )

    if line2:
        sz2 = _fit_mixed_size(draw, line2, cw * 0.92, max(10 * ss, int(round(ch * 0.22))), min_sz=9 * ss, cjk_w=580, num_w=660, num_scale=1.08)
        if status == "optimal":
            c2 = (92, 227, 176, 255)
        elif status == "upgrade":
            c2 = (240, 185, 98, 255)
        else:
            c2 = (184, 204, 224, 240)
        _draw_stroked_mixed(
            canvas, (cw // 2, y2), line2, size=sz2,
            fill=c2, anchor="mm", cjk_w=580, num_w=660, num_scale=1.08,
            scale=ss, stroke_mul=1.05,
        )

    if ss > 1:
        canvas = canvas.resize((max(4, int(w)), max(4, int(h))), Image.LANCZOS)
    return canvas


def _hwnd_int(h):
    """安全将 HWND / c_void_p / int / None 转为整数句柄，避免 64 位 wt.HWND(0) 强转异常。"""
    if h is None:
        return 0
    if hasattr(h, "value"):
        return int(h.value or 0)
    try:
        return int(h or 0)
    except Exception:
        return 0


# ---- Win32 客户端跟踪与分层窗口 -----------------------------------------------
def _get_client_rect_on_screen(hwnd):
    h_val = _hwnd_int(hwnd)
    if _U32 is None or not h_val:
        return None
    try:
        if not _U32.IsWindowVisible(h_val) or _U32.IsIconic(h_val):
            return None
        rc = wt.RECT()
        pt = wt.POINT(0, 0)
        if _U32.GetClientRect(h_val, ctypes.byref(rc)) and _U32.ClientToScreen(h_val, ctypes.byref(pt)):
            w = int(rc.right - rc.left)
            h = int(rc.bottom - rc.top)
            if w >= 640 and h >= 360 and pt.x > -10000:
                return (int(pt.x), int(pt.y), w, h)
        if _DWM is not None:
            erc = wt.RECT()
            if _DWM.DwmGetWindowAttribute(h_val, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(erc), ctypes.sizeof(erc)) == 0:
                w = int(erc.right - erc.left)
                h = int(erc.bottom - erc.top)
                if w >= 640 and h >= 360:
                    return (int(erc.left), int(erc.top), w, h)
    except Exception:
        pass
    return None


def _resolve_insert_after(client_hwnd, own_hwnds):
    """非置顶 Z-Order 夹心定位：找到紧贴 LOL 客户端上方的最近一个可见非置顶兄弟窗口，
    将叠加层插在客户端与该窗口之间（部分遮挡时不消失，切出软件时不压在别的窗口上）。"""
    c_val = _hwnd_int(client_hwnd)
    if os.name != "nt" or _U32 is None or not c_val:
        return HWND_TOP
    try:
        own = {_hwnd_int(h) for h in (own_hwnds or ()) if _hwnd_int(h)}
        cur = _hwnd_int(_U32.GetWindow(c_val, GW_HWNDPREV))
        steps = 0
        while cur and steps < 96:
            steps += 1
            if cur not in own and _U32.IsWindowVisible(cur):
                ex = _U32.GetWindowLongW(cur, -20)  # GWL_EXSTYLE
                if ex & WS_EX_TOPMOST:
                    return HWND_TOP
                return cur
            cur = _hwnd_int(_U32.GetWindow(cur, GW_HWNDPREV))
    except Exception:
        pass
    return HWND_TOP


def _windows_above_client(client_hwnd, own_hwnds):
    """枚举 Z 序位于 LOL 客户端之上的可见、非透明穿透、非隐藏实体窗口矩形列表。"""
    c_val = _hwnd_int(client_hwnd)
    if os.name != "nt" or _U32 is None or not c_val:
        return []
    own = {_hwnd_int(h) for h in (own_hwnds or ()) if _hwnd_int(h)}
    out = []
    try:
        cur = _hwnd_int(_U32.GetWindow(c_val, GW_HWNDPREV))
        steps = 0
        rc = wt.RECT()
        cloaked = ctypes.c_int(0)
        while cur and steps < 128:
            steps += 1
            if cur not in own and _U32.IsWindowVisible(cur) and not _U32.IsIconic(cur):
                ex = _U32.GetWindowLongW(cur, -20)
                # 忽略纯鼠标穿透叠加层自身
                if not ((ex & WS_EX_TRANSPARENT) and (ex & WS_EX_LAYERED)):
                    is_cloaked = False
                    if _DWM is not None:
                        cloaked.value = 0
                        if _DWM.DwmGetWindowAttribute(cur, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0:
                            is_cloaked = bool(cloaked.value)
                    if not is_cloaked and _U32.GetWindowRect(cur, ctypes.byref(rc)):
                        w = int(rc.right - rc.left)
                        h = int(rc.bottom - rc.top)
                        if w >= 20 and h >= 20 and rc.left > -10000:
                            out.append((int(rc.left), int(rc.top), int(rc.right), int(rc.bottom)))
            cur = _hwnd_int(_U32.GetWindow(cur, GW_HWNDPREV))
    except Exception:
        pass
    return out


def _rect_occluded_by(layer_rect, occluders, min_overlap_ratio=0.12):
    """若客户端上方的实体窗口遮挡了当前图层超过 min_overlap_ratio 面积，则仅隐藏该图层。"""
    if not layer_rect or not occluders:
        return False
    lx, ly, lw, lh = layer_rect
    if lw <= 0 or lh <= 0:
        return False
    lx2, ly2 = lx + lw, ly + lh
    area = float(lw * lh)
    for ox1, oy1, ox2, oy2 in occluders:
        ix1 = max(lx, ox1)
        iy1 = max(ly, oy1)
        ix2 = min(lx2, ox2)
        iy2 = min(ly2, oy2)
        if ix2 > ix1 and iy2 > iy1:
            if ((ix2 - ix1) * (iy2 - iy1)) / area >= min_overlap_ratio:
                return True
    return False


def find_client_window(own_hwnds=None):
    """枚举所有顶层窗口查找可见且未最小化的 LOL 客户端主窗口（避开隐藏的 135x37 RCLIENT 辅助窗口）。"""
    if os.name != "nt" or _U32 is None:
        return None, None
    best_hwnd = None
    best_rect = None
    best_area = 0
    cls_buf = ctypes.create_unicode_buffer(128)
    tit_buf = ctypes.create_unicode_buffer(256)

    def _cb(hwnd, _lp):
        nonlocal best_hwnd, best_rect, best_area
        h_val = _hwnd_int(hwnd)
        if not h_val:
            return True
        try:
            _U32.GetClassNameW(h_val, cls_buf, 128)
            cls_name = cls_buf.value
            matched = (cls_name == "RCLIENT")
            if not matched:
                _U32.GetWindowTextW(h_val, tit_buf, 256)
                matched = (tit_buf.value == "League of Legends")
            if matched:
                rect = _get_client_rect_on_screen(h_val)
                if rect:
                    area = rect[2] * rect[3]
                    if area > best_area:
                        best_area = area
                        best_hwnd = h_val
                        best_rect = rect
        except Exception:
            pass
        return True

    try:
        cb = WNDENUMPROC(_cb)
        _U32.EnumWindows(cb, 0)
    except Exception:
        pass
    return best_hwnd, best_rect


class _CanvasLayer(threading.Thread):
    """单个透明分层窗口（非置顶 Z-Order 夹心），所有 Win32 操作严格在创建线程内闭环。"""

    _seq = 0

    def __init__(self, tag="CSLayer"):
        super().__init__(daemon=True)
        self._tag = tag
        self._lock = threading.Lock()
        self._hwnd = None
        self._cls = None
        self._hinst = None
        self._wndproc = None
        self._ready = threading.Event()
        self._stop_ev = threading.Event()
        self._rect = (0, 0, 10, 10)
        self._visible = False
        self._sig = None
        self._last_insert_after = None

    @property
    def hwnd(self):
        return self._hwnd

    def run(self):
        if os.name != "nt" or _U32 is None or _K32 is None:
            self._ready.set()
            return
        try:
            _CanvasLayer._seq += 1
            cls = f"HaidouCS_{self._tag}_{_CanvasLayer._seq}"
            self._cls = cls

            def _proc(hwnd, msg, wp, lp):
                return _U32.DefWindowProcW(hwnd, msg, wt.WPARAM(wp), wt.LPARAM(lp))

            self._wndproc = WNDPROC(_proc)
            self._hinst = _K32.GetModuleHandleW(None)
            wc = _WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = self._hinst
            wc.lpszClassName = cls
            _U32.RegisterClassW(ctypes.byref(wc))

            ex = (WS_EX_LAYERED | WS_EX_TRANSPARENT
                  | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
            self._hwnd = _U32.CreateWindowExW(
                ex, cls, cls, WS_POPUP,
                0, 0, 10, 10, None, None, self._hinst, None,
            )
            self._ready.set()
            msg = wt.MSG()
            while not self._stop_ev.is_set():
                if _U32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    _U32.TranslateMessage(ctypes.byref(msg))
                    _U32.DispatchMessageW(ctypes.byref(msg))
                else:
                    self._stop_ev.wait(0.05)
        finally:
            if self._hwnd:
                try:
                    _U32.DestroyWindow(self._hwnd)
                except Exception:
                    pass
                self._hwnd = None
            if self._cls and self._hinst:
                try:
                    _U32.UnregisterClassW(self._cls, self._hinst)
                except Exception:
                    pass
                self._cls = None

    def _apply_zorder(self, x, y, w, h, insert_after, client_hwnd=None, size_flags=0):
        target = _hwnd_int(insert_after) if insert_after is not None else HWND_TOPMOST
        _U32.SetWindowPos(
            self._hwnd, target, x, y, w, h,
            SWP_NOACTIVATE | SWP_SHOWWINDOW | size_flags,
        )
        self._last_insert_after = target

    def update_image(self, rect, pil_rgba, sig, insert_after=None, client_hwnd=None):
        if os.name != "nt" or _U32 is None or _G32 is None:
            return False
        if not self._ready.wait(timeout=2.0) or not self._hwnd:
            return False

        import numpy as np

        x, y, w, h = [int(v) for v in rect]
        if w < 4 or h < 4 or pil_rgba is None:
            self.hide()
            return False

        ins_val = _hwnd_int(insert_after)
        with self._lock:
            if not self._hwnd:
                return False
            if self._visible and self._sig == sig and self._rect == (x, y, w, h):
                if self._last_insert_after != ins_val:
                    self._apply_zorder(x, y, w, h, insert_after, client_hwnd=client_hwnd, size_flags=SWP_NOSIZE | SWP_NOMOVE)
                return True
            if self._visible and self._sig == sig and self._rect[2:] == (w, h):
                self._rect = (x, y, w, h)
                self._apply_zorder(x, y, w, h, insert_after, client_hwnd=client_hwnd, size_flags=SWP_NOSIZE)
                return True

            if pil_rgba.size != (w, h):
                pil_rgba = pil_rgba.resize((w, h))

            rgba = np.array(pil_rgba, dtype=np.uint16)
            a = rgba[:, :, 3:4]
            rgb_pre = ((rgba[:, :, :3] * a + 127) // 255).astype(np.uint8)
            bgra = np.empty((h, w, 4), dtype=np.uint8)
            bgra[:, :, 0] = rgb_pre[:, :, 2]
            bgra[:, :, 1] = rgb_pre[:, :, 1]
            bgra[:, :, 2] = rgb_pre[:, :, 0]
            bgra[:, :, 3] = a[:, :, 0].astype(np.uint8)

            hdc_s = _u32_dc = _U32.GetDC(None)
            hdc_m = _G32.CreateCompatibleDC(hdc_s)

            bi = _BITMAPINFO()
            bi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bi.bmiHeader.biWidth = w
            bi.bmiHeader.biHeight = -h
            bi.bmiHeader.biPlanes = 1
            bi.bmiHeader.biBitCount = 32
            bi.bmiHeader.biCompression = BI_RGB
            bits = ctypes.c_void_p()
            bmp = _G32.CreateDIBSection(
                hdc_s, ctypes.byref(bi), DIB_RGB_COLORS,
                ctypes.byref(bits), None, 0,
            )
            if not bmp or not bits:
                _G32.DeleteDC(hdc_m)
                _U32.ReleaseDC(None, _u32_dc)
                return False

            old_bmp = _G32.SelectObject(hdc_m, bmp)
            raw = bgra.tobytes()
            ctypes.memmove(bits.value, raw, len(raw))

            bf = _BLENDFUNCTION(0, 0, 255, AC_SRC_ALPHA)
            ps = wt.POINT(0, 0)
            pd = wt.POINT(x, y)
            sz = wt.SIZE(w, h)
            ok = _U32.UpdateLayeredWindow(
                self._hwnd, hdc_s, ctypes.byref(pd), ctypes.byref(sz),
                hdc_m, ctypes.byref(ps), 0, ctypes.byref(bf), ULW_ALPHA,
            )

            _G32.SelectObject(hdc_m, old_bmp)
            _G32.DeleteObject(bmp)
            _G32.DeleteDC(hdc_m)
            _U32.ReleaseDC(None, _u32_dc)

            if not self._visible:
                _U32.ShowWindow(self._hwnd, SW_SHOWNA)
            self._apply_zorder(x, y, w, h, insert_after, client_hwnd=client_hwnd, size_flags=SWP_NOSIZE | SWP_NOMOVE)
            self._rect = (x, y, w, h)
            self._sig = sig
            self._visible = True
            return bool(ok)

    def hide(self):
        with self._lock:
            if self._hwnd and self._visible:
                try:
                    _U32.ShowWindow(self._hwnd, 0)
                except Exception:
                    pass
                self._visible = False

    def destroy(self):
        self._stop_ev.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=1.0)


# ---- 主控制器 ----------------------------------------------------------------
# ---- 2选1 / 3选1 屏幕卡片左右对位校验（纯直方图匹配，零 OCR，仅比对 LCU 2~3 张候选） ----
_CARD_FEAT_CACHE = {}


def _card_artwork_feature(img):
    """提取 6x6x6 RGB + 12x6 HSV 归一化直方图向量。"""
    import numpy as np
    from PIL import Image

    rgb = img.convert("RGB").resize((48, 48), Image.Resampling.BILINEAR)
    arr_rgb = np.asarray(rgb, dtype=np.float32)
    h_rgb = np.histogramdd(
        arr_rgb.reshape(-1, 3),
        bins=(6, 6, 6),
        range=((0, 256), (0, 256), (0, 256)),
    )[0].ravel()
    h_rgb /= (np.linalg.norm(h_rgb) + 1e-6)

    arr_hsv = np.asarray(rgb.convert("HSV"), dtype=np.float32)
    h_hsv = np.histogramdd(
        arr_hsv[:, :, :2].reshape(-1, 2),
        bins=(12, 6),
        range=((0, 256), (0, 256)),
    )[0].ravel()
    h_hsv /= (np.linalg.norm(h_hsv) + 1e-6)

    vec = np.concatenate([h_rgb * 0.6, h_hsv * 0.4])
    return vec / (np.linalg.norm(vec) + 1e-6)


def _cached_hero_art_feature(cid, hero_icon_fn=None):
    key = (int(cid), id(hero_icon_fn) if hero_icon_fn else 0)
    if key in _CARD_FEAT_CACHE:
        return _CARD_FEAT_CACHE[key]
    from PIL import Image

    path = None
    if hero_icon_fn is not None:
        path = hero_icon_fn(int(cid))
    else:
        try:
            import assets as AS
            path = AS.get().hero_icon(int(cid))
        except Exception:
            path = None
    vec = None
    if path and os.path.exists(path):
        try:
            with Image.open(path) as im:
                vec = _card_artwork_feature(im)
        except Exception:
            vec = None
    if len(_CARD_FEAT_CACHE) > 256:
        _CARD_FEAT_CACHE.clear()
    _CARD_FEAT_CACHE[key] = vec
    return vec


def verify_card_order(card_items, client_rect=None, layout=None, source_image=None, hero_icon_fn=None):
    """校验 2选1 / 3选1 屏幕卡片从左到右与 LCU 候选顺序是否一致，不一致则自动重排。"""
    import itertools
    import numpy as np

    items = [c for c in (card_items or []) if isinstance(c, dict) and c.get("championId")]
    n = len(items)
    if n not in (2, 3):
        return card_items

    lay = layout or LAYOUT_ARAM
    cx_base = lay.get("card_cx", 0.5000)
    dx = lay.get("card_dx", 0.1690)

    refs = []
    for c in items:
        fv = _cached_hero_art_feature(c["championId"], hero_icon_fn=hero_icon_fn)
        if fv is None:
            return card_items
        refs.append(fv)

    slot_feats = []
    if source_image is not None:
        sw, sh = source_image.size
        for i in range(n):
            cx_n = cx_base + (i - (n - 1) / 2.0) * dx
            x0 = max(0, int(round((cx_n - 0.062) * sw)))
            x1 = min(sw, int(round((cx_n + 0.062) * sw)))
            y0 = max(0, int(round(0.270 * sh)))
            y1 = min(sh, int(round(0.515 * sh)))
            if x1 <= x0 + 4 or y1 <= y0 + 4:
                return card_items
            slot_feats.append(_card_artwork_feature(source_image.crop((x0, y0, x1, y1))))
    elif client_rect is not None:
        try:
            from PIL import ImageGrab
            cx, cy, cw, ch = client_rect
            bx0 = int(round(cx + (cx_base - (n - 1) * dx / 2.0 - 0.070) * cw))
            bx1 = int(round(cx + (cx_base + (n - 1) * dx / 2.0 + 0.070) * cw))
            by0 = int(round(cy + 0.270 * ch))
            by1 = int(round(cy + 0.515 * ch))
            if bx1 <= bx0 + 8 or by1 <= by0 + 8:
                return card_items
            band = ImageGrab.grab(bbox=(bx0, by0, bx1, by1), all_screens=True)
            for i in range(n):
                cx_n = cx_base + (i - (n - 1) / 2.0) * dx
                lx0 = max(0, int(round(cx + (cx_n - 0.062) * cw - bx0)))
                lx1 = min(band.width, int(round(cx + (cx_n + 0.062) * cw - bx0)))
                if lx1 <= lx0 + 4:
                    return card_items
                slot_feats.append(_card_artwork_feature(band.crop((lx0, 0, lx1, band.height))))
        except Exception:
            return card_items
    else:
        return card_items

    sim = [[float(np.dot(slot_feats[s], refs[j])) for j in range(n)] for s in range(n)]
    scored = sorted(
        ((sum(sim[s][perm[s]] for s in range(n)), perm) for perm in itertools.permutations(range(n))),
        key=lambda x: x[0],
        reverse=True,
    )
    if len(scored) >= 2 and scored[0][0] - scored[1][0] >= 0.06:
        best_perm = scored[0][1]
        return [items[j] for j in best_perm]
    return card_items


class ChampSelectOverlay:
    """管理 3 个独立原生绘制图层，并按 120ms 节拍跟踪 LOL 客户端位置与遮挡状态。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._payload = None
        self._payload_rev = 0
        self._enabled = True
        self._show_bench = True
        self._show_team = True
        self._show_spells = True
        self._offset = (0, 0)
        self._layers = {}
        self._stop_ev = threading.Event()
        self._tracker = None
        self._cached_imgs = collections.OrderedDict()
        self._sig_cache = {}
        self._card_order_cache = collections.OrderedDict()
        self._client_hwnd = None

    def _ensure_started(self):
        if not self._layers:
            for name in ("bench", "team", "spells", "cards"):
                layer = _CanvasLayer(name)
                layer.start()
                self._layers[name] = layer
        if self._tracker is None or not self._tracker.is_alive():
            self._stop_ev.clear()
            self._tracker = threading.Thread(target=self._track_loop, daemon=True)
            self._tracker.start()

    def set_options(self, enabled=True, bench=True, team=True, spells=True, offset_x=0, offset_y=0):
        with self._lock:
            self._enabled = bool(enabled)
            self._show_bench = bool(bench)
            self._show_team = bool(team)
            self._show_spells = bool(spells)
            self._offset = (int(offset_x or 0), int(offset_y or 0))
            if not self._enabled:
                self._hide_locked()
            elif self._payload is not None:
                self._render_and_apply_locked()

    def update(self, payload):
        with self._lock:
            self._payload = payload
            self._payload_rev += 1
            self._sig_cache.clear()
            if not self._enabled or not payload:
                self._hide_locked()
                return
            self._ensure_started()
            self._render_and_apply_locked()

    def hide_all(self):
        with self._lock:
            self._payload = None
            self._payload_rev += 1
            self._sig_cache.clear()
            self._hide_locked()

    def _hide_locked(self):
        for layer in self._layers.values():
            layer.hide()

    def _own_hwnds(self):
        return tuple(l.hwnd for l in self._layers.values() if l.hwnd)

    def _lru_get_img(self, key):
        img = self._cached_imgs.get(key)
        if img is not None:
            self._cached_imgs.move_to_end(key)
        return img

    def _lru_put_img(self, key, img, max_items=24):
        self._cached_imgs[key] = img
        self._cached_imgs.move_to_end(key)
        while len(self._cached_imgs) > max_items:
            self._cached_imgs.popitem(last=False)

    def _sig_for(self, layer_name, size, data_obj):
        skey = (layer_name, self._payload_rev, size)
        hit = self._sig_cache.get(skey)
        if hit is not None:
            return hit
        sig = hashlib.md5(
            json.dumps(data_obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        self._sig_cache[skey] = sig
        return sig

    def _get_client_window_cached(self):
        if os.name == "nt" and _U32 is not None and self._client_hwnd:
            h_val = _hwnd_int(self._client_hwnd)
            try:
                if h_val and _U32.IsWindow(h_val):
                    rect = _get_client_rect_on_screen(h_val)
                    if rect:
                        return h_val, rect
            except Exception:
                pass
            self._client_hwnd = None
        hwnd, rect = find_client_window(self._own_hwnds())
        self._client_hwnd = hwnd
        return hwnd, rect

    def _track_loop(self):
        while not self._stop_ev.is_set():
            try:
                with self._lock:
                    if self._enabled and self._payload is not None:
                        self._render_and_apply_locked()
                    else:
                        self._hide_locked()
            except Exception:
                pass
            self._stop_ev.wait(0.12)

    def _render_and_apply_locked(self):
        payload = self._payload
        if not payload or not self._enabled:
            self._hide_locked()
            return

        client_hwnd, client_rect = self._get_client_window_cached()
        if not client_rect:
            self._hide_locked()
            return

        occluders = _windows_above_client(client_hwnd, self._own_hwnds())
        insert_after = HWND_TOPMOST
        mode = str(payload.get("mode") or "aram").lower()
        lay = LAYOUT_ARAM if mode == "aram" else LAYOUT_SR
        off = self._offset

        # 1) 顶部备战席
        bench_layer = self._layers.get("bench")
        bench_items = payload.get("bench") or []
        if (
            bench_layer is not None
            and mode == "aram"
            and payload.get("benchEnabled")
            and self._show_bench
            and any(isinstance(x, dict) and x.get("championId") for x in bench_items)
        ):
            brect = _norm_rect_to_px(client_rect, lay["bench_layer"], off)
            if _rect_occluded_by(brect, occluders):
                bench_layer.hide()
            else:
                bsig = self._sig_for("bench", brect[2:], {"b": bench_items, "sz": brect[2:]})
                img = self._lru_get_img(("bench", bsig))
                if img is None:
                    img = render_bench_rgba(brect[2], brect[3], bench_items, layout=lay, scale=2)
                    self._lru_put_img(("bench", bsig), img)
                bench_layer.update_image(brect, img, bsig, insert_after=insert_after, client_hwnd=client_hwnd)
        elif bench_layer is not None:
            bench_layer.hide()

        # 2) 左侧队友画像
        team_layer = self._layers.get("team")
        team_rows = payload.get("team") or []
        if team_layer is not None and self._show_team and team_rows:
            trect = _norm_rect_to_px(client_rect, lay["team_layer"], off)
            if _rect_occluded_by(trect, occluders):
                team_layer.hide()
            else:
                tsig = self._sig_for("team", trect[2:], {"m": mode, "t": team_rows, "sz": trect[2:]})
                img = self._lru_get_img(("team", tsig))
                if img is None:
                    img = render_team_rgba(trect[2], trect[3], team_rows, mode=mode, layout=lay, scale=2)
                    self._lru_put_img(("team", tsig), img)
                team_layer.update_image(trect, img, tsig, insert_after=insert_after, client_hwnd=client_hwnd)
        elif team_layer is not None:
            team_layer.hide()

        # 3) 底部召唤师技能推荐
        spell_layer = self._layers.get("spells")
        sp = payload.get("spells")
        if spell_layer is not None and self._show_spells and isinstance(sp, dict) and sp.get("ok"):
            srect = _norm_rect_to_px(client_rect, lay["spell_layer"], off)
            if _rect_occluded_by(srect, occluders):
                spell_layer.hide()
            else:
                ssig = self._sig_for("spells", srect[2:], {"s": sp, "sz": srect[2:]})
                img = self._lru_get_img(("spells", ssig))
                if img is None:
                    img = render_spells_rgba(srect[2], srect[3], sp, scale=2)
                    self._lru_put_img(("spells", ssig), img)
                spell_layer.update_image(srect, img, ssig, insert_after=insert_after, client_hwnd=client_hwnd)
        elif spell_layer is not None:
            spell_layer.hide()

        # 4) 2选1 / 3选1 可选英雄卡片胜率（含屏幕左右对位校验）
        cards_layer = self._layers.get("cards")
        card_items = payload.get("cards") or []
        if (
            cards_layer is not None
            and mode == "aram"
            and self._show_bench
            and 2 <= len(card_items) <= 4
            and "cards_layer" in lay
        ):
            crect = _norm_rect_to_px(client_rect, lay["cards_layer"], off)
            if _rect_occluded_by(crect, occluders):
                cards_layer.hide()
            else:
                if 2 <= len(card_items) <= 3:
                    ckey = (client_rect[2], client_rect[3], tuple(sorted(int(c.get("championId") or 0) for c in card_items)))
                    ordered_ids = self._card_order_cache.get(ckey)
                    if ordered_ids is None:
                        verified = verify_card_order(card_items, client_rect=client_rect, layout=lay)
                        ordered_ids = tuple(int(c.get("championId") or 0) for c in verified)
                        self._card_order_cache[ckey] = ordered_ids
                        self._card_order_cache.move_to_end(ckey)
                        while len(self._card_order_cache) > 16:
                            self._card_order_cache.popitem(last=False)
                        card_items = verified
                    else:
                        self._card_order_cache.move_to_end(ckey)
                        by_id = {int(c.get("championId") or 0): c for c in card_items}
                        reordered = [by_id[cid] for cid in ordered_ids if cid in by_id]
                        if len(reordered) == len(card_items):
                            card_items = reordered
                csig = self._sig_for("cards", crect[2:], {"c": card_items, "sz": crect[2:]})
                img = self._lru_get_img(("cards", csig))
                if img is None:
                    img = render_cards_rgba(crect[2], crect[3], card_items, layout=lay, scale=2)
                    self._lru_put_img(("cards", csig), img)
                cards_layer.update_image(crect, img, csig, insert_after=insert_after, client_hwnd=client_hwnd)
        elif cards_layer is not None:
            cards_layer.hide()

    def destroy(self):
        self._stop_ev.set()
        with self._lock:
            layers = list(self._layers.values())
            self._layers = {}
            self._payload = None
        for l in layers:
            l.destroy()


# ---- 校准预览图生成器 -------------------------------------------------------
def sample_payload(mode="aram"):
    if mode == "sr":
        return {
            "mode": "sr",
            "benchEnabled": False,
            "bench": [],
            "team": [
                {"heroName": "暗夜猎手", "heroWinRate": 49.7, "isBot": False, "hasDetail": True, "tone": "normal", "badge": "稳健", "evidence": "近10场60% · 评分48 · 3连胜"},
                {"heroName": "皎月女神", "heroWinRate": 50.2, "isBot": True, "hasDetail": False},
                {"heroName": "圣锤之毅", "heroWinRate": 50.6, "isBot": True, "hasDetail": False},
                {"heroName": "麦林炮手", "heroWinRate": 49.3, "isBot": True, "hasDetail": False},
                {"heroName": "寒冰射手", "heroWinRate": 48.4, "isBot": True, "hasDetail": False},
            ],
            "spells": {
                "ok": True,
                "status": "upgrade",
                "line1": "推荐 闪现+屏障 49.9%",
                "line2": "建议换屏障 · 选率 69.9%",
            },
        }
    return {
        "mode": "aram",
        "benchEnabled": True,
        "bench": [
            {"championId": 360, "winRate": 54.2, "inPriority": True, "buffTag": "+5%"},
        ],
        "team": [
            {"heroName": "纳祖芒荣耀", "heroWinRate": 44.1, "isBot": False, "hasDetail": True, "tone": "danger", "badge": "坑货预警", "evidence": "近10场30% · 评分41 · 4连败"},
        ],
        "spells": {
            "ok": True,
            "status": "optimal",
            "line1": "推荐 闪现+雪球 50.0%",
            "line2": "当前最优 · 选率 87.4%",
        },
    }


def render_composite_preview(bg_path, out_path, payload=None, mode="aram"):
    """将三大叠加层直接合成到客户端截图上，用于 1:1 像素对齐校准。"""
    from PIL import Image

    bg = Image.open(bg_path).convert("RGBA")
    w, h = bg.size
    client_rect = (0, 0, w, h)
    pl = payload or sample_payload(mode=mode)
    m = str(pl.get("mode") or mode).lower()
    lay = LAYOUT_ARAM if m == "aram" else LAYOUT_SR

    if m == "aram" and pl.get("benchEnabled") and pl.get("bench"):
        bx, by, bw, bh = _norm_rect_to_px(client_rect, lay["bench_layer"])
        bimg = render_bench_rgba(bw, bh, pl["bench"], layout=lay, scale=2)
        bg.paste(bimg, (bx, by), bimg)

    if pl.get("team"):
        tx, ty, tw, th = _norm_rect_to_px(client_rect, lay["team_layer"])
        timg = render_team_rgba(tw, th, pl["team"], mode=m, layout=lay, scale=2)
        bg.paste(timg, (tx, ty), timg)

    if isinstance(pl.get("spells"), dict) and pl["spells"].get("ok"):
        sx, sy, sw, sh = _norm_rect_to_px(client_rect, lay["spell_layer"])
        simg = render_spells_rgba(sw, sh, pl["spells"], scale=2)
        bg.paste(simg, (sx, sy), simg)

    if m == "aram" and "cards_layer" in lay and 2 <= len(pl.get("cards") or []) <= 4:
        cx, cy, cw_c, ch_c = _norm_rect_to_px(client_rect, lay["cards_layer"])
        cimg = render_cards_rgba(cw_c, ch_c, pl["cards"], layout=lay, scale=2)
        bg.paste(cimg, (cx, cy), cimg)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    bg.save(out_path)
    return out_path
