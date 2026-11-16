"""Construit la disquette gag.dsk amelioree pour Apple II (DOS 3.3).

Contenu :
- Menu HELLO -> lancement direct de GAG
- GAG : version complete (7 salles coherentes, recrutement de Lucas,
  elimination de Monsieur Gerard, parseur enrichi FR/EN, bascule RETURN image/texte)
- LZ.BIN ($0300) : decompresseur 6502 LZ77+RLE pour les ecrans HGR ($0E00 -> $2000)
- SPRITE.BIN ($0800) : blitter 6502 pour dessiner/effacer les objets HGR
- MUSIC.BIN ($1600) : synthe 6502 polyphonique 3 voix ($C030) musiques & bruitages
- GAG.PIC et ROOM1.PIC..ROOM7.PIC : illustrations Hi-Res 280x192 compressees LZ+RLE
"""

import os
import struct
import sys

from PIL import Image, ImageDraw

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)
import bas2dsk
import list_cat as lc

OUT_DSK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gag.dsk")


def assemble_lz_decoder() -> bytes:
    """Assemble le decompresseur LZ77+RLE 6502 a $0300 (src=$0E00 -> dst=$2000, <= 208 o)."""
    BASE = 0x0300
    code = bytearray()
    labels = {}
    fixups = []

    def emit(*bs):
        code.extend(bs)

    def label(name):
        labels[name] = BASE + len(code)

    def abs16(name):
        fixups.append((len(code), name, "abs16"))
        code.extend((0, 0))

    def rel8(name):
        fixups.append((len(code), name, "rel8"))
        code.append(0)

    # Init src=$1360 ($06/$07), dst=$2000 ($08/$09), Y=0
    emit(0xA9, 0x60, 0x85, 0x06)  # LDA #$60 : STA $06
    emit(0xA9, 0x13, 0x85, 0x07)  # LDA #$13 : STA $07
    emit(0xA9, 0x00, 0x85, 0x08)  # LDA #$00 : STA $08
    emit(0xA9, 0x20, 0x85, 0x09)  # LDA #$20 : STA $09
    emit(0xA0, 0x00)              # LDY #$00

    label("loop_ctrl")
    emit(0x20); abs16("get_src")  # JSR get_src
    emit(0xC9, 0x00)              # CMP #$00 (get_src modifie Z via INC $06)
    emit(0xF0); rel8("done")      # BEQ done (token 0x00 = EOF)
    emit(0xC9, 0xC0, 0xB0); rel8("do_rle")      # CMP #$C0 : BCS do_rle
    emit(0xC9, 0x80, 0xB0); rel8("do_long_lz")  # CMP #$80 : BCS do_long_lz
    emit(0xC9, 0x40, 0xB0); rel8("do_short_lz") # CMP #$40 : BCS do_short_lz

    # 0x01..0x3F : Literal run
    emit(0x85, 0x0A)              # STA $0A
    label("lit_loop")
    emit(0x20); abs16("get_src")  # JSR get_src
    emit(0x20); abs16("put_dst")  # JSR put_dst
    emit(0xC6, 0x0A)              # DEC $0A
    emit(0xD0); rel8("lit_loop")  # BNE lit_loop
    emit(0xF0); rel8("loop_ctrl") # BEQ loop_ctrl (toujours pris car Z=1)

    # 0xC0..0xFF : RLE 1 octet (len = (t & 0x3F) + 2)
    label("do_rle")
    emit(0x29, 0x3F, 0x18, 0x69, 0x02, 0x85, 0x0A)  # AND #$3F : CLC : ADC #$02 : STA $0A
    emit(0x20); abs16("get_src")  # JSR get_src
    emit(0xAA)                    # TAX
    label("rle_loop")
    emit(0x8A)                    # TXA
    emit(0x20); abs16("put_dst")  # JSR put_dst
    emit(0xC6, 0x0A)              # DEC $0A
    emit(0xD0); rel8("rle_loop")  # BNE rle_loop
    emit(0xF0); rel8("loop_ctrl") # BEQ loop_ctrl

    # 0x40..0x7F : Short LZ (len = (t & 0x3F) + 2, 1-byte offset)
    label("do_short_lz")
    emit(0x29, 0x3F, 0x18, 0x69, 0x02, 0x85, 0x0A)  # AND #$3F : CLC : ADC #$02 : STA $0A
    emit(0x20); abs16("get_src")  # JSR get_src (A = off_lo)
    emit(0xA2, 0x00)              # LDX #$00 (off_hi = 0)
    emit(0xF0); rel8("copy_match")  # BEQ copy_match (toujours pris car Z=1)

    # 0x80..0xBF : Long LZ (len = (t & 0x3F) + 3, 2-byte offset lo/hi)
    label("do_long_lz")
    emit(0x29, 0x3F, 0x18, 0x69, 0x03, 0x85, 0x0A)  # AND #$3F : CLC : ADC #$03 : STA $0A
    emit(0x20); abs16("get_src")  # JSR get_src (off_lo)
    emit(0x48)                    # PHA
    emit(0x20); abs16("get_src")  # JSR get_src (off_hi)
    emit(0xAA)                    # TAX
    emit(0x68)                    # PLA (A = off_lo, X = off_hi)

    # match_ptr ($0B/$0C) = dst ($08/$09) - (X:A)
    label("copy_match")
    emit(0x85, 0x0B)              # STA $0B
    emit(0x38, 0xA5, 0x08, 0xE5, 0x0B, 0x85, 0x0B)  # SEC : LDA $08 : SBC $0B : STA $0B
    emit(0x86, 0x0C)              # STX $0C
    emit(0xA5, 0x09, 0xE5, 0x0C, 0x85, 0x0C)        # LDA $09 : SBC $0C : STA $0C

    label("match_loop")
    emit(0xB1, 0x0B)              # LDA ($0B),Y
    emit(0xE6, 0x0B, 0xD0, 0x02, 0xE6, 0x0C)        # INC $0B : BNE +2 : INC $0C
    emit(0x20); abs16("put_dst")  # JSR put_dst
    emit(0xC6, 0x0A)              # DEC $0A
    emit(0xD0); rel8("match_loop")  # BNE match_loop
    emit(0xF0); rel8("loop_ctrl") # BEQ loop_ctrl

    label("done")
    emit(0x60)                    # RTS

    label("get_src")
    emit(0xB1, 0x06)              # LDA ($06),Y
    emit(0xE6, 0x06, 0xD0, 0x02, 0xE6, 0x07)        # INC $06 : BNE +2 : INC $07
    emit(0x60)                    # RTS

    label("put_dst")
    emit(0x91, 0x08)              # STA ($08),Y
    emit(0xE6, 0x08, 0xD0, 0x02, 0xE6, 0x09)        # INC $08 : BNE +2 : INC $09
    emit(0x60)                    # RTS

    for pos, name, kind in fixups:
        target = labels[name]
        if kind == "abs16":
            code[pos] = target & 0xFF
            code[pos + 1] = target >> 8
        else:
            code[pos] = (target - (BASE + pos + 1)) & 0xFF

    assert len(code) <= 208, f"LZ.BIN depasse $03CF ({len(code)} octets)"
    return bytes(code)


def assemble_music_engine() -> bytes:
    """Assemble le synthe 6502 onde pulse 25% (timbre synthe analogique, < 6 cents) + anim HGR a $1600."""
    BASE = 0x1A00
    CPU_HZ = 1023000.0

    def note_hz(name: str) -> float:
        names = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
                 "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
                 "A#": 10, "Bb": 10, "B": 11}
        octv = int(name[-1])
        semi = names[name[:-1]]
        midi = (octv + 1) * 12 + semi
        return 440.0 * (2.0 ** ((midi - 69) / 12.0))

    def tone(name: str, ms: int) -> list[int]:
        if name == "-":
            # Silence: X_short=0, X_long = duree en unites de ~4 ms (4096 cycles)
            units = max(1, min(255, round(ms * CPU_HZ / (1000.0 * 4096.0))))
            return [0, units, 0, 0, 0]
        hz = note_hz(name)
        period_cy = CPU_HZ / hz
        # Periode totale = 20 + 8*X_short + Y_long*(8*X_long + 7) cycles (pulse 25% / 75%)
        x_short = max(2, min(250, round((period_cy * 0.25) / 8.0)))
        rem_cy = max(23.0, period_cy - 20.0 - 8.0 * x_short)
        y_long = 1
        while (rem_cy / y_long - 7.0) / 8.0 > 250.0:
            y_long += 1
        x_long = max(2, min(250, round((rem_cy / y_long - 7.0) / 8.0)))
        actual_cy = 20 + 8 * x_short + y_long * (8 * x_long + 7)
        n_periods = max(2, round((ms / 1000.0) * CPU_HZ / actual_cy))
        lo = n_periods & 0xFF
        hi = ((n_periods >> 8) + 1) & 0xFF
        if lo == 0:
            lo = 1
        assert 1 <= x_short <= 255 and 1 <= x_long <= 255 and 1 <= y_long <= 255
        assert 1 <= lo <= 255 and 1 <= hi <= 255
        return [x_short, x_long, y_long, lo, hi]

    def pack_seq(items: list[tuple[str, int]], loop: bool = False) -> bytes:
        out = bytearray()
        for nm, ms in items:
            out.extend(tone(nm, ms))
        out.append(0xFF if loop else 0xFE)
        return bytes(out)

    # Track 0 : Partition integrale de "Popcorn" (ratio rythmique exact 1:2, ~158 BPM croches)
    def n16(nm: str):
        return [(nm, 110), ("-", 80)]   # ~189 ms (1 temps)

    def n4(nm: str):
        return [(nm, 250), ("-", 134)]  # ~379 ms (2x n16 exact, fin de phrase)

    pop_a1 = (
        n16("D5") + n16("C5") + n16("D5") + n16("A4")
        + n16("F4") + n16("A4") + n4("D4")
    )
    pop_a2 = (
        n16("D5") + n16("E5")
        + n16("F5") + n16("E5") + n16("F5") + n16("D5")
        + n16("E5") + n16("D5") + n16("E5") + n16("C5")
        + n16("D5") + n16("C5") + n16("D5") + n16("Bb4")
        + n4("D5")
    )
    pop_a = pop_a1 + pop_a1 + pop_a2

    pop_b1 = (
        n16("A5") + n16("G5") + n16("A5") + n16("F5")
        + n16("C5") + n16("F5") + n4("A4")
    )
    pop_b2 = (
        n16("A5") + n16("B5")
        + n16("C6") + n16("B5") + n16("C6") + n16("A5")
        + n16("B5") + n16("A5") + n16("B5") + n16("G5")
        + n16("A5") + n16("G5") + n16("A5") + n16("F5")
        + n4("A5")
    )
    pop_b = pop_b1 + pop_b1 + pop_b2

    track0 = pack_seq(pop_a + pop_a + pop_b + pop_b, loop=True)

    # Track 1 : Transition de salle
    track1 = pack_seq([("E5", 45), ("G5", 45), ("C6", 70)])

    # Track 2 : Objet ramasse / succes
    track2 = pack_seq([("C5", 65), ("E5", 65), ("G5", 65), ("C6", 150)])

    # Track 3 : Erreur / impossible
    track3 = pack_seq([("Eb3", 90), ("C3", 150)])

    # Track 4 : Game Over
    track4 = pack_seq([("D4", 160), ("C#4", 160), ("C4", 160), ("B3", 360)])

    # Track 5 : Victoire finale
    track5 = pack_seq([
        ("C5", 100), ("E5", 100), ("G5", 100), ("C6", 200), ("G5", 110), ("C6", 340),
    ])

    tracks = [track0, track1, track2, track3, track4, track5]

    # Adresses HGR des lignes y=152..155 pour l'animation d'intro
    def hgr_addr(y: int) -> int:
        return 0x2000 + (((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40))

    anim_rows = [hgr_addr(y) for y in (152, 153, 154, 155)]

    code = bytearray()
    labels = {}
    fixups = []

    def emit(*bs):
        code.extend(bs)

    def label(name):
        labels[name] = BASE + len(code)

    def abs16(name):
        fixups.append((len(code), name, "abs16"))
        code.extend((0, 0))

    def rel8(name):
        fixups.append((len(code), name, "rel8"))
        code.append(0)

    # ZP: $06=x_short, $07=x_long, $0A=y_long, $08=cnt_lo, $09=cnt_hi, $0C/$0D=ptr, $0E/$0F=hgr_ptr
    emit(0xA5, 0xFA)              # LDA $FA (track_id 0..5)
    emit(0xC9, len(tracks))
    emit(0x90, 0x01, 0x60)        # BCC +1 : RTS
    emit(0x8D); abs16("v_trk")
    emit(0xC9, 0x00)
    emit(0xF0, 0x04)
    emit(0xA9, 0x00, 0xF0, 0x02)
    emit(0xA9, 0x01)
    emit(0x8D); abs16("v_key")
    emit(0xA9, 0x00, 0x8D); abs16("v_anim_step")

    label("restart_track")
    emit(0xAE); abs16("v_trk")
    emit(0xBD); abs16("trk_lo"); emit(0x85, 0x0C)
    emit(0xBD); abs16("trk_hi"); emit(0x85, 0x0D)

    label("next_step")
    emit(0xA0, 0x00, 0xB1, 0x0C)  # LDA ($0C),Y
    emit(0xC9, 0xFE, 0xD0, 0x01, 0x60)  # 0xFE -> RTS
    emit(0xC9, 0xFF, 0xF0); rel8("restart_track")
    emit(0x85, 0x06)              # $06 = x_short (0 si silence)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x07)  # $07 = x_long (ou units si silence)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x0A)  # $0A = y_long
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x08)  # $08 = cnt_lo
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x09)  # $09 = cnt_hi
    emit(0x18, 0xA5, 0x0C, 0x69, 0x05, 0x85, 0x0C, 0x90, 0x02, 0xE6, 0x0D)

    # Test touche clavier avant chaque pas (track 0)
    emit(0xAD); abs16("v_key")
    emit(0xF0, 0x05)
    emit(0xAD, 0x00, 0xC0)
    emit(0x30); rel8("done_music")

    emit(0xA5, 0x06)
    emit(0xF0); rel8("do_silence")

    # Boucle onde pulse 25%/75% exacte : 20 + 8*X_short + Y_long*(8*X_long + 7) cycles
    label("pulse_loop")
    emit(0x2C, 0x30, 0xC0)        # BIT $C030 (4) - front montant
    emit(0xA6, 0x06)              # LDX $06 (3)
    label("d_short")
    emit(0x24, 0x00, 0xCA, 0xD0); rel8("d_short")  # 8*X_short - 1
    emit(0x2C, 0x30, 0xC0)        # BIT $C030 (4) - front descendant
    emit(0xA4, 0x0A)              # LDY $0A (3)
    label("d_long_outer")
    emit(0xA6, 0x07)              # LDX $07 (3)
    label("d_long")
    emit(0x24, 0x00, 0xCA, 0xD0); rel8("d_long")   # 8*X_long - 1
    emit(0x88, 0xD0); rel8("d_long_outer")         # DEY / BNE -> Y_long*(8*X_long+7) - 1
    emit(0xC6, 0x08)              # DEC $08 (5)
    emit(0xD0); rel8("pulse_loop")# BNE (3)
    emit(0xC6, 0x09)              # DEC $09
    emit(0xD0); rel8("pulse_loop")
    emit(0x4C); abs16("next_step")

    # Silence + animation d'intro sur GAG.PIC (si v_key == 1)
    label("do_silence")
    emit(0xAD); abs16("v_key")
    emit(0xF0); rel8("sil_wait")
    emit(0x20); abs16("anim_intro")
    label("sil_wait")
    emit(0xA2, 0x00)              # 256 * 16 = 4096 cycles (~4 ms)
    label("sil_in")
    emit(0x24, 0x00, 0x24, 0x00, 0xEA, 0xEA, 0xCA, 0xD0); rel8("sil_in")
    emit(0xAD); abs16("v_key")
    emit(0xF0, 0x05)
    emit(0xAD, 0x00, 0xC0)
    emit(0x30); rel8("done_music")
    emit(0xC6, 0x07)
    emit(0xD0); rel8("sil_wait")
    emit(0x4C); abs16("next_step")

    label("done_music")
    emit(0x60)

    # Routine d'animation HGR sur GAG.PIC (barre animee sur y=152..155)
    label("anim_intro")
    emit(0xEE); abs16("v_anim_step")
    emit(0xA2, 0x00)              # X = index ligne 0..3
    label("anim_row_loop")
    emit(0xBD); abs16("anim_lo"); emit(0x85, 0x0E)
    emit(0xBD); abs16("anim_hi"); emit(0x85, 0x0F)
    emit(0xA0, 0x06)              # colonnes x_byte = 6..33
    label("anim_col_loop")
    emit(0x98, 0x18, 0x6D); abs16("v_anim_step")  # TYA : CLC : ADC v_anim_step
    emit(0x29, 0x03)              # AND #$03
    emit(0xD0, 0x05)
    emit(0xA9, 0x55, 0x4C); abs16("anim_put")     # violet/vert
    emit(0xC9, 0x02, 0xD0, 0x05)
    emit(0xA9, 0xAA, 0x4C); abs16("anim_put")     # orange/bleu
    emit(0xA9, 0x00)              # noir (espace)
    label("anim_put")
    emit(0x91, 0x0E)              # STA ($0E),Y
    emit(0xC8, 0xC0, 0x22)        # INY : CPY #34
    emit(0xD0); rel8("anim_col_loop")
    emit(0xE8, 0xE0, 0x04)        # INX : CPX #4
    emit(0xD0); rel8("anim_row_loop")
    emit(0x60)

    label("v_trk"); emit(0x00)
    label("v_key"); emit(0x00)
    label("v_anim_step"); emit(0x00)

    label("anim_lo")
    for a in anim_rows:
        emit(a & 0xFF)
    label("anim_hi")
    for a in anim_rows:
        emit(a >> 8)

    label("trk_lo")
    for idx in range(len(tracks)):
        fixups.append((len(code), f"track_{idx}", "lo"))
        emit(0x00)
    label("trk_hi")
    for idx in range(len(tracks)):
        fixups.append((len(code), f"track_{idx}", "hi"))
        emit(0x00)

    for idx, tbytes in enumerate(tracks):
        label(f"track_{idx}")
        code.extend(tbytes)

    for pos, name, kind in fixups:
        target = labels[name]
        if kind == "abs16":
            code[pos] = target & 0xFF
            code[pos + 1] = target >> 8
        elif kind == "lo":
            code[pos] = target & 0xFF
        elif kind == "hi":
            code[pos] = target >> 8
        else:
            code[pos] = (target - (BASE + pos + 1)) & 0xFF

    assert BASE + len(code) <= 0x2000, f"MUSIC.BIN deborde sur $2000 ({len(code)} o)"
    return bytes(code)


def lz_compress(data: bytes) -> bytes:
    """Compresse des donnees binaires avec LZ77+RLE attendu par $0300."""
    n = len(data)
    out = bytearray()
    lits = bytearray()

    def flush_lits():
        nonlocal lits
        idx = 0
        while idx < len(lits):
            chunk = lits[idx:idx + 63]
            out.append(len(chunk))
            out.extend(chunk)
            idx += len(chunk)
        lits = bytearray()

    i = 0
    while i < n:
        rle_len = 1
        while i + rle_len < n and data[i + rle_len] == data[i] and rle_len < 65:
            rle_len += 1

        best_len = 0
        best_off = 0
        max_len = min(66, n - i)
        if max_len >= 3:
            pat3 = data[i:i + 3]
            pos = data.rfind(pat3, max(0, i - 8191), i)
            while pos != -1:
                l = 3
                while l < max_len and data[pos + l] == data[i + l]:
                    l += 1
                off = i - pos
                if l > best_len or (l == best_len and off <= 255 and best_off > 255):
                    best_len = l
                    best_off = off
                    if best_len == max_len:
                        break
                pos = data.rfind(pat3, max(0, i - 8191), pos)
        if best_len < 3 and max_len >= 2:
            pat2 = data[i:i + 2]
            pos = data.rfind(pat2, max(0, i - 255), i)
            if pos != -1:
                best_len = 2
                best_off = i - pos

        rle_gain = (rle_len - 2) if rle_len >= 2 else -1
        lz_cost = 2 if (best_off <= 255 and best_len <= 65) else 3
        lz_gain = (best_len - lz_cost) if (best_len >= lz_cost) else -1

        if rle_gain >= 1 and rle_gain >= lz_gain:
            flush_lits()
            out.append(0xC0 | (rle_len - 2))
            out.append(data[i])
            i += rle_len
        elif lz_gain >= 1:
            flush_lits()
            if best_off <= 255 and best_len <= 65:
                out.append(0x40 | (best_len - 2))
                out.append(best_off)
            else:
                out.append(0x80 | (best_len - 3))
                out.append(best_off & 0xFF)
                out.append(best_off >> 8)
            i += best_len
        else:
            lits.append(data[i])
            i += 1

    flush_lits()
    out.append(0x00)
    return bytes(out)


def extract_hgr_patch(hgr_bytes: bytes, x_byte: int, y0: int, w_bytes: int, h_rows: int) -> bytes:
    """Extrait un rectangle aligne sur octet depuis un buffer HGR 8192 octets."""
    patch = bytearray()
    for dy in range(h_rows):
        y = y0 + dy
        base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)
        for dx in range(w_bytes):
            patch.append(hgr_bytes[base + x_byte + dx])
    return bytes(patch)


def assemble_sprite_blitter(sprite_specs: list[dict]) -> bytes:
    """Assemble le blitter HGR 6502 a $0800 (POKE 250,id : POKE 251,mode : POKE 252,home : CALL 2048)."""
    BASE = 0x0800
    # 1. Tables des 160 lignes HGR (lo/hi) + variables locales
    row_lo = [(((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)) & 0xFF for y in range(160)]
    row_hi = [0x20 + (((((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)) >> 8) & 0x1F) for y in range(160)]

    # Petit assembleur 2 passes
    code = bytearray()
    labels = {}
    fixups = []  # (pos, label, kind) kind: 'abs16' or 'rel8'

    def emit(*bs):
        code.extend(bs)

    def label(name):
        labels[name] = BASE + len(code)

    def abs16(name):
        fixups.append((len(code), name, "abs16"))
        code.extend((0, 0))

    def rel8(name):
        fixups.append((len(code), name, "rel8"))
        code.append(0)

    # Code principal
    emit(0xA6, 0xFA)              # LDX $FA (obj_id 1..4)
    emit(0xD0, 0x03, 0x4C); abs16("done")  # BNE +3 : JMP done
    emit(0xCA)                    # DEX
    emit(0x8A, 0x0A, 0xAA)        # TXA : ASL A : TAX
    emit(0xBD); abs16("desc_tbl") # LDA desc_tbl,X
    emit(0x85, 0x08)              # STA $08
    emit(0xBD); abs16("desc_tbl_hi")  # LDA desc_tbl+1,X
    emit(0x85, 0x09)              # STA $09

    emit(0xA0, 0x04, 0xB1, 0x08, 0x8D); abs16("v_w")   # w
    emit(0xA0, 0x05, 0xB1, 0x08, 0x8D); abs16("v_h")   # h

    emit(0xA5, 0xFC)              # LDA $FC (is_home)
    emit(0xF0); rel8("use_alt")
    emit(0xA0, 0x00, 0xB1, 0x08, 0x8D); abs16("v_x")
    emit(0xA0, 0x01, 0xB1, 0x08, 0x8D); abs16("v_y")
    emit(0x4C); abs16("chk_mode")

    label("use_alt")
    emit(0xA0, 0x02, 0xB1, 0x08, 0x8D); abs16("v_x")
    emit(0xA0, 0x03, 0xB1, 0x08, 0x8D); abs16("v_y")

    label("chk_mode")
    emit(0xA5, 0xFB)              # LDA $FB (1=draw, 0=erase)
    emit(0xD0); rel8("use_fg")
    emit(0xA5, 0xFC)
    emit(0xF0); rel8("erase_zero")
    emit(0xA9, 0x00, 0x8D); abs16("v_zero")
    emit(0xA0, 0x08, 0xB1, 0x08, 0x48, 0xC8, 0xB1, 0x08, 0x85, 0x09, 0x68, 0x85, 0x08)
    emit(0x4C); abs16("start_rows")

    label("erase_zero")
    emit(0xA9, 0x01, 0x8D); abs16("v_zero")
    emit(0x4C); abs16("start_rows")

    label("use_fg")
    emit(0xA9, 0x00, 0x8D); abs16("v_zero")
    emit(0xA0, 0x06, 0xB1, 0x08, 0x48, 0xC8, 0xB1, 0x08, 0x85, 0x09, 0x68, 0x85, 0x08)

    label("start_rows")
    emit(0xA9, 0x00, 0x8D); abs16("v_row")

    label("row_loop")
    emit(0xAE); abs16("v_y")      # LDX v_y
    emit(0xBD); abs16("row_lo")
    emit(0x85, 0x06)
    emit(0xBD); abs16("row_hi")
    emit(0x85, 0x07)
    emit(0xAD); abs16("v_x")
    emit(0x8D); abs16("v_curx")
    emit(0xAE); abs16("v_w")      # LDX v_w

    label("col_loop")
    emit(0xAD); abs16("v_zero")
    emit(0xD0); rel8("do_zero")
    emit(0xA0, 0x00, 0xB1, 0x08)
    emit(0xE6, 0x08, 0xD0, 0x02, 0xE6, 0x09)
    emit(0x4C); abs16("write_px")

    label("do_zero")
    emit(0xA9, 0x00)

    label("write_px")
    emit(0xAC); abs16("v_curx")
    emit(0x91, 0x06)
    emit(0xEE); abs16("v_curx")
    emit(0xCA)                    # DEX
    emit(0xD0); rel8("col_loop")
    emit(0xEE); abs16("v_y")
    emit(0xEE); abs16("v_row")
    emit(0xAD); abs16("v_row")
    emit(0xCD); abs16("v_h")
    emit(0x90); rel8("row_loop")

    label("done")
    emit(0x60)                    # RTS

    # Variables (7 octets)
    for vn in ("v_w", "v_h", "v_x", "v_y", "v_curx", "v_row", "v_zero"):
        label(vn)
        emit(0x00)

    # Tables HGR 160 lignes
    label("row_lo")
    code.extend(row_lo)
    label("row_hi")
    code.extend(row_hi)

    # Table des pointeurs vers les descripteurs
    label("desc_tbl")
    desc_tbl_pos = len(code)
    code.extend([0] * (2 * len(sprite_specs)))
    labels["desc_tbl_hi"] = labels["desc_tbl"] + 1

    # Descripteurs + donnees fg/bg
    for idx, sp in enumerate(sprite_specs):
        d_addr = BASE + len(code)
        code[desc_tbl_pos + idx * 2] = d_addr & 0xFF
        code[desc_tbl_pos + idx * 2 + 1] = d_addr >> 8
        fg_addr = d_addr + 10
        bg_addr = fg_addr + len(sp["fg"])
        code.extend([
            sp["x_home"], sp["y_home"], sp["x_alt"], sp["y_alt"],
            sp["w_bytes"], sp["h_rows"],
            fg_addr & 0xFF, fg_addr >> 8,
            bg_addr & 0xFF, bg_addr >> 8,
        ])
        code.extend(sp["fg"])
        code.extend(sp["bg"])

    # Resolution des adresses
    for pos, name, kind in fixups:
        target = labels[name]
        if kind == "abs16":
            code[pos] = target & 0xFF
            code[pos + 1] = target >> 8
        else:
            rel = target - (BASE + pos + 1)
            assert -128 <= rel <= 127, f"Branch out of range for {name}: {rel}"
            code[pos] = rel & 0xFF

    assert BASE + len(code) <= 0x1360, f"SPRITE.BIN deborde sur $1360 ({len(code)} o)"
    return bytes(code)


PAL = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "purple": (190, 40, 240),
    "green": (30, 210, 60),
    "blue": (40, 140, 255),
    "orange": (255, 110, 20),
}

# Police 5x7 nette (chaque caractere = 7 lignes de 5 bits)
FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ",": ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "?": ["01110", "10001", "00010", "00100", "00100", "00000", "00100"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "[": ["01110", "01000", "01000", "01000", "01000", "01000", "01110"],
    "]": ["01110", "00010", "00010", "00010", "00010", "00010", "01110"],
    "'": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    ">": ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    "<": ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
}


def draw_hgr_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, fill=PAL["white"], scale_x=2, bg=PAL["black"]) -> None:
    """Dessine du texte 5x7 ultra-lisible en HGR sur fond uni."""
    text = text.upper()
    step = 6 * scale_x
    if bg is not None:
        w = len(text) * step + 4
        draw.rectangle([x - 2, y - 2, x + w - 2, y + 8], fill=bg)
    cx = x
    for ch in text:
        pat = FONT_5X7.get(ch, FONT_5X7[" "])
        for ry, row in enumerate(pat):
            for rx, bit in enumerate(row):
                if bit == "1":
                    for sx in range(scale_x):
                        px = cx + rx * scale_x + sx
                        py = y + ry
                        if 0 <= px < 280 and 0 <= py < 192:
                            draw.point((px, py), fill=fill)
        cx += step


def draw_centered_text(draw: ImageDraw.ImageDraw, y: int, text: str, fill=PAL["white"], scale_x=2, bg=PAL["black"]) -> None:
    w = len(text) * 6 * scale_x
    x = max(4, (280 - w) // 2)
    draw_hgr_text(draw, x, y, text, fill=fill, scale_x=scale_x, bg=bg)


def image_to_hgr_bytes(img: Image.Image) -> bytes:
    """Convertit une image RGB 280x192 en 8192 octets Apple II HGR."""
    px = img.convert("RGB").load()
    hgr = bytearray(8192)
    for y in range(192):
        base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)
        for col in range(40):
            x0 = col * 7
            pal1 = 0
            bits = 0
            for bit in range(7):
                r, g, b = px[x0 + bit, y]
                if r < 30 and g < 30 and b < 30:
                    continue
                if r > 180 and g > 180 and b > 180:
                    bits |= (1 << bit)
                    continue
                is_odd = ((x0 + bit) & 1) == 1
                if (b > 180 and r < 120) or (r > 180 and g > 70 and b < 80):
                    pal1 = 1
                    if (b > 180 and not is_odd) or (r > 180 and is_odd):
                        bits |= (1 << bit)
                else:
                    if (r > 120 and not is_odd) or (g > 140 and is_odd):
                        bits |= (1 << bit)
            hgr[base + col] = (pal1 << 7) | (bits & 0x7F)
    return bytes(hgr)


def make_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (280, 192), PAL["black"])
    return img, ImageDraw.Draw(img)


def draw_scene_frame(draw: ImageDraw.ImageDraw, title: str, accent="blue") -> None:
    """Cadre sur la zone HGR visible en mode mixte 4 lignes (280x160)."""
    draw.rectangle([0, 0, 279, 159], outline=PAL[accent])
    draw.rectangle([2, 2, 277, 157], outline=PAL["white"])
    draw.rectangle([2, 2, 277, 16], fill=PAL[accent])
    draw_centered_text(draw, 6, title, fill=PAL["white"], scale_x=2, bg=PAL["black"])
    draw.line([2, 16, 277, 16], fill=PAL["white"])


def draw_dither_rect(draw: ImageDraw.ImageDraw, box, c1, c2=None):
    """Remplit un rectangle avec un motif damier propre (evite les aplats ternes)."""
    x0, y0, x1, y1 = box
    if c2 is None:
        draw.rectangle(box, fill=c1)
        return
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            draw.point((x, y), fill=c1 if ((x + y) & 1) == 0 else c2)


def _draw_klaus(d: ImageDraw.ImageDraw, cx: int, fy: int) -> None:
    """Dessine Gros Klaus (surveillant massif avec casquette, manteau, cravate, sifflet)."""
    # Jambes & chaussures
    d.polygon([(cx - 14, fy - 28), (cx - 3, fy - 28), (cx - 5, fy - 4), (cx - 14, fy - 4)], fill=PAL["blue"], outline=PAL["white"])
    d.polygon([(cx + 3, fy - 28), (cx + 14, fy - 28), (cx + 14, fy - 4), (cx + 5, fy - 4)], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx - 16, fy - 4, cx - 4, fy], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([cx + 4, fy - 4, cx + 16, fy], fill=PAL["black"], outline=PAL["white"])
    # Torse large (manteau violet, revers blancs, ceinture)
    d.polygon([(cx - 22, fy - 62), (cx + 22, fy - 62), (cx + 18, fy - 28), (cx - 18, fy - 28)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx - 6, fy - 62), (cx + 6, fy - 62), (cx + 2, fy - 42), (cx - 2, fy - 42)], fill=PAL["white"])
    d.line([cx, fy - 60, cx, fy - 42], fill=PAL["orange"])  # cravate
    d.rectangle([cx - 18, fy - 33, cx + 18, fy - 29], fill=PAL["black"], outline=PAL["white"])  # ceinture
    # Bras + baton/sifflet
    d.polygon([(cx - 22, fy - 60), (cx - 29, fy - 38), (cx - 23, fy - 36), (cx - 18, fy - 54)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx + 22, fy - 60), (cx + 30, fy - 40), (cx + 24, fy - 38), (cx + 18, fy - 54)], fill=PAL["purple"], outline=PAL["white"])
    d.ellipse([cx - 30, fy - 39, cx - 23, fy - 33], fill=PAL["orange"])
    d.ellipse([cx + 23, fy - 41, cx + 30, fy - 35], fill=PAL["orange"])
    d.line([cx + 28, fy - 36, cx + 34, fy - 18], fill=PAL["white"])  # baton de surveillant
    # Cou + Tete expressive + sourcil fronce + moustache
    d.rectangle([cx - 5, fy - 67, cx + 5, fy - 62], fill=PAL["orange"])
    d.polygon([(cx - 11, fy - 86), (cx + 11, fy - 86), (cx + 12, fy - 70), (cx + 7, fy - 65), (cx - 7, fy - 65), (cx - 12, fy - 70)], fill=PAL["orange"], outline=PAL["white"])
    d.line([cx - 8, fy - 79, cx - 2, fy - 77], fill=PAL["black"])  # sourcil gauche
    d.line([cx + 2, fy - 77, cx + 8, fy - 79], fill=PAL["black"])  # sourcil droit
    d.point((cx - 5, fy - 75), fill=PAL["white"])
    d.point((cx + 5, fy - 75), fill=PAL["white"])
    d.rectangle([cx - 5, fy - 70, cx + 5, fy - 68], fill=PAL["black"])  # bouche/moustache
    # Casquette de pion avec visiere
    d.polygon([(cx - 13, fy - 86), (cx + 13, fy - 86), (cx + 10, fy - 94), (cx - 10, fy - 94)], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx - 14, fy - 87, cx + 16, fy - 84], fill=PAL["black"], outline=PAL["white"])


def _draw_lucas(d: ImageDraw.ImageDraw, cx: int, fy: int) -> None:
    """Dessine Lucas (lyceen rebelle : cheveux, blouson, jean, baskets)."""
    # Jean + baskets
    d.polygon([(cx - 10, fy - 30), (cx - 2, fy - 30), (cx - 4, fy - 4), (cx - 11, fy - 4)], fill=PAL["blue"], outline=PAL["white"])
    d.polygon([(cx + 2, fy - 30), (cx + 10, fy - 30), (cx + 11, fy - 4), (cx + 4, fy - 4)], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx - 13, fy - 4, cx - 3, fy], fill=PAL["white"])
    d.rectangle([cx + 3, fy - 4, cx + 13, fy], fill=PAL["white"])
    # Blouson de lyceen
    d.polygon([(cx - 14, fy - 60), (cx + 14, fy - 60), (cx + 12, fy - 30), (cx - 12, fy - 30)], fill=PAL["purple"], outline=PAL["white"])
    d.line([cx, fy - 58, cx, fy - 30], fill=PAL["white"])  # fermeture eclair
    d.polygon([(cx - 14, fy - 58), (cx - 20, fy - 36), (cx - 15, fy - 35), (cx - 11, fy - 50)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx + 14, fy - 58), (cx + 20, fy - 36), (cx + 15, fy - 35), (cx + 11, fy - 50)], fill=PAL["purple"], outline=PAL["white"])
    d.ellipse([cx - 20, fy - 36, cx - 15, fy - 31], fill=PAL["orange"])
    d.ellipse([cx + 15, fy - 36, cx + 20, fy - 31], fill=PAL["orange"])
    # Tete + coupe de cheveux
    d.rectangle([cx - 3, fy - 64, cx + 3, fy - 60], fill=PAL["orange"])
    d.polygon([(cx - 8, fy - 80), (cx + 8, fy - 80), (cx + 8, fy - 67), (cx + 4, fy - 63), (cx - 4, fy - 63), (cx - 8, fy - 67)], fill=PAL["orange"], outline=PAL["white"])
    d.polygon([(cx - 10, fy - 80), (cx + 10, fy - 80), (cx + 8, fy - 88), (cx - 2, fy - 89), (cx - 9, fy - 85)], fill=PAL["black"], outline=PAL["white"])
    d.point((cx - 4, fy - 74), fill=PAL["white"])
    d.point((cx + 4, fy - 74), fill=PAL["white"])
    d.line([cx - 3, fy - 68, cx + 3, fy - 68], fill=PAL["black"])


def draw_brick_wall(d: ImageDraw.ImageDraw, box, c_brick, c_mortar) -> None:
    """Remplit un mur en briques HGR (motif regulier tres bien compresse en LZ)."""
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=c_brick)
    for y in range(y0 + 5, y1, 6):
        d.line([x0, y, x1, y], fill=c_mortar)
        row_idx = ((y - y0) // 6) & 1
        off = 8 if row_idx else 0
        for x in range(x0 + off, x1, 16):
            d.line([x, y - 5, x, y], fill=c_mortar)


def draw_tiled_floor(d: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, c1, c2) -> None:
    """Sol damier horizontal style salle d'etude / conciergerie."""
    tw, th = 14, 6
    for r, y in enumerate(range(y0, y1, th)):
        ye = min(y1, y + th - 1)
        for c, x in enumerate(range(x0, x1, tw)):
            xe = min(x1, x + tw - 1)
            d.rectangle([x, y, xe, ye], fill=c1 if ((r + c) & 1) == 0 else c2)


def _draw_francis(d: ImageDraw.ImageDraw, cx: int, desk_y: int) -> None:
    """Francis Perrin en grand plan a son bureau (R=9) tenant une photo."""
    # Bust / pull bleu avec col blanc & ombres
    d.polygon([(cx - 24, desk_y - 36), (cx + 24, desk_y - 36), (cx + 26, desk_y), (cx - 26, desk_y)], fill=PAL["blue"], outline=PAL["white"])
    d.polygon([(cx - 7, desk_y - 36), (cx + 7, desk_y - 36), (cx, desk_y - 18)], fill=PAL["white"])
    d.line([cx - 12, desk_y - 35, cx - 12, desk_y - 1], fill=PAL["black"])
    # Cou + tete expressive (nez, yeux, sourcils, sourire)
    d.rectangle([cx - 5, desk_y - 42, cx + 5, desk_y - 36], fill=PAL["orange"])
    d.polygon([(cx - 11, desk_y - 66), (cx + 11, desk_y - 66), (cx + 12, desk_y - 47), (cx + 6, desk_y - 41), (cx - 6, desk_y - 41), (cx - 12, desk_y - 47)], fill=PAL["orange"], outline=PAL["white"])
    # Cheveux coiffes naturels (sans liseret blanc autour des cheveux)
    d.polygon([(cx - 12, desk_y - 64), (cx + 12, desk_y - 64), (cx + 10, desk_y - 74), (cx - 4, desk_y - 75), (cx - 11, desk_y - 70)], fill=PAL["black"])
    d.line([cx - 6, desk_y - 71, cx + 6, desk_y - 71], fill=PAL["blue"])  # reflet discret
    d.line([cx - 8, desk_y - 60, cx - 3, desk_y - 60], fill=PAL["black"])
    d.line([cx + 3, desk_y - 60, cx + 8, desk_y - 60], fill=PAL["black"])
    d.rectangle([cx - 6, desk_y - 58, cx - 4, desk_y - 56], fill=PAL["white"])
    d.rectangle([cx + 4, desk_y - 58, cx + 6, desk_y - 56], fill=PAL["white"])
    d.point((cx, desk_y - 51), fill=PAL["black"])
    d.line([cx - 4, desk_y - 46, cx + 4, desk_y - 47], fill=PAL["black"])
    # Bras tendu & main tenant la photo Polaroid
    d.polygon([(cx + 16, desk_y - 34), (cx + 28, desk_y - 18), (cx + 22, desk_y - 12), (cx + 12, desk_y - 24)], fill=PAL["blue"], outline=PAL["white"])
    d.ellipse([cx + 18, desk_y - 18, cx + 26, desk_y - 11], fill=PAL["orange"])
    d.rectangle([cx + 20, desk_y - 26, cx + 36, desk_y - 6], fill=PAL["white"], outline=PAL["black"])
    d.rectangle([cx + 22, desk_y - 23, cx + 34, desk_y - 13], fill=PAL["purple"])


def _draw_michu(d: ImageDraw.ImageDraw, cx: int, counter_y: int) -> None:
    """Mme Michu bien detaillee derriere son guichet (R=4)."""
    # Cardigan violet + col blanc + broche
    d.polygon([(cx - 24, counter_y - 34), (cx + 24, counter_y - 34), (cx + 27, counter_y), (cx - 27, counter_y)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx - 9, counter_y - 34), (cx + 9, counter_y - 34), (cx, counter_y - 15)], fill=PAL["white"])
    d.ellipse([cx - 2, counter_y - 21, cx + 2, counter_y - 17], fill=PAL["orange"])
    # Visage bienveillant + lunettes rondes + chignon blanc
    d.rectangle([cx - 5, counter_y - 39, cx + 5, counter_y - 34], fill=PAL["orange"])
    d.ellipse([cx - 11, counter_y - 63, cx + 11, counter_y - 38], fill=PAL["orange"], outline=PAL["white"])
    d.ellipse([cx - 9, counter_y - 72, cx + 9, counter_y - 59], fill=PAL["white"], outline=PAL["black"])
    d.rectangle([cx - 12, counter_y - 61, cx - 8, counter_y - 52], fill=PAL["white"])
    d.rectangle([cx + 8, counter_y - 61, cx + 12, counter_y - 52], fill=PAL["white"])
    d.rectangle([cx - 8, counter_y - 55, cx - 2, counter_y - 49], outline=PAL["white"])
    d.rectangle([cx + 2, counter_y - 55, cx + 8, counter_y - 49], outline=PAL["white"])
    d.line([cx - 2, counter_y - 52, cx + 2, counter_y - 52], fill=PAL["white"])
    d.point((cx - 5, counter_y - 52), fill=PAL["black"])
    d.point((cx + 5, counter_y - 52), fill=PAL["black"])
    d.line([cx - 4, counter_y - 44, cx + 4, counter_y - 44], fill=PAL["black"])


def _draw_gerard(d: ImageDraw.ImageDraw, cx: int, desk_y: int) -> None:
    """Dessine Monsieur Gerard derriere son bureau (lunettes, costume, stylo rouge)."""
    d.polygon([(cx - 22, desk_y - 34), (cx + 22, desk_y - 34), (cx + 24, desk_y), (cx - 24, desk_y)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx - 6, desk_y - 34), (cx + 6, desk_y - 34), (cx, desk_y - 12)], fill=PAL["white"])
    d.line([cx, desk_y - 32, cx, desk_y - 14], fill=PAL["orange"])
    d.polygon([(cx - 22, desk_y - 30), (cx - 32, desk_y - 8), (cx - 14, desk_y - 4), (cx - 12, desk_y - 10)], fill=PAL["purple"], outline=PAL["white"])
    d.line([cx - 15, desk_y - 6, cx - 24, desk_y + 2], fill=PAL["orange"])
    d.rectangle([cx - 4, desk_y - 39, cx + 4, desk_y - 34], fill=PAL["orange"])
    d.polygon([(cx - 10, desk_y - 61), (cx + 10, desk_y - 61), (cx + 10, desk_y - 43), (cx + 5, desk_y - 38), (cx - 5, desk_y - 38), (cx - 10, desk_y - 43)], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([cx - 12, desk_y - 59, cx - 9, desk_y - 48], fill=PAL["white"])
    d.rectangle([cx + 9, desk_y - 59, cx + 12, desk_y - 48], fill=PAL["white"])
    d.line([cx - 8, desk_y - 56, cx - 2, desk_y - 54], fill=PAL["black"])
    d.line([cx + 2, desk_y - 54, cx + 8, desk_y - 56], fill=PAL["black"])
    d.rectangle([cx - 8, desk_y - 52, cx - 1, desk_y - 46], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([cx + 1, desk_y - 52, cx + 8, desk_y - 46], fill=PAL["black"], outline=PAL["white"])
    d.line([cx - 1, desk_y - 49, cx + 1, desk_y - 49], fill=PAL["white"])
    d.rectangle([cx - 4, desk_y - 43, cx + 4, desk_y - 40], fill=PAL["black"])


def _draw_obj_coin(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Piece de 5 Francs brillante et bien visible au sol (14x14)."""
    d.ellipse([x + 1, y + 2, x + 12, y + 12], fill=PAL["orange"], outline=PAL["white"])
    d.ellipse([x + 3, y + 4, x + 10, y + 10], fill=PAL["white"])
    d.ellipse([x + 5, y + 5, x + 8, y + 8], fill=PAL["blue"])
    d.point((x + 2, y + 1), fill=PAL["white"])
    d.point((x + 11, y + 1), fill=PAL["white"])


def _draw_lucas_mini(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Miniature de Lucas sous le preau (vue plongeante, 16px)."""
    d.rectangle([x + 5, y + 1, x + 9, y + 4], fill=PAL["black"])
    d.rectangle([x + 5, y + 3, x + 9, y + 6], fill=PAL["orange"])
    d.rectangle([x + 4, y + 6, x + 10, y + 12], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([x + 4, y + 12, x + 6, y + 17], fill=PAL["blue"])
    d.rectangle([x + 8, y + 12, x + 10, y + 17], fill=PAL["blue"])
    d.rectangle([x + 3, y + 17, x + 6, y + 18], fill=PAL["white"])
    d.rectangle([x + 8, y + 17, x + 11, y + 18], fill=PAL["white"])


def _draw_klaus_mini(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Miniature de Gros Klaus vu depuis le 1er etage (21x20)."""
    d.rectangle([x + 6, y + 1, x + 14, y + 4], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([x + 7, y + 4, x + 13, y + 7], fill=PAL["orange"])
    d.rectangle([x + 3, y + 7, x + 17, y + 14], fill=PAL["purple"], outline=PAL["white"])
    d.line([x + 10, y + 7, x + 10, y + 13], fill=PAL["orange"])
    d.rectangle([x + 5, y + 14, x + 9, y + 18], fill=PAL["blue"])
    d.rectangle([x + 11, y + 14, x + 15, y + 18], fill=PAL["blue"])
    d.line([x + 17, y + 9, x + 19, y + 17], fill=PAL["white"])


def _draw_casier_ouvert(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Porte ouverte du Casier 14 + cavite sombre (28x24)."""
    d.rectangle([x, y, x + 23, y + 23], fill=PAL["black"], outline=PAL["white"])
    d.line([x + 1, y + 12, x + 22, y + 12], fill=PAL["blue"])
    d.rectangle([x + 23, y + 1, x + 27, y + 22], fill=PAL["orange"], outline=PAL["white"])


def _draw_obj_calc(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Calculatrice de poche (14x12)."""
    d.rectangle([x + 2, y + 1, x + 11, y + 10], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([x + 4, y + 2, x + 9, y + 4], fill=PAL["green"])
    for ky in (6, 8):
        for kx in (4, 6, 8):
            d.point((x + kx, y + ky), fill=PAL["white"])
    d.point((x + 9, y + 9), fill=PAL["orange"])


def _draw_obj_cigs(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Paquet de cigarettes (14x10)."""
    d.rectangle([x + 4, y + 1, x + 5, y + 3], fill=PAL["white"])
    d.rectangle([x + 7, y + 1, x + 8, y + 3], fill=PAL["white"])
    d.rectangle([x + 2, y + 4, x + 11, y + 9], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([x + 3, y + 4, x + 10, y + 6], fill=PAL["white"])


def _draw_obj_blouse(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Blouse blanche bien dessinee sur cintre (28x28)."""
    d.line([x + 10, y + 3, x + 14, y + 1], fill=PAL["orange"])
    d.line([x + 14, y + 1, x + 18, y + 3], fill=PAL["orange"])
    d.polygon([
        (x + 8, y + 4), (x + 20, y + 4), (x + 25, y + 14), (x + 22, y + 16),
        (x + 19, y + 10), (x + 21, y + 26), (x + 7, y + 26), (x + 9, y + 10),
        (x + 6, y + 16), (x + 3, y + 14),
    ], fill=PAL["white"], outline=PAL["blue"])
    d.line([x + 14, y + 6, x + 14, y + 25], fill=PAL["black"])
    d.rectangle([x + 9, y + 15, x + 12, y + 19], outline=PAL["blue"])
    d.rectangle([x + 16, y + 15, x + 19, y + 19], outline=PAL["blue"])


def _draw_lucas_72(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Grand sprite detaille de Lucas (42x72) avec proportions realistes."""
    cx = x + 21
    fy = y + 71
    # Jean & baskets blanches
    d.polygon([(cx - 9, fy - 25), (cx - 2, fy - 25), (cx - 4, fy - 4), (cx - 10, fy - 4)], fill=PAL["blue"], outline=PAL["white"])
    d.polygon([(cx + 2, fy - 25), (cx + 9, fy - 25), (cx + 10, fy - 4), (cx + 4, fy - 4)], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx - 12, fy - 4, cx - 3, fy], fill=PAL["white"])
    d.rectangle([cx + 3, fy - 4, cx + 12, fy], fill=PAL["white"])
    # Blouson de lyceen + fermeture + bras & mains
    d.polygon([(cx - 12, fy - 50), (cx + 12, fy - 50), (cx + 10, fy - 25), (cx - 10, fy - 25)], fill=PAL["purple"], outline=PAL["white"])
    d.line([cx, fy - 48, cx, fy - 25], fill=PAL["white"])
    d.polygon([(cx - 12, fy - 48), (cx - 18, fy - 30), (cx - 14, fy - 29), (cx - 10, fy - 42)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx + 12, fy - 48), (cx + 18, fy - 30), (cx + 14, fy - 29), (cx + 10, fy - 42)], fill=PAL["purple"], outline=PAL["white"])
    d.ellipse([cx - 18, fy - 31, cx - 14, fy - 26], fill=PAL["orange"])
    d.ellipse([cx + 14, fy - 31, cx + 18, fy - 26], fill=PAL["orange"])
    # Visage expressif + cheveux
    # Cheveux noirs naturels + yeux nets
    d.rectangle([cx - 3, fy - 54, cx + 3, fy - 50], fill=PAL["orange"])
    d.polygon([(cx - 7, fy - 66), (cx + 7, fy - 66), (cx + 7, fy - 56), (cx + 3, fy - 52), (cx - 3, fy - 52), (cx - 7, fy - 56)], fill=PAL["orange"], outline=PAL["white"])
    d.polygon([(cx - 8, fy - 64), (cx + 8, fy - 64), (cx + 7, fy - 71), (cx - 2, fy - 71), (cx - 8, fy - 68)], fill=PAL["black"])
    d.line([cx - 4, fy - 68, cx + 4, fy - 68], fill=PAL["blue"])  # reflet meche
    d.point((cx - 3, fy - 61), fill=PAL["white"])
    d.point((cx + 3, fy - 61), fill=PAL["white"])
    d.line([cx - 3, fy - 56, cx + 3, fy - 56], fill=PAL["black"])


def _draw_obj_carnet(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Carnet bleu du GAG (14x12)."""
    d.rectangle([x + 2, y + 1, x + 11, y + 10], fill=PAL["blue"], outline=PAL["white"])
    d.line([x + 4, y + 2, x + 4, y + 9], fill=PAL["orange"])
    d.line([x + 6, y + 4, x + 9, y + 4], fill=PAL["white"])
    d.line([x + 6, y + 7, x + 9, y + 7], fill=PAL["white"])


def _draw_obj_petard(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Gros petard rouge avec meche (14x10)."""
    d.rectangle([x + 2, y + 4, x + 10, y + 8], fill=PAL["orange"], outline=PAL["white"])
    d.line([x + 10, y + 5, x + 12, y + 2], fill=PAL["white"])
    d.point((x + 12, y + 1), fill=PAL["green"])


def _draw_klaus_76(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Grand sprite massif de Gros Klaus (49x76) barrant le sas du labo."""
    cx = x + 24
    fy = y + 75
    d.rectangle([cx - 11, fy - 24, cx - 2, fy - 4], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx + 2, fy - 24, cx + 11, fy - 4], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx - 13, fy - 4, cx - 3, fy], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([cx + 3, fy - 4, cx + 13, fy], fill=PAL["black"], outline=PAL["white"])
    d.polygon([(cx - 17, fy - 52), (cx + 17, fy - 52), (cx + 14, fy - 24), (cx - 14, fy - 24)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx - 5, fy - 52), (cx + 5, fy - 52), (cx, fy - 36)], fill=PAL["white"])
    d.line([cx, fy - 50, cx, fy - 36], fill=PAL["orange"])
    d.rectangle([cx - 14, fy - 28, cx + 14, fy - 25], fill=PAL["black"], outline=PAL["white"])
    # Bras + baton de pion
    d.polygon([(cx - 17, fy - 50), (cx - 22, fy - 32), (cx - 18, fy - 30), (cx - 14, fy - 44)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx + 17, fy - 50), (cx + 22, fy - 33), (cx + 18, fy - 31), (cx + 14, fy - 44)], fill=PAL["purple"], outline=PAL["white"])
    d.ellipse([cx - 23, fy - 33, cx - 18, fy - 28], fill=PAL["orange"])
    d.ellipse([cx + 18, fy - 34, cx + 23, fy - 29], fill=PAL["orange"])
    d.line([cx + 21, fy - 29, cx + 23, fy - 14], fill=PAL["white"])
    # Tete severement froncee + moustache + casquette
    d.rectangle([cx - 4, fy - 56, cx + 4, fy - 52], fill=PAL["orange"])
    d.polygon([(cx - 9, fy - 69), (cx + 9, fy - 69), (cx + 9, fy - 58), (cx + 5, fy - 54), (cx - 5, fy - 54), (cx - 9, fy - 58)], fill=PAL["orange"], outline=PAL["white"])
    d.line([cx - 7, fy - 65, cx - 2, fy - 63], fill=PAL["black"])
    d.line([cx + 2, fy - 63, cx + 7, fy - 65], fill=PAL["black"])
    d.point((cx - 4, fy - 61), fill=PAL["white"])
    d.point((cx + 4, fy - 61), fill=PAL["white"])
    d.rectangle([cx - 4, fy - 58, cx + 4, fy - 56], fill=PAL["black"])
    d.polygon([(cx - 11, fy - 69), (cx + 11, fy - 69), (cx + 9, fy - 75), (cx - 9, fy - 75)], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([cx - 11, fy - 70, cx + 12, fy - 68], fill=PAL["black"], outline=PAL["white"])


def _draw_armoire_ouverte(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Interieur de l'armoire blindee deverrouillee (28x24)."""
    d.rectangle([x, y, x + 23, y + 23], fill=PAL["black"], outline=PAL["white"])
    d.line([x + 1, y + 20, x + 22, y + 20], fill=PAL["green"])
    d.rectangle([x + 24, y + 1, x + 27, y + 22], fill=PAL["blue"], outline=PAL["white"])


def _draw_obj_poison(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Fiole de poison avec bouchon et liquide vert (14x14)."""
    d.rectangle([x + 5, y + 1, x + 8, y + 3], fill=PAL["orange"])
    d.rectangle([x + 5, y + 4, x + 8, y + 6], fill=PAL["white"])
    d.polygon([(x + 5, y + 6), (x + 8, y + 6), (x + 12, y + 13), (x + 1, y + 13)], fill=PAL["green"], outline=PAL["white"])
    d.line([x + 5, y + 9, x + 8, y + 11], fill=PAL["white"])
    d.line([x + 8, y + 9, x + 5, y + 11], fill=PAL["white"])


def generate_scenes() -> tuple[dict[str, bytes], list[dict]]:
    """Genere GAG.PIC + ROOM1..ROOM10 (280x160 HGR) et les 12 sprites dynamiques."""
    scenes = {}
    sprite_specs = [None] * 12

    def capture_sprite(idx: int, clean_img: Image.Image, draw_fn, x_byte: int, y0: int, w_bytes: int, h_rows: int, no_bg: bool = False):
        clean_hgr = image_to_hgr_bytes(clean_img)
        bg = b"" if no_bg else extract_hgr_patch(clean_hgr, x_byte, y0, w_bytes, h_rows)
        fg_img = clean_img.copy()
        fg_d = ImageDraw.Draw(fg_img)
        draw_fn(fg_d, x_byte * 7, y0)
        fg_hgr = image_to_hgr_bytes(fg_img)
        fg = extract_hgr_patch(fg_hgr, x_byte, y0, w_bytes, h_rows)
        sprite_specs[idx] = {
            "x_home": x_byte, "y_home": y0,
            "x_alt": 0, "y_alt": 0,
            "w_bytes": w_bytes, "h_rows": h_rows,
            "fg": fg, "bg": bg,
        }

    # 0. GAG.PIC - Ecran titre plein ecran 280x192
    img, d = make_canvas()
    d.rectangle([2, 2, 277, 189], outline=PAL["white"])
    d.rectangle([8, 8, 271, 183], outline=PAL["orange"])
    d.rectangle([16, 14, 263, 34], fill=PAL["blue"], outline=PAL["white"])
    draw_centered_text(d, 20, "G.A.G. - GANG ANTI-GERARD", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    letters = {
        "G": ["01110", "10000", "10111", "10001", "01110"],
        "A": ["01110", "10001", "11111", "10001", "10001"],
    }
    colors = [PAL["purple"], PAL["orange"], PAL["green"]]
    shadows = [PAL["green"], PAL["blue"], PAL["purple"]]
    for idx, ch in enumerate("GAG"):
        ox = 64 + idx * 56
        oy = 44
        pat = letters[ch]
        for r_i, row in enumerate(pat):
            for c_i, bit in enumerate(row):
                if bit == "1":
                    d.rectangle([ox + c_i * 8 + 2, oy + r_i * 8 + 2, ox + c_i * 8 + 8, oy + r_i * 8 + 8], fill=shadows[idx])
                    d.rectangle([ox + c_i * 8, oy + r_i * 8, ox + c_i * 8 + 6, oy + r_i * 8 + 6], fill=colors[idx])
    d.line([24, 96, 255, 96], fill=PAL["white"])
    draw_centered_text(d, 106, "COLLEGE ST-JOSEPH DE REIMS", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_centered_text(d, 124, "MISSION : FAIRE LA PEAU A GERARD !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    # Laisser y=152..155 noir pour le chenillard musical Popcorn de MUSIC.BIN
    d.rectangle([42, 161, 237, 179], fill=PAL["purple"], outline=PAL["white"])
    draw_centered_text(d, 166, "APPUYEZ SUR UNE TOUCHE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["GAG.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 1. ROOM1.PIC - Equipe Six (sans spoiler GAG:42; piece 5F en sprite 1)
    img, d = make_canvas()
    draw_scene_frame(d, "1: EQUIPE SIX", "blue")
    draw_brick_wall(d, [4, 18, 275, 114], PAL["black"], PAL["blue"])
    draw_tiled_floor(d, 4, 114, 275, 156, PAL["black"], PAL["purple"])
    d.rectangle([10, 32, 54, 92], fill=PAL["blue"], outline=PAL["white"])
    d.line([32, 32, 32, 92], fill=PAL["white"])
    d.line([10, 62, 54, 62], fill=PAL["white"])
    draw_hgr_text(d, 10, 21, "FENETRE(O)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([72, 26, 170, 72], fill=PAL["green"], outline=PAL["white"])
    draw_hgr_text(d, 80, 34, "EQUIPE SIX", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 80, 50, "PERM -> (N)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([182, 34, 214, 114], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 176, 22, "PERM(N)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([228, 36, 268, 134], fill=PAL["orange"], outline=PAL["white"])
    d.ellipse([232, 82, 237, 87], fill=PAL["white"])
    draw_hgr_text(d, 222, 22, "COUL.(E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    for px in (46, 126):
        d.rectangle([px, 98, px + 58, 110], fill=PAL["orange"], outline=PAL["white"])
        d.line([px + 6, 110, px + 6, 138], fill=PAL["white"])
        d.line([px + 52, 110, px + 52, 138], fill=PAL["white"])
    capture_sprite(0, img, _draw_obj_coin, x_byte=22, y0=120, w_bytes=2, h_rows=14)
    scenes["ROOM1.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 2. ROOM2.PIC - Vraie vue plongeante depuis la fenetre du 1er etage (Lucas deja visible sous le preau)
    img, d = make_canvas()
    draw_scene_frame(d, "2: FENETRE (1ER ETAGE)", "green")
    d.rectangle([28, 18, 251, 44], fill=PAL["blue"])
    d.ellipse([212, 22, 234, 40], fill=PAL["orange"], outline=PAL["white"])
    draw_tiled_floor(d, 28, 44, 251, 134, PAL["black"], PAL["green"])
    d.polygon([(30, 40), (118, 40), (108, 72), (30, 72)], fill=PAL["orange"], outline=PAL["white"])
    draw_hgr_text(d, 44, 52, "PREAU", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([168, 46, 238, 86], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([186, 62, 212, 86], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 172, 48, "LABO BAS", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_brick_wall(d, [4, 18, 27, 134], PAL["orange"], PAL["black"])
    draw_brick_wall(d, [252, 18, 275, 134], PAL["orange"], PAL["black"])
    d.rectangle([26, 18, 253, 134], outline=PAL["white"])
    d.rectangle([4, 134, 275, 156], fill=PAL["orange"], outline=PAL["white"])
    d.line([4, 140, 275, 140], fill=PAL["white"])
    draw_centered_text(d, 144, "VUE PLONGEANTE SUR LA COUR", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    # Lucas visible en contrebas des le debut pres du preau; Klaus_mini en sprite 2
    _draw_lucas_mini(d, 63, 86)
    capture_sprite(1, img, _draw_klaus_mini, x_byte=25, y0=90, w_bytes=3, h_rows=20)
    scenes["ROOM2.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 3. ROOM3.PIC - Couloir 1ere Division (Casier 14, Panneau, Escalier, Loge)
    img, d = make_canvas()
    draw_scene_frame(d, "3: COULOIR 1ERE DIV", "purple")
    draw_brick_wall(d, [4, 18, 275, 118], PAL["black"], PAL["purple"])
    draw_tiled_floor(d, 4, 118, 275, 156, PAL["black"], PAL["blue"])
    for idx, x0 in enumerate((12, 34, 56)):
        col = PAL["blue"] if idx < 2 else PAL["purple"]
        d.rectangle([x0, 44, x0 + 21, 120], fill=col, outline=PAL["white"])
        d.line([x0 + 4, 50, x0 + 17, 50], fill=PAL["white"])
        d.point((x0 + 18, 82), fill=PAL["orange"])
    draw_hgr_text(d, 56, 32, "N14", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([94, 34, 144, 72], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([98, 40, 120, 62], fill=PAL["white"])
    d.rectangle([124, 42, 140, 64], fill=PAL["white"])
    draw_hgr_text(d, 96, 22, "PANNEAU", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([152, 42, 206, 118], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([162, 50, 196, 74], fill=PAL["blue"], outline=PAL["white"])
    d.ellipse([198, 86, 203, 91], fill=PAL["white"])
    draw_hgr_text(d, 154, 24, "S.108(N)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([222, 38, 266, 98], fill=PAL["green"], outline=PAL["white"])
    draw_hgr_text(d, 222, 24, "LOGE(E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    for i in range(4):
        d.rectangle([216 + i * 10, 114 + i * 8, 272, 120 + i * 8], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 212, 102, "COUR(S)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(2, img, _draw_casier_ouvert, x_byte=8, y0=56, w_bytes=4, h_rows=24, no_bg=True)
    open_r3 = img.copy()
    _draw_casier_ouvert(ImageDraw.Draw(open_r3), 8 * 7, 56)
    capture_sprite(3, open_r3, _draw_obj_calc, x_byte=8, y0=60, w_bytes=2, h_rows=12)
    capture_sprite(4, open_r3, _draw_obj_cigs, x_byte=10, y0=64, w_bytes=2, h_rows=10)
    scenes["ROOM3.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 4. ROOM4.PIC - Loge de Mme Michu (grand portrait chaleureux + vestiaire)
    img, d = make_canvas()
    draw_scene_frame(d, "4: LOGE MME MICHU", "orange")
    d.line([4, 92, 275, 92], fill=PAL["orange"])
    d.line([4, 118, 275, 118], fill=PAL["white"])
    draw_tiled_floor(d, 4, 118, 275, 156, PAL["black"], PAL["purple"])
    d.rectangle([18, 30, 184, 140], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([30, 38, 172, 110], fill=PAL["black"], outline=PAL["white"])
    _draw_michu(d, 101, 110)
    d.rectangle([24, 108, 178, 116], fill=PAL["white"], outline=PAL["black"])
    # Theiere sur le comptoir
    d.ellipse([146, 98, 162, 108], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 64, 21, "MME MICHU", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.line([204, 54, 264, 54], fill=PAL["white"])
    for hx in (216, 232, 248):
        d.rectangle([hx, 52, hx + 3, 58], fill=PAL["orange"])
    draw_hgr_text(d, 198, 34, "VESTIAIRE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(5, img, _draw_obj_blouse, x_byte=31, y0=62, w_bytes=4, h_rows=28)
    scenes["ROOM4.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 5. ROOM5.PIC - Cour & Preau (grand Lucas proportionne + cartable taille realiste)
    img, d = make_canvas()
    draw_scene_frame(d, "5: COUR & PREAU", "orange")
    d.rectangle([8, 20, 24, 148], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([254, 20, 270, 148], fill=PAL["purple"], outline=PAL["white"])
    draw_brick_wall(d, [30, 32, 196, 130], PAL["blue"], PAL["white"])
    for wx in (44, 82, 156):
        d.rectangle([wx, 44, wx + 20, 78], fill=PAL["black"], outline=PAL["white"])
    draw_tiled_floor(d, 24, 130, 254, 156, PAL["black"], PAL["green"])
    # Cartable taille realiste pose au sol gauche (22x14 px)
    d.rectangle([40, 122, 62, 136], fill=PAL["orange"], outline=PAL["white"])
    d.polygon([(40, 122), (62, 122), (59, 129), (43, 129)], fill=PAL["purple"], outline=PAL["white"])
    d.point((51, 128), fill=PAL["white"])
    draw_hgr_text(d, 28, 108, "CARTABLE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    # Porte Sciences (E)
    d.rectangle([206, 44, 246, 130], fill=PAL["green"], outline=PAL["white"])
    d.rectangle([214, 52, 238, 80], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 196, 26, "SCIENCES(E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(6, img, _draw_lucas_72, x_byte=18, y0=68, w_bytes=6, h_rows=72)
    capture_sprite(7, img, _draw_obj_carnet, x_byte=3, y0=132, w_bytes=2, h_rows=12)
    capture_sprite(8, img, _draw_obj_petard, x_byte=10, y0=133, w_bytes=2, h_rows=10)
    scenes["ROOM5.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 6. ROOM6.PIC - Salle 108 : Classe de M. Gerard + grand Lucas dans l'encadrement de porte
    img, d = make_canvas()
    draw_scene_frame(d, "6: SALLE 108 (GERARD)", "purple")
    d.line([4, 90, 275, 90], fill=PAL["purple"])
    d.line([4, 114, 275, 114], fill=PAL["white"])
    d.rectangle([4, 114, 275, 156], fill=PAL["black"])
    d.line([4, 128, 275, 128], fill=PAL["blue"])
    d.line([4, 144, 275, 144], fill=PAL["blue"])
    d.rectangle([62, 22, 260, 66], fill=PAL["green"], outline=PAL["white"])
    draw_hgr_text(d, 76, 28, "TO BE / WAS / BEEN", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 90, 46, "ZERO POINTE !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    # Porte ouverte a gauche avec Lucas en taille reelle (72px)
    d.rectangle([8, 26, 56, 144], fill=PAL["black"], outline=PAL["white"])
    _draw_lucas_72(d, 11, 70)
    _draw_gerard(d, 152, 114)
    d.rectangle([72, 114, 244, 152], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([88, 104, 118, 114], fill=PAL["white"])
    d.rectangle([198, 96, 218, 113], fill=PAL["white"], outline=PAL["blue"])
    d.line([204, 92, 206, 84], fill=PAL["purple"])
    d.line([212, 92, 214, 84], fill=PAL["purple"])
    draw_hgr_text(d, 190, 124, "TASSE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["ROOM6.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 7. ROOM7.PIC - Aile des Sciences (Sas garde par grand Gros Klaus Sp 10)
    img, d = make_canvas()
    draw_scene_frame(d, "7: AILE DES SCIENCES", "blue")
    draw_brick_wall(d, [4, 18, 275, 116], PAL["black"], PAL["blue"])
    draw_tiled_floor(d, 4, 116, 275, 156, PAL["black"], PAL["green"])
    d.rectangle([22, 42, 74, 82], fill=PAL["white"], outline=PAL["orange"])
    draw_hgr_text(d, 28, 50, "LABO:", fill=PAL["black"], scale_x=1, bg=PAL["white"])
    draw_hgr_text(d, 26, 62, "BLOUSE", fill=PAL["black"], scale_x=1, bg=PAL["white"])
    d.rectangle([96, 32, 184, 116], fill=PAL["green"], outline=PAL["white"])
    d.rectangle([106, 40, 136, 76], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([144, 40, 174, 76], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 108, 20, "LABO (E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([216, 76, 232, 110], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([221, 68, 227, 76], fill=PAL["white"])
    capture_sprite(9, img, _draw_klaus_76, x_byte=17, y0=46, w_bytes=7, h_rows=76, no_bg=True)
    scenes["ROOM7.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 8. ROOM8.PIC - Labo de Chimie (Armoire blindee fermee -> Sp 11 ouverte + Sp 12 fiole)
    img, d = make_canvas()
    draw_scene_frame(d, "8: LABO DE CHIMIE", "green")
    draw_brick_wall(d, [4, 18, 275, 110], PAL["black"], PAL["blue"])
    d.rectangle([18, 36, 110, 90], fill=PAL["blue"], outline=PAL["white"])
    d.line([18, 63, 110, 63], fill=PAL["white"])
    for fx in (28, 52, 76, 94):
        d.rectangle([fx, 48, fx + 8, 62], fill=PAL["purple"], outline=PAL["white"])
    draw_hgr_text(d, 34, 94, "REACTIFS", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([176, 44, 246, 98], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([182, 56, 209, 79], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([218, 56, 238, 76], fill=PAL["black"], outline=PAL["white"])
    draw_hgr_text(d, 174, 30, "COFFRE CODE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([14, 110, 265, 152], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([120, 98, 128, 110], fill=PAL["white"])
    d.polygon([(121, 98), (127, 98), (124, 86)], fill=PAL["blue"])
    d.polygon([(142, 110), (166, 110), (158, 86), (150, 86)], fill=PAL["green"], outline=PAL["white"])
    capture_sprite(10, img, _draw_armoire_ouverte, x_byte=26, y0=56, w_bytes=4, h_rows=24, no_bg=True)
    open_r8 = img.copy()
    _draw_armoire_ouverte(ImageDraw.Draw(open_r8), 26 * 7, 56)
    capture_sprite(11, open_r8, _draw_obj_poison, x_byte=27, y0=64, w_bytes=2, h_rows=14)
    scenes["ROOM8.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 9. ROOM9.PIC - Salle de Permanence (Francis Perrin agrandi a son bureau)
    img, d = make_canvas()
    draw_scene_frame(d, "9: PERMANENCE (FRANCIS)", "blue")
    draw_brick_wall(d, [4, 18, 275, 114], PAL["black"], PAL["blue"])
    draw_tiled_floor(d, 4, 114, 275, 156, PAL["black"], PAL["purple"])
    d.rectangle([18, 28, 76, 86], fill=PAL["blue"], outline=PAL["white"])
    d.line([47, 28, 47, 86], fill=PAL["white"])
    _draw_francis(d, 154, 114)
    d.rectangle([88, 114, 224, 148], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([98, 104, 122, 114], fill=PAL["green"], outline=PAL["white"])
    d.rectangle([100, 98, 120, 104], fill=PAL["white"], outline=PAL["black"])
    draw_hgr_text(d, 118, 24, "FRANCIS (5F)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 206, 136, "SORTIE(S)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["ROOM9.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 10. ROOM10.PIC - Sortie triomphale
    img, d = make_canvas()
    draw_scene_frame(d, "10: VICTOIRE !", "orange")
    d.rectangle([4, 18, 275, 98], fill=PAL["blue"])
    d.ellipse([116, 46, 164, 90], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([4, 99, 275, 154], fill=PAL["green"])
    for x in range(18, 72, 10):
        d.rectangle([x, 36, x + 2, 136], fill=PAL["white"])
    for x in range(208, 262, 10):
        d.rectangle([x, 36, x + 2, 136], fill=PAL["white"])
    draw_centered_text(d, 24, "MISSION ACCOMPLIE !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_centered_text(d, 116, "VIVE LE G.A.G. !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["ROOM10.PIC"] = lz_compress(image_to_hgr_bytes(img))

    return scenes, sprite_specs


HELLO_BAS = """10 PRINT CHR$(4);"RUN GAG"
"""

GAG2022_BAS = """1 LOMEM: 24576 : DIM OB$(20,6),NM$(25),VE$(25),IN$(10)
2 VV = 15:NN = 21
5 GOSUB 11000: TEXT
100 HOME
120 PRINT : PRINT CHR$(4);"BLOAD PICDRAW"
130 HGR2 : HGR
140 TEXT
150 PRINT "    'LE GAG VOUS FAIT CONFIANCE '"
151 PRINT "    ------------------------------"
155 PRINT : PRINT : PRINT
160 PRINT "     C'EST A VOTRE TOUR DE MONTRER AU    GAG VOS TALENTS DE MEURTRIER...": PRINT
180 PRINT "      LE GAG VOUS DEMANDE DE TUER UN    INDIVIDU. POUR CELA IL VOUS FAUT TROUVER SEUL L'ARME, LE NOM DE L'INDIVIDU ET   LE LIEU OU IL SE TROUVE."
200 PRINT "       LE GAG NE PEUT PAS VOUS AIDER,  D'AUTRES DOIVENT MOURIR DANS LES PLUS   BREFS DELAIS..."
210 PRINT "       VOUS NE SAVEZ QU'UNE CHOSE :     CETTE PERSONNE FREQUENTE SOUVENT LE     COLLEGE ST-JOSEPH DE REIMS."
220 PRINT "      COMME VOUS LE SAVEZ, LE GAG EST   GENTIL, C'EST POURQUOI IL VOUS TELEPORTE DIRECTEMENT DANS CE COLLEGE...            REMERCIEZ-LE DE CETTE GRACE !"
230 PRINT : HTAB 22: PRINT "GOOD LUCK...";: GET A$
300 HOME
310 PRINT "========================================"
320 VTAB 2: PRINT "  OBJETS APPARENTS:"
330 PRINT : PRINT "========================================"
400 POKE 34,5
500 REM
501 HOME
520 R = 1: GOSUB 14400: GOSUB 10000
525 GET F$: POKE 49233,0
530 GOSUB 13000: VTAB 6
540 PRINT "    VOUS VOUS TROUVEZ DANS L'EQUIPE SIX,DANS L'ETABLISSEMENT DE PREMIERE DIVI-  SION."
550 PRINT "   A VOTRE DROITE, UNE PORTE NON FERMEE A CLE ET A VOTRE GAUCHE, UNE FENETRE    OUVERTE. IL N'Y A PERSONNE DANS CETTE   SALLE."
560 GOSUB 14000: IF FL = 1 THEN FL = 0: GOTO 540
575 IF (V = 6 OR V = 7) AND (N = 0 OR N = 17 OR N = 9) THEN 700
580 IF (V = 0 OR V = 1) AND (N = 2 OR N = 3) THEN PRINT "   IL Y A DES NOMS ECRITS SUR LES TABLES": GOTO 560
585 IF (V = 4 OR V = 5 OR V = 1 OR V = 0) AND (N = 6 OR N = 7) THEN PRINT "      FRANCIS PERRIN      BENOIT MASEK": PRINT "JEROME DE SEZE     PATRICE AVOINE": GOTO 560
590 IF (V = 2 OR V = 3 OR V = 8 OR V = 9) AND (N = 8 OR N = 9 OR N = 4 OR N = 3 OR N = 2 OR N = 1) THEN PRINT : PRINT "CA VA PAS NON ! C'EST TROP LOURD.": GOTO 560
595 IF (V = 6 OR V = 7) AND (N = 16 OR N = 8 OR N = 1) THEN GOTO 1000
600 IF (V = 0 OR V = 1) AND (N = 0 OR N = 8 OR N = 9 OR N = 1) THEN PRINT : PRINT "CETTE CHOSE EST TOUT A FAIT NORMALE...": GOTO 560
610 IF (V = 0 OR V = 1) AND (N = 4) THEN PRINT : PRINT "ON PEUT VOIR UNE PHOTO ACCROCHEE AU TA- BLEAU AVEC UNE PHRASE ECRITE DESSOUS.": GOTO 560
620 IF (V = 2 OR V = 3) AND (N = 10) THEN PRINT : PRINT : PRINT : PRINT : PRINT " VOUS VENEZ DE PRENDRE LA PHOTO D'EQUIPEELLE NE VOUS EST PAS DESTINEE.          LE CHEF DE L'EQUIPE VOUS SURPREND...": GET F$: GOTO 20000
630 IF (V = 4 OR V = 5) AND (N = 11 OR N = 12) THEN PRINT : PRINT "  LA PHRASE DIT :": PRINT : PRINT "   'PHOTO D'EQUIPE 5 FRANCS.'": PRINT "                              LE CHEF.": GOTO 560
640 IF (V = 1 OR V = 0) AND (N = 13 OR N = 14) THEN PRINT : PRINT "  LE MUR EST ABIME PAR UN GRAFFITI...": GOTO 560
650 IF (V = 4 OR V = 5) AND (N = 15) THEN PRINT : PRINT "  EH ! VOUS ETES CURIEUX !!!": GOTO 560
660 IF (V >= 10 AND V <= 13) AND (N = 15) THEN PRINT : PRINT : PRINT : PRINT "   PENDANT QUE VOUS FAITES VOTRE BONNE  ACTION, GROS KLAUS VOUS OBSERVE A LA FE-NETRE SUR LA POINTE DES PIEDS...": GET F$: GOTO 20000
699 GOSUB 9999: GOTO 560
700 REM
701 HOME
702 R = 3: GOSUB 14400: GOSUB 10000: GET F$: POKE 49233,0: GOSUB 13000
704 VTAB 6
710 PRINT "   VOUS VOUS TROUVEZ DEVANT LA PORTE DE"
711 PRINT "   SORTIE. MAIS ELLE EST FERMEE."
720 GOSUB 14000: IF FL = 1 THEN FL = 0: GOTO 710
730 IF (V = 6 OR V = 7) AND (N = 20 OR N = 21 OR N = 17) THEN 500
740 IF (V = 14 OR V = 15) AND (N = 0 OR N = 9) THEN GOTO 800
750 GOSUB 9999: GOTO 720
800 REM
801 HOME
802 R = 4: GOSUB 14400: GOSUB 10000: GET F$: POKE 49233,0: GOSUB 13000
804 VTAB 6
810 PRINT "   LA PORTE S'OUVRE EN GRINCANT..."
820 PRINT "   VOUS SORTEZ ENFIN DU COLLEGE"
830 PRINT "   ST-JOSEPH ET SAVOUREZ VOTRE"
835 PRINT "   LIBERTE !"
840 PRINT : PRINT "   FELICITATIONS, VOUS AVEZ REUSSI !"
850 PRINT : PRINT "   APPUYEZ SUR UNE TOUCHE POUR REVENIR"
860 PRINT "   AU MENU..."
870 GET F$: TEXT : HOME : PRINT CHR$(4);"RUN HELLO": END
1000 REM
1001 HOME
1002 R = 2: GOSUB 14400: GOSUB 10000: GET F$: POKE 49233,0: GOSUB 13000
1004 VTAB 6
1010 PRINT "   VOUS VOUS TROUVEZ DEVANT LA FENETRE   DE L'EQUIPE SIX. IL FAIT TRES CHAUD     DEHORS, C'EST POURQUOI ELLE EST OUVERTE."
1020 GOSUB 14000: IF FL = 1 THEN FL = 0: GOTO 1010
1030 IF (V = 6 OR V = 7) AND (N = 20 OR N = 21 OR N = 17) THEN 500
1299 GOSUB 9999: GOTO 1020
9999 PRINT : PRINT "JE COMPRENDS, MAIS CA NE MARCHE PAS ICI. ESSAYEZ AUTRE CHOSE...": RETURN
10000 PRINT : PRINT CHR$(4);"BLOAD ROOM";R;".SPC,A$8000"
10010 POKE 36352,0: POKE 36353,128
10020 CALL 36400: RETURN
11000 RESTORE : READ T: FOR I = 1 TO T
11010 READ N: FOR J = 1 TO N
11015 READ G$
11020 OB$(I,J) = G$
11030 NEXT J,I
11040 FOR I = 0 TO VV
11050 READ VE$(I): NEXT
11060 FOR J = 0 TO NN
11070 READ NM$(J): NEXT
11999 RETURN
12000 DATA 1
12010 DATA 1,RIEN
12500 DATA REGARDER,LOOK,PRENDRE,TAKE,LIRE,READ
12505 DATA ALLER,GO,PORTER,CARRY,FAIRE
12510 DATA MAKE,ECRIRE,WRITE
12515 DATA OUVRIR,OPEN
12750 DATA PORTE,FENETRE,CASIERS,TABLES,TABLEAU,NOTE
12755 DATA NOMS,NAMES,WINDOW,DOOR,PHOTO
12760 DATA PHRASE,SENTENCE,WALL,MUR,GRAFFITI
12765 DATA W,E,N,S,EQUIPE
12770 DATA TEAM
13000 REM
13010 VTAB 2: HTAB 21: PRINT "                                        "
13100 VTAB 2: HTAB 21: FOR K = 1 TO 5: IF OB$(R,K) = "" THEN GOTO 13300
13200 PRINT OB$(R,K);" ";
13300 NEXT : HTAB 1
13400 RETURN
14000 PRINT : PRINT ">";
14001 RE$ = "":N = 0:V = 0
14010 GET D$
14015 IF D$ = CHR$(13) THEN GOSUB 14400: GET F$: POKE 49233,0: GOTO 14010
14016 PRINT D$;
14020 INPUT "";RE$:RE$ = D$ + RE$
14060 FOR I = 1 TO LEN(RE$)
14070 IF MID$(RE$,I,1) = " " THEN 14100
14080 NEXT
14100 V$ = LEFT$(RE$,I - 1)
14105 IF LEN(V$) = LEN(RE$) THEN IF V$ = "LOOK" OR V$ = "L" OR V$ = "OBSERVER" OR V$ = "REGARDER" THEN FL = 1: RETURN
14107 IF LEN(V$) = LEN(RE$) THEN IF V$ = "I" OR V$ = "INVENTAIRE" OR V$ = "INVENTORY" THEN GOSUB 14500: GOTO 14000
14108 IF LEN(V$) = LEN(RE$) THEN PRINT : PRINT "VOUS DEVEZ METTRE UN VERBE ET UN NOM.": GOTO 14000
14110 FOR V = 0 TO VV
14120 IF V$ = VE$(V) THEN 14150
14130 NEXT
14140 PRINT : PRINT "JE NE SAIS PAS ";V$: GOTO 14000
14150 N$ = MID$(RE$,I + 1, LEN(RE$) - LEN(V$) - 1)
14160 FOR N = 0 TO NN
14170 IF N$ = NM$(N) THEN RETURN
14175 NEXT
14180 PRINT : PRINT "JE NE COMPRENDS PAS LE NOM: ";N$
14190 GOTO 14000
14400 POKE 49239,0: POKE 49234,0: POKE 49232,0
14410 RETURN
14500 PRINT : PRINT "VOUS AVEZ:": FOR I = 0 TO 9: IF IN$(I) = "" THEN NEXT I: RETURN
14510 PRINT IN$(I): NEXT I: RETURN
20000 TEXT : HOME
20010 PRINT : PRINT : PRINT : PRINT : PRINT : PRINT "      .... VOUS ECHOUEZ DANS VOTRE MIS- SION ET, D'UN RAYON LASER, LE GAG VOUS  TUE SANS PITIE ET NE LAISSE DE VOUS     QU'UNE TRAINEE DE POUSSIERE BIEN VITE   SOUFFLEE PAR LE VENT...": GET F$
20020 VTAB 24: FOR I = 1 TO 20: PRINT : NEXT : PRINT "     VOULEZ-VOUS TENTER VOTRE CHANCE DE NOUVEAU (O/N)";: GET F$
20025 IF F$ = "N" THEN VTAB 24: FOR I = 1 TO 30: PRINT : NEXT : PRINT : INVERSE : HTAB 15: PRINT "CHICKEN !": GOTO 20030
20027 RUN
20030 NORMAL : FOR I = 1 TO 3000: NEXT : HOME : FOR I = 1 TO 23: HTAB 1: VTAB I: PRINT "]": FOR J = 1 TO I * 10: NEXT : HTAB 1: VTAB I: PRINT " ": NEXT : HOME : VTAB 24
"""

GAG2026_BAS = """1 IF PEEK(104) < 64 THEN POKE 103,1 : POKE 104,64 : POKE 16384,0 : PRINT CHR$(4);"RUN GAG"
5 DIM F(16),LOC(8),VN$(90),VC(90),NN$(105),NC(105)
10 PRINT CHR$(4);"BLOAD LZ.BIN,A$0300"
12 PRINT CHR$(4);"BLOAD SPRITE.BIN,A$0800"
14 PRINT CHR$(4);"BLOAD MUSIC.BIN,A$1A00"
15 S$ = "========================================"
18 LOC(1) = 1 : LOC(2) = -3 : LOC(3) = -3 : LOC(4) = -9 : LOC(5) = 4 : LOC(6) = -5 : LOC(7) = -5 : LOC(8) = -8
20 GOSUB 11000
30 TEXT : HOME
40 HGR : POKE 49234,0 : POKE 49232,0 : POKE 49239,0
50 PRINT CHR$(4);"BLOAD GAG.PIC,A$1360" : CALL 768
55 POKE 250,0 : CALL 6656
60 GET A$
70 TEXT : HOME
80 PRINT S$;
85 PRINT "      G.A.G. - GANG ANTI-GERARD"
90 PRINT "   COLLEGE PRIVE ST-JOSEPH DE REIMS"
95 PRINT S$;
100 PRINT
110 PRINT "VOUS ETES UN LYCEEN MISSIONNE PAR LE"
115 PRINT "G.A.G. (GANG ANTI-GERARD)."
120 PRINT
130 PRINT "CONTRAT : FAIRE LA PEAU A GERARD,"
135 PRINT "CETTE ORDURE DE PROF D'ANGLAIS !"
140 PRINT
150 PRINT "POUR REUSSIR, VOUS DEVEZ :"
155 PRINT " 1. ENQUETER POUR TROUVER LES INDICES."
165 PRINT " 2. RALLIER LUCAS POUR PIEGER KLAUS."
175 PRINT " 3. ACCEDER AU LABO ET EMPOISONNER"
180 PRINT "    CE FUMIER DE GERARD !"
185 PRINT
190 PRINT "ASTUCE : [RETURN] BASCULE VUE/TEXTE !"
195 PRINT : HTAB 10 : PRINT "APPUYEZ SUR UNE TOUCHE..."; : GET A$
200 TEXT : HOME : R = 1 : LR = 0 : TX = 0
220 IF R <> LR THEN TX = 0 : GOSUB 10000 : LR = R : GOSUB 230
225 GOTO 240
230 ON R GOSUB 2000,3000,4000,5000,5500,6000,7000,7500,8000,8500 : RETURN
240 GOSUB 14000
250 IF V = 12 THEN GOSUB 15000 : GOTO 240
260 IF V = 13 THEN GOSUB 14500 : GOTO 240
265 IF V = 14 THEN GOSUB 16000 : GOTO 240
270 IF V = 15 THEN GOSUB 16500 : GOTO 220
280 IF FL = 1 THEN FL = 0 : GOSUB 230 : GOTO 240
282 IK = 0 : GOSUB 10800 : IF IK = 1 THEN IK = 0 : GOTO 295
284 IF V = 2 THEN GOSUB 10600 : IF PK = 1 THEN PK = 0 : GOTO 295
290 ON R GOSUB 2100,3100,4100,5100,5600,6100,7100,7600,8100,8600
295 IF R = LR THEN GOSUB 13000
300 GOTO 220

2000 PRINT S$; : PRINT "  EQUIPE SIX (1ERE DIVISION)" : PRINT S$;
2030 PRINT "PUPITRES GRAVES ET AFFICHE AU TABLEAU."
2040 PRINT "SORTIES : PERM (N), FENETRE (O), COUR/"
2045 PRINT "COULOIR (E)."
2055 RETURN
2100 IF V = 4 AND (N = 25 OR N = 2) THEN R = 2 : RETURN
2110 IF V = 4 AND (N = 24 OR N = 1 OR N = 29) THEN R = 3 : RETURN
2115 IF V = 4 AND (N = 22 OR N = 30) THEN R = 9 : RETURN
2120 IF V = 1 AND (N = 3 OR N = 36) THEN GOSUB 2250 : RETURN
2130 IF (V = 1 OR V = 3) AND N = 5 THEN PRINT "MASEK, DE SEZE, AVOINE, PERRIN." : RETURN
2140 IF (V = 1 OR V = 3) AND (N = 4 OR N = 6) THEN PRINT "AFFICHE : 'PHOTO COLLECTOR CHEZ" : PRINT "FRANCIS EN PERMANENCE (N) : 5F !'" : RETURN
2150 IF V = 1 AND N = 10 AND LOC(1) = 1 THEN PRINT "UNE PIECE DE 5F BRILLE SOUS UN PUPITRE." : RETURN
2160 IF V = 2 AND N = 6 THEN PRINT "LA PHOTO EST EN PERMANENCE (N)." : RETURN
2170 IF V = 10 THEN PRINT "NE LAISSEZ AUCUNE TRACE !" : RETURN
2180 IF V = 1 AND (N = 1 OR N = 2) THEN PRINT "FENETRE OUVERTE SUR L'OUEST (O)." : RETURN
2190 GOSUB 9999 : RETURN
2250 IF N = 36 THEN GOTO 2270
2252 F(1) = 1 : PRINT "NOMS : MASEK, DE SEZE, AVOINE, PERRIN."
2255 IF LOC(1) = 1 THEN PRINT "UNE PIECE DE 5F BRILLE AU SOL DESSOUS !"
2260 RETURN
2270 IF LOC(1) = 1 THEN PRINT "UN REFLET BRILLE SOUS UN PUPITRE :" : PRINT "C'EST UNE PIECE DE 5 FRANCS !" : RETURN
2275 PRINT "LE PARQUET EST PROPRE, RIEN D'AUTRE." : RETURN

3000 PRINT S$; : PRINT "  FENETRE 1ER ETAGE (VUE SUR COUR)" : PRINT S$;
3030 PRINT "VOUS DOMINEZ LA COUR EN CONTREBAS !"
3035 IF F(6) = 0 AND F(8) = 0 THEN PRINT "EN BAS, LUCAS EST PRES DU PREAU ET GROS" : PRINT "KLAUS GARDE LE LABO."
3037 IF F(6) = 1 AND F(8) = 0 THEN PRINT "LUCAS VOUS FAIT SIGNE ! KLAUS EST LA."
3039 IF F(8) = 1 THEN PRINT "COUR CALME : KLAUS EST LOIN !"
3045 PRINT "SORTIE : RETOUR SALLE A L'EST (E)."
3050 RETURN
3100 IF V = 4 AND (N = 24 OR N = 26) THEN R = 1 : RETURN
3110 IF V = 1 AND (N = 2 OR N = 27 OR N = 16 OR N = 15) THEN GOSUB 3030 : RETURN
3120 IF V = 18 AND F(6) = 0 THEN PRINT "LUCAS LEVE LA TETE MAIS NE COMPREND" : PRINT "PAS. DESCENDEZ LUI PARLER DANS LA COUR!" : RETURN
3125 IF V = 18 AND F(6) = 1 AND F(8) = 0 THEN PRINT "LUCAS : 'LANCE LE PETARD D'EN HAUT !'" : RETURN
3130 IF (V = 17 OR V = 7) AND (N = 34 OR N = 0) AND LOC(7) = 0 THEN GOTO 3200
3135 IF V = 17 AND N = 34 AND LOC(7) <> 0 THEN PRINT "PAS DE PETARD SUR VOUS !" : RETURN
3140 IF V = 9 THEN PRINT "GROS KLAUS LEVE LES YEUX ET VOUS VOIT !" : GET A$ : GOTO 20000
3150 IF V = 4 AND N = 2 THEN PRINT "SAUTER DU 1ER ? TROP DANGEREUX !" : RETURN
3190 GOSUB 9999 : RETURN
3200 IF F(6) = 0 THEN PRINT "RISQUE SEUL ! PARLEZ A LUCAS EN BAS." : RETURN
3210 F(8) = 1 : LOC(7) = -1 : OI = 2 : OM = 0 : GOSUB 10500 : POKE 250,4 : CALL 6656
3220 PRINT "BOUM ! LUCAS CRIE ET ATTIRE KLAUS" : PRINT "AU PORTAIL ! LE LABO EST DEGAGE !" : RETURN

4000 PRINT S$; : PRINT "  COULOIR DE LA 1ERE DIVISION" : PRINT S$;
4030 PRINT "CASIERS (N14) ET PANNEAU D'AFFICHAGE."
4040 PRINT "SORTIES : O=EQUIPE 6, E=LOGE MICHU," : PRINT "S=COUR, N=SALLE 108."
4048 RETURN
4100 IF V = 4 AND (N = 25 OR N = 26) THEN R = 1 : RETURN
4105 IF V = 4 AND (N = 24 OR N = 31) THEN R = 4 : RETURN
4110 IF V = 4 AND (N = 23 OR N = 27) THEN R = 5 : RETURN
4120 IF (V = 4 OR V = 5) AND (N = 22 OR N = 1) THEN GOTO 4200
4130 IF (V = 1 OR V = 3) AND N = 7 THEN F(11) = 1 : PRINT "AVIS : 'ANGLAIS (GERARD) EN SALLE 108." : PRINT "BLOUSE BLANCHE EXIGEE AU LABO !'" : RETURN
4135 IF V = 1 AND N = 11 AND F(3) = 0 THEN PRINT "CASIER 14 A CODE 3 CHIFFRES (TAPER N)." : RETURN
4140 IF V = 5 AND F(3) = 0 AND NU = 357 THEN F(3) = 1 : LOC(2) = 3 : LOC(3) = 3 : GOSUB 4250 : RETURN
4145 IF V = 5 AND F(3) = 0 AND NU > 0 THEN POKE 250,3 : CALL 6656 : PRINT "FAUX CODE : ";NU;" !" : RETURN
4150 IF V = 5 AND N = 11 AND F(3) = 0 THEN PRINT "TAPEZ LE CODE 3 CHIFFRES DU CASIER 14." : RETURN
4155 IF V = 1 AND N = 11 AND F(3) = 1 THEN PRINT "CASIER 14 OUVERT." : RETURN
4190 GOSUB 9999 : RETURN
4200 IF F(7) = 0 THEN PRINT "SALLE 108 FERMEE ! IL FAUT UN PASSE." : RETURN
4210 R = 6 : PRINT "VOUS ENTREZ EN SALLE 108..." : RETURN
4250 OI = 3 : OM = 1 : GOSUB 10500 : OI = 4 : GOSUB 10500 : OI = 5 : GOSUB 10500
4255 POKE 250,2 : CALL 6656
4260 PRINT "CLIC ! CASIER 14 OUVERT : CALCULATRICE" : PRINT "ET PAQUET DE CIGARETTES !" : RETURN

5000 PRINT S$; : PRINT "  LOGE DE MME MICHU (CONCIERGERIE)" : PRINT S$;
5030 PRINT "MME MICHU SOURIT DERRIERE SON GUICHET."
5035 IF LOC(5) = 4 THEN PRINT "UNE BLOUSE BLANCHE PEND AU VESTIAIRE."
5040 PRINT "SORTIE : COULOIR A L'OUEST (O)."
5045 RETURN
5100 IF V = 4 AND (N = 25 OR N = 29) THEN R = 3 : RETURN
5110 IF (V = 1 OR V = 6) AND N = 31 THEN GOTO 5200
5115 IF V = 5 AND NU = 108 THEN F(5) = 1 : PRINT "MICHU : 'LA 108 ! PRENEZ LA BLOUSE !'" : RETURN
5120 IF (V = 2 OR V = 7) AND N = 32 AND F(5) = 0 THEN PRINT "MICHU : 'DEMANDEZ POLIMENT D'ABORD !'" : RETURN
5125 IF V = 7 AND N = 32 AND F(5) = 1 AND LOC(5) = 4 THEN GOSUB 10600 : RETURN
5190 GOSUB 9999 : RETURN
5200 IF F(5) = 1 THEN PRINT "MICHU : 'PRENEZ LA BLOUSE AU VESTIAIRE'" : RETURN
5210 IF F(11) = 1 THEN F(5) = 1 : PRINT "MICHU : 'POUR LA 108 ? SERVEZ-VOUS DE" : PRINT "CETTE BLOUSE BLANCHE !'" : RETURN
5220 PRINT "MICHU : 'QUELLE EST LA SALLE DE CE" : PRINT "GERARD ?'" : RETURN

5500 PRINT S$; : PRINT "  COUR & PREAU DE ST-JOSEPH" : PRINT S$;
5530 IF F(6) = 0 THEN PRINT "LUCAS VOUS OBSERVE PRES D'UN PILIER."
5532 IF F(6) = 1 THEN PRINT "LUCAS GUETTE SOUS VOTRE FENETRE (O)."
5535 PRINT "UN VIEUX CARTABLE TRAINE PRES DU BANC."
5540 PRINT "SORTIES : COULOIR (N), SCIENCES (E)."
5545 RETURN
5600 IF V = 4 AND (N = 22 OR N = 29) THEN R = 3 : RETURN
5610 IF V = 4 AND (N = 24 OR N = 28 OR N = 1) THEN R = 7 : RETURN
5620 IF (V = 1 OR V = 5) AND N = 13 THEN GOTO 5700
5630 IF V = 1 AND N = 15 AND F(6) = 0 THEN PRINT "LUCAS CHERCHE A FUMER EN CACHETTE." : RETURN
5640 IF V = 6 AND N = 15 AND F(6) = 0 AND LOC(3) <> 0 THEN PRINT "LUCAS : 'TROUVE DES CLOPES D'ABORD !'" : RETURN
5650 IF (V = 7 OR V = 6) AND (N = 14 OR N = 15) AND LOC(3) = 0 AND F(6) = 0 THEN GOTO 5750
5660 IF V = 6 AND N = 15 AND F(6) = 1 THEN PRINT "LUCAS EST SOUS LA FENETRE EN R=2 !" : RETURN
5690 GOSUB 9999 : RETURN
5700 IF F(12) = 0 THEN F(12) = 1 : LOC(6) = 5 : LOC(7) = 5 : OI = 8 : OM = 1 : GOSUB 10500 : OI = 9 : GOSUB 10500 : POKE 250,2 : CALL 6656 : PRINT "DANS LE CARTABLE : CARNET & PETARD !" : RETURN
5710 PRINT "CARTABLE VIDE." : RETURN
5750 F(6) = 1 : F(7) = 1 : LOC(3) = -1 : OI = 7 : OM = 0 : GOSUB 10500 : POKE 250,2 : CALL 6656
5760 PRINT "LUCAS : 'VOICI LE PASSE DE LA 108 !" : PRINT "JE ME POSTE EN BAS SOUS LA FENETRE !'" : RETURN

6000 PRINT S$; : PRINT "  SALLE 108 : CLASSE DE GERARD" : PRINT S$;
6030 PRINT "GERARD RALE. SA TASSE DE THE FUME."
6040 PRINT "LUCAS GUETTE PRES DE LA PORTE (S)."
6045 RETURN
6100 IF V = 4 AND (N = 23 OR N = 29) THEN R = 3 : RETURN
6110 IF V = 1 AND N = 19 THEN PRINT "CE SINISTRE GERARD VOUS SURVEILLE !" : RETURN
6120 IF V = 1 AND N = 20 THEN PRINT "UNE TASSE DE THE BRULANTE." : RETURN
6130 IF (V = 11 OR V = 6) AND (N = 19 OR N = 15) THEN F(16) = 1 : PRINT "LUCAS : 'EH! KLAUS S'EST EVANOUI!'" : PRINT "CE PIGEON DE GERARD SE RETOURNE !" : RETURN
6140 IF (V = 7 OR V = 8) AND (N1 = 18 OR N1 = 20 OR N1 = 19 OR N = 20 OR N = 19) AND LOC(8) = 0 THEN GOTO 6200
6150 IF V = 8 AND N = 19 AND LOC(8) <> 0 THEN PRINT "A MAINS NUES ? GERARD VOUS COLLE !" : GET A$ : GOTO 20000
6160 IF V = 7 AND (N = 20 OR N = 18) AND LOC(8) <> 0 THEN PRINT "VOUS N'AVEZ PAS DE POISON !" : RETURN
6190 GOSUB 9999 : RETURN
6200 IF F(16) = 0 THEN PRINT "IL VOUS REGARDE ! DISTRAYEZ-LE D'ABORD!" : RETURN
6210 PRINT "VOUS VERSEZ LA FIOLE DANS SA TASSE !"
6220 PRINT "GERARD BOIT... ET CLAQUE SUR PLACE !" : GET A$ : R = 10 : RETURN

7000 PRINT S$; : PRINT "  AILE DES SCIENCES (SAS DU LABO)" : PRINT S$;
7030 IF F(8) = 0 THEN PRINT "GROS KLAUS BLOQUE LE LABO (E) !"
7035 IF F(8) = 1 THEN PRINT "LA PORTE DU LABO (E) EST DEGAGEE !"
7040 PRINT "AFFICHE : 'BLOUSE EXIGEE'. O=COUR."
7048 RETURN
7100 IF V = 4 AND (N = 25 OR N = 27) THEN R = 5 : RETURN
7110 IF (V = 4 OR V = 5) AND (N = 24 OR N = 28 OR N = 1) THEN GOTO 7200
7120 IF V = 1 AND N = 7 THEN PRINT "PORT DE LA BLOUSE BLANCHE OBLIGATOIRE." : RETURN
7130 IF (V = 1 OR V = 6) AND N = 16 AND F(8) = 0 THEN PRINT "KLAUS : 'CIRCULE ! ACCES INTERDIT.'" : RETURN
7140 IF V = 8 AND N = 16 AND F(8) = 0 THEN PRINT "GROS KLAUS VOUS ASSOMME !" : GET A$ : GOTO 20000
7190 GOSUB 9999 : RETURN
7200 IF F(8) = 0 THEN PRINT "KLAUS BARRE LE PASSAGE ! ATTIREZ-LE." : RETURN
7210 IF F(13) = 0 THEN PRINT "INTERDIT D'ENTRER SANS BLOUSE BLANCHE !" : RETURN
7220 R = 8 : PRINT "EN BLOUSE, VOUS ENTREZ AU LABO..." : RETURN

7500 PRINT S$; : PRINT "  LABO DE CHIMIE DE ST-JOSEPH" : PRINT S$;
7530 PRINT "PAILLASSE & REACTIFS. A DROITE, UN"
7535 IF F(9) = 0 THEN PRINT "COFFRE BLINDE A DIGICODE 4 CHIFFRES."
7540 IF F(9) = 1 THEN PRINT "COFFRE BLINDE GRAND OUVERT."
7545 PRINT "SORTIE : SAS SCIENCES A L'OUEST (O)."
7550 RETURN
7600 IF V = 4 AND (N = 25 OR N = 28) THEN R = 7 : RETURN
7610 IF V = 1 AND N = 35 THEN PRINT "FLACONS BANALS (H2O, NACL)." : RETURN
7620 IF V = 1 AND N = 17 AND F(9) = 0 THEN PRINT "DIGICODE 4 CHIFFRES (EX: TAPER 1234)." : RETURN
7625 IF V = 1 AND N = 17 AND F(9) = 1 THEN PRINT "COFFRE OUVERT."; : IF LOC(8) = 8 THEN PRINT " FIOLE DE POISON DEDANS !";
7627 IF V = 1 AND N = 17 AND F(9) = 1 THEN PRINT : RETURN
7630 IF V = 5 AND F(9) = 0 AND NU = 4536 THEN F(9) = 1 : LOC(8) = 8 : GOTO 7700
7635 IF V = 5 AND F(9) = 0 AND NU > 0 THEN POKE 250,3 : CALL 6656 : PRINT "BZZT ! ";NU;" EST INCORRECT !" : RETURN
7640 IF V = 5 AND N = 17 AND F(9) = 0 THEN PRINT "TAPEZ LE CODE 4 CHIFFRES." : RETURN
7650 IF V = 2 AND N = 18 AND F(9) = 0 THEN PRINT "ENFERMEE DANS LE COFFRE BLINDE !" : RETURN
7690 GOSUB 9999 : RETURN
7700 OI = 11 : OM = 1 : GOSUB 10500 : OI = 12 : GOSUB 10500 : POKE 250,2 : CALL 6656
7710 PRINT "BIP-BIP ! LE COFFRE S'OUVRE : FIOLE DE" : PRINT "POISON MORTEL A L'INTERIEUR !" : RETURN

8000 PRINT S$; : PRINT "  PERMANENCE (FRANCIS PERRIN)" : PRINT S$;
8030 PRINT "FRANCIS PERRIN TRAFICOTE AU BUREAU."
8040 PRINT "SORTIE : EQUIPE SIX AU SUD (S)."
8045 RETURN
8100 IF V = 4 AND (N = 23 OR N = 26 OR N = 1) THEN R = 1 : RETURN
8110 IF (V = 1 OR V = 6) AND N = 30 AND LOC(4) < 0 THEN PRINT "FRANCIS : 'JE VENDS LA PHOTO SECRETE" : PRINT "POUR 5 FRANCS !'" : RETURN
8115 IF (V = 1 OR V = 6) AND N = 30 AND LOC(4) = 0 THEN PRINT "FRANCIS : 'LIS LE DOS DE LA PHOTO !'" : RETURN
8120 IF (V = 7 OR V = 2) AND (N1 = 6 OR N1 = 10 OR N = 6 OR N = 10 OR N = 30) AND LOC(4) < 0 THEN GOTO 8200
8190 GOSUB 9999 : RETURN
8200 IF LOC(1) <> 0 THEN PRINT "FRANCIS : 'IL TE FAUT 5 FRANCS !'" : RETURN
8210 LOC(1) = -1 : LOC(4) = 0 : F(2) = 1 : POKE 250,2 : CALL 6656
8220 PRINT "VOUS PAYEZ 5F. FRANCIS VOUS DONNE LA" : PRINT "PHOTO DE L'EQUIPE !" : RETURN

8500 POKE 250,5 : CALL 6656 : PRINT S$; : PRINT "     VICTOIRE ! ST-JOSEPH LIBERE !" : PRINT S$;
8525 PRINT "LE G.A.G. ET LUCAS VOUS FELICITENT !"
8530 PRINT "APPUYEZ SUR UNE TOUCHE POUR REJOUER..."
8540 GET A$ : RUN
8600 RETURN

9999 POKE 250,3 : CALL 6656 : PRINT "CELA NE DONNE RIEN ICI. (TAPEZ 'AIDE')" : RETURN

10000 HGR : POKE 49235,0 : POKE 49232,0 : POKE 49239,0
10020 PRINT : PRINT CHR$(4);"BLOAD ROOM";R;".PIC,A$1360"
10025 CALL 768 : OM = 1
10032 IF R = 1 AND LOC(1) = 1 THEN OI = 1 : GOSUB 10500
10034 IF R = 2 THEN IF F(8) = 0 THEN OI = 2 : GOSUB 10500
10035 IF R = 3 AND F(3) = 1 THEN OI = 3 : GOSUB 10500 : IF LOC(2) = 3 THEN OI = 4 : GOSUB 10500
10036 IF R = 3 AND F(3) = 1 AND LOC(3) = 3 THEN OI = 5 : GOSUB 10500
10037 IF R = 4 AND LOC(5) = 4 THEN OI = 6 : GOSUB 10500
10038 IF R = 5 THEN IF F(6) = 0 THEN OI = 7 : GOSUB 10500
10039 IF R = 5 THEN IF LOC(6) = 5 THEN OI = 8 : GOSUB 10500
10040 IF R = 5 THEN IF LOC(7) = 5 THEN OI = 9 : GOSUB 10500
10042 IF R = 7 AND F(8) = 0 THEN OI = 10 : GOSUB 10500
10043 IF R = 8 AND F(9) = 1 THEN OI = 11 : GOSUB 10500 : IF LOC(8) = 8 THEN OI = 12 : GOSUB 10500
10045 POKE 250,1 : CALL 6656 : POKE 34,0 : HOME : VTAB 15 : GOSUB 13000 : RETURN

10500 POKE 250,OI : POKE 251,OM : POKE 252,1 : CALL 2048 : RETURN

10600 PK = 0 : OB = 0 : OI = 0
10610 IF N = 10 THEN OB = 1 : OI = 1
10615 IF N = 12 THEN OB = 2 : OI = 4
10620 IF N = 14 THEN OB = 3 : OI = 5
10625 IF N = 32 THEN OB = 5 : OI = 6
10630 IF N = 33 THEN OB = 6 : OI = 8
10635 IF N = 34 THEN OB = 7 : OI = 9
10640 IF N = 18 THEN OB = 8 : OI = 12
10645 IF OB = 0 THEN RETURN
10650 IF OB = 5 AND R = 4 AND F(5) = 0 THEN PK = 1 : PRINT "MICHU : 'ON DEMANDE POLIMENT !'" : RETURN
10655 IF LOC(OB) <> R THEN RETURN
10660 LOC(OB) = 0 : OM = 0 : GOSUB 10500 : PK = 1
10665 IF OB = 1 THEN PRINT "VOUS PRENEZ LA PIECE DE 5 FRANCS !"
10670 IF OB = 2 THEN PRINT "VOUS PRENEZ LA CALCULATRICE !"
10672 IF OB = 3 THEN PRINT "VOUS PRENEZ LES CIGARETTES !"
10674 IF OB = 5 THEN F(13) = 1 : PRINT "VOUS ENFILEZ LA BLOUSE BLANCHE !"
10676 IF OB = 6 THEN PRINT "VOUS PRENEZ LE CARNET DU G.A.G. !"
10678 IF OB = 7 THEN PRINT "VOUS PRENEZ LE PETARD !"
10680 IF OB = 8 THEN PRINT "VOUS PRENEZ LA FIOLE DE POISON !"
10685 POKE 250,2 : CALL 6656 : RETURN

10800 IF (V = 1 OR V = 3) AND N = 6 AND LOC(4) = 0 THEN F(10) = 1 : PRINT "DOS PHOTO : 'CASIER 14 - CODE 357'." : IK = 1 : RETURN
10820 IF (V = 1 OR V = 3) AND N = 33 AND (LOC(6) = 0 OR (R = 5 AND LOC(6) = 5)) THEN F(14) = 1 : PRINT "CARNET : 'CODE LABO = (SALLE D'ANGLAIS)" : PRINT "X 42 !'" : IK = 1 : RETURN
10830 IF V = 7 AND N = 12 AND LOC(2) = 0 THEN GOTO 10880
10840 IF V = 1 AND N = 21 AND F(7) = 1 THEN PRINT "CLE GRAVEE : 'SALLE 108 - GERARD'." : IK = 1 : RETURN
10850 IF V = 1 AND N = 32 AND F(13) = 1 THEN PRINT "BLOUSE BLANCHE REGLEMENTAIRE." : IK = 1 : RETURN
10860 IF V = 1 AND N = 34 AND LOC(7) = 0 THEN PRINT "PETARD A MECHE POUR DIVERSION." : IK = 1 : RETURN
10865 IF V = 1 AND N = 36 AND R > 1 THEN PRINT "RIEN DE PARTICULIER PAR TERRE." : IK = 1 : RETURN
10870 IF V = 16 THEN PRINT "GARDEZ CELA DANS VOTRE SAC !" : IK = 1 : RETURN
10875 RETURN
10880 IK = 1 : IF F(11) = 0 OR F(14) = 0 THEN PRINT "MANQUE UNE DONNEE (SALLE OU FORMULE)." : RETURN
10885 F(15) = 1 : POKE 250,2 : CALL 6656 : PRINT "BIP ! CALCUL : 108 X 42 = 4536 !" : RETURN

11000 RESTORE : VC = 0
11020 READ W$,C : IF W$ = "END" THEN 11040
11030 VC = VC + 1 : VN$(VC) = W$ : VC(VC) = C : GOTO 11020
11040 NC = 0
11050 READ W$,C : IF W$ = "END" THEN RETURN
11060 NC = NC + 1 : NN$(NC) = W$ : NC(NC) = C : GOTO 11050

12000 DATA REGARDER,1,EXAMINER,1,INSPECTER,1,VOIR,1,OBSERVER,1,CHERCHER,1,FOUILLER,1,LOOK,1
12010 DATA PRENDRE,2,RAMASSER,2,VOLER,2,ATTRAPER,2,ENFILER,2,PORTER,2,TAKE,2,GET,2
12020 DATA LIRE,3,DECHIFFRER,3,CONSULTER,3,READ,3
12030 DATA ALLER,4,ENTRER,4,SORTIR,4,REVENIR,4,RETOUR,4,DESCENDRE,4,MONTER,4,MARCHER,4,GO,4
12040 DATA OUVRIR,5,DEVERROUILLER,5,FORCER,5,TAPER,5,COMPOSER,5,DIRE,5,REPONDRE,5,OPEN,5
12050 DATA PARLER,6,DISCUTER,6,INTERROGER,6,RECRUTER,6,DEMANDER,6,CONVAINCRE,6,SALUER,6,TALK,6
12060 DATA DONNER,7,OFFRIR,7,ACHETER,7,PAYER,7,MONTRER,7,UTILISER,7,VERSER,7,METTRE,7,CALCULER,7,GIVE,7,USE,7
12070 DATA TUER,8,ASSASSINER,8,ELIMINER,8,ATTAQUER,8,FRAPPER,8,EMPOISONNER,8,KILL,8
12080 DATA CRIER,9,HURLER,9,ECRIRE,10,TAGUER,10,DISTRAIRE,11,DETOURNER,11,OCCUPER,11,AIDER,11
12102 DATA POSER,16,DEPOSER,16,LAISSER,16,LANCER,17,JETER,17,ALLUMER,17,BALANCER,17,SIFFLER,18,APPELER,18,END,0

12500 DATA PORTE,1,DOOR,1,FENETRE,2,WINDOW,2,TABLES,3,TABLE,3,PUPITRE,3,PUPITRES,3,BUREAU,3
12510 DATA TABLEAU,4,NOMS,5,NOM,5,PHOTO,6,POLAROID,6,PANNEAU,7,AFFICHE,7,AVIS,7,REGLEMENT,7
12520 DATA MUR,8,GRAFFITI,9,PIECE,10,ARGENT,10,FRANC,10,FRANCS,10,5F,10
12530 DATA CASIER,11,CASIERS,11,CADENAS,11,CALCULATRICE,12,CALCULETTE,12,CARTABLE,13,SAC,13
12540 DATA CIGARETTES,14,CIGARETTE,14,PAQUET,14,CLOPES,14,CLOPE,14
12550 DATA LUCAS,15,CAMARADE,15,ELEVE,15,COPAIN,15,GAG,15,COMPLICE,15
12560 DATA KLAUS,16,PION,16,SURVEILLANT,16,ARMOIRE,17,PLACARD,17,COFFRE,17,DIGICODE,17,CODE,17
12570 DATA POISON,18,FIOLE,18,ACIDE,18,ARME,18,GERARD,19,PROF,19,PROFESSEUR,19,ORDURE,19,FUMIER,19
12580 DATA TASSE,20,THE,20,CAFE,20,CLE,21,PASSE,21,NORD,22,N,22,SUD,23,S,23,EST,24,E,24,OUEST,25,O,25,W,25
12600 DATA SALLE,26,EQUIPE,26,CLASSE,26,COUR,27,PREAU,27,LABO,28,CHIMIE,28,SCIENCES,28,COULOIR,29
12605 DATA FRANCIS,30,PERRIN,30,CHEF,30,PERMANENCE,30,PERM,30
12607 DATA MICHU,31,CONCIERGE,31,LOGE,31,BLOUSE,32,CARNET,33,CAHIER,33,PETARD,34,REACTIFS,35,SOL,36,PARTERRE,36,TERRE,36,END,0

13000 CR = PEEK(37) : CH = PEEK(36) : POKE 34,0
13010 VTAB 1 : HTAB 1 : CALL -868 : PRINT "LIEU : ";
13012 IF R = 1 THEN PRINT "EQUIPE SIX (1ERE DIV.)";
13014 IF R = 2 THEN PRINT "FENETRE (1ER ETAGE)";
13016 IF R = 3 THEN PRINT "COULOIR 1ERE DIVISION";
13018 IF R = 4 THEN PRINT "LOGE DE MME MICHU";
13020 IF R = 5 THEN PRINT "COUR & PREAU ST-JOSEPH";
13022 IF R = 6 THEN PRINT "SALLE 108 (CHEZ GERARD)";
13024 IF R = 7 THEN PRINT "AILE DES SCIENCES";
13025 IF R = 8 THEN PRINT "LABO DE CHIMIE";
13026 IF R = 9 THEN PRINT "PERMANENCE (FRANCIS)";
13027 IF R = 10 THEN PRINT "VICTOIRE !";
13028 PRINT
13030 VTAB 2 : HTAB 1 : CALL -868 : PRINT "SAC  : "; : K = 0
13032 IF LOC(1) = 0 THEN PRINT "5F "; : K = 1
13033 IF LOC(4) = 0 THEN PRINT "PHO "; : K = 1
13034 IF LOC(2) = 0 THEN PRINT "CLC "; : K = 1
13035 IF LOC(3) = 0 THEN PRINT "CIG "; : K = 1
13036 IF F(13) = 1 THEN PRINT "BLO "; : K = 1
13037 IF LOC(6) = 0 THEN PRINT "CAR "; : K = 1
13038 IF LOC(7) = 0 THEN PRINT "PET "; : K = 1
13039 IF F(7) = 1 THEN PRINT "PAS "; : K = 1
13040 IF LOC(8) = 0 THEN PRINT "FIO "; : K = 1
13042 IF K = 0 THEN PRINT "RIEN";
13044 PRINT
13050 VTAB 3 : HTAB 1 : CALL -868 : PRINT "ALLIE: ";
13052 IF F(6) = 1 THEN PRINT "LUCAS (GAG)"; : GOTO 13056
13054 PRINT "AUCUN";
13056 PRINT "   [RET]=VUE/TXT"
13060 VTAB 4 : HTAB 1 : PRINT "---------------------------------------";
13070 POKE 34,4 : VTAB CR + 1 : HTAB CH + 1 : RETURN

14000 V = 0 : N = 0 : N1 = 0 : N2 = 0 : NU = 0 : PRINT ">";
14015 GET D$
14020 IF D$ = CHR$(13) THEN TX = 1 - TX : GOSUB 14022 : GOTO 14015
14021 GOTO 14025
14022 IF TX = 1 THEN POKE 49233,0 : RETURN
14023 POKE 49239,0 : POKE 49235,0 : POKE 49232,0 : RETURN
14025 PRINT D$; : INPUT "";RE$ : RE$ = D$ + RE$
14030 IF RE$ = "" THEN GOTO 14000
14040 T$ = "" : FOR I = 1 TO LEN(RE$) : C = ASC(MID$(RE$,I,1)) : IF C >= 97 AND C <= 122 THEN C = C - 32
14060 T$ = T$ + CHR$(C) : NEXT I : RE$ = T$
14080 IF LEFT$(RE$,1) = " " THEN RE$ = MID$(RE$,2) : IF RE$ <> "" THEN 14080
14085 IF RE$ = "" THEN 14000
14090 IF RE$ = "AIDE" OR RE$ = "HELP" OR RE$ = "?" THEN V = 12 : RETURN
14100 IF RE$ = "I" OR RE$ = "INV" OR RE$ = "INVENTAIRE" THEN V = 13 : RETURN
14105 IF RE$ = "SAUVER" OR RE$ = "SAUVEGARDER" OR RE$ = "SAVE" THEN V = 14 : SV$ = "GAG.SAV" : RETURN
14110 IF RE$ = "CHARGER" OR RE$ = "REPRENDRE" OR RE$ = "LOAD" THEN V = 15 : SV$ = "GAG.SAV" : RETURN
14120 IF RE$ = "L" OR RE$ = "LOOK" OR RE$ = "REGARDER" OR RE$ = "OBSERVER" THEN FL = 1 : RETURN
14130 IF RE$ = "N" OR RE$ = "NORD" THEN V = 4 : N = 22 : RETURN
14140 IF RE$ = "S" OR RE$ = "SUD" THEN V = 4 : N = 23 : RETURN
14150 IF RE$ = "E" OR RE$ = "EST" THEN V = 4 : N = 24 : RETURN
14160 IF RE$ = "O" OR RE$ = "W" OR RE$ = "OUEST" THEN V = 4 : N = 25 : RETURN
14170 IF RE$ = "REVENIR" OR RE$ = "RETOUR" THEN V = 4 : N = 26 : RETURN
14172 IF RE$ = "SIFFLER" THEN V = 18 : N = 15 : RETURN
14174 IF RE$ = "CALCULER" THEN V = 7 : N = 12 : RETURN
14180 P = 0 : FOR I = 1 TO LEN(RE$) : IF MID$(RE$,I,1) = " " THEN P = I : I = LEN(RE$)
14185 NEXT I
14190 IF P = 0 THEN GOSUB 14400 : IF DG = 1 THEN V = 5 : NU = VAL(RE$) : RETURN
14200 IF P <= 1 THEN PRINT "PRECISEZ VERBE + NOM (EX: LIRE PANNEAU)" : GOTO 14000
14210 V$ = LEFT$(RE$,P - 1) : R$ = MID$(RE$,P + 1)
14212 IF V$ = "AIDE" OR V$ = "HELP" OR V$ = "?" THEN V = 12 : RETURN
14214 IF V$ = "I" OR V$ = "INV" OR V$ = "INVENTAIRE" THEN V = 13 : RETURN
14216 IF V$ = "SAUVER" OR V$ = "SAUVEGARDER" OR V$ = "SAVE" THEN V = 14 : GOSUB 14490 : RETURN
14218 IF V$ = "CHARGER" OR V$ = "REPRENDRE" OR V$ = "LOAD" THEN V = 15 : GOSUB 14490 : RETURN
14220 FOR I = 1 TO VC : IF V$ = VN$(I) THEN V = VC(I) : I = VC
14230 NEXT I
14240 IF V = 0 THEN PRINT "VERBE INCONNU : ";V$ : GOTO 14000
14250 W$ = "" : R$ = R$ + " "
14260 FOR I = 1 TO LEN(R$) : CH$ = MID$(R$,I,1)
14270 IF CH$ <> " " AND CH$ <> "'" THEN W$ = W$ + CH$ : GOTO 14330
14280 IF W$ = "" THEN 14330
14290 GOSUB 14450 : IF W$ = "" THEN 14330
14300 FOR K = 1 TO NC : IF W$ = NN$(K) THEN C = NC(K) : N = C : IF N1 = 0 THEN N1 = C : GOTO 14315
14310 IF W$ = NN$(K) THEN N2 = NC(K) : K = NC
14315 NEXT K : W$ = ""
14330 NEXT I
14340 IF NU > 0 AND (V = 4 OR V = 10) THEN V = 5
14350 IF N = 0 AND NU = 0 THEN PRINT "OBJET/LIEU INCONNU." : GOTO 14000
14360 RETURN
14400 DG = 1 : FOR I = 1 TO LEN(RE$) : C = ASC(MID$(RE$,I,1)) : IF C < 48 OR C > 57 THEN DG = 0
14410 NEXT I : RETURN
14450 DG = 1 : FOR J = 1 TO LEN(W$) : C = ASC(MID$(W$,J,1)) : IF C < 48 OR C > 57 THEN DG = 0
14460 NEXT J : IF DG = 1 THEN NU = VAL(W$) : W$ = "" : RETURN
14470 IF W$ = "LE" OR W$ = "LA" OR W$ = "LES" OR W$ = "L" OR W$ = "UN" OR W$ = "UNE" OR W$ = "DES" OR W$ = "DU" OR W$ = "DE" THEN W$ = ""
14475 IF W$ = "D" OR W$ = "A" OR W$ = "AU" OR W$ = "DANS" OR W$ = "SUR" OR W$ = "AVEC" OR W$ = "CHEZ" OR W$ = "EN" THEN W$ = ""
14480 RETURN
14490 SV$ = "" : FOR I = 1 TO LEN(R$) : C = ASC(MID$(R$,I,1)) : IF (C >= 65 AND C <= 90) OR (C >= 48 AND C <= 57) THEN SV$ = SV$ + CHR$(C)
14492 NEXT I : IF SV$ = "" THEN SV$ = "GAG.SAV" : RETURN
14494 SV$ = "GAG." + LEFT$(SV$,12) : RETURN

14500 PRINT "INVENTAIRE : "; : K = 0
14530 IF LOC(1) = 0 THEN PRINT "5F "; : K = 1
14535 IF LOC(4) = 0 THEN PRINT "PHOTO "; : K = 1
14540 IF LOC(2) = 0 THEN PRINT "CALCULATRICE "; : K = 1
14545 IF LOC(3) = 0 THEN PRINT "CIGARETTES "; : K = 1
14550 IF F(13) = 1 THEN PRINT "BLOUSE "; : K = 1
14555 IF LOC(6) = 0 THEN PRINT "CARNET "; : K = 1
14560 IF LOC(7) = 0 THEN PRINT "PETARD "; : K = 1
14565 IF F(7) = 1 THEN PRINT "PASSE-108 "; : K = 1
14570 IF LOC(8) = 0 THEN PRINT "FIOLE "; : K = 1
14580 IF F(6) = 1 THEN PRINT "[LUCAS] "; : K = 1
14590 IF K = 0 THEN PRINT "(VIDE)";
14600 PRINT : RETURN

15000 PRINT "DIRECTIONS : N, S, E, O | [RET]=VUE/TXT"
15020 PRINT "VERBES : EXAMINER, FOUILLER, LIRE,"
15025 PRINT " PRENDRE, OUVRIR, TAPER, PARLER, DONNER"
15035 PRINT " ACHETER, CALCULER, LANCER, SIFFLER,"
15040 PRINT " DISTRAIRE, VERSER, TUER | SAUVER/LOAD" : RETURN

16000 ONERR GOTO 16095
16020 PRINT CHR$(4);"OPEN ";SV$ : PRINT CHR$(4);"CLOSE ";SV$ : PRINT CHR$(4);"DELETE ";SV$
16040 PRINT CHR$(4);"OPEN ";SV$ : PRINT CHR$(4);"WRITE ";SV$ : PRINT R
16070 FOR I = 1 TO 16 : PRINT F(I) : NEXT I
16075 FOR I = 1 TO 8 : PRINT LOC(I) : NEXT I
16080 PRINT CHR$(4);"CLOSE ";SV$ : POKE 216,0 : PRINT "SAUVEGARDE OK (";SV$;") !" : RETURN
16095 POKE 216,0 : PRINT CHR$(4);"CLOSE" : PRINT "ERREUR SAUVEGARDE !" : RETURN

16500 ONERR GOTO 16600
16520 PRINT CHR$(4);"OPEN ";SV$ : PRINT CHR$(4);"READ ";SV$ : INPUT R
16550 FOR I = 1 TO 16 : INPUT F(I) : NEXT I
16555 FOR I = 1 TO 8 : INPUT LOC(I) : NEXT I
16560 PRINT CHR$(4);"CLOSE ";SV$ : POKE 216,0 : LR = 0 : TX = 0 : PRINT "CHARGEMENT OK (";SV$;") !" : RETURN
16600 POKE 216,0 : PRINT CHR$(4);"CLOSE" : PRINT "AUCUNE SAUVEGARDE (";SV$;") !" : RETURN

20000 TEXT : POKE 34,0 : HOME : POKE 250,4 : CALL 6656
20020 VTAB 6 : PRINT S$; : PRINT "           MISSION ECHOUEE !" : PRINT S$;
20050 PRINT : PRINT "D'UN RAYON LASER IMPITOYABLE, LE G.A.G." : PRINT "VOUS DESINTEGRE SUR PLACE..."
20070 PRINT : PRINT "VOULEZ-VOUS REESSAYER (O/N) ?"
20080 GET A$ : IF A$ = "N" OR A$ = "n" THEN PRINT : PRINT "CHICKEN !" : END
20100 RUN
"""


def build_disk():
    src_dsk = OUT_DSK if os.path.exists(OUT_DSK) else os.path.join(os.path.dirname(OUT_DSK), "gaag.dsk")
    orig_disk = open(src_dsk, "rb").read()

    new_disk = bytearray(orig_disk)
    vtoc = (17 * 16 + 0) * 256
    for t in range(35):
        val = 0x00 if (t < 3 or t == 17) else 0xFF
        off = vtoc + 0x38 + t * 4
        new_disk[off] = val
        new_disk[off + 1] = val
        new_disk[off + 2] = 0
        new_disk[off + 3] = 0
    for s in range(1, 16):
        c_off = (17 * 16 + s) * 256
        new_disk[c_off:c_off + 256] = b"\x00" * 256
        if s > 1:
            new_disk[c_off + 1] = 17
            new_disk[c_off + 2] = s - 1

    def alloc_sector():
        for t in list(range(18, 35)) + list(range(16, 2, -1)):
            off = vtoc + 0x38 + t * 4
            bm = (new_disk[off] << 8) | new_disk[off + 1]
            for s in range(15, -1, -1):
                if bm & (1 << s):
                    bm &= ~(1 << s)
                    new_disk[off] = (bm >> 8) & 0xFF
                    new_disk[off + 1] = bm & 0xFF
                    return t, s
        raise RuntimeError("Disquette pleine !")

    cat_entries = []

    def add_dos_file(name: str, ftype: str, data: bytes, load_addr: int = 0, locked: bool = False):
        if ftype == "A":
            payload = struct.pack("<H", len(data)) + data
            tcode = 0x02
        elif ftype == "B":
            payload = struct.pack("<HH", load_addr, len(data)) + data
            tcode = 0x04
        else:
            raise ValueError(ftype)
        if locked:
            tcode |= 0x80

        chunks = [payload[i:i + 256] for i in range(0, len(payload), 256)] or [b"\x00"]
        data_secs = [alloc_sector() for _ in chunks]
        for (dt, ds), chunk in zip(data_secs, chunks):
            s_off = (dt * 16 + ds) * 256
            new_disk[s_off:s_off + 256] = chunk.ljust(256, b"\x00")

        ts_lists = [data_secs[i:i + 122] for i in range(0, len(data_secs), 122)]
        ts_secs = [alloc_sector() for _ in ts_lists]
        for idx, ((tt, ts), group) in enumerate(zip(ts_secs, ts_lists)):
            ts_off = (tt * 16 + ts) * 256
            new_disk[ts_off:ts_off + 256] = b"\x00" * 256
            if idx + 1 < len(ts_secs):
                new_disk[ts_off + 1] = ts_secs[idx + 1][0]
                new_disk[ts_off + 2] = ts_secs[idx + 1][1]
            struct.pack_into("<H", new_disk, ts_off + 5, idx * 122)
            for p_i, (dt, ds) in enumerate(group):
                new_disk[ts_off + 0x0C + p_i * 2] = dt
                new_disk[ts_off + 0x0D + p_i * 2] = ds

        cat_entries.append((ts_secs[0][0], ts_secs[0][1], tcode, name, len(ts_secs) + len(data_secs)))

    add_dos_file("HELLO", "A", bas2dsk.tokenize_program(HELLO_BAS))
    gag_bas = bas2dsk.tokenize_program(GAG2026_BAS)
    assert len(gag_bas) <= 19500, f"GAG BASIC trop grand ({len(gag_bas)} o)"
    add_dos_file("GAG", "A", gag_bas)

    add_dos_file("LZ.BIN", "B", assemble_lz_decoder(), load_addr=0x0300, locked=True)
    scenes, sprite_specs = generate_scenes()
    sprite_bin = assemble_sprite_blitter(sprite_specs)
    music_bin = assemble_music_engine()
    max_pic = max(len(s) for s in scenes.values())
    assert len(sprite_bin) <= 0x1360 - 0x0800, f"SPRITE.BIN deborde ($1360): {len(sprite_bin)} o"
    assert max_pic <= 0x1A00 - 0x1360, f".PIC deborde ($1A00): {max_pic} o"
    assert len(music_bin) <= 0x2000 - 0x1A00, f"MUSIC.BIN deborde ($2000): {len(music_bin)} o"
    print(f"RAM map OK: GAG={len(gag_bas)}o ($4001-${0x4001+len(gag_bas):04X}), SPRITE={len(sprite_bin)}o ($0800-${0x0800+len(sprite_bin):04X}), maxPIC={max_pic}o ($1360-${0x1360+max_pic:04X}), MUSIC={len(music_bin)}o ($1A00-${0x1A00+len(music_bin):04X})")
    add_dos_file("SPRITE.BIN", "B", sprite_bin, load_addr=0x0800, locked=True)
    add_dos_file("MUSIC.BIN", "B", music_bin, load_addr=0x1A00, locked=True)
    for sname, sbytes in scenes.items():
        add_dos_file(sname, "B", sbytes, load_addr=0x1360)

    for idx, (tt, ts, tcode, name, total_secs) in enumerate(cat_entries):
        cat_sec = 15 - (idx // 7)
        slot = idx % 7
        c_off = (17 * 16 + cat_sec) * 256 + 0x0B + slot * 35
        new_disk[c_off] = tt
        new_disk[c_off + 1] = ts
        new_disk[c_off + 2] = tcode
        nm = name.upper().ljust(30)[:30]
        new_disk[c_off + 3:c_off + 33] = bytes(ord(c) | 0x80 for c in nm)
        struct.pack_into("<H", new_disk, c_off + 33, total_secs)

    with open(OUT_DSK, "wb") as f:
        f.write(new_disk)
    print(f"Disquette generee : {OUT_DSK} ({len(cat_entries)} fichiers)")


if __name__ == "__main__":
    build_disk()
