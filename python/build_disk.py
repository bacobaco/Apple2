# -*- coding: utf-8 -*-
"""
build_disk.py - Compile python.asm (si besoin) et genere PYTHON.DSK bootable
pour Apple //e (DOS 3.3 avec lancement automatique de Python //e via HELLO).
"""

import os
import sys
import struct
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import bas2dsk

SRC_FILE = os.path.join(SCRIPT_DIR, "python.asm")
PYDATA_SRC = os.path.join(SCRIPT_DIR, "pydata.asm")
PYDATA_BIN = os.path.join(SCRIPT_DIR, "pydata.bin")
BIN_FILE = os.path.join(SCRIPT_DIR, "python.bin")
DSK_FILE = os.path.join(SCRIPT_DIR, "PYTHON.DSK")
LOAD_ADDR = 0x0800
BANK1_ADDR = 0x4000
PYDATA_STAGE = 0x2000
PROG_BUF = 0x7B80
LABELS_FILE = os.path.join(SCRIPT_DIR, "labels.txt")

HELLO_BASIC = (
    '10 TEXT : HOME\n'
    '20 VTAB 10 : HTAB 8 : PRINT "CHARGEMENT PYTHON //E..."\n'
    '30 PRINT CHR$(4);"BLOAD PYCORE,A$4000"\n'
    '35 PRINT CHR$(4);"BLOAD PYDATA,A$2000"\n'
    '40 PRINT CHR$(4);"BRUN PYTHON"\n'
)


def _read_label(name):
    with open(LABELS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if "=" in line and not line.startswith(";"):
                k, val = line.split("=", 1)
                if k.strip() == name and val.strip().startswith("$"):
                    return int(val.strip()[1:], 16)
    raise KeyError(f"Label {name} introuvable dans labels.txt")


def compile_asm():
    print("[1/2] Assemblage de python.asm avec 64tass (dual-bank, HGR $2000-$3FFF libre)...")
    res = subprocess.run(
        ["64tass", "-b", "--long-branch", "--labels=labels.txt", "-o", BIN_FILE, SRC_FILE],
        cwd=SCRIPT_DIR,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        print(f"[ERREUR] Assemblage echoue:\n{res.stderr}")
        sys.exit(1)
    b0_end = _read_label("BANK0_END")
    b1_end = _read_label("BANK1_END")
    b0_sz = b0_end - LOAD_ADDR
    b1_sz = b1_end - BANK1_ADDR
    print(f"      Bank 0 : {b0_sz} octets (${LOAD_ADDR:04X}-${b0_end-1:04X}, marge jusqu'a $1E80: {0x1E80 - b0_end} o)")
    print(f"      HGR P1 : $2000-$3FFF (8192 octets LIBRES!)")
    print(f"      Bank 1 : {b1_sz} octets (${BANK1_ADDR:04X}-${b1_end-1:04X}, marge jusqu'a ${PROG_BUF:04X}: {PROG_BUF - b1_end} o)")
    res2 = subprocess.run(
        ["64tass", "-b", "-o", PYDATA_BIN, PYDATA_SRC],
        cwd=SCRIPT_DIR,
        capture_output=True,
        text=True,
    )
    if res2.returncode != 0:
        print(f"[ERREUR] Assemblage pydata.asm echoue:\n{res2.stderr}")
        sys.exit(1)
    print(f"      PYDATA : {os.path.getsize(PYDATA_BIN)} octets (LC Bank 2 $D000-$D7FF)")


def build_dsk():
    print("[2/2] Generation de PYTHON.DSK (DOS 3.3 bootable)...")
    template_candidates = [
        os.path.join(ROOT_DIR, "MASTER.DSK"),
        r"D:\Emulateurs\AppleWin\MASTER.DSK",
        r"D:\Emulateurs\AppleWin\Apple_DOS_3.3_Master.dsk",
    ]
    template_path = next((p for p in template_candidates if os.path.exists(p)), None)
    if not template_path:
        print("[ERREUR] MASTER.DSK introuvable !")
        sys.exit(1)

    with open(template_path, "rb") as f:
        master_data = bytearray(f.read())

    new_disk = bytearray(bas2dsk.DISK_SIZE)
    dos_len = 3 * bas2dsk.TRACK_SIZE
    new_disk[:dos_len] = master_data[:dos_len]

    # VTOC DOS 3.3 propre
    vtoc = bytearray(256)
    vtoc[0x00] = 0x04
    vtoc[0x01] = 17
    vtoc[0x02] = 15
    vtoc[0x03] = 3
    vtoc[0x06] = 254
    vtoc[0x27] = 122
    vtoc[0x30] = 18
    vtoc[0x31] = 1
    vtoc[0x34] = 35
    vtoc[0x35] = 16
    struct.pack_into("<H", vtoc, 0x36, 256)

    for t in range(35):
        off = 0x38 + t * 4
        if t < 3 or t == 17:
            vtoc[off:off + 4] = bytes([0x00, 0x00, 0x00, 0x00])
        else:
            vtoc[off:off + 4] = bytes([0xFF, 0xFF, 0x00, 0x00])

    bas2dsk.write_sector(new_disk, bas2dsk.VTOC_TRACK, bas2dsk.VTOC_SECTOR, vtoc)

    for s in range(15, 0, -1):
        cat_sec = bytearray(256)
        cat_sec[0x01] = 17 if s > 1 else 0
        cat_sec[0x02] = s - 1 if s > 1 else 0
        bas2dsk.write_sector(new_disk, 17, s, cat_sec)

    with open(DSK_FILE, "wb") as f:
        f.write(new_disk)

    # Injecter HELLO (auto-boot)
    hello_tokens = bas2dsk.tokenize_program(HELLO_BASIC)
    hello_payload = struct.pack("<H", len(hello_tokens)) + hello_tokens
    bas2dsk.write_file_to_dsk(DSK_FILE, "HELLO", hello_payload, 0x02)

    # Injecter PYTHON (Bank 0 @ $0800) et PYCORE (Bank 1 @ $4000)
    b0_end = _read_label("BANK0_END")
    b1_end = _read_label("BANK1_END")
    with open(BIN_FILE, "rb") as f:
        full_data = f.read()
    bank0 = full_data[0:b0_end - LOAD_ADDR]
    b1_off = BANK1_ADDR - LOAD_ADDR
    bank1 = full_data[b1_off:b1_off + (b1_end - BANK1_ADDR)]

    dos_b1 = struct.pack("<HH", BANK1_ADDR, len(bank1)) + bank1
    bas2dsk.write_file_to_dsk(DSK_FILE, "PYCORE", dos_b1, 0x04)

    with open(PYDATA_BIN, "rb") as f:
        pydata = f.read()
    dos_pd = struct.pack("<HH", PYDATA_STAGE, len(pydata)) + pydata
    bas2dsk.write_file_to_dsk(DSK_FILE, "PYDATA", dos_pd, 0x04)

    dos_b0 = struct.pack("<HH", LOAD_ADDR, len(bank0)) + bank0
    bas2dsk.write_file_to_dsk(DSK_FILE, "PYTHON", dos_b0, 0x04)

    # Injecter quelques exemples .PY pre-sauvegardes sur disquette!
    samples = {
        "BONJOUR.PY": (
            "nom = input('Ton nom: ')\n"
            "print('Salut', nom, 'sur Apple //e!')\n"
            "for i in range(1, 4):\n"
            "  print(i, '...')\n"
        ),
        "CARRES.PY": (
            "def carre(x):\n"
            "  return x * x\n"
            "for n in range(1, 11):\n"
            "  print(n, '^2 =', carre(n))\n"
        ),
    }
    for fname, code in samples.items():
        raw_py = code.encode("ascii") + b"\x00"
        py_dos = struct.pack("<HH", PROG_BUF, len(raw_py)) + raw_py
        bas2dsk.write_file_to_dsk(DSK_FILE, fname, py_dos, 0x04)

    tetris_path = os.path.join(SCRIPT_DIR, "tetris.py")
    if os.path.exists(tetris_path):
        with open(tetris_path, "r", encoding="ascii") as tf:
            tcode = tf.read()
        raw_t = tcode.encode("ascii") + b"\x00"
        assert len(raw_t) <= (0x81FE - PROG_BUF + 1), f"TETRIS.PY trop grand ({len(raw_t)} o)"
        t_dos = struct.pack("<HH", PROG_BUF, len(raw_t)) + raw_t
        bas2dsk.write_file_to_dsk(DSK_FILE, "TETRIS.PY", t_dos, 0x04)

    print(f"      PYTHON.DSK cree avec succes ({DSK_FILE})")


if __name__ == "__main__":
    compile_asm()
    build_dsk()
