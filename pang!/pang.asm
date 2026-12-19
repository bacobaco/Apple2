; ===================================================================
; PANG! (BUSTER BROS.) - FAITHFUL 1989 ARCADE PORT FOR APPLE II
; 6502 Assembly - High Resolution Graphics (HGR 280x192)
; 17 World Tour Stages, Procedural Landmarks, 4 Weapons, 8 Power-Ups
; 4-Sided Tilemap Physics, Full-Width BgCache Dirty-Rect Engine
; Target Assembler: 64tass
; ===================================================================

.cpu "6502"
* = $6000

    jmp Start

; ===================================================================
; APPLE II HARDWARE EQUATES
; ===================================================================
TXTCLR   = $C050
TXTSET   = $C051
MIXCLR   = $C052
TXTPAGE1 = $C054
TXTPAGE2 = $C055
LORES    = $C056
HIRES    = $C057

KBD      = $C000
KBDSTRB  = $C010
SPEAKER  = $C030
BTN0     = $C061
BTN1     = $C062
PREAD    = $FB1E
HOME     = $FC58
SETTXT   = $FB2F
DOSWARM  = $03D0

; ===================================================================
; ZERO PAGE VARIABLES ($06 - $1F)
; ===================================================================
PTR_LO          = $06
PTR_HI          = $07
PTR2_LO         = $08
PTR2_HI         = $09
SRC_LO          = $0A
SRC_HI          = $0B
TMP_X           = $0C
TMP_Y           = $0D
TMP_BYTE        = $0E
TMP_SHIFT       = $0F
TMP_COL         = $10
TEMP_VAL        = $11
DRAW_PAGE_OFF   = $12   ; $00 = Page 1 ($2000), $20 = Page 2 ($4000)
CURR_PAGE       = $13   ; 0 = Page 1 displayed, 1 = Page 2 displayed
OBJ_IDX         = $14
TEMP_VAL2       = $15
STR_PTR_LO      = $16
STR_PTR_HI      = $17
RAND_SEED       = $18
TEMP_LINES      = $19
TEMP_BYTES      = $1A
TMP_ROW         = $1B
TMP_TILE        = $1C
TEMP_VAL3       = $1D
TEMP_VAL4       = $1E
FRAME_CNT       = $1F

; ===================================================================
; PLAYFIELD & ENGINE CONSTANTS
; ===================================================================
LEFT_WALL_X     = 0     ; Playfield relative X = 0 (Screen X = 14, col 2)
PLAY_W          = 252   ; Playfield width in pixels (cols 2..37 = 36 bytes)
CEILING_Y       = 8     ; Below top brick row 0 (Y = 0..7)
FLOOR_Y         = 152   ; Above bottom floor row 19 (Y = 152..159)
PLAYER_W        = 14
PLAYER_H        = 20
PLAYER_FLOOR_Y  = 132   ; FLOOR_Y - PLAYER_H
PLAYER_SPEED    = 2
WIRE_SPEED      = 5
VULCAN_SPEED    = 7
GRAVITY_FRAC    = 48    ; ~0.1875 px/frame^2
MAX_BALLS       = 16
MAX_WIRES       = 2
MAX_ITEMS       = 2
MAX_SPLASH      = 2
NUM_STAGES      = 17

; Tile IDs
TILE_EMPTY      = 0
TILE_SOLID      = 1
TILE_BREAK      = 2
TILE_LADDER     = 3
TILE_BREAK2     = 4

; Weapon Modes
WPN_SINGLE      = 0
WPN_DOUBLE      = 1
WPN_POWER       = 2
WPN_VULCAN      = 3

; Wire States
WIRE_OFF        = 0
WIRE_RISE       = 1
WIRE_ANCHOR     = 2

; Item Types
ITEM_DOUBLE     = 0
ITEM_POWER      = 1
ITEM_VULCAN     = 2
ITEM_DYNAMITE   = 3
ITEM_CLOCK      = 4
ITEM_SHIELD     = 5
ITEM_FRUIT      = 6
ITEM_1UP        = 7

; ===================================================================
; LOW RAM BUFFERS ($0200 - $1FFF) - NOT IN BINARY!
; Avoids Text Page 1 screen holes ($x78..$x7F, $xF8..$xFF) & $03D0+ DOS
; ===================================================================
hgr_lo          = $0200 ; 192 bytes ($0200..$02BF) generated at startup
hgr_hi          = $0300 ; 192 bytes ($0300..$03BF) generated at startup

tilemap         = $0800 ; 19 rows x 20 cols = 380 bytes ($0800..$097B)
bg_cache        = $0980 ; 144 lines (Y=8..151) x 36 bytes = 5184 bytes ($0980..$1DBF)
div7_table      = $1E00 ; 256 bytes: X_rel -> X_rel / 7
mod7_table      = $1F00 ; 256 bytes: X_rel -> X_rel % 7

; ===================================================================
; GENERATED ASSETS, SPRITES, FONT, 17 STAGES & LANDMARKS
; ===================================================================
.include "pang_data.asm"

; ===================================================================
; GAME STATE VARIABLES
; ===================================================================
game_running:       .byte 1
stage_num:          .byte 1     ; 1..17
lives:              .byte 3
score_b0:           .byte 0     ; Low 2 BCD digits
score_b1:           .byte 0     ; Mid 2 BCD digits
score_b2:           .byte 0     ; High 2 BCD digits
hi_b0:              .byte 0
hi_b1:              .byte 0
hi_b2:              .byte $01   ; Default 010000

active_balls_cnt:   .byte 0
stage_clear_timer:  .byte 0
player_hit_timer:   .byte 0
player_invinc_timer:.byte 0
stage_timer:        .byte 100
timer_sub_cnt:      .byte 0
freeze_timer:       .byte 0
dynamite_timer:     .byte 0

hud_dirty_p1:       .byte 0     ; bit0=score, bit1=timer, bit2=status
hud_dirty_p2:       .byte 0

fire_held:          .byte 0
fire_cooldown:      .byte 0
fire_requested:     .byte 0
joy_connected:      .byte 0

; Player State
player_x:           .byte 118   ; Playfield relative X (0..251)
player_y:           .byte 132
player_facing:      .byte 0     ; 0=Right, 1=Left
player_anim:        .byte 0     ; 0=stand,1=w0,2=w1,3=shoot,4=hit,5=climb1,6=climb2
player_shoot_timer: .byte 0
player_walk_phase:  .byte 0
player_dir:         .byte 0     ; 0=none, 1=left, 2=right
player_vdir:        .byte 0     ; 0=none, 1=up, 2=down
player_on_ladder:   .byte 0
player_climb_phase: .byte 0
player_weapon:      .byte 0     ; 0=Single,1=Double,2=Power,3=Vulcan
player_shield:      .byte 0

; Weapons (2 slots) - placed in Text Page 1 safe block ($0580..$05F7)
wire_state          = $0580 ; 2 bytes
wire_x              = $0582 ; 2 bytes
wire_y              = $0584 ; 2 bytes
wire_base_y         = $0586 ; 2 bytes
wire_timer          = $0588 ; 2 bytes
wire_is_vulcan      = $058A ; 2 bytes

; Items (2 slots) & Pop splashes (2 slots) ($058C..$059B)
item_active         = $058C ; 2 bytes
item_type           = $058E ; 2 bytes
item_col_byte       = $0590 ; 2 bytes (HGR screen byte 2..36)
item_y              = $0592 ; 2 bytes
item_timer          = $0594 ; 2 bytes
splash_timer        = $0596 ; 2 bytes
splash_col_byte     = $0598 ; 2 bytes
splash_y            = $059A ; 2 bytes

; Responsive Keyboard (AKD) & Non-Blocking Audio Engine State ($059C..$05B5)
is_apple2e          = $059C ; 1 if Apple //e / //c / IIgs ($FBB3=$06)
kbd_dir             = $059D ; Persistent keyboard horizontal dir (0,1=L,2=R)
kbd_vdir            = $059E ; Persistent keyboard vertical dir (0,1=U,2=D)
kbd_hold            = $059F ; Consecutive frames holding horizontal dir
kbd_coast           = $05A0 ; Legacy Apple II+ fallback coast counter
sfx_id              = $05A1 ; Active SFX ID (0=none)
sfx_step            = $05A2 ; Current step within SFX
sfx_len             = $05A3 ; Remaining frames of SFX
sfx_prio            = $05A4 ; Priority of active SFX
sfx_pitch           = $05A5 ; Current delay period D
sfx_slide           = $05A6 ; Signed per-toggle pitch delta (0,+1,-1,+2,-2)
sfx_flags           = $05A7 ; bit0=noise, bit7=table melody
sfx_muted           = $05A8 ; 0=ON, 1=MUTED
sfx_bud_lo          = $05A9 ; Cycle-exact FrameSync budget low
sfx_bud_hi          = $05AA ; Cycle-exact FrameSync budget high
sh_mask_on          = $05AB ; 1=crisp black-outline masked blit (Player)
sh_m0               = $05AC ; Expanded horizontal outline mask byte 0
sh_m1               = $05AD ; Expanded horizontal outline mask byte 1
sh_m2               = $05AE ; Expanded horizontal outline mask byte 2
lm_cx               = $05AF ; LM_DISC center X
lm_rad              = $05B0 ; LM_DISC radius
lm_dy               = $05B1 ; LM_DISC current dy
lm_r2               = $05B2 ; LM_DISC r^2
sfx_tbl_lo          = $05B3 ; Active SFX pitch table ptr low
sfx_tbl_hi          = $05B4 ; Active SFX pitch table ptr high
sfx_base_pitch      = $05B5 ; Base pitch for size-tuned pop

; Bubbles (16 slots) - placed in unused gap ($1DC0..$1DFF) & $0400..$044F (< $0478)
ball_active         = $1DC0 ; 16 bytes
ball_size           = $1DD0 ; 16 bytes (0=XL, 1=L, 2=M, 3=S)
ball_color          = $1DE0 ; 16 bytes (0=Orange, 1=Blue, 2=Green)
ball_x              = $1DF0 ; 16 bytes
ball_vx             = $0400 ; 16 bytes (+2 or -2 signed)
ball_y_int          = $0410 ; 16 bytes
ball_y_frac         = $0420 ; 16 bytes
ball_vy_int         = $0430 ; 16 bytes
ball_vy_frac        = $0440 ; 16 bytes

; ===================================================================
; PER-BUFFER DRAWN TRACKERS (SYMMETRICAL PAGE 1 + PAGE 2)
; Placed in Text Page 1 safe blocks ($0480..$04D6 and $0500..$0556)
; TRACK_STRIDE = $80 (128) keeps p2_track = p1_track + $80 within 8-bit X!
; ===================================================================
TRACK_STRIDE = $80
TRACK_SIZE   = 87
p1_track     = $0480
p2_track     = $0500

; Offsets into p1_track / p2_track for indexed page access
OFF_P_DRAWN  = 0
OFF_P_X      = 1
OFF_P_Y      = 2
OFF_W_DRAWN  = 3
OFF_W_X      = 5
OFF_W_Y      = 7
OFF_W_BY     = 9
OFF_I_DRAWN  = 11
OFF_I_COL    = 13
OFF_I_Y      = 15
OFF_S_DRAWN  = 17
OFF_S_COL    = 19
OFF_S_Y      = 21
OFF_B_DRAWN  = 23
OFF_B_SIZE   = 39
OFF_B_X      = 55
OFF_B_Y      = 71

p1_b_drawn   = p1_track + OFF_B_DRAWN

; Sprite-shift scratch bytes ($0450..$0453)
sh_b0               = $0450
sh_b1               = $0451
sh_b2               = $0452
sh_pal              = $0453
player_pose_lo:
    .byte <spr_player_r0, <spr_player_r1, <spr_player_l0, <spr_player_l1
    .byte <spr_player_shoot, <spr_player_hit, <spr_player_climb1, <spr_player_climb2
player_pose_hi:
    .byte >spr_player_r0, >spr_player_r1, >spr_player_l0, >spr_player_l1
    .byte >spr_player_shoot, >spr_player_hit, >spr_player_climb1, >spr_player_climb2

; ===================================================================
; PHYSICS & SPRITE TABLES
; ===================================================================
ball_widths:        .byte 28, 20, 12, 7
ball_heights:       .byte 24, 18, 12, 7
ball_clear_bytes:   .byte 5, 4, 3, 2
ball_spr_lo:        .byte <spr_ball0, <spr_ball1, <spr_ball2, <spr_ball3
ball_spr_hi:        .byte >spr_ball0, >spr_ball1, >spr_ball2, >spr_ball3
; Tables for pre-shifted size 3 (S)
ball_shf_lo_ptr_l:  .byte 0, 0, 0, <shift_ball3_offset_lo
ball_shf_lo_ptr_h:  .byte 0, 0, 0, >shift_ball3_offset_lo
ball_shf_hi_ptr_l:  .byte 0, 0, 0, <shift_ball3_offset_hi
ball_shf_hi_ptr_h:  .byte 0, 0, 0, >shift_ball3_offset_hi
ball_mult_lo:       .byte 0, 0, 0, <mult2_table
ball_mult_hi:       .byte 0, 0, 0, >mult2_table

; Floor bounce vy (signed 8.8) calibrated for Y=152 floor
ball_bounce_vy_hi:  .byte $FA, $FA, $FB, $FC   ; -6.0, -5.5, -5.0, -4.0
ball_bounce_vy_lo:  .byte $00, $80, $00, $00
ball_split_pts:     .byte $01, $02, $04, $08   ; BCD mid byte (100, 200, 400, 800)

wpn_name_lo:        .byte <str_ws, <str_wd, <str_wp, <str_wv
wpn_name_hi:        .byte >str_ws, >str_wd, >str_wp, >str_wv

; Landmark & stage scratch vars ($0454..$0463, safely below $0478)
lm_y                = $0454
lm_y2               = $0455
lm_x1               = $0456
lm_x2               = $0457
lm_pe               = $0458
lm_po               = $0459
lm_cnt              = $045A
rect_c1             = $045B
rect_c2             = $045C
rect_r1             = $045D
rect_r2             = $045E
rect_type           = $045F
cur_track_base      = $0460
cur_blit_w          = $0461
cur_blit_h          = $0462
cur_old_y           = $0463
sh_row              = $0464 ; 5 bytes ($0464..$0468) runtime ball shift buffer
cur_src_w           = $0469 ; 4 for XL, 3 for L
cur_color_mask:     .byte $FF
cur_speed_x:        .byte 2

; Strings
str_title1:         .text "BUSTER BROS. - WORLD TOUR", 0
str_ctrl1:          .text "ARROWS/QD/AD:MOVE  Z/W/S:CLIMB", 0
str_ctrl2:          .text "SPACE:FIRE  M:SFX  ESC:QUIT", 0
str_press:          .text "PRESS SPACE OR FIRE TO START", 0
str_stage_hdr:      .text "STAGE", 0
str_clear_msg:      .text "STAGE CLEAR!", 0
str_tbonus:         .text "TIME BONUS!", 0
str_over_msg:       .text "GAME OVER", 0
str_win_msg:        .text "WORLD TOUR COMPLETE!", 0
str_p1_lbl:         .text "1P:", 0
str_hi_lbl:         .text "HI:", 0
str_time_lbl:       .text "TIME:", 0
str_lives_lbl:      .text "X", 0
str_shld_on:        .text "SHLD", 0
str_shld_off:       .text "    ", 0
str_frz_on:         .text "STOP", 0
str_sfx_on:         .text "SFX ", 0
str_sfx_off:        .text "MUTE", 0
str_ws:             .text "WIRE  ", 0
str_wd:             .text "DOUBLE", 0
str_wp:             .text "POWER ", 0
str_wv:             .text "VULCAN", 0

; ===================================================================
; ENTRY POINT
; ===================================================================
Start:
    sei
    cld
    lda #$5A
    sta RAND_SEED
    jsr InitHgrTables
    jsr InitDivMod7Tables
    jsr InitInput
    jsr InitGraphics

RestartTitle:
    jsr ShowTitleScreen
    lda game_running
    beq QuitGame

    jsr ResetGame
    jsr LoadStage

; ===================================================================
; MAIN GAME LOOP
; ===================================================================
MainLoop:
    inc FRAME_CNT
    jsr ReadControls

    lda game_running
    beq QuitGame

    ; Check Stage Clear pause
    lda stage_clear_timer
    beq _ml_chk_hit
    dec stage_clear_timer
    bne _ml_render
    jsr DoStageClear
    lda game_running
    bne _ml_next_stg
    jmp RestartTitle
_ml_next_stg:
    jsr LoadStage
    jmp _ml_render

_ml_chk_hit:
    ; Check Player Hit pause
    lda player_hit_timer
    beq _ml_update
    dec player_hit_timer
    bne _ml_render
    jsr RespawnPlayer
    lda game_running
    bne _ml_render
    jsr ShowGameOver
    jmp RestartTitle

_ml_update:
    jsr UpdateTimer
    jsr UpdateDynamite
    jsr UpdatePlayer
    jsr UpdateWeapons
    jsr UpdateItems
    jsr UpdateSplashes
    jsr UpdateBalls
    jsr CheckCollisions

_ml_render:
    jsr RenderFrame
    jsr FlipBuffers
    jsr FrameSync

    lda game_running
    bne MainLoop

QuitGame:
    bit TXTSET
    bit LORES
    lda #$FF
    sta $32
    jsr SETTXT
    jsr HOME
    sta KBDSTRB
    cli
    jmp DOSWARM

; ===================================================================
; INITIALIZATION ROUTINES
; ===================================================================
InitHgrTables:
    ; Generates hgr_lo ($0200) and hgr_hi ($0300) for Y=0..191 at runtime
    ; addr = $2000 + (y&7)*$400 + (y/64)*$28 + ((y%64)/8)*$80
    ldx #0
_iht_loop:
    ; Compute hi = $20 + ((x & 7) << 2) + ((x & $38) >> 4)
    txa
    and #$07
    asl
    asl
    clc
    adc #$20
    sta TEMP_VAL
    txa
    and #$38
    lsr
    lsr
    lsr
    lsr
    clc
    adc TEMP_VAL
    sta hgr_hi, x

    ; Compute lo = ((x & $08) << 4) + (x >> 6) * $28
    lda #0
    sta TEMP_VAL
    txa
    and #$08
    beq +
    lda #$80
    sta TEMP_VAL
+   txa
    and #$C0
    beq _iht_stlo
    cmp #$40
    bne +
    lda #$28
    jmp _iht_addlo
+   lda #$50
_iht_addlo:
    clc
    adc TEMP_VAL
    sta TEMP_VAL
_iht_stlo:
    lda TEMP_VAL
    sta hgr_lo, x

    inx
    cpx #192
    bcc _iht_loop
    rts

InitDivMod7Tables:
    ldx #0
    ldy #0
    lda #0
-   sta mod7_table, x
    tya
    sta div7_table, x
    lda mod7_table, x
    clc
    adc #1
    cmp #7
    bcc +
    lda #0
    iny
+   inx
    bne -
    rts

InitInput:
    lda #0
    sta joy_connected
    sta kbd_dir
    sta kbd_vdir
    sta kbd_hold
    sta kbd_coast
    sta sfx_id
    sta sfx_len
    sta sfx_prio
    sta sfx_muted
    sta sh_mask_on
    ; Detect Apple //e / //c / IIgs ($FBB3 == $06) for hardware $C010 AKD support
    lda $FBB3
    cmp #$06
    bne +
    lda #1
    sta is_apple2e
    rts
+   lda #0
    sta is_apple2e
    rts

InitGraphics:
    bit TXTCLR
    bit MIXCLR
    bit HIRES
    bit TXTPAGE1
    lda #0
    sta CURR_PAGE
    lda #$20
    sta DRAW_PAGE_OFF
    jsr ClearPage1
    jsr ClearPage2
    rts

ClearPage1:
    lda #0
    sta DRAW_PAGE_OFF
    jmp ClearActivePage
ClearPage2:
    lda #$20
    sta DRAW_PAGE_OFF
ClearActivePage:
    ldx #0
-   lda hgr_lo, x
    sta PTR_LO
    lda hgr_hi, x
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    lda #0
    ldy #39
_cap_b:
    sta (PTR_LO), y
    dey
    bpl _cap_b
    inx
    cpx #192
    bcc -
    rts

FlipBuffers:
    lda CURR_PAGE
    bne _show_p1
    bit TXTPAGE2
    lda #1
    sta CURR_PAGE
    lda #0
    sta DRAW_PAGE_OFF
    rts
_show_p1:
    bit TXTPAGE1
    lda #0
    sta CURR_PAGE
    lda #$20
    sta DRAW_PAGE_OFF
    rts

FrameSync:
    ; Cycle-budgeted (~5,600 cycles = ~5.5 ms) FrameSync + Non-Blocking SFX Engine!
    ; Preserves X register. Exact same frame duration whether SFX plays or is silent!
    txa
    pha
    lda sfx_len
    bne +
    jmp _fs_silent
+   lda sfx_muted
    beq +
    jmp _fs_silent_adv
+

    ; If table-driven (bit 7 of sfx_flags), load pitch for current sfx_step
    lda sfx_flags
    bpl _fs_use_pitch
    lda sfx_tbl_lo
    sta PTR2_LO
    lda sfx_tbl_hi
    sta PTR2_HI
    ldy sfx_step
    lda (PTR2_LO), y
    sta sfx_pitch

_fs_use_pitch:
    ; Budget = 4 * 256 = 1024 delay-units (~5,500 cycles incl. overhead)
    lda #4
    sta sfx_bud_hi
    lda #64
    sta sfx_bud_lo
    lda sfx_pitch
    sta TEMP_VAL        ; active D

_fs_sfx_loop:
    bit SPEAKER         ; Toggle Apple II speaker!
    ; Apply optional LFSR noise jitter (bit 0 of sfx_flags)
    lda sfx_flags
    and #1
    beq _fs_no_noise
    jsr NextRand
    and #$1F
    clc
    adc TEMP_VAL
    bcc +
    lda #240
+   tay
    jmp _fs_wait_d
_fs_no_noise:
    ldy TEMP_VAL
_fs_wait_d:
    beq _fs_after_d
-   dey
    bne -
_fs_after_d:
    ; Subtract (TEMP_VAL + 9) from 16-bit cycle budget so total frame time is CONSTANT!
    lda TEMP_VAL
    clc
    adc #9
    sta TEMP_VAL2
    lda sfx_bud_lo
    sec
    sbc TEMP_VAL2
    sta sfx_bud_lo
    bcs _fs_slide_chk
    dec sfx_bud_hi
    beq _fs_sfx_step_done

_fs_slide_chk:
    ; Apply optional per-toggle pitch slide (clamped 18..240)
    lda sfx_slide
    beq _fs_sfx_loop
    clc
    adc TEMP_VAL
    cmp #18
    bcc _fs_sfx_loop
    cmp #241
    bcs _fs_sfx_loop
    sta TEMP_VAL
    jmp _fs_sfx_loop

_fs_sfx_step_done:
    lda TEMP_VAL
    sta sfx_pitch
_fs_adv_state:
    inc sfx_step
    dec sfx_len
    bne _fs_ret
    lda #0
    sta sfx_id
    sta sfx_prio
_fs_ret:
    pla
    tax
    rts

_fs_silent_adv:
    ; Muted: still advance SFX timer cleanly while burning identical cycles
    jsr _fs_burn_silent
    jmp _fs_adv_state

_fs_silent:
    jsr _fs_burn_silent
    pla
    tax
    rts

_fs_burn_silent:
    ldx #12
_fs_outer:
    ldy #92
_fs_inner:
    dey
    bne _fs_inner
    dex
    bne _fs_outer
    rts

NextRand:
    lda RAND_SEED
    lsr
    bcc +
    eor #$B8
+   sta RAND_SEED
    rts

; ===================================================================
; TITLE SCREEN, STAGE INTRO, STAGE CLEAR, GAME OVER
; ===================================================================
ShowTitleScreen:
    jsr ClearPage1
    jsr ClearPage2
    lda #0
    sta DRAW_PAGE_OFF
    jsr DrawOuterBorders

    ; Big 2x scaled "PANG!" centered at row Y=36..51, cols 14..26
    lda #36
    sta TMP_Y
    lda #13
    sta TMP_COL
    lda #'P'
    jsr DrawBigChar2x
    lda #16
    sta TMP_COL
    lda #'A'
    jsr DrawBigChar2x
    lda #19
    sta TMP_COL
    lda #'N'
    jsr DrawBigChar2x
    lda #22
    sta TMP_COL
    lda #'G'
    jsr DrawBigChar2x
    lda #25
    sta TMP_COL
    lda #'!'
    jsr DrawBigChar2x

    ; Decorative colored bubbles on title screen (Orange XL, Blue L, Green M)
    lda #1
    sta ball_active+0
    lda #0              ; XL Orange
    sta ball_size+0
    sta ball_color+0
    lda #26
    sta ball_x+0
    lda #24
    sta ball_y_int+0
    ldx #0
    jsr DrawSingleBall

    lda #1
    sta ball_active+1
    lda #1              ; L Blue
    sta ball_size+1
    lda #1
    sta ball_color+1
    lda #204
    sta ball_x+1
    lda #28
    sta ball_y_int+1
    ldx #1
    jsr DrawSingleBall

    lda #1
    sta ball_active+2
    lda #2              ; M Green
    sta ball_size+2
    lda #2
    sta ball_color+2
    lda #172
    sta ball_x+2
    lda #18
    sta ball_y_int+2
    ldx #2
    jsr DrawSingleBall

    lda #0
    sta ball_active+0
    sta ball_active+1
    sta ball_active+2

    ; Draw heroic Buster aiming upward at bottom of Title Screen
    lda #118
    sta player_x
    lda #130
    sta player_y
    lda #3              ; Shoot pose!
    sta player_anim
    lda #0
    sta player_shield
    jsr DrawPlayer
    lda #0
    sta player_anim

    ; Title strings
    lda #7
    sta TMP_COL
    lda #64
    sta TMP_Y
    lda #<str_title1
    sta STR_PTR_LO
    lda #>str_title1
    sta STR_PTR_HI
    jsr DrawString

    lda #4
    sta TMP_COL
    lda #84
    sta TMP_Y
    lda #<str_ctrl1
    sta STR_PTR_LO
    lda #>str_ctrl1
    sta STR_PTR_HI
    jsr DrawString

    lda #6
    sta TMP_COL
    lda #98
    sta TMP_Y
    lda #<str_ctrl2
    sta STR_PTR_LO
    lda #>str_ctrl2
    sta STR_PTR_HI
    jsr DrawString

    lda #6
    sta TMP_COL
    lda #114
    sta TMP_Y
    lda #<str_press
    sta STR_PTR_LO
    lda #>str_press
    sta STR_PTR_HI
    jsr DrawString

    ; Copy Page 1 title to Page 2 so both match if needed, show Page 1
    bit TXTPAGE1
    lda #0
    sta CURR_PAGE
    lda #$20
    sta DRAW_PAGE_OFF
    sta KBDSTRB
    lda #1
    sta stage_num
    sta game_running

_title_wait:
    lda BTN0
    bmi _title_go
    lda BTN1
    bmi _title_go
    lda KBD
    bpl _title_wait
    bit KBDSTRB
    cmp #$9B            ; ESC -> quit
    bne +
    lda #0
    sta game_running
    rts
+   cmp #$B1            ; '1'..'9' warp directly
    bcc +
    cmp #$BA
    bcs +
    sec
    sbc #$B0
    sta stage_num
    rts
+   cmp #$A0            ; Space
    beq _title_go
    cmp #$8D            ; Return
    beq _title_go
    jmp _title_wait
_title_go:
    jsr PlayShootSound
    rts

; Draw 2x scaled character (2 bytes wide x 16 rows high) cleanly on Page 1
DrawBigChar2x:
    sec
    sbc #32
    sta PTR2_LO
    lda #0
    sta PTR2_HI
    asl PTR2_LO
    rol PTR2_HI
    asl PTR2_LO
    rol PTR2_HI
    asl PTR2_LO
    rol PTR2_HI
    lda PTR2_LO
    clc
    adc #<font_base_32
    sta PTR2_LO
    lda PTR2_HI
    adc #>font_base_32
    sta PTR2_HI

    ldx #0              ; font row 0..7
_dbc_row:
    txa
    tay
    lda (PTR2_LO), y
    asl                 ; bit 6 -> bit 7
    sta TEMP_VAL

    ; Stretch 7 bits into 14 bits: TEMP_VAL3 (left 7b) & TEMP_VAL4 (right 7b)
    lda #0
    sta TEMP_VAL3
    sta TEMP_VAL4
    ldy #7
_dbc_exp:
    asl TEMP_VAL        ; C = next bit (MSB->LSB)
    php
    rol TEMP_VAL3
    lda TEMP_VAL3
    cmp #$80
    and #$7F
    sta TEMP_VAL3
    rol TEMP_VAL4
    plp                 ; duplicate pixel!
    rol TEMP_VAL3
    lda TEMP_VAL3
    cmp #$80
    and #$7F
    sta TEMP_VAL3
    rol TEMP_VAL4
    dey
    bne _dbc_exp

    lda TEMP_VAL3
    beq +
    ora #$80
+   sta TEMP_VAL3
    lda TEMP_VAL4
    beq +
    ora #$80
+   sta TEMP_VAL4

    ; Compute screen Y = TMP_Y + x*2 and +1
    ; Arcade 3D two-tone styling: rows 0..2 bright White, rows 3..7 warm Orange/Blue striped!
    txa
    asl
    clc
    adc TMP_Y
    sta TEMP_VAL2
    cpx #3
    bcc _dbc_white_lines
    ; Lower half: Orange stripe on even line, bright White on odd line for rich arcade chrome!
    lda TEMP_VAL3
    and #$AA
    beq +
    ora #$80
+   pha
    lda TEMP_VAL4
    and #$D5
    beq +
    ora #$80
+   pha
    ldy TEMP_VAL2
    jsr _dbc_plot_line      ; White highlight line
    pla
    sta TEMP_VAL4
    pla
    sta TEMP_VAL3
    ldy TEMP_VAL2
    iny
    jsr _dbc_plot_line      ; Orange shaded line
    jmp _dbc_next_r
_dbc_white_lines:
    ldy TEMP_VAL2
    jsr _dbc_plot_line
    ldy TEMP_VAL2
    iny
    jsr _dbc_plot_line
_dbc_next_r:
    inx
    cpx #8
    bcc _dbc_row
    rts

_dbc_plot_line:
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    sta PTR_HI
    ldy TMP_COL
    lda TEMP_VAL3
    sta (PTR_LO), y
    iny
    lda TEMP_VAL4
    sta (PTR_LO), y
    rts

ShowStageIntro:
    ; Draws banner centered on current displayed Page 1, waits briefly (or keypress)
    lda #0
    sta DRAW_PAGE_OFF
    lda #14
    sta TMP_COL
    lda #64
    sta TMP_Y
    lda #<str_stage_hdr
    sta STR_PTR_LO
    lda #>str_stage_hdr
    sta STR_PTR_HI
    jsr DrawString

    lda #20
    sta TMP_COL
    lda stage_num
    jsr DrawTwoDigits

    lda #13
    sta TMP_COL
    lda #78
    sta TMP_Y
    ldx stage_num
    dex
    lda stage_name_ptrs_lo, x
    sta STR_PTR_LO
    lda stage_name_ptrs_hi, x
    sta STR_PTR_HI
    jsr DrawString

    ; Play upbeat Stage Start fanfare, then wait briefly unless Space/Fire pressed
    jsr PlayStageStartJingle
    ldx #18
_ssi_wait:
    lda BTN0
    bmi _ssi_done
    lda KBD
    bpl +
    bit KBDSTRB
    jmp _ssi_done
+   jsr FrameSync
    dex
    bne _ssi_wait
_ssi_done:
    ; Restore BgCache over banner area (Y=60..90, cols 10..30) onto Page 1
    lda #0
    sta DRAW_PAGE_OFF
    lda #56
    sta TMP_X
    lda #60
    sta TMP_Y
    lda #20
    sta TEMP_BYTES
    lda #30
    sta TEMP_LINES
    jsr RestoreRectPage
    lda CURR_PAGE
    beq +
    lda #0
    sta DRAW_PAGE_OFF
    rts
+   lda #$20
    sta DRAW_PAGE_OFF
    rts

DoStageClear:
    ; Display Stage Clear + award Time Bonus (stage_timer * 100 pts)
    lda CURR_PAGE
    beq _dsc_p0
    lda #$20
    jmp _dsc_set
_dsc_p0:
    lda #0
_dsc_set:
    sta DRAW_PAGE_OFF     ; Draw onto VISIBLE page!
    lda #14
    sta TMP_COL
    lda #68
    sta TMP_Y
    lda #<str_clear_msg
    sta STR_PTR_LO
    lda #>str_clear_msg
    sta STR_PTR_HI
    jsr DrawString
    jsr PlayStageClearJingle

    lda stage_timer
    beq _dsc_next
_dsc_bonus_loop:
    sed
    lda score_b1
    clc
    adc #1
    sta score_b1
    lda score_b2
    adc #0
    sta score_b2
    cld
    dec stage_timer
    bne _dsc_bonus_loop
    jsr CheckUpdateHiScore

_dsc_next:
    ldx #20
-   jsr FrameSync
    dex
    bne -

    inc stage_num
    lda stage_num
    cmp #NUM_STAGES + 1
    bcc _dsc_done

    ; Won World Tour!
    lda #10
    sta TMP_COL
    lda #84
    sta TMP_Y
    lda #<str_win_msg
    sta STR_PTR_LO
    lda #>str_win_msg
    sta STR_PTR_HI
    jsr DrawString
    ldx #70
-   jsr FrameSync
    dex
    bne -
    lda #1
    sta stage_num
_dsc_done:
    rts

ShowGameOver:
    lda CURR_PAGE
    beq _sgo_p0
    lda #$20
    jmp _sgo_set
_sgo_p0:
    lda #0
_sgo_set:
    sta DRAW_PAGE_OFF
    lda #15
    sta TMP_COL
    lda #74
    sta TMP_Y
    lda #<str_over_msg
    sta STR_PTR_LO
    lda #>str_over_msg
    sta STR_PTR_HI
    jsr DrawString
    jsr PlayGameOverJingle
    ldx #40
-   jsr FrameSync
    dex
    bne -
    rts

; ===================================================================
; GAME & STAGE RESET / LOADING
; ===================================================================
ResetGame:
    lda #1
    sta game_running
    lda #3
    sta lives
    lda #0
    sta score_b0
    sta score_b1
    sta score_b2
    sta stage_clear_timer
    sta player_hit_timer
    sta player_invinc_timer
    sta player_weapon
    sta player_shield
    sta freeze_timer
    sta dynamite_timer
    sta fire_held
    sta fire_cooldown
    rts

LoadStage:
    ; Clamp stage_num to 1..NUM_STAGES
    lda stage_num
    beq _ls_reset1
    cmp #NUM_STAGES + 1
    bcc _ls_clamped
_ls_reset1:
    lda #1
    sta stage_num
_ls_clamped:
    ; Clear active entities & both page trackers
    lda #0
    ldx #0
-   sta ball_active, x
    inx
    cpx #MAX_BALLS
    bcc -
    ldx #0
-   sta wire_state, x
    inx
    cpx #MAX_WIRES
    bcc -
    ldx #0
-   sta item_active, x
    sta splash_timer, x
    inx
    cpx #MAX_ITEMS
    bcc -
    ldx #0
-   sta p1_track, x
    sta p2_track, x
    inx
    cpx #TRACK_SIZE
    bcc -

    lda #0
    sta active_balls_cnt
    sta stage_clear_timer
    sta player_hit_timer
    sta player_shoot_timer
    sta player_anim
    sta player_on_ladder
    sta player_facing
    sta player_invinc_timer
    sta freeze_timer
    sta dynamite_timer
    sta fire_held
    sta fire_cooldown
    sta timer_sub_cnt
    sta kbd_dir
    sta kbd_vdir
    sta kbd_hold
    sta kbd_coast
    sta sfx_id
    sta sfx_len
    sta sfx_prio

    ; Clear TileMap ($0800..$097B) & BgCache ($0980..$1DBF)
    ldx #0
    lda #0
-   sta tilemap, x
    sta tilemap + $100, x
    inx
    bne -
    jsr ClearBgCacheExact

    ; Parse stage descriptor from stage_ptrs_lo/hi
    ldx stage_num
    dex
    lda stage_ptrs_lo, x
    sta STR_PTR_LO
    lda stage_ptrs_hi, x
    sta STR_PTR_HI

    ldy #0
    lda (STR_PTR_LO), y
    sta stage_timer
    iny
    lda (STR_PTR_LO), y
    sta player_x
    iny
    lda (STR_PTR_LO), y
    sta player_y
    iny
    lda (STR_PTR_LO), y
    jsr DrawLandmarkToBgCache

    ; Read tile rects until $FF (starts at offset Y = 4)
    ldy #4
_ls_rect_loop:
    lda (STR_PTR_LO), y
    cmp #$FF
    beq _ls_rects_done
    sta rect_c1
    iny
    lda (STR_PTR_LO), y
    sta rect_c2
    iny
    lda (STR_PTR_LO), y
    sta rect_r1
    iny
    lda (STR_PTR_LO), y
    sta rect_r2
    iny
    lda (STR_PTR_LO), y
    sta rect_type
    iny
    sty TEMP_VAL4
    jsr FillTileRect
    ldy TEMP_VAL4
    jmp _ls_rect_loop

_ls_rects_done:
    iny                 ; Skip $FF
    ; Read ball descriptors until $FF
    ldx #0
_ls_ball_loop:
    lda (STR_PTR_LO), y
    cmp #$FF
    beq _ls_balls_done
    sta ball_size, x
    iny
    lda (STR_PTR_LO), y
    sta ball_color, x
    iny
    lda (STR_PTR_LO), y
    sta ball_x, x
    iny
    lda (STR_PTR_LO), y
    sta ball_y_int, x
    iny
    lda (STR_PTR_LO), y
    beq _ls_b_right
    lda #$FE            ; -2 (Left)
    jmp _ls_b_setvx
_ls_b_right:
    lda #2              ; +2 (Right)
_ls_b_setvx:
    sta ball_vx, x
    lda #0
    sta ball_y_frac, x
    sta ball_vy_int, x
    sta ball_vy_frac, x
    lda #1
    sta ball_active, x
    inc active_balls_cnt
    iny
    inx
    cpx #MAX_BALLS
    bcc _ls_ball_loop

_ls_balls_done:
    ; Draw TileMap tiles into BgCache (over Landmark background)
    jsr DrawAllTilesToBgCache

    ; Build Page 1 & Page 2 cleanly from BgCache + Borders + HUD
    jsr SyncStaticPages
    jsr ShowStageIntro
    rts

ClearBgCacheExact:
    ; Clears exact 144 lines x 36 bytes in BgCache ($0980..$1DBF) without touching $1E00
    ldx #8
_cbce_l:
    lda bg_row_lo, x
    sta PTR_LO
    lda bg_row_hi, x
    sta PTR_HI
    lda #0
    ldy #37
-   sta (PTR_LO), y
    dey
    cpy #2
    bcs -
    inx
    cpx #152
    bcc _cbce_l
    rts

SyncStaticPages:
    lda #0
    sta DRAW_PAGE_OFF
    jsr ClearActivePage
    jsr CopyBgCacheToPage
    jsr DrawOuterBorders
    jsr DrawFullHUD

    lda #$20
    sta DRAW_PAGE_OFF
    jsr ClearActivePage
    jsr CopyBgCacheToPage
    jsr DrawOuterBorders
    jsr DrawFullHUD

    bit TXTPAGE1
    lda #0
    sta CURR_PAGE
    lda #$20
    sta DRAW_PAGE_OFF
    lda #0
    sta hud_dirty_p1
    sta hud_dirty_p2
    rts

CopyBgCacheToPage:
    ldx #8
_cbcp_row:
    lda bg_row_lo, x
    sta PTR2_LO
    lda bg_row_hi, x
    sta PTR2_HI
    lda hgr_lo, x
    sta PTR_LO
    lda hgr_hi, x
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    ldy #37
-   lda (PTR2_LO), y
    sta (PTR_LO), y
    dey
    cpy #2
    bcs -
    inx
    cpx #152
    bcc _cbcp_row
    rts

; ===================================================================
; LANDMARK PROCEDURAL VECTOR RENDERER INTO BgCache
; Pixel-accurate (X in 0..251, Y in 8..151) with seamless Apple II color
; ===================================================================
DrawLandmarkToBgCache:
    ; Input: A = landmark ID (0..16)
    tax
    lda landmark_ptrs_lo, x
    sta PTR2_LO
    lda landmark_ptrs_hi, x
    sta PTR2_HI

    ldy #0
_dlm_loop:
    lda (PTR2_LO), y
    cmp #$FF
    beq _dlm_done
    cmp #1
    beq _dlm_hline
    cmp #2
    beq _dlm_rect
    cmp #3
    beq _dlm_cone
    cmp #4
    bne _dlm_done
    jmp _dlm_disc
_dlm_done:
    rts

_dlm_hline:
    ; .byte 1, y, x1_px, x2_px, mat
    iny
    lda (PTR2_LO), y
    sta lm_y
    iny
    lda (PTR2_LO), y
    sta lm_x1
    iny
    lda (PTR2_LO), y
    sta lm_x2
    iny
    lda (PTR2_LO), y
    sta lm_pe
    iny
    sty lm_cnt
    ldx lm_y
    jsr _lm_draw_px_span
    inx
    jsr _lm_draw_px_span
    ldy lm_cnt
    jmp _dlm_loop

_dlm_rect:
    ; .byte 2, y1, y2, x1_px, x2_px, mat
    iny
    lda (PTR2_LO), y
    sta lm_y
    iny
    lda (PTR2_LO), y
    sta lm_y2
    iny
    lda (PTR2_LO), y
    sta lm_x1
    iny
    lda (PTR2_LO), y
    sta lm_x2
    iny
    lda (PTR2_LO), y
    sta lm_pe
    iny
    sty lm_cnt
    ldx lm_y
_dlmr_y:
    cpx lm_y2
    bcs _dlmr_next
    jsr _lm_draw_px_span
    inx
    jmp _dlmr_y
_dlmr_next:
    ldy lm_cnt
    jmp _dlm_loop

_dlm_cone:
    ; .byte 3, y1, y2, x1_px, x2_px, step_mode, mat
    iny
    lda (PTR2_LO), y
    sta lm_y
    iny
    lda (PTR2_LO), y
    sta lm_y2
    iny
    lda (PTR2_LO), y
    sta lm_x1
    iny
    lda (PTR2_LO), y
    sta lm_x2
    iny
    lda (PTR2_LO), y
    sta lm_po           ; step_mode (0=45d, 1=63d, 2=26d, 3=76d)
    iny
    lda (PTR2_LO), y
    sta lm_pe           ; mat (0..9)
    iny
    sty lm_cnt
    ldx lm_y
    lda #0
    sta TEMP_VAL4       ; step sub-counter
_dlmc_y:
    cpx lm_y2
    bcs _dlmr_next
    jsr _lm_draw_px_span
    inc TEMP_VAL4
    lda lm_po
    beq _dlmc_w1        ; 0 -> +-1 every line (45 deg)
    cmp #2
    beq _dlmc_w2        ; 2 -> +-2 every line (26 deg)
    cmp #1
    bne _dlmc_m3
    lda TEMP_VAL4       ; 1 -> +-1 every 2 lines (63 deg)
    and #1
    beq _dlmc_w1
    jmp _dlmc_ny
_dlmc_m3:
    lda TEMP_VAL4       ; 3 -> +-1 every 4 lines (76 deg)
    and #3
    bne _dlmc_ny
_dlmc_w1:
    lda lm_x1
    beq _dlmc_w1r
    dec lm_x1
_dlmc_w1r:
    lda lm_x2
    cmp #PLAY_W - 1
    bcs _dlmc_ny
    inc lm_x2
    jmp _dlmc_ny
_dlmc_w2:
    lda lm_x1
    cmp #2
    bcs _dlmc_w2l
    lda #0
    jmp _dlmc_w2ls
_dlmc_w2l:
    sec
    sbc #2
_dlmc_w2ls:
    sta lm_x1
    lda lm_x2
    clc
    adc #2
    cmp #PLAY_W
    bcc _dlmc_w2rs
    lda #PLAY_W - 1
_dlmc_w2rs:
    sta lm_x2
_dlmc_ny:
    inx
    jmp _dlmc_y

_dlm_disc:
    ; .byte 4, cy, cx_px, radius (1..15), mat
    iny
    lda (PTR2_LO), y
    sta lm_y            ; cy
    iny
    lda (PTR2_LO), y
    sta lm_cx           ; cx_px
    iny
    lda (PTR2_LO), y
    sta lm_rad          ; radius (1..15)
    iny
    lda (PTR2_LO), y
    sta lm_pe           ; mat
    iny
    sty lm_cnt

    ldx lm_rad
    lda lm_sq_tbl, x
    sta lm_r2           ; r^2
    lda #0
    sta lm_dy           ; dy = 0..radius
_dlmd_loop:
    ldx lm_dy
    lda lm_r2
    sec
    sbc lm_sq_tbl, x    ; rem = r^2 - dy^2
    sta TEMP_VAL4
    ldx lm_rad          ; find largest dx <= rad with dx^2 <= rem
_dlmd_sqrt:
    lda lm_sq_tbl, x
    cmp TEMP_VAL4
    bcc _dlmd_have_dx
    beq _dlmd_have_dx
    dex
    bne _dlmd_sqrt
_dlmd_have_dx:
    stx TEMP_VAL4
    lda lm_cx
    sec
    sbc TEMP_VAL4
    bcs +
    lda #0
+   sta lm_x1
    lda lm_cx
    clc
    adc TEMP_VAL4
    bcs _dlmd_clamp_r
    cmp #PLAY_W
    bcc +
_dlmd_clamp_r:
    lda #PLAY_W - 1
+   sta lm_x2
    lda lm_y
    sec
    sbc lm_dy
    tax
    jsr _lm_draw_px_span
    lda lm_dy
    beq _dlmd_next
    lda lm_y
    clc
    adc lm_dy
    tax
    jsr _lm_draw_px_span
_dlmd_next:
    inc lm_dy
    lda lm_dy
    cmp lm_rad
    bcc _dlmd_loop
    beq _dlmd_loop
    ldy lm_cnt
    jmp _dlm_loop

; Pixel-accurate BgCache span blitter with Apple II parity-matched color
; Preserves X (scanline), TEMP_VAL4, PTR2_LO/HI, lm_*
_lm_draw_px_span:
    cpx #CEILING_Y
    bcc _ldps_early_ret
    cpx #FLOOR_Y
    bcs _ldps_early_ret
    lda lm_x2
    cmp lm_x1
    bcs _ldps_bounds_ok
_ldps_early_ret:
    rts
_ldps_bounds_ok:
    stx TMP_ROW
    lda bg_row_lo, x
    sta PTR_LO
    lda bg_row_hi, x
    sta PTR_HI

    ldx lm_x1
    lda div7_table, x
    clc
    adc #2
    sta TMP_COL
    lda mod7_table, x
    sta TMP_SHIFT
    ldx lm_x2
    lda div7_table, x
    clc
    adc #2
    sta TEMP_VAL2
    lda mod7_table, x
    sta TEMP_VAL3

    ldy lm_pe
    lda lm_mat_mode, y
    beq _ldps_fill_on
    lda TMP_ROW
    and #1
    bne _ldps_fill_off
_ldps_fill_on:
    lda #$FF
    jmp _ldps_set_flag
_ldps_fill_off:
    lda #0
_ldps_set_flag:
    sta TMP_X

    lda TMP_COL
    sta TMP_Y
_ldps_col_loop:
    ldy TMP_Y
    cpy TEMP_VAL2
    beq _ldps_col_ok
    bcc _ldps_col_ok
    jmp _ldps_done
_ldps_col_ok:
    lda #$7F
    sta TMP_BYTE
    lda #0
    sta TMP_TILE

    cpy TMP_COL
    bne _ldps_chk_r
    ldx TMP_SHIFT
    lda TMP_BYTE
    and lm_left_mask, x
    sta TMP_BYTE
    lda TMP_TILE
    ora lm_rim_l, x
    sta TMP_TILE
_ldps_chk_r:
    cpy TEMP_VAL2
    bne _ldps_apply
    ldx TEMP_VAL3
    lda TMP_BYTE
    and lm_right_mask, x
    sta TMP_BYTE
    lda TMP_TILE
    ora lm_rim_r, x
    sta TMP_TILE

_ldps_apply:
    lda TMP_TILE
    and TMP_BYTE
    sta TMP_TILE

    lda TMP_X
    bne _ldps_get_pat
    lda #0
    jmp _ldps_have_pat
_ldps_get_pat:
    ldx lm_pe
    tya
    lsr
    bcs _ldps_odd_col
    lda lm_mat_even, x
    jmp _ldps_have_pat
_ldps_odd_col:
    lda lm_mat_odd, x
_ldps_have_pat:
    sta TEMP_VAL

    lda TMP_BYTE
    cmp #$7F
    bne _ldps_edge_blend
    lda TMP_TILE
    bne _ldps_edge_blend
    lda TEMP_VAL
    sta (PTR_LO), y
    jmp _ldps_next_col

_ldps_edge_blend:
    lda TMP_BYTE
    eor #$FF
    and (PTR_LO), y
    tax
    lda TEMP_VAL
    beq _ldps_keep_old_msb
    txa
    and #$7F
    tax
_ldps_keep_old_msb:
    lda TEMP_VAL
    and TMP_BYTE
    ora TMP_TILE
    sta TMP_BYTE
    txa
    ora TMP_BYTE
    ldx TEMP_VAL
    bpl _ldps_wr_edge
    ora #$80
_ldps_wr_edge:
    sta (PTR_LO), y

_ldps_next_col:
    inc TMP_Y
    jmp _ldps_col_loop
_ldps_done:
    ldx TMP_ROW
_ldps_ret:
    rts

lm_sq_tbl:      .byte 0, 1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144, 169, 196, 225
lm_left_mask:   .byte $7F, $7E, $7C, $78, $70, $60, $40
lm_right_mask:  .byte $01, $03, $07, $0F, $1F, $3F, $7F
lm_rim_l:       .byte $03, $06, $0C, $18, $30, $60, $40
lm_rim_r:       .byte $01, $03, $06, $0C, $18, $30, $60
; Materials 0..9: White, WhiteShade, Blue, BlueShade, Orange, GoldShade, Green, GreenShade, VioletShade, ArchCut
lm_mat_even:    .byte $FF, $FF, $D5, $D5, $AA, $AA, $2A, $2A, $55, $00
lm_mat_odd:     .byte $FF, $FF, $AA, $AA, $D5, $D5, $55, $55, $2A, $00
lm_mat_mode:    .byte 0,   1,   0,   1,   0,   1,   0,   1,   1,   0

; ===================================================================
; ARENA BORDERS, TILEMAP & HUD DRAWING
; ===================================================================
DrawOuterBorders:
    ; Top row (Y=0..7, all 40 cols) and Bottom Floor (Y=152..159, all 40 cols)
    ldx #0
    jsr _dob_hwall
    ldx #152
    jsr _dob_hwall

    ; Left wall (cols 0..1) and Right wall (cols 38..39) for Y=8..151
    ldx #8
_dob_vwall:
    lda hgr_lo, x
    sta PTR_LO
    lda hgr_hi, x
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    txa
    and #7
    asl
    tay
    lda tile_wall_gfx, y
    ldy #0
    sta (PTR_LO), y
    ldy #38
    sta (PTR_LO), y
    txa
    and #7
    asl
    tay
    iny
    lda tile_wall_gfx, y
    ldy #1
    sta (PTR_LO), y
    ldy #39
    sta (PTR_LO), y
    inx
    cpx #152
    bcc _dob_vwall
    rts

_dob_hwall:
    ; Input: X = start Y (8 lines high)
    lda #0
    sta TEMP_VAL
_dob_hw_l:
    txa
    tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    lda TEMP_VAL
    asl
    tay
    lda tile_wall_gfx, y
    sta TEMP_VAL2
    lda tile_wall_gfx + 1, y
    sta TEMP_VAL3
    ldy #0
-   lda TEMP_VAL2
    sta (PTR_LO), y
    iny
    lda TEMP_VAL3
    sta (PTR_LO), y
    iny
    cpy #40
    bcc -
    inx
    inc TEMP_VAL
    lda TEMP_VAL
    cmp #8
    bcc _dob_hw_l
    rts

FillTileRect:
    lda rect_r1
    sta TMP_ROW
_ftr_r:
    lda rect_c1
    sta TMP_COL
_ftr_c:
    ldx TMP_COL
    ldy TMP_ROW
    lda rect_type
    jsr SetTileAtColRow
    inc TMP_COL
    lda TMP_COL
    cmp rect_c2
    bcc _ftr_c
    beq _ftr_c
    inc TMP_ROW
    lda TMP_ROW
    cmp rect_r2
    bcc _ftr_r
    beq _ftr_r
    rts

GetTileAtColRow:
    ; X = col (0..19), Y = row (0..18). Returns A = tile ID (border outside 1..18 -> SOLID)
    cpy #1
    bcc _gt_solid
    cpy #19
    bcs _gt_solid
    cpx #1
    bcc _gt_solid
    cpx #19
    bcs _gt_solid
    lda row20_lo, y
    clc
    adc #<tilemap
    sta PTR2_LO
    lda row20_hi, y
    adc #>tilemap
    sta PTR2_HI
    txa
    tay
    lda (PTR2_LO), y
    rts
_gt_solid:
    lda #TILE_SOLID
    rts

SetTileAtColRow:
    ; X = col, Y = row, A = tile ID
    sta TEMP_VAL2
    cpy #19
    bcs +
    cpx #20
    bcs +
    lda row20_lo, y
    clc
    adc #<tilemap
    sta PTR2_LO
    lda row20_hi, y
    adc #>tilemap
    sta PTR2_HI
    txa
    tay
    lda TEMP_VAL2
    sta (PTR2_LO), y
+   rts

DrawAllTilesToBgCache:
    ldy #1
_datb_r:
    sty TMP_ROW
    ldx #1
_datb_c:
    stx TMP_COL
    ldy TMP_ROW
    jsr GetTileAtColRow
    beq +
    ldx TMP_COL
    ldy TMP_ROW
    jsr BlitTileToBgCache
+   ldx TMP_COL
    inx
    cpx #19
    bcc _datb_c
    ldy TMP_ROW
    iny
    cpy #19
    bcc _datb_r
    rts

BlitTileToBgCache:
    ; X = col (1..18), Y = row (1..18), A = tile ID (1..4)
    cmp #TILE_SOLID
    bne +
    lda #<tile_solid_gfx
    sta PTR2_LO
    lda #>tile_solid_gfx
    sta PTR2_HI
    jmp _btb_go
+   cmp #TILE_BREAK
    bne +
    lda #<tile_break_gfx
    sta PTR2_LO
    lda #>tile_break_gfx
    sta PTR2_HI
    jmp _btb_go
+   cmp #TILE_LADDER
    bne +
    lda #<tile_ladder_gfx
    sta PTR2_LO
    lda #>tile_ladder_gfx
    sta PTR2_HI
    jmp _btb_go
+   lda #<tile_break2_gfx
    sta PTR2_LO
    lda #>tile_break2_gfx
    sta PTR2_HI
_btb_go:
    txa
    asl
    sta TMP_BYTE        ; HGR screen byte = col * 2 (2..36)
    tya
    asl
    asl
    asl
    sta TMP_Y           ; Scanline = row * 8 (8..144)
    ldx #0              ; scanline offset 0..7
_btb_l:
    txa
    clc
    adc TMP_Y
    tay
    lda bg_row_lo, y
    sta PTR_LO
    lda bg_row_hi, y
    sta PTR_HI
    txa
    asl
    tay
    lda (PTR2_LO), y
    ldy TMP_BYTE
    sta (PTR_LO), y
    txa
    asl
    tay
    iny
    lda (PTR2_LO), y
    ldy TMP_BYTE
    iny
    sta (PTR_LO), y
    inx
    cpx #8
    bcc _btb_l
    rts

ShatterTile:
    ; X = col (1..18), Y = row (1..18)
    stx TMP_COL
    sty TMP_ROW
    lda #0
    jsr SetTileAtColRow

    ; Erase 2x8 tile in BgCache + Page 1 + Page 2
    lda TMP_COL
    asl
    sta TMP_BYTE        ; HGR screen byte 2..36
    lda TMP_ROW
    asl
    asl
    asl
    sta TMP_Y

    ldx #0
_sht_l:
    txa
    clc
    adc TMP_Y
    tay
    lda bg_row_lo, y
    sta PTR_LO
    lda bg_row_hi, y
    sta PTR_HI
    lda #0
    ldy TMP_BYTE
    sta (PTR_LO), y
    iny
    sta (PTR_LO), y

    ; Page 1
    txa
    clc
    adc TMP_Y
    tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    sta PTR_HI
    lda #0
    ldy TMP_BYTE
    sta (PTR_LO), y
    iny
    sta (PTR_LO), y

    ; Page 2
    lda PTR_HI
    clc
    adc #$20
    sta PTR_HI
    lda #0
    ldy TMP_BYTE
    sta (PTR_LO), y
    iny
    sta (PTR_LO), y

    inx
    cpx #8
    bcc _sht_l

    ; Award 100 pts + possibly drop powerup/bonus item
    sed
    lda score_b1
    clc
    adc #1
    sta score_b1
    lda score_b2
    adc #0
    sta score_b2
    cld
    jsr CheckUpdateHiScore
    jsr SetHudScoreDirty
    jsr PlayShatterSound

    ; Drop item ~50% on breakable blocks
    jsr NextRand
    and #1
    bne +
    lda TMP_BYTE
    ldy TMP_Y
    jsr SpawnRandomItem
+   rts

; ===================================================================
; HUD RENDERING (Y = 160..191 on DRAW_PAGE_OFF)
; Row 162: "1P:000000    <LOCATION>      HI:010000"
; Row 172: "STAGE 01/17                  TIME:100"
; Row 182: "x3  WPN:WIRE    SHLD  STOP"
; ===================================================================
DrawFullHUD:
    ; Row 1 (Y=162)
    lda #162
    sta TMP_Y
    lda #1
    sta TMP_COL
    lda #<str_p1_lbl
    sta STR_PTR_LO
    lda #>str_p1_lbl
    sta STR_PTR_HI
    jsr DrawString
    jsr DrawScoreOnPage

    lda #12
    sta TMP_COL
    ldx stage_num
    dex
    lda stage_name_ptrs_lo, x
    sta STR_PTR_LO
    lda stage_name_ptrs_hi, x
    sta STR_PTR_HI
    jsr DrawString

    lda #28
    sta TMP_COL
    lda #<str_hi_lbl
    sta STR_PTR_LO
    lda #>str_hi_lbl
    sta STR_PTR_HI
    jsr DrawString
    lda hi_b2
    jsr DrawBCDByte
    lda hi_b1
    jsr DrawBCDByte
    lda hi_b0
    jsr DrawBCDByte

    ; Row 2 (Y=172)
    lda #172
    sta TMP_Y
    lda #1
    sta TMP_COL
    lda #<str_stage_lbl_pre
    sta STR_PTR_LO
    lda #>str_stage_lbl_pre
    sta STR_PTR_HI
    jsr DrawString
    lda stage_num
    jsr DrawTwoDigits
    lda #'/'
    jsr DrawChar
    inc TMP_COL
    lda #NUM_STAGES
    jsr DrawTwoDigits

    lda #29
    sta TMP_COL
    lda #<str_time_lbl
    sta STR_PTR_LO
    lda #>str_time_lbl
    sta STR_PTR_HI
    jsr DrawString
    jsr DrawTimerOnPage

    ; Row 3 (Y=182)
    jsr DrawStatusOnPage
    rts

str_stage_lbl_pre: .text "STG ", 0

DrawScoreOnPage:
    lda #162
    sta TMP_Y
    lda #4
    sta TMP_COL
    lda score_b2
    jsr DrawBCDByte
    lda score_b1
    jsr DrawBCDByte
    lda score_b0
    jsr DrawBCDByte
    rts

DrawTimerOnPage:
    lda #172
    sta TMP_Y
    lda #34
    sta TMP_COL
    ; Convert stage_timer (0..120) to 3 decimal digits
    lda stage_timer
    ldx #'0'
_dt_100:
    cmp #100
    bcc +
    sbc #100
    inx
    jmp _dt_100
+   pha
    txa
    jsr DrawChar
    inc TMP_COL
    pla
    jsr DrawTwoDigits
    rts

DrawStatusOnPage:
    lda #182
    sta TMP_Y
    lda #1
    sta TMP_COL
    lda #<str_lives_lbl
    sta STR_PTR_LO
    lda #>str_lives_lbl
    sta STR_PTR_HI
    jsr DrawString
    lda lives
    clc
    adc #'0'
    jsr DrawChar

    lda #5
    sta TMP_COL
    ldx player_weapon
    lda wpn_name_lo, x
    sta STR_PTR_LO
    lda wpn_name_hi, x
    sta STR_PTR_HI
    jsr DrawString

    lda #13
    sta TMP_COL
    lda player_shield
    beq _dsop_no_sh
    lda #<str_shld_on
    sta STR_PTR_LO
    lda #>str_shld_on
    sta STR_PTR_HI
    jmp _dsop_s1
_dsop_no_sh:
    lda #<str_shld_off
    sta STR_PTR_LO
    lda #>str_shld_off
    sta STR_PTR_HI
_dsop_s1:
    jsr DrawString

    lda #19
    sta TMP_COL
    lda freeze_timer
    beq _dsop_no_frz
    lda #<str_frz_on
    sta STR_PTR_LO
    lda #>str_frz_on
    sta STR_PTR_HI
    jmp _dsop_s2
_dsop_no_frz:
    lda #<str_shld_off
    sta STR_PTR_LO
    lda #>str_shld_off
    sta STR_PTR_HI
_dsop_s2:
    jsr DrawString

    lda #34
    sta TMP_COL
    lda sfx_muted
    bne _dsop_muted
    lda #<str_sfx_on
    sta STR_PTR_LO
    lda #>str_sfx_on
    sta STR_PTR_HI
    jmp _dsop_s3
_dsop_muted:
    lda #<str_sfx_off
    sta STR_PTR_LO
    lda #>str_sfx_off
    sta STR_PTR_HI
_dsop_s3:
    jsr DrawString
    rts

DrawBCDByte:
    pha
    lsr
    lsr
    lsr
    lsr
    clc
    adc #'0'
    jsr DrawChar
    inc TMP_COL
    pla
    and #$0F
    clc
    adc #'0'
    jsr DrawChar
    inc TMP_COL
    rts

DrawTwoDigits:
    ; A = 0..99
    ldx #'0'
-   cmp #10
    bcc +
    sbc #10
    inx
    jmp -
+   pha
    txa
    jsr DrawChar
    inc TMP_COL
    pla
    clc
    adc #'0'
    jsr DrawChar
    inc TMP_COL
    rts

SetHudScoreDirty:
    lda hud_dirty_p1
    ora #1
    sta hud_dirty_p1
    lda hud_dirty_p2
    ora #1
    sta hud_dirty_p2
    rts
SetHudTimerDirty:
    lda hud_dirty_p1
    ora #2
    sta hud_dirty_p1
    lda hud_dirty_p2
    ora #2
    sta hud_dirty_p2
    rts
SetHudStatusDirty:
    lda hud_dirty_p1
    ora #4
    sta hud_dirty_p1
    lda hud_dirty_p2
    ora #4
    sta hud_dirty_p2
    rts

CheckUpdateHiScore:
    lda score_b2
    cmp hi_b2
    bcc _no_hi
    bne _set_hi
    lda score_b1
    cmp hi_b1
    bcc _no_hi
    bne _set_hi
    lda score_b0
    cmp hi_b0
    bcc _no_hi
_set_hi:
    lda score_b0
    sta hi_b0
    lda score_b1
    sta hi_b1
    lda score_b2
    sta hi_b2
_no_hi:
    rts

DrawString:
    ldy #0
-   lda (STR_PTR_LO), y
    beq +
    sty TEMP_VAL2
    jsr DrawChar
    inc TMP_COL
    ldy TEMP_VAL2
    iny
    bne -
+   rts

DrawChar:
    pha
    sec
    sbc #32
    cmp #59
    bcc +
    lda #0
+   sta PTR2_LO
    lda #0
    sta PTR2_HI
    asl PTR2_LO
    rol PTR2_HI
    asl PTR2_LO
    rol PTR2_HI
    asl PTR2_LO
    rol PTR2_HI
    lda PTR2_LO
    clc
    adc #<font_base_32
    sta PTR2_LO
    lda PTR2_HI
    adc #>font_base_32
    sta PTR2_HI

    ldx #0
_dch_l:
    txa
    clc
    adc TMP_Y
    tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    txa
    tay
    lda (PTR2_LO), y
    ldy TMP_COL
    sta (PTR_LO), y
    inx
    cpx #8
    bcc _dch_l
    pla
    rts

; ===================================================================
; CONTROLS (RESPONSIVE APPLE //e AKD KEYBOARD + OPTIONAL JOYSTICK)
; ===================================================================
ReadControls:
    lda #0
    sta player_dir
    sta player_vdir
    sta fire_requested

    lda fire_cooldown
    beq +
    dec fire_cooldown
+
    lda BTN0
    bmi _rc_btn
    lda BTN1
    bpl _rc_no_btn
_rc_btn:
    inc fire_requested
    lda joy_connected
    bne _rc_no_btn
    jsr ReadDualPaddles
    lda TEMP_VAL2
    cmp #15
    bcc _rc_no_btn      ; Ignore if Paddle 1 is 0/disconnected
    cmp #110
    bcs _rc_no_btn
    lda #1
    sta joy_connected
_rc_no_btn:
    lda joy_connected
    beq _rc_kbd
    jsr ReadDualPaddles
    lda TEMP_VAL
    cmp #35
    bcs +
    lda #1
    sta player_dir
    jmp _rc_jy
+   cmp #80
    bcc _rc_jy
    lda #2
    sta player_dir
_rc_jy:
    lda TEMP_VAL2
    cmp #35
    bcs +
    lda #1
    sta player_vdir
    jmp _rc_kbd
+   cmp #80
    bcc _rc_kbd
    lda #2
    sta player_vdir

_rc_kbd:
    lda KBD
    bmi _rc_new_key
    jmp _rc_chk_hold

_rc_new_key:
    bit KBDSTRB         ; Acknowledge strobe immediately

    cmp #$9B            ; ESC -> quit cleanly
    bne +
    lda #0
    sta game_running
    rts
+   cmp #$CD            ; 'M' -> toggle sound mute
    bne +
    jmp _rc_mute
+   cmp #$ED            ; 'm'
    bne +
    jmp _rc_mute
+
    ; Stage warp keys '1'..'9' and 'N'
    cmp #$B1
    bcc +
    cmp #$BA
    bcs +
    sec
    sbc #$B0
    sta stage_num
    jsr LoadStage
    rts
+   cmp #$CE            ; 'N'
    bne +
    jmp _rc_next_stg
+   cmp #$EE            ; 'n'
    bne +
    jmp _rc_next_stg
+
    ; Compact table scan for movement & fire keys (Zero branch-distance issues!)
    ; Action codes: 1=Left, 2=Right, 3=Up, 4=Down, 5=Fire
    ldx #0
_rc_scan:
    ldy rc_key_tbl, x
    beq _rc_unrec
    cmp rc_key_tbl, x
    beq _rc_matched
    inx
    bne _rc_scan
_rc_matched:
    lda rc_act_tbl, x
    cmp #1
    beq _rc_l
    cmp #2
    beq _rc_r
    cmp #3
    beq _rc_u
    cmp #4
    beq _rc_d
    jmp _rc_f

_rc_unrec:
    ; Unrecognized key: stop movement
    lda #0
    sta kbd_dir
    sta kbd_vdir
    sta kbd_hold
    jmp _rc_apply_kbd

_rc_mute:
    lda sfx_muted
    eor #1
    sta sfx_muted
    jsr SetHudStatusDirty
    jmp _rc_apply_kbd

_rc_next_stg:
    inc stage_num
    jsr LoadStage
    rts

_rc_l:
    lda kbd_dir
    cmp #1
    beq +
    lda #0
    sta kbd_hold
+   lda #1
    sta kbd_dir
    lda #0
    sta kbd_vdir
    lda #4
    sta kbd_coast
    jmp _rc_apply_kbd

_rc_r:
    lda kbd_dir
    cmp #2
    beq +
    lda #0
    sta kbd_hold
+   lda #2
    sta kbd_dir
    lda #0
    sta kbd_vdir
    lda #4
    sta kbd_coast
    jmp _rc_apply_kbd

_rc_u:
    lda #1
    sta kbd_vdir
    lda #0
    sta kbd_dir
    sta kbd_hold
    lda #4
    sta kbd_coast
    jmp _rc_apply_kbd

_rc_d:
    lda #2
    sta kbd_vdir
    lda #0
    sta kbd_dir
    sta kbd_hold
    lda #4
    sta kbd_coast
    jmp _rc_apply_kbd

_rc_f:
    inc fire_requested
    ; Keep current kbd_dir/kbd_vdir so Buster can run & shoot seamlessly!
    jmp _rc_apply_kbd

_rc_chk_hold:
    ; No new strobe: check hardware Apple //e Any-Key-Down ($C010 bit 7)
    lda is_apple2e
    beq _rc_legacy_coast
    lda KBDSTRB         ; Bit 7 = 1 if ANY key is physically held down!
    bmi _rc_still_held
    ; Key released -> instant arcade stop!
    lda #0
    sta kbd_dir
    sta kbd_vdir
    sta kbd_hold
    jmp _rc_apply_kbd

_rc_still_held:
    ; Smooth Vulcan rapid-fire when Space ($20) is held down
    lda player_weapon
    cmp #WPN_VULCAN
    bne _rc_apply_kbd
    lda KBD
    and #$7F
    cmp #$20
    bne _rc_apply_kbd
    inc fire_requested
    jmp _rc_apply_kbd

_rc_legacy_coast:
    lda kbd_coast
    beq _rc_stop_leg
    dec kbd_coast
    bne _rc_apply_kbd
_rc_stop_leg:
    lda #0
    sta kbd_dir
    sta kbd_vdir
    sta kbd_hold

_rc_apply_kbd:
    lda player_dir
    bne +
    lda kbd_dir
    sta player_dir
+   lda player_vdir
    bne +
    lda kbd_vdir
    sta player_vdir
+   lda player_dir
    beq _rc_rst_hold
    lda kbd_hold
    cmp #255
    bcs _rc_eval_fire
    inc kbd_hold
    jmp _rc_eval_fire
_rc_rst_hold:
    lda #0
    sta kbd_hold

_rc_eval_fire:
    lda fire_requested
    beq _rc_rel
    ; For Vulcan allow rapid-fire while held; other weapons require tap
    lda player_weapon
    cmp #WPN_VULCAN
    beq +
    lda fire_held
    bne _rc_done
+   lda #1
    sta fire_held
    lda fire_cooldown
    bne _rc_done
    jsr TriggerFire
    rts
_rc_rel:
    lda #0
    sta fire_held
_rc_done:
    rts

; Compact key-to-action table: Arrows, QWERTY (WASD), AZERTY (ZQSD), IJKL, Space/Return
rc_key_tbl:
    .byte $88,$C1,$E1,$D1,$F1,$CA,$EA   ; Left:  <- A a Q q J j
    .byte $95,$C4,$E4,$CC,$EC           ; Right: -> D d L l
    .byte $8B,$D7,$F7,$DA,$FA,$C9,$E9   ; Up:    ^  W w Z z I i
    .byte $8A,$D3,$F3,$CB,$EB           ; Down:  v  S s K k
    .byte $A0,$8D, 0                    ; Fire:  Space, Return, Terminator
rc_act_tbl:
    .byte 1,1,1,1,1,1,1
    .byte 2,2,2,2,2
    .byte 3,3,3,3,3,3,3
    .byte 4,4,4,4,4
    .byte 5,5

ReadDualPaddles:
    ldx #0
    stx TEMP_VAL
    stx TEMP_VAL2
    lda $C070
_rdp_l:
    lda $C064
    bpl +
    inc TEMP_VAL
+   lda $C065
    bpl +
    inc TEMP_VAL2
+   inx
    cpx #120
    bcc _rdp_l
    rts

TriggerFire:
    ; Determine allowed simultaneous slots
    lda player_weapon
    cmp #WPN_DOUBLE
    beq _tf_2slots
    cmp #WPN_VULCAN
    beq _tf_2slots
    lda #1
    jmp +
_tf_2slots:
    lda #2
+   sta TEMP_VAL

    ldx #0
_tf_find:
    lda wire_state, x
    beq _tf_launch
    inx
    cpx TEMP_VAL
    bcc _tf_find
    rts

_tf_launch:
    lda #WIRE_RISE
    sta wire_state, x
    lda #0
    sta wire_timer, x
    lda player_weapon
    cmp #WPN_VULCAN
    bne _tfw_not_v
    lda #1
    jmp _tfw_set_v
_tfw_not_v:
    lda #0
_tfw_set_v:
    sta wire_is_vulcan, x

    lda player_x
    clc
    adc #4
    sta wire_x, x
    lda player_y
    sec
    sbc #2
    cmp #CEILING_Y
    bcs +
    lda #CEILING_Y
+   sta wire_y, x
    lda player_y
    clc
    adc #PLAYER_H
    sta wire_base_y, x

    lda player_weapon
    cmp #WPN_VULCAN
    bne _tfw_cd_std
    lda #3
    sta fire_cooldown
    lda #5
    sta player_shoot_timer
    lda #3
    sta player_anim
    jsr PlayVulcanSound
    rts
_tfw_cd_std:
    lda #4
    sta fire_cooldown
    lda #5
    sta player_shoot_timer
    lda #3
    sta player_anim
    jsr PlayShootSound
    rts

; ===================================================================
; PLAYER PHYSICS, WALLS, LADDERS & SUPPORT
; ===================================================================
GetTileAtPlayXY:
    ; Input: TMP_X (0..251), TMP_Y (8..151). Output: A = tile ID, TEMP_VAL = col (1..18)
    ldx TMP_X
    lda div7_table, x
    lsr
    clc
    adc #1
    sta TEMP_VAL
    lda TMP_Y
    lsr
    lsr
    lsr
    tay
    ldx TEMP_VAL
    jmp GetTileAtColRow

IsSolidOrBreak:
    ; A = tile ID. Returns C=1 if SOLID/BREAK/BREAK2, C=0 otherwise
    cmp #TILE_SOLID
    beq +
    cmp #TILE_BREAK
    beq +
    cmp #TILE_BREAK2
    beq +
    clc
    rts
+   sec
    rts

UpdatePlayer:
    lda player_invinc_timer
    beq +
    dec player_invinc_timer
+
    lda player_shoot_timer
    beq +
    dec player_shoot_timer
    bne +
    lda #0
    sta player_anim
+
    lda player_on_ladder
    bne +
    jmp _up_not_ladder
+
    ; --- On Ladder ---
    lda player_dir
    beq _uol_vert
    lda player_y
    cmp #PLAYER_FLOOR_Y
    bcc _uol_chk_step
    lda #0
    sta player_on_ladder
    jmp _up_not_ladder
_uol_chk_step:
    lda player_dir
    cmp #1
    bne _uol_step_r
    lda player_x
    sec
    sbc #2
    jmp _uol_set_tx
_uol_step_r:
    lda player_x
    clc
    adc #PLAYER_W + 2
_uol_set_tx:
    sta TMP_X
    lda player_y
    clc
    adc #PLAYER_H + 1
    sta TMP_Y
    jsr GetTileAtPlayXY
    jsr IsSolidOrBreak
    bcc _uol_vert
    lda #0
    sta player_on_ladder
    jmp _up_not_ladder

_uol_vert:
    lda player_vdir
    bne +
    jmp _uol_idle
+   cmp #1
    bne _uol_down

    ; Climb UP
    lda player_y
    sec
    sbc #PLAYER_SPEED
    cmp #CEILING_Y
    bcs +
    lda #CEILING_Y
+   sta player_y
    jsr CycleClimbAnim

    lda player_x
    clc
    adc #7
    sta TMP_X
    lda player_y
    clc
    adc #13
    sta TMP_Y
    jsr GetTileAtPlayXY
    cmp #TILE_LADDER
    bne +
    jmp _uol_done
+

    ; Dismount at top of ladder onto row surface
    lda player_y
    clc
    adc #PLAYER_H
    and #$F8
    sec
    sbc #PLAYER_H
    sta player_y
    lda #0
    sta player_on_ladder
    sta player_anim
    rts

_uol_down:
    lda player_y
    clc
    adc #PLAYER_SPEED
    cmp #PLAYER_FLOOR_Y
    bcc +
    lda #PLAYER_FLOOR_Y
    sta player_y
    lda #0
    sta player_on_ladder
    sta player_anim
    rts
+   sta player_y
    jsr CycleClimbAnim
    ; Check if ground/ladder ended below feet
    lda player_x
    clc
    adc #7
    sta TMP_X
    lda player_y
    clc
    adc #PLAYER_H
    sta TMP_Y
    jsr GetTileAtPlayXY
    jsr IsSolidOrBreak
    bcc _uol_done
    lda player_y
    and #$F8
    sec
    sbc #0
    lda player_y
    clc
    adc #PLAYER_H
    and #$F8
    sec
    sbc #PLAYER_H
    sta player_y
    lda #0
    sta player_on_ladder
    sta player_anim
    rts

_uol_idle:
    lda player_shoot_timer
    bne _uol_done
    lda player_anim
    cmp #5
    beq _uol_done
    cmp #6
    beq _uol_done
    lda #5
    sta player_anim
_uol_done:
    rts

_up_not_ladder:
    lda player_vdir
    cmp #1
    beq _up_try_up
    cmp #2
    beq _up_try_dn
    jmp _up_walk

_up_try_up:
    lda player_x
    clc
    adc #7
    sta TMP_X
    lda player_y
    clc
    adc #10
    sta TMP_Y
    jsr GetTileAtPlayXY
    cmp #TILE_LADDER
    bne _up_walk
    jsr _snap_ladder
    bcs _up_walk
    lda #1
    sta player_on_ladder
    lda player_y
    sec
    sbc #PLAYER_SPEED
    sta player_y
    lda #5
    sta player_anim
    rts

_up_try_dn:
    lda player_x
    clc
    adc #7
    sta TMP_X
    lda player_y
    clc
    adc #PLAYER_H + 2
    sta TMP_Y
    jsr GetTileAtPlayXY
    cmp #TILE_LADDER
    bne _up_walk
    jsr _snap_ladder
    bcs _up_walk
    lda #1
    sta player_on_ladder
    lda player_y
    clc
    adc #PLAYER_SPEED
    sta player_y
    lda #5
    sta player_anim
    rts

_snap_ladder:
    ; TEMP_VAL = ladder col (1..18). Snap player_x if |diff| <= 12. Returns C=1 if too far
    ldx TEMP_VAL
    lda col14_table, x
    sta TEMP_VAL2
    sec
    sbc player_x
    bpl +
    eor #$FF
    clc
    adc #1
+   cmp #13
    bcs _sl_far
    lda TEMP_VAL2
    sta player_x
    clc
    rts
_sl_far:
    sec
    rts

_up_walk:
    lda player_dir
    bne +
    jmp _up_idle
+   cmp #1
    bne _up_right

    ; Walk Left (facing = 1): 2px pinpoint tap on frame 1, brisk 4px/frame sprint (EVEN X!) when held
    lda #1
    sta player_facing
    jsr _try_step_left2
    bcc +
    jmp _up_idle
+   lda kbd_hold
    cmp #2
    bcc _up_walk_anim
    jsr _try_step_left2
    jmp _up_walk_anim

_up_right:
    lda #0
    sta player_facing
    jsr _try_step_right2
    bcc +
    jmp _up_idle
+   lda kbd_hold
    cmp #2
    bcc _up_walk_anim
    jsr _try_step_right2
    jmp _up_walk_anim

_try_step_left2:
    ; Attempts a 2px step left. Returns C=0 if moved, C=1 if blocked
    lda player_x
    cmp #PLAYER_SPEED
    bcc _tsl_blk
    sec
    sbc #PLAYER_SPEED
    sta TMP_X
    lda player_y
    clc
    adc #10
    sta TMP_Y
    jsr GetTileAtPlayXY
    jsr IsSolidOrBreak
    bcs _tsl_blk
    lda TMP_X
    sta player_x
    clc
    rts
_tsl_blk:
    sec
    rts

_try_step_right2:
    ; Attempts a 2px step right. Returns C=0 if moved, C=1 if blocked
    lda player_x
    clc
    adc #PLAYER_SPEED
    cmp #PLAY_W - PLAYER_W + 1
    bcs _tsl_blk
    sta TEMP_VAL2
    clc
    adc #PLAYER_W - 1
    sta TMP_X
    lda player_y
    clc
    adc #10
    sta TMP_Y
    jsr GetTileAtPlayXY
    jsr IsSolidOrBreak
    bcs _tsl_blk
    lda TEMP_VAL2
    sta player_x
    clc
    rts

_up_walk_anim:
    lda player_shoot_timer
    bne _up_gravity
    inc player_walk_phase
    lda player_walk_phase
    lsr
    and #1
    clc
    adc #1
    sta player_anim
    jmp _up_gravity

_up_idle:
    lda player_shoot_timer
    bne _up_gravity
    lda #0
    sta player_anim

_up_gravity:
    lda player_y
    cmp #PLAYER_FLOOR_Y
    bcc +
    lda #PLAYER_FLOOR_Y
    sta player_y
    rts
+   ; Support check under feet (x+2 and x+11)
    lda player_y
    clc
    adc #PLAYER_H
    sta TMP_Y
    lda player_x
    clc
    adc #2
    sta TMP_X
    jsr GetTileAtPlayXY
    cmp #0
    bne _up_sup_ok
    lda player_x
    clc
    adc #11
    sta TMP_X
    jsr GetTileAtPlayXY
    cmp #0
    bne _up_sup_ok

    ; Fall down
    lda player_y
    clc
    adc #3
    cmp #PLAYER_FLOOR_Y
    bcc +
    lda #PLAYER_FLOOR_Y
+   sta player_y
_up_sup_ok:
    rts

CycleClimbAnim:
    inc player_climb_phase
    lda player_climb_phase
    lsr
    lsr
    and #1
    clc
    adc #5
    sta player_anim
    rts

RespawnPlayer:
    lda lives
    beq _rp_over
    dec lives
    jsr SetHudStatusDirty
    lda #118
    sta player_x
    lda #PLAYER_FLOOR_Y
    sta player_y
    lda #0
    sta player_anim
    sta player_on_ladder
    sta player_shoot_timer
    sta player_shield
    sta wire_state+0
    sta wire_state+1
    lda #90
    sta player_invinc_timer
    ; Reset timer if Time Over
    lda stage_timer
    bne +
    lda #100
    sta stage_timer
    jsr SetHudTimerDirty
+   rts
_rp_over:
    lda #0
    sta game_running
    rts

; ===================================================================
; WEAPONS UPDATE (Single / Double / Power Anchor / Vulcan)
; ===================================================================
UpdateWeapons:
    ldx #0
_uw_loop:
    stx OBJ_IDX
    lda wire_state, x
    bne +
    jmp _uw_next
+   cmp #WIRE_ANCHOR
    bne +
    jmp _uw_anchored
+
    ; Rising wire or Vulcan bolt
    lda wire_is_vulcan, x
    beq _uw_wire_rise
    lda wire_y, x
    sec
    sbc #VULCAN_SPEED
    sta wire_y, x
    clc
    adc #6
    sta wire_base_y, x
    jmp _uw_chk_ceil
_uw_wire_rise:
    lda wire_y, x
    sec
    sbc #WIRE_SPEED
    sta wire_y, x
_uw_chk_ceil:
    ; Ceiling hit?
    lda wire_y, x
    cmp #CEILING_Y
    bcs _uw_chk_tile
    lda #CEILING_Y
    sta wire_y, x
    jmp _uw_hit_solid

_uw_chk_tile:
    lda wire_x, x
    clc
    adc #3
    sta TMP_X
    lda wire_y, x
    sta TMP_Y
    jsr GetTileAtPlayXY
    cmp #TILE_SOLID
    beq _uw_hit_solid
    cmp #TILE_BREAK
    beq _uw_hit_break
    cmp #TILE_BREAK2
    beq _uw_hit_break
    jmp _uw_next

_uw_hit_break:
    ldx TEMP_VAL
    ldy TMP_Y
    tya
    lsr
    lsr
    lsr
    tay
    jsr ShatterTile
    ldx OBJ_IDX
    lda #WIRE_OFF
    sta wire_state, x
    jmp _uw_next

_uw_hit_solid:
    ldx OBJ_IDX
    lda wire_is_vulcan, x
    bne _uw_off
    lda player_weapon
    cmp #WPN_POWER
    bne _uw_off
    ; Anchor Power Wire!
    lda #WIRE_ANCHOR
    sta wire_state, x
    lda #75
    sta wire_timer, x
    jsr PlayAnchorSound
    jmp _uw_next
_uw_off:
    lda #WIRE_OFF
    sta wire_state, x
    jmp _uw_next

_uw_anchored:
    dec wire_timer, x
    bne _uw_next
    lda #WIRE_OFF
    sta wire_state, x

_uw_next:
    ldx OBJ_IDX
    inx
    cpx #MAX_WIRES
    bcs +
    jmp _uw_loop
+   rts

; ===================================================================
; TIMER, DYNAMITE, SPLASHES & ITEMS
; ===================================================================
UpdateTimer:
    lda freeze_timer
    beq +
    dec freeze_timer
    bne _ut_done
    jsr SetHudStatusDirty
    jmp _ut_done
+
    inc timer_sub_cnt
    lda timer_sub_cnt
    cmp #24             ; ~1 sec at ~24 FPS
    bcc _ut_done
    lda #0
    sta timer_sub_cnt
    lda stage_timer
    beq _ut_timeover
    dec stage_timer
    jsr SetHudTimerDirty
    lda stage_timer
    beq _ut_timeover
    cmp #11
    bcs _ut_done
    jsr PlayTickSound
    jmp _ut_done
_ut_timeover:
    ; Time ran out!
    jsr PlayDeathSound
    lda #35
    sta player_hit_timer
    lda #4
    sta player_anim
_ut_done:
    rts

UpdateDynamite:
    lda dynamite_timer
    beq _ud_done
    dec dynamite_timer
    and #3
    bne _ud_done
    ; Split one non-small ball
    ldx #0
-   lda ball_active, x
    beq +
    lda ball_size, x
    cmp #3
    bcs +
    stx OBJ_IDX
    jsr PopBubble
    rts
+   inx
    cpx #MAX_BALLS
    bcc -
    lda #0
    sta dynamite_timer
_ud_done:
    rts

UpdateSplashes:
    ldx #0
-   lda splash_timer, x
    beq +
    dec splash_timer, x
+   inx
    cpx #MAX_SPLASH
    bcc -
    rts

SpawnSplash:
    ; Input: A = X_rel center, Y = Y center
    pha
    tya
    sec
    sbc #6
    cmp #CEILING_Y
    bcs +
    lda #CEILING_Y
+   sta TEMP_VAL2
    pla
    tax
    lda div7_table, x
    clc
    adc #2
    cmp #36
    bcc +
    lda #36
+   sta TEMP_VAL3
    ldx #0
-   lda splash_timer, x
    beq +
    inx
    cpx #MAX_SPLASH
    bcc -
    ldx #0
+   lda #6
    sta splash_timer, x
    lda TEMP_VAL3
    sta splash_col_byte, x
    lda TEMP_VAL2
    sta splash_y, x
    rts

SpawnRandomItem:
    ; Input: A = HGR col_byte (2..36), Y = Y
    sty TEMP_VAL2
    and #$FE            ; Align to even byte col
    cmp #2
    bcs +
    lda #2
+   cmp #36
    bcc +
    lda #36
+   sta TEMP_VAL3
    ldx #0
-   lda item_active, x
    beq +
    inx
    cpx #MAX_ITEMS
    bcc -
    rts
+   lda #1
    sta item_active, x
    lda TEMP_VAL3
    sta item_col_byte, x
    lda TEMP_VAL2
    sta item_y, x
    lda #200
    sta item_timer, x
    jsr NextRand
    and #7
    sta item_type, x
    rts

UpdateItems:
    ldx #0
_ui_loop:
    stx OBJ_IDX
    lda item_active, x
    bne +
    jmp _ui_next
+   dec item_timer, x
    bne +
    lda #0
    sta item_active, x
    jmp _ui_next
+
    ; Gravity if not resting on floor or solid tile
    lda item_y, x
    cmp #FLOOR_Y - 12
    bcs +
    clc
    adc #12
    sta TMP_Y
    lda item_col_byte, x
    lsr                 ; screen col_byte/2 = tile col (1..18)
    tax
    lda TMP_Y
    lsr
    lsr
    lsr
    tay
    jsr GetTileAtColRow
    jsr IsSolidOrBreak
    ldx OBJ_IDX
    bcs +
    lda item_y, x
    clc
    adc #2
    cmp #FLOOR_Y - 12
    bcc _ui_set_y
    lda #FLOOR_Y - 12
_ui_set_y:
    sta item_y, x
+
    ; Check pickup vs player
    lda item_col_byte, x
    lsr
    tay
    lda col14_table, y  ; item X_rel (0..238)
    sta TEMP_VAL
    clc
    adc #14
    cmp player_x
    bcc _ui_next
    lda player_x
    clc
    adc #PLAYER_W
    cmp TEMP_VAL
    bcc _ui_next

    lda item_y, x
    clc
    adc #12
    cmp player_y
    bcc _ui_next
    lda player_y
    clc
    adc #PLAYER_H
    cmp item_y, x
    bcc _ui_next

    ; Collected!
    lda #0
    sta item_active, x
    lda item_type, x
    jsr ApplyItemEffect
_ui_next:
    ldx OBJ_IDX
    inx
    cpx #MAX_ITEMS
    bcc +
    rts
+   jmp _ui_loop

ApplyItemEffect:
    ; A = item type (0..7)
    cmp #ITEM_1UP
    bne _aie_sfx_norm
    pha
    jsr Play1UpSound
    pla
    jmp _aie_chk
_aie_sfx_norm:
    pha
    jsr PlayPowerupSound
    pla
_aie_chk:
    cmp #ITEM_DOUBLE
    bne +
    lda #WPN_DOUBLE
    sta player_weapon
    jmp _aie_stat
+   cmp #ITEM_POWER
    bne +
    lda #WPN_POWER
    sta player_weapon
    jmp _aie_stat
+   cmp #ITEM_VULCAN
    bne +
    lda #WPN_VULCAN
    sta player_weapon
    jmp _aie_stat
+   cmp #ITEM_DYNAMITE
    bne +
    lda #40
    sta dynamite_timer
    rts
+   cmp #ITEM_CLOCK
    bne +
    lda #140
    sta freeze_timer
    jmp _aie_stat
+   cmp #ITEM_SHIELD
    bne +
    lda #1
    sta player_shield
    jmp _aie_stat
+   cmp #ITEM_FRUIT
    bne +
    jsr Give1000Pts
    rts
+   ; ITEM_1UP
    lda lives
    cmp #9
    bcs _aie_done
    inc lives
_aie_stat:
    jsr SetHudStatusDirty
_aie_done:
    rts

Give1000Pts:
    sed
    lda score_b1
    clc
    adc #$10
    sta score_b1
    lda score_b2
    adc #0
    sta score_b2
    cld
    jsr CheckUpdateHiScore
    jsr SetHudScoreDirty
    rts

; ===================================================================
; BALL PHYSICS - 4-SIDED TILEMAP COLLISION + GRAVITY (FROZEN IF CLOCK ACTIVE)
; ===================================================================
UpdateBalls:
    lda freeze_timer
    beq +
    jmp _ub_exit
+

    ldx #0
_ub_loop:
    stx OBJ_IDX
    lda ball_active, x
    bne +
    jmp _ub_next
+
    ldy ball_size, x
    lda ball_widths, y
    sta cur_blit_w
    lda ball_heights, y
    sta cur_blit_h

    ; --- 1. HORIZONTAL MOVEMENT & WALL/BLOCK BOUNCE ---
    lda ball_vx, x
    bmi _ub_move_left

    ; Moving RIGHT (+2)
    lda ball_x, x
    clc
    adc #2
    sta TEMP_VAL2       ; new X candidate
    lda #PLAY_W
    sec
    sbc cur_blit_w
    cmp TEMP_VAL2
    bcs +
    sta ball_x, x
    lda #$FE
    sta ball_vx, x
    jmp _ub_vert
+   ; Check right-edge equator tile collision
    lda TEMP_VAL2
    clc
    adc cur_blit_w
    sec
    sbc #1
    sta TMP_X
    lda cur_blit_h
    lsr
    clc
    adc ball_y_int, x
    sta TMP_Y
    jsr GetTileAtPlayXY
    jsr IsSolidOrBreak
    ldx OBJ_IDX
    bcc +
    ldy TEMP_VAL        ; hit tile col
    lda col14_table, y
    sec
    sbc cur_blit_w
    sta ball_x, x
    lda #$FE
    sta ball_vx, x
    jmp _ub_vert
+   lda TEMP_VAL2
    sta ball_x, x
    jmp _ub_vert

_ub_move_left:
    lda ball_x, x
    cmp #2
    bcs +
    lda #0
    sta ball_x, x
    lda #2
    sta ball_vx, x
    jmp _ub_vert
+   sec
    sbc #2
    sta TEMP_VAL2
    sta TMP_X
    lda cur_blit_h
    lsr
    clc
    adc ball_y_int, x
    sta TMP_Y
    jsr GetTileAtPlayXY
    jsr IsSolidOrBreak
    ldx OBJ_IDX
    bcc +
    ldy TEMP_VAL
    iny
    lda col14_table, y  ; right pixel of struck tile
    sta ball_x, x
    lda #2
    sta ball_vx, x
    jmp _ub_vert
+   lda TEMP_VAL2
    sta ball_x, x

_ub_vert:
    ; --- 2. VERTICAL GRAVITY ---
    lda ball_y_int, x
    sta cur_old_y

    lda ball_vy_frac, x
    clc
    adc #GRAVITY_FRAC
    sta ball_vy_frac, x
    lda ball_vy_int, x
    adc #0
    ; Clamp downward terminal velocity to +6 so no tile tunneling
    bmi +
    cmp #6
    bcc +
    lda #6
+   sta ball_vy_int, x

    lda ball_y_frac, x
    clc
    adc ball_vy_frac, x
    sta ball_y_frac, x
    lda ball_y_int, x
    adc ball_vy_int, x
    sta ball_y_int, x

    ; Moving UP vs DOWN
    lda ball_vy_int, x
    bmi _ub_moving_up

    ; --- Moving DOWN: Floor check ---
    lda #FLOOR_Y
    sec
    sbc cur_blit_h
    cmp ball_y_int, x
    bcs _ub_down_tile
    sta ball_y_int, x
    jmp _ub_do_bounce

_ub_down_tile:
    ; Bottom pixel edge (old & new)
    lda ball_y_int, x
    clc
    adc cur_blit_h
    sec
    sbc #1
    lsr
    lsr
    lsr
    sta TMP_ROW         ; new_bot_row
    cmp #19
    bcc +
_ub_jmp_next:
    jmp _ub_next
+
    lda cur_old_y
    clc
    adc cur_blit_h
    sec
    sbc #1
    lsr
    lsr
    lsr
    cmp TMP_ROW
    beq _ub_jmp_next    ; Same tile row as last frame (prevents re-bouncing inside block)

    ; Check left-inner and right-inner bottom probes on TMP_ROW
    lda ball_x, x
    clc
    adc #3
    jsr _ub_chk_surface
    beq _ub_plat_top_hit

    ldx OBJ_IDX
    lda ball_x, x
    clc
    adc cur_blit_w
    sec
    sbc #4
    jsr _ub_chk_surface
    beq _ub_plat_top_hit
    jmp _ub_next

_ub_plat_top_hit:
    ldx OBJ_IDX
    lda TMP_ROW
    asl
    asl
    asl
    sec
    sbc cur_blit_h
    sta ball_y_int, x
_ub_do_bounce:
    lda #0
    sta ball_y_frac, x
    ldy ball_size, x
    lda ball_bounce_vy_hi, y
    sta ball_vy_int, x
    lda ball_bounce_vy_lo, y
    sta ball_vy_frac, x
    jsr PlayBounceSound
    jmp _ub_next

_ub_moving_up:
    ; Ceiling check
    lda ball_y_int, x
    cmp #CEILING_Y
    bcc _ub_ceil_hit
    cmp #$F0            ; Wrapped negative!
    bcs _ub_ceil_hit

    ; Underside of ANY solid/breakable tile check at top_row
    lsr
    lsr
    lsr
    sta TMP_ROW
    lda ball_x, x
    clc
    adc #3
    jsr _ub_chk_solid_any
    beq _ub_plat_bot_hit

    ldx OBJ_IDX
    lda ball_x, x
    clc
    adc cur_blit_w
    sec
    sbc #4
    jsr _ub_chk_solid_any
    beq _ub_plat_bot_hit
    jmp _ub_next

_ub_ceil_hit:
    ldx OBJ_IDX
    lda #CEILING_Y
    sta ball_y_int, x
    jmp _ub_reflect_dn

_ub_plat_bot_hit:
    ldx OBJ_IDX
    lda TMP_ROW
    clc
    adc #1
    asl
    asl
    asl
    sta ball_y_int, x
_ub_reflect_dn:
    lda #0
    sta ball_y_frac, x
    sta ball_vy_frac, x
    lda #1
    sta ball_vy_int, x
    jsr PlayBounceSound

_ub_next:
    ldx OBJ_IDX
    inx
    cpx #MAX_BALLS
    bcs _ub_exit
    jmp _ub_loop
_ub_exit:
    rts

_ub_chk_surface:
    ; A = X_rel probe, checks TMP_ROW is solid/break AND (TMP_ROW-1) is NOT solid/break -> Z=1
    tay
    lda div7_table, y
    lsr
    clc
    adc #1
    sta TEMP_VAL        ; col
    tax
    ldy TMP_ROW
    jsr GetTileAtColRow
    jsr IsSolidOrBreak
    bcc _ucs_no
    ; Also verify row above is open (top face)
    ldx TEMP_VAL
    ldy TMP_ROW
    dey
    jsr GetTileAtColRow
    jsr IsSolidOrBreak
    bcs _ucs_no
    lda #0
    rts
_ucs_no:
    lda #1
    rts

_ub_chk_solid_any:
    tay
    lda div7_table, y
    lsr
    clc
    adc #1
    tax
    ldy TMP_ROW
    jsr GetTileAtColRow
    jsr IsSolidOrBreak
    bcc _ucs_no
    lda #0
    rts

; ===================================================================
; COLLISION DETECTION (WIRES vs BALLS, PLAYER vs BALLS)
; ===================================================================
CheckCollisions:
    ; 1. Wires vs Balls
    ldx #0
_cc_w_loop:
    stx TEMP_VAL3       ; Active wire slot
    lda wire_state, x
    beq _cc_w_next
    ldy #0
_cc_wb_loop:
    sty OBJ_IDX
    lda ball_active, y
    beq _cc_wb_next

    ldx ball_size, y
    lda ball_widths, x
    sta cur_blit_w
    lda ball_heights, x
    sta cur_blit_h

    ldx TEMP_VAL3
    lda wire_x, x
    clc
    adc #6
    cmp ball_x, y
    bcc _cc_wb_next
    lda ball_x, y
    clc
    adc cur_blit_w
    cmp wire_x, x
    bcc _cc_wb_next

    lda ball_y_int, y
    clc
    adc cur_blit_h
    cmp wire_y, x
    bcc _cc_wb_next
    lda ball_y_int, y
    cmp wire_base_y, x
    bcs _cc_wb_next

    ; Wire hit ball OBJ_IDX!
    lda #WIRE_OFF
    sta wire_state, x
    jsr PopBubble
    jmp _cc_w_next
_cc_wb_next:
    ldy OBJ_IDX
    iny
    cpy #MAX_BALLS
    bcc _cc_wb_loop
_cc_w_next:
    ldx TEMP_VAL3
    inx
    cpx #MAX_WIRES
    bcc _cc_w_loop

    ; 2. Player vs Balls (slightly forgiving inner hitbox)
    lda player_invinc_timer
    bne _cc_done

    ldx #0
_cc_p_loop:
    stx OBJ_IDX
    lda ball_active, x
    beq _cc_p_next

    ldy ball_size, x
    lda ball_widths, y
    sta cur_blit_w
    lda ball_heights, y
    sta cur_blit_h

    lda player_x
    clc
    adc #PLAYER_W - 2
    cmp ball_x, x
    bcc _cc_p_next
    lda ball_x, x
    clc
    adc cur_blit_w
    sec
    sbc #2
    cmp player_x
    bcc _cc_p_next

    lda player_y
    clc
    adc #PLAYER_H - 2
    cmp ball_y_int, x
    bcc _cc_p_next
    lda ball_y_int, x
    clc
    adc cur_blit_h
    sec
    sbc #2
    cmp player_y
    bcc _cc_p_next

    ; Player touched ball! Check Shield first!
    lda player_shield
    beq _cc_player_hurt
    lda #0
    sta player_shield
    lda #45
    sta player_invinc_timer
    jsr SetHudStatusDirty
    jsr PopBubble
    rts

_cc_player_hurt:
    jsr PlayDeathSound
    lda #38
    sta player_hit_timer
    lda #4
    sta player_anim
    rts

_cc_p_next:
    ldx OBJ_IDX
    inx
    cpx #MAX_BALLS
    bcc _cc_p_loop
_cc_done:
    rts

; ===================================================================
; POP & SPLIT BUBBLE + ITEM DROP + SPLASH
; ===================================================================
PopBubble:
    ldx OBJ_IDX
    ldy ball_size, x
    jsr PlayPopSound
    ldx OBJ_IDX

    ; Score + Spawn Pop Splash at ball center
    ldy ball_size, x
    sed
    lda score_b1
    clc
    adc ball_split_pts, y
    sta score_b1
    lda score_b2
    adc #0
    sta score_b2
    cld
    jsr CheckUpdateHiScore
    jsr SetHudScoreDirty

    lda ball_heights, y
    lsr
    clc
    adc ball_y_int, x
    tay                 ; Center Y
    ldx OBJ_IDX
    lda ball_x, x
    clc
    adc #4
    jsr SpawnSplash

    ; Check if Small (size == 3) -> disappears
    ldx OBJ_IDX
    lda ball_size, x
    cmp #3
    bne _pb_split

    lda #0
    sta ball_active, x
    dec active_balls_cnt
    bne _pb_end
    lda #45
    sta stage_clear_timer
_pb_end:
    rts

_pb_split:
    ; Chance to drop power-up (~25% on XL/L/M split)
    jsr NextRand
    and #3
    bne +
    ldx OBJ_IDX
    ldy ball_x, x
    lda div7_table, y
    clc
    adc #2
    ldy ball_y_int, x
    jsr SpawnRandomItem
+
    ldx OBJ_IDX
    inc ball_size, x    ; Next smaller size (0->1->2->3)
    lda #$FE            ; -2 Left
    sta ball_vx, x
    lda #$FD            ; Pop up (-3.5)
    sta ball_vy_int, x
    lda #$80
    sta ball_vy_frac, x

    ; Allocate second child
    ldy #0
-   lda ball_active, y
    beq _pb_child2
    iny
    cpy #MAX_BALLS
    bcc -
    rts

_pb_child2:
    ldx OBJ_IDX
    lda #1
    sta ball_active, y
    lda ball_size, x
    sta ball_size, y
    lda ball_color, x
    sta ball_color, y
    lda ball_x, x
    clc
    adc #4
    cmp #PLAY_W - 14
    bcc +
    lda ball_x, x
+   sta ball_x, y
    lda ball_y_int, x
    sta ball_y_int, y
    lda #0
    sta ball_y_frac, y
    lda #$FD
    sta ball_vy_int, y
    lda #$80
    sta ball_vy_frac, y
    lda #2              ; +2 Right
    sta ball_vx, y
    lda #0
    sta p1_b_drawn, y
    sta p2_track + OFF_B_DRAWN, y
    inc active_balls_cnt
    rts

; ===================================================================
; UNIFIED DOUBLE-BUFFERED DIRTY-RECT RENDERER
; ===================================================================
RenderFrame:
    lda DRAW_PAGE_OFF
    beq _rf_tb0
    lda #TRACK_STRIDE
    jmp _rf_set_tb
_rf_tb0:
    lda #0
_rf_set_tb:
    sta cur_track_base

    ; 1. Update dirty HUD on this page
    lda cur_track_base
    bne _rf_hud_p2
    lda hud_dirty_p1
    beq _rf_erase
    jsr _rf_do_hud
    lda #0
    sta hud_dirty_p1
    jmp _rf_erase
_rf_hud_p2:
    lda hud_dirty_p2
    beq _rf_erase
    jsr _rf_do_hud
    lda #0
    sta hud_dirty_p2

_rf_erase:
    ; --- Erase Player ---
    ldx cur_track_base
    lda p1_track + OFF_P_DRAWN, x
    beq +
    lda p1_track + OFF_P_X, x
    sta TMP_X
    lda p1_track + OFF_P_Y, x
    sta TMP_Y
    lda #3
    sta TEMP_BYTES
    lda #PLAYER_H
    sta TEMP_LINES
    jsr RestoreRectPage
    ldx cur_track_base
    lda #0
    sta p1_track + OFF_P_DRAWN, x
+
    ; --- Erase Wires (2 slots) ---
    ldy #0
_rf_ew:
    sty OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda p1_track + OFF_W_DRAWN, x
    beq +
    lda p1_track + OFF_W_X, x
    sta TMP_X
    lda p1_track + OFF_W_Y, x
    sta TMP_Y
    lda p1_track + OFF_W_BY, x
    sec
    sbc TMP_Y
    beq +
    sta TEMP_LINES
    lda #2
    sta TEMP_BYTES
    jsr RestoreRectPage
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #0
    sta p1_track + OFF_W_DRAWN, x
+   ldy OBJ_IDX
    iny
    cpy #MAX_WIRES
    bcc _rf_ew

    ; --- Erase Items (2 slots) ---
    ldy #0
_rf_ei:
    sty OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda p1_track + OFF_I_DRAWN, x
    beq +
    lda p1_track + OFF_I_COL, x
    sta TMP_COL
    lda p1_track + OFF_I_Y, x
    sta TMP_Y
    lda #2
    sta TEMP_BYTES
    lda #12
    sta TEMP_LINES
    jsr RestoreColRectPage
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #0
    sta p1_track + OFF_I_DRAWN, x
+   ldy OBJ_IDX
    iny
    cpy #MAX_ITEMS
    bcc _rf_ei

    ; --- Erase Splashes (2 slots) ---
    ldy #0
_rf_es:
    sty OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda p1_track + OFF_S_DRAWN, x
    beq +
    lda p1_track + OFF_S_COL, x
    sta TMP_COL
    lda p1_track + OFF_S_Y, x
    sta TMP_Y
    lda #2
    sta TEMP_BYTES
    lda #12
    sta TEMP_LINES
    jsr RestoreColRectPage
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #0
    sta p1_track + OFF_S_DRAWN, x
+   ldy OBJ_IDX
    iny
    cpy #MAX_SPLASH
    bcc _rf_es

    ; --- Erase Balls (16 slots) ---
    ldy #0
_rf_eb:
    sty OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda p1_track + OFF_B_DRAWN, x
    beq +
    lda p1_track + OFF_B_X, x
    sta TMP_X
    lda p1_track + OFF_B_Y, x
    sta TMP_Y
    ldy p1_track + OFF_B_SIZE, x
    lda ball_clear_bytes, y
    sta TEMP_BYTES
    lda ball_heights, y
    sta TEMP_LINES
    jsr RestoreRectPage
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #0
    sta p1_track + OFF_B_DRAWN, x
+   ldy OBJ_IDX
    iny
    cpy #MAX_BALLS
    bcc _rf_eb

    ; === DRAW CURRENT FRAME OBJECTS ===
    ; --- Draw Wires ---
    ldy #0
_rf_dw:
    sty OBJ_IDX
    lda wire_state, y
    beq _rf_dw_next
    jsr DrawWireSlot
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #1
    sta p1_track + OFF_W_DRAWN, x
    lda wire_x, y
    sta p1_track + OFF_W_X, x
    lda wire_y, y
    sta p1_track + OFF_W_Y, x
    lda wire_base_y, y
    sta p1_track + OFF_W_BY, x
_rf_dw_next:
    ldy OBJ_IDX
    iny
    cpy #MAX_WIRES
    bcc _rf_dw

    ; --- Draw Items (blink near expiry) ---
    ldy #0
_rf_di:
    sty OBJ_IDX
    lda item_active, y
    beq _rf_di_next
    lda item_timer, y
    cmp #45
    bcs +
    and #2
    bne _rf_di_next
+   jsr DrawItemSlot
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #1
    sta p1_track + OFF_I_DRAWN, x
    lda item_col_byte, y
    sta p1_track + OFF_I_COL, x
    lda item_y, y
    sta p1_track + OFF_I_Y, x
_rf_di_next:
    ldy OBJ_IDX
    iny
    cpy #MAX_ITEMS
    bcc _rf_di

    ; --- Draw Splashes ---
    ldy #0
_rf_ds:
    sty OBJ_IDX
    lda splash_timer, y
    beq _rf_ds_next
    jsr DrawSplashSlot
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #1
    sta p1_track + OFF_S_DRAWN, x
    lda splash_col_byte, y
    sta p1_track + OFF_S_COL, x
    lda splash_y, y
    sta p1_track + OFF_S_Y, x
_rf_ds_next:
    ldy OBJ_IDX
    iny
    cpy #MAX_SPLASH
    bcc _rf_ds

    ; --- Draw Player ---
    lda player_invinc_timer
    beq +
    and #2
    bne _rf_skip_p
+   jsr DrawPlayer
    ldx cur_track_base
    lda #1
    sta p1_track + OFF_P_DRAWN, x
    lda player_x
    sta p1_track + OFF_P_X, x
    lda player_y
    sta p1_track + OFF_P_Y, x
_rf_skip_p:

    ; --- Draw Balls ---
    ldy #0
_rf_db:
    sty OBJ_IDX
    lda ball_active, y
    beq _rf_db_next
    ldx OBJ_IDX
    jsr DrawSingleBall
    ldy OBJ_IDX
    tya
    clc
    adc cur_track_base
    tax
    lda #1
    sta p1_track + OFF_B_DRAWN, x
    lda ball_size, y
    sta p1_track + OFF_B_SIZE, x
    lda TMP_X           ; DrawSingleBall places exact parity-locked draw_x in TMP_X!
    sta p1_track + OFF_B_X, x
    lda ball_y_int, y
    sta p1_track + OFF_B_Y, x
_rf_db_next:
    ldy OBJ_IDX
    iny
    cpy #MAX_BALLS
    bcc _rf_db
    rts

_rf_do_hud:
    pha
    and #1
    beq +
    jsr DrawScoreOnPage
+   pla
    pha
    and #2
    beq +
    jsr DrawTimerOnPage
+   pla
    and #4
    beq +
    jsr DrawStatusOnPage
+   rts

; ===================================================================
; FAST BgCache DIRTY-RECT RESTORATION PRIMITIVES
; ===================================================================
RestoreRectPage:
    ; Inputs: TMP_X (0..251), TMP_Y (8..151), TEMP_BYTES, TEMP_LINES
    ldx TMP_X
    lda div7_table, x
    clc
    adc #2
    sta TMP_COL
RestoreColRectPage:
    ; Inputs: TMP_COL (2..37), TMP_Y, TEMP_BYTES, TEMP_LINES
    ldx #0
_rcrp_line:
    txa
    clc
    adc TMP_Y
    cmp #FLOOR_Y
    bcs _rcrp_done
    cmp #CEILING_Y
    bcc _rcrp_next
    tay
    lda bg_row_lo, y
    sta PTR2_LO
    lda bg_row_hi, y
    sta PTR2_HI
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI

    ldy TMP_COL
    lda TEMP_BYTES
    sta TEMP_VAL2
_rcrp_byte:
    cpy #38
    bcs _rcrp_next
    lda (PTR2_LO), y
    sta (PTR_LO), y
    iny
    dec TEMP_VAL2
    bne _rcrp_byte

_rcrp_next:
    inx
    cpx TEMP_LINES
    bcc _rcrp_line
_rcrp_done:
    rts

; ===================================================================
; SPRITE BLITTERS (PLAYER, BALLS, WIRES, ITEMS, SPLASH)
; ===================================================================
DrawPlayer:
    lda player_anim
    cmp #3
    bcc _dp_walk_pose
    clc
    adc #1              ; 3->4 (shoot), 4->5 (hit), 5->6 (climb1), 6->7 (climb2)
    tay
    jmp _dp_go
_dp_walk_pose:
    ldy #0
    lda player_facing
    beq +
    ldy #2
+   lda player_anim
    cmp #2
    bne _dp_go
    iny
_dp_go:
    lda player_pose_lo, y
    sta SRC_LO
    lda player_pose_hi, y
    sta SRC_HI

    ldx player_x
    lda div7_table, x
    clc
    adc #2
    sta TMP_COL
    lda mod7_table, x
    sta TMP_SHIFT
    lda player_y
    sta TMP_Y
    lda #PLAYER_H
    sta TEMP_LINES
    lda #$80
    sta sh_pal
    lda #1
    sta sh_mask_on      ; Crisp 1px black arcade outline around Buster!
    jsr BlitShifted2ByteSprite
    lda #0
    sta sh_mask_on

    ; Shield barrier sparkles when active
    lda player_shield
    beq _dp_done
    lda FRAME_CNT
    and #2
    bne _dp_done
    ldx #0
_dp_sh_l:
    txa
    clc
    adc player_y
    cmp #FLOOR_Y
    bcs _dp_sh_n
    tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    ldy TMP_COL
    cpy #38
    bcs _dp_sh_n
    lda (PTR_LO), y
    ora #$81
    sta (PTR_LO), y
_dp_sh_n:
    inx
    inx
    inx
    inx
    cpx #PLAYER_H
    bcc _dp_sh_l
_dp_done:
    rts

DrawSingleBall:
    ; Input: X = ball slot index. Leaves parity-adjusted draw X in TMP_X!
    lda ball_color, x
    cmp #1              ; Blue -> Force ODD X, palette $80
    beq _dsb_blue
    cmp #2              ; Green -> Force EVEN X, mask $7F
    beq _dsb_green

    ; Orange -> Force EVEN X, mask $FF
    lda ball_x, x
    and #$FE
    sta TMP_X
    lda #$FF
    sta cur_color_mask
    jmp _dsb_setup

_dsb_blue:
    lda ball_x, x
    ora #$01
    cmp #PLAY_W
    bcc +
    lda #PLAY_W - 1
+   sta TMP_X
    lda #$FF
    sta cur_color_mask
    jmp _dsb_setup

_dsb_green:
    lda ball_x, x
    and #$FE
    sta TMP_X
    lda #$7F
    sta cur_color_mask

_dsb_setup:
    lda ball_y_int, x
    sta TMP_Y
    ldy ball_size, x
    lda ball_clear_bytes, y
    sta cur_blit_w
    lda ball_heights, y
    sta cur_blit_h
    lda ball_spr_lo, y
    sta SRC_LO
    lda ball_spr_hi, y
    sta SRC_HI

    cpy #3
    bcs +
    jmp _dsb_dynamic    ; Sizes 0 (XL), 1 (L), 2 (M): fast runtime <=3-bit shift!
+

    ; Sizes 2 (M) & 3 (S): ultra-fast pre-shifted table blit!
    lda ball_mult_lo, y
    sta _dbb_mul_smc + 1
    lda ball_mult_hi, y
    sta _dbb_mul_smc + 2
    lda ball_shf_lo_ptr_l, y
    sta _dbs_lo_smc + 1
    lda ball_shf_lo_ptr_h, y
    sta _dbs_lo_smc + 2
    lda ball_shf_hi_ptr_l, y
    sta _dbs_hi_smc + 1
    lda ball_shf_hi_ptr_h, y
    sta _dbs_hi_smc + 2

    ldx TMP_X
    lda div7_table, x
    clc
    adc #2
    sta TMP_COL
    lda mod7_table, x
    tax
_dbs_lo_smc:
    lda $FFFF, x
    clc
    adc SRC_LO
    sta PTR2_LO
_dbs_hi_smc:
    lda $FFFF, x
    adc SRC_HI
    sta PTR2_HI

    ; Generic N-byte x H-line blitter
    ldx #0
_dbb_row:
    txa
    clc
    adc TMP_Y
    cmp #FLOOR_Y
    bcs _dbb_next_row
    cmp #CEILING_Y
    bcc _dbb_next_row
    tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI

_dbb_mul_smc:
    lda $FFFF, x
    sta TEMP_VAL2       ; sprite row byte index
    lda cur_blit_w
    sta TEMP_VAL3
    lda TMP_COL
    sta TEMP_VAL4

_dbb_col:
    ldy TEMP_VAL2
    lda (PTR2_LO), y
    beq +               ; Transparent byte -> skip!
    and cur_color_mask
    ldy TEMP_VAL4
    cpy #38
    bcs +
    sta (PTR_LO), y
+   inc TEMP_VAL2
    inc TEMP_VAL4
    dec TEMP_VAL3
    bne _dbb_col

_dbb_next_row:
    inx
    cpx cur_blit_h
    bcc _dbb_row
    rts

; Fast Runtime-Shifted Blitter for XL (4->5 bytes) & L (3->4 bytes) balls
; Uses <=3 shifts (left for shift 0..3, right for shift 4..6) for max speed!
_dsb_dynamic:
    lda cur_blit_w
    sec
    sbc #1
    sta cur_src_w       ; 4 for XL, 3 for L

    ldx TMP_X
    lda div7_table, x
    clc
    adc #2
    sta TMP_COL
    lda mod7_table, x
    sta TMP_SHIFT

    lda #0
    sta TEMP_VAL2       ; source offset (advances by cur_src_w each row)
    ldx #0              ; row counter 0..cur_blit_h-1
_dsbd_row:
    txa
    clc
    adc TMP_Y
    cmp #FLOOR_Y
    bcc +
    jmp _dsbd_skip
+   cmp #CEILING_Y
    bcs +
    jmp _dsbd_skip
+   tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI

    ; Clear 5-byte shift buffer
    lda #0
    sta sh_row+0
    sta sh_row+1
    sta sh_row+2
    sta sh_row+3
    sta sh_row+4

    lda TMP_SHIFT
    cmp #4
    bcs _dsbd_load_r

    ; Shift 0..3: load into sh_row[0..src_w-1] and shift LEFT TMP_SHIFT times
    ldy TEMP_VAL2
    lda (SRC_LO), y
    sta sh_row+0
    iny
    lda (SRC_LO), y
    sta sh_row+1
    lda cur_src_w
    cmp #3
    bcc +
    iny
    lda (SRC_LO), y
    sta sh_row+2
    lda cur_src_w
    cmp #4
    bcc +
    iny
    lda (SRC_LO), y
    sta sh_row+3
+   ldy TMP_SHIFT
    bne _dsbd_shl
    jmp _dsbd_blit
_dsbd_shl:
    asl sh_row+4
    lda sh_row+3
    asl
    bpl +
    inc sh_row+4
    and #$7F
+   sta sh_row+3
    lda sh_row+2
    asl
    bpl +
    inc sh_row+3
    and #$7F
+   sta sh_row+2
    lda sh_row+1
    asl
    bpl +
    inc sh_row+2
    and #$7F
+   sta sh_row+1
    lda sh_row+0
    asl
    bpl +
    inc sh_row+1
    and #$7F
+   sta sh_row+0
    dey
    bne _dsbd_shl
    jmp _dsbd_blit

_dsbd_load_r:
    ; Shift 4..6: load into sh_row[1..src_w] and shift RIGHT (7 - TMP_SHIFT) times!
    ldy TEMP_VAL2
    lda (SRC_LO), y
    sta sh_row+1
    iny
    lda (SRC_LO), y
    sta sh_row+2
    lda cur_src_w
    cmp #3
    bcc +
    iny
    lda (SRC_LO), y
    sta sh_row+3
    lda cur_src_w
    cmp #4
    bcc +
    iny
    lda (SRC_LO), y
    sta sh_row+4
+   lda #7
    sec
    sbc TMP_SHIFT
    tay                 ; 1..3 right shifts!
_dsbd_shr:
    lsr sh_row+0
    lsr sh_row+1
    bcc +
    lda sh_row+0
    ora #$40
    sta sh_row+0
+   lsr sh_row+2
    bcc +
    lda sh_row+1
    ora #$40
    sta sh_row+1
+   lsr sh_row+3
    bcc +
    lda sh_row+2
    ora #$40
    sta sh_row+2
+   lsr sh_row+4
    bcc +
    lda sh_row+3
    ora #$40
    sta sh_row+3
+   dey
    bne _dsbd_shr

_dsbd_blit:
    ; Blit cur_blit_w bytes from sh_row[0..] to (PTR_LO), TMP_COL+k
    stx TEMP_VAL3       ; preserve row counter X
    ldx #0
    ldy TMP_COL
_dsbd_bcol:
    lda sh_row, x
    beq +
    cpy #38
    bcs +
    ora #$80
    and cur_color_mask
    sta (PTR_LO), y
+   iny
    inx
    cpx cur_blit_w
    bcc _dsbd_bcol
    ldx TEMP_VAL3

_dsbd_skip:
    lda TEMP_VAL2
    clc
    adc cur_src_w
    sta TEMP_VAL2
    inx
    cpx cur_blit_h
    bcs +
    jmp _dsbd_row
+   rts

DrawWireSlot:
    ; Input: Y = wire slot index
    sty TEMP_VAL4
    ldx wire_x, y
    lda div7_table, x
    clc
    adc #2
    sta TMP_COL
    lda mod7_table, x
    sta TMP_SHIFT
    lda wire_y, y
    sta TMP_Y

    lda wire_is_vulcan, y
    beq _dws_harpoon

    ; Draw Vulcan twin missile (6 rows x 2 bytes shifted)
    lda #<spr_vulcan_shot
    sta SRC_LO
    lda #>spr_vulcan_shot
    sta SRC_HI
    lda #$80
    sta sh_pal
    lda #0
    sta sh_mask_on
    lda #6
    sta TEMP_LINES
    jmp BlitShifted2ByteSprite

_dws_harpoon:
    lda #0
    sta sh_mask_on
    lda wire_state, y
    cmp #WIRE_ANCHOR
    bne _dws_tip
    lda #<spr_grapple_claw
    sta SRC_LO
    lda #>spr_grapple_claw
    sta SRC_HI
    lda #$80
    jmp _dws_h_go
_dws_tip:
    lda #<spr_harpoon_tip
    sta SRC_LO
    lda #>spr_harpoon_tip
    sta SRC_HI
    lda #$00
_dws_h_go:
    sta sh_pal
    lda #8
    sta TEMP_LINES
    jsr BlitShifted2ByteSprite

    ; Now draw Animated Zigzag Cable from wire_y + 8 down to wire_base_y
    ldy TEMP_VAL4
    lda wire_y, y
    clc
    adc #8
    sta TMP_Y
    lda wire_base_y, y
    sta TEMP_VAL2

    lda TMP_SHIFT
    asl
    asl
    asl                 ; shift * 8 = base into harpoon_zigzag_tbl (each shift = 4 rows * 2 bytes)
    sta TEMP_VAL3

    ldx TMP_Y
_dws_cab:
    cpx TEMP_VAL2
    bcs _dws_done
    cpx #FLOOR_Y
    bcs _dws_done
    lda hgr_lo, x
    sta PTR_LO
    lda hgr_hi, x
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI

    txa
    clc
    adc FRAME_CNT
    and #3
    asl
    clc
    adc TEMP_VAL3
    tay                 ; offset in harpoon_zigzag_tbl

    lda harpoon_zigzag_tbl, y
    beq +
    sta TEMP_VAL
    tya
    pha
    ldy TMP_COL
    cpy #38
    bcs _dws_c_sk1
    lda (PTR_LO), y
    ora TEMP_VAL
    sta (PTR_LO), y
_dws_c_sk1:
    pla
    tay
+   lda harpoon_zigzag_tbl + 1, y
    beq _dws_cnext
    ldy TMP_COL
    iny
    cpy #38
    bcs _dws_cnext
    ora (PTR_LO), y
    sta (PTR_LO), y
_dws_cnext:
    inx
    jmp _dws_cab
_dws_done:
    rts

; Dynamically shifts unshifted 2-byte x TEMP_LINES sprite by TMP_SHIFT (0..6) and OR-blits to HGR
; Preserves TMP_COL, TMP_Y, TMP_SHIFT, TEMP_VAL4
BlitShifted2ByteSprite:
    ldx #0
_bs2_row:
    txa
    clc
    adc TMP_Y
    cmp #CEILING_Y
    bcs +
    jmp _bs2_next
+   cmp #FLOOR_Y
    bcc +
    jmp _bs2_next
+   tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI

    txa
    asl
    tay
    lda (SRC_LO), y
    and #$7F
    sta sh_b0
    iny
    lda (SRC_LO), y
    and #$7F
    sta sh_b1
    lda #0
    sta sh_b2

    ldy TMP_SHIFT
    beq _bs2_blit
_bs2_sh:
    asl sh_b2
    lda sh_b1
    asl
    bpl +
    inc sh_b2
    and #$7F
+   sta sh_b1
    lda sh_b0
    asl
    bpl +
    inc sh_b1
    and #$7F
+   sta sh_b0
    dey
    bne _bs2_sh

_bs2_blit:
    lda sh_mask_on
    bne _bs2_masked

    ; Fast additive OR-blit (weapons / harpoon / vulcan)
    ldy TMP_COL
    lda sh_b0
    beq _bs2_c1
    cpy #38
    bcs _bs2_tramp
    ora sh_pal
    ora (PTR_LO), y
    sta (PTR_LO), y
_bs2_c1:
    iny
    lda sh_b1
    beq _bs2_c2
    cpy #38
    bcs _bs2_tramp
    ora sh_pal
    ora (PTR_LO), y
    sta (PTR_LO), y
_bs2_c2:
    iny
    lda sh_b2
    beq _bs2_tramp
    cpy #38
    bcs _bs2_tramp
    ora sh_pal
    ora (PTR_LO), y
    sta (PTR_LO), y
_bs2_tramp:
    jmp _bs2_next

_bs2_masked:
    ; Compute 1-pixel horizontal black outline halo mask around sh_b0..sh_b2!
    ; sh_m0 = (sh_b0 | (sh_b0<<1) | (sh_b0>>1)) & $7F | ((sh_b1 & 1) << 6)
    lda sh_b0
    asl
    ora sh_b0
    sta sh_m0
    lda sh_b0
    lsr
    ora sh_m0
    and #$7F
    sta sh_m0
    lda sh_b1
    lsr
    bcc +
    lda sh_m0
    ora #$40
    sta sh_m0
+
    ; sh_m1 = (sh_b1 | (sh_b1<<1) | (sh_b1>>1)) & $7F | ((sh_b0 & $40)>>6) | ((sh_b2 & 1)<<6)
    lda sh_b1
    asl
    ora sh_b1
    sta sh_m1
    lda sh_b1
    lsr
    ora sh_m1
    and #$7F
    sta sh_m1
    lda sh_b0
    and #$40
    beq +
    lda sh_m1
    ora #$01
    sta sh_m1
+   lda sh_b2
    lsr
    bcc +
    lda sh_m1
    ora #$40
    sta sh_m1
+
    ; sh_m2 = (sh_b2 | (sh_b2<<1) | (sh_b2>>1)) & $7F | ((sh_b1 & $40)>>6)
    lda sh_b2
    asl
    ora sh_b2
    sta sh_m2
    lda sh_b2
    lsr
    ora sh_m2
    and #$7F
    sta sh_m2
    lda sh_b1
    and #$40
    beq +
    lda sh_m2
    ora #$01
    sta sh_m2
+
    ; Blit byte 0 with crisp black outline & zero background palette clash (preserves X!)
    ldy TMP_COL
    lda sh_m0
    beq _bs2_mc1
    cpy #38
    bcs _bs2_next
    eor #$FF            ; bit 7 stays 1 -> preserves bg palette if sh_b0==0
    and (PTR_LO), y
    sta TEMP_VAL3
    lda sh_b0
    beq +
    ora TEMP_VAL3
    ora sh_pal
    jmp _bs2_wr0
+   lda TEMP_VAL3
_bs2_wr0:
    sta (PTR_LO), y
_bs2_mc1:
    iny
    lda sh_m1
    beq _bs2_mc2
    cpy #38
    bcs _bs2_next
    eor #$FF
    and (PTR_LO), y
    sta TEMP_VAL3
    lda sh_b1
    beq +
    ora TEMP_VAL3
    ora sh_pal
    jmp _bs2_wr1
+   lda TEMP_VAL3
_bs2_wr1:
    sta (PTR_LO), y
_bs2_mc2:
    iny
    lda sh_m2
    beq _bs2_next
    cpy #38
    bcs _bs2_next
    eor #$FF
    and (PTR_LO), y
    sta TEMP_VAL3
    lda sh_b2
    beq +
    ora TEMP_VAL3
    ora sh_pal
    jmp _bs2_wr2
+   lda TEMP_VAL3
_bs2_wr2:
    sta (PTR_LO), y
_bs2_next:
    inx
    cpx TEMP_LINES
    bcs +
    jmp _bs2_row
+   rts

DrawItemSlot:
    ; Input: Y = item slot (0..1)
    lda item_col_byte, y
    sta TMP_COL
    lda item_y, y
    sta TMP_Y
    lda item_type, y
    tax
    ; item offset = type * 24 = type * 8 * 3
    lda #0
    sta PTR2_HI
    txa
    asl
    asl
    asl                 ; * 8
    sta TEMP_VAL
    asl                 ; * 16
    clc
    adc TEMP_VAL        ; * 24
    clc
    adc #<spr_items
    sta PTR2_LO
    lda #>spr_items
    adc #0
    sta PTR2_HI
    jmp BlitUnshifted2x12

DrawSplashSlot:
    ; Input: Y = splash slot (2-frame animated burst!)
    lda splash_col_byte, y
    sta TMP_COL
    lda splash_y, y
    sta TMP_Y
    lda splash_timer, y
    cmp #4
    bcc _dss_f2
    lda #<spr_pop_splash
    sta PTR2_LO
    lda #>spr_pop_splash
    sta PTR2_HI
    jmp BlitUnshifted2x12
_dss_f2:
    lda #<spr_pop_splash2
    sta PTR2_LO
    lda #>spr_pop_splash2
    sta PTR2_HI

BlitUnshifted2x12:
    ldx #0
_bu2_l:
    txa
    clc
    adc TMP_Y
    cmp #FLOOR_Y
    bcs _bu2_n
    tay
    lda hgr_lo, y
    sta PTR_LO
    lda hgr_hi, y
    clc
    adc DRAW_PAGE_OFF
    sta PTR_HI
    txa
    asl
    tay
    lda (PTR2_LO), y
    ldy TMP_COL
    cpy #38
    bcs +
    ora (PTR_LO), y
    sta (PTR_LO), y
+   txa
    asl
    tay
    iny
    lda (PTR2_LO), y
    ldy TMP_COL
    iny
    cpy #38
    bcs _bu2_n
    ora (PTR_LO), y
    sta (PTR_LO), y
_bu2_n:
    inx
    cpx #12
    bcc _bu2_l
    rts

; ===================================================================
; CYCLE-BUDGETED NON-BLOCKING ARCADE AUDIO ENGINE ($C030)
; Replaces silent FrameSync delay with exact-cycle audio synthesis!
; Sound effects play across multiple frames with ZERO animation slowdown!
; ===================================================================
SFX_BOUNCE  = 1
SFX_TICK    = 2
SFX_ANCHOR  = 3
SFX_SHOOT   = 4
SFX_VULCAN  = 5
SFX_SHATTER = 6
SFX_POP     = 7
SFX_POWERUP = 8
SFX_1UP     = 9

; Compact Table-Driven Non-Blocking Multi-Frame SFX Triggers!
; Entry points load SFX index (0..8) and call StartSfx.
PlayBounceSound:  lda #0
                  jmp StartSfx
PlayTickSound:    lda #1
                  jmp StartSfx
PlayAnchorSound:  lda #2
                  jmp StartSfx
PlayShootSound:   lda #3
                  jmp StartSfx
PlayVulcanSound:  lda #4
                  jmp StartSfx
PlayShatterSound: lda #5
                  jmp StartSfx
PlayPopSound:     ; Input: Y = ball size (0=XL..3=S) -> tuned pitch!
                  lda sfx_pop_base, y
                  sta sfx_base_pitch
                  lda #6
                  jsr StartSfx
                  bcs +             ; ignored by higher prio
                  lda sfx_base_pitch
                  sta sfx_pitch
+                 rts
PlayPowerupSound: lda #7
                  jmp StartSfx
Play1UpSound:     lda #8
                  ; fall through

StartSfx:
    ; Input: A = sfx index (0..8). Returns C=1 if blocked by higher priority, C=0 if started.
    tax
    lda sfx_d_prio, x
    cmp sfx_prio
    bcc _ssfx_rej       ; Lower priority than active -> ignore
    sta sfx_prio
    lda sfx_d_len, x
    sta sfx_len
    lda #0
    sta sfx_step
    lda sfx_d_flags, x
    sta sfx_flags
    bmi _ssfx_tbl
    lda sfx_d_p0, x
    sta sfx_pitch
    lda sfx_d_p1, x
    sta sfx_slide
    clc
    rts
_ssfx_tbl:
    lda sfx_d_p0, x
    sta sfx_tbl_lo
    lda sfx_d_p1, x
    sta sfx_tbl_hi
    lda #0
    sta sfx_slide
    clc
    rts
_ssfx_rej:
    sec
    rts

; SFX Definition Tables (9 effects: Bounce, Tick, Anchor, Shoot, Vulcan, Shatter, Pop, Powerup, 1UP)
sfx_d_prio:  .byte 1,   1,   2,   3,   3,   4,   5,   6,   7
sfx_d_len:   .byte 2,   1,   2,   3,   2,   4,   3,   6,   8
sfx_d_flags: .byte 0,   0,   $80, 0,   0,   1,   1,   $80, $80
sfx_d_p0:    .byte 205, 46,  <sfx_tbl_anchor, 96, 30, 80, 120, <sfx_tbl_powerup, <sfx_tbl_1up
sfx_d_p1:    .byte $FE, 0,   >sfx_tbl_anchor, $FE, 2, 1,  $FC, >sfx_tbl_powerup, >sfx_tbl_1up

; Blocking jingles (ONLY used during non-gameplay transitions/pauses!)
PlayDeathSound:
    lda #<jingle_death
    ldy #>jingle_death
    jmp PlayJingleBlocking

PlayStageStartJingle:
    lda #<jingle_start
    ldy #>jingle_start
    jmp PlayJingleBlocking

PlayStageClearJingle:
    lda #<jingle_clear
    ldy #>jingle_clear
    jmp PlayJingleBlocking

PlayGameOverJingle:
    lda #<jingle_over
    ldy #>jingle_over
    ; fall through

PlayJingleBlocking:
    ; Input: A=lo, Y=hi ptr to pairs (pitch_D, duration_blocks), terminated by $00
    sta PTR2_LO
    sty PTR2_HI
    lda sfx_muted
    bne _pjb_done
    ldy #0
_pjb_loop:
    lda (PTR2_LO), y
    beq _pjb_done
    sta TEMP_VAL        ; pitch D
    iny
    lda (PTR2_LO), y
    sta TEMP_VAL2       ; duration (units of ~256 delay-steps)
    iny
    sty TEMP_VAL3
    ; Play clean musical tone for TEMP_VAL2 units
    lda TEMP_VAL2
    sta sfx_bud_hi
    lda #0
    sta sfx_bud_lo
_pjb_wave:
    bit SPEAKER
    ldx TEMP_VAL
-   dex
    bne -
    lda sfx_bud_lo
    sec
    sbc TEMP_VAL
    sta sfx_bud_lo
    bcs _pjb_wave
    dec sfx_bud_hi
    bne _pjb_wave
    ; Tiny ~2ms inter-note articulation gap for crisp arcade phrasing
    ldx #80
-   dex
    bne -
    ldy TEMP_VAL3
    jmp _pjb_loop
_pjb_done:
    rts

; Sound Pitch Tables (Delay D: ~1023000 / (10*D + 40) Hz)
; Musical notes: G4=250, C5=192, D5=171, D#5=161, E5=152, F5=143, F#5=135, G5=127, C6=95, E6=75, G6=63
sfx_pop_base:    .byte 155, 122, 92, 68
sfx_tbl_anchor:  .byte 60, 42
sfx_tbl_powerup: .byte 192, 152, 127, 95, 75, 63
sfx_tbl_1up:     .byte 192, 152, 127, 95, 127, 95, 75, 63

; Jingles: (pitch_D, duration_hi), 0
jingle_start:    .byte 248, 3, 192, 3, 152, 3, 127, 3, 95, 6, 0
jingle_clear:    .byte 192, 3, 152, 3, 127, 3, 95, 4, 127, 3, 95, 8, 0
jingle_death:    .byte 127, 3, 135, 3, 143, 3, 152, 3, 171, 4, 192, 6, 0
jingle_over:     .byte 152, 5, 161, 5, 171, 5, 192, 10, 0
