; ============================================================================
; hgr.asm - Moteur graphique Haute Resolution Apple //e (HGR Page 1: $2000-$3FFF)
;           280 x 192 pixels, 6 couleurs NTSC authentiques, trace de segments
;           (Bresenham 16 bits pur 6502)
; ============================================================================

; Soft switches HGR Apple //e
TXTCLR      = $C050
MIXCLR      = $C052     ; plein ecran 280x192
MIXSET      = $C053     ; mixte 280x160 + 4 lignes texte
TXTPAGE1    = $C054
LORES_SW    = $C056
HIRES_SW    = $C057

; Variables ZP utilisees uniquement pendant les operations HGR (sures hors expr)
h_color     = $1A       ; couleur courante 0..7
h_hib       = $1B       ; bit 7 ($00 ou $80)
h_pat       = $1C       ; motif couleur pair (0=noir, 1=pair, 2=impair, 3=blanc)
h_x0        = $C0       ; 16 bits (t_ptr0)
h_y0        = $C2       ; 16 bits (t_ptr1)
h_x1        = $C4       ; 16 bits (t_b0..1)
h_y1        = $C6       ; 16 bits (t_b2..3)
h_dx        = $C8       ; 16 bits (t_s0..1)
h_dy        = $CA       ; 16 bits
h_err       = $CC       ; 16 bits (z_r_stop0..1)
h_sx        = $CE       ; $01 ou $FF (z_r_stop2)
h_sy        = $CF       ; $01 ou $FF (z_r_step0)
h_byte      = $D0       ; octet colonne (0..39)
h_mask      = $D1       ; masque bit (1 << (x % 7))

; ----------------------------------------------------------------------------
; hgr_init - Active HGR Page 1 ($2000-$3FFF) et efface l'ecran en noir
; Entree: A = 0 (mixte 280x160 + 4 lignes texte), A != 0 (plein ecran 280x192)
; ----------------------------------------------------------------------------
hgr_init:
    pha
    lda #0
    jsr hgr_clear_a
    bit HIRES_SW
    bit TXTPAGE1
    pla
    beq _mixed
    bit MIXCLR
    jmp _set_def_col
_mixed:
    bit MIXSET
    ; Placer curseur texte sur la 4e ligne en bas (ligne 23)
    lda #0
    sta CH
    lda #23
    sta CV
    jsr ROM_VTAB
_set_def_col:
    bit TXTCLR
    lda #3              ; blanc par defaut
    jmp hgr_set_color

; ----------------------------------------------------------------------------
; hgr_clear_a - Remplit $2000-$3FFF avec motif de la couleur A (0..7)
; ----------------------------------------------------------------------------
hgr_clear_a:
    and #$07
    tax
    lda hgr_col_even,x
    sta z_tmp
    lda hgr_col_odd,x
    sta z_tmp2
    lda #0
    sta ptr0
    lda #$20
    sta ptr0+1
_page_lp:
    ldy #0
_byte_lp:
    lda z_tmp
    sta (ptr0),y
    iny
    lda z_tmp2
    sta (ptr0),y
    iny
    bne _byte_lp
    inc ptr0+1
    lda ptr0+1
    cmp #$40
    bcc _page_lp
    rts

; Motifs d'octets HGR pour couleurs 0..7 (colonnes paires / impaires)
hgr_col_even:
    .byte $00, $2A, $55, $7F, $80, $AA, $D5, $FF
hgr_col_odd:
    .byte $00, $55, $2A, $7F, $80, $D5, $AA, $FF

; ----------------------------------------------------------------------------
; hgr_set_color - Configure la couleur HGR courante (A = 0..7)
; ----------------------------------------------------------------------------
hgr_set_color:
    and #$07
    sta h_color
    tax
    lda hgr_col_even,x
    and #$80
    sta h_hib
    rts

; ----------------------------------------------------------------------------
; hgr_row_addr - Calcule l'adresse HGR de la ligne Y (A = 0..191) -> ptr0
;   a = Y >> 6 (0..2), b = (Y >> 3) & 7, c = Y & 7
;   hi = $20 | (c << 2) | (b >> 1)
;   lo = ((b & 1) << 7) + a * $28
; ----------------------------------------------------------------------------
hgr_row_addr:
    sta z_tmp           ; Y
    ; hi = $20 | ((Y & 7) << 2) | ((Y >> 4) & 3)
    and #$07
    asl a
    asl a
    ora #$20
    sta ptr0+1
    lda z_tmp
    lsr a
    lsr a
    lsr a
    lsr a
    and #$03
    ora ptr0+1
    sta ptr0+1
    ; lo = (Y & $08 ? $80 : $00) + (Y >> 6) * $28
    lda z_tmp
    and #$08
    beq _no80
    lda #$80
_no80:
    sta ptr0
    lda z_tmp
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a               ; a = 0, 1, ou 2
    beq _done
    tax
    lda ptr0
_add28:
    clc
    adc #$28
    dex
    bne _add28
    sta ptr0
_done:
    rts

; ----------------------------------------------------------------------------
; hgr_plot_xy - Trace 1 pixel en (h_x0, h_y0) si 0<=x<280 et 0<=y<192
; Preserve h_x0..h_sy (utilise ptr0, z_tmp, z_tmp2, z_tmp3)
; ----------------------------------------------------------------------------
hgr_plot_xy:
    ; Clip Y: 0..191
    lda h_y0+1
    bne _clip
    lda h_y0
    cmp #192
    bcs _clip
    ; Clip X: 0..279 ($0117)
    lda h_x0+1
    bmi _clip
    cmp #2
    bcs _clip
    bne _x_ok
    lda h_x0
    cmp #$18            ; 280 - 256 = 24 = $18
    bcs _clip
_x_ok:
    ; Adresse ligne -> ptr0
    lda h_y0
    jsr hgr_row_addr
    ; Calculer byte_col = x / 7 et bit_pos = x % 7 (soustraction rapide par table)
    lda h_x0
    sta z_tmp2          ; x lo
    lda h_x0+1
    sta z_tmp3          ; x hi (0 ou 1)
    ldy #0              ; col
_div7:
    lda z_tmp3
    bne _sub7
    lda z_tmp2
    cmp #7
    bcc _div7_done
_sub7:
    sec
    lda z_tmp2
    sbc #7
    sta z_tmp2
    bcs _nc
    dec z_tmp3
_nc:
    iny
    bne _div7
_div7_done:
    ; Y = byte_col (0..39), z_tmp2 = bit_pos (0..6)
    ldx z_tmp2
    lda hgr_bit_masks,x
    sta h_mask
    ; Choisir motif couleur selon parite colonne (Y & 1)
    ldx h_color
    tya
    and #1
    bne _odd
    lda hgr_col_even,x
    jmp _apply
_odd:
    lda hgr_col_odd,x
_apply:
    sta z_tmp           ; motif octet complet pour la couleur
    ; Pour couleurs noires (0 ou 4), effacer le bit; sinon combiner bit+hib
    lda h_color
    and #$03
    beq _erase_bit
    cmp #$03
    beq _set_bit
    ; Couleur chroma (1,2,5,6): mettre bit couleur & bit 7 palette
    lda (ptr0),y
    and #$7F
    ora h_hib
    pha
    lda h_mask
    eor #$FF
    sta z_tmp2
    pla
    and z_tmp2
    sta z_tmp3
    lda z_tmp
    and h_mask
    ora z_tmp3
    sta (ptr0),y
    rts
_set_bit:
    ; Blanc (3 ou 7)
    lda (ptr0),y
    and #$7F
    ora h_hib
    ora h_mask
    sta (ptr0),y
    rts
_erase_bit:
    ; Noir (0 ou 4)
    lda h_mask
    eor #$FF
    and (ptr0),y
    and #$7F
    ora h_hib
    sta (ptr0),y
_clip:
    rts

hgr_bit_masks:
    .byte $01, $02, $04, $08, $10, $20, $40

; ----------------------------------------------------------------------------
; hgr_line - Trace segment Bresenham de (h_x0, h_y0) a (h_x1, h_y1)
; ----------------------------------------------------------------------------
hgr_line:
    ; dx = abs(x1 - x0), sx = +1 ou -1
    sec
    lda h_x1
    sbc h_x0
    sta h_dx
    lda h_x1+1
    sbc h_x0+1
    sta h_dx+1
    bpl _dx_pos
    lda #$FF
    sta h_sx
    sec
    lda #0
    sbc h_dx
    sta h_dx
    lda #0
    sbc h_dx+1
    sta h_dx+1
    jmp _calc_dy
_dx_pos:
    lda #1
    sta h_sx
_calc_dy:
    ; dy = abs(y1 - y0), sy = +1 ou -1
    sec
    lda h_y1
    sbc h_y0
    sta h_dy
    lda h_y1+1
    sbc h_y0+1
    sta h_dy+1
    bpl _dy_pos
    lda #$FF
    sta h_sy
    sec
    lda #0
    sbc h_dy
    sta h_dy
    lda #0
    sbc h_dy+1
    sta h_dy+1
    jmp _init_err
_dy_pos:
    lda #1
    sta h_sy
_init_err:
    ; err = dx - dy
    sec
    lda h_dx
    sbc h_dy
    sta h_err
    lda h_dx+1
    sbc h_dy+1
    sta h_err+1

_line_loop:
    jsr hgr_plot_xy
    ; Fin si x0 == x1 et y0 == y1
    lda h_x0
    cmp h_x1
    bne _step
    lda h_x0+1
    cmp h_x1+1
    bne _step
    lda h_y0
    cmp h_y1
    bne _step
    lda h_y0+1
    cmp h_y1+1
    beq _done
_step:
    ; e2 = err * 2 (dans m_a0..m_a1)
    lda h_err
    asl a
    sta m_a0
    lda h_err+1
    rol a
    sta m_a1
    ; Si e2 > -dy (i.e. e2 + dy > 0): err -= dy, x0 += sx
    clc
    lda m_a0
    adc h_dy
    sta m_b0
    lda m_a1
    adc h_dy+1
    sta m_b1
    bmi _no_x
    ora m_b0
    beq _no_x
    sec
    lda h_err
    sbc h_dy
    sta h_err
    lda h_err+1
    sbc h_dy+1
    sta h_err+1
    lda h_sx
    bmi _dec_x
    inc h_x0
    bne _no_x
    inc h_x0+1
    jmp _no_x
_dec_x:
    lda h_x0
    bne _dx1
    dec h_x0+1
_dx1:
    dec h_x0
_no_x:
    ; Si e2 < dx (i.e. dx - e2 > 0): err += dx, y0 += sy
    sec
    lda h_dx
    sbc m_a0
    sta m_b0
    lda h_dx+1
    sbc m_a1
    sta m_b1
    bmi _line_loop
    ora m_b0
    beq _line_loop
    clc
    lda h_err
    adc h_dx
    sta h_err
    lda h_err+1
    adc h_dx+1
    sta h_err+1
    lda h_sy
    bmi _dec_y
    inc h_y0
    bne _line_loop
    inc h_y0+1
    jmp _line_loop
_dec_y:
    lda h_y0
    bne _dy1
    dec h_y0+1
_dy1:
    dec h_y0
    jmp _line_loop
_done:
    rts

; ----------------------------------------------------------------------------
; lo_rect_b0 - Rectangle Lo-Res plein: plot(x, y, w, h) (clippe a 0..39)
; ----------------------------------------------------------------------------
lo_rect_b0:
    lda ARG_B0+3        ; h
    beq _lr_done
    sta z_tmp2
    lda ARG_B0+1        ; y
    sta z_tmp
_lr_row:
    lda z_tmp
    cmp #40
    bcs _lr_done
    lda ARG_B0          ; x
    sta z_tmp3
    lda ARG_B0+2        ; w
    beq _lr_done
    sta z_tmp4
_lr_col:
    ldy z_tmp3
    cpy #40
    bcs _lr_next_row
    lda z_tmp
    jsr ROM_PLOT
    inc z_tmp3
    dec z_tmp4
    bne _lr_col
_lr_next_row:
    inc z_tmp
    dec z_tmp2
    bne _lr_row
_lr_done:
    rts

; ----------------------------------------------------------------------------
; poke_fill_b0 - Remplit count octets a partir de addr avec val: poke(a, v, n)
; ----------------------------------------------------------------------------
poke_fill_b0:
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    lda ARG_B0+1
    ldx ARG_B1+2
    beq _pf_rem
    ldy #0
_pf_pg:
    sta (ptr0),y
    iny
    bne _pf_pg
    inc ptr0+1
    dex
    bne _pf_pg
_pf_rem:
    ldx ARG_B0+2
    beq _pf_done
    ldy #0
_pf_lp:
    sta (ptr0),y
    iny
    dex
    bne _pf_lp
_pf_done:
    rts
