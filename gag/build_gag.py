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
import re
import struct
import sys

try:
    import cv2
except ImportError:
    cv2 = None
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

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
    """Assemble le synthe 6502 onde pulse 25% + anim HGR + mode diaporama 3s a $1980."""
    BASE = 0x1980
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
            if nm == "SYNC":
                out.append(0xFD)
            else:
                out.extend(tone(nm, ms))
        out.append(0xFF if loop else 0xFE)
        return bytes(out)

    # Track 0 : Partition integrale de "Popcorn" (ratio rythmique exact 1:2, ~158 BPM croches)
    # Chaque bloc de 4 mesures (~3.05s) est borne par "SYNC" ($FD) pour caler le diaporama sur la musique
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
    pop_a_sync = pop_a1 + pop_a1 + [("SYNC", 0)] + pop_a2 + [("SYNC", 0)]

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
    pop_b_sync = pop_b1 + pop_b1 + [("SYNC", 0)] + pop_b2

    track0 = pack_seq(pop_a_sync + pop_a_sync + pop_b_sync + [("SYNC", 0)] + pop_b_sync, loop=True)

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
    # Entrees: $FA=0 (Popcorn, $FB=0 boucle infinie / $FB=1 une boucle puis RTS), $FA=1..5 (SFX), $FA=6 (diaporama 1 phrase sync ~3.05s)
    # Sortie : $FC=1 si touche pressee, 0 sinon
    emit(0xA9, 0x00, 0x85, 0xFC)  # LDA #$00 : STA $FC
    emit(0xA5, 0xFA)              # LDA $FA
    emit(0xC9, 0x06)              # CMP #$06 (diaporama synchronise sur phrases de 4 mesures)
    emit(0xD0); rel8("not_slide")
    emit(0xA9, 0x00)
    emit(0x8D); abs16("v_trk")
    emit(0x8D); abs16("v_anim")
    emit(0x8D); abs16("v_once")
    emit(0xA9, 0x01)
    emit(0x8D); abs16("v_key")
    emit(0x8D); abs16("v_phrase")
    emit(0xAD); abs16("v_cur_lo"); emit(0x85, 0x0C)
    emit(0xAD); abs16("v_cur_hi"); emit(0x85, 0x0D)
    emit(0x4C); abs16("read_evt")

    label("not_slide")
    emit(0xC9, len(tracks))
    emit(0x90, 0x01, 0x60)        # BCC +1 : RTS
    emit(0x8D); abs16("v_trk")
    emit(0xA9, 0x00)
    emit(0x8D); abs16("v_phrase")
    emit(0x8D); abs16("v_once")
    emit(0x8D); abs16("v_key")
    emit(0x8D); abs16("v_anim")
    emit(0xA5, 0xFA)
    emit(0xD0); rel8("restart_track")
    emit(0xA9, 0x01)
    emit(0x8D); abs16("v_key")
    emit(0x8D); abs16("v_anim")
    emit(0xA5, 0xFB)
    emit(0x8D); abs16("v_once")
    emit(0xA9, 0x00)
    emit(0x8D); abs16("v_anim_step")

    label("restart_track")
    emit(0xAE); abs16("v_trk")
    emit(0xBD); abs16("trk_lo"); emit(0x85, 0x0C)
    emit(0xBD); abs16("trk_hi"); emit(0x85, 0x0D)

    label("next_step")
    label("read_evt")
    emit(0xA0, 0x00, 0xB1, 0x0C)  # LDA ($0C),Y
    emit(0xC9, 0xFE, 0xD0, 0x01, 0x60)  # 0xFE -> RTS
    emit(0xC9, 0xFD, 0xD0); rel8("chk_ff")
    emit(0xE6, 0x0C, 0xD0, 0x02, 0xE6, 0x0D)  # saute $FD
    emit(0xAD); abs16("v_phrase")
    emit(0xF0); rel8("read_evt")  # mode normal : continue sans pause
    label("save_and_rts")
    emit(0xA5, 0x0C); emit(0x8D); abs16("v_cur_lo")
    emit(0xA5, 0x0D); emit(0x8D); abs16("v_cur_hi")
    emit(0x60)

    label("chk_ff")
    emit(0xC9, 0xFF, 0xD0); rel8("parse_note")
    emit(0xAE); abs16("v_trk")
    emit(0xBD); abs16("trk_lo"); emit(0x85, 0x0C)
    emit(0xBD); abs16("trk_hi"); emit(0x85, 0x0D)
    emit(0xAD); abs16("v_once")
    emit(0xD0); rel8("save_and_rts")
    emit(0xAD); abs16("v_phrase")
    emit(0xD0); rel8("save_and_rts")
    emit(0xF0); rel8("read_evt")

    label("parse_note")
    emit(0x85, 0x06)              # $06 = x_short (0 si silence)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x07)  # $07 = x_long (ou units si silence)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x0A)  # $0A = y_long
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x08)  # $08 = cnt_lo
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x09)  # $09 = cnt_hi
    emit(0x18, 0xA5, 0x0C, 0x69, 0x05, 0x85, 0x0C, 0x90, 0x02, 0xE6, 0x0D)

    # Test touche clavier avant chaque pas
    emit(0xAD); abs16("v_key")
    emit(0xF0, 0x05)
    emit(0xAD, 0x00, 0xC0)
    emit(0x30); rel8("key_exit")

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

    # Silence + animation d'intro sur GAG.PIC (si v_anim == 1)
    label("do_silence")
    emit(0xAD); abs16("v_anim")
    emit(0xF0); rel8("sil_wait")
    emit(0x20); abs16("anim_intro")
    label("sil_wait")
    emit(0xA2, 0x00)              # 256 * 16 = 4096 cycles (~4 ms)
    label("sil_in")
    emit(0x24, 0x00, 0x24, 0x00, 0xEA, 0xEA, 0xCA, 0xD0); rel8("sil_in")
    emit(0xAD); abs16("v_key")
    emit(0xF0, 0x05)
    emit(0xAD, 0x00, 0xC0)
    emit(0x30); rel8("key_exit")
    emit(0xC6, 0x07)
    emit(0xD0); rel8("sil_wait")
    emit(0x4C); abs16("next_step")

    label("key_exit")
    emit(0xA9, 0x01, 0x85, 0xFC)
    emit(0xA5, 0x0C); emit(0x8D); abs16("v_cur_lo")
    emit(0xA5, 0x0D); emit(0x8D); abs16("v_cur_hi")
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
    label("v_anim"); emit(0x00)
    label("v_once"); emit(0x00)
    label("v_phrase"); emit(0x00)
    label("v_cur_lo"); fixups.append((len(code), "track_0", "lo")); emit(0x00)
    label("v_cur_hi"); fixups.append((len(code), "track_0", "hi")); emit(0x00)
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
    assemble_music_engine.track0_addr = labels["track_0"]
    return bytes(code)


def assemble_slide_engine(photo_pics: dict[str, bytes], track0_addr: int) -> bytes:
    """Assemble le moteur diaporama 128K sans coupure a $0E00 (SLIDE.BIN, <= 1376 o).

    Points d'entree :
      $0E00 (CALL 3584) : detect_128k  -> $F9 = 1 si Apple //e 128K (Aux RAM OK), 0 sinon
      $0E03 (CALL 3587) : store_photo  -> copie PH(i+1) de $8000 vers sa banque RAM ($FB = i = 0..14)
      $0E06 (CALL 3590) : run_show     -> joue Popcorn en boucle continue sans jamais couper le son,
                                          tout en copiant et decompressant les photos dans les silences staccato.
    """
    BASE = 0x0E00
    n_photos = len(photo_pics)
    assert n_photos == 15

    # Allocation Best-Fit des 15 photos dans les 4 banques RAM (Apple //e 128K) :
    #   bank 0 : Aux RAM $0800-$BFFF (47 104 o) via AUXMOVE ($C311)
    #   bank 1 : Main LC Bank 2 $D000-$FFFF (12 288 o) via $C083/$C082
    #   bank 2 : Main RAM $6000-$7FFF (8 192 o)
    #   bank 3 : Main LC Bank 1 $D000-$DFFF (4 096 o) via $C08B/$C082
    banks = [
        {"id": 0, "cur": 0x0800, "end": 0xC000, "name": "Aux"},
        {"id": 1, "cur": 0xD000, "end": 0x10000, "name": "LC2"},
        {"id": 2, "cur": 0x6000, "end": 0x7F00, "name": "Main"},
        {"id": 3, "cur": 0xD000, "end": 0xE000, "name": "LC1"},
    ]
    sizes = [len(photo_pics[f"PH{i + 1}.PIC"]) for i in range(n_photos)]
    assert max(sizes) <= 0x9500 - 0x7F00, f"Photo > buffer $7F00-$94FF ({max(sizes)} o)"

    allocs = [None] * n_photos
    for idx in sorted(range(n_photos), key=lambda k: sizes[k], reverse=True):
        sz = sizes[idx]
        placed = False
        for b in banks:
            if b["cur"] + sz <= b["end"]:
                allocs[idx] = (b["id"], b["cur"], sz)
                b["cur"] += sz
                placed = True
                break
        if not placed:
            raise RuntimeError(f"Plus de place RAM 128K pour PH{idx + 1}.PIC ({sz} o)")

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

    # Table de saut fixe ($0E00, $0E03, $0E06)
    emit(0x4C); abs16("detect_128k")   # $0E00 (CALL 3584)
    emit(0x4C); abs16("store_photo")   # $0E03 (CALL 3587)
    emit(0x4C); abs16("run_show")      # $0E06 (CALL 3590)

    # -------------------------------------------------------------------------
    # $0E00 : detect_128k -> $F9 = 1 si Apple //e 128K (Aux RAM OK), 0 sinon
    # -------------------------------------------------------------------------
    label("detect_128k")
    emit(0xA9, 0x00, 0x85, 0xF9)       # LDA #$00 : STA $F9
    emit(0xAD, 0xB3, 0xFB)             # LDA $FBB3 (ID machine : $06 = //e, //c, IIgs)
    emit(0xC9, 0x06, 0xD0); rel8("det_done")
    emit(0x78)                         # SEI
    emit(0x8D, 0x00, 0xC0)             # STA $C000 (80STOREOFF)
    emit(0xA9, 0x5A, 0x8D, 0x00, 0x60) # LDA #$5A : STA $6000 (Main)
    emit(0x8D, 0x05, 0xC0)             # STA $C005 (RAMWRT = Aux)
    emit(0xA9, 0xA5, 0x8D, 0x00, 0x60) # LDA #$A5 : STA $6000 (Aux)
    emit(0x8D, 0x04, 0xC0)             # STA $C004 (RAMWRT = Main)
    emit(0xAD, 0x00, 0x60)             # LDA $6000 (Main)
    emit(0x58)                         # CLI
    emit(0xC9, 0x5A, 0xD0); rel8("det_done")
    emit(0xA9, 0x01, 0x85, 0xF9)       # 128K confirme !
    label("det_done")
    emit(0x60)

    # -------------------------------------------------------------------------
    # $0E03 : store_photo ($FB = index 0..14) : copie $8000 -> banque RAM + barre
    # -------------------------------------------------------------------------
    label("store_photo")
    emit(0x8D, 0x00, 0xC0)             # STA $C000 (80STOREOFF)
    emit(0xA6, 0xFB)                   # LDX $FB (0..14)
    emit(0xBD); abs16("ph_bank"); emit(0x85, 0xEC)
    emit(0xBD); abs16("ph_llo");  emit(0x85, 0x1D)
    emit(0xBD); abs16("ph_lhi");  emit(0x85, 0x1E)
    emit(0xA9, 0x00, 0x85, 0x19)       # src = $7F00
    emit(0xA9, 0x7F, 0x85, 0x1A)
    emit(0xBD); abs16("ph_alo");  emit(0x85, 0x1B)  # dst = ph_addr[X]
    emit(0xBD); abs16("ph_ahi");  emit(0x85, 0x1C)
    emit(0xA9, 0x01); emit(0x8D); abs16("v_cp_dir")  # 1 = Main -> Bank
    label("store_loop")
    emit(0xA5, 0x1D, 0x05, 0x1E)
    emit(0xF0); rel8("store_bar")
    emit(0x20); abs16("copy_one_chunk")
    emit(0x4C); abs16("store_loop")

    # Dessine la barre de progression sur GAG.PIC (y=152..155, 2 cols par photo)
    label("store_bar")
    emit(0xA5, 0xFB, 0x0A, 0x18, 0x69, 0x06)  # col = 6 + idx*2
    emit(0x85, 0x1F)                   # $1F = col
    emit(0xA2, 0x00)
    label("sbar_row")
    emit(0xBD); abs16("anim_lo"); emit(0x85, 0x0E)
    emit(0xBD); abs16("anim_hi"); emit(0x85, 0x0F)
    emit(0xA4, 0x1F)
    emit(0xA9, 0xAA, 0x91, 0x0E)       # orange/bleu col
    emit(0xC8, 0xC0, 0x22, 0xB0, 0x04) # si col+1 < 34
    emit(0xA9, 0x55, 0x91, 0x0E)       # violet/vert col+1
    emit(0xE8, 0xE0, 0x04, 0xD0); rel8("sbar_row")
    emit(0x60)

    # -------------------------------------------------------------------------
    # copy_one_chunk : copie une tranche calibree (~4.0 ms) de ($19/$1A) -> ($1B/$1C), dec ($1D/$1E)
    #   bank 0 (Aux via AUXMOVE, ~40 cy/o) : max 96 octets (~3.95 ms)
    #   banks 1..3 (LC2/Main/LC1, 18 cy/o) : max 220 octets (~4.05 ms)
    # -------------------------------------------------------------------------
    AUX_CHUNK = 86
    RAM_CHUNK = 224
    LZ_STEP = 77

    label("copy_one_chunk")
    emit(0xA5, 0xEC)
    emit(0xD0); rel8("max_ram_chk")
    emit(0xA9, AUX_CHUNK, 0xD0); rel8("got_max_chk")
    label("max_ram_chk")
    emit(0xA9, RAM_CHUNK)
    label("got_max_chk")
    emit(0x85, 0x1F)                   # $1F = max_chunk (96 ou 220)
    emit(0xA5, 0x1E)                   # rem_hi > 0 ? -> rem >= 256 > max_chunk
    emit(0xD0); rel8("sub_full_chk")
    emit(0xA5, 0x1D, 0xC5, 0x1F)       # rem_lo >= max_chunk ?
    emit(0xB0); rel8("sub_full_chk")
    # Derniere tranche partielle : chunk = rem_lo, rem = 0
    emit(0x85, 0x1F)
    emit(0xA9, 0x00, 0x85, 0x1D)
    emit(0xF0); rel8("do_chunk_bank")
    label("sub_full_chk")
    emit(0xA5, 0x1D, 0x38, 0xE5, 0x1F, 0x85, 0x1D)  # rem -= max_chunk
    emit(0xB0); rel8("do_chunk_bank")
    emit(0xC6, 0x1E)

    label("do_chunk_bank")
    emit(0xA5, 0xEC)
    emit(0xD0); rel8("not_aux_bank")

    # --- Bank 0 : Aux RAM via ROM AUXMOVE ($C311) ---
    emit(0xA5, 0x19, 0x85, 0x3C)       # A1 = src_start
    emit(0xA5, 0x1A, 0x85, 0x3D)
    emit(0xA5, 0x1B, 0x85, 0x42)       # A4 = dst_start
    emit(0xA5, 0x1C, 0x85, 0x43)
    emit(0xA6, 0x1F)                   # X = chunk_len (1..96)
    emit(0xCA)                         # DEX : len - 1
    emit(0x8A, 0x18, 0x65, 0x19, 0x85, 0x3E)  # A2L = src_lo + (len-1)
    emit(0xA5, 0x1A, 0x69, 0x00, 0x85, 0x3F)  # A2H = src_hi + carry
    emit(0xAD); abs16("v_cp_dir")
    emit(0xF0); rel8("aux_to_main")
    emit(0x38)                         # SEC (Main -> Aux)
    emit(0xB0); rel8("call_auxmove")
    label("aux_to_main")
    emit(0x18)                         # CLC (Aux -> Main)
    label("call_auxmove")
    emit(0x20, 0x11, 0xC3)             # JSR $C311 (AUXMOVE)
    emit(0x4C); abs16("adv_ptrs")

    # --- Banks 1 (LC2), 2 (Main), 3 (LC1) ---
    label("not_aux_bank")
    emit(0xC9, 0x01, 0xD0); rel8("chk_lc1")
    emit(0x78, 0x2C, 0x83, 0xC0, 0x2C, 0x83, 0xC0)  # SEI : BIT $C083 x2 (LC2 R/W)
    emit(0x4C); abs16("ram_copy_loop")
    label("chk_lc1")
    emit(0xC9, 0x03, 0xD0); rel8("ram_copy_loop")
    emit(0x78, 0x2C, 0x8B, 0xC0, 0x2C, 0x8B, 0xC0)  # SEI : BIT $C08B x2 (LC1 R/W)

    label("ram_copy_loop")
    emit(0xA0, 0x00)                   # Y = 0
    emit(0xA6, 0x1F)                   # X = count (1..220)
    label("rcl_in")
    emit(0xB1, 0x19)                   # LDA ($19),Y (5)
    emit(0x91, 0x1B)                   # STA ($1B),Y (6)
    emit(0xC8)                         # INY (2)
    emit(0xCA)                         # DEX (2)
    emit(0xD0); rel8("rcl_in")         # BNE (3) -> 18 cy/octet * 220 = 3960 cy (~3.9 ms)

    emit(0xA5, 0xEC)
    emit(0xC9, 0x02, 0xF0); rel8("adv_ptrs")
    emit(0x2C, 0x82, 0xC0, 0x58)       # BIT $C082 (retour ROM) : CLI

    label("adv_ptrs")
    emit(0xA5, 0x1F, 0x18, 0x65, 0x19, 0x85, 0x19, 0x90, 0x02, 0xE6, 0x1A)
    emit(0xA5, 0x1F, 0x18, 0x65, 0x1B, 0x85, 0x1B, 0x90, 0x02, 0xE6, 0x1C)
    emit(0x60)

    # -------------------------------------------------------------------------
    # start_bg_load : prepare copie de photo v_next_idx -> $7F00, puis LZ -> page cachee
    # -------------------------------------------------------------------------
    label("start_bg_load")
    emit(0xAE); abs16("v_next_idx")
    emit(0xBD); abs16("ph_bank"); emit(0x85, 0xEC)
    emit(0xBD); abs16("ph_alo");  emit(0x85, 0x19)
    emit(0xBD); abs16("ph_ahi");  emit(0x85, 0x1A)
    emit(0xBD); abs16("ph_llo");  emit(0x85, 0x1D)
    emit(0xBD); abs16("ph_lhi");  emit(0x85, 0x1E)
    emit(0xA9, 0x00, 0x85, 0x1B)       # dst = $7F00
    emit(0xA9, 0x7F, 0x85, 0x1C)
    emit(0xA9, 0x00); emit(0x8D); abs16("v_cp_dir")  # 0 = Bank -> Main
    emit(0xA9, 0x01); emit(0x8D); abs16("v_bg_state")  # 1 = COPYING
    emit(0x60)

    # -------------------------------------------------------------------------
    # bg_step : 1 tranche calibree a 4.0 ms (copy ou LZ). Retourne C=1 si travail fait, C=0 si IDLE
    # -------------------------------------------------------------------------
    label("bg_step")
    emit(0xAD); abs16("v_bg_state")
    emit(0xD0); rel8("bg_not_idle")
    emit(0x18, 0x60)                   # IDLE -> CLC : RTS
    label("bg_not_idle")
    emit(0xC9, 0x01, 0xD0); rel8("bg_do_lz")

    # Etat 1 : COPYING (1 tranche calibree ~4.0 ms)
    emit(0x20); abs16("copy_one_chunk")
    emit(0xA5, 0x1D, 0x05, 0x1E)
    emit(0xD0); rel8("bg_ret_busy")
    # Copie terminee -> init LZ ($7F00 -> page HGR cachee $2000 ou $4000)
    emit(0xA9, 0x00, 0x85, 0x19, 0x85, 0x1B, 0x85, 0xEB)  # lz_src_lo=0, lz_dst_lo=0, lz_acc=0
    emit(0xA9, 0x7F, 0x85, 0x1A)       # lz_src = $7F00
    emit(0xAD); abs16("v_vis_pg")
    emit(0xD0); rel8("lz_dst_p1")
    emit(0xA9, 0x40, 0xD0); rel8("lz_set_dst")  # Page 1 visible -> decomprime en Page 2 ($4000)
    label("lz_dst_p1")
    emit(0xA9, 0x20)                   # Page 2 visible -> decomprime en Page 1 ($2000)
    label("lz_set_dst")
    emit(0x85, 0x1C)
    emit(0xA9, 0x02); emit(0x8D); abs16("v_bg_state")  # 2 = DECOMPRESSING
    label("bg_ret_busy")
    emit(0x38, 0x60)                   # SEC : RTS

    # Etat 2 : DECOMPRESSING (accumulateur Bresenham $EB = LZ_STEP octets/tranche, boucles inlinees)
    label("bg_do_lz")
    emit(0xA5, 0xEB, 0x18, 0x69, LZ_STEP, 0x85, 0xEB)  # acc += LZ_STEP
    emit(0xA0, 0x00)                   # Y = 0
    label("lz_ctrl")
    emit(0x20); abs16("lz_get")
    emit(0xC9, 0x00, 0xD0, 0x03, 0x4C); abs16("lz_eof")  # CMP #$00 : BNE +3 : JMP lz_eof
    emit(0xC9, 0xC0, 0xB0); rel8("lz_rle")
    emit(0xC9, 0x80, 0xB0); rel8("lz_long")
    emit(0xC9, 0x40, 0xB0); rel8("lz_short")

    # Literal inline (len = t, ~35 cy/octet)
    emit(0x85, 0x1F)
    emit(0x8D); abs16("v_tok_len")
    label("lz_lit_lp")
    emit(0xB1, 0x19)                   # LDA ($19),Y
    emit(0xE6, 0x19, 0xD0, 0x02, 0xE6, 0x1A)
    emit(0x91, 0x1B)                   # STA ($1B),Y
    emit(0xE6, 0x1B, 0xD0, 0x02, 0xE6, 0x1C)
    emit(0xC6, 0x1F, 0xD0); rel8("lz_lit_lp")
    emit(0x4C); abs16("lz_chk_budget")

    # RLE inline egalise a 35 cy/octet exact (comme lit & match -> tempo constant quel que soit le contenu!)
    label("lz_rle")
    emit(0x29, 0x3F, 0x18, 0x69, 0x02, 0x85, 0x1F)
    emit(0x8D); abs16("v_tok_len")
    emit(0x20); abs16("lz_get")
    emit(0xAA)
    label("lz_rle_lp")
    emit(0x8A)                         # TXA (2)
    emit(0x91, 0x1B)                   # STA ($1B),Y (6)
    emit(0xE6, 0x1B, 0xD0, 0x02, 0xE6, 0x1C)  # +8
    emit(0x24, 0x00, 0x24, 0x00, 0x24, 0x00, 0xEA)  # +11 cy -> 35 cy/octet exact !
    emit(0xC6, 0x1F, 0xD0); rel8("lz_rle_lp")       # +8
    emit(0x4C); abs16("lz_chk_budget")

    # Short LZ (len = (t & 0x3F) + 2, 1-byte offset)
    label("lz_short")
    emit(0x29, 0x3F, 0x18, 0x69, 0x02, 0x85, 0x1F)
    emit(0x8D); abs16("v_tok_len")
    emit(0x20); abs16("lz_get")
    emit(0xA2, 0x00, 0xF0); rel8("lz_match_go")

    # Long LZ (len = (t & 0x3F) + 3, 2-byte offset)
    label("lz_long")
    emit(0x29, 0x3F, 0x18, 0x69, 0x03, 0x85, 0x1F)
    emit(0x8D); abs16("v_tok_len")
    emit(0x20); abs16("lz_get")
    emit(0x48)
    emit(0x20); abs16("lz_get")
    emit(0xAA, 0x68)

    label("lz_match_go")
    emit(0x85, 0x1D)
    emit(0x38, 0xA5, 0x1B, 0xE5, 0x1D, 0x85, 0x1D)
    emit(0x86, 0x1E)
    emit(0xA5, 0x1C, 0xE5, 0x1E, 0x85, 0x1E)
    label("lz_m_lp")
    emit(0xB1, 0x1D)                   # LDA ($1D),Y
    emit(0xE6, 0x1D, 0xD0, 0x02, 0xE6, 0x1E)
    emit(0x91, 0x1B)                   # STA ($1B),Y
    emit(0xE6, 0x1B, 0xD0, 0x02, 0xE6, 0x1C)
    emit(0xC6, 0x1F, 0xD0); rel8("lz_m_lp")

    label("lz_chk_budget")
    emit(0xA5, 0xEB, 0x38, 0xED); abs16("v_tok_len")  # acc -= cost (signe)
    emit(0x85, 0xEB)
    emit(0xF0); rel8("lz_yield")       # acc == 0 -> fin tranche 4 ms
    emit(0x30); rel8("lz_yield")       # acc < 0  -> fin tranche 4 ms (deficit reporte !)
    emit(0x4C); abs16("lz_ctrl")

    label("lz_eof")
    emit(0xA9, 0x00); emit(0x8D); abs16("v_bg_state")  # photo prete !
    label("lz_yield")
    emit(0x38, 0x60)                   # SEC : RTS

    label("lz_get")
    emit(0xB1, 0x19)
    emit(0xE6, 0x19, 0xD0, 0x02, 0xE6, 0x1A)
    emit(0x60)

    # -------------------------------------------------------------------------
    # flip_and_queue_next : bascule Page 1 <-> Page 2 instantanement et lance la photo suivante
    # -------------------------------------------------------------------------
    label("flip_and_queue_next")
    label("fq_finish")
    emit(0xAD); abs16("v_bg_state")
    emit(0xF0); rel8("fq_ready")
    emit(0x20); abs16("bg_step")
    emit(0x4C); abs16("fq_finish")

    label("fq_ready")
    emit(0xAD); abs16("v_vis_pg")
    emit(0x49, 0x01)                   # pg ^= 1
    emit(0x8D); abs16("v_vis_pg")
    emit(0xD0); rel8("fq_show_p2")
    emit(0x2C, 0x54, 0xC0)             # BIT $C054 (Page 1)
    emit(0x4C); abs16("fq_next")
    label("fq_show_p2")
    emit(0x2C, 0x55, 0xC0)             # BIT $C055 (Page 2)

    label("fq_next")
    emit(0xEE); abs16("v_next_idx")
    emit(0xAD); abs16("v_next_idx")
    emit(0xC9, n_photos, 0x90, 0x05)
    emit(0xA9, 0x00); emit(0x8D); abs16("v_next_idx")
    emit(0x4C); abs16("start_bg_load")

    # -------------------------------------------------------------------------
    # $0E06 : run_show -> Popcorn continu + chenillard GAG.PIC + diaporama PH1..PH15 sans coupure
    # -------------------------------------------------------------------------
    label("run_show")
    emit(0x2C, 0xE8, 0xC0)             # BIT $C0E8 (Disk II motor off securite)
    emit(0x8D, 0x00, 0xC0)             # STA $C000 (80STOREOFF)
    emit(0x2C, 0x54, 0xC0)             # BIT $C054 (Page 1 = GAG.PIC)
    emit(0xA9, 0x00, 0x85, 0xFC)       # $FC = 0
    emit(0x8D); abs16("v_vis_pg")      # 0 = Page 1 visible
    emit(0x8D); abs16("v_next_idx")    # 0 = preparer PH1 en Page 2
    emit(0x8D); abs16("v_anim_step")
    emit(0xA9, 0x01); emit(0x8D); abs16("v_intro")  # 1 = 1er tour sur GAG.PIC
    emit(0x20); abs16("start_bg_load") # Prepare PH1 en Page 2 pendant les 1ers silences !

    label("sh_restart")
    emit(0xA9, track0_addr & 0xFF, 0x85, 0x0C)
    emit(0xA9, (track0_addr >> 8) & 0xFF, 0x85, 0x0D)

    label("sh_read_evt")
    emit(0xA0, 0x00, 0xB1, 0x0C)
    emit(0xC9, 0xFD, 0xD0); rel8("sh_chk_ff")
    # $FD = SYNC (~3.05s) : si intro terminee, flip instantane et continue la musique !
    emit(0xE6, 0x0C, 0xD0, 0x02, 0xE6, 0x0D)
    emit(0xAD); abs16("v_intro")
    emit(0xD0); rel8("sh_read_evt")    # Pendant 1er tour GAG.PIC, on ignore SYNC
    emit(0x20); abs16("flip_and_queue_next")
    emit(0x4C); abs16("sh_read_evt")

    label("sh_chk_ff")
    emit(0xC9, 0xFF, 0xD0); rel8("sh_parse")
    # $FF = fin boucle Popcorn : passe en mode diaporama (v_intro=0), flip instantane, reboucle !
    emit(0xA9, 0x00); emit(0x8D); abs16("v_intro")
    emit(0x20); abs16("flip_and_queue_next")
    emit(0x4C); abs16("sh_restart")

    label("sh_parse")
    emit(0x85, 0x06)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x07)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x0A)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x08)
    emit(0xC8, 0xB1, 0x0C, 0x85, 0x09)
    emit(0x18, 0xA5, 0x0C, 0x69, 0x05, 0x85, 0x0C, 0x90, 0x02, 0xE6, 0x0D)

    # Test touche clavier
    emit(0xAD, 0x00, 0xC0)
    emit(0x30); rel8("sh_key_exit")

    emit(0xA5, 0x06)
    emit(0xF0); rel8("sh_silence")

    # Boucle onde pulse 25%/75% identique a MUSIC.BIN
    label("sh_pulse")
    emit(0x2C, 0x30, 0xC0)
    emit(0xA6, 0x06)
    label("sh_ds")
    emit(0x24, 0x00, 0xCA, 0xD0); rel8("sh_ds")
    emit(0x2C, 0x30, 0xC0)
    emit(0xA4, 0x0A)
    label("sh_dlo")
    emit(0xA6, 0x07)
    label("sh_dl")
    emit(0x24, 0x00, 0xCA, 0xD0); rel8("sh_dl")
    emit(0x88, 0xD0); rel8("sh_dlo")
    emit(0xC6, 0x08, 0xD0); rel8("sh_pulse")
    emit(0xC6, 0x09, 0xD0); rel8("sh_pulse")
    emit(0x4C); abs16("sh_read_evt")

    # Silence staccato : anime le chenillard sur GAG.PIC (si v_intro=1) + 1 tranche bg_step / 4 ms !
    label("sh_silence")
    emit(0xAD); abs16("v_intro")
    emit(0xF0); rel8("sh_sil_wait")
    emit(0x20); abs16("sh_anim_intro")
    label("sh_sil_wait")
    emit(0x20); abs16("bg_step")       # C=1 si tranche 4 ms effectuee, C=0 si IDLE
    emit(0xB0); rel8("sh_sil_chk_key")
    emit(0xA2, 0x00)                   # IDLE : boucle calibree 4096 cycles (~4 ms)
    label("sh_sil_in")
    emit(0x24, 0x00, 0x24, 0x00, 0xEA, 0xEA, 0xCA, 0xD0); rel8("sh_sil_in")
    label("sh_sil_chk_key")
    emit(0xAD, 0x00, 0xC0)
    emit(0x30); rel8("sh_key_exit")
    emit(0xC6, 0x07, 0xD0); rel8("sh_sil_wait")
    emit(0x4C); abs16("sh_read_evt")

    label("sh_key_exit")
    emit(0x2C, 0x82, 0xC0)             # Securite : retour ROM LC
    emit(0x8D, 0x02, 0xC0)             # Securite : RAMRD = Main
    emit(0x8D, 0x04, 0xC0)             # Securite : RAMWRT = Main
    emit(0x2C, 0x54, 0xC0)             # Retour Page 1
    emit(0xA9, 0x01, 0x85, 0xFC)       # $FC = 1 (touche pressee)
    emit(0x60)

    # Chenillard HGR sur GAG.PIC (y=152..155)
    label("sh_anim_intro")
    emit(0xEE); abs16("v_anim_step")
    emit(0xA2, 0x00)
    label("sa_row")
    emit(0xBD); abs16("anim_lo"); emit(0x85, 0x0E)
    emit(0xBD); abs16("anim_hi"); emit(0x85, 0x0F)
    emit(0xA0, 0x06)
    label("sa_col")
    emit(0x98, 0x18, 0x6D); abs16("v_anim_step")
    emit(0x29, 0x03, 0xD0, 0x05)
    emit(0xA9, 0x55, 0x4C); abs16("sa_put")
    emit(0xC9, 0x02, 0xD0, 0x05)
    emit(0xA9, 0xAA, 0x4C); abs16("sa_put")
    emit(0xA9, 0x00)
    label("sa_put")
    emit(0x91, 0x0E)
    emit(0xC8, 0xC0, 0x22, 0xD0); rel8("sa_col")
    emit(0xE8, 0xE0, 0x04, 0xD0); rel8("sa_row")
    emit(0x60)

    # Variables & tables de descripteurs
    label("v_cp_dir");    emit(0x00)
    label("v_bg_state");  emit(0x00)
    label("v_vis_pg");    emit(0x00)
    label("v_next_idx");  emit(0x00)
    label("v_intro");     emit(0x00)
    label("v_tok_len");   emit(0x00)
    label("v_anim_step"); emit(0x00)

    label("anim_lo")
    for a in anim_rows:
        emit(a & 0xFF)
    label("anim_hi")
    for a in anim_rows:
        emit(a >> 8)

    label("ph_bank")
    for b_id, _, _ in allocs:
        emit(b_id)
    label("ph_alo")
    for _, addr, _ in allocs:
        emit(addr & 0xFF)
    label("ph_ahi")
    for _, addr, _ in allocs:
        emit((addr >> 8) & 0xFF)
    label("ph_llo")
    for _, _, sz in allocs:
        emit(sz & 0xFF)
    label("ph_lhi")
    for _, _, sz in allocs:
        emit((sz >> 8) & 0xFF)

    for pos, name, kind in fixups:
        target = labels[name]
        if kind == "abs16":
            code[pos] = target & 0xFF
            code[pos + 1] = target >> 8
        else:
            delta = target - (BASE + pos + 1)
            assert -128 <= delta <= 127, f"Branch rel8 hors portee vers {name} ({delta})"
            code[pos] = delta & 0xFF

    assert BASE + len(code) <= 0x1360, f"SLIDE.BIN deborde sur $1360 ({len(code)} o)"
    bank_summary = ", ".join(f"{b['name']}={b['cur'] - (0x0800 if b['id']==0 else (0x6000 if b['id']==2 else 0xD000))}o" for b in banks)
    print(f"SLIDE.BIN OK: {len(code)}o ($0E00-${BASE+len(code):04X}), 128K map: {bank_summary}")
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
    # Tables compactes des 20 bandes de 8 lignes HGR (blk_lo/blk_hi = 40 octets au lieu de 320)
    blk_lo = [(((b & 7) << 7) + ((b >> 3) * 40)) & 0xFF for b in range(20)]
    blk_hi = [0x20 + (((((b & 7) << 7) + ((b >> 3) * 40)) >> 8) & 0x1F) for b in range(20)]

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
    emit(0x8A, 0x4A, 0x4A, 0x4A, 0xA8)  # TXA : LSR A : LSR A : LSR A : TAY
    emit(0xB9); abs16("blk_lo")
    emit(0x85, 0x06)
    emit(0x8A, 0x29, 0x07, 0x0A, 0x0A)  # TXA : AND #$07 : ASL A : ASL A (C=0)
    emit(0x79); abs16("blk_hi")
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

    # Tables HGR 20 bandes de 8 lignes
    label("blk_lo")
    code.extend(blk_lo)
    label("blk_hi")
    code.extend(blk_hi)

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

# Police Apple II HGR 7px de hauteur dont chaque trait horizontal fait >= 2 px
# (aucun pixel isole -> rendu 100% blanc pur sans frange couleur NTSC !)
FONT_HGR = {
    "A": ["..111..", ".11.11.", "11...11", "1111111", "11...11", "11...11", "11...11"],
    "B": ["11111..", "11..11.", "11..11.", "11111..", "11..11.", "11..11.", "11111.."],
    "C": [".11111.", "11...11", "11.....", "11.....", "11.....", "11...11", ".11111."],
    "D": ["11111..", "11..11.", "11...11", "11...11", "11...11", "11..11.", "11111.."],
    "E": ["111111.", "11.....", "11.....", "11111..", "11.....", "11.....", "111111."],
    "F": ["111111.", "11.....", "11.....", "11111..", "11.....", "11.....", "11....."],
    "G": [".11111.", "11...11", "11.....", "11.1111", "11...11", "11...11", ".11111."],
    "H": ["11...11", "11...11", "11...11", "1111111", "11...11", "11...11", "11...11"],
    "I": ["1111", ".11.", ".11.", ".11.", ".11.", ".11.", "1111"],
    "J": ["..1111", "....11", "....11", "....11", "11..11", "11..11", ".1111."],
    "K": ["11..11.", "11.11..", "1111...", "1111...", "11.11..", "11..11.", "11..11."],
    "L": ["11....", "11....", "11....", "11....", "11....", "11....", "111111"],
    "M": ["11...11", "111.111", "1111111", "11...11", "11...11", "11...11", "11...11"],
    "N": ["11...11", "111..11", "1111.11", "11.1111", "11..111", "11...11", "11...11"],
    "O": [".11111.", "11...11", "11...11", "11...11", "11...11", "11...11", ".11111."],
    "P": ["11111..", "11..11.", "11..11.", "11111..", "11.....", "11.....", "11....."],
    "Q": [".11111.", "11...11", "11...11", "11...11", "11.1111", "11..11.", ".111111"],
    "R": ["11111..", "11..11.", "11..11.", "11111..", "11.11..", "11..11.", "11..11."],
    "S": [".11111.", "11...11", "11.....", ".11111.", ".....11", "11...11", ".11111."],
    "T": ["111111", "..11..", "..11..", "..11..", "..11..", "..11..", "..11.."],
    "U": ["11...11", "11...11", "11...11", "11...11", "11...11", "11...11", ".11111."],
    "V": ["11...11", "11...11", "11...11", "11...11", ".11.11.", "..111..", "..111.."],
    "W": ["11...11", "11...11", "11...11", "11...11", "1111111", "111.111", "11...11"],
    "X": ["11...11", ".11.11.", "..111..", "..111..", ".11.11.", "11...11", "11...11"],
    "Y": ["11...11", ".11.11.", "..111..", "..11...", "..11...", "..11...", "..11..."],
    "Z": ["111111", "....11", "...11.", "..11..", ".11...", "11....", "111111"],
    "0": [".1111.", "11..11", "11.111", "111.11", "11..11", "11..11", ".1111."],
    "1": ["..11.", ".111.", "..11.", "..11.", "..11.", "..11.", "11111"],
    "2": [".1111.", "11..11", "....11", "..111.", ".11...", "11....", "111111"],
    "3": ["11111.", "....11", "....11", "..111.", "....11", "....11", "11111."],
    "4": ["...11.", "..111.", ".1111.", "11.11.", "111111", "...11.", "...11."],
    "5": ["111111", "11....", "11111.", "....11", "....11", "11..11", ".1111."],
    "6": [".1111.", "11....", "11111.", "11..11", "11..11", "11..11", ".1111."],
    "7": ["111111", "....11", "...11.", "..11..", "..11..", "..11..", "..11.."],
    "8": [".1111.", "11..11", "11..11", ".1111.", "11..11", "11..11", ".1111."],
    "9": [".1111.", "11..11", "11..11", ".11111", "....11", "....11", ".1111."],
    " ": ["...", "...", "...", "...", "...", "...", "..."],
    ".": ["...", "...", "...", "...", "...", "11.", "11."],
    ",": ["...", "...", "...", "...", ".11", ".11", "11."],
    ":": ["...", "11.", "11.", "...", "11.", "11.", "..."],
    "-": [".....", ".....", ".....", "11111", ".....", ".....", "....."],
    "!": ["11", "11", "11", "11", "11", "..", "11"],
    "?": [".1111.", "11..11", "...11.", "..11..", "..11..", "......", "..11.."],
    "/": ["....11", "...11.", "...11.", "..11..", ".11...", ".11...", "11...."],
    "(": [".11", "11.", "11.", "11.", "11.", "11.", ".11"],
    ")": ["11.", ".11", ".11", ".11", ".11", ".11", "11."],
    "[": ["111", "11.", "11.", "11.", "11.", "11.", "111"],
    "]": ["111", ".11", ".11", ".11", ".11", ".11", "111"],
    "'": ["11", "11", "11", "..", "..", "..", ".."],
    ">": ["11...", ".11..", "..11.", "...11", "..11.", ".11..", "11..."],
    "<": ["...11", "..11.", ".11..", "11...", ".11..", "..11.", "...11"],
    "&": [".111..", "11.11.", ".111..", "11.11.", "11.111", "11.11.", ".11.11"],
    "=": [".....", ".....", "11111", ".....", "11111", ".....", "....."],
    "+": ["......", "..11..", "..11..", "111111", "..11..", "..11..", "......"],
}


def _measure_hgr_text(text: str, scale_x: int = 1) -> int:
    text = text.upper()
    if scale_x >= 2:
        return len(text) * 6 * scale_x
    if not text:
        return 0
    total = 0
    for ch in text:
        pat = FONT_HGR.get(ch, FONT_HGR[" "])
        total += len(pat[0]) + 1
    return max(0, total - 1)


def draw_hgr_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, fill=PAL["white"], scale_x=2, bg=PAL["black"]) -> None:
    """Dessine du texte net en HGR (police pure-white sans frange NTSC a scale_x=1)."""
    text = text.upper()
    if scale_x >= 2:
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
        return

    w = _measure_hgr_text(text, 1)
    if bg is not None:
        draw.rectangle([max(0, x - 2), max(0, y - 1), min(279, x + w + 1), min(191, y + 7)], fill=bg)
    cx = x
    for ch in text:
        pat = FONT_HGR.get(ch, FONT_HGR[" "])
        gw = len(pat[0])
        for ry, row in enumerate(pat):
            for rx, bit in enumerate(row):
                if bit == "1":
                    px = cx + rx
                    py = y + ry
                    if 0 <= px < 280 and 0 <= py < 192:
                        draw.point((px, py), fill=fill)
        cx += gw + 1


def draw_centered_text(draw: ImageDraw.ImageDraw, y: int, text: str, fill=PAL["white"], scale_x=2, bg=PAL["black"]) -> None:
    w = _measure_hgr_text(text, scale_x)
    x = max(4, (280 - w) // 2)
    draw_hgr_text(draw, x, y, text, fill=fill, scale_x=scale_x, bg=bg)


def image_to_hgr_bytes(img: Image.Image) -> bytes:
    """Convertit une image RGB 280x192 en 8192 octets Apple II HGR avec choix de palette propre par octet."""
    px = img.convert("RGB").load()
    hgr = bytearray(8192)
    for y in range(192):
        base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)
        prev_pal = 0
        for col in range(40):
            x0 = col * 7
            cnt_p0 = 0
            cnt_p1 = 0
            kinds = [0] * 7  # 0=blk, 1=wht, 2=pur, 3=grn, 4=blu, 5=org
            for bit in range(7):
                r, g, b = px[x0 + bit, y]
                if r < 40 and g < 40 and b < 40:
                    continue
                if r > 180 and g > 180 and b > 180:
                    kinds[bit] = 1
                elif (b > 150 and r < 120):
                    kinds[bit] = 4
                    cnt_p1 += 1
                elif (r > 180 and g > 60 and b < 100):
                    kinds[bit] = 5
                    cnt_p1 += 1
                elif (g > 140 and r < 120 and b < 140):
                    kinds[bit] = 3
                    cnt_p0 += 1
                else:
                    kinds[bit] = 2
                    cnt_p0 += 1

            pal1 = prev_pal if cnt_p0 == cnt_p1 else (1 if cnt_p1 > cnt_p0 else 0)
            prev_pal = pal1
            bits = 0
            for bit in range(7):
                k = kinds[bit]
                if k == 0:
                    continue
                if k == 1:
                    bits |= (1 << bit)
                    continue
                is_odd = ((x0 + bit) & 1) == 1
                if pal1 == 0:
                    if (k == 2 and not is_odd) or (k == 3 and is_odd):
                        bits |= (1 << bit)
                else:
                    if (k == 4 and not is_odd) or (k == 5 and is_odd):
                        bits |= (1 << bit)
            hgr[base + col] = (pal1 << 7) | (bits & 0x7F)
    return bytes(hgr)


def make_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (280, 192), PAL["black"])
    return img, ImageDraw.Draw(img)


def hgr_vline(d: ImageDraw.ImageDraw, x: int, y0: int, y1: int, fill=PAL["white"]) -> None:
    """Trait vertical HGR (2 px si blanc pour eviter toute frange couleur)."""
    if fill == PAL["white"]:
        d.rectangle([x, y0, min(279, x + 1), y1], fill=fill)
    else:
        d.line([x, y0, x, y1], fill=fill)


def hgr_box(d: ImageDraw.ImageDraw, box, fill=None, outline=PAL["white"]) -> None:
    """Rectangle a bordure HGR propre (montants verticaux 2 px si blanc)."""
    x0, y0, x1, y1 = box
    if fill is not None:
        d.rectangle([x0, y0, x1, y1], fill=fill)
    if outline is not None:
        d.line([x0, y0, x1, y0], fill=outline)
        d.line([x0, y1, x1, y1], fill=outline)
        hgr_vline(d, x0, y0, y1, outline)
        hgr_vline(d, max(x0, x1 - (1 if outline == PAL["white"] else 0)), y0, y1, outline)


def hgr_half_rect(d: ImageDraw.ImageDraw, box, c1, c2=PAL["black"]) -> None:
    """Remplissage trame horizontale 50% (tons sombres nets sans moire ni surcout LZ)."""
    x0, y0, x1, y1 = box
    for y in range(y0, y1 + 1):
        col = c1 if (y & 1) == 0 else c2
        if col != PAL["black"]:
            d.line([x0, y, x1, y], fill=col)


def hgr_wood_rect(d: ImageDraw.ImageDraw, box, c_wood=PAL["orange"], outline=PAL["white"]) -> None:
    """Panneau bois texture HGR (veines horizontales regulieres optimisees LZ + chanfrein haut)."""
    x0, y0, x1, y1 = box
    d.rectangle([x0, y0, x1, y1], fill=c_wood)
    for y in range(y0 + 7, y1 - 1, 8):
        d.line([x0 + 2, y, x1 - 2, y], fill=PAL["black"])
    if outline is not None:
        hgr_box(d, [x0, y0, x1, y1], fill=None, outline=outline)
    d.line([x0 + 2, y0 + 1, x1 - 2, y0 + 1], fill=PAL["white"])


def draw_scene_frame(draw: ImageDraw.ImageDraw, title: str, accent="blue") -> None:
    """Cadre HGR soigne sur la zone 280x160 avec banniere pure-white."""
    hgr_box(draw, [0, 0, 279, 159], fill=PAL["black"], outline=PAL["white"])
    draw.rectangle([2, 1, 277, 15], fill=PAL[accent])
    for dy in (3, 7, 11):
        draw.rectangle([5, dy, 10, dy + 1], fill=PAL["white"])
        draw.rectangle([269, dy, 274, dy + 1], fill=PAL["white"])
    draw_centered_text(draw, 4, title, fill=PAL["white"], scale_x=2, bg=PAL["black"])
    draw.line([2, 15, 277, 15], fill=PAL["white"])
    draw.line([2, 16, 277, 16], fill=PAL["black"])


def draw_dither_rect(draw: ImageDraw.ImageDraw, box, c1, c2=None):
    """Remplit un rectangle en trame HGR propre."""
    if c2 is None:
        draw.rectangle(box, fill=c1)
        return
    hgr_half_rect(draw, box, c1, c2)


def draw_brick_wall(d: ImageDraw.ImageDraw, box, c_brick, c_mortar) -> None:
    """Mur en briques architectural HGR aligne sur octets (pas de 14 px, haute compression LZ)."""
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=c_brick)
    # Aligner les joints verticaux sur multiples de 7 px (frontieres d'octets HGR)
    x_align = ((x0 + 6) // 7) * 7
    for idx, y in enumerate(range(y0 + 7, y1, 8)):
        d.line([x0, y, x1, y], fill=c_mortar)
        off = 7 if (idx & 1) else 0
        for x in range(x_align + off, x1, 14):
            hgr_vline(d, x, max(y0, y - 7), y, c_mortar)


def draw_tiled_floor(d: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, c1, c2) -> None:
    """Sol damier a profondeur croissante aligne sur octets HGR (effet 3D + compression RLE/LZ maximale)."""
    h = max(1, y1 - y0)
    # 4 rangees de profondeur croissante, largeurs de dalles multiples de 7 px (14, 21, 28, 35)
    # Aligne les frontieres de rangees sur multiples de 8 pour optimiser la compression HGR LZ/RLE
    bands = [(1, 14), (1.5, 21), (2.2, 28), (3.1, 35)]
    tot = sum(w for w, _ in bands)
    ys = [y0]
    acc = 0.0
    for w, _ in bands[:-1]:
        acc += w
        y_raw = y0 + round(h * acc / tot)
        ys.append(min(y1 - 4, max(ys[-1] + 4, (y_raw + 4) & ~7)))
    ys.append(y1)
    mid = ((x0 + x1) // 14) * 7
    for r, (_, tw) in enumerate(bands):
        ya, yb = ys[r], ys[r + 1]
        if yb <= ya:
            continue
        # Centrer les dalles autour de mid par pas exacts de tw (multiples de 7 px)
        k_min = -((mid - x0 + tw - 1) // tw)
        k_max = (x1 - mid + tw - 1) // tw
        for c in range(k_min, k_max + 1):
            col = c1 if ((r + c) & 1) == 0 else c2
            if col == PAL["black"]:
                continue
            xa = max(x0, mid + c * tw)
            xb = min(x1, mid + (c + 1) * tw - 1)
            if xb >= xa:
                d.rectangle([xa, ya, xb, max(ya, yb - 1)], fill=col)
    d.line([x0, y0, x1, y0], fill=PAL["white"])


def _draw_room_persp(d: ImageDraw.ImageDraw, wall_y: int, lw: int, rw: int, c_side, c_trim=PAL["white"]) -> None:
    """Ajoute les murs lateraux en perspective (plafond + plinthes) a une scene."""
    d.polygon([(2, 17), (lw, 27), (lw, wall_y), (2, wall_y + 12)], fill=c_side)
    d.line([2, 17, lw, 27], fill=c_trim)
    d.line([2, wall_y + 12, lw, wall_y], fill=c_trim)
    hgr_vline(d, lw, 27, wall_y, c_trim)
    rx = 277 - rw
    d.polygon([(277, 17), (rx, 27), (rx, wall_y), (277, wall_y + 12)], fill=c_side)
    d.line([277, 17, rx, 27], fill=c_trim)
    d.line([277, wall_y + 12, rx, wall_y], fill=c_trim)
    hgr_vline(d, rx - 1, 27, wall_y, c_trim)


def _draw_skin_face(d: ImageDraw.ImageDraw, poly_pts, cx: int, cy: int, w_half: int, h_half: int) -> None:
    """Visage teint chaud HGR sans bordures blanches epaisses sur les joues."""
    d.polygon(poly_pts, fill=PAL["orange"], outline=PAL["black"])
    # Leger eclat sur l'arete du nez et le front
    d.rectangle([cx - 1, cy - 2, cx, cy + 1], fill=PAL["white"])


def _draw_francis(d: ImageDraw.ImageDraw, cx: int, desk_y: int) -> None:
    """Francis Perrin en portrait detaille a son bureau (R=9) tenant une photo Polaroid."""
    d.polygon([(cx - 24, desk_y - 35), (cx + 24, desk_y - 35), (cx + 26, desk_y), (cx - 26, desk_y)], fill=PAL["blue"], outline=PAL["white"])
    d.polygon([(cx - 8, desk_y - 35), (cx + 8, desk_y - 35), (cx, desk_y - 17)], fill=PAL["white"])
    d.line([cx - 13, desk_y - 30, cx - 12, desk_y - 2], fill=PAL["black"])
    d.line([cx + 13, desk_y - 30, cx + 12, desk_y - 2], fill=PAL["black"])
    # Cou + Visage expressif
    d.rectangle([cx - 5, desk_y - 42, cx + 5, desk_y - 35], fill=PAL["orange"])
    face = [(cx - 10, desk_y - 65), (cx + 10, desk_y - 65), (cx + 11, desk_y - 48), (cx + 6, desk_y - 41), (cx - 6, desk_y - 41), (cx - 11, desk_y - 48)]
    _draw_skin_face(d, face, cx, desk_y - 53, 10, 11)
    # Cheveux coiffes naturels avec reflet bleu
    d.polygon([(cx - 12, desk_y - 62), (cx + 12, desk_y - 62), (cx + 10, desk_y - 74), (cx - 3, desk_y - 75), (cx - 11, desk_y - 70)], fill=PAL["black"])
    d.line([cx - 7, desk_y - 70, cx + 6, desk_y - 70], fill=PAL["blue"])
    d.line([cx - 5, desk_y - 67, cx + 4, desk_y - 67], fill=PAL["blue"])
    # Sourcils, yeux (2px blancs + pupille), sourire
    d.line([cx - 8, desk_y - 59, cx - 3, desk_y - 59], fill=PAL["black"])
    d.line([cx + 3, desk_y - 59, cx + 8, desk_y - 59], fill=PAL["black"])
    d.rectangle([cx - 7, desk_y - 57, cx - 4, desk_y - 55], fill=PAL["white"])
    d.rectangle([cx + 4, desk_y - 57, cx + 7, desk_y - 55], fill=PAL["white"])
    d.point((cx - 5, desk_y - 56), fill=PAL["black"])
    d.point((cx + 5, desk_y - 56), fill=PAL["black"])
    d.line([cx - 4, desk_y - 46, cx + 4, desk_y - 47], fill=PAL["black"])
    # Bras tendu & main tenant la photo Polaroid
    d.polygon([(cx + 16, desk_y - 33), (cx + 28, desk_y - 18), (cx + 22, desk_y - 12), (cx + 12, desk_y - 24)], fill=PAL["blue"], outline=PAL["white"])
    d.ellipse([cx + 18, desk_y - 18, cx + 26, desk_y - 11], fill=PAL["orange"])
    hgr_box(d, [cx + 21, desk_y - 27, cx + 38, desk_y - 5], fill=PAL["white"], outline=PAL["black"])
    d.rectangle([cx + 24, desk_y - 24, cx + 35, desk_y - 13], fill=PAL["purple"])
    d.rectangle([cx + 27, desk_y - 21, cx + 32, desk_y - 16], fill=PAL["white"])


def _draw_michu(d: ImageDraw.ImageDraw, cx: int, counter_y: int) -> None:
    """Mme Michu bien detaillee derriere son guichet (R=4)."""
    d.polygon([(cx - 24, counter_y - 34), (cx + 24, counter_y - 34), (cx + 27, counter_y), (cx - 27, counter_y)], fill=PAL["purple"], outline=PAL["white"])
    for ky in range(counter_y - 28, counter_y, 6):
        d.line([cx - 20, ky, cx + 20, ky], fill=PAL["black"])
    d.polygon([(cx - 9, counter_y - 34), (cx + 9, counter_y - 34), (cx, counter_y - 14)], fill=PAL["white"])
    d.rectangle([cx - 2, counter_y - 21, cx + 2, counter_y - 18], fill=PAL["orange"])
    # Visage bienveillant + chignon argente + lunettes rondes
    d.rectangle([cx - 5, counter_y - 39, cx + 5, counter_y - 34], fill=PAL["orange"])
    face = [(cx - 10, counter_y - 61), (cx + 10, counter_y - 61), (cx + 11, counter_y - 45), (cx + 6, counter_y - 39), (cx - 6, counter_y - 39), (cx - 11, counter_y - 45)]
    _draw_skin_face(d, face, cx, counter_y - 50, 10, 10)
    d.ellipse([cx - 9, counter_y - 72, cx + 9, counter_y - 60], fill=PAL["white"], outline=PAL["black"])
    d.rectangle([cx - 12, counter_y - 61, cx - 9, counter_y - 52], fill=PAL["white"])
    d.rectangle([cx + 9, counter_y - 61, cx + 12, counter_y - 52], fill=PAL["white"])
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
    d.polygon([(cx - 22, desk_y - 30), (cx - 32, desk_y - 10), (cx - 16, desk_y - 5), (cx - 12, desk_y - 12)], fill=PAL["purple"], outline=PAL["black"])
    d.rectangle([cx - 17, desk_y - 9, cx - 12, desk_y - 5], fill=PAL["orange"])
    d.line([cx - 16, desk_y - 6, cx - 25, desk_y + 1], fill=PAL["orange"])
    d.line([cx - 15, desk_y - 6, cx - 24, desk_y + 1], fill=PAL["orange"])
    d.rectangle([cx - 4, desk_y - 39, cx + 4, desk_y - 34], fill=PAL["orange"])
    face = [(cx - 10, desk_y - 61), (cx + 10, desk_y - 61), (cx + 10, desk_y - 44), (cx + 5, desk_y - 38), (cx - 5, desk_y - 38), (cx - 10, desk_y - 44)]
    _draw_skin_face(d, face, cx, desk_y - 50, 10, 11)
    d.rectangle([cx - 12, desk_y - 58, cx - 9, desk_y - 48], fill=PAL["white"])
    d.rectangle([cx + 9, desk_y - 58, cx + 12, desk_y - 48], fill=PAL["white"])
    d.line([cx - 8, desk_y - 56, cx - 2, desk_y - 54], fill=PAL["black"])
    d.line([cx + 2, desk_y - 54, cx + 8, desk_y - 56], fill=PAL["black"])
    d.rectangle([cx - 8, desk_y - 52, cx - 1, desk_y - 47], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([cx + 1, desk_y - 52, cx + 8, desk_y - 47], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([cx - 4, desk_y - 43, cx + 4, desk_y - 41], fill=PAL["black"])


def _draw_obj_coin(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Piece de 5 Francs brillante et bien visible au sol (14x14)."""
    d.ellipse([x + 1, y + 2, x + 12, y + 12], fill=PAL["orange"], outline=PAL["white"])
    d.ellipse([x + 2, y + 2, x + 11, y + 12], outline=PAL["white"])
    d.rectangle([x + 5, y + 4, x + 8, y + 10], fill=PAL["white"])
    d.rectangle([x + 1, y + 1, x + 2, y + 2], fill=PAL["white"])
    d.rectangle([x + 11, y + 1, x + 12, y + 2], fill=PAL["white"])


def _draw_lucas_mini(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Miniature de Lucas sous le preau (vue plongeante, 16px) avec ombre."""
    d.ellipse([x + 2, y + 16, x + 12, y + 19], fill=PAL["black"])
    d.rectangle([x + 5, y + 1, x + 9, y + 4], fill=PAL["black"])
    d.rectangle([x + 5, y + 3, x + 9, y + 6], fill=PAL["orange"])
    d.rectangle([x + 4, y + 6, x + 10, y + 12], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([x + 4, y + 12, x + 6, y + 17], fill=PAL["blue"])
    d.rectangle([x + 8, y + 12, x + 10, y + 17], fill=PAL["blue"])
    d.rectangle([x + 3, y + 17, x + 6, y + 18], fill=PAL["white"])
    d.rectangle([x + 8, y + 17, x + 11, y + 18], fill=PAL["white"])


def _draw_klaus_mini(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Miniature de Gros Klaus vu depuis le 1er etage (21x20) avec ombre."""
    d.ellipse([x + 3, y + 16, x + 18, y + 19], fill=PAL["black"])
    d.rectangle([x + 6, y + 1, x + 14, y + 4], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([x + 7, y + 4, x + 13, y + 7], fill=PAL["orange"])
    d.rectangle([x + 3, y + 7, x + 17, y + 14], fill=PAL["purple"], outline=PAL["white"])
    d.line([x + 10, y + 7, x + 10, y + 13], fill=PAL["orange"])
    d.rectangle([x + 5, y + 14, x + 9, y + 18], fill=PAL["blue"])
    d.rectangle([x + 11, y + 14, x + 15, y + 18], fill=PAL["blue"])
    d.rectangle([x + 17, y + 10, x + 19, y + 17], fill=PAL["white"])


def _draw_casier_ouvert(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Porte ouverte du Casier 14 + cavite sombre (28x24)."""
    hgr_box(d, [x, y, x + 21, y + 23], fill=PAL["black"], outline=PAL["white"])
    d.line([x + 2, y + 12, x + 19, y + 12], fill=PAL["blue"])
    hgr_box(d, [x + 22, y + 1, x + 27, y + 22], fill=PAL["orange"], outline=PAL["white"])


def _draw_obj_calc(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Calculatrice de poche (14x12)."""
    hgr_box(d, [x + 1, y + 1, x + 12, y + 10], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([x + 4, y + 2, x + 9, y + 4], fill=PAL["green"])
    for ky in (6, 8):
        for kx in (4, 7):
            d.rectangle([x + kx, y + ky, x + kx + 1, y + ky], fill=PAL["white"])
    d.rectangle([x + 9, y + 8, x + 10, y + 9], fill=PAL["orange"])


def _draw_obj_cigs(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Paquet de cigarettes (14x10)."""
    d.rectangle([x + 4, y + 1, x + 5, y + 3], fill=PAL["white"])
    d.rectangle([x + 8, y + 1, x + 9, y + 3], fill=PAL["white"])
    hgr_box(d, [x + 2, y + 4, x + 11, y + 9], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([x + 4, y + 5, x + 9, y + 6], fill=PAL["white"])


def _draw_obj_blouse(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Blouse blanche bien dessinee sur cintre (28x28)."""
    d.line([x + 9, y + 3, x + 14, y + 1], fill=PAL["orange"])
    d.line([x + 14, y + 1, x + 19, y + 3], fill=PAL["orange"])
    d.rectangle([x + 13, y, x + 15, y + 1], fill=PAL["white"])
    d.polygon([
        (x + 8, y + 4), (x + 20, y + 4), (x + 25, y + 15), (x + 22, y + 17),
        (x + 19, y + 11), (x + 21, y + 26), (x + 7, y + 26), (x + 9, y + 11),
        (x + 6, y + 17), (x + 3, y + 15),
    ], fill=PAL["white"], outline=PAL["blue"])
    d.line([x + 14, y + 6, x + 14, y + 25], fill=PAL["black"])
    d.rectangle([x + 9, y + 16, x + 12, y + 20], outline=PAL["blue"])
    d.rectangle([x + 16, y + 16, x + 19, y + 20], outline=PAL["blue"])


def _draw_lucas_72(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Grand sprite detaille de Lucas (42x72) avec ombre au sol et proportions realistes."""
    cx = x + 21
    fy = y + 71
    # Ombre au sol
    d.ellipse([cx - 14, fy - 3, cx + 14, fy], fill=PAL["black"])
    # Jean & baskets blanches
    d.polygon([(cx - 9, fy - 26), (cx - 2, fy - 26), (cx - 4, fy - 5), (cx - 10, fy - 5)], fill=PAL["blue"], outline=PAL["black"])
    d.polygon([(cx + 2, fy - 26), (cx + 9, fy - 26), (cx + 10, fy - 5), (cx + 4, fy - 5)], fill=PAL["blue"], outline=PAL["black"])
    d.rectangle([cx - 12, fy - 5, cx - 3, fy - 1], fill=PAL["white"])
    d.rectangle([cx + 3, fy - 5, cx + 12, fy - 1], fill=PAL["white"])
    # Blouson de lyceen + col + fermeture + bras & mains
    d.polygon([(cx - 13, fy - 50), (cx + 13, fy - 50), (cx + 11, fy - 26), (cx - 11, fy - 26)], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([cx - 1, fy - 48, cx, fy - 27], fill=PAL["white"])
    d.polygon([(cx - 13, fy - 49), (cx - 19, fy - 31), (cx - 14, fy - 29), (cx - 10, fy - 42)], fill=PAL["purple"], outline=PAL["black"])
    d.polygon([(cx + 13, fy - 49), (cx + 19, fy - 31), (cx + 14, fy - 29), (cx + 10, fy - 42)], fill=PAL["purple"], outline=PAL["black"])
    d.ellipse([cx - 19, fy - 32, cx - 14, fy - 27], fill=PAL["orange"])
    d.ellipse([cx + 14, fy - 32, cx + 19, fy - 27], fill=PAL["orange"])
    # Cou + Visage + cheveux naturels avec reflet bleu
    d.rectangle([cx - 3, fy - 54, cx + 3, fy - 50], fill=PAL["orange"])
    face = [(cx - 7, fy - 65), (cx + 7, fy - 65), (cx + 7, fy - 56), (cx + 3, fy - 52), (cx - 3, fy - 52), (cx - 7, fy - 56)]
    _draw_skin_face(d, face, cx, fy - 59, 7, 6)
    d.polygon([(cx - 8, fy - 64), (cx + 8, fy - 64), (cx + 7, fy - 71), (cx - 2, fy - 71), (cx - 8, fy - 68)], fill=PAL["black"])
    d.line([cx - 5, fy - 68, cx + 5, fy - 68], fill=PAL["blue"])
    d.rectangle([cx - 5, fy - 62, cx - 4, fy - 61], fill=PAL["white"])
    d.rectangle([cx + 4, fy - 62, cx + 5, fy - 61], fill=PAL["white"])
    d.line([cx - 3, fy - 56, cx + 3, fy - 56], fill=PAL["black"])


def _draw_obj_carnet(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Carnet bleu du GAG (14x12)."""
    hgr_box(d, [x + 1, y + 1, x + 12, y + 10], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([x + 3, y + 2, x + 4, y + 9], fill=PAL["orange"])
    d.line([x + 6, y + 4, x + 10, y + 4], fill=PAL["white"])
    d.line([x + 6, y + 7, x + 10, y + 7], fill=PAL["white"])


def _draw_obj_petard(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Gros petard rouge avec meche et etincelle (14x10)."""
    hgr_box(d, [x + 1, y + 4, x + 10, y + 8], fill=PAL["orange"], outline=PAL["white"])
    d.line([x + 10, y + 5, x + 12, y + 2], fill=PAL["white"])
    d.rectangle([x + 11, y + 1, x + 12, y + 2], fill=PAL["green"])


def _draw_klaus_76(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Grand sprite massif de Gros Klaus (49x76) barrant le sas du labo."""
    cx = x + 24
    fy = y + 75
    # Jambes & bottes
    d.rectangle([cx - 11, fy - 24, cx - 2, fy - 5], fill=PAL["blue"])
    d.rectangle([cx + 2, fy - 24, cx + 11, fy - 5], fill=PAL["blue"])
    hgr_box(d, [cx - 14, fy - 5, cx - 2, fy], fill=PAL["black"], outline=PAL["white"])
    hgr_box(d, [cx + 2, fy - 5, cx + 14, fy], fill=PAL["black"], outline=PAL["white"])
    # Manteau violet massif + plastron + cravate + ceinture
    d.polygon([(cx - 18, fy - 52), (cx + 18, fy - 52), (cx + 15, fy - 24), (cx - 15, fy - 24)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(cx - 5, fy - 52), (cx + 5, fy - 52), (cx, fy - 35)], fill=PAL["white"])
    d.rectangle([cx - 1, fy - 50, cx + 1, fy - 37], fill=PAL["orange"])
    hgr_box(d, [cx - 15, fy - 29, cx + 15, fy - 25], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([cx - 2, fy - 28, cx + 2, fy - 26], fill=PAL["white"])
    # Bras + baton
    d.polygon([(cx - 18, fy - 50), (cx - 23, fy - 32), (cx - 18, fy - 30), (cx - 15, fy - 44)], fill=PAL["purple"], outline=PAL["black"])
    d.polygon([(cx + 18, fy - 50), (cx + 23, fy - 33), (cx + 18, fy - 31), (cx + 15, fy - 44)], fill=PAL["purple"], outline=PAL["black"])
    d.ellipse([cx - 23, fy - 33, cx - 18, fy - 28], fill=PAL["orange"])
    d.ellipse([cx + 18, fy - 34, cx + 23, fy - 29], fill=PAL["orange"])
    d.rectangle([cx + 21, fy - 29, cx + 23, fy - 14], fill=PAL["white"])
    # Tete froncee + moustache + casquette
    d.rectangle([cx - 4, fy - 56, cx + 4, fy - 52], fill=PAL["orange"])
    face = [(cx - 9, fy - 69), (cx + 9, fy - 69), (cx + 9, fy - 58), (cx + 5, fy - 54), (cx - 5, fy - 54), (cx - 9, fy - 58)]
    _draw_skin_face(d, face, cx, fy - 61, 9, 7)
    d.line([cx - 7, fy - 65, cx - 2, fy - 63], fill=PAL["black"])
    d.line([cx + 2, fy - 63, cx + 7, fy - 65], fill=PAL["black"])
    d.rectangle([cx - 5, fy - 62, cx - 4, fy - 61], fill=PAL["white"])
    d.rectangle([cx + 4, fy - 62, cx + 5, fy - 61], fill=PAL["white"])
    d.rectangle([cx - 5, fy - 58, cx + 5, fy - 56], fill=PAL["black"])
    d.polygon([(cx - 11, fy - 69), (cx + 11, fy - 69), (cx + 9, fy - 75), (cx - 9, fy - 75)], fill=PAL["blue"], outline=PAL["white"])
    hgr_box(d, [cx - 12, fy - 70, cx + 13, fy - 68], fill=PAL["black"], outline=PAL["white"])


def _draw_armoire_ouverte(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Interieur de l'armoire blindee deverrouillee (28x24)."""
    hgr_box(d, [x, y, x + 21, y + 23], fill=PAL["black"], outline=PAL["white"])
    d.line([x + 2, y + 20, x + 19, y + 20], fill=PAL["green"])
    hgr_box(d, [x + 22, y + 1, x + 27, y + 22], fill=PAL["blue"], outline=PAL["white"])


def _draw_obj_poison(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Fiole de poison avec bouchon et liquide vert (14x14)."""
    d.rectangle([x + 5, y + 1, x + 8, y + 3], fill=PAL["orange"])
    d.rectangle([x + 5, y + 4, x + 8, y + 6], fill=PAL["white"])
    d.polygon([(x + 5, y + 6), (x + 8, y + 6), (x + 12, y + 13), (x + 1, y + 13)], fill=PAL["green"], outline=PAL["white"])
    d.rectangle([x + 5, y + 9, x + 8, y + 11], fill=PAL["white"])


def generate_scenes() -> tuple[dict[str, bytes], list[dict]]:
    """Genere GAG.PIC + ROOM1..ROOM10 (280x160 HGR) et les 13 sprites dynamiques."""
    scenes = {}
    sprite_specs = [None] * 13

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

    # 0. GAG.PIC - Ecran titre plein ecran 280x192 (zone y=152..155 reservee pour MUSIC.BIN)
    img, d = make_canvas()
    hgr_box(d, [0, 0, 279, 191], fill=PAL["black"], outline=PAL["white"])
    hgr_box(d, [6, 5, 273, 186], fill=None, outline=PAL["orange"])
    hgr_box(d, [14, 11, 265, 31], fill=PAL["blue"], outline=PAL["white"])
    draw_centered_text(d, 17, "G.A.G. - GANG ANTI-GERARD", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    # Tourelles St-Joseph laterales
    for sx in (18, 240):
        hgr_box(d, [sx, 48, sx + 22, 84], fill=PAL["blue"], outline=PAL["white"])
        d.polygon([(sx, 48), (sx + 11, 37), (sx + 22, 48)], fill=PAL["orange"])
        d.rectangle([sx + 8, 56, sx + 14, 70], fill=PAL["white"])
    # Logo 3D "GAG" lisse et massif avec ombre portee
    letters = {
        "G": ["01110", "10000", "10111", "10001", "01110"],
        "A": ["01110", "10001", "11111", "10001", "10001"],
    }
    colors = [PAL["purple"], PAL["orange"], PAL["green"]]
    shadows = [PAL["green"], PAL["blue"], PAL["purple"]]
    for idx, ch in enumerate("GAG"):
        ox = 66 + idx * 54
        oy = 42
        pat = letters[ch]
        for r_i, row in enumerate(pat):
            for c_i, bit in enumerate(row):
                if bit == "1":
                    bx, by = ox + c_i * 8, oy + r_i * 8
                    d.rectangle([bx + 2, by + 2, bx + 9, by + 9], fill=shadows[idx])
        for r_i, row in enumerate(pat):
            for c_i, bit in enumerate(row):
                if bit == "1":
                    bx, by = ox + c_i * 8, oy + r_i * 8
                    d.rectangle([bx, by, bx + 7, by + 7], fill=colors[idx])
    d.line([20, 92, 259, 92], fill=PAL["white"])
    d.line([20, 94, 259, 94], fill=PAL["orange"])
    draw_centered_text(d, 102, "COLLEGE ST-JOSEPH DE REIMS", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_centered_text(d, 120, "MISSION : FAIRE LA PEAU A GERARD !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.line([38, 149, 241, 149], fill=PAL["white"])
    d.line([38, 158, 241, 158], fill=PAL["white"])
    hgr_box(d, [40, 163, 239, 181], fill=PAL["purple"], outline=PAL["white"])
    draw_centered_text(d, 169, "APPUYEZ SUR UNE TOUCHE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["GAG.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 1. ROOM1.PIC - Equipe Six (perspective 3D + fenetre Ouest + tableau + 2 pupitres + piece 5F)
    img, d = make_canvas()
    draw_scene_frame(d, "1: EQUIPE SIX", "blue")
    draw_brick_wall(d, [28, 27, 251, 114], PAL["black"], PAL["blue"])
    _draw_room_persp(d, wall_y=114, lw=28, rw=28, c_side=PAL["black"])
    draw_tiled_floor(d, 4, 114, 275, 156, PAL["black"], PAL["purple"])
    d.polygon([(4, 26), (24, 34), (24, 104), (4, 112)], fill=PAL["blue"])
    d.line([4, 26, 24, 34], fill=PAL["white"])
    d.line([24, 104, 4, 112], fill=PAL["white"])
    d.line([4, 68, 24, 68], fill=PAL["white"])
    hgr_vline(d, 14, 30, 108, PAL["white"])
    draw_hgr_text(d, 6, 19, "FENETRE(O)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [68, 28, 174, 74], fill=PAL["green"], outline=PAL["white"])
    d.line([68, 75, 174, 75], fill=PAL["orange"])
    draw_hgr_text(d, 78, 36, "EQUIPE SIX", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 78, 52, "PERM -> (N)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [184, 36, 222, 114], fill=PAL["blue"], outline=PAL["white"])
    hgr_box(d, [190, 44, 216, 72], fill=PAL["black"], outline=PAL["white"])
    d.rectangle([215, 76, 218, 80], fill=PAL["white"])
    draw_hgr_text(d, 174, 24, "PERM(N)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.polygon([(252, 34), (274, 26), (274, 134), (252, 120)], fill=PAL["orange"])
    d.line([252, 34, 274, 26], fill=PAL["white"])
    d.line([252, 120, 274, 134], fill=PAL["white"])
    hgr_vline(d, 252, 34, 120, PAL["white"])
    d.rectangle([255, 76, 258, 81], fill=PAL["white"])
    draw_hgr_text(d, 228, 22, "COUL(E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    for px in (42, 119):
        hgr_box(d, [px, 95, px + 56, 102], fill=PAL["orange"], outline=PAL["white"])
        hgr_wood_rect(d, [px - 2, 103, px + 58, 111], PAL["orange"], outline=PAL["white"])
        hgr_vline(d, px + 2, 111, 138, PAL["white"])
        hgr_vline(d, px + 52, 111, 138, PAL["white"])
    capture_sprite(0, img, _draw_obj_coin, x_byte=22, y0=120, w_bytes=2, h_rows=14)
    scenes["ROOM1.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 2. ROOM2.PIC - Vue plongeante depuis la fenetre du 1er etage
    img, d = make_canvas()
    draw_scene_frame(d, "2: FENETRE (1ER ETAGE)", "green")
    d.rectangle([28, 18, 251, 46], fill=PAL["blue"])
    d.ellipse([54, 23, 86, 33], fill=PAL["white"])
    d.ellipse([128, 21, 158, 30], fill=PAL["white"])
    d.ellipse([212, 22, 234, 40], fill=PAL["orange"], outline=PAL["white"])
    draw_tiled_floor(d, 28, 46, 251, 132, PAL["black"], PAL["green"])
    d.polygon([(28, 42), (122, 42), (110, 70), (28, 70)], fill=PAL["orange"])
    d.line([28, 70, 110, 70], fill=PAL["white"])
    d.line([110, 70, 122, 42], fill=PAL["white"])
    for px in (40, 72, 102):
        hgr_vline(d, px, 70, 86, PAL["white"])
    draw_hgr_text(d, 44, 52, "PREAU", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.polygon([(166, 46), (176, 36), (234, 36), (242, 46)], fill=PAL["orange"], outline=PAL["white"])
    hgr_box(d, [168, 46, 240, 86], fill=PAL["purple"], outline=PAL["white"])
    hgr_box(d, [188, 62, 214, 86], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 174, 48, "LABO BAS", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_brick_wall(d, [4, 18, 27, 132], PAL["orange"], PAL["black"])
    draw_brick_wall(d, [252, 18, 275, 132], PAL["orange"], PAL["black"])
    hgr_box(d, [26, 18, 253, 132], fill=None, outline=PAL["white"])
    hgr_wood_rect(d, [4, 132, 275, 156], PAL["orange"], outline=PAL["white"])
    draw_centered_text(d, 141, "VUE PLONGEANTE SUR LA COUR", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(12, img, _draw_lucas_mini, x_byte=9, y0=86, w_bytes=2, h_rows=20)
    capture_sprite(1, img, _draw_klaus_mini, x_byte=25, y0=90, w_bytes=3, h_rows=20)
    scenes["ROOM2.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 3. ROOM3.PIC - Couloir 1ere Division
    img, d = make_canvas()
    draw_scene_frame(d, "3: COULOIR 1ERE DIV", "purple")
    draw_brick_wall(d, [4, 18, 275, 118], PAL["black"], PAL["purple"])
    draw_tiled_floor(d, 4, 118, 275, 156, PAL["black"], PAL["blue"])
    for idx, x0 in enumerate((12, 34, 56)):
        col = PAL["blue"] if idx < 2 else PAL["purple"]
        hgr_box(d, [x0, 44, x0 + 21, 118], fill=col, outline=PAL["white"])
        d.line([x0 + 4, 49, x0 + 17, 49], fill=PAL["white"])
        d.line([x0 + 4, 52, x0 + 17, 52], fill=PAL["black"])
        d.rectangle([x0 + 17, 81, x0 + 19, 85], fill=PAL["orange"])
    draw_hgr_text(d, 56, 32, "N14", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [90, 34, 144, 74], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([95, 40, 117, 64], fill=PAL["white"])
    d.rectangle([121, 42, 139, 66], fill=PAL["white"])
    d.line([98, 46, 114, 46], fill=PAL["black"])
    d.line([98, 52, 113, 52], fill=PAL["black"])
    d.line([124, 48, 136, 48], fill=PAL["black"])
    draw_hgr_text(d, 90, 22, "PANNEAU", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_wood_rect(d, [154, 40, 206, 118], PAL["orange"], outline=PAL["white"])
    hgr_box(d, [164, 48, 196, 72], fill=PAL["blue"], outline=PAL["white"])
    d.line([168, 52, 176, 60], fill=PAL["white"])
    d.rectangle([197, 84, 201, 88], fill=PAL["white"])
    draw_hgr_text(d, 156, 24, "S.108(N)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [220, 38, 266, 98], fill=PAL["green"], outline=PAL["white"])
    hgr_box(d, [226, 46, 260, 96], fill=PAL["black"], outline=PAL["white"])
    draw_hgr_text(d, 220, 24, "LOGE(E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    for i in range(4):
        hgr_box(d, [216 + i * 10, 114 + i * 8, 272, 120 + i * 8], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 214, 102, "COUR(S)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(2, img, _draw_casier_ouvert, x_byte=8, y0=56, w_bytes=4, h_rows=24, no_bg=True)
    open_r3 = img.copy()
    _draw_casier_ouvert(ImageDraw.Draw(open_r3), 8 * 7, 56)
    capture_sprite(3, open_r3, _draw_obj_calc, x_byte=8, y0=60, w_bytes=2, h_rows=12)
    capture_sprite(4, open_r3, _draw_obj_cigs, x_byte=10, y0=64, w_bytes=2, h_rows=10)
    scenes["ROOM3.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 4. ROOM4.PIC - Loge de Mme Michu (lambris bas + guichet + tableau cles + vestiaire)
    img, d = make_canvas()
    draw_scene_frame(d, "4: LOGE MME MICHU", "orange")
    d.line([4, 88, 275, 88], fill=PAL["orange"])
    d.rectangle([4, 89, 275, 118], fill=PAL["orange"])
    d.line([4, 102, 275, 102], fill=PAL["black"])
    draw_tiled_floor(d, 4, 118, 275, 156, PAL["black"], PAL["purple"])
    hgr_wood_rect(d, [18, 30, 186, 140], PAL["orange"], outline=PAL["white"])
    hgr_box(d, [30, 38, 174, 110], fill=PAL["black"], outline=PAL["white"])
    hgr_box(d, [40, 44, 68, 72], fill=PAL["blue"], outline=PAL["white"])
    for ky in (50, 62):
        for kx in (46, 54, 62):
            d.rectangle([kx, ky, kx + 2, ky + 4], fill=PAL["orange"])
    _draw_michu(d, 108, 110)
    hgr_box(d, [24, 108, 180, 116], fill=PAL["white"], outline=PAL["black"])
    d.line([(146, 101), (140, 96), (142, 103)], fill=PAL["white"])
    d.ellipse([146, 97, 162, 108], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([151, 94, 157, 97], fill=PAL["white"])
    d.rectangle([152, 86, 153, 91], fill=PAL["white"])
    draw_hgr_text(d, 66, 20, "MME MICHU", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [196, 46, 268, 96], fill=PAL["black"], outline=PAL["white"])
    d.line([204, 54, 260, 54], fill=PAL["white"])
    for hx in (214, 230, 246):
        d.rectangle([hx, 52, hx + 3, 58], fill=PAL["orange"])
    draw_hgr_text(d, 200, 32, "VESTIAIRE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(5, img, _draw_obj_blouse, x_byte=31, y0=62, w_bytes=4, h_rows=28)
    scenes["ROOM4.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 5. ROOM5.PIC - Cour & Preau
    img, d = make_canvas()
    draw_scene_frame(d, "5: COUR & PREAU", "orange")
    hgr_box(d, [8, 20, 24, 148], fill=PAL["purple"], outline=PAL["white"])
    hgr_box(d, [254, 20, 270, 148], fill=PAL["purple"], outline=PAL["white"])
    draw_brick_wall(d, [30, 30, 198, 130], PAL["orange"], PAL["black"])
    hgr_box(d, [30, 30, 198, 130], fill=None, outline=PAL["white"])
    for wx in (44, 84, 152):
        hgr_box(d, [wx, 42, wx + 24, 78], fill=PAL["blue"], outline=PAL["white"])
        d.line([wx + 2, 60, wx + 22, 60], fill=PAL["white"])
        hgr_vline(d, wx + 12, 42, 78, PAL["white"])
    draw_tiled_floor(d, 24, 130, 254, 156, PAL["black"], PAL["green"])
    hgr_box(d, [40, 121, 64, 136], fill=PAL["orange"], outline=PAL["white"])
    d.polygon([(40, 121), (64, 121), (60, 129), (44, 129)], fill=PAL["purple"], outline=PAL["white"])
    d.rectangle([50, 127, 53, 130], fill=PAL["white"])
    draw_hgr_text(d, 28, 108, "CARTABLE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [206, 44, 246, 130], fill=PAL["green"], outline=PAL["white"])
    hgr_box(d, [214, 52, 238, 82], fill=PAL["blue"], outline=PAL["white"])
    d.rectangle([210, 88, 214, 92], fill=PAL["white"])
    draw_hgr_text(d, 176, 24, "SCIENCES(E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    capture_sprite(6, img, _draw_lucas_72, x_byte=18, y0=68, w_bytes=6, h_rows=72)
    sprite_specs[6]["x_alt"] = 2
    sprite_specs[6]["y_alt"] = 70
    capture_sprite(7, img, _draw_obj_carnet, x_byte=3, y0=132, w_bytes=2, h_rows=12)
    capture_sprite(8, img, _draw_obj_petard, x_byte=10, y0=133, w_bytes=2, h_rows=10)
    scenes["ROOM5.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 6. ROOM6.PIC - Salle 108 : Classe de M. Gerard
    img, d = make_canvas()
    draw_scene_frame(d, "6: SALLE 108 (GERARD)", "purple")
    # Lambris bas sobre et sol classe en lames paralleles
    d.line([4, 96, 275, 96], fill=PAL["purple"])
    d.line([4, 114, 275, 114], fill=PAL["white"])
    d.line([4, 128, 275, 128], fill=PAL["blue"])
    d.line([4, 144, 275, 144], fill=PAL["blue"])
    hgr_box(d, [63, 18, 265, 54], fill=PAL["green"], outline=PAL["white"])
    d.line([63, 55, 265, 55], fill=PAL["orange"])
    draw_hgr_text(d, 78, 22, "TO BE / WAS / BEEN", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 96, 37, "ZERO POINTE !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [7, 26, 56, 144], fill=PAL["black"], outline=PAL["white"])
    _draw_gerard(d, 152, 118)
    hgr_box(d, [70, 118, 244, 150], fill=PAL["orange"], outline=PAL["white"])
    d.line([72, 124, 242, 124], fill=PAL["white"])
    hgr_box(d, [84, 108, 112, 117], fill=PAL["white"], outline=PAL["black"])
    d.line([88, 112, 108, 112], fill=PAL["black"])
    d.line([198, 117, 218, 117], fill=PAL["white"])
    hgr_box(d, [201, 106, 215, 116], fill=PAL["white"], outline=PAL["blue"])
    d.rectangle([205, 97, 206, 102], fill=PAL["white"])
    d.rectangle([211, 96, 212, 101], fill=PAL["white"])
    draw_hgr_text(d, 189, 129, "TASSE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["ROOM6.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 7. ROOM7.PIC - Aile des Sciences
    img, d = make_canvas()
    draw_scene_frame(d, "7: AILE DES SCIENCES", "blue")
    draw_brick_wall(d, [4, 18, 275, 116], PAL["black"], PAL["blue"])
    _draw_room_persp(d, wall_y=116, lw=24, rw=24, c_side=PAL["black"])
    draw_tiled_floor(d, 4, 116, 275, 156, PAL["black"], PAL["green"])
    hgr_box(d, [24, 40, 84, 82], fill=PAL["black"], outline=PAL["orange"])
    hgr_box(d, [26, 42, 82, 80], fill=None, outline=PAL["white"])
    draw_hgr_text(d, 34, 49, "LABO:", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 32, 63, "BLOUSE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [96, 32, 184, 116], fill=PAL["green"], outline=PAL["white"])
    hgr_vline(d, 140, 32, 116, PAL["white"])
    hgr_box(d, [106, 42, 134, 74], fill=PAL["blue"], outline=PAL["white"])
    hgr_box(d, [146, 42, 174, 74], fill=PAL["blue"], outline=PAL["white"])
    draw_hgr_text(d, 110, 20, "LABO (E)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [216, 76, 232, 110], fill=PAL["orange"], outline=PAL["white"])
    d.rectangle([221, 68, 227, 76], fill=PAL["white"])
    d.line([216, 72, 212, 92], fill=PAL["white"])
    capture_sprite(9, img, _draw_klaus_76, x_byte=17, y0=46, w_bytes=7, h_rows=76, no_bg=True)
    scenes["ROOM7.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 8. ROOM8.PIC - Labo de Chimie
    img, d = make_canvas()
    draw_scene_frame(d, "8: LABO DE CHIMIE", "green")
    draw_brick_wall(d, [4, 18, 275, 110], PAL["black"], PAL["blue"])
    hgr_box(d, [18, 34, 112, 92], fill=PAL["blue"], outline=PAL["white"])
    d.line([18, 63, 112, 63], fill=PAL["white"])
    for fx, fc in ((26, PAL["purple"]), (48, PAL["orange"]), (70, PAL["purple"]), (92, PAL["green"])):
        hgr_box(d, [fx, 46, fx + 10, 62], fill=fc, outline=PAL["white"])
        d.rectangle([fx + 3, 42, fx + 7, 46], fill=PAL["white"])
    for fx in (32, 60, 86):
        hgr_box(d, [fx, 72, fx + 12, 90], fill=PAL["black"], outline=PAL["white"])
    draw_hgr_text(d, 34, 96, "REACTIFS", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_box(d, [176, 44, 246, 98], fill=PAL["purple"], outline=PAL["white"])
    hgr_box(d, [182, 56, 209, 79], fill=PAL["blue"], outline=PAL["white"])
    hgr_box(d, [218, 56, 238, 76], fill=PAL["black"], outline=PAL["white"])
    for ky in (60, 66, 72):
        for kx in (222, 228, 234):
            d.point((kx, ky), fill=PAL["white"])
    draw_hgr_text(d, 174, 30, "COFFRE CODE", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    hgr_wood_rect(d, [14, 110, 265, 152], PAL["orange"], outline=PAL["white"])
    for dx in (24, 104, 184):
        hgr_box(d, [dx, 120, dx + 56, 142], fill=None, outline=PAL["white"])
        d.rectangle([dx + 24, 129, dx + 32, 132], fill=PAL["white"])
    d.rectangle([120, 98, 128, 110], fill=PAL["white"])
    d.polygon([(121, 98), (127, 98), (124, 84)], fill=PAL["blue"])
    d.polygon([(142, 110), (166, 110), (158, 86), (150, 86)], fill=PAL["green"], outline=PAL["white"])
    d.line([144, 108, 151, 88], fill=PAL["white"])
    capture_sprite(10, img, _draw_armoire_ouverte, x_byte=26, y0=56, w_bytes=4, h_rows=24, no_bg=True)
    open_r8 = img.copy()
    _draw_armoire_ouverte(ImageDraw.Draw(open_r8), 26 * 7, 56)
    capture_sprite(11, open_r8, _draw_obj_poison, x_byte=27, y0=64, w_bytes=2, h_rows=14)
    scenes["ROOM8.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 9. ROOM9.PIC - Salle de Permanence
    img, d = make_canvas()
    draw_scene_frame(d, "9: PERMANENCE (FRANCIS)", "blue")
    draw_brick_wall(d, [24, 27, 253, 114], PAL["black"], PAL["blue"])
    _draw_room_persp(d, wall_y=114, lw=24, rw=24, c_side=PAL["black"])
    draw_tiled_floor(d, 4, 114, 275, 156, PAL["black"], PAL["purple"])
    hgr_box(d, [26, 30, 80, 86], fill=PAL["blue"], outline=PAL["white"])
    hgr_vline(d, 52, 30, 86, PAL["white"])
    d.line([26, 58, 80, 58], fill=PAL["white"])
    d.ellipse([34, 36, 48, 44], fill=PAL["white"])
    hgr_box(d, [214, 34, 234, 54], fill=PAL["white"], outline=PAL["black"])
    d.line([224, 44, 224, 37], fill=PAL["black"])
    d.line([224, 44, 231, 44], fill=PAL["black"])
    _draw_francis(d, 154, 114)
    hgr_wood_rect(d, [88, 114, 224, 148], PAL["orange"], outline=PAL["white"])
    hgr_box(d, [98, 104, 122, 114], fill=PAL["green"], outline=PAL["white"])
    hgr_box(d, [100, 98, 120, 104], fill=PAL["white"], outline=PAL["black"])
    draw_hgr_text(d, 116, 22, "FRANCIS (5F)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 206, 136, "SORTIE(S)", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["ROOM9.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # 10. ROOM10.PIC - Sortie triomphale devant le portail St-Joseph et sa chapelle
    img, d = make_canvas()
    draw_scene_frame(d, "10: VICTOIRE !", "orange")
    d.rectangle([4, 18, 275, 100], fill=PAL["blue"])
    d.ellipse([126, 44, 166, 80], fill=PAL["orange"], outline=PAL["white"])
    d.polygon([(74, 100), (74, 68), (94, 52), (114, 68), (114, 100)], fill=PAL["purple"], outline=PAL["white"])
    d.polygon([(90, 52), (94, 35), (98, 52)], fill=PAL["white"])
    draw_tiled_floor(d, 4, 100, 275, 156, PAL["black"], PAL["green"])
    for x in range(18, 62, 10):
        hgr_vline(d, x, 42, 134, PAL["white"])
    d.line([14, 52, 62, 52], fill=PAL["orange"])
    d.line([14, 122, 62, 122], fill=PAL["orange"])
    for x in range(214, 258, 10):
        hgr_vline(d, x, 42, 134, PAL["white"])
    d.line([212, 52, 260, 52], fill=PAL["orange"])
    d.line([212, 122, 260, 122], fill=PAL["orange"])
    for fx, fy in ((46, 30), (232, 32), (192, 42)):
        d.rectangle([fx - 3, fy, fx + 3, fy + 1], fill=PAL["white"])
        d.rectangle([fx, fy - 3, fx + 1, fy + 3], fill=PAL["white"])
    draw_centered_text(d, 21, "MISSION ACCOMPLIE !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_centered_text(d, 118, "VIVE LE G.A.G. !", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    scenes["ROOM10.PIC"] = lz_compress(image_to_hgr_bytes(img))

    # PLAN.PIC - Plan graphique interactif du College St-Joseph (zone 280x160)
    img, d = make_canvas()
    d.rectangle([0, 0, 279, 14], fill=PAL["blue"])
    d.line([0, 15, 279, 15], fill=PAL["white"])
    draw_centered_text(d, 4, "PLAN DU COLLEGE ST-JOSEPH", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    col_x = [7, 63, 119, 175, 231]
    row_y = [22, 68, 114]
    # Passages horizontaux (entre colonnes adjacentes)
    for c1, r in ((0, 1), (1, 1), (2, 1), (2, 2), (3, 2)):
        px0 = col_x[c1] + 42
        px1 = col_x[c1 + 1] - 1
        cy = row_y[r] + 16
        d.line([px0, cy - 2, px1, cy - 2], fill=PAL["white"])
        d.line([px0, cy + 2, px1, cy + 2], fill=PAL["white"])
    # Passages verticaux (entre rangees adjacentes)
    for c, r1 in ((1, 0), (2, 0), (2, 1)):
        cx = col_x[c] + 21
        py0 = row_y[r1] + 32
        py1 = row_y[r1 + 1] - 1
        hgr_vline(d, cx - 2, py0, py1, PAL["white"])
        hgr_vline(d, cx + 2, py0, py1, PAL["white"])
    # Cartes des 9 salles (alignees par octets: 42x32 px)
    rooms_map = [
        (9, 1, 0, "blue",   "9:PRM"),
        (6, 2, 0, "orange", "6:108"),
        (2, 0, 1, "green",  "2:FEN"),
        (1, 1, 1, "blue",   "1:EQ6"),
        (3, 2, 1, "blue",   "3:COU"),
        (4, 3, 1, "orange", "4:LOG"),
        (5, 2, 2, "green",  "5:PRE"),
        (7, 3, 2, "purple", "7:SCI"),
        (8, 4, 2, "green",  "8:LAB"),
    ]
    for _rid, c, r, cname, lbl in rooms_map:
        x0, y0 = col_x[c], row_y[r]
        x1, y1 = x0 + 41, y0 + 31
        hgr_box(d, [x0, y0, x1, y1], fill=PAL["black"], outline=PAL["white"])
        d.rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 7], fill=PAL[cname])
        d.line([x0 + 1, y0 + 8, x1 - 1, y0 + 8], fill=PAL["white"])
        tw = _measure_hgr_text(lbl, 1)
        draw_hgr_text(d, x0 + max(3, (42 - tw) // 2), y0 + 15, lbl, fill=PAL["white"], scale_x=1, bg=PAL["black"])
    # Rose des vents N/S/E/O en bas a gauche (espace libre sous 2:FEN)
    hgr_box(d, [14, 112, 84, 152], fill=PAL["black"], outline=PAL["white"])
    draw_hgr_text(d, 46, 115, "N", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 46, 143, "S", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 20, 129, "O", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    draw_hgr_text(d, 72, 129, "E", fill=PAL["white"], scale_x=1, bg=PAL["black"])
    d.rectangle([48, 124, 49, 141], fill=PAL["white"])
    d.rectangle([34, 132, 63, 133], fill=PAL["white"])
    scenes["PLAN.PIC"] = lz_compress(image_to_hgr_bytes(img))

    return scenes, sprite_specs


SLIDESHOW_PHOTOS = [
    ("01_facade_cour_honneur_horloge.jpg", "COUR D'HONNEUR ST-JOSEPH REIMS"),
    ("02_facade_institution_saint_joseph.jpg", "INSTITUTION SAINT-JOSEPH"),
    ("03_facade_historique_rue_de_venise.jpg", "FACADE RUE DE VENISE"),
    ("04_grande_cour_et_batiment_classes.jpg", "GRANDE COUR & BATIMENT CLASSES"),
    ("05_grande_cour_vue_panoramique.jpg", "LA GRANDE COUR DE ST-JOSEPH"),
    ("06_preau_et_espaces_verts_cour.jpg", "LE PREAU DE LA COUR"),
    ("07_cour_batiment_et_fleche_chapelle.jpg", "COUR & FLECHE DE LA CHAPELLE"),
    ("08_cour_et_aile_college_lycee.jpg", "AILE COLLEGE & LYCEE"),
    ("09_cour_interieure_chapelle_et_ailes.jpg", "COUR INTERIEURE & CHAPELLE"),
    ("10_allee_et_rotonde_batiment.jpg", "ALLEE & ROTONDE DES CLASSES"),
    ("12_hall_entree_lycee.jpg", "HALL D'ENTREE DU LYCEE"),
    ("14_salle_detente_permanence.jpg", "SALLE DE PERMANENCE / DETENTE"),
    ("15_salle_de_cours_amphi.jpg", "SALLE DE COURS / AMPHI"),
    ("17_chapelle_facade_principale.jpg", "CHAPELLE SAINT-JOSEPH"),
    ("20_chapelle_et_fleche_plein_jour.jpg", "LA CHAPELLE DE SAINT-JOSEPH"),
]


def _classify_apple2_watercolor(rgb_half: np.ndarray) -> np.ndarray:
    """Quantifie une vue 140x178 lissee en 5 teintes HGR (0=noir,1=blanc,3=vert,4=bleu,5=orange)."""
    hsv_h = cv2.cvtColor(rgb_half, cv2.COLOR_RGB2HSV).astype(np.float32)
    h_h = hsv_h[:, :, 0] * 2.0
    s_h = hsv_h[:, :, 1] / 255.0
    v_h = cv2.cvtColor(rgb_half, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0

    idx = np.full((178, 140), 4, dtype=np.uint8)
    is_black = v_h < 0.22
    is_green = (s_h > 0.20) & (h_h >= 64) & (h_h <= 165) & (v_h >= 0.22)
    is_blue = (s_h > 0.19) & (h_h >= 175) & (h_h <= 260) & (v_h >= 0.22)
    is_orange = (s_h > 0.18) & ((h_h < 52) | (h_h > 330)) & (v_h >= 0.22)
    is_white = (
        ((v_h > 0.72) & (s_h < 0.28))
        | ((~is_green) & (~is_blue) & (~is_orange) & (v_h > 0.56))
        | (is_orange & (v_h > 0.75))
        | (is_green & (v_h > 0.72) & (s_h < 0.30))
    )
    idx[is_orange] = 5
    idx[is_blue] = 4
    idx[is_green] = 3
    idx[is_white] = 1
    idx[is_black] = 0
    return idx


def _merge_small_blobs(idx_map: np.ndarray, min_area: int = 24) -> np.ndarray:
    """Fusionne les micro-taches de couleur dans leur teinte voisine majoritaire."""
    out = idx_map.copy()
    h, w = out.shape
    kernel = np.ones((3, 3), np.uint8)
    for color_idx in range(6):
        mask = (out == color_idx).astype(np.uint8)
        num, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
        for k in range(1, num):
            if stats[k, cv2.CC_STAT_AREA] >= min_area:
                continue
            x0, y0, bw, bh, _ = stats[k]
            xa, ya = max(0, x0 - 1), max(0, y0 - 1)
            x1, y1 = min(w, x0 + bw + 1), min(h, y0 + bh + 1)
            sub_lbl = labels[ya:y1, xa:x1]
            sub_out = out[ya:y1, xa:x1]
            comp = (sub_lbl == k).astype(np.uint8)
            ring = (cv2.dilate(comp, kernel) - comp) > 0
            neighbors = sub_out[ring]
            if len(neighbors) > 0:
                vals, counts = np.unique(neighbors, return_counts=True)
                sub_out[comp > 0] = int(vals[np.argmax(counts)])
    return out


def _encode_watercolor_hgr(idx_280: np.ndarray, ink: np.ndarray, caption: str) -> bytes:
    """Encode aplats HGR + traits d'encre noirs fideles dans la limite de palette par octet (7 px)."""
    hgr = bytearray(8192)
    for y in range(178):
        base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)
        prev_pal = 1
        for col in range(40):
            x0 = col * 7
            row = idx_280[y, x0:x0 + 7]
            n_grn = int(np.sum(row == 3))
            n_p1 = int(np.sum((row == 4) | (row == 5)))
            pal1 = prev_pal if n_grn == n_p1 else (0 if n_grn > n_p1 else 1)
            prev_pal = pal1
            bits = 0
            for bit in range(7):
                x = x0 + bit
                if ink[y, x]:
                    continue
                cidx = int(row[bit])
                if cidx == 0:
                    continue
                if cidx == 1:
                    bits |= (1 << bit)
                    continue
                is_odd = (x & 1) == 1
                if pal1 == 0 and cidx == 3 and is_odd:
                    bits |= (1 << bit)
                elif pal1 == 1:
                    if cidx == 4 and not is_odd:
                        bits |= (1 << bit)
                    elif cidx == 5 and is_odd:
                        bits |= (1 << bit)
            hgr[base + col] = (pal1 << 7) | bits

    im_cap = Image.new("RGB", (280, 192), PAL["black"])
    d = ImageDraw.Draw(im_cap)
    d.rectangle([0, 178, 279, 191], fill=PAL["blue"])
    d.line([0, 178, 279, 178], fill=PAL["white"])
    draw_centered_text(d, 182, caption[:39], fill=PAL["white"], scale_x=1, bg=PAL["black"])
    band_hgr = image_to_hgr_bytes(im_cap)
    for y in range(178, 192):
        base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40)
        hgr[base:base + 40] = band_hgr[base:base + 40]
    return bytes(hgr)


def generate_photo_pics(existing_disk: bytes | None = None) -> dict[str, bytes]:
    """Convertit les photos de gag/photos/ en dessin d'architecture + lavis aquarelle HGR (PH1..PH15.PIC).
    Si OpenCV (cv2) n'est pas installe, reutilise directement les PH1..PH15.PIC deja presents dans gag.dsk.
    """
    if cv2 is None:
        if not existing_disk:
            raise RuntimeError("OpenCV (cv2) requis pour generer PH1..PH15.PIC depuis zero.")
        disk_ba = bytearray(existing_disk)
        pics = {}
        for idx in range(1, len(SLIDESHOW_PHOTOS) + 1):
            fn = f"PH{idx}.PIC"
            res = bas2dsk.find_catalog_entry(disk_ba, fn)
            if res is None:
                raise RuntimeError(f"{fn} absent de gag.dsk et OpenCV (cv2) non installe.")
            ct, cs, entry_idx = res
            cat = bas2dsk.read_sector(disk_ba, ct, cs)
            off = 0x0B + entry_idx * 35
            tt, ts = cat[off], cat[off + 1]
            raw = bytearray()
            while tt != 0:
                tsl = bas2dsk.read_sector(disk_ba, tt, ts)
                for j in range(12, 256, 2):
                    if tsl[j] != 0:
                        raw.extend(bas2dsk.read_sector(disk_ba, tsl[j], tsl[j + 1]))
                tt, ts = tsl[1], tsl[2]
            _, length = struct.unpack("<HH", raw[:4])
            pics[fn] = bytes(raw[4:4 + length])
        print(f"OpenCV absent : {len(pics)} photos PH1..PH{len(pics)}.PIC reutilisees depuis gag.dsk")
        return pics

    photos_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "photos")
    pics = {}
    for idx, (fn, caption) in enumerate(SLIDESHOW_PHOTOS, 1):
        im = Image.open(os.path.join(photos_dir, fn)).convert("RGB")
        rgb = np.array(ImageOps.fit(im, (280, 178), method=Image.Resampling.LANCZOS), dtype=np.uint8)

        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab)
        l_ch, a_ch, b_ch = cv2.split(lab)
        l_ch = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(6, 4)).apply(l_ch)
        p1, p99 = np.percentile(l_ch, (1, 99))
        l_ch = np.clip((l_ch.astype(np.float32) - p1) * (240.0 / max(1.0, p99 - p1)) + 8, 0, 255).astype(np.uint8)
        rgb_norm = cv2.cvtColor(cv2.merge([l_ch, a_ch, b_ch]), cv2.COLOR_Lab2RGB)

        # Couche couleur lavis aquarelle sous les traits (conserve les masses sans confetti)
        sm = cv2.bilateralFilter(rgb_norm, d=7, sigmaColor=36, sigmaSpace=8)
        sm = cv2.bilateralFilter(sm, d=7, sigmaColor=34, sigmaSpace=8)
        sm_half = cv2.medianBlur(cv2.resize(sm, (140, 178), interpolation=cv2.INTER_AREA), 5)
        base_idx = _merge_small_blobs(_classify_apple2_watercolor(sm_half), min_area=24)
        idx_280 = np.repeat(base_idx, 2, axis=1)

        # Traits architecturaux fideles sur luminance peu lissee (fenetres, arcades, toits, fleche)
        l_clean = cv2.bilateralFilter(l_ch, d=5, sigmaColor=24, sigmaSpace=5)
        local_mean = cv2.GaussianBlur(l_clean, (9, 9), 2.2)
        ink_dark = (local_mean.astype(np.int16) - l_clean.astype(np.int16)) > 23
        canny = cv2.Canny(l_clean, 78, 178) > 0
        raw_ink = (ink_dark | canny).astype(np.uint8)
        num_cc, cc_lbl, stats, _ = cv2.connectedComponentsWithStats(raw_ink, connectivity=8)
        clean_ink = np.zeros_like(raw_ink)
        for k in range(1, num_cc):
            if stats[k, cv2.CC_STAT_AREA] >= 16 or max(stats[k, cv2.CC_STAT_WIDTH], stats[k, cv2.CC_STAT_HEIGHT]) >= 14:
                clean_ink[cc_lbl == k] = 1

        hgr = _encode_watercolor_hgr(idx_280, clean_ink, caption)
        pics[f"PH{idx}.PIC"] = lz_compress(hgr)
    return pics


HELLO_BAS = """10 PRINT CHR$(4);"RUN INTRO"
"""

INTRO_BAS = """10 PRINT CHR$(4);"BLOAD LZ.BIN,A$0300"
12 PRINT CHR$(4);"BLOAD MUSIC.BIN,A$1980"
14 PRINT CHR$(4);"BLOAD SLIDE.BIN,A$0E00"
15 N = 15
20 HGR : POKE 49234,0 : POKE 49232,0 : POKE 49236,0 : POKE 49239,0
30 PRINT CHR$(4);"BLOAD GAG.PIC,A$1360" : CALL 768
32 CALL 3584 : IF PEEK(249) = 0 THEN GOTO 100
34 FOR I = 1 TO N : IF PEEK(49152) > 127 THEN GOTO 200
36 PRINT CHR$(4);"BLOAD PH";I;".PIC,A$7F00"
38 POKE 251, I - 1 : CALL 3587 : NEXT I
40 IF PEEK(49152) > 127 THEN GOTO 200
42 CALL 3590 : GOTO 200
100 PRINT CHR$(4);"BLOAD PH1.PIC,A$6000" : POKE 6,0 : POKE 7,96 : POKE 8,0 : POKE 9,64 : CALL 784
110 POKE 250,0 : POKE 251,1 : CALL 6528
115 IF PEEK(252) = 1 OR PEEK(49152) > 127 THEN GOTO 200
120 PG = 1 : I = 1
125 POKE 49236 + PG, 0
130 POKE 250,6 : CALL 6528
135 IF PEEK(252) = 1 OR PEEK(49152) > 127 THEN GOTO 200
140 I = I + 1 : IF I > N THEN I = 1
145 PG = 1 - PG
150 PRINT CHR$(4);"BLOAD PH";I;".PIC,A$6000"
155 IF PEEK(49152) > 127 THEN GOTO 200
160 POKE 6,0 : POKE 7,96 : POKE 8,0 : POKE 9,32 + PG * 32 : CALL 784
165 IF PEEK(49152) > 127 THEN GOTO 200
170 GOTO 125
200 TEXT : HOME : VTAB 12 : HTAB 8 : PRINT "CHARGEMENT DU JEU G.A.G...." : POKE 49168,0 : POKE 49236,0 : POKE 253,1 : PRINT CHR$(4);"RUN GAG"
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

GAG2026_BAS = """1 IF PEEK(104) < 64 THEN PRINT CHR$(4);"MAXFILES 1" : POKE 103,1 : POKE 104,64 : POKE 16384,0 : PRINT CHR$(4);"RUN GAG"
5 DIM F%(16),LOC%(8),VN$(128),VC%(128),NN$(128),NC%(128),VS%(26),VE%(26),NS%(26),NE%(26)
10 PRINT CHR$(4);"BLOAD LZ.BIN,A$0300"
12 PRINT CHR$(4);"BLOAD SPRITE.BIN,A$0800"
14 PRINT CHR$(4);"BLOAD MUSIC.BIN,A$1980"
15 S$ = "========================================"
16 RM$ = "EQUIPE SIX (1E DIV)FENETRE (1ER ETAGE)COULOIR 1ERE DIV.  LOGE DE MME MICHU  COUR & PREAU ST-JO SALLE 108 (GERARD) AILE DES SCIENCES  LABO DE CHIMIE     PERMANENCE(FRANCIS)VICTOIRE !         "
18 LOC%(1) = 1 : LOC%(2) = -3 : LOC%(3) = -3 : LOC%(4) = -9 : LOC%(5) = 4 : LOC%(6) = -5 : LOC%(7) = -5 : LOC%(8) = -8
20 GOSUB 11000
30 TEXT : HOME
35 IF PEEK(253) = 1 THEN POKE 253,0 : GOTO 70
40 HGR : POKE 49234,0 : POKE 49232,0 : POKE 49239,0
50 PRINT CHR$(4);"BLOAD GAG.PIC,A$1360" : CALL 768
55 POKE 250,0 : POKE 251,0 : CALL 6528
60 GET A$
70 TEXT : HOME
80 PRINT S$; : PRINT "      G.A.G. - GANG ANTI-GERARD" : PRINT "   COLLEGE PRIVE ST-JOSEPH DE REIMS" : PRINT S$;
100 PRINT : PRINT "MISSION DU G.A.G. : FAIRE LA PEAU A" : PRINT "GERARD, CETTE ORDURE DE PROF D'ANGLAIS!"
140 PRINT : PRINT "1. ENQUETER ET TROUVER LES INDICES." : PRINT "2. RALLIER LUCAS POUR PIEGER KLAUS." : PRINT "3. ACCEDER AU LABO ET L'EMPOISONNER!"
185 PRINT : PRINT "[RETURN]=VUE/TXT  PLAN=CARTE  AIDE=?"
195 PRINT : HTAB 10 : PRINT "APPUYEZ SUR UNE TOUCHE..." : GET A$
200 PRINT : TEXT : HOME : R = 1 : LR = 0 : TX = 0 : UI = 0 : POKE 34,4 : VTAB 21
220 IF R <> LR THEN TX = 0 : GOSUB 10010 : LR = R : GOSUB 230
225 GOTO 240
230 ON R GOSUB 2000,3000,4000,5000,5500,6000,7000,7500,8000,8500 : RETURN
240 GOSUB 14000
250 IF V = 12 THEN GOSUB 15000 : GOTO 240
260 IF V = 13 THEN GOSUB 14500 : GOTO 240
265 IF V = 14 THEN GOTO 16000
270 IF V = 15 THEN GOTO 16500
275 IF V = 28 THEN GOSUB 15500 : GOTO 240
280 IF FL = 1 THEN FL = 0 : GOSUB 230 : GOTO 240
282 IK = 0 : GOSUB 10800 : IF IK = 1 THEN IK = 0 : GOTO 295
284 IF V = 2 THEN GOSUB 10600 : IF PK = 1 THEN PK = 0 : GOTO 295
290 ON R GOSUB 2100,3100,4100,5100,5600,6100,7100,7600,8100,8600
295 IF R = LR AND UI = 1 THEN UI = 0 : GOSUB 13000
300 GOTO 220

2000 PRINT S$; : PRINT "EQUIPE SIX (1ERE DIV.)"
2030 PRINT "PUPITRES ET AFFICHE AU TABLEAU."
2040 PRINT "SORTIES: PERM(N), FEN(O), COUL(E)"
2055 RETURN
2100 IF V = 4 AND (N = 25 OR N = 2) THEN R = 2 : RETURN
2110 IF V = 4 AND (N = 24 OR N = 1 OR N = 29) THEN R = 3 : RETURN
2115 IF V = 4 AND (N = 22 OR N = 30) THEN R = 9 : RETURN
2120 IF V = 1 AND (N = 3 OR N = 36) THEN GOSUB 2250 : RETURN
2130 IF (V = 1 OR V = 3) AND N = 5 THEN PRINT "MASEK, DE SEZE, AVOINE, PERRIN." : RETURN
2140 IF (V = 1 OR V = 3) AND (N = 4 OR N = 6 OR N = 7) THEN PRINT "AFFICHE : 'PHOTO COLLECTOR CHEZ" : PRINT "FRANCIS EN PERMANENCE (N) : 5F !'" : RETURN
2150 IF V = 1 AND N = 10 AND LOC%(1) = 1 THEN PRINT "UNE PIECE DE 5F BRILLE SOUS UN PUPITRE." : RETURN
2160 IF V = 2 AND N = 6 THEN PRINT "LA PHOTO EST EN PERMANENCE (N)." : RETURN
2170 IF V = 10 THEN PRINT "VANDALE ! AUCUNE TRACE !" : RETURN
2175 IF V = 2 AND (N = 3 OR N = 4) THEN PRINT "TROP LOURD POUR UN LYCEEN !" : RETURN
2178 IF (V = 1 OR V = 3) AND N = 9 THEN PRINT "GRAFFITI : 'GERARD = ZERO POINTE' !" : RETURN
2180 IF V = 1 AND (N = 1 OR N = 2) THEN PRINT "FENETRE OUVERTE SUR L'OUEST (O)." : RETURN
2190 GOSUB 9999 : RETURN
2250 IF N = 36 THEN GOTO 2270
2252 F%(1) = 1 : PRINT "NOMS : MASEK, DE SEZE, AVOINE, PERRIN."
2255 IF LOC%(1) = 1 THEN PRINT "UNE PIECE DE 5F BRILLE AU SOL DESSOUS !"
2260 RETURN
2270 IF LOC%(1) = 1 THEN PRINT "UN REFLET BRILLE SOUS UN PUPITRE :" : PRINT "C'EST UNE PIECE DE 5 FRANCS !" : RETURN
2275 PRINT "PARQUET PROPRE, RIEN D'AUTRE." : RETURN

3000 PRINT S$; : PRINT "FENETRE 1ER ETAGE (VUE SUR COUR)"
3030 IF F%(6) = 0 AND F%(8) = 0 THEN PRINT "EN BAS: LUCAS AU PREAU, KLAUS AU LABO."
3037 IF F%(6) = 1 AND F%(8) = 0 THEN PRINT "LUCAS SOUS LA FENETRE! KLAUS AU LABO."
3039 IF F%(8) = 1 THEN PRINT "COUR CALME : KLAUS PIEGE, LUCAS EN 108!"
3045 PRINT "SORTIE : RETOUR SALLE A L'EST (E)."
3050 RETURN
3100 IF V = 4 AND (N = 24 OR N = 26) THEN R = 1 : RETURN
3110 IF V = 1 AND (N = 2 OR N = 27 OR N = 16 OR N = 15) THEN PRINT "VOUS DOMINEZ LA COUR EN CONTREBAS !" : GOSUB 3030 : RETURN
3120 IF V = 18 AND F%(6) = 0 THEN PRINT "LUCAS NE COMPREND PAS. ALLEZ EN COUR!" : RETURN
3125 IF V = 18 AND F%(6) = 1 AND F%(8) = 0 THEN PRINT "LUCAS : 'LANCE LE PETARD D'EN HAUT !'" : RETURN
3130 IF (V = 17 OR V = 7) AND (N = 34 OR N = 0) AND LOC%(7) = 0 THEN GOTO 3200
3135 IF (V = 17 OR V = 7) AND N = 34 AND LOC%(7) <> 0 THEN PRINT "PAS DE PETARD !" : RETURN
3140 IF V = 9 THEN PRINT "GROS KLAUS LEVE LES YEUX ET VOUS VOIT!" : GET A$ : GOTO 20000
3150 IF V = 4 AND N = 2 THEN PRINT "SAUTER DU 1ER ? PAS FOU !" : RETURN
3160 IF V = 6 AND (N = 15 OR N = 0) THEN PRINT "TROP HAUT ! PARLEZ EN BAS." : RETURN
3190 GOSUB 9999 : RETURN
3200 IF F%(6) = 0 THEN PRINT "PARLEZ A LUCAS EN BAS D'ABORD." : RETURN
3210 F%(8) = 1 : LOC%(7) = -1 : UI = 1 : OI = 2 : OM = 0 : GOSUB 10500 : OI = 13 : GOSUB 10500 : POKE 250,4 : CALL 6528
3220 PRINT "BOUM! LUCAS ATTIRE KLAUS AU PORTAIL," : PRINT "PUIS MONTE VOUS REJOINDRE EN 108 !" : RETURN

4000 PRINT S$; : PRINT "COULOIR 1ERE DIVISION"
4030 PRINT "CASIER N14, PANNEAU ET PORTES."
4040 PRINT "O=EQ.6  E=LOGE  S=COUR  N=SALLE 108"
4048 RETURN
4100 IF V = 4 AND (N = 25 OR N = 26) THEN R = 1 : RETURN
4105 IF V = 4 AND (N = 24 OR N = 31) THEN R = 4 : RETURN
4110 IF V = 4 AND (N = 23 OR N = 27) THEN R = 5 : RETURN
4120 IF (V = 4 OR V = 5) AND (N = 22 OR N = 1) THEN GOTO 4200
4130 IF (V = 1 OR V = 3) AND N = 7 THEN F%(11) = 1 : PRINT "AVIS : 'ANGLAIS (GERARD) EN SALLE 108." : PRINT "BLOUSE BLANCHE EXIGEE AU LABO !'" : RETURN
4135 IF V = 1 AND N = 11 AND F%(3) = 0 THEN PRINT "CASIER 14 A CODE 3 CHIFFRES." : RETURN
4140 IF V = 5 AND F%(3) = 0 AND NU = 357 THEN F%(3) = 1 : LOC%(2) = 3 : LOC%(3) = 3 : GOSUB 4250 : RETURN
4145 IF V = 5 AND F%(3) = 0 AND NU > 0 THEN POKE 250,3 : CALL 6528 : PRINT "FAUX CODE : ";NU;" !" : RETURN
4150 IF V = 5 AND N = 11 AND F%(3) = 0 THEN PRINT "TAPEZ LE CODE 3 CHIFFRES." : RETURN
4155 IF V = 1 AND N = 11 AND F%(3) = 1 THEN PRINT "CASIER 14 OUVERT (PILLE)." : RETURN
4157 IF V = 5 AND F%(3) = 1 AND (N = 11 OR NU = 357) THEN PRINT "DEJA OUVERT !" : RETURN
4160 IF (V = 1 OR V = 3) AND N = 9 THEN PRINT "TAG : 'KLAUS MANGE DES CRAIES' !" : RETURN
4165 IF V = 8 AND N = 11 THEN PRINT "AIE ! CADENAS EN ACIER !" : RETURN
4190 GOSUB 9999 : RETURN
4200 IF F%(7) = 0 THEN PRINT "SALLE 108 FERMEE ! IL FAUT UN PASSE." : RETURN
4210 R = 6 : PRINT "VOUS ENTREZ EN SALLE 108..." : RETURN
4250 OI = 3 : OM = 1 : GOSUB 10500 : OI = 4 : GOSUB 10500 : OI = 5 : GOSUB 10500
4255 POKE 250,2 : CALL 6528
4260 PRINT "CLIC ! CASIER 14 : CALCULATRICE" : PRINT "ET PAQUET DE CIGARETTES !" : RETURN

5000 PRINT S$; : PRINT "LOGE DE MME MICHU"
5030 IF LOC%(5) = 4 THEN PRINT "MICHU SOURIT. BLOUSE AU VESTIAIRE."
5035 IF LOC%(5) <> 4 THEN PRINT "MME MICHU SOURIT AU GUICHET."
5040 PRINT "SORTIE : COULOIR A L'OUEST (O)."
5045 RETURN
5100 IF V = 4 AND (N = 25 OR N = 29) THEN R = 3 : RETURN
5110 IF (V = 1 OR V = 6) AND (N = 31 OR N = 0) THEN GOTO 5200
5115 IF V = 5 AND NU = 108 THEN F%(5) = 1 : F%(11) = 1 : IF F%(13) = 1 THEN PRINT "MICHU : 'BON COURAGE POUR LA 108 !'" : RETURN
5116 IF V = 5 AND NU = 108 THEN PRINT "MICHU : 'LA 108 ! PRENEZ LA BLOUSE !'" : RETURN
5120 IF (V = 2 OR V = 7) AND N = 32 AND F%(5) = 0 THEN PRINT "MICHU : 'DEMANDEZ POLIMENT D'ABORD !'" : RETURN
5125 IF V = 7 AND N = 32 AND F%(5) = 1 AND LOC%(5) = 4 THEN GOSUB 10600 : RETURN
5130 IF V = 1 AND (N = 37 OR N = 20) THEN PRINT "SA THEIERE BLEUE FUME DOUCEMENT." : RETURN
5135 IF (V = 2 OR V = 23) AND (N = 37 OR N = 20) THEN PRINT "MICHU : 'BAS LES PATTES SUR MA TISANE !'" : RETURN
5140 IF V = 7 AND N = 10 THEN PRINT "MICHU : 'GARDEZ VOS SOUS !'" : RETURN
5190 GOSUB 9999 : RETURN
5200 IF F%(13) = 1 THEN PRINT "MICHU : 'CETTE BLOUSE VOUS VA BIEN !'" : PRINT "'MEFIEZ-VOUS DE GROS KLAUS AU LABO !'" : RETURN
5205 IF F%(5) = 1 THEN PRINT "MICHU : 'PRENEZ LA BLOUSE AU VESTIAIRE'" : RETURN
5210 IF F%(11) = 1 THEN F%(5) = 1 : PRINT "MICHU : 'POUR LA 108 ? SERVEZ-VOUS DE" : PRINT "CETTE BLOUSE BLANCHE !'" : RETURN
5220 PRINT "MICHU : 'QUELLE EST LA SALLE DE CE" : PRINT "GERARD ?'" : RETURN

5500 PRINT S$; : PRINT "COUR & PREAU ST-JOSEPH"
5530 IF F%(6) = 0 THEN PRINT "LUCAS AU PILIER. UN CARTABLE LA."
5532 IF F%(6) = 1 AND F%(8) = 0 THEN PRINT "LUCAS SOUS FENETRE. CARTABLE LA."
5534 IF F%(8) = 1 THEN PRINT "COUR CALME (LUCAS EN 108). CARTABLE."
5540 PRINT "SORTIES: COULOIR(N), SCIENCES(E)."
5545 RETURN
5600 IF V = 4 AND (N = 22 OR N = 29) THEN R = 3 : RETURN
5610 IF V = 4 AND (N = 24 OR N = 28 OR N = 1) THEN R = 7 : RETURN
5620 IF (V = 1 OR V = 5) AND N = 13 THEN GOTO 5700
5625 IF V = 2 AND N = 13 THEN PRINT "TROP LOURD ! FOUILLEZ-LE !" : RETURN
5630 IF V = 1 AND N = 15 AND F%(6) = 0 THEN PRINT "LUCAS FAIT LE GUET, ENVIE D'UNE CLOPE." : RETURN
5640 IF V = 6 AND (N = 15 OR N = 0) AND F%(6) = 0 AND LOC%(3) <> 0 THEN PRINT "LUCAS : 'TROUVE DES CLOPES D'ABORD !'" : RETURN
5650 IF (V = 7 OR V = 6) AND (N = 14 OR N = 15) AND LOC%(3) = 0 AND F%(6) = 0 THEN GOTO 5750
5660 IF (V = 6 OR V = 1) AND (N = 15 OR N = 0) THEN IF F%(8) = 1 THEN PRINT "LUCAS EST EN SALLE 108 !" : RETURN
5665 IF (V = 6 OR V = 1) AND (N = 15 OR N = 0) THEN PRINT "LUCAS EST SOUS LA FENETRE (R=2)!" : RETURN
5690 GOSUB 9999 : RETURN
5700 IF F%(12) = 0 THEN F%(12) = 1 : LOC%(6) = 5 : LOC%(7) = 5 : OI = 8 : OM = 1 : GOSUB 10500 : OI = 9 : GOSUB 10500 : POKE 250,2 : CALL 6528 : PRINT "DANS LE CARTABLE : CARNET & PETARD !" : RETURN
5710 PRINT "CARTABLE VIDE (MEME PAS DE GOUTER !)." : RETURN
5750 F%(6) = 1 : F%(7) = 1 : LOC%(3) = -1 : UI = 1 : OI = 7 : OM = 0 : GOSUB 10500 : POKE 250,2 : CALL 6528
5760 PRINT "LUCAS : 'VOICI LE PASSE DE LA 108 !" : PRINT "JE ME POSTE EN BAS SOUS LA FENETRE !'" : RETURN

6000 PRINT S$; : PRINT "SALLE 108 : CLASSE DE GERARD"
6030 PRINT "GERARD RALE. SA TASSE DE THE FUME."
6040 IF F%(8) = 1 THEN PRINT "LUCAS GUETTE A LA PORTE. SORTIE : (S)."
6042 IF F%(8) = 0 THEN PRINT "GERARD VOUS FIXE ! SORTIE : COULOIR(S)."
6045 RETURN
6100 IF V = 4 AND (N = 23 OR N = 29) THEN R = 3 : RETURN
6110 IF V = 1 AND N = 19 THEN PRINT "GERARD CORRIGE AU STYLO ROUGE !" : RETURN
6115 IF (V = 1 OR V = 3) AND N = 4 THEN PRINT "TABLEAU : 'TO BE, WAS, BEEN x500' !" : RETURN
6120 IF V = 1 AND (N = 20 OR N = 37) THEN PRINT "TASSE FUMANTE... TENTANT, NON ?" : RETURN
6125 IF V = 6 AND (N = 19 OR N = 0) THEN PRINT "GERARD : 'SILENCE ! UN ZERO POINTE !'" : RETURN
6130 IF (V = 11 OR V = 6) AND (N = 19 OR N = 15) THEN GOTO 6180
6140 IF (V = 7 OR V = 8) AND (N1 = 18 OR N1 = 20 OR N1 = 19 OR N = 20 OR N = 19) AND LOC%(8) = 0 THEN GOTO 6200
6145 IF V = 18 AND F%(8) = 1 THEN F%(16) = 1 : PRINT "LUCAS FAIT SIGNE! GERARD SE RETOURNE!" : RETURN
6147 IF V = 18 THEN PRINT "SEUL ? GERARD VOUS COLLE UN ZERO !" : RETURN
6150 IF V = 8 AND N = 19 AND LOC%(8) <> 0 THEN PRINT "A MAINS NUES ? GERARD VOUS COLLE !" : GET A$ : GOTO 20000
6160 IF V = 7 AND (N = 20 OR N = 18) AND LOC%(8) <> 0 THEN PRINT "VOUS N'AVEZ PAS DE POISON !" : RETURN
6170 GOSUB 9999 : RETURN
6180 IF F%(8) = 0 THEN PRINT "LUCAS EST EN BAS ! PIEGEZ KLAUS !" : RETURN
6185 F%(16) = 1 : PRINT "LUCAS : 'EH! KLAUS S'EST EVANOUI!'" : PRINT "CE PIGEON DE GERARD SE RETOURNE !" : RETURN
6200 IF F%(16) = 0 THEN PRINT "IL VOUS REGARDE ! DISTRAYEZ-LE D'ABORD!" : RETURN
6210 PRINT "VOUS VERSEZ LA FIOLE DANS SA TASSE !"
6220 PRINT "GERARD BOIT... ET CLAQUE SUR PLACE !" : GET A$ : R = 10 : RETURN

7000 PRINT S$; : PRINT "AILE DES SCIENCES (SAS LABO)"
7030 IF F%(8) = 0 THEN PRINT "GROS KLAUS BLOQUE LE LABO (E) !"
7035 IF F%(8) = 1 THEN PRINT "PORTE DU LABO (E) DEGAGEE !"
7040 PRINT "AFFICHE : 'BLOUSE EXIGEE'. O=COUR."
7048 RETURN
7100 IF V = 4 AND (N = 25 OR N = 27) THEN R = 5 : RETURN
7110 IF (V = 4 OR V = 5) AND (N = 24 OR N = 28 OR N = 1) THEN GOTO 7200
7120 IF V = 1 AND N = 7 THEN PRINT "BLOUSE BLANCHE OBLIGATOIRE !" : RETURN
7130 IF V = 6 AND (N = 16 OR N = 0) AND F%(8) = 0 THEN PRINT "KLAUS : 'CIRCULE ! MEME EN REVE !'" : RETURN
7132 IF V = 1 AND N = 16 AND F%(8) = 0 THEN PRINT "110 KG DE MUSCLES ET UN SIFFLET !" : RETURN
7135 IF V = 7 AND (N = 10 OR N = 14) AND F%(8) = 0 THEN PRINT "KLAUS : 'JE SUIS INCORRUPTIBLE !'" : RETURN
7140 IF V = 8 AND N = 16 AND F%(8) = 0 THEN PRINT "GROS KLAUS VOUS ASSOMME !" : GET A$ : GOTO 20000
7190 GOSUB 9999 : RETURN
7200 IF F%(8) = 0 THEN PRINT "KLAUS BARRE LE PASSAGE ! ATTIREZ-LE." : RETURN
7210 IF F%(13) = 0 THEN PRINT "INTERDIT SANS BLOUSE BLANCHE !" : RETURN
7220 R = 8 : PRINT "EN BLOUSE, VOUS ENTREZ AU LABO..." : RETURN

7500 PRINT S$; : PRINT "LABO DE CHIMIE"
7535 IF F%(9) = 0 THEN PRINT "PAILLASSE & COFFRE A DIGICODE."
7540 IF F%(9) = 1 THEN PRINT "PAILLASSE & COFFRE OUVERT."
7545 PRINT "SORTIE : SCIENCES A L'OUEST (O)."
7550 RETURN
7600 IF V = 4 AND (N = 25 OR N = 28) THEN R = 7 : RETURN
7610 IF (V = 1 OR V = 2) AND N = 35 THEN PRINT "FLACONS H2O/NACL. BAS LES DOIGTS !" : RETURN
7620 IF V = 1 AND N = 17 AND F%(9) = 0 THEN PRINT "DIGICODE 4 CHIFFRES (EX: TAPER 1234)." : RETURN
7625 IF V = 1 AND N = 17 AND F%(9) = 1 THEN PRINT "COFFRE OUVERT."; : IF LOC%(8) = 8 THEN PRINT " FIOLE DE POISON DEDANS !";
7627 IF V = 1 AND N = 17 AND F%(9) = 1 THEN PRINT : RETURN
7630 IF V = 5 AND F%(9) = 0 AND NU = 4536 THEN F%(9) = 1 : LOC%(8) = 8 : GOTO 7700
7635 IF V = 5 AND F%(9) = 0 AND NU > 0 THEN POKE 250,3 : CALL 6528 : PRINT "BZZT ! ";NU;" EST INCORRECT !" : RETURN
7640 IF V = 5 AND N = 17 AND F%(9) = 0 THEN PRINT "TAPEZ LE CODE 4 CHIFFRES." : RETURN
7650 IF V = 2 AND N = 18 AND F%(9) = 0 THEN PRINT "ENFERMEE DANS LE COFFRE !" : RETURN
7690 GOSUB 9999 : RETURN
7700 OI = 11 : OM = 1 : GOSUB 10500 : OI = 12 : GOSUB 10500 : POKE 250,2 : CALL 6528
7710 PRINT "BIP-BIP ! LE COFFRE S'OUVRE : FIOLE DE" : PRINT "POISON MORTEL A L'INTERIEUR !" : RETURN

8000 PRINT S$; : PRINT "PERMANENCE (FRANCIS PERRIN)"
8030 PRINT "FRANCIS PERRIN TRAFICOTE AU BUREAU."
8040 PRINT "SORTIE : EQUIPE SIX AU SUD (S)."
8045 RETURN
8100 IF V = 4 AND (N = 23 OR N = 26 OR N = 1) THEN R = 1 : RETURN
8110 IF (V = 1 OR V = 6) AND (N = 30 OR N = 0) AND LOC%(4) < 0 THEN PRINT "FRANCIS : 'JE VENDS LA PHOTO SECRETE" : PRINT "POUR 5 FRANCS !'" : RETURN
8115 IF (V = 1 OR V = 6) AND (N = 30 OR N = 0) AND LOC%(4) = 0 THEN PRINT "FRANCIS : 'LIS LE DOS DE LA PHOTO !'" : RETURN
8120 IF (V = 7 OR V = 2) AND (N1 = 6 OR N1 = 10 OR N = 6 OR N = 10 OR N = 30) AND LOC%(4) < 0 THEN GOTO 8200
8190 GOSUB 9999 : RETURN
8200 IF LOC%(1) <> 0 THEN PRINT "FRANCIS : 'IL TE FAUT 5 FRANCS !'" : RETURN
8210 LOC%(1) = -1 : LOC%(4) = 0 : F%(2) = 1 : UI = 1 : POKE 250,2 : CALL 6528
8220 PRINT "PAYE 5F ! VOICI LA PHOTO COLLECTOR !" : RETURN

8500 POKE 250,5 : CALL 6528 : PRINT S$; : PRINT "     VICTOIRE ! ST-JOSEPH LIBERE !" : PRINT S$;
8525 PRINT "LE G.A.G. ET LUCAS VOUS FELICITENT !"
8530 PRINT "APPUYEZ SUR UNE TOUCHE POUR REJOUER..."
8540 GET A$ : RUN
8600 RETURN

9999 POKE 250,3 : CALL 6528 : IF V = 6 THEN PRINT "VOUS PARLEZ SEUL..." : RETURN
10000 HT = HT + 1 : IF HT > 4 THEN HT = 1
10002 IF HT = 1 THEN PRINT "BOF... RIEN NE SE PASSE." : RETURN
10004 IF HT = 2 THEN PRINT "LE G.A.G. PERPLEXE... (AIDE)" : RETURN
10006 IF HT = 3 THEN PRINT "ESSAYEZ AUTRE CHOSE !" : RETURN
10008 PRINT "ST-JOSEPH RESISTE !" : RETURN

10010 HGR : POKE 49235,0 : POKE 49232,0 : POKE 49239,0
10020 PRINT : PRINT CHR$(4);"BLOAD ROOM";R;".PIC,A$1360"
10025 CALL 768 : OM = 1
10032 IF R = 1 AND LOC%(1) = 1 THEN OI = 1 : GOSUB 10500
10034 IF R = 2 AND F%(8) = 0 THEN OI = 2 : GOSUB 10500 : OI = 13 : GOSUB 10500
10035 IF R = 3 AND F%(3) = 1 THEN OI = 3 : GOSUB 10500 : IF LOC%(2) = 3 THEN OI = 4 : GOSUB 10500
10036 IF R = 3 AND F%(3) = 1 AND LOC%(3) = 3 THEN OI = 5 : GOSUB 10500
10037 IF R = 4 AND LOC%(5) = 4 THEN OI = 6 : GOSUB 10500
10038 IF R = 5 THEN IF F%(6) = 0 THEN OI = 7 : GOSUB 10500
10039 IF R = 5 THEN IF LOC%(6) = 5 THEN OI = 8 : GOSUB 10500
10040 IF R = 5 THEN IF LOC%(7) = 5 THEN OI = 9 : GOSUB 10500
10041 IF R = 6 AND F%(8) = 1 THEN POKE 250,7 : POKE 251,1 : POKE 252,0 : CALL 2048
10042 IF R = 7 AND F%(8) = 0 THEN OI = 10 : GOSUB 10500
10043 IF R = 8 AND F%(9) = 1 THEN OI = 11 : GOSUB 10500 : IF LOC%(8) = 8 THEN OI = 12 : GOSUB 10500
10045 IF NP = 0 THEN POKE 250,1 : CALL 6528
10046 NP = 0 : UI = 0 : GOSUB 13000 : IF PEEK(37) < 20 THEN VTAB 21
10048 RETURN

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
10650 IF OB = 5 AND R = 4 AND F%(5) = 0 THEN PK = 1 : PRINT "MICHU : 'ON DEMANDE POLIMENT !'" : RETURN
10655 IF LOC%(OB) <> R THEN RETURN
10660 LOC%(OB) = 0 : OM = 0 : GOSUB 10500 : PK = 1 : UI = 1
10665 IF OB = 1 THEN PRINT "PRIS : PIECE DE 5 FRANCS !"
10670 IF OB = 2 THEN PRINT "PRIS : CALCULATRICE !"
10672 IF OB = 3 THEN PRINT "PRIS : CIGARETTES !"
10674 IF OB = 5 THEN F%(13) = 1 : PRINT "VOUS ENFILEZ LA BLOUSE BLANCHE !"
10676 IF OB = 6 THEN PRINT "PRIS : CARNET DU G.A.G. !"
10678 IF OB = 7 THEN PRINT "PRIS : PETARD !"
10680 IF OB = 8 THEN PRINT "PRIS : FIOLE DE POISON !"
10685 POKE 250,2 : CALL 6528 : RETURN

10800 IF (V = 1 OR V = 3) AND N = 6 AND LOC%(4) = 0 THEN F%(10) = 1 : PRINT "DOS PHOTO : 'CASIER 14 - CODE 357'." : IK = 1 : RETURN
10810 IF N = 41 THEN GOSUB 15500 : IK = 1 : RETURN
10820 IF (V = 1 OR V = 3) AND N = 33 AND (LOC%(6) = 0 OR (R = 5 AND LOC%(6) = 5)) THEN F%(14) = 1 : PRINT "CARNET : 'CODE LABO = (SALLE D'ANGLAIS)" : PRINT "X 42 !'" : IK = 1 : RETURN
10830 IF V = 7 AND (N = 12 OR N = 17) THEN GOTO 10878
10835 IF V = 19 THEN GOTO 10890
10840 IF V = 1 AND N = 21 AND F%(7) = 1 THEN F%(11) = 1 : PRINT "CLE GRAVEE : 'SALLE 108 - GERARD'." : IK = 1 : RETURN
10842 IF V = 1 AND N = 32 AND F%(13) = 1 THEN PRINT "BLOUSE BLANCHE DE CHIMIE." : IK = 1 : RETURN
10844 IF V = 1 AND N = 34 AND LOC%(7) = 0 THEN PRINT "PETARD POUR FAIRE DIVERSION." : IK = 1 : RETURN
10845 IF V = 17 AND N = 34 AND LOC%(7) = 0 AND R <> 2 THEN PRINT "PAS ICI ! TROUVEZ UNE FENETRE EN HAUT." : IK = 1 : RETURN
10846 IF V = 1 AND N = 36 AND R > 1 THEN PRINT "RIEN D'AUTRE PAR TERRE." : IK = 1 : RETURN
10848 IF N = 38 THEN PRINT "TUUUT-TUTUTUUU ! 'POPCORN' EN TETE !" : IK = 1 : RETURN
10850 IF N = 40 THEN PRINT "CHUT ! G.A.G. = SECRET DEFENSE !" : IK = 1 : RETURN
10852 IF N = 39 THEN PRINT "LUNETTES ET CHIGNON IMPECCABLES !" : IK = 1 : RETURN
10854 IF N = 19 AND R <> 6 THEN PRINT "GERARD EST EN SALLE 108 !" : IK = 1 : RETURN
10856 IF V = 8 AND (N = 15 OR N = 30 OR N = 31) THEN PRINT "HEHO ! C'EST UN ALLIE !" : IK = 1 : RETURN
10857 IF V >= 20 AND V <= 27 THEN IF V <> 23 OR R <> 4 THEN IK = 1
10858 IF V = 20 THEN PRINT "VOUS DANSEZ SUR 'POPCORN' !" : RETURN
10860 IF V = 21 THEN PRINT "FUMER TUE ! GARDEZ VOS FORCES !" : RETURN
10862 IF V = 22 THEN PRINT "PAS DE SIESTE !" : RETURN
10864 IF V = 23 AND R <> 4 THEN PRINT "PAS DE GOUTER ! AU BOULOT !" : RETURN
10866 IF V = 24 THEN PRINT "HOP ! BELLE DETENTE !" : RETURN
10868 IF V = 25 THEN PRINT "GARDEZ VOS DISTANCES !" : RETURN
10870 IF V = 26 THEN PRINT "COURAGE ! LE G.A.G. COMPTE SUR VOUS!" : RETURN
10872 IF V = 27 THEN PRINT "CA SENT LE ROUSSI..." : RETURN
10874 IF V = 16 THEN PRINT "GARDEZ CELA DANS VOTRE SAC !" : IK = 1 : RETURN
10875 RETURN
10878 IK = 1 : IF LOC%(2) <> 0 THEN PRINT "FAUT LA CALCULATRICE (CASIER 14) !" : RETURN
10880 IF F%(11) = 0 THEN PRINT "MANQUE NUMERO SALLE (PANNEAU/CLE)." : RETURN
10882 IF F%(14) = 0 THEN PRINT "MANQUE LA FORMULE (CARNET) !" : RETURN
10885 F%(15) = 1 : POKE 250,2 : CALL 6528 : PRINT "BIP ! CALCUL : 108 X 42 = 4536 !" : RETURN
10890 IK = 1 : IF LOC%(2) <> 0 THEN PRINT "FAUT LA CALCULATRICE (CASIER 14) !" : RETURN
10892 IF OC = 1 THEN RS = AP + BP : OS$ = "+"
10893 IF OC = 2 THEN RS = AP - BP : OS$ = "-"
10894 IF OC = 3 THEN RS = AP * BP : OS$ = "X"
10895 IF OC = 4 AND BP = 0 THEN POKE 250,3 : CALL 6528 : PRINT "DIV/0 ! MEME GERARD N'OSE PAS !" : RETURN
10896 IF OC = 4 THEN RS = INT(AP / BP * 100 + .5) / 100 : OS$ = "/"
10897 POKE 250,2 : CALL 6528 : PRINT "BIP ! ";AP;" ";OS$;" ";BP;" = ";RS
10898 IF INT(RS + .5) = 4536 THEN F%(15) = 1 : PRINT "-> TIENS ! C'EST LE CODE DU LABO !"
10899 RETURN

11000 RESTORE : VC = 0
11020 READ W$,C : IF W$ = "END" THEN 11040
11030 VC = VC + 1 : VN$(VC) = W$ : VC%(VC) = C : L = ASC(W$) - 65 : IF L < 0 OR L > 25 THEN L = 26
11032 IF VS%(L) = 0 THEN VS%(L) = VC
11035 VE%(L) = VC : GOTO 11020
11040 NC = 0
11050 READ W$,C : IF W$ = "END" THEN RETURN
11060 NC = NC + 1 : NN$(NC) = W$ : NC%(NC) = C : L = ASC(W$) - 65 : IF L < 0 OR L > 25 THEN L = 26
11062 IF NS%(L) = 0 THEN NS%(L) = NC
11065 NE%(L) = NC : GOTO 11050

__SORTED_DATA_PLACEHOLDER__

13000 CR = PEEK(37) : CH = PEEK(36) : POKE 34,0 : VTAB 1 : HTAB 1 : CALL -868
13010 PRINT "LIEU : ";MID$(RM$,R * 19 - 18,19)
13030 VTAB 2 : HTAB 1 : CALL -868 : PRINT "SAC  : "; : K = 0
13032 IF LOC%(1) = 0 THEN PRINT "5F "; : K = 1
13033 IF LOC%(4) = 0 THEN PRINT "PHO "; : K = 1
13034 IF LOC%(2) = 0 THEN PRINT "CLC "; : K = 1
13035 IF LOC%(3) = 0 THEN PRINT "CIG "; : K = 1
13036 IF F%(13) = 1 THEN PRINT "BLO "; : K = 1
13037 IF LOC%(6) = 0 THEN PRINT "CAR "; : K = 1
13038 IF LOC%(7) = 0 THEN PRINT "PET "; : K = 1
13039 IF F%(7) = 1 THEN PRINT "PAS "; : K = 1
13040 IF LOC%(8) = 0 THEN PRINT "FIO "; : K = 1
13042 IF K = 0 THEN PRINT "RIEN";
13044 PRINT
13050 VTAB 3 : HTAB 1 : CALL -868 : PRINT "ALLIE: ";
13052 IF F%(6) = 1 THEN PRINT "LUCAS (GAG)"; : GOTO 13056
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
14082 IF LEN(RE$) > 1 THEN IF RIGHT$(RE$,1) = " " THEN RE$ = LEFT$(RE$,LEN(RE$) - 1) : GOTO 14082
14085 IF RE$ = "" THEN 14000
14120 IF RE$ = "L" THEN FL = 1 : RETURN
14130 IF RE$ = "N" OR RE$ = "NORD" THEN V = 4 : N = 22 : RETURN
14140 IF RE$ = "S" OR RE$ = "SUD" THEN V = 4 : N = 23 : RETURN
14150 IF RE$ = "E" OR RE$ = "EST" THEN V = 4 : N = 24 : RETURN
14160 IF RE$ = "O" OR RE$ = "W" OR RE$ = "OUEST" THEN V = 4 : N = 25 : RETURN
14170 IF RE$ = "REVENIR" OR RE$ = "RETOUR" THEN V = 4 : N = 26 : RETURN
14172 IF RE$ = "SIFFLER" THEN V = 18 : N = 15 : RETURN
14174 IF RE$ = "CALCULER" THEN V = 7 : N = 12 : RETURN
14176 EX$ = RE$ : IF LEFT$(EX$,9) = "CALCULER " THEN EX$ = MID$(EX$,10)
14177 IF LEFT$(EX$,5) = "CALC " THEN EX$ = MID$(EX$,6)
14178 T$ = "" : IF EX$ = "" THEN 14183
14179 FOR I = 1 TO LEN(EX$) : CH$ = MID$(EX$,I,1) : IF CH$ <> " " AND CH$ <> "=" THEN T$ = T$ + CH$
14180 NEXT I : IF LEN(T$) < 3 THEN 14183
14181 FOR I = 2 TO LEN(T$) - 1 : CH$ = MID$(T$,I,1) : OC = (CH$ = "+") + 2 * (CH$ = "-") + 3 * (CH$ = "*" OR CH$ = "X") + 4 * (CH$ = "/") : IF OC > 0 THEN GOTO 14430
14182 NEXT I
14183 P = 0 : FOR I = 1 TO LEN(RE$) : IF MID$(RE$,I,1) = " " THEN P = I : I = LEN(RE$)
14185 NEXT I
14190 IF P = 0 THEN GOSUB 14400 : IF DG = 1 THEN V = 5 : NU = VAL(RE$) : RETURN
14192 IF P = 0 THEN V$ = RE$ : R$ = "" : GOTO 14212
14210 V$ = LEFT$(RE$,P - 1) : R$ = MID$(RE$,P + 1)
14212 IF V$ = "AIDE" OR V$ = "HELP" OR V$ = "?" THEN V = 12 : RETURN
14214 IF V$ = "I" OR V$ = "INV" OR V$ = "INVENTAIRE" OR V$ = "SAC" THEN V = 13 : RETURN
14216 IF V$ = "SAUVE" OR V$ = "SAUVER" OR V$ = "SAUVEGARDER" OR V$ = "SAVE" THEN V = 14 : GOSUB 14490 : RETURN
14218 IF V$ = "CHARGE" OR V$ = "CHARGER" OR V$ = "REPRENDRE" OR V$ = "LOAD" THEN V = 15 : GOSUB 14490 : RETURN
14220 L = ASC(V$) - 65 : IF L < 0 OR L > 25 THEN L = 26
14222 IF VS%(L) = 0 THEN 14228
14224 FOR I = VS%(L) TO VE%(L) : IF V$ = VN$(I) THEN V = VC%(I) : I = VE%(L)
14226 NEXT I
14228 IF V = 28 THEN RETURN
14230 IF P = 0 THEN IF V = 1 THEN FL = 1 : RETURN
14232 IF P = 0 THEN IF V = 6 OR V = 7 OR V = 9 OR V >= 18 THEN RETURN
14235 IF P = 0 AND V > 0 THEN PRINT "PRECISEZ : ";V$;" + NOM" : GOTO 14000
14240 IF V = 0 THEN PRINT "VERBE INCONNU : ";V$ : GOTO 14000
14250 W$ = "" : R$ = R$ + " "
14260 FOR I = 1 TO LEN(R$) : CH$ = MID$(R$,I,1)
14270 IF CH$ <> " " AND CH$ <> "'" THEN W$ = W$ + CH$ : GOTO 14330
14280 IF W$ = "" THEN 14330
14290 GOSUB 14450 : IF W$ = "" THEN 14330
14300 L = ASC(W$) - 65 : IF L < 0 OR L > 25 THEN L = 26
14302 IF NS%(L) = 0 THEN 14318
14305 FOR K = NS%(L) TO NE%(L) : IF W$ = NN$(K) THEN N = NC%(K) : IF N1 = 0 THEN N1 = N : K = NE%(L) : GOTO 14315
14310 IF W$ = NN$(K) THEN N2 = N : K = NE%(L)
14315 NEXT K
14318 W$ = ""
14330 NEXT I
14340 IF NU > 0 AND (V = 4 OR V = 10) THEN V = 5
14350 IF N = 0 AND NU = 0 THEN PRINT "OBJET/LIEU INCONNU." : GOTO 14000
14360 RETURN
14400 DG = 1 : FOR I = 1 TO LEN(RE$) : C = ASC(MID$(RE$,I,1)) : IF C < 48 OR C > 57 THEN DG = 0
14410 NEXT I : RETURN
14420 DG = 1 : IF LEN(W$) = 0 THEN DG = 0 : RETURN
14422 DN = 0 : FOR J = 1 TO LEN(W$) : C = ASC(MID$(W$,J,1)) : IF C >= 48 AND C <= 57 THEN DN = 1 : GOTO 14426
14424 IF C <> 46 THEN DG = 0
14426 NEXT J : IF DN = 0 THEN DG = 0
14428 RETURN
14430 W$ = LEFT$(T$,I - 1) : GOSUB 14420 : IF DG = 0 THEN 14182
14432 AP = VAL(W$) : W$ = MID$(T$,I + 1) : GOSUB 14420 : IF DG = 0 THEN 14182
14434 BP = VAL(W$) : V = 19 : N = 12 : RETURN
14450 DG = 1 : FOR J = 1 TO LEN(W$) : C = ASC(MID$(W$,J,1)) : IF C < 48 OR C > 57 THEN DG = 0
14460 NEXT J : IF DG = 1 THEN NU = VAL(W$) : W$ = "" : RETURN
14470 IF W$ = "LE" OR W$ = "LA" OR W$ = "LES" OR W$ = "L" OR W$ = "UN" OR W$ = "UNE" OR W$ = "DES" OR W$ = "DU" OR W$ = "DE" THEN W$ = ""
14475 IF W$ = "D" OR W$ = "A" OR W$ = "AU" OR W$ = "DANS" OR W$ = "SUR" OR W$ = "AVEC" OR W$ = "CHEZ" OR W$ = "EN" THEN W$ = ""
14480 RETURN
14490 IF R$ = "" THEN SV$ = "GAG.SAV" : RETURN
14491 SV$ = "" : FOR I = 1 TO LEN(R$) : C = ASC(MID$(R$,I,1)) : IF (C >= 65 AND C <= 90) OR (C >= 48 AND C <= 57) THEN SV$ = SV$ + CHR$(C)
14492 NEXT I : IF SV$ = "" THEN SV$ = "GAG.SAV" : RETURN
14494 SV$ = LEFT$(SV$,8) + ".SAV" : RETURN

14500 PRINT "INVENTAIRE : "; : K = 0
14530 IF LOC%(1) = 0 THEN PRINT "5F "; : K = 1
14535 IF LOC%(4) = 0 THEN PRINT "PHOTO "; : K = 1
14540 IF LOC%(2) = 0 THEN PRINT "CALCULATRICE "; : K = 1
14545 IF LOC%(3) = 0 THEN PRINT "CIGARETTES "; : K = 1
14550 IF F%(13) = 1 THEN PRINT "BLOUSE "; : K = 1
14555 IF LOC%(6) = 0 THEN PRINT "CARNET "; : K = 1
14560 IF LOC%(7) = 0 THEN PRINT "PETARD "; : K = 1
14565 IF F%(7) = 1 THEN PRINT "PASSE-108 "; : K = 1
14570 IF LOC%(8) = 0 THEN PRINT "FIOLE "; : K = 1
14580 IF F%(6) = 1 THEN PRINT "[LUCAS] "; : K = 1
14590 IF K = 0 THEN PRINT "(VIDE)";
14600 PRINT : RETURN

15000 PRINT "N/S/E/O, PLAN, [RET]=VUE/TXT, I=SAC"
15020 PRINT "VERBES : EXAMINER, FOUILLER, LIRE, TAPER"
15025 PRINT " PRENDRE, OUVRIR, PARLER, DONNER, LANCER"
15035 PRINT " CALCULER (42*108), SIFFLER, DISTRAIRE" : RETURN

15500 POKE 34,20 : HOME : PRINT : POKE 230,32 : POKE 49236,0 : POKE 49235,0 : POKE 49232,0 : POKE 49239,0
15510 PRINT CHR$(4);"BLOAD PLAN.PIC,A$1360" : CALL 768
15520 IF R < 10 THEN PX = 7 + 56 * (ASC(MID$("102322341",R,1)) - 48) : PY = 22 + 46 * (ASC(MID$("111120220",R,1)) - 48) : HCOLOR=3 : HPLOT PX - 3,PY - 3 TO PX + 44,PY - 3 TO PX + 44,PY + 34 TO PX - 3,PY + 34 TO PX - 3,PY - 3
15525 IF R < 10 THEN HPLOT PX - 2,PY - 2 TO PX + 43,PY - 2 TO PX + 43,PY + 33 TO PX - 2,PY + 33 TO PX - 2,PY - 2
15530 IF F%(7) = 0 THEN XC = 140 : YC = 60 : GOSUB 15590
15535 IF F%(8) = 0 THEN XC = 223 : YC = 130 : GOSUB 15590
15540 VTAB 21 : HTAB 1 : PRINT "VOUS : ";MID$(RM$,R * 19 - 18,19);" [";R;"/9]"
15550 PRINT "108:";MID$("FEROUV",1 + 3 * F%(7),3);" LAB:";MID$("KLAOK ",1 + 3 * F%(8),3);" BLO:";MID$("NONOUI",1 + 3 * F%(13),3);" ALLIE:";MID$("NONLUC",1 + 3 * F%(6),3)
15560 PRINT "CADRE=VOUS  CROIX=ACCES BLOQUE"
15570 PRINT "APPUYEZ SUR UNE TOUCHE...";
15580 GET A$ : PRINT : TX = 0 : NP = 1 : POKE 34,4 : HOME : GOSUB 10010 : VTAB 21 : GOSUB 230 : RETURN
15590 HCOLOR=0 : FOR Y = YC - 5 TO YC + 5 : HPLOT XC - 5,Y TO XC + 5,Y : NEXT : HCOLOR=5 : FOR D = -1 TO 2 : HPLOT XC - 5 + D,YC - 5 TO XC + 5 + D,YC + 5 : HPLOT XC + 5 + D,YC - 5 TO XC - 5 + D,YC + 5 : NEXT : RETURN

16000 ONERR GOTO 16095
16020 PRINT CHR$(4);"OPEN ";SV$ : PRINT CHR$(4);"CLOSE ";SV$ : PRINT CHR$(4);"DELETE ";SV$
16040 PRINT CHR$(4);"OPEN ";SV$ : PRINT CHR$(4);"WRITE ";SV$ : PRINT R
16070 FOR I = 1 TO 16 : PRINT F%(I) : NEXT I
16075 FOR I = 1 TO 8 : PRINT LOC%(I) : NEXT I
16080 PRINT CHR$(4);"CLOSE ";SV$ : POKE 216,0 : PRINT "SAUVE DISQUE : ";SV$;" !" : GOTO 240
16095 POKE 216,0 : PRINT CHR$(4);"CLOSE" : PRINT "ERREUR SAUVEGARDE !" : GOTO 240

16500 ONERR GOTO 16600
16510 PRINT CHR$(4);"VERIFY ";SV$
16520 PRINT CHR$(4);"OPEN ";SV$ : PRINT CHR$(4);"READ ";SV$ : INPUT R
16550 FOR I = 1 TO 16 : INPUT F%(I) : NEXT I
16555 FOR I = 1 TO 8 : INPUT LOC%(I) : NEXT I
16560 PRINT CHR$(4);"CLOSE ";SV$ : POKE 216,0 : LR = 0 : TX = 0 : PRINT "CHARGEMENT OK (";SV$;") !" : GOTO 220
16600 POKE 216,0 : PRINT CHR$(4);"CLOSE" : PRINT "AUCUNE SAUVEGARDE (";SV$;") !" : GOTO 240

20000 TEXT : POKE 34,0 : HOME : POKE 250,4 : CALL 6528
20020 VTAB 6 : PRINT S$; : PRINT "           MISSION ECHOUEE !" : PRINT S$;
20050 PRINT : PRINT "RAYON LASER DU G.A.G. : DESINTEGRE !"
20070 PRINT : PRINT "REESSAYER (O/N) ?"
20080 GET A$ : IF A$ = "N" OR A$ = "n" THEN PRINT : PRINT "CHICKEN !" : END
20100 RUN
"""


def _build_sorted_vocab_data() -> str:
    """Genere les lignes DATA verbes/noms triees par ordre alphabetique pour indexation 1ere lettre."""
    verbs = [
        ("REGARDER", 1), ("EXAMINER", 1), ("INSPECTER", 1), ("VOIR", 1), ("OBSERVER", 1),
        ("CHERCHER", 1), ("FOUILLER", 1), ("LOOK", 1), ("OBS", 1), ("X", 1),
        ("PRENDRE", 2), ("RAMASSER", 2), ("VOLER", 2), ("ATTRAPER", 2), ("ENFILER", 2),
        ("PORTER", 2), ("SAISIR", 2), ("TAKE", 2), ("GET", 2),
        ("LIRE", 3), ("DECHIFFRER", 3), ("CONSULTER", 3), ("FEUILLETER", 3), ("READ", 3),
        ("ALLER", 4), ("ENTRER", 4), ("SORTIR", 4), ("REVENIR", 4), ("RETOUR", 4),
        ("DESCENDRE", 4), ("MONTER", 4), ("MARCHER", 4), ("COURIR", 4), ("GO", 4),
        ("OUVRIR", 5), ("DEVERROUILLER", 5), ("FORCER", 5), ("TAPER", 5), ("COMPOSER", 5),
        ("DIRE", 5), ("REPONDRE", 5), ("ESSAYER", 5), ("OPEN", 5),
        ("PARLER", 6), ("DISCUTER", 6), ("INTERROGER", 6), ("RECRUTER", 6), ("DEMANDER", 6),
        ("CONVAINCRE", 6), ("SALUER", 6), ("BONJOUR", 6), ("SALUT", 6), ("COUCOU", 6),
        ("MERCI", 6), ("TALK", 6),
        ("DONNER", 7), ("OFFRIR", 7), ("ACHETER", 7), ("PAYER", 7), ("MONTRER", 7),
        ("UTILISER", 7), ("VERSER", 7), ("METTRE", 7), ("CALCULER", 7), ("CALC", 7),
        ("GIVE", 7), ("USE", 7),
        ("TUER", 8), ("ASSASSINER", 8), ("ELIMINER", 8), ("ATTAQUER", 8), ("FRAPPER", 8),
        ("EMPOISONNER", 8), ("COGNER", 8), ("CASSER", 8), ("KILL", 8),
        ("CRIER", 9), ("HURLER", 9), ("INSULTER", 9), ("ENGUEULER", 9), ("INJURIER", 9), ("PROVOQUER", 9),
        ("ECRIRE", 10), ("TAGUER", 10), ("DESSINER", 10), ("GRAVER", 10),
        ("DISTRAIRE", 11), ("DETOURNER", 11), ("OCCUPER", 11), ("AIDER", 11),
        ("POSER", 16), ("DEPOSER", 16), ("LAISSER", 16),
        ("LANCER", 17), ("JETER", 17), ("ALLUMER", 17), ("BALANCER", 17), ("TIRER", 17),
        ("SIFFLER", 18), ("APPELER", 18),
        ("DANSER", 20), ("CHANTER", 20), ("FREDONNER", 20), ("RIRE", 20), ("RIGOLER", 20),
        ("FUMER", 21),
        ("DORMIR", 22), ("SIESTER", 22), ("ATTENDRE", 22),
        ("BOIRE", 23), ("MANGER", 23), ("GOUTER", 23), ("SIROTER", 23),
        ("SAUTER", 24), ("GRIMPER", 24), ("EMBRASSER", 25),
        ("PLEURER", 26), ("RALER", 26), ("PENSER", 27), ("REFLECHIR", 27),
        ("PLAN", 28), ("CARTE", 28), ("MAP", 28), ("AFFICHER", 28), ("OU", 28),
    ]
    nouns = [
        ("PORTE", 1), ("DOOR", 1), ("FENETRE", 2), ("WINDOW", 2), ("VITRE", 2),
        ("TABLES", 3), ("TABLE", 3), ("PUPITRE", 3), ("PUPITRES", 3), ("BUREAU", 3), ("CHAISE", 3),
        ("TABLEAU", 4), ("CRAIE", 4), ("NOMS", 5), ("NOM", 5), ("PHOTO", 6), ("POLAROID", 6),
        ("PANNEAU", 7), ("AFFICHE", 7), ("AVIS", 7), ("REGLEMENT", 7),
        ("MUR", 8), ("GRAFFITI", 9), ("GRAFFITIS", 9), ("TAG", 9),
        ("PIECE", 10), ("ARGENT", 10), ("FRANC", 10), ("FRANCS", 10), ("5F", 10), ("SOUS", 10), ("FRIC", 10),
        ("CASIER", 11), ("CASIERS", 11), ("CADENAS", 11), ("SERRURE", 11),
        ("CALCULATRICE", 12), ("CALCULETTE", 12), ("CALCU", 12),
        ("CARTABLE", 13), ("SAC", 13),
        ("CIGARETTES", 14), ("CIGARETTE", 14), ("PAQUET", 14), ("CLOPES", 14), ("CLOPE", 14), ("TABAC", 14),
        ("LUCAS", 15), ("CAMARADE", 15), ("ELEVE", 15), ("COPAIN", 15), ("POTE", 15), ("AMI", 15),
        ("KLAUS", 16), ("PION", 16), ("SURVEILLANT", 16),
        ("ARMOIRE", 17), ("PLACARD", 17), ("COFFRE", 17), ("DIGICODE", 17), ("CODE", 17),
        ("POISON", 18), ("FIOLE", 18), ("ACIDE", 18), ("ARME", 18),
        ("GERARD", 19), ("PROF", 19), ("PROFESSEUR", 19), ("ORDURE", 19), ("FUMIER", 19), ("ANGLAIS", 19),
        ("TASSE", 20), ("THE", 20), ("CAFE", 20), ("CLE", 21), ("PASSE", 21),
        ("NORD", 22), ("N", 22), ("SUD", 23), ("S", 23), ("EST", 24), ("E", 24), ("OUEST", 25), ("O", 25), ("W", 25),
        ("SALLE", 26), ("EQUIPE", 26), ("CLASSE", 26), ("COUR", 27), ("PREAU", 27),
        ("LABO", 28), ("CHIMIE", 28), ("SCIENCES", 28), ("COULOIR", 29),
        ("FRANCIS", 30), ("PERRIN", 30), ("CHEF", 30), ("PERMANENCE", 30), ("PERM", 30),
        ("MICHU", 31), ("CONCIERGE", 31), ("LOGE", 31), ("BLOUSE", 32),
        ("CARNET", 33), ("CAHIER", 33), ("PETARD", 34), ("REACTIFS", 35),
        ("SOL", 36), ("PARTERRE", 36), ("TERRE", 36),
        ("THEIERE", 37), ("BOULE", 37), ("TISANE", 37),
        ("POPCORN", 38), ("MUSIQUE", 38), ("CHANSON", 38),
        ("LUNETTES", 39), ("CHIGNON", 39), ("GAG", 40), ("MISSION", 40),
        ("PLAN", 41), ("CARTE", 41), ("MAP", 41), ("JEU", 41),
    ]
    verbs_sorted = sorted(verbs, key=lambda x: x[0]) + [("END", 0)]
    nouns_sorted = sorted(nouns, key=lambda x: x[0]) + [("END", 0)]

    def fmt_lines(items, start_ln):
        lines = []
        cur = []
        ln = start_ln
        for w, c in items:
            tok = f"{w},{c}"
            if cur and sum(len(t) + 1 for t in cur) + len(tok) > 160:
                lines.append(f"{ln} DATA " + ",".join(cur))
                ln += 10
                cur = [tok]
            else:
                cur.append(tok)
        if cur:
            lines.append(f"{ln} DATA " + ",".join(cur))
        return lines

    return "\n".join(fmt_lines(verbs_sorted, 12000) + fmt_lines(nouns_sorted, 12500))


GAG2026_BAS = GAG2026_BAS.replace("__SORTED_DATA_PLACEHOLDER__", _build_sorted_vocab_data())


def _compact_bas(src: str) -> str:
    """Compacte les espaces et fusionne les lignes sequentielles sures pour Applesoft."""
    raw_lines = [ln.strip() for ln in src.splitlines() if ln.strip()]
    refs = set()
    for raw in raw_lines:
        for m in re.finditer(r'(?:GOTO|GOSUB)\s*(\d+(?:\s*,\s*\d+)*)', raw, re.I):
            for num in re.findall(r'\d+', m.group(1)):
                refs.add(int(num))
        for m in re.finditer(r'THEN\s*(\d+)', raw, re.I):
            refs.add(int(m.group(1)))

    def strip_spaces(body: str) -> str:
        res = []
        i = 0
        in_str = False
        in_data = False
        while i < len(body):
            ch = body[i]
            if ch == '"':
                in_str = not in_str
                res.append(ch)
            elif in_str:
                res.append(ch)
            elif in_data:
                if ch == ':':
                    in_data = False
                if ch != ' ':
                    res.append(ch)
            else:
                if body[i:i + 4].upper() == 'DATA':
                    res.append('DATA')
                    i += 4
                    while i < len(body) and body[i] == ' ':
                        i += 1
                    in_data = True
                    continue
                if ch != ' ':
                    res.append(ch)
            i += 1
        return ''.join(res)

    def tail_unsafe(raw_body: str) -> bool:
        cleaned = re.sub(r'"[^"]*"', '""', raw_body).upper()
        return bool(re.search(r'\b(?:IF|GOTO|RETURN|END|RUN|ONERR|ON|DATA|REM)\b', cleaned))

    parsed = []
    for ln in raw_lines:
        m = re.match(r'^(\d+)\s*(.*)$', ln)
        parsed.append((int(m.group(1)), m.group(2), strip_spaces(m.group(2))))

    merged = []
    i = 0
    while i < len(parsed):
        lnum, raw_body, body = parsed[i]
        is_data = body.upper().startswith('DATA') and ':' not in re.sub(r'"[^"]*"', '', body)
        while i + 1 < len(parsed):
            n_num, n_raw_body, n_body = parsed[i + 1]
            if n_num in refs:
                break
            n_is_data = n_body.upper().startswith('DATA') and ':' not in re.sub(r'"[^"]*"', '', n_body)
            if is_data and n_is_data:
                cand = body + ',' + n_body[4:]
                if len(cand) <= 220:
                    body = cand
                    i += 1
                    continue
                break
            elif (not is_data) and (not n_is_data) and not tail_unsafe(raw_body):
                cand = body + ':' + n_body
                if len(cand) <= 220:
                    body = cand
                    raw_body = raw_body + ':' + n_raw_body
                    i += 1
                    continue
                break
            else:
                break
        merged.append(f"{lnum} {body}")
        i += 1
    return '\n'.join(merged)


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
    add_dos_file("INTRO", "A", bas2dsk.tokenize_program(INTRO_BAS))
    gag_bas = bas2dsk.tokenize_program(_compact_bas(GAG2026_BAS))
    assert len(gag_bas) <= 21000, f"GAG BASIC trop grand ({len(gag_bas)} o)"
    add_dos_file("GAG", "A", gag_bas)

    add_dos_file("LZ.BIN", "B", assemble_lz_decoder(), load_addr=0x0300, locked=True)
    scenes, sprite_specs = generate_scenes()
    photo_pics = generate_photo_pics(orig_disk)
    sprite_bin = assemble_sprite_blitter(sprite_specs)
    music_bin = assemble_music_engine()
    slide_bin = assemble_slide_engine(photo_pics, assemble_music_engine.track0_addr)
    max_pic = max(len(s) for s in scenes.values())
    assert len(sprite_bin) <= 0x1360 - 0x0800, f"SPRITE.BIN deborde ($1360): {len(sprite_bin)} o"
    assert max_pic <= 0x1980 - 0x1360, f".PIC deborde ($1980): {max_pic} o"
    assert len(music_bin) <= 0x2000 - 0x1980, f"MUSIC.BIN deborde ($2000): {len(music_bin)} o"
    print(f"RAM map OK: GAG={len(gag_bas)}o ($4001-${0x4001+len(gag_bas):04X}), SPRITE={len(sprite_bin)}o ($0800-${0x0800+len(sprite_bin):04X}), maxPIC={max_pic}o ($1360-${0x1360+max_pic:04X}), MUSIC={len(music_bin)}o ($1980-${0x1980+len(music_bin):04X}), SLIDE={len(slide_bin)}o ($0E00-${0x0E00+len(slide_bin):04X})")
    add_dos_file("SPRITE.BIN", "B", sprite_bin, load_addr=0x0800, locked=True)
    add_dos_file("MUSIC.BIN", "B", music_bin, load_addr=0x1980, locked=True)
    add_dos_file("SLIDE.BIN", "B", slide_bin, load_addr=0x0E00, locked=True)
    for sname, sbytes in scenes.items():
        add_dos_file(sname, "B", sbytes, load_addr=0x1360)
    for pname, pbytes in photo_pics.items():
        add_dos_file(pname, "B", pbytes, load_addr=0x6000)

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
