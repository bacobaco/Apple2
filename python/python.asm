; ============================================================================
; python.asm - Interpreteur Python //e 100% Assembleur 6502 pour Apple //e
;
; Assemble avec 64tass:
;   64tass -b python.asm -o python.bin
; Implantation: $1000 (sous DOS 3.3, RAM libre jusqu'a $95FF)
;
; Commandes REPL:
;   edit, run, list, new, demos, demo N, save NOM, load NOM, cat, mem,
;   help, quit / exit
; ============================================================================

    .cpu "6502"
    .include "defs.asm"

    * = LOAD_ADDR

; ============================================================================
; Point d'entree principal
; ============================================================================
start:
    cld
    jsr lc_copy_demos   ; copie PYDATA ($2000) -> LC $D000 puis reactive ROM
    jsr rng_init
    jsr runtime_reset
    ; Charger demo 1 (hello) par defaut si buffer vide? Ou buffer vide + invite
    lda #0
    sta PROG_BUF
    lda #<PROG_BUF
    sta prog_end
    lda #>PROG_BUF
    sta prog_end+1

    ; Charger demo 2 (fibo) commentee ? Non: laisser pret, proposer 'demos'
    jsr ROM_TEXT
    jsr clear_screen
    jsr print_banner
    jsr do_beep_short

; ============================================================================
; Boucle REPL interactive (>>> et ... pour blocs multi-lignes)
; ============================================================================
repl_loop:
    lda #0
    sta z_tmp4          ; longueur accumulee dans REPL_BUF
    sta REPL_BUF
    sta z_flag          ; 0 = 1re ligne (>>>), 1 = continuation (...)

_repl_read:
    lda z_flag
    bne _p_cont
    lda #<s_prompt
    ldy #>s_prompt
    jsr print_cstr
    jmp _do_read
_p_cont:
    lda #<s_prompt_cont
    ldy #>s_prompt_cont
    jsr print_cstr
_do_read:
    lda #120
    jsr read_line       ; -> LINE_BUF, len dans A, C=1 si CTRL-C
    bcs _repl_cancel
    sta z_k             ; longueur lue

    ; Si en continuation et ligne vide -> executer REPL_BUF!
    lda z_flag
    beq _first_line
    lda z_k
    beq _exec_repl
    jmp _append_repl

_first_line:
    lda z_k
    beq repl_loop       ; ligne vide -> reprompter
    ; Verifier commandes REPL (uniquement sur 1re ligne)
    jsr check_repl_cmd
    bcs repl_loop       ; commande geree!

_append_repl:
    ; Verifier place dans REPL_BUF (192 octets max)
    clc
    lda z_tmp4
    adc z_k
    adc #2
    cmp #192
    bcs _repl_full
    ; Copier LINE_BUF + '\n' + '\0' dans REPL_BUF + z_tmp4
    ldx z_tmp4
    ldy #0
_cp_r:
    cpy z_k
    beq _cp_rd
    lda LINE_BUF,y
    sta REPL_BUF,x
    inx
    iny
    bne _cp_r
_cp_rd:
    lda #$0A
    sta REPL_BUF,x
    inx
    lda #0
    sta REPL_BUF,x
    stx z_tmp4

    ; Si deja en mode multi-ligne, continuer jusqu'a ligne vide
    lda z_flag
    bne _repl_read

    ; Detecter si la 1re ligne se termine par ':' (ignorer espaces finaux)
    ldy z_k
_trim_end:
    beq _exec_repl
    dey
    lda LINE_BUF,y
    cmp #' '
    beq _trim_end
    cmp #KEY_TAB
    beq _trim_end
    cmp #':'
    bne _exec_repl
    lda #1
    sta z_flag          ; passe en mode multi-lignes (...)
    jmp _repl_read

_exec_repl:
    lda #1
    sta z_repl_mode
    jsr run_repl_buf
    lda #0
    sta z_repl_mode
    lda err_code
    beq _no_err
    jsr print_error
_no_err:
    jmp repl_loop

_repl_cancel:
    lda #<s_kbd_int
    ldy #>s_kbd_int
    jsr print_cstr
    jmp repl_loop

_repl_full:
    lda #<s_buf_full
    ldy #>s_buf_full
    jsr print_cstr
    jmp repl_loop

; ============================================================================
; Commandes du REPL
; Retourne C=1 si commande reconnue et executee, C=0 sinon
; ============================================================================
check_repl_cmd:
    ; Sauter espaces initiaux -> z_p0 pointe sur mot
    ldx #0
_sk:
    lda LINE_BUF,x
    cmp #' '
    bne _sk_done
    inx
    bne _sk
_sk_done:
    stx z_i             ; debut mot
    ; Trouver fin du mot
    lda #0
    sta z_nlen
_wf:
    lda LINE_BUF,x
    beq _wf_done
    cmp #' '
    beq _wf_done
    cmp #'('
    beq _wf_done
    inx
    inc z_nlen
    bne _wf
_wf_done:
    stx z_j             ; position apres mot (pour argument)
    ; Tester si cmd == ...
    lda #<cmd_edit
    ldy #>cmd_edit
    jsr _match_cmd
    bcc _c1
    jmp do_cmd_edit
_c1:
    lda #<cmd_run
    ldy #>cmd_run
    jsr _match_cmd
    bcc _c2
    jmp do_cmd_run
_c2:
    lda #<cmd_list
    ldy #>cmd_list
    jsr _match_cmd
    bcc _c3
    jmp do_cmd_list
_c3:
    lda #<cmd_new
    ldy #>cmd_new
    jsr _match_cmd
    bcc _c4
    jmp do_cmd_new
_c4:
    lda #<cmd_demos
    ldy #>cmd_demos
    jsr _match_cmd
    bcc _c5
    jmp do_cmd_demos
_c5:
    lda #<cmd_demo
    ldy #>cmd_demo
    jsr _match_cmd
    bcc _c6
    jmp do_cmd_demo
_c6:
    lda #<cmd_help
    ldy #>cmd_help
    jsr _match_cmd
    bcc _c7
    jmp do_cmd_help
_c7:
    lda #<cmd_mem
    ldy #>cmd_mem
    jsr _match_cmd
    bcc _c8
    jmp do_cmd_mem
_c8:
    lda #<cmd_cat
    ldy #>cmd_cat
    jsr _match_cmd
    bcc _c9
    jmp do_cmd_cat
_c9:
    lda #<cmd_save
    ldy #>cmd_save
    jsr _match_cmd
    bcc _c10
    jmp do_cmd_save
_c10:
    lda #<cmd_load
    ldy #>cmd_load
    jsr _match_cmd
    bcc _c11
    jmp do_cmd_load
_c11:
    lda #<cmd_quit
    ldy #>cmd_quit
    jsr _match_cmd
    bcc _c12
    jmp do_cmd_quit
_c12:
    lda #<cmd_exit
    ldy #>cmd_exit
    jsr _match_cmd
    bcc _not_cmd
    jmp do_cmd_quit
_not_cmd:
    clc
    rts

_match_cmd:
    sta ptr0
    sty ptr0+1
    ldy #0
    ldx z_i
_mc_lp:
    lda (ptr0),y
    beq _mc_end
    sta z_tmp
    lda LINE_BUF,x
    jsr lowercase_a
    cmp z_tmp
    bne _mc_no
    inx
    iny
    bne _mc_lp
_mc_end:
    cpy z_nlen
    bne _mc_no
    ; Pour commandes avec '(' uniquement quit()/exit(): verifier pas d'assignation '='
    lda LINE_BUF,x
    cmp #'='
    beq _mc_no
    sec
    rts
_mc_no:
    clc
    rts

cmd_edit:  .null "edit"
cmd_run:   .null "run"
cmd_list:  .null "list"
cmd_new:   .null "new"
cmd_demos: .null "demos"
cmd_demo:  .null "demo"
cmd_help:  .null "help"
cmd_mem:   .null "mem"
cmd_cat:   .null "cat"
cmd_save:  .null "save"
cmd_load:  .null "load"
cmd_quit:  .null "quit"
cmd_exit:  .null "exit"

; Verifier s'il reste un argument non vide apres le mot (ignore espaces et quotes)
skip_cmd_arg:
    ldx z_j
_sa_lp:
    lda LINE_BUF,x
    cmp #' '
    beq _sa_adv
    cmp #'"'
    beq _sa_adv
    cmp #$27
    beq _sa_adv
    rts
_sa_adv:
    inx
    bne _sa_lp
    rts

do_cmd_edit:
    ; Verifier pas un nom de variable (ex: edit + 1)
    ldx z_j
    lda LINE_BUF,x
    bne _not_edit
    jsr run_editor
    sec
    rts
_not_edit:
    clc
    rts

do_cmd_run:
    ldx z_j
    lda LINE_BUF,x
    bne not_run_cmd
    lda PROG_BUF
    bne _run_go
    lda #<s_empty_prog
    ldy #>s_empty_prog
    jsr print_cstr
    sec
    rts
_run_go:
    jsr run_program
    lda err_code
    beq _run_ok
    jsr print_error
_run_ok:
    sec
    rts
not_run_cmd:
    clc
    rts

do_cmd_list:
    ldx z_j
    lda LINE_BUF,x
    bne not_run_cmd
    lda PROG_BUF
    bne _lst_go
    lda #<s_empty_prog
    ldy #>s_empty_prog
    jsr print_cstr
    sec
    rts
_lst_go:
    lda #<PROG_BUF
    sta ptr0
    lda #>PROG_BUF
    sta ptr0+1
    lda #1
    sta m_a0
    lda #0
    sta m_a1
    sta m_a2
_lst_line:
    ldy #0
    lda (ptr0),y
    beq _lst_done
    ; Verifier CTRL-C
    jsr check_ctrl_c
    bcs _lst_done
    ; Sauver ptr0 et m_a0..m_a1 (print_u24 -> print_cstr ecrase ptr0!)
    lda ptr0
    pha
    lda ptr0+1
    pha
    lda m_a0
    pha
    lda m_a1
    pha
    lda #0
    sta m_a2
    jsr print_u24
    lda #':'
    jsr cout_raw
    lda #' '
    jsr cout_raw
    pla
    sta m_a1
    pla
    sta m_a0
    pla
    sta ptr0+1
    pla
    sta ptr0
_lst_ch:
    ldy #0
    lda (ptr0),y
    beq _lst_end_nl
    inc ptr0
    bne _la1
    inc ptr0+1
_la1:
    cmp #$0A
    beq _lst_nl
    jsr cout_raw
    jmp _lst_ch
_lst_nl:
    jsr print_crlf
    inc m_a0
    bne _lst_line
    inc m_a1
    jmp _lst_line
_lst_end_nl:
    jsr print_crlf
_lst_done:
    sec
    rts

do_cmd_new:
    ldx z_j
    lda LINE_BUF,x
    bne not_run_cmd
    lda #0
    sta PROG_BUF
    lda #<PROG_BUF
    sta prog_end
    lda #>PROG_BUF
    sta prog_end+1
    jsr runtime_reset
    lda #<s_new_ok
    ldy #>s_new_ok
    jsr print_cstr
    sec
    rts

do_cmd_demos:
    lda #<s_demos_hdr
    ldy #>s_demos_hdr
    jsr print_cstr
    lda #0
    sta z_k
_dm_lp:
    lda z_k
    cmp #DEMO_COUNT
    bcs _dm_done
    jsr print_demo_name
    jsr print_crlf
    inc z_k
    jmp _dm_lp
_dm_done:
    lda #<s_demos_tip
    ldy #>s_demos_tip
    jsr print_cstr
    sec
    rts

do_cmd_demo:
    jsr skip_cmd_arg
    lda LINE_BUF,x
    jsr is_digit
    bcc _dm_bad
    sec
    sbc #'1'
    cmp #DEMO_COUNT
    bcs _dm_bad
    pha
    jsr load_demo
    pla
    clc
    adc #'1'
    pha
    lda #<s_demo_loaded
    ldy #>s_demo_loaded
    jsr print_cstr
    pla
    jsr cout_raw
    lda #<s_demo_hint
    ldy #>s_demo_hint
    jsr print_cstr
    sec
    rts
_dm_bad:
    lda #<s_demo_err
    ldy #>s_demo_err
    jsr print_cstr
    sec
    rts

do_cmd_mem:
    lda #<s_mem_prog
    ldy #>s_mem_prog
    jsr print_cstr
    sec
    lda prog_end
    sbc #<PROG_BUF
    sta m_a0
    lda prog_end+1
    sbc #>PROG_BUF
    sta m_a1
    lda #0
    sta m_a2
    jsr print_u24
    lda #<s_mem_of
    ldy #>s_mem_of
    jsr print_cstr
    lda #<s_mem_heap
    ldy #>s_mem_heap
    jsr print_cstr
    sec
    lda #<(STR_HEAP_END+1)
    sbc heap_ptr
    sta m_a0
    lda #>(STR_HEAP_END+1)
    sbc heap_ptr+1
    sta m_a1
    lda #0
    sta m_a2
    jsr print_u24
    lda #<s_mem_vars
    ldy #>s_mem_vars
    jsr print_cstr
    lda var_count
    sta m_a0
    lda #0
    sta m_a1
    sta m_a2
    jsr print_u24
    lda #<s_mem_end
    ldy #>s_mem_end
    jsr print_cstr
    sec
    rts

do_cmd_cat:
    lda #'C'
    sta DOS_CMD_BUF+0
    lda #'A'
    sta DOS_CMD_BUF+1
    lda #'T'
    sta DOS_CMD_BUF+2
    lda #'A'
    sta DOS_CMD_BUF+3
    lda #'L'
    sta DOS_CMD_BUF+4
    lda #'O'
    sta DOS_CMD_BUF+5
    lda #'G'
    sta DOS_CMD_BUF+6
    lda #0
    sta DOS_CMD_BUF+7
    jsr dos_cmd
    sec
    rts

; Construit "BSAVE NOM.PY,A$5800,L$xxxx" ou "BLOAD NOM.PY,A$5800"
build_dos_name:
    jsr skip_cmd_arg
    lda #0
    sta z_tmp
_bn_lp:
    lda LINE_BUF,x
    beq _bn_end
    cmp #'"'
    beq _bn_end
    cmp #$27
    beq _bn_end
    cmp #' '
    beq _bn_end
    jsr uppercase_a
    sta DOS_CMD_BUF,y
    iny
    inx
    inc z_tmp
    lda z_tmp
    cmp #24
    bcc _bn_lp
_bn_end:
    lda z_tmp
    beq _bn_empty
    lda #'.'
    sta DOS_CMD_BUF,y
    iny
    lda #'P'
    sta DOS_CMD_BUF,y
    iny
    lda #'Y'
    sta DOS_CMD_BUF,y
    iny
    clc
    rts
_bn_empty:
    sec
    rts

do_cmd_save:
    lda #'B'
    sta DOS_CMD_BUF+0
    lda #'S'
    sta DOS_CMD_BUF+1
    lda #'A'
    sta DOS_CMD_BUF+2
    lda #'V'
    sta DOS_CMD_BUF+3
    lda #'E'
    sta DOS_CMD_BUF+4
    lda #' '
    sta DOS_CMD_BUF+5
    ldy #6
    jsr build_dos_name
    bcs dos_usage_err
    ; Ajouter ",A$5800,L$" + hex16(prog_end - PROG_BUF + 1)
    ldx #0
_sa_suf:
    lda s_bsave_suf,x
    beq _sa_len
    sta DOS_CMD_BUF,y
    iny
    inx
    bne _sa_suf
_sa_len:
    sec
    lda prog_end
    sbc #<PROG_BUF
    sta m_a0
    lda prog_end+1
    sbc #>PROG_BUF
    sta m_a1
    inc m_a0
    bne _sl1
    inc m_a1
_sl1:
    sty z_k
    lda m_a1
    jsr put_hex2_dos
    lda m_a0
    jsr put_hex2_dos
    ldy z_k
    lda #0
    sta DOS_CMD_BUF,y
    jsr dos_cmd
    lda #<s_saved_ok
    ldy #>s_saved_ok
    jsr print_cstr
    sec
    rts
dos_usage_err:
    lda #<sdos_usage_err
    ldy #>sdos_usage_err
    jsr print_cstr
    sec
    rts

put_hex2_dos:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr _phd_nib
    pla
    and #$0F
_phd_nib:
    cmp #10
    bcc _phd_d
    adc #6
_phd_d:
    adc #'0'
    ldy z_k
    sta DOS_CMD_BUF,y
    inc z_k
    rts

do_cmd_load:
    lda #'B'
    sta DOS_CMD_BUF+0
    lda #'L'
    sta DOS_CMD_BUF+1
    lda #'O'
    sta DOS_CMD_BUF+2
    lda #'A'
    sta DOS_CMD_BUF+3
    lda #'D'
    sta DOS_CMD_BUF+4
    lda #' '
    sta DOS_CMD_BUF+5
    ldy #6
    jsr build_dos_name
    bcs dos_usage_err
    ; Verifier existence via DOS 3.3 File Manager ($03DC/$03D6)
    ; Evite que DOS 3.3 quitte vers BASIC ("BREAK IN 7814") si absent!
    sty z_k
    jsr dos_check_file
    bcc _load_exists
    lda #<s_not_found
    ldy #>s_not_found
    jsr print_cstr
    sec
    rts
_load_exists:
    ldy z_k
    ldx #0
_la_suf:
    lda s_bload_suf,x
    beq _la_go
    sta DOS_CMD_BUF,y
    iny
    inx
    bne _la_suf
_la_go:
    lda #0
    sta DOS_CMD_BUF,y
    lda #0
    sta PROG_BUF
    sta PROG_BUF_END
    jsr dos_cmd
    jsr ed_count_lines  ; recalculer prog_end
    lda #<s_loaded_ok
    ldy #>s_loaded_ok
    jsr print_cstr
    sec
    rts

; Verifie si DOS_CMD_BUF+6..z_k existe dans le catalogue DOS 3.3 (Track 17)
; Utilise RWTS ($03E3/$03D9) dans $8A00 (preserve PROG_BUF si introuvable!)
; Retourne C=0 si trouve, C=1 si introuvable (ne sort JAMAIS vers BASIC)
CAT_TMP_BUF = $8A00

dos_check_file:
    lda #$A0
    ldx #29
_df_pad:
    sta WORK_BUF,x
    dex
    bpl _df_pad
    ldx #0
    ldy #6
_df_cp:
    cpy z_k
    bcs _df_cpd
    lda DOS_CMD_BUF,y
    ora #$80
    sta WORK_BUF,x
    inx
    iny
    cpx #30
    bcc _df_cp
_df_cpd:
    lda #17
    sta z_tmp2          ; track
    lda #15
    sta z_tmp3          ; sector
_cat_sec_loop:
    lda z_tmp2
    beq _df_miss        ; fin du catalogue
    ; Recuperer adresse IOB RWTS DOS 3.3 ($03E3 => A=hi, Y=lo)
    jsr $03E3
    sty ptr0
    sta ptr0+1
    ldy #3
    lda #0
    sta (ptr0),y        ; volume = any
    iny
    lda z_tmp2
    sta (ptr0),y        ; track
    iny
    lda z_tmp3
    sta (ptr0),y        ; sector
    ldy #8
    lda #<CAT_TMP_BUF
    sta (ptr0),y        ; buffer lo
    iny
    lda #>CAT_TMP_BUF
    sta (ptr0),y        ; buffer hi
    ldy #12
    lda #1              ; command = READ
    sta (ptr0),y
    lda ptr0+1
    ldy ptr0
    jsr $03D9
    bcs _df_miss
    ; Sauver prochain T/S catalogue
    lda CAT_TMP_BUF+1
    sta z_tmp2
    lda CAT_TMP_BUF+2
    sta z_tmp3
    ; Parcourir les 7 entrees (offsets $0B + k*$23)
    lda #$0B
    sta z_i
_ent_loop:
    ldx z_i
    lda CAT_TMP_BUF,x
    beq _df_next_ent    ; entree vide
    cmp #$FF
    beq _df_next_ent    ; fichier supprime
    lda z_i
    clc
    adc #3
    tay                 ; offset nom dans CAT_TMP_BUF
    ldx #0
_cmp_nm:
    lda CAT_TMP_BUF,y
    cmp WORK_BUF,x
    bne _df_next_ent
    iny
    inx
    cpx #30
    bne _cmp_nm
    clc                 ; trouve!
    rts
_df_next_ent:
    lda z_i
    clc
    adc #$23
    sta z_i
    bcc _ent_loop
    jmp _cat_sec_loop
_df_miss:
    sec
    rts

do_cmd_help:
    jsr print_help
    sec
    rts

do_cmd_quit:
    jsr ROM_TEXT
    jsr clear_screen
    lda #<s_bye
    ldy #>s_bye
    jsr print_cstr
    jmp DOS_WARM

; ============================================================================
; Gestion des erreurs
; ============================================================================
raise_error:
    sta err_code
    lda cur_line
    sta err_line
    lda cur_line+1
    sta err_line+1
    lda #SIG_ERROR
    sta exec_sig
    rts

print_error:
    lda err_code
    jsr print_err_msg
    lda #<s_err_line
    ldy #>s_err_line
    jsr print_cstr
    lda err_line
    sta m_a0
    lda err_line+1
    sta m_a1
    lda #0
    sta m_a2
    jsr print_u24
    lda #')'
    jsr cout_raw
    jsr print_crlf
    lda #0
    sta err_code
    sta exec_sig
    rts

s_prompt:       .null ">>> "
s_prompt_cont:  .null "... "
s_kbd_int:      .text "KeyboardInterrupt", $0A, 0
s_buf_full:     .text "Buffer plein!", $0A, 0
s_empty_prog:   .text "(Programme vide - tapez 'edit'/'demos')", $0A, 0
s_new_ok:       .text "Programme efface.", $0A, 0
s_demos_hdr:    .text "Demos integrees:", $0A, 0
s_demos_tip:    .text "Tapez 'demo 1'..'demo 7' puis 'run'.", $0A, 0
s_demo_loaded:  .null "Demo "
s_demo_hint:    .text " chargee ('list'/'edit'/'run').", $0A, 0
s_demo_err:     .text "Usage: demo 1 .. demo 7", $0A, 0
s_err_line:     .null " (ligne "
s_bsave_suf:    .null ",A$7B80,L$"
s_bload_suf:    .null ",A$7B80"
s_saved_ok:     .text "Enregistre sur disque (.PY).", $0A, 0
s_loaded_ok:    .text "Charge depuis disque (.PY).", $0A, 0
s_not_found:    .text "Introuvable (voir 'cat' / 'demo 1..7').", $0A, 0
sdos_usage_err:    .text "Usage: save nom / load nom", $0A, 0
s_bye:          .text "Au revoir! (DOS 3.3)", $0A, 0

s_mem_prog:     .null "Code: "
s_mem_of:       .null "/1664o  Heap libre: "
s_mem_heap:     .null ""
s_mem_vars:     .text "o", $0A, "Vars: ", 0
s_mem_end:      .text "/128", $0A, 0

    .include "io.asm"
    .include "math24.asm"
    .include "editor.asm"
    .include "hgr.asm"
    .include "demos.asm"

BANK0_END = *
    .cerror BANK0_END > REPL_BUF, "BANK0_END depasse REPL_BUF ($1E80) !"

; ============================================================================
; Bank 1 ($4000-$7B7F): coeur interpreteur (dict, tuple, list, def, builtins)
; ============================================================================
    * = BANK1_ADDR

    .include "heap.asm"
    .include "lexer.asm"
    .include "expr.asm"
    .include "exec.asm"
    .include "builtins.asm"

BANK1_END = *
    .cerror BANK1_END > PROG_BUF, "BANK1_END depasse PROG_BUF ($7B80) !"
