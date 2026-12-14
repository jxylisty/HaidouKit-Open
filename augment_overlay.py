#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
augment_overlay.py —— 游戏内原生风格悬浮叠加层（分层窗口）

设计目标
--------
1. 原生融入游戏卡片底部暗色留白区：
   - 零不透明方框、零外框线、零独立弹窗感
   - Pillow 2x 超采样抗锯齿 + 柔和高斯阴影 + 渐隐海克斯金细分隔线 + 菱形微标
   - 256-level 连续预乘 Alpha 直接写入 CreateDIBSection，经 UpdateLayeredWindow(ULW_ALPHA) 合成
2. 资源零泄漏、线程安全：
   - HWND 注册类/消息循环/销毁全在创建线程内闭环
   - 不使用 SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)（规避国服 ACE 风险）
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading

_u32 = ctypes.WinDLL("user32")
_g32 = ctypes.WinDLL("gdi32")
_k32 = ctypes.WinDLL("kernel32")

# ---- 64 位安全：显式声明句柄与 Win32 函数签名 -------------------------------
_HDC = ctypes.c_void_p
_HBITMAP = ctypes.c_void_p
_HGDIOBJ = ctypes.c_void_p

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, ctypes.c_uint, wt.WPARAM, wt.LPARAM)

_u32.GetDC.argtypes = [wt.HWND]
_u32.GetDC.restype = _HDC
_u32.ReleaseDC.argtypes = [wt.HWND, _HDC]
_u32.ReleaseDC.restype = ctypes.c_int
_u32.CreateWindowExW.argtypes = [
    ctypes.c_uint, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_uint,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
]
_u32.CreateWindowExW.restype = wt.HWND
_u32.DestroyWindow.argtypes = [wt.HWND]
_u32.DestroyWindow.restype = wt.BOOL
_u32.UnregisterClassW.argtypes = [wt.LPCWSTR, wt.HINSTANCE]
_u32.UnregisterClassW.restype = wt.BOOL
_u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
_u32.ShowWindow.restype = wt.BOOL
_u32.PeekMessageW.argtypes = [
    ctypes.POINTER(wt.MSG), wt.HWND, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
]
_u32.PeekMessageW.restype = wt.BOOL
_u32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
_u32.TranslateMessage.restype = wt.BOOL
_u32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
_u32.DispatchMessageW.restype = LRESULT
_u32.DefWindowProcW.argtypes = [wt.HWND, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
_u32.DefWindowProcW.restype = LRESULT
_u32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_uint,
]
_u32.SetWindowPos.restype = wt.BOOL


# ---- DPI 感知 ----------------------------------------------------------------
class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32),
        ("dmSpecVersion", ctypes.c_uint16), ("dmDriverVersion", ctypes.c_uint16),
        ("dmSize", ctypes.c_uint16), ("dmDriverExtra", ctypes.c_uint16),
        ("dmFields", ctypes.c_uint32),
        ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32),
        ("dmDisplayOrientation", ctypes.c_uint32),
        ("dmDisplayFixedOutput", ctypes.c_uint32),
        ("dmColor", ctypes.c_int16), ("dmDuplex", ctypes.c_int16),
        ("dmYResolution", ctypes.c_int16), ("dmTTOption", ctypes.c_int16),
        ("dmCollate", ctypes.c_int16), ("dmFormName", ctypes.c_wchar * 32),
        ("dmLogPixels", ctypes.c_uint16), ("dmBitsPerPel", ctypes.c_uint32),
        ("dmPelsWidth", ctypes.c_uint32), ("dmPelsHeight", ctypes.c_uint32),
        ("dmDisplayFlags", ctypes.c_uint32), ("dmDisplayFrequency", ctypes.c_uint32),
        ("dmICMMethod", ctypes.c_uint32), ("dmICMIntent", ctypes.c_uint32),
        ("dmMediaType", ctypes.c_uint32), ("dmDitherType", ctypes.c_uint32),
        ("dmReserved1", ctypes.c_uint32), ("dmReserved2", ctypes.c_uint32),
        ("dmPanningWidth", ctypes.c_uint32), ("dmPanningHeight", ctypes.c_uint32),
    ]


ENUM_CURRENT_SETTINGS = -1


def _u32_metrics():
    """逻辑屏幕尺寸（DPI-unaware 进程看到的值）。"""
    return (_u32.GetSystemMetrics(0), _u32.GetSystemMetrics(1))


def physical_size():
    """物理屏幕分辨率（主显示器）。"""
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    try:
        if _u32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
            return (int(dm.dmPelsWidth), int(dm.dmPelsHeight))
    except Exception:
        pass
    return _u32_metrics()


def dpi_scale():
    """物理像素 / 逻辑像素。100% → 1.0，150% → 1.5。"""
    try:
        pw, _ph = physical_size()
        lw, _lh = _u32_metrics()
        if lw and pw and abs(pw - lw) >= 2:
            return float(pw) / float(lw)
    except Exception:
        pass
    return 1.0


def phys_to_logical(rect, scale=None):
    """把物理像素矩形换算成窗口逻辑坐标。"""
    s = scale or dpi_scale()
    x, y, w, h = rect
    if s <= 0:
        s = 1.0
    return (
        int(round(x / s)),
        int(round(y / s)),
        max(1, int(round(w / s))),
        max(1, int(round(h / s))),
    )


_g32.CreateCompatibleDC.argtypes = [_HDC]
_g32.CreateCompatibleDC.restype = _HDC
_g32.DeleteDC.argtypes = [_HDC]
_g32.DeleteDC.restype = wt.BOOL
_g32.SelectObject.argtypes = [_HDC, _HGDIOBJ]
_g32.SelectObject.restype = _HGDIOBJ
_g32.DeleteObject.argtypes = [_HGDIOBJ]
_g32.DeleteObject.restype = wt.BOOL

WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_POPUP = 0x80000000

HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

AC_SRC_ALPHA = 1
ULW_ALPHA = 2
BI_RGB = 0
DIB_RGB_COLORS = 0


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte),
    ]


_u32.UpdateLayeredWindow.argtypes = [
    wt.HWND, _HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
    _HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), ctypes.c_uint,
]
_u32.UpdateLayeredWindow.restype = wt.BOOL


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


_g32.CreateDIBSection.argtypes = [
    _HDC, ctypes.POINTER(BITMAPINFO), ctypes.c_uint,
    ctypes.POINTER(ctypes.c_void_p), _HBITMAP, ctypes.c_uint32,
]
_g32.CreateDIBSection.restype = _HBITMAP


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
    ]


_u32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
_u32.RegisterClassW.restype = wt.ATOM


# ---- Pillow 字体与原生风格文字渲染 ---------------------------------------------
_FONT_CACHE = {}
_FONT_LOCK = threading.Lock()
_BOLD_CANDIDATES = (
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\Dengb.ttf",
    r"C:\Windows\Fonts\simhei.ttf",
)
_REG_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\Deng.ttf",
    r"C:\Windows\Fonts\simhei.ttf",
)


def _get_font(size, bold=True):
    from PIL import ImageFont
    sz = max(8, int(round(size)))
    key = (sz, bool(bold))
    with _FONT_LOCK:
        hit = _FONT_CACHE.get(key)
        if hit is not None:
            return hit
        cands = _BOLD_CANDIDATES if bold else _REG_CANDIDATES
        fnt = None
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


def _fit_text_width(draw, text, max_w, base_sz, bold):
    sz = max(10, int(round(base_sz)))
    while sz > 12:
        fnt = _get_font(sz, bold=bold)
        try:
            bbox = draw.textbbox((0, 0), text, font=fnt)
            tw = bbox[2] - bbox[0]
        except Exception:
            tw = len(text) * sz
        if tw <= max_w:
            return fnt
        sz -= 2
    return _get_font(sz, bold=bold)


def render_card_badge_rgba(w, h, data, scale=2):
    """用 Pillow 2x 超采样渲染原生渐隐丝带风格的推荐文字图层。

    data: {
      "isBest": bool,
      "isTrap": bool,
      "matched": bool,
      "line1": str,
      "line2": str,
    }
    返回 (w, h) RGBA Image，可直接预览或转预乘 BGRA 送给 UpdateLayeredWindow。
    """
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    ss = max(1, int(scale))
    cw, ch = max(4, w) * ss, max(4, h) * ss
    is_best = bool(data.get("isBest"))
    is_trap = bool(data.get("isTrap")) and not is_best
    matched = bool(data.get("matched", True))
    line1 = str(data.get("line1") or "")
    line2 = str(data.get("line2") or "")

    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    # 1) 横向渐隐半透明底带（左右边缘完全融入卡片底色，无硬边框）
    rib_y0 = max(2 * ss, int(ch * 0.06))
    rib_y1 = min(ch - 2 * ss, int(ch * 0.94))
    rib_h = max(4, rib_y1 - rib_y0)
    t_x = np.linspace(-1.0, 1.0, cw, dtype=np.float32)
    # 平滑钟形渐隐：中间 65% 饱满，两侧自然消隐
    horiz_mask = np.clip(1.0 - np.power(np.abs(t_x), 2.4), 0.0, 1.0)
    t_y = np.linspace(-1.0, 1.0, rib_h, dtype=np.float32)
    vert_mask = np.clip(1.0 - np.power(np.abs(t_y), 4.0), 0.0, 1.0)
    rib_mask = vert_mask[:, None] * horiz_mask[None, :]

    if is_best:
        bg_rgb = (24, 18, 8)
        bg_peak = 195
        div_rgb = (245, 206, 120)
        div_peak = 235
    elif is_trap:
        bg_rgb = (30, 10, 14)
        bg_peak = 180
        div_rgb = (235, 102, 112)
        div_peak = 175
    else:
        bg_rgb = (8, 16, 28)
        bg_peak = 165
        div_rgb = (130, 155, 180)
        div_peak = 125

    rib_arr = np.zeros((rib_h, cw, 4), dtype=np.uint8)
    rib_arr[:, :, 0] = bg_rgb[0]
    rib_arr[:, :, 1] = bg_rgb[1]
    rib_arr[:, :, 2] = bg_rgb[2]
    rib_arr[:, :, 3] = np.round(rib_mask * bg_peak).astype(np.uint8)
    rib_img = Image.fromarray(rib_arr, "RGBA")
    canvas.paste(rib_img, (0, rib_y0), rib_img)

    draw = ImageDraw.Draw(canvas)

    # 2) 顶部渐隐高亮细线 + 中心菱形微标
    div_y = rib_y0
    div_w = int(cw * 0.86)
    x0 = (cw - div_w) // 2
    x1 = x0 + div_w
    t_d = np.linspace(-1.0, 1.0, max(2, x1 - x0), dtype=np.float32)
    taper = np.power(np.clip(1.0 - np.abs(t_d), 0.0, 1.0), 1.2)
    row_h = max(2, int(round(1.5 * ss)))
    strip = np.zeros((row_h, x1 - x0, 4), dtype=np.uint8)
    strip[:, :, 0] = div_rgb[0]
    strip[:, :, 1] = div_rgb[1]
    strip[:, :, 2] = div_rgb[2]
    strip[:, :, 3] = np.round(taper * div_peak).astype(np.uint8)
    strip_img = Image.fromarray(strip, "RGBA")
    canvas.paste(strip_img, (x0, div_y), strip_img)

    if is_best:
        cx_d = cw // 2
        cy_d = div_y + row_h // 2
        r_d = max(4, int(round(4.0 * ss)))
        draw.polygon(
            [(cx_d, cy_d - r_d), (cx_d + r_d, cy_d), (cx_d, cy_d + r_d), (cx_d - r_d, cy_d)],
            fill=(255, 228, 152, 255),
        )

    # 3) 更大更醒目的字号与双行居中排版
    f1_base = max(14 * ss, min(30 * ss, ch * 0.31))
    f2_base = max(12 * ss, min(23 * ss, ch * 0.24))
    max_tw = cw * 0.92
    f1 = _fit_text_width(draw, line1, max_tw, f1_base, bold=True) if line1 else None
    f2 = _fit_text_width(draw, line2, max_tw, f2_base, bold=True) if line2 else None

    y1 = div_y + int(rib_h * 0.34) if line2 else (ch // 2)
    y2 = div_y + int(rib_h * 0.72)

    if is_best:
        c1 = (255, 226, 144, 255)   # 亮海克斯金
        c2 = (120, 244, 198, 255)   # 醒目翡翠青绿
    elif is_trap:
        c1 = (255, 138, 148, 255)   # 警示珊瑚红
        c2 = (255, 178, 184, 245)   # 柔红数据
    elif matched:
        c1 = (240, 234, 220, 250)   # 高对比象牙白
        c2 = (176, 206, 228, 242)   # 清晰冰蓝灰
    else:
        c1 = (170, 165, 155, 220)
        c2 = (138, 148, 160, 190)

    # 4) 柔和暗影层
    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    dy_sh = max(1, int(round(1.5 * ss)))
    if line1 and f1 is not None:
        sd.text((cw // 2, y1 + dy_sh), line1, font=f1, fill=(0, 4, 10, 245), anchor="mm")
    if line2 and f2 is not None:
        sd.text((cw // 2, y2 + dy_sh), line2, font=f2, fill=(0, 4, 10, 240), anchor="mm")
    shadow = Image.alpha_composite(shadow, shadow)
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(1.2, 1.4 * ss)))
    canvas = Image.alpha_composite(canvas, shadow)

    # 5) 主文字层
    td = ImageDraw.Draw(canvas)
    if line1 and f1 is not None:
        td.text((cw // 2, y1), line1, font=f1, fill=c1, anchor="mm")
    if line2 and f2 is not None:
        td.text((cw // 2, y2), line2, font=f2, fill=c2, anchor="mm")

    if ss > 1:
        canvas = canvas.resize((max(4, w), max(4, h)), Image.LANCZOS)
    return canvas


class _Layer(threading.Thread):
    """单个卡片的透明分层窗口。窗口创建、消息泵与销毁严格在所属线程闭环。"""

    _cls_seq = 0

    def __init__(self, rect):
        super().__init__(daemon=True)
        self.rect = rect
        self._op_lock = threading.Lock()
        self._hwnd = None
        self._cls_name = None
        self._hinst = None
        self._wndproc = None
        self._ready = threading.Event()
        self._stop_ev = threading.Event()

    def run(self):
        try:
            _Layer._cls_seq += 1
            cls = "HaidouAugNative%d_%d" % (id(self), _Layer._cls_seq)
            self._cls_name = cls

            def _proc(hwnd, msg, wp, lp):
                return _u32.DefWindowProcW(hwnd, msg, wt.WPARAM(wp), wt.LPARAM(lp))

            self._wndproc = WNDPROC(_proc)
            self._hinst = _k32.GetModuleHandleW(None)

            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = self._hinst
            wc.lpszClassName = cls
            _u32.RegisterClassW(ctypes.byref(wc))

            ex = (WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TRANSPARENT
                  | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
            x, y, w, h = self.rect
            hwnd = _u32.CreateWindowExW(
                ex, cls, "HaidouNativeText", WS_POPUP,
                x, y, w, h, None, None, self._hinst, None,
            )
            self._hwnd = hwnd
            if not hwnd:
                return
            self._ready.set()

            msg = wt.MSG()
            while not self._stop_ev.is_set():
                if _u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    _u32.TranslateMessage(ctypes.byref(msg))
                    _u32.DispatchMessageW(ctypes.byref(msg))
                else:
                    self._stop_ev.wait(0.05)
        finally:
            if self._hwnd:
                try:
                    _u32.DestroyWindow(self._hwnd)
                except Exception:
                    pass
                self._hwnd = None
            if self._cls_name and self._hinst:
                try:
                    _u32.UnregisterClassW(self._cls_name, self._hinst)
                except Exception:
                    pass
                self._cls_name = None

    def paint_data(self, data):
        """用 Pillow 渲染预乘 BGRA 并通过 UpdateLayeredWindow 提交。"""
        if not self._ready.wait(timeout=2.0) or not self._hwnd:
            return False

        with self._op_lock:
            hwnd = self._hwnd
            if not hwnd:
                return False
            x, y, w, h = self.rect
            if w < 4 or h < 4:
                return False

            import numpy as np

            img = render_card_badge_rgba(w, h, data, scale=2)
            rgba = np.array(img, dtype=np.uint16)
            a = rgba[:, :, 3:4]
            rgb_pre = ((rgba[:, :, :3] * a + 127) // 255).astype(np.uint8)
            bgra = np.empty((h, w, 4), dtype=np.uint8)
            bgra[:, :, 0] = rgb_pre[:, :, 2]
            bgra[:, :, 1] = rgb_pre[:, :, 1]
            bgra[:, :, 2] = rgb_pre[:, :, 0]
            bgra[:, :, 3] = a[:, :, 0].astype(np.uint8)

            hdc_s = _u32.GetDC(None)
            hdc_m = _g32.CreateCompatibleDC(hdc_s)

            bi = BITMAPINFO()
            bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bi.bmiHeader.biWidth = w
            bi.bmiHeader.biHeight = -h
            bi.bmiHeader.biPlanes = 1
            bi.bmiHeader.biBitCount = 32
            bi.bmiHeader.biCompression = BI_RGB
            bits = ctypes.c_void_p()
            bmp = _g32.CreateDIBSection(
                hdc_s, ctypes.byref(bi), DIB_RGB_COLORS,
                ctypes.byref(bits), None, 0,
            )
            if not bmp or not bits:
                _g32.DeleteDC(hdc_m)
                _u32.ReleaseDC(None, hdc_s)
                return False

            old_bmp = _g32.SelectObject(hdc_m, bmp)
            raw_bytes = bgra.tobytes()
            ctypes.memmove(bits.value, raw_bytes, len(raw_bytes))

            bf = BLENDFUNCTION(0, 0, 255, AC_SRC_ALPHA)
            ps = wt.POINT(0, 0)
            pd = wt.POINT(x, y)
            sz = wt.SIZE(w, h)
            ok = _u32.UpdateLayeredWindow(
                hwnd, hdc_s, ctypes.byref(pd), ctypes.byref(sz),
                hdc_m, ctypes.byref(ps), 0, ctypes.byref(bf), ULW_ALPHA,
            )

            _g32.SelectObject(hdc_m, old_bmp)
            _g32.DeleteObject(bmp)
            _g32.DeleteDC(hdc_m)
            _u32.ReleaseDC(None, hdc_s)

            _u32.SetWindowPos(
                hwnd, HWND_TOPMOST, x, y, w, h,
                SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW,
            )
            _u32.ShowWindow(hwnd, 5)  # SW_SHOW
            return bool(ok)

    def move(self, rect):
        with self._op_lock:
            self.rect = rect
            if self._hwnd:
                x, y, w, h = rect
                _u32.SetWindowPos(self._hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE)

    def hide(self):
        with self._op_lock:
            if self._hwnd:
                _u32.ShowWindow(self._hwnd, 0)  # SW_HIDE

    def destroy(self):
        self._stop_ev.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=1.0)


def compute_badge_rect(card_box=None, name_box=None, origin=(0, 0), scale=1.0):
    """把卡内物理像素框换算为叠加层逻辑坐标；origin 为 ClientToScreen 逻辑原点。"""
    ox, oy = origin or (0, 0)
    if card_box is not None:
        cbx, cby, cbw, cbh = card_box
        pad_x = int(cbw * 0.05)
        local_phys = (
            int(cbx + pad_x),
            int(cby + int(cbh * 0.785)),
            max(120, int(cbw - 2 * pad_x)),
            max(64, int(cbh * 0.160)),
        )
    else:
        x, y, w, h = name_box
        local_phys = (int(x), int(y + h + 6), max(120, int(w)), 72)
    lx, ly, lw, lh = phys_to_logical(local_phys, scale)
    return (int(ox) + lx, int(oy) + ly, lw, lh)


class AugmentBar:
    """三卡原生悬浮推荐控制器：直接贴合在每张卡的底部暗色留白内。"""

    def __init__(self):
        self._layers = []
        self._lock = threading.Lock()
        self._scale = None

    def _dpi(self):
        if self._scale is None:
            self._scale = dpi_scale()
        return self._scale

    def set_dpi_scale(self, scale):
        self._scale = float(scale or 1.0)

    def show(self, boxes, results, tier_rank=None, info=None, card_boxes=None, origin=(0, 0)):
        """boxes: 名称条 [(x,y,w,h)] 物理像素
        card_boxes: 整卡 [(x,y,w,h)] 物理像素（优先用于贴合卡片底部留白）
        origin: 游戏窗口客户区物理左上角 (ox, oy)
        """
        use_cboxes = bool(card_boxes and len(card_boxes) >= min(len(boxes), 4))
        need = min(len(card_boxes) if use_cboxes else len(boxes), 4)
        if need <= 0:
            return

        with self._lock:
            while len(self._layers) < need:
                layer = _Layer((0, 0, 10, 10))
                layer.start()
                self._layers.append(layer)
            layers = list(self._layers[:need])
            extra_layers = list(self._layers[need:])
        for ex in extra_layers:
            ex.hide()

        info = info or {}
        ox, oy = origin or (0, 0)

        def _rk(r):
            nm = r.get("name") or ""
            d = info.get(nm)
            if d and d.get("rank"):
                return d["rank"], True
            if tier_rank:
                v = tier_rank.get(nm)
                if v is not None:
                    return v, False
            return None, False

        def _sc(r):
            d = info.get(r.get("name") or "")
            if d and d.get("score") is not None:
                return d["score"]
            v = _rk(r)[0]
            return None if v is None else (1.0 - v / 50.0)

        best_idx = -1
        if results:
            scored = [(i, _sc(r)) for i, r in enumerate(results) if r.get("matched")]
            scored = [(i, s) for i, s in scored if s is not None]
            if scored:
                best_idx = max(scored, key=lambda x: x[1])[0]
            else:
                ranked = [(i, _rk(r)[0]) for i, r in enumerate(results) if r.get("matched")]
                ranked = [(i, v) for i, v in ranked if v is not None]
                if ranked:
                    best_idx = min(ranked, key=lambda x: x[1])[0]

        s = self._dpi()
        for i in range(need):
            target_rect = compute_badge_rect(
                card_box=card_boxes[i] if use_cboxes else None,
                name_box=None if use_cboxes else boxes[i],
                origin=(ox, oy),
                scale=s,
            )
            if target_rect != layers[i].rect:
                layers[i].move(target_rect)

        for i in range(need):
            r = results[i] if i < len(results) else {}
            nm = r.get("name") or ""
            d = info.get(nm) or {}
            rk, _is_hero = _rk(r) if r else (None, False)
            is_best = (i == best_idx)
            matched = bool(r.get("matched"))
            is_mayhem = (d.get("source") == "mayhem")
            is_trap = bool(is_mayhem and not is_best and (d.get("smoothDelta") or 0) <= -0.02)

            if not matched:
                line1 = "识别中…"
                line2 = ""
            else:
                grade = (d.get("grade") or "").strip()
                grade_txt = ("%s级" % grade) if grade else ""
                if rk is not None:
                    tot = d.get("total") or 0
                    if is_best:
                        rk_lbl = ("第%d名" % rk) if rk else ""
                        line1 = "★ 推荐首选 · %s" % (rk_lbl or grade_txt or "最优")
                    elif is_trap:
                        line1 = "▼ 慎选 · 第%d名" % rk
                    else:
                        line1 = ("第%d名 · %s" % (rk, grade_txt)) if grade_txt else ("同品级第%d名" % rk)
                elif d.get("winRank"):
                    g_txt = "全服第%d名" % d["winRank"]
                    line1 = ("★ 推荐 · %s" % g_txt) if is_best else g_txt
                else:
                    line1 = ("★ 推荐首选 · %s" % nm) if is_best else (nm or "暂无排名")

                bits = []
                if (is_best or is_trap) and grade_txt:
                    bits.append(grade_txt)
                wr = d.get("winRate")
                delta = d.get("deltaWinRate")
                if is_mayhem and wr is not None:
                    if delta is not None:
                        bits.append("胜率 %.1f%% (%+.1f%%)" % (wr * 100, delta * 100))
                    else:
                        bits.append("胜率 %.1f%%" % (wr * 100))
                else:
                    if wr:
                        bits.append("胜率 %.1f%%" % (wr * 100))
                    pr = d.get("pickRate")
                    if pr:
                        bits.append("选率 %.1f%%" % (pr * 100))
                line2 = " · ".join(bits)

            layers[i].paint_data({
                "isBest": is_best,
                "isTrap": is_trap,
                "matched": matched,
                "line1": line1,
                "line2": line2,
            })

    def hide_all(self):
        with self._lock:
            layers = list(self._layers)
        for l in layers:
            l.hide()

    def destroy(self):
        with self._lock:
            layers = list(self._layers)
            self._layers = []
        for l in layers:
            l.destroy()


if __name__ == "__main__":
    import time
    print("=== 原生样式叠加层自测：显示 5 秒 ===")
    bar = AugmentBar()
    cboxes = [(593, 256, 397, 696), (1081, 256, 397, 696), (1569, 256, 397, 696)]
    boxes = [(616, 520, 349, 40), (1104, 520, 349, 40), (1592, 520, 349, 40)]
    results = [
        {"idx": 0, "name": "面包和黄油", "matched": True},
        {"idx": 1, "name": "虚幻武器", "matched": True},
        {"idx": 2, "name": "循环往复", "matched": True},
    ]
    info = {}
    try:
        import augment_stats as AGS
        info = AGS.rank_of(555, [r["name"] for r in results])
    except Exception:
        info = {
            "面包和黄油": {"rank": 12, "total": 52, "winRate": 0.512, "pickRate": 0.081, "grade": "A", "score": 0.72},
            "虚幻武器": {"rank": 1, "total": 52, "winRate": 0.578, "pickRate": 0.164, "grade": "S", "score": 0.96},
            "循环往复": {"rank": 19, "total": 45, "winRate": 0.504, "pickRate": 0.055, "grade": "B", "score": 0.51},
        }
    bar.show(boxes, results, info=info, card_boxes=cboxes)
    time.sleep(5)
    bar.hide_all()
    bar.destroy()
    print("自测完成")
