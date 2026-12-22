; ============================================================================
; expr.asm - Evaluateur d'expressions Python par Precedence Climbing
;            Supporte: operateurs Python, listes, indexation, slicing,
;            methodes (.append/.pop/.clear/.upper/.lower), appels def & builtins
; ============================================================================

; Precedences Python 3:
;   1 : or
;   2 : and
;   3 : (not - unaire)
;   4 : == != < <= > >= in not in
;   5 : |
;   6 : ^
;   7 : &
;   8 : << >>
;   9 : + -
;  10 : * / // %
;  11 : (unaire + - ~)
;  12 : ** (associatif a droite!)

; ----------------------------------------------------------------------------
; eval_expr - Point d'entree: evalue une expression entiere -> ACC
; Precondition: tok_type contient le 1er token de l'expression
; Postcondition: tok_type contient le 1er token APRES l'expression
; ----------------------------------------------------------------------------
eval_expr:
    lda #1
    jmp eval_prec

; ----------------------------------------------------------------------------
; eval_prec - Precedence climbing (min_prec dans A)
; ----------------------------------------------------------------------------
eval_prec:
    pha                 ; sauve min_prec (1 octet sur pile HW!)
    jsr eval_unary      ; operande gauche -> ACC
    lda err_code
    bne _ep_err_pop
_loop:
    ; Verifier 'not in' (operateur compose)
    lda tok_type
    cmp #TOK_NOT
    bne _chk_prec
    ; Sauver position et tester si token suivant est 'in'
    lda src_ptr
    pha
    lda src_ptr+1
    pha
    lda tok_prev_src
    pha
    lda tok_prev_src+1
    pha
    jsr next_tok
    lda tok_type
    cmp #TOK_IN
    beq _is_notin
    ; Pas 'not in': restaurer!
    pla
    sta tok_prev_src+1
    pla
    sta tok_prev_src
    pla
    sta src_ptr+1
    pla
    sta src_ptr
    lda #TOK_NOT
    sta tok_type
    jmp _ep_done_pop
_is_notin:
    pla
    pla
    pla
    pla
    lda #TOK_NOTIN
    sta tok_type
_chk_prec:
    lda tok_type
    jsr get_binop_prec  ; retourne prec dans A (0 si pas binop), right_assoc dans z_flag
    beq _ep_done_pop
    sta z_prec
    ; Comparer prec >= min_prec
    pla
    pha
    cmp z_prec
    beq _do_op
    bcs _ep_done_pop    ; min_prec > prec -> sortir
_do_op:
    ; Sauver op et min_prec
    lda tok_type
    sta z_op
    ; Prochaine precedence min: prec si right_assoc, prec+1 sinon
    lda z_prec
    clc
    ldx z_flag
    bne _ra
    adc #1
_ra:
    pha                 ; [min_prec, next_min_prec]
    lda z_op
    pha                 ; [min_prec, next_min_prec, op]

    ; Court-circuit pour 'and' et 'or'
    cmp #TOK_AND
    beq _sc_and
    cmp #TOK_OR
    beq _sc_or

    ; Operateur normal: empiler operande gauche (ACC)
    jsr val_push_acc
    jsr next_tok
    ; Depiler op et next_min_prec pour appel recursif
    pla                 ; op
    sta z_tmp3
    pla                 ; next_min_prec
    tax
    lda z_tmp3
    pha                 ; re-empiler op pour apply_binop
    txa
    jsr eval_prec       ; evalue operande droite -> ACC
    lda err_code
    bne _err_unwind2
    jsr val_pop_tmp     ; gauche -> TMP, droite -> ACC
    pla                 ; op
    jsr apply_binop
    lda err_code
    bne _ep_err_pop
    jmp _loop

_sc_and:
    jsr acc_is_truthy
    bne _sc_eval_rhs
    ; Faux: court-circuit, sauter operande droite, garder ACC
    pla                 ; pop op
    pla                 ; pop next_min_prec
    jsr next_tok
    jsr skip_expr_rhs
    jmp _loop

_sc_or:
    jsr acc_is_truthy
    beq _sc_eval_rhs
    ; Vrai: court-circuit, sauter operande droite, garder ACC
    pla                 ; pop op
    pla                 ; pop next_min_prec
    jsr next_tok
    jsr skip_expr_rhs
    jmp _loop

_sc_eval_rhs:
    pla                 ; pop op (on garde juste resultat de droite)
    pla                 ; pop next_min_prec
    pha
    jsr next_tok
    pla
    jsr eval_prec
    lda err_code
    bne _ep_err_pop
    jmp _loop

_err_unwind2:
    pla
_ep_err_pop:
    pla
    rts
_ep_done_pop:
    pla
    rts

; ----------------------------------------------------------------------------
; skip_expr_rhs - Saute une sous-expression jusqu'a , ) ] : ; EOL EOF ou and/or
; (Utilise pour court-circuit de 'and'/'or')
; ----------------------------------------------------------------------------
skip_expr_rhs:
    lda #0
    sta z_k             ; profondeur () []
_loop:
    lda tok_type
    beq _done           ; EOF
    cmp #TOK_EOL
    beq _done
    cmp #TOK_SEMI
    beq _done
    cmp #TOK_LPAREN
    beq _inc
    cmp #TOK_LBRACK
    beq _inc
    cmp #TOK_RPAREN
    beq _dec
    cmp #TOK_RBRACK
    beq _dec
    ldx z_k
    bne _adv
    cmp #TOK_COMMA
    beq _done
    cmp #TOK_COLON
    beq _done
    cmp #TOK_OR
    beq _done
    cmp #TOK_AND
    beq _done
    jmp _adv
_inc:
    inc z_k
    jmp _adv
_dec:
    lda z_k
    beq _done
    dec z_k
_adv:
    jsr next_tok
    jmp _loop
_done:
    rts

; ----------------------------------------------------------------------------
; get_binop_prec - A=tok_type -> A=precedence (0=pas binop), z_flag=1 si right_assoc
; ----------------------------------------------------------------------------
get_binop_prec:
    ldx #0
    stx z_flag
    cmp #TOK_OR
    beq _p1
    cmp #TOK_AND
    beq _p2
    cmp #TOK_EQ
    beq _p4
    cmp #TOK_NE
    beq _p4
    cmp #TOK_LT
    beq _p4
    cmp #TOK_LE
    beq _p4
    cmp #TOK_GT
    beq _p4
    cmp #TOK_GE
    beq _p4
    cmp #TOK_IN
    beq _p4
    cmp #TOK_NOTIN
    beq _p4
    cmp #TOK_PIPE
    beq _p5
    cmp #TOK_CARET
    beq _p6
    cmp #TOK_AMP
    beq _p7
    cmp #TOK_SHL
    beq _p8
    cmp #TOK_SHR
    beq _p8
    cmp #TOK_PLUS
    beq _p9
    cmp #TOK_MINUS
    beq _p9
    cmp #TOK_STAR
    beq _p10
    cmp #TOK_SLASH
    beq _p10
    cmp #TOK_DSLASH
    beq _p10
    cmp #TOK_PERCENT
    beq _p10
    cmp #TOK_POW
    beq _p12
    lda #0
    rts
_p1:
    lda #1
    rts
_p2:
    lda #2
    rts
_p4:
    lda #4
    rts
_p5:
    lda #5
    rts
_p6:
    lda #6
    rts
_p7:
    lda #7
    rts
_p8:
    lda #8
    rts
_p9:
    lda #9
    rts
_p10:
    lda #10
    rts
_p12:
    lda #1
    sta z_flag
    lda #12
    rts

; ----------------------------------------------------------------------------
; eval_unary - Operateurs unaires (+, -, ~, not) puis eval_postfix
; ----------------------------------------------------------------------------
eval_unary:
    lda tok_type
    cmp #TOK_MINUS
    beq _u_minus
    cmp #TOK_PLUS
    beq _u_plus
    cmp #TOK_TILDE
    beq _u_tilde
    cmp #TOK_NOT
    beq _u_not
    jmp eval_postfix
_u_minus:
    jsr next_tok
    jsr eval_unary
    lda err_code
    bne _u_ret
    lda acc_t
    cmp #T_INT
    beq _um_i
    cmp #T_BOOL
    beq _um_b
    lda #ERR_TYPE
    jmp raise_error
_um_b:
    lda #0
    sta acc_1
    sta acc_2
    lda #T_INT
    sta acc_t
_um_i:
    jsr acc_to_ma
    jsr math_neg_a
    jmp acc_set_int_ma
_u_plus:
    jsr next_tok
    jsr eval_unary
    lda err_code
    bne _u_ret
    lda acc_t
    cmp #T_INT
    beq _u_ret
    cmp #T_BOOL
    beq _up_b
    lda #ERR_TYPE
    jmp raise_error
_up_b:
    lda #0
    sta acc_1
    sta acc_2
    lda #T_INT
    sta acc_t
    rts
_u_tilde:
    jsr next_tok
    jsr eval_unary
    lda err_code
    bne _u_ret
    lda acc_t
    cmp #T_INT
    bne _u_terr
    lda acc_0
    eor #$FF
    sta acc_0
    lda acc_1
    eor #$FF
    sta acc_1
    lda acc_2
    eor #$FF
    sta acc_2
    rts
_u_not:
    jsr next_tok
    lda #3              ; prec de 'not' = 3 (entre 'and'=2 et comparaisons=4)
    jsr eval_prec
    lda err_code
    bne _u_ret
    jsr acc_is_truthy
    eor #1
    jmp acc_set_bool
_u_terr:
    lda #ERR_TYPE
    jmp raise_error
_u_ret:
    rts

; ----------------------------------------------------------------------------
; eval_postfix - Evalue atome puis chaine [idx], [a:b], .method(...), (...)
; ----------------------------------------------------------------------------
eval_postfix:
    jsr eval_atom
    lda err_code
    bne _done
_post_loop:
    lda tok_type
    cmp #TOK_LBRACK
    beq _do_index
    cmp #TOK_DOT
    beq _do_method
_done:
    rts

_do_index:
    jsr val_push_acc    ; objet conteneur
    jsr next_tok
    ; Gerer slice [:b]
    lda tok_type
    cmp #TOK_COLON
    beq _slice_no_start
    jsr eval_expr       ; index ou start -> ACC
    lda err_code
    bne _idx_err
    lda tok_type
    cmp #TOK_COLON
    beq _slice_has_start
    ; Index simple: obj[idx]
    cmp #TOK_RBRACK
    bne _syn_err
    jsr next_tok        ; consomme ']'
    jsr val_pop_tmp     ; obj -> TMP, idx -> ACC
    jsr apply_index
    jmp _post_loop

_slice_no_start:
    lda #0
    sta z_flag          ; has_start = 0
    jmp _slice_common
_slice_has_start:
    lda #1
    sta z_flag          ; has_start = 1
    jsr val_push_acc    ; empile start
_slice_common:
    lda z_flag
    pha
    jsr next_tok        ; saute ':'
    lda tok_type
    cmp #TOK_RBRACK
    beq _slice_no_stop
    jsr eval_expr       ; stop -> ACC
    lda err_code
    bne _sl_err
    lda #1
    sta z_flag2         ; has_stop = 1
    jmp _slice_close
_slice_no_stop:
    lda #0
    sta z_flag2
_slice_close:
    lda tok_type
    cmp #TOK_RBRACK
    bne _sl_syn
    jsr next_tok        ; consomme ']'
    ; Depiler start (si present) et obj
    pla                 ; has_start
    sta z_flag
    lda z_flag2
    beq _sl_stop_def
    lda acc_t
    cmp #T_INT
    bne _sl_type
    lda acc_0
    sta s_stop
    jmp _sl_get_start
_sl_stop_def:
    lda #$FF            ; defaut = len
    sta s_stop
_sl_get_start:
    lda z_flag
    beq _sl_start_def
    jsr val_pop_acc     ; start -> ACC
    lda acc_t
    cmp #T_INT
    bne _sl_type
    lda acc_0
    sta s_start
    jmp _sl_apply
_sl_start_def:
    lda #0
    sta s_start
_sl_apply:
    jsr val_pop_tmp     ; obj -> TMP
    jsr apply_slice
    jmp _post_loop

_sl_err:
    pla
_idx_err:
    rts
_sl_syn:
    pla
_syn_err:
    lda #ERR_SYNTAX
    jmp raise_error
_sl_type:
    lda #ERR_TYPE
    jmp raise_error

_do_method:
    jsr val_push_acc    ; objet receveur
    jsr next_tok        ; consomme '.'
    lda tok_type
    cmp #TOK_IDENT
    bne _syn_err
    ; Sauver nom methode dans WORK_BUF
    lda tok_ptr
    sta ptr0
    lda tok_ptr+1
    sta ptr0+1
    lda tok_len
    sta z_nlen
    ldy #0
_cp_m:
    cpy z_nlen
    beq _cp_md
    lda (ptr0),y
    jsr lowercase_a
    sta WORK_BUF,y
    iny
    bne _cp_m
_cp_md:
    lda #0
    sta WORK_BUF,y
    jsr next_tok
    lda tok_type
    cmp #TOK_LPAREN
    bne _syn_err
    jsr next_tok        ; saute '('
    ; Lire jusqu'a 2 arguments optionnels (on empile count puis args)
    jsr parse_call_args ; empile args sur VAL_STK, count -> z_argc
    lda err_code
    bne _idx_err
    ; Appeler dispatcher de methodes
    jsr dispatch_method
    lda err_code
    bne _idx_err
    jmp _post_loop

; ----------------------------------------------------------------------------
; eval_atom - Lit litteral, (expr), [liste], ident ou appel fonction
; ----------------------------------------------------------------------------
eval_atom:
    lda tok_type
    cmp #TOK_INT
    beq _a_int
    cmp #TOK_STR
    beq _a_str
    cmp #TOK_TRUE
    beq _a_true
    cmp #TOK_FALSE
    beq _a_false
    cmp #TOK_NONE
    beq _a_none
    cmp #TOK_LPAREN
    beq _a_paren
    cmp #TOK_LBRACK
    beq _a_list
    cmp #TOK_LBRACE
    beq _a_dict
    cmp #TOK_IDENT
    beq _a_ident
    lda #ERR_SYNTAX
    jmp raise_error

_a_int:
    lda #T_INT
    sta acc_t
    lda tok_0
    sta acc_0
    lda tok_1
    sta acc_1
    lda tok_2
    sta acc_2
    jmp next_tok

_a_str:
    jsr tok_str_to_acc
    jmp next_tok

_a_true:
    lda #1
    jsr acc_set_bool
    jmp next_tok

_a_false:
    lda #0
    jsr acc_set_bool
    jmp next_tok

_a_none:
    jsr acc_set_none
    jmp next_tok

_a_paren:
    jsr next_tok        ; saute '('
    ; Tuple vide ()?
    lda tok_type
    cmp #TOK_RPAREN
    bne _ap_nonempty
    jsr next_tok        ; consomme ')'
    lda #0
    jmp tuple_new
_ap_nonempty:
    jsr eval_expr
    lda err_code
    bne _a_ret
    lda tok_type
    cmp #TOK_RPAREN
    beq _ap_group       ; (expr) simple
    cmp #TOK_COMMA
    bne _a_syn
    ; Tuple (expr, ...) ou (expr,)!
    jsr val_push_acc
    lda #1
    pha                 ; count = 1
    jsr next_tok        ; saute ','
    lda tok_type
    cmp #TOK_RPAREN
    beq _at_build       ; (expr,)
_at_loop:
    jsr eval_expr
    lda err_code
    bne _al_err
    jsr val_push_acc
    pla
    clc
    adc #1
    pha
    lda tok_type
    cmp #TOK_COMMA
    bne _at_done_items
    jsr next_tok
    lda tok_type
    cmp #TOK_RPAREN
    beq _at_build       ; virgule finale (a, b,)
    jmp _at_loop
_at_done_items:
    cmp #TOK_RPAREN
    bne _al_syn
_at_build:
    jsr next_tok        ; consomme ')'
    pla
    sta z_tmp3
    pha
    jsr tuple_new       ; ACC = T_TUPLE (cap = count)
    jmp _seq_fill_common
_ap_group:
    jmp next_tok        ; consomme ')'

_a_dict:
    jsr next_tok        ; saute '{'
    lda #0
    jsr dict_new        ; ACC = T_DICT vide
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda tok_type
    cmp #TOK_RBRACE
    beq _ad_done
_ad_loop:
    ; Sauver dict header sur pile HW (car eval_expr peut contenir un dict imbrique!)
    lda z_p0
    pha
    lda z_p0+1
    pha
    ; Evaluer cle
    jsr eval_expr
    lda err_code
    bne _ad_err_pop
    jsr val_push_acc    ; empile cle
    lda tok_type
    cmp #TOK_COLON
    bne _ad_syn_pop
    jsr next_tok        ; saute ':'
    ; Evaluer valeur
    jsr eval_expr
    lda err_code
    bne _ad_err_pop2
    ; val -> z_v0..3, cle -> z_sv0..3, dict -> z_p0
    lda acc_t
    sta z_v0
    lda acc_0
    sta z_v1
    lda acc_1
    sta z_v2
    lda acc_2
    sta z_v3
    jsr val_pop_tmp
    lda tmp_t
    sta z_sv0
    lda tmp_0
    sta z_sv1
    lda tmp_1
    sta z_sv2
    lda tmp_2
    sta z_sv3
    pla
    sta z_p0+1
    pla
    sta z_p0
    jsr dict_set
    lda err_code
    bne _a_ret
    lda tok_type
    cmp #TOK_COMMA
    bne _ad_expect_rb
    jsr next_tok
    lda tok_type
    cmp #TOK_RBRACE
    beq _ad_done        ; virgule finale autorisee
    jmp _ad_loop
_ad_expect_rb:
    cmp #TOK_RBRACE
    bne _a_syn
_ad_done:
    jsr next_tok        ; consomme '}'
    lda #T_DICT
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts
_ad_syn_pop:
    jsr val_pop_tmp
    pla
    pla
    jmp _a_syn
_ad_err_pop2:
    jsr val_pop_tmp
_ad_err_pop:
    pla
    pla
    rts

_a_list:
    jsr next_tok        ; saute '['
    ; Compter/empiler elements sur VAL_STK
    lda #0
    pha                 ; count
    lda tok_type
    cmp #TOK_RBRACK
    beq _al_build
_al_loop:
    jsr eval_expr
    lda err_code
    bne _al_err
    jsr val_push_acc
    pla
    clc
    adc #1
    pha
    lda tok_type
    cmp #TOK_COMMA
    bne _al_done_items
    jsr next_tok
    lda tok_type
    cmp #TOK_RBRACK
    beq _al_build       ; virgule finale autorisee [1, 2,]
    jmp _al_loop
_al_done_items:
    cmp #TOK_RBRACK
    bne _al_syn
_al_build:
    jsr next_tok        ; consomme ']'
    pla
    sta z_tmp3          ; nb elements
    pha
    jsr list_new        ; ACC = nouvelle liste vide
_seq_fill_common:
    pla
    sta z_k             ; count
    beq _a_ret
    ; Depiler elements en ordre inverse (i = k-1 .. 0)
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    ldy #0
    lda z_k
    sta (z_p0),y        ; header.len = k
_al_fill:
    dec z_k
    jsr val_pop_tmp
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_k
    jsr list_set
    lda z_k
    bne _al_fill
    ; Conserver acc_t (T_LIST ou T_TUPLE!)
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts
_al_syn:
    pla
_a_syn:
    lda #ERR_SYNTAX
    jmp raise_error
_al_err:
    pla
_a_ret:
    rts

_a_ident:
    ; Sauver nom dans (z_nlo, z_nhi, z_nlen)
    lda tok_ptr
    sta z_nlo
    lda tok_ptr+1
    sta z_nhi
    lda tok_len
    sta z_nlen
    jsr next_tok
    ; Appel de fonction?
    lda tok_type
    cmp #TOK_LPAREN
    beq _a_call
    ; Variable simple
    lda z_nlo
    sta ptr0
    lda z_nhi
    sta ptr0+1
    jsr var_get
    bcc _name_err
    rts
_name_err:
    lda #ERR_NAME
    jmp raise_error

_a_call:
    ; Sauver nom de la fonction sur la pile (copier dans WORK_BUF ou sur stack)
    ; On supporte la recursion, donc sauver (ptr, len) sur pile HW (3 octets!)
    lda z_nlo
    pha
    lda z_nhi
    pha
    lda z_nlen
    pha
    ; Special: print(...) peut avoir sep=/end=, gere directement dans builtin_print
    lda z_nlo
    sta ptr0
    lda z_nhi
    sta ptr0+1
    lda z_nlen
    cmp #5
    bne _not_print
    ldy #0
    lda (ptr0),y
    jsr lowercase_a
    cmp #'p'
    bne _not_print
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'r'
    bne _not_print
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'i'
    bne _not_print
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'n'
    bne _not_print
    iny
    lda (ptr0),y
    jsr lowercase_a
    cmp #'t'
    bne _not_print
    pla
    pla
    pla
    jsr next_tok        ; consomme '('
    jmp builtin_print
_not_print:
    jsr next_tok        ; consomme '('
    jsr parse_call_args ; empile args sur VAL_STK, nb args -> z_argc
    lda err_code
    bne _call_err
    ; Recuperer nom fonction
    pla
    sta z_nlen
    pla
    sta z_nhi
    pla
    sta z_nlo
    ; Copier args de VAL_STK vers ARG_*? Non! En recursion un builtin peut appeler?
    ; Builtins n'appellent pas user func -> pop vers ARG_* ok.
    ; User func -> on pop directement vers ses parametres locaux!
    lda z_nlo
    sta ptr0
    lda z_nhi
    sta ptr0+1
    ; 1) Chercher fonction utilisateur (def)
    jsr func_find
    bcc _try_builtin
    ; X = index fonction, z_argc = nb args sur VAL_STK
    jmp call_user_func
_try_builtin:
    ; 2) Copier z_argc args depuis VAL_STK vers ARG_TYPES/B0/B1/B2
    jsr pop_args_to_buf
    lda err_code
    bne _ret_c
    jmp dispatch_builtin
_call_err:
    pla
    pla
    pla
_ret_c:
    rts

; ----------------------------------------------------------------------------
; parse_call_args - Parse "arg1, arg2, ...)" et empile sur VAL_STK
; Retourne nb args dans z_argc
; ----------------------------------------------------------------------------
parse_call_args:
    lda #0
    pha                 ; count
    lda tok_type
    cmp #TOK_RPAREN
    beq _done
_loop:
    jsr eval_expr
    lda err_code
    bne _err
    jsr val_push_acc
    pla
    clc
    adc #1
    cmp #9
    bcs _toomany
    pha
    lda tok_type
    cmp #TOK_COMMA
    bne _expect_rp
    jsr next_tok
    jmp _loop
_expect_rp:
    cmp #TOK_RPAREN
    bne _syn
_done:
    jsr next_tok        ; consomme ')'
    pla
    sta z_argc
    rts
_toomany:
    lda #ERR_ARGCOUNT
    jmp raise_error
_syn:
    pla
    lda #ERR_SYNTAX
    jmp raise_error
_err:
    pla
    rts

; ----------------------------------------------------------------------------
; pop_args_to_buf - Depile z_argc args depuis VAL_STK dans ARG_* (ordre 0..n-1)
; ----------------------------------------------------------------------------
pop_args_to_buf:
    ldx z_argc
    beq _done
_loop:
    dex
    stx z_i
    jsr val_pop_tmp
    ldx z_i
    lda tmp_t
    sta ARG_TYPES,x
    lda tmp_0
    sta ARG_B0,x
    lda tmp_1
    sta ARG_B1,x
    lda tmp_2
    sta ARG_B2,x
    cpx #0
    bne _loop
_done:
    rts

; ----------------------------------------------------------------------------
; apply_binop - Gauche dans TMP, Droite dans ACC, operateur dans A -> ACC
; ----------------------------------------------------------------------------
apply_binop:
    sta z_op
    cmp #TOK_EQ
    beq _op_eq
    cmp #TOK_NE
    beq _op_ne
    cmp #TOK_IN
    beq _op_in
    cmp #TOK_NOTIN
    beq _op_notin
    cmp #TOK_PLUS
    beq _op_plus
    cmp #TOK_STAR
    beq _op_star
    ; Comparaisons < <= > >= (int/bool ou str)
    cmp #TOK_LT
    beq _op_cmp
    cmp #TOK_LE
    beq _op_cmp
    cmp #TOK_GT
    beq _op_cmp
    cmp #TOK_GE
    beq _op_cmp
    ; Operateurs entiers purs
    jsr ensure_both_int
    lda err_code
    bne _ret
    jsr tmp_to_ma_acc_to_mb
    lda z_op
    cmp #TOK_MINUS
    beq _i_sub
    cmp #TOK_SLASH
    beq _i_div
    cmp #TOK_DSLASH
    beq _i_div
    cmp #TOK_PERCENT
    beq _i_mod
    cmp #TOK_POW
    beq _i_pow
    cmp #TOK_AMP
    beq _i_amp
    cmp #TOK_PIPE
    beq _i_pipe
    cmp #TOK_CARET
    beq _i_xor
    cmp #TOK_SHL
    beq _i_shl
    cmp #TOK_SHR
    beq _i_shr
    lda #ERR_SYNTAX
    jmp raise_error

_op_eq:
    jsr val_equals
    jmp acc_set_bool
_op_ne:
    jsr val_equals
    eor #1
    jmp acc_set_bool

_op_in:
    jsr eval_in_op
    jmp acc_set_bool
_op_notin:
    jsr eval_in_op
    eor #1
    jmp acc_set_bool

_op_plus:
    lda tmp_t
    cmp #T_STR
    beq _str_concat
    cmp #T_LIST
    beq _list_concat
    cmp #T_TUPLE
    beq _tuple_concat
    jsr ensure_both_int
    lda err_code
    bne _ret
    jsr tmp_to_ma_acc_to_mb
    jsr math_add
    jmp acc_set_int_ma

_op_star:
    lda tmp_t
    cmp #T_STR
    beq _str_rep_la
    lda acc_t
    cmp #T_STR
    beq _str_rep_ra
    jsr ensure_both_int
    lda err_code
    bne _ret
    jsr tmp_to_ma_acc_to_mb
    jsr math_mul24
    jmp acc_set_int_ma

_i_sub:
    jsr math_sub
    jmp acc_set_int_ma
_i_div:
    jsr math_sdiv24
    bcs _zdiv
    jmp acc_set_int_ma
_i_mod:
    jsr math_sdiv24
    bcs _zdiv
    lda m_r0
    sta acc_0
    lda m_r1
    sta acc_1
    lda m_r2
    sta acc_2
    lda #T_INT
    sta acc_t
    rts
_zdiv:
    lda #ERR_ZERODIV
    jmp raise_error
_i_pow:
    jsr math_pow24
    bcs _val_err
    jmp acc_set_int_ma
_val_err:
    lda #ERR_VALUE
    jmp raise_error
_i_amp:
    lda m_a0
    and m_b0
    sta m_a0
    lda m_a1
    and m_b1
    sta m_a1
    lda m_a2
    and m_b2
    sta m_a2
    jmp acc_set_int_ma
_i_pipe:
    lda m_a0
    ora m_b0
    sta m_a0
    lda m_a1
    ora m_b1
    sta m_a1
    lda m_a2
    ora m_b2
    sta m_a2
    jmp acc_set_int_ma
_i_xor:
    lda m_a0
    eor m_b0
    sta m_a0
    lda m_a1
    eor m_b1
    sta m_a1
    lda m_a2
    eor m_b2
    sta m_a2
    jmp acc_set_int_ma
_i_shl:
    jsr math_shl24
    jmp acc_set_int_ma
_i_shr:
    jsr math_shr24
    jmp acc_set_int_ma

_op_cmp:
    ; Comparer chaines ou entiers -> A = 0 (==), $FF (<), 1 (>)
    lda tmp_t
    cmp #T_STR
    bne _cmp_nums
    lda acc_t
    cmp #T_STR
    bne _type_err
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    lda tmp_2
    sta z_i
    lda acc_0
    sta ptr1
    lda acc_1
    sta ptr1+1
    lda acc_2
    sta z_j
    jsr str_cmp
    jmp _cmp_test
_cmp_nums:
    jsr ensure_both_int
    lda err_code
    bne _ret
    jsr tmp_to_ma_acc_to_mb
    jsr math_cmp_s24
_cmp_test:
    sta z_tmp
    lda z_op
    cmp #TOK_LT
    beq _t_lt
    cmp #TOK_LE
    beq _t_le
    cmp #TOK_GT
    beq _t_gt
    ; >=
    lda z_tmp
    bpl _c_true
    jmp _c_false
_t_lt:
    lda z_tmp
    bmi _c_true
    jmp _c_false
_t_le:
    lda z_tmp
    beq _c_true
    bmi _c_true
    jmp _c_false
_t_gt:
    lda z_tmp
    cmp #1
    beq _c_true
_c_false:
    lda #0
    jmp acc_set_bool
_c_true:
    lda #1
    jmp acc_set_bool

_type_err:
    lda #ERR_TYPE
    jmp raise_error
_ret:
    rts

; --- Concatenation de chaines TMP + ACC ---
_str_concat:
    lda acc_t
    cmp #T_STR
    bne _type_err
    clc
    lda tmp_2
    adc acc_2
    bcs _mem_err        ; > 255 chars
    sta z_tmp3          ; longueur totale
    ldy #0
    jsr heap_alloc      ; ptr1 = dest
    ; Copier TMP
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    ldy #0
_sc1:
    cpy tmp_2
    beq _sc2_init
    lda (ptr0),y
    sta (ptr1),y
    iny
    bne _sc1
_sc2_init:
    ; Copier ACC apres TMP
    clc
    lda ptr1
    adc tmp_2
    sta ptr2
    lda ptr1+1
    adc #0
    sta ptr2+1
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    ldy #0
_sc2:
    cpy acc_2
    beq _sc_done
    lda (ptr0),y
    sta (ptr2),y
    iny
    bne _sc2
_sc_done:
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda z_tmp3
    sta acc_2
    rts
_mem_err:
    lda #ERR_MEMORY
    jmp raise_error

; --- Repetition de chaine "abc" * 3 ou 3 * "abc" ---
_str_rep_ra:
    ; Echanger TMP et ACC pour que TMP=str, ACC=int
    lda acc_t
    pha
    lda acc_0
    pha
    lda acc_1
    pha
    lda acc_2
    pha
    jsr tmp_to_acc
    pla
    sta tmp_2
    pla
    sta tmp_1
    pla
    sta tmp_0
    pla
    sta tmp_t
_str_rep_la:
    lda acc_t
    cmp #T_INT
    bne _type_err
    lda acc_2
    bmi _rep_empty      ; n < 0 -> ""
    lda acc_1
    bne _mem_err
    ; count = acc_0
    lda acc_0
    beq _rep_empty
    sta z_k             ; count
    ; Calculer total len = tmp_2 * z_k
    lda #0
    sta z_tmp3
    tax
    lda z_k
    tax
_mul_len:
    clc
    lda z_tmp3
    adc tmp_2
    bcs _mem_err
    sta z_tmp3
    dex
    bne _mul_len
    lda z_tmp3
    ldy #0
    jsr heap_alloc      ; ptr1 = dest
    lda ptr1
    sta z_p1
    lda ptr1+1
    sta z_p1+1
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
_rep_out:
    ldy #0
_rep_in:
    cpy tmp_2
    beq _rep_next
    lda (ptr0),y
    sta (z_p1),y
    iny
    bne _rep_in
_rep_next:
    clc
    lda z_p1
    adc tmp_2
    sta z_p1
    bcc _rnc
    inc z_p1+1
_rnc:
    dec z_k
    bne _rep_out
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda z_tmp3
    sta acc_2
    rts
_rep_empty:
    lda #T_STR
    sta acc_t
    lda #0
    sta acc_2
    rts

; --- Concatenation de listes TMP + ACC ---
_list_concat:
    lda acc_t
    cmp #T_LIST
    bne _type_err
    lda #T_LIST
    pha
    jmp _seq_concat_common
_tuple_concat:
    lda acc_t
    cmp #T_TUPLE
    bne _type_err
    lda #T_TUPLE
    pha
_seq_concat_common:
    lda tmp_0
    sta z_p1
    lda tmp_1
    sta z_p1+1
    lda acc_0
    sta z_sv0
    lda acc_1
    sta z_sv1
    ldy #0
    lda (z_p1),y
    sta z_i             ; len1
    lda (z_sv0),y
    sta z_j             ; len2
    clc
    adc z_i
    jsr list_new        ; ACC = new seq (T_LIST ou T_TUPLE force ensuite)
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    ; Append items de seq 1
    lda #0
    sta z_k
_lc1:
    lda z_k
    cmp z_i
    beq _lc2_init
    lda z_p1
    sta ptr0
    lda z_p1+1
    sta ptr0+1
    lda z_k
    jsr list_get
    jsr acc_to_tmp
    jsr list_append
    inc z_k
    jmp _lc1
_lc2_init:
    lda #0
    sta z_k
_lc2:
    lda z_k
    cmp z_j
    beq _lc_done
    lda z_sv0
    sta ptr0
    lda z_sv1
    sta ptr0+1
    lda z_k
    jsr list_get
    jsr acc_to_tmp
    jsr list_append
    inc z_k
    jmp _lc2
_lc_done:
    pla
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

; --- Operateur 'in': TMP in ACC -> A=0/1 ---
eval_in_op:
    lda acc_t
    cmp #T_STR
    beq _in_str
    cmp #T_LIST
    beq _in_list
    cmp #T_TUPLE
    beq _in_list
    cmp #T_DICT
    beq _in_dict
    lda #ERR_TYPE
    jmp raise_error
_in_dict:
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda tmp_t
    sta z_sv0
    lda tmp_0
    sta z_sv1
    lda tmp_1
    sta z_sv2
    lda tmp_2
    sta z_sv3
    jsr dict_find
    bcs _in_yes
    jmp _in_no
_in_str:
    lda tmp_t
    cmp #T_STR
    bne _in_type
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    lda tmp_2
    sta z_i
    lda acc_0
    sta ptr1
    lda acc_1
    sta ptr1+1
    lda acc_2
    sta z_j
    jmp str_in
_in_list:
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    ldy #0
    lda (z_p0),y
    sta z_k
    beq _in_no
    ; Sauver element cherche (TMP) dans z_sv0..3
    lda tmp_t
    sta z_sv0
    lda tmp_0
    sta z_sv1
    lda tmp_1
    sta z_sv2
    lda tmp_2
    sta z_sv3
    lda #0
    sta z_tmp3
_il_loop:
    lda z_p0
    pha
    lda z_p0+1
    pha
    lda z_k
    pha
    lda z_tmp3
    pha
    lda z_sv0
    pha
    lda z_sv1
    pha
    lda z_sv2
    pha
    lda z_sv3
    pha
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_tmp3
    jsr list_get
    lda z_sv0
    sta tmp_t
    lda z_sv1
    sta tmp_0
    lda z_sv2
    sta tmp_1
    lda z_sv3
    sta tmp_2
    jsr val_equals
    tax
    pla
    sta z_sv3
    pla
    sta z_sv2
    pla
    sta z_sv1
    pla
    sta z_sv0
    pla
    sta z_tmp3
    pla
    sta z_k
    pla
    sta z_p0+1
    pla
    sta z_p0
    cpx #0
    bne _in_yes
    inc z_tmp3
    lda z_tmp3
    cmp z_k
    bne _il_loop
_in_no:
    lda #0
    rts
_in_yes:
    lda #1
    rts
_in_type:
    lda #ERR_TYPE
    jmp raise_error

; ----------------------------------------------------------------------------
; ensure_both_int - Convertit bool->int pour TMP et ACC, erreur si autre type
; ----------------------------------------------------------------------------
ensure_both_int:
    lda tmp_t
    cmp #T_INT
    beq _t_ok
    cmp #T_BOOL
    bne _bad
    lda #T_INT
    sta tmp_t
    lda #0
    sta tmp_1
    sta tmp_2
_t_ok:
    lda acc_t
    cmp #T_INT
    beq _a_ok
    cmp #T_BOOL
    bne _bad
    lda #T_INT
    sta acc_t
    lda #0
    sta acc_1
    sta acc_2
_a_ok:
    rts
_bad:
    lda #ERR_TYPE
    jmp raise_error

tmp_to_ma_acc_to_mb:
    lda tmp_0
    sta m_a0
    lda tmp_1
    sta m_a1
    lda tmp_2
    sta m_a2
    lda acc_0
    sta m_b0
    lda acc_1
    sta m_b1
    lda acc_2
    sta m_b2
    rts

; ----------------------------------------------------------------------------
; apply_index - obj dans TMP, idx dans ACC -> ACC
; Gere indices negatifs (Python!)
; ----------------------------------------------------------------------------
apply_index:
    lda tmp_t
    cmp #T_DICT
    beq _ix_dict
    lda acc_t
    cmp #T_INT
    bne _ix_type
    lda tmp_t
    cmp #T_STR
    beq _ix_str
    cmp #T_LIST
    beq _ix_list
    cmp #T_TUPLE
    beq _ix_list
_ix_type:
    lda #ERR_TYPE
    jmp raise_error
_ix_dict:
    lda tmp_0
    sta z_p0
    lda tmp_1
    sta z_p0+1
    lda acc_t
    sta z_sv0
    lda acc_0
    sta z_sv1
    lda acc_1
    sta z_sv2
    lda acc_2
    sta z_sv3
    jsr dict_get
    bcs _ix_ok
    lda err_code
    bne _ix_ok
    lda #ERR_KEY
    jmp raise_error
_ix_ok:
    rts
_ix_err:
    lda #ERR_INDEX
    jmp raise_error
_ix_str:
    lda tmp_2           ; len
    jsr norm_idx
    bcs _ix_err
    sta z_tmp
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    ldy z_tmp
    lda (ptr0),y
    pha
    lda #1
    ldy #0
    jsr heap_alloc      ; ptr1
    pla
    ldy #0
    sta (ptr1),y
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda #1
    sta acc_2
    rts
_ix_list:
    lda tmp_0
    sta ptr0
    lda tmp_1
    sta ptr0+1
    ldy #0
    lda (ptr0),y        ; len
    jsr norm_idx
    bcs _ix_err
    jmp list_get

; Normalise index signe dans ACC contre longueur A -> A (0..len-1), C=1 si hors borne
norm_idx:
    sta z_tmp2          ; len
    lda acc_2
    bmi _neg
    lda acc_1
    bne _oob
    lda acc_0
    cmp z_tmp2
    bcs _oob
    clc
    rts
_neg:
    ; idx = len + idx (ex: -1 -> len-1)
    clc
    lda z_tmp2
    adc acc_0
    sta z_tmp
    lda #0
    adc acc_1
    bne _oob
    lda #0
    adc acc_2
    bne _oob
    lda z_tmp
    cmp z_tmp2
    bcs _oob
    clc
    rts
_oob:
    sec
    rts

; ----------------------------------------------------------------------------
; apply_slice - obj dans TMP, s_start, s_stop -> ACC
; ----------------------------------------------------------------------------
apply_slice:
    lda tmp_t
    cmp #T_STR
    beq _sl_str
    cmp #T_LIST
    beq _sl_list
    cmp #T_TUPLE
    beq _sl_tuple
    lda #ERR_TYPE
    jmp raise_error
_sl_str:
    lda tmp_2           ; len
    jsr _clamp_slice    ; -> s_start, s_stop dans 0..len
    sec
    lda s_stop
    sbc s_start
    bcs _ss_ok
    lda #0
_ss_ok:
    sta z_tmp3          ; new len
    ldy #0
    jsr heap_alloc      ; ptr1
    clc
    lda tmp_0
    adc s_start
    sta ptr0
    lda tmp_1
    adc #0
    sta ptr0+1
    ldy #0
_ss_cp:
    cpy z_tmp3
    beq _ss_done
    lda (ptr0),y
    sta (ptr1),y
    iny
    bne _ss_cp
_ss_done:
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda z_tmp3
    sta acc_2
    rts
_sl_list:
    lda #T_LIST
    pha
    jmp _sl_seq_common
_sl_tuple:
    lda #T_TUPLE
    pha
_sl_seq_common:
    lda tmp_0
    sta z_p1
    lda tmp_1
    sta z_p1+1
    ldy #0
    lda (z_p1),y        ; len
    jsr _clamp_slice
    sec
    lda s_stop
    sbc s_start
    bcs _sl_ok
    lda #0
_sl_ok:
    sta z_k             ; count
    jsr list_new
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda s_start
    sta z_i
_sl_lp:
    lda z_i
    cmp s_stop
    bcs _sl_done
    lda z_p1
    sta ptr0
    lda z_p1+1
    sta ptr0+1
    lda z_i
    jsr list_get
    jsr acc_to_tmp
    jsr list_append
    inc z_i
    jmp _sl_lp
_sl_done:
    pla
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

_clamp_slice:
    sta z_tmp2          ; len
    ; start
    lda s_start
    bpl _cs_pos
    clc
    adc z_tmp2
    bpl _cs_ok
    lda #0
_cs_pos:
    cmp z_tmp2
    bcc _cs_ok
    lda z_tmp2
_cs_ok:
    sta s_start
    ; stop
    lda s_stop
    cmp #$FF            ; defaut len
    beq _ce_len
    bpl _ce_pos
    clc
    adc z_tmp2
    bpl _ce_ok
    lda #0
_ce_pos:
    cmp z_tmp2
    bcc _ce_ok
_ce_len:
    lda z_tmp2
_ce_ok:
    sta s_stop
    rts
