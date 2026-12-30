#!/usr/bin/env python3
"""
Soup for Four (Суп на четверых) — Translation Merger & Comprehensive QA Validator
(Pure Python 3 stdlib — zero external dependencies).

Supports two modes:
  1. Full 4-shard build:
     python merge_and_validate.py --shards-dir <shards> --source <source_strings.json>
                                  [--glossary <glossary_locked.json>] [--mod-dir <out>]
  2. Game-update delta merge (called by 合并新增翻译.bat):
     python merge_and_validate.py --merge-delta [--mod-dir <SoupForFour_zhCN>] [--game-dir <SoupForFour>]
"""

import argparse
import collections
import glob
import hashlib
import json
import os
import re
import struct
import sys
from typing import Any, Dict, List, Optional, Set, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import sync_update

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
RICH_TAG_RE = re.compile(r"<[^>]+>")
DOOR_ANSWER_KEYS = set(
    [f"a{i}" for i in range(8)]
    + [f"e{i}" for i in range(8)]
    + ["e7k"]
    + [f"ev{i}" for i in range(4)]
)
EXACT_NEWLINES = {"ctrl_a": 5, "ctrl_b": 5, "ctrl_c": 5}
MUST_END_COLON = {"m_mail_head", "t_stove_more"}
MUST_NOT_END_COLON_OR_SPACE = {"m_fps", "m_full", "so_left", "hud_wood", "hud_food", "hud_fuse"}


def normalize_for_hash(s: str) -> str:
    return sync_update.normalize_for_hash(s)


def sha16_norm(s: str) -> str:
    return sync_update.sha16_norm(s)


# --- Pure-stdlib TrueType/TTC cmap parser for SimSun 100% glyph coverage check ---

def _parse_ttf_cmap(data: bytes, font_offset: int) -> Set[int]:
    codepoints: Set[int] = set()
    if font_offset + 12 > len(data):
        return codepoints
    num_tables = struct.unpack_from(">H", data, font_offset + 4)[0]
    cmap_off = None
    for i in range(num_tables):
        t_off = font_offset + 12 + i * 16
        if t_off + 16 > len(data):
            break
        tag = data[t_off : t_off + 4]
        if tag == b"cmap":
            cmap_off = struct.unpack_from(">I", data, t_off + 8)[0]
            break
    if cmap_off is None or cmap_off + 4 > len(data):
        return codepoints

    num_sub = struct.unpack_from(">H", data, cmap_off + 2)[0]
    best_fmt12 = None
    best_fmt4 = None
    for i in range(num_sub):
        rec = cmap_off + 4 + i * 8
        if rec + 8 > len(data):
            break
        pid, eid, sub_rel = struct.unpack_from(">HHI", data, rec)
        sub_off = cmap_off + sub_rel
        if sub_off + 2 > len(data):
            continue
        fmt = struct.unpack_from(">H", data, sub_off)[0]
        if fmt == 12 and (pid == 3 and eid == 10 or pid == 0):
            best_fmt12 = sub_off
        elif fmt == 4 and (pid == 3 and eid == 1 or pid == 0):
            best_fmt4 = sub_off

    if best_fmt12 is not None and best_fmt12 + 16 <= len(data):
        n_groups = struct.unpack_from(">I", data, best_fmt12 + 12)[0]
        pos = best_fmt12 + 16
        for _ in range(n_groups):
            if pos + 12 > len(data):
                break
            start_c, end_c, _start_g = struct.unpack_from(">III", data, pos)
            pos += 12
            if end_c - start_c < 200000:
                codepoints.update(range(start_c, end_c + 1))
    elif best_fmt4 is not None and best_fmt4 + 14 <= len(data):
        seg_cnt = struct.unpack_from(">H", data, best_fmt4 + 6)[0] // 2
        end_arr = best_fmt4 + 14
        start_arr = end_arr + seg_cnt * 2 + 2
        for i in range(seg_cnt):
            e_off = end_arr + i * 2
            s_off = start_arr + i * 2
            if s_off + 2 > len(data):
                break
            ec = struct.unpack_from(">H", data, e_off)[0]
            sc = struct.unpack_from(">H", data, s_off)[0]
            if sc == 0xFFFF and ec == 0xFFFF:
                break
            codepoints.update(range(sc, ec + 1))
    return codepoints


def load_simsun_codepoints() -> Optional[Tuple[str, Set[int]]]:
    sys_root = os.environ.get("SystemRoot", r"C:\Windows")
    candidates = [
        os.path.join(sys_root, "Fonts", "simsun.ttc"),
        os.path.join(sys_root, "Fonts", "simsun.ttf"),
    ]
    for path in candidates:
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        if data[:4] == b"ttcf":
            # Face 0 in simsun.ttc is SimSun
            off0 = struct.unpack_from(">I", data, 12)[0]
            cps = _parse_ttf_cmap(data, off0)
        else:
            cps = _parse_ttf_cmap(data, 0)
        if cps:
            return path, cps
    return None


# --- Automated QA Suite ---

def run_qa(
    ui_entries: Dict[str, Dict[str, Any]],
    dlg_blocks: Dict[str, List[Dict[str, Any]]],
    expected_ui_keys: Optional[Set[str]] = None,
    expected_block_counts: Optional[Dict[str, int]] = None,
    glossary: Optional[Dict[str, Any]] = None,
) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Coverage & non-empty checks
    if expected_ui_keys is not None:
        missing_ui = sorted(expected_ui_keys - set(ui_entries.keys()))
        extra_ui = sorted(set(ui_entries.keys()) - expected_ui_keys)
        if missing_ui:
            errors.append(f"Missing {len(missing_ui)} UI keys: {missing_ui[:10]}")
        if extra_ui:
            warnings.append(f"Extra {len(extra_ui)} UI keys not in source: {extra_ui[:10]}")

    if expected_block_counts is not None:
        missing_blks = sorted(set(expected_block_counts.keys()) - set(dlg_blocks.keys()))
        if missing_blks:
            errors.append(f"Missing {len(missing_blks)} dialogue blocks: {missing_blks[:10]}")
        for bk, cnt in expected_block_counts.items():
            got = len(dlg_blocks.get(bk, []))
            if got != cnt:
                errors.append(f"Block #{bk} line count mismatch: got {got}, expected {cnt}")

    all_zh_texts: List[Tuple[str, str]] = []

    # 2. Per-UI checks
    for k, obj in ui_entries.items():
        zh = obj.get("zh", "") if isinstance(obj, dict) else str(obj)
        if not zh or not zh.strip():
            errors.append(f"Empty zh in ui:{k}")
            continue
        all_zh_texts.append((f"ui:{k}", zh))

        if CYRILLIC_RE.search(zh):
            errors.append(f"Stray Cyrillic in ui:{k}: {zh!r}")

        if k in DOOR_ANSWER_KEYS and RICH_TAG_RE.search(zh):
            errors.append(f"Rich-text tag forbidden in typewriter door answer ui:{k}: {zh!r}")

        if k in EXACT_NEWLINES:
            nl_cnt = zh.count("\n") + zh.count("\\n")
            if nl_cnt != EXACT_NEWLINES[k]:
                errors.append(f"ui:{k} newline count={nl_cnt}, required exact {EXACT_NEWLINES[k]}")

        if k == "ctrl_a":
            for li, row in enumerate(zh.replace("\\n", "\n").split("\n")):
                if len(row) > 9:
                    warnings.append(f"ui:ctrl_a row {li} ({row!r}) is {len(row)} chars (>9 budget for 122px col gap)")

        if k in ("so_help", "sh_help") and len(zh) > 33:
            warnings.append(f"ui:{k} is {len(zh)} chars (>33 recommended budget for 426px screen width)")

        if k in MUST_END_COLON and not (zh.endswith(":") or zh.endswith("：")):
            errors.append(f"ui:{k} must end with colon: {zh!r}")

        if k in MUST_NOT_END_COLON_OR_SPACE and (zh.endswith(":") or zh.endswith("：") or zh.endswith(" ")):
            errors.append(f"ui:{k} must NOT end with colon or trailing space: {zh!r}")

        if re.match(r"^mem[0-7]x?$", k) and len(zh) > 45:
            warnings.append(f"ui:{k} is {len(zh)} chars (>45 hard notebook budget)")

        if k.startswith("p_") and len(zh) > 14:
            warnings.append(f"ui:{k} prompt is {len(zh)} chars (>14 recommended)")

        if k != "credits" and ("«" in zh or "»" in zh):
            errors.append(f"Guillemets in ui:{k}: {zh!r}")

    # 3. Per-dialogue checks
    for bk, lines in dlg_blocks.items():
        for i, item in enumerate(lines):
            zh = item.get("zh", "")
            loc = f"dlg:{bk}:{i}"
            if not zh or not zh.strip():
                errors.append(f"Empty zh in {loc}")
                continue
            all_zh_texts.append((loc, zh))

            if CYRILLIC_RE.search(zh):
                errors.append(f"Stray Cyrillic in {loc}: {zh!r}")
            if RICH_TAG_RE.search(zh):
                errors.append(f"Rich-text tag forbidden in typewriter {loc}: {zh!r}")
            if "«" in zh or "»" in zh:
                errors.append(f"Guillemets in {loc}: {zh!r}")
            if '"' in zh:
                warnings.append(f"ASCII double quote in {loc}: {zh!r}")
            if item.get("is_choice"):
                if len(zh) > 24:
                    warnings.append(f"Choice {loc} is {len(zh)} chars (>24 budget): {zh!r}")
            else:
                if len(zh) > 80:
                    errors.append(f"Dialogue {loc} exceeds 80-char hard limit ({len(zh)} chars): {zh!r}")

    # 4. Verbatim 8/8 notebook pair diff check
    for i in range(8):
        k_true = f"mem{i}"
        k_fake = f"mem{i}x"
        if k_true in ui_entries and k_fake in ui_entries:
            t_zh = ui_entries[k_true]["zh"]
            f_zh = ui_entries[k_fake]["zh"]
            t_strip = re.sub(r"【[^】]+】", "【*】", t_zh)
            f_strip = re.sub(r"【[^】]+】", "【*】", f_zh)
            if t_strip != f_strip:
                errors.append(f"Notebook pair ui:{k_true} vs ui:{k_fake} differs outside 【...】: {t_strip!r} != {f_strip!r}")
            elif t_zh == f_zh:
                errors.append(f"Notebook pair ui:{k_true} vs ui:{k_fake} is identical (clue not mutated!)")

    # 5. Locked glossary checks (when glossary_locked.json is supplied)
    if glossary:
        locked = glossary.get("locked_exact_entries", {})
        for eid, expected_zh in locked.items():
            if eid.startswith("ui:"):
                uk = eid[3:]
                if uk in ui_entries and ui_entries[uk]["zh"] != expected_zh:
                    errors.append(f"Locked entry mismatch on {eid}: got {ui_entries[uk]['zh']!r}, expected {expected_zh!r}")
        # Forbidden mistranslations (clock 5:20/8:10, female Tisha names)
        for loc, zh in all_zh_texts:
            for bad in ("季莎", "蒂莎", "五点二十分", "八点十分", "5:20", "8:10"):
                if bad in zh:
                    errors.append(f"Forbidden term {bad!r} found in {loc}: {zh!r}")

    # 6. SimSun 100% glyph coverage check
    simsun = load_simsun_codepoints()
    if simsun is not None:
        ss_path, ss_cps = simsun
        missing_chars: Dict[str, List[str]] = collections.defaultdict(list)
        for loc, zh in all_zh_texts:
            for ch in zh:
                cp = ord(ch)
                if cp < 128 or ch in ("\n", "\r", "\t"):
                    continue
                if cp not in ss_cps:
                    if len(missing_chars[ch]) < 3:
                        missing_chars[ch].append(loc)
        if missing_chars:
            detail = ", ".join(f"{ch!r}(U+{ord(ch):04X} @ {locs[0]})" for ch, locs in sorted(missing_chars.items()))
            errors.append(f"SimSun ({ss_path}) missing {len(missing_chars)} glyph(s): {detail}")
        else:
            print(f"[QA] SimSun glyph coverage check PASSED: 100% of non-ASCII chars covered by {ss_path}")
    else:
        warnings.append("SimSun (simsun.ttc) not found on this OS; skipped local SimSun glyph coverage check.")

    return errors, warnings


def build_from_shards(
    shards_dir: Optional[str],
    merged_file: Optional[str],
    source_path: str,
    glossary_path: Optional[str],
    mod_dir: str,
    write_docs: bool,
) -> int:
    with open(source_path, "r", encoding="utf-8") as f:
        src = json.load(f)

    glossary = None
    if glossary_path and os.path.isfile(glossary_path):
        with open(glossary_path, "r", encoding="utf-8") as f:
            glossary = json.load(f)

    merged_by_id: Dict[str, str] = {}
    if merged_file:
        with open(merged_file, "r", encoding="utf-8") as f:
            md = json.load(f)
        entries = md.get("entries", md) if isinstance(md, dict) else {}
        for eid, val in entries.items():
            if eid.startswith("_"):
                continue
            zh = val["zh"] if isinstance(val, dict) else str(val)
            merged_by_id[eid] = zh
        print(f"[merge] Loaded merged file {os.path.basename(merged_file)}: {len(merged_by_id)} entries")
    else:
        assert shards_dir is not None
        shard_files = sorted(glob.glob(os.path.join(shards_dir, "shard*.json")))
        if not shard_files:
            raise FileNotFoundError(f"No shard*.json files found in {shards_dir}")
        for sf in shard_files:
            with open(sf, "r", encoding="utf-8") as f:
                sd = json.load(f)
            entries = sd.get("entries", {})
            for eid, val in entries.items():
                zh = val["zh"] if isinstance(val, dict) else str(val)
                if eid in merged_by_id:
                    raise ValueError(f"Duplicate entry ID across shards: {eid} (in {sf})")
                merged_by_id[eid] = zh
            print(f"[merge] Loaded {os.path.basename(sf)}: {len(entries)} entries")

    entry_meta = {e["id"]: e for e in src["entries"]}
    missing_ids = sorted(set(entry_meta.keys()) - set(merged_by_id.keys()))
    extra_ids = sorted(set(merged_by_id.keys()) - set(entry_meta.keys()))
    if missing_ids:
        print(f"[ERROR] Missing {len(missing_ids)} entry IDs from shards: {missing_ids[:15]}")
        return 1
    if extra_ids:
        print(f"[WARN] Ignoring {len(extra_ids)} unknown IDs in shards: {extra_ids[:10]}")

    # Expand deduplicated entries into exact Story.ui (281) and Story.d (200 blocks / 460 lines)
    ui_out: Dict[str, Dict[str, Any]] = collections.OrderedDict()
    blocks_out: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()
    snap_ui: Dict[str, Dict[str, Any]] = collections.OrderedDict()
    snap_blocks: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()

    ridx = src["runtime_index"]
    for key, eid in ridx["ui_keys"].items():
        em = entry_meta[eid]
        rhash = sha16_norm(em["ru"])
        ui_out[key] = {"zh": merged_by_id[eid], "ru_sha256": rhash}
        snap_ui[key] = {"key": key, "ru": em["ru"], "en": em["en"], "ru_sha256": rhash}

    expected_blk_counts: Dict[str, int] = {}
    for bk, lines in ridx["dialogue_blocks"].items():
        expected_blk_counts[bk] = len(lines)
        blist: List[Dict[str, Any]] = []
        slist: List[Dict[str, Any]] = []
        for ln in lines:
            em = entry_meta[ln["entry_id"]]
            rhash = sha16_norm(em["ru"])
            blist.append({
                "index": ln["line_index"],
                "speaker": ln["speaker"],
                "is_choice": ln["is_choice"],
                "choice_tag": ln["choice_tag"],
                "ru_sha256": rhash,
                "zh": merged_by_id[ln["entry_id"]],
            })
            slist.append({
                "index": ln["line_index"],
                "speaker": ln["speaker"],
                "is_choice": ln["is_choice"],
                "choice_tag": ln["choice_tag"],
                "ru": em["ru"],
                "en": em["en"],
                "ru_sha256": rhash,
            })
        blocks_out[bk] = blist
        snap_blocks[bk] = slist

    errors, warnings = run_qa(
        ui_out,
        blocks_out,
        expected_ui_keys=set(ridx["ui_keys"].keys()),
        expected_block_counts=expected_blk_counts,
        glossary=glossary,
    )

    for w in warnings:
        print("[QA WARN] " + w)
    for e in errors:
        print("[QA ERROR] " + e)

    trans_dir = os.path.join(mod_dir, "translations")
    os.makedirs(trans_dir, exist_ok=True)
    meta = src["meta"]
    story_sha = meta["story_asset"]["sha256"]

    ui_payload = {
        "schema_version": "1.0",
        "game_version": meta["game_version"],
        "story_sha256": story_sha,
        "entries": ui_out,
    }
    dlg_payload = {
        "schema_version": "1.0",
        "game_version": meta["game_version"],
        "story_sha256": story_sha,
        "blocks": blocks_out,
    }
    snap_payload = {
        "schema_version": "1.0",
        "unity_version": meta["unity_version"],
        "build_guid": meta["build_guid"],
        "story_sha256": story_sha,
        "ui": snap_ui,
        "blocks": snap_blocks,
    }

    with open(os.path.join(trans_dir, "ui.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(ui_payload, f, ensure_ascii=False, indent=2)
    with open(os.path.join(trans_dir, "dialogue.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(dlg_payload, f, ensure_ascii=False, indent=2)
    with open(os.path.join(trans_dir, "_source_snapshot.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(snap_payload, f, ensure_ascii=False, indent=2)

    if write_docs:
        howto_lines = [
            merged_by_id[e["id"]]
            for e in src["entries"]
            if e["category"] == "external_howto" and e["id"] in merged_by_id
        ]
        if howto_lines:
            with open(os.path.join(mod_dir, "游玩指南.txt"), "w", encoding="utf-8", newline="\r\n") as f:
                f.write("\n".join(howto_lines) + "\n")
        cred_lines = [
            merged_by_id[e["id"]]
            for e in src["entries"]
            if e["category"] == "external_credits" and e["id"] in merged_by_id
        ]
        if cred_lines:
            with open(os.path.join(mod_dir, "制作人员.txt"), "w", encoding="utf-8", newline="\r\n") as f:
                f.write("\n".join(cred_lines) + "\n")

    print(f"[merge] Wrote ui.json ({len(ui_out)} keys), dialogue.json ({len(blocks_out)} blocks / {sum(len(v) for v in blocks_out.values())} lines), _source_snapshot.json")
    print(f"[QA] Result: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


def merge_delta(mod_dir: str, game_dir: Optional[str]) -> int:
    mod_dir, resolved_game = sync_update.resolve_mod_and_game_dirs(mod_dir, game_dir)
    trans_dir = os.path.join(mod_dir, "translations")
    report_dir = os.path.join(mod_dir, "update_reports")
    delta_path = os.path.join(report_dir, "new_or_changed.json")
    latest_snap_path = os.path.join(report_dir, "_latest_story_snapshot.json")

    if os.path.isfile(latest_snap_path):
        with open(latest_snap_path, "r", encoding="utf-8") as f:
            latest = json.load(f)
    else:
        latest = sync_update.extract_story_from_game(resolved_game)

    ui_old_raw = sync_update.load_json_if_exists(os.path.join(trans_dir, "ui.json"))
    dlg_old_raw = sync_update.load_json_if_exists(os.path.join(trans_dir, "dialogue.json"))
    ui_old = ui_old_raw.get("entries", ui_old_raw) if isinstance(ui_old_raw, dict) else {}
    dlg_old = dlg_old_raw.get("blocks", dlg_old_raw) if isinstance(dlg_old_raw, dict) else {}

    delta_ui: Dict[str, str] = {}
    delta_dlg: Dict[Tuple[str, int], str] = {}
    if os.path.isfile(delta_path):
        with open(delta_path, "r", encoding="utf-8") as f:
            delta = json.load(f)
        for item in delta.get("ui_new_or_changed", []):
            if item.get("zh", "").strip():
                delta_ui[item["key"]] = item["zh"].strip()
        for item in delta.get("dialogue_new_or_changed", []):
            if item.get("zh", "").strip():
                delta_dlg[(item["block"], int(item["index"]))] = item["zh"].strip()

    # Build global hash map from existing dialogue
    global_by_hash: Dict[str, str] = {}
    for items in dlg_old.values():
        if not isinstance(items, list):
            continue
        for it in items:
            if isinstance(it, dict) and it.get("ru_sha256") and it.get("zh"):
                global_by_hash.setdefault(it["ru_sha256"].lower(), it["zh"])

    ui_new: Dict[str, Dict[str, Any]] = collections.OrderedDict()
    untranslated_ui = 0
    for key, info in latest["ui"].items():
        if key in delta_ui:
            zh = delta_ui[key]
        else:
            ex = ui_old.get(key)
            zh = ex if isinstance(ex, str) else (ex.get("zh", "") if isinstance(ex, dict) else "")
        if not zh:
            untranslated_ui += 1
        ui_new[key] = {"zh": zh, "ru_sha256": info["ru_sha256"]}

    blocks_new: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()
    untranslated_dlg = 0
    for bk, lines in latest["blocks"].items():
        ex_lines = dlg_old.get(bk, [])
        ex_by_idx = {it.get("index", i): it for i, it in enumerate(ex_lines) if isinstance(it, dict)}
        ex_by_hash = {
            (it.get("ru_sha256") or "").lower(): it.get("zh", "")
            for it in ex_lines
            if isinstance(it, dict) and it.get("ru_sha256") and it.get("zh")
        }
        out_list: List[Dict[str, Any]] = []
        for ln in lines:
            idx = ln["index"]
            rhash = ln["ru_sha256"]
            zh = ""
            if (bk, idx) in delta_dlg:
                zh = delta_dlg[(bk, idx)]
            elif idx in ex_by_idx and ex_by_idx[idx].get("zh") and (
                not ex_by_idx[idx].get("ru_sha256") or ex_by_idx[idx]["ru_sha256"].lower() == rhash
            ):
                zh = ex_by_idx[idx]["zh"]
            elif rhash in ex_by_hash:
                zh = ex_by_hash[rhash]
            elif rhash in global_by_hash:
                zh = global_by_hash[rhash]
            elif idx in ex_by_idx and ex_by_idx[idx].get("zh"):
                zh = ex_by_idx[idx]["zh"]
            if not zh:
                untranslated_dlg += 1
            out_list.append({
                "index": idx,
                "speaker": ln["speaker"],
                "is_choice": ln["is_choice"],
                "choice_tag": ln["choice_tag"],
                "ru_sha256": rhash,
                "zh": zh,
            })
        blocks_new[bk] = out_list

    # Only save non-empty entries so runtime falls back cleanly for still-untranslated lines
    ui_save = collections.OrderedDict((k, v) for k, v in ui_new.items() if v["zh"])
    blocks_save = collections.OrderedDict(
        (bk, [x for x in lst if x["zh"]]) for bk, lst in blocks_new.items()
    )

    errors, warnings = run_qa(ui_save, blocks_save)
    for w in warnings:
        print("[QA WARN] " + w)
    for e in errors:
        print("[QA ERROR] " + e)

    os.makedirs(trans_dir, exist_ok=True)
    with open(os.path.join(trans_dir, "ui.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(
            {"schema_version": "1.0", "story_sha256": latest["story_sha256"], "entries": ui_save},
            f, ensure_ascii=False, indent=2
        )
    with open(os.path.join(trans_dir, "dialogue.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(
            {"schema_version": "1.0", "story_sha256": latest["story_sha256"], "blocks": blocks_save},
            f, ensure_ascii=False, indent=2
        )
    with open(os.path.join(trans_dir, "_source_snapshot.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(latest, f, ensure_ascii=False, indent=2)

    print(
        f"[merge_delta] Merged {len(delta_ui)} UI + {len(delta_dlg)} dialogue updates. "
        f"Remaining untranslated: UI={untranslated_ui}, dialogue={untranslated_dlg}. "
        f"QA: {len(errors)} error(s), {len(warnings)} warning(s)."
    )
    return 1 if errors else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Merge and QA-validate Soup for Four zh-CN translations.")
    ap.add_argument("--shards-dir", default=None, help="Directory containing shard1..4 JSON files (Full Build mode)")
    ap.add_argument("--merged-file", default=None, help="Single merged JSON file keyed by entry_id (Full Build mode)")
    ap.add_argument("--source", default=None, help="Path to source_strings.json (required with --shards-dir/--merged-file)")
    ap.add_argument("--glossary", default=None, help="Optional path to glossary_locked.json")
    ap.add_argument("--merge-delta", action="store_true", help="Merge update_reports/new_or_changed.json into translations/")
    ap.add_argument("--mod-dir", default=None, help="Path to SoupForFour_zhCN directory")
    ap.add_argument("--game-dir", default=None, help="Path to SoupForFour game root directory")
    ap.add_argument("--write-docs", action="store_true", help="Also emit 游玩指南.txt and 制作人员.txt in Full Build mode")
    args = ap.parse_args()

    mod_dir = os.path.abspath(args.mod_dir) if args.mod_dir else os.path.dirname(SCRIPT_DIR)
    if args.shards_dir or args.merged_file:
        if not args.source:
            ap.error("--source is required when using --shards-dir or --merged-file")
        return build_from_shards(args.shards_dir, args.merged_file, args.source, args.glossary, mod_dir, args.write_docs)
    return merge_delta(mod_dir, args.game_dir)


if __name__ == "__main__":
    sys.exit(main())
