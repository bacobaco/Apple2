# -*- coding: utf-8 -*-
"""
build_flappy_assets.py - Generates Apple II HGR NTSC-accurate sprites, masks,
pre-shifted pipes, parallax tiles, medals, and fonts for Flappy Bird (flappy_data.asm).

Apple II HGR NTSC color encoding (7 pixels per byte, bit 0 = leftmost):
  Bit 7 = 0 (Palette 0):
    Odd screen X = GREEN, Even screen X = VIOLET, Adjacent 11 = WHITE, 00 = BLACK
  Bit 7 = 1 (Palette 1):
    Odd screen X = ORANGE/GOLD, Even screen X = BLUE, Adjacent 11 = WHITE, 00 = BLACK
"""
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(SCRIPT_DIR, "flappy_data.asm")


def encode_hgr_row(ascii_str, start_x, palette_bit, transparent_char='.'):
    """
    Encode an ASCII pixel string into HGR bytes and optional mask bytes.
    Legend:
      '.' : transparent (mask bit=1, pixel=0)
      'K' : opaque black (mask bit=0, pixel=0)
      'W' : white (bit=1 on every pixel in span)
      'O' : Palette 1 Orange/Gold (bit=1 on odd screen X)
      'B' : Palette 1 Blue (bit=1 on even screen X)
      'G' : Palette 0 Green (bit=1 on odd screen X)
      'V' : Palette 0 Violet (bit=1 on even screen X)
      '#' : raw pixel ON (bit=1)
    """
    n_bytes = (len(ascii_str) + 6) // 7
    data_bytes = []
    mask_bytes = []

    for b in range(n_bytes):
        val = 0
        msk = 0
        any_opaque = False
        for bit in range(7):
            idx = b * 7 + bit
            ch = ascii_str[idx] if idx < len(ascii_str) else transparent_char
            sx = start_x + idx
            if ch == transparent_char:
                msk |= (1 << bit)
            else:
                any_opaque = True
                if ch in ('W', '#'):
                    val |= (1 << bit)
                elif ch in ('O', 'G'):
                    if (sx & 1) == 1:
                        val |= (1 << bit)
                elif ch in ('B', 'V'):
                    if (sx & 1) == 0:
                        val |= (1 << bit)
                elif ch == 'K':
                    pass
                else:
                    raise ValueError(f"Unknown pixel char: {ch!r}")

        if any_opaque:
            if palette_bit:
                val |= 0x80
            # Mask bit 7 = 0 so palette bit gets replaced cleanly
        else:
            msk = 0xFF
            val = 0x00

        data_bytes.append(val)
        mask_bytes.append(msk)

    return data_bytes, mask_bytes


def encode_tile_56(rows, palette_per_row):
    """Encode a 56-pixel-wide (8-byte) seamless tile (starts at screen X=0)."""
    out = []
    for r_idx, row in enumerate(rows):
        assert len(row) == 56, f"Row {r_idx} len={len(row)}, expected 56"
        pal = palette_per_row[r_idx] if isinstance(palette_per_row, list) else palette_per_row
        row_bytes = []
        for b in range(8):
            val = 0x80 if pal else 0x00
            for bit in range(7):
                sx = b * 7 + bit
                ch = row[sx]
                if ch in ('W', '#'):
                    val |= (1 << bit)
                elif ch in ('O', 'G'):
                    if (sx & 1) == 1:
                        val |= (1 << bit)
                elif ch in ('B', 'V'):
                    if (sx & 1) == 0:
                        val |= (1 << bit)
                elif ch in ('.', 'K', ' '):
                    pass
                else:
                    raise ValueError(f"Unknown tile char: {ch!r}")
            row_bytes.append(val)
        out.append(row_bytes)
    return out


def encode_chevron_14(rows):
    """Encode 14-pixel-wide (2-byte) repeating diagonal chevron strip (Palette 0)."""
    out = []
    for r_idx, row in enumerate(rows):
        assert len(row) == 14, f"Chevron row {r_idx} len={len(row)}, expected 14"
        row_bytes = []
        for b in range(2):
            val = 0x00
            for bit in range(7):
                sx = b * 7 + bit
                ch = row[sx]
                if ch == 'W':
                    val |= (1 << bit)
                elif ch == 'G':
                    if (sx & 1) == 1:
                        val |= (1 << bit)
                elif ch in ('.', 'K', ' '):
                    pass
                else:
                    raise ValueError(f"Unknown chevron char: {ch!r}")
            row_bytes.append(val)
        out.append(row_bytes)
    return out


def build_pipe_phases():
    """
    Build 7 pre-shifted phases (pipe_x % 14 in {0,2,4,6,8,10,12}) for:
      - Shaft (20px body r=2..21, 1px outline r=1 & r=22, 4px auto-erase r=23..26) -> 5 bytes
      - Cap highlight top/bottom row (r=1..22 bright white, r=0 & r=23 black) -> 5 bytes
      - Cap body row (24px rim r=0..23, 4px auto-erase r=24..27) -> 5 bytes
      - Cap dark shadow row (opaque black across shaft, transparent outside) -> 5 bytes
    Palette 0 (Bit 7 = 0): Green + White highlight + Black outline.
    """
    # Relative pixel definitions (28 pixels wide: 0..27, includes 4px right erase zone)
    # Screen parity of relative pixel r equals r % 2 because pipe_x is ALWAYS even!
    # Shaft: 17px wide (r=1..17) + 4px right erase trail (r=18..21) -> max 6+21=27 < 28 => ALWAYS 4 BYTES!
    # Byte 1 is ALWAYS $00 (100% opaque) across ALL 7 phases -> huge 60 FPS speedup!
    shaft_pat = (
        "."                 # r=0: transparent (under overhanging cap)
        "K"                 # r=1: crisp black left outline
        "G"                 # r=2: green left rim
        "WWW"               # r=3..5: bright glossy specular highlight stripe!
        "G"                 # r=6: green
        "K"                 # r=7: subtle dark sheen groove
        "GGGGGGGG"          # r=8..15: rich emerald green cylinder body
        "G"                 # r=16: right green edge
        "K"                 # r=17: crisp black right outline
        ".........."        # r=18..27: transparent/erased trail
    )
    assert len(shaft_pat) == 28

    # Cap body (21px overhanging rim: r=0..20 -> 2px overhang on left & right of 17px shaft!):
    cap_body_pat = (
        "K"                 # r=0: crisp black left outline
        "G"                 # r=1: green edge
        "WWW"               # r=2..4: bright glossy highlight on overhanging cap
        "G"                 # r=5: green
        "K"                 # r=6: vertical sheen groove
        "GGGGGGGGGGGG"      # r=7..18: rich emerald green cap body
        "G"                 # r=19: right green edge
        "K"                 # r=20: crisp black right outline
        "......."           # r=21..27: erased trail
    )
    assert len(cap_body_pat) == 28

    # Cap bevel highlight row (top & bottom horizontal edge of 21px rim):
    cap_bevel_pat = (
        "K"
        "WWWWWWWWWWWWWWWWWWW"  # r=1..19 bright crisp horizontal lip!
        "K"
        "......."
    )
    assert len(cap_bevel_pat) == 28

    # Cap inner rim shadow line (separates cap from 17px shaft):
    cap_shadow_pat = (
        "."
        "KKKKKKKKKKKKKKKKK"    # r=1..17 solid dark shadow under cap
        ".........."
    )
    assert len(cap_shadow_pat) == 28

    def gen_7_phases(pat):
        data_all = []
        mask_all = []
        for phase in range(7):
            x_mod14 = phase * 2
            bit_off = x_mod14 % 7
            # Pad on left by bit_off transparent pixels, total 35 pixels = 5 bytes
            padded = ("." * bit_off) + pat
            padded = padded.ljust(35, ".")[:35]
            # Base screen_x of byte 0 for this phase:
            # byte_col = x_mod14 // 7 -> byte_col * 7 is even for phase 0..3, odd (7) for phase 4..6!
            byte0_sx = (x_mod14 // 7) * 7
            d, m = encode_hgr_row(padded, byte0_sx, palette_bit=0, transparent_char='.')
            # For pipe over sky, we write raw data (bit 7 = 0). For pipe over parallax,
            # mask has bit 7 = 0 on opaque bytes (forcing palette 0) and $FF on fully transparent bytes.
            assert len(d) == 5 and len(m) == 5
            data_all.append(d)
            mask_all.append(m)
        return data_all, mask_all

    return {
        "shaft": gen_7_phases(shaft_pat),
        "cap_body": gen_7_phases(cap_body_pat),
        "cap_bevel": gen_7_phases(cap_bevel_pat),
        "cap_shadow": gen_7_phases(cap_shadow_pat),
    }


def build_bird_sprites():
    """
    6 iconic Flappy Bird poses (21x12 px, rendered at X=56 = byte 8,9,10, Palette 1).
    Colors:
      O = golden-orange/yellow body & beak
      W = bright white eye, wing highlight, belly shine
      K = crisp black outline & eye pupil
      . = transparent
    """
    # X=56 (even): O sets odd pixels (57,59,61,63,65,67,69,71,73,75)
    poses = {
        # 1. Pitched slightly UP, Wing UP (flap peak - iconic chubby Flappy Bird!)
        "bird_up_wup": [
            "...KKKKK..KKKKKK.....",
            "..KWWWWWKKOOOWWWK....",
            "..KWWWWWWKOOOWWWWK...",
            "...KWWWWKOOOOWWKKWK..",
            "....KKKKOOOOOWWKKWK..",
            "....KOOOOOOOOWWWWK...",
            "....KOOOOOOOOOOOKKKK.",
            "....KOOOOOOOOOKOOOOOK",
            ".....KOOOOOOOKKKKKKK.",
            "......KOOOOOOKOOOOOK.",
            ".......KKKKKKKKKKKK..",
            ".....................",
        ],
        # 2. Pitched slightly UP, Wing MID
        "bird_up_wmid": [
            ".........KKKKKK......",
            ".......KKOOOWWWK.....",
            "......KOOOOOWWWWK....",
            "..KKKKOOOOOOWWKKWK...",
            ".KWWWWWKOOOOWWKKWK...",
            ".KWWWWWWKOOOWWWWWK...",
            "..KWWWWWKOOOOOOKKKKK.",
            "...KKKKKOOOOOOKOOOOOK",
            ".....KOOOOOOOKKKKKKK.",
            "......KOOOOOOKOOOOOK.",
            ".......KKKKKKKKKKKK..",
            ".....................",
        ],
        # 3. Pitched slightly UP, Wing DOWN (strong downstroke!)
        "bird_up_wdn": [
            ".........KKKKKK......",
            ".......KKOOOWWWK.....",
            "......KOOOOOWWWWK....",
            ".....KOOOOOOWWKKWK...",
            "....KOOOOOOOWWKKWK...",
            "..KKKOOOOOOOWWWWWK...",
            ".KWWWWKOOOOOOOOKKKKK.",
            ".KWWWWWWKOOOOOKOOOOOK",
            "..KWWWWWKOOOOKKKKKKK.",
            "...KKKKKOOOOOKOOOOOK.",
            ".......KKKKKKKKKKKK..",
            ".....................",
        ],
        # 4. Level horizontal glide (crest of arc)
        "bird_flat_wmid": [
            ".....................",
            "........KKKKKKK......",
            "......KKOOOOWWWK.....",
            ".....KOOOOOOWWWWK....",
            "..KKKKOOOOOOWWKKWK...",
            ".KWWWWWKOOOOWWKKWK...",
            ".KWWWWWWKOOOWWWWWK...",
            "..KWWWWWKOOOOOOKKKKK.",
            "...KKKKKOOOOOOKOOOOOK",
            ".....KOOOOOOOKKKKKKK.",
            "......KKKKKKKKKKKKK..",
            ".....................",
        ],
        # 5. Tilted 45 degrees nose-down (falling)
        "bird_dive_45": [
            "....KKKKKK...........",
            "...KWWWWWWK..........",
            "...KWWWWWWKKK........",
            "....KKKOOOOOOKK......",
            ".....KOOOOOOWWWK.....",
            ".....KOOOOOWWKKWK....",
            "......KOOOOWWKKWK....",
            ".......KOOOWWWWWK....",
            "........KOOOOOKKKK...",
            ".........KOOOOKOOOK..",
            "..........KKKKKKOK...",
            "..............KKKK...",
        ],
        # 6. Vertical 90 degrees nose-down (steep dive / death tumble!)
        "bird_dive_90": [
            ".......KKKKKK........",
            "......KOOOOOOK.......",
            ".....KOOOOOOOOK......",
            "...KKWWKOOOOOOK......",
            "..KWWWWKOOOOOOK......",
            "...KKWWKOOOWWWK......",
            ".....KOOOOWWKKWK.....",
            "......KOOOWWKKWK.....",
            ".......KOOWWWWWK.....",
            "........KKKOOKKK.....",
            ".........KOOOK.......",
            "..........KKK........",
        ],
    }

    encoded = {}
    for name, rows in poses.items():
        assert len(rows) == 12
        d_rows = []
        m_rows = []
        for r in rows:
            assert len(r) == 21, f"{name} row len {len(r)}"
            d, m = encode_hgr_row(r, start_x=56, palette_bit=1, transparent_char='.')
            assert len(d) == 3 and len(m) == 3
            d_rows.extend(d)
            m_rows.extend(m)
        encoded[name] = (d_rows, m_rows)
    return encoded


def build_parallax_tiles():
    """
    Build Phase-0 tiles for all 4 parallax layers + 2 high drifting clouds.
    """
    # Layer 0: Horizon Cloud Bank (5 rows x 56px, Palette 1: White crests + Blue shaded base)
    cloud_bank_ascii = [
        "........WWWWWW......................WWWWWW..............",
        "......WWWWWWWWWW........WWWW......WWWWWWWWWW............",
        "....WWWWWWWWWWWWWW....WWWWWWWW..WWWWWWWWWWWWWW....WWWW..",
        "..WWWWBBBBBBBBWWWWWWWWBBBBBBWWWWWWBBBBBBBBWWWWWWBBBBWWWW",
        "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB",
    ]
    cloud_bank = encode_tile_56(cloud_bank_ascii, palette_per_row=1)

    # Layer 1: Iconic Flappy Bird City Skyline (7 rows x 56px, Palette 1: Blue buildings + White windows)
    skyline_ascii = [
        ".....B..................................BB..............",
        "...BBBBBB....................BBBBBB....BBBB.............",
        "...BWWBWB....BBBBBB..........BWWBWB...BBBBBB....BBBBBB..",
        "...BBBBBB....BWBWBB...BBBB...BBBBBB...BWBWBB....BWWBWB..",
        "...BWWBWB....BBBBBB...BWWB...BWWBWB...BBBBBB....BBBBBB..",
        "...BBBBBB....BWBWBB...BBBB...BBBBBB...BWBWBB....BWWBWB..",
        "..BBBBBBBB..BBBBBBBB.BBBBBBBBBBBBBBBBBBBBBBBB..BBBBBBBB.",
    ]
    skyline = encode_tile_56(skyline_ascii, palette_per_row=1)

    # Layer 2: Lush Rolling Bushes (6 rows x 56px, Palette 0: Emerald Green + White sunlit highlights)
    bushes_ascii = [
        "......GGGG..............GGGGGG..................GGGG....",
        "....GGWWGGGG..........GGWWWGGGGG..............GGWWGGGG..",
        "..GGGGGGGGGGGG.GWWGGGGGGGGGGGGGGGG.GWWGGGGG.GGGGGGGGGGGG",
        ".GGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG",
        "GGGGGGKKGGGGGGGGGGGGGGKKGGGGGGGGGGGGGGGGKKGGGGGGGGGGGGGG",
        "GGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG",
    ]
    bushes = encode_tile_56(bushes_ascii, palette_per_row=0)

    # Layer 3: Scrolling Diagonal Chevron Grass Strip (4 rows x 14px, Palette 0: Green + White chevrons)
    chevron_ascii = [
        "GGGGGGWWWWKKGG",
        "GGGGGWWWWKKGGG",
        "GGGGWWWWKKGGGG",
        "GGGWWWWKKGGGGG",
    ]
    chevron = encode_chevron_14(chevron_ascii)

    # High Sky Clouds (2 small fluffy white clouds, 8 rows x 28px = 4 bytes, Palette 1)
    hcloud1_ascii = [
        "........WWWWWW..............",
        "......WWWWWWWWWW............",
        "....WWWWWWWWWWWWWW..........",
        "..WWWWWWWWWWWWWWWWWW........",
        ".WWWWWWWWWWWWWWWWWWWW.......",
        "..WWWWWWWWWWWWWWWWWW........",
        "...WWBBBBBBBBBBBBWW.........",
        ".....BBBBBBBBBBBB...........",
    ]
    hcloud2_ascii = [
        "............WWWW............",
        ".........WWWWWWWWWW.........",
        "......WWWWWWWWWWWWWWW.......",
        "....WWWWWWWWWWWWWWWWWWW.....",
        "..WWWWWWWWWWWWWWWWWWWWWW....",
        "...WWWWWWWWWWWWWWWWWWWW.....",
        ".....WWBBBBBBBBBBBBWW.......",
        ".......BBBBBBBBBBBB.........",
    ]
    hc1 = [encode_hgr_row(r, 0, palette_bit=1, transparent_char='.')[0] for r in hcloud1_ascii]
    hc2 = [encode_hgr_row(r, 0, palette_bit=1, transparent_char='.')[0] for r in hcloud2_ascii]

    return {
        "cloud_bank": cloud_bank,
        "skyline": skyline,
        "bushes": bushes,
        "chevron": chevron,
        "hcloud1": hc1,
        "hcloud2": hc2,
    }


def build_medals():
    """
    5 medals (14 rows x 21px = 3 bytes, drawn at even byte col = 10 -> X=70):
      0: Empty slot (dashed)
      1: Bronze (Score >= 10)
      2: Silver (Score >= 20)
      3: Gold (Score >= 30)
      4: Platinum (Score >= 40)
    """
    medal_empty = [
        "......KK.KK.KK.......",
        "....KK.......KK......",
        "...K...........K.....",
        "..K.............K....",
        ".....................",
        "..K.............K....",
        "..K....K...K....K....",
        "..K....K...K....K....",
        "..K.............K....",
        ".....................",
        "..K.............K....",
        "...K...........K.....",
        "....KK.......KK......",
        "......KK.KK.KK.......",
    ]
    # Note: on dark scoreboard card interior, 'K' is invisible, so for empty slot draw subtle dots 'B'
    medal_empty = [r.replace('K', 'B') for r in medal_empty]

    medal_bronze = [
        "......OOOOOOOOO......",
        "....OOOOOOOOOOOOO....",
        "...OOOWWWOOOOOOOOO...",
        "..OOOWWOOOOOOOOOOOO..",
        "..OOOWOOOOWWOOOOOOO..",
        "..OOOOOOOWWWWOOOOOO..",
        "..OOOOOOWWWWWWOOOOO..",
        "..OOOOOOOWWWWOOOOOO..",
        "..OOOOOOOOWWOOOOOOO..",
        "..OOOOOOOOOOOOOOOOO..",
        "..OOOOOOOOOOOOOOOOO..",
        "...OOOOOOOOOOOOOOO...",
        "....OOOOOOOOOOOOO....",
        "......OOOOOOOOO......",
    ]
    medal_silver = [
        "......WWWWWWWWW......",
        "....WWWWWWWWWWWWW....",
        "...WWWBBBBWWWWWWWW...",
        "..WWWBBWWWWWWWWWWWW..",
        "..WWWBWWWWBBWWWWWWW..",
        "..WWWWWWWBBBBWWWWWW..",
        "..WWWWWWBBBBBBWWWWW..",
        "..WWWWWWWBBBBWWWWWW..",
        "..WWWWWWWWBBWWWWWWW..",
        "..WWWWWWWWWWWWWWWWW..",
        "..WWWWWWWWWWWWWWWWW..",
        "...WWWWWWWWWWWWWWW...",
        "....WWWWWWWWWWWWW....",
        "......WWWWWWWWW......",
    ]
    medal_gold = [
        "..W...OOOOOOOOO...W..",
        ".WWWOOOOOOOOOOOOOWWW.",
        "..WOOOWWWWOOOOOOOOOW.",
        "..OOOWWWWOOOOOOOOOO..",
        "..OOOWWOOOWWOOOOOOO..",
        "..OOOOOOOWWWWOOOOOO..",
        "..OOOOOOWWWWWWOOOOO..",
        "..OOOOOOOWWWWOOOOOO..",
        "..OOOOOOOOWWOOOOOOO..",
        "..OOOOOOOOOOOOOWOOO..",
        "..OOOOOOOOOOOOWWWOO..",
        "...OOOOOOOOOOOOWOO...",
        "....OOOOOOOOOOOOO....",
        "......OOOOOOOOO......",
    ]
    medal_platinum = [
        "..W...WWWWWWWWW...W..",
        ".WWWBBWWWWWWWWWBBWWW.",
        "..WBBBBWWWWWWWBBBBW..",
        "..BBBBWWWWWWWWWBBBB..",
        "..BBBWWWWWWWWWWWBBB..",
        "..BBWWWWWWBBWWWWWBB..",
        "..BBWWWWWBBBBWWWWBB..",
        "..BBWWWWWWBBWWWWWBB..",
        "..BBBWWWWWWWWWWWBBB..",
        "..BBBBWWWWWWWWWBBBB..",
        "..BBBBWWWWWWWWWBBBB..",
        "...BBBBWWWWWWWBBBB...",
        "....BBBBBBWWBBBBB....",
        "......WWWWWWWWW......",
    ]

    medals = []
    for art in (medal_empty, medal_bronze, medal_silver, medal_gold, medal_platinum):
        assert len(art) == 14
        rows_bytes = []
        for r in art:
            assert len(r) == 21
            d, _ = encode_hgr_row(r, start_x=70, palette_bit=1, transparent_char='.')
            # Keep bit 7 = 1 even on empty bytes? Better: raw bytes with palette 1
            d = [b | 0x80 if b != 0 else 0x80 for b in d]
            rows_bytes.extend(d)
        medals.append(rows_bytes)
    return medals


def build_score_digits():
    """
    Crisp iconic Flappy Bird top score digits (0..9):
    14 rows x 14 pixels (2 bytes) + 1px black outline mask so they pop cleanly over green pipes!
    """
    raw = {
        0: [
            "..KKKKKKKKKK..",
            ".KWWWWWWWWWWK.",
            "KWWWWWKKWWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWWKKWWWWWK",
            ".KWWWWWWWWWWK.",
            "..KKKKKKKKKK..",
        ],
        1: [
            "....KKKKKK....",
            "...KWWWWWWK...",
            "..KWWWWWWWK...",
            "..KKKWWWWWK...",
            "....KWWWWWK...",
            "....KWWWWWK...",
            "....KWWWWWK...",
            "....KWWWWWK...",
            "....KWWWWWK...",
            "....KWWWWWK...",
            "..KKKWWWWWK...",
            ".KWWWWWWWWWWK.",
            ".KWWWWWWWWWWK.",
            "..KKKKKKKKKK..",
        ],
        2: [
            ".KKKKKKKKKKK..",
            "KWWWWWWWWWWWK.",
            "KWWWWKKWWWWWWK",
            "KKKKK...KWWWWK",
            ".......KWWWWWK",
            ".....KKWWWWWK.",
            "...KKWWWWWWK..",
            "..KWWWWWWKK...",
            ".KWWWWWWK.....",
            "KWWWWWWK......",
            "KWWWWWK.KKKKK.",
            "KWWWWWWWWWWWWK",
            "KWWWWWWWWWWWWK",
            ".KKKKKKKKKKKK.",
        ],
        3: [
            ".KKKKKKKKKKK..",
            "KWWWWWWWWWWWK.",
            "KWWWWKKWWWWWWK",
            "KKKKK...KWWWWK",
            ".......KWWWWWK",
            "....KKWWWWWWK.",
            "....KWWWWWWK..",
            "....KKWWWWWWK.",
            ".......KWWWWWK",
            "........KWWWWK",
            "KKKKK...KWWWWK",
            "KWWWWKKWWWWWWK",
            "KWWWWWWWWWWWK.",
            ".KKKKKKKKKKK..",
        ],
        4: [
            ".....KKKKKK...",
            "....KWWWWWWK..",
            "...KWWWWWWWK..",
            "..KWWWWWWWK...",
            ".KWWWWKWWWK...",
            "KWWWWK.KWWK...",
            "KWWWWKKKWWWKK.",
            "KWWWWWWWWWWWWK",
            "KWWWWWWWWWWWWK",
            "KKKKKKKWWWWKK.",
            "......KWWWWK..",
            "......KWWWWK..",
            "......KWWWWK..",
            "......KKKKKK..",
        ],
        5: [
            ".KKKKKKKKKKKK.",
            "KWWWWWWWWWWWWK",
            "KWWWWWWWWWWWWK",
            "KWWWWKKKKKKKK.",
            "KWWWWKKKKKK...",
            "KWWWWWWWWWWWK.",
            "KWWWWWWWWWWWWK",
            "KKKKKKK..KWWWK",
            ".........KWWWK",
            "........KWWWWK",
            "KKKKK..KWWWWWK",
            "KWWWWKKWWWWWK.",
            "KWWWWWWWWWWK..",
            ".KKKKKKKKKK...",
        ],
        6: [
            "..KKKKKKKKKK..",
            ".KWWWWWWWWWWK.",
            "KWWWWWWKKKKKK.",
            "KWWWWWK.......",
            "KWWWWKKKKKKK..",
            "KWWWWWWWWWWWK.",
            "KWWWWWWKWWWWWK",
            "KWWWWK...KWWWK",
            "KWWWWK...KWWWK",
            "KWWWWK...KWWWK",
            "KWWWWK...KWWWK",
            "KWWWWWWKWWWWWK",
            ".KWWWWWWWWWWK.",
            "..KKKKKKKKKK..",
        ],
        7: [
            ".KKKKKKKKKKKK.",
            "KWWWWWWWWWWWWK",
            "KWWWWWWWWWWWWK",
            "KKKKKKKWWWWWWK",
            "......KWWWWWK.",
            ".....KWWWWWK..",
            "....KWWWWWK...",
            "...KWWWWWK....",
            "...KWWWWK.....",
            "..KWWWWK......",
            "..KWWWWK......",
            "..KWWWWK......",
            "..KWWWWK......",
            "..KKKKKK......",
        ],
        8: [
            "..KKKKKKKKKK..",
            ".KWWWWWWWWWWK.",
            "KWWWWWKKWWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            ".KWWWWKKWWWWK.",
            "..KWWWWWWWWK..",
            ".KWWWWKKWWWWK.",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWWKKWWWWWK",
            ".KWWWWWWWWWWK.",
            "..KKKKKKKKKK..",
        ],
        9: [
            "..KKKKKKKKKK..",
            ".KWWWWWWWWWWK.",
            "KWWWWWKKWWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWK..KWWWWK",
            "KWWWWWKKWWWWWK",
            ".KWWWWWWWWWWWK",
            "..KKKKKKKWWWWK",
            "........KWWWWK",
            ".......KWWWWWK",
            ".KKKKKKWWWWWK.",
            ".KWWWWWWWWWK..",
            "..KKKKKKKKK...",
        ],
    }

    data_out = []
    mask_out = []
    for d in range(10):
        rows = raw[d]
        assert len(rows) == 14
        for r in rows:
            assert len(r) == 14
            db, mb = encode_hgr_row(r, start_x=0, palette_bit=1, transparent_char='.')
            assert len(db) == 2 and len(mb) == 2
            data_out.extend(db)
            mask_out.extend(mb)
    return data_out, mask_out


def build_font_5x7():
    """
    Compact 5x7 uppercase + digit + symbol font (1 byte per row, bits 0..6 = pixels).
    Indexed by ASCII - 32 (codes 32..95 -> 64 chars * 7 bytes = 448 bytes).
    Uses doubled bits where helpful so text looks crisp and white on Apple II HGR!
    """
    glyphs = {
        ' ': [".......", ".......", ".......", ".......", ".......", ".......", "......."],
        '!': ["..##...", "..##...", "..##...", "..##...", "..##...", ".......", "..##..."],
        '"': [".#..#..", ".#..#..", ".......", ".......", ".......", ".......", "......."],
        '#': [".#..#..", "######.", ".#..#..", ".#..#..", "######.", ".#..#..", "......."],
        '$': ["..##...", ".#####.", "##.....", ".####..", "....##.", "#####..", "..##..."],
        '%': ["##..##.", "##.##..", "..##...", ".##....", "##..##.", ".......", "......."],
        '&': [".###...", "##.##..", ".###...", "##.##..", "##..##.", ".###.#.", "......."],
        "'": ["..##...", "..##...", ".##....", ".......", ".......", ".......", "......."],
        '(': ["...##..", "..##...", ".##....", ".##....", ".##....", "..##...", "...##.."],
        ')': [".##....", "..##...", "...##..", "...##..", "...##..", "..##...", ".##...."],
        '*': [".......", "##..##.", ".####..", "######.", ".####..", "##..##.", "......."],
        '+': [".......", "..##...", "..##...", "######.", "..##...", "..##...", "......."],
        ',': [".......", ".......", ".......", ".......", "..##...", "..##...", ".##...."],
        '-': [".......", ".......", ".......", "######.", ".......", ".......", "......."],
        '.': [".......", ".......", ".......", ".......", ".......", "..##...", "..##..."],
        '/': ["....##.", "...##..", "..##...", ".##....", "##.....", ".......", "......."],
        '0': [".####..", "##..##.", "##..##.", "##..##.", "##..##.", "##..##.", ".####.."],
        '1': ["..##...", ".###...", "..##...", "..##...", "..##...", "..##...", "######."],
        '2': [".####..", "##..##.", "....##.", "..###..", ".##....", "##.....", "######."],
        '3': [".####..", "##..##.", "....##.", "..###..", "....##.", "##..##.", ".####.."],
        '4': ["...##..", "..###..", ".####..", "##.##..", "######.", "...##..", "...##.."],
        '5': ["######.", "##.....", "#####..", "....##.", "....##.", "##..##.", ".####.."],
        '6': [".####..", "##.....", "#####..", "##..##.", "##..##.", "##..##.", ".####.."],
        '7': ["######.", "....##.", "...##..", "..##...", ".##....", ".##....", ".##...."],
        '8': [".####..", "##..##.", "##..##.", ".####..", "##..##.", "##..##.", ".####.."],
        '9': [".####..", "##..##.", "##..##.", ".#####.", "....##.", "##..##.", ".####.."],
        ':': [".......", "..##...", "..##...", ".......", "..##...", "..##...", "......."],
        ';': [".......", "..##...", "..##...", ".......", "..##...", "..##...", ".##...."],
        '<': ["...##..", "..##...", ".##....", "##.....", ".##....", "..##...", "...##.."],
        '=': [".......", ".......", "######.", ".......", "######.", ".......", "......."],
        '>': [".##....", "..##...", "...##..", "....##.", "...##..", "..##...", ".##...."],
        '?': [".####..", "##..##.", "....##.", "..###..", "..##...", ".......", "..##..."],
        '@': [".####..", "##..##.", "##.###.", "##.###.", "##.....", "##..##.", ".####.."],
        'A': [".####..", "##..##.", "##..##.", "######.", "##..##.", "##..##.", "##..##."],
        'B': ["#####..", "##..##.", "##..##.", "#####..", "##..##.", "##..##.", "#####.."],
        'C': [".####..", "##..##.", "##.....", "##.....", "##.....", "##..##.", ".####.."],
        'D': ["#####..", "##..##.", "##..##.", "##..##.", "##..##.", "##..##.", "#####.."],
        'E': ["######.", "##.....", "##.....", "#####..", "##.....", "##.....", "######."],
        'F': ["######.", "##.....", "##.....", "#####..", "##.....", "##.....", "##....."],
        'G': [".####..", "##..##.", "##.....", "##.###.", "##..##.", "##..##.", ".####.."],
        'H': ["##..##.", "##..##.", "##..##.", "######.", "##..##.", "##..##.", "##..##."],
        'I': [".####..", "..##...", "..##...", "..##...", "..##...", "..##...", ".####.."],
        'J': ["..####.", "...##..", "...##..", "...##..", "##.##..", "##.##..", ".###..."],
        'K': ["##..##.", "##.##..", "####...", "###....", "####...", "##.##..", "##..##."],
        'L': ["##.....", "##.....", "##.....", "##.....", "##.....", "##.....", "######."],
        'M': ["##..##.", "######.", "######.", "##..##.", "##..##.", "##..##.", "##..##."],
        'N': ["##..##.", "###.##.", "######.", "##.###.", "##..##.", "##..##.", "##..##."],
        'O': [".####..", "##..##.", "##..##.", "##..##.", "##..##.", "##..##.", ".####.."],
        'P': ["#####..", "##..##.", "##..##.", "#####..", "##.....", "##.....", "##....."],
        'Q': [".####..", "##..##.", "##..##.", "##..##.", "##.###.", "##..##.", ".###.#."],
        'R': ["#####..", "##..##.", "##..##.", "#####..", "##.##..", "##..##.", "##..##."],
        'S': [".####..", "##..##.", "##.....", ".####..", "....##.", "##..##.", ".####.."],
        'T': ["######.", "..##...", "..##...", "..##...", "..##...", "..##...", "..##..."],
        'U': ["##..##.", "##..##.", "##..##.", "##..##.", "##..##.", "##..##.", ".####.."],
        'V': ["##..##.", "##..##.", "##..##.", "##..##.", "##..##.", ".####..", "..##..."],
        'W': ["##..##.", "##..##.", "##..##.", "##..##.", "######.", "######.", "##..##."],
        'X': ["##..##.", "##..##.", ".####..", "..##...", ".####..", "##..##.", "##..##."],
        'Y': ["##..##.", "##..##.", ".####..", "..##...", "..##...", "..##...", "..##..."],
        'Z': ["######.", "....##.", "...##..", "..##...", ".##....", "##.....", "######."],
        '[': [".####..", ".##....", ".##....", ".##....", ".##....", ".##....", ".####.."],
        '\\': ["##.....", ".##....", "..##...", "...##..", "....##.", ".......", "......."],
        ']': [".####..", "...##..", "...##..", "...##..", "...##..", "...##..", ".####.."],
        '^': ["..##...", ".####..", "##..##.", ".......", ".......", ".......", "......."],
        '_': [".......", ".......", ".......", ".......", ".......", ".......", "######."],
    }

    out = []
    for code in range(32, 96):
        ch = chr(code)
        rows = glyphs.get(ch, glyphs[' '])
        for r in rows:
            val = 0
            for bit in range(7):
                if r[bit] == '#':
                    val |= (1 << bit)
            out.append(val)
    return out


def fmt_bytes(data, per_line=14):
    lines = []
    for i in range(0, len(data), per_line):
        chunk = data[i:i + per_line]
        lines.append("        .byte " + ", ".join(f"${b:02X}" for b in chunk))
    return "\n".join(lines)


def main():
    pipes = build_pipe_phases()
    birds = build_bird_sprites()
    parallax = build_parallax_tiles()
    medals = build_medals()
    score_data, score_mask = build_score_digits()
    font = build_font_5x7()

    # Smooth 32-entry sine bobbing offsets (-4..+4)
    import math
    bob_sin = [int(round(4.0 * math.sin(2.0 * math.pi * i / 32.0))) & 0xFF for i in range(32)]

    out = []
    out.append("; ===================================================================")
    out.append("; flappy_data.asm - Auto-generated by build_flappy_assets.py")
    out.append("; Apple II HGR NTSC-accurate sprites, pre-shifted pipes & parallax")
    out.append("; ===================================================================")
    out.append("")

    # Sine bobbing table
    out.append("bob_sin_tbl:")
    out.append(fmt_bytes(bob_sin, 16))
    out.append("")

    # Pipe tables (7 phases x 5 bytes = 35 bytes each)
    for key in ("shaft", "cap_body", "cap_bevel", "cap_shadow"):
        d_all, m_all = pipes[key]
        out.append(f"pipe_{key}_data:")
        for ph in range(7):
            out.append(f"        .byte " + ", ".join(f"${b:02X}" for b in d_all[ph]) + f" ; phase {ph} (x%14={ph*2})")
        out.append(f"pipe_{key}_mask:")
        for ph in range(7):
            out.append(f"        .byte " + ", ".join(f"${b:02X}" for b in m_all[ph]) + f" ; phase {ph}")
        out.append("")

    # Bird poses (6 poses x 36 bytes data + 36 bytes mask)
    pose_order = [
        "bird_up_wup",
        "bird_up_wmid",
        "bird_up_wdn",
        "bird_flat_wmid",
        "bird_dive_45",
        "bird_dive_90",
    ]
    out.append("bird_data_lo:")
    out.append("        .byte " + ", ".join(f"<{p}_data" for p in pose_order))
    out.append("bird_data_hi:")
    out.append("        .byte " + ", ".join(f">{p}_data" for p in pose_order))
    out.append("bird_mask_lo:")
    out.append("        .byte " + ", ".join(f"<{p}_mask" for p in pose_order))
    out.append("bird_mask_hi:")
    out.append("        .byte " + ", ".join(f">{p}_mask" for p in pose_order))
    out.append("")

    for p in pose_order:
        d_rows, m_rows = birds[p]
        out.append(f"{p}_data:")
        out.append(fmt_bytes(d_rows, 12))
        out.append(f"{p}_mask:")
        out.append(fmt_bytes(m_rows, 12))
        out.append("")

    # Parallax Phase-0 source tiles (expanded into 7 pre-shifted phases in RAM at boot!)
    out.append("; Horizon Cloud Bank (6 rows x 8 bytes = 48 bytes)")
    out.append("src_cloud_bank:")
    for row in parallax["cloud_bank"]:
        out.append("        .byte " + ", ".join(f"${b:02X}" for b in row))
    out.append("")

    out.append("; City Skyline (8 rows x 8 bytes = 64 bytes)")
    out.append("src_skyline:")
    for row in parallax["skyline"]:
        out.append("        .byte " + ", ".join(f"${b:02X}" for b in row))
    out.append("")

    out.append("; Lush Rolling Bushes (8 rows x 8 bytes = 64 bytes)")
    out.append("src_bushes:")
    for row in parallax["bushes"]:
        out.append("        .byte " + ", ".join(f"${b:02X}" for b in row))
    out.append("")

    out.append("; Scrolling Diagonal Chevron Grass (5 rows x 2 bytes = 10 bytes)")
    out.append("src_chevron:")
    for row in parallax["chevron"]:
        out.append("        .byte " + ", ".join(f"${b:02X}" for b in row))
    out.append("")

    out.append("; High Sky Clouds (8 rows x 4 bytes = 32 bytes each)")
    out.append("src_hcloud1:")
    for row in parallax["hcloud1"]:
        out.append("        .byte " + ", ".join(f"${b:02X}" for b in row))
    out.append("src_hcloud2:")
    for row in parallax["hcloud2"]:
        out.append("        .byte " + ", ".join(f"${b:02X}" for b in row))
    out.append("")

    # Medals (5 x 42 bytes = 210 bytes)
    out.append("medal_lo:")
    out.append("        .byte <medal_0, <medal_1, <medal_2, <medal_3, <medal_4")
    out.append("medal_hi:")
    out.append("        .byte >medal_0, >medal_1, >medal_2, >medal_3, >medal_4")
    for idx, m in enumerate(medals):
        out.append(f"medal_{idx}:")
        out.append(fmt_bytes(m, 12))
    out.append("")

    # Score big digits (10 digits x 28 bytes = 280 bytes data + 280 bytes mask)
    out.append("score_digit_lo:")
    out.append("        .byte " + ", ".join(f"<(score_digits_data+{i*28})" for i in range(10)))
    out.append("score_digit_hi:")
    out.append("        .byte " + ", ".join(f">(score_digits_data+{i*28})" for i in range(10)))
    out.append("score_dmask_lo:")
    out.append("        .byte " + ", ".join(f"<(score_digits_mask+{i*28})" for i in range(10)))
    out.append("score_dmask_hi:")
    out.append("        .byte " + ", ".join(f">(score_digits_mask+{i*28})" for i in range(10)))
    out.append("score_digits_data:")
    out.append(fmt_bytes(score_data, 14))
    out.append("score_digits_mask:")
    out.append(fmt_bytes(score_mask, 14))
    out.append("")

    # 5x7 Font (64 chars x 7 bytes = 448 bytes)
    out.append("font_5x7:")
    out.append(fmt_bytes(font, 14))
    out.append("")

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")

    print(f"Generated {OUT_PATH} successfully ({len(out)} lines).")


if __name__ == "__main__":
    main()
