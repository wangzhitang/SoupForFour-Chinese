#!/usr/bin/env python3
"""
Soup for Four (Суп на четверых) — Game Update Sync Tool (Pure Python 3 stdlib).

Non-destructively reads SoupForFour_Data/data.unity3d -> Resources/story, compares
against existing translations/ui.json & translations/dialogue.json, and generates
update_reports/new_or_changed.json for effortless localization sync on v0.9/v1.0+ updates.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import unity_bundle_lite as ubl


def normalize_for_hash(s: str) -> str:
    """Match Story.Load() normalization: Trim() + Replace('…', '...')."""
    if s is None:
        return ""
    return s.strip().replace("\u2026", "...")


def sha16_norm(s: str) -> str:
    return hashlib.sha256(normalize_for_hash(s).encode("utf-8")).hexdigest()[:16]


def resolve_mod_and_game_dirs(mod_dir_arg: Optional[str], game_dir_arg: Optional[str]) -> Tuple[str, str]:
    mod_dir = os.path.abspath(mod_dir_arg) if mod_dir_arg else os.path.dirname(SCRIPT_DIR)
    if game_dir_arg:
        game_dir = os.path.abspath(game_dir_arg)
    else:
        # Typical installed layout: <GameDir>/SoupForFour_zhCN/tools/sync_update.py
        cand1 = os.path.dirname(mod_dir)
        cand2 = mod_dir
        if os.path.isfile(os.path.join(cand1, "SoupForFour_Data", "data.unity3d")):
            game_dir = cand1
        elif os.path.isfile(os.path.join(cand2, "SoupForFour_Data", "data.unity3d")):
            game_dir = cand2
        else:
            game_dir = cand1
    return mod_dir, game_dir


def extract_story_from_game(game_dir: str) -> Dict[str, Any]:
    data_path = os.path.join(game_dir, "SoupForFour_Data", "data.unity3d")
    if not os.path.isfile(data_path):
        raise FileNotFoundError(
            "Cannot find SoupForFour_Data/data.unity3d in: " + game_dir +
            "\nPass --game-dir <path-to-SoupForFour> if running outside the game folder."
        )

    story_bytes = None
    story_pid = None
    unity_rev = ""

    with ubl.UnityFSBundle(data_path) as ufs:
        unity_rev = ufs.unity_revision
        for ni, (_, _, _, npath) in enumerate(ufs.nodes):
            if npath.lower().endswith((".ress", ".resource")):
                continue
            if os.path.basename(npath).lower() != "resources.assets":
                continue
            sf = ubl.SerializedFile(ufs.read_node(ni), npath)
            for oi in sf.objects:
                if oi.class_id == 49:  # TextAsset
                    r = ubl.BinaryReader(sf.get_object_bytes(oi), sf.endian)
                    name = r.read_aligned_string()
                    slen = r.i32()
                    raw = r.read(slen)
                    if name == "story":
                        story_bytes = raw
                        story_pid = oi.path_id
                        break
            if story_bytes is not None:
                break

    if story_bytes is None:
        raise RuntimeError("TextAsset 'story' not found inside " + data_path)

    story_text = story_bytes.decode("utf-8")
    story_sha256 = hashlib.sha256(story_bytes).hexdigest()

    ui_map: Dict[str, Dict[str, Any]] = collections.OrderedDict()
    blocks: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()
    cur_section = "HEADER_UI"
    cur_block: Optional[str] = None

    for lineno, raw_line in enumerate(story_text.splitlines(), 1):
        s = raw_line.strip()
        if not s:
            continue
        if s.startswith("//"):
            m = re.match(r"^//\s*=+\s*(.+?)\s*$", s)
            if m:
                cur_section = m.group(1).strip()
            continue
        if s.startswith("#"):
            cur_block = s[1:].strip()
            blocks[cur_block] = []
            continue
        parts = s.split("|")
        if len(parts) < 3:
            continue
        pref = parts[0].strip()
        ru = parts[1].strip()
        en = parts[2].strip()
        rhash = sha16_norm(ru)

        if pref.startswith("="):
            key = pref[1:]
            ui_map[key] = {
                "key": key,
                "ru": ru,
                "en": en,
                "ru_sha256": rhash,
                "line_no": lineno,
                "section": cur_section,
            }
        elif pref.startswith("?"):
            if cur_block is None:
                continue
            idx = len(blocks[cur_block])
            blocks[cur_block].append({
                "index": idx,
                "speaker": None,
                "is_choice": True,
                "choice_tag": pref[1:],
                "stage_tags": [],
                "ru": ru,
                "en": en,
                "ru_sha256": rhash,
                "line_no": lineno,
                "section": cur_section,
            })
        else:
            if cur_block is None:
                continue
            who = pref[0]
            tag_str = pref[2:] if len(pref) > 2 else ""
            stage_tags = [t.strip() for t in tag_str.split(",") if t.strip()] if tag_str else []
            idx = len(blocks[cur_block])
            blocks[cur_block].append({
                "index": idx,
                "speaker": who,
                "is_choice": False,
                "choice_tag": None,
                "stage_tags": stage_tags,
                "ru": ru,
                "en": en,
                "ru_sha256": rhash,
                "line_no": lineno,
                "section": cur_section,
            })

    # Read boot.config build-guid if available
    build_guid = ""
    boot_cfg = os.path.join(game_dir, "SoupForFour_Data", "boot.config")
    if os.path.isfile(boot_cfg):
        with open(boot_cfg, "r", encoding="utf-8", errors="replace") as f:
            for ln in f:
                if ln.startswith("build-guid="):
                    build_guid = ln.split("=", 1)[1].strip()

    return {
        "schema_version": "1.0",
        "unity_version": unity_rev,
        "build_guid": build_guid,
        "story_path_id": story_pid,
        "story_size_bytes": len(story_bytes),
        "story_sha256": story_sha256,
        "ui": ui_map,
        "blocks": blocks,
    }


def load_json_if_exists(path: str) -> Dict[str, Any]:
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def sync_game(mod_dir: str, game_dir: str) -> int:
    print("[sync_update] Mod dir : " + mod_dir)
    print("[sync_update] Game dir: " + game_dir)

    latest = extract_story_from_game(game_dir)
    trans_dir = os.path.join(mod_dir, "translations")
    report_dir = os.path.join(mod_dir, "update_reports")
    os.makedirs(report_dir, exist_ok=True)

    ui_trans_raw = load_json_if_exists(os.path.join(trans_dir, "ui.json"))
    dlg_trans_raw = load_json_if_exists(os.path.join(trans_dir, "dialogue.json"))
    prev_snap = load_json_if_exists(os.path.join(trans_dir, "_source_snapshot.json"))

    ui_trans = ui_trans_raw.get("entries", ui_trans_raw) if isinstance(ui_trans_raw, dict) else {}
    dlg_blocks = dlg_trans_raw.get("blocks", dlg_trans_raw) if isinstance(dlg_trans_raw, dict) else {}

    # Build global hash map from existing dialogue translations
    global_dlg_by_hash: Dict[str, str] = {}
    for blk, items in dlg_blocks.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("ru_sha256") and item.get("zh"):
                global_dlg_by_hash.setdefault(item["ru_sha256"].lower(), item["zh"])

    prev_ui_snap = prev_snap.get("ui", {}) if isinstance(prev_snap, dict) else {}

    ui_added: List[Dict[str, Any]] = []
    ui_modified: List[Dict[str, Any]] = []
    ui_unchanged = 0

    for key, info in latest["ui"].items():
        cur_hash = info["ru_sha256"]
        existing = ui_trans.get(key)
        old_zh = ""
        old_hash = ""
        if isinstance(existing, str):
            old_zh = existing
        elif isinstance(existing, dict):
            old_zh = existing.get("zh", "")
            old_hash = (existing.get("ru_sha256") or "").lower()

        if not old_zh:
            ui_added.append({
                "key": key,
                "status": "added",
                "section": info["section"],
                "ru": info["ru"],
                "en": info["en"],
                "ru_sha256": cur_hash,
                "zh": "",
            })
        elif old_hash and old_hash != cur_hash:
            prev_ru = prev_ui_snap.get(key, {}).get("ru", "")
            ui_modified.append({
                "key": key,
                "status": "modified",
                "section": info["section"],
                "old_ru": prev_ru,
                "ru": info["ru"],
                "en": info["en"],
                "old_ru_sha256": old_hash,
                "ru_sha256": cur_hash,
                "old_zh": old_zh,
                "zh": "",
            })
        else:
            ui_unchanged += 1

    ui_removed = sorted(k for k in ui_trans.keys() if not k.startswith("_") and k not in latest["ui"])

    dlg_added: List[Dict[str, Any]] = []
    dlg_modified: List[Dict[str, Any]] = []
    dlg_unchanged = 0
    dlg_relocated = 0

    for blk, lines in latest["blocks"].items():
        ex_lines = dlg_blocks.get(blk, [])
        ex_by_idx = {it.get("index", i): it for i, it in enumerate(ex_lines) if isinstance(it, dict)}
        ex_by_hash = {
            (it.get("ru_sha256") or "").lower(): it
            for it in ex_lines
            if isinstance(it, dict) and it.get("ru_sha256") and it.get("zh")
        }

        for ln in lines:
            idx = ln["index"]
            cur_hash = ln["ru_sha256"]
            at_idx = ex_by_idx.get(idx)

            if at_idx and at_idx.get("zh"):
                old_hash = (at_idx.get("ru_sha256") or "").lower()
                if not old_hash or old_hash == cur_hash:
                    dlg_unchanged += 1
                    continue

            # Check shifted position inside same block
            if cur_hash in ex_by_hash:
                dlg_relocated += 1
                continue

            # Check global hash match (block rename / reuse)
            if cur_hash in global_dlg_by_hash:
                dlg_relocated += 1
                continue

            if at_idx and at_idx.get("zh"):
                dlg_modified.append({
                    "block": blk,
                    "index": idx,
                    "status": "modified",
                    "section": ln["section"],
                    "speaker": ln["speaker"],
                    "is_choice": ln["is_choice"],
                    "choice_tag": ln["choice_tag"],
                    "ru": ln["ru"],
                    "en": ln["en"],
                    "old_ru_sha256": (at_idx.get("ru_sha256") or "").lower(),
                    "ru_sha256": cur_hash,
                    "old_zh": at_idx.get("zh", ""),
                    "zh": "",
                })
            else:
                dlg_added.append({
                    "block": blk,
                    "index": idx,
                    "status": "added",
                    "section": ln["section"],
                    "speaker": ln["speaker"],
                    "is_choice": ln["is_choice"],
                    "choice_tag": ln["choice_tag"],
                    "ru": ln["ru"],
                    "en": ln["en"],
                    "ru_sha256": cur_hash,
                    "zh": "",
                })

    blocks_removed = sorted(b for b in dlg_blocks.keys() if not b.startswith("_") and b not in latest["blocks"])

    # Save latest snapshot for merge_and_validate.py
    latest_snap_path = os.path.join(report_dir, "_latest_story_snapshot.json")
    with open(latest_snap_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(latest, f, ensure_ascii=False, indent=2)

    delta_payload = {
        "schema_version": "1.0",
        "unity_version": latest["unity_version"],
        "build_guid": latest["build_guid"],
        "story_sha256": latest["story_sha256"],
        "previous_story_sha256": prev_snap.get("story_sha256", "") if isinstance(prev_snap, dict) else "",
        "summary": {
            "ui_total_in_game": len(latest["ui"]),
            "ui_unchanged": ui_unchanged,
            "ui_added": len(ui_added),
            "ui_modified": len(ui_modified),
            "ui_removed": len(ui_removed),
            "dialogue_blocks_in_game": len(latest["blocks"]),
            "dialogue_lines_in_game": sum(len(v) for v in latest["blocks"].values()),
            "dialogue_unchanged": dlg_unchanged,
            "dialogue_relocated_auto_carried": dlg_relocated,
            "dialogue_added": len(dlg_added),
            "dialogue_modified": len(dlg_modified),
            "dialogue_blocks_removed": len(blocks_removed),
        },
        "ui_new_or_changed": ui_added + ui_modified,
        "dialogue_new_or_changed": dlg_added + dlg_modified,
        "removed_ui_keys": ui_removed,
        "removed_dialogue_blocks": blocks_removed,
    }

    delta_path = os.path.join(report_dir, "new_or_changed.json")
    with open(delta_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(delta_payload, f, ensure_ascii=False, indent=2)

    report_lines = [
        "=== Soup for Four (四人份的汤) 游戏更新同步报告 ===",
        f"Unity 版本     : {latest['unity_version']}",
        f"Build GUID     : {latest['build_guid']}",
        f"当前 story SHA : {latest['story_sha256']}",
        f"上次 story SHA : {delta_payload['previous_story_sha256'] or '(无快照)'}",
        "",
        f"[UI 条目] 总计 {len(latest['ui'])} | 未变 {ui_unchanged} | 新增 {len(ui_added)} | 变更 {len(ui_modified)} | 移除 {len(ui_removed)}",
        f"[对话条目] 总计 {delta_payload['summary']['dialogue_lines_in_game']} ({len(latest['blocks'])} 块) | 未变 {dlg_unchanged} | 自动迁移 {dlg_relocated} | 新增 {len(dlg_added)} | 变更 {len(dlg_modified)} | 移除块 {len(blocks_removed)}",
        "",
    ]
    total_todo = len(ui_added) + len(ui_modified) + len(dlg_added) + len(dlg_modified)
    if total_todo == 0:
        report_lines.append("结果: 汉化已与当前游戏版本 100% 同步，无需新增翻译！")
    else:
        report_lines.append(f"结果: 发现 {total_todo} 条新增或变动文本，已导出至: {delta_path}")
        report_lines.append("请填写 new_or_changed.json 中每条的 \"zh\" 字段后，运行 合并新增翻译.bat 完成合并与质检。")

    report_text = "\n".join(report_lines) + "\n"
    report_txt_path = os.path.join(report_dir, "sync_report.txt")
    with open(report_txt_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(report_text)

    print(report_text)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract Resources/story from Soup for Four and diff against existing zh-CN translations.")
    ap.add_argument("--mod-dir", default=None, help="Path to SoupForFour_zhCN directory")
    ap.add_argument("--game-dir", default=None, help="Path to SoupForFour game root directory")
    args = ap.parse_args()
    mod_dir, game_dir = resolve_mod_and_game_dirs(args.mod_dir, args.game_dir)
    return sync_game(mod_dir, game_dir)


if __name__ == "__main__":
    sys.exit(main())
