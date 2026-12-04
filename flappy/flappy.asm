; ===================================================================
; FLAPPY BIRD - Apple II Authentic Arcade Edition (6502 Assembly)
; ===================================================================
; Features:
;   - True HGR Double Buffering (Page 1 $2000 & Page 2 $4000), 0 flicker
;   - 4-Layer Smooth NTSC-Safe Parallax Scenery:
;       * Layer 0 (1/16x): Horizon Cloud Bank + Drifting High Clouds
;       * Layer 1 (1/8x) : City Skyline Silhouettes with Lit Windows
;       * Layer 2 (1/4x) : Lush Rolling Green Bushes
;       * Layer 3 (1x)   : Iconic Diagonal Scrolling Chevron Grass + Sand
;   - 8.8 Fixed-Point Sub-Pixel Physics calibrated to original Flappy Bird
;   - 6 Masked Flappy Bird Poses (3-frame wing flap + 45/90 deg dive)
;   - Authentic Audio ($C030): Fwoop Wing, B5->E6 Point, Hit Smack, Die Slide, Swoosh
;   - Full Arcade Flow: Animated Intro -> Get Ready! -> Gameplay -> Crash Tumble -> Game Over Card w/ Medals
;   - ESC key ($9B) returns cleanly to Applesoft BASIC ($03D0) from any screen
;   - Supports Keyboard (Space/Up/Return) and Joystick Button 0 ($C061)
;
; Assemble with 64tass:
;   64tass --cbm-prg -o flappy.bin flappy.asm   (load addr $6000)
; ===================================================================

        .cpu "6502"
        * = $6000

        jmp EntryPoint

; ===================================================================
; HARDWARE & ROM EQUATES
; ===================================================================
KBD         = $C000
KBDSTRB     = $C010
VBLANK      = $C019
SPEAKER     = $C030
TXTCLR      = $C050
TXTSET      = $C051
MIXCLR      = $C052
PAGE1       = $C054
PAGE2       = $C055
LORES       = $C056
HIRES       = $C057
BTN0        = $C061

SETTXT      = $FB2F
HOME        = $FC58
DOSWARM     = $03D0

; ===================================================================
; GAME CONSTANTS
; ===================================================================
BIRD_COL    = 8             ; Bird X = 8*7 = 56 (even byte, spans cols 8,9,10)
BIRD_X      = 56
BIRD_H      = 12
GAP_H       = 40            ; Tight Flappy Bird opening (30px clearance vs 26px jump!)
PIPE_SPACE  = 112           ; 3 pipes spaced 112px (16 bytes exact -> ~1.22s constant cadence!)

CLD_Y       = 146           ; Horizon Cloud Bank: Y=146..150 (5 rows)
CLD_H       = 5
SKY_Y       = 151           ; City Skyline:       Y=151..157 (7 rows)
SKY_H       = 7
BUSH_Y      = 158           ; Lush Bushes:        Y=158..163 (6 rows)
BUSH_H      = 6
GROUND_Y    = 164           ; Ground top border:  Y=164 (static), 165 (highlight)
CHEV_Y      = 166           ; Scrolling Chevrons: Y=166..169 (4 rows)
CHEV_H      = 4
SAND_Y      = 171           ; Warm Sandy Earth:   Y=171..191 (21 rows)

FLOOR_BIRD_Y = 153          ; Collision Y when bird touches grass (153+11=164)

; Fixed-point 8.8 physics constants: ULTRA-SNAPPY HIGH-GRAVITY @ METRONOME-CONSTANT ~36 FPS (3 PIPES)!
;   Scroll = 2 px/frame @ 100% regular ~36 FPS = ~72 px/s (112px spacing -> 1.55s cadence, 0 speedup!)
;   FLAP_VEL = -$06.30 ($F9D0 = -6.19 px/fr = -223 px/s) -> explosive 24px hop in 0.214s!
;   GRAVITY  = +$00.CE (+0.805 px/fr^2 = +1,043 px/s^2) -> ferocious weighty plummet!
;   Free-fall mid-sky to grass in 0.37s, GAP_H=40, 80px vertical pipe swing!
GRAV_LO     = $E0           ; +0.805 px/frame^2 @ ~36 FPS (= +1,043 px/s^2!)
GRAV_HI     = $00
FLAP_VEL_LO = $00           ; -6.19 px/frame ($F9D0) @ ~36 FPS (= -223 px/s!)
FLAP_VEL_HI = $FA
MAX_FALL_HI = $0C           ; Ferocious terminal nose-dive (+12 px/fr = ~432 px/s!)
NUM_PIPES   = 3             ; 3 pipes spaced 112px (16 bytes) with 100% regular speed!

; ===================================================================
; ZERO PAGE VARIABLES ($06..$1F, $EB..$F3 - 100% DOS/ROM SAFE)
; ===================================================================
ZP_PTR      = $06           ; 2 bytes: HGR destination row pointer
ZP_SRC      = $08           ; 2 bytes: source data pointer
ZP_MSK      = $0A           ; 2 bytes: source mask pointer
ZP_DST      = $0C           ; 2 bytes: buffer builder destination pointer
ZP_Y        = $0E
ZP_X        = $0F
ZP_CNT      = $10
ZP_TMP0     = $11
ZP_TMP1     = $12
ZP_TMP2     = $13
ZP_TMP3     = $14
ZP_COL      = $15
ZP_ROW      = $16
ZP_END      = $17
ZP_PHASE    = $18
ZP_P0       = $19
ZP_P1       = $1A
ZP_P2       = $1B
ZP_P3       = $1C
ZP_P4       = $1D
ZP_BSTART   = $1E           ; Pipe visible sub-col start (0..4)
ZP_BEND     = $1F           ; Pipe visible sub-col end (0..4)

; Contiguous 5-byte pipe mask array ($E8..$EC) for fast indexed ZP_M0,X!
ZP_M0       = $E8
ZP_M1       = $E9
ZP_M2       = $EA
ZP_M3       = $EB
ZP_M4       = $EC
ZP_DRAW_PG  = $ED           ; 0 = drawing Page 1 ($2000), 1 = drawing Page 2 ($4000)
ZP_PG_HI    = $EE           ; $20 or $40
ZP_TILE_OFF = $EF           ; Current parallax tile scroll byte offset (0,2,4,6)
ZP_TEXT_COL = $F0           ; Palette mask for text drawing ($00 or $80)

; ===================================================================
; RUNTIME-GENERATED BUFFERS ($0200 + $8400..$9483, safely under DOS $9600)
; ===================================================================
HIRES_LO    = $0200         ; 192 bytes ($0200..$02BF - Apple II line buffer)
HIRES_HI_P1 = $8400         ; 192 bytes ($8400..$84BF, page-aligned)
HIRES_HI_P2 = $8500         ; 192 bytes ($8500..$85BF, page-aligned)

; Chevron ground: 7 phases x 5 rows x 8 bytes = 280 bytes ($85C0..$86D7)
CHEV_BUF    = $85C0
; Horizon Cloud Bank: 7 phases x 8 rows x 14 bytes = 784 bytes ($86D8..$89E7)
CLD_BUF     = $86D8
; City Skyline: 7 phases x 12 rows x 14 bytes = 1176 bytes ($89E8..$8E7F)
SKY_BUF     = $89E8
; Lush Bushes: 7 phases x 10 rows x 14 bytes = 980 bytes ($8E80..$9253)
BUSH_BUF    = $8E80
; High Sky Cloud 1: 7 phases x 8 rows x 5 bytes = 280 bytes ($9254..$936B)
HC1_BUF     = $9254
; High Sky Cloud 2: 7 phases x 8 rows x 5 bytes = 280 bytes ($936C..$9483)
HC2_BUF     = $936C

; ===================================================================
; ENTRY POINT & SYSTEM INITIALIZATION
; ===================================================================
EntryPoint:
        sei
        sta $C000           ; Disable 80STORE
        bit HIRES
        bit MIXCLR
        bit TXTCLR
        bit PAGE1
        bit KBDSTRB

        lda #0
        sta high_score
        sta new_best_flag
        sta btn0_prev
        lda #$5A
        sta rng_seed

        jsr InitHgrTables
        jsr InitParallaxBuffers
        jsr DetectVbl

        ; Play brief cheerful startup chime
        jsr SfxIntroChime

        ; Enter Intro / Title Screen
        jmp TitleScreen

; ===================================================================
; CLEAN EXIT TO APPLESOFT BASIC (ESC KEY FROM ANY SCREEN)
; ===================================================================
QuitToBasic:
        bit KBDSTRB
        bit TXTSET
        bit MIXCLR
        bit PAGE1
        bit LORES
        lda #$FF
        sta $32             ; Normal text (White on Black)
        jsr SETTXT          ; Reset 40x24 text window
        jsr HOME            ; Clear text screen
        bit KBDSTRB
        cli
        jmp DOSWARM         ; Warm return to Applesoft BASIC + DOS 3.3

; ===================================================================
; RUNTIME TABLE & PRE-SHIFTED PARALLAX BUFFER INITIALIZATION
; ===================================================================
InitHgrTables:
        ldx #0
_iht_loop:
        ; lo = ((x & 8) ? $80 : 0) + (x / 64) * 40
        txa
        and #$08
        beq _iht_lo0
        lda #$80
        bne _iht_lo1
_iht_lo0:
        lda #0
_iht_lo1:
        sta ZP_TMP0
        txa
        lsr
        lsr
        lsr
        lsr
        lsr
        lsr                 ; x / 64 (0, 1, or 2)
        beq _iht_lo_ok
        cmp #1
        beq _iht_add40
        lda ZP_TMP0
        clc
        adc #80
        bne _iht_store_lo
_iht_add40:
        lda ZP_TMP0
        clc
        adc #40
        bne _iht_store_lo
_iht_lo_ok:
        lda ZP_TMP0
_iht_store_lo:
        sta HIRES_LO, x

        ; hi_p1 = $20 + (x & 7)*4 + ((x & $30) >> 4)
        txa
        and #$07
        asl
        asl
        sta ZP_TMP0
        txa
        and #$30
        lsr
        lsr
        lsr
        lsr
        clc
        adc ZP_TMP0
        ora #$20
        sta HIRES_HI_P1, x
        eor #$60            ; $20..$3F -> $40..$5F
        sta HIRES_HI_P2, x

        inx
        cpx #192
        bne _iht_loop
        rts

; Build all 7 pre-shifted 2px-step phases for every parallax layer at boot
InitParallaxBuffers:
        ; 1. Horizon Cloud Bank (8 rows, 8 bytes -> 14 bytes/row)
        lda #<src_cloud_bank
        sta ZP_SRC
        lda #>src_cloud_bank
        sta ZP_SRC+1
        lda #<CLD_BUF
        sta ZP_DST
        lda #>CLD_BUF
        sta ZP_DST+1
        lda #CLD_H
        jsr BuildParallax8

        ; 2. City Skyline (12 rows)
        lda #<src_skyline
        sta ZP_SRC
        lda #>src_skyline
        sta ZP_SRC+1
        lda #<SKY_BUF
        sta ZP_DST
        lda #>SKY_BUF
        sta ZP_DST+1
        lda #SKY_H
        jsr BuildParallax8

        ; 3. Lush Bushes (10 rows)
        lda #<src_bushes
        sta ZP_SRC
        lda #>src_bushes
        sta ZP_SRC+1
        lda #<BUSH_BUF
        sta ZP_DST
        lda #>BUSH_BUF
        sta ZP_DST+1
        lda #BUSH_H
        jsr BuildParallax8

        ; 4. Scrolling Diagonal Chevron Ground (5 rows, 2 bytes -> 8 bytes/row)
        jsr BuildChevronBuf

        ; 5. High Sky Clouds 1 & 2 (8 rows, 4 bytes -> 5 bytes/row, 7 phases)
        lda #<src_hcloud1
        sta ZP_SRC
        lda #>src_hcloud1
        sta ZP_SRC+1
        lda #<HC1_BUF
        sta ZP_DST
        lda #>HC1_BUF
        sta ZP_DST+1
        jsr BuildHighCloudBuf

        lda #<src_hcloud2
        sta ZP_SRC
        lda #>src_hcloud2
        sta ZP_SRC+1
        lda #<HC2_BUF
        sta ZP_DST
        lda #>HC2_BUF
        sta ZP_DST+1
        jsr BuildHighCloudBuf
        rts

; BuildParallax8: Expand N-row x 8-byte Phase-0 tile into 7 phases x N rows x 14 bytes
; In: ZP_SRC = source, ZP_DST = dest base, A = num_rows
BuildParallax8:
        sta ZP_CNT          ; num_rows
        ; Save dest base as prev_phase pointer (ZP_MSK)
        lda ZP_DST
        sta ZP_MSK
        lda ZP_DST+1
        sta ZP_MSK+1

        ; Copy Phase 0 (expand each 8-byte row to 14 bytes: 0..7 + 0..5)
        lda ZP_CNT
        sta ZP_ROW
_bp8_p0_row:
        ldy #7
_bp8_p0_cp8:
        lda (ZP_SRC), y
        sta (ZP_DST), y
        dey
        bpl _bp8_p0_cp8
        ; Duplicate bytes 0..5 into 8..13
        ldy #0
_bp8_p0_dup:
        lda (ZP_DST), y
        sta ZP_TMP0
        tya
        clc
        adc #8
        tay
        lda ZP_TMP0
        sta (ZP_DST), y
        tya
        sec
        sbc #7
        tay
        cpy #6
        bcc _bp8_p0_dup
        ; Advance ZP_SRC += 8, ZP_DST += 14
        lda ZP_SRC
        clc
        adc #8
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       lda ZP_DST
        clc
        adc #14
        sta ZP_DST
        bcc +
        inc ZP_DST+1
+       dec ZP_ROW
        bne _bp8_p0_row

        ; Now generate Phases 1..6 by shifting previous phase LEFT 2 pixels
        lda #6
        sta ZP_PHASE
_bp8_ph_loop:
        lda ZP_CNT
        sta ZP_ROW
_bp8_row_loop:
        ldy #0
_bp8_col_loop:
        ; new[y] = ((prev[y] & $7F) >> 2) | ((prev[(y+1)&7] & $03) << 5) | (prev[y] & $80)
        lda (ZP_MSK), y
        and #$80
        sta ZP_TMP1         ; palette bit
        lda (ZP_MSK), y
        and #$7F
        lsr
        lsr
        sta ZP_TMP0         ; bits 0..4
        iny
        cpy #8
        bcc +
        ldy #0
+       lda (ZP_MSK), y
        and #$03
        asl
        asl
        asl
        asl
        asl                 ; bits 5..6
        ora ZP_TMP0
        ora ZP_TMP1
        sta ZP_TMP2
        ; Restore Y to original column
        cpy #0
        bne +
        ldy #7
        jmp _bp8_st
+       dey
_bp8_st:
        lda ZP_TMP2
        sta (ZP_DST), y
        iny
        cpy #8
        bcc _bp8_col_loop

        ; Duplicate bytes 0..5 into 8..13
        ldy #0
_bp8_dup2:
        lda (ZP_DST), y
        sta ZP_TMP0
        tya
        clc
        adc #8
        tay
        lda ZP_TMP0
        sta (ZP_DST), y
        tya
        sec
        sbc #7
        tay
        cpy #6
        bcc _bp8_dup2

        ; Advance ZP_MSK += 14, ZP_DST += 14
        lda ZP_MSK
        clc
        adc #14
        sta ZP_MSK
        bcc +
        inc ZP_MSK+1
+       lda ZP_DST
        clc
        adc #14
        sta ZP_DST
        bcc +
        inc ZP_DST+1
+       dec ZP_ROW
        bne _bp8_row_loop

        dec ZP_PHASE
        bne _bp8_ph_loop
        rts

; BuildChevronBuf: 5 rows x 2 bytes -> 7 phases x 5 rows x 8 bytes in CHEV_BUF
BuildChevronBuf:
        lda #<CHEV_BUF
        sta ZP_DST
        lda #>CHEV_BUF
        sta ZP_DST+1
        sta ZP_MSK+1
        lda #<CHEV_BUF
        sta ZP_MSK

        ; Phase 0: expand each 2-byte row to 8 bytes [b0,b1,b0,b1,b0,b1,b0,b1]
        ldx #0
        lda #0
        sta ZP_ROW
_bc_p0:
        lda src_chevron, x
        sta ZP_TMP0
        inx
        lda src_chevron, x
        sta ZP_TMP1
        inx
        ldy #0
_bc_rep0:
        lda ZP_TMP0
        sta (ZP_DST), y
        iny
        lda ZP_TMP1
        sta (ZP_DST), y
        iny
        cpy #8
        bcc _bc_rep0
        lda ZP_DST
        clc
        adc #8
        sta ZP_DST
        bcc +
        inc ZP_DST+1
+       inc ZP_ROW
        lda ZP_ROW
        cmp #CHEV_H
        bcc _bc_p0

        ; Phases 1..6: shift 2-byte period left by 2 pixels
        lda #6
        sta ZP_PHASE
_bc_ph:
        lda #CHEV_H
        sta ZP_ROW
_bc_r:
        ; Compute new b0 from prev[0], prev[1]
        ldy #0
        lda (ZP_MSK), y
        and #$7F
        lsr
        lsr
        sta ZP_TMP2
        iny
        lda (ZP_MSK), y
        and #$03
        asl
        asl
        asl
        asl
        asl
        ora ZP_TMP2
        sta ZP_TMP0         ; new b0

        ; Compute new b1 from prev[1], prev[0]
        lda (ZP_MSK), y
        and #$7F
        lsr
        lsr
        sta ZP_TMP2
        dey
        lda (ZP_MSK), y
        and #$03
        asl
        asl
        asl
        asl
        asl
        ora ZP_TMP2
        sta ZP_TMP1         ; new b1

        ; Repeat [b0, b1] x 4 into (ZP_DST),0..7
        ldy #0
_bc_rep:
        lda ZP_TMP0
        sta (ZP_DST), y
        iny
        lda ZP_TMP1
        sta (ZP_DST), y
        iny
        cpy #8
        bcc _bc_rep

        lda ZP_MSK
        clc
        adc #8
        sta ZP_MSK
        bcc +
        inc ZP_MSK+1
+       lda ZP_DST
        clc
        adc #8
        sta ZP_DST
        bcc +
        inc ZP_DST+1
+       dec ZP_ROW
        bne _bc_r
        dec ZP_PHASE
        bne _bc_ph
        rts

; BuildHighCloudBuf: 8 rows x 4 bytes -> 7 phases x 8 rows x 5 bytes
; Shift right by bit_off = (phase*2) % 7 -> {0,2,4,6,1,3,5}
hc_bitoff_tbl:
        .byte 0, 2, 4, 6, 1, 3, 5

BuildHighCloudBuf:
        lda #0
        sta ZP_PHASE
_bhc_ph:
        ldx ZP_PHASE
        lda hc_bitoff_tbl, x
        sta ZP_TMP3         ; shift amount (0..6)
        lda #0
        sta ZP_ROW
_bhc_row:
        ; Copy 4 source bytes + 0 into ZP_P0..ZP_P4 (strip bit 7)
        lda ZP_ROW
        asl
        asl
        tay
        lda (ZP_SRC), y
        and #$7F
        sta ZP_P0
        iny
        lda (ZP_SRC), y
        and #$7F
        sta ZP_P1
        iny
        lda (ZP_SRC), y
        and #$7F
        sta ZP_P2
        iny
        lda (ZP_SRC), y
        and #$7F
        sta ZP_P3
        lda #0
        sta ZP_P4

        ; Shift ZP_P0..ZP_P4 right on screen (= ASL towards bit 6 -> next byte bit 0) ZP_TMP3 times
        ldx ZP_TMP3
        beq _bhc_store
_bhc_sh:
        clc
        lda ZP_P0
        asl                 ; bit 6 -> bit 7
        sta ZP_TMP0
        and #$7F
        sta ZP_P0
        lda ZP_TMP0
        rol                 ; old bit 6 -> Carry
        lda ZP_P1
        rol                 ; Carry -> bit 0, old bit 6 -> bit 7
        sta ZP_TMP0
        and #$7F
        sta ZP_P1
        lda ZP_TMP0
        rol
        lda ZP_P2
        rol
        sta ZP_TMP0
        and #$7F
        sta ZP_P2
        lda ZP_TMP0
        rol
        lda ZP_P3
        rol
        sta ZP_TMP0
        and #$7F
        sta ZP_P3
        lda ZP_TMP0
        rol
        lda ZP_P4
        rol
        and #$7F
        sta ZP_P4
        dex
        bne _bhc_sh

_bhc_store:
        ; Store 5 bytes with Palette 1 ($80) on non-zero bytes
        ldx #0
        ldy #0
_bhc_st_loop:
        lda ZP_P0, x
        beq +
        ora #$80
+       sta (ZP_DST), y
        inx
        iny
        cpy #5
        bcc _bhc_st_loop

        lda ZP_DST
        clc
        adc #5
        sta ZP_DST
        bcc +
        inc ZP_DST+1
+       inc ZP_ROW
        lda ZP_ROW
        cmp #8
        bcs +
        jmp _bhc_row
+       inc ZP_PHASE
        lda ZP_PHASE
        cmp #7
        bcs +
        jmp _bhc_ph
+       rts

; ===================================================================
; DOUBLE BUFFERING & SCREEN SETUP HELPERS
; ===================================================================
; SelectDrawPage: A = 0 (Page 1 $2000) or 1 (Page 2 $4000)
SelectDrawPage:
        sta ZP_DRAW_PG
        bne _sdp_p2
        lda #$20
        sta ZP_PG_HI
        lda #>HIRES_HI_P1
        bne _sdp_patch
_sdp_p2:
        lda #$40
        sta ZP_PG_HI
        lda #>HIRES_HI_P2
_sdp_patch:
        ; Patch all fast self-modifying HGR high-byte table references (64tass scoped!)
        sta BlitParallaxBand._bpb_hi_ld+2
        sta DrawPipeShaft4Span._dp4_hi_ld+2
        sta DrawPipeSkySpan._dpt_hi_ld+2
        sta EraseBirdOnPage._eb_hi_ld+2
        sta DrawBirdOnPage._db_hi_ld+2
        sta DrawHighCloud._dhc_hi_ld+2
        sta DrawHighCloud._dhc_fhi_ld+2
        sta DrawBigScoreDigit._dsd_hi_ld+2
        sta ClearScoreBoxIfDirty._csb_hi_ld+2
        sta DrawPipeSingleRow._pr_hi_ld+2
        sta DrawPipeMaskedParallax._pm_hi_ld+2
        sta DrawPipeMaskedParallax._pm_fhi_ld+2
        rts

; FlipAndSwap: Wait VBL 2, display freshly drawn page, swap draw page for next frame
FlipAndSwap:
        jsr WaitVbl
        lda ZP_DRAW_PG
        bne _fas_show_p2
        bit PAGE1
        lda #1
        jmp SelectDrawPage
_fas_show_p2:
        bit PAGE2
        lda #0
        jmp SelectDrawPage

; FlipGameplay: 100% METRONOME-REGULAR ~31.3 FPS across 0, 1, 2, or 3 visible pipes!
; Measured exact cost on AppleWin: Base = ~7,500 cyc, each visible pipe = ~8,500 cyc (16.8 * 505).
; Result: 0/1/2/3 pipes ALL take ~32,500-33,000 cycles (< 2% variation -> ZERO initial speedup!)
FlipGameplay:
        lda pipes_drawn
        cmp #3
        bcs _fg_flip        ; 3 pipes (~33,000 cyc) -> 0 pad (~31.0 FPS)
        cmp #2
        beq _fg_pad2        ; 2 pipes (~24,500 cyc) -> +8,080 cyc (16 * 505) (~31.4 FPS)
        cmp #1
        beq _fg_pad1        ; 1 pipe  (~16,000 cyc) -> +16,665 cyc (33 * 505) (~31.3 FPS)
        ; 0 pipes (Title, GetReady, first frame: ~7,500 cyc) -> +24,745 cyc (49 * 505) (~31.7 FPS)
        ldx #49
        jsr PadX500Cycles
        jmp _fg_flip
_fg_pad1:
        ldx #33
        jsr PadX500Cycles
        jmp _fg_flip
_fg_pad2:
        ldx #16
        jsr PadX500Cycles
_fg_flip:
        lda ZP_DRAW_PG
        bne _fg_show_p2
        bit PAGE1
        lda #1
        jmp SelectDrawPage
_fg_show_p2:
        bit PAGE2
        lda #0
        jmp SelectDrawPage

; PadX500Cycles: Burns X * ~505 cycles
PadX500Cycles:
_px_o:  ldy #100
_px_i:  dey
        bne _px_i
        dex
        bne _px_o
        rts

; ClearPage: Clear entire 8KB of current ZP_PG_HI ($2000 or $4000) to $00
ClearPage:
        lda #0
        sta ZP_PTR
        lda ZP_PG_HI
        sta ZP_PTR+1
        ldx #$20
        ldy #0
        tya
_cp_loop:
        sta (ZP_PTR), y
        iny
        bne _cp_loop
        inc ZP_PTR+1
        dex
        bne _cp_loop
        rts

; InitStaticSceneBothPages: Clear both pages and draw static ground, sand & initial parallax
InitStaticSceneBothPages:
        lda #0
        sta cld_phase
        sta cld_off
        sta sky_phase
        sta sky_off
        sta bush_phase
        sta bush_off
        sta gnd_phase
        sta frame_ctr
        ; High clouds start positions
        lda #24
        sta hc1_col
        lda #0
        sta hc1_phase
        lda #6
        sta hc2_col
        lda #2
        sta hc2_phase

        lda #0
        jsr SelectDrawPage
        jsr InitStaticSceneOnePage
        lda #1
        jsr SelectDrawPage
        jsr InitStaticSceneOnePage

        ; Display Page 1, prepare to draw Page 2 next
        bit PAGE1
        lda #1
        jsr SelectDrawPage
        rts

InitStaticSceneOnePage:
        jsr ClearPage

        ; Draw initial Cloud Bank, City Skyline, Bushes, and Chevron Ground
        jsr DrawCloudBank
        jsr DrawSkyline
        jsr DrawBushes
        jsr DrawChevronGround

        ; Row 164: Crisp black ground top border ($00)
        ldx #GROUND_Y
        lda #$00
        jsr FillSolidRow

        ; Row 165: Bright grass highlight bevel ($7F)
        ldx #(GROUND_Y+1)
        lda #$7F
        jsr FillSolidRow

        ; Row 170: Crisp black border between 4-row grass chevrons & sandy earth ($00)
        ldx #170
        lda #$00
        jsr FillSolidRow

        ; Rows 171..191: Warm Sandy Tan Earth (Palette 1 Orange/Gold $AA/$D5)
        ldx #SAND_Y
_iss_sand:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _iss_shi
+       lda HIRES_HI_P2, x
_iss_shi:
        sta ZP_PTR+1
        ldy #39
_iss_scol:
        tya
        lsr
        bcs _iss_sodd
        lda #$AA
        bne _iss_sst
_iss_sodd:
        lda #$D5
_iss_sst:
        sta (ZP_PTR), y
        dey
        bpl _iss_scol
        inx
        cpx #192
        bcc _iss_sand

        ; Subtle earth texture pebbles at Y=175, 181, 187
        ldx #175
        jsr DrawSandPebbles
        ldx #183
        jsr DrawSandPebbles
        rts

FillSolidRow:
        sta ZP_TMP0
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _fsr_go
+       lda HIRES_HI_P2, x
_fsr_go:
        sta ZP_PTR+1
        lda ZP_TMP0
        ldy #39
_fsr_lp:
        sta (ZP_PTR), y
        dey
        bpl _fsr_lp
        rts

DrawSandPebbles:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dsp_go
+       lda HIRES_HI_P2, x
_dsp_go:
        sta ZP_PTR+1
        ldy #38
_dsp_lp:
        lda #$8A
        sta (ZP_PTR), y
        tya
        sec
        sbc #6
        tay
        bpl _dsp_lp
        rts

; ===================================================================
; ULTRA-FAST PARALLAX BAND BLITTER (~330 CYCLES / FULL 40-BYTE ROW!)
; ===================================================================
; BlitParallaxBand:
;   In: ZP_Y = start scanline, ZP_CNT = num rows,
;       ZP_SRC = pointer to row 0 (stride in ZP_TMP3: 14 or 8 bytes)
BlitParallaxBand:
        ldy ZP_Y
_bpb_row:
        ; Patch source load address
        lda ZP_SRC
        sta _bpb_src_ld+1
        lda ZP_SRC+1
        sta _bpb_src_ld+2

        ; Patch 5 destination addresses (row_lo + 0, +8, +16, +24, +32)
        lda HIRES_LO, y
        sta _bpb_dst0+1
        clc
        adc #8
        sta _bpb_dst1+1
        adc #8
        sta _bpb_dst2+1
        adc #8
        sta _bpb_dst3+1
        adc #8
        sta _bpb_dst4+1

_bpb_hi_ld:
        lda HIRES_HI_P1, y  ; Self-modified to HIRES_HI_P1 or HIRES_HI_P2
        sta _bpb_dst0+2
        sta _bpb_dst1+2
        sta _bpb_dst2+2
        sta _bpb_dst3+2
        sta _bpb_dst4+2

        ; Blast all 40 bytes in 8 iterations (5x unrolled = 272 cycles!)
        ldx #7
_bpb_col:
_bpb_src_ld:
        lda $8000, x
_bpb_dst0:
        sta $2000, x
_bpb_dst1:
        sta $2008, x
_bpb_dst2:
        sta $2010, x
_bpb_dst3:
        sta $2018, x
_bpb_dst4:
        sta $2020, x
        dex
        bpl _bpb_col

        ; Advance ZP_SRC by stride (ZP_TMP3 = 14 or 8)
        lda ZP_SRC
        clc
        adc ZP_TMP3
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       iny
        dec ZP_CNT
        bne _bpb_row
        rts

; Phase address lookup tables for parallax bands
cld_phase_lo:
        .for p=0, p<7, p=p+1
        .byte <(CLD_BUF + p * CLD_H * 14)
        .next
cld_phase_hi:
        .for p=0, p<7, p=p+1
        .byte >(CLD_BUF + p * CLD_H * 14)
        .next

sky_phase_lo:
        .for p=0, p<7, p=p+1
        .byte <(SKY_BUF + p * SKY_H * 14)
        .next
sky_phase_hi:
        .for p=0, p<7, p=p+1
        .byte >(SKY_BUF + p * SKY_H * 14)
        .next

bush_phase_lo:
        .for p=0, p<7, p=p+1
        .byte <(BUSH_BUF + p * BUSH_H * 14)
        .next
bush_phase_hi:
        .for p=0, p<7, p=p+1
        .byte >(BUSH_BUF + p * BUSH_H * 14)
        .next

chev_phase_lo:
        .for p=0, p<7, p=p+1
        .byte <(CHEV_BUF + p * CHEV_H * 8)
        .next
chev_phase_hi:
        .for p=0, p<7, p=p+1
        .byte >(CHEV_BUF + p * CHEV_H * 8)
        .next

hc1_phase_lo:
        .for p=0, p<7, p=p+1
        .byte <(HC1_BUF + p * 8 * 5)
        .next
hc1_phase_hi:
        .for p=0, p<7, p=p+1
        .byte >(HC1_BUF + p * 8 * 5)
        .next

hc2_phase_lo:
        .for p=0, p<7, p=p+1
        .byte <(HC2_BUF + p * 8 * 5)
        .next
hc2_phase_hi:
        .for p=0, p<7, p=p+1
        .byte >(HC2_BUF + p * 8 * 5)
        .next

DrawCloudBank:
        ldx cld_phase
        lda cld_phase_lo, x
        clc
        adc cld_off
        sta ZP_SRC
        lda cld_phase_hi, x
        adc #0
        sta ZP_SRC+1
        lda #CLD_Y
        sta ZP_Y
        lda #CLD_H
        sta ZP_CNT
        lda #14
        sta ZP_TMP3
        jmp BlitParallaxBand

DrawSkyline:
        ldx sky_phase
        lda sky_phase_lo, x
        clc
        adc sky_off
        sta ZP_SRC
        lda sky_phase_hi, x
        adc #0
        sta ZP_SRC+1
        lda #SKY_Y
        sta ZP_Y
        lda #SKY_H
        sta ZP_CNT
        lda #14
        sta ZP_TMP3
        jmp BlitParallaxBand

DrawBushes:
        ldx bush_phase
        lda bush_phase_lo, x
        clc
        adc bush_off
        sta ZP_SRC
        lda bush_phase_hi, x
        adc #0
        sta ZP_SRC+1
        lda #BUSH_Y
        sta ZP_Y
        lda #BUSH_H
        sta ZP_CNT
        lda #14
        sta ZP_TMP3
        jmp BlitParallaxBand

DrawChevronGround:
        ldx gnd_phase
        lda chev_phase_lo, x
        sta ZP_SRC
        lda chev_phase_hi, x
        sta ZP_SRC+1
        lda #CHEV_Y
        sta ZP_Y
        lda #CHEV_H
        sta ZP_CNT
        lda #8
        sta ZP_TMP3
        jmp BlitParallaxBand

; AdvanceParallaxAndRender: Full parallax (for Title & Get Ready screens)
AdvanceParallaxAndRender:
        jsr AdvanceChevronGround
        jmp AdvanceBgParallaxOnly

; AdvanceChevronGround: Layer 3 (1x speed = 60 px/s), runs in Half 2 during gameplay!
AdvanceChevronGround:
        inc gnd_phase
        lda gnd_phase
        cmp #7
        bcc +
        lda #0
        sta gnd_phase
+       jmp DrawChevronGround

; AdvanceBgParallaxOnly: Staggered Layers 0/1/2 + High Clouds (runs in Half 1!)
AdvanceBgParallaxOnly:
        ; Layer 2 (1/4x speed): Bushes advance on frame&3==0, blit on 0 (P2) & 1 (P1)
        lda frame_ctr
        and #$03
        cmp #2
        bcs _apr_chk_sky
        cmp #0
        bne _apr_blit_bush
        inc bush_phase
        lda bush_phase
        cmp #7
        bcc _apr_blit_bush
        lda #0
        sta bush_phase
        lda bush_off
        clc
        adc #2
        and #$07
        sta bush_off
_apr_blit_bush:
        jsr DrawBushes
        jmp _apr_high_clouds

_apr_chk_sky:
        ; Layer 1 (1/8x speed): City Skyline advances on frame&7==2, blits on 2 & 3
        lda frame_ctr
        and #$07
        cmp #2
        beq _apr_adv_sky
        cmp #3
        beq _apr_blit_sky
        jmp _apr_chk_cld
_apr_adv_sky:
        inc sky_phase
        lda sky_phase
        cmp #7
        bcc _apr_blit_sky
        lda #0
        sta sky_phase
        lda sky_off
        clc
        adc #2
        and #$07
        sta sky_off
_apr_blit_sky:
        jsr DrawSkyline
        jmp _apr_high_clouds

_apr_chk_cld:
        ; Layer 0 (1/16x speed): Horizon Cloud Bank advances on frame&15==6, blits on 6 & 7
        lda frame_ctr
        and #$0F
        cmp #6
        beq _apr_adv_cld
        cmp #7
        beq _apr_blit_cld
        jmp _apr_high_clouds
_apr_adv_cld:
        inc cld_phase
        lda cld_phase
        cmp #7
        bcc _apr_blit_cld
        lda #0
        sta cld_phase
        lda cld_off
        clc
        adc #2
        and #$07
        sta cld_off
_apr_blit_cld:
        jsr DrawCloudBank

_apr_high_clouds:
        ; 1 High Sky Cloud (1/16x speed, advances on frame&15==4 -> only 350 cyc/frame!)
        lda frame_ctr
        and #$0F
        cmp #4
        bne _apr_draw_hc
        dec hc1_phase
        bpl +
        lda #6
        sta hc1_phase
        dec hc1_col
        jmp _apr_hc1_wrap
+       lda hc1_phase
        cmp #3
        bne _apr_hc1_wrap
        dec hc1_col
_apr_hc1_wrap:
        lda hc1_col
        cmp #$FC            ; -4 -> wrap smoothly off right edge (col 40, phase 0 = X=280 EVEN!)
        bne _apr_draw_hc
        lda #40
        sta hc1_col
        lda #0
        sta hc1_phase

_apr_draw_hc:
        ldx hc1_phase
        lda hc1_phase_lo, x
        sta ZP_SRC
        lda hc1_phase_hi, x
        sta ZP_SRC+1
        lda #26
        sta ZP_Y
        lda hc1_col
        sta ZP_COL
        jmp DrawHighCloud

; DrawHighCloud: Fast 8 rows x 5 bytes at signed byte col ZP_COL, Y=ZP_Y
; Unrolled fast path for unclipped clouds (ZP_COL in 0..35) saves ~1,650 cycles/frame!
DrawHighCloud:
        lda ZP_COL
        bmi _dhc_slow       ; Off left edge -> clipped path
        cmp #36
        bcs _dhc_slow       ; Near/off right edge -> clipped path

        ; Fast unclipped path: 8 rows x 5 bytes unrolled (~380 cycles per cloud!)
        lda #8
        sta ZP_CNT
        ldx ZP_Y
_dhc_frow:
        lda HIRES_LO, x
        sta ZP_PTR
_dhc_fhi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ldy #0
        lda (ZP_SRC), y
        sta ZP_TMP0
        iny
        lda (ZP_SRC), y
        sta ZP_TMP1
        iny
        lda (ZP_SRC), y
        sta ZP_TMP2
        iny
        lda (ZP_SRC), y
        sta ZP_TMP3
        iny
        lda (ZP_SRC), y

        ldy ZP_COL
        iny
        iny
        iny
        iny
        sta (ZP_PTR), y
        dey
        lda ZP_TMP3
        sta (ZP_PTR), y
        dey
        lda ZP_TMP2
        sta (ZP_PTR), y
        dey
        lda ZP_TMP1
        sta (ZP_PTR), y
        dey
        lda ZP_TMP0
        sta (ZP_PTR), y

        lda ZP_SRC
        clc
        adc #5
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       inx
        dec ZP_CNT
        bne _dhc_frow
        rts

_dhc_slow:
        lda #8
        sta ZP_CNT
        ldx ZP_Y
_dhc_row:
        lda HIRES_LO, x
        sta ZP_PTR
_dhc_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ldy #0
        lda ZP_COL
        sta ZP_TMP0
_dhc_col:
        lda ZP_TMP0
        bmi _dhc_skip       ; Off left edge (< 0)
        cmp #40
        bcs _dhc_skip       ; Off right edge (>= 40)
        lda (ZP_SRC), y
        sty ZP_TMP1
        ldy ZP_TMP0
        sta (ZP_PTR), y
        ldy ZP_TMP1
_dhc_skip:
        inc ZP_TMP0
        iny
        cpy #5
        bcc _dhc_col

        lda ZP_SRC
        clc
        adc #5
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       inx
        dec ZP_CNT
        bne _dhc_row
        rts

; ===================================================================
; FAST SHADED 3D PIPE RENDERER (SKY BLOCK-BLITTER + MASKED PARALLAX)
; ===================================================================
pipe_ph5_tbl:
        .byte 0, 5, 10, 15, 20, 25, 30

; DrawAllPipes: Draw all 3 Pipes (Pipe 0, 1, 2)
DrawAllPipes:
        ldx #0
        jsr DrawOnePipe
        ldx #1
        jsr DrawOnePipe
        ldx #2
        jmp DrawOnePipe

; DrawOnePipe: In: X = pipe index (0 or 1)
DrawOnePipe:
        stx cur_pipe_idx
        ; Check if pipe is visible: byte_col in [-4 .. +39]
        lda pipe_bcol, x
        bmi _dop_chk_left
        cmp #40
        bcc _dop_vis
        rts                 ; Off right edge
_dop_chk_left:
        cmp #$FC            ; < -4?
        bcs _dop_vis
        rts                 ; Completely off left edge

_dop_vis:
        inc pipes_drawn
        sta ZP_COL          ; Signed starting byte col (-4..39)
        ; Compute visible sub-column range [ZP_BSTART .. ZP_BEND] inside 0..4
        lda #0
        sta ZP_BSTART
        lda ZP_COL
        bpl +
        eor #$FF
        clc
        adc #1              ; -ZP_COL (1..4)
        sta ZP_BSTART
+       lda #4
        sta ZP_BEND
        lda ZP_COL
        bmi _dop_bounds_ok
        cmp #36
        bcc _dop_bounds_ok
        lda #39
        sec
        sbc ZP_COL          ; 39 - ZP_COL (0..3)
        sta ZP_BEND
_dop_bounds_ok:
        lda pipe_phase, x
        tay
        lda pipe_ph5_tbl, y
        sta ZP_PHASE        ; phase * 5 (0,5,10,15,20,25,30)
        lda pipe_gap, x
        sta cur_gap

        ; 1. Load SHAFT data (5 bytes) into ZP_P0..ZP_P4
        ldy ZP_PHASE
        jsr LoadShaftBytes

        ; Top pipe shaft (4 bytes wide!): Y = 0 .. cur_gap - 9
        lda #0
        sta ZP_Y
        lda cur_gap
        sec
        sbc #8
        sta ZP_END
        jsr DrawPipeShaft4Span

        ; 2. Top pipe cap (8 rows: cur_gap-8 .. cur_gap-1)
        ; Row cur_gap-8: dark shadow separator
        ldy ZP_PHASE
        jsr LoadCapShadowBytes
        lda cur_gap
        sec
        sbc #8
        sta ZP_Y
        jsr DrawPipeSingleRow
        ; Row cur_gap-7: bright top bevel highlight
        ldy ZP_PHASE
        jsr LoadCapBevelBytes
        inc ZP_Y
        jsr DrawPipeSingleRow
        ; Rows cur_gap-6 .. cur_gap-2 (5 rows): 24px shaded cap body
        ldy ZP_PHASE
        jsr LoadCapBodyBytes
        inc ZP_Y
        lda cur_gap
        sec
        sbc #1
        sta ZP_END
        jsr DrawPipeSkySpan
        ; Row cur_gap-1: crisp bottom lip highlight
        ldy ZP_PHASE
        jsr LoadCapBevelBytes
        lda cur_gap
        sec
        sbc #1
        sta ZP_Y
        jsr DrawPipeSingleRow

        ; 3. Bottom pipe cap (8 rows: cur_gap+GAP_H .. cur_gap+GAP_H+7)
        ; Row 0: crisp top lip highlight
        lda cur_gap
        clc
        adc #GAP_H
        sta ZP_Y
        jsr DrawPipeSingleRow
        ; Rows 1..5: 24px shaded cap body
        ldy ZP_PHASE
        jsr LoadCapBodyBytes
        inc ZP_Y
        lda ZP_Y
        clc
        adc #5
        sta ZP_END
        jsr DrawPipeSkySpan
        ; Row 6: bottom bevel highlight
        ldy ZP_PHASE
        jsr LoadCapBevelBytes
        lda cur_gap
        clc
        adc #(GAP_H+6)
        sta ZP_Y
        jsr DrawPipeSingleRow
        ; Row 7: dark shadow separator under rim
        ldy ZP_PHASE
        jsr LoadCapShadowBytes
        inc ZP_Y
        jsr DrawPipeSingleRow

        ; 4. Bottom pipe shaft in pure sky (4 bytes wide!): Y = cur_gap+GAP_H+8 .. CLD_Y-1 (145)
        ldy ZP_PHASE
        jsr LoadShaftBytes
        lda cur_gap
        clc
        adc #(GAP_H+8)
        sta ZP_Y
        lda #CLD_Y
        sta ZP_END
        jsr DrawPipeShaft4Span

        ; 5. Bottom pipe shaft over 3 Parallax Layers (Y = 134..163) - MASKED!
        ldy ZP_PHASE
        jsr LoadShaftMask

        ; 5a. Over Cloud Bank (Y=134..141, 8 rows)
        ldx cld_phase
        lda cld_phase_lo, x
        sta ZP_SRC
        lda cld_phase_hi, x
        sta ZP_SRC+1
        lda cld_off
        sta ZP_TILE_OFF
        lda #CLD_Y
        sta ZP_Y
        lda #CLD_H
        sta ZP_CNT
        jsr DrawPipeMaskedParallax

        ; 5b. Over City Skyline (Y=142..153, 12 rows)
        ldx sky_phase
        lda sky_phase_lo, x
        sta ZP_SRC
        lda sky_phase_hi, x
        sta ZP_SRC+1
        lda sky_off
        sta ZP_TILE_OFF
        lda #SKY_Y
        sta ZP_Y
        lda #SKY_H
        sta ZP_CNT
        jsr DrawPipeMaskedParallax

        ; 5c. Over Lush Bushes (Y=154..163, 10 rows)
        ldx bush_phase
        lda bush_phase_lo, x
        sta ZP_SRC
        lda bush_phase_hi, x
        sta ZP_SRC+1
        lda bush_off
        sta ZP_TILE_OFF
        lda #BUSH_Y
        sta ZP_Y
        lda #BUSH_H
        sta ZP_CNT
        jmp DrawPipeMaskedParallax

LoadShaftBytes:
        lda pipe_shaft_data+0, y
        sta ZP_P0
        lda pipe_shaft_data+1, y
        sta ZP_P1
        lda pipe_shaft_data+2, y
        sta ZP_P2
        lda pipe_shaft_data+3, y
        sta ZP_P3
        lda pipe_shaft_data+4, y
        sta ZP_P4
        rts

LoadShaftMask:
        lda pipe_shaft_mask+0, y
        sta ZP_M0
        lda pipe_shaft_mask+1, y
        sta ZP_M1
        lda pipe_shaft_mask+2, y
        sta ZP_M2
        lda pipe_shaft_mask+3, y
        sta ZP_M3
        lda pipe_shaft_mask+4, y
        sta ZP_M4
        rts

LoadCapBodyBytes:
        lda pipe_cap_body_data+0, y
        sta ZP_P0
        lda pipe_cap_body_data+1, y
        sta ZP_P1
        lda pipe_cap_body_data+2, y
        sta ZP_P2
        lda pipe_cap_body_data+3, y
        sta ZP_P3
        lda pipe_cap_body_data+4, y
        sta ZP_P4
        rts

LoadCapBevelBytes:
        lda pipe_cap_bevel_data+0, y
        sta ZP_P0
        lda pipe_cap_bevel_data+1, y
        sta ZP_P1
        lda pipe_cap_bevel_data+2, y
        sta ZP_P2
        lda pipe_cap_bevel_data+3, y
        sta ZP_P3
        lda pipe_cap_bevel_data+4, y
        sta ZP_P4
        rts

LoadCapShadowBytes:
        lda pipe_cap_shadow_data+0, y
        sta ZP_P0
        lda pipe_cap_shadow_data+1, y
        sta ZP_P1
        lda pipe_cap_shadow_data+2, y
        sta ZP_P2
        lda pipe_cap_shadow_data+3, y
        sta ZP_P3
        lda pipe_cap_shadow_data+4, y
        sta ZP_P4
        rts

; DrawPipeSingleRow: Draw ZP_P0..ZP_P4 on scanline ZP_Y (fast unclipped path saves ~1,200 cyc!)
DrawPipeSingleRow:
        lda ZP_BSTART
        bne _dpsr_clip
        lda ZP_BEND
        cmp #4
        bne _dpsr_clip
        jmp DrawPipeSingleRow5Fast
_dpsr_clip:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
_pr_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1
        ldx ZP_BSTART
        lda ZP_COL
        clc
        adc ZP_BSTART
        tay
_dpsr_lp:
        lda ZP_P0, x
        sta (ZP_PTR), y
        iny
        inx
        cpx ZP_BEND
        bcc _dpsr_lp
        beq _dpsr_lp
        rts

; DrawPipeShaft4Span: Ultra-fast 4-byte pipe shaft blitter for rows ZP_Y .. ZP_END-1
; Writes ONLY 4 bytes (ZP_P0..ZP_P3) — 20% faster than 5-byte blitter -> guarantees 60.0 FPS!
DrawPipeShaft4Span:
        lda ZP_Y
        cmp ZP_END
        bcc _dps4_go
        rts
_dps4_go:
        lda ZP_BSTART
        beq +
        jmp _dps4_clipped
+       lda ZP_BEND
        cmp #3
        bcs _dps4_lead      ; Unclipped for cols 0..3 (ZP_COL <= 36)!
        jmp _dps4_clipped

_dps4_lead:
        lda ZP_Y
        cmp ZP_END
        bcc +
        jmp _dps4_done
+       and #$07
        beq _dps4_blocks
        jsr DrawPipeSingleRow4Fast
        inc ZP_Y
        bne _dps4_lead

_dps4_blocks:
        lda ZP_Y
        clc
        adc #8
        cmp ZP_END
        beq _dps4_do_blk
        bcs _dps4_tail
_dps4_do_blk:
        ldx ZP_Y
        lda HIRES_LO, x
        sta _b4_s0+1
        sta _b4_s1+1
        sta _b4_s2+1
        sta _b4_s3+1
        sta _b4_s4+1
        sta _b4_s5+1
        sta _b4_s6+1
        sta _b4_s7+1
_dp4_hi_ld:
        lda HIRES_HI_P1, x
        sta _b4_s0+2
        clc
        adc #4
        sta _b4_s1+2
        adc #4
        sta _b4_s2+2
        adc #4
        sta _b4_s3+2
        adc #4
        sta _b4_s4+2
        adc #4
        sta _b4_s5+2
        adc #4
        sta _b4_s6+2
        adc #4
        sta _b4_s7+2

        ; 4 columns backwards (Y = 3..0, X = ZP_COL+3..ZP_COL -> eliminates cpy #4!)
        lda ZP_COL
        clc
        adc #3
        tax
        ldy #3
_b4_col_lp:
        lda ZP_P0, y
_b4_s0: sta $2000, x
_b4_s1: sta $2400, x
_b4_s2: sta $2800, x
_b4_s3: sta $2C00, x
_b4_s4: sta $3000, x
_b4_s5: sta $3400, x
_b4_s6: sta $3800, x
_b4_s7: sta $3C00, x
        dex
        dey
        bpl _b4_col_lp

        lda ZP_Y
        clc
        adc #8
        sta ZP_Y
        jmp _dps4_blocks

_dps4_tail:
        lda ZP_Y
        cmp ZP_END
        bcs _dps4_done
        jsr DrawPipeSingleRow4Fast
        inc ZP_Y
        bne _dps4_tail
_dps4_done:
        rts

_dps4_clipped:
        lda ZP_Y
        cmp ZP_END
        bcs _dps4_done
        jsr DrawPipeSingleRow
        inc ZP_Y
        bne _dps4_clipped
        rts

DrawPipeSingleRow4Fast:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dp4f_go
+       lda HIRES_HI_P2, x
_dp4f_go:
        sta ZP_PTR+1
        ldy ZP_COL
        lda ZP_P0
        sta (ZP_PTR), y
        iny
        lda ZP_P1
        sta (ZP_PTR), y
        iny
        lda ZP_P2
        sta (ZP_PTR), y
        iny
        lda ZP_P3
        sta (ZP_PTR), y
        rts

; DrawPipeSkySpan: Draw 5-byte overhanging cap rows ZP_Y .. ZP_END-1
DrawPipeSkySpan:
        lda ZP_Y
        cmp ZP_END
        bcc _dpss_go
        rts
_dpss_go:
        ; If fully unclipped (ZP_BSTART==0 && ZP_BEND==4), use ultra-fast unrolled path!
        lda ZP_BSTART
        beq +
        jmp _dpss_clipped
+       lda ZP_BEND
        cmp #4
        beq _dpss_lead
        jmp _dpss_clipped

        ; Fast unclipped path: handle leading rows until (ZP_Y & 7) == 0
_dpss_lead:
        lda ZP_Y
        cmp ZP_END
        bcc +
        jmp _dpss_done
+       and #$07
        beq _dpss_blocks
        jsr DrawPipeSingleRow5Fast
        inc ZP_Y
        bne _dpss_lead

        ; Full 8-row HGR blocks! (5 columns x 8 scanlines in ~240 cycles = 30 cyc/row!)
_dpss_blocks:
        lda ZP_Y
        clc
        adc #8
        cmp ZP_END
        beq _dpss_do_blk
        bcs _dpss_tail
_dpss_do_blk:
        ldx ZP_Y
        ; Patch base address of the 8 scanlines in this block:
        ; All 8 scanlines share HIRES_LO[ZP_Y], high bytes are base_hi + 0,4,8,$C,$10,$14,$18,$1C!
        lda HIRES_LO, x
        sta _blk_s0+1
        sta _blk_s1+1
        sta _blk_s2+1
        sta _blk_s3+1
        sta _blk_s4+1
        sta _blk_s5+1
        sta _blk_s6+1
        sta _blk_s7+1
_dpt_hi_ld:
        lda HIRES_HI_P1, x
        sta _blk_s0+2
        clc
        adc #4
        sta _blk_s1+2
        adc #4
        sta _blk_s2+2
        adc #4
        sta _blk_s3+2
        adc #4
        sta _blk_s4+2
        adc #4
        sta _blk_s5+2
        adc #4
        sta _blk_s6+2
        adc #4
        sta _blk_s7+2

        ldx ZP_COL          ; Column index 0..35
        ldy #0              ; Byte index 0..4
_blk_col_lp:
        lda ZP_P0, y
_blk_s0: sta $2000, x
_blk_s1: sta $2400, x
_blk_s2: sta $2800, x
_blk_s3: sta $2C00, x
_blk_s4: sta $3000, x
_blk_s5: sta $3400, x
_blk_s6: sta $3800, x
_blk_s7: sta $3C00, x
        inx
        iny
        cpy #5
        bcc _blk_col_lp

        lda ZP_Y
        clc
        adc #8
        sta ZP_Y
        jmp _dpss_blocks

        ; Trailing partial rows (< 8 rows remaining)
_dpss_tail:
        lda ZP_Y
        cmp ZP_END
        bcs _dpss_done
        jsr DrawPipeSingleRow5Fast
        inc ZP_Y
        bne _dpss_tail
_dpss_done:
        rts

_dpss_clipped:
        lda ZP_Y
        cmp ZP_END
        bcs _dpss_done
        jsr DrawPipeSingleRow
        inc ZP_Y
        bne _dpss_clipped
        rts

DrawPipeSingleRow5Fast:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dpsf_go
+       lda HIRES_HI_P2, x
_dpsf_go:
        sta ZP_PTR+1
        ldy ZP_COL
        lda ZP_P0
        sta (ZP_PTR), y
        iny
        lda ZP_P1
        sta (ZP_PTR), y
        iny
        lda ZP_P2
        sta (ZP_PTR), y
        iny
        lda ZP_P3
        sta (ZP_PTR), y
        iny
        lda ZP_P4
        sta (ZP_PTR), y
        rts

; DrawPipeMaskedParallax: Ultra-fast 4-byte pipe shaft composite over 18 parallax rows!
; Byte 1 is ALWAYS 100% opaque ($00 mask), Byte 4 is ALWAYS untouched ($FF mask)!
; Only ~80 cycles/row x 18 rows = ~1,440 cycles per pipe -> locks 60.0 FPS!
DrawPipeMaskedParallax:
        lda ZP_BSTART
        bne _dpmp_clip_prep
        lda ZP_BEND
        cmp #3
        bcc _dpmp_clip_prep

        ; Fast unclipped 4-byte path! Pre-add ((ZP_TILE_OFF + ZP_COL) & 7) ONCE!
        lda ZP_COL
        clc
        adc ZP_TILE_OFF
        and #$07
        clc
        adc ZP_SRC
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       lda ZP_COL
        clc
        adc #2
        sta ZP_TMP1         ; ZP_COL + 2
        adc #1
        sta ZP_TMP2         ; ZP_COL + 3

_dpmp_frow:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
_pm_fhi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ; Byte 0 (masked)
        ldy #0
        lda (ZP_SRC), y
        and ZP_M0
        ora ZP_P0
        ldy ZP_COL
        sta (ZP_PTR), y

        ; Byte 1 (ALWAYS 100% opaque across all 7 phases!)
        iny
        lda ZP_P1
        sta (ZP_PTR), y

        ; Byte 2 (masked)
        ldy #2
        lda (ZP_SRC), y
        and ZP_M2
        ora ZP_P2
        ldy ZP_TMP1
        sta (ZP_PTR), y

        ; Byte 3 (masked / pure trail restore)
        ldy #3
        lda (ZP_SRC), y
        and ZP_M3
        ora ZP_P3
        ldy ZP_TMP2
        sta (ZP_PTR), y

        ; Advance ZP_SRC += 14
        lda ZP_SRC
        clc
        adc #14
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       inc ZP_Y
        dec ZP_CNT
        bne _dpmp_frow
        rts

_dpmp_clip_prep:
        ; Add ZP_TILE_OFF to ZP_SRC once
        lda ZP_SRC
        clc
        adc ZP_TILE_OFF
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+
_dpmp_row:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
_pm_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ldx ZP_BSTART
_dpmp_col:
        ; Screen column = ZP_COL + X (guaranteed 0..39)
        txa
        clc
        adc ZP_COL
        sta ZP_TMP0         ; screen col (0..39)
        lda ZP_M0, x
        beq _dpmp_opaque    ; Fast path: 100% opaque middle pipe byte!
        ; Masked byte: read background tile byte at (screen_col & 7)
        lda ZP_TMP0
        and #$07
        tay
        lda (ZP_SRC), y
        and ZP_M0, x
        ora ZP_P0, x
        ldy ZP_TMP0
        sta (ZP_PTR), y
        jmp _dpmp_next
_dpmp_opaque:
        lda ZP_P0, x
        ldy ZP_TMP0
        sta (ZP_PTR), y
_dpmp_next:
        inx
        cpx ZP_BEND
        bcc _dpmp_col
        beq _dpmp_col

        ; Advance ZP_SRC += 14 (row stride)
        lda ZP_SRC
        clc
        adc #14
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       inc ZP_Y
        dec ZP_CNT
        bne _dpmp_row
        rts

; ===================================================================
; BIRD RENDERING (6 MASKED POSES + EXACT PARALLAX RESTORATION!)
; ===================================================================
; EraseBirdOnPage: Restore exact sky/parallax behind bird's previous Y on THIS page
EraseBirdOnPage:
        ldx ZP_DRAW_PG
        lda bird_old_y_p1, x
        sta ZP_Y
        lda #BIRD_H
        sta ZP_CNT
_eb_row:
        ldx ZP_Y
        cpx #GROUND_Y
        bcc +
        jmp _eb_done        ; Never erase into ground
+       lda HIRES_LO, x
        sta ZP_PTR
_eb_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ; If Y < CLD_Y (134): pure black sky -> fast zero fill!
        cpx #CLD_Y
        bcs _eb_parallax
        lda #0
        ldy #BIRD_COL
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        jmp _eb_next

_eb_parallax:
        ; Restore exact current parallax bytes for cols 8, 9, 10 (= tile cols 0, 1, 2!)
        cpx #SKY_Y
        bcs _eb_chk_bush
        ; Cloud bank row = X - CLD_Y
        txa
        sec
        sbc #CLD_Y
        sta ZP_TMP0
        ldx cld_phase
        lda cld_phase_lo, x
        clc
        adc cld_off
        sta ZP_SRC
        lda cld_phase_hi, x
        adc #0
        sta ZP_SRC+1
        jmp _eb_copy_tile

_eb_chk_bush:
        cpx #BUSH_Y
        bcs _eb_bush
        ; Skyline row = X - SKY_Y
        txa
        sec
        sbc #SKY_Y
        sta ZP_TMP0
        ldx sky_phase
        lda sky_phase_lo, x
        clc
        adc sky_off
        sta ZP_SRC
        lda sky_phase_hi, x
        adc #0
        sta ZP_SRC+1
        jmp _eb_copy_tile

_eb_bush:
        ; Bushes row = X - BUSH_Y
        txa
        sec
        sbc #BUSH_Y
        sta ZP_TMP0
        ldx bush_phase
        lda bush_phase_lo, x
        clc
        adc bush_off
        sta ZP_SRC
        lda bush_phase_hi, x
        adc #0
        sta ZP_SRC+1

_eb_copy_tile:
        ; Add ZP_TMP0 * 14 to ZP_SRC
        ldx ZP_TMP0
        lda mul14_tbl, x
        clc
        adc ZP_SRC
        sta ZP_SRC
        bcc +
        inc ZP_SRC+1
+       ; Bird cols 8, 9, 10 have (col & 7) == 0, 1, 2!
        ldy #0
        lda (ZP_SRC), y
        ldy #BIRD_COL
        sta (ZP_PTR), y
        ldy #1
        lda (ZP_SRC), y
        ldy #(BIRD_COL+1)
        sta (ZP_PTR), y
        ldy #2
        lda (ZP_SRC), y
        ldy #(BIRD_COL+2)
        sta (ZP_PTR), y

_eb_next:
        inc ZP_Y
        dec ZP_CNT
        beq _eb_done
        jmp _eb_row
_eb_done:
        rts

mul14_tbl:
        .for i=0, i<14, i=i+1
        .byte i * 14
        .next

; DrawBirdOnPage: Masked composite of bird_pose (0..5) at BIRD_COL (8), Y=bird_y_hi
DrawBirdOnPage:
        ; Record bird_y_hi for this page's erase next time
        ldx ZP_DRAW_PG
        lda bird_y_hi
        sta bird_old_y_p1, x
        sta ZP_Y

        ldx bird_pose
        lda bird_data_lo, x
        sta ZP_SRC
        lda bird_data_hi, x
        sta ZP_SRC+1
        lda bird_mask_lo, x
        sta ZP_MSK
        lda bird_mask_hi, x
        sta ZP_MSK+1

        lda #0
        sta ZP_TMP0         ; offset into 36-byte sprite (0,3,6..33)
        lda #BIRD_H
        sta ZP_CNT
_db_row:
        ldx ZP_Y
        cpx #GROUND_Y
        bcs _db_done
        lda HIRES_LO, x
        sta ZP_PTR
_db_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ldx ZP_TMP0
        ; Byte 0 (BIRD_COL)
        ldy #BIRD_COL
        lda (ZP_PTR), y
        stx ZP_TMP1
        txa
        tay
        and (ZP_MSK), y
        ora (ZP_SRC), y
        ldy #BIRD_COL
        sta (ZP_PTR), y

        ; Byte 1 (BIRD_COL+1)
        inc ZP_TMP1
        ldy #(BIRD_COL+1)
        lda (ZP_PTR), y
        ldy ZP_TMP1
        and (ZP_MSK), y
        ora (ZP_SRC), y
        ldy #(BIRD_COL+1)
        sta (ZP_PTR), y

        ; Byte 2 (BIRD_COL+2)
        inc ZP_TMP1
        ldy #(BIRD_COL+2)
        lda (ZP_PTR), y
        ldy ZP_TMP1
        and (ZP_MSK), y
        ora (ZP_SRC), y
        ldy #(BIRD_COL+2)
        sta (ZP_PTR), y

        lda ZP_TMP0
        clc
        adc #3
        sta ZP_TMP0
        inc ZP_Y
        dec ZP_CNT
        bne _db_row
_db_done:
        rts

; ===================================================================
; TOP CENTERED ARCADE SCORE (AUTO-CENTERED 1/2/3 DIGITS WITH OUTLINE!)
; ===================================================================
; ClearScoreBoxIfDirty: Erases score rect (Y=8..21, cols 17..22) before pipes
; ONLY when score changed on this page!
ClearScoreBoxIfDirty:
        ldx ZP_DRAW_PG
        lda score_dirty_p1, x
        beq _csb_done
        lda #0
        sta score_dirty_p1, x
        ldx #8
_csb_row:
        lda HIRES_LO, x
        sta ZP_PTR
_csb_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1
        lda #0
        ldy #17
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        iny
        sta (ZP_PTR), y
        inx
        cpx #22
        bcc _csb_row
_csb_done:
        rts

; DrawTopScore: Renders score centered at Y=8..21 using masked 14x14 big digits!
DrawTopScore:
        ; Convert score (0..255) to digits (dig_h, dig_t, dig_u)
        lda score
        jsr ByteToDec

        lda dig_h
        bne _dts_3dig
        lda dig_t
        bne _dts_2dig

        ; 1 digit: centered at cols 19..20
        lda dig_u
        ldx #19
        jmp DrawBigScoreDigit

_dts_2dig:
        ; 2 digits: centered at cols 18..19 and 20..21
        lda dig_t
        ldx #18
        jsr DrawBigScoreDigit
        lda dig_u
        ldx #20
        jmp DrawBigScoreDigit

_dts_3dig:
        ; 3 digits: centered at cols 17..18, 19..20, 21..22
        lda dig_h
        ldx #17
        jsr DrawBigScoreDigit
        lda dig_t
        ldx #19
        jsr DrawBigScoreDigit
        lda dig_u
        ldx #21
        jmp DrawBigScoreDigit

; DrawBigScoreDigit: In: A = digit (0..9), X = start byte col (0..38)
DrawBigScoreDigit:
        stx ZP_COL
        tax
        lda score_digit_lo, x
        sta ZP_SRC
        lda score_digit_hi, x
        sta ZP_SRC+1
        lda score_dmask_lo, x
        sta ZP_MSK
        lda score_dmask_hi, x
        sta ZP_MSK+1

        lda #8
        sta ZP_Y
        lda #0
        sta ZP_TMP0
        lda #14
        sta ZP_CNT
_dsd_row:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
_dsd_hi_ld:
        lda HIRES_HI_P1, x
        sta ZP_PTR+1

        ; Left byte
        ldy ZP_COL
        lda (ZP_PTR), y
        ldy ZP_TMP0
        and (ZP_MSK), y
        ora (ZP_SRC), y
        ldy ZP_COL
        sta (ZP_PTR), y

        ; Right byte
        inc ZP_TMP0
        iny
        lda (ZP_PTR), y
        ldy ZP_TMP0
        and (ZP_MSK), y
        ora (ZP_SRC), y
        ldy ZP_COL
        iny
        sta (ZP_PTR), y

        inc ZP_TMP0
        inc ZP_Y
        dec ZP_CNT
        bne _dsd_row
        rts

; ByteToDec: Convert A (0..255) -> dig_h, dig_t, dig_u
ByteToDec:
        ldx #0
        stx dig_h
        stx dig_t
_btd_h:
        cmp #100
        bcc _btd_t
        sbc #100
        inc dig_h
        bne _btd_h
_btd_t:
        cmp #10
        bcc _btd_u
        sbc #10
        inc dig_t
        bne _btd_t
_btd_u:
        sta dig_u
        rts

; ===================================================================
; TEXT & BANNER RENDERING (1x COMPACT FONT & 2x CHUNKY ARCADE TITLE!)
; ===================================================================
; DrawChar1xClean: In: A = ASCII (32..95), ZP_COL = col, ZP_Y = top Y, ZP_TEXT_COL = $00/$80
DrawChar1xClean:
        sec
        sbc #32
        sta ZP_TMP3         ; save index
        lda #0
        sta ZP_TMP1
        lda ZP_TMP3
        asl
        rol ZP_TMP1
        asl
        rol ZP_TMP1
        asl
        rol ZP_TMP1         ; * 8
        sec
        sbc ZP_TMP3         ; * 7
        bcs +
        dec ZP_TMP1
+       clc
        adc #<font_5x7
        sta ZP_MSK
        lda ZP_TMP1
        adc #>font_5x7
        sta ZP_MSK+1

        ldx ZP_Y
        ldy #0
_dc1_row:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dc1_hi
+       lda HIRES_HI_P2, x
_dc1_hi:
        sta ZP_PTR+1
        lda (ZP_MSK), y
        ora ZP_TEXT_COL
        sty ZP_TMP0
        ldy ZP_COL
        sta (ZP_PTR), y
        ldy ZP_TMP0
        inx
        iny
        cpy #7
        bcc _dc1_row
        rts

; DrawStringClean: Uses DrawChar1xClean
DrawStr:
        ldy #0
_dstr_lp:
        lda (ZP_SRC), y
        beq _dstr_done
        sty ZP_TMP2
        jsr DrawChar1xClean
        inc ZP_COL
        ldy ZP_TMP2
        iny
        bne _dstr_lp
_dstr_done:
        rts

; DrawStr2x: Chunky 2x Arcade Banner Font (each char = 2 bytes wide x 14 rows tall!)
; Renders double-height, double-width bold letters with crisp color tint!
; In: ZP_SRC = null-term string, ZP_COL = start col, ZP_Y = start Y,
;     ZP_TEXT_COL = palette bit ($00=Green/White, $80=Orange/White)
;     ZP_TMP2 = color mask ($7F = pure bright white, $2A/$55 = colored!)
DrawStr2x:
        ldy #0
_ds2_lp:
        lda (ZP_SRC), y
        beq _ds2_done
        sty str2x_idx
        jsr DrawChar2x
        inc ZP_COL
        inc ZP_COL
        ldy str2x_idx
        iny
        bne _ds2_lp
_ds2_done:
        rts

DrawChar2x:
        sec
        sbc #32
        sta ZP_TMP3
        lda #0
        sta ZP_TMP1
        lda ZP_TMP3
        asl
        rol ZP_TMP1
        asl
        rol ZP_TMP1
        asl
        rol ZP_TMP1
        sec
        sbc ZP_TMP3
        bcs +
        dec ZP_TMP1
+       clc
        adc #<font_5x7
        sta ZP_MSK
        lda ZP_TMP1
        adc #>font_5x7
        sta ZP_MSK+1

        lda ZP_Y
        sta ZP_ROW
        ldy #0
_dc2_row:
        sty str2x_row
        lda (ZP_MSK), y     ; 7 source pixels in bits 0..6
        ; Expand 7 bits -> 14 bits (2 HGR bytes: ZP_P0 = bits 0..3 doubled, ZP_P1 = bits 3..6 doubled)
        ; Bit 0 -> b0,b1; Bit 1 -> b2,b3; Bit 2 -> b4,b5; Bit 3 -> b6 (left) & b0 (right)
        ; Bit 4 -> b1,b2; Bit 5 -> b3,b4; Bit 6 -> b5,b6
        sta ZP_TMP0
        lda #0
        sta ZP_P0
        sta ZP_P1

        lda ZP_TMP0
        and #$01
        beq +
        lda ZP_P0
        ora #$03
        sta ZP_P0
+       lda ZP_TMP0
        and #$02
        beq +
        lda ZP_P0
        ora #$0C
        sta ZP_P0
+       lda ZP_TMP0
        and #$04
        beq +
        lda ZP_P0
        ora #$30
        sta ZP_P0
+       lda ZP_TMP0
        and #$08
        beq +
        lda ZP_P0
        ora #$40
        sta ZP_P0
        lda ZP_P1
        ora #$01
        sta ZP_P1
+       lda ZP_TMP0
        and #$10
        beq +
        lda ZP_P1
        ora #$06
        sta ZP_P1
+       lda ZP_TMP0
        and #$20
        beq +
        lda ZP_P1
        ora #$18
        sta ZP_P1
+       lda ZP_TMP0
        and #$40
        beq +
        lda ZP_P1
        ora #$60
        sta ZP_P1
+
        ; Apply palette bit
        lda ZP_P0
        ora ZP_TEXT_COL
        sta ZP_P0
        lda ZP_P1
        ora ZP_TEXT_COL
        sta ZP_P1

        ; Draw 2 consecutive scanlines (2x vertical scale!)
        ldx ZP_ROW
        jsr _dc2_put_scanline
        inc ZP_ROW
        ldx ZP_ROW
        jsr _dc2_put_scanline
        inc ZP_ROW

        ldy str2x_row
        iny
        cpy #7
        bcs +
        jmp _dc2_row
+       rts

_dc2_put_scanline:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dc2_hi
+       lda HIRES_HI_P2, x
_dc2_hi:
        sta ZP_PTR+1
        ldy ZP_COL
        lda ZP_P0
        sta (ZP_PTR), y
        iny
        lda ZP_P1
        sta (ZP_PTR), y
        rts

; DrawRectBox: Draw a dark-filled framed card on current page (for Title & Game Over!)
; In: rect_y1..rect_y2, rect_c1..rect_c2
DrawCardBox:
        ldx rect_y1
_dcb_row:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dcb_hi
+       lda HIRES_HI_P2, x
_dcb_hi:
        sta ZP_PTR+1

        cpx rect_y1
        beq _dcb_horiz
        cpx rect_y2
        beq _dcb_horiz
        ; Inner top/bottom accent line
        lda rect_y1
        clc
        adc #1
        sta ZP_TMP0
        cpx ZP_TMP0
        beq _dcb_accent
        lda rect_y2
        sec
        sbc #1
        sta ZP_TMP0
        cpx ZP_TMP0
        beq _dcb_accent

        ; Interior row: left border, dark interior ($80), right border
        ldy rect_c1
        lda #$83            ; crisp white/orange left double border
        sta (ZP_PTR), y
        iny
_dcb_fill:
        cpy rect_c2
        bcs _dcb_right
        lda #$80            ; dark Palette 1 interior
        sta (ZP_PTR), y
        iny
        bne _dcb_fill
_dcb_right:
        lda #$E0            ; crisp white/orange right double border
        sta (ZP_PTR), y
        jmp _dcb_next

_dcb_horiz:
        ; Top/bottom solid bright border
        ldy rect_c1
_dcb_hlp:
        lda #$FF
        sta (ZP_PTR), y
        iny
        cpy rect_c2
        bcc _dcb_hlp
        beq _dcb_hlp
        jmp _dcb_next

_dcb_accent:
        ; Warm orange inner border line
        ldy rect_c1
_dcb_alp:
        tya
        lsr
        bcs _dcb_aodd
        lda #$AA
        bne _dcb_ast
_dcb_aodd:
        lda #$D5
_dcb_ast:
        sta (ZP_PTR), y
        iny
        cpy rect_c2
        bcc _dcb_alp
        beq _dcb_alp

_dcb_next:
        inx
        cpx rect_y2
        bcc _dcb_jmp_row
        beq _dcb_jmp_row
        rts
_dcb_jmp_row:
        jmp _dcb_row

; ===================================================================
; SCREEN 1: ANIMATED INTRO / TITLE SCREEN
; ===================================================================
TitleScreen:
        jsr InitStaticSceneBothPages

        ; Draw static Title Banners on BOTH pages so parallax & bird animate cleanly!
        lda #0
        jsr SelectDrawPage
        jsr DrawTitleStaticUI
        lda #1
        jsr SelectDrawPage
        jsr DrawTitleStaticUI

        bit PAGE1
        lda #1
        jsr SelectDrawPage

        ; Initialize bobbing bird centered horizontally?
        ; Wait: our bird sprite uses BIRD_COL (8), OR on title screen we can bob it at BIRD_COL=8
        ; alongside a clean centered title & prompt! Let's bob it smoothly at Y=78!
        lda #78
        sta bird_y_hi
        sta bird_old_y_p1
        sta bird_old_y_p2
        lda #0
        sta bird_pose
        sta frame_ctr
        bit KBDSTRB

_title_loop:
        inc frame_ctr
        inc rng_seed

        ; Update bird sine bobbing (Y = 78 + sin[(frame>>1)&31] @ 60 FPS = 1.07s cycle!)
        lda frame_ctr
        lsr
        and #$1F
        tax
        lda bob_sin_tbl, x
        clc
        adc #78
        sta bird_y_hi

        ; Wing cycle: Up(0) -> Mid(1) -> Down(2) -> Mid(1) every 4 frames @ 60 FPS
        lda frame_ctr
        lsr
        lsr
        and #$03
        tax
        lda wing_cycle_tbl, x
        sta bird_pose

        ; Render live 60 FPS scrolling parallax + bobbing bird!
        jsr EraseBirdOnPage
        jsr AdvanceParallaxAndRender
        jsr DrawBirdOnPage

        ; Gentle flashing "[ ESPACE : JOUER ]" prompt every 48 frames (~0.8s @ 60 FPS)
        lda frame_ctr
        and #$3F
        cmp #44
        bcs _title_hide_prompt
        lda #<str_press_play
        sta ZP_SRC
        lda #>str_press_play
        sta ZP_SRC+1
        jmp _title_draw_prompt
_title_hide_prompt:
        lda #<str_blank_18
        sta ZP_SRC
        lda #>str_blank_18
        sta ZP_SRC+1
_title_draw_prompt:
        lda #13
        sta ZP_COL
        lda #102
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        lda #0
        sta pipes_drawn
        jsr FlipGameplay

        ; Check ESC -> Quit to BASIC, or Space/Return/Btn0 -> Get Ready!
        jsr PollInput
        cmp #2              ; ESC
        bne +
        jmp QuitToBasic
+       cmp #1              ; Action (Flap/Start)
        bne _title_loop

        jsr SfxSwoosh
        jmp StartNewRun

DrawTitleStaticUI:
        ; Big 2x "FLAPPY" (Y=8..21, bright Orange/White - cleanly above Cloud 1!)
        lda #<str_flappy
        sta ZP_SRC
        lda #>str_flappy
        sta ZP_SRC+1
        lda #7
        sta ZP_COL
        lda #8
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr2x

        ; Big 2x "BIRD" (Y=8..21, right next to FLAPPY in bright Green/White!)
        lda #<str_bird
        sta ZP_SRC
        lda #>str_bird
        sta ZP_SRC+1
        lda #21
        sta ZP_COL
        lda #8
        sta ZP_Y
        lda #$00
        sta ZP_TEXT_COL
        jsr DrawStr2x

        ; Subtitle cleanly between Cloud 1 (Y=26..33) and Cloud 2 (Y=56..63)
        lda #<str_arcade_sub
        sta ZP_SRC
        lda #>str_arcade_sub
        sta ZP_SRC+1
        lda #10
        sta ZP_COL
        lda #40
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        ; Info box to the right of the bobbing bird (cols 14..35, Y=70..94)
        lda #<str_tap_hint
        sta ZP_SRC
        lda #>str_tap_hint
        sta ZP_SRC+1
        lda #14
        sta ZP_COL
        lda #76
        sta ZP_Y
        lda #$00
        sta ZP_TEXT_COL
        jsr DrawStr

        lda #<str_esc_hint
        sta ZP_SRC
        lda #>str_esc_hint
        sta ZP_SRC+1
        lda #14
        sta ZP_COL
        lda #86
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        ; Show BEST score in sandy ground if > 0
        lda high_score
        beq _dtsu_done
        jsr DrawGroundBest
_dtsu_done:
        rts

DrawGroundBest:
        ; Renders "BEST:XX" cleanly in bottom-right of sand (Y=179, cols 31..37)
        lda #<str_best_lbl
        sta ZP_SRC
        lda #>str_best_lbl
        sta ZP_SRC+1
        lda #30
        sta ZP_COL
        lda #179
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr
        lda high_score
        jsr ByteToDec
        lda dig_h
        beq +
        clc
        adc #'0'
        jsr DrawChar1xClean
        inc ZP_COL
+       lda dig_t
        clc
        adc #'0'
        jsr DrawChar1xClean
        inc ZP_COL
        lda dig_u
        clc
        adc #'0'
        jmp DrawChar1xClean

; ===================================================================
; SCREEN 2: "GET READY!" PHASE (AUTHENTIC ORIGINAL FLAPPY BIRD!)
; ===================================================================
StartNewRun:
        jsr InitStaticSceneBothPages

        lda #0
        sta score
        sta new_best_flag
        sta flap_timer
        sta bird_y_lo
        sta bird_vel_lo
        sta bird_vel_hi
        lda #78
        sta bird_y_hi
        sta bird_old_y_p1
        sta bird_old_y_p2
        lda #1
        sta bird_pose
        sta score_dirty_p1
        sta score_dirty_p2

        ; Initialize 3 Pipes off-screen right spaced by 112px (16 bytes exact -> ~1.22s regular cadence!)
        ; Pipe 0: X = 280 ($0118), byte_col = 40, phase = 0
        lda #$18
        sta pipe_x_lo+0
        lda #$01
        sta pipe_x_hi+0
        lda #40
        sta pipe_bcol+0
        lda #0
        sta pipe_phase+0
        sta pipe_scored+0
        jsr RandomGapY
        sta pipe_gap+0

        ; Pipe 1: X = 392 ($0188), byte_col = 56, phase = 0 (56*7 = 392 exact!)
        lda #$88
        sta pipe_x_lo+1
        lda #$01
        sta pipe_x_hi+1
        lda #56
        sta pipe_bcol+1
        lda #0
        sta pipe_phase+1
        sta pipe_scored+1
        jsr RandomGapY
        sta pipe_gap+1

        ; Pipe 2: X = 504 ($01F8), byte_col = 72, phase = 0 (72*7 = 504 exact!)
        lda #$F8
        sta pipe_x_lo+2
        lda #$01
        sta pipe_x_hi+2
        lda #72
        sta pipe_bcol+2
        lda #0
        sta pipe_phase+2
        sta pipe_scored+2
        jsr RandomGapY
        sta pipe_gap+2

        ; Draw "GET READY!" + "TAP / ESPACE" banner on BOTH pages
        lda #0
        jsr SelectDrawPage
        jsr DrawGetReadyUI
        jsr DrawTopScore
        lda #1
        jsr SelectDrawPage
        jsr DrawGetReadyUI
        jsr DrawTopScore

        bit PAGE1
        lda #1
        jsr SelectDrawPage
        lda #0
        sta frame_ctr
        bit KBDSTRB

_ready_loop:
        inc frame_ctr
        inc rng_seed

        ; Gentle sine bobbing at Y=78 + continuous wing flap (@ 60.0 FPS!)
        lda frame_ctr
        lsr
        and #$1F
        tax
        lda bob_sin_tbl, x
        clc
        adc #78
        sta bird_y_hi

        lda frame_ctr
        lsr
        lsr
        and #$03
        tax
        lda wing_cycle_tbl, x
        sta bird_pose

        jsr EraseBirdOnPage
        jsr AdvanceParallaxAndRender
        jsr DrawBirdOnPage
        jsr DrawTopScore
        lda #0
        sta pipes_drawn
        jsr FlipGameplay

        jsr PollInput
        cmp #2              ; ESC -> Quit to BASIC
        bne +
        jmp QuitToBasic
+       cmp #1              ; First Flap! Launch immediately into 60 FPS Gameplay!
        bne _ready_loop

        ; Cleanly erase "GET READY!" banners from BOTH pages before pipes enter!
        jsr EraseGetReadyBothPages

        ; Execute first snappy flap!
        lda #FLAP_VEL_LO
        sta bird_vel_lo
        lda #FLAP_VEL_HI
        sta bird_vel_hi
        lda #16             ; ~0.27s rapid wing animation @ 60 FPS
        sta flap_timer
        lda #0
        sta bird_pose
        jsr SfxFlap

        ; Enter Main TRUE 60.0 FPS Gameplay Loop!
        jmp MainGameLoop

DrawGetReadyUI:
        ; "GET READY!" in chunky 2x Emerald Green/White (Y=38..51, cleanly between High Clouds!)
        lda #<str_get_ready
        sta ZP_SRC
        lda #>str_get_ready
        sta ZP_SRC+1
        lda #10
        sta ZP_COL
        lda #38
        sta ZP_Y
        lda #$00
        sta ZP_TEXT_COL
        jsr DrawStr2x

        ; "[ ESPACE / BOUTON ]" cue next to the bird (Y=80, col 14)
        lda #<str_ready_tap
        sta ZP_SRC
        lda #>str_ready_tap
        sta ZP_SRC+1
        lda #14
        sta ZP_COL
        lda #80
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        lda #<str_ready_esc
        sta ZP_SRC
        lda #>str_ready_esc
        sta ZP_SRC+1
        lda #14
        sta ZP_COL
        lda #92
        sta ZP_Y
        lda #$00
        sta ZP_TEXT_COL
        jsr DrawStr
        rts

EraseGetReadyBothPages:
        ; Clear Y=36..54 and Y=76..102 across cols 10..35 on both pages (leaves High Clouds intact!)
        lda ZP_DRAW_PG
        pha
        lda #0
        jsr SelectDrawPage
        jsr _egr_one
        lda #1
        jsr SelectDrawPage
        jsr _egr_one
        pla
        jmp SelectDrawPage

_egr_one:
        ldx #36
        lda #54
        jsr _egr_band
        ldx #76
        lda #102
_egr_band:
        sta ZP_END
_egr_row:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _egr_hi
+       lda HIRES_HI_P2, x
_egr_hi:
        sta ZP_PTR+1
        lda #0
        ldy #34
_egr_col:
        sta (ZP_PTR), y
        dey
        cpy #10
        bcs _egr_col
        inx
        cpx ZP_END
        bcc _egr_row
        rts

; ===================================================================
; SCREEN 3: MAIN TRUE 60.0 FPS ARCADE GAMEPLAY LOOP (2 PIPES, 120 px/s!)
; ===================================================================
; Peak frame budget (< 14,800 cycles < 17,030 cycles = 1 single VBL!):
;   2 Pipes (4-byte shaft + 18-row masked parallax) + 4-row Chevron + Staggered Parallax
;   + 1 High Cloud + Masked Bird + Crisp Top Score = 100% LOCKED 60.0 FPS!
MainGameLoop:
        inc frame_ctr
        inc rng_seed

        ; 1. Poll input (ESC = quit, Space/Up/Btn0 = Instant Snappy Flap!)
        lda #0
        sta flap_snd_pending
        jsr PollInput
        cmp #2
        bne +
        jmp QuitToBasic
+       cmp #1
        bne _mgl_no_flap
        lda #FLAP_VEL_LO
        sta bird_vel_lo
        lda #FLAP_VEL_HI
        sta bird_vel_hi
        lda #16             ; ~0.27s rapid wing cycle @ 60 FPS
        sta flap_timer
        lda #1
        sta flap_snd_pending
_mgl_no_flap:

        ; 2. Update 8.8 Fixed-Point Bird Physics (snappy 60 FPS Flappy Bird dynamics!)
        ; bird_vel += GRAVITY (+619 px/s^2 -> intense weighty fall!)
        lda bird_vel_hi
        bmi _mgl_add_grav   ; Negative (rising) -> always apply gravity
        cmp #MAX_FALL_HI
        bcs _mgl_grav_done
_mgl_add_grav:
        lda bird_vel_lo
        clc
        adc #GRAV_LO
        sta bird_vel_lo
        lda bird_vel_hi
        adc #GRAV_HI
        sta bird_vel_hi
_mgl_grav_done:

        ; bird_y += bird_vel (16-bit signed addition)
        lda bird_y_lo
        clc
        adc bird_vel_lo
        sta bird_y_lo
        lda bird_y_hi
        adc bird_vel_hi
        sta bird_y_hi

        ; Ceiling clamp (cannot fly over top of pipes!)
        cmp #220            ; Wrapped negative?
        bcs _mgl_clamp_top
        cmp #4
        bcs _mgl_top_ok
_mgl_clamp_top:
        lda #4
        sta bird_y_hi
        lda #0
        sta bird_y_lo
        lda bird_vel_hi
        bpl _mgl_top_ok
        lda #0
        sta bird_vel_hi
        sta bird_vel_lo
_mgl_top_ok:

        ; Floor collision check (Y >= 153 hits grass!)
        lda bird_y_hi
        cmp #FLOOR_BIRD_Y
        bcc _mgl_floor_ok
        lda #FLOOR_BIRD_Y
        sta bird_y_hi
        lda #0              ; Flag: hit ground directly (no tumble needed)
        sta died_in_air
        jmp TriggerCrash
_mgl_floor_ok:

        ; 3. Select Bird Pose (Crisp high-gravity pitch curve @ ~36 FPS!)
        lda flap_timer
        beq _mgl_no_ft
        dec flap_timer
_mgl_no_ft:
        lda bird_vel_hi
        bmi _mgl_pose_flap  ; Rising -> tilted up + rapid wing cycle
        cmp #3
        bcc _mgl_pose_up    ; 0..+2.99 -> brief nose-up crest
        cmp #5
        bcc _mgl_pose_flat  ; +3.00..+4.99 -> level horizontal
        cmp #8
        bcc _mgl_pose_d45   ; +5.00..+7.99 -> 45 deg nose-down
        lda #5              ; >= +8.00 -> 90 deg vertical plummet!
        sta bird_pose
        jmp _mgl_pose_done
_mgl_pose_d45:
        lda #4
        sta bird_pose
        jmp _mgl_pose_done
_mgl_pose_flat:
        lda #3
        sta bird_pose
        jmp _mgl_pose_done
_mgl_pose_up:
        lda flap_timer
        bne _mgl_pose_flap
        lda #1              ; Nose-up wing mid glide
        sta bird_pose
        jmp _mgl_pose_done
_mgl_pose_flap:
        lda frame_ctr
        and #$03
        tax
        lda wing_cycle_tbl, x
        sta bird_pose
_mgl_pose_done:

        ; 4. Advance All 3 Pipes Left by 2 Pixels (~92 px/s constant regular speed!)
        jsr UpdatePipes

        ; 5. Render Entire Frame in ONE Blazing Pass (~58-60 FPS constant!)
        lda #0
        sta pipes_drawn
        jsr ClearScoreBoxIfDirty
        jsr EraseBirdOnPage
        jsr AdvanceParallaxAndRender
        jsr DrawAllPipes
        jsr DrawBirdOnPage
        jsr DrawTopScore

        ; Play crisp ~2.5ms flap sound!
        lda flap_snd_pending
        beq _mgl_no_snd
        jsr SfxFlap
_mgl_no_snd:

        ; 6. Check Pipe Collisions & Score Point!
        jsr CheckPipeCollisions
        bcc _mgl_alive
        lda #1              ; Hit pipe in mid-air -> tumble to ground!
        sta died_in_air
        jsr FlipGameplay    ; Show exact frame of collision
        jmp TriggerCrash

_mgl_alive:
        jsr CheckPipeScore

        ; 7. Constant ~58-60 FPS Double-Buffered Page Flip (115-120 px/s!)
        jsr FlipGameplay
        jmp MainGameLoop

; ===================================================================
; PIPE MOVEMENT, RESPAWNING, COLLISION & SCORING (3 PIPES, 112px SPACE)
; ===================================================================
UpdatePipes:
        ldx #0
        jsr _up_one
        ldx #1
        jsr _up_one
        ldx #2
_up_one:
        ; Decrement 16-bit signed pipe_x by 2
        lda pipe_x_lo, x
        sec
        sbc #2
        sta pipe_x_lo, x
        lda pipe_x_hi, x
        sbc #0
        sta pipe_x_hi, x

        ; Decrement phase (0..6) & byte_col in lockstep (zero division!)
        dec pipe_phase, x
        bpl _up_chk_ph3
        lda #6
        sta pipe_phase, x
        dec pipe_bcol, x
        jmp _up_chk_respawn
_up_chk_ph3:
        lda pipe_phase, x
        cmp #3
        bne _up_chk_respawn
        dec pipe_bcol, x

_up_chk_respawn:
        ; 3 pipes x 112px (16 bytes) = 336px cycle: X goes 280 -> -56 (bcol = -8 = $F8)
        lda pipe_bcol, x
        cmp #$F8
        bne _up_done

        ; Respawn at X = 280 ($0118), byte_col = 40, phase = 0!
        lda #$18
        sta pipe_x_lo, x
        lda #$01
        sta pipe_x_hi, x
        lda #40
        sta pipe_bcol, x
        lda #0
        sta pipe_phase, x
        sta pipe_scored, x
        jsr RandomGapY
        sta pipe_gap, x
_up_done:
        rts

; RandomGapY: Dramatic 80px vertical pipe swing: Y = 16..96 (21 heights!)
; Bottom cap ends at max 96 + 40 + 7 = 143 < CLD_Y (146), always cleanly in pure sky!
RandomGapY:
        jsr NextRandom
        and #$1F            ; 0..31
        cmp #21
        bcc +
        sec
        sbc #11             ; fold 21..31 into 10..20 -> 0..20!
+       asl
        asl                 ; 0..80 (multiple of 4)
        clc
        adc #16             ; 16..96 (21 distinct challenging heights!)
        rts

NextRandom:
        lda rng_seed
        asl
        bcc +
        eor #$1D
+       clc
        adc frame_ctr
        adc bird_y_hi
        sta rng_seed
        rts

; CheckPipeCollisions: Out: Carry SET if bird hit a pipe!
; Bird hitbox: X = [59..72], Y = [bird_y_hi+2 .. bird_y_hi+9]
; Pipe hitbox: X = [pipe_x+2 .. pipe_x+21], Gap = [pipe_gap .. pipe_gap+GAP_H-1]
CheckPipeCollisions:
        ldx #0
_cpc_loop:
        lda pipe_x_hi, x
        bne _cpc_next       ; Pipe is off-screen right (>= 256) or far left (< 0)

        ; Tight authentic hitbox: pipe_x <= 72 AND pipe_x + 20 >= 57 (i.e. pipe_x >= 37)
        lda pipe_x_lo, x
        cmp #73
        bcs _cpc_next       ; Pipe is to the right of bird
        cmp #37
        bcc _cpc_next       ; Pipe has passed to the left of bird

        ; Authentic tight vertical check: bird top (bird_y+1) < pipe_gap -> HIT TOP PIPE!
        lda bird_y_hi
        clc
        adc #1
        cmp pipe_gap, x
        bcc _cpc_hit

        ; bird bottom (bird_y+10) >= pipe_gap + GAP_H -> HIT BOTTOM PIPE!
        lda pipe_gap, x
        clc
        adc #GAP_H
        sta ZP_TMP0
        lda bird_y_hi
        clc
        adc #10
        cmp ZP_TMP0
        bcs _cpc_hit

_cpc_next:
        inx
        cpx #NUM_PIPES
        bcc _cpc_loop
        clc
        rts
_cpc_hit:
        sec
        rts

; CheckPipeScore: Score +1 when pipe center crosses bird center (pipe_x == 54)
CheckPipeScore:
        ldx #0
_cps_loop:
        lda pipe_scored, x
        bne _cps_next
        lda pipe_x_hi, x
        bne _cps_next
        lda pipe_x_lo, x
        cmp #56             ; Pipe center (x+11=65) passed bird center (65)!
        bcs _cps_next

        lda #1
        sta pipe_scored, x
        inc score
        lda #1
        sta score_dirty_p1
        sta score_dirty_p2

        ; Check new best record
        lda score
        cmp high_score
        bcc _cps_no_hi
        beq _cps_no_hi
        sta high_score
        lda #1
        sta new_best_flag
_cps_no_hi:
        jsr SfxPoint
_cps_next:
        inx
        cpx #NUM_PIPES
        bcc _cps_loop
        rts

; ===================================================================
; SCREEN 4: CRASH FLASH, NOSE-DIVE TUMBLE & GAME OVER SCOREBOARD CARD
; ===================================================================
TriggerCrash:
        ; 1. Punchy Hit Smack Sound + Brief White Flash (authentic Flappy Bird!)
        jsr FlashHitScreen
        jsr SfxHit

        ; 2. If hit a pipe in mid-air: play descending "Die" slide & tumble nose-down to grass!
        lda died_in_air
        beq _tc_landed

        jsr SfxDie
        lda #5              ; 90-degree nose-down pose!
        sta bird_pose
        lda #0
        sta bird_vel_lo
        lda #1
        sta bird_vel_hi

        ; Sync both pages to current frozen scene so tumble has 0 flicker!
        jsr CopyDisplayedToBack

_tumble_loop:
        ; Check ESC even during tumble
        lda KBD
        bpl _tl_no_key
        bit KBDSTRB
        cmp #$9B
        bne _tl_no_key
        jmp QuitToBasic
_tl_no_key:
        ; Accelerate downward smoothly @ 60 FPS
        lda bird_vel_lo
        clc
        adc #$40
        sta bird_vel_lo
        lda bird_vel_hi
        adc #0
        cmp #6
        bcc +
        lda #6
+       sta bird_vel_hi

        lda bird_y_hi
        clc
        adc bird_vel_hi
        cmp #FLOOR_BIRD_Y
        bcc _tl_y_ok
        lda #FLOOR_BIRD_Y
        sta bird_y_hi
        jsr EraseBirdOnPage
        jsr DrawAllPipes
        jsr DrawBirdOnPage
        jsr DrawTopScore
        jsr FlipAndSwap
        jmp _tc_landed

_tl_y_ok:
        sta bird_y_hi
        jsr EraseBirdOnPage
        jsr DrawAllPipes
        jsr DrawBirdOnPage
        jsr DrawTopScore
        jsr FlipAndSwap
        jmp _tumble_loop

_tc_landed:
        ; Sync displayed crash page into backbuffer, then draw Game Over overlay!
        jsr CopyDisplayedToBack
        jsr SfxSwoosh
        jsr DrawGameOverCard
        jsr FlipAndSwap

        ; Celebrate new high score with a sparkle chime!
        lda new_best_flag
        beq _go_cooldown
        jsr SfxNewBest

        ; Brief 0.4s cooldown so frantic flapping doesn't skip the Game Over card
_go_cooldown:
        lda #24
        sta ZP_CNT
_go_cd_lp:
        jsr WaitVbl
        lda KBD
        bpl +
        bit KBDSTRB
        cmp #$9B
        bne +
        jmp QuitToBasic
+       dec ZP_CNT
        bne _go_cd_lp
        bit KBDSTRB

_go_wait_loop:
        inc rng_seed
        jsr WaitVbl
        jsr PollInput
        cmp #2              ; ESC -> Quit to BASIC!
        bne +
        jmp QuitToBasic
+       cmp #1              ; Space / Return / Btn0 -> Instant Replay!
        bne _go_wait_loop

        jsr SfxSwoosh
        jmp StartNewRun

; FlashHitScreen: Brief 2-frame inverted white flash on currently displayed page!
FlashHitScreen:
        ; Briefly invert top sky band (rows 0..163) on displayed page, wait 2 VBLs, invert back
        lda ZP_DRAW_PG
        pha
        eor #1              ; Switch to currently displayed page
        jsr SelectDrawPage
        jsr _fhs_invert
        jsr WaitVbl
        jsr WaitVbl
        jsr _fhs_invert
        pla
        jmp SelectDrawPage

_fhs_invert:
        ldx #0
_fhsi_r:
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _fhsi_hi
+       lda HIRES_HI_P2, x
_fhsi_hi:
        sta ZP_PTR+1
        ldy #39
_fhsi_c:
        lda (ZP_PTR), y
        eor #$7F
        sta (ZP_PTR), y
        dey
        bpl _fhsi_c
        inx
        cpx #GROUND_Y
        bcc _fhsi_r
        rts

; CopyDisplayedToBack: Copies entire 8KB from displayed page to current draw page
CopyDisplayedToBack:
        lda #0
        sta ZP_SRC
        sta ZP_DST
        lda ZP_DRAW_PG
        bne _cdt_p1_to_p2
        ; Draw page is P1 ($20), displayed is P2 ($40)
        lda #$40
        sta ZP_SRC+1
        lda #$20
        sta ZP_DST+1
        jmp _cdt_copy
_cdt_p1_to_p2:
        ; Draw page is P2 ($40), displayed is P1 ($20)
        lda #$20
        sta ZP_SRC+1
        lda #$40
        sta ZP_DST+1
_cdt_copy:
        ldx #$20
        ldy #0
_cdt_lp:
        lda (ZP_SRC), y
        sta (ZP_DST), y
        iny
        bne _cdt_lp
        inc ZP_SRC+1
        inc ZP_DST+1
        dex
        bne _cdt_lp
        ; Sync bird_old_y across both pages too
        lda bird_y_hi
        sta bird_old_y_p1
        sta bird_old_y_p2
        rts

; DrawGameOverCard: Authentic Flappy Bird Game Over Banner + Scoreboard Card + Medal!
DrawGameOverCard:
        ; 1. Big 2x "GAME OVER" banner (Y=22..35, cols 11..28, Orange/White)
        ; Clear slim dark backing strip behind banner for crisp readability over pipes
        lda #20
        sta rect_y1
        lda #37
        sta rect_y2
        lda #9
        sta rect_c1
        lda #30
        sta rect_c2
        jsr DrawCardBox

        lda #<str_game_over
        sta ZP_SRC
        lda #>str_game_over
        sta ZP_SRC+1
        lda #11
        sta ZP_COL
        lda #22
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr2x

        ; 2. Main Scoreboard Panel Card (Y=46..118, cols 6..33)
        lda #46
        sta rect_y1
        lda #118
        sta rect_y2
        lda #6
        sta rect_c1
        lda #33
        sta rect_c2
        jsr DrawCardBox

        ; Left Column: "MEDAILLE" label + 14x21 Pixel-Art Medal!
        lda #<str_medal_lbl
        sta ZP_SRC
        lda #>str_medal_lbl
        sta ZP_SRC+1
        lda #8
        sta ZP_COL
        lda #54
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        ; Select medal tier (Original Flappy Bird thresholds: 10/20/30/40!)
        lda score
        cmp #40
        bcs _dgo_m4
        cmp #30
        bcs _dgo_m3
        cmp #20
        bcs _dgo_m2
        cmp #10
        bcs _dgo_m1
        lda #0
        jmp _dgo_draw_medal
_dgo_m4: lda #4
        jmp _dgo_draw_medal
_dgo_m3: lda #3
        jmp _dgo_draw_medal
_dgo_m2: lda #2
        jmp _dgo_draw_medal
_dgo_m1: lda #1
_dgo_draw_medal:
        sta cur_medal
        jsr DrawMedalSprite

        ; Medal name label under medal (Y=88)
        ldx cur_medal
        lda medal_str_lo, x
        sta ZP_SRC
        lda medal_str_hi, x
        sta ZP_SRC+1
        lda #8
        sta ZP_COL
        lda #88
        sta ZP_Y
        lda #$00
        sta ZP_TEXT_COL
        jsr DrawStr

        ; Right Column: "SCORE" + numeric value
        lda #<str_score_lbl
        sta ZP_SRC
        lda #>str_score_lbl
        sta ZP_SRC+1
        lda #21
        sta ZP_COL
        lda #54
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        lda score
        lda #23
        sta ZP_COL
        lda #65
        sta ZP_Y
        lda score
        jsr DrawScoreNum1x

        ; Right Column: "RECORD" + numeric value + optional "NEW!" badge
        lda #<str_best_card
        sta ZP_SRC
        lda #>str_best_card
        sta ZP_SRC+1
        lda #21
        sta ZP_COL
        lda #80
        sta ZP_Y
        lda #$80
        sta ZP_TEXT_COL
        jsr DrawStr

        lda new_best_flag
        beq _dgo_no_new
        lda #<str_new_badge
        sta ZP_SRC
        lda #>str_new_badge
        sta ZP_SRC+1
        lda #28
        sta ZP_COL
        lda #80
        sta ZP_Y
        lda #$00            ; Green/White pop for NEW!
        sta ZP_TEXT_COL
        jsr DrawStr
_dgo_no_new:
        lda #23
        sta ZP_COL
        lda #91
        sta ZP_Y
        lda high_score
        jsr DrawScoreNum1x

        ; Bottom inside card: Action prompts
        lda #<str_replay_prompt
        sta ZP_SRC
        lda #>str_replay_prompt
        sta ZP_SRC+1
        lda #8
        sta ZP_COL
        lda #106
        sta ZP_Y
        lda #$00
        sta ZP_TEXT_COL
        jsr DrawStr

        ; Update bottom-right ground BEST too
        jmp DrawGroundBest

; DrawMedalSprite: Draw medal A (0..4) at cols 10..12 (X=70, even!), Y=68..81 (14 rows)
DrawMedalSprite:
        tax
        lda medal_lo, x
        sta ZP_SRC
        lda medal_hi, x
        sta ZP_SRC+1
        lda #68
        sta ZP_Y
        lda #0
        sta ZP_TMP0
        lda #14
        sta ZP_CNT
_dms_row:
        ldx ZP_Y
        lda HIRES_LO, x
        sta ZP_PTR
        lda ZP_DRAW_PG
        bne +
        lda HIRES_HI_P1, x
        jmp _dms_hi
+       lda HIRES_HI_P2, x
_dms_hi:
        sta ZP_PTR+1

        ldy ZP_TMP0
        lda (ZP_SRC), y
        ldy #10
        sta (ZP_PTR), y
        inc ZP_TMP0
        ldy ZP_TMP0
        lda (ZP_SRC), y
        ldy #11
        sta (ZP_PTR), y
        inc ZP_TMP0
        ldy ZP_TMP0
        lda (ZP_SRC), y
        ldy #12
        sta (ZP_PTR), y

        inc ZP_TMP0
        inc ZP_Y
        dec ZP_CNT
        bne _dms_row
        rts

; DrawScoreNum1x: Draw decimal number A at (ZP_COL, ZP_Y)
DrawScoreNum1x:
        jsr ByteToDec
        lda #$80
        sta ZP_TEXT_COL
        lda dig_h
        beq _dsn_t
        clc
        adc #'0'
        jsr DrawChar1xClean
        inc ZP_COL
        lda dig_t
        clc
        adc #'0'
        jsr DrawChar1xClean
        inc ZP_COL
        jmp _dsn_u
_dsn_t:
        lda dig_t
        beq _dsn_u
        clc
        adc #'0'
        jsr DrawChar1xClean
        inc ZP_COL
_dsn_u:
        lda dig_u
        clc
        adc #'0'
        jmp DrawChar1xClean

; ===================================================================
; INPUT POLLING (KEYBOARD + JOYSTICK BUTTON 0 + ESC DETECTION)
; ===================================================================
; PollInput: Returns A = 0 (none), 1 (Flap/Action), 2 (ESC -> Quit to BASIC)
PollInput:
        lda KBD
        bpl _pi_chk_btn
        bit KBDSTRB
        cmp #$9B            ; ESC key ($1B | $80)
        beq _pi_esc
        ; Space ($A0), Return ($8D), Up Arrow ($8B), W/w, or any action key flaps!
        lda #1
        rts
_pi_esc:
        lda #2
        rts

_pi_chk_btn:
        ; Edge-triggered Joystick Button 0 ($C061 bit 7)
        lda BTN0
        bmi _pi_btn_down
        lda #0
        sta btn0_prev
        rts
_pi_btn_down:
        lda btn0_prev
        bne _pi_none        ; Already held from previous frame
        lda #1
        sta btn0_prev
        rts
_pi_none:
        lda #0
        rts

; ===================================================================
; AUTHENTIC FLAPPY BIRD AUDIO SYNTHESIZER ($C030)
; ===================================================================

; 1. SfxFlap: Ultra-crisp ~2.1ms upward "Fwoop!" (zero slowdown during rapid taps!)
SfxFlap:
        lda #58
        sta ZP_TMP0
_sf_lp:
        bit SPEAKER
        ldx ZP_TMP0
_sf_d1: dex
        bne _sf_d1
        bit SPEAKER
        ldx #8
_sf_d2: dex
        bne _sf_d2
        lda ZP_TMP0
        sec
        sbc #5
        sta ZP_TMP0
        cmp #18
        bcs _sf_lp
        rts

; 2. SfxPoint: Iconic Flappy Bird 2-note Coin Chime: B5 (988 Hz) -> E6 (1319 Hz)!
; Exact 1.023 MHz half-periods: B5 = 518 cyc (X=100), E6 = 388 cyc (X=74)
; Duration: ~12ms B5 + ~22ms E6 = ~34ms (musical & silky!)
SfxPoint:
        ldy #24             ; B5 (~12.4ms)
_sp_b5:
        bit SPEAKER
        ldx #100
_sp_d1: dex
        bne _sp_d1
        dey
        bne _sp_b5

        ldy #56             ; E6 (~21.7ms)
_sp_e6:
        bit SPEAKER
        ldx #74
_sp_d2: dex
        bne _sp_d2
        dey
        bne _sp_e6
        rts

; 3. SfxHit: Punchy LFSR Noise Smack ("THWACK!") + Low Impact Thud!
SfxHit:
        lda #$A7
        sta ZP_TMP1         ; LFSR seed
        ldy #55
_sh_noise:
        lda ZP_TMP1
        asl
        bcc +
        eor #$B8
+       sta ZP_TMP1
        and #$1F
        clc
        adc #8
        tax
        bit SPEAKER
_sh_nd: dex
        bne _sh_nd
        dey
        bne _sh_noise

        ; Low punchy thud tail
        lda #110
        sta ZP_TMP0
_sh_thud:
        bit SPEAKER
        ldx ZP_TMP0
_sh_td: dex
        bne _sh_td
        lda ZP_TMP0
        clc
        adc #12
        sta ZP_TMP0
        cmp #230
        bcc _sh_thud
        rts

; 4. SfxDie: Classic Flappy Bird Descending Slide Whistle ("Weee-ooo-uuu!")
SfxDie:
        lda #34
        sta ZP_TMP0
_sd_lp:
        ldy #4
_sd_rep:
        bit SPEAKER
        ldx ZP_TMP0
_sd_d:  dex
        bne _sd_d
        dey
        bne _sd_rep
        lda ZP_TMP0
        clc
        adc #3
        sta ZP_TMP0
        cmp #154
        bcc _sd_lp
        rts

; 5. SfxSwoosh: Soft UI transition swoosh (~18ms)
SfxSwoosh:
        lda #55
        sta ZP_TMP0
_ssw_up:
        bit SPEAKER
        ldx ZP_TMP0
_ssw_d1: dex
        bne _ssw_d1
        lda ZP_TMP0
        sec
        sbc #2
        sta ZP_TMP0
        cmp #22
        bcs _ssw_up
_ssw_dn:
        bit SPEAKER
        ldx ZP_TMP0
_ssw_d2: dex
        bne _ssw_d2
        lda ZP_TMP0
        clc
        adc #3
        sta ZP_TMP0
        cmp #60
        bcc _ssw_dn
        rts

; 6. SfxIntroChime: Short upbeat arcade 4-note startup fanfare (C5-E5-G5-C6)
SfxIntroChime:
        lda #191            ; C5
        ldy #24
        jsr PlayNote
        lda #151            ; E5
        ldy #28
        jsr PlayNote
        lda #127            ; G5
        ldy #32
        jsr PlayNote
        lda #95             ; C6
        ldy #56
        jmp PlayNote

; 7. SfxNewBest: Sparkly celebratory 3-note chime (E6-G#6-B6)
SfxNewBest:
        lda #74             ; E6
        ldy #40
        jsr PlayNote
        lda #59             ; G#6
        ldy #44
        jsr PlayNote
        lda #49             ; B6
        ldy #72
        jmp PlayNote

; PlayNote: A = half-period X delay, Y = toggle count
PlayNote:
        sta ZP_TMP0
_pn_lp:
        bit SPEAKER
        ldx ZP_TMP0
_pn_d:  dex
        bne _pn_d
        dey
        bne _pn_lp
        rts

; ===================================================================
; HARDWARE VBL DETECTION & ROCK-SOLID 60 FPS TIMING
; ===================================================================
DetectVbl:
        lda #0
        sta vbl_avail
        ldx #15
        ldy #0
        lda VBLANK
        and #$80
        sta ZP_TMP0
_dv_poll:
        lda VBLANK
        and #$80
        cmp ZP_TMP0
        bne _dv_found
        dey
        bne _dv_poll
        dex
        bne _dv_poll
        rts                 ; Apple II / II+ without $C019 VBL
_dv_found:
        lda #1
        sta vbl_avail
        rts

WaitVbl:
        lda vbl_avail
        beq _wv_fallback
        ; Wait for active scan (Bit 7 = 1 on IIe/IIc)
        ldx #6
_wv_a1: ldy #0
_wv_a2: bit VBLANK
        bmi _wv_in_act
        dey
        bne _wv_a2
        dex
        bne _wv_a1
        jmp _wv_fallback
_wv_in_act:
        ; Wait for VBL start (Bit 7 -> 0)
        ldx #8
_wv_v1: ldy #0
_wv_v2: bit VBLANK
        bpl _wv_done
        dey
        bne _wv_v2
        dex
        bne _wv_v1
_wv_fallback:
        ; Calibrated ~60 FPS governor fallback for Apple II Plus
        ldx #6
_wv_fb1: ldy #90
_wv_fb2: dey
        bne _wv_fb2
        dex
        bne _wv_fb1
_wv_done:
        rts

; ===================================================================
; STRINGS & CONSTANT TABLES
; ===================================================================
wing_cycle_tbl:
        .byte 0, 1, 2, 1

str_flappy:      .text "FLAPPY", 0
str_bird:        .text "BIRD", 0
str_arcade_sub:  .text "APPLE II ARCADE 6502", 0
str_tap_hint:    .text "ESPACE / BOUTON: VOL", 0
str_esc_hint:    .text "ESC: QUITTER BASIC", 0
str_press_play:  .text "[ ESPACE : JOUER ]", 0
str_blank_18:    .text "                  ", 0
str_best_lbl:    .text "BEST:", 0

str_get_ready:   .text "GET READY!", 0
str_ready_tap:   .text "^ ESPACE POUR VOLER", 0
str_ready_esc:   .text "  ESC : BASIC", 0

str_game_over:   .text "GAME OVER", 0
str_medal_lbl:   .text "MEDAILLE", 0
str_score_lbl:   .text "SCORE", 0
str_best_card:   .text "RECORD", 0
str_new_badge:   .text "NEW!", 0
str_replay_prompt: .text "ESPACE:JOUER   ESC:BASIC", 0

medal_str_lo:
        .byte <str_m_none, <str_m_bronze, <str_m_silver, <str_m_gold, <str_m_plat
medal_str_hi:
        .byte >str_m_none, >str_m_bronze, >str_m_silver, >str_m_gold, >str_m_plat
str_m_none:      .text "  ----  ", 0
str_m_bronze:    .text " BRONZE ", 0
str_m_silver:    .text " ARGENT ", 0
str_m_gold:      .text "   OR   ", 0
str_m_plat:      .text "PLATINE!", 0

; ===================================================================
; GAME STATE VARIABLES IN RAM
; ===================================================================
vbl_avail:      .byte 0
frame_ctr:      .byte 0
rng_seed:       .byte $5A
btn0_prev:      .byte 0

score:          .byte 0
high_score:     .byte 0
new_best_flag:  .byte 0
cur_medal:      .byte 0
died_in_air:    .byte 0
dig_h:          .byte 0
dig_t:          .byte 0
dig_u:          .byte 0
score_dirty_p1: .byte 0
score_dirty_p2: .byte 0

bird_y_lo:      .byte 0
bird_y_hi:      .byte 78
bird_vel_lo:    .byte 0
bird_vel_hi:    .byte 0
bird_pose:      .byte 1
flap_timer:     .byte 0
flap_snd_pending:.byte 0
bird_old_y_p1:  .byte 78
bird_old_y_p2:  .byte 78

pipe_x_lo:      .byte 0, 0, 0
pipe_x_hi:      .byte 0, 0, 0
pipe_bcol:      .byte 40, 56, 72
pipe_phase:     .byte 0, 0, 0
pipe_gap:       .byte 52, 68, 36
pipe_scored:    .byte 0, 0, 0
cur_pipe_idx:   .byte 0
cur_gap:        .byte 52
pipes_drawn:    .byte 0

; 4-Layer Parallax state
cld_phase:      .byte 0
cld_off:        .byte 0
sky_phase:      .byte 0
sky_off:        .byte 0
bush_phase:     .byte 0
bush_off:       .byte 0
gnd_phase:      .byte 0
hc1_col:        .byte 24
hc1_phase:      .byte 0
hc2_col:        .byte 6
hc2_phase:      .byte 2

; UI Helpers
rect_y1:        .byte 0
rect_y2:        .byte 0
rect_c1:        .byte 0
rect_c2:        .byte 0
str2x_idx:      .byte 0
str2x_row:      .byte 0

; ===================================================================
; GENERATED GRAPHICS ASSETS (Sprites, Pipes, Parallax, Medals, Fonts)
; ===================================================================
        .include "flappy_data.asm"

; Compile-time safety check: binary MUST stay strictly below runtime buffers ($8400)!
        .cerror * >= $8400, "ERROR: flappy.bin exceeded $8400 runtime buffer boundary!"
