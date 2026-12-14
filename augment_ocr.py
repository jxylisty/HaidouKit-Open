#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
augment_ocr.py —— 局内海克斯三选一识别

技术路线（全部实测，见 docs/AUGMENT_OCR.md）
--------------------------------------------
截图   : WGC（Windows Graphics Capture，走 windows-capture 包）
         - 按窗口句柄抓，**被其他窗口遮挡也能拿到游戏画面**（mss 做不到）
         - 实测单帧拷贝 3.87ms，帧间隔可精确控制（33ms/100ms/200ms）
         - PrintWindow 对 D3D 游戏全黑，已排除
门控   : ① LCU gameflow 必须是 InProgress
         ② Canny 竖直边缘列数 ≥ 6（三选一界面实测 14，普通对局 0）
         ③ 等宽暗块 ≥ 3，宽度落在 0.10~0.20W
        三个条件同时满足才 OCR，普通对局帧只花 ~30ms 就 return
定位   : Canny 竖直边 + 列投影 + 等距约束，自动算三卡 bbox（实测 5-10ms）
         fallback 到 16:9 标准比例预设
OCR    : Windows.Media.Ocr（winrt），简体中文
         - 只裁名称条（卡内 y 0.455~0.510），不做整帧检测
         - 实测 8ms/卡，2x 放大后识别率 3/3
纠错   : hexdata.resolve() + 「与次高分差 ≥10」双保险
去重   : 逐卡 16x32 灰度指纹 —— 只重识别变化的那张卡（刷新海克斯也能察觉）

用法
----
    import augment_ocr
    engine = augment_ocr.AugmentOCR(hx)
    engine.start()               # 起后台线程
    engine.snapshot()            # 随时看最新结果
    engine.stop()
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import threading
import time

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_augment_cap")

# ---- 门控阈值（基于 2560×1440 / 1920×1080 实测）----------------------------
VERT_LINES_MIN = 6          # 三选一 14，普通对局 0
DARK_BLOCKS_MIN = 3
BLOCK_W_MIN = 0.10
BLOCK_W_MAX = 0.20
CARD_BAND_TOP = 0.14        # 卡片大致占据的纵向区间
CARD_BAND_BOT = 0.78
GRAY_DARK_LO = 8
GRAY_DARK_HI = 95

# ---- 卡内文字行的相对位置（2560×1440 亮度投影实测）------------------------
# NAME 用**宽窗**（0.42~0.55，约 60~90px）：实测最稳。
# 缩到 0.455~0.510（37px）反而经常读空 —— 因为入场/重随动画期间
# 卡框位置会漂几个像素，窄窗一漂就切到字的上/下边缘。
# HINT 单独用窄窗（0.545~0.610），因为它必须精确避开下方效果描述，
# 否则「属性！」（描述里写着"获得2个【属性锻造器】"）会串味。
# ---- 名称行窗口（74 张真机截图网格搜索得出）------------------------------
# 候选窗口全量跑分（2026-11-29）：
#   0.420~0.550 → 48/52 全中     0.400~0.580 → 49
#   0.400~0.600 → 48             **0.380~0.600 → 51（最优）**
#   0.380~0.620 → 48             0.360~0.620 → 47
# 取 0.380~0.600：约 153px 高，足够容纳入场/重随动画期间的卡框漂移，
# 也不会往下切到效果描述（否则「属性！」的描述里"属性锻造器"会串味）。
# 宽度不变：左右各留 6%，避开卡框圆角。
NAME_TOP = 0.380
NAME_BOT = 0.600
NAME_PAD_X = 0.06           # 左右留白（占卡宽）
# ---- 卡几何（2560×1440 实测，用于由暗块反推金边卡框）-----------------------
# detect_offer 检测到的是卡片**暗色内块**的宽度，金边在外侧：
#   金边卡宽 397px(0.15508W) vs 暗块宽 368px(0.1437W) → 比值 0.926
DARK_TO_FRAME_W = 1.0 / 0.926          # 暗块宽 × 此值 = 金边卡宽
CARD_TOP_Y = 0.1778                    # 金边卡顶（占画面高）
CARD_H_PER_W = 1.752                   # 卡高 / 金边卡宽（698/397）

# ---- 区分「海克斯三选一」和「属性锻造器」（74 张真机截图自检定稿）--------
# 走过的三条弯路（全都验证过，别回头）：
#   ① 用边框颜色：失败。锻造器也有银白/黄金/棱彩三品级。
#      实测 warm 区间 海克斯 -0.244..+0.412 / 锻造器 -0.207..+0.490，完全重叠。
#   ② 用「卡内出现『属性锻造器』」：失败。锻造器这个标签位置不固定，
#      有时在名字行里（"力量碎片属性锻造器"），有时在下方标签行，有时读成
#      "属性适器"。而且真海克斯「属性！」的描述也写着"获得2个【属性锻造器】"。
#   ③ 只读下方标签行：失败。那一刻标签常常还没渲染出来，读到空。
#
# 正解：**锻造器的名字本身就以「碎片」结尾**，海克斯名里从没有「碎片」。
#   锻造器：攻击速度碎片 / 护甲碎片 / 力量碎片 / 暴击碎片 / 生命值碎片 …
#   海克斯：命运之武器 / 生机迸发 / 属性！/ 巫师式思考 …
# 这个词出现在名字行，OCR 稳定，且不会被效果描述污染。
#
# 判据安全性（本地 242 个海克斯名穷举验证）：
#   含「碎片」的海克斯：0 个   含「锻造」的：0 个
#   → 不会误杀任何已知海克斯。
#
# 但 OCR 可能把「碎片/锻造器」读错（实测出现"属性适器""属性锻辶"），
# 所以 FORGE_WORDS 收一组特征词，任一命中即判为锻造器，
# 同时 match_name 也用它做早退 —— 否则 difflib 会把锻造器名强行匹配成海克斯
# （实测 '暴击碎片属性锻造器'→'暴击律动'、'属性锻造器'→'属性！' 等 9 条）。
FORGE_WORDS = ("碎片", "锻造", "属性锻", "适器")
CATEGORY_TAGS = (
    "复原力", "机动性", "综合", "功能", "伤害", "速度",
    "任务", "防御", "控制", "辅助", "治疗", "爆发",
)

# ---- 默认档期（当 CV 定位失败时用；16:9 标准比例预设）-------------------------
# 2560×1440 实测：卡中心 0.3072 / 0.4998 / 0.6928，标题 y 0.480
FALLBACK_CARD_CENTERS_X = (0.3072, 0.4998, 0.6928)
FALLBACK_TITLE_Y = 0.480
FALLBACK_NAME_W = 0.135     # 名称条宽度（占画面宽）

# ---- 节拍（毫秒）-----------------------------------------------------------
# 延迟验证（真机 2026-11-29 派克局）：
# 用户反馈「延迟有点厉害」，实测瓶颈不是 OCR（三卡合计 20~55ms），
# 而是 WGC 的 minimum_update_interval=250ms + 每帧额外 wait(10ms)，
# 最坏要等 260ms 才拿到一帧，再加上 OCR/mutex 就是肉眼可见的卡顿。
# 改成：平时 100ms 巡检（普通对局每帧只花 5ms 门控就 return），
# 一旦近 3 秒内命中过就切到 40ms 加密。
IDLE_INTERVAL = 100         # 平时巡检
CONFIRM_INTERVAL = 40       # 已确认在选卡，加密
CONFIRM_HOLD = 3.0          # 命中后保持加密的秒数
COOLDOWN_AFTER_MISS = 4.0   # 定位到但 OCR 全失败后的冷却秒数

# ---- 逐卡指纹（关键：刷新海克斯时必须能察觉）--------------------------------
# v1 用整帧 8x8 灰度指纹去重，实测有严重缺陷：
#   三选一界面刷新时，卡片位置/背景/HUD/血条全都不变，只有三张卡的图标和名字变。
#   整帧缩到 8x8 后这点差异被平均掉，常常 < 阈值 → 直接跳过 → 显示的还是上一次的推荐。
# 改成「每张卡各自的区域指纹」：
#   只取金边卡内部区域，缩到 16x32，逐卡比较；
#   任意一张差异超阈值 → 只重识别那一张；
#   三张都不变才算同一界面。
CARD_FP_W = 16
CARD_FP_H = 32
CARD_FP_THRESH = 4.0        # 单卡平均灰度差（0~255）超过即视为换卡

_u32 = ctypes.WinDLL("user32")
_u32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
_u32.FindWindowW.restype = wt.HWND
_u32.IsWindowVisible.argtypes = [wt.HWND]
_u32.IsWindowVisible.restype = wt.BOOL
_u32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_u32.GetClassNameW.restype = ctypes.c_int
_u32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_u32.GetWindowTextW.restype = ctypes.c_int
_u32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
_u32.GetWindowRect.restype = wt.BOOL
_u32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
_u32.ClientToScreen.restype = wt.BOOL


def _log(msg):
    try:
        print("[augment_ocr] %s" % msg, flush=True)
    except Exception:
        pass


# ---------------------------------------------------------------- 窗口查找
def find_game_hwnd():
    """纯 Win32 查找 League of Legends 游戏主窗口句柄，不弹窗不拉 subprocess。"""
    try:
        h = _u32.FindWindowW("RiotWindowClass", None)
        if h and _u32.IsWindowVisible(h):
            rc = wt.RECT()
            if _u32.GetWindowRect(h, ctypes.byref(rc)):
                if (rc.right - rc.left) > 400 and (rc.bottom - rc.top) > 300:
                    return int(h)
    except Exception:
        pass

    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(h, l):
        try:
            if not _u32.IsWindowVisible(h):
                return True
            cls_buf = ctypes.create_unicode_buffer(64)
            _u32.GetClassNameW(h, cls_buf, 64)
            title_buf = ctypes.create_unicode_buffer(128)
            _u32.GetWindowTextW(h, title_buf, 128)
            cls_nm = cls_buf.value or ""
            title = title_buf.value or ""
            if cls_nm == "RiotWindowClass" or "League of Legends (TM) Client" in title:
                rc = wt.RECT()
                if _u32.GetWindowRect(h, ctypes.byref(rc)):
                    w, ht = rc.right - rc.left, rc.bottom - rc.top
                    if w > 400 and ht > 300:
                        found.append((w * ht, int(h)))
        except Exception:
            pass
        return True

    try:
        _u32.EnumWindows(cb, 0)
    except Exception:
        return None
    if not found:
        return None
    found.sort(reverse=True)
    return found[0][1]


def client_origin(hwnd):
    """返回游戏窗口客户区左上角的屏幕坐标 (ox, oy)。"""
    if not hwnd:
        return (0, 0)
    try:
        pt = wt.POINT(0, 0)
        if _u32.ClientToScreen(wt.HWND(hwnd), ctypes.byref(pt)):
            return (int(pt.x), int(pt.y))
    except Exception:
        pass
    try:
        rc = wt.RECT()
        if _u32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(rc)):
            return (int(rc.left), int(rc.top))
    except Exception:
        pass
    return (0, 0)


# ---------------------------------------------------------------- 图像分析
def _to_gray_small(arr, target_w=640):
    import cv2
    h, w = arr.shape[:2]
    if arr.ndim == 3 and arr.shape[2] == 4:
        g = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_BGR2GRAY)
    elif arr.ndim == 3:
        g = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
    else:
        g = arr
    return cv2.resize(g, (target_w, max(1, int(h * target_w / w))))


def detect_offer(arr):
    """判断当前帧是否三选一界面。返回 (ok, cards_norm, info)。

    cards_norm: [(cx_norm, w_norm), ...] 三条卡中心与宽度（相对画面宽），
                失败时为空。
    """
    import cv2
    import numpy as np

    h, w = arr.shape[:2]
    small = _to_gray_small(arr, 640)
    sw, sh = small.shape[1], small.shape[0]
    y0, y1 = int(sh * CARD_BAND_TOP), int(sh * CARD_BAND_BOT)
    sb = small[y0:y1]

    # ① 竖直边缘
    edges = cv2.Canny(sb, 60, 160)
    colsum = (edges > 0).sum(axis=0)
    vlines = int((colsum > sb.shape[0] * 0.45).sum())
    if vlines < VERT_LINES_MIN:
        return False, [], {"vertLines": vlines, "reason": "few_vertical_edges"}

    # ② 等宽暗块
    _, bw = cv2.threshold(sb, GRAY_DARK_HI, 255, cv2.THRESH_BINARY_INV)
    col = (bw > 0).sum(axis=0)
    th = bw.shape[0] * 0.5
    runs, run = [], None
    for x, v in enumerate(col):
        if v > th:
            run = [x, x] if run is None else [run[0], x]
        else:
            if run and run[1] - run[0] > sw * 0.05:
                runs.append(tuple(run))
            run = None
    if run and run[1] - run[0] > sw * 0.05:
        runs.append(tuple(run))

    cards = [r for r in runs if BLOCK_W_MIN <= (r[1] - r[0]) / sw <= BLOCK_W_MAX]
    if len(cards) < DARK_BLOCKS_MIN:
        return False, [], {"vertLines": vlines, "blocks": len(runs),
                           "cards": len(cards), "reason": "not_enough_cards"}

    # ③ 等距且居中的 3/4 卡挑选（排除左右侧暗色 HUD 误检，并补全被亮效遮挡的第 4 卡）
    cards = sorted(cards)
    if len(cards) > 4:
        # 从候选暗块中挑出「间距最均匀 + 中心最靠近 0.50」的 4 张或 3 张连续组合
        best_score = None
        best_sub = cards[:4]
        for k in (4, 3):
            if len(cards) < k:
                continue
            for start in range(len(cards) - k + 1):
                sub = cards[start:start + k]
                cs = [((a + b) / 2) / sw for a, b in sub]
                st = [cs[i + 1] - cs[i] for i in range(len(cs) - 1)]
                spread = (max(st) - min(st)) / max(1e-6, max(st))
                if spread > 0.35:
                    continue
                center_err = abs((sum(cs) / len(cs)) - 0.5)
                sc = (k == 4, -center_err - spread * 0.5)
                if best_score is None or sc > best_score:
                    best_score = sc
                    best_sub = sub
        cards = best_sub

    centers = [((a + b) / 2) / sw for a, b in cards]
    widths = [(b - a) / sw for a, b in cards]
    if len(centers) >= 3:
        steps = [centers[i + 1] - centers[i] for i in range(len(centers) - 1)]
        if steps and (max(steps) - min(steps)) > max(steps) * 0.35:
            return False, [], {"reason": "uneven_spacing",
                               "steps": [round(s, 4) for s in steps]}
        # 若检测到 3 张等距卡但整体明显偏左或偏右（说明 4 选 1 漏检了最外侧 1 张），按对称步长补齐第 4 张
        if len(centers) == 3 and steps:
            mean_c = sum(centers) / 3.0
            avg_step = sum(steps) / len(steps)
            med_w = sorted(widths)[1]
            if mean_c < 0.44 and centers[-1] + avg_step < 0.92:
                centers.append(centers[-1] + avg_step)
                widths.append(med_w)
            elif mean_c > 0.56 and centers[0] - avg_step > 0.08:
                centers.insert(0, centers[0] - avg_step)
                widths.insert(0, med_w)
    return True, list(zip(centers, widths)), {"vertLines": vlines, "cards": len(centers)}


def card_boxes(arr_shape, cards_norm):
    """由卡中心/暗块宽度推算 3~4 张**整卡**的像素 bbox（支持乐队等 4 选 1 场景）。

    取检测宽度的中位数（而非最大值），避免单卡背景地形干扰导致全部卡框水平漂移。
    """
    h, w = arr_shape[:2]
    slice_cards = list(cards_norm[:4])
    if not slice_cards:
        return []
    raw_widths = sorted(min(w * 0.18, cw_n * w * DARK_TO_FRAME_W) for _cx, cw_n in slice_cards)
    frame_w = raw_widths[len(raw_widths) // 2]
    card_h = frame_w * CARD_H_PER_W
    y = int(h * CARD_TOP_Y)
    out = []
    for cx, _cw_n in slice_cards:
        x = int(cx * w - frame_w * 0.5)
        out.append((x, y, max(8, int(round(frame_w))), max(8, int(round(card_h)))))
    return out


def fallback_card_boxes(arr_shape):
    """CV 定位失败时的兜底整卡框。与 fallback_name_boxes 共用同一套几何。"""
    h, w = arr_shape[:2]
    frame_w = (w * FALLBACK_NAME_W) / (1 - 2 * NAME_PAD_X)
    card_h = frame_w * CARD_H_PER_W
    out = []
    for cx in FALLBACK_CARD_CENTERS_X:
        out.append((int(cx * w - frame_w * 0.5), int(h * CARD_TOP_Y),
                    max(8, int(frame_w)), max(8, int(card_h))))
    return out


def card_fingerprints(gray, boxes):
    import cv2
    import numpy as np
    h, w = gray.shape[:2]
    fps = []
    for (x, y, bw, bh) in boxes:
        x0 = max(0, x + int(bw * 0.10))
        y0 = max(0, y + int(bh * 0.16))
        x1 = min(w, x + bw - int(bw * 0.10))
        y1 = min(h, y + int(bh * 0.78))
        if x1 - x0 < 16 or y1 - y0 < 32:
            fps.append(None)
            continue
        sub = gray[y0:y1, x0:x1]
        fps.append(cv2.resize(sub, (CARD_FP_W, CARD_FP_H)).astype(np.float32))
    return fps


def changed_cards(fps, prev_fps, thresh=CARD_FP_THRESH):
    """哪些卡的画面变了。

    返回 (changed, max_diff)：
      changed 为 True 的下标集合；prev 为空时全部算变。
    """
    import numpy as np
    if not prev_fps or len(prev_fps) != len(fps):
        return set(range(len(fps))), 999.0
    changed = set()
    worst = 0.0
    for i, fp in enumerate(fps):
        p = prev_fps[i] if i < len(prev_fps) else None
        if fp is None:
            changed.add(i)          # 取不到指纹 → 保守重识别
            continue
        if p is None:
            changed.add(i)
            continue
        d = float(np.mean(np.abs(fp - p)))
        worst = max(worst, d)
        if d >= thresh:
            changed.add(i)
    return changed, worst


def name_strip_boxes(arr_shape, cards_norm):
    """由卡中心/暗块宽度推算三条名称条在整帧中的像素 bbox。

    detect_offer 给的 cw_n 是**暗色内块**宽度，先换算成金边卡宽，
    再用实测比例推卡高与名称条位置：
      卡高 = 金边卡宽 × 1.752
      名称条在卡内 y 0.455~0.510，左右各留 6%
    """
    h, w = arr_shape[:2]
    boxes = []
    for cx, cw_n in cards_norm[:3]:
        frame_w = cw_n * w * DARK_TO_FRAME_W    # 金边卡宽（像素）
        card_h = frame_w * CARD_H_PER_W
        card_left = cx * w - frame_w * 0.5
        card_top = h * CARD_TOP_Y
        bx = card_left + frame_w * NAME_PAD_X
        by = card_top + card_h * NAME_TOP
        bw_ = frame_w * (1 - 2 * NAME_PAD_X)
        bh_ = card_h * (NAME_BOT - NAME_TOP)
        boxes.append((int(bx), int(by), max(8, int(bw_)), max(6, int(bh_))))
    return boxes


def fallback_name_boxes(arr_shape):
    """CV 定位失败时的兜底：用实测卡几何直接推名称条。

    注意 v1 的坑：这里曾用 `h * (FALLBACK_TITLE_Y - 0.013)` 算 y，
    把「卡中心 y」当成了「名称条顶 y」，2560×1440 下算出 672，
    而实测名称条在 572 —— **偏了 100px**，兜底路径等于不可用。
    正确做法与 name_strip_boxes 保持一致：卡顶 + 卡高 × NAME_TOP。
    """
    h, w = arr_shape[:2]
    boxes = []
    frame_w = (w * FALLBACK_NAME_W) / (1 - 2 * NAME_PAD_X)
    card_h = frame_w * CARD_H_PER_W
    for cx in FALLBACK_CARD_CENTERS_X:
        bx = cx * w - (w * FALLBACK_NAME_W) / 2
        by = h * CARD_TOP_Y + card_h * NAME_TOP
        bw_ = w * FALLBACK_NAME_W
        bh_ = card_h * (NAME_BOT - NAME_TOP)
        boxes.append((int(bx), int(by), int(bw_), max(6, int(bh_))))
    return boxes


# ---------------------------------------------------------------- OCR
class WinOCR:
    """Windows.Media.Ocr 封装（懒加载 engine + 复用事件循环）。"""

    def __init__(self, lang="zh-Hans-CN"):
        self._engine = None
        self._lang = lang
        self._lock = threading.Lock()
        self._loop = None

    def _get(self):
        if self._engine is None:
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.globalization import Language
            self._engine = (OcrEngine.try_create_from_language(Language(self._lang))
                            or OcrEngine.try_create_from_user_profile_languages())
        return self._engine

    def _run_coro(self, coro):
        import asyncio
        with self._lock:
            if self._loop is None or self._loop.is_closed():
                self._loop = asyncio.new_event_loop()
            return self._loop.run_until_complete(coro)

    def recognize_lines(self, pil_img, scale=2):
        """识别多行文本，返回 [line.text, ...]。"""
        from PIL import Image
        from winrt.windows.graphics.imaging import (
            SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode)
        from winrt.windows.storage.streams import DataWriter

        if pil_img is None or pil_img.width < 4 or pil_img.height < 4:
            return []
        if scale != 1:
            pil_img = pil_img.resize(
                (pil_img.width * scale, pil_img.height * scale), Image.LANCZOS)
        if pil_img.mode != "RGBA":
            pil_img = pil_img.convert("RGBA")
        w, h = pil_img.size
        wr = DataWriter()
        wr.write_bytes(pil_img.tobytes("raw", "BGRA"))
        sb = SoftwareBitmap(BitmapPixelFormat.BGRA8, w, h, BitmapAlphaMode.PREMULTIPLIED)
        sb.copy_from_buffer(wr.detach_buffer())

        eng = self._get()
        if eng is None:
            return []

        async def go():
            r = await eng.recognize_async(sb)
            return [line.text for line in r.lines]

        try:
            return self._run_coro(go())
        except Exception:
            try:
                if self._loop and not self._loop.is_closed():
                    self._loop.close()
            except Exception:
                pass
            self._loop = None
            return []

    def recognize(self, pil_img, scale=2):
        """返回 (text, confidence_placeholder)，保持向后兼容。"""
        lines = self.recognize_lines(pil_img, scale=scale)
        txt = "".join(lines)
        return txt or "", 1.0 if txt else 0.0


def load_all_augment_names(hx):
    """合并 hexdata.augments 与 assets/augment_map.json，并按去空格长度降序排序。"""
    pool = set(getattr(hx, "augments", {}) or {})
    try:
        amap_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "assets", "augment_map.json")
        if os.path.exists(amap_path):
            with open(amap_path, "r", encoding="utf-8") as f:
                amap = json.load(f) or {}
            for v in amap.values():
                if isinstance(v, dict) and v.get("name"):
                    pool.add(v["name"])
    except Exception:
        pass
    return sorted(pool, key=lambda x: (-len(re.sub(r"[\s\u3000]+", "", x)), x))


def clean_text(s):
    """去掉 OCR 插入的空格与常见误识标点。"""
    s = re.sub(r"[\s\u3000]+", "", s or "")
    s = s.replace("》", "").replace("《", "")
    return re.sub(r"[，。、《》,.：:]+$", "", s)


def _strip_trailing_tags(s):
    cur = s
    changed = True
    while changed and cur:
        changed = False
        for tag in CATEGORY_TAGS:
            if cur.endswith(tag) and len(cur) > len(tag):
                cur = cur[:-len(tag)]
                cur = re.sub(r"[，。、《》,.：:]+$", "", cur)
                changed = True
                break
    return cur


def _strip_bang(s):
    return re.sub(r"[!！?？\s\u3000]+", "", s or "")


def match_name(raw, hx, names, cutoff_ratio=0.72, lines=None):
    """把 OCR 原文（及分行文本）映射到本地海克斯名。

    1. 先检查 FORGE_WORDS，命中属性锻造器立即早退。
    2. 优先用第 1 行（纯标题）匹配，其次用剥离末尾类别标签（伤害/功能/综合/复原力等）的串，
       最后用完整拼接串。
    3. 全程采用去空格后按长度降序的规范名表，彻底避免「循环往复」抢占「终极循环往复」、
       「属性！」抢占「属性叠属性！」等子串误匹配。
    """
    joined = clean_text(raw)
    line_texts = [clean_text(x) for x in (lines or []) if clean_text(x)]
    if not joined and line_texts:
        joined = clean_text("".join(line_texts))
    if not joined:
        return None, ""

    if any(m in joined for m in FORGE_WORDS):
        return None, joined

    # 建立长度降序规范表（调用方通常已按长度降序，仍保护性排序一次）
    ordered = sorted(
        (n for n in (names or []) if n),
        key=lambda x: (-len(re.sub(r"[\s\u3000]+", "", x)), x),
    )
    norm_to_canon = {}
    for n in ordered:
        nn = re.sub(r"[\s\u3000]+", "", n)
        if nn and nn not in norm_to_canon:
            norm_to_canon[nn] = n
    norm_names = list(norm_to_canon.keys())

    candidates = []
    if line_texts:
        candidates.append(_strip_trailing_tags(line_texts[0]))
        if line_texts[0] not in candidates:
            candidates.append(line_texts[0])
    stripped_joined = _strip_trailing_tags(joined)
    for c in (stripped_joined, joined):
        if c and c not in candidates:
            candidates.append(c)

    aliases = getattr(hx, "aliases", None) or {}
    import difflib

    for cand in candidates:
        cn = re.sub(r"[\s\u3000]+", "", cand)
        if not cn:
            continue
        # 1) 精确命中或别名命中
        if cn in norm_to_canon:
            return norm_to_canon[cn], joined
        al = aliases.get(cn.lower())
        if al and not any(m in al for m in FORGE_WORDS):
            return al, joined
        # 1b) 仅差标点（例如 "属性" -> "属性！"，但优先确保没有更长子串匹配）
        for nn in norm_names:
            if len(_strip_bang(nn)) >= 2 and _strip_bang(nn) == _strip_bang(cn):
                return norm_to_canon[nn], joined

        # 2) 最长优先子串包含匹配（length >= 2）
        for nn in norm_names:
            if len(nn) >= 2 and nn in cn:
                return norm_to_canon[nn], joined

        # 3) hexdata.resolve 纠错（len >= 2，且校验无更长匹配）
        if len(cn) >= 2:
            fixed = hx.resolve(cand)
            if fixed and not any(m in fixed for m in FORGE_WORDS):
                return fixed, joined

        # 4) difflib 模糊 + 置信分差校验
        if len(cn) >= 2:
            cand_m = difflib.get_close_matches(cn, norm_names, n=2, cutoff=cutoff_ratio)
            if cand_m:
                scores = sorted(
                    ((difflib.SequenceMatcher(None, cn, x).ratio(), x) for x in cand_m),
                    reverse=True)
                top_r, top_n = scores[0]
                if len(scores) == 1 or (top_r - scores[1][0]) >= 0.08 or top_r >= 0.80:
                    return norm_to_canon[top_n], joined

        # 5) 二字短名（如「残忍」「易损」等）在 1 字误识时的唯一字兜底
        if 2 <= len(cn) <= 3:
            two_names = [nn for nn in norm_names if len(nn) == 2]
            hits = []
            for nn in two_names:
                common = sum(1 for ch in set(nn) if ch in cn)
                if common >= 1:
                    hits.append((common, nn))
            if hits:
                hits.sort(reverse=True)
                best_c, best_nn = hits[0]
                tied = [nn for c, nn in hits if c == best_c]
                if len(tied) == 1:
                    return norm_to_canon[best_nn], joined

    return None, joined


def _tophat_enhance_crop(crop_pil):
    """局部顶帽滤波 + 高分位拉伸，剥离暗烟/渐变遮罩并突出亮色卡名描边。"""
    import cv2
    import numpy as np
    from PIL import Image

    arr = np.array(crop_pil.convert("RGB"))
    g = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    kern = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    th = cv2.morphologyEx(g, cv2.MORPH_TOPHAT, kern)
    hi = max(12.0, float(np.percentile(th, 99.7)))
    th_norm = np.clip(th.astype(np.float32) * 255.0 / hi, 0, 255).astype(np.uint8)
    return Image.fromarray(cv2.cvtColor(th_norm, cv2.COLOR_GRAY2RGB))


def recognize_card(img, card_box, ocr, hx, names, idx=0):
    """两阶段单卡识别：标准 2x OCR -> 失败且非锻造器时走顶帽增强二轮 OCR。"""
    cbx, cby, cbw, cbh = card_box
    px = int(cbw * NAME_PAD_X)
    x1 = max(0, cbx + px)
    x2 = min(cbx + cbw - px, img.width)
    y1 = max(0, cby + int(cbh * NAME_TOP))
    y2 = min(cby + int(cbh * NAME_BOT), img.height)
    crop = img.crop((x1, y1, x2, y2))

    lines = ocr.recognize_lines(crop, scale=2)
    raw = "".join(lines)
    flat = clean_text(raw)
    is_forge = any(m in flat for m in FORGE_WORDS)
    name, cleaned = match_name(raw, hx, names, lines=lines)

    if not name and not is_forge:
        try:
            enh = _tophat_enhance_crop(crop)
            lines2 = ocr.recognize_lines(enh, scale=2)
            raw2 = "".join(lines2)
            flat2 = clean_text(raw2)
            is_forge2 = any(m in flat2 for m in FORGE_WORDS)
            nm2, cl2 = match_name(raw2, hx, names, lines=lines2)
            if is_forge2:
                is_forge = True
                raw, lines, flat, cleaned = raw2, lines2, flat2, cl2
            elif nm2:
                name, raw, lines, flat, cleaned = nm2, raw2, lines2, flat2, cl2
        except Exception:
            pass

    if not name and not is_forge:
        try:
            # 三轮：针对「残忍」等 2 字短标题，裁取标题上半区并以 3x + 自适应提亮重识
            t_crop = crop.crop((0, 0, crop.width, max(8, int(crop.height * 0.65))))
            lines3 = ocr.recognize_lines(_tophat_enhance_crop(t_crop), scale=3)
            raw3 = "".join(lines3)
            flat3 = clean_text(raw3)
            if any(m in flat3 for m in FORGE_WORDS):
                is_forge = True
                raw, lines, flat, cleaned = raw3, lines3, flat3, clean_text(raw3)
            else:
                nm3, cl3 = match_name(raw3, hx, names, lines=lines3)
                if nm3:
                    name, raw, lines, flat, cleaned = nm3, raw3, lines3, flat3, cl3
        except Exception:
            pass

    if is_forge:
        name = None

    return {
        "idx": idx,
        "raw": raw,
        "lines": lines,
        "tag": flat,
        "cleaned": cleaned,
        "name": name,
        "matched": bool(name),
        "forge": is_forge,
        "box": (x1, y1, x2 - x1, y2 - y1),
        "cardBox": (cbx, cby, cbw, cbh),
    }


# ---------------------------------------------------------------- 主引擎
class AugmentOCR:
    """后台线程：WGC 抓帧 → 门控 → OCR → 回调。

    回调在内部线程里执行，UI 侧自行 marshal。
    """

    def __init__(self, hx, on_result=None, on_state=None, save_debug=False):
        self.hx = hx
        self.on_result = on_result      # fn(cards: [{name, raw, box, cardBox, matched}], geo)
        self.on_state = on_state        # fn(state: dict) 低频状态回调
        self.save_debug = save_debug
        self._names = load_all_augment_names(hx)
        self._ocr = WinOCR()
        self._th = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._last = {"ts": 0, "cards": [], "state": "idle"}
        self._card_fps = None          # 逐卡指纹（刷新检测用）
        self._card_names = {}          # idx -> 上次识别结果（未变的卡直接复用）
        self._card_retries = {}        # idx -> 当前界面内连续未命中重试次数
        self._miss_streak = 0          # 连续 detect_offer=False 帧数（防 1 帧闪烁）
        self._cooldown_until = 0.0
        self._last_hit_ts = 0.0        # 最近一次命中时间（决定是否加密抓帧）
        self._hwnd = None
        self._frames = 0
        self._hits = 0
        self._errors = []
        if save_debug:
            try:
                os.makedirs(OUT_DIR, exist_ok=True)
            except OSError:
                pass

    # ---------- 生命周期
    def start(self):
        if self._th and self._th.is_alive():
            return True
        self._stop.clear()
        self._th = threading.Thread(target=self._run, daemon=True, name="augment-ocr")
        self._th.start()
        return True

    def stop(self):
        self._stop.set()
        if self._th:
            self._th.join(timeout=3)

    def is_running(self):
        return bool(self._th and self._th.is_alive())

    def snapshot(self):
        with self._lock:
            return dict(self._last, frames=self._frames, hits=self._hits,
                        errors=self._errors[-3:])

    # ---------- 抓帧
    def _run(self):
        try:
            from windows_capture import WindowsCapture  # noqa: F401
        except Exception as e:
            self._set_state("no_wgc", "缺 windows-capture：%s" % e)
            _log("缺 windows-capture，OCR 线程退出")
            return

        _log("线程启动")
        while not self._stop.is_set():
            try:
                self._capture_session()
            except Exception as e:
                self._errors.append(repr(e))
                _log("会话异常: %r" % (e,))
                self._set_state("error", repr(e))
                self._stop.wait(2.0)
        _log("线程退出")

    def _capture_session(self):
        """开一个 WGC 会话，跑到窗口消失或停止。"""
        from windows_capture import WindowsCapture

        hwnd = find_game_hwnd()
        if not hwnd:
            self._set_state("no_game", "找不到游戏窗口")
            self._stop.wait(2.0)
            return
        self._hwnd = hwnd
        _log("会话开始 hwnd=%d" % hwnd)

        frame_slot = {"arr": None, "ts": 0.0, "n": 0}
        slot_lock = threading.Lock()
        closed = threading.Event()

        # 用最小间隔开（40ms，25fps）；需要省 CPU 时在循环里主动 sleep 拉长，
        # 但不能反过来 —— 开 250ms 就再也快不起来了。
        cap = WindowsCapture(cursor_capture=False, draw_border=False,
                             window_hwnd=hwnd, minimum_update_interval=CONFIRM_INTERVAL)

        @cap.event
        def on_frame_arrived(frame, cc):
            try:
                import numpy as np
                arr = np.array(frame.frame_buffer, copy=True)  # 必须 copy
                with slot_lock:
                    frame_slot["arr"] = arr
                    frame_slot["ts"] = time.time()
                    frame_slot["n"] += 1
            except Exception:
                pass

        @cap.event
        def on_closed():
            closed.set()

        try:
            ctl = cap.start_free_threaded()
        except Exception as e:
            self._errors.append(repr(e))
            self._set_state("start_failed", repr(e))
            self._stop.wait(2.0)
            return

        try:
            while not self._stop.is_set() and not closed.is_set():
                with slot_lock:
                    arr = frame_slot["arr"]
                    ts = frame_slot["ts"]
                    frame_slot["arr"] = None
                if arr is None:
                    self._stop.wait(0.03)
                    if closed.is_set():
                        break
                    continue
                self._frames += 1
                try:
                    self._process(arr)
                except Exception as e:
                    self._errors.append(repr(e))
                # 节拍：
                #   近 3 秒命中过（在选卡）→ 全速跑，不等
                #   平时 → 主动丢掉多余的帧，把处理频率压到 IDLE_INTERVAL
                # 这样既保证选卡时的响应，又不会在普通对局里白烧 CPU。
                if time.time() - self._last_hit_ts < CONFIRM_HOLD:
                    self._stop.wait(0.001)
                else:
                    self._stop.wait(IDLE_INTERVAL / 1000.0)
        finally:
            try:
                ctl.stop()
            except Exception:
                pass
            _log("会话结束")

    # ---------- 单帧处理
    def _process(self, arr):
        import numpy as np
        from PIL import Image

        ok, cards, info = detect_offer(arr)
        if not ok:
            self._miss_streak += 1
            if self._miss_streak >= 3:
                self._card_fps = None          # 界面连续消失 3 帧 → 清空并隐藏叠加层
                self._card_names = {}
                self._card_retries = {}
                self._stable_cboxes = None
                self._set_state("scanning", info.get("reason", ""))
            return
        self._miss_streak = 0

        # ---- 逐卡指纹：只重识别「真的换了」的卡
        try:
            import cv2
            g = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_BGR2GRAY)
        except Exception:
            g = None
        raw_cboxes = (card_boxes(arr.shape, cards) if cards
                      else fallback_card_boxes(arr.shape))
        # 同一分辨率与同卡数下锁定已识别槽位（至少 2 张命中后才锁定，避免入场动画首帧锁偏）
        cur_res = (int(arr.shape[1]), int(arr.shape[0]))
        prev_boxes = getattr(self, "_stable_cboxes", None)
        prev_names = dict(self._card_names or {})
        matched_cnt = sum(1 for v in prev_names.values() if v.get("matched"))
        if prev_boxes and getattr(self, "_stable_res", None) == cur_res and len(prev_boxes) == len(raw_cboxes):
            if matched_cnt >= 2:
                cboxes = prev_boxes
            else:
                stabilized = []
                for pb, nb in zip(prev_boxes, raw_cboxes):
                    if (abs(nb[0] - pb[0]) < 14 and abs(nb[1] - pb[1]) < 14
                            and abs(nb[2] - pb[2]) < 18 and abs(nb[3] - pb[3]) < 18):
                        stabilized.append(pb)
                    else:
                        stabilized.append(nb)
                cboxes = stabilized
        else:
            cboxes = raw_cboxes
        self._stable_cboxes = list(cboxes)
        self._stable_res = cur_res

        fps = card_fingerprints(g, cboxes) if g is not None else [None] * len(cboxes)
        changed, worst = changed_cards(fps, self._card_fps)
        if not changed:
            return

        now = time.time()
        if now < self._cooldown_until:
            return

        self._hits += 1
        rgb = arr[:, :, [2, 1, 0]] if arr.shape[2] == 4 else arr[:, :, ::-1]
        img = Image.fromarray(np.ascontiguousarray(rgb.astype(np.uint8)))

        results = []
        for i, cbox in enumerate(cboxes[:4]):
            if i not in changed and i in prev_names and prev_names[i].get("matched"):
                results.append(prev_names[i])
                continue
            try:
                res = recognize_card(img, cbox, self._ocr, self.hx, self._names, idx=i)
            except Exception as e:
                self._errors.append("ocr:%r" % (e,))
                cbx, cby, cbw, cbh = cbox
                res = {"idx": i, "raw": "", "lines": [], "tag": "", "cleaned": "",
                       "name": None, "matched": False, "forge": False,
                       "box": (cbx, cby, cbw, cbh), "cardBox": cbox}
            results.append(res)

        # 三张里 ≥2 张是锻造器 → 整个界面不是海克斯
        forge_n = sum(1 for r in results if r.get("forge"))
        if forge_n >= 2:
            self._set_state("scanning", "属性锻造器界面（不是海克斯）")
            self._card_fps = None
            self._card_names = {}
            self._card_retries = {}
            self._cooldown_until = time.time() + 1.0
            return

        # 未命中的非锻造器卡（如重随入场淡入中）：放空指纹并重试最多 6 帧，避免误锁死为「未识别」
        for r in results:
            idx = r["idx"]
            if r["matched"]:
                self._card_retries[idx] = 0
            elif not r.get("forge"):
                cnt = self._card_retries.get(idx, 0) + 1
                self._card_retries[idx] = cnt
                if cnt <= 6 and idx < len(fps):
                    fps[idx] = None

        self._card_fps = fps
        matched = sum(1 for r in results if r["matched"])
        if matched == 0:
            if all(self._card_retries.get(r["idx"], 0) >= 6 for r in results):
                self._cooldown_until = time.time() + COOLDOWN_AFTER_MISS
                self._card_retries = {}
                self._set_state("miss", "%d 卡均未识别" % len(results))
            else:
                self._last_hit_ts = time.time()  # 保持 40ms 快速复检
        else:
            self._last_hit_ts = time.time()
            self._set_state("hit", "识别 %d/%d（换卡 %d）" % (matched, len(results), len(changed)))

        if self.save_debug:
            try:
                fn = time.strftime("%H%M%S")
                img.save(os.path.join(OUT_DIR, "offer_%s.png" % fn))
            except Exception:
                pass

        with self._lock:
            self._last = {"ts": time.time(), "cards": results,
                          "state": self._last.get("state", ""),
                          "changed": sorted(changed),
                          "fpDiff": round(worst, 2)}
        self._card_names = {r["idx"]: r for r in results}
        if self.on_result:
            try:
                self.on_result(
                    results,
                    {
                        "cards": cards,
                        "cardBoxes": cboxes[:4],
                        "origin": client_origin(self._hwnd),
                        "size": (img.width, img.height),
                        "changed": sorted(changed),
                    },
                )
            except Exception:
                pass

    def _set_state(self, state, detail=""):
        with self._lock:
            self._last["state"] = state
            self._last["detail"] = detail
        if self.on_state:
            try:
                self.on_state({"state": state, "detail": detail})
            except Exception:
                pass


# ---------------------------------------------------------------- 自测
if __name__ == "__main__":
    import sys

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hexdata

    hx = hexdata.load()
    print("本地海克斯:", len(hx.augments))

    def on_result(cards, geo):
        print("\n=== 识别结果 ===")
        for c in cards:
            print("  card%d  raw=%-16r -> %-12r %s" %
                  (c["idx"], c["raw"], c["name"], "OK" if c["matched"] else "MISS"))

    def on_state(st):
        print("  [state] %s %s" % (st["state"], st.get("detail", "")))

    eng = AugmentOCR(hx, on_result=on_result, on_state=on_state, save_debug=True)
    eng.start()
    print("运行 60 秒，Ctrl+C 提前退出...")
    try:
        t0 = time.time()
        while time.time() - t0 < 60:
            time.sleep(1)
            s = eng.snapshot()
            if int(time.time() - t0) % 10 == 0:
                print("  frames=%d hits=%d state=%s" %
                      (s["frames"], s["hits"], s["state"]))
    except KeyboardInterrupt:
        pass
    eng.stop()
    print("结束:", eng.snapshot())
