; ============================================================================
; defs.asm - Constantes, Zero Page et carte memoire pour Python //e (6502)
; ============================================================================

; --- Hardware & Monitor ROM Apple //e ---
KBD         = $C000
KBDSTRB     = $C010
SPKR        = $C030
TXTSET      = $C051

CH          = $24       ; Colonne curseur (0..39)
CV          = $25       ; Ligne curseur (0..23)
BASL        = $28       ; Adresse debut de ligne ecran
INVFLG      = $32       ; $FF=normal, $3F=inverse, $7F=flash
PROMPT_CHR  = $33
CSWL        = $36
CSWH        = $37

ROM_PLOT    = $F800     ; A=Y (0..39), Y=X (0..39)
ROM_SETCOL  = $F864     ; A=couleur (0..15)
ROM_TEXT    = $FB39     ; Mode texte 40x24
ROM_GR      = $FB40     ; Mode Lo-Res 40x40 + 4 lignes texte
ROM_VTAB    = $FC22     ; Met a jour BASL selon CV
ROM_CLREOP  = $FC42     ; Efface jusqu'a la fin de l'ecran
ROM_HOME    = $FC58     ; Efface ecran + curseur (0,0)
ROM_CLREOL  = $FC9C     ; Efface jusqu'a la fin de la ligne
ROM_WAIT    = $FCA8     ; Boucle d'attente (A)
ROM_RDKEY   = $FD0C     ; Lit une touche (A avec bit 7=1)
ROM_COUT    = $FDED     ; Affiche A (bit 7=1) via CSW
DOS_WARM    = $03D0     ; Retour propre vers DOS 3.3 / BASIC

; --- Codes touches (ASCII 7 bits) ---
KEY_CTRL_C  = $03
KEY_CTRL_D  = $04
KEY_CTRL_G  = $07
KEY_BS      = $08
KEY_TAB     = $09
KEY_DOWN    = $0A
KEY_UP      = $0B       ; Note: sur Apple //e, Fleche Haut = Ctrl-K ($0B)!
KEY_CTRL_L  = $0C
KEY_CR      = $0D
KEY_CTRL_N  = $0E
KEY_CTRL_O  = $0F
KEY_CTRL_R  = $12
KEY_CTRL_S  = $13
KEY_RIGHT   = $15
KEY_CTRL_X  = $18
KEY_CTRL_Y  = $19
KEY_ESC     = $1B
KEY_DEL     = $7F

; --- Types de valeurs taguees (4 octets: type, b0, b1, b2) ---
T_NONE      = 0
T_BOOL      = 1         ; b0: 0=False, 1=True
T_INT       = 2         ; b0..b2: entier signe 24 bits little-endian
T_STR       = 3         ; b0..b1: ptr, b2: longueur (0..255)
T_LIST      = 4         ; b0..b1: ptr vers header liste (len,cap,plo,phi)
T_RANGE     = 5         ; b0..b1: ptr vers struct range (start:3,stop:3,step:3)
T_TUPLE     = 6         ; b0..b1: ptr vers header tuple (len,cap,plo,phi)
T_DICT      = 7         ; b0..b1: ptr vers header dict (len,cap,plo,phi) - items 8o (k:4,v:4)
T_GLOBAL    = $FE       ; sentinelle interne: b0 = index slot global

; --- Codes d'erreur ---
ERR_NONE        = 0
ERR_SYNTAX      = 1
ERR_NAME        = 2
ERR_TYPE        = 3
ERR_INDEX       = 4
ERR_ZERODIV     = 5
ERR_VALUE       = 6
ERR_OVERFLOW    = 7
ERR_MEMORY      = 8
ERR_INDENT      = 9
ERR_BREAK       = 10
ERR_RECURSION   = 11
ERR_ARGCOUNT    = 12
ERR_INTERRUPT   = 13
ERR_RETURN      = 14    ; hors fonction
ERR_DOS         = 15
ERR_KEY         = 16

; --- Tokens internes ---
TOK_EOF         = 0
TOK_EOL         = 1
TOK_INT         = 2
TOK_STR         = 3
TOK_IDENT       = 4
TOK_PLUS        = 5     ; +
TOK_MINUS       = 6     ; -
TOK_STAR        = 7     ; *
TOK_SLASH       = 8     ; /
TOK_DSLASH      = 9     ; //
TOK_PERCENT     = 10    ; %
TOK_POW         = 11    ; **
TOK_EQ          = 12    ; ==
TOK_NE          = 13    ; !=
TOK_LT          = 14    ; <
TOK_LE          = 15    ; <=
TOK_GT          = 16    ; >
TOK_GE          = 17    ; >=
TOK_AMP         = 18    ; &
TOK_PIPE        = 19    ; |
TOK_CARET       = 20    ; ^
TOK_TILDE       = 21    ; ~
TOK_SHL         = 22    ; <<
TOK_SHR         = 23    ; >>
TOK_ASSIGN      = 24    ; =
TOK_PLUSEQ      = 25    ; +=
TOK_MINUSEQ     = 26    ; -=
TOK_STAREQ      = 27    ; *=
TOK_DSLASH_EQ   = 28    ; //=
TOK_MODEQ       = 29    ; %=
TOK_LPAREN      = 30    ; (
TOK_RPAREN      = 31    ; )
TOK_LBRACK      = 32    ; [
TOK_RBRACK      = 33    ; ]
TOK_COMMA       = 34    ; ,
TOK_COLON       = 35    ; :
TOK_SEMI        = 36    ; ;
TOK_DOT         = 37    ; .
TOK_LBRACE      = 38    ; {
TOK_RBRACE      = 39    ; }
TOK_AND         = 40    ; and
TOK_OR          = 41    ; or
TOK_NOT         = 42    ; not
TOK_IN          = 43    ; in
TOK_NOTIN       = 44    ; not in
TOK_TRUE        = 45    ; True
TOK_FALSE       = 46    ; False
TOK_NONE        = 47    ; None
TOK_IF          = 48
TOK_ELIF        = 49
TOK_ELSE        = 50
TOK_WHILE       = 51
TOK_FOR         = 52
TOK_DEF         = 53
TOK_RETURN      = 54
TOK_BREAK       = 55
TOK_CONTINUE    = 56
TOK_PASS        = 57
TOK_GLOBAL      = 58

; --- Types de blocs ---
BK_IF           = 1
BK_WHILE        = 2
BK_FOR          = 3
BK_DEF          = 4

; --- Modes d'iteration FOR ---
FK_RANGE        = 0
FK_STR          = 1
FK_LIST         = 2
FK_DICT         = 3

; --- Flags speciaux d'execution ---
SIG_NONE        = 0
SIG_BREAK       = 1
SIG_CONTINUE    = 2
SIG_RETURN      = 3
SIG_ERROR       = 4

; --- Zero Page (plages sures Apple //e + DOS 3.3: $06-$09, $19-$1F, $50-$DF, $E0-$FF) ---
; Accumulateur valeur courante (4 octets)
acc_t           = $50
acc_0           = $51
acc_1           = $52
acc_2           = $53
; Operande secondaire TMP (4 octets)
tmp_t           = $54
tmp_0           = $55
tmp_1           = $56
tmp_2           = $57
; Math 24 bits (A, B, R, Q)
m_a0            = $58
m_a1            = $59
m_a2            = $5A
m_b0            = $5B
m_b1            = $5C
m_b2            = $5D
m_r0            = $5E
m_r1            = $5F
m_r2            = $60
m_sign          = $61
m_cnt           = $62
m_tmp           = $63
; Pointeurs generaux
ptr0            = $64   ; 64-65
ptr1            = $66   ; 66-67
ptr2            = $68   ; 68-69
ptr3            = $6A   ; 6A-6B
; Pointeur source & parseur/lexer
src_ptr         = $6C   ; 6C-6D: position courante dans le source
line_ptr        = $6E   ; 6E-6F: debut de la ligne courante
cur_line        = $70   ; 70-71: numero de ligne courant (16 bits, 1-based)
cur_indent      = $72   ; indentation de la ligne courante
tok_type        = $73   ; token courant
tok_len         = $74   ; longueur du token (ident ou chaine)
tok_ptr         = $75   ; 75-76: pointeur vers texte brut du token
tok_0           = $77   ; valeur numerique / aux du token
tok_1           = $78
tok_2           = $79
tok_prev_src    = $7A   ; 7A-7B: sauvegarde src_ptr avant token courant
tok_has_esc     = $7C   ; 1 si chaine avec sequences d'echappement
in_repl         = $7D   ; 1 si execution depuis REPL_BUF (doit copier literaux)
; Etat d'execution
val_sp          = $7E   ; pointeur pile de valeurs (0..63)
blk_sp          = $7F   ; pointeur pile de blocs (0..31)
for_sp          = $80   ; pointeur pile FOR (0..15)
call_sp         = $81   ; pointeur pile d'appels (0..15)
var_count       = $82   ; nombre de slots variables utilises
func_count      = $83   ; nombre de fonctions definies
cur_scope       = $84   ; profondeur de portee (0 = global)
skip_mode       = $85   ; 1 = saute les lignes courantes
skip_indent     = $86   ; indentation cible pour fin de saut
exec_sig        = $87   ; SIG_*
err_code        = $88   ; ERR_*
err_line        = $89   ; 89-8A
; Heap & pools
heap_ptr        = $8B   ; 8B-8C: prochain octet libre dans STR_HEAP
name_ptr        = $8D   ; 8D-8E: prochain octet libre dans NAME_POOL
prog_end        = $8F   ; 8F-90: pointeur vers '\0' final de PROG_BUF
; Valeur de retour fonction
ret_t           = $91
ret_0           = $92
ret_1           = $93
ret_2           = $94
; Utilitaires expression/builtins/boucles
z_i             = $95
z_j             = $96
z_k             = $97
z_tmp           = $98
z_tmp2          = $99
z_prec          = $9A
z_op            = $9B
z_argc          = $9C
z_slot          = $9D
z_flag          = $9E
z_flag2         = $9F
; Variables temporaires locales (eviter d'ecraser ptr0..ptr3)
z_p0            = $A0   ; A0-A1
z_p1            = $A2   ; A2-A3
z_v0            = $A4   ; A4-A7 (valeur sauvegardee)
z_v1            = $A5
z_v2            = $A6
z_v3            = $A7
z_sv0           = $A8   ; A8-AB (2e valeur sauvegardee)
z_sv1           = $A9
z_sv2           = $AA
z_sv3           = $AB
; PRNG 24 bits (LFSR)
rng_s0          = $AC
rng_s1          = $AD
rng_s2          = $AE
; Etat special print / editeur / divers
print_sep_ptr   = $AF   ; AF-B0
print_sep_len   = $B1
print_end_ptr   = $B2   ; B2-B3
print_end_len   = $B4
; Sauvegarde etat pour call_user_func / REPL
cur_def_ind     = $B5   ; indentation du def courant (255 si top-level)
; Editeur
ed_top          = $B6   ; B6-B7: 1re ligne affichee (0-based)
ed_cur_line     = $B8   ; B8-B9: ligne curseur (0-based)
ed_cur_col      = $BA   ; colonne curseur (0..127)
ed_num_lines    = $BB   ; BB-BC: nombre total de lignes
ed_hscroll      = $BD   ; decalage horizontal
ed_dirty        = $BE   ; 1 = rafraichir tout l'ecran
ed_modified     = $BF   ; 1 = buffer modifie
; Temporaires supplementaires
t_ptr0          = $C0   ; C0-C1
t_ptr1          = $C2   ; C2-C3
t_b0            = $C4
t_b1            = $C5
t_b2            = $C6
t_b3            = $C7
t_s0            = $C8
t_s1            = $C9
t_s2            = $CA
z_str_mode      = $CB   ; utilitaire print/str
z_r_stop0       = $CC
z_r_stop1       = $CD
z_r_stop2       = $CE
z_r_step0       = $CF
z_r_step1       = $D0
z_r_step2       = $D1
; Plage $D2-$DF reservee pour math/slice/editeur
s_start         = $D2
s_stop          = $D3
s_step          = $D4
z_kw_end        = $D5   ; fin keyword / util
; $D6 evite par prudence (Applesoft RUN)
z_lidx          = $D7
z_llen          = $D8
z_lcap          = $D9
z_nlen          = $DA
z_nlo           = $DB
z_nhi           = $DC
z_saved_vsp     = $DD
z_target_idx    = $DE
z_repl_mode     = $DF   ; 1 = mode REPL interactif (affiche expr non-None)
; $06-$09, $19-$1F libres
z_tmp3          = $06
z_tmp4          = $07
z_err_plo       = $08
z_err_phi       = $09
hw_bank_sp      = $19   ; index prochain slot libre HW_STK_POOL (0..MAX_HW_BANKS)
blk_base        = $1A   ; base de BLK_STK pour la frame def courante

; --- Carte memoire RAM (sous DOS 3.3 @ $9600, HGR Page 1 $2000-$3FFF 100% LIBRE!) ---
LOAD_ADDR       = $0800     ; Bank 0: python + io + math24 + editor ($0800-$1DFF)
BANK1_ADDR      = $4000     ; Bank 1: heap + lexer + expr + exec + builtins + hgr + demos

; Buffers rapides dans le haut de Bank 0 ($1E80-$1FFF, hors HGR!)
REPL_BUF        = $1E80     ; 192 octets: saisie REPL multi-lignes ($1E80-$1F3F)
LINE_BUF        = $1F40     ; 128 octets: saisie ligne / editeur ($1F40-$1FBF)
TMP_STR         = $1FC0     ;  64 octets: conversions int->str, hex, bin ($1FC0-$1FFF)

; ($2000-$3FFF: HGR PAGE 1 - 8192 octets, 100% libre pour graphismes 280x192!)

; Code source Python ($7B80-$81FF = 1664 octets)
PROG_BUF        = $7B80
PROG_BUF_END    = $81FE
PROG_BUF_MAX    = $0680

; Variables: 128 slots SoA (1024 octets: $8200-$85FF)
MAX_VARS        = 128
VAR_AREA        = $8200
var_scope       = $8200     ; 128 octets
var_nlen        = $8280     ; 128 octets
var_nlo         = $8300     ; 128 octets
var_nhi         = $8380     ; 128 octets
var_t           = $8400     ; 128 octets
var_0           = $8480     ; 128 octets
var_1           = $8500     ; 128 octets
var_2           = $8580     ; 128 octets

; Pool des noms de variables/fonctions (256 octets: $8600-$86FF, libere au return!)
NAME_POOL       = $8600
NAME_POOL_END   = $86FF

; Table des fonctions (16 fonctions SoA: $8700-$87AF = 176 octets)
MAX_FUNCS       = 16
fn_nlo          = $8700
fn_nhi          = $8710
fn_nlen         = $8720
fn_blo          = $8730
fn_bhi          = $8740
fn_lno          = $8750
fn_lhi          = $8760
fn_ind          = $8770
fn_plo          = $8780
fn_phi          = $8790
fn_pcnt         = $87A0

; Heap chaines, listes, ranges ($87C0-$8BFF = 1088 octets)
STR_HEAP        = $87C0
STR_HEAP_END    = $8BFF

; Pile d'appels fonctions utilisateur (32 niveaux SoA: $8C00-$8FFF = 1024 octets)
MAX_CALL_STK    = 32
cs_src_lo       = $8C00
cs_src_hi       = $8C20
cs_line_lo      = $8C40
cs_line_hi      = $8C60
cs_blk_sp       = $8C80
cs_for_sp       = $8CA0
cs_var_cnt      = $8CC0
cs_scope        = $8CE0
cs_skip_m       = $8D00
cs_skip_i       = $8D20
cs_def_ind      = $8D40
cs_in_repl      = $8D60
cs_lptr_lo      = $8D80
cs_lptr_hi      = $8DA0
cs_cur_ind      = $8DC0
cs_hw_bank      = $8DE0     ; $FF si pas de swap, sinon index 0..MAX_HW_BANKS-1
cs_ttype        = $8E00
cs_tlen         = $8E20
cs_tptr_lo      = $8E40
cs_tptr_hi      = $8E60
cs_t0           = $8E80
cs_t1           = $8EA0
cs_t2           = $8EC0
cs_psrc_lo      = $8EE0
cs_psrc_hi      = $8F00
cs_prec         = $8F20
cs_op           = $8F40
cs_tmp          = $8F60     ; name_ptr lo
cs_tmp2         = $8F80     ; name_ptr hi
cs_hw_sp        = $8FA0     ; SP sauvegarde si swap
cs_repl_m       = $8FC0
; ($8FE0-$8FFF spare)

; Pile de valeurs (64 entrees SoA = 256 octets: $9000-$90FF)
MAX_VAL_STK     = 64
vstk_t          = $9000     ; 64
vstk_0          = $9040     ; 64
vstk_1          = $9080     ; 64
vstk_2          = $90C0     ; 64

; Pile de blocs (32 niveaux SoA = 256 octets: $9100-$91FF)
MAX_BLK_STK     = 32
blk_type        = $9100     ; 32
blk_ind         = $9120     ; 32
blk_aux         = $9140     ; 32
blk_plo         = $9160     ; 32
blk_phi         = $9180     ; 32
blk_llo         = $91A0     ; 32
blk_lhi         = $91C0     ; 32
blk_fidx        = $91E0     ; 32

; Pile FOR (16 niveaux SoA = 256 octets: $9200-$92FF)
MAX_FOR_STK     = 16
for_vslot       = $9200     ; 16
for_kind        = $9210     ; 16 (FK_RANGE / FK_STR / FK_LIST)
for_idx0        = $9220     ; 16
for_idx1        = $9230     ; 16
for_idx2        = $9240     ; 16
for_stop0       = $9250     ; 16
for_stop1       = $9260     ; 16
for_stop2       = $9270     ; 16
for_step0       = $9280     ; 16
for_step1       = $9290     ; 16
for_step2       = $92A0     ; 16
for_plo         = $92B0     ; 16 (ptr str/list)
for_phi         = $92C0     ; 16
for_len         = $92D0     ; 16

; Banques de pagination de la pile materielle 6502 ($9300-$94FF: 2 x 256 o)
MAX_HW_BANKS    = 2
HW_STK_POOL_HI  = $93       ; banque 0 = $9300, banque 1 = $9400

; Zone de travail diverse ($9500-$95FF)
WORK_BUF        = $9500     ; 128 octets (arguments/methodes/DOS)
DOS_CMD_BUF     = $9580     ; 64 octets
ARG_TYPES       = $95C0     ; 8 octets (max 8 args builtin/call)
ARG_B0          = $95C8     ; 8 octets
ARG_B1          = $95D0     ; 8 octets
ARG_B2          = $95D8     ; 8 octets
SLICE_BUF       = $95E0     ; 32 octets
