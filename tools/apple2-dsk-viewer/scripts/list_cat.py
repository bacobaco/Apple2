#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
list_cat.py - Utilitaire d'inspection de catalogue Apple II DOS 3.3 & ProDOS (.DSK / .DO / .PO).

Utilisation :
    python list_cat.py <fichier.dsk|.do|.po> [options]
    python list_cat.py --interface [fichier.dsk|.do|.po] [options]

Exemples :
    python list_cat.py AI-ASM.DSK
    python list_cat.py AI-ASM.DSK --details
    python list_cat.py D:/Emulateurs/AppleWin/contiki-apple2.po --details --check
    python list_cat.py AI-ASM.DSK --filter B --sort sectors
    python list_cat.py AI-ASM.DSK --check --map
    python list_cat.py AI-ASM.DSK --deleted
    python list_cat.py AI-ASM.DSK --json
    python list_cat.py --interface AI-ASM.DSK

Options :
    -h, --help                     Affiche cette aide
    --interface                    Lance l'interface graphique (Tkinter) avec tous les parametres
    -d, --details                  Affiche T/S ou bloc, adresse ($XXXX), taille exacte et alerte >$9600
    -s, --sort {disk,name,type,sectors}
                                   Trie les fichiers (ordre disque par defaut)
    -f, --filter {T,I,A,B,S,R,DIR,SYS,TXT,BIN,BAS}
                                   Filtre par type de fichier (DOS 3.3 ou ProDOS)
    -m, --map                      Affiche la carte VTOC / Bitmap d'occupation
    --deleted                      Inclut les entrees supprimees (masquees par defaut)
    --check                        Verifie la coherence VTOC/Bitmap <-> Catalogue
    --json                         Exporte le resultat au format JSON
"""

import argparse
import json
import os
import struct
import sys


FILE_TYPES = {
    0x00: "T",
    0x01: "I",
    0x02: "A",
    0x04: "B",
    0x08: "S",
    0x10: "R",
    0x20: "A",
    0x40: "B",
}

PRODOS_TYPES = {
    0x00: "UNK",
    0x01: "BAD",
    0x04: "TXT",
    0x06: "BIN",
    0x0F: "DIR",
    0x19: "ADB",
    0x1A: "AWP",
    0x1B: "ASP",
    0xB3: "S16",
    0xB5: "EXE",
    0xEF: "PAS",
    0xF0: "CMD",
    0xFA: "INT",
    0xFB: "IVR",
    0xFC: "BAS",
    0xFD: "VAR",
    0xFE: "REL",
    0xFF: "SYS",
}

PRODOS_TO_SHORT = {
    "TXT": "T",
    "BIN": "B",
    "BAS": "A",
    "INT": "I",
    "REL": "R",
}

# Correspondance secteur logique DOS 3.3 <-> ordre ProDOS (.po) sur disquette 5.25" (16 secteurs/piste)
PO_TO_DOS_SECTOR = [0, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 15]
DOS_TO_PO_SECTOR = [0, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 15]

DOS_BUFFER_LIMIT = 0x9600


def read_sector(disk, track, sector, sectors_per_track=16):
    """Lit un secteur de 256 octets."""
    offset = (track * sectors_per_track + sector) * 256
    if offset < 0 or offset + 256 > len(disk):
        return b""
    return disk[offset:offset + 256]


def read_prodos_block(disk, block, dos_order=False):
    """Lit un bloc ProDOS de 512 octets."""
    if not dos_order:
        off = block * 512
        if off < 0 or off + 512 > len(disk):
            return b""
        return disk[off:off + 512]
    # Conversion bloc ProDOS -> 2 secteurs DOS 3.3 (disquette 140 Ko)
    s0 = block * 2
    s1 = s0 + 1
    t0, sec0 = s0 // 16, PO_TO_DOS_SECTOR[s0 % 16]
    t1, sec1 = s1 // 16, PO_TO_DOS_SECTOR[s1 % 16]
    return read_sector(disk, t0, sec0) + read_sector(disk, t1, sec1)


def deinterleave_po_to_dos(disk):
    """Convertit une image .po (140 Ko) en ordre secteurs DOS 3.3."""
    if len(disk) != 35 * 16 * 256:
        return disk
    out = bytearray(len(disk))
    for t in range(35):
        for dos_s in range(16):
            po_s = DOS_TO_PO_SECTOR[dos_s]
            src_off = (t * 16 + po_s) * 256
            dst_off = (t * 16 + dos_s) * 256
            out[dst_off:dst_off + 256] = disk[src_off:src_off + 256]
    return bytes(out)


def is_valid_dos33_vtoc(disk):
    """Verifie de facon fiable si l'image (en ordre DOS) contient une VTOC DOS 3.3 valide."""
    if len(disk) < 35 * 16 * 256:
        return False
    vtoc = read_sector(disk, 17, 0)
    if len(vtoc) < 256:
        return False
    cat_t, cat_s = vtoc[0x01], vtoc[0x02]
    tracks = vtoc[0x34]
    spt = vtoc[0x35]
    bps = struct.unpack("<H", vtoc[0x36:0x38])[0]
    return (
        1 <= cat_t < 35
        and 0 <= cat_s < 16
        and tracks in (35, 40)
        and spt == 16
        and bps == 256
    )


def is_valid_prodos_volume(disk, dos_order=False):
    """Verifie si l'image contient un en-tete de repertoire racine ProDOS en bloc 2."""
    b2 = read_prodos_block(disk, 2, dos_order=dos_order)
    if len(b2) < 512:
        return False
    storage_type = (b2[4] & 0xF0) >> 4
    name_len = b2[4] & 0x0F
    entry_len = b2[0x23]
    entries_per_blk = b2[0x24]
    total_blocks = struct.unpack("<H", b2[0x29:0x2B])[0]
    return (
        storage_type == 0x0F
        and 1 <= name_len <= 15
        and entry_len == 0x27
        and entries_per_blk == 0x0D
        and 280 <= total_blocks <= 65535
    )


def count_free_sectors(vtoc, tracks, sectors_per_track):
    """Compte les secteurs libres dans la bitmap VTOC et retourne l'etat par (piste, secteur)."""
    free_sectors = 0
    track_maps = []
    used_in_vtoc = set()
    for t in range(tracks):
        off = 0x38 + t * 4
        if off + 2 > len(vtoc):
            break
        word = (vtoc[off] << 8) | vtoc[off + 1]
        free_in_track = 0
        row = []
        for s in range(sectors_per_track):
            is_free = bool((word >> s) & 1)
            if is_free:
                free_in_track += 1
            else:
                used_in_vtoc.add((t, s))
            row.append("." if is_free else "#")
        free_sectors += free_in_track
        track_maps.append("".join(row))
    return free_sectors, track_maps, used_in_vtoc


def collect_file_sectors(disk, ts_track, ts_sector, tracks=35, sectors_per_track=16):
    """Parcourt la chaine des T/S lists d'un fichier DOS 3.3."""
    ts_sectors = []
    data_sectors = []
    errors = []
    visited_ts = set()
    cur_t, cur_s = ts_track, ts_sector

    while cur_t != 0:
        if cur_t >= tracks or cur_s >= sectors_per_track:
            errors.append(f"T/S list hors limites (T{cur_t:02d}/S{cur_s:02d})")
            break
        if (cur_t, cur_s) in visited_ts:
            errors.append(f"Boucle T/S list (T{cur_t:02d}/S{cur_s:02d})")
            break
        visited_ts.add((cur_t, cur_s))
        ts_sectors.append((cur_t, cur_s))

        ts_data = read_sector(disk, cur_t, cur_s, sectors_per_track)
        if len(ts_data) < 256:
            errors.append(f"Secteur T/S illisible (T{cur_t:02d}/S{cur_s:02d})")
            break
        for pair_idx in range(122):
            p_off = 0x0C + pair_idx * 2
            dt = ts_data[p_off]
            ds = ts_data[p_off + 1]
            if dt == 0 and ds == 0:
                continue
            if dt >= tracks or ds >= sectors_per_track:
                errors.append(f"Secteur donnees hors limites (T{dt:02d}/S{ds:02d})")
                continue
            data_sectors.append((dt, ds))

        cur_t = ts_data[0x01]
        cur_s = ts_data[0x02]

    return ts_sectors, data_sectors, errors


def get_program_header(disk, ts_track, ts_sector, file_type, tracks=35, sectors_per_track=16):
    """Lit l'adresse de chargement et/ou la taille exacte en octets d'un fichier B, A ou I."""
    if ts_track == 0 or ts_track >= tracks or ts_sector >= sectors_per_track:
        return None
    ts_list = read_sector(disk, ts_track, ts_sector, sectors_per_track)
    if len(ts_list) < 256:
        return None
    data_t = ts_list[0x0C]
    data_s = ts_list[0x0D]
    if data_t == 0 or data_t >= tracks or data_s >= sectors_per_track:
        return None
    first_data = read_sector(disk, data_t, data_s, sectors_per_track)
    if len(first_data) < 4:
        return None

    if file_type == "B":
        load_addr, byte_len = struct.unpack("<HH", first_data[0:4])
        return {"load_addr": load_addr, "byte_len": byte_len}
    if file_type in ("A", "I"):
        byte_len = struct.unpack("<H", first_data[0:2])[0]
        return {"load_addr": None, "byte_len": byte_len}
    return None


def analyze_prodos(
    disk,
    dsk_path,
    dos_order=False,
    sort_by="disk",
    file_filter=None,
    show_deleted=False,
    run_check=False,
):
    """Analyse une image ProDOS (.po / .dsk / .do)."""
    b2 = read_prodos_block(disk, 2, dos_order=dos_order)
    vol_len = b2[4] & 0x0F
    vol_name = b2[5:5 + vol_len].decode("ascii", errors="replace")
    entry_len = b2[0x23] or 0x27
    entries_per_blk = b2[0x24] or 0x0D
    bitmap_ptr = struct.unpack("<H", b2[0x27:0x29])[0]
    total_blocks = struct.unpack("<H", b2[0x29:0x2B])[0]

    entries = []
    all_active_entries = []
    seen_paths = set()
    duplicate_names = []

    def walk_dir(start_block, prefix=""):
        blk_num = start_block
        visited_blks = set()
        first_block = True
        while blk_num != 0 and blk_num not in visited_blks:
            visited_blks.add(blk_num)
            blk = read_prodos_block(disk, blk_num, dos_order=dos_order)
            if len(blk) < 512:
                break
            start_idx = 1 if first_block else 0
            first_block = False
            for idx in range(start_idx, entries_per_blk):
                off = 0x04 + idx * entry_len
                if off + entry_len > 512:
                    break
                stype_len = blk[off]
                stype = (stype_len >> 4) & 0x0F
                nlen = stype_len & 0x0F
                if stype == 0 and nlen == 0:
                    continue
                is_deleted = (stype == 0)
                if is_deleted and not show_deleted:
                    continue

                raw_name = blk[off + 1:off + 1 + nlen]
                fname = raw_name.decode("ascii", errors="replace").strip()
                full_name = f"{prefix}{fname}"
                ftype_code = blk[off + 0x10]
                type_str = PRODOS_TYPES.get(ftype_code, f"${ftype_code:02X}")
                key_ptr = struct.unpack("<H", blk[off + 0x11:off + 0x13])[0]
                blocks_used = struct.unpack("<H", blk[off + 0x13:off + 0x15])[0]
                eof_bytes = blk[off + 0x15] | (blk[off + 0x16] << 8) | (blk[off + 0x17] << 16)
                access = blk[off + 0x1E]
                locked = " " if (access & 0x02) else "*"
                aux_type = struct.unpack("<H", blk[off + 0x1F:off + 0x21])[0]

                if not is_deleted:
                    if full_name in seen_paths:
                        duplicate_names.append(full_name)
                        continue
                    seen_paths.add(full_name)

                load_addr = aux_type if (ftype_code in (0x06, 0xFF) and aux_type > 0) else None
                over_dos = False
                info_str = "[DEL]" if is_deleted else (
                    f"${load_addr:04X} ({eof_bytes} o)" if load_addr is not None else f"({eof_bytes} o)"
                )

                entry = {
                    "locked": locked,
                    "name": full_name,
                    "type": type_str,
                    "sectors": blocks_used,
                    "deleted": is_deleted,
                    "ts_track": 0,
                    "ts_sector": 0,
                    "storage_type": stype,
                    "key_ptr": key_ptr,
                    "aux_type": aux_type,
                    "ts": "DEL" if is_deleted else f"B{key_ptr:04d}",
                    "load_addr": f"${load_addr:04X}" if load_addr is not None else None,
                    "byte_len": eof_bytes,
                    "over_dos_limit": over_dos,
                    "info": info_str,
                }
                if not is_deleted:
                    all_active_entries.append(entry)

                matches_filter = (
                    not file_filter
                    or type_str == file_filter
                    or PRODOS_TO_SHORT.get(type_str) == file_filter
                )
                if matches_filter:
                    entries.append(entry)

                if not is_deleted and stype == 0x0D and key_ptr != 0:
                    walk_dir(key_ptr, prefix=f"{full_name}/")

            blk_num = struct.unpack("<H", blk[2:4])[0]

    walk_dir(2)

    if sort_by == "name":
        entries.sort(key=lambda e: (e["deleted"], e["name"]))
    elif sort_by == "type":
        entries.sort(key=lambda e: (e["deleted"], e["type"], e["name"]))
    elif sort_by == "sectors":
        entries.sort(key=lambda e: (e["deleted"], -e["sectors"], e["name"]))

    # Volume Bitmap
    bitmap_bytes_needed = (total_blocks + 7) // 8
    bitmap_blocks = (bitmap_bytes_needed + 511) // 512
    bm_raw = bytearray()
    for i in range(bitmap_blocks):
        bm_raw.extend(read_prodos_block(disk, bitmap_ptr + i, dos_order=dos_order))

    free_blocks = 0
    row_width = 16 if total_blocks <= 280 else 32
    track_maps = []
    cur_row = []
    for blk_idx in range(total_blocks):
        byte_idx = blk_idx // 8
        bit_mask = 0x80 >> (blk_idx % 8)
        is_free = bool(byte_idx < len(bm_raw) and (bm_raw[byte_idx] & bit_mask))
        if is_free:
            free_blocks += 1
        cur_row.append("." if is_free else "#")
        if len(cur_row) == row_width:
            track_maps.append("".join(cur_row))
            cur_row = []
    if cur_row:
        track_maps.append("".join(cur_row))

    used_blocks = total_blocks - free_blocks
    free_bytes = free_blocks * 512
    total_bytes = total_blocks * 512

    check_report = None
    if run_check:
        check_report = {
            "ok": not duplicate_names,
            "duplicate_catalog_names": duplicate_names,
            "overlapping_sectors": [],
            "missing_vtoc_marks": [],
            "orphaned_vtoc_sectors": [],
            "ts_errors": [],
            "over_dos_9600_warnings": [],
        }

    return {
        "filesystem": "ProDOS",
        "dos_order": dos_order,
        "unit_label": "Blocs",
        "disk": os.path.basename(dsk_path),
        "path": os.path.abspath(dsk_path),
        "volume": vol_name,
        "tracks": len(track_maps),
        "sectors_per_track": row_width,
        "bytes_per_sector": 512,
        "total_sectors": total_blocks,
        "used_sectors": used_blocks,
        "free_sectors": free_blocks,
        "free_bytes": free_bytes,
        "total_bytes": total_bytes,
        "entries": entries,
        "track_maps": track_maps,
        "check": check_report,
    }


def analyze_disk(
    dsk_path,
    sort_by="disk",
    file_filter=None,
    show_details=False,
    show_deleted=False,
    run_check=False,
):
    """Analyse une image .DSK / .DO / .PO (auto-detection DOS 3.3 ou ProDOS)."""
    if not os.path.exists(dsk_path):
        raise FileNotFoundError(f"Fichier introuvable : '{dsk_path}'")

    with open(dsk_path, "rb") as f:
        disk = f.read()

    if len(disk) < 35 * 16 * 256:
        raise ValueError(f"Image disquette trop petite ({len(disk)} octets)")

    ext = os.path.splitext(dsk_path)[1].lower()

    # Auto-detection du systeme de fichiers et de l'ordre des secteurs
    if ext == ".po":
        if is_valid_prodos_volume(disk, dos_order=False):
            return analyze_prodos(
                disk, dsk_path, dos_order=False, sort_by=sort_by,
                file_filter=file_filter, show_deleted=show_deleted, run_check=run_check,
            )
        disk_dos = deinterleave_po_to_dos(disk)
        if is_valid_dos33_vtoc(disk_dos):
            disk = disk_dos
        else:
            raise ValueError("Format .PO non reconnu (ni ProDOS ni DOS 3.3 valide).")
    else:
        if is_valid_dos33_vtoc(disk):
            pass
        elif is_valid_prodos_volume(disk, dos_order=True):
            return analyze_prodos(
                disk, dsk_path, dos_order=True, sort_by=sort_by,
                file_filter=file_filter, show_deleted=show_deleted, run_check=run_check,
            )
        elif is_valid_prodos_volume(disk, dos_order=False):
            return analyze_prodos(
                disk, dsk_path, dos_order=False, sort_by=sort_by,
                file_filter=file_filter, show_deleted=show_deleted, run_check=run_check,
            )
        else:
            disk_dos = deinterleave_po_to_dos(disk)
            if is_valid_dos33_vtoc(disk_dos):
                disk = disk_dos
            else:
                raise ValueError("VTOC DOS 3.3 ou volume ProDOS introuvable dans cette image.")

    vtoc = read_sector(disk, 17, 0)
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
        cat = read_sector(disk, cat_track, cat_sector, sectors_per_track)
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
            type_str = FILE_TYPES.get(type_byte & 0x7F, "?")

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
            hdr = None
            if not is_deleted and (show_details or run_check):
                hdr = get_program_header(disk, ts_track, ts_sector, type_str, tracks, sectors_per_track)

            load_addr = hdr["load_addr"] if hdr else None
            byte_len = hdr["byte_len"] if hdr else None
            over_dos = bool(
                load_addr is not None and byte_len is not None and (load_addr + byte_len > DOS_BUFFER_LIMIT)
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

            if file_filter and type_str != file_filter:
                continue

            entries.append(entry)

        cat_track = cat[0x01]
        cat_sector = cat[0x02]

    if sort_by == "name":
        entries.sort(key=lambda e: (e["deleted"], e["name"]))
    elif sort_by == "type":
        entries.sort(key=lambda e: (e["deleted"], e["type"], e["name"]))
    elif sort_by == "sectors":
        entries.sort(key=lambda e: (e["deleted"], -e["sectors"], e["name"]))

    free_sectors, track_maps, used_in_vtoc = count_free_sectors(vtoc, tracks, sectors_per_track)
    total_sectors = tracks * sectors_per_track
    used_sectors = total_sectors - free_sectors
    free_bytes = free_sectors * bytes_per_sector
    total_bytes = total_sectors * bytes_per_sector

    check_report = None
    if run_check:
        sector_owners = {}
        overlaps = []
        missing_in_vtoc = []
        ts_errors = []
        dos_limit_warnings = []

        for e in all_active_entries:
            ts_secs, data_secs, errs = collect_file_sectors(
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
        "dos_order": False,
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
        "free_bytes": free_bytes,
        "total_bytes": total_bytes,
        "entries": entries,
        "track_maps": track_maps,
        "check": check_report,
    }


def inspect_disk_cli(
    dsk_path,
    sort_by="disk",
    file_filter=None,
    show_details=False,
    show_map=False,
    show_deleted=False,
    run_check=False,
    as_json=False,
):
    try:
        res = analyze_disk(
            dsk_path,
            sort_by=sort_by,
            file_filter=file_filter,
            show_details=show_details or as_json,
            show_deleted=show_deleted,
            run_check=run_check,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        sys.exit(1)

    if as_json:
        payload = {
            "filesystem": res["filesystem"],
            "disk": res["disk"],
            "volume": res["volume"],
            "total_units": res["total_sectors"],
            "used_units": res["used_sectors"],
            "free_units": res["free_sectors"],
            "unit_bytes": res["bytes_per_sector"],
            "free_bytes": res["free_bytes"],
            "total_bytes": res["total_bytes"],
            "files": [
                {
                    "name": e["name"],
                    "locked": e["locked"] == "*",
                    "type": e["type"],
                    "units": e["sectors"],
                    "deleted": e["deleted"],
                    "ts": e["ts"],
                    "load_addr": e["load_addr"],
                    "byte_len": e["byte_len"],
                    "over_dos_limit": e["over_dos_limit"],
                }
                for e in res["entries"]
            ],
        }
        if res["check"] is not None:
            payload["check"] = res["check"]
        if show_map:
            payload["vtoc_map"] = {f"R{t:02d}": row for t, row in enumerate(res["track_maps"])}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    entries = res["entries"]
    bytes_per_unit = res["bytes_per_sector"]
    unit_name = res["unit_label"].lower()

    print(f"[{res['filesystem']}] VOLUME {res['volume']} - {res['disk']}")
    if show_details or show_deleted:
        print(f"{'Name':<31} {'Type':<4} {res['unit_label']:>8}  {'Loc':<7}  {'Details'}")
        print("-" * 75)
    else:
        print(f"{'Name':<31} {'Type':<4} {res['unit_label']:>8}")
        print("-" * 46)

    for e in entries:
        if show_details or show_deleted:
            print(f"{e['locked']}{e['name']:<30} {e['type']:<4} {e['sectors']:>8}  {e['ts']:<7}  {e['info']}")
        else:
            print(f"{e['locked']}{e['name']:<30} {e['type']:<4} {e['sectors']:>8}")

    print("-" * (75 if (show_details or show_deleted) else 46))
    print(
        f"Fichiers : {len(entries)} | Occupes : {res['used_sectors']} {unit_name} "
        f"({res['used_sectors'] * bytes_per_unit / 1024:.1f} Ko)"
    )
    print(
        f"Capacite restante : {res['free_sectors']} {unit_name} libres "
        f"({res['free_bytes'] / 1024:.1f} Ko / {res['free_bytes']} octets) "
        f"sur {res['total_sectors']} ({res['total_bytes'] / 1024:.0f} Ko)"
    )

    if show_map:
        print(f"\nCarte d'occupation (. = libre, # = occupe, {res['sectors_per_track']} par ligne) :")
        for t, row in enumerate(res["track_maps"]):
            print(f"{t:02d}: {row}")

    if res["check"] is not None:
        check_report = res["check"]
        print("\nVerification VTOC/Bitmap <-> Catalogue :")
        if check_report["ok"] and not check_report["over_dos_9600_warnings"]:
            print("  OK : aucune anomalie detectee.")
        else:
            for label, key in [
                ("Doublons catalogue", "duplicate_catalog_names"),
                ("Secteurs chevauchants", "overlapping_sectors"),
                ("Secteurs non marques en VTOC", "missing_vtoc_marks"),
                ("Secteurs orphelins en VTOC", "orphaned_vtoc_sectors"),
                ("Erreurs T/S list", "ts_errors"),
                ("Depassement limite DOS $9600", "over_dos_9600_warnings"),
            ]:
                items = check_report[key]
                if items:
                    print(f"  {label} ({len(items)}) : " + ", ".join(items))


APPLESOFT_TOKENS = [
    "END", "FOR", "NEXT", "DATA", "INPUT", "DEL", "DIM", "READ",
    "GR", "TEXT", "PR#", "IN#", "CALL", "PLOT", "HLIN", "VLIN",
    "HGR2", "HGR", "HCOLOR=", "HPLOT", "DRAW", "XDRAW", "HTAB", "HOME",
    "ROT=", "SCALE=", "SHLOAD", "TRACE", "NOTRACE", "NORMAL", "INVERSE", "FLASH",
    "COLOR=", "POP", "VTAB", "HIMEM:", "LOMEM:", "ONERR", "RESUME", "RECALL",
    "STORE", "SPEED=", "LET", "GOTO", "RUN", "IF", "RESTORE", "&",
    "GOSUB", "RETURN", "REM", "STOP", "ON", "WAIT", "LOAD", "SAVE",
    "DEF", "POKE", "PRINT", "CONT", "LIST", "CLEAR", "GET", "NEW",
    "TAB(", "TO", "FN", "SPC(", "THEN", "AT", "NOT", "STEP",
    "+", "-", "*", "/", "^", "AND", "OR", ">",
    "=", "<", "SGN", "INT", "ABS", "USR", "FRE", "SCRN(",
    "PDL", "POS", "SQR", "RND", "LOG", "EXP", "COS", "SIN",
    "TAN", "ATN", "PEEK", "LEN", "STR$", "VAL", "ASC", "CHR$",
    "LEFT$", "RIGHT$", "MID$",
]

INTEGER_TOKENS = {
    0x03: ":", 0x12: "+", 0x13: "-", 0x14: "*", 0x15: "/", 0x16: "=",
    0x17: "#", 0x18: ">=", 0x19: ">", 0x1A: "<=", 0x1B: "<>", 0x1C: "<",
    0x1D: "AND", 0x1E: "OR", 0x1F: "MOD", 0x20: "^", 0x22: "(", 0x23: ",",
    0x24: "THEN", 0x25: "THEN", 0x26: ",", 0x27: ",", 0x28: '"', 0x29: '"',
    0x2A: "(", 0x2D: "(", 0x2E: "PEEK", 0x2F: "RND", 0x30: "SGN", 0x31: "ABS",
    0x32: "PDL", 0x34: "(", 0x35: "+", 0x36: "-", 0x37: "NOT", 0x38: "(",
    0x39: "=", 0x3A: "#", 0x3B: "LEN(", 0x3C: "ASC(", 0x3D: "SCRN(",
    0x3E: ",", 0x3F: "(", 0x40: "$", 0x42: "(", 0x43: ",", 0x45: ";",
    0x46: ";", 0x47: ";", 0x48: ",", 0x49: ",", 0x4A: ",", 0x4B: "TEXT",
    0x4C: "GR", 0x4D: "CALL", 0x4E: "DIM", 0x4F: "DIM", 0x50: "TAB",
    0x51: "END", 0x52: "INPUT", 0x53: "INPUT", 0x54: "INPUT", 0x55: "FOR",
    0x56: "=", 0x57: "TO", 0x58: "STEP", 0x59: "NEXT", 0x5A: ",",
    0x5B: "RETURN", 0x5C: "GOSUB", 0x5D: "REM", 0x5E: "LET", 0x5F: "GOTO",
    0x60: "IF", 0x61: "PRINT", 0x62: "PRINT", 0x63: "PRINT", 0x64: "POKE",
    0x65: ",", 0x66: "COLOR=", 0x67: "PLOT", 0x68: ",", 0x69: "HLIN",
    0x6A: ",", 0x6B: "AT", 0x6C: "VLIN", 0x6D: ",", 0x6E: "AT",
    0x6F: "VTAB", 0x70: "=", 0x71: "=", 0x72: ")", 0x74: "LIST",
    0x75: ",", 0x77: "POP", 0x78: "NODSP", 0x79: "NO TRACE",
    0x7A: "DSP", 0x7B: "DSP", 0x7C: "TRACE", 0x7D: "PR#", 0x7E: "IN#",
}

OPCODES_6502 = {
    0x00: ("BRK", "IMP"), 0x01: ("ORA", "INDX"), 0x05: ("ORA", "ZP"), 0x06: ("ASL", "ZP"),
    0x08: ("PHP", "IMP"), 0x09: ("ORA", "IMM"), 0x0A: ("ASL", "ACC"), 0x0D: ("ORA", "ABS"),
    0x0E: ("ASL", "ABS"), 0x10: ("BPL", "REL"), 0x11: ("ORA", "INDY"), 0x15: ("ORA", "ZPX"),
    0x16: ("ASL", "ZPX"), 0x18: ("CLC", "IMP"), 0x19: ("ORA", "ABSY"), 0x1D: ("ORA", "ABSX"),
    0x1E: ("ASL", "ABSX"), 0x20: ("JSR", "ABS"), 0x21: ("AND", "INDX"), 0x24: ("BIT", "ZP"),
    0x25: ("AND", "ZP"), 0x26: ("ROL", "ZP"), 0x28: ("PLP", "IMP"), 0x29: ("AND", "IMM"),
    0x2A: ("ROL", "ACC"), 0x2C: ("BIT", "ABS"), 0x2D: ("AND", "ABS"), 0x2E: ("ROL", "ABS"),
    0x30: ("BMI", "REL"), 0x31: ("AND", "INDY"), 0x35: ("AND", "ZPX"), 0x36: ("ROL", "ZPX"),
    0x38: ("SEC", "IMP"), 0x39: ("AND", "ABSY"), 0x3D: ("AND", "ABSX"), 0x3E: ("ROL", "ABSX"),
    0x40: ("RTI", "IMP"), 0x41: ("EOR", "INDX"), 0x45: ("EOR", "ZP"), 0x46: ("LSR", "ZP"),
    0x48: ("PHA", "IMP"), 0x49: ("EOR", "IMM"), 0x4A: ("LSR", "ACC"), 0x4C: ("JMP", "ABS"),
    0x4D: ("EOR", "ABS"), 0x4E: ("LSR", "ABS"), 0x50: ("BVC", "REL"), 0x51: ("EOR", "INDY"),
    0x55: ("EOR", "ZPX"), 0x56: ("LSR", "ZPX"), 0x58: ("CLI", "IMP"), 0x59: ("EOR", "ABSY"),
    0x5D: ("EOR", "ABSX"), 0x5E: ("LSR", "ABSX"), 0x60: ("RTS", "IMP"), 0x61: ("ADC", "INDX"),
    0x65: ("ADC", "ZP"), 0x66: ("ROR", "ZP"), 0x68: ("PLA", "IMP"), 0x69: ("ADC", "IMM"),
    0x6A: ("ROR", "ACC"), 0x6C: ("JMP", "IND"), 0x6D: ("ADC", "ABS"), 0x6E: ("ROR", "ABS"),
    0x70: ("BVS", "REL"), 0x71: ("ADC", "INDY"), 0x75: ("ADC", "ZPX"), 0x76: ("ROR", "ZPX"),
    0x78: ("SEI", "IMP"), 0x79: ("ADC", "ABSY"), 0x7D: ("ADC", "ABSX"), 0x7E: ("ROR", "ABSX"),
    0x81: ("STA", "INDX"), 0x84: ("STY", "ZP"), 0x85: ("STA", "ZP"), 0x86: ("STX", "ZP"),
    0x88: ("DEY", "IMP"), 0x8A: ("TXA", "IMP"), 0x8C: ("STY", "ABS"), 0x8D: ("STA", "ABS"),
    0x8E: ("STX", "ABS"), 0x90: ("BCC", "REL"), 0x91: ("STA", "INDY"), 0x94: ("STY", "ZPX"),
    0x95: ("STA", "ZPX"), 0x96: ("STX", "ZPY"), 0x98: ("TYA", "IMP"), 0x99: ("STA", "ABSY"),
    0x9A: ("TXS", "IMP"), 0x9D: ("STA", "ABSX"), 0xA0: ("LDY", "IMM"), 0xA1: ("LDA", "INDX"),
    0xA2: ("LDX", "IMM"), 0xA4: ("LDY", "ZP"), 0xA5: ("LDA", "ZP"), 0xA6: ("LDX", "ZP"),
    0xA8: ("TAY", "IMP"), 0xA9: ("LDA", "IMM"), 0xAA: ("TAX", "IMP"), 0xAC: ("LDY", "ABS"),
    0xAD: ("LDA", "ABS"), 0xAE: ("LDX", "ABS"), 0xB0: ("BCS", "REL"), 0xB1: ("LDA", "INDY"),
    0xB4: ("LDY", "ZPX"), 0xB5: ("LDA", "ZPX"), 0xB6: ("LDX", "ZPY"), 0xB8: ("CLV", "IMP"),
    0xB9: ("LDA", "ABSY"), 0xBA: ("TSX", "IMP"), 0xBC: ("LDY", "ABSX"), 0xBD: ("LDA", "ABSX"),
    0xBE: ("LDX", "ABSY"), 0xC0: ("CPY", "IMM"), 0xC1: ("CMP", "INDX"), 0xC4: ("CPY", "ZP"),
    0xC5: ("CMP", "ZP"), 0xC6: ("DEC", "ZP"), 0xC8: ("INY", "IMP"), 0xC9: ("CMP", "IMM"),
    0xCA: ("DEX", "IMP"), 0xCC: ("CPY", "ABS"), 0xCD: ("CMP", "ABS"), 0xCE: ("DEC", "ABS"),
    0xD0: ("BNE", "REL"), 0xD1: ("CMP", "INDY"), 0xD5: ("CMP", "ZPX"), 0xD6: ("DEC", "ZPX"),
    0xD8: ("CLD", "IMP"), 0xD9: ("CMP", "ABSY"), 0xDD: ("CMP", "ABSX"), 0xDE: ("DEC", "ABSX"),
    0xE0: ("CPX", "IMM"), 0xE1: ("SBC", "INDX"), 0xE4: ("CPX", "ZP"), 0xE5: ("SBC", "ZP"),
    0xE6: ("INC", "ZP"), 0xE8: ("INX", "IMP"), 0xE9: ("SBC", "IMM"), 0xEA: ("NOP", "IMP"),
    0xEC: ("CPX", "ABS"), 0xED: ("SBC", "ABS"), 0xEE: ("INC", "ABS"), 0xF0: ("BEQ", "REL"),
    0xF1: ("SBC", "INDY"), 0xF5: ("SBC", "ZPX"), 0xF6: ("INC", "ZPX"), 0xF8: ("SED", "IMP"),
    0xF9: ("SBC", "ABSY"), 0xFD: ("SBC", "ABSX"), 0xFE: ("INC", "ABSX"),
}

MODE_SIZE_6502 = {
    "IMP": 1, "ACC": 1, "IMM": 2, "ZP": 2, "ZPX": 2, "ZPY": 2,
    "INDX": 2, "INDY": 2, "REL": 2, "ABS": 3, "ABSX": 3, "ABSY": 3, "IND": 3,
}


def detokenize_applesoft(data):
    """Detokenise un programme Applesoft BASIC (A / BAS)."""
    if not data:
        return "(programme vide)"
    lines = []
    pos = 0
    seen = set()
    while pos + 4 <= len(data):
        if pos in seen:
            break
        seen.add(pos)
        next_ptr = struct.unpack("<H", data[pos:pos + 2])[0]
        if next_ptr == 0:
            break
        line_num = struct.unpack("<H", data[pos + 2:pos + 4])[0]
        pos += 4
        out = []
        in_quotes = False
        in_rem = False
        while pos < len(data):
            b = data[pos]
            pos += 1
            if b == 0:
                break
            if not in_rem and not in_quotes and 0x80 <= b < 0x80 + len(APPLESOFT_TOKENS):
                tok = APPLESOFT_TOKENS[b - 0x80]
                if tok == "REM":
                    in_rem = True
                if out and not out[-1].endswith(" "):
                    out.append(" ")
                out.append(tok)
                if tok not in ("(", "TAB(", "SPC(", "FN", "SCRN(", "LEFT$", "RIGHT$", "MID$"):
                    out.append(" ")
            else:
                ch = chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "."
                if ch == '"' and not in_rem:
                    in_quotes = not in_quotes
                out.append(ch)
        lines.append(f"{line_num} {''.join(out).rstrip()}")
    return "\n".join(lines) if lines else "(aucune ligne Applesoft detectee)"


def is_sc_assembler_source(data):
    """Detecte si un fichier type I est une source S-C Macro Assembler."""
    if len(data) < 5:
        return False
    pos = 0
    checked = 0
    while pos < len(data) and checked < 5:
        llen = data[pos]
        if llen == 0:
            break
        if llen < 4 or pos + llen > len(data):
            return False
        if data[pos + llen - 1] != 0x00:
            return False
        pos += llen
        checked += 1
    return checked > 0


def detokenize_sc_assembler(data):
    """Decode un fichier source S-C Macro Assembler (souvent type I sur DOS 3.3)."""
    lines = []
    pos = 0
    while pos < len(data):
        llen = data[pos]
        if llen == 0 or pos + llen > len(data) or llen < 4:
            break
        line_num = struct.unpack("<H", data[pos + 1:pos + 3])[0]
        body = data[pos + 3:pos + llen - 1]
        pos += llen
        out = []
        i = 0
        while i < len(body):
            b = body[i]
            i += 1
            if b == 0xC0 and i + 1 < len(body):
                cnt = body[i]
                ch = chr(body[i + 1] & 0x7F)
                out.append(ch * cnt)
                i += 2
            elif b >= 0x80:
                out.append(" " * (b & 0x3F if b < 0xC0 else b & 0x7F))
            elif 32 <= b < 127:
                out.append(chr(b))
        lines.append(f"{line_num:5d} {''.join(out)}")
    return "\n".join(lines) if lines else "(source S-C vide)"


def detokenize_integer_basic(data):
    """Detokenise un programme Integer BASIC (I) ou source S-C Assembler."""
    if not data:
        return "(programme vide)"
    if is_sc_assembler_source(data):
        return "[Source S-C Macro Assembler detectee]\n\n" + detokenize_sc_assembler(data)

    lines = []
    pos = 0
    while pos + 3 < len(data):
        llen = data[pos]
        if llen < 4 or pos + llen > len(data):
            break
        line_num = struct.unpack("<H", data[pos + 1:pos + 3])[0]
        body = data[pos + 3:pos + llen]
        pos += llen
        out = []
        i = 0
        in_str = False
        in_rem = False
        while i < len(body):
            b = body[i]
            i += 1
            if b == 0x01:
                break
            if in_rem:
                ch = chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "."
                out.append(ch)
                continue
            if in_str:
                if b == 0x29:
                    out.append('"')
                    in_str = False
                else:
                    out.append(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else ".")
                continue
            if b == 0x28:
                out.append('"')
                in_str = True
            elif 0xB0 <= b <= 0xB9 and i + 2 <= len(body):
                val = struct.unpack("<H", body[i:i + 2])[0]
                out.append(str(val))
                i += 2
            elif b >= 0x80:
                out.append(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else ".")
            elif b in INTEGER_TOKENS:
                tok = INTEGER_TOKENS[b]
                if tok == "REM":
                    in_rem = True
                if tok.isalpha() and out and out[-1][-1:].isalnum():
                    out.append(" ")
                out.append(tok)
                if tok.isalpha():
                    out.append(" ")
            elif 32 <= b < 127:
                out.append(chr(b))
        lines.append(f"{line_num} {''.join(out).rstrip()}")
    return "\n".join(lines) if lines else "(impossible de detokeniser comme Integer BASIC)"


def decode_apple_text(data):
    """Decode un texte Apple II (bit 7 ignore, CR -> LF)."""
    out = []
    for b in data:
        ch = b & 0x7F
        if ch in (13, 10):
            out.append("\n")
        elif ch == 9:
            out.append("\t")
        elif 32 <= ch < 127:
            out.append(chr(ch))
        elif ch != 0:
            out.append(".")
    text = "".join(out).replace("\n\n\n", "\n\n")
    return text if text.strip() else "(fichier texte vide)"


def format_hex_dump(data, base_addr=0, max_bytes=65536):
    """Formate un dump hexadecimal + ASCII."""
    shown = data[:max_bytes]
    lines = []
    for off in range(0, len(shown), 16):
        chunk = shown[off:off + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        asc_part = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "." for b in chunk)
        lines.append(f"{(base_addr + off):04X}: {hex_part:<47}  |{asc_part}|")
    if len(data) > max_bytes:
        lines.append(f"\n... ({len(data) - max_bytes} octets supplementaires non affiches)")
    return "\n".join(lines) if lines else "(vide)"


def extract_ascii_strings(data, min_len=4):
    """Extrait les chaines ASCII (standard ou high-bit Apple II)."""
    lines = []
    cur = []
    start = 0
    for i, b in enumerate(data):
        ch = b & 0x7F
        if 32 <= ch < 127:
            if not cur:
                start = i
            cur.append(chr(ch))
        else:
            if len(cur) >= min_len:
                lines.append(f"+{start:04X}: {''.join(cur)}")
            cur = []
    if len(cur) >= min_len:
        lines.append(f"+{start:04X}: {''.join(cur)}")
    return "\n".join(lines) if lines else "(aucune chaine >= 4 caracteres)"


def disassemble_6502(data, base_addr=0x0800, max_lines=4000):
    """Desassembleur 6502 complet pour les binaires Apple II."""
    if not data:
        return "(vide)"
    lines = []
    pos = 0
    while pos < len(data) and len(lines) < max_lines:
        pc = base_addr + pos
        op = data[pos]
        if op not in OPCODES_6502:
            lines.append(f"${pc:04X}: {op:02X}        .BYTE ${op:02X}")
            pos += 1
            continue
        mnem, mode = OPCODES_6502[op]
        size = MODE_SIZE_6502[mode]
        if pos + size > len(data):
            rest = " ".join(f"{b:02X}" for b in data[pos:])
            lines.append(f"${pc:04X}: {rest:<8}  .BYTE " + ",".join(f"${b:02X}" for b in data[pos:]))
            break
        raw_bytes = " ".join(f"{data[pos + i]:02X}" for i in range(size))
        operand = ""
        if mode == "ACC":
            operand = "A"
        elif mode == "IMM":
            operand = f"#${data[pos + 1]:02X}"
        elif mode == "ZP":
            operand = f"${data[pos + 1]:02X}"
        elif mode == "ZPX":
            operand = f"${data[pos + 1]:02X},X"
        elif mode == "ZPY":
            operand = f"${data[pos + 1]:02X},Y"
        elif mode == "INDX":
            operand = f"(${data[pos + 1]:02X},X)"
        elif mode == "INDY":
            operand = f"(${data[pos + 1]:02X}),Y"
        elif mode == "REL":
            disp = data[pos + 1]
            if disp >= 0x80:
                disp -= 256
            target = (pc + 2 + disp) & 0xFFFF
            operand = f"${target:04X}"
        elif mode == "ABS":
            val = data[pos + 1] | (data[pos + 2] << 8)
            operand = f"${val:04X}"
        elif mode == "ABSX":
            val = data[pos + 1] | (data[pos + 2] << 8)
            operand = f"${val:04X},X"
        elif mode == "ABSY":
            val = data[pos + 1] | (data[pos + 2] << 8)
            operand = f"${val:04X},Y"
        elif mode == "IND":
            val = data[pos + 1] | (data[pos + 2] << 8)
            operand = f"(${val:04X})"
        lines.append(f"${pc:04X}: {raw_bytes:<8}  {mnem} {operand}".rstrip())
        pos += size
    if pos < len(data):
        lines.append(f"\n... ({len(data) - pos} octets restants non desassembles)")
    return "\n".join(lines)


def build_hgr_rows(data, color_mode="color"):
    """Genere 192 lignes de 280 couleurs '#RRGGBB' pour un ecran Apple II HGR (8192 o)."""
    rows = []
    buf = data + b"\x00" * max(0, 8192 - len(data))
    for y in range(192):
        base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)
        bits = []
        hi_bits = []
        for col in range(40):
            b = buf[base + col]
            hi = (b >> 7) & 1
            for bit in range(7):
                bits.append((b >> bit) & 1)
                hi_bits.append(hi)
        row_colors = []
        for x in range(280):
            on = bits[x]
            if not on:
                row_colors.append("#000000")
                continue
            if color_mode == "mono":
                row_colors.append("#22FF55")
                continue
            prev_on = bits[x - 1] if x > 0 else 0
            next_on = bits[x + 1] if x < 279 else 0
            if prev_on or next_on:
                row_colors.append("#FFFFFF")
            elif hi_bits[x]:
                row_colors.append("#FF7020" if (x & 1) == 0 else "#3090FF")
            else:
                row_colors.append("#C030FF" if (x & 1) == 0 else "#20E040")
        rows.append(row_colors)
    return rows


def _read_prodos_fork(disk, stype, key_ptr, eof_bytes, dos_order):
    """Lit un fichier ProDOS Seedling (1), Sapling (2) ou Tree (3)."""
    if stype == 1:
        raw = read_prodos_block(disk, key_ptr, dos_order=dos_order)
        return raw[:eof_bytes] if eof_bytes is not None else raw
    if stype == 2:
        idx = read_prodos_block(disk, key_ptr, dos_order=dos_order)
        out = bytearray()
        for i in range(256):
            if eof_bytes is not None and len(out) >= eof_bytes:
                break
            blk_id = idx[i] | (idx[256 + i] << 8)
            if blk_id == 0:
                out.extend(b"\x00" * 512)
            else:
                out.extend(read_prodos_block(disk, blk_id, dos_order=dos_order))
        return bytes(out[:eof_bytes]) if eof_bytes is not None else bytes(out)
    if stype == 3:
        master = read_prodos_block(disk, key_ptr, dos_order=dos_order)
        out = bytearray()
        for m in range(256):
            if eof_bytes is not None and len(out) >= eof_bytes:
                break
            idx_blk_id = master[m] | (master[256 + m] << 8)
            if idx_blk_id == 0:
                out.extend(b"\x00" * (256 * 512))
                continue
            idx = read_prodos_block(disk, idx_blk_id, dos_order=dos_order)
            for i in range(256):
                if eof_bytes is not None and len(out) >= eof_bytes:
                    break
                blk_id = idx[i] | (idx[256 + i] << 8)
                if blk_id == 0:
                    out.extend(b"\x00" * 512)
                else:
                    out.extend(read_prodos_block(disk, blk_id, dos_order=dos_order))
        return bytes(out[:eof_bytes]) if eof_bytes is not None else bytes(out)
    return b""


def format_prodos_dir(disk, key_ptr, dos_order=False):
    """Formate le contenu d'un repertoire ProDOS (type DIR)."""
    lines = [f"Repertoire ProDOS (bloc cle #{key_ptr})", "=" * 68]
    blk_num = key_ptr
    visited = set()
    first = True
    while blk_num != 0 and blk_num not in visited:
        visited.add(blk_num)
        blk = read_prodos_block(disk, blk_num, dos_order=dos_order)
        if len(blk) < 512:
            break
        start_idx = 1 if first else 0
        first = False
        for idx in range(start_idx, 13):
            off = 0x04 + idx * 0x27
            if off + 0x27 > 512:
                break
            stype = (blk[off] >> 4) & 0x0F
            nlen = blk[off] & 0x0F
            if stype == 0:
                continue
            name = blk[off + 1:off + 1 + nlen].decode("ascii", errors="replace")
            ftype = PRODOS_TYPES.get(blk[off + 0x10], f"${blk[off + 0x10]:02X}")
            blks = struct.unpack("<H", blk[off + 0x13:off + 0x15])[0]
            eof = blk[off + 0x15] | (blk[off + 0x16] << 8) | (blk[off + 0x17] << 16)
            aux = struct.unpack("<H", blk[off + 0x1F:off + 0x21])[0]
            lines.append(f"{name:<16} {ftype:<4}  {blks:4d} blocs  {eof:7d} o  aux=${aux:04X}")
        blk_num = struct.unpack("<H", blk[2:4])[0]
    return "\n".join(lines)


def extract_file_content(disk, res, entry):
    """Extrait les donnees utiles et brutes d'un fichier DOS 3.3 ou ProDOS."""
    warnings = []
    ftype = entry["type"]
    if res["filesystem"] == "ProDOS":
        dos_order = res.get("dos_order", False)
        stype = entry.get("storage_type", 1)
        key_ptr = entry.get("key_ptr", 0)
        eof_bytes = entry.get("byte_len") or 0
        if entry["deleted"] or key_ptr == 0:
            warnings.append("Fichier supprime ou bloc cle nul : apercu indisponible sous ProDOS.")
            return {"raw": b"", "payload": b"", "load_addr": None, "byte_len": 0, "warnings": warnings, "dir_text": None}
        if stype == 0x0D:
            raw = read_prodos_block(disk, key_ptr, dos_order=dos_order)
            return {
                "raw": raw,
                "payload": raw,
                "load_addr": None,
                "byte_len": len(raw),
                "warnings": warnings,
                "dir_text": format_prodos_dir(disk, key_ptr, dos_order=dos_order),
            }
        if stype == 5:
            ext = read_prodos_block(disk, key_ptr, dos_order=dos_order)
            f_stype = ext[0]
            f_key = ext[1] | (ext[2] << 8)
            f_eof = ext[5] | (ext[6] << 8) | (ext[7] << 16)
            payload = _read_prodos_fork(disk, f_stype, f_key, f_eof, dos_order)
            return {
                "raw": payload,
                "payload": payload,
                "load_addr": entry.get("aux_type"),
                "byte_len": len(payload),
                "warnings": warnings,
                "dir_text": None,
            }
        payload = _read_prodos_fork(disk, stype, key_ptr, eof_bytes, dos_order)
        aux = entry.get("aux_type")
        load_addr = aux if (ftype in ("BIN", "SYS") and aux) else (0x0801 if ftype == "BAS" else None)
        return {
            "raw": payload,
            "payload": payload,
            "load_addr": load_addr,
            "byte_len": len(payload),
            "warnings": warnings,
            "dir_text": None,
        }

    # DOS 3.3
    tracks = res.get("tracks", 35)
    spt = res.get("sectors_per_track", 16)
    ts_t = entry.get("orig_ts_track", entry["ts_track"]) if entry["deleted"] else entry["ts_track"]
    ts_s = entry["ts_sector"]
    if entry["deleted"]:
        warnings.append(f"Fichier supprime : tentative de lecture depuis T{ts_t:02d}/S{ts_s:02d} (secteurs potentiellement realloues).")
    _, data_secs, errs = collect_file_sectors(disk, ts_t, ts_s, tracks, spt)
    warnings.extend(errs)
    raw = b"".join(read_sector(disk, t, s, spt) for t, s in data_secs)

    load_addr = None
    payload = raw
    if ftype == "B" and len(raw) >= 4:
        load_addr, blen = struct.unpack("<HH", raw[:4])
        if blen + 4 > len(raw):
            warnings.append(f"Taille en-tete ({blen} o) superieure aux secteurs lus ({max(0, len(raw) - 4)} o).")
        payload = raw[4:4 + blen]
    elif ftype in ("A", "I") and len(raw) >= 2:
        blen = struct.unpack("<H", raw[:2])[0]
        if blen + 2 > len(raw):
            warnings.append(f"Taille en-tete ({blen} o) superieure aux secteurs lus ({max(0, len(raw) - 2)} o).")
        payload = raw[2:2 + blen]
        if ftype == "A":
            load_addr = 0x0801
    elif ftype == "T":
        payload = raw.split(b"\x00", 1)[0] if b"\x00" in raw else raw

    return {
        "raw": raw,
        "payload": payload,
        "load_addr": load_addr,
        "byte_len": len(payload),
        "warnings": warnings,
        "dir_text": None,
    }



def launch_gui(args):
    """Lance l'interface graphique Tkinter professionnelle avec tous les parametres."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    class DiskInspectorApp:
        def __init__(self, root):
            self.root = root
            self.root.title("Apple II Disk Inspector (DOS 3.3 / ProDOS) - list_cat")
            self.root.geometry("1240x740")
            self.root.minsize(920, 580)

            _icon_b64 = (
                "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAAfUlEQVR42mNgGAVQ"
                "IKes+5+eGKsDTKzc6IKJcsDr10+oikl2QOJu6mKSHfC1SZ6qmGQHPLCyoyoGmUkw"
                "F9A6DYw6YMAdMLTKgQEvCQe9AxYsXY+C6eoAkIXo+klxxKgDhr4DBjwRjpYDICwp"
                "o4yCRx0w6oDhkQsGtGs2YgEAYl4UNykTr04AAAAASUVORK5CYII="
            )
            try:
                self._icon_img = tk.PhotoImage(data=_icon_b64)
                self.root.iconphoto(True, self._icon_img)
            except Exception:
                pass

            _roam_b64 = (
                "iVBORw0KGgoAAAANSUhEUgAAAGAAAABgCAYAAADimHc4AAACHUlEQVR42u2cMU7D"
                "QBBFc7O9AjUNN0jDAUbiJNyAhoZqT0DDIRBHoEHLWnKkEBElsb0e/9n3pS+liCLn"
                "/5k/Yyfa3Q4AAAAAoBWePvap0kbmkcPrhDpthR9ELhdoKOUj/DHpBCfh6YIFxc8T"
                "xceABQZsmUkMcBSfGeAsfkZNP/Gp/okGFKpfc9uh+p32fMTfWPSwdjpWP7nvmP1U"
                "vmP8kPlOBmTEn/bDySknx84JMeOf4brkbn9LZxhbzbKCZobzSo+Pj8mgXv8xgnGf"
                "4PsMpzS8S45nQqMhaw3nSRwTWm44jao/jgkrrJfWqPr1Tfh5f7DKEoSmJn4KJP6B"
                "ScmAHNCATPQQRVcZUCKT6nes/pGJ6id2uth8jL2flbPL+NET//v5PlWWANT8YWa4"
                "8ADi6z54C2JAUjZAPn6kHzuT/RjQb/xEMEBdfMMADMAADMCAPg0Y8LV/LOI0DPBl"
                "Vjcgq5ugboARQ74GpAAGDEzMAWZB1zGka0KgGCrjUpHYhhjMXXfBHyNkOiJgF2jN"
                "h5f9a6osQanRBfVCc0DxdbajoF2gtRUF6wLNe4MoBsjeHQeJIu1/TNQvYMLixzjE"
                "Q3QexDquQMyEmAd2iJgQ+1TFjZvQx5GWd2+fVlk2xr6OL6tfOFXmGYLlo8+a9TnD"
                "tex6xdgNea5gEwzN3VX9FR1xzgy7RazD+8+J3nXFAwAAAAAAAAAAAAAAAAAAALAq"
                "fgESCctmZkqdQQAAAABJRU5ErkJggg=="
            )
            try:
                self._bg_img = tk.PhotoImage(data=_roam_b64)
            except Exception:
                self._bg_img = None

            style = ttk.Style()
            try:
                style.theme_use("vista")
            except tk.TclError:
                style.theme_use("clam")

            default_path = args.dsk_path or (
                "AI-ASM.DSK" if os.path.exists("AI-ASM.DSK") else ""
            )
            self.var_path = tk.StringVar(value=default_path)
            self.var_sort = tk.StringVar(value=args.sort)
            self.var_filter = tk.StringVar(value=args.filter or "Tous")
            self.var_search = tk.StringVar(value="")
            self.var_details = tk.BooleanVar(value=True if not args.dsk_path else (args.details or True))
            self.var_deleted = tk.BooleanVar(value=args.deleted)
            self.var_check = tk.BooleanVar(value=True if not args.check else args.check)
            self.var_map = tk.BooleanVar(value=True if not args.map else args.map)
            self.var_hgr_mode = tk.StringVar(value="color")
            self.last_result = None
            self.disk_bytes = b""
            self.displayed_entries = {}
            self.current_extracted = None
            self.current_entry = None
            self.hgr_photo = None

            self._history_file = os.path.join(os.path.expanduser("~"), ".list_cat_history.json")
            self.dsk_history = self._load_history()
            self._build_ui()
            self._start_roaming_apple()
            self._setup_drag_and_drop()
            if self.var_path.get() and os.path.exists(self.var_path.get()):
                self.refresh()

        def _build_ui(self):
            pad = {"padx": 10, "pady": 6}

            # 1. Barre fichier disquette
            self.top_frame = ttk.LabelFrame(self.root, text="Image disquette (.DSK / .DO / .PO)", padding=8)
            self.top_frame.pack(fill="x", **pad)
            top = self.top_frame

            self.cb_path = ttk.Combobox(top, textvariable=self.var_path, values=self.dsk_history)
            self.cb_path.pack(side="left", fill="x", expand=True, padx=(0, 6))
            self.cb_path.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
            self.cb_path.bind("<Return>", lambda _e: self.refresh())
            self.cb_path.bind("<Button-1>", self._on_path_click)
            ttk.Button(top, text="Parcourir...", command=self.browse_file).pack(side="left", padx=2)
            ttk.Button(top, text="Recharger", command=self.refresh).pack(side="left", padx=2)
            ttk.Button(top, text="Exporter JSON...", command=self.export_json).pack(side="left", padx=(8, 0))

            # 2. Barre d'options / filtres
            opts = ttk.LabelFrame(self.root, text="Parametres d'inspection", padding=8)
            opts.pack(fill="x", padx=10, pady=(0, 6))

            ttk.Label(opts, text="Tri :").grid(row=0, column=0, sticky="w")
            cb_sort = ttk.Combobox(
                opts, textvariable=self.var_sort, values=["disk", "name", "type", "sectors"],
                state="readonly", width=10,
            )
            cb_sort.grid(row=0, column=1, padx=(4, 14))
            cb_sort.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

            ttk.Label(opts, text="Type :").grid(row=0, column=2, sticky="w")
            cb_flt = ttk.Combobox(
                opts, textvariable=self.var_filter,
                values=["Tous", "T", "I", "A", "B", "S", "R", "DIR", "SYS", "TXT", "BIN", "BAS"],
                state="readonly", width=7,
            )
            cb_flt.grid(row=0, column=3, padx=(4, 14))
            cb_flt.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

            ttk.Label(opts, text="Recherche :").grid(row=0, column=4, sticky="w")
            ent_search = ttk.Entry(opts, textvariable=self.var_search, width=18)
            ent_search.grid(row=0, column=5, padx=(4, 14))
            ent_search.bind("<KeyRelease>", lambda _e: self._render_views())

            ttk.Checkbutton(opts, text="Details (-d)", variable=self.var_details, command=self.refresh).grid(row=0, column=6, padx=6)
            ttk.Checkbutton(opts, text="Supprimes (--deleted)", variable=self.var_deleted, command=self.refresh).grid(row=0, column=7, padx=6)
            ttk.Checkbutton(opts, text="Verifier VTOC (--check)", variable=self.var_check, command=self.refresh).grid(row=0, column=8, padx=6)
            ttk.Checkbutton(opts, text="Carte (--map)", variable=self.var_map, command=self._render_views).grid(row=0, column=9, padx=6)

            # 3. Resume capacite
            cap_frame = ttk.Frame(self.root, padding=(10, 2))
            cap_frame.pack(fill="x")
            self.lbl_summary = ttk.Label(cap_frame, text="Aucune disquette chargee.", font=("Segoe UI", 9, "bold"))
            self.lbl_summary.pack(side="left")
            self.prog_usage = ttk.Progressbar(cap_frame, length=220, mode="determinate", maximum=100)
            self.prog_usage.pack(side="right", padx=(8, 0))
            self.lbl_pct = ttk.Label(cap_frame, text="0%")
            self.lbl_pct.pack(side="right")

            # 4. Onglets principaux
            self.nb = ttk.Notebook(self.root)
            self.nb.pack(fill="both", expand=True, padx=10, pady=(4, 10))

            # Tab 1 : Catalogue + Apercu adaptatif
            tab_cat = ttk.Frame(self.nb)
            self.nb.add(tab_cat, text="Catalogue")

            paned = ttk.PanedWindow(tab_cat, orient="horizontal")
            paned.pack(fill="both", expand=True)

            left_pane = ttk.Frame(paned)
            right_pane = ttk.Frame(paned, padding=(8, 6))
            paned.add(left_pane, weight=3)
            paned.add(right_pane, weight=3)

            cols = ("locked", "name", "type", "sectors", "ts", "addr", "size", "status")
            self.tree = ttk.Treeview(left_pane, columns=cols, show="headings", selectmode="browse")
            headers = {
                "locked": ("Verr.", 44, "center"),
                "name": ("Nom du fichier", 200, "w"),
                "type": ("Type", 48, "center"),
                "sectors": ("Sect./Blocs", 72, "e"),
                "ts": ("T/S ou Bloc", 78, "center"),
                "addr": ("Adresse", 68, "center"),
                "size": ("Taille (o)", 75, "e"),
                "status": ("Statut / Remarques", 130, "w"),
            }
            for col_id, (label, width, anchor) in headers.items():
                self.tree.heading(col_id, text=label, command=lambda c=col_id: self._sort_column(c))
                self.tree.column(col_id, width=width, anchor=anchor)

            self.tree.tag_configure("warn", foreground="#B45309", background="#FEF3C7")
            self.tree.tag_configure("deleted", foreground="#6B7280", background="#F3F4F6")
            self.tree.tag_configure("even", background="#F9FAFB")

            vsb = ttk.Scrollbar(left_pane, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=vsb.set)
            self.tree.pack(side="left", fill="both", expand=True)
            vsb.pack(side="right", fill="y")
            self.tree.bind("<<TreeviewSelect>>", self._on_select_file)

            # Panneau droit : Apercu adaptatif du fichier selectionne
            pv_hdr = ttk.Frame(right_pane)
            pv_hdr.pack(fill="x", pady=(0, 4))
            self.lbl_pv_badge = tk.Label(
                pv_hdr, text="--", font=("Segoe UI", 9, "bold"),
                bg="#E5E7EB", fg="#111827", padx=8, pady=2,
            )
            self.lbl_pv_badge.pack(side="left", padx=(0, 8))
            self.lbl_pv_title = ttk.Label(
                pv_hdr, text="Cliquez sur un fichier pour voir son contenu",
                font=("Segoe UI", 10, "bold"),
            )
            self.lbl_pv_title.pack(side="left", fill="x", expand=True)
            self.btn_export_file = ttk.Button(
                pv_hdr, text="Exporter...", command=self.export_selected_file, state="disabled",
            )
            self.btn_export_file.pack(side="right")

            self.lbl_pv_meta = ttk.Label(right_pane, text="", foreground="#4B5563")
            self.lbl_pv_meta.pack(fill="x", pady=(0, 4))

            self.lbl_pv_warn = tk.Label(
                right_pane, text="", bg="#FEF3C7", fg="#92400E",
                anchor="w", padx=6, pady=3, justify="left", wraplength=520,
            )

            self.preview_nb = ttk.Notebook(right_pane)
            self.preview_nb.pack(fill="both", expand=True)

            # Onglets reutilisables pour l'apercu
            self.pv_tabs = {}
            for key, title in [
                ("primary", "Contenu"),
                ("hgr", "Ecran HGR"),
                ("disasm", "Desassemblage 6502"),
                ("strings", "Chaines ASCII"),
                ("hex", "Hexadecimal"),
            ]:
                frm = ttk.Frame(self.preview_nb)
                if key == "hgr":
                    hbar = ttk.Frame(frm, padding=4)
                    hbar.pack(fill="x")
                    ttk.Radiobutton(
                        hbar, text="Couleur NTSC", variable=self.var_hgr_mode,
                        value="color", command=self._refresh_hgr_canvas,
                    ).pack(side="left", padx=(0, 10))
                    ttk.Radiobutton(
                        hbar, text="Monochrome Vert", variable=self.var_hgr_mode,
                        value="mono", command=self._refresh_hgr_canvas,
                    ).pack(side="left")
                    canvas = tk.Canvas(frm, bg="#000000", highlightthickness=0)
                    canvas.pack(fill="both", expand=True)
                    self.pv_tabs[key] = (frm, title, canvas)
                else:
                    txt = tk.Text(frm, wrap="none", font=("Consolas", 10), bg="#FFFFFF", undo=False)
                    y_sb = ttk.Scrollbar(frm, orient="vertical", command=txt.yview)
                    x_sb = ttk.Scrollbar(frm, orient="horizontal", command=txt.xview)
                    txt.configure(yscrollcommand=y_sb.set, xscrollcommand=x_sb.set, state="disabled")
                    txt.grid(row=0, column=0, sticky="nsew")
                    y_sb.grid(row=0, column=1, sticky="ns")
                    x_sb.grid(row=1, column=0, sticky="ew")
                    frm.rowconfigure(0, weight=1)
                    frm.columnconfigure(0, weight=1)
                    self.pv_tabs[key] = (frm, title, txt)

            # Tab 2 : Carte VTOC / Bitmap
            self.tab_map = ttk.Frame(self.nb)
            self.nb.add(self.tab_map, text="Carte VTOC / Bitmap")

            map_top = ttk.Frame(self.tab_map, padding=8)
            map_top.pack(fill="x")
            self.lbl_map_hover = ttk.Label(map_top, text="Survolez une case pour inspecter.")
            self.lbl_map_hover.pack(side="left")

            legend = ttk.Frame(map_top)
            legend.pack(side="right")
            for color, text in [("#22C55E", "Libre"), ("#3B82F6", "Donnees"), ("#64748B", "Systeme"), ("#F59E0B", "Catalogue")]:
                sw = tk.Canvas(legend, width=12, height=12, highlightthickness=1, highlightbackground="#374151")
                sw.create_rectangle(0, 0, 12, 12, fill=color, outline="")
                sw.pack(side="left", padx=(8, 2))
                ttk.Label(legend, text=text).pack(side="left")

            self.canvas_map = tk.Canvas(self.tab_map, bg="#FFFFFF", highlightthickness=0)
            self.canvas_map.pack(fill="both", expand=True, padx=10, pady=(0, 10))
            self.canvas_map.bind("<Configure>", lambda _e: self._draw_vtoc_map())

            # Tab 3 : Diagnostic VTOC
            tab_diag = ttk.Frame(self.nb, padding=8)
            self.nb.add(tab_diag, text="Diagnostic (--check)")
            self.txt_diag = tk.Text(tab_diag, wrap="word", font=("Consolas", 10), state="disabled", bg="#F9FAFB")
            self.txt_diag.pack(fill="both", expand=True)

        def browse_file(self):
            path = filedialog.askopenfilename(
                title="Choisir une image Apple II (.DSK / .DO / .PO)",
                filetypes=[("Images Apple II", "*.dsk *.do *.po"), ("Tous les fichiers", "*.*")],
            )
            if path:
                self.var_path.set(path)
                self.refresh()

        def _setup_drag_and_drop(self):
            """Active le glisser-deposer de fichiers disquette sous Windows (ctypes 64/32 bits)."""
            if sys.platform != "win32":
                return
            try:
                import ctypes
                from collections import deque
                from ctypes import wintypes

                self.root.update_idletasks()
                hwnd = self.root.winfo_id()
                if not hwnd:
                    return

                user32 = ctypes.WinDLL("user32", use_last_error=True)
                shell32 = ctypes.WinDLL("shell32", use_last_error=True)

                lresult_type = getattr(wintypes, "LRESULT", ctypes.c_ssize_t)
                wndproc_type = ctypes.WINFUNCTYPE(
                    lresult_type, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
                )

                is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
                get_wnd_long = user32.GetWindowLongPtrW if is_64 else user32.GetWindowLongW
                set_wnd_long = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW
                get_wnd_long.argtypes = [wintypes.HWND, ctypes.c_int]
                get_wnd_long.restype = ctypes.c_void_p
                set_wnd_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
                set_wnd_long.restype = ctypes.c_void_p

                user32.CallWindowProcW.argtypes = [
                    ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
                ]
                user32.CallWindowProcW.restype = lresult_type

                shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
                shell32.DragQueryFileW.argtypes = [
                    wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT
                ]
                shell32.DragQueryFileW.restype = wintypes.UINT
                shell32.DragFinish.argtypes = [wintypes.HANDLE]

                gwl_wndproc = -4
                wm_dropfiles = 0x0233

                self._drop_queue = deque()
                old_wndproc = get_wnd_long(hwnd, gwl_wndproc)

                def _wndproc(h, msg, wp, lp):
                    if msg == wm_dropfiles:
                        hdrop = ctypes.c_void_p(wp)
                        count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                        dropped = []
                        for idx in range(count):
                            length = shell32.DragQueryFileW(hdrop, idx, None, 0)
                            if length > 0:
                                buf = ctypes.create_unicode_buffer(length + 1)
                                shell32.DragQueryFileW(hdrop, idx, buf, length + 1)
                                dropped.append(buf.value)
                        shell32.DragFinish(hdrop)
                        if dropped:
                            self._drop_queue.append(dropped)
                        return 0
                    return user32.CallWindowProcW(old_wndproc, h, msg, wp, lp)

                self._wndproc_cb = wndproc_type(_wndproc)
                set_wnd_long(hwnd, gwl_wndproc, ctypes.cast(self._wndproc_cb, ctypes.c_void_p))
                shell32.DragAcceptFiles(hwnd, True)
                self.top_frame.config(text="Image disquette (.DSK / .DO / .PO) — glisser-deposer actif")
                self.root.after(80, self._poll_drop_queue)
            except Exception:
                pass

        def _poll_drop_queue(self):
            while getattr(self, "_drop_queue", None):
                files = self._drop_queue.popleft()
                self._on_drop_files(files)
            self.root.after(80, self._poll_drop_queue)

        def _on_drop_files(self, files):
            if not files:
                return
            paths = [p for p in files if isinstance(p, str) and os.path.isfile(p)]
            if not paths:
                return
            disk_exts = (".dsk", ".do", ".po")
            chosen = next(
                (p for p in paths if os.path.splitext(p)[1].lower() in disk_exts),
                paths[0],
            )
            self.var_path.set(chosen)
            self.refresh()

        def _sort_column(self, col_id):
            mapping = {"name": "name", "type": "type", "sectors": "sectors"}
            if col_id in mapping:
                self.var_sort.set(mapping[col_id])
                self.refresh()

        def refresh(self):
            path = self.var_path.get().strip()
            if not path:
                return
            flt = None if self.var_filter.get() == "Tous" else self.var_filter.get()
            try:
                with open(path, "rb") as f:
                    self.disk_bytes = f.read()
                self.last_result = analyze_disk(
                    path,
                    sort_by=self.var_sort.get(),
                    file_filter=flt,
                    show_details=self.var_details.get(),
                    show_deleted=self.var_deleted.get(),
                    run_check=self.var_check.get(),
                )
            except Exception as exc:
                messagebox.showerror("Erreur de lecture", str(exc))
                return
            self._add_to_history(path)
            self._render_views()

        def _load_history(self):
            try:
                if os.path.exists(self._history_file):
                    with open(self._history_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, list):
                        return [p for p in data if isinstance(p, str) and p]
            except Exception:
                pass
            return []

        def _add_to_history(self, path):
            norm = os.path.normpath(path)
            self.dsk_history = [norm] + [p for p in self.dsk_history if os.path.normpath(p) != norm]
            self.dsk_history = self.dsk_history[:15]
            if hasattr(self, "cb_path"):
                self.cb_path["values"] = self.dsk_history
            try:
                with open(self._history_file, "w", encoding="utf-8") as f:
                    json.dump(self.dsk_history, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        def _on_path_click(self, event):
            if not self.dsk_history:
                return
            # Ouvre la liste deroulante au clic sur le champ texte (hors fleche native)
            if event.x < max(0, self.cb_path.winfo_width() - 22):
                self.cb_path.after(10, lambda: self.cb_path.event_generate("<Down>"))

        def _start_roaming_apple(self):
            if self._bg_img is None:
                return
            self._roam_x = 40
            self._roam_y = 80
            self._roam_dx = 2
            self._roam_dy = 2
            self._roam_dragging = False
            self._drag_off_x = 0
            self._drag_off_y = 0
            key_color = "#010203"
            self._roam_win = tk.Toplevel(self.root)
            self._roam_win.overrideredirect(True)
            self._roam_win.configure(bg=key_color)
            try:
                self._roam_win.wm_attributes("-transparentcolor", key_color)
            except tk.TclError:
                pass
            self._roam_win.transient(self.root)
            lbl = tk.Label(self._roam_win, image=self._bg_img, borderwidth=0, bg=key_color, cursor="fleur")
            lbl.pack()
            lbl.bind("<ButtonPress-1>", self._on_apple_press)
            lbl.bind("<B1-Motion>", self._on_apple_drag)
            lbl.bind("<ButtonRelease-1>", self._on_apple_release)
            self.root.after(50, self._animate_apple)

        def _on_apple_press(self, event):
            self._roam_dragging = True
            self._drag_off_x = event.x
            self._drag_off_y = event.y

        def _on_apple_drag(self, event):
            if not getattr(self, "_roam_dragging", False):
                return
            nx = event.x_root - self._drag_off_x
            ny = event.y_root - self._drag_off_y
            self._roam_x = nx - self.root.winfo_rootx()
            self._roam_y = ny - self.root.winfo_rooty()
            self._roam_win.geometry(f"+{nx}+{ny}")

        def _on_apple_release(self, _event):
            self._roam_dragging = False

        def _animate_apple(self):
            if not hasattr(self, "_roam_win"):
                return
            try:
                if self.root.state() == "iconic" or not self.root.winfo_viewable():
                    self._roam_win.withdraw()
                    self.root.after(100, self._animate_apple)
                    return
                self._roam_win.deiconify()
                if not getattr(self, "_roam_dragging", False):
                    w = self.root.winfo_width()
                    h = self.root.winfo_height()
                    rx = self.root.winfo_rootx()
                    ry = self.root.winfo_rooty()
                    iw = self._bg_img.width()
                    ih = self._bg_img.height()
                    if w > iw and h > ih:
                        self._roam_x += self._roam_dx
                        self._roam_y += self._roam_dy
                        if self._roam_x <= 0:
                            self._roam_x = 0
                            self._roam_dx = abs(self._roam_dx)
                        elif self._roam_x + iw >= w:
                            self._roam_x = w - iw
                            self._roam_dx = -abs(self._roam_dx)
                        if self._roam_y <= 0:
                            self._roam_y = 0
                            self._roam_dy = abs(self._roam_dy)
                        elif self._roam_y + ih >= h:
                            self._roam_y = h - ih
                            self._roam_dy = -abs(self._roam_dy)
                        self._roam_win.geometry(f"+{rx + self._roam_x}+{ry + self._roam_y}")
            except tk.TclError:
                return
            self.root.after(30, self._animate_apple)

        def _render_views(self):
            res = self.last_result
            if not res:
                return

            pct = (res["used_sectors"] / res["total_sectors"] * 100.0) if res["total_sectors"] else 0.0
            self.prog_usage["value"] = pct
            self.lbl_pct.config(text=f"{pct:.1f}%")
            unit_lbl = res["unit_label"].lower()
            self.lbl_summary.config(
                text=(
                    f"[{res['filesystem']}] VOL {res['volume']} | {len(res['entries'])} fichier(s) | "
                    f"Occupe : {res['used_sectors']} {unit_lbl} | "
                    f"Reste : {res['free_sectors']} {unit_lbl} libres "
                    f"({res['free_bytes'] / 1024:.1f} Ko / {res['free_bytes']} o) sur {res['total_bytes'] // 1024} Ko"
                )
            )

            query = self.var_search.get().strip().upper()
            self.tree.delete(*self.tree.get_children())
            self.displayed_entries = {}
            self._clear_preview()
            for idx, e in enumerate(res["entries"]):
                if query and query not in e["name"].upper():
                    continue
                addr = e["load_addr"] if self.var_details.get() and e["load_addr"] else ""
                size = str(e["byte_len"]) if self.var_details.get() and e["byte_len"] is not None else ""
                ts = e["ts"] if (self.var_details.get() or e["deleted"]) else ""
                status = ""
                tag = "even" if idx % 2 == 0 else ""
                if e["deleted"]:
                    status = e["info"]
                    tag = "deleted"
                elif e["over_dos_limit"]:
                    status = "Attention : depasse $9600"
                    tag = "warn"

                iid = self.tree.insert(
                    "",
                    "end",
                    values=(e["locked"].strip(), e["name"], e["type"], e["sectors"], ts, addr, size, status),
                    tags=(tag,) if tag else (),
                )
                self.displayed_entries[iid] = e

            self._draw_vtoc_map()
            self._render_diag()

        def _set_text(self, widget, content):
            widget.config(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", content)
            widget.config(state="disabled")

        def _clear_preview(self):
            self.current_entry = None
            self.current_extracted = None
            self.lbl_pv_badge.config(text="--", bg="#E5E7EB", fg="#111827")
            self.lbl_pv_title.config(text="Cliquez sur un fichier pour voir son contenu")
            self.lbl_pv_meta.config(text="")
            self.lbl_pv_warn.pack_forget()
            self.btn_export_file.config(state="disabled")
            for tab_id in self.preview_nb.tabs():
                self.preview_nb.forget(tab_id)

        def _on_select_file(self, _event=None):
            sel = self.tree.selection()
            if not sel or not self.last_result:
                return
            entry = self.displayed_entries.get(sel[0])
            if not entry:
                return
            self.current_entry = entry
            ext = extract_file_content(self.disk_bytes, self.last_result, entry)
            self.current_extracted = ext

            ftype = entry["type"]
            badge_colors = {
                "A": ("#DCFCE7", "#166534"), "BAS": ("#DCFCE7", "#166534"),
                "I": ("#E0E7FF", "#3730A3"), "INT": ("#E0E7FF", "#3730A3"),
                "B": ("#FEE2E2", "#991B1B"), "BIN": ("#FEE2E2", "#991B1B"), "SYS": ("#FEE2E2", "#991B1B"),
                "T": ("#FEF9C3", "#854D0E"), "TXT": ("#FEF9C3", "#854D0E"),
                "DIR": ("#F3E8FF", "#6B21A8"),
            }
            bg, fg = badge_colors.get(ftype, ("#E5E7EB", "#1F2937"))
            self.lbl_pv_badge.config(text=ftype, bg=bg, fg=fg)
            self.lbl_pv_title.config(text=entry["name"])

            addr_txt = f" | Adresse : ${ext['load_addr']:04X}" if ext["load_addr"] is not None else ""
            unit_lbl = self.last_result["unit_label"].lower()
            self.lbl_pv_meta.config(
                text=f"Taille utile : {ext['byte_len']} o | {entry['sectors']} {unit_lbl} ({entry['ts']}){addr_txt}"
            )
            self.btn_export_file.config(state="normal" if ext["payload"] else "disabled")

            if ext["warnings"]:
                self.lbl_pv_warn.config(text=" / ".join(ext["warnings"]))
                self.lbl_pv_warn.pack(fill="x", pady=(0, 4), before=self.preview_nb)
            else:
                self.lbl_pv_warn.pack_forget()

            for tab_id in self.preview_nb.tabs():
                self.preview_nb.forget(tab_id)

            payload = ext["payload"]
            base_addr = ext["load_addr"] if ext["load_addr"] is not None else 0x0800
            is_hgr = (8184 <= len(payload) <= 8192) or (
                ext["load_addr"] in (0x2000, 0x4000) and len(payload) >= 8184
            )

            # Adapte les onglets et le contenu selon le type de fichier
            if ftype in ("A", "BAS"):
                frm, _, txt = self.pv_tabs["primary"]
                self.preview_nb.add(frm, text="Applesoft BASIC")
                self._set_text(txt, detokenize_applesoft(payload))
                self._add_text_tab("strings", "Chaines ASCII", extract_ascii_strings(payload))
                self._add_text_tab("hex", "Hexadecimal", format_hex_dump(payload, base_addr=0x0801))

            elif ftype in ("I", "INT"):
                frm, _, txt = self.pv_tabs["primary"]
                self.preview_nb.add(frm, text="Integer BASIC / Source S-C")
                self._set_text(txt, detokenize_integer_basic(payload))
                self._add_text_tab("strings", "Chaines ASCII", extract_ascii_strings(payload))
                self._add_text_tab("hex", "Hexadecimal", format_hex_dump(payload, base_addr=0))

            elif ftype in ("T", "TXT"):
                frm, _, txt = self.pv_tabs["primary"]
                self.preview_nb.add(frm, text="Texte Apple II")
                self._set_text(txt, decode_apple_text(payload))
                self._add_text_tab("hex", "Hexadecimal", format_hex_dump(payload, base_addr=0))

            elif ftype == "DIR":
                frm, _, txt = self.pv_tabs["primary"]
                self.preview_nb.add(frm, text="Contenu du repertoire")
                self._set_text(txt, ext["dir_text"] or "(repertoire vide)")
                self._add_text_tab("hex", "Hexadecimal", format_hex_dump(ext["raw"], base_addr=0))

            elif ftype in ("B", "BIN", "SYS", "S", "R", "REL"):
                if is_hgr:
                    frm_hgr, title_hgr, _ = self.pv_tabs["hgr"]
                    self.preview_nb.add(frm_hgr, text=title_hgr)
                    self._refresh_hgr_canvas()
                self._add_text_tab("disasm", "Desassemblage 6502", disassemble_6502(payload, base_addr=base_addr))
                self._add_text_tab("strings", "Chaines ASCII", extract_ascii_strings(payload))
                frm, _, txt = self.pv_tabs["primary"]
                self.preview_nb.add(frm, text="Texte (ASCII)")
                self._set_text(txt, decode_apple_text(payload))
                self._add_text_tab("hex", "Hexadecimal", format_hex_dump(payload, base_addr=base_addr))

            else:
                # Tout autre type ProDOS / DOS 3.3 (VAR, AWP, ADB, ASP, FOT, PNT, $XX, etc.)
                if is_hgr:
                    frm_hgr, title_hgr, _ = self.pv_tabs["hgr"]
                    self.preview_nb.add(frm_hgr, text=title_hgr)
                    self._refresh_hgr_canvas()
                frm, _, txt = self.pv_tabs["primary"]
                self.preview_nb.add(frm, text=f"Texte ({ftype})")
                self._set_text(txt, decode_apple_text(payload))
                self._add_text_tab("strings", "Chaines ASCII", extract_ascii_strings(payload))
                self._add_text_tab("disasm", "Desassemblage 6502", disassemble_6502(payload, base_addr=base_addr))
                self._add_text_tab("hex", "Hexadecimal", format_hex_dump(payload, base_addr=base_addr))

        def _add_text_tab(self, key, title, content):
            frm, _, txt = self.pv_tabs[key]
            self.preview_nb.add(frm, text=title)
            self._set_text(txt, content)

        def _refresh_hgr_canvas(self):
            if not self.current_extracted:
                return
            _, _, canvas = self.pv_tabs["hgr"]
            canvas.delete("all")
            rows = build_hgr_rows(self.current_extracted["payload"], color_mode=self.var_hgr_mode.get())
            img = tk.PhotoImage(width=560, height=384)
            # Mise a l'echelle x2 rapide ligne par ligne
            for y, row in enumerate(rows):
                scaled_row = " ".join(f"{c} {c}" for c in row)
                line_str = "{" + scaled_row + "}"
                img.put(line_str, to=(0, y * 2))
                img.put(line_str, to=(0, y * 2 + 1))
            self.hgr_photo = img
            canvas.create_image(10, 10, anchor="nw", image=self.hgr_photo)
            canvas.config(scrollregion=(0, 0, 580, 404))

        def export_selected_file(self):
            if not self.current_entry or not self.current_extracted:
                return
            name_clean = self.current_entry["name"].replace("/", "_").strip() or "export"
            out = filedialog.asksaveasfilename(
                title="Exporter le fichier extrait",
                initialfile=name_clean,
                filetypes=[("Tous les fichiers", "*.*")],
            )
            if not out:
                return
            with open(out, "wb") as f:
                f.write(self.current_extracted["payload"])
            messagebox.showinfo("Export", f"Fichier extrait ({len(self.current_extracted['payload'])} octets) vers :\n{out}")

        def _draw_vtoc_map(self):
            self.canvas_map.delete("all")
            res = self.last_result
            if not res or not self.var_map.get():
                if not self.var_map.get():
                    self.canvas_map.create_text(20, 20, anchor="nw", text="Carte masquee (cochez 'Carte (--map)').")
                return

            cw = max(self.canvas_map.winfo_width(), 720)
            ch = max(self.canvas_map.winfo_height(), 360)
            left_pad, top_pad = 48, 28
            rows = max(1, len(res["track_maps"]))
            cols = max(1, res["sectors_per_track"])
            cell_w = max(8, min(22, (cw - left_pad - 20) // rows))
            cell_h = max(8, min(22, (ch - top_pad - 20) // cols))
            is_prodos = (res["filesystem"] == "ProDOS")

            for s in range(cols):
                y0 = top_pad + s * cell_h
                lbl = f"+{s:02d}" if is_prodos else f"S{s:02d}"
                if cols <= 16 or s % 2 == 0:
                    self.canvas_map.create_text(left_pad - 6, y0 + cell_h / 2, text=lbl, anchor="e", font=("Consolas", 8))

            for t, row in enumerate(res["track_maps"]):
                x0 = left_pad + t * cell_w
                step = 5 if rows > 40 else 2
                if t % step == 0:
                    self.canvas_map.create_text(x0 + cell_w / 2, top_pad - 8, text=f"{t:02d}", font=("Consolas", 8))
                for s, ch_state in enumerate(row):
                    y0 = top_pad + s * cell_h
                    if ch_state == ".":
                        color = "#22C55E"
                        state_lbl = "Libre"
                    elif not is_prodos and t < 3:
                        color = "#64748B"
                        state_lbl = "DOS (Boot/Systeme)"
                    elif not is_prodos and t == 17:
                        color = "#F59E0B"
                        state_lbl = "VTOC / Catalogue"
                    elif is_prodos and (t * cols + s) < 2:
                        color = "#64748B"
                        state_lbl = "Boot ProDOS"
                    elif is_prodos and (t * cols + s) < 6:
                        color = "#F59E0B"
                        state_lbl = "Repertoire Racine"
                    else:
                        color = "#3B82F6"
                        state_lbl = "Occupe"

                    rect = self.canvas_map.create_rectangle(
                        x0 + 1, y0 + 1, x0 + cell_w - 1, y0 + cell_h - 1,
                        fill=color, outline="#E5E7EB",
                    )
                    if is_prodos:
                        blk_id = t * cols + s
                        msg = f"Bloc #{blk_id} : {state_lbl}"
                    else:
                        msg = f"Piste T{t:02d} / Secteur S{s:02d} : {state_lbl}"
                    self.canvas_map.tag_bind(
                        rect, "<Enter>",
                        lambda _e, m=msg: self.lbl_map_hover.config(text=m),
                    )

        def _render_diag(self):
            self.txt_diag.config(state="normal")
            self.txt_diag.delete("1.0", "end")
            res = self.last_result
            if not res or res["check"] is None:
                self.txt_diag.insert("end", "Verification desactivee (cochez 'Verifier VTOC (--check)').\n")
            else:
                chk = res["check"]
                if chk["ok"] and not chk["over_dos_9600_warnings"]:
                    self.txt_diag.insert("end", "OK : aucune anomalie detectee.\n")
                else:
                    if chk["ok"]:
                        self.txt_diag.insert("end", "Integrite VTOC/Bitmap <-> Catalogue : OK\n\n")
                    for label, key in [
                        ("Doublons catalogue", "duplicate_catalog_names"),
                        ("Secteurs chevauchants", "overlapping_sectors"),
                        ("Secteurs non marques en VTOC", "missing_vtoc_marks"),
                        ("Secteurs orphelins en VTOC", "orphaned_vtoc_sectors"),
                        ("Erreurs T/S list", "ts_errors"),
                        ("Alerte limite DOS $9600", "over_dos_9600_warnings"),
                    ]:
                        items = chk[key]
                        if items:
                            self.txt_diag.insert("end", f"[{label}] ({len(items)})\n")
                            for item in items:
                                self.txt_diag.insert("end", f"  - {item}\n")
                            self.txt_diag.insert("end", "\n")
            self.txt_diag.config(state="disabled")

        def export_json(self):
            if not self.last_result:
                return
            out = filedialog.asksaveasfilename(
                title="Exporter en JSON",
                defaultextension=".json",
                initialfile=os.path.splitext(self.last_result["disk"])[0] + ".json",
                filetypes=[("JSON", "*.json")],
            )
            if not out:
                return
            res = self.last_result
            payload = {
                "filesystem": res["filesystem"],
                "disk": res["disk"],
                "volume": res["volume"],
                "total_units": res["total_sectors"],
                "used_units": res["used_sectors"],
                "free_units": res["free_sectors"],
                "free_bytes": res["free_bytes"],
                "total_bytes": res["total_bytes"],
                "files": res["entries"],
                "check": res["check"],
                "vtoc_map": {f"R{t:02d}": row for t, row in enumerate(res["track_maps"])},
            }
            with open(out, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("Export JSON", f"Catalogue exporte vers :\n{out}")

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "apple2.disk.inspector.list_cat"
            )
        except Exception:
            pass

    root = tk.Tk()
    DiskInspectorApp(root)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(
        description="Inspecteur de catalogue et capacite Apple II DOS 3.3 & ProDOS (.DSK / .DO / .PO).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemples:\n"
            "  python list_cat.py AI-ASM.DSK\n"
            "  python list_cat.py D:/Emulateurs/AppleWin/contiki-apple2.po -d --check\n"
            "  python list_cat.py AI-ASM.DSK -f B --check\n"
            "  python list_cat.py AI-ASM.DSK --deleted --map\n"
            "  python list_cat.py AI-ASM.DSK --json\n"
            "  python list_cat.py --interface AI-ASM.DSK"
        ),
    )
    parser.add_argument("dsk_path", nargs="?", help="Chemin vers l'image disquette (.dsk, .do, .po)")
    parser.add_argument(
        "--interface",
        action="store_true",
        help="Lance l'interface graphique avec tous les parametres",
    )
    parser.add_argument(
        "-s", "--sort",
        choices=["disk", "name", "type", "sectors"],
        default="disk",
        help="Tri du catalogue (defaut: disk)",
    )
    parser.add_argument(
        "-f", "--filter",
        choices=["T", "I", "A", "B", "S", "R", "DIR", "SYS", "TXT", "BIN", "BAS"],
        default=None,
        help="Filtre par type de fichier (DOS 3.3 ou ProDOS)",
    )
    parser.add_argument(
        "-d", "--details",
        action="store_true",
        help="Affiche T/S ou bloc, adresse/taille et alerte >$9600",
    )
    parser.add_argument(
        "-m", "--map",
        action="store_true",
        help="Affiche la carte VTOC / Bitmap d'occupation",
    )
    parser.add_argument(
        "--deleted",
        action="store_true",
        help="Inclut les fichiers supprimes encore presents dans le catalogue",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verifie la coherence VTOC/Bitmap <-> Catalogue et les limites memoire",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Exporte le resultat en JSON",
    )

    args = parser.parse_args()
    if args.interface:
        launch_gui(args)
        return

    if not args.dsk_path:
        parser.error("le parametre dsk_path est requis sans --interface")

    inspect_disk_cli(
        args.dsk_path,
        sort_by=args.sort,
        file_filter=args.filter,
        show_details=args.details,
        show_map=args.map,
        show_deleted=args.deleted,
        run_check=args.check,
        as_json=args.json,
    )


if __name__ == "__main__":
    main()
