; ============================================================================
; lexer.asm - Lexer Python (espaces, commentaires, identifiants, mots-cles,
;             entiers dec/hex/bin, chaines avec echappements, operateurs)
; ============================================================================

; ----------------------------------------------------------------------------
; skip_spaces - Saute espaces et tabulations sur la ligne courante
; ----------------------------------------------------------------------------
skip_spaces:
    ldy #0
_loop:
    lda (src_ptr),y
    cmp #' '
    beq _adv
    cmp #KEY_TAB
    beq _adv
    rts
_adv:
    inc src_ptr
    bne _loop
    inc src_ptr+1
    jmp _loop

; ----------------------------------------------------------------------------
; advance_src_1 - Avance src_ptr de 1
; ----------------------------------------------------------------------------
advance_src_1:
    inc src_ptr
    bne _done
    inc src_ptr+1
_done:
    rts

; ----------------------------------------------------------------------------
; is_alpha - C=1 si A est A-Z, a-z ou '_'
; ----------------------------------------------------------------------------
is_alpha:
    cmp #'_'
    beq _yes
    cmp #'A'
    bcc _no
    cmp #'Z'+1
    bcc _yes
    cmp #'a'
    bcc _no
    cmp #'z'+1
    bcc _yes
_no:
    clc
    rts
_yes:
    sec
    rts

; ----------------------------------------------------------------------------
; is_digit - C=1 si A est '0'..'9'
; ----------------------------------------------------------------------------
is_digit:
    cmp #'0'
    bcc _no
    cmp #'9'+1
    bcc _yes
_no:
    clc
    rts
_yes:
    sec
    rts

; ----------------------------------------------------------------------------
; is_alnum - C=1 si A est A-Z, a-z, 0-9 ou '_'
; ----------------------------------------------------------------------------
is_alnum:
    jsr is_alpha
    bcs _yes
    jmp is_digit
_yes:
    rts

; ----------------------------------------------------------------------------
; peek_char - Retourne octet courant *(src_ptr) dans A
; ----------------------------------------------------------------------------
peek_char:
    ldy #0
    lda (src_ptr),y
    rts

; ----------------------------------------------------------------------------
; peek_char_1 - Retourne *(src_ptr+1) dans A
; ----------------------------------------------------------------------------
peek_char_1:
    ldy #1
    lda (src_ptr),y
    rts

; ----------------------------------------------------------------------------
; next_tok - Lit le prochain token depuis src_ptr
; Remplit: tok_type, tok_ptr, tok_len, tok_0..2, tok_has_esc, tok_prev_src
; ----------------------------------------------------------------------------
next_tok:
    jsr skip_spaces
    lda src_ptr
    sta tok_prev_src
    sta tok_ptr
    lda src_ptr+1
    sta tok_prev_src+1
    sta tok_ptr+1
    lda #0
    sta tok_len
    sta tok_has_esc
    jsr peek_char
    beq _eof
    cmp #$0A            ; '\n'
    beq _eol
    cmp #$0D            ; '\r'
    beq _eol
    cmp #'#'            ; commentaire
    beq _comment
    cmp #'"'
    beq _string
    cmp #$27            ; '\''
    beq _string
    jsr is_digit
    bcs _number
    jsr is_alpha
    bcs _ident
    jmp _symbol

_eof:
    lda #TOK_EOF
    sta tok_type
    rts
_comment:
    ; Sauter jusqu'a fin de ligne ou EOF
_cml:
    jsr peek_char
    beq _eof
    cmp #$0A
    beq _eol
    cmp #$0D
    beq _eol
    jsr advance_src_1
    jmp _cml
_eol:
    lda #TOK_EOL
    sta tok_type
    rts

; --- Nombres (decimal, 0x..., 0b...) ---
_number:
    lda #0
    sta tok_0
    sta tok_1
    sta tok_2
    jsr peek_char
    cmp #'0'
    bne _dec
    jsr peek_char_1
    cmp #'x'
    beq _hex
    cmp #'X'
    beq _hex
    cmp #'b'
    beq _bin
    cmp #'B'
    beq _bin
_dec:
    lda #0
    sta m_a0
    sta m_a1
    sta m_a2
_decloop:
    jsr peek_char
    jsr is_digit
    bcc _num_done
    ; Ignorer '_' dans les literaux si besoin (non, simple)
    and #$0F
    pha
    ; m_a = m_a * 10 + digit = (m_a << 3) + (m_a << 1) + digit
    asl m_a0
    rol m_a1
    rol m_a2
    lda m_a0
    sta m_b0
    lda m_a1
    sta m_b1
    lda m_a2
    sta m_b2
    asl m_a0
    rol m_a1
    rol m_a2
    asl m_a0
    rol m_a1
    rol m_a2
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
    pla
    clc
    adc m_a0
    sta m_a0
    bcc _dnc
    inc m_a1
    bne _dnc
    inc m_a2
_dnc:
    jsr advance_src_1
    jmp _decloop

_hex:
    jsr advance_src_1
    jsr advance_src_1
    lda #0
    sta m_a0
    sta m_a1
    sta m_a2
_hexloop:
    jsr peek_char
    jsr _hex_val
    bcs _num_done
    pha
    ldx #4
_hs:
    asl m_a0
    rol m_a1
    rol m_a2
    dex
    bne _hs
    pla
    ora m_a0
    sta m_a0
    jsr advance_src_1
    jmp _hexloop

_bin:
    jsr advance_src_1
    jsr advance_src_1
    lda #0
    sta m_a0
    sta m_a1
    sta m_a2
_binloop:
    jsr peek_char
    cmp #'0'
    beq _b0
    cmp #'1'
    beq _b1
    jmp _num_done
_b0:
    clc
    bcc _bs
_b1:
    sec
_bs:
    rol m_a0
    rol m_a1
    rol m_a2
    jsr advance_src_1
    jmp _binloop

_num_done:
    lda m_a0
    sta tok_0
    lda m_a1
    sta tok_1
    lda m_a2
    sta tok_2
    lda #TOK_INT
    sta tok_type
    rts

_hex_val:
    cmp #'0'
    bcc _hx_no
    cmp #'9'+1
    bcc _hx_d
    jsr uppercase_a
    cmp #'A'
    bcc _hx_no
    cmp #'F'+1
    bcs _hx_no
    sec
    sbc #'A'-10
    clc
    rts
_hx_d:
    sec
    sbc #'0'
    clc
    rts
_hx_no:
    sec
    rts

; --- Chaines '...' ou "..." ---
_string:
    sta z_tmp           ; quote char
    jsr advance_src_1
    lda src_ptr
    sta tok_ptr
    lda src_ptr+1
    sta tok_ptr+1
    lda #0
    sta tok_len
    sta tok_has_esc
_sloop:
    jsr peek_char
    beq _unterm
    cmp #$0A
    beq _unterm
    cmp #$0D
    beq _unterm
    cmp z_tmp
    beq _send
    cmp #$5C            ; '\\'
    bne _snorm
    lda #1
    sta tok_has_esc
    jsr advance_src_1
    jsr peek_char
    beq _unterm
_snorm:
    inc tok_len
    jsr advance_src_1
    jmp _sloop
_send:
    jsr advance_src_1
    lda #TOK_STR
    sta tok_type
    rts
_unterm:
    lda #ERR_SYNTAX
    jmp raise_error

; --- Identifiants & mots-cles ---
_ident:
    lda src_ptr
    sta tok_ptr
    lda src_ptr+1
    sta tok_ptr+1
    lda #0
    sta tok_len
_idloop:
    jsr peek_char
    jsr is_alnum
    bcc _id_done
    inc tok_len
    jsr advance_src_1
    jmp _idloop
_id_done:
    jsr match_keyword
    sta tok_type
    rts

; --- Symboles et operateurs 1 ou 2 caracteres ---
_symbol:
    jsr peek_char
    sta z_tmp
    jsr advance_src_1
    jsr peek_char
    sta z_tmp2
    lda z_tmp
    cmp #'+'
    beq _s_plus
    cmp #'-'
    beq _s_minus
    cmp #'*'
    beq _s_star
    cmp #'/'
    beq _s_slash
    cmp #'%'
    beq _s_pct
    cmp #'='
    beq _s_eq
    cmp #'!'
    beq _s_bang
    cmp #'<'
    beq _s_lt
    cmp #'>'
    beq _s_gt
    cmp #'&'
    beq _s_amp
    cmp #'|'
    beq _s_pipe
    cmp #'^'
    beq _s_caret
    cmp #'~'
    beq _s_tilde
    cmp #'('
    beq _s_lp
    cmp #')'
    beq _s_rp
    cmp #'['
    beq _s_lb
    cmp #']'
    beq _s_rb
    cmp #','
    beq _s_comma
    cmp #':'
    beq _s_colon
    cmp #';'
    beq _s_semi
    cmp #'.'
    beq _s_dot
    cmp #'{'
    beq _s_lbrace
    cmp #'}'
    beq _s_rbrace
    lda #ERR_SYNTAX
    jmp raise_error

_s_plus:
    lda z_tmp2
    cmp #'='
    bne _sp1
    jsr advance_src_1
    lda #TOK_PLUSEQ
    sta tok_type
    rts
_sp1:
    lda #TOK_PLUS
    sta tok_type
    rts

_s_minus:
    lda z_tmp2
    cmp #'='
    bne _sm1
    jsr advance_src_1
    lda #TOK_MINUSEQ
    sta tok_type
    rts
_sm1:
    lda #TOK_MINUS
    sta tok_type
    rts

_s_star:
    lda z_tmp2
    cmp #'*'
    beq _s_pow
    cmp #'='
    beq _s_stareq
    lda #TOK_STAR
    sta tok_type
    rts
_s_pow:
    jsr advance_src_1
    lda #TOK_POW
    sta tok_type
    rts
_s_stareq:
    jsr advance_src_1
    lda #TOK_STAREQ
    sta tok_type
    rts

_s_slash:
    lda z_tmp2
    cmp #'/'
    beq _s_dslash
    lda #TOK_SLASH
    sta tok_type
    rts
_s_dslash:
    jsr advance_src_1
    jsr peek_char
    cmp #'='
    bne _sd1
    jsr advance_src_1
    lda #TOK_DSLASH_EQ
    sta tok_type
    rts
_sd1:
    lda #TOK_DSLASH
    sta tok_type
    rts

_s_pct:
    lda z_tmp2
    cmp #'='
    bne _spc1
    jsr advance_src_1
    lda #TOK_MODEQ
    sta tok_type
    rts
_spc1:
    lda #TOK_PERCENT
    sta tok_type
    rts

_s_eq:
    lda z_tmp2
    cmp #'='
    bne _seq1
    jsr advance_src_1
    lda #TOK_EQ
    sta tok_type
    rts
_seq1:
    lda #TOK_ASSIGN
    sta tok_type
    rts

_s_bang:
    lda z_tmp2
    cmp #'='
    bne _bad_tok
    jsr advance_src_1
    lda #TOK_NE
    sta tok_type
    rts
_bad_tok:
    lda #ERR_SYNTAX
    jmp raise_error

_s_lt:
    lda z_tmp2
    cmp #'='
    beq _s_le
    cmp #'<'
    beq _s_shl
    lda #TOK_LT
    sta tok_type
    rts
_s_le:
    jsr advance_src_1
    lda #TOK_LE
    sta tok_type
    rts
_s_shl:
    jsr advance_src_1
    lda #TOK_SHL
    sta tok_type
    rts

_s_gt:
    lda z_tmp2
    cmp #'='
    beq _s_ge
    cmp #'>'
    beq _s_shr
    lda #TOK_GT
    sta tok_type
    rts
_s_ge:
    jsr advance_src_1
    lda #TOK_GE
    sta tok_type
    rts
_s_shr:
    jsr advance_src_1
    lda #TOK_SHR
    sta tok_type
    rts

_s_amp:
    lda #TOK_AMP
    sta tok_type
    rts
_s_pipe:
    lda #TOK_PIPE
    sta tok_type
    rts
_s_caret:
    lda #TOK_CARET
    sta tok_type
    rts
_s_tilde:
    lda #TOK_TILDE
    sta tok_type
    rts
_s_lp:
    lda #TOK_LPAREN
    sta tok_type
    rts
_s_rp:
    lda #TOK_RPAREN
    sta tok_type
    rts
_s_lb:
    lda #TOK_LBRACK
    sta tok_type
    rts
_s_rb:
    lda #TOK_RBRACK
    sta tok_type
    rts
_s_comma:
    lda #TOK_COMMA
    sta tok_type
    rts
_s_colon:
    lda #TOK_COLON
    sta tok_type
    rts
_s_semi:
    lda #TOK_SEMI
    sta tok_type
    rts
_s_dot:
    lda #TOK_DOT
    sta tok_type
    rts
_s_lbrace:
    lda #TOK_LBRACE
    sta tok_type
    rts
_s_rbrace:
    lda #TOK_RBRACE
    sta tok_type
    rts

; ----------------------------------------------------------------------------
; unget_tok - Rewind src_ptr au debut du token courant
; ----------------------------------------------------------------------------
unget_tok:
    lda tok_prev_src
    sta src_ptr
    lda tok_prev_src+1
    sta src_ptr+1
    rts

; ----------------------------------------------------------------------------
; match_keyword - Teste si (tok_ptr, tok_len) est un mot-cle Python
; Retourne TOK_* dans A (TOK_IDENT si pas mot-cle)
; ----------------------------------------------------------------------------
match_keyword:
    lda tok_len
    cmp #2
    bcc _not_kw2        ; len < 2: jamais un mot-cle Python
    cmp #9
    bcs _not_kw2        ; len >= 9: jamais un mot-cle Python
    lda tok_ptr
    sta ptr0
    lda tok_ptr+1
    sta ptr0+1
    lda #<kw_table
    sta ptr1
    lda #>kw_table
    sta ptr1+1
_loop2:
    ldy #0
    lda (ptr1),y
    beq _not_kw2
    sta z_tmp           ; token id
    iny
    lda (ptr1),y        ; len
    sta z_tmp2
    cmp tok_len
    bne _skip2
    ; Comparer caracteres
    clc
    lda ptr1
    adc #2
    sta ptr2
    lda ptr1+1
    adc #0
    sta ptr2+1
    ldy #0
_cmp2:
    lda (ptr0),y
    jsr lowercase_a
    sta z_tmp3
    lda (ptr2),y
    jsr lowercase_a
    cmp z_tmp3
    bne _skip2
    iny
    cpy z_tmp2
    bne _cmp2
    lda z_tmp
    rts
_skip2:
    lda z_tmp2
    clc
    adc #2
    adc ptr1
    sta ptr1
    bcc _loop2
    inc ptr1+1
    jmp _loop2
_not_kw2:
    lda #TOK_IDENT
    rts

; Table des mots-cles: (tok_id, len, ascii...)
kw_table:
    .byte TOK_AND, 3
    .text "and"
    .byte TOK_OR, 2
    .text "or"
    .byte TOK_NOT, 3
    .text "not"
    .byte TOK_IN, 2
    .text "in"
    .byte TOK_TRUE, 4
    .text "True"
    .byte TOK_FALSE, 5
    .text "False"
    .byte TOK_NONE, 4
    .text "None"
    .byte TOK_IF, 2
    .text "if"
    .byte TOK_ELIF, 4
    .text "elif"
    .byte TOK_ELSE, 4
    .text "else"
    .byte TOK_WHILE, 5
    .text "while"
    .byte TOK_FOR, 3
    .text "for"
    .byte TOK_DEF, 3
    .text "def"
    .byte TOK_RETURN, 6
    .text "return"
    .byte TOK_BREAK, 5
    .text "break"
    .byte TOK_CONTINUE, 8
    .text "continue"
    .byte TOK_PASS, 4
    .text "pass"
    .byte TOK_GLOBAL, 6
    .text "global"
    .byte 0

; ----------------------------------------------------------------------------
; tok_str_to_acc - Decode chaine courante (tok_ptr..fin quote) dans ACC=T_STR
; Gere \n, \t, \r, \\, \', \" ; zero-copie si PROG_BUF sans echappement
; ----------------------------------------------------------------------------
tok_str_to_acc:
    lda tok_has_esc
    bne _need_copy
    lda in_repl
    bne _need_copy
    ; Zero-copie directe dans PROG_BUF!
    lda #T_STR
    sta acc_t
    lda tok_ptr
    sta acc_0
    lda tok_ptr+1
    sta acc_1
    lda tok_len
    sta acc_2
    rts
_need_copy:
    lda tok_len
    ldy #0
    jsr heap_alloc      ; ptr1 = dest
    lda tok_ptr
    sta ptr0
    lda tok_ptr+1
    sta ptr0+1
    ; Decrementer ptr0 de 1 pour lire le quote ouvrant
    lda ptr0
    bne _d1
    dec ptr0+1
_d1:
    dec ptr0
    ldy #0
    lda (ptr0),y
    sta z_tmp           ; quote char
    ; Revenir au 1er char de la chaine
    inc ptr0
    bne _i1
    inc ptr0+1
_i1:
    lda ptr1
    sta z_p1
    lda ptr1+1
    sta z_p1+1
    ldx #0
_cloop:
    ldy #0
    lda (ptr0),y
    cmp z_tmp
    beq _cdone
    cmp #$5C            ; '\\'
    bne _cput
    inc ptr0
    bne _ca1
    inc ptr0+1
_ca1:
    lda (ptr0),y
    cmp #'n'
    beq _cn
    cmp #'t'
    beq _ct
    cmp #'r'
    beq _cr
    jmp _cput
_cn:
    lda #$0A
    jmp _cput
_ct:
    lda #$09
    jmp _cput
_cr:
    lda #$0D
_cput:
    sta (z_p1),y
    inc ptr0
    bne _ca2
    inc ptr0+1
_ca2:
    inc z_p1
    bne _ca3
    inc z_p1+1
_ca3:
    inx
    jmp _cloop
_cdone:
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    stx acc_2
    rts
