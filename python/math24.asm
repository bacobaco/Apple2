; ============================================================================
; math24.asm - Arithmetique entiere signee 24 bits (-8388608 .. +8388607)
;              + operations bit a bit + PRNG LFSR 24 bits
; ============================================================================

; ----------------------------------------------------------------------------
; math_neg_a - m_a = -m_a
; ----------------------------------------------------------------------------
math_neg_a:
    sec
    lda #0
    sbc m_a0
    sta m_a0
    lda #0
    sbc m_a1
    sta m_a1
    lda #0
    sbc m_a2
    sta m_a2
    rts

; ----------------------------------------------------------------------------
; math_neg_b - m_b = -m_b
; ----------------------------------------------------------------------------
math_neg_b:
    sec
    lda #0
    sbc m_b0
    sta m_b0
    lda #0
    sbc m_b1
    sta m_b1
    lda #0
    sbc m_b2
    sta m_b2
    rts

; ----------------------------------------------------------------------------
; math_add - m_a = m_a + m_b
; ----------------------------------------------------------------------------
math_add:
    clc
    lda m_a0
    adc m_b0
    sta m_a0
    lda m_a1
    adc m_b1
    sta m_a1
    lda m_a2
    adc m_b2
    sta m_a2
    rts

; ----------------------------------------------------------------------------
; math_sub - m_a = m_a - m_b
; ----------------------------------------------------------------------------
math_sub:
    sec
    lda m_a0
    sbc m_b0
    sta m_a0
    lda m_a1
    sbc m_b1
    sta m_a1
    lda m_a2
    sbc m_b2
    sta m_a2
    rts

; ----------------------------------------------------------------------------
; math_cmp_s24 - Compare signes m_a vs m_b
; Retourne: A=0 si ==, A=$FF si <, A=1 si > ; flags utiles (beq/bmi)
; ----------------------------------------------------------------------------
math_cmp_s24:
    lda m_a0
    cmp m_b0
    bne _diff
    lda m_a1
    cmp m_b1
    bne _diff
    lda m_a2
    cmp m_b2
    beq _eq
_diff:
    ; Comparaison signee: soustraire m_a - m_b en notant N et V
    sec
    lda m_a0
    sbc m_b0
    lda m_a1
    sbc m_b1
    lda m_a2
    sbc m_b2
    bvc _no_ovf
    eor #$80
_no_ovf:
    bmi _lt
    lda #1
    rts
_lt:
    lda #$FF
    rts
_eq:
    lda #0
    rts

; ----------------------------------------------------------------------------
; math_mul24 - m_a = (m_a * m_b) mod 2^24 (fonctionne en signe et non signe)
; ----------------------------------------------------------------------------
math_mul24:
    lda #0
    sta m_r0
    sta m_r1
    sta m_r2
    ldx #24
_loop:
    lsr m_b2
    ror m_b1
    ror m_b0
    bcc _noadd
    clc
    lda m_r0
    adc m_a0
    sta m_r0
    lda m_r1
    adc m_a1
    sta m_r1
    lda m_r2
    adc m_a2
    sta m_r2
_noadd:
    asl m_a0
    rol m_a1
    rol m_a2
    dex
    bne _loop
    lda m_r0
    sta m_a0
    lda m_r1
    sta m_a1
    lda m_r2
    sta m_a2
    rts

; ----------------------------------------------------------------------------
; math_udiv24 - Division non signee 24 bits: m_a / m_b
; Sortie: quotient -> m_a, reste -> m_r. C=1 si division par 0.
; ----------------------------------------------------------------------------
math_udiv24:
    lda m_b0
    ora m_b1
    ora m_b2
    beq _div0
    lda #0
    sta m_r0
    sta m_r1
    sta m_r2
    ldx #24
_loop:
    asl m_a0
    rol m_a1
    rol m_a2
    rol m_r0
    rol m_r1
    rol m_r2
    sec
    lda m_r0
    sbc m_b0
    tay
    lda m_r1
    sbc m_b1
    sta m_tmp
    lda m_r2
    sbc m_b2
    bcc _skip
    sta m_r2
    lda m_tmp
    sta m_r1
    sty m_r0
    inc m_a0
_skip:
    dex
    bne _loop
    clc
    rts
_div0:
    sec
    rts

; ----------------------------------------------------------------------------
; math_sdiv24 - Division entiere Python (floor div //) et modulo (%)
; Entree: m_a, m_b
; Sortie: quotient -> m_a, reste -> m_r (signe du diviseur m_b si reste != 0)
; C=1 si division par 0
; ----------------------------------------------------------------------------
math_sdiv24:
    lda m_b0
    ora m_b1
    ora m_b2
    beq _div0
    ; Sauver signes
    lda m_a2
    and #$80
    sta m_sign          ; bit 7 = signe de a
    lda m_b2
    and #$80
    sta m_cnt           ; bit 7 = signe de b
    ; Sauver abs(b) dans t_s0..t_s2 pour ajustement Python floor div
    lda m_a2
    bpl _apos
    jsr math_neg_a
_apos:
    lda m_b2
    bpl _bpos
    jsr math_neg_b
_bpos:
    lda m_b0
    sta t_s0
    lda m_b1
    sta t_s1
    lda m_b2
    sta t_s2
    jsr math_udiv24     ; q=|a|/|b| dans m_a, r=|a|%|b| dans m_r
    ; Signs differ?
    lda m_sign
    eor m_cnt
    beq _same_sign
    ; Signes differents
    lda m_r0
    ora m_r1
    ora m_r2
    beq _neg_q_only
    ; Ajustement floor div: q = -(q + 1), r = |b| - r (puis signe de b)
    inc m_a0
    bne _no1
    inc m_a1
    bne _no1
    inc m_a2
_no1:
    jsr math_neg_a
    sec
    lda t_s0
    sbc m_r0
    sta m_r0
    lda t_s1
    sbc m_r1
    sta m_r1
    lda t_s2
    sbc m_r2
    sta m_r2
    jmp _fix_r_sign
_neg_q_only:
    jsr math_neg_a
    jmp _ok
_same_sign:
_fix_r_sign:
    lda m_cnt           ; signe du diviseur b
    bpl _ok
    ; r = -r
    sec
    lda #0
    sbc m_r0
    sta m_r0
    lda #0
    sbc m_r1
    sta m_r1
    lda #0
    sbc m_r2
    sta m_r2
_ok:
    clc
    rts
_div0:
    sec
    rts

; ----------------------------------------------------------------------------
; math_pow24 - m_a = m_a ** m_b (exposant >= 0)
; C=1 si exposant negatif
; ----------------------------------------------------------------------------
math_pow24:
    lda m_b2
    bmi _neg
    ; base dans t_s0..t_s2, exp dans z_r_stop0..2, res dans z_v0..z_v2
    lda m_a0
    sta t_s0
    lda m_a1
    sta t_s1
    lda m_a2
    sta t_s2
    lda m_b0
    sta z_r_stop0
    lda m_b1
    sta z_r_stop1
    lda m_b2
    sta z_r_stop2
    lda #1
    sta z_v0
    lda #0
    sta z_v1
    sta z_v2
_loop:
    lda z_r_stop0
    ora z_r_stop1
    ora z_r_stop2
    beq _done
    lsr z_r_stop2
    ror z_r_stop1
    ror z_r_stop0
    bcc _skip_mul
    lda z_v0
    sta m_a0
    lda z_v1
    sta m_a1
    lda z_v2
    sta m_a2
    lda t_s0
    sta m_b0
    lda t_s1
    sta m_b1
    lda t_s2
    sta m_b2
    jsr math_mul24
    lda m_a0
    sta z_v0
    lda m_a1
    sta z_v1
    lda m_a2
    sta z_v2
_skip_mul:
    lda t_s0
    sta m_a0
    sta m_b0
    lda t_s1
    sta m_a1
    sta m_b1
    lda t_s2
    sta m_a2
    sta m_b2
    jsr math_mul24
    lda m_a0
    sta t_s0
    lda m_a1
    sta t_s1
    lda m_a2
    sta t_s2
    jmp _loop
_done:
    lda z_v0
    sta m_a0
    lda z_v1
    sta m_a1
    lda z_v2
    sta m_a2
    clc
    rts
_neg:
    sec
    rts

; ----------------------------------------------------------------------------
; math_shl24 - m_a = m_a << (m_b0 & 31)
; ----------------------------------------------------------------------------
math_shl24:
    lda m_b1
    ora m_b2
    bne _zero
    lda m_b0
    cmp #24
    bcs _zero
    tax
    beq _done
_loop:
    asl m_a0
    rol m_a1
    rol m_a2
    dex
    bne _loop
_done:
    rts
_zero:
    lda #0
    sta m_a0
    sta m_a1
    sta m_a2
    rts

; ----------------------------------------------------------------------------
; math_shr24 - m_a = m_a >> (m_b0) (arithmetique signe)
; ----------------------------------------------------------------------------
math_shr24:
    lda m_b1
    ora m_b2
    bne _sat
    lda m_b0
    cmp #24
    bcs _sat
    tax
    beq _done
_loop:
    lda m_a2
    cmp #$80            ; C = bit de signe
    ror m_a2
    ror m_a1
    ror m_a0
    dex
    bne _loop
_done:
    rts
_sat:
    lda m_a2
    bpl _z
    lda #$FF
    bne _fill
_z:
    lda #0
_fill:
    sta m_a0
    sta m_a1
    sta m_a2
    rts

; ----------------------------------------------------------------------------
; rng_init / rng_next24 - Generateur pseudo-aleatoire LFSR 24 bits
; ----------------------------------------------------------------------------
rng_init:
    lda $4E
    eor #$A5
    sta rng_s0
    lda $4F
    eor #$5C
    sta rng_s1
    lda #$33
    sta rng_s2
    rts

; rng_randint_ab - Calcule randint(a, b) inclusif
; Entree: a dans z_v0..z_v2, b dans m_a0..m_a2
; Sortie: resultat dans m_r0..m_r2, C=1 si b < a
rng_randint_ab:
    ; span = b - a + 1 (dans m_b)
    sec
    lda m_a0
    sbc z_v0
    sta m_b0
    lda m_a1
    sbc z_v1
    sta m_b1
    lda m_a2
    sbc z_v2
    sta m_b2
    bmi _bad_rng
    inc m_b0
    bne _sp_ok
    inc m_b1
    bne _sp_ok
    inc m_b2
_sp_ok:
    jsr rng_next24      ; m_a = random 0..8388607
    jsr math_udiv24     ; reste 0..span-1 dans m_r
    clc
    lda m_r0
    adc z_v0
    sta m_r0
    lda m_r1
    adc z_v1
    sta m_r1
    lda m_r2
    adc z_v2
    sta m_r2
    clc
    rts
_bad_rng:
    sec
    rts

rng_next24:
    ; LFSR Galois 24 bits (polynome primitif x^24+x^23+x^22+x^17+1,
    ; masque $E10000, periode 2^24-1 = 16 777 215).
    ; Avance de 24 bits par appel: aucune correlation entre sorties
    ; consecutives et bits faibles parfaitement uniformes (rnd(2), rnd(8)...).
    lda rng_s0
    ora rng_s1
    ora rng_s2
    bne _rn_go
    jsr rng_init
_rn_go:
    ldx #24
_rn_lp:
    lsr rng_s2
    ror rng_s1
    ror rng_s0
    bcc _rn_nb
    lda rng_s2
    eor #$E1
    sta rng_s2
_rn_nb:
    dex
    bne _rn_lp
    lda rng_s0
    sta m_a0
    lda rng_s1
    sta m_a1
    lda rng_s2
    and #$7F            ; positif 0..8388607
    sta m_a2
    rts
