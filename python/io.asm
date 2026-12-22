; ============================================================================
; io.asm - Entrees/Sorties ecran, clavier (maj/min Apple //e) et DOS 3.3
; ============================================================================

; ----------------------------------------------------------------------------
; cout_raw - Affiche A (ASCII 7 bits ou 8 bits) via Monitor ROM ($FDED)
; Preserve X, Y
; ----------------------------------------------------------------------------
cout_raw:
    sta z_tmp3
    txa
    pha
    tya
    pha
    lda z_tmp3
    cmp #$0A            ; \n -> CR
    beq _cr
    cmp #$8A
    beq _cr
    cmp #$0D
    beq _cr
    cmp #$8D
    beq _cr
    ora #$80            ; bit 7 a 1 (normal maj/min Apple //e)
    jsr ROM_COUT
    jmp _cout_done
_cr:
    lda #$8D
    jsr ROM_COUT
_cout_done:
    pla
    tay
    pla
    tax
    rts

; ----------------------------------------------------------------------------
; print_crlf - Saut de ligne
; ----------------------------------------------------------------------------
print_crlf:
    lda #$8D
    jsr cout_raw
    rts

; ----------------------------------------------------------------------------
; print_space - Affiche un espace
; ----------------------------------------------------------------------------
print_space:
    lda #' '
    jmp cout_raw

; ----------------------------------------------------------------------------
; print_cstr - Affiche chaine ASCIIZ pointee par (A=lo, Y=hi)
; ----------------------------------------------------------------------------
print_cstr:
    sta ptr0
    sty ptr0+1
print_cstr_ptr0:
    ldy #0
_loop:
    lda (ptr0),y
    beq _done
    jsr cout_raw
    iny
    bne _loop
    inc ptr0+1
    jmp _loop
_done:
    rts

; ----------------------------------------------------------------------------
; print_str_len - Affiche chaine (ptr0, A=len)
; ----------------------------------------------------------------------------
print_str_len:
    tax
    beq _done
    ldy #0
_loop:
    lda (ptr0),y
    jsr cout_raw
    iny
    dex
    bne _loop
_done:
    rts

; ----------------------------------------------------------------------------
; print_i24 - Affiche entier signe 24 bits dans (m_a0..m_a2)
; ----------------------------------------------------------------------------
print_i24:
    lda m_a2
    bpl print_u24
    lda #'-'
    jsr cout_raw
    jsr math_neg_a
; continue vers print_u24

; ----------------------------------------------------------------------------
; print_u24 - Affiche entier non signe 24 bits dans (m_a0..m_a2)
; ----------------------------------------------------------------------------
print_u24:
    jsr fmt_u24_tmp
    lda #<TMP_STR
    ldy #>TMP_STR
    jmp print_cstr

; ----------------------------------------------------------------------------
; fmt_i24_tmp - Formate entier signe 24 bits (m_a0..m_a2) dans TMP_STR
; Retourne longueur dans A, pointeur = TMP_STR
; ----------------------------------------------------------------------------
fmt_u24_tmp:
    ldx #0
    stx z_i
    jmp fmt_i24_tmp._div_init

fmt_i24_tmp:
    lda #0
    sta z_flag2         ; signe
    lda m_a2
    bpl _pos
    lda #1
    sta z_flag2
    jsr math_neg_a
_pos:
    ldx #0
    lda z_flag2
    beq _do_u
    lda #'-'
    sta TMP_STR,x
    inx
_do_u:
    stx z_i
_div_init:
    ; Convertir en decimal par divisions repetees par 10
    lda #0
    sta z_j             ; nb chiffres (preserve: math_udiv24 ecrase X!)
_div_loop:
    lda #10
    sta m_b0
    lda #0
    sta m_b1
    sta m_b2
    jsr math_udiv24     ; quotient -> m_a, reste -> m_r
    lda m_r0
    ora #'0'
    pha
    inc z_j
    lda m_a0
    ora m_a1
    ora m_a2
    bne _div_loop
    ; Depiler les chiffres dans TMP_STR
    ldy z_i
    ldx z_j
_pop_loop:
    pla
    sta TMP_STR,y
    iny
    dex
    bne _pop_loop
    lda #0
    sta TMP_STR,y
    tya
    rts

; ----------------------------------------------------------------------------
; print_hex_byte - Affiche A en hexadecimale 2 chiffres
; ----------------------------------------------------------------------------
print_hex_byte:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr _hex_nib
    pla
    and #$0F
_hex_nib:
    cmp #10
    bcc _d
    adc #6              ; 'A'-'0'-10-1 (C=1)
_d:
    adc #'0'
    jmp cout_raw

; ----------------------------------------------------------------------------
; fmt_hex24_tmp - Formate "0x..." dans TMP_STR, retourne longueur dans A
; ----------------------------------------------------------------------------
fmt_hex24_tmp:
    lda #'0'
    sta TMP_STR
    lda #'x'
    sta TMP_STR+1
    ldx #2
    ; Trouver le 1er nibble non nul
    lda m_a2
    bne _h2
    lda m_a1
    bne _h1
    jmp _h0
_h2:
    lda m_a2
    jsr _emit_byte_nz
    lda m_a1
    jsr _emit_byte
    lda m_a0
    jsr _emit_byte
    jmp _end
_h1:
    lda m_a1
    jsr _emit_byte_nz
    lda m_a0
    jsr _emit_byte
    jmp _end
_h0:
    lda m_a0
    jsr _emit_byte_nz
_end:
    lda #0
    sta TMP_STR,x
    txa
    rts

_emit_byte_nz:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    beq _skip_hi
    jsr _put_nib
_skip_hi:
    pla
    and #$0F
    jmp _put_nib

_emit_byte:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr _put_nib
    pla
    and #$0F
_put_nib:
    cmp #10
    bcc _pd
    adc #6
_pd:
    adc #'0'
    sta TMP_STR,x
    inx
    rts

; ----------------------------------------------------------------------------
; fmt_bin24_tmp - Formate "0b..." dans TMP_STR, retourne longueur dans A
; ----------------------------------------------------------------------------
fmt_bin24_tmp:
    lda #'0'
    sta TMP_STR
    lda #'b'
    sta TMP_STR+1
    ldx #2
    lda m_a0
    ora m_a1
    ora m_a2
    bne _nz2
    lda #'0'
    sta TMP_STR+2
    lda #0
    sta TMP_STR+3
    lda #3
    rts
_nz2:
    lda #0
    sta z_flag
    lda #24
    sta z_i
_bloop:
    asl m_a0
    rol m_a1
    rol m_a2
    bcc _b0
    lda #1
    sta z_flag
    lda #'1'
    sta TMP_STR,x
    inx
    bne _bnext
_b0:
    lda z_flag
    beq _bnext
    lda #'0'
    sta TMP_STR,x
    inx
_bnext:
    dec z_i
    bne _bloop
    lda #0
    sta TMP_STR,x
    txa
    rts

; ----------------------------------------------------------------------------
; clear_screen - Efface ecran texte 40x24 et remet curseur en haut
; ----------------------------------------------------------------------------
clear_screen:
    lda #$FF
    sta INVFLG
    jmp ROM_HOME

; ----------------------------------------------------------------------------
; set_cursor - X=col (0..39), Y=row (0..23)
; ----------------------------------------------------------------------------
set_cursor:
    stx CH
    sty CV
    jmp ROM_VTAB

; ----------------------------------------------------------------------------
; read_key - Attend une touche, retourne ASCII 7 bits dans A (maj/min)
; Preserve X et Y (important: ROM_RDKEY $FD0C / DOS 3.3 ecrasent Y!)
; ----------------------------------------------------------------------------
read_key:
    txa
    pha
    tya
    pha
    jsr ROM_RDKEY
    and #$7F
    sta z_tmp3
    ; Melanger l'entropie clavier du Monitor Apple //e ($4E/$4F) au PRNG
    lda $4E
    eor rng_s0
    sta rng_s0
    lda $4F
    eor rng_s1
    sta rng_s1
    pla
    tay
    pla
    tax
    lda z_tmp3
    rts

; ----------------------------------------------------------------------------
; poll_key - Non-bloquant. Retourne 0 si pas de touche, sinon ASCII 7 bits
; ----------------------------------------------------------------------------
poll_key:
    lda KBD
    bpl _none
    sta KBDSTRB
    and #$7F
    rts
_none:
    lda #0
    rts

; ----------------------------------------------------------------------------
; check_ctrl_c - Teste si CTRL-C presse (sans bloquer). C=1 si CTRL-C
; ----------------------------------------------------------------------------
check_ctrl_c:
    lda KBD
    bpl _no
    cmp #(KEY_CTRL_C | $80)
    bne _no
    sta KBDSTRB
    sec
    rts
_no:
    clc
    rts

; ----------------------------------------------------------------------------
; read_line - Lit une ligne dans LINE_BUF (max A-1 chars, null-terminated)
; Gere Backspace, DEL, TAB (2 espaces), CTRL-C (retourne C=1)
; Retourne longueur dans A, C=0 normal / C=1 CTRL-C
; ----------------------------------------------------------------------------
read_line:
    sta z_tmp2          ; max len
    ldy #0
_loop:
    jsr read_key
    cmp #KEY_CR
    beq _done
    cmp #KEY_CTRL_C
    beq _abort
    cmp #KEY_BS
    beq _bs
    cmp #KEY_DEL
    beq _bs
    cmp #KEY_TAB
    beq _tab
    cmp #$20
    bcc _loop           ; ignorer autres caracteres de controle
    cmp #$7F
    bcs _loop
    cpy z_tmp2
    bcs _beep
    sta LINE_BUF,y
    iny
    jsr cout_raw
    jmp _loop
_tab:
    ; Inserer jusqu'a 2 espaces
    lda #2
    sta z_tmp
_tloop:
    cpy z_tmp2
    bcs _beep
    lda #' '
    sta LINE_BUF,y
    iny
    jsr cout_raw
    dec z_tmp
    bne _tloop
    jmp _loop
_bs:
    cpy #0
    beq _loop
    dey
    ; Reculer curseur sur Apple //e
    dec CH
    bpl _bs_ok
    lda #39
    sta CH
    dec CV
    jsr ROM_VTAB
_bs_ok:
    lda #' '
    jsr cout_raw
    dec CH
    bpl _bs_ok2
    lda #39
    sta CH
    dec CV
    jsr ROM_VTAB
_bs_ok2:
    jmp _loop
_beep:
    jsr do_beep_short
    jmp _loop
_done:
    lda #0
    sta LINE_BUF,y
    jsr print_crlf
    tya
    clc
    rts
_abort:
    lda #0
    sta LINE_BUF
    jsr print_crlf
    lda #0
    sec
    rts

; ----------------------------------------------------------------------------
; do_beep_short - Petit bip propre sur $C030
; ----------------------------------------------------------------------------
do_beep_short:
    ldx #80
_outer:
    bit SPKR
    ldy #60
_inner:
    dey
    bne _inner
    dex
    bne _outer
    rts

; ----------------------------------------------------------------------------
; do_tone - Frequence dans m_a0 (periode 1..255), duree dans m_b0 (cycles 1..255)
; ----------------------------------------------------------------------------
do_tone:
    lda m_a0
    bne _okf
    lda #1
_okf:
    sta z_tmp
    lda m_b0
    beq _done
    sta z_tmp2
_outer:
    bit SPKR
    ldy z_tmp
_delay:
    nop
    dey
    bne _delay
    dec z_tmp2
    bne _outer
_done:
    rts

; ----------------------------------------------------------------------------
; dos_cmd - Envoie "<CR><CTRL-D><commande><CR>" a DOS 3.3 via ROM_COUT
; Commande ASCIIZ dans DOS_CMD_BUF
; ----------------------------------------------------------------------------
dos_cmd:
    lda #$8D
    jsr ROM_COUT
    lda #$84            ; CTRL-D
    jsr ROM_COUT
    ldy #0
_loop:
    lda DOS_CMD_BUF,y
    beq _end
    ora #$80
    jsr ROM_COUT
    iny
    bne _loop
_end:
    lda #$8D
    jsr ROM_COUT
    rts

; ----------------------------------------------------------------------------
; uppercase_a - Convertit 'a'..'z' en 'A'..'Z'
; ----------------------------------------------------------------------------
uppercase_a:
    cmp #'a'
    bcc _done
    cmp #'z'+1
    bcs _done
    and #$DF
_done:
    rts

; ----------------------------------------------------------------------------
; lowercase_a - Convertit 'A'..'Z' en 'a'..'z'
; ----------------------------------------------------------------------------
lowercase_a:
    cmp #'A'
    bcc _done
    cmp #'Z'+1
    bcs _done
    ora #$20
_done:
    rts
