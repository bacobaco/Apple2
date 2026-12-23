#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dsk_bridge.py - Pont JSON entre l'extension Antigravity IDE, list_cat.py et disk_forensics.py.

Commandes :
    python dsk_bridge.py inspect <chemin> [--deleted]
    python dsk_bridge.py preview <chemin> <index> [--deleted]
    python dsk_bridge.py export  <chemin> <index> <sortie> [--deleted] [--text]
    python dsk_bridge.py unit    <chemin> <track> <sector> [--block N] [--base XXXX] [--deleted]
    python dsk_bridge.py search  <chemin> <requete> [--hex] [--deleted]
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
import disk_forensics as df  # noqa: E402


def _analyze_dos33_from_bytes(disk, dsk_path, dos_order=False, show_deleted=False, run_check=True):
    """Analyse une image DOS 3.3 (16 secteurs/piste) deja chargee en memoire."""
    vtoc = lc.read_sector(disk, 17, 0)
    cat_track = vtoc[0x01]
    cat_sector = vtoc[0x02]
    volume = vtoc[0x06]
    tracks = vtoc[0x34] or 35
    sectors_per_track = vtoc[0x35] or 16
    bytes_per_sector = struct.unpack("<H", vtoc[0x36:0x38])[0] or 256

    entries = []
    all_active_entries = []
    seen_active_names = set()
    duplicate_names = []
    visited_cat = set()

    while cat_track != 0 and (cat_track, cat_sector) not in visited_cat:
        if cat_track >= tracks or cat_sector >= sectors_per_track:
            break
        visited_cat.add((cat_track, cat_sector))
        cat = lc.read_sector(disk, cat_track, cat_sector, sectors_per_track)
        if len(cat) < 256:
            break
        for i in range(7):
            off = 0x0B + i * 35
            ts_track = cat[off]
            ts_sector = cat[off + 1]
            if ts_track == 0:
                continue

            is_deleted = (ts_track == 0xFF)
            if is_deleted and not show_deleted:
                continue

            type_byte = cat[off + 2]
            locked = "*" if (type_byte & 0x80) else " "
            type_str = lc.FILE_TYPES.get(type_byte & 0x7F, "?")

            raw_name = cat[off + 3:off + 32] if is_deleted else cat[off + 3:off + 33]
            name = "".join(
                chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else " "
                for b in raw_name
            ).strip()
            sectors = struct.unpack("<H", cat[off + 33:off + 35])[0]

            if not is_deleted:
                if name in seen_active_names:
                    duplicate_names.append(name)
                    continue
                seen_active_names.add(name)

            orig_ts_track = cat[off + 32] if is_deleted else ts_track
            hdr = None if is_deleted else lc.get_program_header(disk, ts_track, ts_sector, type_str, tracks, sectors_per_track)

            load_addr = hdr["load_addr"] if hdr else None
            byte_len = hdr["byte_len"] if hdr else None
            over_dos = bool(
                load_addr is not None and byte_len is not None and (load_addr + byte_len > lc.DOS_BUFFER_LIMIT)
            )

            info_str = ""
            if is_deleted:
                info_str = f"[DEL orig T{orig_ts_track:02d}/S{ts_sector:02d}]"
            elif load_addr is not None:
                info_str = f"${load_addr:04X} ({byte_len} o)"
                if over_dos:
                    info_str += " [>$9600]"
            elif byte_len is not None:
                info_str = f"({byte_len} o)"

            entry = {
                "locked": locked,
                "name": name,
                "type": type_str,
                "sectors": sectors,
                "deleted": is_deleted,
                "ts_track": ts_track,
                "orig_ts_track": orig_ts_track,
                "ts_sector": ts_sector,
                "ts": "DEL" if is_deleted else f"T{ts_track:02d}/S{ts_sector:02d}",
                "load_addr": f"${load_addr:04X}" if load_addr is not None else None,
                "byte_len": byte_len,
                "over_dos_limit": over_dos,
                "info": info_str,
            }
            if not is_deleted:
                all_active_entries.append(entry)
            entries.append(entry)

        cat_track = cat[0x01]
        cat_sector = cat[0x02]

    free_sectors, track_maps, used_in_vtoc = lc.count_free_sectors(vtoc, tracks, sectors_per_track)
    total_sectors = tracks * sectors_per_track
    used_sectors = total_sectors - free_sectors

    check_report = None
    if run_check:
        sector_owners = {}
        overlaps = []
        missing_in_vtoc = []
        ts_errors = []
        dos_limit_warnings = []

        for e in all_active_entries:
            ts_secs, data_secs, errs = lc.collect_file_sectors(
                disk, e["ts_track"], e["ts_sector"], tracks, sectors_per_track
            )
            for err in errs:
                ts_errors.append(f"{e['name']}: {err}")
            for sec in ts_secs + data_secs:
                if sec in sector_owners:
                    overlaps.append(f"T{sec[0]:02d}/S{sec[1]:02d} ({sector_owners[sec]} & {e['name']})")
                else:
                    sector_owners[sec] = e["name"]
                if sec not in used_in_vtoc:
                    missing_in_vtoc.append(f"T{sec[0]:02d}/S{sec[1]:02d} ({e['name']})")
            if e["over_dos_limit"]:
                end_addr = int(e["load_addr"][1:], 16) + e["byte_len"] - 1
                dos_limit_warnings.append(
                    f"{e['name']} ({e['load_addr']}..${end_addr:04X} > $95FF)"
                )

        system_tracks = {0, 1, 2, 17}
        orphaned = sorted(
            sec for sec in used_in_vtoc
            if sec[0] not in system_tracks and sec not in sector_owners
        )
        check_report = {
            "ok": not (overlaps or missing_in_vtoc or ts_errors or orphaned or duplicate_names),
            "duplicate_catalog_names": duplicate_names,
            "overlapping_sectors": overlaps,
            "missing_vtoc_marks": missing_in_vtoc,
            "orphaned_vtoc_sectors": [f"T{t:02d}/S{s:02d}" for t, s in orphaned],
            "ts_errors": ts_errors,
            "over_dos_9600_warnings": dos_limit_warnings,
        }

    return {
        "filesystem": "DOS 3.3",
        "dos_order": dos_order,
        "unit_label": "Secteurs",
        "disk": os.path.basename(dsk_path),
        "path": os.path.abspath(dsk_path),
        "volume": volume,
        "tracks": tracks,
        "sectors_per_track": sectors_per_track,
        "bytes_per_sector": bytes_per_sector,
        "total_sectors": total_sectors,
        "used_sectors": used_sectors,
        "free_sectors": free_sectors,
        "free_bytes": free_sectors * bytes_per_sector,
        "total_bytes": total_sectors * bytes_per_sector,
        "entries": entries,
        "track_maps": track_maps,
        "check": check_report,
    }


def _analyze_universal(dsk_path, show_deleted=False, run_check=True):
    """Charge n'importe quel conteneur (.dsk/.do/.po/.d13/.2mg/.hdv/.img/.nib/.woz) et detecte son FS."""
    if not os.path.exists(dsk_path):
        raise FileNotFoundError(f"Fichier introuvable : '{dsk_path}'")

    logical, container_meta, hint_ext, raw_bytes = df.load_disk_container(dsk_path)
    if len(logical) < 256:
        raise ValueError(f"Image disquette trop petite ({len(logical)} octets)")

    # 1. DOS 3.2 (13 secteurs/piste)
    if hint_ext == "d13" or (len(logical) == 35 * 13 * 256 and df.is_valid_dos32_13(logical)):
        if df.is_valid_dos32_13(logical):
            res = df.analyze_dos32(logical, dsk_path, show_deleted=show_deleted)
            return res, logical, container_meta, raw_bytes

    # 2. ProDOS (si .po/.hdv/.img ou entete ProDOS detecte)
    if hint_ext in ("po", "hdv", "img") and lc.is_valid_prodos_volume(logical, dos_order=False):
        res = lc.analyze_prodos(logical, dsk_path, dos_order=False, show_deleted=show_deleted, run_check=run_check)
        return res, logical, container_meta, raw_bytes

    if lc.is_valid_dos33_vtoc(logical):
        res = _analyze_dos33_from_bytes(logical, dsk_path, dos_order=False, show_deleted=show_deleted, run_check=run_check)
        return res, logical, container_meta, raw_bytes

    if lc.is_valid_prodos_volume(logical, dos_order=True):
        res = lc.analyze_prodos(logical, dsk_path, dos_order=True, show_deleted=show_deleted, run_check=run_check)
        return res, logical, container_meta, raw_bytes

    if lc.is_valid_prodos_volume(logical, dos_order=False):
        res = lc.analyze_prodos(logical, dsk_path, dos_order=False, show_deleted=show_deleted, run_check=run_check)
        return res, logical, container_meta, raw_bytes

    # 3. Tentative de desentrelacement .po -> DOS 3.3
    if len(logical) == 35 * 16 * 256:
        disk_dos = lc.deinterleave_po_to_dos(logical)
        if lc.is_valid_dos33_vtoc(disk_dos):
            res = _analyze_dos33_from_bytes(disk_dos, dsk_path, dos_order=True, show_deleted=show_deleted, run_check=run_check)
            return res, disk_dos, container_meta, raw_bytes

    # 4. Apple Pascal (UCSD Pascal)
    if df.is_valid_pascal_volume(logical, dos_order=False):
        res = df.analyze_pascal(logical, dsk_path, dos_order=False)
        return res, logical, container_meta, raw_bytes
    if df.is_valid_pascal_volume(logical, dos_order=True):
        res = df.analyze_pascal(logical, dsk_path, dos_order=True)
        return res, logical, container_meta, raw_bytes

    # 5. Fallback Brut / Custom / Protege (permet toujours d'explorer les secteurs/pistes !)
    spt = 13 if hint_ext == "d13" else 16
    res = df.analyze_raw_fallback(logical, dsk_path, spt=spt, container_meta=container_meta)
    return res, logical, container_meta, raw_bytes


def _compute_boot_info(disk, res):
    """Analyse detaillee du secteur de boot (T0/S0 ou Bloc 0) avec desassemblage 6502."""
    is_block_fs = res["filesystem"] in ("ProDOS", "Apple Pascal")
    if is_block_fs:
        sec = lc.read_prodos_block(disk, 0, dos_order=res.get("dos_order", False))
        label = f"Bloc 0 (Boot {res['filesystem']})"
    else:
        sec = lc.read_sector(disk, 0, 0, res.get("sectors_per_track", 16))
        label = f"T00/S00 (Boot {res['filesystem']})"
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
            if len(cur) >= 4:
                hint_strings.append("".join(cur).strip())
            cur = []
    if len(cur) >= 4:
        hint_strings.append("".join(cur).strip())

    seen = set()
    clean_hints = []
    for s in hint_strings:
        if s and s not in seen:
            seen.add(s)
            clean_hints.append(s)

    hex_head = " ".join(f"{b:02X}" for b in sec[:32])
    boot_hex_full = lc.format_hex_dump(sec, base_addr=0x0800, max_bytes=len(sec))
    boot_disasm = lc.disassemble_6502(sec, base_addr=0x0800, max_lines=300) if nonzero > 0 else "(secteur vide)"
    return {
        "label": label,
        "present": nonzero > 0,
        "nonzero_bytes": nonzero,
        "size": len(sec),
        "first_byte": f"${first_byte:02X}",
        "hex_head": hex_head,
        "hex_full": boot_hex_full,
        "disasm": boot_disasm,
        "strings": clean_hints[:12],
    }


def _collect_owner_map(disk, res):
    """Associe chaque secteur (DOS/Raw) ou bloc (ProDOS/Pascal) a son fichier proprietaire."""
    if "sector_owners" in res and "file_sectors" in res:
        return res["sector_owners"], res["file_sectors"]

    owners = {}
    file_sectors = {}
    is_prodos = res["filesystem"] == "ProDOS"
    tracks = res.get("tracks", 35)
    spt = res.get("sectors_per_track", 16)

    for idx, entry in enumerate(res["entries"]):
        if entry.get("deleted"):
            continue
        if is_prodos:
            kp = entry.get("key_ptr", 0)
            stype = entry.get("storage_type", 1)
            blks = []
            if kp:
                blks.append((kp, "idx"))
                dos_order = res.get("dos_order", False)
                if stype == 2:
                    ib = lc.read_prodos_block(disk, kp, dos_order=dos_order)
                    if len(ib) == 512:
                        for i in range(256):
                            b = ib[i] | (ib[256 + i] << 8)
                            if b:
                                blks.append((b, "data"))
                elif stype == 3:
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
                elif stype == 1:
                    blks = [(kp, "data")]
            file_sectors[str(idx)] = [[b, role] for b, role in blks]
            for b, role in blks:
                key = str(b)
                if key not in owners:
                    owners[key] = {"index": idx, "name": entry["name"], "role": role}
        elif res["filesystem"].startswith("DOS 3."):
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
    if not res["filesystem"].startswith("DOS 3."):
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


def _enrich_entries(res):
    is_prodos = res["filesystem"] == "ProDOS"
    bps = res.get("bytes_per_sector", 256)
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

        alloc_bytes = (e.get("sectors") or 0) * bps
        item["alloc_bytes"] = alloc_bytes
        item["slack_bytes"] = max(0, alloc_bytes - byte_len) if (byte_len is not None and alloc_bytes) else None

        item["storage_label"] = ""
        if is_prodos:
            stype = e.get("storage_type", 0)
            st_map = {1: "Seedling", 2: "Sapling", 3: "Tree", 5: "Extended", 0x0D: "Dir"}
            item["storage_label"] = st_map.get(stype, f"0x{stype:02X}")
        enriched.append(item)
    return enriched


def _extract_universal_entry(disk, res, entry):
    """Extrait le contenu binaire d'une entree quel que soit le filesystem (DOS 3.3/3.2, ProDOS, Pascal)."""
    fs = res["filesystem"]
    if fs == "Apple Pascal":
        dos_order = res.get("dos_order", False)
        sb = entry.get("pascal_start", 0)
        eb = entry.get("pascal_end", 0)
        buf = bytearray()
        for b in range(sb, eb):
            buf.extend(lc.read_prodos_block(disk, b, dos_order=dos_order))
        blen = entry.get("byte_len")
        payload = bytes(buf[:blen]) if blen is not None else bytes(buf)
        return {"raw": bytes(buf), "payload": payload, "load_addr": None, "byte_len": len(payload), "warnings": []}

    if fs == "DOS 3.2 (13-sect)":
        tracks = res.get("tracks", 35)
        spt = 13
        _, data_secs, errs = lc.collect_file_sectors(disk, entry["ts_track"], entry["ts_sector"], tracks, spt)
        raw = bytearray()
        for t, s in data_secs:
            raw.extend(lc.read_sector(disk, t, s, spt))
        ftype = entry["type"]
        load_addr = None
        payload = bytes(raw)
        if ftype == "B" and len(raw) >= 4:
            load_addr, blen = struct.unpack("<HH", raw[0:4])
            payload = bytes(raw[4:4 + blen])
        elif ftype in ("A", "I") and len(raw) >= 2:
            blen = struct.unpack("<H", raw[0:2])[0]
            payload = bytes(raw[2:2 + blen])
        return {"raw": bytes(raw), "payload": payload, "load_addr": load_addr, "byte_len": len(payload), "warnings": errs}

    return lc.extract_file_content(disk, res, entry)


def cmd_inspect(dsk_path, show_deleted=False):
    res, disk, container_meta, raw_bytes = _analyze_universal(dsk_path, show_deleted=show_deleted, run_check=True)
    prodos_vol_meta = df.extract_prodos_extra_meta(disk, res)
    dos_system = df.analyze_dos33_system(disk, res)

    sha256_full = hashlib.sha256(raw_bytes).hexdigest().upper()
    sha256_short = sha256_full[:16]
    md5_hex = hashlib.md5(raw_bytes).hexdigest().upper()
    crc_hex = df.crc32_hex(raw_bytes)
    host_size = os.path.getsize(dsk_path)

    entries = _enrich_entries(res)
    owners, file_sectors = _collect_owner_map(disk, res)
    boot_info = _compute_boot_info(disk, res)
    vtoc_meta = _get_dos33_vtoc_meta(disk, res)
    phantom_sectors, hidden_map = df.scan_phantom_sectors(disk, res, owners)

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

    hgr_candidates = []
    for e in entries:
        if e["deleted"]:
            continue
        bl = e.get("byte_len") or 0
        if e["type"] in ("B", "BIN", "FOTO") and (8184 <= bl <= 8192 or 16376 <= bl <= 16384):
            hgr_candidates.append(e["index"])

    return {
        "ok": True,
        "disk": res["disk"],
        "path": res["path"],
        "host_size": host_size,
        "sha256_short": sha256_short,
        "sha256_full": sha256_full,
        "md5": md5_hex,
        "crc32": crc_hex,
        "container_meta": container_meta,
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
        "hidden_map": hidden_map,
        "phantom_sectors": phantom_sectors,
        "phantom_count": len(phantom_sectors),
        "check": res["check"],
        "boot_info": boot_info,
        "vtoc_meta": vtoc_meta,
        "prodos_meta": prodos_vol_meta,
        "dos_system": dos_system,
        "type_counts": sorted(type_counts.values(), key=lambda x: (-x["units"], x["type"])),
        "memory_segments": memory_segments,
    }


def cmd_preview(dsk_path, file_index, show_deleted=False):
    res, disk, _, _ = _analyze_universal(dsk_path, show_deleted=show_deleted, run_check=False)
    df.extract_prodos_extra_meta(disk, res)

    if file_index < 0 or file_index >= len(res["entries"]):
        raise IndexError(f"Index de fichier invalide : {file_index}")

    entry = res["entries"][file_index]
    ext = _extract_universal_entry(disk, res, entry)
    payload = ext["payload"]
    ftype = entry["type"]
    load_addr = ext["load_addr"]
    base_addr = load_addr if load_addr is not None else 0x0800
    is_hgr_likely = (ftype in ("B", "BIN", "FOTO") and (8184 <= len(payload) <= 8192 or 16376 <= len(payload) <= 16384))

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
    elif ftype in ("T", "TXT", "TEXT"):
        primary_mode = "text"
        primary_label = "Texte Apple II"
        primary_text = lc.decode_apple_text(payload)
    elif ftype in ("B", "BIN", "SYS", "CODE", "CMD", "S16"):
        primary_mode = "disasm"
        primary_label = "Desassemblage 6502"
        primary_text = lc.disassemble_6502(payload, base_addr=base_addr, max_lines=4000)
    else:
        primary_mode = "text"
        primary_label = f"Apercu ({ftype})"
        primary_text = lc.decode_apple_text(payload)

    max_hex_bytes = min(len(payload), 65536)
    hex_text = lc.format_hex_dump(payload[:max_hex_bytes], base_addr=base_addr, max_bytes=max_hex_bytes)
    if len(payload) > max_hex_bytes:
        hex_text += f"\n... (tronque a {max_hex_bytes} / {len(payload)} octets)"

    strings_text = lc.extract_ascii_strings(payload, min_len=4)
    disasm_text = primary_text if primary_mode == "disasm" else lc.disassemble_6502(payload, base_addr=base_addr, max_lines=2500)

    hgr_b64 = None
    if len(payload) >= 512 and ftype in ("B", "BIN", "FOTO", "GRAF", "SYS"):
        hgr_raw = (payload[:8192] + b"\x00" * max(0, 8192 - len(payload)))
        hgr_b64 = base64.b64encode(hgr_raw).decode("ascii")

    ts_list = []
    if res["filesystem"].startswith("DOS 3.") and not entry["deleted"]:
        ts_secs, data_secs, _ = lc.collect_file_sectors(
            disk, entry["ts_track"], entry["ts_sector"],
            res.get("tracks", 35), res.get("sectors_per_track", 16),
        )
        ts_list = [f"T{t:02d}/S{s:02d}" for t, s in ts_secs] + [f"T{t:02d}/S{s:02d}" for t, s in data_secs]

    end_addr = (load_addr + len(payload) - 1) if (load_addr is not None and len(payload) > 0) else load_addr
    fp = df.analyze_6502_fingerprint(payload, base_addr=base_addr) if ftype in ("B", "BIN", "SYS", "CODE", "CMD", "S16") else {"entropy": 0.0, "ascii_pct": 0.0, "hits": []}
    if not fp["entropy"] and payload:
        fp_basic = df.analyze_6502_fingerprint(payload[:4096], base_addr=base_addr)
        fp["entropy"] = fp_basic["entropy"]
        fp["ascii_pct"] = fp_basic["ascii_pct"]

    bps = res.get("bytes_per_sector", 256)
    alloc_bytes = (entry.get("sectors") or 0) * bps
    slack_bytes = max(0, alloc_bytes - len(payload)) if alloc_bytes else 0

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
        "alloc_bytes": alloc_bytes,
        "slack_bytes": slack_bytes,
        "crc32": df.crc32_hex(payload),
        "sha256_short": hashlib.sha256(payload).hexdigest()[:16].upper(),
        "entropy": fp["entropy"],
        "ascii_pct": fp["ascii_pct"],
        "apple2_hits": fp["hits"],
        "created": entry.get("created") or entry.get("mod_date") or "",
        "modified": entry.get("modified") or "",
        "access": entry.get("access") or "",
        "storage_label": entry.get("storage_label") or "",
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
    res, disk, _, _ = _analyze_universal(dsk_path, show_deleted=show_deleted, run_check=False)
    if file_index < 0 or file_index >= len(res["entries"]):
        raise IndexError(f"Index de fichier invalide : {file_index}")
    entry = res["entries"][file_index]
    ext = _extract_universal_entry(disk, res, entry)
    payload = ext["payload"]
    ftype = entry["type"]
    if as_text:
        if ftype in ("A", "BAS"):
            txt = lc.detokenize_applesoft(payload)
        elif ftype in ("I", "INT"):
            txt = lc.detokenize_sc_assembler(payload) if lc.is_sc_assembler_source(payload) else lc.detokenize_integer_basic(payload)
        elif ftype in ("T", "TXT", "TEXT"):
            txt = lc.decode_apple_text(payload)
        elif ftype in ("B", "BIN", "SYS", "CODE"):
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


def cmd_unit(dsk_path, track, sector, block=None, base_addr=0x0800, show_deleted=False):
    res, disk, _, _ = _analyze_universal(dsk_path, show_deleted=show_deleted, run_check=False)
    owners, _ = _collect_owner_map(disk, res)
    return df.read_disk_unit(disk, res, owners, track=track, sector=sector, block=block, base_addr=base_addr)


def cmd_search(dsk_path, query, is_hex=False, show_deleted=False):
    res, disk, _, _ = _analyze_universal(dsk_path, show_deleted=show_deleted, run_check=False)
    owners, _ = _collect_owner_map(disk, res)
    return df.search_disk_raw(disk, res, owners, query=query, is_hex=is_hex)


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
    is_hex = "--hex" in args

    block = None
    base_addr = 0x0800
    pos = []
    i = 1
    while i < len(args):
        a = args[i]
        if a in ("--deleted", "--text", "--hex"):
            i += 1
        elif a == "--block" and i + 1 < len(args):
            block = int(args[i + 1])
            i += 2
        elif a == "--base" and i + 1 < len(args):
            base_addr = int(args[i + 1], 16)
            i += 2
        else:
            pos.append(a)
            i += 1

    try:
        if cmd == "inspect" and len(pos) >= 1:
            out = cmd_inspect(pos[0], show_deleted=show_deleted)
        elif cmd == "preview" and len(pos) >= 2:
            out = cmd_preview(pos[0], int(pos[1]), show_deleted=show_deleted)
        elif cmd == "export" and len(pos) >= 3:
            out = cmd_export(pos[0], int(pos[1]), pos[2], show_deleted=show_deleted, as_text=as_text)
        elif cmd == "unit" and len(pos) >= 3:
            out = cmd_unit(pos[0], int(pos[1]), int(pos[2]), block=block, base_addr=base_addr, show_deleted=show_deleted)
        elif cmd == "search" and len(pos) >= 2:
            out = cmd_search(pos[0], pos[1], is_hex=is_hex, show_deleted=show_deleted)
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
