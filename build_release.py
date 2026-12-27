#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_release.py —— 打包 Windows 便携版（PyInstaller --onedir）并生成 Release ZIP
"""
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
VERSION = "v1.1.0"
APP_NAME = "HaidouKit-Open"
DIST_DIR = os.path.join(ROOT, "dist", APP_NAME)
ZIP_PATH = os.path.join(ROOT, f"{APP_NAME}-{VERSION}-win64.zip")


def main():
    for d in (os.path.join(ROOT, "build"), os.path.join(ROOT, "dist")):
        if os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
    if os.path.exists(ZIP_PATH):
        os.remove(ZIP_PATH)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name", APP_NAME,
        "--icon", os.path.join(ROOT, "assets", "haidoukit.ico"),
        "--add-data", f"{os.path.join(ROOT, 'web_ui')};web_ui",
        "--add-data", f"{os.path.join(ROOT, 'assets', 'haidoukit.ico')};assets",
        "--add-data", f"{os.path.join(ROOT, 'assets', 'haidoukit.png')};assets",
        "--collect-all", "webview",
        "--collect-all", "pythonnet",
        "--collect-all", "clr_loader",
        "--collect-all", "rapidocr_onnxruntime",
        "--hidden-import", "live_winrate",
        "--hidden-import", "synergy_runtime",
        "--hidden-import", "preprocess_synergy",
        "--hidden-import", "champ_select_overlay",
        "--hidden-import", "spell_stats",
        "--hidden-import", "sync_spell_stats",
        "--exclude-module", "PyQt5",
        "--exclude-module", "PyQt6",
        "--exclude-module", "PySide2",
        "--exclude-module", "PySide6",
        "--exclude-module", "qtpy",
        "--exclude-module", "matplotlib",
        "--exclude-module", "scipy",
        "--exclude-module", "pandas",
        "--exclude-module", "pygame",
        "--exclude-module", "IPython",
        "--exclude-module", "jupyter",
        os.path.join(ROOT, "HaidouKit.pyw"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)

    if not os.path.isdir(DIST_DIR):
        raise RuntimeError(f"Expected dist dir missing: {DIST_DIR}")

    # Copy bundled public spell stats if available locally so users have data out of the box
    spell_src = os.path.join(ROOT, "data", "hero_spell_stats.json")
    if os.path.isfile(spell_src):
        spell_dst = os.path.join(DIST_DIR, "data", "hero_spell_stats.json")
        os.makedirs(os.path.dirname(spell_dst), exist_ok=True)
        shutil.copy2(spell_src, spell_dst)
        print(f"Included {spell_dst}")

    print(f"Creating {ZIP_PATH} ...")
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dp, _, fns in os.walk(DIST_DIR):
            for fn in fns:
                fp = os.path.join(dp, fn)
                arc = os.path.relpath(fp, os.path.join(ROOT, "dist"))
                zf.write(fp, arc)

    size_mb = os.path.getsize(ZIP_PATH) / (1024 * 1024)
    print(f"Done: {ZIP_PATH} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
