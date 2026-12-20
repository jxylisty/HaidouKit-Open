#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
updater.py —— GitHub Release 新版本检查（轻量、非阻塞、零自动覆盖风险）
"""
import json
import os
import re
import time
import urllib.request

REPO = "jxylisty/HaidouKit-Open"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
APP_VERSION = "1.0.1"
DEFAULT_TTL = 12 * 3600
UA = {"User-Agent": f"HaidouKit-Open/{APP_VERSION}", "Accept": "application/vnd.github+json"}


def parse_version(tag):
    """把 'v1.2.3' / '1.2.3-beta' 等解析为可比较的整数元组。"""
    s = str(tag or "").strip()
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", s)
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def is_newer(remote_tag, local_version=APP_VERSION):
    return parse_version(remote_tag) > parse_version(local_version)


def _read_cache(cache_path):
    if not cache_path or not os.path.exists(cache_path):
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(cache_path, payload):
    if not cache_path:
        return
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        tmp = cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, cache_path)
    except Exception:
        try:
            os.remove(cache_path + ".tmp")
        except OSError:
            pass


def _fetch_latest_release(timeout=5):
    req = urllib.request.Request(API_URL, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_for_update(
    current_version=APP_VERSION,
    cache_path=None,
    force=False,
    ttl=DEFAULT_TTL,
    timeout=5,
    fetcher=None,
):
    """
    检查 GitHub Releases 是否有新版本。
    始终返回结构化 dict，不会因网络异常抛出错误。
    """
    now = time.time()
    if not force:
        cached = _read_cache(cache_path)
        if cached and (now - float(cached.get("checkedAt") or 0)) < ttl:
            latest_tag = str(cached.get("latestVersion") or "")
            return {
                "ok": True,
                "cached": True,
                "currentVersion": current_version,
                "latestVersion": latest_tag,
                "hasUpdate": is_newer(latest_tag, current_version) if latest_tag else False,
                "releaseUrl": cached.get("releaseUrl") or RELEASES_URL,
                "releaseName": cached.get("releaseName") or "",
                "notes": cached.get("notes") or "",
                "checkedAt": cached.get("checkedAt") or 0,
            }

    try:
        fn = fetcher or _fetch_latest_release
        raw = fn(timeout=timeout) if fetcher is None else fn()
        if not isinstance(raw, dict):
            raise ValueError("Invalid GitHub response")
        latest_tag = str(raw.get("tag_name") or "").strip()
        release_url = str(raw.get("html_url") or RELEASES_URL).strip()
        if not release_url.startswith("https://github.com/"):
            release_url = RELEASES_URL
        release_name = str(raw.get("name") or latest_tag).strip()
        notes = str(raw.get("body") or "").strip()
        if len(notes) > 1200:
            notes = notes[:1200].rstrip() + "…"
        result = {
            "ok": True,
            "cached": False,
            "currentVersion": current_version,
            "latestVersion": latest_tag,
            "hasUpdate": is_newer(latest_tag, current_version) if latest_tag else False,
            "releaseUrl": release_url,
            "releaseName": release_name,
            "notes": notes,
            "checkedAt": now,
        }
        _write_cache(cache_path, {
            "latestVersion": latest_tag,
            "releaseUrl": release_url,
            "releaseName": release_name,
            "notes": notes,
            "checkedAt": now,
        })
        return result
    except Exception as e:
        return {
            "ok": False,
            "currentVersion": current_version,
            "latestVersion": "",
            "hasUpdate": False,
            "releaseUrl": RELEASES_URL,
            "releaseName": "",
            "notes": "",
            "error": str(e),
        }
