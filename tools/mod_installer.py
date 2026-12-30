#!/usr/bin/env python3
"""
Soup for Four (Суп на четверых) — Zero-Edit Mod Installer & Integrity Verifier
(Pure Python 3 stdlib).

Installs/removes ONLY UnityDoorstop proxy files (winhttp.dll + doorstop_config.ini)
in the game root. Never modifies any original game binary or asset file.
"""

import argparse
import hashlib
import os
import shutil
import sys
from typing import Optional, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DOORSTOP_DIR = os.path.join(SCRIPT_DIR, "doorstop")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def resolve_dirs(mod_dir_arg: Optional[str], game_dir_arg: Optional[str]) -> Tuple[str, str]:
    mod_dir = os.path.abspath(mod_dir_arg) if mod_dir_arg else os.path.dirname(SCRIPT_DIR)
    game_dir = os.path.abspath(game_dir_arg) if game_dir_arg else os.path.dirname(mod_dir)
    return mod_dir, game_dir


def verify_game_root(game_dir: str) -> bool:
    exe = os.path.join(game_dir, "SoupForFour.exe")
    data = os.path.join(game_dir, "SoupForFour_Data", "data.unity3d")
    return os.path.isfile(exe) and os.path.isfile(data)


def cmd_install(mod_dir: str, game_dir: str) -> int:
    if not verify_game_root(game_dir):
        print("[ERROR] Not a valid SoupForFour directory: " + game_dir)
        return 1
    src_dll = os.path.join(DOORSTOP_DIR, "winhttp.dll")
    src_ini = os.path.join(DOORSTOP_DIR, "doorstop_config.ini")
    if not os.path.isfile(src_dll) or not os.path.isfile(src_ini):
        print("[ERROR] Missing Doorstop files in " + DOORSTOP_DIR)
        return 1
    shutil.copy2(src_dll, os.path.join(game_dir, "winhttp.dll"))
    shutil.copy2(src_ini, os.path.join(game_dir, "doorstop_config.ini"))
    print("[OK] Installed winhttp.dll & doorstop_config.ini into: " + game_dir)
    return cmd_verify(mod_dir, game_dir)


def cmd_uninstall(game_dir: str) -> int:
    removed = []
    for fn in ("winhttp.dll", "doorstop_config.ini"):
        p = os.path.join(game_dir, fn)
        if os.path.isfile(p):
            os.remove(p)
            removed.append(fn)
    if removed:
        print("[OK] Removed: " + ", ".join(removed) + " — game restored to 100% vanilla.")
    else:
        print("[INFO] Doorstop proxy files were already absent.")
    return 0


def cmd_verify(mod_dir: str, game_dir: str) -> int:
    ok = True
    checks = [
        ("Game executable", os.path.join(game_dir, "SoupForFour.exe")),
        ("Game data bundle", os.path.join(game_dir, "SoupForFour_Data", "data.unity3d")),
        ("Doorstop proxy", os.path.join(game_dir, "winhttp.dll")),
        ("Doorstop config", os.path.join(game_dir, "doorstop_config.ini")),
        ("Mod DLL", os.path.join(mod_dir, "SffZhMod.dll")),
        ("Mod config", os.path.join(mod_dir, "config.json")),
        ("UI translations", os.path.join(mod_dir, "translations", "ui.json")),
        ("Dialogue translations", os.path.join(mod_dir, "translations", "dialogue.json")),
    ]
    for label, path in checks:
        exists = os.path.isfile(path)
        mark = "OK" if exists else "MISSING"
        extra = ""
        if exists and label == "Doorstop proxy":
            extra = " (sha256=" + sha256_file(path)[:12] + "...)"
        print(f"  [{mark:7s}] {label:22s}: {path}{extra}")
        if not exists:
            ok = False

    logo = os.path.join(mod_dir, "assets", "logo_zh.png")
    print(f"  [{'OK' if os.path.isfile(logo) else 'OPT':7s}] {'Custom Chinese logo':22s}: {logo}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Soup for Four zh-CN Mod Installer & Verifier")
    ap.add_argument("action", choices=("install", "uninstall", "verify"), help="Operation to perform")
    ap.add_argument("--mod-dir", default=None, help="Path to SoupForFour_zhCN directory")
    ap.add_argument("--game-dir", default=None, help="Path to SoupForFour game root directory")
    args = ap.parse_args()
    mod_dir, game_dir = resolve_dirs(args.mod_dir, args.game_dir)

    if args.action == "install":
        return cmd_install(mod_dir, game_dir)
    if args.action == "uninstall":
        return cmd_uninstall(game_dir)
    return cmd_verify(mod_dir, game_dir)


if __name__ == "__main__":
    sys.exit(main())
