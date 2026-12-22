; ============================================================================
; builtins.asm - Fonctions integrees Python & extensions materielles Apple //e
;                + methodes de listes et de chaines
; ============================================================================

; ----------------------------------------------------------------------------
; builtin_print - print(a, b, ..., sep=" ", end="\n")
; Appele directement depuis expr.asm juste apres consommation de '('
; ----------------------------------------------------------------------------
builtin_print:
    ; Valeurs par defaut: sep=" ", end="\n"
    lda #<s_def_sep
    sta print_sep_ptr
    lda #>s_def_sep
    sta print_sep_ptr+1
    lda #1
    sta print_sep_len
    lda #<s_def_end
    sta print_end_ptr
    lda #>s_def_end
    sta print_end_ptr+1
    lda #1
    sta print_end_len
    lda #0
    pha                 ; nb args affiches (sur pile HW, preserve face a get_binop_prec!)
    lda #0
    sta z_str_mode
    ; tok_type contient DEJA le 1er token apres '(' (consomme par expr.asm)
    lda tok_type
    cmp #TOK_RPAREN
    beq _pr_end_pop

_pr_loop:
    ; Tester keyword args sep= ou end=
    lda tok_type
    cmp #TOK_IDENT
    bne _pr_val
    lda src_ptr
    pha
    lda src_ptr+1
    pha
    lda tok_ptr
    pha
    lda tok_ptr+1
    pha
    lda tok_len
    pha
    lda tok_prev_src
    pha
    lda tok_prev_src+1
    pha
    ; Verifier si suivi de '='
    jsr next_tok
    lda tok_type
    cmp #TOK_ASSIGN
    beq _pr_kw
    ; Pas un kwarg: restaurer
    pla
    sta tok_prev_src+1
    pla
    sta tok_prev_src
    pla
    sta tok_len
    pla
    sta tok_ptr+1
    pla
    sta tok_ptr
    pla
    sta src_ptr+1
    pla
    sta src_ptr
    lda #TOK_IDENT
    sta tok_type
    jmp _pr_val

_pr_kw:
    pla ; jeter prev_src
    pla
    pla ; len
    sta z_nlen
    pla
    sta ptr0+1
    pla
    sta ptr0
    pla ; jeter old src_ptr
    pla
    ; Tester 'sep' ou 'end'
    lda z_nlen
    cmp #3
    bne _pr_badkw
    ldy #0
    lda (ptr0),y
    jsr lowercase_a
    cmp #'s'
    bne _chk_end
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'e'
    bne _pr_badkw
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'p'
    bne _pr_badkw
    ; Evaluer sep=...
    jsr next_tok
    jsr eval_expr
    lda err_code
    bne _pr_ret_pop
    lda acc_t
    cmp #T_STR
    bne _pr_type_pop
    lda acc_0
    sta print_sep_ptr
    lda acc_1
    sta print_sep_ptr+1
    lda acc_2
    sta print_sep_len
    jmp _pr_next_arg
_chk_end:
    ldy #0
    lda (ptr0),y
    jsr lowercase_a
    cmp #'e'
    bne _pr_badkw
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'n'
    bne _pr_badkw
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'d'
    bne _pr_badkw
    jsr next_tok
    jsr eval_expr
    lda err_code
    bne _pr_ret_pop
    lda acc_t
    cmp #T_STR
    bne _pr_type_pop
    lda acc_0
    sta print_end_ptr
    lda acc_1
    sta print_end_ptr+1
    lda acc_2
    sta print_end_len
    jmp _pr_next_arg
_pr_badkw:
    pla
    lda #ERR_SYNTAX
    jmp raise_error
_pr_type_pop:
    pla
    lda #ERR_TYPE
    jmp raise_error

_pr_val:
    jsr eval_expr
    lda err_code
    bne _pr_ret_pop
    ; Afficher separateur si pas le 1er arg
    pla
    pha
    beq _pr_no_sep
    lda print_sep_ptr
    sta ptr0
    lda print_sep_ptr+1
    sta ptr0+1
    lda print_sep_len
    jsr print_str_len
_pr_no_sep:
    ; Sauver sep/end au cas ou print() contient un appel utilisateur
    lda print_sep_ptr
    pha
    lda print_sep_ptr+1
    pha
    lda print_sep_len
    pha
    lda print_end_ptr
    pha
    lda print_end_ptr+1
    pha
    lda print_end_len
    pha
    lda #0
    sta z_str_mode
    jsr print_val_acc
    pla
    sta print_end_len
    pla
    sta print_end_ptr+1
    pla
    sta print_end_ptr
    pla
    sta print_sep_len
    pla
    sta print_sep_ptr+1
    pla
    sta print_sep_ptr
    ; Incrementer nb args affiches sur sommet de pile
    pla
    clc
    adc #1
    pha
_pr_next_arg:
    lda tok_type
    cmp #TOK_COMMA
    bne _pr_expect_rp
    jsr next_tok
    lda tok_type
    cmp #TOK_RPAREN
    beq _pr_end_pop
    jmp _pr_loop
_pr_expect_rp:
    cmp #TOK_RPAREN
    beq _pr_end_pop
    pla
    lda #ERR_SYNTAX
    jmp raise_error
_pr_end_pop:
    pla
_pr_end:
    lda print_end_ptr
    sta ptr0
    lda print_end_ptr+1
    sta ptr0+1
    lda print_end_len
    jsr print_str_len
    jsr acc_set_none
    jmp next_tok        ; consomme ')'
_pr_ret_pop:
    pla
_pr_ret:
    rts

s_def_sep: .text " "
s_def_end: .byte $0A

; ----------------------------------------------------------------------------
; dispatch_builtin - Recherche (z_nlo, z_nhi, z_nlen) dans table builtins
; Arguments dans ARG_TYPES/B0/B1/B2, nb args dans z_argc
; ----------------------------------------------------------------------------
dispatch_builtin:
    lda z_nlo
    sta ptr0
    lda z_nhi
    sta ptr0+1
    lda #<builtin_table
    sta ptr1
    lda #>builtin_table
    sta ptr1+1
_loop:
    ldy #0
    lda (ptr1),y
    beq _not_found
    sta z_tmp           ; name len
    cmp z_nlen
    bne _skip
    ; Comparer caracteres
    clc
    lda ptr1
    adc #1
    sta ptr2
    lda ptr1+1
    adc #0
    sta ptr2+1
    ldy #0
_cmp:
    lda (ptr0),y
    jsr lowercase_a
    cmp (ptr2),y
    bne _skip
    iny
    cpy z_tmp
    bne _cmp
    ; Trouve! Lire adresse handler (ptr2 + z_tmp)
    lda (ptr2),y
    sta z_p0
    iny
    lda (ptr2),y
    sta z_p0+1
    jmp (z_p0)
_skip:
    lda z_tmp
    clc
    adc #3              ; len byte + 2-byte address
    adc ptr1
    sta ptr1
    bcc _loop
    inc ptr1+1
    jmp _loop
_not_found:
    lda #ERR_NAME
    jmp raise_error

; Macro d'entree table builtin
b_entry .macro name, handler
    .byte len(\name)
    .text \name
    .word \handler
.endm

builtin_table:
    b_entry "input",    bi_input
    b_entry "len",      bi_len
    b_entry "range",    bi_range
    b_entry "int",      bi_int
    b_entry "str",      bi_str
    b_entry "bool",     bi_bool
    b_entry "abs",      bi_abs
    b_entry "min",      bi_min
    b_entry "max",      bi_max
    b_entry "sum",      bi_sum
    b_entry "chr",      bi_chr
    b_entry "ord",      bi_ord
    b_entry "hex",      bi_hex
    b_entry "bin",      bi_bin
    b_entry "type",     bi_type
    b_entry "list",     bi_list
    b_entry "tuple",    bi_tuple
    b_entry "dict",     bi_dict
    b_entry "pow",      bi_pow
    ; Extensions materielles Apple //e
    b_entry "cls",      bi_cls
    b_entry "home",     bi_cls
    b_entry "gr",       bi_gr
    b_entry "hgr",      bi_hgr
    b_entry "hcolor",   bi_hcolor
    b_entry "hplot",    bi_hplot
    b_entry "hline",    bi_hline
    b_entry "hclear",   bi_hclear
    b_entry "text",     bi_text
    b_entry "color",    bi_color
    b_entry "plot",     bi_plot
    b_entry "htab",     bi_htab
    b_entry "vtab",     bi_vtab
    b_entry "peek",     bi_peek
    b_entry "poke",     bi_poke
    b_entry "beep",     bi_beep
    b_entry "tone",     bi_tone
    b_entry "key",      bi_key
    b_entry "wait",     bi_wait
    b_entry "rnd",      bi_rnd
    .byte 0

; --- Helper pour charger argument X dans ACC ---
load_arg_acc:
    lda ARG_TYPES,x
    sta acc_t
    lda ARG_B0,x
    sta acc_0
    lda ARG_B1,x
    sta acc_1
    lda ARG_B2,x
    sta acc_2
    rts

; --- Helper erreur argcount / type ---
bi_argc_err:
    lda #ERR_ARGCOUNT
    jmp raise_error
bi_type_err:
    lda #ERR_TYPE
    jmp raise_error
bi_val_err:
    lda #ERR_VALUE
    jmp raise_error

; --- input([prompt]) ---
bi_input:
    lda z_argc
    beq _no_p
    cmp #1
    bne bi_argc_err
    ldx #0
    jsr load_arg_acc
    lda #0
    sta z_str_mode
    jsr print_val_acc
_no_p:
    lda #120
    jsr read_line       ; -> LINE_BUF, len dans A, C=1 si CTRL-C
    bcs _inp_abort
    pha                 ; len
    lda #<LINE_BUF
    sta ptr0
    lda #>LINE_BUF
    sta ptr0+1
    pla
    jmp str_copy_to_heap
_inp_abort:
    lda #ERR_INTERRUPT
    jmp raise_error

; --- len(x) ---
bi_len:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_STR
    beq _len_s
    cmp #T_LIST
    beq _len_l
    cmp #T_TUPLE
    beq _len_l
    cmp #T_DICT
    beq _len_l
    jmp bi_type_err
_len_s:
    lda ARG_B2
    jmp bi_ret_u8
_len_l:
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    ldy #0
    lda (ptr0),y
bi_ret_u8:
    sta acc_0
    lda #0
    sta acc_1
    sta acc_2
    lda #T_INT
    sta acc_t
    rts

; --- range(stop) / range(start, stop[, step]) ---
bi_range:
    ; Defauts: start=0, step=1
    lda #0
    sta z_v0
    sta z_v1
    sta z_v2
    lda #1
    sta z_r_step0
    lda #0
    sta z_r_step1
    sta z_r_step2
    lda z_argc
    cmp #1
    beq _rng1
    cmp #2
    beq _rng2
    cmp #3
    beq _rng3
    jmp bi_argc_err
_rng1:
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta z_r_stop0
    lda ARG_B1
    sta z_r_stop1
    lda ARG_B2
    sta z_r_stop2
    jmp range_new
_rng2:
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta z_v0
    lda ARG_B1
    sta z_v1
    lda ARG_B2
    sta z_v2
    lda ARG_B0+1
    sta z_r_stop0
    lda ARG_B1+1
    sta z_r_stop1
    lda ARG_B2+1
    sta z_r_stop2
    jmp range_new
_rng3:
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+2
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta z_v0
    lda ARG_B1
    sta z_v1
    lda ARG_B2
    sta z_v2
    lda ARG_B0+1
    sta z_r_stop0
    lda ARG_B1+1
    sta z_r_stop1
    lda ARG_B2+1
    sta z_r_stop2
    lda ARG_B0+2
    sta z_r_step0
    lda ARG_B1+2
    sta z_r_step1
    lda ARG_B2+2
    sta z_r_step2
    ora z_r_step0
    ora z_r_step1
    beq bi_val_err     ; step == 0 interdit!
    jmp range_new

; --- int(x) ---
bi_int:
    lda z_argc
    beq _int_zero
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    beq _int_same
    cmp #T_BOOL
    beq _int_bool
    cmp #T_STR
    beq _int_str
    jmp bi_type_err
_int_zero:
    lda #0
    sta acc_0
    sta acc_1
    sta acc_2
    lda #T_INT
    sta acc_t
    rts
_int_same:
    ldx #0
    jmp load_arg_acc
_int_bool:
    lda ARG_B0
    sta acc_0
    lda #0
    sta acc_1
    sta acc_2
    lda #T_INT
    sta acc_t
    rts
_int_str:
    ; Parser chaine entiere optionnellement signee
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    lda ARG_B2
    sta z_k
    beq bi_val_err
    lda #0
    sta m_a0
    sta m_a1
    sta m_a2
    sta z_flag
    ldy #0
    lda (ptr0),y
    cmp #'-'
    bne _chk_plus
    lda #1
    sta z_flag
    iny
    jmp _is_digits
_chk_plus:
    cmp #'+'
    bne _is_digits
    iny
_is_digits:
    cpy z_k
    bcs bi_val_err
_is_loop:
    cpy z_k
    beq _is_done
    lda (ptr0),y
    jsr is_digit
    bcc bi_val_err
    and #$0F
    sta z_tmp
    ; m_a = m_a * 10 + digit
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
    jsr math_add
    clc
    lda m_a0
    adc z_tmp
    sta m_a0
    bcc _nc
    inc m_a1
    bne _nc
    inc m_a2
_nc:
    iny
    jmp _is_loop
_is_done:
    lda z_flag
    beq _is_pos
    jsr math_neg_a
_is_pos:
    jmp acc_set_int_ma

; --- str(x) ---
bi_str:
    lda z_argc
    beq _str_empty
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_STR
    beq _str_same
    cmp #T_INT
    beq _str_int
    cmp #T_BOOL
    beq bi_str_bool
    cmp #T_NONE
    beq bi_str_none
    jmp bi_type_err
_str_empty:
    lda #T_STR
    sta acc_t
    lda #0
    sta acc_2
    rts
_str_same:
    ldx #0
    jmp load_arg_acc
_str_int:
    lda ARG_B0
    sta m_a0
    lda ARG_B1
    sta m_a1
    lda ARG_B2
    sta m_a2
    jsr fmt_i24_tmp
bi_copy_tmp_str:
    pha
    lda #<TMP_STR
    sta ptr0
    lda #>TMP_STR
    sta ptr0+1
    pla
    jmp str_copy_to_heap
bi_str_bool:
    lda ARG_B0
    beq _sb_f
    lda #<s_true
    sta ptr0
    lda #>s_true
    sta ptr0+1
    lda #4
    jmp str_copy_to_heap
_sb_f:
    lda #<s_false
    sta ptr0
    lda #>s_false
    sta ptr0+1
    lda #5
    jmp str_copy_to_heap
bi_str_none:
    lda #<s_none
    sta ptr0
    lda #>s_none
    sta ptr0+1
    lda #4
    jmp str_copy_to_heap

; --- bool(x) ---
bi_bool:
    lda z_argc
    beq _bf
    cmp #1
    bne bi_argc_err
    ldx #0
    jsr load_arg_acc
    jsr acc_is_truthy
    jmp acc_set_bool
_bf:
    lda #0
    jmp acc_set_bool

; --- abs(x) ---
bi_abs:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta m_a0
    lda ARG_B1
    sta m_a1
    lda ARG_B2
    sta m_a2
    bpl _abs_ok
    jsr math_neg_a
_abs_ok:
    jmp acc_set_int_ma

; --- min(...) / max(...) ---
bi_min:
    lda #0
    sta z_flag2         ; 0 = min
    jmp bi_minmax_common
bi_max:
    lda #1
    sta z_flag2         ; 1 = max
bi_minmax_common:
    lda z_argc
    beq bi_argc_err
    cmp #1
    bne _mm_args
    ; 1 arg: liste ou tuple!
    lda ARG_TYPES
    cmp #T_LIST
    beq _mm_seq
    cmp #T_TUPLE
    bne bi_type_err
_mm_seq:
    lda ARG_B0
    sta z_p0
    lda ARG_B1
    sta z_p0+1
    ldy #0
    lda (z_p0),y
    sta z_k
    beq bi_val_err
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda #0
    jsr list_get
    jsr acc_to_ma
    lda #1
    sta z_i
_mml:
    lda z_i
    cmp z_k
    beq _mm_done
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_i
    jsr list_get
    lda acc_t
    cmp #T_INT
    bne bi_type_err
    lda m_a0
    sta z_v0
    lda m_a1
    sta z_v1
    lda m_a2
    sta z_v2
    lda acc_0
    sta m_b0
    lda acc_1
    sta m_b1
    lda acc_2
    sta m_b2
    jsr math_cmp_s24     ; m_a vs m_b
    jsr _mm_pick
    inc z_i
    jmp _mml
_mm_args:
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta m_a0
    lda ARG_B1
    sta m_a1
    lda ARG_B2
    sta m_a2
    lda #1
    sta z_i
_mma:
    lda z_i
    cmp z_argc
    beq _mm_done
    tax
    lda ARG_TYPES,x
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0,x
    sta m_b0
    lda ARG_B1,x
    sta m_b1
    lda ARG_B2,x
    sta m_b2
    jsr math_cmp_s24
    jsr _mm_pick
    inc z_i
    jmp _mma
_mm_pick:
    ldx z_flag2
    bne _pick_max
    cmp #1              ; min: si best > cand, prendre cand
    beq _take_b
    rts
_pick_max:
    cmp #$FF            ; max: si best < cand, prendre cand
    beq _take_b
    rts
_take_b:
    lda m_b0
    sta m_a0
    lda m_b1
    sta m_a1
    lda m_b2
    sta m_a2
    rts
_mm_done:
    jmp acc_set_int_ma

; --- sum(lst) ---
bi_sum:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_LIST
    beq _sum_ok
    cmp #T_TUPLE
    bne bi_type_err
_sum_ok:
    lda ARG_B0
    sta z_p0
    lda ARG_B1
    sta z_p0+1
    ldy #0
    lda (z_p0),y
    sta z_k
    lda #0
    sta m_a0
    sta m_a1
    sta m_a2
    sta z_i
_sml:
    lda z_i
    cmp z_k
    beq _sm_done
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_i
    jsr list_get
    lda acc_t
    cmp #T_INT
    bne bi_type_err
    clc
    lda m_a0
    adc acc_0
    sta m_a0
    lda m_a1
    adc acc_1
    sta m_a1
    lda m_a2
    adc acc_2
    sta m_a2
    inc z_i
    jmp _sml
_sm_done:
    jmp acc_set_int_ma

; --- chr(n) ---
bi_chr:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta TMP_STR
    lda #<TMP_STR
    sta ptr0
    lda #>TMP_STR
    sta ptr0+1
    lda #1
    jmp str_copy_to_heap

; --- ord(s) ---
bi_ord:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_STR
    bne bi_type_err
    lda ARG_B2
    cmp #1
    bne bi_val_err
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    jmp bi_ret_u8

; --- hex(n) / bin(n) ---
bi_hex:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta m_a0
    lda ARG_B1
    sta m_a1
    lda ARG_B2
    sta m_a2
    jsr fmt_hex24_tmp
    jmp bi_copy_tmp_str

bi_bin:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta m_a0
    lda ARG_B1
    sta m_a1
    lda ARG_B2
    sta m_a2
    jsr fmt_bin24_tmp
    jmp bi_copy_tmp_str

; --- type(x) ---
bi_type:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    beq _ty_int
    cmp #T_STR
    beq _ty_str
    cmp #T_BOOL
    beq _ty_bool
    cmp #T_LIST
    beq _ty_list
    cmp #T_TUPLE
    beq _ty_tuple
    cmp #T_DICT
    beq _ty_dict
    cmp #T_RANGE
    beq _ty_rng
    lda #<s_ty_none
    sta ptr0
    lda #>s_ty_none
    sta ptr0+1
    lda #8
    jmp str_copy_to_heap
_ty_int:
    lda #<s_ty_int
    sta ptr0
    lda #>s_ty_int
    sta ptr0+1
    lda #3
    jmp str_copy_to_heap
_ty_str:
    lda #<s_ty_str
    sta ptr0
    lda #>s_ty_str
    sta ptr0+1
    lda #3
    jmp str_copy_to_heap
_ty_bool:
    lda #<s_ty_bool
    sta ptr0
    lda #>s_ty_bool
    sta ptr0+1
    lda #4
    jmp str_copy_to_heap
_ty_list:
    lda #<s_ty_list
    sta ptr0
    lda #>s_ty_list
    sta ptr0+1
    lda #4
    jmp str_copy_to_heap
_ty_tuple:
    lda #<s_ty_tuple
    sta ptr0
    lda #>s_ty_tuple
    sta ptr0+1
    lda #5
    jmp str_copy_to_heap
_ty_dict:
    lda #<s_ty_dict
    sta ptr0
    lda #>s_ty_dict
    sta ptr0+1
    lda #4
    jmp str_copy_to_heap
_ty_rng:
    lda #<s_ty_rng
    sta ptr0
    lda #>s_ty_rng
    sta ptr0+1
    lda #5
    jmp str_copy_to_heap

s_ty_int:   .text "int"
s_ty_str:   .text "str"
s_ty_bool:  .text "bool"
s_ty_list:  .text "list"
s_ty_tuple: .text "tuple"
s_ty_dict:  .text "dict"
s_ty_rng:   .text "range"
s_ty_none:  .text "NoneType"

; --- list([iterable]) ---
bi_list:
    lda z_argc
    beq _ls_empty
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_LIST
    beq ls_same
    cmp #T_TUPLE
    beq _ls_from_seq
    cmp #T_DICT
    beq _ls_from_dict
    cmp #T_STR
    beq ls_str
    cmp #T_RANGE
    beq ls_range
    jmp bi_type_err
_ls_from_dict:
    lda ARG_B0
    sta z_p1
    lda ARG_B1
    sta z_p1+1
    jmp dict_keys_from_zp1
_ls_from_seq:
    lda ARG_B0
    sta z_p1
    lda ARG_B1
    sta z_p1+1
    ldy #0
    lda (z_p1),y
    sta z_k
    jsr list_new
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda #0
    sta z_i
_ls_ql:
    lda z_i
    cmp z_k
    beq ls_done
    lda z_p1
    sta ptr0
    lda z_p1+1
    sta ptr0+1
    lda z_i
    jsr list_get
    jsr acc_to_tmp
    jsr list_append
    inc z_i
    jmp _ls_ql
_ls_empty:
    lda #4
    jmp list_new
ls_same:
    ldx #0
    jmp load_arg_acc

; --- tuple([iterable]) ---
bi_tuple:
    lda z_argc
    beq _tp_empty
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_TUPLE
    beq ls_same
    ; Reutiliser bi_list puis changer acc_t en T_TUPLE!
    jsr bi_list
    lda err_code
    bne _tp_ret
    lda #T_TUPLE
    sta acc_t
_tp_ret:
    rts
_tp_empty:
    lda #0
    jmp tuple_new

; --- dict() ---
bi_dict:
    lda z_argc
    bne bi_argc_err
    lda #0
    jmp dict_new
ls_str:
    lda ARG_B0
    sta z_p1
    lda ARG_B1
    sta z_p1+1
    lda ARG_B2
    sta z_k
    jsr list_new
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda #0
    sta z_i
_ls_sl:
    lda z_i
    cmp z_k
    beq ls_done
    ldy z_i
    lda (z_p1),y
    sta TMP_STR
    lda #<TMP_STR
    sta ptr0
    lda #>TMP_STR
    sta ptr0+1
    lda #1
    jsr str_copy_to_heap
    jsr acc_to_tmp
    jsr list_append
    inc z_i
    jmp _ls_sl
ls_range:
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    sta z_v0
    iny
    lda (ptr0),y
    sta z_v1
    iny
    lda (ptr0),y
    sta z_v2
    iny
    lda (ptr0),y
    sta z_r_stop0
    iny
    lda (ptr0),y
    sta z_r_stop1
    iny
    lda (ptr0),y
    sta z_r_stop2
    iny
    lda (ptr0),y
    sta z_r_step0
    iny
    lda (ptr0),y
    sta z_r_step1
    iny
    lda (ptr0),y
    sta z_r_step2
    lda #8
    jsr list_new
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
_lr_loop:
    lda z_v0
    sta m_a0
    lda z_v1
    sta m_a1
    lda z_v2
    sta m_a2
    lda z_r_stop0
    sta m_b0
    lda z_r_stop1
    sta m_b1
    lda z_r_stop2
    sta m_b2
    lda z_r_step2
    bmi _lr_neg
    jsr math_cmp_s24
    bmi _lr_add
    jmp ls_done
_lr_neg:
    jsr math_cmp_s24
    cmp #1
    beq _lr_add
    jmp ls_done
_lr_add:
    lda #T_INT
    sta tmp_t
    lda z_v0
    sta tmp_0
    lda z_v1
    sta tmp_1
    lda z_v2
    sta tmp_2
    jsr list_append
    clc
    lda z_v0
    adc z_r_step0
    sta z_v0
    lda z_v1
    adc z_r_step1
    sta z_v1
    lda z_v2
    adc z_r_step2
    sta z_v2
    jmp _lr_loop
ls_done:
    lda #T_LIST
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

; --- pow(a, b) ---
bi_pow:
    lda z_argc
    cmp #2
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta m_a0
    lda ARG_B1
    sta m_a1
    lda ARG_B2
    sta m_a2
    lda ARG_B0+1
    sta m_b0
    lda ARG_B1+1
    sta m_b1
    lda ARG_B2+1
    sta m_b2
    jsr math_pow24
    bcs bi_val_err
    jmp acc_set_int_ma

; ============================================================================
; Extensions materielles Apple //e
; ============================================================================

bi_cls:
    jsr clear_screen
    jmp acc_set_none

bi_gr:
    jsr ROM_GR
    jmp acc_set_none

; --- hgr([mode]) : 0=mixte 280x160+4 texte, 1=plein ecran 280x192 ---
bi_hgr:
    lda z_argc
    beq _hg_mix
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    jmp _hg_go
_hg_mix:
    lda #0
_hg_go:
    jsr hgr_init
    jmp acc_set_none

; --- hcolor(c) : 0..7 ---
bi_hcolor:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    jsr hgr_set_color
    jmp acc_set_none

; --- hclear([c]) : efface HGR Page 1 en couleur c (0 par defaut) ---
bi_hclear:
    lda z_argc
    beq _hc_blk
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    jmp _hc_go
_hc_blk:
    lda #0
_hc_go:
    jsr hgr_clear_a
    jmp acc_set_none

; --- hplot(x, y) ou hplot(x1, y1, x2, y2) ---
bi_hplot:
    lda z_argc
    cmp #2
    beq _hp_pt
    cmp #4
    beq bi_hline
    jmp bi_argc_err
_hp_pt:
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta h_x0
    lda ARG_B1
    sta h_x0+1
    lda ARG_B0+1
    sta h_y0
    lda ARG_B1+1
    sta h_y0+1
    jsr hgr_plot_xy
    jmp acc_set_none

; --- hline(x1, y1, x2, y2) ---
bi_hline:
    lda z_argc
    cmp #4
    bne bi_argc_err
    ldx #0
_hl_chk:
    lda ARG_TYPES,x
    cmp #T_INT
    bne bi_type_err
    inx
    cpx #4
    bne _hl_chk
    lda ARG_B0
    sta h_x0
    lda ARG_B1
    sta h_x0+1
    lda ARG_B0+1
    sta h_y0
    lda ARG_B1+1
    sta h_y0+1
    lda ARG_B0+2
    sta h_x1
    lda ARG_B1+2
    sta h_x1+1
    lda ARG_B0+3
    sta h_y1
    lda ARG_B1+3
    sta h_y1+1
    jsr hgr_line
    jmp acc_set_none

bi_text:
    jsr ROM_TEXT
    jsr clear_screen
    jmp acc_set_none

bi_color:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    and #$0F
    jsr ROM_SETCOL
    jmp acc_set_none

bi_plot:
    lda z_argc
    cmp #4
    beq _pl4
    cmp #2
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    ldy ARG_B0          ; X (0..39)
    cpy #40
    bcs bi_val_err
    lda ARG_B0+1        ; Y (0..39)
    cmp #40
    bcs bi_val_err
    jsr ROM_PLOT
    jmp acc_set_none
_pl4:
    jsr lo_rect_b0
    jmp acc_set_none

bi_htab:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sec
    sbc #1
    cmp #40
    bcs bi_val_err
    sta CH
    jmp acc_set_none

bi_vtab:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sec
    sbc #1
    cmp #24
    bcs bi_val_err
    sta CV
    jsr ROM_VTAB
    jmp acc_set_none

bi_peek:
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    jmp bi_ret_u8

bi_poke:
    lda z_argc
    cmp #3
    beq _pk3
    cmp #2
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta ptr0
    lda ARG_B1
    sta ptr0+1
    lda ARG_B0+1
    ldy #0
    sta (ptr0),y
    jmp acc_set_none
_pk3:
    jsr poke_fill_b0
    jmp acc_set_none

bi_beep:
    jsr do_beep_short
    jmp acc_set_none

bi_tone:
    lda z_argc
    cmp #2
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta m_a0
    lda ARG_B0+1
    sta m_b0
    jsr do_tone
    jmp acc_set_none

bi_key:
    jsr poll_key
    jmp bi_ret_u8

bi_wait:
    lda z_argc
    beq _wdef
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    jmp _wgo
_wdef:
    lda #100
_wgo:
    jsr ROM_WAIT
    jmp acc_set_none

; --- rnd(n) => 0..n-1  |  rnd(a, b) => a..b inclusif (comme random.randint) ---
bi_rnd:
    lda z_argc
    beq bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda z_argc
    cmp #2
    beq _rnd_ab
    cmp #1
    bne bi_argc_err
    lda ARG_B0
    ora ARG_B1
    ora ARG_B2
    beq bi_val_err
    jsr rng_next24      ; m_a = random positive 0..8388607
    lda ARG_B0
    sta m_b0
    lda ARG_B1
    sta m_b1
    lda ARG_B2
    sta m_b2
    jsr math_udiv24     ; reste dans m_r
    jmp _rnd_ret
_rnd_ab:
    lda ARG_TYPES+1
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta z_v0
    lda ARG_B1
    sta z_v1
    lda ARG_B2
    sta z_v2
    lda ARG_B0+1
    sta m_a0
    lda ARG_B1+1
    sta m_a1
    lda ARG_B2+1
    sta m_a2
    jsr rng_randint_ab
    bcs bi_val_err
_rnd_ret:
    lda #T_INT
    sta acc_t
    lda m_r0
    sta acc_0
    lda m_r1
    sta acc_1
    lda m_r2
    sta acc_2
    rts

; ============================================================================
; dispatch_method - Methodes sur listes et chaines (nom dans WORK_BUF)
; Receveur au sommet de VAL_STK (sous z_argc args sur VAL_STK!)
; ============================================================================
dispatch_method:
    jsr pop_args_to_buf
    jsr val_pop_tmp     ; receveur -> TMP
    lda tmp_t
    cmp #T_LIST
    beq dm_list
    cmp #T_DICT
    beq dm_dict
    cmp #T_STR
    beq dm_str
    lda #ERR_TYPE
    jmp raise_error

dm_dict:
    lda tmp_0
    sta z_p0
    lda tmp_1
    sta z_p0+1
    lda WORK_BUF
    cmp #'g'
    beq _md_get
    cmp #'p'
    beq _md_pop
    cmp #'k'
    beq _md_keys
    cmp #'v'
    beq md_values
    cmp #'c'
    beq md_clear
    lda #ERR_NAME
    jmp raise_error

_md_get:
    lda WORK_BUF+1
    cmp #'e'
    bne md_err
    lda WORK_BUF+2
    cmp #'t'
    bne md_err
    lda WORK_BUF+3
    bne md_err
    lda z_argc
    cmp #1
    beq _mdg_ok
    cmp #2
    beq _mdg_ok
    jmp bi_argc_err
_mdg_ok:
    jsr md_load_key
    jsr dict_get
    bcs _mdg_ret
    lda err_code
    bne _mdg_ret
    lda z_argc
    cmp #2
    bne _mdg_none
    ldx #1
    jmp load_arg_acc
_mdg_none:
    jmp acc_set_none
_mdg_ret:
    rts

_md_pop:
    lda WORK_BUF+1
    cmp #'o'
    bne md_err
    lda WORK_BUF+2
    cmp #'p'
    bne md_err
    lda WORK_BUF+3
    bne md_err
    lda z_argc
    cmp #1
    beq _mdp_ok
    cmp #2
    beq _mdp_ok
    jmp bi_argc_err
_mdp_ok:
    jsr md_load_key
    jsr dict_find
    bcs _mdp_hit
    lda err_code
    bne _mdg_ret
    lda z_argc
    cmp #2
    beq _mdp_def
    lda #ERR_KEY
    jmp raise_error
_mdp_def:
    ldx #1
    jmp load_arg_acc
_mdp_hit:
    sta z_i             ; index a supprimer
    ldy #0
    lda (z_p0),y
    sta z_llen          ; old len
    ; Sauver valeur retour sur pile HW
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_i
    jsr dict_entry_ptr
    ldy #4
    lda (ptr1),y ; t
    pha
    iny
    lda (ptr1),y ; b0
    pha
    iny
    lda (ptr1),y ; b1
    pha
    iny
    lda (ptr1),y ; b2
    pha
    ; Decaler entries [i+1..len-1] de 1 vers la gauche (8 octets/entree)
    lda z_i
    sta z_j
_mdp_sh:
    lda z_j
    clc
    adc #1
    cmp z_llen
    bcs _mdp_done
    pha
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    pla
    jsr dict_entry_ptr
    lda ptr1
    sta ptr2
    lda ptr1+1
    sta ptr2+1
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_j
    jsr dict_entry_ptr  ; dest = ptr1, src = ptr2
    ldy #7
_mdp_cp8:
    lda (ptr2),y
    sta (ptr1),y
    dey
    bpl _mdp_cp8
    inc z_j
    jmp _mdp_sh
_mdp_done:
    ldy #0
    lda z_llen
    sec
    sbc #1
    sta (z_p0),y
    pla
    sta acc_2
    pla
    sta acc_1
    pla
    sta acc_0
    pla
    sta acc_t
    rts

_md_keys:
    lda WORK_BUF+1
    cmp #'e'
    bne md_err
    lda WORK_BUF+2
    cmp #'y'
    bne md_err
    lda WORK_BUF+3
    cmp #'s'
    bne md_err
    lda WORK_BUF+4
    bne md_err
    lda z_argc
    bne bi_argc_err
    lda z_p0
    sta z_p1
    lda z_p0+1
    sta z_p1+1
dict_keys_from_zp1:
    lda #0              ; offset 0 = key
    jmp dkv_common

md_values:
    lda WORK_BUF+1
    cmp #'a'
    bne md_err
    lda WORK_BUF+2
    cmp #'l'
    bne md_err
    lda WORK_BUF+3
    cmp #'u'
    bne md_err
    lda WORK_BUF+4
    cmp #'e'
    bne md_err
    lda WORK_BUF+5
    cmp #'s'
    bne md_err
    lda WORK_BUF+6
    bne md_err
    lda z_argc
    bne bi_argc_err
    lda z_p0
    sta z_p1
    lda z_p0+1
    sta z_p1+1
    lda #4              ; offset 4 = value
dkv_common:
    sta z_tmp4          ; offset dans entry (0=key, 4=val)
    ldy #0
    lda (z_p1),y
    sta z_k
    jsr list_new
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda #0
    sta z_i
_dkv_lp:
    lda z_i
    cmp z_k
    beq _dkv_done
    lda z_p1
    sta ptr0
    lda z_p1+1
    sta ptr0+1
    lda z_i
    jsr dict_entry_ptr
    ldy z_tmp4
    lda (ptr1),y
    sta tmp_t
    iny
    lda (ptr1),y
    sta tmp_0
    iny
    lda (ptr1),y
    sta tmp_1
    iny
    lda (ptr1),y
    sta tmp_2
    jsr list_append
    inc z_i
    jmp _dkv_lp
_dkv_done:
    lda #T_LIST
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

md_clear:
    lda WORK_BUF+1
    cmp #'l'
    bne md_err
    lda WORK_BUF+2
    cmp #'e'
    bne md_err
    lda WORK_BUF+3
    cmp #'a'
    bne md_err
    lda WORK_BUF+4
    cmp #'r'
    bne md_err
    lda WORK_BUF+5
    bne md_err
    lda z_argc
    bne bi_argc_err
    ldy #0
    lda #0
    sta (z_p0),y
    jmp acc_set_none

md_load_key:
    lda ARG_TYPES
    sta z_sv0
    lda ARG_B0
    sta z_sv1
    lda ARG_B1
    sta z_sv2
    lda ARG_B2
    sta z_sv3
    rts

md_err:
    lda #ERR_NAME
    jmp raise_error

dm_list:
    lda WORK_BUF
    cmp #'a'
    beq _m_append
    cmp #'p'
    beq _m_pop
    cmp #'c'
    beq _m_clear
    lda #ERR_NAME
    jmp raise_error

_m_append:
    ; Verifier "append"
    lda WORK_BUF+1
    cmp #'p'
    bne m_err
    lda WORK_BUF+2
    cmp #'p'
    bne m_err
    lda WORK_BUF+3
    cmp #'e'
    bne m_err
    lda WORK_BUF+4
    cmp #'n'
    bne m_err
    lda WORK_BUF+5
    cmp #'d'
    bne m_err
    lda WORK_BUF+6
    bne m_err
    lda z_argc
    cmp #1
    bne bi_argc_err
    lda tmp_0
    sta z_p0
    lda tmp_1
    sta z_p0+1
    lda ARG_TYPES
    sta tmp_t
    lda ARG_B0
    sta tmp_0
    lda ARG_B1
    sta tmp_1
    lda ARG_B2
    sta tmp_2
    jsr list_append
    jmp acc_set_none

_m_pop:
    lda WORK_BUF+1
    cmp #'o'
    bne m_err
    lda WORK_BUF+2
    cmp #'p'
    bne m_err
    lda WORK_BUF+3
    bne m_err
    lda tmp_0
    sta z_p0
    lda tmp_1
    sta z_p0+1
    ldy #0
    lda (z_p0),y
    sta z_llen
    beq _m_pop_empty
    lda z_argc
    beq _pop_last
    cmp #1
    bne bi_argc_err
    lda ARG_TYPES
    cmp #T_INT
    bne bi_type_err
    lda ARG_B0
    sta acc_0
    lda ARG_B1
    sta acc_1
    lda ARG_B2
    sta acc_2
    lda z_llen
    jsr norm_idx
    bcs _m_pop_empty
    sta z_i
    jmp _pop_at
_pop_last:
    lda z_llen
    sec
    sbc #1
    sta z_i
_pop_at:
    ; Lire valeur a retourner
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_i
    jsr list_get
    ; Decaler elements suivants vers la gauche
    lda acc_t
    pha
    lda acc_0
    pha
    lda acc_1
    pha
    lda acc_2
    pha
    lda z_i
    sta z_j
_pop_sh:
    lda z_j
    clc
    adc #1
    cmp z_llen
    bcs _pop_sh_done
    pha
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    pla
    jsr list_get
    jsr acc_to_tmp
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_j
    jsr list_set
    inc z_j
    jmp _pop_sh
_pop_sh_done:
    ldy #0
    lda z_llen
    sec
    sbc #1
    sta (z_p0),y
    pla
    sta acc_2
    pla
    sta acc_1
    pla
    sta acc_0
    pla
    sta acc_t
    rts
_m_pop_empty:
    lda #ERR_INDEX
    jmp raise_error

_m_clear:
    lda WORK_BUF+1
    cmp #'l'
    bne m_err
    lda WORK_BUF+2
    cmp #'e'
    bne m_err
    lda WORK_BUF+3
    cmp #'a'
    bne m_err
    lda WORK_BUF+4
    cmp #'r'
    bne m_err
    lda WORK_BUF+5
    bne m_err
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    ldy #0
    lda #0
    sta (ptr0),y
    jmp acc_set_none

dm_str:
    lda WORK_BUF
    cmp #'u'
    beq m_upper
    cmp #'l'
    beq m_lower
m_err:
    lda #ERR_NAME
    jmp raise_error

m_upper:
    lda WORK_BUF+1
    cmp #'p'
    bne m_err
    lda WORK_BUF+2
    cmp #'p'
    bne m_err
    lda WORK_BUF+3
    cmp #'e'
    bne m_err
    lda WORK_BUF+4
    cmp #'r'
    bne m_err
    lda WORK_BUF+5
    bne m_err
    lda #1
    sta z_flag
    jmp case_conv
m_lower:
    lda WORK_BUF+1
    cmp #'o'
    bne m_err
    lda WORK_BUF+2
    cmp #'w'
    bne m_err
    lda WORK_BUF+3
    cmp #'e'
    bne m_err
    lda WORK_BUF+4
    cmp #'r'
    bne m_err
    lda WORK_BUF+5
    bne m_err
    lda #0
    sta z_flag
case_conv:
    lda z_argc
    bne bi_argc_err
    lda tmp_2
    sta z_tmp3
    ldy #0
    jsr heap_alloc      ; ptr1
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    ldy #0
_cc_lp:
    cpy z_tmp3
    beq _cc_done
    lda (ptr0),y
    ldx z_flag
    bne _to_up
    jsr lowercase_a
    jmp _cc_st
_to_up:
    jsr uppercase_a
_cc_st:
    sta (ptr1),y
    iny
    bne _cc_lp
_cc_done:
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda z_tmp3
    sta acc_2
    rts
