#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dsk_bridge.py - Pont JSON entre l'extension Antigravity IDE et list_cat.py.

Commandes :
    python dsk_bridge.py inspect <chemin.dsk> [--deleted]
    python dsk_bridge.py preview <chemin.dsk> <index> [--deleted]
    python dsk_bridge.py export  <chemin.dsk> <index> <sortie> [--deleted] [--text]
"""

import base64
import hashlib
import json
import os
import struct
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import list_cat as lc  # noqa: E402


def _load_disk_bytes(dsk_path, res):
    """Charge l'image disque dans l'ordre attendu par list_cat.extract_file_content."""
    with open(dsk_path, "rb") as f:
        disk = f.read()
    ext = os.path.splitext(dsk_path)[1].lower()
    if res["filesystem"] == "DOS 3.3":
        if ext == ".po" and not lc.is_valid_dos33_vtoc(disk):
            disk = lc.deinterleave_po_to_dos(disk)
        elif not lc.is_valid_dos33_vtoc(disk):
            disk_dos = lc.deinterleave_po_to_dos(disk)
            if lc.is_valid_dos33_vtoc(disk_dos):
                disk = disk_dos
    return disk


def _compute_boot_info(disk, res):
    """Analyse rapide du secteur de boot (T0/S0 ou Bloc 0)."""
    is_prodos = res["filesystem"] == "ProDOS"
    if is_prodos:
        sec = lc.read_prodos_block(disk, 0, dos_order=res.get("dos_order", False))
        label = "Bloc 0 (Boot ProDOS)"
    else:
        sec = lc.read_sector(disk, 0, 0, res.get("sectors_per_track", 16))
        label = "T00/S00 (Boot DOS 3.3)"
    if not sec:
        return {"label": label, "present": False, "first_byte": None, "summary": "Secteur illisible"}

    nonzero = sum(1 for b in sec if b != 0)
    first_byte = sec[0]
    hint_strings = []
    cur = []
    for b in sec[:512]:
        c = b & 0x7F
        if 32 <= c <= 126:
            cur.append(chr(c))
        else:
            if len(cur) >= 5:
                hint_strings.append("".join(cur).strip())
            cur = []
    if len(cur) >= 5:
        hint_strings.append("".join(cur).strip())

    # Deduplication simple en conservant l'ordre
    seen = set()
    clean_hints = []
    for s in hint_strings:
        if s and s not in seen:
            seen.add(s)
            clean_hints.append(s)

    hex_head = " ".join(f"{b:02X}" for b in sec[:32])
    return {
        "label": label,
        "present": nonzero > 0,
        "nonzero_bytes": nonzero,
        "size": len(sec),
        "first_byte": f"${first_byte:02X}",
        "hex_head": hex_head,
        "strings": clean_hints[:8],
    }


def _collect_owner_map(disk, res):
    """Associe chaque secteur (DOS 3.3) ou bloc (ProDOS) a son fichier proprietaire."""
    owners = {}
    file_sectors = {}
    is_prodos = res["filesystem"] == "ProDOS"
    tracks = res.get("tracks", 35)
    spt = res.get("sectors_per_track", 16)

    for idx, entry in enumerate(res["entries"]):
        if entry.get("deleted"):
            continue
        if is_prodos:
            # Pour ProDOS on stocke au moins le bloc cle / repertoire
            kp = entry.get("key_ptr", 0)
            stype = entry.get("storage_type", 1)
            blks = []
            if kp:
                blks.append((kp, "idx"))
                dos_order = res.get("dos_order", False)
                if stype == 2:  # Sapling
                    ib = lc.read_prodos_block(disk, kp, dos_order=dos_order)
                    if len(ib) == 512:
                        for i in range(256):
                            b = ib[i] | (ib[256 + i] << 8)
                            if b:
                                blks.append((b, "data"))
                elif stype == 3:  # Tree
                    mb = lc.read_prodos_block(disk, kp, dos_order=dos_order)
                    if len(mb) == 512:
                        for i in range(128):
                            ib_num = mb[i] | (mb[256 + i] << 8)
                            if not ib_num:
                                continue
                            blks.append((ib_num, "idx"))
                            ib = lc.read_prodos_block(disk, ib_num, dos_order=dos_order)
                            if len(ib) == 512:
                                for j in range(256):
                                    b = ib[j] | (ib[256 + j] << 8)
                                    if b:
                                        blks.append((b, "data"))
                elif stype == 1:  # Seedling
                    blks = [(kp, "data")]
            file_sectors[str(idx)] = [[b, role] for b, role in blks]
            for b, role in blks:
                key = str(b)
                if key not in owners:
                    owners[key] = {"index": idx, "name": entry["name"], "role": role}
        else:
            ts_secs, data_secs, _ = lc.collect_file_sectors(
                disk, entry["ts_track"], entry["ts_sector"], tracks, spt
            )
            coords = []
            for t, s in ts_secs:
                coords.append([t, s, "ts"])
                key = f"{t},{s}"
                if key not in owners:
                    owners[key] = {"index": idx, "name": entry["name"], "role": "ts"}
            for t, s in data_secs:
                coords.append([t, s, "data"])
                key = f"{t},{s}"
                if key not in owners:
                    owners[key] = {"index": idx, "name": entry["name"], "role": "data"}
            file_sectors[str(idx)] = coords

    return owners, file_sectors


def _get_dos33_vtoc_meta(disk, res):
    if res["filesystem"] != "DOS 3.3":
        return None
    vtoc = lc.read_sector(disk, 17, 0, res.get("sectors_per_track", 16))
    if len(vtoc) < 256:
        return None
    return {
        "dos_release": vtoc[0x03],
        "volume": vtoc[0x06],
        "max_ts_pairs": vtoc[0x27],
        "last_track_alloc": vtoc[0x30],
        "alloc_direction": "+1" if vtoc[0x31] == 1 else ("-1" if vtoc[0x31] == 0xFF else str(vtoc[0x31])),
        "tracks": vtoc[0x34],
        "sectors_per_track": vtoc[0x35],
        "bytes_per_sector": struct.unpack("<H", vtoc[0x36:0x38])[0],
        "first_catalog": f"T{vtoc[0x01]:02d}/S{vtoc[0x02]:02d}",
    }


def _enrich_entries(res, disk):
    """Ajoute l'index, l'adresse de fin et des infos d'affichage a chaque entree."""
    is_prodos = res["filesystem"] == "ProDOS"
    enriched = []
    for idx, e in enumerate(res["entries"]):
        item = dict(e)
        item["index"] = idx
        item["locked_bool"] = (e.get("locked") == "*")
        load_str = e.get("load_addr")
        byte_len = e.get("byte_len")
        if load_str and byte_len is not None:
            try:
                start = int(load_str[1:], 16)
                end = start + max(0, byte_len - 1) if byte_len > 0 else start
                item["load_addr_int"] = start
                item["end_addr_int"] = end
                item["end_addr"] = f"${end:04X}"
            except ValueError:
                item["load_addr_int"] = None
                item["end_addr_int"] = None
                item["end_addr"] = None
        else:
            item["load_addr_int"] = None
            item["end_addr_int"] = None
            item["end_addr"] = None
        item["storage_label"] = ""
        if is_prodos:
            stype = e.get("storage_type", 0)
            st_map = {1: "Seedling", 2: "Sapling", 3: "Tree", 5: "Extended", 0x0D: "Dir"}
            item["storage_label"] = st_map.get(stype, f"0x{stype:02X}")
        enriched.append(item)
    return enriched


def cmd_inspect(dsk_path, show_deleted=False):
    res = lc.analyze_disk(
        dsk_path,
        sort_by="disk",
        file_filter=None,
        show_details=True,
        show_deleted=show_deleted,
        run_check=True,
    )
    disk = _load_disk_bytes(dsk_path, res)
    sha256_short = hashlib.sha256(disk).hexdigest()[:16].upper()
    host_size = os.path.getsize(dsk_path)
    entries = _enrich_entries(res, disk)
    owners, file_sectors = _collect_owner_map(disk, res)
    boot_info = _compute_boot_info(disk, res)
    vtoc_meta = _get_dos33_vtoc_meta(disk, res)

    # Comptage par type
    type_counts = {}
    memory_segments = []
    locked_count = 0
    deleted_count = 0
    active_count = 0
    over_limit_count = 0

    for e in entries:
        if e["deleted"]:
            deleted_count += 1
            continue
        active_count += 1
        if e["locked_bool"]:
            locked_count += 1
        if e["over_dos_limit"]:
            over_limit_count += 1
        t = e["type"]
        if t not in type_counts:
            type_counts[t] = {"type": t, "count": 0, "units": 0, "bytes": 0}
        type_counts[t]["count"] += 1
        type_counts[t]["units"] += e["sectors"]
        type_counts[t]["bytes"] += e["byte_len"] or 0

        if e["load_addr_int"] is not None and e["byte_len"]:
            memory_segments.append({
                "index": e["index"],
                "name": e["name"],
                "type": e["type"],
                "start": e["load_addr_int"],
                "end": e["end_addr_int"],
                "size": e["byte_len"],
                "over_dos_limit": e["over_dos_limit"],
            })

    memory_segments.sort(key=lambda s: (s["start"], s["name"]))

    # Detections HGR probables
    hgr_candidates = []
    for e in entries:
        if e["deleted"]:
            continue
        bl = e.get("byte_len") or 0
        la = e.get("load_addr_int")
        if e["type"] in ("B", "BIN") and (8184 <= bl <= 8192):
            hgr_candidates.append(e["index"])

    payload = {
        "ok": True,
        "disk": res["disk"],
        "path": res["path"],
        "host_size": host_size,
        "sha256_short": sha256_short,
        "filesystem": res["filesystem"],
        "dos_order": res.get("dos_order", False),
        "unit_label": res["unit_label"],
        "volume": res["volume"],
        "tracks": res["tracks"],
        "sectors_per_track": res["sectors_per_track"],
        "bytes_per_sector": res["bytes_per_sector"],
        "total_units": res["total_sectors"],
        "used_units": res["used_sectors"],
        "free_units": res["free_sectors"],
        "free_bytes": res["free_bytes"],
        "total_bytes": res["total_bytes"],
        "active_count": active_count,
        "deleted_count": deleted_count,
        "locked_count": locked_count,
        "over_limit_count": over_limit_count,
        "hgr_candidates": hgr_candidates,
        "entries": entries,
        "track_maps": res["track_maps"],
        "sector_owners": owners,
        "file_sectors": file_sectors,
        "check": res["check"],
        "boot_info": boot_info,
        "vtoc_meta": vtoc_meta,
        "type_counts": sorted(type_counts.values(), key=lambda x: (-x["units"], x["type"])),
        "memory_segments": memory_segments,
    }
    return payload


def cmd_preview(dsk_path, file_index, show_deleted=False):
    res = lc.analyze_disk(
        dsk_path,
        sort_by="disk",
        file_filter=None,
        show_details=True,
        show_deleted=show_deleted,
        run_check=False,
    )
    if file_index < 0 or file_index >= len(res["entries"]):
        raise IndexError(f"Index de fichier invalide : {file_index}")

    disk = _load_disk_bytes(dsk_path, res)
    entry = res["entries"][file_index]
    ext = lc.extract_file_content(disk, res, entry)
    payload = ext["payload"]
    ftype = entry["type"]
    load_addr = ext["load_addr"]
    base_addr = load_addr if load_addr is not None else 0x0800
    is_hgr_likely = (
        ftype in ("B", "BIN")
        and (8184 <= len(payload) <= 8192)
    )

    primary_mode = "text"
    primary_label = f"Texte ({ftype})"
    primary_text = ""

    if ext.get("dir_text") is not None:
        primary_mode = "dir"
        primary_label = "Repertoire ProDOS"
        primary_text = ext["dir_text"]
    elif ftype in ("A", "BAS"):
        primary_mode = "basic"
        primary_label = "Applesoft BASIC"
        primary_text = lc.detokenize_applesoft(payload)
    elif ftype in ("I", "INT"):
        if lc.is_sc_assembler_source(payload):
            primary_mode = "scasm"
            primary_label = "Source S-C Assembler"
            primary_text = lc.detokenize_sc_assembler(payload)
        else:
            primary_mode = "intbasic"
            primary_label = "Integer BASIC"
            primary_text = lc.detokenize_integer_basic(payload)
    elif ftype in ("T", "TXT"):
        primary_mode = "text"
        primary_label = "Texte Apple II"
        primary_text = lc.decode_apple_text(payload)
    elif ftype in ("B", "BIN", "SYS"):
        primary_mode = "disasm"
        primary_label = "Desassemblage 6502"
        primary_text = lc.disassemble_6502(payload, base_addr=base_addr, max_lines=4000)
    else:
        primary_mode = "text"
        primary_label = f"Apercu ({ftype})"
        primary_text = lc.decode_apple_text(payload)

    # Limite raisonnable pour garder l'UI ultra-reactive
    max_hex_bytes = min(len(payload), 65536)
    hex_text = lc.format_hex_dump(payload[:max_hex_bytes], base_addr=base_addr, max_bytes=max_hex_bytes)
    if len(payload) > max_hex_bytes:
        hex_text += f"\n... (tronque a {max_hex_bytes} / {len(payload)} octets)"

    strings_text = lc.extract_ascii_strings(payload, min_len=4)
    disasm_text = primary_text if primary_mode == "disasm" else lc.disassemble_6502(payload, base_addr=base_addr, max_lines=2500)

    # Donnees brutes HGR (8192 octets max) pour rendu canvas cote webview
    hgr_b64 = None
    if len(payload) >= 512 and ftype in ("B", "BIN"):
        hgr_raw = (payload[:8192] + b"\x00" * max(0, 8192 - len(payload)))
        hgr_b64 = base64.b64encode(hgr_raw).decode("ascii")

    # Secteurs/blocs utilises par le fichier
    ts_list = []
    if res["filesystem"] == "DOS 3.3" and not entry["deleted"]:
        ts_secs, data_secs, _ = lc.collect_file_sectors(
            disk, entry["ts_track"], entry["ts_sector"],
            res.get("tracks", 35), res.get("sectors_per_track", 16),
        )
        ts_list = [f"T{t:02d}/S{s:02d}" for t, s in ts_secs] + [f"T{t:02d}/S{s:02d}" for t, s in data_secs]

    end_addr = (load_addr + len(payload) - 1) if (load_addr is not None and len(payload) > 0) else load_addr
    return {
        "ok": True,
        "index": file_index,
        "name": entry["name"],
        "type": ftype,
        "locked": entry.get("locked") == "*",
        "deleted": entry.get("deleted", False),
        "units": entry["sectors"],
        "unit_label": res["unit_label"],
        "ts": entry["ts"],
        "load_addr": f"${load_addr:04X}" if load_addr is not None else None,
        "end_addr": f"${end_addr:04X}" if end_addr is not None else None,
        "byte_len": len(payload),
        "raw_len": len(ext["raw"]),
        "over_dos_limit": entry.get("over_dos_limit", False),
        "warnings": ext.get("warnings", []),
        "primary_mode": primary_mode,
        "primary_label": primary_label,
        "primary_text": primary_text,
        "disasm_text": disasm_text,
        "hex_text": hex_text,
        "strings_text": strings_text,
        "is_hgr_likely": is_hgr_likely,
        "hgr_b64": hgr_b64,
        "sector_count_listed": len(ts_list),
        "sector_sample": ts_list[:64],
    }


def cmd_export(dsk_path, file_index, out_path, show_deleted=False, as_text=False):
    res = lc.analyze_disk(
        dsk_path,
        sort_by="disk",
        file_filter=None,
        show_details=True,
        show_deleted=show_deleted,
        run_check=False,
    )
    if file_index < 0 or file_index >= len(res["entries"]):
        raise IndexError(f"Index de fichier invalide : {file_index}")
    disk = _load_disk_bytes(dsk_path, res)
    entry = res["entries"][file_index]
    ext = lc.extract_file_content(disk, res, entry)
    payload = ext["payload"]
    ftype = entry["type"]
    if as_text:
        if ftype in ("A", "BAS"):
            txt = lc.detokenize_applesoft(payload)
        elif ftype in ("I", "INT"):
            txt = lc.detokenize_sc_assembler(payload) if lc.is_sc_assembler_source(payload) else lc.detokenize_integer_basic(payload)
        elif ftype in ("T", "TXT"):
            txt = lc.decode_apple_text(payload)
        elif ftype in ("B", "BIN", "SYS"):
            base_addr = ext["load_addr"] if ext["load_addr"] is not None else 0x0800
            txt = lc.disassemble_6502(payload, base_addr=base_addr, max_lines=20000)
        else:
            txt = lc.decode_apple_text(payload)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
        return {"ok": True, "path": out_path, "bytes": len(txt.encode("utf-8")), "mode": "text"}
    with open(out_path, "wb") as f:
        f.write(payload)
    return {"ok": True, "path": out_path, "bytes": len(payload), "mode": "binary"}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args:
        print(json.dumps({"ok": False, "error": "Commande manquante"}))
        sys.exit(1)

    cmd = args[0]
    show_deleted = "--deleted" in args
    as_text = "--text" in args
    pos = [a for a in args[1:] if not a.startswith("--")]

    try:
        if cmd == "inspect" and len(pos) >= 1:
            out = cmd_inspect(pos[0], show_deleted=show_deleted)
        elif cmd == "preview" and len(pos) >= 2:
            out = cmd_preview(pos[0], int(pos[1]), show_deleted=show_deleted)
        elif cmd == "export" and len(pos) >= 3:
            out = cmd_export(pos[0], int(pos[1]), pos[2], show_deleted=show_deleted, as_text=as_text)
        else:
            out = {"ok": False, "error": f"Arguments invalides : {args}"}
            print(json.dumps(out, ensure_ascii=False))
            sys.exit(1)
        print(json.dumps(out, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
