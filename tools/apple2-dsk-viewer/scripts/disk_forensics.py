#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
disk_forensics.py - Moteur multi-format et d'analyse approfondie pour images disquettes Apple II.

Formats conteneurs supportes :
  - RAW (.dsk, .do, .po, .d13, .hdv, .img) y compris DiskCopy 4.2
  - 2IMG (.2mg) : DOS order, ProDOS order, Nibble, commentaire et en-tete complet
  - NIB (.nib) : Pistes GCR brutes (6-et-2 16 secteurs & 5-et-3 13 secteurs)
  - WOZ1 / WOZ2 (.woz) : Flux bitstream avec INFO, TMAP, TRKS, META et decodage GCR

Systemes de fichiers supportes :
  - DOS 3.3 (16 secteurs/piste, 35 ou 40 pistes)
  - DOS 3.2 / 3.1 (13 secteurs/piste, 35 pistes)
  - ProDOS (512 o/bloc, 140 Ko, 800 Ko, disques durs jusqu'a 32 Mo)
  - Apple Pascal (UCSD Pascal)
  - Apple CP/M (2.2 SoftCard)
  - Fallback Brut / Custom / Protege (permet toujours l'exploration secteur par secteur)
"""

import math
import os
import struct
import zlib

import list_cat as lc

# Table de decodage GCR 6-et-2 (nibbles $96..$FF -> valeurs 0..63)
GCR_6_2_ENC = [
    0x96, 0x97, 0x9A, 0x9B, 0x9D, 0x9E, 0x9F, 0xA6,
    0xA7, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF, 0xB2, 0xB3,
    0xB4, 0xB5, 0xB6, 0xB7, 0xB9, 0xBA, 0xBB, 0xBC,
    0xBD, 0xBE, 0xBF, 0xCB, 0xCD, 0xCE, 0xCF, 0xD3,
    0xD6, 0xD7, 0xD9, 0xDA, 0xDB, 0xDC, 0xDD, 0xDE,
    0xDF, 0xE5, 0xE6, 0xE7, 0xE9, 0xEA, 0xEB, 0xEC,
    0xED, 0xEE, 0xEF, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6,
    0xF7, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD, 0xFE, 0xFF,
]
GCR_6_2_DEC = {val: idx for idx, val in enumerate(GCR_6_2_ENC)}

# Table de decodage GCR 5-et-3 (DOS 3.2, 32 valeurs 0..31)
GCR_5_3_ENC = [
    0xAB, 0xAD, 0xAE, 0xAF, 0xB5, 0xB6, 0xB7, 0xBA,
    0xBB, 0xBD, 0xBE, 0xBF, 0xD6, 0xD7, 0xDA, 0xDB,
    0xDD, 0xDE, 0xDF, 0xEA, 0xEB, 0xED, 0xEE, 0xEF,
    0xF5, 0xF6, 0xF7, 0xFA, 0xFB, 0xFD, 0xFE, 0xFF,
]
GCR_5_3_DEC = {val: idx for idx, val in enumerate(GCR_5_3_ENC)}

# Correspondance secteur physique -> secteur logique DOS 3.3
PHYS_TO_DOS33 = [0, 7, 14, 6, 13, 5, 12, 4, 11, 3, 10, 2, 9, 1, 8, 15]

# Signatures ROM & Hardware Apple II pour empreinte 6502
APPLE2_SIGNATURES = {
    0xC000: ("Clavier (KBD)", "io"),
    0xC010: ("Reset Strobe Clavier", "io"),
    0xC020: ("Sortie Cassette", "io"),
    0xC030: ("Haut-parleur ($C030)", "audio"),
    0xC050: ("Mode Graphique (TXTCLR)", "gfx"),
    0xC051: ("Mode Texte (TXTSET)", "gfx"),
    0xC052: ("Plein Ecran (MIXCLR)", "gfx"),
    0xC053: ("Mode Mixte (MIXSET)", "gfx"),
    0xC054: ("Page 1 (LOWSCR)", "gfx"),
    0xC055: ("Page 2 (HISCR)", "gfx"),
    0xC056: ("Basse Res (LORES)", "gfx"),
    0xC057: ("Haute Res (HIRES)", "gfx"),
    0xC05E: ("Double HGR On (SETAN3)", "gfx"),
    0xC05F: ("Double HGR Off (CLRAN3)", "gfx"),
    0xC060: ("Entree Cassette / Bouton 3", "io"),
    0xC061: ("Bouton Paddle 0 (Open Apple)", "io"),
    0xC062: ("Bouton Paddle 1 (Solid Apple)", "io"),
    0xC064: ("Paddle 0 / Joystick X", "io"),
    0xC065: ("Paddle 1 / Joystick Y", "io"),
    0xC070: ("Trigger Paddles (PTRIG)", "io"),
    0xC080: ("Language Card / RAM", "sys"),
    0xC083: ("Language Card R/W", "sys"),
    0x03D0: ("Vecteur DOS 3.3 Warm", "dos"),
    0x03D9: ("DOS 3.3 RWTS ($03D9)", "dos"),
    0x03DC: ("DOS 3.3 Locate RWTS Parms", "dos"),
    0x03E3: ("DOS 3.3 Get RWTS Parms", "dos"),
    0x03F2: ("Vecteur RESET", "sys"),
    0xB7B5: ("DOS 3.3 RWTS direct", "dos"),
    0xBF00: ("ProDOS MLI ($BF00)", "prodos"),
    0xE003: ("Applesoft Warm Start", "rom"),
    0xF3D8: ("Applesoft HGR2", "gfx"),
    0xF3E2: ("Applesoft HGR", "gfx"),
    0xF3F2: ("Applesoft HCLR", "gfx"),
    0xF411: ("Applesoft HPOSN", "gfx"),
    0xF457: ("Applesoft HPLOT", "gfx"),
    0xF53A: ("Applesoft HGLINE", "gfx"),
    0xF6F0: ("Applesoft HCOLOR", "gfx"),
    0xF800: ("Monitor PLOT (LORES)", "gfx"),
    0xF819: ("Monitor HLINE (LORES)", "gfx"),
    0xF828: ("Monitor VLINE (LORES)", "gfx"),
    0xF832: ("Monitor CLRSCR (LORES)", "gfx"),
    0xF864: ("Monitor SETCOL (LORES)", "gfx"),
    0xFB2F: ("Monitor INIT (TEXT)", "rom"),
    0xFB39: ("Monitor SETTXT", "rom"),
    0xFB40: ("Monitor SETGR", "gfx"),
    0xFC22: ("Monitor VTAB", "rom"),
    0xFC58: ("Monitor HOME", "rom"),
    0xFC9C: ("Monitor CLEOL", "rom"),
    0xFCA8: ("Monitor WAIT", "rom"),
    0xFD0C: ("Monitor RDKEY", "rom"),
    0xFD6A: ("Monitor GETLN", "rom"),
    0xFDDA: ("Monitor PRBYTE", "rom"),
    0xFDED: ("Monitor COUT", "rom"),
    0xFE84: ("Monitor SETNORM", "rom"),
    0xFE80: ("Monitor SETINV", "rom"),
    0xFF3A: ("Monitor BELL", "audio"),
}

PASCAL_TYPES = {
    0: "UNKP",
    1: "XDOS",
    2: "CODE",
    3: "TEXT",
    4: "INFO",
    5: "DATA",
    6: "GRAF",
    7: "FOTO",
    8: "SECU",
}


# ---------------------------------------------------------------------------
# Utilitaires GCR (WOZ & NIB)
# ---------------------------------------------------------------------------

def _bits_to_nibbles(bit_bytes, bit_count):
    """Extrait la liste des nibbles GCR synchronises (bit 7 = 1) depuis un flux de bits."""
    nibbles = []
    cur = 0
    total = min(bit_count, len(bit_bytes) * 8)
    for i in range(total):
        b = (bit_bytes[i >> 3] >> (7 - (i & 7))) & 1
        cur = ((cur << 1) | b) & 0xFF
        if cur & 0x80:
            nibbles.append(cur)
            cur = 0
    return nibbles


def _decode_6_and_2_data(nibbles, idx):
    """Decode un champ de donnees 6-et-2 (342 nibbles + 1 checksum) apres D5 AA AD."""
    if idx + 343 > len(nibbles):
        return None, False
    buf = bytearray(342)
    acc = 0
    for i in range(342):
        val = GCR_6_2_DEC.get(nibbles[idx + i])
        if val is None:
            return None, False
        acc ^= val
        if i < 86:
            buf[i] = acc
        else:
            buf[i] = acc
    chk = GCR_6_2_DEC.get(nibbles[idx + 342])
    if chk is None or (acc ^ chk) != 0:
        return None, False

    out = bytearray(256)
    for i in range(256):
        hi6 = (buf[86 + i] & 0x3F) << 2
        aux_idx = i % 86
        shift = (i // 86) * 2
        two_bits = (buf[aux_idx] >> shift) & 0x03
        # Les 2 bits bas sont inverses en ordre sur Apple II
        b0 = (two_bits & 1) << 1
        b1 = (two_bits & 2) >> 1
        out[i] = hi6 | b0 | b1
    return bytes(out), True


def _decode_5_and_3_data(nibbles, idx):
    """Decode un champ de donnees 5-et-3 (410 nibbles + 1 checksum, DOS 3.2 13 secteurs)."""
    if idx + 411 > len(nibbles):
        return None, False
    buf = bytearray(410)
    acc = 0
    for i in range(410):
        val = GCR_5_3_DEC.get(nibbles[idx + i])
        if val is None:
            return None, False
        acc ^= val
        buf[i] = acc
    chk = GCR_5_3_DEC.get(nibbles[idx + 410])
    if chk is None or (acc ^ chk) != 0:
        return None, False

    # Reconstruction 256 octets : 51 groupes de 5 octets + 1 octet final
    # buf[0..153] = 3-bit low parts (154 octets), buf[154..409] = 5-bit high parts (256 octets)
    out = bytearray(256)
    top_off = 154
    for i in range(51):
        b3 = buf[i]
        b4 = buf[i + 51]
        b5 = buf[i + 102]
        out[i * 5 + 0] = ((buf[top_off + i] & 0x1F) << 3) | ((b3 >> 2) & 0x07)
        out[i * 5 + 1] = ((buf[top_off + 51 + i] & 0x1F) << 3) | ((b4 >> 2) & 0x07)
        out[i * 5 + 2] = ((buf[top_off + 102 + i] & 0x1F) << 3) | ((b5 >> 2) & 0x07)
        low4 = ((b3 & 0x02) << 1) | (b4 & 0x02) | ((b5 & 0x02) >> 1)
        out[i * 5 + 3] = ((buf[top_off + 153 + i] & 0x1F) << 3) | (low4 & 0x07)
        low5 = ((b3 & 0x01) << 2) | ((b4 & 0x01) << 1) | (b5 & 0x01)
        out[i * 5 + 4] = ((buf[top_off + 204 + i] & 0x1F) << 3) | (low5 & 0x07)
    # 256e octet (index 255)
    out[255] = ((buf[409] & 0x1F) << 3) | (buf[153] & 0x07)
    return bytes(out), True


def _decode_gcr_track(nibbles):
    """
    Decode tous les secteurs 6-et-2 (16 sect) ou 5-et-3 (13 sect) d'une piste GCR.
    Retourne (sectors_dict_phys, fmt_kind, stats_dict).
    """
    if not nibbles:
        return {}, "empty", {"nibbles": 0, "addr_headers": 0, "valid_sectors": 0, "bad_checksums": 0}

    # On double la liste pour gerer les secteurs a cheval sur la jonction de piste
    doubled = nibbles + nibbles[:600]
    n = len(nibbles)
    sectors_16 = {}
    sectors_13 = {}
    addr_headers = 0
    bad_checksums = 0
    prologues = set()

    i = 0
    while i < n:
        if i + 12 < len(doubled) and doubled[i] == 0xD5 and doubled[i + 1] == 0xAA:
            third = doubled[i + 2]
            if third in (0x96, 0xB5):
                prologues.add(f"D5 AA {third:02X}")
                addr_headers += 1
                vol = ((doubled[i + 3] << 1) | 1) & doubled[i + 4]
                trk = ((doubled[i + 5] << 1) | 1) & doubled[i + 6]
                sec = ((doubled[i + 7] << 1) | 1) & doubled[i + 8]
                chk = ((doubled[i + 9] << 1) | 1) & doubled[i + 10]
                if (vol ^ trk ^ sec ^ chk) == 0:
                    # Recherche du prologue de donnees D5 AA AD dans les 45 nibbles suivants
                    for j in range(i + 11, min(i + 65, len(doubled) - 4)):
                        if doubled[j] == 0xD5 and doubled[j + 1] == 0xAA and doubled[j + 2] == 0xAD:
                            if third == 0x96 and sec < 16:
                                data, ok = _decode_6_and_2_data(doubled, j + 3)
                                if ok:
                                    sectors_16.setdefault(sec, data)
                                else:
                                    bad_checksums += 1
                            elif third == 0xB5 and sec < 13:
                                data, ok = _decode_5_and_3_data(doubled, j + 3)
                                if ok:
                                    sectors_13.setdefault(sec, data)
                                else:
                                    bad_checksums += 1
                            break
                i += 11
                continue
        i += 1

    if len(sectors_13) > len(sectors_16):
        fmt_kind = "13-sec (5&3)"
        chosen = sectors_13
    else:
        fmt_kind = "16-sec (6&2)" if sectors_16 else "custom/unreadable"
        chosen = sectors_16

    return chosen, fmt_kind, {
        "nibbles": len(nibbles),
        "addr_headers": addr_headers,
        "valid_sectors": len(chosen),
        "bad_checksums": bad_checksums,
        "prologues": sorted(prologues),
    }


def _reconstruct_from_nibble_tracks(track_nibbles_list, track_numbers=None):
    """Reconstruit une image disque logique (DOS order 16-sec ou 13-sec) depuis des pistes GCR."""
    num_tracks = len(track_nibbles_list)
    decoded_tracks = []
    count_16 = 0
    count_13 = 0
    for idx, nibs in enumerate(track_nibbles_list):
        secs, kind, st = _decode_gcr_track(nibs)
        tnum = track_numbers[idx] if track_numbers else idx
        st["track"] = tnum
        st["kind"] = kind
        decoded_tracks.append((tnum, secs, kind, st))
        if kind.startswith("16"):
            count_16 += len(secs)
        elif kind.startswith("13"):
            count_13 += len(secs)

    is_13 = count_13 > count_16
    spt = 13 if is_13 else 16
    max_t = max([35] + [t + 1 for t, _, _, _ in decoded_tracks])
    if max_t not in (35, 40):
        max_t = 35 if max_t <= 35 else 40
    logical = bytearray(max_t * spt * 256)

    for tnum, secs, _, _ in decoded_tracks:
        if tnum < 0 or tnum >= max_t:
            continue
        for phys_s, data in secs.items():
            if is_13:
                if phys_s < 13:
                    off = (tnum * 13 + phys_s) * 256
                    logical[off:off + 256] = data
            else:
                if phys_s < 16:
                    dos_s = PHYS_TO_DOS33[phys_s]
                    off = (tnum * 16 + dos_s) * 256
                    logical[off:off + 256] = data

    gcr_summary = [st for _, _, _, st in decoded_tracks]
    return bytes(logical), spt, max_t, gcr_summary


# ---------------------------------------------------------------------------
# Parseurs de conteneurs (WOZ1/2, 2IMG, NIB, DiskCopy, RAW)
# ---------------------------------------------------------------------------

def _parse_woz(raw):
    magic = raw[:4]
    ver_num = 1 if magic == b"WOZ1" else 2
    crc_stored = struct.unpack("<I", raw[8:12])[0]
    crc_calc = zlib.crc32(raw[12:]) & 0xFFFFFFFF
    crc_valid = (crc_stored == 0 or crc_stored == crc_calc)

    chunks = {}
    pos = 12
    while pos + 8 <= len(raw):
        cid = raw[pos:pos + 4].decode("ascii", errors="replace")
        clen = struct.unpack("<I", raw[pos + 4:pos + 8])[0]
        cdata = raw[pos + 8:pos + 8 + clen]
        chunks[cid] = cdata
        pos += 8 + clen

    info = {}
    if "INFO" in chunks and len(chunks["INFO"]) >= 37:
        ic = chunks["INFO"]
        hw_mask = struct.unpack("<H", ic[42:44])[0] if len(ic) >= 44 else 0
        hw_names = []
        hw_map = [
            (0x0001, "Apple II"), (0x0002, "Apple II+"), (0x0004, "Apple IIe"),
            (0x0008, "Apple IIc"), (0x0010, "Apple IIe Enh"), (0x0020, "Apple IIgs"),
            (0x0040, "Apple IIc+"), (0x0080, "Apple III"), (0x0100, "Laser 128"),
        ]
        for bit, name in hw_map:
            if hw_mask & bit:
                hw_names.append(name)
        boot_fmt_map = {0: "Inconnu", 1: "16 secteurs", 2: "13 secteurs", 3: "16 & 13 secteurs"}
        info = {
            "info_version": ic[0],
            "disk_type": "5.25\"" if ic[1] == 1 else ("3.5\"" if ic[1] == 2 else str(ic[1])),
            "write_protected": bool(ic[2]),
            "synchronized": bool(ic[3]),
            "cleaned": bool(ic[4]),
            "creator": ic[5:37].decode("utf-8", errors="replace").rstrip("\x00 "),
            "disk_sides": ic[37] if len(ic) > 37 else 1,
            "boot_sector_format": boot_fmt_map.get(ic[38], str(ic[38])) if len(ic) > 38 else "?",
            "optimal_bit_timing_ns": (ic[39] * 125) if len(ic) > 39 else None,
            "compatible_hardware": hw_names,
            "required_ram_kb": struct.unpack("<H", ic[44:46])[0] if len(ic) >= 46 else None,
            "largest_track_blocks": struct.unpack("<H", ic[46:48])[0] if len(ic) >= 48 else None,
        }

    meta = {}
    if "META" in chunks:
        txt = chunks["META"].decode("utf-8", errors="replace")
        for line in txt.splitlines():
            if "\t" in line:
                k, v = line.split("\t", 1)
                meta[k.strip()] = v.strip()

    tmap = list(chunks.get("TMAP", b"")[:160])
    half_tracks = [i / 4.0 for i, idx in enumerate(tmap) if idx != 0xFF and (i % 4) != 0]

    track_nibbles = []
    track_nums = []
    if "TRKS" in chunks and tmap:
        tc = chunks["TRKS"]
        if ver_num == 1:
            for q in range(0, min(160, len(tmap)), 4):
                tidx = tmap[q]
                if tidx == 0xFF:
                    continue
                off = tidx * 6656
                if off + 6656 <= len(tc):
                    bytes_used = struct.unpack("<H", tc[off + 6646:off + 6648])[0]
                    bit_count = struct.unpack("<H", tc[off + 6648:off + 6650])[0]
                    nibs = _bits_to_nibbles(tc[off:off + min(bytes_used, 6646)], bit_count)
                    track_nibbles.append(nibs)
                    track_nums.append(q // 4)
        else:
            # WOZ2 : 160 entrees de 8 octets (starting_block, block_count, bit_count)
            for q in range(0, min(160, len(tmap)), 4):
                tidx = tmap[q]
                if tidx == 0xFF or tidx >= 160:
                    continue
                eoff = tidx * 8
                if eoff + 8 > len(tc):
                    continue
                sblk, bcnt, bit_count = struct.unpack("<HHI", tc[eoff:eoff + 8])
                if sblk >= 3 and bcnt > 0:
                    raw_off = sblk * 512
                    raw_end = raw_off + bcnt * 512
                    if raw_end <= len(raw):
                        nibs = _bits_to_nibbles(raw[raw_off:raw_end], bit_count)
                        track_nibbles.append(nibs)
                        track_nums.append(q // 4)

    logical, spt, max_t, gcr_summary = _reconstruct_from_nibble_tracks(track_nibbles, track_nums)
    container_meta = {
        "container": f"WOZ{ver_num}",
        "crc_valid": crc_valid,
        "chunks": sorted(chunks.keys()),
        "info": info,
        "meta": meta,
        "tracks_present": len(track_nums),
        "half_or_quarter_tracks": half_tracks[:24],
        "gcr_tracks": gcr_summary,
    }
    return logical, container_meta, ("d13" if spt == 13 else "dsk")


def _parse_2mg(raw):
    creator = raw[4:8].decode("ascii", errors="replace")
    hdr_size, ver, img_fmt = struct.unpack("<HHI", raw[8:16])
    flags, blocks, data_off, data_len, cmt_off, cmt_len, cr_off, cr_len = struct.unpack("<IIIIIIII", raw[16:48])
    payload = raw[data_off:data_off + data_len] if data_len > 0 else raw[hdr_size:]
    comment = ""
    if cmt_len > 0 and cmt_off + cmt_len <= len(raw):
        comment = raw[cmt_off:cmt_off + cmt_len].decode("utf-8", errors="replace").strip("\x00 ")

    fmt_map = {0: "DOS 3.3 sector order", 1: "ProDOS block order", 2: "Nibble GCR"}
    locked = bool(flags & 0x80000000)
    has_vol = bool(flags & 0x00000100)
    dos_vol = flags & 0xFF

    gcr_summary = None
    hint_ext = "po" if img_fmt == 1 else "dsk"
    if img_fmt == 2:
        hint_ext = "nib"
        n_tracks = len(payload) // 6656
        track_nibs = []
        for t in range(n_tracks):
            tbytes = payload[t * 6656:(t + 1) * 6656]
            track_nibs.append([b for b in tbytes if b & 0x80])
        payload, spt, _, gcr_summary = _reconstruct_from_nibble_tracks(track_nibs)
        hint_ext = "d13" if spt == 13 else "dsk"

    meta = {
        "container": "2IMG",
        "creator": creator,
        "version": ver,
        "image_format_code": img_fmt,
        "image_format": fmt_map.get(img_fmt, f"Inconnu ({img_fmt})"),
        "locked": locked,
        "dos_volume_flag": dos_vol if has_vol else None,
        "blocks_declared": blocks,
        "data_offset": data_off,
        "data_length": len(payload),
        "comment": comment,
        "creator_data_len": cr_len,
        "gcr_tracks": gcr_summary,
    }
    return payload, meta, hint_ext


def _parse_nib(raw):
    n_tracks = len(raw) // 6656
    track_nibs = []
    for t in range(n_tracks):
        tbytes = raw[t * 6656:(t + 1) * 6656]
        track_nibs.append([b for b in tbytes if b & 0x80])
    logical, spt, max_t, gcr_summary = _reconstruct_from_nibble_tracks(track_nibs)
    meta = {
        "container": "NIB (Raw GCR)",
        "tracks_present": n_tracks,
        "bytes_per_raw_track": 6656,
        "decoded_sectors_per_track": spt,
        "gcr_tracks": gcr_summary,
    }
    return logical, meta, ("d13" if spt == 13 else "dsk")


def load_disk_container(dsk_path):
    """Charge n'importe quelle image disquette Apple II et retourne (logical_bytes, container_meta, hint_ext, raw_bytes)."""
    with open(dsk_path, "rb") as f:
        raw = f.read()

    ext = os.path.splitext(dsk_path)[1].lower().lstrip(".")
    if len(raw) >= 12 and raw[:4] in (b"WOZ1", b"WOZ2") and raw[4:8] == b"\xFF\x0A\x0D\x0A":
        logical, cmeta, hint = _parse_woz(raw)
        return logical, cmeta, hint, raw

    if len(raw) >= 64 and raw[:4] == b"2IMG":
        logical, cmeta, hint = _parse_2mg(raw)
        return logical, cmeta, hint, raw

    if ext == "nib" or (len(raw) in (35 * 6656, 40 * 6656)):
        logical, cmeta, hint = _parse_nib(raw)
        return logical, cmeta, hint, raw

    # DiskCopy 4.2 header (84 octets, signature $0100 aux octets 82..83)
    if len(raw) > 84 and raw[82:84] == b"\x01\x00":
        data_sz = struct.unpack(">I", raw[64:68])[0]
        if 84 + data_sz == len(raw):
            name_len = raw[0]
            dc_name = raw[1:1 + min(63, name_len)].decode("mac_roman", errors="replace")
            return raw[84:], {
                "container": "DiskCopy 4.2",
                "dc_label": dc_name,
                "data_length": data_sz,
            }, "po", raw

    return raw, {
        "container": f"RAW (.{ext.upper()})" if ext else "RAW",
        "data_length": len(raw),
    }, ext, raw


# ---------------------------------------------------------------------------
# Systemes de fichiers supplementaires : DOS 3.2 (13 sect), Pascal, CP/M, Brut
# ---------------------------------------------------------------------------

def is_valid_dos32_13(disk):
    """Detecte une image DOS 3.1/3.2 (35 pistes x 13 secteurs x 256 octets)."""
    if len(disk) < 35 * 13 * 256:
        return False
    vtoc = lc.read_sector(disk, 17, 0, 13)
    if len(vtoc) < 256:
        return False
    cat_t, cat_s = vtoc[0x01], vtoc[0x02]
    tracks = vtoc[0x34]
    spt = vtoc[0x35]
    bps = struct.unpack("<H", vtoc[0x36:0x38])[0]
    return (
        1 <= cat_t < 35
        and 0 <= cat_s < 13
        and tracks == 35
        and spt == 13
        and bps == 256
    )


def analyze_dos32(disk, dsk_path, show_deleted=False):
    """Analyse une image DOS 3.1 / 3.2 (13 secteurs/piste)."""
    vtoc = lc.read_sector(disk, 17, 0, 13)
    cat_track = vtoc[0x01]
    cat_sector = vtoc[0x02]
    volume = vtoc[0x06]
    tracks = vtoc[0x34] or 35
    spt = 13
    bps = 256

    entries = []
    visited_cat = set()
    all_active = []
    duplicate_names = []
    seen_names = set()

    while cat_track != 0 and (cat_track, cat_sector) not in visited_cat:
        if cat_track >= tracks or cat_sector >= spt:
            break
        visited_cat.add((cat_track, cat_sector))
        cat = lc.read_sector(disk, cat_track, cat_sector, spt)
        if len(cat) < 256:
            break
        for i in range(7):
            off = 0x0B + i * 35
            ts_t, ts_s = cat[off], cat[off + 1]
            if ts_t == 0:
                continue
            is_del = (ts_t == 0xFF)
            if is_del and not show_deleted:
                continue
            tbyte = cat[off + 2]
            locked = "*" if (tbyte & 0x80) else " "
            tstr = lc.FILE_TYPES.get(tbyte & 0x7F, "?")
            raw_name = cat[off + 3:off + 32] if is_del else cat[off + 3:off + 33]
            name = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else " " for b in raw_name).strip()
            sectors = struct.unpack("<H", cat[off + 33:off + 35])[0]
            if not is_del:
                if name in seen_names:
                    duplicate_names.append(name)
                    continue
                seen_names.add(name)
            orig_t = cat[off + 32] if is_del else ts_t
            hdr = None if is_del else lc.get_program_header(disk, ts_t, ts_s, tstr, tracks, spt)
            load_addr = hdr["load_addr"] if hdr else None
            byte_len = hdr["byte_len"] if hdr else None
            over_dos = bool(load_addr is not None and byte_len is not None and load_addr + byte_len > lc.DOS_BUFFER_LIMIT)
            entry = {
                "locked": locked,
                "name": name,
                "type": tstr,
                "sectors": sectors,
                "deleted": is_del,
                "ts_track": ts_t,
                "orig_ts_track": orig_t,
                "ts_sector": ts_s,
                "ts": "DEL" if is_del else f"T{ts_t:02d}/S{ts_s:02d}",
                "load_addr": f"${load_addr:04X}" if load_addr is not None else None,
                "byte_len": byte_len,
                "over_dos_limit": over_dos,
                "info": f"${load_addr:04X} ({byte_len} o)" if load_addr is not None else "",
            }
            if not is_del:
                all_active.append(entry)
            entries.append(entry)
        cat_track = cat[0x01]
        cat_sector = cat[0x02]

    free_secs, track_maps, used_vtoc = lc.count_free_sectors(vtoc, tracks, spt)
    total_secs = tracks * spt
    return {
        "filesystem": "DOS 3.2 (13-sect)",
        "dos_order": True,
        "unit_label": "Secteurs",
        "disk": os.path.basename(dsk_path),
        "path": os.path.abspath(dsk_path),
        "volume": volume,
        "tracks": tracks,
        "sectors_per_track": spt,
        "bytes_per_sector": bps,
        "total_sectors": total_secs,
        "used_sectors": total_secs - free_secs,
        "free_sectors": free_secs,
        "free_bytes": free_secs * bps,
        "total_bytes": total_secs * bps,
        "entries": entries,
        "track_maps": track_maps,
        "check": {
            "ok": not duplicate_names,
            "duplicate_catalog_names": duplicate_names,
            "overlapping_sectors": [],
            "missing_vtoc_marks": [],
            "orphaned_vtoc_sectors": [],
            "ts_errors": [],
            "over_dos_9600_warnings": [],
        },
    }


def is_valid_pascal_volume(disk, dos_order=False):
    """Detecte un volume Apple Pascal (UCSD Pascal) en blocs 2..5."""
    b2 = lc.read_prodos_block(disk, 2, dos_order=dos_order)
    if len(b2) < 512:
        return False
    first_blk, next_blk, ftype = struct.unpack("<HHH", b2[0:6])
    vlen = b2[6]
    num_files = struct.unpack("<H", b2[16:18])[0]
    total_blks = struct.unpack("<H", b2[14:16])[0]
    if first_blk != 0 or next_blk != 6 or ftype != 0:
        return False
    if not (1 <= vlen <= 7) or num_files > 77 or not (280 <= total_blks <= 65535):
        return False
    vname = b2[7:7 + vlen]
    return all(32 <= c < 127 for c in vname)


def analyze_pascal(disk, dsk_path, dos_order=False):
    """Analyse une image Apple Pascal (UCSD Pascal)."""
    dir_raw = bytearray()
    for blk_idx in range(2, 6):
        dir_raw.extend(lc.read_prodos_block(disk, blk_idx, dos_order=dos_order))
    total_blks = struct.unpack("<H", dir_raw[14:16])[0]
    num_files = struct.unpack("<H", dir_raw[16:18])[0]
    vlen = dir_raw[6] & 0x07
    vol_name = dir_raw[7:7 + vlen].decode("ascii", errors="replace")

    used_set = set(range(0, min(6, total_blks)))
    entries = []
    file_sectors = {}
    owners = {}
    for i in range(1, min(num_files + 1, 78)):
        off = i * 26
        if off + 26 > len(dir_raw):
            break
        start_b, end_b, ftype_word = struct.unpack("<HHH", dir_raw[off:off + 6])
        flen = dir_raw[off + 6] & 0x0F
        if flen == 0 or end_b <= start_b:
            continue
        fname = dir_raw[off + 7:off + 7 + min(15, flen)].decode("ascii", errors="replace")
        last_bytes = struct.unpack("<H", dir_raw[off + 22:off + 24])[0]
        pdate = struct.unpack("<H", dir_raw[off + 24:off + 26])[0]
        day = (pdate >> 4) & 0x1F
        month = pdate & 0x0F
        year = 1900 + ((pdate >> 9) & 0x7F)
        date_str = f"{year:04d}-{month:02d}-{day:02d}" if month in range(1, 13) and day in range(1, 32) else ""
        blks_cnt = end_b - start_b
        byte_len = max(0, (blks_cnt - 1) * 512 + last_bytes) if last_bytes else blks_cnt * 512
        tname = PASCAL_TYPES.get(ftype_word & 0x0F, f"P{ftype_word & 0x0F}")

        idx = len(entries)
        coords = []
        for b in range(start_b, min(end_b, total_blks)):
            used_set.add(b)
            coords.append([b, "data"])
            owners[str(b)] = {"index": idx, "name": fname, "role": "data"}
        file_sectors[str(idx)] = coords
        entries.append({
            "locked": " ",
            "name": fname,
            "type": tname,
            "sectors": blks_cnt,
            "deleted": False,
            "ts_track": 0,
            "ts_sector": 0,
            "pascal_start": start_b,
            "pascal_end": end_b,
            "pascal_last_bytes": last_bytes,
            "mod_date": date_str,
            "ts": f"B{start_b:03d}..{end_b - 1:03d}",
            "load_addr": None,
            "byte_len": byte_len,
            "over_dos_limit": False,
            "info": f"({byte_len} o)",
        })

    row_width = 16 if total_blks <= 280 else 32
    track_maps = []
    cur_row = []
    for b in range(total_blks):
        cur_row.append("#" if b in used_set else ".")
        if len(cur_row) == row_width:
            track_maps.append("".join(cur_row))
            cur_row = []
    if cur_row:
        track_maps.append("".join(cur_row))

    used_blks = len(used_set)
    free_blks = max(0, total_blks - used_blks)
    return {
        "filesystem": "Apple Pascal",
        "dos_order": dos_order,
        "unit_label": "Blocs",
        "disk": os.path.basename(dsk_path),
        "path": os.path.abspath(dsk_path),
        "volume": vol_name,
        "tracks": len(track_maps),
        "sectors_per_track": row_width,
        "bytes_per_sector": 512,
        "total_sectors": total_blks,
        "used_sectors": used_blks,
        "free_sectors": free_blks,
        "free_bytes": free_blks * 512,
        "total_bytes": total_blks * 512,
        "entries": entries,
        "track_maps": track_maps,
        "sector_owners": owners,
        "file_sectors": file_sectors,
        "check": {
            "ok": True,
            "duplicate_catalog_names": [],
            "overlapping_sectors": [],
            "missing_vtoc_marks": [],
            "orphaned_vtoc_sectors": [],
            "ts_errors": [],
            "over_dos_9600_warnings": [],
        },
    }


def analyze_raw_fallback(disk, dsk_path, spt=16, container_meta=None):
    """Analyse de repli pour disquettes custom / autoboot / protegees sans VTOC."""
    bps = 256
    tracks = max(1, len(disk) // (spt * bps))
    track_maps = []
    used = 0
    for t in range(tracks):
        row = []
        for s in range(spt):
            sec = lc.read_sector(disk, t, s, spt)
            nz = any(b != 0 for b in sec)
            row.append("#" if nz else ".")
            if nz:
                used += 1
        track_maps.append("".join(row))
    total = tracks * spt
    free = total - used
    return {
        "filesystem": "Brut / Custom",
        "dos_order": True,
        "unit_label": "Secteurs",
        "disk": os.path.basename(dsk_path),
        "path": os.path.abspath(dsk_path),
        "volume": "RAW",
        "tracks": tracks,
        "sectors_per_track": spt,
        "bytes_per_sector": bps,
        "total_sectors": total,
        "used_sectors": used,
        "free_sectors": free,
        "free_bytes": free * bps,
        "total_bytes": total * bps,
        "entries": [],
        "track_maps": track_maps,
        "check": {
            "ok": True,
            "duplicate_catalog_names": [],
            "overlapping_sectors": [],
            "missing_vtoc_marks": [],
            "orphaned_vtoc_sectors": [],
            "ts_errors": [],
            "over_dos_9600_warnings": [],
        },
    }


# ---------------------------------------------------------------------------
# Diagnostics avances : DOS internals, secteurs fantomes, signatures 6502, dates
# ---------------------------------------------------------------------------

def decode_prodos_datetime(raw4):
    """Decode un timestamp ProDOS 4 octets en 'YYYY-MM-DD HH:MM'."""
    if len(raw4) < 4:
        return ""
    d_word, t_word = struct.unpack("<HH", raw4[:4])
    if d_word == 0 and t_word == 0:
        return ""
    day = d_word & 0x1F
    month = (d_word >> 5) & 0x0F
    year = (d_word >> 9) & 0x7F
    if year < 40:
        year += 2000
    else:
        year += 1900
    minute = t_word & 0x3F
    hour = (t_word >> 8) & 0x1F
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return ""
    return f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}"


def decode_prodos_access(access_byte):
    """Decode l'octet de permissions ProDOS (R W N B D)."""
    flags = []
    if access_byte & 0x01:
        flags.append("R")
    if access_byte & 0x02:
        flags.append("W")
    if access_byte & 0x20:
        flags.append("B")
    if access_byte & 0x40:
        flags.append("N")
    if access_byte & 0x80:
        flags.append("D")
    return "".join(flags) if flags else "-"


def extract_prodos_extra_meta(disk, res):
    """Enrichit les entrees ProDOS avec dates, permissions et entete de volume."""
    if res["filesystem"] != "ProDOS":
        return None
    dos_order = res.get("dos_order", False)
    b2 = lc.read_prodos_block(disk, 2, dos_order=dos_order)
    vol_meta = {}
    if len(b2) >= 512:
        vol_meta = {
            "creation": decode_prodos_datetime(b2[0x1C:0x20]),
            "version": b2[0x20],
            "min_version": b2[0x21],
            "access": decode_prodos_access(b2[0x22]),
            "bitmap_block": struct.unpack("<H", b2[0x27:0x29])[0],
            "total_blocks": struct.unpack("<H", b2[0x29:0x2B])[0],
        }

    # Parcours des blocs repertoires pour associer dates et access
    extra_by_path = {}
    entry_len = b2[0x23] or 0x27 if len(b2) >= 512 else 0x27
    entries_per_blk = b2[0x24] or 0x0D if len(b2) >= 512 else 0x0D

    def walk(start_blk, prefix=""):
        blk_num = start_blk
        visited = set()
        first = True
        while blk_num != 0 and blk_num not in visited:
            visited.add(blk_num)
            blk = lc.read_prodos_block(disk, blk_num, dos_order=dos_order)
            if len(blk) < 512:
                break
            start_i = 1 if first else 0
            first = False
            for idx in range(start_i, entries_per_blk):
                off = 4 + idx * entry_len
                if off + entry_len > 512:
                    break
                sl = blk[off]
                stype = (sl >> 4) & 0x0F
                nlen = sl & 0x0F
                if stype == 0 and nlen == 0:
                    continue
                fname = blk[off + 1:off + 1 + nlen].decode("ascii", errors="replace").strip()
                full = f"{prefix}{fname}"
                if stype != 0:
                    extra_by_path[full] = {
                        "created": decode_prodos_datetime(blk[off + 0x18:off + 0x1C]),
                        "modified": decode_prodos_datetime(blk[off + 0x21:off + 0x25]),
                        "access": decode_prodos_access(blk[off + 0x1E]),
                        "version": blk[off + 0x1C],
                        "min_version": blk[off + 0x1D],
                    }
                    if stype == 0x0D:
                        kp = struct.unpack("<H", blk[off + 0x11:off + 0x13])[0]
                        if kp:
                            walk(kp, prefix=f"{full}/")
            blk_num = struct.unpack("<H", blk[2:4])[0]

    walk(2)
    for e in res["entries"]:
        ex = extra_by_path.get(e["name"])
        if ex:
            e.update(ex)
    return vol_meta


def analyze_dos33_system(disk, res):
    """Analyse les pistes systemes DOS 3.3 (T0..T2) : variante, programme HELLO, commandes patchees."""
    if not res["filesystem"].startswith("DOS 3."):
        return None
    spt = res.get("sectors_per_track", 16)
    boot = lc.read_sector(disk, 0, 0, spt)
    t0s1 = lc.read_sector(disk, 0, 1, spt)
    t1s9 = lc.read_sector(disk, 1, 9, spt)

    # Detection du nom du programme de demarrage (T01/S09 offset $75..$92 dans DOS 3.3 standard)
    hello_name = ""
    if len(t1s9) >= 0x93:
        raw_h = t1s9[0x75:0x93]
        chars = []
        for b in raw_h:
            ch = b & 0x7F
            if ch == 0 or (ch < 32 and ch != 0):
                break
            if 32 <= ch < 127:
                chars.append(chr(ch))
        candidate = "".join(chars).strip()
        if candidate and any(c.isalnum() for c in candidate):
            hello_name = candidate

    # Detection variante DOS via chaines dans T0..T2
    sys_blob = b"".join(
        lc.read_sector(disk, t, s, spt) for t in range(3) for s in range(spt)
    )
    asc = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else " " for b in sys_blob)
    dos_variant = "DOS 3.3 Standard"
    if res["filesystem"].startswith("DOS 3.2"):
        dos_variant = "DOS 3.1 / 3.2 (13 secteurs)"
    elif "PRONTO" in asc.upper():
        dos_variant = "Pronto-DOS (rapide)"
    elif "DIVERSI" in asc.upper():
        dos_variant = "Diversi-DOS"
    elif "DAVID" in asc.upper():
        dos_variant = "David-DOS"
    elif "CATALOG" not in asc:
        dos_variant = "DOS Modifie / Custom (CATALOG absent ou patche)"

    # Verification table des commandes DOS (presente vers T00/S0A-S0C)
    std_cmds = ["INIT", "LOAD", "SAVE", "RUN", "CHAIN", "DELETE", "LOCK", "UNLOCK", "CLOSE", "READ", "EXEC", "WRITE", "POSITION", "OPEN", "APPEND", "RENAME", "CATALOG", "MON", "NOMON", "PR#", "IN#", "MAXFILES", "FP", "INT", "BSAVE", "BLOAD", "BRUN", "VERIFY"]
    present_cmds = [cmd for cmd in std_cmds if cmd in asc]
    missing_cmds = [cmd for cmd in std_cmds if cmd not in asc]

    return {
        "dos_variant": dos_variant,
        "startup_program": hello_name or None,
        "boot_sectors_nonzero": sum(1 for t in range(3) for s in range(spt) if any(b != 0 for b in lc.read_sector(disk, t, s, spt))),
        "present_commands_count": len(present_cmds),
        "missing_commands": missing_cmds[:12],
    }


def scan_phantom_sectors(disk, res, owners):
    """Detecte les secteurs/blocs marques libres dans VTOC/Bitmap mais contenant des donnees non nulles."""
    is_prodos = res["filesystem"] in ("ProDOS", "Apple Pascal")
    spt = res.get("sectors_per_track", 16)
    dos_order = res.get("dos_order", False)
    phantom = []
    hidden_map = {}

    for t, row in enumerate(res["track_maps"]):
        for s, ch in enumerate(row):
            if ch != ".":
                continue
            if is_prodos:
                blk = t * spt + s
                data = lc.read_prodos_block(disk, blk, dos_order=dos_order)
                nz = sum(1 for b in data if b != 0)
                if nz > 0:
                    preview = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "." for b in data[:32])
                    phantom.append({
                        "track": t, "sector": s, "block": blk,
                        "loc": f"B{blk:04d}", "nonzero": nz, "size": len(data), "preview": preview,
                    })
                    hidden_map[str(blk)] = nz
            else:
                data = lc.read_sector(disk, t, s, spt)
                nz = sum(1 for b in data if b != 0)
                if nz > 0:
                    preview = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "." for b in data[:32])
                    phantom.append({
                        "track": t, "sector": s, "block": None,
                        "loc": f"T{t:02d}/S{s:02d}", "nonzero": nz, "size": len(data), "preview": preview,
                    })
                    hidden_map[f"{t},{s}"] = nz

    return phantom, hidden_map


def analyze_6502_fingerprint(data, base_addr=0x0800):
    """Detecte les appels ROM, routines DOS/ProDOS et registres materiels Apple II dans du code 6502."""
    if not data:
        return {"entropy": 0.0, "ascii_pct": 0.0, "hits": []}
    counts = [0] * 256
    printable = 0
    for b in data:
        counts[b] += 1
        c = b & 0x7F
        if 32 <= c < 127 or c in (10, 13):
            printable += 1
    n = len(data)
    entropy = 0.0
    for c in counts:
        if c:
            p = c / n
            entropy -= p * math.log2(p)

    # Scan rapide des instructions 3 octets (JSR $xxxx, JMP $xxxx, LDA/STA/LDX/LDY/BIT $C0xx)
    hits = {}
    pos = 0
    while pos < n:
        op = data[pos]
        info = lc.OPCODES_6502.get(op)
        if not info:
            pos += 1
            continue
        mnem, mode = info
        sz = lc.MODE_SIZE_6502[mode]
        if pos + sz > n:
            break
        if sz == 3 and mode in ("ABS", "ABSX", "ABSY"):
            addr = data[pos + 1] | (data[pos + 2] << 8)
            if addr in APPLE2_SIGNATURES:
                label, cat = APPLE2_SIGNATURES[addr]
                key = f"${addr:04X}"
                if key not in hits:
                    hits[key] = {"addr": key, "label": label, "cat": cat, "count": 0}
                hits[key]["count"] += 1
            elif 0xC000 <= addr <= 0xC0FF and (addr & 0xFFF0) == 0xC080:
                key = f"${addr:04X}"
                if key not in hits:
                    hits[key] = {"addr": key, "label": f"Language Card ({key})", "cat": "sys", "count": 0}
                hits[key]["count"] += 1
        pos += sz

    sorted_hits = sorted(hits.values(), key=lambda x: (-x["count"], x["addr"]))
    return {
        "entropy": round(entropy, 2),
        "ascii_pct": round((printable / n) * 100.0, 1),
        "hits": sorted_hits[:24],
    }


def crc32_hex(data):
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


# ---------------------------------------------------------------------------
# Lecteur de secteur/bloc brut & decodeur structurel + recherche globale
# ---------------------------------------------------------------------------

def _decode_sector_structure(disk, res, track, sector, block, data):
    """Tente de decoder la structure interne d'un secteur/bloc systeme (VTOC, Cat, T/S, Dir)."""
    fs = res["filesystem"]
    if fs.startswith("DOS 3.") and len(data) == 256:
        if track == 17 and sector == 0:
            cat_t, cat_s = data[1], data[2]
            vol = data[6]
            trks, spt = data[0x34], data[0x35]
            bps = struct.unpack("<H", data[0x36:0x38])[0]
            return (
                f"=== VTOC DOS 3.x (T17/S00) ===\n"
                f"1er catalogue  : T{cat_t:02d}/S{cat_s:02d}\n"
                f"Volume         : #{vol}\n"
                f"Version DOS    : 3.{data[3]}\n"
                f"Paires T/S max : {data[0x27]}\n"
                f"Derniere piste : T{data[0x30]:02d} (dir={data[0x31]})\n"
                f"Geometrie      : {trks} pistes x {spt} secteurs x {bps} octets"
            )
        if track == 17 and sector >= 1:
            nxt_t, nxt_s = data[1], data[2]
            lines = [f"=== SECTEUR CATALOGUE DOS (T17/S{sector:02d}) -> Suite T{nxt_t:02d}/S{nxt_s:02d} ==="]
            for i in range(7):
                off = 0x0B + i * 35
                ts_t, ts_s, tbyte = data[off], data[off + 1], data[off + 2]
                if ts_t == 0:
                    lines.append(f"  [{i}] <libre>")
                    continue
                is_del = (ts_t == 0xFF)
                tstr = lc.FILE_TYPES.get(tbyte & 0x7F, "?")
                lck = "*" if (tbyte & 0x80) else " "
                nm = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "." for b in data[off + 3:off + 33]).strip()
                secs = struct.unpack("<H", data[off + 33:off + 35])[0]
                if is_del:
                    lines.append(f"  [{i}] [SUPPRIME] {lck}{tstr} '{nm}' ({secs} sect, orig T{data[off+32]:02d}/S{ts_s:02d})")
                else:
                    lines.append(f"  [{i}] {lck}{tstr} '{nm}' | T/S T{ts_t:02d}/S{ts_s:02d} | {secs} sect.")
            return "\n".join(lines)
        # Verification si T/S list d'un fichier actif
        nxt_t, nxt_s = data[1], data[2]
        sec_off = struct.unpack("<H", data[5:7])[0]
        pairs = [(data[0x0C + i * 2], data[0x0D + i * 2]) for i in range(122)]
        non_zero = [(i, t, s) for i, (t, s) in enumerate(pairs) if t != 0 or s != 0]
        if data[0] == 0 and data[3] == 0 and data[4] == 0 and non_zero and all(t < res["tracks"] and s < res["sectors_per_track"] for _, t, s in non_zero):
            lines = [f"=== POSSIBLE T/S LIST (suite T{nxt_t:02d}/S{nxt_s:02d}, offset sect={sec_off}) ==="]
            for i, t, s in non_zero[:64]:
                lines.append(f"  Pair {i:03d} -> T{t:02d}/S{s:02d}")
            if len(non_zero) > 64:
                lines.append(f"  ... ({len(non_zero) - 64} paires supplementaires)")
            return "\n".join(lines)
    elif fs == "ProDOS" and len(data) == 512:
        prev_b, next_b = struct.unpack("<HH", data[0:4])
        stype = (data[4] >> 4) & 0x0F
        if stype in (0x0F, 0x0E) and data[0x23] == 0x27:
            nlen = data[4] & 0x0F
            hname = data[5:5 + nlen].decode("ascii", errors="replace")
            lines = [f"=== BLOC REPERTOIRE PRODOS ({'RACINE' if stype == 0x0F else 'SOUS-REP'} '{hname}') | Prev B{prev_b:04d} Next B{next_b:04d} ==="]
            for idx in range(1, 13):
                off = 4 + idx * 0x27
                sl = data[off]
                st, nl = (sl >> 4) & 0x0F, sl & 0x0F
                if st == 0 and nl == 0:
                    continue
                nm = data[off + 1:off + 1 + nl].decode("ascii", errors="replace")
                ft = lc.PRODOS_TYPES.get(data[off + 0x10], f"${data[off + 0x10]:02X}")
                kp = struct.unpack("<H", data[off + 0x11:off + 0x13])[0]
                blks = struct.unpack("<H", data[off + 0x13:off + 0x15])[0]
                eof = data[off + 0x15] | (data[off + 0x16] << 8) | (data[off + 0x17] << 16)
                lines.append(f"  [{idx:02d}] {'[DEL] ' if st == 0 else ''}{ft:<4} '{nm}' | Cle B{kp:04d} | {blks} bl | {eof} o")
            return "\n".join(lines)
    return None


def read_disk_unit(disk, res, owners, track=0, sector=0, block=None, base_addr=0x0800):
    """Lit et decode un secteur (DOS/Raw) ou bloc (ProDOS/Pascal) individuel."""
    is_block_fs = res["filesystem"] in ("ProDOS", "Apple Pascal")
    spt = res.get("sectors_per_track", 16)
    dos_order = res.get("dos_order", False)

    if is_block_fs:
        blk = block if block is not None else (track * spt + sector)
        data = lc.read_prodos_block(disk, blk, dos_order=dos_order)
        t = blk // spt
        s = blk % spt
        key = str(blk)
        loc = f"Bloc #{blk:04d}"
    else:
        blk = None
        t = track
        s = sector
        data = lc.read_sector(disk, t, s, spt)
        key = f"{t},{s}"
        loc = f"T{t:02d}/S{s:02d}"

    owner = owners.get(key)
    nz = sum(1 for b in data if b != 0)
    fp = analyze_6502_fingerprint(data, base_addr=base_addr) if data else {"entropy": 0.0, "ascii_pct": 0.0, "hits": []}
    struct_txt = _decode_sector_structure(disk, res, t, s, blk, data) if data else None

    return {
        "ok": True,
        "loc": loc,
        "track": t,
        "sector": s,
        "block": blk,
        "size": len(data),
        "nonzero": nz,
        "owner": owner,
        "entropy": fp["entropy"],
        "ascii_pct": fp["ascii_pct"],
        "crc32": crc32_hex(data) if data else "00000000",
        "hex_text": lc.format_hex_dump(data, base_addr=0, max_bytes=len(data)),
        "disasm_text": lc.disassemble_6502(data, base_addr=base_addr, max_lines=512),
        "strings_text": lc.extract_ascii_strings(data, min_len=3),
        "apple_text": lc.decode_apple_text(data),
        "structure_text": struct_txt,
        "base_addr": f"${base_addr:04X}",
    }


def search_disk_raw(disk, res, owners, query, is_hex=False, max_hits=150):
    """Recherche globale sur toute l'image disquette (texte Apple II ou octets hexa)."""
    q = query.strip()
    if not q:
        return {"ok": True, "query": query, "is_hex": is_hex, "hits": []}

    is_block_fs = res["filesystem"] in ("ProDOS", "Apple Pascal")
    spt = res.get("sectors_per_track", 16)
    dos_order = res.get("dos_order", False)
    hits = []

    if is_hex:
        clean = q.replace(" ", "").replace("$", "").replace("0x", "")
        if len(clean) % 2 != 0 or not clean:
            raise ValueError("Sequence hexadecimale invalide (ex: 20 ED FD)")
        needle = bytes.fromhex(clean)

        def find_in(buf):
            pos = 0
            found = []
            while True:
                idx = buf.find(needle, pos)
                if idx == -1:
                    break
                found.append(idx)
                pos = idx + 1
            return found
    else:
        needle_low = q.lower().encode("ascii", errors="replace")

        def find_in(buf):
            # Normalise bit 7 Apple II et casse
            norm = bytes((b & 0x7F) for b in buf).lower()
            pos = 0
            found = []
            while True:
                idx = norm.find(needle_low, pos)
                if idx == -1:
                    break
                found.append(idx)
                pos = idx + 1
            return found

    if is_block_fs:
        total_blks = res["total_sectors"]
        for blk in range(total_blks):
            data = lc.read_prodos_block(disk, blk, dos_order=dos_order)
            for off in find_in(data):
                ctx = data[max(0, off - 8):min(len(data), off + 24)]
                txt = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "." for b in ctx)
                owner = owners.get(str(blk))
                hits.append({
                    "track": blk // spt, "sector": blk % spt, "block": blk,
                    "loc": f"B{blk:04d}", "offset": f"+${off:03X}",
                    "owner": owner["name"] if owner else "(systeme / libre)",
                    "context": txt,
                })
                if len(hits) >= max_hits:
                    return {"ok": True, "query": query, "is_hex": is_hex, "hits": hits, "truncated": True}
    else:
        tracks = res["tracks"]
        for t in range(tracks):
            for s in range(spt):
                data = lc.read_sector(disk, t, s, spt)
                for off in find_in(data):
                    ctx = data[max(0, off - 8):min(len(data), off + 24)]
                    txt = "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else "." for b in ctx)
                    owner = owners.get(f"{t},{s}")
                    hits.append({
                        "track": t, "sector": s, "block": None,
                        "loc": f"T{t:02d}/S{s:02d}", "offset": f"+${off:02X}",
                        "owner": owner["name"] if owner else ("(boot / DOS)" if t < 3 else "(libre / cache)"),
                        "context": txt,
                    })
                    if len(hits) >= max_hits:
                        return {"ok": True, "query": query, "is_hex": is_hex, "hits": hits, "truncated": True}

    return {"ok": True, "query": query, "is_hex": is_hex, "hits": hits, "truncated": False}
