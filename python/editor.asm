; ============================================================================
; editor.asm - Editeur visuel plein ecran 40x24 pour Apple //e
;
; Raccourcis:
;   Fleches (Haut/Bas/Gauche/Droite) : deplacer curseur
;   Return   : couper la ligne avec auto-indentation Python (+2 apres ':')
;   DEL      : effacer caractere a gauche (fusionne lignes au col 0)
;   Ctrl-G   : effacer caractere sous le curseur (Suppr / forward-delete)
;   TAB      : inserer 2 espaces
;   Ctrl-D / Ctrl-Y : supprimer la ligne courante
;   Ctrl-R   : lancer le programme immediatement
;   Ctrl-X / ESC : revenir au REPL >>>
; ============================================================================

ED_ROWS = 22            ; Lignes de code affichees (rows 1..22; row 0=statut, 23=aide)
ED_GUTTER = 4           ; "01: " = 4 colonnes
ED_VIEW_W = 36          ; 40 - 4 = 36 colonnes visibles

; ----------------------------------------------------------------------------
; run_editor - Ouvre l'editeur sur PROG_BUF
; ----------------------------------------------------------------------------
run_editor:
    lda #0
    sta ed_top
    sta ed_top+1
    sta ed_cur_line
    sta ed_cur_line+1
    sta ed_cur_col
    sta ed_hscroll
    sta ed_modified
    lda #1
    sta ed_dirty
    jsr ed_count_lines
    jsr clear_screen

_ed_loop:
    jsr ed_ensure_visible
    lda ed_dirty
    beq _no_redraw
    jsr ed_draw_screen
    lda #0
    sta ed_dirty
_no_redraw:
    jsr ed_draw_status
    jsr ed_position_cursor
    jsr read_key

    cmp #KEY_ESC
    beq _ed_exit
    cmp #KEY_CTRL_X
    beq _ed_exit
    cmp #KEY_CTRL_R
    beq _ed_run
    cmp #KEY_UP
    beq _ed_up
    cmp #KEY_DOWN
    beq _ed_down
    cmp #KEY_RIGHT
    beq _ed_right
    cmp #KEY_LEFT_CHK
    beq _ed_left
    cmp #KEY_DEL
    beq _ed_backspace
    cmp #KEY_CTRL_G
    beq _ed_del_under
    cmp #KEY_CR
    beq _ed_return
    cmp #KEY_TAB
    beq _ed_tab
    cmp #KEY_CTRL_D
    beq _ed_del_line
    cmp #KEY_CTRL_Y
    beq _ed_del_line
    cmp #$20
    bcc _ed_loop
    cmp #$7F
    bcs _ed_loop
    jsr ed_insert_char
    jmp _ed_loop

KEY_LEFT_CHK = KEY_BS   ; $08 sur Apple //e: fleche gauche = BS

_ed_exit:
    jsr clear_screen
    rts

_ed_run:
    jsr clear_screen
    jsr run_program
    jsr print_crlf
    lda err_code
    beq _er_ok
    jsr print_error
_er_ok:
    lda #<s_ed_press
    ldy #>s_ed_press
    jsr print_cstr
    jsr read_key
    jsr ROM_TEXT
    lda #1
    sta ed_dirty
    jsr clear_screen
    jmp _ed_loop

_ed_up:
    lda ed_cur_line
    ora ed_cur_line+1
    beq _ed_loop
    lda ed_cur_line
    bne _u1
    dec ed_cur_line+1
_u1:
    dec ed_cur_line
    jsr ed_clamp_col
    jmp _ed_loop

_ed_down:
    clc
    lda ed_cur_line
    adc #1
    tax
    lda ed_cur_line+1
    adc #0
    tay
    ; Verifier < ed_num_lines
    cpy ed_num_lines+1
    bcc _d_ok
    bne _ed_loop
    cpx ed_num_lines
    bcs _ed_loop
_d_ok:
    stx ed_cur_line
    sty ed_cur_line+1
    jsr ed_clamp_col
    jmp _ed_loop

_ed_left:
    ; Sur Apple //e: fleche gauche = $08 (deplace le curseur sans effacer!)
    ; La touche DEL = $7F efface le caractere precedent (_ed_backspace).
    lda ed_cur_col
    beq _left_prev_line
    dec ed_cur_col
    jmp _ed_loop
_left_prev_line:
    lda ed_cur_line
    ora ed_cur_line+1
    beq _ed_loop
    lda ed_cur_line
    bne _lp1
    dec ed_cur_line+1
_lp1:
    dec ed_cur_line
    jsr ed_get_cur_line_len
    sta ed_cur_col
    jmp _ed_loop

_ed_right:
    jsr ed_get_cur_line_len
    cmp ed_cur_col
    beq _ed_loop
    bcc _ed_loop
    inc ed_cur_col
    jmp _ed_loop

_ed_tab:
    lda #' '
    jsr ed_insert_char
    lda #' '
    jsr ed_insert_char
    jmp _ed_loop

_ed_return:
    ; Calculer auto-indentation de la ligne courante
    jsr ed_find_cur_line ; ptr0 = debut ligne
    lda #0
    sta z_tmp           ; indent
    ldy #0
_ind_lp:
    lda (ptr0),y
    cmp #' '
    bne _ind_done
    inc z_tmp
    iny
    cpy ed_cur_col
    bcc _ind_lp
_ind_done:
    ; Si caractere avant curseur est ':', ajouter +2 espaces!
    lda ed_cur_col
    beq _no_colon
    tay
    dey
    lda (ptr0),y
    cmp #':'
    bne _no_colon
    inc z_tmp
    inc z_tmp
_no_colon:
    ; Inserer '\n'
    lda #$0A
    jsr ed_insert_char
    ; Descendre sur nouvelle ligne
    inc ed_cur_line
    bne _nr1
    inc ed_cur_line+1
_nr1:
    lda #0
    sta ed_cur_col
    sta ed_hscroll
    ; Inserer z_tmp espaces
_ai_lp:
    lda z_tmp
    beq _ai_done
    lda #' '
    jsr ed_insert_char
    dec z_tmp
    jmp _ai_lp
_ai_done:
    jsr ed_count_lines
    lda #1
    sta ed_dirty
    jmp _ed_loop

_ed_backspace:
    jsr ed_find_cur_line ; ptr0 = debut ligne
    lda ed_cur_col
    beq _bs_join_prev
    ; Supprimer caractere a (ptr0 + ed_cur_col - 1)
    dec ed_cur_col
    clc
    lda ptr0
    adc ed_cur_col
    sta ptr1
    lda ptr0+1
    adc #0
    sta ptr1+1
    jsr ed_delete_at_ptr1
    lda #1
    sta ed_dirty
    jmp _ed_loop
_bs_join_prev:
    ; Si pas ligne 0, supprimer '\n' juste avant ptr0!
    lda ed_cur_line
    ora ed_cur_line+1
    beq _ed_loop
    ; Aller a ligne precedente pour recuperer sa longueur
    lda ed_cur_line
    bne _jp1
    dec ed_cur_line+1
_jp1:
    dec ed_cur_line
    jsr ed_get_cur_line_len
    pha                 ; nouvelle col = len ligne prec
    jsr ed_find_cur_line ; ptr0 = ligne prec
    pla
    sta ed_cur_col
    clc
    lda ptr0
    adc ed_cur_col
    sta ptr1
    lda ptr0+1
    adc #0
    sta ptr1+1
    jsr ed_delete_at_ptr1 ; supprime le '\n'
    jsr ed_count_lines
    lda #1
    sta ed_dirty
    jmp _ed_loop

_ed_del_under:
    ; Suppr / forward-delete: efface le caractere sous le curseur
    jsr ed_find_cur_line ; ptr0 = debut ligne courante
    clc
    lda ptr0
    adc ed_cur_col
    sta ptr1
    lda ptr0+1
    adc #0
    sta ptr1+1
    ldy #0
    lda (ptr1),y
    beq _ed_du_done      ; fin du buffer: rien a supprimer
    pha
    jsr ed_delete_at_ptr1
    pla
    cmp #$0A
    bne _ed_du_redraw
    jsr ed_count_lines   ; un '\n' a ete supprime -> fusion de lignes
_ed_du_redraw:
    lda #1
    sta ed_dirty
_ed_du_done:
    jmp _ed_loop

_ed_del_line:
    jsr ed_find_cur_line ; ptr0 = debut ligne courante
    ; Trouver fin ligne (incluant '\n' si present)
    lda ptr0
    sta ptr1
    lda ptr0+1
    sta ptr1+1
_dl_scan:
    ldy #0
    lda (ptr1),y
    beq _dl_found
    cmp #$0A
    beq _dl_inc
    inc ptr1
    bne _dl_scan
    inc ptr1+1
    jmp _dl_scan
_dl_inc:
    inc ptr1
    bne _dl_found
    inc ptr1+1
_dl_found:
    ; Decaler [ptr1..prog_end] vers ptr0
    jsr ed_copy_down
    lda #0
    sta ed_cur_col
    sta ed_hscroll
    jsr ed_count_lines
    ; Ajuster ed_cur_line si > last
    lda ed_cur_line+1
    cmp ed_num_lines+1
    bcc _dl_ok
    bne _dl_dec
    lda ed_cur_line
    cmp ed_num_lines
    bcc _dl_ok
_dl_dec:
    lda ed_num_lines
    ora ed_num_lines+1
    beq _dl_ok
    lda ed_num_lines
    sec
    sbc #1
    sta ed_cur_line
    lda ed_num_lines+1
    sbc #0
    sta ed_cur_line+1
_dl_ok:
    lda #1
    sta ed_modified
    sta ed_dirty
    jmp _ed_loop

; ----------------------------------------------------------------------------
; ed_insert_char - Insere caractere A a (ed_cur_line, ed_cur_col)
; ----------------------------------------------------------------------------
ed_insert_char:
    pha
    ; Verifier place disponible dans PROG_BUF
    lda prog_end+1
    cmp #>PROG_BUF_END
    bcc _ok_sp
    bne _full
    lda prog_end
    cmp #<PROG_BUF_END
    bcs _full
_ok_sp:
    jsr ed_find_cur_line ; ptr0 = debut ligne
    clc
    lda ptr0
    adc ed_cur_col
    sta ptr1
    lda ptr0+1
    adc #0
    sta ptr1+1
    ; Decaler [ptr1..prog_end] de +1 vers la droite
    lda prog_end
    sta ptr2
    lda prog_end+1
    sta ptr2+1
_sh_lp:
    ldy #0
    lda (ptr2),y
    iny
    sta (ptr2),y
    ; Stop quand ptr2 == ptr1
    lda ptr2
    cmp ptr1
    bne _sh_dec
    lda ptr2+1
    cmp ptr1+1
    beq _sh_done
_sh_dec:
    lda ptr2
    bne _sd1
    dec ptr2+1
_sd1:
    dec ptr2
    jmp _sh_lp
_sh_done:
    pla
    ldy #0
    sta (ptr1),y
    inc prog_end
    bne _pe1
    inc prog_end+1
_pe1:
    cmp #$0A
    beq _ic_nl
    inc ed_cur_col
_ic_nl:
    lda #1
    sta ed_modified
    sta ed_dirty
    rts
_full:
    pla
    jmp do_beep_short

; ----------------------------------------------------------------------------
; ed_delete_at_ptr1 - Supprime 1 octet a ptr1 (decale gauche jusqu'a prog_end)
; ----------------------------------------------------------------------------
ed_delete_at_ptr1:
    lda ptr1
    sta ptr0
    lda ptr1+1
    sta ptr0+1
    inc ptr1
    bne _d1
    inc ptr1+1
_d1:
    ; Continuer vers ed_copy_down

ed_copy_down:
    ; Copie [ptr1..prog_end] vers [ptr0..], MAJ prog_end
    ldy #0
_lp:
    lda (ptr1),y
    sta (ptr0),y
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
    lda ptr0
    sta prog_end
    lda ptr0+1
    sta prog_end+1
    lda #1
    sta ed_modified
    rts

; ----------------------------------------------------------------------------
; ed_count_lines - Met a jour ed_num_lines (1..N) et prog_end
; ----------------------------------------------------------------------------
ed_count_lines:
    lda #<PROG_BUF
    sta ptr0
    lda #>PROG_BUF
    sta ptr0+1
    lda #1
    sta ed_num_lines
    lda #0
    sta ed_num_lines+1
    ldy #0
_lp:
    lda (ptr0),y
    beq _done
    cmp #$0A
    bne _nxt
    inc ed_num_lines
    bne _nxt
    inc ed_num_lines+1
_nxt:
    inc ptr0
    bne _lp
    inc ptr0+1
    jmp _lp
_done:
    lda ptr0
    sta prog_end
    lda ptr0+1
    sta prog_end+1
    rts

; ----------------------------------------------------------------------------
; ed_find_line - Trouve ligne 0-based dans (m_a0, m_a1) -> ptr0
; ----------------------------------------------------------------------------
ed_find_line:
    lda #<PROG_BUF
    sta ptr0
    lda #>PROG_BUF
    sta ptr0+1
    lda #0
    sta z_i
    sta z_j
_lp:
    lda z_i
    cmp m_a0
    bne _scan
    lda z_j
    cmp m_a1
    beq _done
_scan:
    ldy #0
    lda (ptr0),y
    beq _done
    inc ptr0
    bne _a1
    inc ptr0+1
_a1:
    cmp #$0A
    bne _scan
    inc z_i
    bne _lp
    inc z_j
    jmp _lp
_done:
    rts

ed_find_cur_line:
    lda ed_cur_line
    sta m_a0
    lda ed_cur_line+1
    sta m_a1
    jmp ed_find_line

ed_get_cur_line_len:
    jsr ed_find_cur_line
    ldy #0
_lp:
    lda (ptr0),y
    beq _done
    cmp #$0A
    beq _done
    iny
    cpy #120
    bcc _lp
_done:
    tya
    rts

ed_clamp_col:
    jsr ed_get_cur_line_len
    cmp ed_cur_col
    bcs _ok
    sta ed_cur_col
_ok:
    rts

; ----------------------------------------------------------------------------
; ed_ensure_visible - Ajuste ed_top et ed_hscroll
; ----------------------------------------------------------------------------
ed_ensure_visible:
    ; Vertical
    lda ed_cur_line+1
    cmp ed_top+1
    bcc _scroll_up
    bne _chk_bot
    lda ed_cur_line
    cmp ed_top
    bcc _scroll_up
_chk_bot:
    clc
    lda ed_top
    adc #ED_ROWS
    tax
    lda ed_top+1
    adc #0
    tay
    cpy ed_cur_line+1
    bcc _scroll_dn
    bne _horiz
    cpx ed_cur_line
    beq _scroll_dn
    bcs _horiz
_scroll_dn:
    sec
    lda ed_cur_line
    sbc #(ED_ROWS-1)
    sta ed_top
    lda ed_cur_line+1
    sbc #0
    sta ed_top+1
    lda #1
    sta ed_dirty
    jmp _horiz
_scroll_up:
    lda ed_cur_line
    sta ed_top
    lda ed_cur_line+1
    sta ed_top+1
    lda #1
    sta ed_dirty
_horiz:
    ; Horizontal
    lda ed_cur_col
    cmp ed_hscroll
    bcc _h_left
    sec
    sbc ed_hscroll
    cmp #ED_VIEW_W
    bcc _h_ok
    sec
    lda ed_cur_col
    sbc #(ED_VIEW_W-1)
    sta ed_hscroll
    lda #1
    sta ed_dirty
    rts
_h_left:
    lda ed_cur_col
    sta ed_hscroll
    lda #1
    sta ed_dirty
_h_ok:
    rts

; ----------------------------------------------------------------------------
; ed_draw_status - Barre inverse en ligne 0 et aide en ligne 23
; ----------------------------------------------------------------------------
ed_draw_status:
    ldx #0
    ldy #0
    jsr set_cursor
    lda #$3F
    sta INVFLG
    lda #<s_ed_hdr
    ldy #>s_ed_hdr
    jsr print_cstr
    ; Numero de ligne (1-based)
    clc
    lda ed_cur_line
    adc #1
    sta m_a0
    lda ed_cur_line+1
    adc #0
    sta m_a1
    lda #0
    sta m_a2
    jsr print_u24
    lda #'/'
    jsr cout_raw
    lda ed_num_lines
    sta m_a0
    lda ed_num_lines+1
    sta m_a1
    lda #0
    sta m_a2
    jsr print_u24
    lda #' '
    jsr cout_raw
    lda #'C'
    jsr cout_raw
    lda #':'
    jsr cout_raw
    lda ed_cur_col
    sta m_a0
    lda #0
    sta m_a1
    sta m_a2
    jsr print_u24
    ; Remplir fin ligne 0 en inverse sans wrap ni scroll
    ldy CH
    lda #$20            ; espace inverse ($A0 & $3F)
_pad:
    cpy #40
    bcs _p_end
    sta (BASL),y
    iny
    bne _pad
_p_end:
    lda #$FF
    sta INVFLG
    ; Ligne 23: barre d'aide inverse (37 chars + padding direct col 37..39)
    ldx #0
    ldy #23
    jsr set_cursor
    lda #$3F
    sta INVFLG
    lda #<s_ed_help
    ldy #>s_ed_help
    jsr print_cstr
    ldy CH
    lda #$20            ; espace inverse sans wrap/scroll en col 39!
_hpad:
    cpy #40
    bcs _hp_end
    sta (BASL),y
    iny
    bne _hpad
_hp_end:
    lda #$FF
    sta INVFLG
    rts

; ----------------------------------------------------------------------------
; ed_draw_screen - Dessine les 22 lignes visibles (rows 1..22)
; ----------------------------------------------------------------------------
ed_draw_screen:
    lda #$FF
    sta INVFLG
    lda ed_top
    sta m_a0
    lda ed_top+1
    sta m_a1
    jsr ed_find_line    ; ptr0 = 1re ligne visible
    lda ptr0
    sta z_p0
    lda ptr0+1
    sta z_p0+1
    lda #1 ; row ecran (1..22)
    sta z_k
    lda ed_top
    sta z_v0
    lda ed_top+1
    sta z_v1

_row_loop:
    ldx #0
    ldy z_k
    jsr set_cursor
    ; Verifier si ligne < ed_num_lines
    lda z_v1
    cmp ed_num_lines+1
    bcc _draw_one
    bne _draw_tilde
    lda z_v0
    cmp ed_num_lines
    bcs _draw_tilde

_draw_one:
    ; Afficher numero 2 chiffres (1..99 wrap)
    clc
    lda z_v0
    adc #1
    sta m_a0
    lda z_v1
    adc #0
    sta m_a1
    lda #0
    sta m_a2
    ; Formatage 2 chiffres simple
    lda #10
    sta m_b0
    lda #0
    sta m_b1
    sta m_b2
    jsr math_udiv24     ; q=m_a0, r=m_r0
    lda m_a0
    cmp #10
    bcc _d10
    sbc #10
_d10:
    ora #'0'
    jsr cout_raw
    lda m_r0
    ora #'0'
    jsr cout_raw
    lda #':'
    jsr cout_raw
    lda #' '
    jsr cout_raw

    ; Sauter ed_hscroll chars
    lda #0
    sta z_j
    ldy #0
_hs_lp:
    lda (z_p0),y
    beq _row_pad
    cmp #$0A
    beq _row_nl
    cpy ed_hscroll
    bcs _show_ch
    iny
    jmp _hs_lp
_show_ch:
    lda (z_p0),y
    beq _row_pad
    cmp #$0A
    beq _row_nl
    jsr cout_raw
    iny
    inc z_j
    lda z_j
    cmp #ED_VIEW_W
    bcc _show_ch
    ; Sauter le reste de la ligne jusqu'a '\n' ou '\0'
_skip_rest:
    lda (z_p0),y
    beq _row_pad
    cmp #$0A
    beq _row_nl
    iny
    bne _skip_rest
_row_nl:
    iny
_row_pad:
    ; Avancer z_p0 de Y
    tya
    clc
    adc z_p0
    sta z_p0
    bcc _nc
    inc z_p0+1
_nc:
    jsr ROM_CLREOL
    inc z_v0
    bne _nv1
    inc z_v1
_nv1:
    jmp _next_row

_draw_tilde:
    lda #'~'
    jsr cout_raw
    jsr ROM_CLREOL

_next_row:
    inc z_k
    lda z_k
    cmp #(ED_ROWS+1)
    bcc _row_loop
    rts

ed_position_cursor:
    sec
    lda ed_cur_col
    sbc ed_hscroll
    clc
    adc #ED_GUTTER
    tax
    sec
    lda ed_cur_line
    sbc ed_top
    clc
    adc #1
    tay
    jmp set_cursor

s_ed_hdr:   .null "EDIT L:"
s_ed_help:  .null "^R:RUN ^D:LINE ^G:DEL TAB:2SP ^X:EXIT"
s_ed_press: .null "[Touche pour editeur]"
