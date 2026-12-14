#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
haidou_core.py —— 本地 LCU 客户端发现与轻量 HTTPS 通信层（纯开源本地版）
"""
import base64
import ctypes
import ctypes.wintypes as wt
import http.client
import json
import os
import re
import socket
import ssl
import threading
import time

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------------------------------------------------------------- LCU
SKIP_DIRS = {
    "$recycle.bin", "windows", "windows.old", "system volume information",
    "programdata", "users", "perflogs", "recovery", "temp", "tmp",
    "node_modules", ".git", "$windows.~bt", "$windows.~ws",
}

# 常见安装根目录（Tencent/WeGame/Riot 各家叫法）
INSTALL_ROOTS = [
    r"D:\WeGameApps", r"C:\WeGameApps", r"E:\WeGameApps", r"F:\WeGameApps",
    r"C:\Riot Games", r"D:\Riot Games", r"E:\Riot Games", r"F:\Riot Games",
    r"C:\Program Files\Riot Games", r"D:\Program Files\Riot Games",
    r"C:\Program Files\腾讯游戏", r"D:\Program Files\腾讯游戏",
    r"D:\Tencent", r"C:\Tencent", r"E:\Tencent",
    r"D:\Games", r"E:\Games", r"C:\Games",
]

# 各版本可能的中文/英文目录名片段
LC_SUBDIRS = [
    r"英雄联盟\LeagueClient",
    r"League of Legends\LeagueClient",
    r"League of Legends\Game",
    r"英雄联盟\Game",
]

_PAT_TOK = re.compile(r"--remoting-auth-token=([\w\-]+)")
_PAT_PORT = re.compile(r"--app-port=(\d+)")

_BAD_TOKENS = set()
_LCU_CACHE = {"t": 0.0, "val": None}
_LCU_TTL = 8.0
_LCU_NEG_TTL = 2.0


def _parse_log_dir(dirpath, verify=True):
    """扫一个目录下所有 LeagueClientUx*.log，返回第一个端口活着的 (port, token)。"""
    try:
        names = os.listdir(dirpath)
    except OSError:
        return None
    cands = []
    for n in names:
        if "LeagueClientUx.log" in n:
            p = os.path.join(dirpath, n)
            try:
                cands.append((os.path.getmtime(p), p))
            except OSError:
                pass

    found = []
    for _, path in sorted(cands, reverse=True)[:12]:
        try:
            with open(path, "rb") as fh:
                txt = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        m, p = _PAT_TOK.search(txt), _PAT_PORT.search(txt)
        if m and p:
            found.append((int(p.group(1)), m.group(1)))

    if not found:
        return None
    if not verify:
        return found[0]
    for port, tok in found:
        if _port_alive(port, tok):
            return port, tok
    return None


def _lcu_from_logs():
    """定向找 LeagueClientUx*.log —— 只扫已知安装目录，不遍历全盘。"""
    for root in INSTALL_ROOTS:
        if not os.path.isdir(root):
            continue
        for sub in LC_SUBDIRS:
            d = os.path.join(root, sub)
            if os.path.isdir(d):
                got = _parse_log_dir(d)
                if got:
                    return got

    for rc in (
        r"D:\WeGameApps\英雄联盟\Riot Client Data",
        r"C:\Riot Games\Riot Client\Config",
        r"C:\ProgramData\Riot Games\Riot Client\Config",
    ):
        if os.path.isdir(rc):
            for dp, dn, fn in os.walk(rc):
                for f in fn:
                    if f.endswith("lockfile"):
                        continue
                    if not f.endswith(".yaml") and "config" not in f.lower():
                        continue
                    try:
                        with open(os.path.join(dp, f), "rb") as fh:
                            t = fh.read().decode("utf-8", "replace")
                    except OSError:
                        continue
                    m = re.search(r"install[_ ]?dir(?:ectory)?\s*[:=]\s*(.+)", t, re.I)
                    if m:
                        d = m.group(1).strip().strip('"').replace("/", "\\")
                        for sub in ("", "LeagueClient"):
                            got = _parse_log_dir(os.path.join(d, sub))
                            if got:
                                return got

    for root in INSTALL_ROOTS:
        if not os.path.isdir(root):
            continue
        base_depth = root.rstrip("\\").count("\\")
        for dp, dn, fn in os.walk(root):
            if dp.count("\\") - base_depth >= 3:
                dn[:] = []
                continue
            dn[:] = [x for x in dn if x.lower() not in SKIP_DIRS]
            if any("LeagueClientUx.log" in f for f in fn):
                got = _parse_log_dir(dp)
                if got:
                    return got
    return None


def _port_alive(port, token, timeout=2.0):
    """快速验证 LCU 端口是否真的活着。"""
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            pass
    except OSError:
        return False
    d = lcu_get(port, token, "/lol-gameflow/v1/gameflow-phase", timeout=timeout)
    return d is not None


def _drop_stale_logs(token):
    if token:
        _BAD_TOKENS.add(token)


def invalidate_lcu_cache():
    """清空 LCU 端口缓存，供端口失效或手动重连时立即重扫。"""
    _LCU_CACHE["t"] = 0.0
    _LCU_CACHE["val"] = None


def find_lcu(force=False):
    """返回 (port, token)；失败返回 None。成功缓存 8 秒，未找到仅缓存 2 秒。"""
    now = time.time()
    ttl = _LCU_TTL if _LCU_CACHE["val"] is not None else _LCU_NEG_TTL
    if not force and now - _LCU_CACHE["t"] < ttl:
        return _LCU_CACHE["val"]
    val = _find_lcu_uncached()
    _LCU_CACHE["t"] = now
    _LCU_CACHE["val"] = val
    return val


def _lcu_process_running():
    return _windows_process_running("LeagueClientUx.exe") is not False


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * wt.MAX_PATH),
    ]


_k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.Process32FirstW.restype = _k32.Process32NextW.restype = wt.BOOL
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.CloseHandle.restype = wt.BOOL


def _windows_process_running(executable):
    """通过系统进程快照查找可执行文件，枚举失败时返回 None。"""
    snapshot = _k32.CreateToolhelp32Snapshot(0x00000002, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        return None
    try:
        entry = _PROCESSENTRY32W(dwSize=ctypes.sizeof(_PROCESSENTRY32W))
        target = executable.casefold()
        found = _k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while found:
            if entry.szExeFile.casefold() == target:
                return True
            found = _k32.Process32NextW(snapshot, ctypes.byref(entry))
        return False if ctypes.get_last_error() == 18 else None
    finally:
        _k32.CloseHandle(snapshot)


def _find_lcu_uncached():
    """返回 (port, token)；失败返回 None。"""
    if not _lcu_process_running():
        return None

    for lf in (
        r"D:\WeGameApps\英雄联盟\LeagueClient\lockfile",
        r"C:\Riot Games\League of Legends\lockfile",
        r"E:\Riot Games\League of Legends\lockfile",
    ):
        try:
            if os.path.getsize(lf) < 20:
                continue
            with open(lf, "rb") as fh:
                parts = fh.read().decode("utf-8", "replace").strip().split(":")
            if len(parts) >= 5 and _port_alive(int(parts[2]), parts[3]):
                return int(parts[2]), parts[3]
        except OSError:
            pass

    got = _lcu_from_logs()
    if got and got[1] in _BAD_TOKENS:
        got = None
    return got


_LCU_SSL_CTX = ssl.create_default_context()
_LCU_SSL_CTX.check_hostname = False
_LCU_SSL_CTX.verify_mode = ssl.CERT_NONE
_LCU_TLS = threading.local()


def _lcu_conn(port, timeout):
    conns = getattr(_LCU_TLS, "conns", None)
    if conns is None:
        conns = {}
        _LCU_TLS.conns = conns
    conn = conns.get(port)
    if conn is None:
        conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=timeout, context=_LCU_SSL_CTX)
        conns[port] = conn
    else:
        conn.timeout = timeout
        if conn.sock is not None:
            try:
                conn.sock.settimeout(timeout)
            except OSError:
                pass
    return conn


def lcu_get(port, token, path, timeout=8):
    headers = {
        "Authorization": "Basic " + base64.b64encode(("riot:" + token).encode()).decode(),
        "Accept": "application/json",
        "Connection": "keep-alive",
    }
    conns = getattr(_LCU_TLS, "conns", None)
    for attempt in range(2):
        conn = _lcu_conn(port, timeout)
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            body = resp.read()
            if resp.status >= 400:
                return None
            return json.loads(body)
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            if conns is not None:
                conns.pop(port, None)
            if attempt == 0:
                continue
            return None


def lcu_alive(port=None, token=None):
    if port is None:
        got = find_lcu()
        if not got:
            return None
        port, token = got
    me = lcu_get(port, token, "/lol-summoner/v1/current-summoner")
    if not isinstance(me, dict):
        return None
    me["_port"] = port
    me["_token"] = token
    return me


def lcu_self():
    me = lcu_alive()
    if not me:
        return None
    return {
        "puuid": me.get("puuid"),
        "name": me.get("gameName") or me.get("displayName"),
        "tagLine": me.get("tagLine"),
        "level": me.get("summonerLevel"),
        "icon": me.get("profileIconId"),
        "port": me["_port"],
    }


def lcu_lobby():
    """当前对局全员 puuid。"""
    got = find_lcu()
    if not got:
        return None
    port, token = got
    phase = lcu_get(port, token, "/lol-gameflow/v1/gameflow-phase")
    cs = lcu_get(port, token, "/lol-champ-select/v1/session")
    if isinstance(cs, dict):
        ids = []
        for k in ("myTeam", "theirTeam"):
            for p in (cs.get(k) or []):
                pu = p.get("puuid")
                if pu:
                    ids.append(pu)
        if ids:
            return {"phase": "ChampSelect", "puuids": ids}
    gf = lcu_get(port, token, "/lol-gameflow/v1/session")
    if isinstance(gf, dict):
        gd = gf.get("gameData") or {}
        for key in ("playerChampionSelections", "teamOne", "teamTwo"):
            arr = gd.get(key) or []
            ids = [p.get("puuid") for p in arr if isinstance(p, dict) and p.get("puuid")]
            if ids:
                return {"phase": gf.get("phase") or phase, "puuids": ids}
    lob = lcu_get(port, token, "/lol-lobby/v2/lobby/members")
    if isinstance(lob, list):
        ids = [p.get("puuid") for p in lob if isinstance(p, dict) and p.get("puuid")]
        if ids:
            return {"phase": "Lobby", "puuids": ids}
    return {"phase": phase if isinstance(phase, str) else "None", "puuids": []}


def lcu_recent_puuids(limit_games=20):
    """最近 N 局的全部参与者 puuid，按出现次数排序。"""
    got = find_lcu()
    if not got:
        return None
    port, token = got
    lst = lcu_get(
        port,
        token,
        "/lol-match-history/v1/products/lol/current-summoner/matches?begIndex=0&endIndex=%d" % (limit_games - 1),
        timeout=20,
    )
    if not isinstance(lst, dict):
        return None
    games = (lst.get("games") or {}).get("games") or []
    me = lcu_self()
    me_puuid = me["puuid"] if me else None
    seen, order = {}, []
    for g in games:
        gid = g.get("gameId")
        if not gid:
            continue
        d = lcu_get(port, token, "/lol-match-history/v1/games/%s" % gid, timeout=20)
        if not isinstance(d, dict):
            continue
        stats_by_pid = {}
        for p in (d.get("participants") or []):
            pid = p.get("participantId")
            if pid is not None:
                stats_by_pid[pid] = p.get("stats") or {}
        for ident in (d.get("participantIdentities") or []):
            pl = ident.get("player") or {}
            pu = pl.get("puuid")
            if not pu:
                continue
            if pu not in seen:
                seen[pu] = {"puuid": pu, "name": None, "games": 0, "isMe": pu == me_puuid, "win": 0}
                order.append(pu)
            seen[pu]["games"] += 1
            nm = pl.get("gameName") or pl.get("summonerName")
            tl = pl.get("tagLine")
            if nm and not seen[pu]["name"]:
                seen[pu]["name"] = ("%s#%s" % (nm, tl)) if tl else nm
            st = stats_by_pid.get(ident.get("participantId")) or {}
            if st.get("win"):
                seen[pu]["win"] += 1
    rows = [seen[p] for p in order]
    rows.sort(key=lambda x: (-x["games"], x["isMe"]))
    return rows
