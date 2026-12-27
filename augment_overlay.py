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
      "line3": str (可选：协同原因 / 联动装备预告),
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
    line3 = str(data.get("line3") or "")

    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    # 1) 横向渐隐半透明底带（左右边缘完全融入卡片底色，无硬边框）
    rib_y0 = max(2 * ss, int(ch * 0.04))
    rib_y1 = min(ch - 2 * ss, int(ch * 0.96))
    rib_h = max(4, rib_y1 - rib_y0)
    t_x = np.linspace(-1.0, 1.0, cw, dtype=np.float32)
    # 平滑钟形渐隐：中间 65% 饱满，两侧自然消隐
    horiz_mask = np.clip(1.0 - np.power(np.abs(t_x), 2.4), 0.0, 1.0)
    t_y = np.linspace(-1.0, 1.0, rib_h, dtype=np.float32)
    vert_mask = np.clip(1.0 - np.power(np.abs(t_y), 4.0), 0.0, 1.0)
    rib_mask = vert_mask[:, None] * horiz_mask[None, :]

    if is_best:
        bg_rgb = (24, 18, 8)
        bg_peak = 205 if line3 else 195
        div_rgb = (245, 206, 120)
        div_peak = 235
    elif is_trap:
        bg_rgb = (30, 10, 14)
        bg_peak = 188 if line3 else 180
        div_rgb = (235, 102, 112)
        div_peak = 175
    else:
        bg_rgb = (8, 16, 28)
        bg_peak = 175 if line3 else 165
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

    # 3) 字号与排版（2 行标准 / 3 行紧凑自适应）
    max_tw = cw * 0.92
    if line3:
        f1_base = max(13 * ss, min(26 * ss, ch * 0.24))
        f2_base = max(11 * ss, min(20 * ss, ch * 0.19))
        f3_base = max(10 * ss, min(18 * ss, ch * 0.17))
        f1 = _fit_text_width(draw, line1, max_tw, f1_base, bold=True) if line1 else None
        f2 = _fit_text_width(draw, line2, max_tw, f2_base, bold=True) if line2 else None
        f3 = _fit_text_width(draw, line3, max_tw, f3_base, bold=False)
        y1 = div_y + int(rib_h * 0.24)
        y2 = div_y + int(rib_h * 0.54)
        y3 = div_y + int(rib_h * 0.82)
    else:
        f1_base = max(14 * ss, min(30 * ss, ch * 0.31))
        f2_base = max(12 * ss, min(23 * ss, ch * 0.24))
        f1 = _fit_text_width(draw, line1, max_tw, f1_base, bold=True) if line1 else None
        f2 = _fit_text_width(draw, line2, max_tw, f2_base, bold=True) if line2 else None
        f3 = None
        y1 = div_y + int(rib_h * 0.34) if line2 else (ch // 2)
        y2 = div_y + int(rib_h * 0.72)
        y3 = 0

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
    c3 = (135, 228, 255, 245)

    # 4) 柔和暗影层
    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    dy_sh = max(1, int(round(1.5 * ss)))
    if line1 and f1 is not None:
        sd.text((cw // 2, y1 + dy_sh), line1, font=f1, fill=(0, 4, 10, 245), anchor="mm")
    if line2 and f2 is not None:
        sd.text((cw // 2, y2 + dy_sh), line2, font=f2, fill=(0, 4, 10, 240), anchor="mm")
    if line3 and f3 is not None:
        sd.text((cw // 2, y3 + dy_sh), line3, font=f3, fill=(0, 4, 10, 235), anchor="mm")
    shadow = Image.alpha_composite(shadow, shadow)
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(1.2, 1.4 * ss)))
    canvas = Image.alpha_composite(canvas, shadow)

    # 5) 主文字层
    td = ImageDraw.Draw(canvas)
    if line1 and f1 is not None:
        td.text((cw // 2, y1), line1, font=f1, fill=c1, anchor="mm")
    if line2 and f2 is not None:
        td.text((cw // 2, y2), line2, font=f2, fill=c2, anchor="mm")
    if line3 and f3 is not None:
        td.text((cw // 2, y3), line3, font=f3, fill=c3, anchor="mm")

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
        """用 Pillow 渲染卡片徽章并通过 UpdateLayeredWindow 提交。"""
        x, y, w, h = self.rect
        if w < 4 or h < 4:
            return False
        img = render_card_badge_rgba(w, h, data, scale=2)
        return self.paint_image(img)

    def paint_image(self, img):
        """将已渲染好的 RGBA Image 转为预乘 BGRA 并通过 UpdateLayeredWindow 提交。"""
        if not self._ready.wait(timeout=2.0) or not self._hwnd:
            return False

        with self._op_lock:
            hwnd = self._hwnd
            if not hwnd:
                return False
            x, y, w, h = self.rect
            if w < 4 or h < 4 or img is None:
                return False

            import numpy as np

            if img.size != (w, h):
                from PIL import Image
                img = img.resize((w, h), Image.LANCZOS)
            rgba = np.array(img.convert("RGBA"), dtype=np.uint16)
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

    def show_existing(self):
        """内容未变化时直接重新显示已有分层窗口，零 Pillow 重绘开销。"""
        with self._op_lock:
            if not self._hwnd:
                return False
            x, y, w, h = self.rect
            _u32.SetWindowPos(
                self._hwnd, HWND_TOPMOST, x, y, w, h,
                SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW,
            )
            _u32.ShowWindow(self._hwnd, 5)  # SW_SHOW
            return True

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
            int(cby + int(cbh * 0.775)),
            max(120, int(cbw - 2 * pad_x)),
            max(72, int(cbh * 0.175)),
        )
    else:
        x, y, w, h = name_box
        local_phys = (int(x), int(y + h + 6), max(120, int(w)), 76)
    lx, ly, lw, lh = phys_to_logical(local_phys, scale)
    return (int(ox) + lx, int(oy) + ly, lw, lh)


def select_best_card_idx(results, info=None, tier_rank=None):
    """在多张候选海克斯中选出推荐首选 idx，避免跨数据源（mayhem vs tencent 回退）量纲错配。"""
    if not results:
        return -1
    info = info or {}

    def _rk(r):
        nm = r.get("name") or ""
        d = info.get(nm)
        if d and d.get("rank"):
            return d["rank"], d.get("total") or 50
        if tier_rank:
            v = tier_rank.get(nm)
            if v is not None:
                return v, 50
        return None, 50

    has_real_score = any(
        r.get("matched") and info.get(r.get("name") or "")
        and (info[r.get("name") or ""].get("effectiveScore") is not None
             or info[r.get("name") or ""].get("score") is not None)
        for r in results
    )

    scored = []
    for i, r in enumerate(results):
        if not r.get("matched"):
            continue
        d = info.get(r.get("name") or "") or {}
        if d.get("effectiveScore") is not None:
            scored.append((i, float(d["effectiveScore"])))
        elif d.get("score") is not None:
            scored.append((i, float(d["score"])))
        else:
            rk, tot = _rk(r)
            if rk is not None:
                if has_real_score:
                    # 折算到与 smoothDelta 一致的保守区间 [-0.020, +0.010]，避免第28名回退卡压过第10名实测卡
                    tot_f = max(1.0, float(tot))
                    norm = ((tot_f / 2.0 - float(rk)) / tot_f) * 0.03 - 0.005
                    scored.append((i, norm))
                else:
                    scored.append((i, 1.0 - float(rk) / max(50.0, float(tot))))

    if scored:
        return max(scored, key=lambda x: x[1])[0]

    ranked = [(i, _rk(r)[0]) for i, r in enumerate(results) if r.get("matched")]
    ranked = [(i, v) for i, v in ranked if v is not None]
    if ranked:
        return min(ranked, key=lambda x: x[1])[0]
    return -1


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

        best_idx = select_best_card_idx(results, info=info, tier_rank=tier_rank)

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
                line3 = ""
            else:
                grade = (d.get("grade") or "").strip()
                grade_txt = ("%s级" % grade) if grade else ""
                gem_tag = "高分" if d.get("isBandGem") else ""
                if rk is not None:
                    if is_best:
                        rk_lbl = ("第%d名" % rk) if rk else ""
                        line1 = "★ 推荐首选 · %s" % (rk_lbl or grade_txt or "最优")
                    elif is_trap:
                        line1 = "▼ 慎选 · 第%d名" % rk
                    else:
                        line1 = ("第%d名 · %s" % (rk, grade_txt)) if grade_txt else ("同品级第%d名" % rk)
                    if gem_tag and not is_trap:
                        line1 = "%s · %s" % (line1, gem_tag)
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
                pr = d.get("pickRate")
                if is_mayhem and wr is not None:
                    if delta is not None:
                        bits.append("胜率 %.1f%% (%+.1f%%)" % (wr * 100, delta * 100))
                    else:
                        bits.append("胜率 %.1f%%" % (wr * 100))
                else:
                    if wr:
                        bits.append("胜率 %.1f%%" % (wr * 100))
                if pr:
                    bits.append("选率 %.1f%%" % (pr * 100))
                line2 = " · ".join(bits)

                l3_parts = []
                matched_owned = d.get("matchedOwnedItems") or []
                if matched_owned:
                    mo = matched_owned[0]
                    md_val = mo.get("deltaVsControl")
                    if md_val is not None:
                        l3_parts.append("◆契合已买:%s(%+.1f%%)" % (mo.get("name") or "", float(md_val) * 100))
                    elif mo.get("name"):
                        l3_parts.append("◆契合已买:%s" % mo["name"])
                syn_reasons = d.get("synergyReasons") or []
                if syn_reasons:
                    l3_parts.append("◆协同:%s" % syn_reasons[0])
                syn_items = d.get("synergyItems") or []
                if syn_items and len(l3_parts) < 2:
                    si = syn_items[0]
                    sd_val = si.get("deltaVsControl")
                    if sd_val is None:
                        sd_val = si.get("deltaWinRate")
                    if sd_val is not None:
                        l3_parts.append("配装:%s(%+.1f%%)" % (si.get("name") or "", float(sd_val) * 100))
                    elif si.get("name"):
                        l3_parts.append("配装:%s" % si["name"])
                line3 = " · ".join(l3_parts[:2])

            layers[i].paint_data({
                "isBest": is_best,
                "isTrap": is_trap,
                "isSynergy": bool(d.get("synergyReasons")),
                "matched": matched,
                "line1": line1,
                "line2": line2,
                "line3": line3 if matched else "",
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


_ITEM_ICON_CACHE = {}
_ITEM_ICON_LOCK = threading.Lock()
_ITEM_ICON_FETCHING = set()
_ITEM_ICON_FAIL_TS = {}
_ITEM_ICON_VER = 0


def _download_item_icon_async(iid, cache_dir, cache_path):
    """后台下载缺失装备图标，避免阻塞 Tab HUD 渲染线程。"""
    global _ITEM_ICON_VER
    import time as _t

    try:
        import urllib.request
        url = f"https://game.gtimg.cn/images/lol/act/img/item/{iid}.png"
        req = urllib.request.Request(url, headers={"User-Agent": "HaidouKit/5"})
        with urllib.request.urlopen(req, timeout=2.0) as r:
            raw = r.read()
        if raw:
            os.makedirs(cache_dir, exist_ok=True)
            tmp = cache_path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(raw)
            os.replace(tmp, cache_path)
            with _ITEM_ICON_LOCK:
                _ITEM_ICON_VER += 1
                _ITEM_ICON_FAIL_TS.pop(iid, None)
            return
        with _ITEM_ICON_LOCK:
            _ITEM_ICON_FAIL_TS[iid] = _t.time()
    except Exception:
        with _ITEM_ICON_LOCK:
            _ITEM_ICON_FAIL_TS[iid] = _t.time()
    finally:
        with _ITEM_ICON_LOCK:
            _ITEM_ICON_FETCHING.discard(iid)


def _load_item_icon_rgba(item_id, size):
    """读取并缓存官方装备图标（热路径零网络阻塞：缺失时后台异步拉取并落盘）。"""
    import time as _t

    try:
        iid = int(item_id)
    except (TypeError, ValueError):
        return None
    if iid <= 0:
        return None
    sz = max(12, int(size))
    key = (iid, sz)
    with _ITEM_ICON_LOCK:
        hit = _ITEM_ICON_CACHE.get(key)
        if hit is not None:
            return hit

    from PIL import Image

    img = None
    # 1) 本地 assets.py 路径
    try:
        import assets as AS
        p = AS.get().item_icon(iid)
        if p and os.path.isfile(p):
            with Image.open(p) as im:
                img = im.convert("RGBA")
    except Exception:
        img = None

    # 2) 本地 items_cache 目录
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "items_cache")
    try:
        import paths as _paths
        if hasattr(_paths, "ASSETS_DIR"):
            cache_dir = os.path.join(_paths.ASSETS_DIR, "items_cache")
    except Exception:
        pass
    cache_path = os.path.join(cache_dir, f"{iid}.png")

    if img is None and os.path.isfile(cache_path):
        try:
            with Image.open(cache_path) as im:
                img = im.convert("RGBA")
        except Exception:
            img = None

    # 3) 缺失时仅触发后台异步拉取（负缓存 60s），绝不阻塞渲染线程
    if img is None:
        with _ITEM_ICON_LOCK:
            last_fail = _ITEM_ICON_FAIL_TS.get(iid, 0.0)
            if iid not in _ITEM_ICON_FETCHING and (_t.time() - last_fail) >= 60.0:
                _ITEM_ICON_FETCHING.add(iid)
                threading.Thread(
                    target=_download_item_icon_async,
                    args=(iid, cache_dir, cache_path),
                    daemon=True,
                ).start()
        return None

    resized = img.resize((sz, sz), Image.LANCZOS)
    with _ITEM_ICON_LOCK:
        _ITEM_ICON_CACHE[key] = resized
    return resized


def _chamfer_poly(x0, y0, x1, y1, cut):
    c = max(0, int(cut))
    return [
        (x0 + c, y0), (x1 - c, y0),
        (x1, y0 + c), (x1, y1 - c),
        (x1 - c, y1), (x0 + c, y1),
        (x0, y1 - c), (x0, y0 + c),
    ]


def render_tab_hud_rgba(w, h, payload, scale=2):
    """用 Pillow 超采样渲染与游戏内一致的 Hextech 切角金属框 Tab 扩展条（支持任意高分屏等比缩放）。"""
    import numpy as np
    from PIL import Image, ImageDraw

    out_w, out_h = max(420, int(w)), max(96, int(h))
    # 恒定最高 2x 超采样（1440×228 -> 目标输出尺寸），兼顾 2K/4K 锐度与 ~50% 重绘耗时降幅
    ss = max(1, min(2, int(scale)))
    base_w = 720
    base_h = max(96, int(round(base_w * float(out_h) / float(out_w))))
    cw, ch = base_w * ss, base_h * ss
    payload = payload or {}
    live = payload.get("live") or {}
    syn_items = payload.get("synergyItems") or []
    next_core = payload.get("nextCoreItems") or []
    rec_items = payload.get("recommendedItems") or []
    picked_augs = payload.get("pickedAugments") or []

    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    # 1) 八边形切角底板（深海青黑垂直渐变 + 顶部极淡海克斯青微光）
    pad = 3 * ss
    cut = 10 * ss
    outer_pts = _chamfer_poly(pad, pad, cw - pad - 1, ch - pad - 1, cut)

    mask_img = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask_img).polygon(outer_pts, fill=255)
    mask_np = np.array(mask_img, dtype=np.float32) / 255.0

    yy = np.linspace(0.0, 1.0, ch, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, cw, dtype=np.float32)[None, :]
    glow = np.exp(-(xx * xx) * 2.2 - (yy * yy) * 4.5) * 14.0

    bg = np.zeros((ch, cw, 4), dtype=np.uint8)
    r_ch = np.clip(10.0 - 7.0 * yy + glow * 0.25, 0, 255)
    g_ch = np.clip(22.0 - 14.0 * yy + glow * 0.85, 0, 255)
    b_ch = np.clip(36.0 - 20.0 * yy + glow * 1.15, 0, 255)
    bg[:, :, 0] = r_ch.astype(np.uint8)
    bg[:, :, 1] = g_ch.astype(np.uint8)
    bg[:, :, 2] = b_ch.astype(np.uint8)
    bg[:, :, 3] = np.round(mask_np * 238.0).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(bg, "RGBA"))

    draw = ImageDraw.Draw(canvas)

    # 2) 双层 Hextech 金属边框（外框亮金 + 内框暗古铜 + 顶边中央菱形）
    draw.polygon(outer_pts, outline=(188, 152, 86, 225), width=max(1, int(round(1.5 * ss))))
    in_pad = pad + 4 * ss
    inner_pts = _chamfer_poly(in_pad, in_pad, cw - in_pad - 1, ch - in_pad - 1, max(4, cut - 3 * ss))
    draw.polygon(inner_pts, outline=(70, 55, 20, 185), width=max(1, ss))

    # 顶边中央菱形徽标 + 渐隐金线
    cx_top = cw // 2
    cy_top = pad
    r_top = 4 * ss
    draw.line([(cx_top - 48 * ss, cy_top), (cx_top + 48 * ss, cy_top)], fill=(235, 206, 140, 220), width=max(1, ss))
    draw.polygon(
        [(cx_top, cy_top - r_top), (cx_top + r_top, cy_top), (cx_top, cy_top + r_top), (cx_top - r_top, cy_top)],
        fill=(240, 230, 210, 255),
        outline=(200, 170, 110, 255),
    )

    # 3) 左右分栏分割线（x ≈ 41.5%，numpy 向量化生成渐变条）
    split_x = int(cw * 0.415)
    div_top = in_pad + 8 * ss
    div_bot = ch - in_pad - 8 * ss
    div_h = div_bot - div_top
    if div_h > 2:
        t_v = np.abs(np.linspace(-1.0, 1.0, div_h, dtype=np.float32))
        alp_col = np.round(170.0 * np.power(np.clip(1.0 - t_v, 0.0, 1.0), 1.6)).astype(np.uint8)
        dw = 2 if ss >= 2 else 1
        div_arr = np.zeros((div_h, dw, 4), dtype=np.uint8)
        div_arr[:, :, 0] = 200
        div_arr[:, :, 1] = 170
        div_arr[:, :, 2] = 110
        div_arr[:, 0, 3] = alp_col
        if dw == 2:
            div_arr[:, 1, 3] = alp_col // 2
        div_img = Image.fromarray(div_arr, "RGBA")
        canvas.paste(div_img, (split_x, div_top), div_img)

    # 4) 左区：实时动态胜率 + 双色能量条 + 8 投判定 + 经济等级差
    lx0 = in_pad + 12 * ss
    lx1 = split_x - 14 * ss
    ly = in_pad + 10 * ss

    verdict = live.get("verdict") or "waiting"
    verdict_colors = {
        "ff8": ((255, 118, 130, 255), (84, 18, 26, 235), (232, 64, 87, 255)),
        "behind": ((255, 198, 102, 255), (68, 44, 12, 230), (240, 185, 65, 240)),
        "winning": ((104, 244, 194, 255), (12, 58, 42, 230), (46, 229, 157, 240)),
        "even": ((118, 222, 236, 255), (14, 46, 62, 230), (10, 200, 185, 240)),
        "waiting": ((200, 206, 214, 245), (22, 32, 46, 225), (120, 134, 148, 210)),
    }
    vc_fg, vc_bg, vc_bd = verdict_colors.get(verdict, verdict_colors["waiting"])

    f_time = _get_font(12 * ss, bold=True)
    f_wr = _get_font(16 * ss, bold=True)
    f_small = _get_font(10.5 * ss, bold=False)

    if live:
        t_txt = live.get("gameTimeText") or "00:00"
        wr_val = float(live.get("winRate") or 0.5)
        wr_pct = live.get("winRatePct")
        wr_txt = f"胜率 {wr_pct:.1f}%" if wr_pct is not None else "胜率 --"
        v_label = str(live.get("verdictLabel") or "")
    else:
        t_txt = "--:--"
        wr_val = 0.5
        wr_txt = "等待对局数据"
        v_label = "未连接 2999"

    draw.text((lx0, ly + 2 * ss), t_txt, font=f_time, fill=(160, 155, 140, 240), anchor="lt")
    tb_t = draw.textbbox((0, 0), t_txt, font=f_time)
    tw_t = tb_t[2] - tb_t[0]
    draw.text((lx0 + tw_t + 8 * ss, ly - 1 * ss), wr_txt, font=f_wr, fill=(240, 230, 210, 255), anchor="lt")

    if v_label:
        vf = _fit_text_width(draw, v_label, (lx1 - lx0) * 0.42, 10.5 * ss, bold=True)
        vb = draw.textbbox((0, 0), v_label, font=vf)
        bw = (vb[2] - vb[0]) + 12 * ss
        bh = (vb[3] - vb[1]) + 7 * ss
        badge_pts = _chamfer_poly(lx1 - bw, ly - 1 * ss, lx1, ly + bh - 1 * ss, 3 * ss)
        draw.polygon(badge_pts, fill=vc_bg, outline=vc_bd, width=max(1, ss))
        draw.text((lx1 - bw / 2, ly + bh / 2 - 1 * ss), v_label, font=vf, fill=vc_fg, anchor="mm")

    # 双色胜率能量条
    bar_y0 = ly + 26 * ss
    bar_h = 8 * ss
    bar_y1 = bar_y0 + bar_h
    bar_w = max(40, lx1 - lx0)
    clamped_wr = max(0.05, min(0.95, wr_val))
    fill_x = lx0 + int(round(bar_w * clamped_wr))

    draw.rectangle([lx0, bar_y0, lx1, bar_y1], fill=(120, 32, 42, 230))
    if fill_x > lx0:
        draw.rectangle([lx0, bar_y0, fill_x, bar_y1], fill=(10, 190, 178, 245))
    # 50% 中线刻度 + 当前白金游标 + 暗金外框
    mid_x = lx0 + bar_w // 2
    draw.line([(mid_x, bar_y0 - 2 * ss), (mid_x, bar_y1 + 2 * ss)], fill=(120, 90, 40, 210), width=max(1, ss))
    draw.rectangle([lx0, bar_y0, lx1, bar_y1], outline=(120, 90, 40, 230), width=max(1, ss))
    draw.rectangle([fill_x - ss, bar_y0 - 2 * ss, fill_x + ss, bar_y1 + 2 * ss], fill=(245, 232, 200, 255))

    # 经济 / 等级 / 推塔 / 水晶差
    diff_y = bar_y1 + 11 * ss
    if live:
        gd = int(live.get("effectiveGoldDiff") if live.get("effectiveGoldDiff") is not None else (live.get("goldDiff") or 0))
        ld = float(live.get("levelDiff") or 0.0)
        td = int(live.get("turretDiff") or 0)
        ihd = int(live.get("inhibDiff") or 0)
        diff_txt = f"经济 {gd:+,d} · 等级 {ld:+.1f} · 推塔 {td:+d}"
        if ihd != 0:
            diff_txt += f" · 水晶 {ihd:+d}"
        if not live.get("ff8Ready"):
            diff_txt += f" · 8投 {int(live.get('secondsToFF8') or 0)}s"
    else:
        diff_txt = "按住 Tab 查看实时局势与连携出装"
    df = _fit_text_width(draw, diff_txt, lx1 - lx0, 10.5 * ss, bold=False)
    draw.text((lx0, diff_y), diff_txt, font=df, fill=(160, 170, 180, 235), anchor="lt")

    # 5) 右区：真实官方装备图标槽（最多 6 格：协同装 > 核心缺件 > 推荐单件）
    rx0 = split_x + 14 * ss
    rx1 = cw - in_pad - 12 * ss
    ry = in_pad + 8 * ss

    picked_names = [str(p.get("name") or "") for p in picked_augs if p.get("name")]
    title_r = "◆ 海克斯联动与推荐出装"
    if picked_names:
        title_r += " · 已选:" + "/".join(picked_names[:2])
    tf_r = _fit_text_width(draw, title_r, rx1 - rx0, 11 * ss, bold=True)
    draw.text((rx0, ry), title_r, font=tf_r, fill=(205, 175, 115, 245), anchor="lt")

    slots = []
    for it in syn_items[:3]:
        d_val = float(it.get("deltaVsControl") or 0.0)
        slots.append({
            "itemId": it.get("itemId"),
            "name": str(it.get("name") or ""),
            "tag": f"{d_val * 100:+.1f}%",
            "kind": "synergy",
        })
    for it in next_core[:3]:
        if len(slots) >= 6:
            break
        slots.append({
            "itemId": it.get("itemId"),
            "name": str(it.get("name") or ""),
            "tag": "核心",
            "kind": "core",
        })
    for it in rec_items[:4]:
        if len(slots) >= 6:
            break
        d_val = float(it.get("deltaWinRate") or 0.0)
        slots.append({
            "itemId": it.get("itemId"),
            "name": str(it.get("name") or ""),
            "tag": f"{d_val * 100:+.1f}%",
            "kind": "rec",
        })

    slot_y = ry + 18 * ss
    icon_sz = 36 * ss
    slot_gap = 12 * ss
    avail_w = rx1 - rx0
    max_cols = min(6, max(1, len(slots)))
    step_w = max(icon_sz + 8 * ss, (avail_w - 4 * ss) // 6)

    f_tag = _get_font(9.5 * ss, bold=True)
    f_iname = _get_font(9.0 * ss, bold=False)

    for idx, sl in enumerate(slots[:6]):
        sx = rx0 + idx * step_w + (step_w - icon_sz) // 2
        sy = slot_y
        kind = sl["kind"]

        if kind == "synergy":
            bd_col = (240, 200, 110, 255)
            tag_col = (104, 244, 194, 255)
            bd_w = max(2, int(round(1.8 * ss)))
        elif kind == "core":
            bd_col = (188, 152, 86, 235)
            tag_col = (240, 224, 180, 245)
            bd_w = max(1, int(round(1.3 * ss)))
        else:
            bd_col = (58, 110, 122, 220)
            tag_col = (146, 206, 224, 235)
            bd_w = max(1, ss)

        icon_img = _load_item_icon_rgba(sl.get("itemId"), icon_sz)
        if icon_img is not None:
            canvas.paste(icon_img, (sx, sy), icon_img)
        else:
            draw.rectangle([sx, sy, sx + icon_sz, sy + icon_sz], fill=(14, 26, 42, 235))
            abbr = (sl["name"] or "?")[:2]
            draw.text((sx + icon_sz // 2, sy + icon_sz // 2), abbr, font=f_tag, fill=(220, 212, 192, 230), anchor="mm")

        draw.rectangle([sx, sy, sx + icon_sz, sy + icon_sz], outline=bd_col, width=bd_w)
        if kind == "synergy":
            # 联动装右上角小金菱形角标
            dr = 3 * ss
            dx = sx + icon_sz - 2 * ss
            dy = sy + 2 * ss
            draw.polygon([(dx, dy - dr), (dx + dr, dy), (dx, dy + dr), (dx - dr, dy)], fill=(255, 226, 140, 255))

        cx_slot = sx + icon_sz // 2
        draw.text((cx_slot, sy + icon_sz + 8 * ss), sl["tag"], font=f_tag, fill=tag_col, anchor="mm")
        short_nm = sl["name"][:5] if len(sl["name"]) > 5 else sl["name"]
        nf = _fit_text_width(draw, short_nm, step_w - 2 * ss, 9.0 * ss, bold=False)
        draw.text((cx_slot, sy + icon_sz + 20 * ss), short_nm, font=nf, fill=(185, 195, 205, 235), anchor="mm")

    if not slots:
        draw.text((rx0, slot_y + 18 * ss), "暂无可用出装推荐", font=f_small, fill=(150, 165, 180, 210), anchor="lt")

    if canvas.size != (out_w, out_h):
        canvas = canvas.resize((out_w, out_h), Image.LANCZOS)
    return canvas


class TabHudBar:
    """仅在游戏前台按住 Tab 时唤起的 Hextech 连携出装 + 动态胜率条（严禁加防截图属性）。"""

    def __init__(self, width=720, height=114):
        self.width = int(width)
        self.height = int(height)
        self._layer = None
        self._lock = threading.Lock()
        self._scale = None
        self._last_sig = None
        self._last_img = None
        self._shown = False

    def _dpi(self):
        if self._scale is None:
            self._scale = dpi_scale()
        return self._scale

    def show(self, payload, origin=None, win_size=None):
        import hashlib
        import json

        s = self._dpi()
        pw, ph = physical_size()
        _, _, lw_scr, lh_scr = phys_to_logical((0, 0, pw, ph), s)
        ox, oy = origin or (0, 0)
        if win_size and win_size[0] > 200:
            _, _, wl, hl = phys_to_logical((0, 0, win_size[0], win_size[1]), s)
        else:
            wl, hl = lw_scr, lh_scr

        target_w = max(560, min(1160, int(round(wl * 0.42))))
        target_h = max(96, int(round(target_w * 114.0 / 720.0)))
        bottom_guard = max(120, int(round(hl * 0.145)))
        x = int(ox) + max(16, (wl - target_w) // 2)
        y = int(oy) + max(48, min(hl - target_h - bottom_guard, int(round(hl * 0.662))))

        rect = (x, y, target_w, target_h)
        with _ITEM_ICON_LOCK:
            icon_ver = _ITEM_ICON_VER
        sig = hashlib.md5(
            json.dumps(
                {"p": payload, "sz": (target_w, target_h), "iv": icon_ver},
                sort_keys=True, ensure_ascii=False, default=str,
            ).encode("utf-8")
        ).hexdigest()

        with self._lock:
            if self._layer is None:
                self._layer = _Layer(rect)
                self._layer.start()
            layer = self._layer
            same_content = (self._last_sig == sig and self._last_img is not None)
            cached_img = self._last_img if same_content else None

        if same_content:
            if layer.rect != rect:
                layer.move(rect)
            if self._shown:
                return True
            if layer.show_existing():
                with self._lock:
                    self._shown = True
                return True

        if layer.rect != rect:
            layer.move(rect)
        img = cached_img if cached_img is not None else render_tab_hud_rgba(target_w, target_h, payload, scale=2)
        ok = layer.paint_image(img)
        with self._lock:
            self._last_sig = sig
            self._last_img = img
            self._shown = bool(ok)
        return ok

    def hide(self):
        with self._lock:
            layer = self._layer
            self._shown = False
        if layer is not None:
            layer.hide()

    def destroy(self):
        with self._lock:
            layer = self._layer
            self._layer = None
            self._shown = False
            self._last_sig = None
            self._last_img = None
        if layer is not None:
            layer.destroy()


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
