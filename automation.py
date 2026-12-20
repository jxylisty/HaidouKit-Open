#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""automation.py —— 对局自动化引擎（只走 LCU 本地 REST）

六项能力（全部默认关闭，用户在「自动化」页签显式开启）：

    自动接受对局    /lol-matchmaking/v1/ready-check/accept
    自动点赞        /lol-honor-v2/v1/ballot + /lol-honor/v1/honor
    自动回到房间    /lol-lobby/v2/play-again
    自动重连        /lol-gameflow/v1/reconnect
    备战席自动换英雄 /lol-champ-select/v1/session/bench/swap/{championId}
    自动处理交换     /lol-champ-select/v1/session/champion-swaps/{id}/accept

边界
----
- 只访问 127.0.0.1 的 LCU 端口，不注入游戏进程、不读内存、不改客户端文件。
- 无客户端时线程空转（1 秒一次进程探测走 core.find_lcu 的 8 秒缓存），
  关掉总开关立即停线程，不占启动时间。
- 引擎线程绝不碰 tkinter；UI 通过 snapshot() 只读轮询。

配置：automation.json（与本文件同目录）
"""
import base64
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.request

import haidou_core as core
import paths

HERE = paths.APP_ROOT
CONF = os.path.join(HERE, "automation.json")

POLL = 0.7               # LCU 轮询间隔（秒）
END_PHASES = ("WaitingForStats", "PreEndOfGame", "EndOfGame")
RECONNECT_END_PHASES = END_PHASES + ("TerminatedInError",)

PHASE_CN = {
    "None": "空闲",
    "Lobby": "房间中",
    "Matchmaking": "匹配中",
    "ReadyCheck": "确认对局",
    "ChampSelect": "选人中",
    "GameStart": "启动游戏",
    "InProgress": "对局中",
    "Reconnect": "重连中",
    "WaitingForStats": "结算中",
    "PreEndOfGame": "结算中",
    "EndOfGame": "结算中",
    "TerminatedInError": "异常结束",
}

DEFAULTS = {
    "enabled": False,          # 总开关
    "auto_accept": True,
    "auto_honor": True,
    "auto_play_again": False,
    "auto_reconnect": True,
    # 选人相关默认关闭：涉及英雄选择/交换/符文技能/播报，由用户自主开启
    "bench_swap": False,
    "auto_trade": False,
    "bench_priority": [],      # championId 列表，越靠前越优先，最多 20
    "accept_delay": 0.0,       # 匹配确认延迟（秒，0~8）
    "again_delay": 3.0,        # 结算回房延迟（秒，0~12）
    "bench_delay": 1.2,        # 进选人后备战席开始抓取延迟（秒，0~8）
    "auto_runes": False,       # 锁定英雄后自动套用推荐符文
    "auto_spells": False,      # 锁定英雄后自动套用推荐技能
    "flash_pos": "auto",       # auto | D | F
    "auto_item_set": False,    # 锁定英雄后自动写入局内推荐出装方案
    "auto_random_skin": False, # 锁定英雄后自动随机已拥有皮肤/炫彩
    "skin_random_mode": "chroma_first",  # chroma_first | all_owned | chroma_only
    "auto_chat_brief": False,  # 进选人后自动发送一次播报模板到队伍聊天室
}

BOOL_KEYS = ("enabled", "auto_accept", "auto_honor", "auto_play_again",
             "auto_reconnect", "bench_swap", "auto_trade",
             "auto_runes", "auto_spells", "auto_item_set", "auto_random_skin",
             "auto_chat_brief")
FLOAT_BOUNDS = {
    "accept_delay": (0.0, 8.0),
    "again_delay": (0.0, 12.0),
    "bench_delay": (0.0, 8.0),
}
CHOICE_VALUES = {
    "flash_pos": ("auto", "D", "F"),
    "skin_random_mode": ("chroma_first", "all_owned", "chroma_only"),
}


def _sanitize_val(key, value):
    if key in BOOL_KEYS:
        return bool(value)
    if key in FLOAT_BOUNDS:
        lo, hi = FLOAT_BOUNDS[key]
        try:
            v = float(value)
        except (TypeError, ValueError):
            return DEFAULTS[key]
        return round(max(lo, min(hi, v)), 1)
    if key in CHOICE_VALUES:
        s = str(value or "").strip()
        for opt in CHOICE_VALUES[key]:
            if s.lower() == opt.lower():
                return opt
        return DEFAULTS[key]
    return value


# ------------------------------------------------------------------ 配置
def _load_cfg():
    cfg = dict(DEFAULTS)
    try:
        with open(CONF, "r", encoding="utf-8") as f:
            got = json.load(f)
        if isinstance(got, dict):
            for k in list(BOOL_KEYS) + list(FLOAT_BOUNDS) + list(CHOICE_VALUES):
                if k in got:
                    cfg[k] = _sanitize_val(k, got[k])
            pr = got.get("bench_priority")
            if isinstance(pr, list):
                out = []
                for x in pr:
                    try:
                        cid = int(x)
                    except (TypeError, ValueError):
                        continue
                    if 1 <= cid <= 999 and cid not in out:
                        out.append(cid)
                cfg["bench_priority"] = out[:20]
    except Exception:
        pass
    return cfg


def _save_cfg(cfg):
    try:
        with open(CONF, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ------------------------------------------------------------------ HTTP
def _req(port, token, path, method="GET", body=None, timeout=3.5):
    """返回 (ok, data, code)。

    data：成功时是 JSON（可能为 None），失败时是错误文本。
    """
    url = "https://127.0.0.1:%d%s" % (int(port), path)
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    elif method in ("POST", "PUT", "PATCH", "DELETE"):
        data = b""
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization",
                   "Basic " + base64.b64encode(("riot:" + token).encode()).decode())
    req.add_header("Accept", "application/json")
    req.add_header("Content-Type", "application/json")
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read()
            if not raw:
                return True, None, r.status
            try:
                return True, json.loads(raw), r.status
            except Exception:
                return True, None, r.status
    except urllib.error.HTTPError as e:
        try:
            detail = e.read()[:200].decode("utf-8", "replace")
        except Exception:
            detail = ""
        return False, detail, e.code
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e), 0


class Automation:
    """一个后台线程 + 一把锁。UI 只调公开方法。"""

    def __init__(self):
        self._lock = threading.RLock()
        self.cfg = _load_cfg()
        self._stop = threading.Event()
        self._thread = None
        self.app = None            # 主窗口，用于查英雄名（可选）

        self._client = False
        self._phase = ""
        self._phase_ts = 0.0
        self._last = "未启动"
        self._error = ""
        self._logs = []
        self._counts = {"accept": 0, "honor": 0, "again": 0,
                        "reconnect": 0, "bench": 0, "trade": 0}

        self._fail_streak = 0
        self._accept_ts = 0.0
        self._cs_ts = 0.0
        self._cs_applied_cid = 0
        self._cs_chat_sent = False
        self._bench_try = {}       # championId -> 上次尝试时间
        self._trade_tried = set()  # (tradeId) 已尝试
        self._end_ts = None
        self._honor_gid = None
        self._honor_at = 0.0
        self._again_tries = 0
        self._again_last = 0.0
        self._reconnect_ts = 0.0
        self._reconnect_game_ended = False
        self._reconnect_attempted = False

    # ---------------------------------------------------------- 生命周期
    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="automation",
                                            daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        th = self._thread
        if th and th.is_alive():
            th.join(timeout=2.5)
        with self._lock:
            self._client = False
            self._phase = ""
            self._last = "已停止"

    def restart_if_enabled(self):
        if self.cfg.get("enabled"):
            self.start()

    # ---------------------------------------------------------- 对外接口
    def update(self, key, value):
        """改一项配置并落盘；enabled 会连带启停线程。"""
        with self._lock:
            if key not in DEFAULTS:
                return
            if key == "bench_priority":
                out = []
                for x in value or []:
                    try:
                        cid = int(x)
                    except (TypeError, ValueError):
                        continue
                    if 1 <= cid <= 999 and cid not in out:
                        out.append(cid)
                self.cfg[key] = out[:20]
            elif key in BOOL_KEYS or key in FLOAT_BOUNDS or key in CHOICE_VALUES:
                self.cfg[key] = _sanitize_val(key, value)
            else:
                self.cfg[key] = value
            snap = dict(self.cfg)
        _save_cfg(snap)
        if key == "enabled":
            if snap["enabled"]:
                self.start()
            else:
                self.stop()

    def snapshot(self):
        with self._lock:
            return {
                "enabled": bool(self.cfg.get("enabled")),
                "running": bool(self._thread and self._thread.is_alive()),
                "client": self._client,
                "phase": self._phase,
                "phase_cn": PHASE_CN.get(self._phase, self._phase or "空闲"),
                "last": self._last,
                "error": self._error,
                "counts": dict(self._counts),
                "log": list(self._logs[-8:]),
            }

    def status_text(self):
        """给悬浮窗/顶栏的一行短状态。"""
        s = self.snapshot()
        if not s["enabled"]:
            return "自动化：关"
        if not s["client"]:
            return "自动化：等待客户端"
        c = s["counts"]
        bits = []
        if c["accept"]:
            bits.append("接受%d" % c["accept"])
        if c["bench"]:
            bits.append("换%d" % c["bench"])
        if c["trade"]:
            bits.append("交换%d" % c["trade"])
        tail = (" · " + " ".join(bits)) if bits else ""
        return "自动化：%s%s" % (s["phase_cn"], tail)

    # ---------------------------------------------------------- 内部工具
    def _log_locked(self, text, kind="dim"):
        """调用方必须已持锁。"""
        stamp = time.strftime("%H:%M:%S")
        self._logs.append({"t": stamp, "text": text, "kind": kind})
        if len(self._logs) > 60:
            del self._logs[:-60]
        self._last = text
        if kind == "bad":
            self._error = text

    def _log(self, text, kind="dim"):
        with self._lock:
            self._log_locked(text, kind)

    def _bump(self, key):
        with self._lock:
            self._counts[key] = self._counts.get(key, 0) + 1

    # ---------------------------------------------------------- 主循环
    def _run(self):
        self._log("自动化引擎已启动，等待客户端")
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as e:
                self._log("引擎异常：%s: %s" % (type(e).__name__, e), "bad")
            self._stop.wait(POLL)
        self._log("自动化引擎已停止")

    def _tick(self):
        got = core.find_lcu()
        if not got:
            self._set_offline()
            return
        port, token = got
        ok, phase, _ = _req(port, token, "/lol-gameflow/v1/gameflow-phase",
                            timeout=3.0)
        if not ok or not isinstance(phase, str):
            self._fail_streak += 1
            if self._fail_streak >= 5:
                # token/端口可能过期，强制重新扫一次
                core.find_lcu(force=True)
                self._fail_streak = 0
            self._set_offline()
            return

        self._fail_streak = 0
        self._on_phase(phase)

        if phase == "ReadyCheck":
            self._do_accept(port, token)
        elif phase == "ChampSelect":
            self._do_champ_select(port, token)
        elif phase == "Reconnect":
            self._do_reconnect(port, token)
        elif phase in END_PHASES:
            self._do_end_game(port, token, phase)

    def _set_offline(self):
        with self._lock:
            if self._client:
                self._phase = ""
            self._client = False
            if self._last != "已停止":
                self._last = "客户端未连接"
            self._accept_ts = 0.0
            self._end_ts = None
            self._phase_ts = 0.0

    def _on_phase(self, phase):
        with self._lock:
            if not self._client:
                self._client = True
            old = self._phase
            if phase == old:
                return
            self._phase = phase
            self._phase_ts = time.time()
            self._log_locked("阶段 → %s（%s）"
                             % (PHASE_CN.get(phase, phase), phase))
            if phase != "ReadyCheck":
                self._accept_ts = 0.0
            if phase == "ChampSelect":
                self._cs_ts = time.time()
                self._cs_applied_cid = 0
                self._cs_chat_sent = False
                self._bench_try.clear()
                self._trade_tried.clear()
            if phase in END_PHASES:
                if self._end_ts is None:
                    self._end_ts = time.time()
                    self._again_tries = 0
                    self._again_last = 0.0
            else:
                self._end_ts = None
                self._honor_gid = None
            if phase in RECONNECT_END_PHASES:
                self._reconnect_game_ended = True
            elif phase in ("ChampSelect", "GameStart", "InProgress"):
                self._reconnect_game_ended = False
                self._reconnect_attempted = False
            if phase == "Reconnect":
                # 掉线后先等 8 秒，避免和客户端自身的重连逻辑打架
                self._reconnect_ts = time.monotonic() + 8.0
                if self.cfg.get("auto_reconnect") and self._reconnect_game_ended:
                    self._log_locked("本局已进入结算，跳过自动重连")

    # ---------------------------------------------------------- 1. 接受
    def _do_accept(self, port, token):
        if not self.cfg.get("auto_accept"):
            return
        delay = float(self.cfg.get("accept_delay") or 0.0)
        now = time.time()
        if delay > 0 and self._phase_ts and (now - self._phase_ts) < delay:
            return
        with self._lock:
            if now - self._accept_ts < 2.5:
                return
            self._accept_ts = now

        ok, rc, _ = _req(port, token, "/lol-matchmaking/v1/ready-check",
                         timeout=2.5)
        if isinstance(rc, dict) and rc.get("playerResponse") in (
                "Accepted", "Declined", "InProgress"):
            return

        ok, data, code = _req(port, token,
                              "/lol-matchmaking/v1/ready-check/accept", "POST")
        if ok:
            self._bump("accept")
            self._log("已自动接受对局", "ok")
        else:
            self._log("自动接受失败（HTTP %s）" % code, "bad")

    # ---------------------------------------------------------- 2/3. 选人
    def _do_champ_select(self, port, token):
        ok, cs, _ = _req(port, token, "/lol-champ-select/v1/session",
                         timeout=3.0)
        if not ok or not isinstance(cs, dict):
            return

        my_cell = cs.get("localPlayerCellId")
        my_team = cs.get("myTeam") or []
        my_champ = None
        by_cell = {}
        for p in my_team:
            if not isinstance(p, dict):
                continue
            cell = p.get("cellId")
            by_cell[cell] = p
            if cell == my_cell:
                my_champ = p.get("championId") or 0

        priority = list(self.cfg.get("bench_priority") or [])
        bench_delay = float(self.cfg.get("bench_delay") or 1.2)

        with self._lock:
            cs_elapsed = time.time() - self._cs_ts
        if cs_elapsed >= bench_delay:
            if self.cfg.get("bench_swap") and priority:
                self._do_bench_swap(port, token, cs, my_champ, priority)
            if self.cfg.get("auto_trade") and priority:
                self._do_trades(port, token, cs, by_cell, my_champ, priority)

        # 自动应用符文/召唤师技能/局内出装/随机换肤（每次己方英雄确定或变更时只执行一次）
        if my_champ and my_champ != self._cs_applied_cid and (
            self.cfg.get("auto_runes")
            or self.cfg.get("auto_spells")
            or self.cfg.get("auto_item_set")
            or self.cfg.get("auto_random_skin")
        ):
            self._cs_applied_cid = my_champ
            try:
                import lcu_tools
                mid = 12
                qid = 0
                try:
                    gf = _req(port, token, "/lol-gameflow/v1/session", timeout=2.5)
                    if gf[0] and isinstance(gf[1], dict):
                        qobj = (gf[1].get("gameData") or {}).get("queue") or {}
                        mid = int(qobj.get("mapId") or 12)
                        qid = int(qobj.get("id") or 0)
                except Exception:
                    mid = 12
                hname = self._hero_name(my_champ)
                # 海克斯大乱斗(2400) / 斗魂竞技场(1700) 无符文页，跳过自动符文
                if self.cfg.get("auto_runes") and qid not in (2400, 1700):
                    res_r = lcu_tools.apply_recommended_runes(core, my_champ, map_id=mid, hero_name=hname)
                    if res_r.get("ok"):
                        self._log("自动套用推荐符文 → %s" % hname, "ok")
                if self.cfg.get("auto_spells"):
                    res_s = lcu_tools.apply_recommended_spells(
                        core, champion_id=my_champ, map_id=mid,
                        flash_pos=self.cfg.get("flash_pos", "auto"),
                    )
                    if res_s.get("ok"):
                        self._log("自动设置技能 → %s/%s" % (res_s.get("spell1Name"), res_s.get("spell2Name")), "ok")
                if self.cfg.get("auto_item_set"):
                    app = getattr(self, "app", None)
                    hx = None
                    if app is not None:
                        if hasattr(app, "_ensure_hx"):
                            hx = app._ensure_hx()
                        else:
                            hx = getattr(app, "hx", None)
                    bb = hx.build(my_champ) if hx else None
                    if bb:
                        res_i = lcu_tools.apply_recommended_item_set(
                            core, my_champ, bb, hero_name=hname, map_id=mid
                        )
                        if res_i.get("ok"):
                            self._log("自动写入局内出装 → %s" % hname, "ok")
                if self.cfg.get("auto_random_skin"):
                    res_sk = lcu_tools.randomize_champ_select_skin(
                        core, mode=self.cfg.get("skin_random_mode", "chroma_first")
                    )
                    if res_sk.get("ok"):
                        self._log("自动随机换肤 → %s" % (res_sk.get("skinName") or hname), "ok")
            except Exception:
                pass

        # 进选人聊天室自动播报（每局只自动触发一次）
        if self.cfg.get("auto_chat_brief") and not self._cs_chat_sent and cs_elapsed >= 2.8:
            app = getattr(self, "app", None)
            if app and hasattr(app, "auto_broadcast_champ_select"):
                try:
                    sent = app.auto_broadcast_champ_select()
                    if sent:
                        self._cs_chat_sent = True
                        self._log("已自动发送选人战绩播报", "ok")
                except Exception:
                    pass

    def _do_bench_swap(self, port, token, cs, my_champ, priority):
        bench = cs.get("benchChampions") or []
        bench_ids = []
        for b in bench:
            if isinstance(b, dict) and b.get("championId"):
                bench_ids.append(int(b["championId"]))
        if not bench_ids:
            return

        cur_idx = priority.index(my_champ) if my_champ in priority else 999
        target = None
        target_idx = 999
        for cid in bench_ids:
            if cid not in priority:
                continue
            i = priority.index(cid)
            if i < target_idx:
                target, target_idx = cid, i
        if target is None or target_idx >= cur_idx:
            return

        now = time.time()
        with self._lock:
            last = self._bench_try.get(target, 0.0)
            if now - last < 2.0:
                return
            self._bench_try[target] = now

        ok, data, code = _req(
            port, token,
            "/lol-champ-select/v1/session/bench/swap/%d" % target, "POST")
        if ok:
            self._bump("bench")
            self._log("备战席换英雄 → %s" % self._hero_name(target), "ok")
        else:
            self._log("备战席换英雄失败（HTTP %s）" % code, "bad")

    def _do_trades(self, port, token, cs, by_cell, my_champ, priority):
        trades = cs.get("trades") or []
        cur_idx = priority.index(my_champ) if my_champ in priority else 999
        for t in trades:
            if not isinstance(t, dict):
                continue
            if t.get("state") != "RECEIVED":
                continue
            tid = t.get("id")
            if tid is None:
                continue
            with self._lock:
                if tid in self._trade_tried:
                    continue
            other = by_cell.get(t.get("cellId")) or {}
            offered = other.get("championId") or 0
            if offered not in priority:
                continue
            if priority.index(offered) >= cur_idx:
                continue

            with self._lock:
                self._trade_tried.add(tid)
            ok, data, code = _req(
                port, token,
                "/lol-champ-select/v1/session/champion-swaps/%d/accept" % tid,
                "POST")
            if ok:
                self._bump("trade")
                self._log("自动接受交换 → %s" % self._hero_name(offered), "ok")
            else:
                self._log("接受交换失败（HTTP %s）" % code, "bad")

    def _hero_name(self, cid):
        try:
            app = getattr(self, "app", None)
            hx = getattr(app, "hx", None) if app else None
            if hx:
                b = hx.build(cid)
                if b and b.get("heroName"):
                    return b["heroName"]
        except Exception:
            pass
        return "#%s" % cid

    # ---------------------------------------------------------- 4. 重连
    def _do_reconnect(self, port, token):
        if not self.cfg.get("auto_reconnect"):
            return
        now = time.monotonic()
        with self._lock:
            if self._reconnect_game_ended or self._reconnect_attempted or now < self._reconnect_ts:
                return
            self._reconnect_ts = now + 10.0

        ok, session, _ = _req(port, token, "/lol-gameflow/v1/session", timeout=2.0)
        if not ok or not isinstance(session, dict):
            return
        phase = session.get("phase")
        if phase in RECONNECT_END_PHASES:
            self._reconnect_game_ended = True
        if phase != "Reconnect":
            return
        game = session.get("gameData")
        gid = str(game.get("gameId") or "") if isinstance(game, dict) else ""
        if not gid.isdecimal() or not gid.lstrip("0"):
            return

        ok, stats, code = _req(port, token, "/lol-end-of-game/v1/eog-stats-block", timeout=2.0)
        if not ok and code != 404:
            return
        if isinstance(stats, dict) and str(stats.get("gameId") or "") == gid:
            self._reconnect_game_ended = True
            self._log("本局已有结算记录，跳过自动重连")
            return

        # 结算查询期间阶段或开关也可能变化，发送前再确认。
        ok, phase, _ = _req(port, token, "/lol-gameflow/v1/gameflow-phase", timeout=2.0)
        if ok and phase in RECONNECT_END_PHASES:
            self._reconnect_game_ended = True
        if not ok or phase != "Reconnect" or self._stop.is_set() or not self.cfg.get("auto_reconnect"):
            return

        self._reconnect_attempted = True
        ok, _, code = _req(port, token, "/lol-gameflow/v1/reconnect", "POST")
        if ok:
            self._bump("reconnect")
            self._log("已自动尝试重连", "ok")
        else:
            self._log("自动重连失败（HTTP %s）" % code, "bad")

    # ---------------------------------------------------------- 5/6. 结算
    def _do_end_game(self, port, token, phase):
        ballot = None
        honor_done = False
        if self.cfg.get("auto_honor"):
            ballot, honor_done = self._do_honor(port, token)

        if not self.cfg.get("auto_play_again"):
            return
        with self._lock:
            end_ts = self._end_ts or time.time()
        now = time.time()
        # 有可点赞的 ballot 时先让点赞走完，否则 play-again 会把点赞面板顶掉
        if self.cfg.get("auto_honor") and ballot and not honor_done:
            return
        wait = max(1.2 if honor_done else 3.0, float(self.cfg.get("again_delay") or 0.0))
        if now - end_ts < wait:
            return
        if phase == "WaitingForStats" and not honor_done and not ballot:
            # 结算数据可能还没准备好，最多等 10 秒再回房
            if now - end_ts < 10.0:
                return

        with self._lock:
            if self._again_tries >= 6:
                return
            if now - self._again_last < 2.5:
                return
            self._again_last = now
            self._again_tries += 1
        ok, data, code = _req(port, token, "/lol-lobby/v2/play-again", "POST")
        if ok:
            self._bump("again")
            self._log("已自动回到房间", "ok")
        elif code not in (0, 404, 405):
            self._log("自动回房失败（HTTP %s），稍后重试" % code, "bad")

    def _do_honor(self, port, token):
        """返回 (ballot, done)。done=True 表示这局已经处理过或没有票。"""
        ok, ballot, _ = _req(port, token, "/lol-honor-v2/v1/ballot/",
                             timeout=3.0)
        if not ok:
            # 有些客户端版本不认尾斜杠
            ok, ballot, _ = _req(port, token, "/lol-honor-v2/v1/ballot",
                                 timeout=3.0)
        if not ok or not isinstance(ballot, dict):
            return None, False
        gid = ballot.get("gameId")
        if not gid:
            return ballot, False
        with self._lock:
            if self._honor_gid == gid:
                return ballot, True
            # ballot 每 1.5 秒最多读一次，避免每轮都打接口
            if time.time() - self._honor_at < 1.5:
                return ballot, False
            self._honor_at = time.time()

        votes = int(((ballot.get("votePool") or {}).get("votes")) or 0)
        honored = {h.get("recipientPuuid")
                   for h in (ballot.get("honoredPlayers") or [])
                   if isinstance(h, dict)}

        def pick(arr):
            out = []
            for p in arr or []:
                if not isinstance(p, dict):
                    continue
                if p.get("botPlayer") or not p.get("puuid"):
                    continue
                if p["puuid"] in honored:
                    continue
                out.append(p)
            return out

        allies = pick(ballot.get("eligibleAllies"))
        opps = pick(ballot.get("eligibleOpponents"))
        cands = allies[:votes]
        if len(cands) < votes:
            cands += opps[:votes - len(cands)]

        if not cands:
            with self._lock:
                self._honor_gid = gid
            return ballot, True

        n_ok = 0
        for p in cands:
            ok2, data2, code2 = _req(
                port, token, "/lol-honor/v1/honor", "POST",
                body={"honorType": "HEART", "recipientPuuid": p["puuid"]})
            if not ok2:
                # 新客户端可能只认 v2
                ok2, data2, code2 = _req(
                    port, token, "/lol-honor-v2/v1/honor-player/", "POST",
                    body={"gameId": gid, "honorCategory": "HEART",
                          "summonerId": p.get("summonerId"),
                          "puuid": p["puuid"]})
            if ok2:
                n_ok += 1

        if n_ok:
            _req(port, token, "/lol-honor/v1/ballot", "POST")
            self._bump("honor")
            with self._lock:
                self._honor_gid = gid
            self._log("已自动点赞 %d 人" % n_ok, "ok")
            return ballot, True

        self._log("自动点赞未成功（接口不兼容或票已用完）", "bad")
        with self._lock:
            self._honor_gid = gid
        return ballot, True
