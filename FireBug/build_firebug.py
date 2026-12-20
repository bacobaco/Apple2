# -*- coding: utf-8 -*-
"""
build_firebug.py - Rebuild FireBug.dsk with coherent filenames, updated internal
references, and an interactive Applesoft BASIC HELLO menu with game descriptions.

The original disk is preserved in FireBug_original.dsk on first run.
"""
import os
import shutil
import struct
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import bas2dsk
import dsk2bas

ORIG_DSK = os.path.join(SCRIPT_DIR, "FireBug_original.dsk")
OUT_DSK = os.path.join(SCRIPT_DIR, "FireBug.dsk")
HELLO_BAS = os.path.join(SCRIPT_DIR, "hello.bas")


# ============================================================
# Low-level DOS 3.3 helpers
# ============================================================
def read_sector(disk, t, s):
    off = (t * 16 + s) * 256
    return bytes(disk[off : off + 256])


def write_sector(disk, t, s, data):
    assert len(data) == 256
    off = (t * 16 + s) * 256
    disk[off : off + 256] = data


def read_catalog(disk):
    vtoc = read_sector(disk, 17, 0)
    t, s = vtoc[1], vtoc[2]
    entries = []
    seen = set()
    while (t, s) != (0, 0) and (t, s) not in seen:
        seen.add((t, s))
        sec = read_sector(disk, t, s)
        for i in range(7):
            e = sec[11 + i * 35 : 11 + (i + 1) * 35]
            ft, fs, ftype = e[0], e[1], e[2]
            if (ft == 0 and fs == 0 and ftype == 0) or ft == 0xFF:
                continue
            name = "".join(chr(b & 0x7F) for b in e[3:33]).rstrip()
            locked = bool(ftype & 0x80)
            tc = ftype & 0x7F
            seccnt = struct.unpack("<H", e[33:35])[0]
            entries.append({
                "name": name,
                "ft": ft,
                "fs": fs,
                "type_byte": ftype,
                "type_code": tc,
                "locked": locked,
                "seccnt": seccnt,
            })
        t, s = sec[1], sec[2]
    return entries


def extract_raw_file(disk, entry):
    chunks = bytearray()
    ct, cs = entry["ft"], entry["fs"]
    seen = set()
    while (ct, cs) != (0, 0) and (ct, cs) not in seen:
        seen.add((ct, cs))
        ts = read_sector(disk, ct, cs)
        for i in range(122):
            dt, ds = ts[0x0C + i * 2], ts[0x0C + i * 2 + 1]
            if dt == 0 and ds == 0:
                continue
            chunks.extend(read_sector(disk, dt, ds))
        ct, cs = ts[1], ts[2]
    return bytes(chunks)


def extract_binary(disk, entry):
    raw = extract_raw_file(disk, entry)
    addr, length = struct.unpack("<HH", raw[:4])
    return addr, bytearray(raw[4 : 4 + length])


def extract_applesoft(disk, entry):
    raw = extract_raw_file(disk, entry)
    length = struct.unpack("<H", raw[:2])[0]
    return bytearray(raw[2 : 2 + length])


def pack_binary(addr, body):
    return struct.pack("<HH", addr, len(body)) + bytes(body)


def pack_applesoft(prog_bytes):
    return struct.pack("<H", len(prog_bytes)) + bytes(prog_bytes)


# ============================================================
# Quote-safe Applesoft tokenizer (fixes bas2dsk.py in_data ':' bug)
# ============================================================
KEYWORDS_SORTED = sorted(bas2dsk.KEYWORD_TO_TOKEN.keys(), key=len, reverse=True)


def tokenize_line_safe(text):
    result = bytearray()
    i = 0
    in_string = False
    in_rem = False
    in_data = False
    upper_text = text.upper()

    while i < len(text):
        ch = text[i]
        if in_rem:
            result.append(ord(ch))
            i += 1
            continue

        if ch == '"':
            in_string = not in_string
            result.append(ord(ch))
            i += 1
            continue

        if in_string:
            result.append(ord(ch))
            i += 1
            continue

        if in_data:
            if ch == ':':
                in_data = False
            result.append(ord(ch))
            i += 1
            continue

        matched = False
        for kw in KEYWORDS_SORTED:
            kw_idx = 0
            text_idx = i
            while kw_idx < len(kw) and text_idx < len(text):
                if text[text_idx].isspace():
                    text_idx += 1
                    continue
                if upper_text[text_idx] == kw[kw_idx]:
                    text_idx += 1
                    kw_idx += 1
                else:
                    break
            if kw_idx == len(kw):
                result.append(bas2dsk.KEYWORD_TO_TOKEN[kw])
                i = text_idx
                matched = True
                if kw == "REM":
                    in_rem = True
                elif kw == "DATA":
                    in_data = True
                break

        if not matched:
            result.append(ord(ch))
            i += 1

    return bytes(result)


def tokenize_program_safe(text, base_addr=0x0801):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    parsed = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        idx = 0
        while idx < len(s) and s[idx].isdigit():
            idx += 1
        if idx == 0:
            continue
        lnum = int(s[:idx])
        rest = s[idx:].lstrip()
        tok = tokenize_line_safe(rest)
        if len(tok) > 235:
            raise ValueError(f"Line {lnum} too long for Applesoft buffer ({len(tok)} bytes)")
        parsed.append((lnum, tok))

    # Ensure strictly increasing line numbers
    for a, b in zip(parsed, parsed[1:]):
        if b[0] <= a[0]:
            raise ValueError(f"Line numbers not strictly increasing: {a[0]} -> {b[0]}")

    out = bytearray()
    addr = base_addr
    for lnum, tok in parsed:
        next_addr = addr + 2 + 2 + len(tok) + 1
        out.extend(struct.pack("<HH", next_addr, lnum))
        out.extend(tok)
        out.append(0x00)
        addr = next_addr
    out.extend(b"\x00\x00")
    return bytes(out)


def relink_applesoft(prog_bytes, base_addr=0x0801):
    """Rebuild next-line pointers in a tokenized Applesoft program."""
    lines = []
    ptr = 0
    while ptr + 4 <= len(prog_bytes):
        next_ptr = struct.unpack("<H", prog_bytes[ptr : ptr + 2])[0]
        if next_ptr == 0:
            break
        lnum = struct.unpack("<H", prog_bytes[ptr + 2 : ptr + 4])[0]
        end = ptr + 4
        while end < len(prog_bytes) and prog_bytes[end] != 0x00:
            end += 1
        content = bytes(prog_bytes[ptr + 4 : end])
        lines.append((lnum, content))
        ptr = end + 1
    out = bytearray()
    addr = base_addr
    for lnum, content in lines:
        next_addr = addr + 2 + 2 + len(content) + 1
        out.extend(struct.pack("<HH", next_addr, lnum))
        out.extend(content)
        out.append(0x00)
        addr = next_addr
    out.extend(b"\x00\x00")
    return bytes(out)


def hi_ascii(s):
    return bytes(ord(c) | 0x80 for c in s)


def patch_exact(buf, old_str, new_str, expected_count, label):
    assert len(old_str) == len(new_str), f"{label}: length mismatch {old_str!r} vs {new_str!r}"
    old_b = hi_ascii(old_str)
    new_b = hi_ascii(new_str)
    cnt = buf.count(old_b)
    if cnt != expected_count:
        raise RuntimeError(f"{label}: expected {expected_count}x {old_str!r}, found {cnt}")
    out = buf.replace(old_b, new_b)
    print(f"  PATCH {label}: {old_str!r} -> {new_str!r} ({cnt}x)")
    return bytearray(out)


# ============================================================
# Clean DOS 3.3 Disk Builder (preserves original DOS tracks 0-2)
# ============================================================
def make_clean_disk(orig_disk, file_specs):
    """
    file_specs: list of (name, type_code, locked, payload_bytes)
    Allocates sectors cleanly across tracks 18..34 and 3..16, leaving tracks 0-2
    and track 17 (VTOC + catalog) intact.
    """
    new_disk = bytearray(len(orig_disk))
    # Preserve boot & DOS 3.3 (tracks 0, 1, 2)
    new_disk[: 3 * 16 * 256] = orig_disk[: 3 * 16 * 256]

    # Allocation order: tracks 18..34 (standard DOS 3.3 outward), then 16 down to 3
    alloc_tracks = list(range(18, 35)) + list(range(16, 2, -1))
    free_list = []
    for t in alloc_tracks:
        for s in range(15, -1, -1):
            free_list.append((t, s))

    allocated = set()

    def alloc_sector():
        if not free_list:
            raise RuntimeError("Disk full!")
        ts = free_list.pop(0)
        allocated.add(ts)
        return ts

    # Build catalog entries
    cat_entries = []
    for name, tc, locked, payload in file_specs:
        assert len(name) <= 30, f"Filename too long: {name!r}"
        assert all(0x20 <= ord(c) <= 0x7E for c in name), f"Non-ASCII filename: {name!r}"
        # Split payload into 256-byte sectors
        n_data = max(1, (len(payload) + 255) // 256)
        data_secs = [alloc_sector() for _ in range(n_data)]
        for i, (dt, ds) in enumerate(data_secs):
            chunk = payload[i * 256 : (i + 1) * 256]
            if len(chunk) < 256:
                chunk = chunk + b"\x00" * (256 - len(chunk))
            write_sector(new_disk, dt, ds, chunk)

        # Build T/S list sector chain (122 pairs per T/S sector)
        n_ts = (n_data + 121) // 122
        ts_secs = [alloc_sector() for _ in range(n_ts)]
        for k, (tt, tsec_num) in enumerate(ts_secs):
            ts_buf = bytearray(256)
            if k + 1 < n_ts:
                ts_buf[1], ts_buf[2] = ts_secs[k + 1]
            # Sequential data offset in file (little endian 16-bit)
            struct.pack_into("<H", ts_buf, 5, k * 122)
            chunk_pairs = data_secs[k * 122 : (k + 1) * 122]
            for j, (dt, ds) in enumerate(chunk_pairs):
                ts_buf[0x0C + j * 2] = dt
                ts_buf[0x0C + j * 2 + 1] = ds
            write_sector(new_disk, tt, tsec_num, ts_buf)

        total_secs = n_data + n_ts
        type_byte = tc | (0x80 if locked else 0x00)
        cat_entries.append((name, ts_secs[0][0], ts_secs[0][1], type_byte, total_secs))

    # Write catalog sectors on track 17, sectors 15 down to 1
    cat_secs = [(17, s) for s in range(15, 0, -1)]
    for ci, (ct, cs) in enumerate(cat_secs):
        sec = bytearray(256)
        if ci + 1 < len(cat_secs):
            sec[1], sec[2] = cat_secs[ci + 1]
        for slot in range(7):
            idx = ci * 7 + slot
            if idx >= len(cat_entries):
                break
            name, ft, fs, type_byte, total_secs = cat_entries[idx]
            off = 11 + slot * 35
            sec[off] = ft
            sec[off + 1] = fs
            sec[off + 2] = type_byte
            padded = name.ljust(30)
            sec[off + 3 : off + 33] = hi_ascii(padded)
            struct.pack_into("<H", sec, off + 33, total_secs)
        write_sector(new_disk, ct, cs, sec)

    # Write VTOC at Track 17, Sector 0
    vtoc = bytearray(256)
    vtoc[0x00] = 0x04
    vtoc[0x01] = 17
    vtoc[0x02] = 15
    vtoc[0x03] = 3
    vtoc[0x06] = 254  # Volume 254
    vtoc[0x27] = 122
    vtoc[0x30] = 18
    vtoc[0x31] = 1
    vtoc[0x34] = 35
    vtoc[0x35] = 16
    struct.pack_into("<H", vtoc, 0x36, 256)

    free_set = set(free_list)
    for t in range(35):
        off = 0x38 + t * 4
        if t < 3 or t == 17:
            vtoc[off : off + 4] = b"\x00\x00\x00\x00"
        else:
            # Bitmask: bit 15 = sector 15, bit 0 = sector 0 (big-endian 16-bit word)
            mask = 0
            for s in range(16):
                if (t, s) in free_set:
                    mask |= 1 << s
            vtoc[off] = (mask >> 8) & 0xFF
            vtoc[off + 1] = mask & 0xFF
            vtoc[off + 2] = 0x00
            vtoc[off + 3] = 0x00
    write_sector(new_disk, 17, 0, vtoc)

    return bytes(new_disk), len(free_set), len(allocated)


# ============================================================
# Main Build
# ============================================================
def main():
    if not os.path.exists(ORIG_DSK):
        print(f"Creating backup: {ORIG_DSK}")
        shutil.copy2(OUT_DSK, ORIG_DSK)
    else:
        print(f"Using existing backup: {ORIG_DSK}")

    with open(ORIG_DSK, "rb") as f:
        orig_disk = f.read()

    orig_entries = {e["name"]: e for e in read_catalog(orig_disk)}
    print(f"Loaded {len(orig_entries)} files from original disk.")

    # 1. HELLO (new menu)
    with open(HELLO_BAS, "r", encoding="ascii") as f:
        hello_src = f.read()
    hello_tok = tokenize_program_safe(hello_src)
    print(f"Compiled hello.bas: {len(hello_tok)} bytes")

    # 2. Firebug group
    firebug_loader_src = "\n".join([
        '10 TEXT : HOME : VTAB 12 : HTAB 12 : PRINT "CHARGEMENT FIREBUG..."',
        '20 D$ = CHR$(4)',
        '30 POKE 214,214',
        '40 PRINT D$;"BLOAD FB.JOY,A$4400"',
        '50 PRINT D$;"BLOAD FB.KEY,A$4500"',
        '60 PRINT D$;"BLOAD FB.HIGH,A$4204"',
        '70 PRINT D$;"BLOAD FB.GAME"',
        '80 POKE 16896,0',
        '90 PRINT D$;"BRUN FB.MENU"',
    ])
    firebug_loader_tok = tokenize_program_safe(firebug_loader_src)

    fb_menu_addr, fb_menu_body = extract_binary(orig_disk, orig_entries["^FBGO"])
    fb_menu_body = patch_exact(fb_menu_body, "^KCTRL", "FB.KEY", 2, "FB.MENU")
    fb_menu_body = patch_exact(fb_menu_body, "^JCTRL", "FB.JOY", 2, "FB.MENU")
    fb_menu_body = patch_exact(fb_menu_body, "^RECORD", "FB.HIGH", 1, "FB.MENU")

    fb_game_addr, fb_game_body = extract_binary(orig_disk, orig_entries["@FIREBUG"])
    fb_game_body = patch_exact(fb_game_body, "^RECORD", "FB.HIGH", 1, "FB.GAME")

    fb_joy_addr, fb_joy_body = extract_binary(orig_disk, orig_entries["^JCTRL"])
    fb_key_addr, fb_key_body = extract_binary(orig_disk, orig_entries["^KCTRL"])
    fb_high_addr, fb_high_body = extract_binary(orig_disk, orig_entries["^RECORD"])

    # 3. Bezare group (ex-THE ALIEN GAME / BB / P3 / P1)
    bezare_loader_src = "\n".join([
        '10 TEXT : HOME : VTAB 12 : HTAB 12 : PRINT "CHARGEMENT BEZARE..."',
        '20 D$ = CHR$(4)',
        '30 PRINT D$;"MAXFILES 1"',
        '40 PRINT D$;"BLOAD BZ.INIT"',
        '50 PRINT D$;"BRUN BZ.GAME"',
    ])
    bezare_loader_tok = tokenize_program_safe(bezare_loader_src)

    bz_init_addr, bz_init_body = extract_binary(orig_disk, orig_entries["P3"])
    old_p1_cmd = b"\x8D\x84" + hi_ascii("BLOAD P1\r") + b"\x00"
    new_p1_cmd = b"\x8D\x84" + hi_ascii("BLOAD BZ.PIC\r") + b"\x00"
    assert bz_init_body.endswith(old_p1_cmd), "Unexpected P3 tail!"
    bz_init_body = bz_init_body[: -len(old_p1_cmd)] + new_p1_cmd
    print(f"  PATCH BZ.INIT: 'BLOAD P1' -> 'BLOAD BZ.PIC' (end ${bz_init_addr + len(bz_init_body):04X})")
    assert bz_init_addr + len(bz_init_body) <= 0x03CF, "BZ.INIT would touch $03CF!"

    bz_game_addr, bz_game_body = extract_binary(orig_disk, orig_entries["BB"])
    pos = bz_game_body.find(old_p1_cmd)
    assert pos != -1, "Duplicate BLOAD P1 not found in BB!"
    tail_end = pos + len(new_p1_cmd)
    assert all(b == 0 for b in bz_game_body[pos + len(old_p1_cmd) : tail_end]), "BB trailing bytes not zero!"
    bz_game_body[pos:tail_end] = new_p1_cmd
    print(f"  PATCH BZ.GAME: 'BLOAD P1' -> 'BLOAD BZ.PIC' at +${pos:04X} (in zero padding)")

    bz_pic_addr, bz_pic_body = extract_binary(orig_disk, orig_entries["P1"])

    # 4. Vortex group (VORTEX / MROUTINE2 / SWITCH EXACT / NEWSOUND)
    vortex_tok = extract_applesoft(orig_disk, orig_entries["VORTEX"])
    for old_b, new_b in [
        (b"BLOADSWITCH EXACT", b"BLOADVX.SWIT"),
        (b"BLOADNEWSOUND", b"BLOADVX.SND"),
        (b"BLOADMROUTINE2", b"BLOADVX.DATA"),
    ]:
        cnt = vortex_tok.count(old_b)
        assert cnt == 1, f"VORTEX: expected 1x {old_b!r}, found {cnt}"
        vortex_tok = bytearray(bytes(vortex_tok).replace(old_b, new_b))
        print(f"  PATCH VORTEX: {old_b.decode()} -> {new_b.decode()}")
    vortex_tok = relink_applesoft(vortex_tok)

    vx_data_addr, vx_data_body = extract_binary(orig_disk, orig_entries["MROUTINE2"])
    vx_swit_addr, vx_swit_body = extract_binary(orig_disk, orig_entries["SWITCH EXACT"])
    vx_snd_addr, vx_snd_body = extract_binary(orig_disk, orig_entries["NEWSOUND"])

    # 5. Night Crawler group (ROTEST.OBJ0 / ROTEST.OBJ1)
    nc_loader_src = "\n".join([
        '10 TEXT : HOME : VTAB 12 : HTAB 8 : PRINT "CHARGEMENT NIGHT CRAWLER..."',
        '20 POKE -16300,0',
        '30 D$ = CHR$(4)',
        '40 PRINT D$;"BLOAD NC.DATA"',
        '50 PRINT D$;"BRUN NC.GAME"',
    ])
    nc_loader_tok = tokenize_program_safe(nc_loader_src)

    nc_game_addr, nc_game_body = extract_binary(orig_disk, orig_entries["ROTEST.OBJ0"])
    # Fix bug at $0934: JSR $7342 copied uninitialized RAM ($4000-$5FFF) over HGR1 ($2000-$3FFF)
    # Replace with JSR $7CC1 (clears HGR1 to black and enables HGR full-screen)
    assert nc_game_addr == 0x0900 and nc_game_body[0x34:0x37] == b"\x20\x42\x73", "Unexpected NC.GAME bytes at $0934!"
    nc_game_body[0x34:0x37] = b"\x20\xC1\x7C"
    print("  PATCH NC.GAME: $0934 JSR $7342 -> JSR $7CC1 (fix HGR2 garbage copy)")
    nc_data_addr, nc_data_body = extract_binary(orig_disk, orig_entries["ROTEST.OBJ1"])

    # 6. Blister Ball (standalone binary)
    bb_addr, bb_body = extract_binary(orig_disk, orig_entries["BLISTER BALL"])

    # Ordered catalog specification: (name, type_code, locked, payload)
    # type_code: 0x02 = Applesoft (A), 0x04 = Binary (B)
    file_specs = [
        ("HELLO",         0x02, False, pack_applesoft(hello_tok)),

        ("FIREBUG",       0x02, True,  pack_applesoft(firebug_loader_tok)),
        ("FB.MENU",       0x04, True,  pack_binary(fb_menu_addr, fb_menu_body)),
        ("FB.GAME",       0x04, True,  pack_binary(fb_game_addr, fb_game_body)),
        ("FB.JOY",        0x04, False, pack_binary(fb_joy_addr, fb_joy_body)),
        ("FB.KEY",        0x04, False, pack_binary(fb_key_addr, fb_key_body)),
        ("FB.HIGH",       0x04, False, pack_binary(fb_high_addr, fb_high_body)),

        ("BEZARE",        0x02, True,  pack_applesoft(bezare_loader_tok)),
        ("BZ.GAME",       0x04, True,  pack_binary(bz_game_addr, bz_game_body)),
        ("BZ.INIT",       0x04, True,  pack_binary(bz_init_addr, bz_init_body)),
        ("BZ.PIC",        0x04, True,  pack_binary(bz_pic_addr, bz_pic_body)),

        ("VORTEX",        0x02, True,  pack_applesoft(vortex_tok)),
        ("VX.DATA",       0x04, True,  pack_binary(vx_data_addr, vx_data_body)),
        ("VX.SWIT",       0x04, True,  pack_binary(vx_swit_addr, vx_swit_body)),
        ("VX.SND",        0x04, True,  pack_binary(vx_snd_addr, vx_snd_body)),

        ("NIGHT CRAWLER", 0x02, True,  pack_applesoft(nc_loader_tok)),
        ("NC.GAME",       0x04, True,  pack_binary(nc_game_addr, nc_game_body)),
        ("NC.DATA",       0x04, True,  pack_binary(nc_data_addr, nc_data_body)),

        ("BLISTER BALL",  0x04, True,  pack_binary(bb_addr, bb_body)),
    ]

    # Build clean disk image
    new_disk, free_cnt, alloc_cnt = make_clean_disk(orig_disk, file_specs)
    with open(OUT_DSK, "wb") as f:
        f.write(new_disk)

    print(f"\nBuilt {OUT_DSK} ({len(new_disk)} bytes)")
    print(f"Allocated sectors: {alloc_cnt}, Free sectors: {free_cnt}, DOS+VTOC: 64 (sum={alloc_cnt+free_cnt+64})")
    assert alloc_cnt + free_cnt + 64 == 560, "Sector accounting mismatch!"


if __name__ == "__main__":
    main()
