; ============================================================================
; heap.asm - Valeurs taguees, pile, variables (scopes+global), fonctions,
;            heap pour chaines, listes et ranges
; ============================================================================

; ----------------------------------------------------------------------------
; runtime_reset - Reinitialise completement l'etat d'execution Python
; ----------------------------------------------------------------------------
runtime_reset:
    lda #0
    sta val_sp
    sta blk_sp
    sta blk_base
    sta for_sp
    sta call_sp
    sta hw_bank_sp
    sta var_count
    sta func_count
    sta cur_scope
    sta skip_mode
    sta exec_sig
    sta err_code
    sta in_repl
    sta z_repl_mode
    lda #$FF
    sta cur_def_ind
    lda #<STR_HEAP
    sta heap_ptr
    lda #>STR_HEAP
    sta heap_ptr+1
    lda #<NAME_POOL
    sta name_ptr
    lda #>NAME_POOL
    sta name_ptr+1
    rts

; ----------------------------------------------------------------------------
; acc_set_none / acc_set_bool / acc_set_int_a
; ----------------------------------------------------------------------------
acc_set_none:
    lda #T_NONE
    sta acc_t
    lda #0
    sta acc_0
    sta acc_1
    sta acc_2
    rts

acc_set_bool:           ; A = 0 ou 1
    sta acc_0
    lda #T_BOOL
    sta acc_t
    lda #0
    sta acc_1
    sta acc_2
    rts

acc_set_int_ma:
    lda #T_INT
    sta acc_t
    lda m_a0
    sta acc_0
    lda m_a1
    sta acc_1
    lda m_a2
    sta acc_2
    rts

acc_to_ma:
    lda acc_0
    sta m_a0
    lda acc_1
    sta m_a1
    lda acc_2
    sta m_a2
    rts

tmp_to_mb:
    lda tmp_0
    sta m_b0
    lda tmp_1
    sta m_b1
    lda tmp_2
    sta m_b2
    rts

acc_to_tmp:
    lda acc_t
    sta tmp_t
    lda acc_0
    sta tmp_0
    lda acc_1
    sta tmp_1
    lda acc_2
    sta tmp_2
    rts

tmp_to_acc:
    lda tmp_t
    sta acc_t
    lda tmp_0
    sta acc_0
    lda tmp_1
    sta acc_1
    lda tmp_2
    sta acc_2
    rts

; ----------------------------------------------------------------------------
; val_push_acc - Empile ACC sur VAL_STK
; ----------------------------------------------------------------------------
val_push_acc:
    ldx val_sp
    cpx #MAX_VAL_STK
    bcs _ovf
    lda acc_t
    sta vstk_t,x
    lda acc_0
    sta vstk_0,x
    lda acc_1
    sta vstk_1,x
    lda acc_2
    sta vstk_2,x
    inc val_sp
    rts
_ovf:
    lda #ERR_OVERFLOW
    jmp raise_error

; ----------------------------------------------------------------------------
; val_pop_tmp - Depile sommet VAL_STK dans TMP
; ----------------------------------------------------------------------------
val_pop_tmp:
    ldx val_sp
    beq _unf
    dex
    stx val_sp
    lda vstk_t,x
    sta tmp_t
    lda vstk_0,x
    sta tmp_0
    lda vstk_1,x
    sta tmp_1
    lda vstk_2,x
    sta tmp_2
    rts
_unf:
    lda #ERR_SYNTAX
    jmp raise_error

; ----------------------------------------------------------------------------
; val_pop_acc - Depile sommet VAL_STK dans ACC
; ----------------------------------------------------------------------------
val_pop_acc:
    ldx val_sp
    beq _unf
    dex
    stx val_sp
    lda vstk_t,x
    sta acc_t
    lda vstk_0,x
    sta acc_0
    lda vstk_1,x
    sta acc_1
    lda vstk_2,x
    sta acc_2
    rts
_unf:
    lda #ERR_SYNTAX
    jmp raise_error

; ----------------------------------------------------------------------------
; acc_is_truthy - Retourne A=1 si ACC est vrai selon Python, A=0 sinon (Z set)
; ----------------------------------------------------------------------------
acc_is_truthy:
    lda acc_t
    cmp #T_NONE
    beq _false
    cmp #T_BOOL
    beq _bool
    cmp #T_INT
    beq _int
    cmp #T_STR
    beq _str
    cmp #T_LIST
    beq _list
    cmp #T_TUPLE
    beq _list
    cmp #T_DICT
    beq _list
    cmp #T_RANGE
    beq _true           ; range non-vide check simplifie
    jmp _true
_bool:
    lda acc_0
    beq _false
    jmp _true
_int:
    lda acc_0
    ora acc_1
    ora acc_2
    beq _false
    jmp _true
_str:
    lda acc_2
    beq _false
    jmp _true
_list:
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    ldy #0
    lda (ptr0),y
    beq _false
    jmp _true
_true:
    lda #1
    rts
_false:
    lda #0
    rts

; ----------------------------------------------------------------------------
; heap_alloc - Alloue (A=lo, Y=hi) octets dans STR_HEAP
; Retourne pointeur dans ptr1 (et A=lo, Y=hi). Erreur si memoire pleine.
; ----------------------------------------------------------------------------
heap_alloc:
    sta z_tmp
    sty z_tmp2
    lda heap_ptr
    sta ptr1
    lda heap_ptr+1
    sta ptr1+1
    clc
    adc #0
    lda heap_ptr
    adc z_tmp
    sta z_nlo
    lda heap_ptr+1
    adc z_tmp2
    sta z_nhi
    ; Verifier <= STR_HEAP_END + 1 ($9000)
    cmp #>(STR_HEAP_END+1)
    bcc _ok
    bne _oom
    lda z_nlo
    cmp #<(STR_HEAP_END+1)
    beq _ok
    bcs _oom
_ok:
    lda z_nlo
    sta heap_ptr
    lda z_nhi
    sta heap_ptr+1
    lda ptr1
    ldy ptr1+1
    rts
_oom:
    lda #ERR_MEMORY
    jmp raise_error

; ----------------------------------------------------------------------------
; name_alloc_copy - Copie nom (ptr0, A=len) dans NAME_POOL
; Retourne pointeur dans (z_nlo, z_nhi) et len dans z_nlen
; ----------------------------------------------------------------------------
name_alloc_copy:
    sta z_nlen
    lda name_ptr
    sta z_nlo
    lda name_ptr+1
    sta z_nhi
    clc
    adc #0
    lda name_ptr
    adc z_nlen
    tax
    lda name_ptr+1
    adc #0
    cmp #>(NAME_POOL_END+1)
    bcc _ok
    bne _oom
    cpx #<(NAME_POOL_END+1)
    bcs _oom
_ok:
    stx name_ptr
    sta name_ptr+1
    lda z_nlo
    sta ptr1
    lda z_nhi
    sta ptr1+1
    ldy #0
_cp:
    cpy z_nlen
    beq _done
    lda (ptr0),y
    sta (ptr1),y
    iny
    bne _cp
_done:
    rts
_oom:
    lda #ERR_MEMORY
    jmp raise_error

; ----------------------------------------------------------------------------
; str_copy_to_heap - Copie (ptr0, A=len) dans STR_HEAP, met ACC = T_STR
; ----------------------------------------------------------------------------
str_copy_to_heap:
    sta z_tmp3          ; len
    ldy #0
    jsr heap_alloc      ; ptr1 = dest
    ldy #0
_cp:
    cpy z_tmp3
    beq _done
    lda (ptr0),y
    sta (ptr1),y
    iny
    bne _cp
_done:
    lda #T_STR
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda z_tmp3
    sta acc_2
    rts

; ----------------------------------------------------------------------------
; str_cmp - Compare chaine (ptr0, z_i=len1) vs (ptr1, z_j=len2)
; Retourne A=0 (==), A=$FF (<), A=1 (>)
; ----------------------------------------------------------------------------
str_cmp:
    ldy #0
_loop:
    cpy z_i
    beq _end1
    cpy z_j
    beq _gt
    lda (ptr0),y
    cmp (ptr1),y
    bcc _lt
    bne _gt
    iny
    bne _loop
_end1:
    cpy z_j
    beq _eq
_lt:
    lda #$FF
    rts
_gt:
    lda #1
    rts
_eq:
    lda #0
    rts

; ----------------------------------------------------------------------------
; str_in - Teste si (ptr0, z_i=needle) est dans (ptr1, z_j=haystack)
; Retourne A=1 si trouve, A=0 sinon
; ----------------------------------------------------------------------------
str_in:
    lda z_i
    beq _sc_yes
    lda z_j
    cmp z_i
    bcc _sc_no
    sec
    sbc z_i
    sta z_tmp           ; max offset
    lda #0
    sta z_k
_sc_out:
    clc
    lda ptr1
    adc z_k
    sta z_p1
    lda ptr1+1
    adc #0
    sta z_p1+1
    ldy #0
_sc_in:
    lda (ptr0),y
    cmp (z_p1),y
    bne _sc_nxt
    iny
    cpy z_i
    bne _sc_in
_sc_yes:
    lda #1
    rts
_sc_nxt:
    inc z_k
    lda z_tmp
    cmp z_k
    bcs _sc_out
_sc_no:
    lda #0
    rts

; ----------------------------------------------------------------------------
; list_new - Cree une nouvelle liste vide de capacite A (>= 4), ACC = T_LIST
; ----------------------------------------------------------------------------
list_new:
    cmp #4
    bcs _okc
    lda #4
_okc:
    cmp #64
    bcc _okc2
    lda #63
_okc2:
    sta z_lcap
    ; Allouer header 4 octets
    lda #4
    ldy #0
    jsr heap_alloc      ; ptr1 = header
    lda ptr1
    sta z_p0
    lda ptr1+1
    sta z_p0+1
    ; Allouer tableau items (z_lcap * 4 octets)
    lda z_lcap
    asl a
    asl a
    ldy #0
    jsr heap_alloc      ; ptr1 = items
    ; Remplir header: (len=0, cap, ptr_lo, ptr_hi)
    ldy #0
    lda #0
    sta (z_p0),y
    iny
    lda z_lcap
    sta (z_p0),y
    iny
    lda ptr1
    sta (z_p0),y
    iny
    lda ptr1+1
    sta (z_p0),y
    lda #T_LIST
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

; ----------------------------------------------------------------------------
; list_item_ptr - Pour liste en (ptr0) et index A (0..len-1)
; Calcule ptr1 = adresse de l'item (4 octets)
; ----------------------------------------------------------------------------
list_item_ptr:
    sta z_tmp
    ldy #2
    lda (ptr0),y
    sta ptr1
    iny
    lda (ptr0),y
    sta ptr1+1
    lda #0
    sta z_tmp2
    lda z_tmp
    asl a
    rol z_tmp2
    asl a
    rol z_tmp2
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc z_tmp2
    sta ptr1+1
    rts

; ----------------------------------------------------------------------------
; list_get - Liste dans (ptr0), index A -> ACC
; ----------------------------------------------------------------------------
list_get:
    jsr list_item_ptr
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
    rts

; ----------------------------------------------------------------------------
; list_set - Liste dans (ptr0), index A <- TMP
; ----------------------------------------------------------------------------
list_set:
    jsr list_item_ptr
    ldy #0
    lda tmp_t
    sta (ptr1),y
    iny
    lda tmp_0
    sta (ptr1),y
    iny
    lda tmp_1
    sta (ptr1),y
    iny
    lda tmp_2
    sta (ptr1),y
    rts

; ----------------------------------------------------------------------------
; list_append - Liste dans (z_p0), valeur dans TMP
; ----------------------------------------------------------------------------
list_append:
    ldy #0
    lda (z_p0),y
    sta z_llen
    cmp #63
    bcs _full
    iny
    lda (z_p0),y
    sta z_lcap
    cmp z_llen
    bne _has_room
    ; Grandir capacite: min(63, cap + 8)
    clc
    adc #8
    cmp #64
    bcc _cap_ok
    lda #63
_cap_ok:
    sta z_lcap
    ; Allouer nouveau buffer
    asl a
    asl a
    ldy #0
    jsr heap_alloc      ; ptr1 = new items
    ; Sauver ptr1 dans z_p1
    lda ptr1
    sta z_p1
    lda ptr1+1
    sta z_p1+1
    ; Copier z_llen * 4 octets depuis ancien buffer
    ldy #2
    lda (z_p0),y
    sta ptr2
    iny
    lda (z_p0),y
    sta ptr2+1
    lda z_llen
    asl a
    asl a
    tax
    beq _cp_chk
    ldy #0
_cp_loop:
    lda (ptr2),y
    sta (z_p1),y
    iny
    dex
    bne _cp_loop
_cp_chk:
    ; Mettre a jour header (cap, new ptr)
    ldy #1
    lda z_lcap
    sta (z_p0),y
    iny
    lda z_p1
    sta (z_p0),y
    iny
    lda z_p1+1
    sta (z_p0),y
_has_room:
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_llen
    jsr list_set
    ldy #0
    lda z_llen
    clc
    adc #1
    sta (z_p0),y
    rts
_full:
    lda #ERR_MEMORY
    jmp raise_error

; ----------------------------------------------------------------------------
; range_new - Cree struct range (start=z_v0..2, stop=z_r_stop0..2, step=z_r_step0..2)
; Retourne ACC = T_RANGE
; ----------------------------------------------------------------------------
range_new:
    lda #9
    ldy #0
    jsr heap_alloc      ; ptr1
    ldy #0
    lda z_v0
    sta (ptr1),y
    iny
    lda z_v1
    sta (ptr1),y
    iny
    lda z_v2
    sta (ptr1),y
    iny
    lda z_r_stop0
    sta (ptr1),y
    iny
    lda z_r_stop1
    sta (ptr1),y
    iny
    lda z_r_stop2
    sta (ptr1),y
    iny
    lda z_r_step0
    sta (ptr1),y
    iny
    lda z_r_step1
    sta (ptr1),y
    iny
    lda z_r_step2
    sta (ptr1),y
    lda #T_RANGE
    sta acc_t
    lda ptr1
    sta acc_0
    lda ptr1+1
    sta acc_1
    lda #0
    sta acc_2
    rts

; ----------------------------------------------------------------------------
; var_find_in_scope - Cherche variable (ptr0, z_nlen) dans portee A
; Retourne C=1 et X=slot si trouve, C=0 sinon
; ----------------------------------------------------------------------------
var_find_in_scope:
    sta z_tmp3          ; portee cible
    ldx var_count
    beq _not_found
_loop:
    dex
    lda var_scope,x
    cmp z_tmp3
    bne _next
    lda var_nlen,x
    cmp z_nlen
    bne _next
    lda var_nlo,x
    sta ptr1
    lda var_nhi,x
    sta ptr1+1
    ldy #0
_cmp:
    lda (ptr0),y
    cmp (ptr1),y
    bne _next
    iny
    cpy z_nlen
    bne _cmp
    sec
    rts
_next:
    cpx #0
    bne _loop
_not_found:
    clc
    rts

; ----------------------------------------------------------------------------
; var_get - Lit variable (ptr0, z_nlen) -> ACC. Suit T_GLOBAL si present.
; Retourne C=1 si trouvee, C=0 sinon
; ----------------------------------------------------------------------------
var_get:
    lda cur_scope
    jsr var_find_in_scope
    bcs _found
    lda cur_scope
    beq _not_found
    lda #0
    jsr var_find_in_scope
    bcc _not_found
_found:
    lda var_t,x
    cmp #T_GLOBAL
    bne _norm
    lda var_0,x         ; index global
    tax
_norm:
    lda var_t,x
    sta acc_t
    lda var_0,x
    sta acc_0
    lda var_1,x
    sta acc_1
    lda var_2,x
    sta acc_2
    sec
    rts
_not_found:
    clc
    rts

; ----------------------------------------------------------------------------
; var_alloc_slot - Cree un slot variable (ptr0, z_nlen) dans portee A
; Retourne X=slot
; ----------------------------------------------------------------------------
var_alloc_slot:
    sta z_tmp3          ; portee
    ldx var_count
    cpx #MAX_VARS
    bcs _full
    ; Copier nom dans NAME_POOL
    lda z_nlen
    jsr name_alloc_copy ; z_nlo, z_nhi
    ldx var_count
    lda z_tmp3
    sta var_scope,x
    lda z_nlen
    sta var_nlen,x
    lda z_nlo
    sta var_nlo,x
    lda z_nhi
    sta var_nhi,x
    lda #T_NONE
    sta var_t,x
    lda #0
    sta var_0,x
    sta var_1,x
    sta var_2,x
    inc var_count
    rts
_full:
    lda #ERR_MEMORY
    jmp raise_error

; ----------------------------------------------------------------------------
; var_set - Ecrit ACC dans variable (ptr0, z_nlen) dans portee courante
; Suit T_GLOBAL vers scope 0 si declare global. Retourne slot dans X.
; ----------------------------------------------------------------------------
var_set:
    lda cur_scope
    jsr var_find_in_scope
    bcs _found
    lda cur_scope
    jsr var_alloc_slot
    jmp _write
_found:
    lda var_t,x
    cmp #T_GLOBAL
    bne _write
    lda var_0,x
    tax
_write:
    lda acc_t
    sta var_t,x
    lda acc_0
    sta var_0,x
    lda acc_1
    sta var_1,x
    lda acc_2
    sta var_2,x
    rts

; ----------------------------------------------------------------------------
; var_get_or_create_slot - Obtient slot (ptr0, z_nlen) pour boucle FOR
; ----------------------------------------------------------------------------
var_get_or_create_slot:
    lda cur_scope
    jsr var_find_in_scope
    bcs _found
    lda cur_scope
    jsr var_alloc_slot
    rts
_found:
    lda var_t,x
    cmp #T_GLOBAL
    bne _ok
    lda var_0,x
    tax
_ok:
    rts

; ----------------------------------------------------------------------------
; var_declare_global - Declare variable (ptr0, z_nlen) globale dans cur_scope
; ----------------------------------------------------------------------------
var_declare_global:
    lda cur_scope
    beq _done           ; deja au scope global
    ; Chercher ou creer au scope 0
    lda #0
    jsr var_find_in_scope
    bcs _has_g
    lda #0
    jsr var_alloc_slot
_has_g:
    stx z_slot          ; slot global
    ; Creer ou MAJ sentinelle dans cur_scope
    lda cur_scope
    jsr var_find_in_scope
    bcs _set_ref
    lda cur_scope
    jsr var_alloc_slot
_set_ref:
    lda #T_GLOBAL
    sta var_t,x
    lda z_slot
    sta var_0,x
_done:
    rts

; ----------------------------------------------------------------------------
; func_find - Cherche fonction (ptr0, z_nlen) dans FUNC_TBL
; Retourne C=1 et X=index si trouvee, C=0 sinon
; ----------------------------------------------------------------------------
func_find:
    ldx func_count
    beq _not_found
_loop:
    dex
    lda fn_nlen,x
    cmp z_nlen
    bne _next
    lda fn_nlo,x
    sta ptr1
    lda fn_nhi,x
    sta ptr1+1
    ldy #0
_cmp:
    lda (ptr0),y
    cmp (ptr1),y
    bne _next
    iny
    cpy z_nlen
    bne _cmp
    sec
    rts
_next:
    cpx #0
    bne _loop
_not_found:
    clc
    rts

; ----------------------------------------------------------------------------
; val_equals - Compare ACC == TMP selon Python. Retourne A=1 si egal, A=0 sinon
; ----------------------------------------------------------------------------
val_equals:
    lda acc_t
    cmp tmp_t
    beq _same_t
    ; int vs bool autorise en Python (True == 1, False == 0)
    cmp #T_BOOL
    bne _chk_ib
    lda tmp_t
    cmp #T_INT
    bne _ne
    lda acc_0
    sta m_a0
    lda #0
    sta m_a1
    sta m_a2
    jsr tmp_to_mb
    jsr math_cmp_s24
    beq _eq
    bne _ne
_chk_ib:
    cmp #T_INT
    bne _ne
    lda tmp_t
    cmp #T_BOOL
    bne _ne
    jsr acc_to_ma
    lda tmp_0
    sta m_b0
    lda #0
    sta m_b1
    sta m_b2
    jsr math_cmp_s24
    beq _eq
    bne _ne
_same_t:
    cmp #T_NONE
    beq _eq
    cmp #T_BOOL
    beq _cmp_b
    cmp #T_INT
    beq _cmp_i
    cmp #T_STR
    beq _cmp_s
    cmp #T_LIST
    beq _cmp_seq
    cmp #T_TUPLE
    beq _cmp_seq
    cmp #T_DICT
    beq _cmp_l
    jmp _ne
_cmp_seq:
    ; Egalite structurelle (list == list, tuple == tuple)
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    lda tmp_0
    sta z_p1
    lda tmp_1
    sta z_p1+1
    ; Memes adresses -> egal immediatement!
    cmp z_p0+1
    bne _cs_chk
    lda z_p0
    cmp z_p1
    beq _eq
_cs_chk:
    ldy #0
    lda (z_p0),y
    cmp (z_p1),y
    bne _ne
    sta z_k             ; len
    cmp #0
    beq _eq             ; deux vides -> True
    lda #0
    sta z_tmp3          ; i
_cs_lp:
    ; Sauver etat boucle (z_p0, z_p1, z_k, z_tmp3) pour appel recursif!
    lda z_p0
    pha
    lda z_p0+1
    pha
    lda z_p1
    pha
    lda z_p1+1
    pha
    lda z_k
    pha
    lda z_tmp3
    pha
    ; Charger item1[i] -> ACC, empiler sur VAL_STK
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_tmp3
    jsr list_get
    jsr val_push_acc
    ; Charger item2[i] -> ACC
    pla
    sta z_tmp3
    pha
    lda z_p1
    sta ptr0
    lda z_p1+1
    sta ptr0+1
    lda z_tmp3
    jsr list_get
    jsr val_pop_tmp     ; item1 -> TMP, item2 -> ACC
    jsr val_equals
    tax
    pla
    sta z_tmp3
    pla
    sta z_k
    pla
    sta z_p1+1
    pla
    sta z_p1
    pla
    sta z_p0+1
    pla
    sta z_p0
    cpx #0
    beq _ne
    inc z_tmp3
    lda z_tmp3
    cmp z_k
    bcc _cs_lp
    jmp _eq
_cmp_b:
    lda acc_0
    cmp tmp_0
    beq _eq
    bne _ne
_cmp_i:
    jsr acc_to_ma
    jsr tmp_to_mb
    jsr math_cmp_s24
    beq _eq
    bne _ne
_cmp_s:
    lda acc_2
    cmp tmp_2
    bne _ne
    sta z_i
    sta z_j
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    lda tmp_0
    sta ptr1
    lda tmp_1
    sta ptr1+1
    jsr str_cmp
    beq _eq
    bne _ne
_cmp_l:
    lda acc_0
    cmp tmp_0
    bne _ne
    lda acc_1
    cmp tmp_1
    beq _eq
_ne:
    lda #0
    rts
_eq:
    lda #1
    rts

; ----------------------------------------------------------------------------
; print_val_acc - Affiche ACC (mode print: chaines sans guillemets)
;                 Si z_str_mode != 0, affiche mode repr (avec guillemets)
; ----------------------------------------------------------------------------
print_val_acc:
    lda acc_t
    cmp #T_NONE
    beq _p_none
    cmp #T_BOOL
    beq _p_bool
    cmp #T_INT
    beq _p_int
    cmp #T_STR
    beq _p_str
    cmp #T_LIST
    beq _p_list
    cmp #T_TUPLE
    beq _p_tuple
    cmp #T_DICT
    beq _p_dict
    cmp #T_RANGE
    beq _p_range
    rts
_p_none:
    lda #<s_none
    ldy #>s_none
    jmp print_cstr
_p_bool:
    lda acc_0
    beq _p_false
    lda #<s_true
    ldy #>s_true
    jmp print_cstr
_p_false:
    lda #<s_false
    ldy #>s_false
    jmp print_cstr
_p_int:
    jsr acc_to_ma
    jmp print_i24
_p_str:
    lda z_str_mode
    beq _noq
    lda #$27            ; '\''
    jsr cout_raw
_noq:
    lda acc_0
    sta ptr0
    lda acc_1
    sta ptr0+1
    lda acc_2
    jsr print_str_len
    lda z_str_mode
    beq _done
    lda #$27
    jsr cout_raw
_done:
    rts
_p_list:
    lda #'['
    ldx #']'
    ldy #0              ; pas de virgule finale pour 1 element
    jmp _p_seq
_p_tuple:
    lda #'('
    ldx #')'
    ldy #1              ; virgule finale si len == 1: (x,)
_p_seq:
    ; A = ouvrant, X = fermant, Y = single_comma flag
    pha                 ; [open]
    txa
    pha                 ; [open, close]
    tya
    pha                 ; [open, close, single_comma]
    lda z_str_mode
    pha
    lda #1
    sta z_str_mode
    ; Sauver header
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    ; Afficher ouvrant
    tsx
    lda $0104,x
    jsr cout_raw
    ldy #0
    lda (z_p0),y
    sta z_k             ; len
    beq _pl_end
    lda #0
    sta z_j             ; i
_pl_loop:
    lda z_j
    pha
    lda z_k
    pha
    lda z_p0
    pha
    lda z_p0+1
    pha
    sta ptr0+1
    lda z_p0
    sta ptr0
    lda z_j
    jsr list_get
    jsr print_val_acc
    pla
    sta z_p0+1
    pla
    sta z_p0
    pla
    sta z_k
    pla
    sta z_j
    inc z_j
    lda z_j
    cmp z_k
    beq _pl_last
    lda #','
    jsr cout_raw
    lda #' '
    jsr cout_raw
    jmp _pl_loop
_pl_last:
    ; Si tuple de longueur 1, afficher ',' final
    lda z_k
    cmp #1
    bne _pl_end
    tsx
    lda $0102,x         ; single_comma flag
    beq _pl_end
    lda #','
    jsr cout_raw
_pl_end:
    pla
    sta z_str_mode
    pla                 ; jeter single_comma
    pla                 ; close char
    jsr cout_raw
    pla                 ; jeter open char
    rts

_p_dict:
    lda z_str_mode
    pha
    lda #1
    sta z_str_mode
    lda #'{'
    jsr cout_raw
    lda acc_0
    sta z_p0
    lda acc_1
    sta z_p0+1
    ldy #0
    lda (z_p0),y
    sta z_k             ; len
    beq _pd_end
    lda #0
    sta z_j             ; i
_pd_loop:
    lda z_j
    pha
    lda z_k
    pha
    lda z_p0
    pha
    lda z_p0+1
    pha
    ; Afficher cle
    sta ptr0+1
    lda z_p0
    sta ptr0
    lda z_j
    jsr dict_entry_ptr  ; ptr1 = &entry[i]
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
    lda ptr1
    pha
    lda ptr1+1
    pha
    jsr print_val_acc
    lda #':'
    jsr cout_raw
    lda #' '
    jsr cout_raw
    pla
    sta ptr1+1
    pla
    sta ptr1
    ; Afficher valeur
    ldy #4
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
    jsr print_val_acc
    pla
    sta z_p0+1
    pla
    sta z_p0
    pla
    sta z_k
    pla
    sta z_j
    inc z_j
    lda z_j
    cmp z_k
    beq _pd_end
    lda #','
    jsr cout_raw
    lda #' '
    jsr cout_raw
    jmp _pd_loop
_pd_end:
    lda #'}'
    jsr cout_raw
    pla
    sta z_str_mode
    rts
_p_range:
    lda #<s_range_pr
    ldy #>s_range_pr
    jmp print_cstr

s_none:     .null "None"
s_true:     .null "True"
s_false:    .null "False"
s_range_pr: .null "<range>"

; ============================================================================
; Helpers Tuple & Dict
; ============================================================================

; tuple_new - Cree un tuple de capacite A (0..63), ACC = T_TUPLE
tuple_new:
    cmp #64
    bcc _okt
    lda #63
_okt:
    sta z_lcap
    lda #4
    ldy #0
    jsr heap_alloc      ; ptr1 = header
    lda ptr1
    sta z_p0
    lda ptr1+1
    sta z_p0+1
    lda z_lcap
    beq _no_items
    asl a
    asl a
    ldy #0
    jsr heap_alloc      ; ptr1 = items
_no_items:
    ldy #0
    lda #0
    sta (z_p0),y        ; len = 0
    iny
    lda z_lcap
    sta (z_p0),y        ; cap = len final
    iny
    lda ptr1
    sta (z_p0),y
    iny
    lda ptr1+1
    sta (z_p0),y
    lda #T_TUPLE
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

; dict_new - Cree un dict vide de capacite A (min 4, max 31), ACC = T_DICT
dict_new:
    cmp #4
    bcs _okdc
    lda #4
_okdc:
    cmp #32
    bcc _okdc2
    lda #31
_okdc2:
    sta z_lcap
    lda #4
    ldy #0
    jsr heap_alloc      ; ptr1 = header
    lda ptr1
    sta z_p0
    lda ptr1+1
    sta z_p0+1
    ; Allouer cap * 8 octets (max 248 octets!)
    lda z_lcap
    asl a
    asl a
    asl a
    ldy #0
    jsr heap_alloc      ; ptr1 = entries
    ldy #0
    lda #0
    sta (z_p0),y        ; len = 0
    iny
    lda z_lcap
    sta (z_p0),y        ; cap
    iny
    lda ptr1
    sta (z_p0),y
    iny
    lda ptr1+1
    sta (z_p0),y
    lda #T_DICT
    sta acc_t
    lda z_p0
    sta acc_0
    lda z_p0+1
    sta acc_1
    lda #0
    sta acc_2
    rts

; dict_entry_ptr - Pour dict header en ptr0, index A (0..30) -> ptr1 = &entry[A]
dict_entry_ptr:
    sta z_tmp
    ldy #2
    lda (ptr0),y
    sta ptr1
    iny
    lda (ptr0),y
    sta ptr1+1
    lda #0
    sta z_tmp2
    lda z_tmp
    asl a
    rol z_tmp2
    asl a
    rol z_tmp2
    asl a
    rol z_tmp2
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc z_tmp2
    sta ptr1+1
    rts

; dict_find - Cherche cle (z_sv0..z_sv3) dans dict (z_p0)
; Rejette cles mutables (list/dict) avec ERR_TYPE!
; Sortie: C=1 et A=index si trouvee, C=0 sinon (verifier err_code!)
dict_find:
    lda z_sv0
    cmp #T_LIST
    beq _dk_unhash
    cmp #T_DICT
    beq _dk_unhash
    ldy #0
    lda (z_p0),y
    beq _df_not_found
    sta z_k             ; len
    lda #0
    sta z_tmp3          ; i
_df_lp:
    ; Sauver etat (car val_equals peut etre recursif sur des tuples!)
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
    ; Charger entry[i].key -> ACC
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    lda z_tmp3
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
    ; Charger cle cherchee -> TMP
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
    bne _df_found
    inc z_tmp3
    lda z_tmp3
    cmp z_k
    bcc _df_lp
_df_not_found:
    clc
    rts
_df_found:
    lda z_tmp3
    sec
    rts
_dk_unhash:
    lda #ERR_TYPE
    jsr raise_error
    clc
    rts

; dict_get - Lit dict[key] -> ACC. dict en z_p0, key en z_sv0..3.
; Sortie: C=1 si trouve, C=0 sinon
dict_get:
    jsr dict_find
    bcs _dg_hit
    clc
    rts
_dg_hit:
    pha
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    pla
    jsr dict_entry_ptr
    ldy #4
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
    sec
    rts

; dict_set - dict[key] = val. dict en z_p0, key en z_sv0..3, val en z_v0..3.
dict_set:
    jsr dict_find
    ldx err_code
    bne _ds_ret
    bcs _ds_write
    ; Nouvelle entree: verifier capacite
    ldy #0
    lda (z_p0),y
    sta z_llen
    cmp #31
    bcs _ds_full
    iny
    lda (z_p0),y
    sta z_lcap
    cmp z_llen
    bne _ds_append
    ; Grandir capacite: min(31, cap + 4)
    clc
    adc #4
    cmp #32
    bcc _ds_cok
    lda #31
_ds_cok:
    sta z_lcap
    asl a
    asl a
    asl a
    ldy #0
    jsr heap_alloc      ; ptr1 = new entries
    lda ptr1
    sta z_p1
    lda ptr1+1
    sta z_p1+1
    ldy #2
    lda (z_p0),y
    sta ptr2
    iny
    lda (z_p0),y
    sta ptr2+1
    lda z_llen
    asl a
    asl a
    asl a
    tax
    beq _ds_cp_done
    ldy #0
_ds_cp:
    lda (ptr2),y
    sta (z_p1),y
    iny
    dex
    bne _ds_cp
_ds_cp_done:
    ldy #1
    lda z_lcap
    sta (z_p0),y
    iny
    lda z_p1
    sta (z_p0),y
    iny
    lda z_p1+1
    sta (z_p0),y
_ds_append:
    lda z_llen
    pha
    clc
    adc #1
    ldy #0
    sta (z_p0),y
    pla
_ds_write:
    pha
    lda z_p0
    sta ptr0
    lda z_p0+1
    sta ptr0+1
    pla
    jsr dict_entry_ptr
    ldy #0
    lda z_sv0
    sta (ptr1),y
    iny
    lda z_sv1
    sta (ptr1),y
    iny
    lda z_sv2
    sta (ptr1),y
    iny
    lda z_sv3
    sta (ptr1),y
    iny
    lda z_v0
    sta (ptr1),y
    iny
    lda z_v1
    sta (ptr1),y
    iny
    lda z_v2
    sta (ptr1),y
    iny
    lda z_v3
    sta (ptr1),y
_ds_ret:
    rts
_ds_full:
    lda #ERR_MEMORY
    jmp raise_error
