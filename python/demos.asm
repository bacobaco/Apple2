; ============================================================================
; demos.asm - Accesseur Language Card Bank 2 ($D000-$DBFF) pour demos,
;             banniere, aide et messages d'erreur!
; ============================================================================

DEMO_COUNT      = 7
LC_READ_ONLY    = $C080     ; LC Bank 2 Read-Only
LC_ROM_ON       = $C082     ; ROM $D000-$FFFF active (Monitor + DOS)
LC_RW           = $C083     ; LC Bank 2 Read/Write (lire 2 fois!)
LC_DEMO_NAMES   = $D000
LC_DEMO_PTRS    = $D00E     ; 7 * 2 octets
LC_ERR_MSGS     = $D01C     ; 17 * 2 octets
LC_META_BANNER  = $D03E     ; word ptr banniere
LC_META_HELP    = $D040     ; word ptr aide

; ----------------------------------------------------------------------------
; lc_copy_demos - Copie $2000-$2BFF (stage par HELLO) -> LC $D000-$DBFF
;                 Puis reactive la ROM ($C082)!
; ----------------------------------------------------------------------------
lc_copy_demos:
    bit LC_RW
    bit LC_RW
    lda #0
    sta ptr0
    sta ptr1
    lda #$20
    sta ptr0+1
    lda #$D0
    sta ptr1+1
    ldx #12             ; 12 pages = 3072 octets ($D000-$DBFF)
_pg:
    ldy #0
_bt:
    lda (ptr0),y
    sta (ptr1),y
    iny
    bne _bt
    inc ptr0+1
    inc ptr1+1
    dex
    bne _pg
    bit LC_ROM_ON
    rts

; ----------------------------------------------------------------------------
; lc_print_str - Affiche chaine ASCIIZ en LC pointee par (ptr0) en copiant
;                par tranches de 63 octets dans TMP_STR puis ROM active!
; ----------------------------------------------------------------------------
lc_print_str:
_chunk:
    bit LC_READ_ONLY
    ldy #0
_cp:
    lda (ptr0),y
    sta TMP_STR,y
    beq _last
    iny
    cpy #63
    bcc _cp
    lda #0
    sta TMP_STR,y
    bit LC_ROM_ON
    clc
    lda ptr0
    adc #63
    sta ptr0
    bcc _nc
    inc ptr0+1
_nc:
    lda ptr0
    pha
    lda ptr0+1
    pha
    lda #<TMP_STR
    ldy #>TMP_STR
    jsr print_cstr
    pla
    sta ptr0+1
    pla
    sta ptr0
    jmp _chunk
_last:
    bit LC_ROM_ON
    lda #<TMP_STR
    ldy #>TMP_STR
    jmp print_cstr

; ----------------------------------------------------------------------------
; print_demo_name / print_err_msg / print_banner / print_help
; ----------------------------------------------------------------------------
print_demo_name:
    asl a
    tax
    bit LC_READ_ONLY
    lda LC_DEMO_NAMES,x
    sta ptr0
    lda LC_DEMO_NAMES+1,x
    sta ptr0+1
    bit LC_ROM_ON
    jmp lc_print_str

print_err_msg:
    asl a
    tax
    bit LC_READ_ONLY
    lda LC_ERR_MSGS,x
    sta ptr0
    lda LC_ERR_MSGS+1,x
    sta ptr0+1
    bit LC_ROM_ON
    jmp lc_print_str

print_banner:
    bit LC_READ_ONLY
    lda LC_META_BANNER
    sta ptr0
    lda LC_META_BANNER+1
    sta ptr0+1
    bit LC_ROM_ON
    jmp lc_print_str

print_help:
    bit LC_READ_ONLY
    lda LC_META_HELP
    sta ptr0
    lda LC_META_HELP+1
    sta ptr0+1
    bit LC_ROM_ON
    jmp lc_print_str

; ----------------------------------------------------------------------------
; load_demo - Charge demo index A (0..DEMO_COUNT-1) depuis LC -> PROG_BUF
; ----------------------------------------------------------------------------
load_demo:
    asl a
    tax
    bit LC_READ_ONLY
    lda LC_DEMO_PTRS,x
    sta ptr0
    lda LC_DEMO_PTRS+1,x
    sta ptr0+1
    lda #<PROG_BUF
    sta ptr1
    lda #>PROG_BUF
    sta ptr1+1
    ldy #0
_lp:
    lda (ptr0),y
    sta (ptr1),y
    beq _done
    inc ptr0
    bne _a1
    inc ptr0+1
_a1:
    inc ptr1
    bne _lp
    inc ptr1+1
    jmp _lp
_done:
    bit LC_ROM_ON
    lda ptr1
    sta prog_end
    lda ptr1+1
    sta prog_end+1
    rts
