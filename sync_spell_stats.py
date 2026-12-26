#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_spell_stats.py —— 开源召唤师技能胜率同步脚本（OP.GG 公开统计）

从 OP.GG 公开接口拉取大乱斗（ARAM）与召唤师峡谷（SR 各分路）的英雄胜率及
召唤师技能组合胜率/选取率，原子写入 data/hero_spell_stats.json。

用法：
    python sync_spell_stats.py
    python sync_spell_stats.py --aram-only --limit 10
"""
import argparse
import gzip
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    import paths as _paths
except ImportError:
    _paths = None

HERE = _paths.APP_ROOT if _paths is not None else os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = (
    os.path.join(_paths.DATA_DIR, "hero_spell_stats.json")
    if _paths is not None
    else os.path.join(HERE, "data", "hero_spell_stats.json")
)

OPGG_BASE = "https://lol-api-champion.op.gg/api/global/champions"
_UA = "HaidouKit/5"


def _fetch_json(url, timeout=10, retries=2):
    last_err = None
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": _UA,
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(0.5 * (attempt + 1))
                continue
            return None
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(0.4 * (attempt + 1))
                continue
            return None
    if last_err:
        return None
    return None


def _norm_spells(raw_spells):
    out = []
    for row in (raw_spells or []):
        if not isinstance(row, dict):
            continue
        ids = [int(x) for x in (row.get("ids") or []) if str(x).isdigit()]
        if len(ids) < 2:
            continue
        play = int(row.get("play") or 0)
        win = int(row.get("win") or 0)
        if play <= 0 or win < 0 or win > play:
            continue
        pr = row.get("pick_rate")
        try:
            pr_val = round(float(pr), 4) if pr is not None else 0.0
        except (TypeError, ValueError):
            pr_val = 0.0
        out.append({
            "ids": ids[:2],
            "win": win,
            "play": play,
            "winRate": round(win / play, 4),
            "pickRate": pr_val,
        })
    out.sort(key=lambda x: (-x["pickRate"], -x["play"]))
    return out[:8]


def _extract_summary_stats(data):
    summary = (data or {}).get("summary") if isinstance(data, dict) else {}
    avg = (summary or {}).get("average_stats") or {}
    wr = avg.get("win_rate")
    try:
        wr_val = round(float(wr), 4) if wr is not None else None
    except (TypeError, ValueError):
        wr_val = None
    return {
        "winRate": wr_val,
        "tier": avg.get("tier"),
        "play": int(avg.get("play") or 0),
    }


def _fetch_aram_hero(cid):
    resp = _fetch_json(f"{OPGG_BASE}/aram/{cid}/none")
    if not isinstance(resp, dict):
        return cid, None, None
    data = resp.get("data")
    if not isinstance(data, dict):
        return cid, None, None
    ver = ((resp.get("meta") or {}).get("version")) or None
    st = _extract_summary_stats(data)
    spells = _norm_spells(data.get("summoner_spells"))
    if not spells and st["winRate"] is None:
        return cid, None, ver
    entry = {
        "winRate": st["winRate"],
        "tier": st["tier"],
        "play": st["play"],
        "spells": spells,
    }
    return cid, entry, ver


def _fetch_sr_hero_lane(cid, lane, fallback_stats=None):
    resp = _fetch_json(f"{OPGG_BASE}/ranked/{cid}/{lane}?tier=all")
    if not isinstance(resp, dict):
        return cid, lane, None, None
    data = resp.get("data")
    if not isinstance(data, dict):
        return cid, lane, None, None
    ver = ((resp.get("meta") or {}).get("version")) or None
    st = _extract_summary_stats(data)
    if st["winRate"] is None and isinstance(fallback_stats, dict):
        try:
            if fallback_stats.get("win_rate") is not None:
                st["winRate"] = round(float(fallback_stats["win_rate"]), 4)
        except (TypeError, ValueError):
            pass
        if not st["play"] and fallback_stats.get("play"):
            st["play"] = int(fallback_stats["play"] or 0)
    spells = _norm_spells(data.get("summoner_spells"))
    if not spells and st["winRate"] is None:
        return cid, lane, None, ver
    entry = {
        "winRate": st["winRate"],
        "tier": st["tier"],
        "play": st["play"],
        "spells": spells,
    }
    return cid, lane, entry, ver


def _pick_sr_lanes(hero_row):
    positions = hero_row.get("positions") or []
    valid = []
    for pos in positions:
        if not isinstance(pos, dict):
            continue
        name = str(pos.get("name") or "").strip().lower()
        if not name:
            continue
        stats = pos.get("stats") or {}
        play = int(stats.get("play") or 0)
        try:
            role_rate = float(stats.get("role_rate") or 0.0)
        except (TypeError, ValueError):
            role_rate = 0.0
        valid.append((name, play, role_rate, stats))
    valid.sort(key=lambda x: (-x[1], -x[2]))
    if not valid:
        return []
    picked = [valid[0]]
    for item in valid[1:]:
        if item[2] >= 0.15 and len(picked) < 2:
            picked.append(item)
    return picked


def _atomic_write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def sync_all(out_path=None, aram=True, sr=True, limit=None, log=None):
    target = out_path or DEFAULT_OUT
    version = ""
    aram_map = {}
    sr_map = {}
    errors = 0

    def _log(msg):
        if callable(log):
            try:
                log(msg)
            except Exception:
                pass

    if aram:
        _log("[spell-sync] Fetching ARAM champion list...")
        raw_list = _fetch_json(f"{OPGG_BASE}/aram")
        rows = (raw_list or {}).get("data") if isinstance(raw_list, dict) else None
        if not version and isinstance(raw_list, dict):
            version = str(((raw_list.get("meta") or {}).get("version")) or "")
        cids = [int(r["id"]) for r in (rows or []) if isinstance(r, dict) and r.get("id")]
        if limit:
            cids = cids[:int(limit)]
        _log(f"[spell-sync] Fetching ARAM details for {len(cids)} champions...")
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(_fetch_aram_hero, cid) for cid in cids]
            for fut in as_completed(futs):
                try:
                    cid, entry, ver = fut.result()
                    if ver and not version:
                        version = str(ver)
                    if entry:
                        aram_map[str(cid)] = entry
                    else:
                        errors += 1
                except Exception:
                    errors += 1

    if sr:
        _log("[spell-sync] Fetching SR ranked champion list...")
        raw_sr = _fetch_json(f"{OPGG_BASE}/ranked")
        rows_sr = (raw_sr or {}).get("data") if isinstance(raw_sr, dict) else None
        if not version and isinstance(raw_sr, dict):
            version = str(((raw_sr.get("meta") or {}).get("version")) or "")
        tasks = []
        sr_rows = [r for r in (rows_sr or []) if isinstance(r, dict) and r.get("id")]
        if limit:
            sr_rows = sr_rows[:int(limit)]
        for r in sr_rows:
            cid = int(r["id"])
            lanes = _pick_sr_lanes(r)
            if not lanes:
                lanes = [("top", 0, 1.0, {})]
            sr_map[str(cid)] = {"defaultLane": lanes[0][0], "lanes": {}}
            for lane, _play, _rr, st in lanes:
                tasks.append((cid, lane, st))
        _log(f"[spell-sync] Fetching SR lane details ({len(tasks)} requests)...")
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(_fetch_sr_hero_lane, cid, lane, st) for cid, lane, st in tasks]
            for fut in as_completed(futs):
                try:
                    cid, lane, entry, ver = fut.result()
                    if ver and not version:
                        version = str(ver)
                    if entry:
                        sr_map[str(cid)]["lanes"][lane] = entry
                    else:
                        errors += 1
                except Exception:
                    errors += 1
        # Drop champions that yielded no valid lanes
        sr_map = {k: v for k, v in sr_map.items() if v.get("lanes")}

    payload = {
        "version": version or "unknown",
        "source": "opgg",
        "updatedAt": int(time.time()),
        "aram": aram_map,
        "sr": sr_map,
    }
    _atomic_write_json(target, payload)
    _log(f"[spell-sync] Done -> {target} (version={payload['version']}, aram={len(aram_map)}, sr={len(sr_map)}, errors={errors})")
    return {
        "ok": True,
        "path": target,
        "version": payload["version"],
        "aramCount": len(aram_map),
        "srCount": len(sr_map),
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description="Sync OP.GG ARAM/SR summoner spell win-rate stats.")
    parser.add_argument("--aram-only", action="store_true", help="Only sync ARAM stats")
    parser.add_argument("--sr-only", action="store_true", help="Only sync Summoner's Rift stats")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of champions (for quick test)")
    parser.add_argument("--out", type=str, default=None, help="Custom output JSON path")
    args = parser.parse_args()

    do_aram = not args.sr_only
    do_sr = not args.aram_only
    res = sync_all(out_path=args.out, aram=do_aram, sr=do_sr, limit=args.limit, log=print)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
