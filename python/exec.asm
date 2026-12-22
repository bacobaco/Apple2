; ============================================================================
; exec.asm - Executeur d'instructions et de blocs Python (indentation)
;            if/elif/else, while, for..in, def/return, global, break,
;            continue, pass, assignation (=, +=, -=, *=, //=, %=), lst[i]=v
; ============================================================================

; ----------------------------------------------------------------------------
; run_program - Execute le programme complet dans PROG_BUF
; ----------------------------------------------------------------------------
run_program:
    jsr runtime_reset
    lda #<PROG_BUF
    sta src_ptr
    lda #>PROG_BUF
    sta src_ptr+1
    lda #1
    sta cur_line
    lda #0
    sta cur_line+1
    jsr exec_stream
    rts

; ----------------------------------------------------------------------------
; run_repl_buf - Execute REPL_BUF en preservant variables/fonctions/heap
; ----------------------------------------------------------------------------
run_repl_buf:
    lda #0
    sta exec_sig
    sta err_code
    sta skip_mode
    sta blk_sp
    sta blk_base
    sta for_sp
    lda #1
    sta in_repl
    lda #$FF
    sta cur_def_ind
    lda #<REPL_BUF
    sta src_ptr
    lda #>REPL_BUF
    sta src_ptr+1
    lda #1
    sta cur_line
    lda #0
    sta cur_line+1
    jsr exec_stream
    lda #0
    sta in_repl
    rts

; ----------------------------------------------------------------------------
; exec_stream - Boucle ligne par ligne jusqu'a EOF, SIG_RETURN, erreur ou
;               dedent hors du def courant (cur_def_ind)
; ----------------------------------------------------------------------------
exec_stream:
_line_loop:
    lda err_code
    bne _exit
    lda exec_sig
    cmp #SIG_ERROR
    beq _exit
    cmp #SIG_RETURN
    beq _exit
    ; Verifier CTRL-C
    jsr check_ctrl_c
    bcc _no_int
    lda #ERR_INTERRUPT
    jsr raise_error
    jmp _exit
_no_int:
    ; Sauver debut ligne
    lda src_ptr
    sta line_ptr
    lda src_ptr+1
    sta line_ptr+1
    ; Tester EOF
    jsr peek_char
    beq _eof
    ; Calculer indentation (espace=1, tab=2)
    jsr measure_indent  ; -> cur_indent, avance src_ptr au 1er char non blanc
    ; Ligne vide ou commentaire?
    jsr peek_char
    beq _eof
    cmp #$0A
    beq _skip_empty
    cmp #$0D
    beq _skip_empty
    cmp #'#'
    beq _skip_empty

    ; Fermer les blocs termines par dedent (uniquement ceux de la portee courante:
    ; call_user_func isole blk_sp=0 pour chaque appel def)
    jsr unwind_blocks_for_indent
    lda exec_sig
    cmp #SIG_BREAK
    beq _line_skip
    cmp #SIG_CONTINUE
    beq _line_skip
    lda err_code
    bne _exit
    ; Si unwind vient de reboucler sur un while/for, src_ptr a deja change!
    lda z_flag
    bne _line_loop

    ; Si on est dans un appel def, verifier dedent <= cur_def_ind
    lda cur_def_ind
    cmp #$FF
    beq _not_def_end
    lda cur_indent
    cmp cur_def_ind
    beq _def_return_none
    bcc _def_return_none
_not_def_end:

    ; Si en skip_mode, ignorer la ligne:
    ;   skip_mode=1 (if/elif/else/while/for/def): traiter elif/else a skip_indent
    ;   skip_mode=2 (apres break): reprendre des que cur_indent <= skip_indent
    lda skip_mode
    beq _exec_line
    cmp #2
    beq _skip_break_mode
    lda cur_indent
    cmp skip_indent
    beq _chk_skip_branch
    bcs _line_skip      ; encore dans le bloc saute
    ; Dedent -> fin du saut
    lda #0
    sta skip_mode
    jmp _exec_line
_skip_break_mode:
    lda cur_indent
    cmp skip_indent
    bcc _end_skip_brk
    beq _end_skip_brk
    jmp _line_skip
_end_skip_brk:
    lda #0
    sta skip_mode
    jmp _exec_line
_chk_skip_branch:
    ; Tester si la ligne commence par elif ou else
    jsr next_tok
    lda tok_type
    cmp #TOK_ELIF
    beq handle_elif
    cmp #TOK_ELSE
    beq handle_else
    jmp _line_skip

_exec_line:
    jsr exec_stmt_list
    lda err_code
    bne _exit
    lda exec_sig
    cmp #SIG_RETURN
    beq _exit
    cmp #SIG_BREAK
    beq _handle_break_unwind
    cmp #SIG_CONTINUE
    beq _handle_cont_unwind
    ; Si un saut (while/for) a deja repositionne src_ptr, boucler directement
    lda z_flag2
    bne _line_loop

_line_skip:
    jsr advance_to_next_line
    jmp _line_loop

_skip_empty:
    jsr advance_to_next_line
    jmp _line_loop

_def_return_none:
    jsr acc_set_none
    lda #T_NONE
    sta ret_t
    lda #0
    sta ret_0
    sta ret_1
    sta ret_2
    lda #SIG_RETURN
    sta exec_sig
    rts

_eof:
    ; A la fin du fichier, fermer les boucles actives (while/for)
    jsr unwind_blocks_at_eof
    lda z_flag
    bne _line_loop
_exit:
    rts

_handle_break_unwind:
    ; Depiler jusqu'au premier BK_WHILE ou BK_FOR
    lda #0
    sta exec_sig
_hb_loop:
    ldx blk_sp
    cpx blk_base
    beq _hb_err
    dex
    stx blk_sp
    lda blk_type,x
    cmp #BK_WHILE
    beq _hb_found
    cmp #BK_FOR
    beq _hb_for
    jmp _hb_loop
_hb_for:
    dec for_sp
_hb_found:
    ; Sauter toute ligne indentee > blk_ind[x] (skip_mode=2: reprendre a <= skip_indent)
    lda blk_ind,x
    sta skip_indent
    lda #2
    sta skip_mode
    ; Note: on ne re-empile pas la boucle!
    jsr advance_to_next_line
    jmp _line_loop
_hb_err:
    lda #ERR_SYNTAX
    jmp raise_error

_handle_cont_unwind:
    lda #0
    sta exec_sig
_hc_loop:
    ldx blk_sp
    cpx blk_base
    beq _hc_err
    dex
    lda blk_type,x
    cmp #BK_WHILE
    beq _hc_while
    cmp #BK_FOR
    beq _hc_for
    stx blk_sp
    jmp _hc_loop
_hc_while:
    ; Revenir a la ligne du while header
    lda blk_plo,x
    sta src_ptr
    lda blk_phi,x
    sta src_ptr+1
    lda blk_llo,x
    sta cur_line
    lda blk_lhi,x
    sta cur_line+1
    stx blk_sp          ; sera re-empile par while
    lda #0
    sta skip_mode
    jmp _line_loop
_hc_for:
    jsr for_next_step
    jmp _line_loop
_hc_err:
    lda #ERR_SYNTAX
    jmp raise_error

; ----------------------------------------------------------------------------
; measure_indent - Compte espaces initiaux dans cur_indent (tab=2)
; ----------------------------------------------------------------------------
measure_indent:
    lda #0
    sta cur_indent
_loop:
    jsr peek_char
    cmp #' '
    beq _sp
    cmp #KEY_TAB
    beq _tb
    rts
_sp:
    inc cur_indent
    jsr advance_src_1
    jmp _loop
_tb:
    inc cur_indent
    inc cur_indent
    jsr advance_src_1
    jmp _loop

; ----------------------------------------------------------------------------
; advance_to_next_line - Avance src_ptr apres le prochain '\n', incremente cur_line
; ----------------------------------------------------------------------------
advance_to_next_line:
    ldy #0
_loop:
    lda (src_ptr),y
    beq _done
    cmp #$0A
    beq _nl
    cmp #$0D
    beq _cr
    inc src_ptr
    bne _loop
    inc src_ptr+1
    jmp _loop
_cr:
    inc src_ptr
    bne _cr2
    inc src_ptr+1
_cr2:
    lda (src_ptr),y
    cmp #$0A
    bne _inc_l
_nl:
    inc src_ptr
    bne _inc_l
    inc src_ptr+1
_inc_l:
    inc cur_line
    bne _done
    inc cur_line+1
_done:
    rts

; ----------------------------------------------------------------------------
; unwind_blocks_for_indent - Gere les dedents vis-a-vis de blk_stk
; Retourne z_flag=1 si une boucle while/for vient de reboucler!
; ----------------------------------------------------------------------------
unwind_blocks_for_indent:
    lda #0
    sta z_flag
_loop:
    ldx blk_sp
    cpx blk_base
    beq _done
    dex
    lda cur_indent
    cmp blk_ind,x
    beq _same_ind
    bcc _dedent
    rts                 ; cur_indent > blk_ind -> toujours dans ce bloc
_same_ind:
    ; Si bloc est BK_IF et ligne commence par elif/else, garder BK_IF!
    lda blk_type,x
    cmp #BK_IF
    bne _same_loop_check
    ; Tester sans perdre src_ptr
    lda src_ptr
    pha
    lda src_ptr+1
    pha
    jsr next_tok
    lda tok_type
    cmp #TOK_ELIF
    beq _keep_if
    cmp #TOK_ELSE
    beq _keep_if
    pla
    sta src_ptr+1
    pla
    sta src_ptr
    ; Sinon fermer le if
    stx blk_sp
    lda #0
    sta skip_mode
    jmp _loop
_keep_if:
    pla
    sta src_ptr+1
    pla
    sta src_ptr
    rts
_same_loop_check:
_dedent:
    lda blk_type,x
    cmp #BK_IF
    beq _pop_if
    cmp #BK_DEF
    beq _pop_def
    cmp #BK_WHILE
    beq _loop_while
    cmp #BK_FOR
    beq _loop_for
_pop_if:
_pop_def:
    stx blk_sp
    lda #0
    sta skip_mode
    jmp _loop
_loop_while:
    lda blk_aux,x
    beq _pop_while_skip
    ; Reboucler: sauter au header while!
    lda blk_plo,x
    sta src_ptr
    lda blk_phi,x
    sta src_ptr+1
    lda blk_llo,x
    sta cur_line
    lda blk_lhi,x
    sta cur_line+1
    stx blk_sp
    lda #0
    sta skip_mode
    lda #1
    sta z_flag
    rts
_pop_while_skip:
    stx blk_sp
    lda #0
    sta skip_mode
    jmp _loop
_loop_for:
    lda blk_aux,x
    beq _pop_for_skip
    jsr for_next_step
    rts
_pop_for_skip:
    stx blk_sp
    dec for_sp
    lda #0
    sta skip_mode
    jmp _loop
_done:
    rts

; ----------------------------------------------------------------------------
; unwind_blocks_at_eof - Idem en fin de fichier (cur_indent = 0 virtuel)
; ----------------------------------------------------------------------------
unwind_blocks_at_eof:
    lda #0
    sta z_flag
_loop:
    ldx blk_sp
    cpx blk_base
    beq _done
    dex
    lda blk_type,x
    cmp #BK_WHILE
    beq _eof_while
    cmp #BK_FOR
    beq _eof_for
    stx blk_sp
    jmp _loop
_eof_while:
    lda blk_aux,x
    beq _ew_pop
    lda blk_plo,x
    sta src_ptr
    lda blk_phi,x
    sta src_ptr+1
    lda blk_llo,x
    sta cur_line
    lda blk_lhi,x
    sta cur_line+1
    stx blk_sp
    lda #0
    sta skip_mode
    lda #1
    sta z_flag
    rts
_ew_pop:
    stx blk_sp
    jmp _loop
_eof_for:
    lda blk_aux,x
    beq _ef_pop
    jsr for_next_step
    rts
_ef_pop:
    stx blk_sp
    dec for_sp
    jmp _loop
_done:
    rts

; ----------------------------------------------------------------------------
; for_next_step - Avance l'iterateur du BK_FOR au sommet blk_sp-1
; Si encore un element: assigne var, saute au debut du corps, z_flag=1
; Sinon: depile BK_FOR et FOR_STK, z_flag=0 (et continue apres)
; ----------------------------------------------------------------------------
for_next_step:
    ldx blk_sp
    dex
    lda blk_fidx,x      ; index dans FOR_STK
    tay
    lda for_kind,y
    cmp #FK_RANGE
    beq _step_range
    cmp #FK_STR
    beq _step_str
    cmp #FK_DICT
    beq _step_dict
    jmp _step_list

_step_range:
    ; idx += step
    clc
    lda for_idx0,y
    adc for_step0,y
    sta for_idx0,y
    sta m_a0
    lda for_idx1,y
    adc for_step1,y
    sta for_idx1,y
    sta m_a1
    lda for_idx2,y
    adc for_step2,y
    sta for_idx2,y
    sta m_a2
    lda for_stop0,y
    sta m_b0
    lda for_stop1,y
    sta m_b1
    lda for_stop2,y
    sta m_b2
    lda for_step2,y
    bmi _rng_neg
    jsr math_cmp_s24
    bmi _rng_ok
    jmp _for_end
_rng_neg:
    jsr math_cmp_s24
    cmp #1
    beq _rng_ok
    jmp _for_end
_rng_ok:
    ; Assigner var_slot = idx
    lda for_vslot,y
    tax
    lda #T_INT
    sta var_t,x
    lda for_idx0,y
    sta var_0,x
    lda for_idx1,y
    sta var_1,x
    lda for_idx2,y
    sta var_2,x
    jmp _for_jump_body

_step_str:
    tya
    tax
    inc for_idx0,x
    lda for_idx0,x
    cmp for_len,y
    bcs _for_end
    sta z_tmp
    tya
    pha
    lda for_plo,y
    sta ptr0
    lda for_phi,y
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
    pla
    tay
    lda for_vslot,y
    tax
    lda #T_STR
    sta var_t,x
    lda ptr1
    sta var_0,x
    lda ptr1+1
    sta var_1,x
    lda #1
    sta var_2,x
    jmp _for_jump_body

_step_list:
    tya
    tax
    inc for_idx0,x
    lda for_idx0,x
    cmp for_len,y
    bcs _for_end
    sta z_tmp
    tya
    pha
    lda for_plo,y
    sta ptr0
    lda for_phi,y
    sta ptr0+1
    lda z_tmp
    jsr list_get
    pla
    tay
    lda for_vslot,y
    tax
    lda acc_t
    sta var_t,x
    lda acc_0
    sta var_0,x
    lda acc_1
    sta var_1,x
    lda acc_2
    sta var_2,x
    jmp _for_jump_body

_step_dict:
    tya
    tax
    inc for_idx0,x
    lda for_idx0,x
    cmp for_len,y
    bcs _for_end
    sta z_tmp
    tya
    pha
    lda for_plo,y
    sta ptr0
    lda for_phi,y
    sta ptr0+1
    lda z_tmp
    jsr dict_entry_ptr
    ldy #0
    lda (ptr1),y
    sta acc_t
    iny
    lda (ptr1),y
    sta acc_0
    iny
    lda (ptr1),y
    sta acc_1
    iny
    lda (ptr1),y
    sta acc_2
    pla
    tay
    lda for_vslot,y
    tax
    lda acc_t
    sta var_t,x
    lda acc_0
    sta var_0,x
    lda acc_1
    sta var_1,x
    lda acc_2
    sta var_2,x
    jmp _for_jump_body
_for_jump_body:
    ldx blk_sp
    dex
    lda blk_plo,x
    sta src_ptr
    lda blk_phi,x
    sta src_ptr+1
    lda blk_llo,x
    sta cur_line
    lda blk_lhi,x
    sta cur_line+1
    lda #0
    sta skip_mode
    lda #1
    sta z_flag
    rts

_for_end:
    dec blk_sp
    dec for_sp
    lda #0
    sta skip_mode
    lda #0
    sta z_flag
    rts

; ----------------------------------------------------------------------------
; exec_stmt_list - Execute une ou plusieurs instructions separees par ';'
; ----------------------------------------------------------------------------
exec_stmt_list:
    lda #0
    sta z_flag2
_loop:
    jsr next_tok
    lda tok_type
    beq _done
    cmp #TOK_EOL
    beq _done
    cmp #TOK_SEMI
    beq _loop
    jsr exec_one_stmt
    lda err_code
    bne _done
    lda exec_sig
    bne _done
    lda z_flag2
    bne _done
    lda tok_type
    cmp #TOK_SEMI
    beq _loop
_done:
    rts

; ----------------------------------------------------------------------------
; exec_one_stmt - Execute une instruction Python
; ----------------------------------------------------------------------------
exec_one_stmt:
    lda tok_type
    cmp #TOK_PASS
    beq _st_pass
    cmp #TOK_IF
    beq st_if
    cmp #TOK_ELIF
    beq st_elif
    cmp #TOK_ELSE
    beq st_else
    cmp #TOK_WHILE
    beq st_while
    cmp #TOK_FOR
    beq st_for
    cmp #TOK_DEF
    beq st_def
    cmp #TOK_RETURN
    beq _st_return
    cmp #TOK_BREAK
    beq _st_break
    cmp #TOK_CONTINUE
    beq _st_continue
    cmp #TOK_GLOBAL
    beq st_global
    jmp st_assign_or_expr

_st_pass:
    jmp next_tok

_st_break:
    lda #SIG_BREAK
    sta exec_sig
    rts

_st_continue:
    lda #SIG_CONTINUE
    sta exec_sig
    rts

_st_return:
    lda cur_def_ind
    cmp #$FF
    bne _ret_ok
    lda #ERR_RETURN
    jmp raise_error
_ret_ok:
    jsr next_tok
    lda tok_type
    beq _ret_none
    cmp #TOK_EOL
    beq _ret_none
    cmp #TOK_SEMI
    beq _ret_none
    jsr eval_expr
    lda err_code
    bne exec_ret_done
    lda acc_t
    sta ret_t
    lda acc_0
    sta ret_0
    lda acc_1
    sta ret_1
    lda acc_2
    sta ret_2
    lda #SIG_RETURN
    sta exec_sig
    rts
_ret_none:
    lda #T_NONE
    sta ret_t
    lda #0
    sta ret_0
    sta ret_1
    sta ret_2
    lda #SIG_RETURN
    sta exec_sig
exec_ret_done:
    rts

st_global:
_gl_loop:
    jsr next_tok
    lda tok_type
    cmp #TOK_IDENT
    bne exec_syn_err
    lda tok_ptr
    sta ptr0
    lda tok_ptr+1
    sta ptr0+1
    lda tok_len
    sta z_nlen
    jsr var_declare_global
    jsr next_tok
    lda tok_type
    cmp #TOK_COMMA
    beq _gl_loop
    rts

st_if:
    jsr next_tok
    jsr eval_expr
    lda err_code
    bne exec_ret_done
    lda tok_type
    cmp #TOK_COLON
    bne exec_syn_err
    ; Empiler BK_IF
    ldx blk_sp
    cpx #MAX_BLK_STK
    bcs exec_ovf_err
    lda #BK_IF
    sta blk_type,x
    lda cur_indent
    sta blk_ind,x
    jsr acc_is_truthy
    beq _if_false
    lda #1 ; branche prise!
    sta blk_aux,x
    inc blk_sp
    lda #0
    sta skip_mode
    jmp next_tok
_if_false:
    lda #0 ; aucune branche prise
    sta blk_aux,x
    inc blk_sp
    lda #1
    sta skip_mode
    lda cur_indent
    sta skip_indent
    jmp next_tok

handle_elif:
    ; Appele depuis skip_mode au meme niveau qu'un BK_IF
    ldx blk_sp
    beq exec_syn_err
    dex
    lda blk_type,x
    cmp #BK_IF
    bne exec_syn_err
    lda blk_aux,x
    bne exec_skip_branch_only       ; une branche precedente a deja gagne!
    jsr next_tok
    jsr eval_expr
    lda err_code
    bne exec_ret_done
    lda tok_type
    cmp #TOK_COLON
    bne exec_syn_err
    jsr acc_is_truthy
    beq exec_skip_branch_only
    ldx blk_sp
    dex
    lda #1
    sta blk_aux,x
    lda #0
    sta skip_mode
    jmp exec_line_skip_jmp
handle_else:
    ldx blk_sp
    beq exec_syn_err
    dex
    lda blk_type,x
    cmp #BK_IF
    bne exec_syn_err
    lda blk_aux,x
    bne exec_skip_branch_only
    jsr next_tok
    lda tok_type
    cmp #TOK_COLON
    bne exec_syn_err
    ldx blk_sp
    dex
    lda #1
    sta blk_aux,x
    lda #0
    sta skip_mode
    jmp exec_line_skip_jmp
exec_skip_branch_only:
    lda #1
    sta skip_mode
    lda cur_indent
    sta skip_indent
exec_line_skip_jmp:
    jsr advance_to_next_line
    jmp exec_stream._line_loop

st_elif:
st_else:
    ; Rencontre en mode execution normal (la branche if/elif precedente a fini!)
    ldx blk_sp
    beq exec_syn_err
    dex
    lda blk_type,x
    cmp #BK_IF
    bne exec_syn_err
    lda #1
    sta skip_mode
    lda cur_indent
    sta skip_indent
    rts

exec_syn_err:
    lda #ERR_SYNTAX
    jmp raise_error
exec_ovf_err:
    lda #ERR_OVERFLOW
    jmp raise_error

st_while:
    jsr next_tok
    jsr eval_expr
    lda err_code
    bne exec_ret_done
    lda tok_type
    cmp #TOK_COLON
    bne exec_syn_err
    ldx blk_sp
    cpx #MAX_BLK_STK
    bcs exec_ovf_err
    lda #BK_WHILE
    sta blk_type,x
    lda cur_indent
    sta blk_ind,x
    lda line_ptr
    sta blk_plo,x
    lda line_ptr+1
    sta blk_phi,x
    lda cur_line
    sta blk_llo,x
    lda cur_line+1
    sta blk_lhi,x
    jsr acc_is_truthy
    beq _wh_false
    lda #1
    sta blk_aux,x
    inc blk_sp
    lda #0
    sta skip_mode
    jmp next_tok
_wh_false:
    lda #0
    sta blk_aux,x
    inc blk_sp
    lda #1
    sta skip_mode
    lda cur_indent
    sta skip_indent
    jmp next_tok

st_for:
    jsr next_tok
    lda tok_type
    cmp #TOK_IDENT
    bne exec_syn_err
    ; Sauver nom variable boucle
    lda tok_ptr
    sta z_nlo
    lda tok_ptr+1
    sta z_nhi
    lda tok_len
    sta z_nlen
    jsr next_tok
    lda tok_type
    cmp #TOK_IN
    bne exec_syn_err
    ; Sauver nom variable sur pile HW (3 octets)
    lda z_nlo
    pha
    lda z_nhi
    pha
    lda z_nlen
    pha
    jsr next_tok
    jsr eval_expr       ; iterable -> ACC
    lda err_code
    bne _for_err_pop
    lda tok_type
    cmp #TOK_COLON
    bne _for_syn_pop
    ; Recuperer slot variable boucle
    pla
    sta z_nlen
    pla
    sta ptr0+1
    pla
    sta ptr0
    jsr var_get_or_create_slot ; X = vslot
    stx z_slot
    ; Verifier place sur BLK_STK et FOR_STK
    ldx blk_sp
    cpx #MAX_BLK_STK
    bcs exec_ovf_err
    ldy for_sp
    cpy #MAX_FOR_STK
    bcs exec_ovf_err
    ; Sauver debut du corps (ligne suivante!)
    jsr advance_to_next_line
    lda #1
    sta z_flag2
    ldx blk_sp
    ldy for_sp
    lda #BK_FOR
    sta blk_type,x
    lda cur_indent
    sta blk_ind,x
    lda src_ptr
    sta blk_plo,x
    lda src_ptr+1
    sta blk_phi,x
    lda cur_line
    sta blk_llo,x
    lda cur_line+1
    sta blk_lhi,x
    tya
    sta blk_fidx,x
    lda z_slot
    sta for_vslot,y

    ; Initialiser iterateur selon ACC
    lda acc_t
    cmp #T_RANGE
    beq _fi_range
    cmp #T_STR
    beq _fi_str
    cmp #T_LIST
    beq _fi_list
    cmp #T_TUPLE
    beq _fi_list
    cmp #T_DICT
    beq _fi_dict
    lda #ERR_TYPE
    jmp raise_error

_for_err_pop:
    pla
    pla
    pla
    rts
_for_syn_pop:
    pla
    pla
    pla
    jmp exec_syn_err

_fi_range:
    lda #FK_RANGE
    sta for_kind,y
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    tya
    tax
    ldy #0
    lda (ptr0),y
    sta for_idx0,x
    sta m_a0
    iny
    lda (ptr0),y
    sta for_idx1,x
    sta m_a1
    iny
    lda (ptr0),y
    sta for_idx2,x
    sta m_a2
    iny
    lda (ptr0),y
    sta for_stop0,x
    sta m_b0
    iny
    lda (ptr0),y
    sta for_stop1,x
    sta m_b1
    iny
    lda (ptr0),y
    sta for_stop2,x
    sta m_b2
    iny
    lda (ptr0),y
    sta for_step0,x
    iny
    lda (ptr0),y
    sta for_step1,x
    iny
    lda (ptr0),y
    sta for_step2,x
    txa
    tay
    ; Tester si 1re iteration est valide
    lda for_step2,y
    bmi _fir_neg
    jsr math_cmp_s24
    bmi _fir_ok
    jmp _for_empty
_fir_neg:
    jsr math_cmp_s24
    cmp #1
    beq _fir_ok
    jmp _for_empty
_fir_ok:
    lda for_vslot,y
    tax
    lda #T_INT
    sta var_t,x
    lda for_idx0,y
    sta var_0,x
    lda for_idx1,y
    sta var_1,x
    lda for_idx2,y
    sta var_2,x
    jmp _for_start

_fi_str:
    lda #FK_STR
    sta for_kind,y
    lda acc_0
    sta for_plo,y
    lda acc_1
    sta for_phi,y
    lda acc_2
    sta for_len,y
    beq _for_empty
    lda #0
    sta for_idx0,y
    tya
    pha
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    pha
    lda #1
    ldy #0
    jsr heap_alloc
    pla
    ldy #0
    sta (ptr1),y
    pla
    tay
    lda for_vslot,y
    tax
    lda #T_STR
    sta var_t,x
    lda ptr1
    sta var_0,x
    lda ptr1+1
    sta var_1,x
    lda #1
    sta var_2,x
    jmp _for_start

_fi_dict:
    lda #FK_DICT
    sta for_kind,y
    lda acc_0
    sta for_plo,y
    sta ptr0
    lda acc_1
    sta for_phi,y
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    ldy for_sp
    sta for_len,y
    cmp #0
    beq _for_empty
    lda #0
    sta for_idx0,y
    tya
    pha
    lda #0
    jsr dict_entry_ptr
    ldy #0
    lda (ptr1),y
    sta acc_t
    iny
    lda (ptr1),y
    sta acc_0
    iny
    lda (ptr1),y
    sta acc_1
    iny
    lda (ptr1),y
    sta acc_2
    pla
    tay
    lda for_vslot,y
    tax
    lda acc_t
    sta var_t,x
    lda acc_0
    sta var_0,x
    lda acc_1
    sta var_1,x
    lda acc_2
    sta var_2,x
    jmp _for_start

_fi_list:
    lda #FK_LIST
    sta for_kind,y
    lda acc_0
    sta for_plo,y
    sta ptr0
    lda acc_1
    sta for_phi,y
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    ldy for_sp
    sta for_len,y
    cmp #0
    beq _for_empty
    lda #0
    sta for_idx0,y
    tya
    pha
    lda #0
    jsr list_get
    pla
    tay
    lda for_vslot,y
    tax
    lda acc_t
    sta var_t,x
    lda acc_0
    sta var_0,x
    lda acc_1
    sta var_1,x
    lda acc_2
    sta var_2,x

_for_start:
    ldx blk_sp
    lda #1
    sta blk_aux,x
    inc blk_sp
    inc for_sp
    lda #0
    sta skip_mode
    rts

_for_empty:
    ldx blk_sp
    lda #0
    sta blk_aux,x
    inc blk_sp
    inc for_sp
    lda #1
    sta skip_mode
    lda cur_indent
    sta skip_indent
    rts

st_def:
    jsr next_tok
    lda tok_type
    cmp #TOK_IDENT
    bne exec_syn_err
    ; Copier nom dans NAME_POOL (si pas deja present)
    lda tok_ptr
    sta ptr0
    lda tok_ptr+1
    sta ptr0+1
    lda tok_len
    sta z_nlen
    ; Chercher si deja definie (ecraser si redefinition!)
    jsr func_find
    bcs _def_reuse
    ldx func_count
    cpx #MAX_FUNCS
    bcs _mem_err_def
    lda z_nlen
    jsr name_alloc_copy
    ldx func_count
    lda z_nlo
    sta fn_nlo,x
    lda z_nhi
    sta fn_nhi,x
    lda z_nlen
    sta fn_nlen,x
    inc func_count
_def_reuse:
    stx z_slot          ; index fonction
    jsr next_tok
    lda tok_type
    cmp #TOK_LPAREN
    bne exec_syn_err
    ; Sauver pointeur sur 1er param
    ldx z_slot
    lda src_ptr
    sta fn_plo,x
    lda src_ptr+1
    sta fn_phi,x
    ; Compter les parametres et aller jusqu'a ')'
    lda #0
    sta z_k
    jsr next_tok
    lda tok_type
    cmp #TOK_RPAREN
    beq _def_params_done
_def_ploop:
    lda tok_type
    cmp #TOK_IDENT
    bne exec_syn_err
    inc z_k
    jsr next_tok
    lda tok_type
    cmp #TOK_COMMA
    bne _def_expect_rp
    jsr next_tok
    jmp _def_ploop
_def_expect_rp:
    cmp #TOK_RPAREN
    bne exec_syn_err
_def_params_done:
    jsr next_tok
    lda tok_type
    cmp #TOK_COLON
    bne exec_syn_err
    ; Enregistrer indentation, debut corps = ligne suivante
    ldx z_slot
    lda z_k
    sta fn_pcnt,x
    lda cur_indent
    sta fn_ind,x
    jsr advance_to_next_line
    lda #1
    sta z_flag2
    ldx z_slot
    lda src_ptr
    sta fn_blo,x
    lda src_ptr+1
    sta fn_bhi,x
    lda cur_line
    sta fn_lno,x
    lda cur_line+1
    sta fn_lhi,x
    ; Sauter le corps du def
    ldx blk_sp
    lda #BK_DEF
    sta blk_type,x
    lda cur_indent
    sta blk_ind,x
    inc blk_sp
    lda #1
    sta skip_mode
    lda cur_indent
    sta skip_indent
    rts
_mem_err_def:
    lda #ERR_MEMORY
    jmp raise_error

; ----------------------------------------------------------------------------
; _st_assign_or_expr - Gere x = expr, x += expr, a[i] = expr, ou expr seul
; ----------------------------------------------------------------------------
st_assign_or_expr:
    lda tok_type
    cmp #TOK_IDENT
    bne _just_expr
    ; Sauver ident et etat lexer
    lda src_ptr
    sta z_p0
    lda src_ptr+1
    sta z_p0+1
    lda tok_ptr
    sta z_nlo
    lda tok_ptr+1
    sta z_nhi
    lda tok_len
    sta z_nlen
    jsr next_tok
    ; Assignation simple ou augmentee?
    lda tok_type
    cmp #TOK_ASSIGN
    beq _do_var_assign
    cmp #TOK_PLUSEQ
    beq _do_aug_assign
    cmp #TOK_MINUSEQ
    beq _do_aug_assign
    cmp #TOK_STAREQ
    beq _do_aug_assign
    cmp #TOK_DSLASH_EQ
    beq _do_aug_assign
    cmp #TOK_MODEQ
    beq _do_aug_assign
    ; Assignation indexee a[i] = expr ?
    cmp #TOK_LBRACK
    beq _maybe_idx_assign
    ; Sinon: restaurer et evaluer comme expression!
_restore_expr:
    lda z_p0
    sta src_ptr
    lda z_p0+1
    sta src_ptr+1
    lda z_nlo
    sta tok_ptr
    lda z_nhi
    sta tok_ptr+1
    lda z_nlen
    sta tok_len
    lda #TOK_IDENT
    sta tok_type
_just_expr:
    jsr eval_expr
    lda err_code
    bne _ae_ret
    ; En mode REPL interactif, afficher le resultat si != None
    lda z_repl_mode
    beq _ae_ret
    lda acc_t
    cmp #T_NONE
    beq _ae_ret
    lda #1
    sta z_str_mode
    jsr print_val_acc
    lda #0
    sta z_str_mode
    jsr print_crlf
_ae_ret:
    rts

_do_var_assign:
    lda z_nlo
    pha
    lda z_nhi
    pha
    lda z_nlen
    pha
    jsr next_tok
    jsr eval_expr
    lda err_code
    bne _va_err
    pla
    sta z_nlen
    pla
    sta ptr0+1
    pla
    sta ptr0
    jsr var_set
    rts
_va_err:
    pla
    pla
    pla
    rts

_do_aug_assign:
    sta z_tmp3          ; operateur *= += -= //= %=
    lda z_nlo
    pha
    lda z_nhi
    pha
    lda z_nlen
    pha
    lda z_tmp3
    pha
    jsr next_tok
    jsr eval_expr       ; rhs -> ACC
    lda err_code
    bne _aug_err
    pla
    sta z_tmp3
    pla
    sta z_nlen
    pla
    sta z_nhi
    pla
    sta z_nlo
    ; Lire valeur actuelle -> TMP (sauver z_tmp3 sur pile car var_get l'ecrase!)
    lda z_tmp3
    pha
    jsr val_push_acc    ; sauve rhs
    lda z_nlo
    sta ptr0
    lda z_nhi
    sta ptr0+1
    jsr var_get
    bcc _aug_name_err_pop
    jsr acc_to_tmp      ; old -> TMP
    jsr val_pop_acc     ; rhs -> ACC
    pla
    sta z_tmp3
    ; Mapper op augmentee -> op binaire
    lda z_tmp3
    cmp #TOK_PLUSEQ
    beq _ao_p
    cmp #TOK_MINUSEQ
    beq _ao_m
    cmp #TOK_STAREQ
    beq _ao_s
    cmp #TOK_DSLASH_EQ
    beq _ao_d
    lda #TOK_PERCENT
    bne _ao_go
_ao_p:
    lda #TOK_PLUS
    bne _ao_go
_ao_m:
    lda #TOK_MINUS
    bne _ao_go
_ao_s:
    lda #TOK_STAR
    bne _ao_go
_ao_d:
    lda #TOK_DSLASH
_ao_go:
    jsr apply_binop
    lda err_code
    bne _ae_ret
    ; Re-ecrire variable (ptr0, z_nlen)
    lda z_nlo
    sta ptr0
    lda z_nhi
    sta ptr0+1
    jmp var_set
_aug_name_err_pop:
    pla
_aug_name_err:
    lda #ERR_NAME
    jmp raise_error
_aug_err:
    pla
    pla
    pla
    pla
    rts

_maybe_idx_assign:
    ; Sauver ident et evaluer index dans a[idx]
    lda z_nlo
    pha
    lda z_nhi
    pha
    lda z_nlen
    pha
    jsr next_tok        ; saute '['
    jsr eval_expr       ; idx -> ACC
    lda err_code
    bne _ia_err
    lda tok_type
    cmp #TOK_RBRACK
    bne _ia_restore_chk
    jsr next_tok        ; consomme ']'
    lda tok_type
    cmp #TOK_ASSIGN
    bne _ia_not_assign
    ; C'est bien a[idx] = val!
    jsr val_push_acc    ; empile idx
    jsr next_tok        ; saute '='
    jsr eval_expr       ; val -> ACC
    lda err_code
    bne _ia_err2
    jsr acc_to_tmp      ; val -> TMP
    jsr val_pop_acc     ; key/idx -> ACC
    ; Sauver val (TMP) dans z_v0..3 et key/idx (ACC) dans z_sv0..3 (stack pour type!)
    lda acc_0
    sta z_sv0
    lda acc_1
    sta z_sv1
    lda acc_2
    sta z_sv2
    lda tmp_t
    sta z_v0
    lda tmp_0
    sta z_v1
    lda tmp_1
    sta z_v2
    lda tmp_2
    sta z_v3
    pla
    sta z_nlen
    pla
    sta ptr0+1
    pla
    sta ptr0
    lda acc_t           ; sauver key/idx type (var_get ecrase z_tmp3!)
    pha
    jsr var_get
    bcs _ia_found
    pla
    jmp _aug_name_err
_ia_found:
    pla
    sta z_tmp3
    lda acc_t
    cmp #T_DICT
    beq _ia_dict
    cmp #T_LIST
    bne _ia_type
    ; Liste: indice doit etre T_INT
    lda z_tmp3
    cmp #T_INT
    bne _ia_type
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    ldy #0
    lda (ptr0),y        ; len
    pha
    lda #T_INT
    sta acc_t
    lda z_sv0
    sta acc_0
    lda z_sv1
    sta acc_1
    lda z_sv2
    sta acc_2
    pla
    jsr norm_idx
    bcs _ia_oob
    pha
    lda z_v0
    sta tmp_t
    lda z_v1
    sta tmp_0
    lda z_v2
    sta tmp_1
    lda z_v3
    sta tmp_2
    pla
    jmp list_set
_ia_dict:
    ; Dict: key = (z_tmp3, z_sv0..2) -> (z_sv0..3), val = z_v0..3, dict = z_p0
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda z_sv2
    sta z_sv3
    lda z_sv1
    sta z_sv2
    lda z_sv0
    sta z_sv1
    lda z_tmp3
    sta z_sv0
    jmp dict_set
_ia_not_assign:
    ; Pas un '=', reevaluer comme expression (ex: a[0] + 1)
    pla
    sta z_nlen
    pla
    sta z_nhi
    pla
    sta z_nlo
    jmp _restore_expr
_ia_restore_chk:
    pla
    sta z_nlen
    pla
    sta z_nhi
    pla
    sta z_nlo
    jmp _restore_expr
_ia_err2:
    jsr val_pop_acc
_ia_err:
    pla
    pla
    pla
    rts
_ia_type_pop:
    pla
    pla
    pla
_ia_type:
    lda #ERR_TYPE
    jmp raise_error
_ia_oob:
    lda #ERR_INDEX
    jmp raise_error

; ----------------------------------------------------------------------------
; call_user_func - Appelle fonction X (def) avec z_argc args sur VAL_STK
; ----------------------------------------------------------------------------
call_user_func:
    stx z_slot          ; index fonction
    lda z_argc
    cmp fn_pcnt,x
    beq _arg_ok
    lda #ERR_ARGCOUNT
    jmp raise_error
_arg_ok:
    ; Verifier profondeur pile d'appels
    ldy call_sp
    cpy #MAX_CALL_STK
    bcs _rec_err

    ; Sauver tout l'etat d'execution dans CALL_STK[y]
    lda src_ptr
    sta cs_src_lo,y
    lda src_ptr+1
    sta cs_src_hi,y
    lda cur_line
    sta cs_line_lo,y
    lda cur_line+1
    sta cs_line_hi,y
    lda blk_sp
    sta cs_blk_sp,y
    lda for_sp
    sta cs_for_sp,y
    lda var_count
    sta cs_var_cnt,y
    lda name_ptr
    sta cs_tmp,y
    lda name_ptr+1
    sta cs_tmp2,y
    lda cur_scope
    sta cs_scope,y
    lda skip_mode
    sta cs_skip_m,y
    lda skip_indent
    sta cs_skip_i,y
    lda cur_def_ind
    sta cs_def_ind,y
    lda in_repl
    sta cs_in_repl,y
    lda line_ptr
    sta cs_lptr_lo,y
    lda line_ptr+1
    sta cs_lptr_hi,y
    lda cur_indent
    sta cs_cur_ind,y
    lda tok_type
    sta cs_ttype,y
    lda tok_len
    sta cs_tlen,y
    lda tok_ptr
    sta cs_tptr_lo,y
    lda tok_ptr+1
    sta cs_tptr_hi,y
    lda tok_0
    sta cs_t0,y
    lda tok_1
    sta cs_t1,y
    lda tok_2
    sta cs_t2,y
    lda tok_prev_src
    sta cs_psrc_lo,y
    lda tok_prev_src+1
    sta cs_psrc_hi,y
    lda z_prec
    sta cs_prec,y
    lda z_op
    sta cs_op,y
    lda z_repl_mode
    sta cs_repl_m,y
    inc call_sp

    ; Depiler les arguments dans ARG_* AVANT de creer les locales
    jsr pop_args_to_buf

    ; Nouvelle portee locale
    inc cur_scope
    lda #0
    sta skip_mode
    sta exec_sig
    sta z_repl_mode
    sta in_repl
    ldy call_sp
    lda cs_blk_sp-1,y   ; isoler BLK_STK au-dessus des blocs de l'appelant!
    sta blk_base

    ; Lier les parametres (lire noms depuis fn_plo/phi)
    ldx z_slot
    lda fn_plo,x
    sta src_ptr
    lda fn_phi,x
    sta src_ptr+1
    lda #0
    sta z_i
_bind_loop:
    lda z_i
    ldx z_slot
    cmp fn_pcnt,x
    beq _bind_done
    jsr next_tok        ; ident param
    lda tok_ptr
    sta ptr0
    lda tok_ptr+1
    sta ptr0+1
    lda tok_len
    sta z_nlen
    ; Charger argument z_i dans ACC
    ldy z_i
    lda ARG_TYPES,y
    sta acc_t
    lda ARG_B0,y
    sta acc_0
    lda ARG_B1,y
    sta acc_1
    lda ARG_B2,y
    sta acc_2
    ; Creer slot local directement (ne pas suivre global!)
    lda cur_scope
    jsr var_alloc_slot  ; X = slot
    lda acc_t
    sta var_t,x
    lda acc_0
    sta var_0,x
    lda acc_1
    sta var_1,x
    lda acc_2
    sta var_2,x
    inc z_i
    jsr next_tok        ; saute ',' ou ')'
    jmp _bind_loop
_bind_done:

    ; Positionner src_ptr sur debut du corps du def
    ldx z_slot
    lda fn_blo,x
    sta src_ptr
    lda fn_bhi,x
    sta src_ptr+1
    lda fn_lno,x
    sta cur_line
    lda fn_lhi,x
    sta cur_line+1
    lda fn_ind,x
    sta cur_def_ind

    ; Pagination de la pile materielle 6502 si SP < $48
    ; (Permet ~32 niveaux recursifs sans jamais depasser $0100!)
    ldy call_sp
    dey
    lda #$FF
    sta cs_hw_bank,y
    tsx
    cpx #$48
    bcs _no_hw_swap
    lda hw_bank_sp
    cmp #MAX_HW_BANKS
    bcc _do_hw_swap
    ; Annuler la frame et lever RecursionError proprement!
    dec call_sp
    lda cs_var_cnt,y
    sta var_count
    lda cs_tmp,y
    sta name_ptr
    lda cs_tmp2,y
    sta name_ptr+1
    lda cs_scope,y
    sta cur_scope
    lda cs_def_ind,y
    sta cur_def_ind
    lda cs_in_repl,y
    sta in_repl
    lda cs_repl_m,y
    sta z_repl_mode
    lda #ERR_RECURSION
    jmp raise_error
_do_hw_swap:
    pha                 ; sauve hw_bank_sp dans A
    txa
    sta cs_hw_sp,y      ; sauver SP courant
    pla
    sta cs_hw_bank,y    ; index banque (0..MAX_HW_BANKS-1)
    clc
    adc #HW_STK_POOL_HI
    sta ptr1+1
    lda #0
    sta ptr1
    inc hw_bank_sp
    ; Copier $0100..$01FF -> HW_STK_POOL[bank]
    ldy #0
_hw_save_lp:
    lda $0100,y
    sta (ptr1),y
    iny
    bne _hw_save_lp
    ; Pile materielle neuve (pleine page 256 octets!)
    ldx #$FF
    txs
_no_hw_swap:

    ; Executer le corps!
    jsr exec_stream

    ; Restaurer la pile materielle si elle avait ete paginee
    ; (exec_stream retourne ses resultats en Zero Page: ret_* et err_code!)
    ldy call_sp
    dey
    lda cs_hw_bank,y
    cmp #$FF
    beq _no_hw_rest
    clc
    adc #HW_STK_POOL_HI
    sta ptr1+1
    lda #0
    sta ptr1
    lda cs_hw_sp,y
    tax                 ; SP original (ne pas utiliser la pile pendant la copie!)
    ldy #0
_hw_rest_lp:
    lda (ptr1),y
    sta $0100,y
    iny
    bne _hw_rest_lp
    txs
    dec hw_bank_sp
_no_hw_rest:

    ; Copier valeur retour -> ACC (sauf erreur)
    lda err_code
    pha
    lda ret_t
    pha
    lda ret_0
    pha
    lda ret_1
    pha
    lda ret_2
    pha

    ; Restaurer etat depuis CALL_STK
    dec call_sp
    ldy call_sp
    lda cs_src_lo,y
    sta src_ptr
    lda cs_src_hi,y
    sta src_ptr+1
    lda cs_line_lo,y
    sta cur_line
    lda cs_line_hi,y
    sta cur_line+1
    lda cs_blk_sp,y
    sta blk_sp
    ; Restaurer blk_base de l'appelant (0 si niveau top-level)
    lda #0
    cpy #0
    beq _rb_base
    lda cs_blk_sp-1,y
_rb_base:
    sta blk_base
    lda cs_for_sp,y
    sta for_sp
    lda cs_var_cnt,y ; pop toutes les locales en O(1)!
    sta var_count
    lda cs_tmp,y
    sta name_ptr
    lda cs_tmp2,y
    sta name_ptr+1
    lda cs_scope,y
    sta cur_scope
    lda cs_skip_m,y
    sta skip_mode
    lda cs_skip_i,y
    sta skip_indent
    lda cs_def_ind,y
    sta cur_def_ind
    lda cs_in_repl,y
    sta in_repl
    lda cs_lptr_lo,y
    sta line_ptr
    lda cs_lptr_hi,y
    sta line_ptr+1
    lda cs_cur_ind,y
    sta cur_indent
    lda cs_ttype,y
    sta tok_type
    lda cs_tlen,y
    sta tok_len
    lda cs_tptr_lo,y
    sta tok_ptr
    lda cs_tptr_hi,y
    sta tok_ptr+1
    lda cs_t0,y
    sta tok_0
    lda cs_t1,y
    sta tok_1
    lda cs_t2,y
    sta tok_2
    lda cs_psrc_lo,y
    sta tok_prev_src
    lda cs_psrc_hi,y
    sta tok_prev_src+1
    lda cs_prec,y
    sta z_prec
    lda cs_op,y
    sta z_op
    lda cs_repl_m,y
    sta z_repl_mode

    pla
    sta acc_2
    pla
    sta acc_1
    pla
    sta acc_0
    pla
    sta acc_t
    pla
    sta err_code
    beq _ok_ret
    lda #SIG_ERROR
    sta exec_sig
    rts
_ok_ret:
    lda #SIG_NONE
    sta exec_sig
    rts
_rec_err:
    lda #ERR_RECURSION
    jmp raise_error
