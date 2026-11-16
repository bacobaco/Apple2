#!/usr/bin/env python3
"""
build_pang_assets.py
Generates Apple II HGR pre-shifted sprite tables, lookup tables, 8x8 ASCII font,
tile bitmaps, item icons, 17 World Tour stage descriptors, and 17 procedural
landmark background definitions into pang_data.asm for Pang! (1989 Arcade port).
"""

import math
import os


def generate_hgr_tables():
    """HGR Page 1 scanline base addresses for lines 0..191 ($2000)."""
    hgr_lo = []
    hgr_hi = []
    for y in range(192):
        addr = 0x2000 + ((y % 8) * 0x400) + ((y // 64) * 0x28) + (((y % 64) // 8) * 0x80)
        hgr_lo.append(addr & 0xFF)
        hgr_hi.append((addr >> 8) & 0xFF)
    return hgr_lo, hgr_hi


def generate_bg_row_tables(bg_cache_addr=0x0980):
    """
    BgCache stores scanlines Y = 8..151 (144 lines), 36 inner bytes per line
    (screen byte columns 2..37). Pointers are pre-biased by -2 so
    `ldy TMP_COL / lda (BG_PTR_LO), y` works directly with TMP_COL in 2..37!
    For Y = 0..7, entries point safely to bg_cache_addr - 2 (unused in loop).
    """
    bg_lo = []
    bg_hi = []
    for y in range(152):
        row_idx = max(0, y - 8)
        addr = bg_cache_addr + row_idx * 36 - 2
        bg_lo.append(addr & 0xFF)
        bg_hi.append((addr >> 8) & 0xFF)
    return bg_lo, bg_hi


def parse_art_rows(art_lines):
    """Converts ASCII strings ('.' / ' ' vs '#') or int-bit lists to integer bitmasks."""
    rows = []
    if isinstance(art_lines[0], list):
        for r in art_lines:
            rows.append(sum((bit << x) for x, bit in enumerate(r)))
        return rows, len(art_lines[0]), len(art_lines)

    width = max(len(line.strip()) for line in art_lines if line.strip())
    for line in art_lines:
        s = line.strip()
        if not s:
            continue
        bits = 0
        for x, ch in enumerate(s):
            if ch not in ('.', ' '):
                bits |= (1 << x)
        rows.append(bits)
    return rows, width, len(rows)


def mirror_hgr_14(art_bits_20x14):
    """
    Horizontally mirrors a 14x20 HGR sprite while preserving Apple II NTSC
    odd/even color phase (axis between col 0..12 so col 1<->11, 2<->10, etc.)!
    """
    out = []
    for r in art_bits_20x14:
        mir = [0] * 14
        for x in range(13):
            mir[x] = r[12 - x]
        # preserve boot/hand extension at col 13 if col 0 was set
        if r[0]:
            mir[12] = 1
        out.append(mir)
    return out


def make_shifted_sprite(rows, bytes_per_line, palette_bit=0x80):
    """
    Produces 7 pre-shifted copies (shift 0..6) of a sprite.
    If palette_bit is 0x80, non-zero HGR bytes get bit 7 set for Group 1 colors.
    """
    shifts = []
    for shift in range(7):
        shift_data = []
        for row in rows:
            shifted = row << shift
            for b in range(bytes_per_line):
                byte_val = (shifted >> (b * 7)) & 0x7F
                if byte_val != 0 and palette_bit:
                    byte_val |= palette_bit
                shift_data.append(byte_val)
        shifts.append(shift_data)
    return shifts


def make_unshifted_2byte(art_lines, palette_bit=0x80):
    """Produces an unshifted 2-byte x H sprite aligned to an even HGR tile column."""
    rows, _, _ = parse_art_rows(art_lines)
    data = []
    for row in rows:
        for b in range(2):
            v = (row >> (b * 7)) & 0x7F
            if v != 0 and palette_bit:
                v |= palette_bit
            data.append(v)
    return data


# ===================================================================
# BUSTER PLAYER SPRITES (14x20 px -> 3 bytes/line x 20 lines x 7 shifts)
# Color convention (Group 1 = $80): Even X = Blue, Odd X = Orange, Adjacent = White
# ===================================================================

ART_PLAYER_R0 = [
    [0,0,0,1,0,1,0,1,0,1,0,0,0,0],  # 0: Cap dome (Orange)
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],  # 1: Cap body
    [0,0,0,1,0,1,0,1,0,1,1,1,0,0],  # 2: Cap visor pointing RIGHT
    [0,0,1,0,0,1,1,1,1,0,0,1,0,0],  # 3: Hair & forehead (White)
    [0,0,0,1,1,0,1,0,1,1,1,0,0,0],  # 4: Eye & cheek looking RIGHT
    [0,0,0,0,1,1,1,1,1,1,0,0,0,0],  # 5: Jaw & smile
    [0,0,0,0,1,1,1,1,0,0,0,0,0,0],  # 6: Neck
    [0,0,1,0,0,1,0,1,0,0,1,0,0,0],  # 7: Collar & Blue suspenders
    [0,1,1,0,0,1,0,1,0,0,1,1,0,0],  # 8: Chest & sleeves
    [1,0,1,0,0,1,0,1,0,0,1,0,1,0],  # 9: Torso & arms
    [0,0,1,0,1,1,1,1,0,1,0,0,0,0],  # 10: Belt / waist
    [0,0,1,0,1,0,0,1,0,1,0,0,0,0],  # 11: Blue dungarees
    [0,0,1,0,1,1,0,1,1,0,1,0,0,0],  # 12: Shorts pelvic
    [0,0,1,0,1,0,0,0,1,0,1,0,0,0],  # 13: Shorts legs
    [0,0,1,0,1,0,0,0,1,0,1,0,0,0],  # 14: Cuffs
    [0,0,0,1,0,0,0,0,0,1,0,0,0,0],  # 15: Knees
    [0,0,0,1,1,0,0,0,1,1,0,0,0,0],  # 16: White socks
    [0,0,1,1,0,0,0,0,0,1,1,1,0,0],  # 17: Boots facing RIGHT
    [0,0,1,1,1,0,0,0,0,1,1,1,1,0],  # 18: Feet
    [0,0,1,0,1,0,0,0,0,1,0,1,0,0],  # 19: Boot soles
]

ART_PLAYER_R1 = [
    [0,0,0,1,0,1,0,1,0,1,0,0,0,0],  # 0: Cap dome
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],  # 1: Cap body
    [0,0,0,1,0,1,0,1,0,1,1,1,0,0],  # 2: Cap visor pointing RIGHT
    [0,0,1,0,0,1,1,1,1,0,0,1,0,0],  # 3: Forehead
    [0,0,0,1,1,0,1,0,1,1,1,0,0,0],  # 4: Looking right
    [0,0,0,0,1,1,1,1,1,1,0,0,0,0],  # 5: Chin
    [0,0,0,0,1,1,1,1,0,0,0,0,0,0],  # 6: Neck
    [0,0,1,0,0,1,0,1,0,0,1,0,0,0],  # 7: Shoulders
    [0,1,1,0,0,1,0,1,0,0,0,1,1,0],  # 8: Swinging arms
    [1,0,1,0,0,1,0,1,0,0,1,0,1,0],  # 9: Torso
    [0,0,1,0,1,1,1,1,0,1,0,0,0,0],  # 10: Waist
    [0,0,1,0,1,1,0,1,1,0,0,0,0,0],  # 11: Stride hips
    [0,1,0,1,0,0,0,0,1,0,1,0,0,0],  # 12: Spread cuffs
    [0,1,0,1,0,0,0,0,0,1,0,1,0,0],  # 13: Spread shorts
    [0,0,1,0,0,0,0,0,0,0,1,0,0,0],  # 14: Knees
    [0,1,1,0,0,0,0,0,0,1,1,0,0,0],  # 15: Socks
    [0,1,1,1,0,0,0,0,0,0,1,1,0,0],  # 16: Stride boots
    [0,0,1,1,0,0,0,0,0,0,1,1,1,0],  # 17: Right toe forward
    [0,1,1,0,0,0,0,0,0,0,1,1,1,1],  # 18: Feet
    [0,1,0,1,0,0,0,0,0,0,1,0,1,0],  # 19: Soles
]

ART_PLAYER_L0 = mirror_hgr_14(ART_PLAYER_R0)
ART_PLAYER_L1 = mirror_hgr_14(ART_PLAYER_R1)

ART_PLAYER_SHOOT = [
    [0,0,0,0,0,0,1,1,0,0,0,0,0,0],  # 0: Muzzle tip
    [0,0,0,0,0,0,1,1,0,0,0,0,0,0],  # 1: Barrel
    [0,0,0,0,0,1,1,1,1,0,0,0,0,0],  # 2: Gun body
    [0,0,0,1,0,1,0,1,0,1,0,0,0,0],  # 3: Cap
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],  # 4: Cap brim
    [0,0,0,1,1,0,0,0,1,1,0,0,0,0],  # 5: Face looking up
    [0,0,0,0,1,1,0,1,1,0,0,0,0,0],  # 6: Chin
    [0,0,1,1,0,1,1,1,1,0,1,1,0,0],  # 7: Raised hands holding gun
    [0,1,0,1,0,0,1,1,0,0,1,0,1,0],  # 8: Arms
    [0,0,1,0,0,1,0,1,0,0,1,0,0,0],  # 9: Chest
    [0,0,1,0,0,1,0,1,0,0,1,0,0,0],  # 10: Torso
    [0,0,1,0,1,1,1,1,0,1,0,0,0,0],  # 11: Waist
    [0,0,1,0,1,1,0,1,1,0,1,0,0,0],  # 12: Shorts
    [0,1,0,1,0,0,0,0,1,0,1,0,0,0],  # 13: Braced stance
    [0,1,0,1,0,0,0,0,0,1,0,1,0,0],  # 14: Legs
    [0,0,1,0,0,0,0,0,0,0,1,0,0,0],  # 15: Bare knees
    [0,1,1,0,0,0,0,0,0,1,1,0,0,0],  # 16: Socks
    [0,1,1,1,0,0,0,0,0,1,1,1,0,0],  # 17: Boots
    [1,1,1,1,0,0,0,0,0,1,1,1,1,0],  # 18: Planted soles
    [1,0,1,0,0,0,0,0,0,0,1,0,1,0],  # 19: Treads
]

ART_PLAYER_HIT = [
    [0,1,0,0,0,1,1,0,0,0,0,1,0,0],  # 0: Stars
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],  # 1: Cap
    [0,0,0,1,0,1,0,1,1,1,0,0,0,0],  # 2: Brim
    [0,1,0,0,1,1,1,1,1,0,0,1,0,0],  # 3: Hair
    [0,0,1,0,1,0,0,0,1,0,1,0,0,0],  # 4: X eyes
    [0,0,0,1,0,0,0,0,0,1,0,0,0,0],  # 5: Nose
    [0,0,0,1,1,0,0,0,1,1,0,0,0,0],  # 6: Surprised mouth
    [0,0,0,0,1,0,0,0,1,0,0,0,0,0],  # 7: Jaw
    [1,1,0,0,1,1,1,1,1,0,0,1,1,0],  # 8: Flailing arms
    [1,0,1,0,0,1,0,1,0,0,1,0,1,0],  # 9: Torso
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],  # 10: Shirt
    [0,0,1,0,1,1,1,1,0,1,0,0,0,0],  # 11: Belt
    [0,0,1,0,1,1,0,1,1,0,1,0,0,0],  # 12: Shorts
    [0,1,1,0,0,0,0,0,0,0,1,1,0,0],  # 13: Kicked legs
    [1,1,0,0,0,0,0,0,0,0,0,1,1,0],  # 14: Legs out
    [1,0,1,0,0,0,0,0,0,0,1,0,1,0],  # 15: Knees
    [0,1,1,0,0,0,0,0,0,0,1,1,0,0],  # 16: Socks
    [1,1,1,0,0,0,0,0,0,0,1,1,1,0],  # 17: Boots
    [1,0,1,0,0,0,0,0,0,0,1,0,1,0],  # 18: Soles
    [0,1,1,0,1,1,0,0,1,1,0,1,1,0],  # 19: Dust
]

ART_PLAYER_CLIMB1 = [
    [0,0,0,1,0,1,0,1,0,1,0,0,0,0],
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],
    [0,0,1,1,0,1,0,1,0,1,1,0,0,0],
    [0,0,0,1,1,1,1,1,1,1,0,0,0,0],
    [0,0,0,0,1,0,1,0,1,0,0,0,0,0],
    [0,1,1,0,1,0,1,0,1,0,0,0,0,0],
    [0,1,0,0,1,0,0,0,1,0,0,1,1,0],
    [0,0,1,0,1,0,1,0,1,0,1,0,0,0],
    [0,0,0,1,0,1,0,1,0,1,0,0,0,0],
    [0,0,0,0,1,1,0,1,1,0,0,0,0,0],
    [0,0,0,1,0,1,0,1,0,1,0,0,0,0],
    [0,0,1,1,1,1,1,1,1,1,1,0,0,0],
    [0,0,1,0,1,0,1,0,1,0,1,0,0,0],
    [0,0,1,1,0,0,0,0,0,1,1,0,0,0],
    [0,0,1,0,0,0,0,0,0,0,1,0,0,0],
    [0,1,1,0,0,0,0,0,0,1,0,0,0,0],
    [1,1,1,0,0,0,0,0,0,1,1,0,0,0],
    [1,0,1,0,0,0,0,0,0,1,1,1,0,0],
    [0,0,0,0,0,0,0,0,1,1,1,1,0,0],
    [0,0,0,0,0,0,0,0,1,0,1,0,0,0],
]

ART_PLAYER_CLIMB2 = mirror_hgr_14(ART_PLAYER_CLIMB1)


# ===================================================================
# WEAPONS, POP SPLASH & ITEM SPRITES
# ===================================================================
ART_HARPOON_TIP = [
    "...#...",
    "..###..",
    ".#####.",
    "#######",
    "##.#.##",
    "#..#..#",
    "...#...",
    "...#...",
]

ART_GRAPPLE_CLAW = [
    "#.###.#",
    "#######",
    ".##.##.",
    "..###..",
    "...#...",
    "...#...",
    "...#...",
    "...#...",
]

ART_VULCAN_SHOT = [
    ".#...#.",
    "##...##",
    "##...##",
    ".#...#.",
    ".#...#.",
    ".......",
]

# 14x12 Pop Splash (unshifted 2-byte)
ART_POP_SPLASH = [
    "..#....#....#.",
    "...#..###..#..",
    ".#..#######..#",
    "..###.....###.",
    "###.........##",
    "##...........#",
    "###.........##",
    "..###.....###.",
    ".#..#######..#",
    "...#..###..#..",
    "..#....#....#.",
    "..............",
]

# 14x12 Power-Up & Bonus Item Icons (unshifted 2-byte aligned sprites)
ITEM_ART = {
    "DOUBLE": [  # Double Wire 'D' box
        ".############.",
        "##..........##",
        "#..#####.....#",
        "#..##..##....#",
        "#..##...##...#",
        "#..##...##...#",
        "#..##...##...#",
        "#..##..##....#",
        "#..#####.....#",
        "#............#",
        "##..........##",
        ".############.",
    ],
    "POWER": [   # Power/Grapple Wire 'P' box
        ".############.",
        "##..........##",
        "#..######....#",
        "#..##...##...#",
        "#..##...##...#",
        "#..######....#",
        "#..##........#",
        "#..##........#",
        "#..##........#",
        "#............#",
        "##..........##",
        ".############.",
    ],
    "VULCAN": [  # Vulcan Gun 'V' box
        ".############.",
        "##..........##",
        "#..##...##...#",
        "#..##...##...#",
        "#..##...##...#",
        "#...##.##....#",
        "#...##.##....#",
        "#....###.....#",
        "#.....#......#",
        "#............#",
        "##..........##",
        ".############.",
    ],
    "DYNAMITE": [  # Flashing Dynamite stick
        ".........##.#.",
        "........#..#..",
        ".......##.....",
        "...######.....",
        "..########....",
        "..##.##.##....",
        "..########....",
        "..##.##.##....",
        "..########....",
        "...######.....",
        "..............",
        "..............",
    ],
    "CLOCK": [   # Stopwatch freeze
        ".....####.....",
        "......##......",
        "...########...",
        "..##......##..",
        ".##...##...##.",
        ".##...##...##.",
        ".##...####.##.",
        ".##........##.",
        "..##......##..",
        "...########...",
        "..............",
        "..............",
    ],
    "SHIELD": [  # Protective barrier orb
        "....######....",
        "..##########..",
        ".###......###.",
        "###..####..###",
        "##..######..##",
        "##..######..##",
        "###..####..###",
        ".###......###.",
        "..##########..",
        "....######....",
        "..............",
        "..............",
    ],
    "FRUIT": [   # Cherries / Bonus fruit
        ".......##.....",
        ".....######...",
        "....##....##..",
        "...##......#..",
        "..####...####.",
        ".######.######",
        ".######.######",
        ".##.###.##.###",
        ".######.######",
        "..####...####.",
        "..............",
        "..............",
    ],
    "1UP": [     # Extra Life badge
        ".############.",
        "##..........##",
        "#..#..#..#.##.",
        "#.##..#..#.#.#",
        "#..#..#..#.##.",
        "#..#..#..#.#..",
        "#..#..####.#..",
        "#.............",
        "#..########...",
        "#............#",
        "##..........##",
        ".############.",
    ],
}


def make_bubble_art(w, h):
    """
    Generates an elliptical Apple II HGR bubble (width w, height h) whose
    interior uses odd-column bits `(x % 2) == 1` so:
      - At even X with bit7=1 -> Pure ORANGE
      - At odd  X with bit7=1 -> Pure BLUE
      - At even X with bit7=0 -> Pure GREEN
    while the crisp outer rim and top-left specular highlight use solid `11` WHITE!
    """
    if w == 7 and h == 7:
        return [
            "..###..",
            ".#####.",
            "###.###",
            "#.#.#.#",
            "###.#.#",
            ".#####.",
            "..###..",
        ]

    rx = w / 2.0
    ry = h / 2.0
    hl_x = w * 0.30
    hl_y = h * 0.28
    hl_r = max(1.0, min(w, h) * 0.14)
    halo_r = hl_r + 1.15

    lines = []
    for y in range(h):
        dy = (y - ry + 0.5) / ry
        row = ""
        for x in range(w):
            dx = (x - rx + 0.5) / rx
            dist = math.sqrt(dx * dx + dy * dy)
            if dist <= 1.02:
                hl_d = math.sqrt((x + 0.5 - hl_x) ** 2 + (y + 0.5 - hl_y) ** 2)
                if dist >= 0.87:
                    row += "#"  # White/bright thin crisp rim
                elif hl_d <= hl_r:
                    row += "#"  # Specular reflection
                elif hl_d <= halo_r:
                    row += "."  # Dark halo around reflection
                else:
                    row += "#" if (x % 2 == 1) else "."
            else:
                row += "."
        lines.append(row)
    return lines


# ===================================================================
# CONTIGUOUS 8x8 ASCII FONT (ASCII 32..90)
# ===================================================================
FONT_RAW = {
    32: ["........","........","........","........","........","........","........","........"],
    33: ["...##...","...##...","...##...","...##...","...##...","........","...##...","........"],
    34: [".##..##.",".##..##.",".##..##.","........","........","........","........","........"],
    35: [".##..##.","########",".##..##.",".##..##.","########",".##..##.",".##..##.","........"],
    36: ["...##...","..####..","#.##..#.","..####..","...##.#.","..####..","...##...","........"],
    37: ["##...##.","##..##..","...##...","..##....",".##...##","##....##","........","........"],
    38: [".####...",".##..##.",".##..##.",".####...",".##..##.","##..###.",".####.##","........"],
    39: ["...##...","...##...","...##...","........","........","........","........","........"],
    40: ["....##..","...##...","..##....","..##....","..##....","...##...","....##..","........"],
    41: ["..##....","...##...","....##..","....##..","....##..","...##...","..##....","........"],
    42: ["........",".##..##.","..####..","########","..####..",".##..##.","........","........"],
    43: ["........","...##...","...##...","########","...##...","...##...","........","........"],
    44: ["........","........","........","........","........","...##...","...##...","..##...."],
    45: ["........","........","........","########","........","........","........","........"],
    46: ["........","........","........","........","........","...##...","...##...","........"],
    47: ["......##",".....##.","....##..","...##...","..##....",".##.....","##......","........"],
    48: [".######.","##....##","##..#.##","##.##.##","##.#..##","##....##",".######.","........"],
    49: ["...##...","..###...","...##...","...##...","...##...","...##...","..####..","........"],
    50: [".######.","##....##","......##","..#####.","##......","##......","########","........"],
    51: [".######.","##....##","......##","...####.","......##","##....##",".######.","........"],
    52: ["...##...","..###...",".##.##..","##..##..","########","....##..","....##..","........"],
    53: ["########","##......","######..","......##","......##","##....##",".######.","........"],
    54: [".######.","##....##","##......","######..","##....##","##....##",".######.","........"],
    55: ["########","......##",".....##.","....##..","...##...","...##...","...##...","........"],
    56: [".######.","##....##","##....##",".######.","##....##","##....##",".######.","........"],
    57: [".######.","##....##","##....##",".#######","......##","##....##",".######.","........"],
    58: ["........","...##...","...##...","........","...##...","...##...","........","........"],
    59: ["........","...##...","...##...","........","...##...","...##...","..##....","........"],
    60: ["....##..","...##...","..##....",".##.....","..##....","...##...","....##..","........"],
    61: ["........","........","########","........","########","........","........","........"],
    62: ["..##....","...##...","....##..",".....##.","....##..","...##...","..##....","........"],
    63: [".######.","##....##","......##","...####.","...##...","........","...##...","........"],
    64: [".######.","##....##","##.####.","##.##.##","##.####.","##......",".######.","........"],
    65: [".######.","##....##","##....##","########","##....##","##....##","##....##","........"],
    66: ["#######.","##....##","##....##","#######.","##....##","##....##","#######.","........"],
    67: [".######.","##....##","##......","##......","##......","##....##",".######.","........"],
    68: ["######..","##...###","##....##","##....##","##....##","##...###","######..","........"],
    69: ["########","##......","##......","######..","##......","##......","########","........"],
    70: ["########","##......","##......","######..","##......","##......","##......","........"],
    71: [".######.","##....##","##......","##..####","##....##","##....##",".######.","........"],
    72: ["##....##","##....##","##....##","########","##....##","##....##","##....##","........"],
    73: [".######.","...##...","...##...","...##...","...##...","...##...",".######.","........"],
    74: ["....####","......##","......##","......##","##....##","##....##",".######.","........"],
    75: ["##....##","##...##.","##..##..","#####...","##..##..","##...##.","##....##","........"],
    76: ["##......","##......","##......","##......","##......","##......","########","........"],
    77: ["##....##","###..###","########","##.##.##","##....##","##....##","##....##","........"],
    78: ["##....##","###...##","####..##","##.##.##","##..####","##...###","##....##","........"],
    79: [".######.","##....##","##....##","##....##","##....##","##....##",".######.","........"],
    80: ["#######.","##....##","##....##","#######.","##......","##......","##......","........"],
    81: [".######.","##....##","##....##","##....##","##..####","##....##",".######.",".....###"],
    82: ["#######.","##....##","##....##","#######.","##..##..","##...##.","##....##","........"],
    83: [".######.","##....##","##......",".######.","......##","##....##",".######.","........"],
    84: ["########","...##...","...##...","...##...","...##...","...##...","...##...","........"],
    85: ["##....##","##....##","##....##","##....##","##....##","##....##",".######.","........"],
    86: ["##....##","##....##","##....##","##....##",".##..##.",".##..##.","...##...","........"],
    87: ["##....##","##....##","##....##","##.##.##","########","###..###","##....##","........"],
    88: ["##....##",".##..##.","..####..","...##...","..####..",".##..##.","##....##","........"],
    89: ["##....##","##....##",".##..##.","...##...","...##...","...##...","...##...","........"],
    90: ["########","......##",".....##.","....##..","...##...","..##....","########","........"],
}


# ===================================================================
# 17 WORLD TOUR STAGES (20x19 grid: cols 1..18 playable, rows 1..18 Y=8..151)
# Player start X_rel in 0..251, Y=132 on floor (row 18 bottoms at Y=152).
# Balls: (size 0=XL..3=S, color 0=Orange 1=Blue 2=Green, x_rel, y, vx_dir 0=R 1=L)
# Tile types: 1=SOLID, 2=BREAK1 (Orange), 3=LADDER, 4=BREAK2 (Blue crystal)
# ===================================================================
T_SOLID = 1
T_BREAK = 2
T_LADDER = 3
T_BREAK2 = 4

C_ORANGE = 0
C_BLUE = 1
C_GREEN = 2

S_XL, S_L, S_M, S_S = 0, 1, 2, 3

STAGES = [
    # 1. MT. FUJI (1-1): Open arena, 1 XL Orange bubble
    ("   MT. FUJI   ", 100, 118, 132, 0,
     [],
     [(S_XL, C_ORANGE, 76, 26, 0)]),

    # 2. MT. KEIRIN (1-2): Central elevated platforms + ladder + side breakables
    ("  MT. KEIRIN  ", 100, 118, 132, 1,
     [(5, 8, 10, 10, T_SOLID), (11, 14, 10, 10, T_SOLID), (9, 10, 10, 18, T_LADDER),
      (2, 3, 7, 7, T_BREAK), (16, 17, 7, 7, T_BREAK)],
     [(S_XL, C_ORANGE, 34, 24, 0), (S_M, C_BLUE, 196, 36, 1)]),

    # 3. EMERALD TEMPLE (1-3): Breakable central bridge, 2 ladders, 2 L balls
    ("EMERALD TEMPLE", 100, 118, 132, 2,
     [(3, 5, 11, 11, T_SOLID), (14, 16, 11, 11, T_SOLID),
      (6, 13, 11, 11, T_BREAK2), (3, 3, 11, 18, T_LADDER), (16, 16, 11, 18, T_LADDER)],
     [(S_L, C_GREEN, 52, 26, 0), (S_L, C_BLUE, 176, 26, 1)]),

    # 4. ANGKOR WAT (2-1): Stepped temple ledges + ladders + 1 XL + 2 M
    ("  ANKOR WATT  ", 100, 118, 132, 3,
     [(6, 13, 7, 7, T_BREAK), (2, 5, 12, 12, T_SOLID), (14, 17, 12, 12, T_SOLID),
      (5, 5, 12, 18, T_LADDER), (14, 14, 12, 18, T_LADDER)],
     [(S_XL, C_ORANGE, 106, 22, 0), (S_M, C_GREEN, 30, 56, 0), (S_M, C_GREEN, 206, 56, 1)]),

    # 5. AUSTRALIA (2-2): Central pillars trapping bubbles + breakable rafters
    ("  AUSTRALIA   ", 100, 118, 132, 4,
     [(5, 5, 6, 13, T_SOLID), (14, 14, 6, 13, T_SOLID),
      (6, 13, 6, 6, T_BREAK2), (2, 4, 10, 10, T_BREAK), (15, 17, 10, 10, T_BREAK)],
     [(S_L, C_ORANGE, 22, 22, 0), (S_L, C_BLUE, 112, 64, 0), (S_L, C_GREEN, 208, 22, 1)]),

    # 6. TAJ MAHAL (2-3): Twin domes & 3 ladders, 2 XL bubbles
    ("  TAJ MAHAL   ", 110, 118, 132, 5,
     [(2, 7, 11, 11, T_SOLID), (12, 17, 11, 11, T_SOLID), (8, 11, 6, 6, T_BREAK),
      (2, 2, 11, 18, T_LADDER), (17, 17, 11, 18, T_LADDER), (9, 9, 6, 18, T_LADDER)],
     [(S_XL, C_BLUE, 34, 24, 0), (S_XL, C_ORANGE, 186, 24, 1)]),

    # 7. LENINGRAD (3-1): Multi-tier fortress platforms, 4 M bubbles
    ("  LENINGRAD   ", 100, 118, 132, 6,
     [(3, 6, 7, 7, T_SOLID), (13, 16, 7, 7, T_SOLID),
      (7, 12, 10, 10, T_BREAK2), (2, 5, 14, 14, T_BREAK), (14, 17, 14, 14, T_BREAK),
      (6, 6, 7, 18, T_LADDER), (13, 13, 7, 18, T_LADDER)],
     [(S_M, C_ORANGE, 26, 22, 0), (S_M, C_BLUE, 84, 44, 0),
      (S_M, C_GREEN, 152, 44, 1), (S_M, C_ORANGE, 210, 22, 1)]),

    # 8. PARIS (3-2): Eiffel pyramid tiers & center ladder
    ("    PARIS     ", 110, 118, 132, 7,
     [(7, 12, 6, 6, T_SOLID), (4, 8, 10, 10, T_BREAK), (11, 15, 10, 10, T_BREAK),
      (2, 5, 14, 14, T_SOLID), (14, 17, 14, 14, T_SOLID), (9, 9, 6, 18, T_LADDER)],
     [(S_XL, C_GREEN, 110, 18, 0), (S_L, C_BLUE, 24, 48, 0), (S_L, C_ORANGE, 200, 48, 1)]),

    # 9. LONDON (3-3): Tower Bridge twin columns + drawbridge walkway
    ("    LONDON    ", 110, 118, 132, 8,
     [(5, 5, 5, 13, T_SOLID), (14, 14, 5, 13, T_SOLID),
      (6, 13, 10, 10, T_BREAK), (6, 13, 5, 5, T_BREAK2),
      (4, 4, 10, 18, T_LADDER), (15, 15, 10, 18, T_LADDER)],
     [(S_XL, C_BLUE, 18, 26, 0), (S_XL, C_ORANGE, 204, 26, 1)]),

    # 10. BARCELONA (4-1): Breakable brick mosaic & bouncy L/M bubbles
    ("  BARCELONA   ", 110, 118, 132, 9,
     [(3, 5, 6, 6, T_BREAK), (8, 11, 6, 6, T_BREAK2), (14, 16, 6, 6, T_BREAK),
      (5, 8, 10, 10, T_BREAK2), (11, 14, 10, 10, T_BREAK2),
      (2, 4, 14, 14, T_SOLID), (15, 17, 14, 14, T_SOLID),
      (4, 4, 14, 18, T_LADDER), (15, 15, 14, 18, T_LADDER)],
     [(S_L, C_GREEN, 42, 22, 0), (S_L, C_ORANGE, 186, 22, 1),
      (S_M, C_BLUE, 90, 80, 0), (S_M, C_BLUE, 146, 80, 1)]),

    # 11. ATHENS (4-2): Parthenon pillars + lintel of breakable blocks
    ("    ATHENS    ", 110, 118, 132, 10,
     [(2, 17, 6, 6, T_BREAK), (4, 4, 7, 14, T_SOLID), (9, 9, 7, 14, T_SOLID),
      (14, 14, 7, 14, T_SOLID), (2, 2, 6, 18, T_LADDER), (17, 17, 6, 18, T_LADDER)],
     [(S_XL, C_ORANGE, 62, 16, 0), (S_XL, C_BLUE, 154, 16, 1), (S_L, C_GREEN, 112, 82, 0)]),

    # 12. EGYPT (4-3): Stepped pyramid of breakable blocks trapping gems & balls
    ("    EGYPT     ", 120, 28, 132, 11,
     [(8, 11, 6, 6, T_BREAK), (6, 13, 9, 9, T_BREAK), (4, 15, 12, 12, T_BREAK2),
      (2, 3, 12, 18, T_LADDER), (16, 17, 12, 18, T_LADDER)],
     [(S_XL, C_ORANGE, 188, 22, 1), (S_M, C_GREEN, 94, 52, 0), (S_M, C_BLUE, 132, 52, 1)]),

    # 13. KENYA (5-1): Savannah canopy platforms + 4 ladders
    ("    KENYA     ", 110, 118, 132, 12,
     [(2, 6, 8, 8, T_SOLID), (8, 11, 11, 11, T_BREAK2), (13, 17, 8, 8, T_SOLID),
      (3, 3, 8, 18, T_LADDER), (7, 7, 11, 18, T_LADDER),
      (12, 12, 11, 18, T_LADDER), (16, 16, 8, 18, T_LADDER)],
     [(S_L, C_ORANGE, 36, 22, 0), (S_L, C_GREEN, 114, 22, 1), (S_L, C_BLUE, 194, 22, 0)]),

    # 14. NEW YORK (5-2): Skyscraper twin towers & bridges
    ("   NEW YORK   ", 120, 118, 132, 13,
     [(4, 5, 5, 14, T_SOLID), (14, 15, 5, 14, T_SOLID),
      (6, 13, 7, 7, T_BREAK), (6, 13, 12, 12, T_BREAK2),
      (3, 3, 5, 18, T_LADDER), (16, 16, 5, 18, T_LADDER)],
     [(S_XL, C_BLUE, 92, 16, 0), (S_XL, C_ORANGE, 126, 16, 1),
      (S_M, C_GREEN, 16, 36, 0), (S_M, C_GREEN, 220, 36, 1)]),

    # 15. MAYA (5-3): Stepped Chichen Itza temple, 3 XL balls
    ("     MAYA     ", 120, 118, 132, 14,
     [(7, 12, 5, 5, T_SOLID), (5, 14, 9, 9, T_BREAK), (3, 16, 13, 13, T_BREAK2),
      (2, 2, 13, 18, T_LADDER), (17, 17, 13, 18, T_LADDER), (9, 9, 5, 13, T_LADDER)],
     [(S_XL, C_GREEN, 24, 18, 0), (S_XL, C_ORANGE, 110, 14, 0), (S_XL, C_BLUE, 196, 18, 1)]),

    # 16. ANTARCTICA (6-1): Glacial ice overhangs
    ("  ANTARCTICA  ", 120, 118, 132, 15,
     [(2, 7, 6, 6, T_SOLID), (12, 17, 6, 6, T_SOLID), (8, 11, 6, 6, T_BREAK2),
      (4, 8, 12, 12, T_BREAK2), (11, 15, 12, 12, T_BREAK2),
      (7, 7, 6, 18, T_LADDER), (12, 12, 6, 18, T_LADDER)],
     [(S_XL, C_BLUE, 38, 18, 0), (S_XL, C_GREEN, 182, 18, 1),
      (S_L, C_ORANGE, 88, 68, 0), (S_L, C_ORANGE, 142, 68, 1)]),

    # 17. EASTER ISLAND (6-2 / FINALE): Moai columns & fortress Finale
    ("EASTER ISLAND ", 120, 118, 132, 16,
     [(3, 4, 8, 14, T_SOLID), (15, 16, 8, 14, T_SOLID),
      (8, 11, 8, 12, T_BREAK), (5, 14, 5, 5, T_BREAK2),
      (2, 2, 8, 18, T_LADDER), (17, 17, 8, 18, T_LADDER),
      (7, 7, 5, 18, T_LADDER), (12, 12, 5, 18, T_LADDER)],
     [(S_XL, C_ORANGE, 22, 16, 0), (S_XL, C_BLUE, 198, 16, 1),
      (S_L, C_GREEN, 80, 18, 0), (S_L, C_ORANGE, 150, 18, 1)]),
]


# ===================================================================
# PROCEDURAL LANDMARK VECTOR OPCODES FOR BgCache (X_px in 0..251, Y in 8..151)
#   LM_HLINE = 1: .byte 1, y, x1_px, x2_px, mat
#   LM_RECT  = 2: .byte 2, y1, y2, x1_px, x2_px, mat
#   LM_CONE  = 3: .byte 3, y1, y2, x1_px, x2_px, step_mode, mat
#     step_mode: 0=45d (+-1/line), 1=63d (+-1/2 lines), 2=26d (+-2/line), 3=76d (+-1/4 lines)
#   LM_END   = $FF
# ===================================================================
LM_HLINE = 1
LM_RECT = 2
LM_CONE = 3
LM_END = 255

# Materials (indices into lm_mat_even / lm_mat_odd / lm_mat_mode in pang.asm)
M_WHITE = 0
M_WHITE_SHADE = 1
M_BLUE = 2
M_BLUE_SHADE = 3
M_ORANGE = 4
M_GOLD_SHADE = 5
M_GREEN = 6
M_GREEN_SHADE = 7
M_VIOLET_SHADE = 8
M_ARCH_CUT = 9

LANDMARKS = [
    # 0: MT. FUJI (Snow cone, rising sun, sky cloud, Torii gate, green horizon)
    [(LM_HLINE, 26, 20, 56, M_WHITE_SHADE),
     (LM_RECT, 20, 32, 194, 210, M_ORANGE),
     (LM_CONE, 34, 128, 120, 132, 0, M_BLUE_SHADE),
     (LM_CONE, 34, 58, 120, 132, 0, M_WHITE),
     (LM_RECT, 96, 128, 30, 35, M_ORANGE),
     (LM_RECT, 96, 128, 56, 61, M_ORANGE),
     (LM_HLINE, 92, 18, 72, M_ORANGE),
     (LM_HLINE, 102, 24, 66, M_GOLD_SHADE),
     (LM_RECT, 128, 133, 0, 251, M_GREEN_SHADE)],
    # 1: MT. KEIRIN (Moon, steep limestone karst peaks, golden Pagoda, river bank)
    [(LM_RECT, 18, 28, 26, 38, M_WHITE),
     (LM_CONE, 42, 126, 36, 44, 1, M_BLUE_SHADE),
     (LM_CONE, 24, 126, 118, 134, 1, M_BLUE_SHADE),
     (LM_CONE, 46, 126, 198, 208, 1, M_GREEN_SHADE),
     (LM_RECT, 90, 126, 174, 200, M_GOLD_SHADE),
     (LM_RECT, 108, 126, 182, 192, M_ARCH_CUT),
     (LM_CONE, 82, 90, 176, 198, 2, M_ORANGE),
     (LM_CONE, 72, 80, 180, 194, 2, M_ORANGE),
     (LM_RECT, 62, 72, 186, 188, M_WHITE),
     (LM_RECT, 126, 132, 0, 251, M_GREEN_SHADE)],
    # 2: EMERALD TEMPLE (Thai Wat gold/emerald spires + sanctuary portal)
    [(LM_CONE, 18, 86, 122, 130, 3, M_GOLD_SHADE),
     (LM_CONE, 44, 94, 62, 70, 3, M_GREEN_SHADE),
     (LM_CONE, 44, 94, 182, 190, 3, M_GREEN_SHADE),
     (LM_CONE, 76, 88, 100, 152, 2, M_GOLD_SHADE),
     (LM_RECT, 88, 130, 68, 184, M_GREEN_SHADE),
     (LM_RECT, 108, 130, 114, 138, M_ARCH_CUT),
     (LM_RECT, 130, 134, 0, 251, M_GREEN)],
    # 3: ANGKOR WAT (5 Khmer lotus towers + colonnaded sandstone gallery)
    [(LM_CONE, 26, 76, 122, 130, 3, M_VIOLET_SHADE),
     (LM_CONE, 42, 82, 82, 90, 3, M_VIOLET_SHADE),
     (LM_CONE, 42, 82, 162, 170, 3, M_VIOLET_SHADE),
     (LM_CONE, 54, 86, 46, 54, 3, M_GOLD_SHADE),
     (LM_CONE, 54, 86, 198, 206, 3, M_GOLD_SHADE),
     (LM_RECT, 80, 130, 36, 216, M_VIOLET_SHADE),
     (LM_RECT, 100, 130, 114, 138, M_ARCH_CUT),
     (LM_RECT, 104, 126, 72, 92, M_ARCH_CUT),
     (LM_RECT, 104, 126, 160, 180, M_ARCH_CUT),
     (LM_RECT, 130, 134, 0, 251, M_GREEN_SHADE)],
    # 4: AUSTRALIA (Uluru desert monolith + Sydney Opera white shell sails)
    [(LM_CONE, 80, 130, 32, 96, 1, M_GOLD_SHADE),
     (LM_HLINE, 80, 32, 96, M_ORANGE),
     (LM_CONE, 58, 122, 146, 152, 1, M_WHITE_SHADE),
     (LM_CONE, 68, 122, 180, 186, 1, M_WHITE_SHADE),
     (LM_CONE, 82, 122, 212, 218, 1, M_WHITE),
     (LM_RECT, 120, 128, 122, 240, M_BLUE_SHADE),
     (LM_RECT, 128, 134, 0, 251, M_BLUE)],
    # 5: TAJ MAHAL (White marble onion dome + 4 minarets + iwan arch)
    [(LM_RECT, 52, 126, 26, 33, M_WHITE_SHADE),
     (LM_RECT, 64, 126, 52, 58, M_WHITE_SHADE),
     (LM_RECT, 64, 126, 194, 200, M_WHITE_SHADE),
     (LM_RECT, 52, 126, 219, 226, M_WHITE_SHADE),
     (LM_RECT, 26, 36, 124, 128, M_GOLD_SHADE),
     (LM_CONE, 36, 52, 118, 134, 2, M_WHITE_SHADE),
     (LM_RECT, 52, 74, 86, 166, M_WHITE_SHADE),
     (LM_RECT, 74, 126, 66, 186, M_WHITE_SHADE),
     (LM_RECT, 90, 126, 108, 144, M_ARCH_CUT),
     (LM_RECT, 126, 133, 18, 234, M_BLUE_SHADE)],
    # 6: LENINGRAD (St. Basil colorful onion domes & Red Square)
    [(LM_CONE, 22, 70, 122, 130, 3, M_GOLD_SHADE),
     (LM_CONE, 42, 58, 66, 74, 2, M_BLUE_SHADE),
     (LM_RECT, 58, 72, 46, 94, M_BLUE_SHADE),
     (LM_CONE, 42, 58, 178, 186, 2, M_GREEN_SHADE),
     (LM_RECT, 58, 72, 158, 206, M_GREEN_SHADE),
     (LM_RECT, 70, 130, 42, 210, M_GOLD_SHADE),
     (LM_HLINE, 70, 40, 212, M_WHITE),
     (LM_RECT, 102, 130, 114, 138, M_ARCH_CUT),
     (LM_RECT, 130, 134, 0, 251, M_VIOLET_SHADE)],
    # 7: PARIS (Eiffel Tower lattice, 2 observation decks, base arch & clouds)
    [(LM_HLINE, 22, 16, 48, M_WHITE_SHADE),
     (LM_HLINE, 28, 196, 232, M_WHITE_SHADE),
     (LM_RECT, 16, 34, 123, 129, M_GOLD_SHADE),
     (LM_CONE, 34, 80, 118, 134, 1, M_GOLD_SHADE),
     (LM_CONE, 80, 132, 95, 157, 0, M_GOLD_SHADE),
     (LM_HLINE, 80, 90, 162, M_ORANGE),
     (LM_HLINE, 108, 62, 190, M_ORANGE),
     (LM_CONE, 112, 132, 108, 144, 0, M_ARCH_CUT),
     (LM_RECT, 132, 136, 0, 251, M_GREEN_SHADE)],
    # 8: LONDON (Big Ben clock tower + Tower Bridge & River Thames)
    [(LM_CONE, 22, 48, 58, 64, 3, M_GREEN_SHADE),
     (LM_RECT, 48, 130, 44, 78, M_GOLD_SHADE),
     (LM_RECT, 54, 68, 50, 72, M_WHITE),
     (LM_CONE, 40, 56, 134, 140, 1, M_BLUE_SHADE),
     (LM_RECT, 56, 130, 126, 148, M_VIOLET_SHADE),
     (LM_CONE, 40, 56, 206, 212, 1, M_BLUE_SHADE),
     (LM_RECT, 56, 130, 198, 220, M_VIOLET_SHADE),
     (LM_HLINE, 68, 148, 198, M_BLUE),
     (LM_HLINE, 104, 102, 242, M_BLUE),
     (LM_RECT, 130, 134, 0, 251, M_BLUE_SHADE)],
    # 9: BARCELONA (Sagrada Familia 4 sculpted Gaudí towers)
    [(LM_CONE, 30, 82, 56, 62, 3, M_GOLD_SHADE),
     (LM_CONE, 20, 82, 96, 102, 3, M_GOLD_SHADE),
     (LM_CONE, 20, 82, 150, 156, 3, M_GOLD_SHADE),
     (LM_CONE, 30, 82, 190, 196, 3, M_GOLD_SHADE),
     (LM_RECT, 82, 130, 40, 212, M_VIOLET_SHADE),
     (LM_RECT, 98, 130, 114, 138, M_ARCH_CUT),
     (LM_RECT, 130, 134, 0, 251, M_GREEN_SHADE)],
    # 10: ATHENS (Parthenon pediment, entablature & Doric columns)
    [(LM_CONE, 118, 132, 36, 216, 2, M_VIOLET_SHADE),
     (LM_CONE, 32, 54, 120, 132, 2, M_WHITE_SHADE),
     (LM_RECT, 54, 62, 72, 180, M_GOLD_SHADE),
     (LM_RECT, 62, 118, 78, 88, M_WHITE_SHADE),
     (LM_RECT, 62, 118, 104, 114, M_WHITE_SHADE),
     (LM_RECT, 62, 118, 138, 148, M_WHITE_SHADE),
     (LM_RECT, 62, 118, 164, 174, M_WHITE_SHADE)],
    # 11: EGYPT (Great Pyramids of Giza & Desert Sun)
    [(LM_RECT, 20, 32, 42, 56, M_WHITE),
     (LM_HLINE, 26, 34, 64, M_ORANGE),
     (LM_CONE, 40, 130, 92, 98, 0, M_GOLD_SHADE),
     (LM_CONE, 54, 130, 192, 198, 0, M_VIOLET_SHADE),
     (LM_RECT, 112, 130, 88, 102, M_ARCH_CUT),
     (LM_RECT, 130, 135, 0, 251, M_ORANGE)],
    # 12: KENYA (Kilimanjaro snow cap & African Acacia trees)
    [(LM_CONE, 46, 130, 118, 152, 0, M_BLUE_SHADE),
     (LM_CONE, 46, 66, 118, 152, 0, M_WHITE),
     (LM_RECT, 88, 130, 44, 49, M_GOLD_SHADE),
     (LM_RECT, 80, 88, 18, 76, M_GREEN_SHADE),
     (LM_RECT, 100, 130, 210, 215, M_GOLD_SHADE),
     (LM_RECT, 92, 100, 188, 238, M_GREEN_SHADE),
     (LM_RECT, 130, 134, 0, 251, M_GOLD_SHADE)],
    # 13: NEW YORK (Manhattan skyline + Empire State + Statue of Liberty)
    [(LM_RECT, 58, 130, 26, 56, M_BLUE_SHADE),
     (LM_RECT, 18, 32, 92, 95, M_WHITE),
     (LM_RECT, 32, 48, 84, 103, M_BLUE_SHADE),
     (LM_RECT, 48, 130, 74, 113, M_VIOLET_SHADE),
     (LM_RECT, 46, 130, 142, 174, M_BLUE_SHADE),
     (LM_RECT, 44, 62, 202, 207, M_ORANGE),
     (LM_CONE, 58, 98, 210, 218, 3, M_GREEN_SHADE),
     (LM_RECT, 98, 130, 202, 226, M_GOLD_SHADE),
     (LM_RECT, 130, 134, 0, 251, M_BLUE)],
    # 14: MAYA (Chichen Itza stepped pyramid + central staircase)
    [(LM_RECT, 34, 48, 102, 150, M_VIOLET_SHADE),
     (LM_RECT, 38, 48, 120, 132, M_ARCH_CUT),
     (LM_RECT, 48, 68, 84, 168, M_GOLD_SHADE),
     (LM_RECT, 68, 90, 64, 188, M_VIOLET_SHADE),
     (LM_RECT, 90, 112, 44, 208, M_GOLD_SHADE),
     (LM_RECT, 112, 132, 24, 228, M_VIOLET_SHADE),
     (LM_CONE, 48, 132, 112, 140, 3, M_WHITE_SHADE),
     (LM_RECT, 132, 135, 0, 251, M_GREEN_SHADE)],
    # 15: ANTARCTICA (Aurora sky, twin jagged glaciers & polar ice floe)
    [(LM_HLINE, 20, 20, 136, M_GREEN_SHADE),
     (LM_HLINE, 26, 98, 228, M_BLUE),
     (LM_CONE, 36, 122, 54, 62, 0, M_WHITE_SHADE),
     (LM_CONE, 50, 122, 82, 92, 1, M_BLUE_SHADE),
     (LM_CONE, 42, 122, 178, 188, 0, M_WHITE_SHADE),
     (LM_RECT, 122, 128, 14, 238, M_WHITE),
     (LM_RECT, 128, 135, 0, 251, M_BLUE)],
    # 16: EASTER ISLAND (Volcanic crater + Twin Moai statues with Pukao topknots)
    [(LM_CONE, 70, 130, 88, 164, 2, M_VIOLET_SHADE),
     (LM_RECT, 34, 44, 42, 68, M_GOLD_SHADE),
     (LM_RECT, 44, 130, 38, 74, M_VIOLET_SHADE),
     (LM_RECT, 54, 72, 74, 82, M_VIOLET_SHADE),
     (LM_RECT, 50, 56, 62, 70, M_ARCH_CUT),
     (LM_RECT, 34, 44, 184, 210, M_GOLD_SHADE),
     (LM_RECT, 44, 130, 178, 214, M_VIOLET_SHADE),
     (LM_RECT, 54, 72, 170, 178, M_VIOLET_SHADE),
     (LM_RECT, 50, 56, 182, 190, M_ARCH_CUT),
     (LM_RECT, 130, 135, 0, 251, M_GREEN_SHADE)],
]


def main():
    hgr_lo, hgr_hi = generate_hgr_tables()
    bg_lo, bg_hi = generate_bg_row_tables(0x0980)

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pang_data.asm")
    with open(out_path, "w", encoding="ascii") as f:
        f.write("; ===================================================================\n")
        f.write("; PANG_DATA.ASM - Faithful 1989 Arcade Assets, Tables & 17 World Tour Stages\n")
        f.write("; Auto-generated by build_pang_assets.py\n")
        f.write("; ===================================================================\n\n")

        # HGR Tables
        f.write("hgr_lo:\n")
        for i in range(0, 192, 16):
            f.write("    .byte " + ", ".join(f"${b:02X}" for b in hgr_lo[i:i+16]) + "\n")
        f.write("\nhgr_hi:\n")
        for i in range(0, 192, 16):
            f.write("    .byte " + ", ".join(f"${b:02X}" for b in hgr_hi[i:i+16]) + "\n")
        f.write("\n")

        # BgCache pre-biased Row Tables (Y = 0..151)
        f.write("bg_row_lo:\n")
        for i in range(0, 152, 16):
            f.write("    .byte " + ", ".join(f"${b:02X}" for b in bg_lo[i:i+16]) + "\n")
        f.write("\nbg_row_hi:\n")
        for i in range(0, 152, 16):
            f.write("    .byte " + ", ".join(f"${b:02X}" for b in bg_hi[i:i+16]) + "\n")
        f.write("\n")

        # Small multiplication tables sized exactly per ball height (S=7, M=12, L=18, XL=24)
        f.write("mult2_table:\n    .byte " + ", ".join(str(i * 2) for i in range(8)) + "\n")
        f.write("mult3_table:\n    .byte " + ", ".join(str(i * 3) for i in range(12)) + "\n")
        f.write("mult4_table:\n    .byte " + ", ".join(str(i * 4) for i in range(18)) + "\n")
        f.write("mult5_table:\n    .byte " + ", ".join(str(i * 5) for i in range(24)) + "\n\n")

        # Row * 20 table for TileMap (rows 0..19)
        f.write("row20_lo:\n    .byte " + ", ".join(f"${((i * 20) & 0xFF):02X}" for i in range(20)) + "\n")
        f.write("row20_hi:\n    .byte " + ", ".join(f"${(((i * 20) >> 8) & 0xFF):02X}" for i in range(20)) + "\n")
        # Tile col -> X_rel = (col - 1) * 14 for cols 0..19
        f.write("col14_table:\n    .byte " + ", ".join(str(max(0, (c - 1) * 14)) for c in range(20)) + "\n\n")

        # Shift offset tables
        def write_shift_offsets(name, size_per_shift):
            offs = [s * size_per_shift for s in range(7)]
            f.write(f"{name}_offset_lo:\n    .byte " + ", ".join(f"${(o & 0xFF):02X}" for o in offs) + "\n")
            f.write(f"{name}_offset_hi:\n    .byte " + ", ".join(f"${((o >> 8) & 0xFF):02X}" for o in offs) + "\n\n")

        write_shift_offsets("shift_ball0", 24 * 5)    # 120 (XL 28x24)
        write_shift_offsets("shift_ball1", 18 * 4)    # 72  (L  20x18)
        write_shift_offsets("shift_ball2", 12 * 3)    # 36  (M  12x12)
        write_shift_offsets("shift_ball3", 7 * 2)     # 14  (S   7x7)

        # Sprite emitters
        def emit_shifted(name, art, bpl, pal=0x80):
            rows, _, h = parse_art_rows(art)
            shifts = make_shifted_sprite(rows, bpl, pal)
            f.write(f"; {name} ({h} rows x {bpl} bytes x 7 shifts)\n{name}:\n")
            for sdata in shifts:
                for y in range(h):
                    seg = sdata[y * bpl:(y + 1) * bpl]
                    f.write("    .byte " + ", ".join(f"${v:02X}" for v in seg) + "\n")
            f.write("\n")

        def emit_unshifted_2byte(name, art, pal=0x80):
            rows = make_unshifted_2byte(art, pal)
            f.write(f"; {name} ({len(rows) // 2} rows x 2 bytes, unshifted)\n{name}:\n")
            for y in range(0, len(rows), 2):
                f.write(f"    .byte ${rows[y]:02X}, ${rows[y+1]:02X}\n")
            f.write("\n")

        # Player sprites (8 poses, unshifted 2 bytes/line -> dynamically 7-bit shifted at draw time)
        emit_unshifted_2byte("spr_player_r0", ART_PLAYER_R0, 0x80)
        emit_unshifted_2byte("spr_player_r1", ART_PLAYER_R1, 0x80)
        emit_unshifted_2byte("spr_player_l0", ART_PLAYER_L0, 0x80)
        emit_unshifted_2byte("spr_player_l1", ART_PLAYER_L1, 0x80)
        emit_unshifted_2byte("spr_player_shoot", ART_PLAYER_SHOOT, 0x80)
        emit_unshifted_2byte("spr_player_climb1", ART_PLAYER_CLIMB1, 0x80)
        emit_unshifted_2byte("spr_player_climb2", ART_PLAYER_CLIMB2, 0x80)
        emit_unshifted_2byte("spr_player_hit", ART_PLAYER_HIT, 0x80)

        # Weapons & Splash (unshifted 2 bytes/line)
        emit_unshifted_2byte("spr_harpoon_tip", ART_HARPOON_TIP, 0x00)
        emit_unshifted_2byte("spr_grapple_claw", ART_GRAPPLE_CLAW, 0x80)
        emit_unshifted_2byte("spr_vulcan_shot", ART_VULCAN_SHOT, 0x80)

        f.write("; Pop splash (14x12, unshifted 2 bytes/row)\nspr_pop_splash:\n")
        splash_bytes = make_unshifted_2byte(ART_POP_SPLASH, 0x80)
        for y in range(0, len(splash_bytes), 2):
            f.write(f"    .byte ${splash_bytes[y]:02X}, ${splash_bytes[y+1]:02X}\n")
        f.write("\n")

        # Animated Zigzag Cable table: 7 shifts x 4 scanline phase rows (2 bytes/row = 56 bytes)
        # Shifts bit left by (-1, 0, +1, 0) around center bit 3 for iconic jagged Pang! wire
        f.write("; Animated Zigzag Harpoon Cable (7 shifts x 4 phase rows x 2 bytes)\nharpoon_zigzag_tbl:\n")
        for s in range(7):
            for phase in range(4):
                dx = [0, 1, 0, -1][phase]
                bitpos = max(0, (3 + dx) + s)
                w16 = (3 << max(0, bitpos - 1)) if dx == 0 else (1 << bitpos)
                b0 = (w16 & 0x7F) | 0x80
                b1 = ((w16 >> 7) & 0x7F)
                if b1:
                    b1 |= 0x80
                f.write(f"    .byte ${b0:02X}, ${b1:02X}\n")
        f.write("\n")

        # 4 Master Bubble sizes (dynamically tinted Orange / Blue / Green at blit time!)
        emit_shifted("spr_ball0", make_bubble_art(28, 24), 5, 0x80)  # XL 28x24
        emit_shifted("spr_ball1", make_bubble_art(20, 18), 4, 0x80)  # L  20x18
        emit_shifted("spr_ball2", make_bubble_art(12, 12), 3, 0x80)  # M  12x12
        emit_shifted("spr_ball3", make_bubble_art(7, 7), 2, 0x80)    # S   7x7

        # 8 Unshifted 14x12 Power-Up / Bonus Item sprites
        f.write("; Item icons (8 x 24 bytes = 192 bytes)\nspr_items:\n")
        item_order = ["DOUBLE", "POWER", "VULCAN", "DYNAMITE", "CLOCK", "SHIELD", "FRUIT", "1UP"]
        for iname in item_order:
            pal = 0x00 if iname in ("POWER", "SHIELD", "1UP") else 0x80
            ib = make_unshifted_2byte(ITEM_ART[iname], pal)
            f.write(f"; Item: {iname}\n")
            for y in range(0, len(ib), 2):
                f.write(f"    .byte ${ib[y]:02X}, ${ib[y+1]:02X}\n")
        f.write("\n")

        # 14x8 Tile Graphics (2 bytes wide x 8 scanlines = 16 bytes each)
        f.write("; Tile graphics (2 bytes wide x 8 scanlines)\n")
        # 1. Solid Steel / Gold Platform (White top rim + riveted orange/white core)
        f.write("tile_solid_gfx:\n")
        for _ in range(1):
            f.write("    .byte $FF, $FF\n")
            f.write("    .byte $AA, $D5\n")
            f.write("    .byte $D5, $AA\n")
            f.write("    .byte $DB, $B6\n")
            f.write("    .byte $D5, $AA\n")
            f.write("    .byte $AA, $D5\n")
            f.write("    .byte $FF, $FF\n")
            f.write("    .byte $80, $80\n\n")
        # 2. Breakable Brick 1 (Orange/White masonry)
        f.write("tile_break_gfx:\n")
        f.write("    .byte $FF, $FF\n")
        f.write("    .byte $D5, $AA\n")
        f.write("    .byte $D5, $AA\n")
        f.write("    .byte $FF, $FF\n")
        f.write("    .byte $95, $A9\n")
        f.write("    .byte $D5, $AA\n")
        f.write("    .byte $FF, $FF\n")
        f.write("    .byte $80, $80\n\n")
        # 3. Ladder (Twin Orange rails & horizontal rungs centered in 14 px)
        f.write("tile_ladder_gfx:\n")
        f.write("    .byte $98, $86\n")
        f.write("    .byte $F8, $8F\n")
        f.write("    .byte $98, $86\n")
        f.write("    .byte $98, $86\n")
        f.write("    .byte $F8, $8F\n")
        f.write("    .byte $98, $86\n")
        f.write("    .byte $98, $86\n")
        f.write("    .byte $F8, $8F\n\n")
        # 4. Breakable Crystal 2 (Green/White crystal block)
        f.write("tile_break2_gfx:\n")
        f.write("    .byte $7F, $7F\n")
        f.write("    .byte $55, $2A\n")
        f.write("    .byte $3E, $3E\n")
        f.write("    .byte $55, $2A\n")
        f.write("    .byte $3E, $3E\n")
        f.write("    .byte $55, $2A\n")
        f.write("    .byte $7F, $7F\n")
        f.write("    .byte $00, $00\n\n")
        # 5. Outer Arena Masonry Wall Brick
        f.write("tile_wall_gfx:\n")
        f.write("    .byte $AA, $D5\n")
        f.write("    .byte $FF, $FF\n")
        f.write("    .byte $D5, $AA\n")
        f.write("    .byte $E0, $C3\n")
        f.write("    .byte $D5, $AA\n")
        f.write("    .byte $FF, $FF\n")
        f.write("    .byte $D5, $AA\n")
        f.write("    .byte $83, $B8\n\n")

        # 8x8 ASCII Font (ASCII 32..90)
        f.write("font_base_32:\n")
        for code in range(32, 91):
            bitrows = FONT_RAW.get(code, ["........"] * 8)
            hgr_bytes = []
            for r in bitrows:
                val = 0
                for bi, ch in enumerate(r[:7]):
                    if ch == '#':
                        val |= (1 << bi)
                hgr_bytes.append(val)
            f.write("    .byte " + ", ".join(f"${v:02X}" for v in hgr_bytes) + "\n")
        f.write("\n")

        # 17 Location Name Strings (14 bytes + null = 15 bytes each)
        f.write("stage_name_ptrs_lo:\n    .byte " + ", ".join(f"<sname_{i}" for i in range(len(STAGES))) + "\n")
        f.write("stage_name_ptrs_hi:\n    .byte " + ", ".join(f">sname_{i}" for i in range(len(STAGES))) + "\n")
        for i, stg in enumerate(STAGES):
            f.write(f'sname_{i}: .text "{stg[0]}", 0\n')
        f.write("\n")

        # 17 Landmark Descriptors
        f.write("landmark_ptrs_lo:\n    .byte " + ", ".join(f"<lm_{i}" for i in range(len(LANDMARKS))) + "\n")
        f.write("landmark_ptrs_hi:\n    .byte " + ", ".join(f">lm_{i}" for i in range(len(LANDMARKS))) + "\n")
        for i, cmds in enumerate(LANDMARKS):
            f.write(f"lm_{i}:\n")
            for cmd in cmds:
                f.write("    .byte " + ", ".join(f"${v:02X}" for v in cmd) + "\n")
            f.write("    .byte $FF\n")
        f.write("\n")

        # 17 Stage Descriptors
        f.write("stage_ptrs_lo:\n    .byte " + ", ".join(f"<stg_{i}" for i in range(len(STAGES))) + "\n")
        f.write("stage_ptrs_hi:\n    .byte " + ", ".join(f">stg_{i}" for i in range(len(STAGES))) + "\n")
        for i, (_, time_lim, px, py, lm_id, rects, balls) in enumerate(STAGES):
            f.write(f"stg_{i}:\n")
            f.write(f"    .byte {time_lim}, {px}, {py}, {lm_id}\n")
            for rect in rects:
                f.write("    .byte " + ", ".join(str(x) for x in rect) + "\n")
            f.write("    .byte $FF\n")
            for ball in balls:
                f.write("    .byte " + ", ".join(str(x) for x in ball) + "\n")
            f.write("    .byte $FF\n")
        f.write("\n")

    print(f"Successfully generated {out_path} ({len(STAGES)} stages, {len(LANDMARKS)} landmarks)!")


if __name__ == "__main__":
    main()
