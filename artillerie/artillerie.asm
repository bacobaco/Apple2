; =============================================================================
; JEU D'ARTILLERIE POUR APPLE II (COMPATIBLE 64TASS)
; Code implanté en $6000
; =============================================================================

; --- Constantes ROM Apple II ---
TEXT_ROM    = $FB2F     ; Passage en mode texte full screen standard
HGR_ROM     = $F3E2     ; Init Hires, Page 1, Mixte et efface en noir
HCOLOR      = $F6F0     ; Fixe la couleur HGR (X = code couleur)
HPLOT       = $F457     ; Trace un point (A=Y, X=X_low, Y=X_high)
HPOSN       = $F411     ; Positionne le curseur HGR (A=Y, X=X_low, Y=X_high)
HGLINE      = $F53A     ; Trace une ligne depuis le curseur (X=dest_X_high, A=dest_X_low, Y=dest_Y)

TXTSET      = $C051     ; Mode texte
COUT        = $FDED     ; Print caractere dans A

; Pointers Zero-Page temporaires pour les tables
PTR_LO      = $06
PTR_HI      = $07
PTR2_LO     = $08
PTR2_HI     = $09

* = $4000

Start:
    TSX
    STX SAVED_SP
    JSR TEXT_ROM        ; S'assure d'être en mode texte propre au départ
    JSR ShowTitle
    JSR InitGraphics
    JSR InitTextWindow
    
NewGame:
    LDX SAVED_SP
    TXS
    LDA #1
    STA ROUND_NUM
    LDA #0
    STA SCORE_LO
    STA SCORE_HI
    STA HIT_COUNT
    STA P2_SCORE_LO
    STA P2_SCORE_HI
    STA P2_HIT_COUNT
    
    ; Initialisation des réglages par défaut équitables
    LDA #45
    STA ANGLE
    STA CPU_ANGLE
    LDA #100
    STA POWER
    STA CPU_POWER
    
NewRound:
    LDA #0
    STA SHOT_COUNT
    STA P1_SHOT_COUNT
    STA P2_SHOT_COUNT
    STA P1_BUF1_LEN
    STA P2_BUF1_LEN
    STA SELF_HIT
    
    ; Réinitialise le masque de cratères (280 colonnes)
    LDX #0
_clr_crater_lo:
    STA CRATER_MASK,X
    INX
    BNE _clr_crater_lo
    LDX #0
_clr_crater_hi:
    STA CRATER_MASK+256,X
    INX
    CPX #24
    BNE _clr_crater_hi
    
    ; --- ÉQUILIBRAGE : Alternance de l'initiative ---
    ; Manche 1, 3, 5 : Joueur 1 commence (IS_CPU_TURN = 0)
    ; Manche 2, 4    : Joueur 2 / CPU commence (IS_CPU_TURN = 1)
    LDA ROUND_NUM
    AND #1
    EOR #1
    STA IS_CPU_TURN
    
    JSR NextRandom
    JSR GetRandomCanonX
    JSR NextRandom
    JSR GetRandomTargetX
    JSR NextRandom
    JSR GenerateWind
    LDA RANDOM_SEED
    STA STAR_SEED
    LDA RANDOM_SEED+1
    STA STAR_SEED+1
    
    ; --- ÉQUILIBRAGE : Ne pas écraser les réglages de J2 en mode PvP ! ---
    LDA GAME_MODE
    BNE +               ; Si mode 2 Joueurs, J2 conserve ses réglages !
    
    ; Initialisation des variables de tir CPU uniquement en mode PvE
    ; Angle aléatoire entre 42 et 57 degrés
    JSR NextRandom
    LDA RANDOM_SEED
    AND #15
    CLC
    ADC #42
    STA CPU_ANGLE
    STA CPU_PREV_ANGLE
    
    ; Puissance aléatoire entre 70 et 101
    LDA RANDOM_SEED+1
    AND #31
    CLC
    ADC #70
    STA CPU_POWER
+   
    
    JSR HGR_ROM         ; Efface l'écran et passe en mode mixte
    JSR GenerateTerrain
    JSR DrawSkyDetails  ; Ciel étoilé, lune et girouette de vent
    JSR PlaceEntities
    
RoundLoop:
    LDA IS_CPU_TURN
    BNE _p2_erase
    
    ; Player 1 turn: Erase P1_BUF1, reset P1_BUF1_LEN
    JSR EraseP1Buf1
    LDA #0
    STA P1_BUF1_LEN
    JMP _erase_done
    
_p2_erase:
    ; Player 2 / CPU turn: Erase P2_BUF1, reset P2_BUF1_LEN
    JSR EraseP2Buf1
    LDA #0
    STA P2_BUF1_LEN
    
_erase_done:
    JSR DrawSkyDetails
    JSR RedrawActiveTrajectories
    JSR PlaceEntities           ; Redraw tanks, platforms & barrels

    LDA IS_CPU_TURN
    BEQ P1Turn
    
    LDA GAME_MODE
    BNE P2Turn
    JMP CPURound
    
P1Turn:
    JSR GetInput        ; Saisie de l'angle et de la force, attend Espace/Entrée
    INC P1_SHOT_COUNT
    JSR CalcVelocities  ; Calcule V_X et V_Y à partir d'ANGLE et POWER
    JSR FireProjectile  ; Simule le tir
    BCC +
    LDA SELF_HIT
    BNE P1SelfHit
    JMP HitTarget       ; Carry set = Touche !
+   
    ; Si raté ou hors limites
    JSR ClearStatusLine
    LDA RESULT
    BEQ MsgMissed
    
    ; Hors limites
    LDA #<MSG_OUT
    STA $06
    LDA #>MSG_OUT
    STA $07
    JMP PrintResult
    
MsgMissed:
    LDA GAME_MODE
    BNE P1MissPvP
    LDA #<MSG_MISS
    STA $06
    LDA #>MSG_MISS
    STA $07
    JMP PrintResult
P1MissPvP:
    LDA #<MSG_P1_MISS
    STA $06
    LDA #>MSG_P1_MISS
    STA $07
    
PrintResult:
    JSR PrintString
    JSR Delay2Seconds
    
    ; Passe le tour à l'ordinateur/J2 avec vent dynamique
    JSR UpdateWindTurn
    LDA #1
    STA IS_CPU_TURN
    JMP RoundLoop

P1SelfHit:
    JSR ClearStatusLine
    JSR ExplodePlayerTank
    LDA #<MSG_SELF_HIT
    STA $06
    LDA #>MSG_SELF_HIT
    STA $07
    JSR PrintString
    JSR Delay2Seconds
    JSR UpdateWindTurn
    LDA #1
    STA IS_CPU_TURN
    JMP RoundLoop

P2Turn:
    JMP P2Round

CPURound:
    JSR CPULogic        ; Affiche les choix de visée du CPU
    INC P2_SHOT_COUNT
    JSR CalcVelocities  ; Calcule V_X et V_Y à partir de CPU_ANGLE/CPU_POWER
    JSR FireProjectile
    BCC +
    LDA SELF_HIT
    BNE CPUSelfHit
    JMP HitPlayer       ; Carry set = Ordi a touché le joueur !
+
    
    ; Ordi a raté
    JSR ClearStatusLine
    JSR AdjustCPUPower  ; Ajuste la puissance du CPU pour affiner sa visée (même hors limites)
    
    LDA RESULT
    BEQ MsgCPUMissed
    
    ; Hors limites
    LDA #<MSG_OUT
    STA $06
    LDA #>MSG_OUT
    STA $07
    JMP PrintCPUResult
    
MsgCPUMissed:
    LDA #<MSG_CPU_MISS
    STA $06
    LDA #>MSG_CPU_MISS
    STA $07
    
PrintCPUResult:
    JSR PrintString
    JSR Delay2Seconds
    JSR UpdateWindTurn
    LDA #0
    STA IS_CPU_TURN     ; Retour au joueur
    JMP RoundLoop

CPUSelfHit:
    JSR ClearStatusLine
    JSR ExplodeEnemyTank
    LDA #<MSG_CPU_SELF_HIT
    STA $06
    LDA #>MSG_CPU_SELF_HIT
    STA $07
    JSR PrintString
    JSR Delay2Seconds
    JSR UpdateWindTurn
    LDA #0
    STA IS_CPU_TURN
    JMP RoundLoop

HitTarget:
    ; Le joueur a touché le CPU / J2 !
    JSR ClearStatusLine
    JSR ExplodeEnemyTank
    LDA GAME_MODE
    BNE _p1_hit_pvp
    LDA #<MSG_HIT
    STA $06
    LDA #>MSG_HIT
    STA $07
    JMP _print_hit
_p1_hit_pvp:
    LDA #<MSG_P1_HIT
    STA $06
    LDA #>MSG_P1_HIT
    STA $07
_print_hit:
    JSR PrintString
    JSR PlayWinFanfare
    
    ; Calcul des points propres à J1
    LDA P1_SHOT_COUNT
    SEC
    SBC #1
    STA TEMP_VAL
    
    LDA TEMP_VAL
    STA MULT1
    LDA #100
    STA MULT2
    JSR Multiply8_8     ; NUM = (P1_SHOT_COUNT - 1) * 100
    
    ; Points = 1000 - NUM
    LDA #$E8
    SEC
    SBC NUM
    STA POINTS_LO
    LDA #$03
    SBC NUM+1
    STA POINTS_HI
    
    ; Si Points < 100, Points = 100 ($0064)
    LDA POINTS_HI
    BNE +
    LDA POINTS_LO
    CMP #100
    BCS +
    LDA #100
    STA POINTS_LO
    LDA #0
    STA POINTS_HI
+   
    ; Ajoute points au score
    CLC
    LDA SCORE_LO
    ADC POINTS_LO
    STA SCORE_LO
    LDA SCORE_HI
    ADC POINTS_HI
    STA SCORE_HI
    
    INC HIT_COUNT
    JSR Delay2Seconds
    
    ; Check si 5 manches terminées
    LDA ROUND_NUM
    CMP #5
    BNE +
    JMP GameOver
+   
    INC ROUND_NUM
    JMP NewRound

HitPlayer:
    ; L'ordinateur/J2 a touché J1 !
    JSR ClearStatusLine
    JSR ExplodePlayerTank
    LDA GAME_MODE
    BNE _p2_hit_pvp
    LDA #<MSG_CPU_HIT
    STA $06
    LDA #>MSG_CPU_HIT
    STA $07
    JMP _print_cpu_hit
_p2_hit_pvp:
    LDA #<MSG_P2_HIT
    STA $06
    LDA #>MSG_P2_HIT
    STA $07
_print_cpu_hit:
    JSR PrintString
    JSR PlayWinFanfare
    
    ; Calcul des points pour J2/CPU propres à ses tirs
    LDA P2_SHOT_COUNT
    SEC
    SBC #1
    STA TEMP_VAL
    
    LDA TEMP_VAL
    STA MULT1
    LDA #100
    STA MULT2
    JSR Multiply8_8     ; NUM = (P2_SHOT_COUNT - 1) * 100
    
    ; Points = 1000 - NUM
    LDA #$E8
    SEC
    SBC NUM
    STA POINTS_LO
    LDA #$03
    SBC NUM+1
    STA POINTS_HI
    
    ; Si Points < 100, Points = 100
    LDA POINTS_HI
    BNE +
    LDA POINTS_LO
    CMP #100
    BCS +
    LDA #100
    STA POINTS_LO
    LDA #0
    STA POINTS_HI
+   
    ; Ajoute points au score de J2/CPU
    CLC
    LDA P2_SCORE_LO
    ADC POINTS_LO
    STA P2_SCORE_LO
    LDA P2_SCORE_HI
    ADC POINTS_HI
    STA P2_SCORE_HI
    
    INC P2_HIT_COUNT
    JSR Delay2Seconds
    
    ; Check si 5 manches terminées
    LDA ROUND_NUM
    CMP #5
    BNE +
    JMP GameOver
+   
    INC ROUND_NUM
    JMP NewRound

GameOver:
    JSR TEXT_ROM        ; Repasse en texte pur propre
    JSR $FC58           ; HOME
    
    ; Title
    LDA #6
    LDX #8
    JSR SetCursor
    LDA #<MSG_GAMEOVER
    LDY #>MSG_GAMEOVER
    JSR PrintStrXY
    
    ; Player 1 Stats on Line 10
    LDA #10
    LDX #3
    JSR SetCursor
    LDA #<MSG_J1_FINAL
    LDY #>MSG_J1_FINAL
    JSR PrintStrXY
    JSR PrintScore
    
    LDA #<MSG_FINAL_HITS
    LDY #>MSG_FINAL_HITS
    JSR PrintStrXY
    LDA HIT_COUNT
    ORA #$B0
    JSR COUT
    LDA #<MSG_OF5_GAME
    LDY #>MSG_OF5_GAME
    JSR PrintStrXY
    
    ; Player 2 / CPU Stats on Line 12
    LDA #12
    LDX #3
    JSR SetCursor
    
    LDA GAME_MODE
    BNE _p2_final_text
    LDA #<MSG_CPU_FINAL
    LDY #>MSG_CPU_FINAL
    JMP _p2_final_print
_p2_final_text:
    LDA #<MSG_J2_FINAL
    LDY #>MSG_J2_FINAL
_p2_final_print:
    JSR PrintStrXY
    JSR PrintScoreP2
    
    LDA #<MSG_FINAL_HITS
    LDY #>MSG_FINAL_HITS
    JSR PrintStrXY
    LDA P2_HIT_COUNT
    ORA #$B0
    JSR COUT
    LDA #<MSG_OF5_GAME
    LDY #>MSG_OF5_GAME
    JSR PrintStrXY
    
    ; Winner Announcement on Line 15
    LDA #15
    LDX #0
    JSR SetCursor
    
    ; Compare scores
    LDA SCORE_HI
    CMP P2_SCORE_HI
    BNE _not_equal
    LDA SCORE_LO
    CMP P2_SCORE_LO
    BNE _not_equal
    
    LDA #<MSG_DRAW
    LDY #>MSG_DRAW
    JMP _print_winner
    
_not_equal:
    BCS _j1_wins
    LDA GAME_MODE
    BNE _j2_real_wins
    LDA #<MSG_CPU_WINS
    LDY #>MSG_CPU_WINS
    JMP _print_winner
_j2_real_wins:
    LDA #<MSG_J2_WINS
    LDY #>MSG_J2_WINS
    JMP _print_winner
    
_j1_wins:
    LDA GAME_MODE
    BNE _j1_real_wins
    LDA #<MSG_YOU_WIN
    LDY #>MSG_YOU_WIN
    JMP _print_winner
_j1_real_wins:
    LDA #<MSG_J1_WINS
    LDY #>MSG_J1_WINS
_print_winner:
    JSR PrintStrXY
    
_show_replay:
    LDA #18
    LDX #12
    JSR SetCursor
    LDA #<MSG_REPLAY
    LDY #>MSG_REPLAY
    JSR PrintStrXY
    
WaitReplay:
    LDA $C000
    BPL WaitReplay
    PHA
    BIT $C010
    PLA
    AND #$7F
    CMP #$4F            ; 'O'
    BEQ StartNewGame
    CMP #$6F            ; 'o'
    BEQ StartNewGame
    CMP #$4E            ; 'N'
    BEQ ExitToBasic
    CMP #$6E            ; 'n'
    BEQ ExitToBasic
    JMP WaitReplay

StartNewGame:
    JSR ShowTitle
    JSR InitTextWindow
    JMP NewGame

ExitToBasic:
    JSR TEXT_ROM
    JSR RestoreTextWindow
    JSR $FC58
    JMP $E003

; =============================================================================
; ÉCRAN DE TITRE
; =============================================================================
ShowTitle:
    JSR TEXT_ROM
    JSR $FC58           ; HOME
    
    LDA #4
    LDX #9
    JSR SetCursor
    LDA #<MSG_TITLE1
    LDY #>MSG_TITLE1
    JSR PrintStrXY
    
    LDA #8
    LDX #8
    JSR SetCursor
    LDA #<MSG_MODE1
    LDY #>MSG_MODE1
    JSR PrintStrXY
    
    LDA #10
    LDX #8
    JSR SetCursor
    LDA #<MSG_MODE2
    LDY #>MSG_MODE2
    JSR PrintStrXY
    
    LDA #14
    LDX #8
    JSR SetCursor
    LDA #<MSG_CHOICE
    LDY #>MSG_CHOICE
    JSR PrintStrXY
    
    JSR ShowFooter
    
WaitMode:
    INC RANDOM_SEED
    BNE +
    INC RANDOM_SEED+1
+   LDA $C000
    BPL WaitMode
    PHA
    BIT $C010
    PLA
    AND #$7F
    
    CMP #$31            ; '1'
    BEQ SetPVE
    CMP #$32            ; '2'
    BEQ SetPVP
    JMP WaitMode

SetPVE:
    LDA #0
    STA GAME_MODE
    JMP ShowTerrainMenu

SetPVP:
    LDA #1
    STA GAME_MODE
    ; fall through to ShowTerrainMenu

ShowTerrainMenu:
    JSR $FC58           ; HOME
    
    LDA #4
    LDX #9
    JSR SetCursor
    LDA #<MSG_TERRAIN_T
    LDY #>MSG_TERRAIN_T
    JSR PrintStrXY
    
    LDA #8
    LDX #8
    JSR SetCursor
    LDA #<MSG_TERRAIN_1
    LDY #>MSG_TERRAIN_1
    JSR PrintStrXY
    
    LDA #10
    LDX #8
    JSR SetCursor
    LDA #<MSG_TERRAIN_2
    LDY #>MSG_TERRAIN_2
    JSR PrintStrXY
    
    LDA #12
    LDX #8
    JSR SetCursor
    LDA #<MSG_TERRAIN_3
    LDY #>MSG_TERRAIN_3
    JSR PrintStrXY
    
    LDA #16
    LDX #6
    JSR SetCursor
    LDA #<MSG_TERRAIN_C
    LDY #>MSG_TERRAIN_C
    JSR PrintStrXY
    
    JSR ShowFooter
    JMP WaitTerrain

ShowFooter:
    LDA #23
    LDX #2
    JSR SetCursor
    LDA #<MSG_VERSION
    LDY #>MSG_VERSION
    JSR PrintStrXY
    LDA #23
    LDX #26
    JSR SetCursor
    LDA #<MSG_COPYRIGHT
    LDY #>MSG_COPYRIGHT
    JMP PrintStrXY

WaitTerrain:
    INC RANDOM_SEED
    BNE +
    INC RANDOM_SEED+1
+   LDA $C000
    BPL WaitTerrain
    PHA
    BIT $C010
    PLA
    AND #$7F
    
    CMP #$31            ; '1'
    BEQ SetPlaine
    CMP #$32            ; '2'
    BEQ SetColline
    CMP #$33            ; '3'
    BEQ SetMontagne
    JMP WaitTerrain

SetPlaine:
    LDA #12
    STA AMP1
    LDA #9
    STA AMP2
    LDA #7
    STA AMP3
    LDA #5
    STA AMP4
    RTS

SetColline:
    LDA #16
    STA AMP1
    LDA #12
    STA AMP2
    LDA #10
    STA AMP3
    LDA #7
    STA AMP4
    RTS

SetMontagne:
    LDA #28
    STA AMP1
    LDA #22
    STA AMP2
    LDA #18
    STA AMP3
    LDA #12
    STA AMP4
    RTS

; =============================================================================
; INITIALISATION FENÊTRE DE TEXTE ET EFFACEMENT DE LIGNE
; =============================================================================
InitTextWindow:
    LDA #20
    STA $22             ; WNDTOP = 20
    JSR $FC58           ; HOME
    RTS

RestoreTextWindow:
    LDA #0
    STA $22             ; WNDTOP = 0
    RTS

ClearStatusLine:
    LDA #20
    STA TEMP_VAL
_clear_hud_loop:
    LDA TEMP_VAL
    JSR VTAB
    LDA #0
    STA $24
    JSR $FC9C           ; CLEOL
    INC TEMP_VAL
    LDA TEMP_VAL
    CMP #24
    BNE _clear_hud_loop
    
    LDA #20
    JSR VTAB
    LDA #0
    STA $24
    RTS
; =============================================================================
; GRAPHIQUES ET TERRAIN
; =============================================================================
InitGraphics:
    JSR HGR_ROM
    RTS

; --- Génération du terrain ---
GenerateTerrain:
    ; Randomize initial phases of the waves
    LDA RANDOM_SEED
    STA ACC1
    LDA RANDOM_SEED+1
    STA ACC1+1
    
    LDA RANDOM_SEED
    EOR #$55
    STA ACC2
    LDA RANDOM_SEED+1
    EOR #$AA
    STA ACC2+1
    
    LDA RANDOM_SEED
    EOR #$33
    STA ACC3
    LDA RANDOM_SEED+1
    EOR #$CC
    STA ACC3+1
    
    LDA RANDOM_SEED
    EOR #$0F
    STA ACC4
    LDA RANDOM_SEED+1
    EOR #$F0
    STA ACC4+1
    
    LDX #0              ; X_low démarre à 0
    STX X_HI            ; X_high démarre à 0
LoopTerrain:
    STX TEMP            ; Sauvegarde X_low
    
    ; Compute height using sines
    LDA #100
    STA CUR_HEIGHT
    
    LDA ACC1+1
    LDX AMP1
    JSR AddWave
    
    LDA ACC2+1
    LDX AMP2
    JSR AddWave
    
    LDA ACC3+1
    LDX AMP3
    JSR AddWave
    
    LDA ACC4+1
    LDX AMP4
    JSR AddWave
    
    ; Clamp to 40..150
    LDA CUR_HEIGHT
    CMP #40
    BCS _clamp_hi
    LDA #40
    JMP _clamp_done
_clamp_hi
    CMP #150
    BCC _clamp_done
    LDA #150
_clamp_done
    
    ; Store height in TERRAIN_Y
    LDY X_HI
    BNE _store_hi_1
    ; X_HI == 0
    LDX TEMP
    STA TERRAIN_Y,X
    JMP _store_done
_store_hi_1
    ; X_HI == 1
    LDX TEMP
    STA TERRAIN_Y+256,X
_store_done
    
    ; Update wave accumulators
    ; ACC1 += 234
    CLC
    LDA ACC1
    ADC #234
    STA ACC1
    LDA ACC1+1
    ADC #0
    STA ACC1+1
    
    ; ACC2 += 936 (high: 3, low: 168)
    CLC
    LDA ACC2
    ADC #168
    STA ACC2
    LDA ACC2+1
    ADC #3
    STA ACC2+1
    
    ; ACC3 += 2106 (high: 8, low: 58)
    CLC
    LDA ACC3
    ADC #58
    STA ACC3
    LDA ACC3+1
    ADC #8
    STA ACC3+1
    
    ; ACC4 += 4212 (high: 16, low: 116)
    CLC
    LDA ACC4
    ADC #116
    STA ACC4
    LDA ACC4+1
    ADC #16
    STA ACC4+1
    
    ; Increment X coordinates
    LDX TEMP
    INX
    BNE _skip_inc_hi
    INC X_HI
_skip_inc_hi
    
    LDA X_HI
    CMP #1
    BEQ _check_x_limit
    JMP LoopTerrain
_check_x_limit
    CPX #24             ; Arrêt à X = 280 (256 + 24)
    BEQ _gen_done
    JMP LoopTerrain
_gen_done
    JSR AddCentralMound
    JSR FlattenPlatforms
    JSR DrawTerrain
    RTS

AddCentralMound:
    ; Ajoute une butte centrale entre X=105 et X=161 pour briser la ligne de vue directe
    LDX #105
_mound_loop:
    TXA
    SEC
    SBC #133            ; A = X - 133
    BPL +
    EOR #$FF
    CLC
    ADC #1              ; A = |X - 133| (0 à 28)
+   STA TEMP
    LDA #28
    SEC
    SBC TEMP            ; 28 - |X - 133| (de 0 sur les bords à 28 au centre)
    LSR A               ; 0 à 14 pixels d'élévation
    STA TEMP            ; Hauteur à soustraire (Y vers le haut)
    
    LDA TERRAIN_Y,X
    SEC
    SBC TEMP
    CMP #40             ; Ne pas dépasser le plafond HGR de 40
    BCS +
    LDA #40
+   STA TERRAIN_Y,X
    INX
    CPX #162
    BNE _mound_loop
    RTS

FlattenPlatforms:
    ; 1. Plat pour Player 1 autour de CANON_X (de CANON_X - 10 à CANON_X + 10)
    LDA CANON_X
    SEC
    SBC #10
    TAX              ; Index de début
    
    LDA CANON_X
    CLC
    ADC #11          ; Fin + 1
    STA TEMP_HI
    
    LDY CANON_X
    LDA TERRAIN_Y,Y  ; Y plateforme P1
    
_flat_p1_loop:
    STA TERRAIN_Y,X
    INX
    CPX TEMP_HI
    BNE _flat_p1_loop

    ; 2. Plat pour Player 2 autour de CIBLE_X
    ; Début X = CIBLE_X - 10
    SEC
    LDA CIBLE_X
    SBC #10
    STA CUR_X_LO
    LDA CIBLE_X+1
    SBC #0
    STA CUR_X_HI
    
    ; Fin X = CIBLE_X + 11
    CLC
    LDA CIBLE_X
    ADC #11
    STA TEMP_LO
    LDA CIBLE_X+1
    ADC #0
    STA TEMP_HI
    
    ; Hauteur cible
    LDX CIBLE_X
    LDY CIBLE_X+1
    JSR GetHeight
    STA TEMP_VAL     ; Hauteur plateforme P2
    
_flat_p2_loop:
    LDX CUR_X_LO
    LDY CUR_X_HI
    BEQ _flat_p2_lo
    ; HI == 1
    LDA TEMP_VAL
    STA TERRAIN_Y+256,X
    JMP _flat_p2_next
_flat_p2_lo:
    LDA TEMP_VAL
    STA TERRAIN_Y,X
    
_flat_p2_next:
    INC CUR_X_LO
    BNE +
    INC CUR_X_HI
+  
    LDA CUR_X_LO
    CMP TEMP_LO
    BNE _flat_p2_loop
    LDA CUR_X_HI
    CMP TEMP_HI
    BNE _flat_p2_loop
    RTS

DrawTerrain:
    LDX #0              ; X_low = 0
    STX X_HI            ; X_high = 0
_draw_loop:
    STX TEMP            ; Sauvegarde X_low
    STX CUR_X_LO
    LDA X_HI
    STA CUR_X_HI
    JSR DrawTerrainColumn
    
    LDX TEMP
    INX
    BNE _skip_inc_hi_draw
    INC X_HI
_skip_inc_hi_draw:
    LDA X_HI
    CMP #1
    BEQ _check_x_limit_draw
    JMP _draw_loop
_check_x_limit_draw:
    CPX #24
    BNE _draw_loop
    RTS

; --- Dessine une colonne complète du terrain (CUR_X_LO/CUR_X_HI) ---
; Couleurs cohérentes avec GetTerrainColor :
;   CRATER_MASK != 0 : roche exposée (violet + strates)
;   CRATER_MASK == 0 : neige (si SY < 62, 2px blanc), herbe (vert), roche (violet + strates)
DrawTerrainColumn:
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR GetHeight
    STA START_Y          ; Surface Y
    
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR GetCraterMask
    BEQ _dtc_normal
    
    ; Colonne creusée par un cratère : roche exposée dès START_Y
    LDA START_Y
    STA TEMP_Y
    JMP _dtc_rock
    
_dtc_normal:
    ; Sommet enneigé si START_Y < 62
    LDA START_Y
    CMP #62
    BCS _dtc_grass_only
    
    LDX #3               ; Blanc (neige)
    JSR HCOLOR
    LDA START_Y
    CLC
    ADC #1
    CMP #160
    BCC +
    LDA #159
+   STA TEMP_Y
    LDA START_Y
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR HPOSN
    LDA CUR_X_LO
    LDY TEMP_Y
    LDX CUR_X_HI
    JSR HGLINE
    
    ; Herbe de START_Y+2 à START_Y+4
    LDA START_Y
    CLC
    ADC #2
    CMP #160
    BCC +
    JMP _dtc_done
+   STA TEMP_NUM         ; Début herbe
    CLC
    ADC #2
    CMP #160
    BCC +
    LDA #159
+   STA TEMP_Y           ; Fin herbe
    JMP _dtc_draw_grass
    
_dtc_grass_only:
    LDA START_Y
    STA TEMP_NUM         ; Début herbe = START_Y
    CLC
    ADC #3
    CMP #160
    BCC +
    LDA #159
+   STA TEMP_Y           ; Fin herbe = START_Y + 3
    
_dtc_draw_grass:
    LDX #1               ; Vert
    JSR HCOLOR
    LDA TEMP_NUM
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR HPOSN
    LDA CUR_X_LO
    LDY TEMP_Y
    LDX CUR_X_HI
    JSR HGLINE
    
    ; Début roche = Fin herbe + 1
    LDA TEMP_Y
    CLC
    ADC #1
    CMP #160
    BCS _dtc_done
    STA TEMP_Y
    
_dtc_rock:
    LDX #2               ; Violet (roche)
    JSR HCOLOR
    LDA TEMP_Y
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR HPOSN
    LDA CUR_X_LO
    LDY #159
    LDX CUR_X_HI
    JSR HGLINE
    
    ; Strates géologiques obliques : trait sombre quand ((X >> 2) + Y) & 15 == 0
    ; (uniquement si X pair, ou sur toutes colonnes pour contraste discret)
    LDA CUR_X_HI
    LSR A
    LDA CUR_X_LO
    ROR A
    LSR A                ; A = (X >> 2) mod 64
    STA TEMP_SIGN
    
    LDX #0               ; Noir (ombre de strate)
    JSR HCOLOR
    
    LDA TEMP_Y
    STA TEMP_SUB         ; Y courant dans la roche
_dtc_strata_loop:
    LDA TEMP_SUB
    CMP #160
    BCS _dtc_done
    CLC
    ADC TEMP_SIGN
    AND #15
    BNE _dtc_strata_next
    
    LDA TEMP_SUB
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR HPLOT
    
_dtc_strata_next:
    INC TEMP_SUB
    JMP _dtc_strata_loop
    
_dtc_done:
    RTS

; --- Redessine une bande horizontale de terrain [EXP_X1 .. EXP_X2] ---
; Préserve les colonnes intactes après une explosion
RedrawTerrainSpan:
    LDA EXP_X1_LO
    STA CUR_X_LO
    LDA EXP_X1_HI
    STA CUR_X_HI
_rts_loop:
    ; Vérifie si CUR_X <= EXP_X2 (16 bits)
    LDA EXP_X2_LO
    CMP CUR_X_LO
    LDA EXP_X2_HI
    SBC CUR_X_HI
    BCC _rts_done
    
    ; Efface d'abord le ciel au-dessus de TERRAIN_Y[X] dans la zone touchée?
    ; (Déjà effacé en noir par l'étape d'oblitérage de l'explosion)
    JSR DrawTerrainColumn
    
    INC CUR_X_LO
    BNE +
    INC CUR_X_HI
+   JMP _rts_loop
_rts_done:
    RTS

; --- Lecture/Écriture CRATER_MASK (X=X_lo, Y=X_hi) ---
GetCraterMask:
    CPY #0
    BNE _gcm_hi
    LDA CRATER_MASK,X
    RTS
_gcm_hi:
    CPX #24
    BCS _gcm_oob
    LDA CRATER_MASK+256,X
    RTS
_gcm_oob:
    LDA #0
    RTS

SetCraterMask:
    ; Input: X=X_lo, Y=X_hi, sets CRATER_MASK[X] = 1
    CPY #0
    BNE _scm_hi
    LDA #1
    STA CRATER_MASK,X
    RTS
_scm_hi:
    CPX #24
    BCS _scm_done
    LDA #1
    STA CRATER_MASK+256,X
_scm_done:
    RTS

; --- Fonction de hauteur par lookup array ---
; Input: X = X_low, Y = X_high
; Output: A = Hauteur (Y coord)
GetHeight:
    CPY #0
    BNE _check_hi_1
    ; X_high == 0, index is X (0..255)
    LDA TERRAIN_Y,X
    RTS
_check_hi_1
    CPY #1
    BNE OutOfBoundsHeight
    CPX #24
    BCS OutOfBoundsHeight
    ; X_high == 1, index is 256 + X (256..279)
    LDA TERRAIN_Y+256,X
    RTS
OutOfBoundsHeight:
    LDA #159         ; Bottom of screen/default
    RTS

; --- Placement et dessin des Canons (Joueur et CPU) ---
PlaceEntities:
    JSR DrawPlayerTank
    JSR DrawCPUTank
    JSR DrawPlatforms
    
    ; Dessin initial du canon joueur en blanc
    LDX #$03
    JSR DrawPlayerBarrel
    
    ; Dessin initial du canon CPU en orange
    LDX #$05
    JSR DrawCPUBarrel
    RTS

; --- Ciel nocturne complet : Lune, Étoiles scintillantes et Girouette de Vent ---
DrawSkyDetails:
    JSR DrawMoon
    JSR DrawStars
    JSR DrawWindVane
    RTS

; --- Croissant de lune net dans le ciel supérieur droit (X=238, Y=22) ---
DrawMoon:
    LDA #238
    STA TEMP_LO
    LDA #22
    STA TEMP_HI
    LDX #3              ; Disque blanc R=6
    JSR _dm_circle
    
    LDA #241
    STA TEMP_LO
    LDA #21
    STA TEMP_HI
    LDX #0              ; Découpe noire décalée
_dm_circle:
    JSR HCOLOR
    LDA #6
    STA EXP_DY
_dm_loop:
    LDY EXP_DY
    LDA FIRE_R6,Y
    STA EXP_DX
    LDA TEMP_HI
    CLC
    ADC EXP_DY
    STA EXP_CUR_Y
    JSR _dm_span
    LDA EXP_DY
    BEQ _dm_done
    LDA TEMP_HI
    SEC
    SBC EXP_DY
    STA EXP_CUR_Y
    JSR _dm_span
    DEC EXP_DY
    BPL _dm_loop
_dm_done:
    RTS

_dm_span:
    LDA TEMP_LO
    SEC
    SBC EXP_DX
    TAX
    LDY #0
    LDA EXP_CUR_Y
    JSR HPOSN
    LDA TEMP_LO
    CLC
    ADC EXP_DX
    LDX #0
    LDY EXP_CUR_Y
    JMP HGLINE

; --- Girouette visuelle de vent en haut au centre (X=140, Y=12) ---
DrawWindVane:
    ; Efface le cadre [120..160, Y=9..15] en noir
    LDX #0
    JSR HCOLOR
    LDA #9
    STA EXP_CUR_Y
_dwv_clr:
    LDX #120
    LDY #0
    LDA EXP_CUR_Y
    JSR HPOSN
    LDA #160
    LDX #0
    LDY EXP_CUR_Y
    JSR HGLINE
    INC EXP_CUR_Y
    LDA EXP_CUR_Y
    CMP #16
    BNE _dwv_clr
    
    ; Mât central blanc2 (X=140..141, Y=10..14, bit7=1 compatible orange)
    LDX #7
    JSR HCOLOR
    LDX #140
    LDY #0
    LDA #10
    JSR HPOSN
    LDA #140
    LDX #0
    LDY #14
    JSR HGLINE
    LDX #141
    LDY #0
    LDA #10
    JSR HPOSN
    LDA #141
    LDX #0
    LDY #14
    JSR HGLINE
    
    LDA WIND_VAL
    BNE +
    JMP _dwv_calm
+   BPL _dwv_right
    
    ; Vent vers la gauche : longueur = |WIND_VAL| * 3
    EOR #$FF
    CLC
    ADC #1
    STA TEMP
    ASL A
    CLC
    ADC TEMP            ; A = |WIND_VAL| * 3 (3..15)
    STA TEMP
    
    LDA #139
    SEC
    SBC TEMP
    STA TEMP_LO         ; Pointe gauche (124..136)
    
    LDX #5              ; Orange (bit7=1, vif)
    JSR HCOLOR
    ; Tige double (Y=11 et Y=12)
    LDX TEMP_LO
    LDY #0
    LDA #11
    JSR HPOSN
    LDA #139
    LDX #0
    LDY #11
    JSR HGLINE
    LDX TEMP_LO
    LDY #0
    LDA #12
    JSR HPOSN
    LDA #139
    LDX #0
    LDY #12
    JSR HGLINE
    
    ; Pointe de flèche gauche (2px de large pour blanc pur)
    LDX #7              ; Blanc2 (bit7=1)
    JSR HCOLOR
    LDA TEMP_LO
    CLC
    ADC #2
    STA TEMP_HI
    LDA #10
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    LDA #13
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    INC TEMP_HI
    LDA #10
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    LDA #13
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    RTS
    
_dwv_right:
    STA TEMP
    ASL A
    CLC
    ADC TEMP            ; A = WIND_VAL * 3 (3..15)
    CLC
    ADC #142
    STA TEMP_LO         ; Pointe droite (145..157)
    
    LDX #5              ; Orange
    JSR HCOLOR
    LDX #142
    LDY #0
    LDA #11
    JSR HPOSN
    LDA TEMP_LO
    LDX #0
    LDY #11
    JSR HGLINE
    LDX #142
    LDY #0
    LDA #12
    JSR HPOSN
    LDA TEMP_LO
    LDX #0
    LDY #12
    JSR HGLINE
    
    ; Pointe de flèche droite (2px)
    LDX #7              ; Blanc2
    JSR HCOLOR
    LDA TEMP_LO
    SEC
    SBC #2
    STA TEMP_HI
    LDA #10
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    LDA #13
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    DEC TEMP_HI
    LDA #10
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    LDA #13
    LDX TEMP_HI
    LDY #0
    JSR HPLOT
    RTS

_dwv_calm:
    ; Petit point vert/blanc au centre si vent nul
    LDX #3
    JSR HCOLOR
    LDA #12
    LDX #139
    LDY #0
    JSR HPLOT
    LDA #12
    LDX #141
    LDY #0
    JSR HPLOT
    RTS

; --- Dessin des étoiles dans le ciel (sans dépassement, blanc pur 2px/croix) ---
DrawStars:
    ; Fixe la couleur HGR en blanc (3)
    LDX #3
    JSR HCOLOR
    
    ; Initialise l'état LFSR interne pour le tirage des étoiles à partir de STAR_SEED
    LDA STAR_SEED
    STA TEMP_LO
    LDA STAR_SEED+1
    STA TEMP_HI
    ORA TEMP_LO
    BNE +
    LDA #$A5
    STA TEMP_LO
    LDA #$5A
    STA TEMP_HI
+
    
    LDX #24             ; Dessine 24 étoiles
_star_loop:
    STX TEMP_VAL
    
    ; Génère coordonnée X aléatoire (1..277) — marge pour étoiles 2px
    JSR _next_rand
    LDA TEMP_LO
    STA STAR_X_LO
    JSR _next_rand
    LDA TEMP_LO
    AND #1
    STA STAR_X_HI
    
    ; Vérification stricte des limites X (0..277)
    LDA STAR_X_HI
    BEQ _star_x_min
    LDA STAR_X_LO
    CMP #22
    BCC _star_x_ok
    
    ; CORRIGÉ : Si X >= 278, on passe STAR_X_HI à 0 (donc X dans 22..255)
    LDA #0
    STA STAR_X_HI
    JMP _star_x_ok
    
_star_x_min:
    LDA STAR_X_LO
    BNE _star_x_ok
    LDA #2
    STA STAR_X_LO
_star_x_ok:
    
    ; Génère coordonnée Y aléatoire (8..65) dans le ciel
    JSR _next_rand
    LDA TEMP_LO
    AND #63
    CLC
    ADC #8
    STA STAR_Y_VAL
    
    ; Évite la zone de la girouette (X in 118..162, Y <= 18)
    LDA STAR_X_HI
    BNE _check_moon_zone
    LDA STAR_X_LO
    CMP #118
    BCC _check_moon_zone
    CMP #163
    BCS _check_moon_zone
    LDA STAR_Y_VAL
    CMP #19
    BCC _skip_star
    
_check_moon_zone:
    ; Évite la zone de la lune (X in 228..250, Y <= 32)
    LDA STAR_X_HI
    BNE _check_star_terrain
    LDA STAR_X_LO
    CMP #228
    BCC _check_star_terrain
    CMP #251
    BCS _check_star_terrain
    LDA STAR_Y_VAL
    CMP #33
    BCC _skip_star
    
_check_star_terrain:
    ; Vérifie que l'étoile (et son voisin Y+1) est bien au-dessus du terrain
    LDX STAR_X_LO
    LDY STAR_X_HI
    JSR GetHeight
    SEC
    SBC #2
    CMP STAR_Y_VAL
    BCC _skip_star
    
    ; Affiche l'étoile : 2 pixels horizontaux adjacents = BLANC PUR Apple II !
    LDA STAR_Y_VAL
    LDX STAR_X_LO
    LDY STAR_X_HI
    JSR HPLOT
    
    ; Pixel X+1 (16 bits)
    LDA STAR_X_LO
    CLC
    ADC #1
    TAX
    LDA STAR_X_HI
    ADC #0
    TAY
    LDA STAR_Y_VAL
    JSR HPLOT
    
    ; Les 6 premières étoiles sont des étoiles brillantes en croix (+)
    LDA TEMP_VAL
    CMP #7
    BCS _skip_star
    
    LDA STAR_Y_VAL
    SEC
    SBC #1
    LDX STAR_X_LO
    LDY STAR_X_HI
    JSR HPLOT
    
    LDA STAR_Y_VAL
    CLC
    ADC #1
    LDX STAR_X_LO
    LDY STAR_X_HI
    JSR HPLOT
    
_skip_star:
    LDX TEMP_VAL
    DEX
    BEQ +
    JMP _star_loop
+   RTS

_next_rand:
    ; LFSR simple pour le bruit blanc
    LDA TEMP_LO
    LSR
    STA TEMP_LO
    LDA TEMP_HI
    ROR
    STA TEMP_HI
    BCC +
    LDA TEMP_LO
    EOR #$95
    STA TEMP_LO
+   RTS

; --- Dessin des plateformes renforcées ---
DrawPlatforms:
    ; Plateforme Player 1 (Blanc1=3, piliers Violet=2)
    LDA CANON_X
    STA CUR_X_LO
    LDA #0
    STA CUR_X_HI
    LDA CANON_Y
    STA CUR_Y
    LDA #3
    STA TEMP_SIGN
    LDA #2
    STA TEMP_SUB
    JSR DrawOnePlatform

    ; Plateforme Player 2 / CPU (Blanc2=7, piliers Bleu=6)
    LDA CIBLE_X
    STA CUR_X_LO
    LDA CIBLE_X+1
    STA CUR_X_HI
    LDA CIBLE_Y
    STA CUR_Y
    LDA #7
    STA TEMP_SIGN
    LDA #6
    STA TEMP_SUB

; Dessine une plateforme à (CUR_X_LO/HI, CUR_Y), couleur tablier TEMP_SIGN, piliers TEMP_SUB
DrawOnePlatform:
    LDX TEMP_SIGN
    JSR HCOLOR
    
    ; Tablier supérieur (Y+1, ±10) et inférieur (Y+2, ±9)
    LDA #10
    STA TEMP_AMP
    LDA CUR_Y
    CLC
    ADC #1
    STA TEMP_Y
    JSR _dop_hbar
    
    LDA #9
    STA TEMP_AMP
    INC TEMP_Y
    JSR _dop_hbar
    
    ; Piliers gauche (-8) et droit (+8) de Y+3 à Y+5
    LDX TEMP_SUB
    JSR HCOLOR
    INC TEMP_Y          ; Y+3
    LDA TEMP_Y
    CLC
    ADC #2
    CMP #160
    BCC +
    LDA #159
+   STA TEMP_HI         ; Y fin pilier
    
    SEC
    LDA CUR_X_LO
    SBC #8
    STA EXP_X1_LO
    LDA CUR_X_HI
    SBC #0
    STA EXP_X1_HI
    JSR _dop_pillar
    
    CLC
    LDA CUR_X_LO
    ADC #8
    STA EXP_X1_LO
    LDA CUR_X_HI
    ADC #0
    STA EXP_X1_HI
_dop_pillar:
    LDA TEMP_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPOSN
    LDA EXP_X1_LO
    LDX EXP_X1_HI
    LDY TEMP_HI
    JMP HGLINE

_dop_hbar:
    SEC
    LDA CUR_X_LO
    SBC TEMP_AMP
    TAX
    LDA CUR_X_HI
    SBC #0
    TAY
    LDA TEMP_Y
    JSR HPOSN
    CLC
    LDA CUR_X_LO
    ADC TEMP_AMP
    PHA
    LDA CUR_X_HI
    ADC #0
    TAX
    LDY TEMP_Y
    PLA
    JMP HGLINE


; --- Dessin du Tank du Joueur ---
DrawPlayerTank:
    LDX CANON_X
    LDY #0
    JSR GetHeight
    STA CANON_Y         ; Sauvegarde le Y de base
    STA CUR_Y
    
    LDA CANON_X
    STA CUR_X_LO
    LDA #0
    STA CUR_X_HI
    STA TANK_IS_P2
    
    JSR DrawTankBody
    RTS

; --- Dessin du Tank de l'Ordi ---
DrawCPUTank:
    LDA CIBLE_X
    LDY CIBLE_X+1
    TAX
    JSR GetHeight
    STA CIBLE_Y         ; Sauvegarde le Y de base
    STA CUR_Y
    
    LDA CIBLE_X
    STA CUR_X_LO
    LDA CIBLE_X+1
    STA CUR_X_HI
    LDA #1
    STA TANK_IS_P2
    
    JSR DrawTankBody
    RTS

; --- Routines de dessin dynamique des canons (barrels) ---
DrawPlayerBarrel:
    ; Input: X = Couleur (0 pour effacer, 3 pour dessiner)
    JSR HCOLOR
    
    ; delta Y = (12 * SIN(ANGLE)) / 256
    LDX ANGLE
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_LO         ; delta Y
    
    ; delta X = (12 * COS(ANGLE)) / 256
    LDA #90
    SEC
    SBC ANGLE
    TAX
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_HI         ; delta X
    
    ; --- Ligne 1 (Milieu) ---
    LDA CANON_Y
    SEC
    SBC #9
    PHA
    LDX CANON_X
    LDY #0
    PLA
    JSR HPOSN
    
    LDA CANON_X
    CLC
    ADC TEMP_HI
    PHA
    LDA CANON_Y
    SEC
    SBC #9
    SBC TEMP_LO
    TAY                 ; Dest Y
    PLA                 ; Dest X low
    LDX #0              ; Dest X high
    JSR HGLINE
    
    ; --- Ligne 2 (Décalage Y-1) ---
    LDA CANON_Y
    SEC
    SBC #10
    PHA
    LDX CANON_X
    LDY #0
    PLA
    JSR HPOSN
    
    LDA CANON_X
    CLC
    ADC TEMP_HI
    PHA
    LDA CANON_Y
    SEC
    SBC #10
    SBC TEMP_LO
    TAY                 ; Dest Y
    PLA                 ; Dest X low
    LDX #0              ; Dest X high
    JSR HGLINE
    
    ; --- Ligne 3 (Décalage X-1) ---
    LDA CANON_Y
    SEC
    SBC #9
    PHA
    LDA CANON_X
    SEC
    SBC #1
    TAX
    LDY #0
    PLA
    JSR HPOSN
    
    LDA CANON_X
    SEC
    SBC #1
    CLC
    ADC TEMP_HI
    PHA
    LDA CANON_Y
    SEC
    SBC #9
    SBC TEMP_LO
    TAY                 ; Dest Y
    PLA                 ; Dest X low
    LDX #0              ; Dest X high
    JSR HGLINE
    
    ; Redessine le dôme pour effacer d'éventuels trous
    LDA CANON_Y
    STA CUR_Y
    LDA CANON_X
    STA CUR_X_LO
    LDA #0
    STA CUR_X_HI
    STA TANK_IS_P2
    JSR DrawTurretDome
    RTS

DrawCPUBarrel:
    ; Input: X = Couleur (0 pour effacer, 5 pour dessiner)
    JSR HCOLOR
    
    ; delta Y = (12 * SIN(CPU_ANGLE)) / 256
    LDX CPU_ANGLE
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_LO         ; delta Y
    
    ; delta X = (12 * COS(CPU_ANGLE)) / 256
    LDA #90
    SEC
    SBC CPU_ANGLE
    TAX
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_HI         ; delta X
    
    ; --- Ligne 1 (Milieu) ---
    LDA CIBLE_Y
    SEC
    SBC #9
    PHA
    LDX CIBLE_X
    LDY CIBLE_X+1
    PLA
    JSR HPOSN
    
    LDA CIBLE_X
    SEC
    SBC TEMP_HI
    PHA
    LDA CIBLE_X+1
    SBC #0
    TAX                 ; Dest X high
    LDA CIBLE_Y
    SEC
    SBC #9
    SBC TEMP_LO
    TAY                 ; Dest Y
    PLA                 ; Dest X low
    JSR HGLINE
    
    ; --- Ligne 2 (Décalage Y-1) ---
    LDA CIBLE_Y
    SEC
    SBC #10
    PHA
    LDX CIBLE_X
    LDY CIBLE_X+1
    PLA
    JSR HPOSN
    
    LDA CIBLE_X
    SEC
    SBC TEMP_HI
    PHA
    LDA CIBLE_X+1
    SBC #0
    TAX                 ; Dest X high
    LDA CIBLE_Y
    SEC
    SBC #10
    SBC TEMP_LO
    TAY                 ; Dest Y
    PLA                 ; Dest X low
    JSR HGLINE
    
    ; --- Ligne 3 (Décalage X+1, calcul 16-bits exact !) ---
    LDA CIBLE_X
    CLC
    ADC #1
    STA EXP_X1_LO
    LDA CIBLE_X+1
    ADC #0
    STA EXP_X1_HI       ; EXP_X1 = CIBLE_X + 1 (16 bits)
    
    LDA CIBLE_Y
    SEC
    SBC #9
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPOSN
    
    LDA EXP_X1_LO
    SEC
    SBC TEMP_HI
    PHA
    LDA EXP_X1_HI
    SBC #0
    TAX                 ; Dest X high exact
    LDA CIBLE_Y
    SEC
    SBC #9
    SBC TEMP_LO
    TAY                 ; Dest Y
    PLA                 ; Dest X low
    JSR HGLINE
    
    ; Redessine le dôme pour effacer d'éventuels trous
    LDA CIBLE_Y
    STA CUR_Y
    LDA CIBLE_X
    STA CUR_X_LO
    LDA CIBLE_X+1
    STA CUR_X_HI
    LDA #1
    STA TANK_IS_P2
    JSR DrawTurretDome
    RTS

MultBy12Div256:
    STA MULT1
    LDA #12
    STA MULT2
    JSR Multiply8_8
    LDA NUM+1           ; High byte of product
    RTS

; =============================================================================
; INTERACTIVITÉ ET SAISIE CLAVIER (UNIFIÉE J1 / J2)
; =============================================================================
GetInput:
    JSR UpdateTextHUD
    
WaitKey:
    INC RANDOM_SEED
    BNE +
    INC RANDOM_SEED+1
+   LDA $C000
    BPL WaitKey
    
    PHA
    BIT $C010
    PLA
    AND #$7F
    
    LDX #0
_wk_scan:
    LDY KEY_TAB,X
    BEQ WaitKey
    CMP KEY_TAB,X
    BEQ _wk_found
    INX
    INX
    JMP _wk_scan
    
_wk_found:
    LDA KEY_TAB+1,X
    BEQ DecAngle
    CMP #1
    BEQ IncAngle
    CMP #2
    BNE +
    JMP IncPower
+   CMP #3
    BNE +
    JMP DecPower
+   CMP #4
    BNE +
    RTS                 ; FireKey
+   JMP QuitGame

DecAngle:
    LDX IS_CPU_TURN
    BNE _dec_ang_p2
    LDA ANGLE
    BEQ GiLoop
    LDX #0
    JSR DrawPlayerBarrel
    DEC ANGLE
    LDX #3
    JSR DrawPlayerBarrel
    JMP AngTick
_dec_ang_p2:
    LDA CPU_ANGLE
    BEQ GiLoop
    LDX #0
    JSR DrawCPUBarrel
    DEC CPU_ANGLE
    LDX #5
    JSR DrawCPUBarrel
AngTick:
    JSR PlayAngleTick
GiLoop:
    JMP GetInput

IncAngle:
    LDX IS_CPU_TURN
    BNE _inc_ang_p2
    LDA ANGLE
    CMP #90
    BCS GiLoop
    LDX #0
    JSR DrawPlayerBarrel
    INC ANGLE
    LDX #3
    JSR DrawPlayerBarrel
    JMP AngTick
_inc_ang_p2:
    LDA CPU_ANGLE
    CMP #90
    BCS GiLoop
    LDX #0
    JSR DrawCPUBarrel
    INC CPU_ANGLE
    LDX #5
    JSR DrawCPUBarrel
    JMP AngTick

DecPower:
    LDX IS_CPU_TURN
    BNE _dec_pow_p2
    LDA POWER
    BEQ GiLoop
    DEC POWER
    JMP PowTick
_dec_pow_p2:
    LDA CPU_POWER
    BEQ GiLoop
    DEC CPU_POWER
PowTick:
    JSR PlayPowerTick
    JMP GetInput

IncPower:
    LDX IS_CPU_TURN
    BNE _inc_pow_p2
    LDA POWER
    CMP #200
    BCS GiLoop
    INC POWER
    JMP PowTick
_inc_pow_p2:
    LDA CPU_POWER
    CMP #200
    BCS GiLoop
    INC CPU_POWER
    JMP PowTick

KEY_TAB:
    .byte $08, 0, $4A, 0, $6A, 0, $3C, 0, $2C, 0
    .byte $15, 1, $4B, 1, $6B, 1, $3E, 1, $2E, 1
    .byte $0B, 2, $41, 2, $61, 2, $55, 2, $75, 2, $2B, 2
    .byte $0A, 3, $5A, 3, $7A, 3, $44, 3, $64, 3, $2D, 3
    .byte $20, 4, $0D, 4
    .byte $51, 5, $71, 5, 0

QuitGame:
    JSR TEXT_ROM
    JSR RestoreTextWindow
    JSR $FC58
    JMP $E003

; --- Mise à jour du HUD ---
UpdateText:
UpdateTextP2:
    JSR UpdateTextHUD
    RTS

UpdateTextHUD:
    JSR DrawPlayerStats
    JSR DrawRoundAndWind
    JSR DrawActiveControls
    JSR DrawHelpAndCopyright
    RTS

DrawPlayerStats:
    LDA #20
    LDX #0
    JSR SetCursor
    
    LDA #<MSG_J1_STAT
    LDY #>MSG_J1_STAT
    JSR PrintStrXY
    
    JSR PrintScore
    
    LDA #<MSG_LPAREN
    LDY #>MSG_LPAREN
    JSR PrintStrXY
    
    LDA HIT_COUNT
    ORA #$B0
    JSR COUT
    
    LDA #<MSG_OF5_STAT
    LDY #>MSG_OF5_STAT
    JSR PrintStrXY
    
    LDA GAME_MODE
    BNE _stat_p2
    LDA #<MSG_ORDI_STAT
    LDY #>MSG_ORDI_STAT
    JMP _stat_done
_stat_p2:
    LDA #<MSG_J2_STAT
    LDY #>MSG_J2_STAT
_stat_done:
    JSR PrintStrXY
    JSR PrintScoreP2
    
    LDA #<MSG_LPAREN
    LDY #>MSG_LPAREN
    JSR PrintStrXY
    
    LDA P2_HIT_COUNT
    ORA #$B0
    JSR COUT
    
    LDA #<MSG_RPAREN_STAT
    LDY #>MSG_RPAREN_STAT
    JSR PrintStrXY
    JMP $FC9C           ; CLEOL

DrawRoundAndWind:
    LDA #21
    LDX #0
    JSR SetCursor
    
    LDA #<MSG_MANCHE
    LDY #>MSG_MANCHE
    JSR PrintStrXY
    
    LDA ROUND_NUM
    ORA #$B0
    JSR COUT
    
    LDA #<MSG_OF5_SIMPLE
    LDY #>MSG_OF5_SIMPLE
    JSR PrintStrXY
    
    LDA #<MSG_WIND_LABEL
    LDY #>MSG_WIND_LABEL
    JSR PrintStrXY
    
    LDA WIND_VAL
    BEQ _wind_nil
    BPL _wind_right
    
    LDA WIND_VAL
    EOR #$FF
    CLC
    ADC #1
    TAX
-   PHA
    LDA #$BC            ; '<'
    JSR COUT
    PLA
    DEX
    BNE -
    JMP _wind_done
    
_wind_right:
    TAX
-   PHA
    LDA #$BE            ; '>'
    JSR COUT
    PLA
    DEX
    BNE -
    JMP _wind_done
    
_wind_nil:
    LDA #<MSG_WIND_NIL
    LDY #>MSG_WIND_NIL
    JSR PrintStrXY
    
_wind_done:
    JMP $FC9C           ; CLEOL

DrawActiveControls:
    LDA #22
    LDX #0
    JSR SetCursor
    
    LDA IS_CPU_TURN
    BNE _p2_controls
    
    LDA #<MSG_P1_TURN
    LDY #>MSG_P1_TURN
    JSR PrintStrXY
    
    LDA ANGLE
    JSR Print2Digits
    
    LDA #<MSG_P_PUISS
    LDY #>MSG_P_PUISS
    JSR PrintStrXY
    
    LDA POWER
    JSR Print3Digits
    JMP $FC9C
    
_p2_controls:
    LDA GAME_MODE
    BNE _p2_real_controls
    LDA #<MSG_CPU_TURN
    LDY #>MSG_CPU_TURN
    JMP _p2_ctrl_print
_p2_real_controls:
    LDA #<MSG_P2_TURN
    LDY #>MSG_P2_TURN
_p2_ctrl_print:
    JSR PrintStrXY
    
    LDA CPU_ANGLE
    JSR Print2Digits
    
    LDA #<MSG_P_PUISS
    LDY #>MSG_P_PUISS
    JSR PrintStrXY
    
    LDA CPU_POWER
    JSR Print3Digits
    JMP $FC9C

DrawHelpAndCopyright:
    LDA #23
    LDX #0
    JSR SetCursor
    
    LDA IS_CPU_TURN
    BEQ +
    LDA GAME_MODE
    BNE +
    
    LDX #26
-   LDA #$A0
    JSR COUT
    DEX
    BNE -
    JMP _print_copyright
    
+   LDA #<MSG_HELP_LINE
    LDY #>MSG_HELP_LINE
    JSR PrintStrXY
    
_print_copyright:
    LDA #<MSG_COPYRIGHT
    LDY #>MSG_COPYRIGHT
    JMP PrintStrXY

; =============================================================================
; DEUXIÈME JOUEUR (PVP) ET TRAJECTOIRES
; =============================================================================
P2Round:
    JSR GetInput        ; Saisie unifiée de l'angle et de la force pour J2
    INC P2_SHOT_COUNT
    JSR CalcVelocities  ; Calcule V_X et V_Y à partir de CPU_ANGLE/CPU_POWER
    JSR FireProjectile
    BCC +
    LDA SELF_HIT
    BNE P2SelfHit
    JMP HitPlayer       ; Carry set = J2 a touché J1 !
+
    ; J2 a raté
    JSR ClearStatusLine
    LDA RESULT
    BEQ MsgP2Missed
    
    ; Hors limites
    LDA #<MSG_OUT
    STA $06
    LDA #>MSG_OUT
    STA $07
    JMP PrintP2Result
    
MsgP2Missed:
    LDA #<MSG_P2_MISS
    STA $06
    LDA #>MSG_P2_MISS
    STA $07
    
PrintP2Result:
    JSR PrintString
    JSR Delay2Seconds
    JSR UpdateWindTurn
    LDA #0
    STA IS_CPU_TURN     ; Retour à J1
    JMP RoundLoop

P2SelfHit:
    JSR ClearStatusLine
    JSR ExplodeEnemyTank
    LDA #<MSG_P2_SELF_HIT
    STA $06
    LDA #>MSG_P2_SELF_HIT
    STA $07
    JSR PrintString
    JSR Delay2Seconds
    JSR UpdateWindTurn
    LDA #0
    STA IS_CPU_TURN     ; Retour à J1
    JMP RoundLoop

; La saisie clavier de J2 réutilise GetInput (unifiée ci-dessus)

GetTerrainColor:
    STA TEMP_Y_COL      ; Save Y coordinate
    STY TEMP_HI         ; Save X_high
    STX TEMP_LO         ; Save X_low
    
    ; 1. Check if Y is on P1 platform
    LDA TEMP_HI
    BNE _not_p1_plat    ; P1 platform is at X < 256, so X_high must be 0
    
    LDA TEMP_LO
    SEC
    SBC CANON_X
    CLC
    ADC #10
    CMP #21             ; 0..20 means |X - CANON_X| <= 10
    BCS _not_p1_plat
    
    LDA TEMP_Y_COL
    SEC
    SBC CANON_Y
    CMP #1
    BEQ _is_plat_p1
    CMP #2
    BEQ _is_plat_p1
    
_not_p1_plat:
    ; 2. Check if Y is on P2 platform
    SEC
    LDA CIBLE_X
    SBC #10
    STA TEMP_X_DIFF     ; START_X low
    LDA CIBLE_X+1
    SBC #0
    STA TEMP            ; START_X high
    
    SEC
    LDA TEMP_LO
    SBC TEMP_X_DIFF     ; Diff low
    STA TEMP_X_DIFF
    LDA TEMP_HI
    SBC TEMP            ; Diff high
    BNE _not_p2_plat
    
    LDA TEMP_X_DIFF
    CMP #21             ; 0..20
    BCS _not_p2_plat
    
    LDA TEMP_Y_COL
    SEC
    SBC CIBLE_Y
    CMP #1
    BEQ _is_plat_p2
    CMP #2
    BEQ _is_plat_p2
    
    JMP _check_mountain
    
_is_plat_p1:
    LDX #3              ; White1 platform color
    RTS

_is_plat_p2:
    LDX #7              ; White2 platform color
    RTS
    
_not_p2_plat:
_check_mountain:
    LDX TEMP_LO
    LDY TEMP_HI
    JSR GetHeight       ; A = Height of terrain
    STA TEMP            ; Save height
    
    LDA TEMP_Y_COL
    CMP TEMP            ; Compare with terrain height
    BCC _is_sky         ; If Y < GetHeight, it's sky
    
    ; Vérifie si la colonne est marquée cratère
    LDX TEMP_LO
    LDY TEMP_HI
    JSR GetCraterMask
    BNE _is_rock_strata
    
    ; Sommet enneigé si SY < 62
    LDA TEMP
    CMP #62
    BCS _check_normal_grass
    
    LDA TEMP_Y_COL
    SEC
    SBC TEMP
    CMP #2
    BCC _is_snow
    CMP #5
    BCC _is_grass
    JMP _is_rock_strata
    
_check_normal_grass:
    LDA TEMP_Y_COL
    SEC
    SBC TEMP            ; A = Y - GetHeight
    CMP #4
    BCC _is_grass
    
_is_rock_strata:
    ; Strate géologique ((X >> 2) + Y) & 15 == 0 -> Noir (0)
    LDA TEMP_HI
    LSR A
    LDA TEMP_LO
    ROR A
    LSR A
    CLC
    ADC TEMP_Y_COL
    AND #15
    BEQ _is_sky
    
    LDX #2              ; Violet (Rock)
    RTS

_is_snow:
    LDX #3              ; White (Snow)
    RTS
    
_is_grass:
    LDX #1              ; Green (Grass)
    RTS
    
_is_sky:
    LDX #0              ; Black (Sky)
    RTS

EraseP1Buf1:
    LDA P1_BUF1_LEN
    BEQ _erase_done_p1
    
    LDX #0
_erase_loop_p1:
    STX TEMP_VAL
    
    LDA P1_BUF1_X_LO,X
    STA TEMP_LO
    LDA P1_BUF1_X_HI,X
    STA TEMP_HI
    LDA P1_BUF1_Y,X
    STA TEMP_Y
    
    LDX TEMP_LO
    LDY TEMP_HI
    LDA TEMP_Y
    JSR GetTerrainColor
    JSR HCOLOR
    
    LDA TEMP_Y
    LDX TEMP_LO
    LDY TEMP_HI
    JSR HPLOT
    
    LDX TEMP_VAL
    INX
    CPX P1_BUF1_LEN
    BNE _erase_loop_p1
_erase_done_p1:
    RTS

EraseP2Buf1:
    LDA P2_BUF1_LEN
    BEQ _erase_done_p2
    
    LDX #0
_erase_loop_p2:
    STX TEMP_VAL
    
    LDA P2_BUF1_X_LO,X
    STA TEMP_LO
    LDA P2_BUF1_X_HI,X
    STA TEMP_HI
    LDA P2_BUF1_Y,X
    STA TEMP_Y
    
    LDX TEMP_LO
    LDY TEMP_HI
    LDA TEMP_Y
    JSR GetTerrainColor
    JSR HCOLOR
    
    LDA TEMP_Y
    LDX TEMP_LO
    LDY TEMP_HI
    JSR HPLOT
    
    LDX TEMP_VAL
    INX
    CPX P2_BUF1_LEN
    BNE _erase_loop_p2
_erase_done_p2:
    RTS

RedrawActiveTrajectories:
    ; 1. Redraw P1_BUF1 (Violet = 2)
    LDA P1_BUF1_LEN
    BEQ _p2_buf1
    LDX #2              ; Violet
    JSR HCOLOR
    LDX #0
_redraw_p1_buf1:
    STX TEMP_VAL
    LDA P1_BUF1_X_LO,X
    STA TEMP_LO
    LDA P1_BUF1_X_HI,X
    TAY
    LDA P1_BUF1_Y,X
    LDX TEMP_LO
    JSR HPLOT
    LDX TEMP_VAL
    INX
    CPX P1_BUF1_LEN
    BNE _redraw_p1_buf1

_p2_buf1:
    ; 2. Redraw P2_BUF1 (Orange = 5)
    LDA P2_BUF1_LEN
    BEQ _redraw_done
    LDX #5              ; Orange
    JSR HCOLOR
    LDX #0
_redraw_p2_buf1:
    STX TEMP_VAL
    LDA P2_BUF1_X_LO,X
    STA TEMP_LO
    LDA P2_BUF1_X_HI,X
    TAY
    LDA P2_BUF1_Y,X
    LDX TEMP_LO
    JSR HPLOT
    LDX TEMP_VAL
    INX
    CPX P2_BUF1_LEN
    BNE _redraw_p2_buf1

_redraw_done:
    JSR DrawSkyDetails
    RTS

; =============================================================================
; INTELLIGENCE ARTIFICIELLE ET COMPORTEMENT DE L'ORDINATEUR
; =============================================================================
CPULogic:
    JSR UpdateTextHUD
    
    ; Animation fluide de rotation de la tourelle CPU vers CPU_ANGLE
    LDA CPU_ANGLE
    CMP CPU_PREV_ANGLE
    BEQ _cpu_aim_pause
    
    STA CPU_TARGET_ANGLE
    LDA CPU_PREV_ANGLE
    STA CPU_ANGLE
    
_cpu_aim_step:
    LDA CPU_ANGLE
    CMP CPU_TARGET_ANGLE
    BEQ _cpu_aim_done
    
    LDX #0
    JSR DrawCPUBarrel
    
    LDA CPU_ANGLE
    CMP CPU_TARGET_ANGLE
    BCS _cpu_aim_dec
    INC CPU_ANGLE
    JMP _cpu_aim_draw
_cpu_aim_dec:
    DEC CPU_ANGLE
_cpu_aim_draw:
    LDX #5
    JSR DrawCPUBarrel
    JSR PlayAngleTick
    
    ; Courte pause (~25ms) par degré
    LDY #$14
_cpu_aim_w1:
    LDX #$FF
_cpu_aim_w2:
    DEX
    BNE _cpu_aim_w2
    DEY
    BNE _cpu_aim_w1
    JMP _cpu_aim_step

_cpu_aim_done:
    LDA CPU_ANGLE
    STA CPU_PREV_ANGLE
    
_cpu_aim_pause:
    LDA #2
    STA TEMP
-   JSR DelaySub
    DEC TEMP
    BNE -
    RTS

AdjustCPUPower:
    LDA CPU_ANGLE
    STA CPU_PREV_ANGLE
    JSR NextRandom
    LDA RESULT
    BEQ _adjust_normal
    
    ; Tir hors limites !
    ; Le CPU tire vers la gauche (VX négatif).
    ; Si X_POS+2 est négatif (BMI), le tir est sorti par la gauche -> trop puissant / trop loin !
    LDA X_POS+2
    BPL _out_right
    
    ; Sorti par la gauche -> trop loin, réduire la puissance de 12 à 27
    LDA RANDOM_SEED
    AND #15
    CLC
    ADC #12
    STA TEMP
    LDA CPU_POWER
    SEC
    SBC TEMP
    BCS +
    LDA #20
+   STA CPU_POWER
    CMP #20
    BCS +
    LDA #20
    STA CPU_POWER
+   RTS

_out_right:
    ; Sorti par la droite (rabattu par le vent) -> trop court, augmenter la puissance
    LDA RANDOM_SEED+1
    AND #15
    CLC
    ADC #12
    ADC CPU_POWER
    STA CPU_POWER
    CMP #200
    BCC +
    LDA #200
    STA CPU_POWER
+   RTS

_adjust_normal:
    ; Si le tir a atterri à X >= 256
    LDA X_POS+2
    BNE TooShort
    
    LDA CPU_LAST_X
    CMP CANON_X
    BCC TooFar          ; Si CPU_LAST_X < CANON_X, trop loin (dépassé par la gauche)
    
TooShort:
    ; Tir trop court, on augmente la puissance de 6 à 13
    LDA RANDOM_SEED
    AND #7
    CLC
    ADC #6
    ADC CPU_POWER
    STA CPU_POWER
    CMP #196
    BCC _ts_done
    
    ; Si bloqué à puissance max devant une haute montagne, relever l'angle !
    LDA #200
    STA CPU_POWER
    LDA CPU_ANGLE
    CMP #72
    BCS _ts_done
    CLC
    ADC #5
    STA CPU_ANGLE
    LDA #180
    STA CPU_POWER
_ts_done:
    RTS

TooFar:
    ; Tir trop long, on diminue la puissance de 6 à 13
    LDA RANDOM_SEED+1
    AND #7
    CLC
    ADC #6
    STA TEMP
    
    LDA CPU_POWER
    SEC
    SBC TEMP
    BCS +
    LDA #20
+   STA CPU_POWER
    CMP #25
    BCS _tf_done
    LDA #20
    STA CPU_POWER
    LDA CPU_ANGLE
    CMP #25
    BCC _tf_done
    SEC
    SBC #4
    STA CPU_ANGLE
    LDA #35
    STA CPU_POWER
_tf_done:
    RTS

; =============================================================================
; CALCULS PHYSIQUES : V_X, V_Y ET GRAVITÉ
; =============================================================================
CalcVelocities:
    LDA IS_CPU_TURN
    BNE CalcCPU
    
    ; --- Calcul pour le joueur ---
    ; VX = (POWER / 30) * COS(ANGLE)
    ; VY = - (POWER / 30) * SIN(ANGLE)
    LDA #90
    SEC
    SBC ANGLE
    TAX
    LDA SIN_TAB,X
    STA MULT1
    LDA POWER
    STA MULT2
    JSR CalcVal
    
    LDA NUM_FRAC
    STA V_X
    LDA NUM_INT
    STA V_X+1
    LDA #0
    STA V_X+2
    
    LDX ANGLE
    LDA SIN_TAB,X
    STA MULT1
    LDA POWER
    STA MULT2
    JSR CalcVal
    JMP NegateVY
    
CalcCPU:
    ; --- Calcul pour l'ordinateur ---
    ; VX = - (CPU_POWER / 30) * COS(CPU_ANGLE) (vers la gauche !)
    LDA #90
    SEC
    SBC CPU_ANGLE
    TAX
    LDA SIN_TAB,X
    STA MULT1
    LDA CPU_POWER
    STA MULT2
    JSR CalcVal
    
    ; VX CPU négatif
    LDA NUM_FRAC
    EOR #$FF
    CLC
    ADC #1
    STA V_X
    LDA NUM_INT
    EOR #$FF
    ADC #0
    STA V_X+1
    LDA #0
    EOR #$FF
    ADC #0
    STA V_X+2
    
    LDX CPU_ANGLE
    LDA SIN_TAB,X
    STA MULT1
    LDA CPU_POWER
    STA MULT2
    JSR CalcVal

NegateVY:
    ; VY négatif (vers le haut)
    LDA NUM_FRAC
    EOR #$FF
    CLC
    ADC #1
    STA V_Y
    LDA NUM_INT
    EOR #$FF
    ADC #0
    STA V_Y+1
    LDA #0
    EOR #$FF
    ADC #0
    STA V_Y+2
    
    ; Gravité G = 0.04 (scaled * 256 = 10 ($0A))
    LDA #$0A
    STA GRAVITY
    LDA #0
    STA GRAVITY+1
    STA GRAVITY+2
    RTS

; Calcule MULT1 * MULT2 / 30 et sépare partie entière / fractionnaire
CalcVal:
    JSR Multiply8_8     ; NUM = MULT1 * MULT2
    JSR DivideBy30      ; NUM = NUM / 30
    LDA NUM
    STA NUM_FRAC        ; Partie fractionnaire
    LDA NUM+1
    STA NUM_INT         ; Partie entière
    RTS

; --- Multiplication 8.8 = 16 bits ---
Multiply8_8:
    LDA #0
    STA NUM
    STA NUM+1
    LDX #8
-   LSR MULT1
    BCC +
    CLC
    LDA NUM+1
    ADC MULT2
    STA NUM+1
+   ROR NUM+1
    ROR NUM
    DEX
    BNE -
    RTS

; --- Division 16 bits par 30 ---
DivideBy30:
    LDA #0
    STA REM
    LDX #16
-   ASL NUM
    ROL NUM+1
    LDA REM
    ROL
    CMP #30
    BCC +
    SBC #30
    INC NUM
+   STA REM
    DEX
    BNE -
    RTS

; =============================================================================
; SIMULATION DE LA TRAJECTOIRE
; =============================================================================
FireProjectile:
    LDA #0
    STA RESULT
    STA WAS_PLAYER_HIT
    STA WAS_CPU_HIT
    
    ; Compute TEMP_VX = V_X / 4 (signed 24-bit)
    LDA V_X
    STA TEMP_VX
    LDA V_X+1
    STA TEMP_VX+1
    LDA V_X+2
    STA TEMP_VX+2
    
    LDA TEMP_VX+2
    ASL A
    ROR TEMP_VX+2
    ROR TEMP_VX+1
    ROR TEMP_VX
    
    LDA TEMP_VX+2
    ASL A
    ROR TEMP_VX+2
    ROR TEMP_VX+1
    ROR TEMP_VX

    ; Compute TEMP_GRAV = GRAVITY / 4 (unsigned 24-bit)
    LDA GRAVITY
    STA TEMP_GRAV
    LDA GRAVITY+1
    STA TEMP_GRAV+1
    LDA GRAVITY+2
    STA TEMP_GRAV+2
    
    LSR TEMP_GRAV+2
    ROR TEMP_GRAV+1
    ROR TEMP_GRAV
    
    LSR TEMP_GRAV+2
    ROR TEMP_GRAV+1
    ROR TEMP_GRAV

    ; Compute TEMP_WIND = WIND_ACC / 4 (signed 24-bit)
    LDA WIND_ACC
    STA TEMP_WIND
    LDA WIND_ACC+1
    STA TEMP_WIND+1
    LDA WIND_ACC+2
    STA TEMP_WIND+2
    
    LDA TEMP_WIND+2
    ASL A
    ROR TEMP_WIND+2
    ROR TEMP_WIND+1
    ROR TEMP_WIND
    
    LDA TEMP_WIND+2
    ASL A
    ROR TEMP_WIND+2
    ROR TEMP_WIND+1
    ROR TEMP_WIND

    LDA IS_CPU_TURN
    BNE FireCPU
    
    ; --- Départ Joueur ---
    LDX ANGLE
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_LO         ; delta Y
    
    ; delta X = (12 * COS(ANGLE)) / 256
    LDA #90
    SEC
    SBC ANGLE
    TAX
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_HI         ; delta X
    
    LDA #0
    STA X_POS
    LDA CANON_X
    CLC
    ADC TEMP_HI
    STA X_POS+1
    LDA #0
    ADC #0
    STA X_POS+2
    
    LDA #0
    STA Y_POS
    LDA CANON_Y
    SEC
    SBC #9              ; Le canon part de YC - 9
    SBC TEMP_LO
    STA Y_POS+1
    LDA #0
    SBC #0
    STA Y_POS+2
    JMP StartSim
    
FireCPU:
    ; --- Départ CPU ---
    LDX CPU_ANGLE
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_LO         ; delta Y
    
    ; delta X = (12 * COS(CPU_ANGLE)) / 256
    LDA #90
    SEC
    SBC CPU_ANGLE
    TAX
    LDA SIN_TAB,X
    JSR MultBy12Div256
    STA TEMP_HI         ; delta X
    
    LDA #0
    STA X_POS
    LDA CIBLE_X
    SEC
    SBC TEMP_HI
    STA X_POS+1
    LDA CIBLE_X+1
    SBC #0
    STA X_POS+2
    
    LDA #0
    STA Y_POS
    LDA CIBLE_Y
    SEC
    SBC #9              ; Le canon part de YC - 9
    SBC TEMP_LO
    STA Y_POS+1
    LDA #0
    SBC #0
    STA Y_POS+2

StartSim:
    ; Sauvegarde position initiale du bout du canon pour flash de tir
    LDA X_POS+1
    STA MUZZLE_X_LO
    LDA X_POS+2
    STA MUZZLE_X_HI
    LDA Y_POS+1
    STA MUZZLE_Y
    
    LDA #0
    STA HAS_PREV_SHELL
    STA FRAME_CNT
    
    JSR AnimateMuzzleFlash
    
TrajectoryLoop:
    ; We do 4 sub-steps per frame
    LDA #4
    STA SUBSTEP_CNT

SubstepLoop:
    ; --- Test de sortie d'ecran (X) ---
    JSR CheckPosInBounds
    BCC +
    JSR EraseShellHead
    JMP OutOfBounds
+

    ; Compute TEMP_VY = V_Y / 4 (signed 24-bit)
    LDA V_Y
    STA TEMP_VY
    LDA V_Y+1
    STA TEMP_VY+1
    LDA V_Y+2
    STA TEMP_VY+2
    
    LDA TEMP_VY+2
    ASL A
    ROR TEMP_VY+2
    ROR TEMP_VY+1
    ROR TEMP_VY
    
    LDA TEMP_VY+2
    ASL A
    ROR TEMP_VY+2
    ROR TEMP_VY+1
    ROR TEMP_VY

    ; Euler Integration
    CLC
    LDA X_POS
    ADC TEMP_VX
    STA X_POS
    LDA X_POS+1
    ADC TEMP_VX+1
    STA X_POS+1
    LDA X_POS+2
    ADC TEMP_VX+2
    STA X_POS+2

    CLC
    LDA Y_POS
    ADC TEMP_VY
    STA Y_POS
    LDA Y_POS+1
    ADC TEMP_VY+1
    STA Y_POS+1
    LDA Y_POS+2
    ADC TEMP_VY+2
    STA Y_POS+2

    CLC
    LDA V_Y
    ADC TEMP_GRAV
    STA V_Y
    LDA V_Y+1
    ADC TEMP_GRAV+1
    STA V_Y+1
    LDA V_Y+2
    ADC TEMP_GRAV+2
    STA V_Y+2

    ; Applique le vent a V_X
    CLC
    LDA V_X
    ADC TEMP_WIND
    STA V_X
    LDA V_X+1
    ADC TEMP_WIND+1
    STA V_X+1
    LDA V_X+2
    ADC TEMP_WIND+2
    STA V_X+2

    ; --- Re-vérifie les limites après intégration avant collision/HPLOT ! ---
    JSR CheckPosInBounds
    BCC +
    JSR EraseShellHead
    JMP OutOfBounds
+

    ; --- Detection de collision Tank en plein vol ---
    JSR CheckTankCollisions
    BCC _no_col
    JSR EraseShellHead
    ; Un tank a ete touche !
    LDA IS_CPU_TURN
    BNE _cpu_turn_col
    ; Tour Joueur
    LDA WAS_CPU_HIT
    BNE _hit_confirmed
    ; Le joueur a touché son propre tank !
    LDA #1
    STA SELF_HIT
    SEC
    RTS
_cpu_turn_col:
    ; Tour CPU / J2
    LDA WAS_PLAYER_HIT
    BNE _hit_confirmed
    ; J2 / CPU a touché son propre tank !
    LDA #1
    STA SELF_HIT
    SEC
    RTS
_hit_confirmed:
    LDA #0
    STA SELF_HIT
    SEC
    RTS
_no_col:

    ; Si au-dessus de l'ecran, pas de collision sol
    LDA Y_POS+2
    BPL +
    JMP _next_substep
+

    ; Collision avec le terrain
    LDX X_POS+1
    LDY X_POS+2
    JSR GetHeight
    STA TEMP_Y
    
    LDA Y_POS+1
    CMP TEMP_Y
    BCC _next_substep
    JMP CollisionSol

_next_substep:
    DEC SUBSTEP_CNT
    BEQ _substeps_done
    JMP SubstepLoop

_substeps_done:
    ; Efface l'ancienne tête d'obus et dépose un point de traînée net
    JSR EraseShellHead
    
    ; Si Y < 0, on n'affiche pas l'obus (en cloche au-dessus de l'écran)
    LDA Y_POS+2
    BMI _skip_frame_plot
    
    ; Vérifie X <= 278 et Y <= 158 pour tête 2x2
    LDA X_POS+2
    BEQ _draw_head_ok
    LDA X_POS+1
    CMP #23
    BCS _skip_frame_plot
_draw_head_ok:
    LDA Y_POS+1
    CMP #159
    BCS _skip_frame_plot
    
    ; Sauvegarde et dessine la tête d'obus lumineuse 2x2
    LDA X_POS+1
    STA PREV_SHELL_X_LO
    LDA X_POS+2
    STA PREV_SHELL_X_HI
    LDA Y_POS+1
    STA PREV_SHELL_Y
    LDA #1
    STA HAS_PREV_SHELL
    
    JSR DrawShellHead

_skip_frame_plot:
    INC FRAME_CNT
    JSR ShellFlightDelay
    JMP TrajectoryLoop

; --- Vérifie si (X_POS, Y_POS) est dans [0..279] x (-inf..159] ---
; Retourne Carry Set si hors limites, Carry Clear si OK
CheckPosInBounds:
    LDA X_POS+2
    BMI _cpb_oob        ; X < 0
    CMP #2
    BCS _cpb_oob        ; X >= 512
    CMP #1
    BNE _cpb_check_y    ; X < 256
    LDA X_POS+1
    CMP #24
    BCS _cpb_oob        ; X >= 280
_cpb_check_y:
    LDA Y_POS+2
    BMI _cpb_ok         ; Y < 0 autorisé
    BNE _cpb_oob        ; Y >= 256
    LDA Y_POS+1
    CMP #160
    BCS _cpb_oob        ; Y >= 160
_cpb_ok:
    CLC
    RTS
_cpb_oob:
    SEC
    RTS

; --- Dessine la tête d'obus lumineuse 2x2 en blanc ---
DrawShellHead:
    LDA IS_CPU_TURN
    BNE +
    LDX #3              ; Blanc1 pour J1
    JMP _dsh_color
+   LDX #7              ; Blanc2 pour J2/CPU
_dsh_color:
    JSR HCOLOR
    
    ; (X, Y)
    LDA PREV_SHELL_Y
    LDX PREV_SHELL_X_LO
    LDY PREV_SHELL_X_HI
    JSR HPLOT
    
    ; (X+1, Y)
    LDA PREV_SHELL_X_LO
    CLC
    ADC #1
    TAX
    LDA PREV_SHELL_X_HI
    ADC #0
    TAY
    LDA PREV_SHELL_Y
    JSR HPLOT
    
    ; (X, Y+1)
    LDA PREV_SHELL_Y
    CLC
    ADC #1
    LDX PREV_SHELL_X_LO
    LDY PREV_SHELL_X_HI
    JSR HPLOT
    
    ; (X+1, Y+1)
    LDA PREV_SHELL_X_LO
    CLC
    ADC #1
    TAX
    LDA PREV_SHELL_X_HI
    ADC #0
    TAY
    LDA PREV_SHELL_Y
    CLC
    ADC #1
    JSR HPLOT
    RTS

; --- Efface la tête 2x2 précédente et laisse un point de traînée visible ---
EraseShellHead:
    LDA HAS_PREV_SHELL
    BNE +
    JMP _esh_done
+
    
    ; Restaure les 4 pixels (X,Y), (X+1,Y), (X,Y+1), (X+1,Y+1)
    LDA PREV_SHELL_X_LO
    STA EXP_X1_LO
    LDA PREV_SHELL_X_HI
    STA EXP_X1_HI
    LDA PREV_SHELL_Y
    STA EXP_CUR_Y
    JSR _esh_restore_px
    
    INC EXP_X1_LO
    BNE +
    INC EXP_X1_HI
+   JSR _esh_restore_px
    
    INC EXP_CUR_Y
    JSR _esh_restore_px
    
    LDA PREV_SHELL_X_LO
    STA EXP_X1_LO
    LDA PREV_SHELL_X_HI
    STA EXP_X1_HI
    JSR _esh_restore_px
    
    ; Dépose un point de traînée une trame sur deux (aligné sur la grille couleur HGR!)
    LDA FRAME_CNT
    AND #1
    BNE _esh_clear_flag
    
    LDA PREV_SHELL_X_LO
    STA EXP_X1_LO
    LDA PREV_SHELL_X_HI
    STA EXP_X1_HI
    
    LDA IS_CPU_TURN
    BNE _esh_trail_p2
    
    ; J1 : Violet (2) -> X pair pour visibilité 100% garantie
    LDA EXP_X1_LO
    AND #$FE
    STA EXP_X1_LO
    LDX #2
    JSR HCOLOR
    LDA PREV_SHELL_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPLOT
    
    LDX P1_BUF1_LEN
    CPX #255
    BCS _esh_clear_flag
    LDA EXP_X1_LO
    STA P1_BUF1_X_LO,X
    LDA EXP_X1_HI
    STA P1_BUF1_X_HI,X
    LDA PREV_SHELL_Y
    STA P1_BUF1_Y,X
    INC P1_BUF1_LEN
    JMP _esh_clear_flag
    
_esh_trail_p2:
    ; J2/CPU : Orange (5) -> X impair (<= 279) pour visibilité 100% garantie
    LDA EXP_X1_LO
    ORA #1
    STA EXP_X1_LO
    LDX #5
    JSR HCOLOR
    LDA PREV_SHELL_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPLOT
    
    LDX P2_BUF1_LEN
    CPX #255
    BCS _esh_clear_flag
    LDA EXP_X1_LO
    STA P2_BUF1_X_LO,X
    LDA EXP_X1_HI
    STA P2_BUF1_X_HI,X
    LDA PREV_SHELL_Y
    STA P2_BUF1_Y,X
    INC P2_BUF1_LEN

_esh_clear_flag:
    LDA #0
    STA HAS_PREV_SHELL
_esh_done:
    RTS

_esh_restore_px:
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    LDA EXP_CUR_Y
    JSR GetTerrainColor
    JSR HCOLOR
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    LDA EXP_CUR_Y
    JSR HPLOT
    RTS

; --- Flash lumineux et fumée de départ à la bouche du canon ---
AnimateMuzzleFlash:
    ; Vérifie que MUZZLE_X/Y est bien dans l'écran
    LDA MUZZLE_X_HI
    BMI _amf_sound_only
    CMP #1
    BCC +
    BNE _amf_sound_only
    LDA MUZZLE_X_LO
    CMP #22
    BCS _amf_sound_only
+   LDA MUZZLE_Y
    CMP #3
    BCC _amf_sound_only
    CMP #157
    BCS _amf_sound_only
    
    ; Éclair blanc en croix (+2px)
    LDX #3
    JSR HCOLOR
    JSR _amf_draw_cross
    
    ; Courte pause flash
    LDY #25
_amf_w1:
    LDX #$FF
_amf_w2:
    DEX
    BNE _amf_w2
    DEY
    BNE _amf_w1
    
    ; Flamme orange
    LDX #5
    JSR HCOLOR
    JSR _amf_draw_cross
    
_amf_sound_only:
    JSR PlayFireSound
    
    ; Efface le flash proprement et redessine le canon intact
    LDA MUZZLE_X_HI
    BMI _amf_done
    CMP #1
    BCC +
    BNE _amf_done
    LDA MUZZLE_X_LO
    CMP #22
    BCS _amf_done
+   LDA MUZZLE_Y
    CMP #3
    BCC _amf_done
    CMP #157
    BCS _amf_done
    
    LDX #0
    JSR HCOLOR
    JSR _amf_draw_cross
    JSR PlaceEntities
_amf_done:
    RTS

_amf_draw_cross:
    ; Centre et ±2px H/V autour de (MUZZLE_X, MUZZLE_Y)
    LDA MUZZLE_Y
    LDX MUZZLE_X_LO
    LDY MUZZLE_X_HI
    JSR HPLOT
    
    ; X - 2 .. X + 2
    SEC
    LDA MUZZLE_X_LO
    SBC #2
    STA EXP_X1_LO
    LDA MUZZLE_X_HI
    SBC #0
    STA EXP_X1_HI
    BPL +
    LDA #0
    STA EXP_X1_LO
    STA EXP_X1_HI
+   LDA MUZZLE_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPOSN
    
    CLC
    LDA MUZZLE_X_LO
    ADC #2
    PHA
    LDA MUZZLE_X_HI
    ADC #0
    TAX
    LDY MUZZLE_Y
    PLA
    JSR HGLINE
    
    ; Y - 2 .. Y + 2
    LDA MUZZLE_Y
    SEC
    SBC #2
    LDX MUZZLE_X_LO
    LDY MUZZLE_X_HI
    JSR HPOSN
    
    LDA MUZZLE_Y
    CLC
    ADC #2
    TAY
    LDA MUZZLE_X_LO
    LDX MUZZLE_X_HI
    JSR HGLINE
    RTS

HitFound:
    JSR EraseShellHead
    SEC
    RTS

CollisionSol:
    JSR EraseShellHead
    LDA TEMP_Y
    STA IMPACT_Y
    LDA IS_CPU_TURN
    BNE _collision_sol_cpu
    JMP Missed
_collision_sol_cpu:
    JMP MissedCPU

MissedCPU:
    LDA X_POS+1
    STA CPU_LAST_X
    STA IMPACT_X
    LDA X_POS+2
    STA IMPACT_X+1
    JSR AnimateGroundImpact
    
    LDA #0
    STA RESULT
    CLC
    RTS

Missed:
    LDA X_POS+1
    STA IMPACT_X
    LDA X_POS+2
    STA IMPACT_X+1
    JSR AnimateGroundImpact
    
    LDA #0
    STA RESULT
    CLC
    RTS

OutOfBounds:
    LDA #1
    STA RESULT
    CLC
    RTS

; =============================================================================
; FONCTIONS UTILITAIRES ET AFFICHAGE
; =============================================================================
VTAB:
    STA $25             ; Stocke la ligne verticale demandée (dans CV)
    JMP $FC22           ; Appelle la routine VTAB de la ROM pour calculer l'adresse base écran (BASL/BASH)

; Positionne le curseur texte (A = ligne CV, X = colonne CH)
SetCursor:
    STX $24
    JMP VTAB

; Affiche chaîne (A = lo, Y = hi)
PrintStrXY:
    STA $06
    STY $07

PrintString:
    LDY #0
-   LDA ($06),Y
    BEQ +
    ORA #$80
    JSR COUT
    INY
    BNE -
+   RTS

Print2Digits:
    STA TEMP_VAL
    LDX #0
-   CMP #10
    BCC +
    SBC #10
    INX
    BNE -
+   STA TEMP_VAL
    TXA
    ORA #$B0
    JSR COUT
    LDA TEMP_VAL
    ORA #$B0
    JSR COUT
    RTS

Print3Digits:
    STA TEMP_VAL
    LDX #0
-   CMP #100
    BCC +
    SBC #100
    INX
    BNE -
+   STA TEMP_VAL
    TXA
    ORA #$B0
    JSR COUT
    
    LDA TEMP_VAL
    LDX #0
-   CMP #10
    BCC +
    SBC #10
    INX
    BNE -
+   STA TEMP_VAL
    TXA
    ORA #$B0
    JSR COUT
    
    LDA TEMP_VAL
    ORA #$B0
    JSR COUT
    RTS

; --- Générateur pseudo-aléatoire 16-bits (Galois LFSR) ---
NextRandom:
    LDA RANDOM_SEED
    ORA RANDOM_SEED+1
    BNE +
    LDA #$A5
    STA RANDOM_SEED
    LDA #$5A
    STA RANDOM_SEED+1
+   LSR RANDOM_SEED+1
    ROR RANDOM_SEED
    BCC +
    LDA RANDOM_SEED+1
    EOR #$B4
    STA RANDOM_SEED+1
+   RTS

GenerateWind:
    ; Génère une valeur de vent aléatoire entre -5 et +5
    JSR NextRandom
    LDA RANDOM_SEED
    AND #15            ; 0 à 15
    SEC
    SBC #7             ; -7 à +8
    
    CMP #$FB           ; -5
    BPL _wind_ge_minus5
    LDA #$FB           ; -5
    JMP _wind_save
_wind_ge_minus5
    CMP #6
    BCC _wind_save
    LDA #5
_wind_save
    STA WIND_VAL
    
    ; Construit WIND_ACC (24-bit signé point-fixe)
    LDA WIND_VAL
    ASL A              ; WIND_VAL * 2 (entre -10 et +10)
    STA WIND_ACC
    LDX #0
    TAY
    BPL +
    LDX #$FF
+   STX WIND_ACC+1
    STX WIND_ACC+2
    RTS

UpdateWindTurn:
    ; Variation dynamique du vent : petite rafale entre chaque tir
    ; Tirage du delta : -2, -1, 0, +1, ou +2
    JSR NextRandom
    LDA RANDOM_SEED
    AND #7              ; 0 à 7
    SEC
    SBC #3              ; -3 à +4
    ; Borner delta à -2..+2
    CMP #$FE            ; Si < -2 (i.e. -3)
    BPL +
    LDA #$FE            ; -2
+   CMP #3              ; Si >= 3 (i.e. +3, +4)
    BMI +
    LDA #2              ; +2
+   ; Ajouter le delta au vent actuel
    CLC
    ADC WIND_VAL
    
    ; Borner le nouveau vent entre -5 et +5
    CMP #$FB            ; < -5 ?
    BPL _uwind_ge_m5
    LDA #$FB            ; -5
    JMP _uwind_save
_uwind_ge_m5:
    CMP #6
    BCC _uwind_save
    LDA #5
_uwind_save:
    STA WIND_VAL
    
    ; Reconstruire WIND_ACC (24-bit signé point-fixe)
    ASL A
    STA WIND_ACC
    LDX #0
    TAY
    BPL +
    LDX #$FF
+   STX WIND_ACC+1
    STX WIND_ACC+2
    RTS

PrintScore:
    LDA SCORE_LO
    LDY SCORE_HI
    JMP PrintScoreAny

PrintScoreP2:
    LDA P2_SCORE_LO
    LDY P2_SCORE_HI

PrintScoreAny:
    STA TEMP_NUM
    STY TEMP_NUM+1
    
    ; 1000s
    LDX #0
-   LDA TEMP_NUM
    SEC
    SBC #$E8
    TAY
    LDA TEMP_NUM+1
    SBC #$03
    BCC +
    STY TEMP_NUM
    STA TEMP_NUM+1
    INX
    BNE -
+   TXA
    ORA #$B0
    JSR COUT
    
    ; 100s
    LDX #0
-   LDA TEMP_NUM
    SEC
    SBC #$64
    TAY
    LDA TEMP_NUM+1
    SBC #$00
    BCC +
    STY TEMP_NUM
    STA TEMP_NUM+1
    INX
    BNE -
+   TXA
    ORA #$B0
    JSR COUT
    
    ; 10s
    LDX #0
-   LDA TEMP_NUM
    SEC
    SBC #$0A
    BCC +
    STA TEMP_NUM
    INX
    BNE -
+   TXA
    ORA #$B0
    JSR COUT
    
    ; 1s
    LDA TEMP_NUM
    ORA #$B0
    JSR COUT
    RTS

Delay2Seconds:
    LDA #3
    STA TEMP
-   JSR DelaySub
    DEC TEMP
    BNE -
    RTS

DelaySub:
    LDY #255
DelayL1:
    LDX #255
DelayL2:
    DEX
    BNE DelayL2
    DEY
    BNE DelayL1
    RTS

GetRandomTargetX:
    LDA RANDOM_SEED
-   SEC
    SBC #75
    BCS -
    ADC #75
    CLC
    ADC #185
    STA CIBLE_X
    LDA #0
    ADC #0
    STA CIBLE_X+1
    RTS

GetRandomCanonX:
    LDA RANDOM_SEED+1
-   SEC
    SBC #60
    BCS -
    ADC #60
    CLC
    ADC #20
    STA CANON_X
    RTS

; =============================================================================
; NOUVELLES ROUTINES DE JEU (COLISION TANK ET CREUSAGE)
; =============================================================================

CheckTankCollisions:
    ; Réinitialise les drapeaux d'impact
    LDA #0
    STA WAS_PLAYER_HIT
    STA WAS_CPU_HIT
    
    ; 1. Collision Tank Joueur
    LDA X_POS+2
    BNE CheckCPUTankCol
    
    LDA CANON_X
    SEC
    SBC #8
    STA TEMP_LO
    LDA X_POS+1
    CMP TEMP_LO
    BCC CheckCPUTankCol
    
    LDA CANON_X
    CLC
    ADC #8
    CMP X_POS+1
    BCC CheckCPUTankCol
    
    LDA Y_POS+2
    BNE CheckCPUTankCol
    
    LDA CANON_Y
    SEC
    SBC #9
    STA TEMP_LO
    LDA Y_POS+1
    CMP TEMP_LO
    BCC CheckCPUTankCol
    
    LDA CANON_Y
    CMP Y_POS+1
    BCC CheckCPUTankCol
    
    LDA #1
    STA WAS_PLAYER_HIT
    SEC
    RTS

CheckCPUTankCol:
    ; 2. Collision Tank CPU (16 bits)
    LDA CIBLE_X
    SEC
    SBC #8
    STA TEMP_LO
    LDA CIBLE_X+1
    SBC #0
    STA TEMP_HI
    
    LDA X_POS+1
    SEC
    SBC TEMP_LO
    STA TEMP_VAL
    LDA X_POS+2
    SBC TEMP_HI
    BNE _no_cpu_hit
    
    LDA TEMP_VAL
    CMP #17             ; Largeur du tank (17 pixels)
    BCS _no_cpu_hit
    
    LDA Y_POS+2
    BNE _no_cpu_hit
    
    LDA CIBLE_Y
    SEC
    SBC #9
    STA TEMP_LO
    LDA Y_POS+1
    CMP TEMP_LO
    BCC _no_cpu_hit
    
    LDA CIBLE_Y
    CMP Y_POS+1
    BCC _no_cpu_hit
    
    LDA #1
    STA WAS_CPU_HIT
    SEC
    RTS
_no_cpu_hit
    CLC
    RTS

PlayExplosionSound:
    ; Impact au sol : déflagration moyenne et fracas de terre à pitch descendant
    LDA #30
    STA SOUND_PITCH
    LDY #70
_pes_p1:
    LDA $C030
    JSR SoundRand
    AND #$1F
    CLC
    ADC SOUND_PITCH
    TAX
-   NOP
    NOP
    DEX
    BNE -
    INC SOUND_PITCH
    DEY
    BNE _pes_p1
    
    LDA #90
    STA SOUND_PITCH
    LDY #90
_pes_p2:
    LDA $C030
    JSR SoundRand
    AND #$3F
    CLC
    ADC SOUND_PITCH
    TAX
-   NOP
    NOP
    NOP
    DEX
    BNE -
    INC SOUND_PITCH
    DEY
    BNE _pes_p2
    RTS

; --- Impact au sol animé : flash, gerbe de feu, étincelles, cratère & fumée ---
AnimateGroundImpact:
    LDA IMPACT_X
    STA EXPLODE_X
    LDA IMPACT_X+1
    STA EXPLODE_X+1
    LDA IMPACT_Y
    SEC
    SBC #2
    JSR ClampY
    STA EXPLODE_Y
    
    ; Étape 1 : Flash blanc compact R=4 + impact sec
    LDA #0              ; R=4
    LDX #3
    JSR DrawFireCircle
    LDY #5
    JSR PlayNoiseSweep
    
    ; Étape 2 : Boule orange R=8 + coeur blanc R=4 + éclats de roche
    LDA #2              ; R=8
    LDX #5
    JSR DrawFireCircle
    LDA #0              ; R=4
    LDX #7              ; Blanc2 (bit7=1)
    JSR DrawFireCircle
    
    LDX #7
    JSR DrawGroundSparks
    LDY #6
    JSR PlayNoiseSweep
    
    ; Étape 3 : Effacement net, creusement cratère & restauration du relief voisin
    LDX #0
    JSR DrawGroundSparks
    LDA #2              ; R=8
    LDX #0
    JSR DrawFireCircle
    
    JSR DigCraterSilent
    JSR RestoreExplosionTerrain
    
    ; Étape 4 : Petite volute de fumée violette R=4
    LDA EXPLODE_Y
    SEC
    SBC #8
    JSR ClampY
    STA SMOKE_CY
    LDA EXPLODE_X
    STA SMOKE_CX
    LDA EXPLODE_X+1
    STA SMOKE_CX+1
    LDA #0              ; R=4
    LDX #2
    JSR DrawSmokeCircle
    
    LDY #60
    LDX #0
-   NOP
    NOP
    DEX
    BNE -
    DEY
    BNE -
    
    LDA #0              ; R=4
    LDX #0
    JSR DrawSmokeCircle
    
    JSR DrawSkyDetails
    JSR RedrawActiveTrajectories
    JSR PlaceEntities
    RTS

; --- Étincelles d'impact au sol (4 éclats 2px, X=couleur) ---
DrawGroundSparks:
    JSR HCOLOR
    ; (-8, -8), (+8, -8), (-4, -13), (+4, -13)
    LDA #$F8            ; -8
    LDY #$F8            ; -8
    JSR PlotSpark
    LDA #8
    LDY #$F8
    JSR PlotSpark
    LDA #$FC            ; -4
    LDY #$F3            ; -13
    JSR PlotSpark
    LDA #4
    LDY #$F3
    JSR PlotSpark
    RTS

DigCrater:
    LDY #5
    JSR PlayNoiseSweep
    LDY #6
    JSR PlayNoiseSweep
DigCraterSilent:
    ; Creuse un cratere centre sur IMPACT_X (16 bits)
    LDA #0
    STA LOOP_IDX
    
DigCraterLoop:
    ; col = IMPACT_X - 12 + LOOP_IDX
    SEC
    LDA IMPACT_X
    SBC #12
    STA CUR_X_LO
    LDA IMPACT_X+1
    SBC #0
    STA CUR_X_HI
    
    CLC
    LDA CUR_X_LO
    ADC LOOP_IDX
    STA CUR_X_LO
    LDA CUR_X_HI
    ADC #0
    STA CUR_X_HI
    
    ; Vérification des limites x du terrain (0..279)
    LDA CUR_X_HI
    BPL +
    JMP NextCol
+   CMP #2
    BCC +
    JMP NextCol
+   CMP #1
    BNE _x_limit_ok
    LDA CUR_X_LO
    CMP #24
    BCC _x_limit_ok
    JMP NextCol
_x_limit_ok
    ; Marque la colonne comme cratère (roche exposée)
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR SetCraterMask
    
    ; abs(dx)
    LDA LOOP_IDX
    CMP #12
    BCS _idx_ge_12
    LDA #12
    SEC
    SBC LOOP_IDX
    JMP _store_abs_dx
_idx_ge_12
    SEC
    SBC #12
_store_abs_dx
    STA ABS_DX
    
    ; depth = CRATER_TAB[abs(dx)]
    TAX
    LDA CRATER_TAB,X
    STA CRATER_DEPTH
    
    ; Y_current = TERRAIN_Y[col]
    LDX CUR_X_LO
    LDY CUR_X_HI
    BNE _y_curr_hi_1
    LDA TERRAIN_Y,X
    JMP _y_curr_stored
_y_curr_hi_1
    LDA TERRAIN_Y+256,X
_y_curr_stored
    STA Y_OLD
    
    ; Y_new = Y_current + depth
    CLC
    ADC CRATER_DEPTH
    CMP #160
    BCC _y_new_ok
    LDA #159
_y_new_ok
    STA Y_NEW
    
    ; TERRAIN_Y[col] = Y_new
    LDA Y_NEW
    LDY CUR_X_HI
    BNE _y_new_hi_1
    LDX CUR_X_LO
    STA TERRAIN_Y,X
    JMP _terrain_updated
_y_new_hi_1
    LDX CUR_X_LO
    STA TERRAIN_Y+256,X
_terrain_updated
    ; Effacement des pixels creusés (dessin en noir 0)
    LDX #0
    JSR HCOLOR
    
    LDA Y_OLD
    STA TEMP_Y
_erase_loop
    LDA TEMP_Y
    CMP Y_NEW
    BCS NextCol
    
    LDX CUR_X_LO
    LDY CUR_X_HI
    JSR HPLOT
    
    INC TEMP_Y
    JMP _erase_loop
    
NextCol:
    INC LOOP_IDX
    LDA LOOP_IDX
    CMP #25
    BEQ _dig_done
    JMP DigCraterLoop
_dig_done
    RTS

; =============================================================================
; EFFETS SPÉCIAUX : EXPLOSIONS ET TIRS
; =============================================================================
ExplodePlayerTank:
    LDA CANON_X
    STA EXPLODE_X
    LDA #0
    STA EXPLODE_X+1
    LDA CANON_Y
    SEC
    SBC #5
    STA EXPLODE_Y
    JMP DoExplosion

ExplodeEnemyTank:
    LDA CIBLE_X
    STA EXPLODE_X
    LDA CIBLE_X+1
    STA EXPLODE_X+1
    LDA CIBLE_Y
    SEC
    SBC #5
    STA EXPLODE_Y
    JMP DoExplosion

DoExplosion:
    ; ÉTAPE 1 : ALLUMAGE & FLASH BLANC PUR (R=6)
    LDA #1              ; R=6
    LDX #3
    JSR DrawFireCircle
    JSR ExplosionSound1
    
    ; ÉTAPE 2 : EXPANSION GÉANTE ORANGE (R=12) & COEUR BLANC2 (R=6) + SHRAPNEL 1
    LDA #3              ; R=12
    LDX #5
    JSR DrawFireCircle
    LDA #1              ; R=6
    LDX #7
    JSR DrawFireCircle
    LDX #3
    JSR DrawExplosionSparks1
    JSR ExplosionSound2
    
    ; ÉTAPE 3 : MÉGA DÉFLAGRATION PLASMA R=18 (STIRES BLANC2/ORANGE) + SHRAPNEL 2
    LDX #0
    JSR DrawExplosionSparks1
    LDA #18
    STA EXPLODE_RAD
    LDA #<FIRE_R18
    STA PTR_LO
    LDA #>FIRE_R18
    STA PTR_HI
    JSR DrawFireballStriped
    LDX #5
    JSR DrawExplosionSparks2
    JSR ExplosionSound3
    
    ; ÉTAPE 4 : ONDE DE CHOC EN ANNEAU (ORANGE R=18, COEUR NOIR2 R=8)
    LDA #4              ; R=18
    LDX #5
    JSR DrawFireCircle
    LDA #2              ; R=8
    LDX #4              ; Noir2 (bit7=1)
    JSR DrawFireCircle
    JSR ExplosionSound4
    
    ; ÉTAPE 5 : OBLITÉRATION, CREUSEMENT DU CRATÈRE & RESTAURATION DU RELIEF
    LDX #0
    JSR DrawExplosionSparks2
    LDA #4              ; R=18
    LDX #0
    JSR DrawFireCircle
    
    LDA EXPLODE_X
    STA IMPACT_X
    LDA EXPLODE_X+1
    STA IMPACT_X+1
    JSR DigCraterSilent
    JSR RestoreExplosionTerrain
    JSR ExplosionSound5
    
    ; ÉTAPE 6 : DOUBLE VOLUTE DE FUMÉE DÉRIVANT AVEC LE VENT
    LDA EXPLODE_Y
    SEC
    SBC #14
    JSR ClampY
    STA SMOKE_CY
    LDA EXPLODE_X
    STA SMOKE_CX
    LDA EXPLODE_X+1
    STA SMOKE_CX+1
    LDA #1              ; R=6
    LDX #2
    JSR DrawSmokeCircle
    
    LDY #120
    LDX #0
-   NOP
    NOP
    NOP
    DEX
    BNE -
    DEY
    BNE -
    
    LDA #1              ; R=6
    LDX #0
    JSR DrawSmokeCircle
    
    ; Bouffée 2 : plus haute et décalée par WIND_VAL * 2 (R=4)
    LDA EXPLODE_Y
    SEC
    SBC #24
    JSR ClampY
    STA SMOKE_CY
    
    LDA WIND_VAL
    ASL A
    BPL _smoke_wind_pos
    EOR #$FF
    CLC
    ADC #1
    STA TEMP
    SEC
    LDA EXPLODE_X
    SBC TEMP
    STA SMOKE_CX
    LDA EXPLODE_X+1
    SBC #0
    STA SMOKE_CX+1
    BPL _smoke_p2_draw
    LDA #0
    STA SMOKE_CX
    STA SMOKE_CX+1
    JMP _smoke_p2_draw
_smoke_wind_pos:
    CLC
    ADC EXPLODE_X
    STA SMOKE_CX
    LDA EXPLODE_X+1
    ADC #0
    STA SMOKE_CX+1
    BEQ _smoke_p2_draw
    LDA SMOKE_CX
    CMP #20
    BCC _smoke_p2_draw
    LDA #19
    STA SMOKE_CX
    
_smoke_p2_draw:
    LDA #0              ; R=4
    LDX #2
    JSR DrawSmokeCircle
    
    LDY #100
    LDX #0
-   NOP
    NOP
    NOP
    DEX
    BNE -
    DEY
    BNE -
    
    LDA #0              ; R=4
    LDX #0
    JSR DrawSmokeCircle
    
    JSR DrawSkyDetails
    JSR RedrawActiveTrajectories
    RTS

; --- Helpers de tracé de cercle feu/fumée par index (A = 0:R4, 1:R6, 2:R8, 3:R12, 4:R18; X = couleur) ---
DrawFireCircle:
    JSR SetupCircle
    JMP DrawFilledFireball

DrawSmokeCircle:
    JSR SetupCircle
    JMP DrawSmokePuff

SetupCircle:
    PHA
    JSR HCOLOR
    PLA
    TAY
    LDA FIRE_RADS,Y
    STA EXPLODE_RAD
    LDA FIRE_PTR_LO,Y
    STA PTR_LO
    LDA FIRE_PTR_HI,Y
    STA PTR_HI
    RTS

FIRE_RADS   .byte 4, 6, 8, 12, 18
FIRE_PTR_LO .byte <FIRE_R4, <FIRE_R6, <FIRE_R8, <FIRE_R12, <FIRE_R18
FIRE_PTR_HI .byte >FIRE_R4, >FIRE_R6, >FIRE_R8, >FIRE_R12, >FIRE_R18

; --- Restaure les colonnes de terrain [EXPLODE_X - 20 .. EXPLODE_X + 20] ---
RestoreExplosionTerrain:
    SEC
    LDA EXPLODE_X
    SBC #20
    STA EXP_X1_LO
    LDA EXPLODE_X+1
    SBC #0
    STA EXP_X1_HI
    JSR ClampX1
    
    CLC
    LDA EXPLODE_X
    ADC #20
    STA EXP_X2_LO
    LDA EXPLODE_X+1
    ADC #0
    STA EXP_X2_HI
    JSR ClampX2
    
    JSR RedrawTerrainSpan
    RTS

; --- Éclats de shrapnel d'explosion (X = couleur) ---
DrawExplosionSparks1:
    JSR HCOLOR
    LDA #$F2            ; -14
    LDY #$F2            ; -14
    JSR PlotSpark
    LDA #14
    LDY #$F2
    JSR PlotSpark
    LDA #$F5            ; -11
    LDY #$EC            ; -20
    JSR PlotSpark
    LDA #11
    LDY #$EC
    JSR PlotSpark
    RTS

DrawExplosionSparks2:
    JSR HCOLOR
    LDA #$EC            ; -20
    LDY #$EE            ; -18
    JSR PlotSpark
    LDA #20
    LDY #$EE
    JSR PlotSpark
    LDA #$F0            ; -16
    LDY #$E6            ; -26
    JSR PlotSpark
    LDA #16
    LDY #$E6
    JSR PlotSpark
    LDA #$FA            ; -6
    LDY #$E4            ; -28
    JSR PlotSpark
    LDA #6
    LDY #$E4
    JSR PlotSpark
    RTS

; Trace un éclat 2px à (EXPLODE_X + A_signed, EXPLODE_Y + Y_signed) avec cadrage strict
PlotSpark:
    STA TEMP
    STY TEMP_VAL
    
    ; Calcule X (16 bits)
    LDA TEMP
    BPL _ps_xpos
    EOR #$FF
    CLC
    ADC #1
    STA TEMP_LO
    SEC
    LDA EXPLODE_X
    SBC TEMP_LO
    STA EXP_X1_LO
    LDA EXPLODE_X+1
    SBC #0
    STA EXP_X1_HI
    BMI _ps_done        ; Hors écran à gauche
    JMP _ps_calc_y
_ps_xpos:
    CLC
    ADC EXPLODE_X
    STA EXP_X1_LO
    LDA EXPLODE_X+1
    ADC #0
    STA EXP_X1_HI
    BEQ _ps_calc_y
    CMP #1
    BNE _ps_done
    LDA EXP_X1_LO
    CMP #23
    BCS _ps_done        ; Garde marge 1px pour 2px large
    
_ps_calc_y:
    LDA TEMP_VAL
    BPL _ps_ypos
    EOR #$FF
    CLC
    ADC #1
    STA TEMP_LO
    LDA EXPLODE_Y
    SEC
    SBC TEMP_LO
    BCC _ps_done        ; Hors écran en haut
    JMP _ps_draw
_ps_ypos:
    CLC
    ADC EXPLODE_Y
    BCS _ps_done
    CMP #160
    BCS _ps_done
    
_ps_draw:
    STA EXP_CUR_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPLOT
    
    INC EXP_X1_LO
    BNE +
    INC EXP_X1_HI
+   LDA EXP_CUR_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPLOT
_ps_done:
    RTS

; --- Tracé de boule de feu pleine par lignes horizontales ---
DrawFilledFireball:
    LDA EXPLODE_RAD
    STA EXP_DY
_dff_loop:
    LDY EXP_DY
    LDA (PTR_LO),Y
    BEQ _dff_skip
    STA EXP_DX
    
    ; Ligne positive : EXPLODE_Y + dy
    LDA EXPLODE_Y
    CLC
    ADC EXP_DY
    JSR ClampY
    STA EXP_CUR_Y
    JSR DrawSpan
    
    LDA EXP_DY
    BEQ _dff_done
    
    ; Ligne négative : EXPLODE_Y - dy
    LDA EXPLODE_Y
    SEC
    SBC EXP_DY
    JSR ClampY
    STA EXP_CUR_Y
    JSR DrawSpan
    
_dff_skip:
    DEC EXP_DY
    BPL _dff_loop
_dff_done:
    RTS

; --- Boule de feu striée (lignes alternées Blanc / Orange) ---
DrawFireballStriped:
    LDA EXPLODE_RAD
    STA EXP_DY
_dfs_loop:
    LDY EXP_DY
    LDA (PTR_LO),Y
    BEQ _dfs_skip
    STA EXP_DX
    
    ; Ligne positive
    LDA EXP_DY
    AND #1
    BNE _dfs_col_pos_w
    LDX #5              ; Pair = Orange
    JMP _dfs_col_pos_set
_dfs_col_pos_w:
    LDX #7              ; Impair = Blanc2 (bit7=1)
_dfs_col_pos_set:
    JSR HCOLOR
    
    LDA EXPLODE_Y
    CLC
    ADC EXP_DY
    JSR ClampY
    STA EXP_CUR_Y
    JSR DrawSpan
    
    LDA EXP_DY
    BEQ _dfs_done
    
    ; Ligne négative
    LDA EXP_DY
    AND #1
    BNE _dfs_col_neg_w
    LDX #5              ; Pair = Orange
    JMP _dfs_col_neg_set
_dfs_col_neg_w:
    LDX #7              ; Impair = Blanc2 (bit7=1)
_dfs_col_neg_set:
    JSR HCOLOR
    
    LDA EXPLODE_Y
    SEC
    SBC EXP_DY
    JSR ClampY
    STA EXP_CUR_Y
    JSR DrawSpan
    
_dfs_skip:
    DEC EXP_DY
    BPL _dfs_loop
_dfs_done:
    RTS

; --- Trace un segment horizontal de -EXP_DX à +EXP_DX ---
DrawSpan:
    SEC
    LDA EXPLODE_X
    SBC EXP_DX
    STA EXP_X1_LO
    LDA EXPLODE_X+1
    SBC #0
    STA EXP_X1_HI
    JSR ClampX1
    
    CLC
    LDA EXPLODE_X
    ADC EXP_DX
    STA EXP_X2_LO
    LDA EXPLODE_X+1
    ADC #0
    STA EXP_X2_HI
    JSR ClampX2
    
    LDA EXP_CUR_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPOSN
    
    LDA EXP_X2_LO
    LDY EXP_CUR_Y
    LDX EXP_X2_HI
    JSR HGLINE
    RTS

; --- Tracé d'une bouffée de fumée pleine et nette ---
DrawSmokePuff:
    LDA EXPLODE_RAD
    STA EXP_DY
_dsp_loop:
    LDY EXP_DY
    LDA (PTR_LO),Y
    BEQ _dsp_skip
    STA EXP_DX
    
    ; Ligne positive
    LDA SMOKE_CY
    CLC
    ADC EXP_DY
    JSR ClampY
    STA EXP_CUR_Y
    JSR DrawSmokeSpan
    
    LDA EXP_DY
    BEQ _dsp_done
    
    ; Ligne négative
    LDA SMOKE_CY
    SEC
    SBC EXP_DY
    JSR ClampY
    STA EXP_CUR_Y
    JSR DrawSmokeSpan
    
_dsp_skip:
    DEC EXP_DY
    BPL _dsp_loop
_dsp_done:
    RTS

DrawSmokeSpan:
    SEC
    LDA SMOKE_CX
    SBC EXP_DX
    STA EXP_X1_LO
    LDA SMOKE_CX+1
    SBC #0
    STA EXP_X1_HI
    JSR ClampX1
    
    CLC
    LDA SMOKE_CX
    ADC EXP_DX
    STA EXP_X2_LO
    LDA SMOKE_CX+1
    ADC #0
    STA EXP_X2_HI
    JSR ClampX2
    
    LDA EXP_CUR_Y
    LDX EXP_X1_LO
    LDY EXP_X1_HI
    JSR HPOSN
    
    LDA EXP_X2_LO
    LDY EXP_CUR_Y
    LDX EXP_X2_HI
    JSR HGLINE
    RTS

; --- Routines de cadrage coordonnées (Clamping) ---
ClampX1:
    LDA EXP_X1_HI
    BPL +
    LDA #0
    STA EXP_X1_LO
    STA EXP_X1_HI
+   RTS

ClampX2:
    LDA EXP_X2_HI
    BPL _cx2_not_neg
    LDA #0
    STA EXP_X2_LO
    STA EXP_X2_HI
    RTS
_cx2_not_neg:
    BEQ +
    CMP #1
    BNE _cx2_max
    LDA EXP_X2_LO
    CMP #24
    BCC +
_cx2_max:
    LDA #1
    STA EXP_X2_HI
    LDA #23
    STA EXP_X2_LO
+   RTS

ClampY:
    BPL +
    LDA #0
    RTS
+   CMP #160
    BCC +
    LDA #159
+   RTS

; =============================================================================
; SYNTHÈSE SONORE RÉALISTE POUR HAUT-PARLEUR 1-BIT ($C030)
; =============================================================================

; --- Générateur pseudo-aléatoire Galois LFSR 8 bits pour bruit blanc ---
SoundRand:
    LDA SOUND_LFSR
    BNE +
    LDA #$6E            ; Seed de départ si 0
    STA SOUND_LFSR
+   LSR
    BCC +
    EOR #$B4            ; Polynôme maximal x^8 + x^7 + x^6 + x^1 + 1
+   STA SOUND_LFSR
    RTS

; --- Clic mécanique de rotation de tourelle ---
PlayAngleTick:
    LDY #4
_pat_loop:
    LDA $C030
    LDX #38
-   DEX
    BNE -
    DEY
    BNE _pat_loop
    RTS

; --- Bip modulé selon la puissance (hauteur proportionnelle à POWER) ---
PlayPowerTick:
    LDA IS_CPU_TURN
    BNE +
    LDA POWER
    JMP _ppt_calc
+   LDA CPU_POWER
_ppt_calc:
    ; Délai = 215 - puissance (plus aigu quand puissant)
    EOR #$FF
    CLC
    ADC #216
    LSR A               ; 8..108
    CLC
    ADC #15             ; 23..123
    STA SOUND_PITCH
    LDY #6
_ppt_loop:
    LDA $C030
    LDX SOUND_PITCH
-   DEX
    BNE -
    DEY
    BNE _ppt_loop
    RTS

; --- Sifflement Doppler d'obus en vol (remplace l'attente passive ~26ms) ---
ShellFlightDelay:
    LDA Y_POS+2
    BMI _sfd_high
    LDA Y_POS+1
    LSR A
    LSR A               ; Y / 4 (0..39)
    CLC
    ADC #32             ; 32..71
    JMP _sfd_go
_sfd_high:
    LDA #28             ; Plus aigu au-dessus de l'écran
_sfd_go:
    STA SOUND_PITCH
    LDY #40
_sfd_loop:
    LDA $C030
    LDX SOUND_PITCH
-   NOP
    NOP
    NOP
    DEX
    BNE -
    DEY
    BNE _sfd_loop
    RTS

; --- Coup de canon et explosions par synthèse paramétrée (table Y=0..9) ---
PlayFireSound:
    LDY #7
    JSR PlayNoiseSweep
    LDY #8
    JSR PlayNoiseSweep
    LDY #9
    JMP PlayNoiseSweep

ExplosionSound1:
    LDY #0
    JMP PlayNoiseSweep
ExplosionSound2:
    LDY #1
    JMP PlayNoiseSweep
ExplosionSound3:
    LDY #2
    JMP PlayNoiseSweep
ExplosionSound4:
    LDY #3
    JMP PlayNoiseSweep
ExplosionSound5:
    LDY #4

; Synthèse de bruit à balayage descendant paramétrée par l'index Y :
;   0..4 : ExplosionSound1..5, 5..6 : GroundImpact1..2, 7..9 : FireSound1..3
PlayNoiseSweep:
    LDA NS_PITCH0,Y
    STA SOUND_PITCH
    LDA NS_OUTER,Y
    STA SOUND_OUTER
    LDA NS_MASK,Y
    STA TEMP
    LDA NS_STEP,Y
    STA TEMP_VAL
    LDA NS_LEN,Y
    STA TEMP_SIGN
_pns_outer:
    LDY TEMP_SIGN
_pns_loop:
    LDA $C030
    JSR SoundRand
    AND TEMP
    CLC
    ADC SOUND_PITCH
    BCC +
    LDA #$FE
+   TAX
-   NOP
    NOP
    NOP
    DEX
    BNE -
    TYA
    AND TEMP_VAL
    BNE +
    INC SOUND_PITCH
+   DEY
    BNE _pns_loop
    DEC SOUND_OUTER
    BNE _pns_outer
    RTS

; Tables :        ES1  ES2  ES3  ES4  ES5  GI1  GI2  FS1  FS2  FS3
NS_PITCH0   .byte  12,  45, 110, 170, 210,  20,  75,  16,  60, 130
NS_OUTER    .byte   2,   2,   2,   2,   1,   1,   1,   1,   1,   1
NS_LEN      .byte 150, 160, 150, 130, 180,  55,  85,  60,  80,  60
NS_MASK     .byte $0F, $1F, $3F, $3F, $3F, $1F, $3F, $0F, $1F, $3F
NS_STEP     .byte   7,   3,   3,   3,   1,   0,   0,   0,   0,   0

AddWave:
    ; Phase de la vague dans A, amplitude dans X
    STX TEMP_AMP
    JSR GetSin          ; A = valeur absolue, Y = signe
    STY TEMP_SIGN
    
    ; Scale: A = A * Amplitude / 256
    LDX TEMP_AMP
    STA MULT1
    STX MULT2
    JSR Multiply8_8
    LDA NUM+1           ; Partie haute du produit
    
    LDY TEMP_SIGN
    BNE SubtractWave
    
    CLC
    ADC CUR_HEIGHT
    STA CUR_HEIGHT
    RTS
SubtractWave:
    STA TEMP_SUB
    LDA CUR_HEIGHT
    SEC
    SBC TEMP_SUB
    STA CUR_HEIGHT
    RTS

GetSin:
    ; Convertit phase 0..255 en Sinus
    TAY
    LDA #0
    STA SIN_SIGN
    TYA
    BPL _get_sin_pos
    LDA #1
    STA SIN_SIGN
_get_sin_pos
    TYA
    AND #$7F
    CMP #64
    BCC _get_sin_q1
    EOR #$7F
    SEC
    ADC #0
_get_sin_q1
    TAX
    LDA SIN_TAB_64,X
    LDY SIN_SIGN
    RTS

DrawTankBody:
    ; 1. Coque (YC-5 à YC-2)
    LDX #$03            ; J1 = Blanc1
    LDA TANK_IS_P2
    BEQ +
    LDX #$05            ; J2 = Orange
+   JSR HCOLOR
    LDY #0
    JSR _draw_tank_band ; 4 lignes de coque
    
    ; 2. Bande latérale (YC-3, ±4)
    LDX #$01            ; J1 = Vert
    LDA TANK_IS_P2
    BEQ +
    LDX #$07            ; J2 = Blanc2
+   JSR HCOLOR
    LDA #3
    LDX #4
    JSR DrawRelRow
    
    ; 3. Jupe de chenilles (YC-1, ±8)
    LDX #$02            ; J1 = Violet
    LDA TANK_IS_P2
    BEQ +
    LDX #$06            ; J2 = Bleu
+   JSR HCOLOR
    LDA #1
    LDX #8
    JSR DrawRelRow
    
    ; 4. 4 paires de galets 2px à YC
    LDX #$03
    LDA TANK_IS_P2
    BEQ +
    LDX #$07
+   JSR HCOLOR
    LDA CUR_Y
    STA TEMP_Y
    LDY #3
_dwp_loop:
    STY TEMP_SIGN
    LDA WHEEL_OFFS,Y
    JSR DrawWheelPair
    LDY TEMP_SIGN
    DEY
    BPL _dwp_loop
    JMP DrawTurretDome

WHEEL_OFFS .byte $F9, $FD, 1, 5

_draw_tank_band:
    ; Dessine 4 rangées depuis table indexée Y
    LDA #4
    STA TEMP_SIGN
_dtb_loop:
    STY TEMP_SUB
    LDA TANK_DY,Y
    LDX TANK_W,Y
    JSR DrawRelRow
    LDY TEMP_SUB
    INY
    DEC TEMP_SIGN
    BNE _dtb_loop
    RTS

DrawRelRow:
    STX TEMP_AMP
    STA TEMP
    LDA CUR_Y
    SEC
    SBC TEMP
    STA TEMP_Y
    JMP DrawTankRow

TANK_DY .byte 5, 4, 3, 2, 6, 7, 8, 9
TANK_W  .byte 6, 7, 8, 9, 4, 3, 2, 1

DrawTurretDome:
    LDX #$03
    LDA TANK_IS_P2
    BEQ +
    LDX #$05
+   JSR HCOLOR
    LDY #4
    LDA #3
    STA TEMP_SIGN
_dtd_loop:
    STY TEMP_SUB
    LDA TANK_DY,Y
    LDX TANK_W,Y
    JSR DrawRelRow
    LDY TEMP_SUB
    INY
    DEC TEMP_SIGN
    BNE _dtd_loop
    
    ; Écoutille contrastée (YC-9, ±1)
    LDX #$01
    LDA TANK_IS_P2
    BEQ +
    LDX #$07
+   JSR HCOLOR
    LDA #9
    LDX #1
    JMP DrawRelRow

; Dessine une paire horizontale de 2 pixels à CUR_X + offset signé (dans A) à TEMP_Y
DrawWheelPair:
    TAY
    BPL _dwp_pos
    ; Offset négatif
    EOR #$FF
    CLC
    ADC #1
    STA TEMP
    SEC
    LDA CUR_X_LO
    SBC TEMP
    STA TEMP_LO
    LDA CUR_X_HI
    SBC #0
    STA TEMP_HI
    JMP _dwp_plot
_dwp_pos:
    CLC
    ADC CUR_X_LO
    STA TEMP_LO
    LDA CUR_X_HI
    ADC #0
    STA TEMP_HI
_dwp_plot:
    LDA TEMP_Y
    LDX TEMP_LO
    LDY TEMP_HI
    JSR HPLOT
    
    INC TEMP_LO
    BNE +
    INC TEMP_HI
+   LDA TEMP_Y
    LDX TEMP_LO
    LDY TEMP_HI
    JSR HPLOT
    RTS

DrawTankRow:
    SEC
    LDA CUR_X_LO
    SBC TEMP_AMP
    STA TEMP_LO
    LDA CUR_X_HI
    SBC #0
    STA TEMP_HI
    
    CLC
    LDA CUR_X_LO
    ADC TEMP_AMP
    STA MULT1
    LDA CUR_X_HI
    ADC #0
    STA MULT2
    
_draw_row_loop
    LDA TEMP_Y
    LDX TEMP_LO
    LDY TEMP_HI
    JSR HPLOT
    
    INC TEMP_LO
    BNE _skip_hi_inc
    INC TEMP_HI
_skip_hi_inc
    LDA TEMP_LO
    CMP MULT1
    LDA TEMP_HI
    SBC MULT2
    BCC _draw_row_loop
    
    LDA TEMP_Y
    LDX MULT1
    LDY MULT2
    JSR HPLOT
    RTS

; =============================================================================
; VARIABLES ET ESPACE MÉMOIRE
; =============================================================================
SAVED_SP    .byte 0
RANDOM_SEED .word 0

ROUND_NUM   .byte 0
SHOT_COUNT  .byte 0
P1_SHOT_COUNT .byte 0
P2_SHOT_COUNT .byte 0
HIT_COUNT   .byte 0
SCORE_LO    .byte 0
SCORE_HI    .byte 0

P2_HIT_COUNT .byte 0
P2_SCORE_LO  .byte 0
P2_SCORE_HI  .byte 0

STAR_SEED    .word 0
SELF_HIT     .byte 0

WIND_VAL    .byte 0
WIND_ACC    .byte 0, 0, 0
TEMP_WIND   .byte 0, 0, 0
START_Y     .byte 0
STAR_X_LO   .byte 0
STAR_X_HI   .byte 0
STAR_Y_VAL  .byte 0

POINTS_LO   .byte 0
POINTS_HI   .byte 0

ANGLE       .byte 45
POWER       .byte 100

RESULT      .byte 0

; Variables de tour CPU
IS_CPU_TURN .byte 0
CPU_ANGLE   .byte 0
CPU_POWER   .byte 0
CPU_LAST_X  .byte 0
GAME_MODE   .byte 0             ; 0 = Ordi, 1 = 2 Joueurs
AMP1        .byte 25
AMP2        .byte 20
AMP3        .byte 18
AMP4        .byte 12

; Positions 24 bits
X_POS       .byte 0, 0, 0
Y_POS       .byte 0, 0, 0

; Vitesses 24 bits
V_X         .byte 0, 0, 0
V_Y         .byte 0, 0, 0
GRAVITY     .byte 0, 0, 0

CANON_X     .byte 0
CANON_Y     .byte 0
CIBLE_X     .word 0
CIBLE_Y     .byte 0

; Variables de calcul internes
TEMP        .byte 0
X_HI        .byte 0
TEMP_Y      .byte 0
TEMP_LO     .byte 0
TEMP_HI     .byte 0
TEMP_Y_COL  .byte 0
TEMP_X_DIFF .byte 0

MULT1       .byte 0
MULT2       .byte 0
NUM_INT     .byte 0
NUM_FRAC    .byte 0
TEMP_VAL    .byte 0
REM         .byte 0
NUM         .word 0
TEMP_NUM    .word 0

; --- Fanfare de victoire (arpège 4 notes sur $C030) ---
PlayWinFanfare:
    LDY #0
_pwf_note:
    LDA WIN_NOTES,Y
    BEQ _pwf_done
    STA SOUND_PITCH
    LDA WIN_DUR,Y
    STA SOUND_OUTER
_pwf_wave:
    LDA $C030
    LDX SOUND_PITCH
-   NOP
    NOP
    DEX
    BNE -
    DEC SOUND_OUTER
    BNE _pwf_wave
    INY
    JMP _pwf_note
_pwf_done:
    RTS

WIN_NOTES   .byte 95, 76, 63, 47, 0
WIN_DUR     .byte 60, 60, 60, 120, 0

; Messages
MSG_HIT         .text "TOUCHE !!!", 0
MSG_MISS        .text "RATE !", 0
MSG_OUT         .text "HORS LIMITES !", 0

MSG_CPU_MISS    .text "ORDI A RATE !", 0
MSG_CPU_HIT     .text "ORDI A TOUCHE !!!", 0

MSG_TITLE1      .text "JEU D'ARTILLERIE 6502", 0
MSG_MODE1       .text "1 - CONTRE L'ORDINATEUR", 0
MSG_MODE2       .text "2 - DEUX JOUEURS", 0
MSG_CHOICE      .text "VOTRE CHOIX (1 OU 2) ?", 0

MSG_GAMEOVER    .text "--- FIN DE LA PARTIE ---", 0
MSG_OF5_SIMPLE  .text " / 5", 0
MSG_REPLAY      .text "REJOUER (O/N) ?", 0

MSG_J1_STAT     .text "J1: ", 0
MSG_LPAREN      .text " (", 0
MSG_OF5_STAT    .text "/5)       ", 0
MSG_J2_STAT     .text "J2: ", 0
MSG_ORDI_STAT   .text "ORDI: ", 0
MSG_RPAREN_STAT .text "/5)", 0

MSG_MANCHE      .text "MANCHE ", 0
MSG_WIND_LABEL  .text "     VENT: ", 0
MSG_WIND_NIL    .text "NUL", 0

MSG_P1_TURN     .text "J1 ANGL: ", 0
MSG_P2_TURN     .text "J2 ANGL: ", 0
MSG_CPU_TURN    .text "ORDI ANGL: ", 0
MSG_P_PUISS     .text " PUISS: ", 0

MSG_HELP_LINE   .text "[ESPACE] TIR  [A/Z] PUISS ", 0
MSG_COPYRIGHT   .text "(C) BACO 2026", 0
MSG_VERSION     .text "VERSION 2.4", 0

MSG_SELF_HIT     .text "AUTO-DESTRUCTION !", 0
MSG_P2_SELF_HIT  .text "J2 S'EST AUTO-DETRUIT !", 0
MSG_CPU_SELF_HIT .text "ORDI S'EST AUTO-DETRUIT !", 0

MSG_J1_FINAL    .text "JOUEUR 1  SCORE: ", 0
MSG_J2_FINAL    .text "JOUEUR 2  SCORE: ", 0
MSG_CPU_FINAL   .text "ORDINAT.  SCORE: ", 0
MSG_FINAL_HITS  .text "  HITS: ", 0
MSG_OF5_GAME    .text "/5", 0

MSG_J1_WINS     .text "  *** JOUEUR 1 A GAGNE ! ***", 0
MSG_J2_WINS     .text "  *** JOUEUR 2 A GAGNE ! ***", 0
MSG_YOU_WIN     .text "   *** VOUS AVEZ GAGNE ! ***", 0
MSG_CPU_WINS    .text " *** L'ORDINATEUR A GAGNE ! ***", 0
MSG_DRAW        .text "       *** EGALITE ! ***", 0

MSG_P1_HIT      .text "JOUEUR 1 A TOUCHE !", 0
MSG_P2_HIT      .text "JOUEUR 2 A TOUCHE !", 0
MSG_P1_MISS     .text "JOUEUR 1 A RATE !", 0
MSG_P2_MISS     .text "JOUEUR 2 A RATE !", 0

MSG_TERRAIN_T   .text "TAILLE DES MONTAGNES", 0
MSG_TERRAIN_1   .text "1 - PLAINE", 0
MSG_TERRAIN_2   .text "2 - COLLINE", 0
MSG_TERRAIN_3   .text "3 - MONTAGNE", 0
MSG_TERRAIN_C   .text "VOTRE CHOIX (1, 2 OU 3) ?", 0

; Table trigonométrique SIN(angle) * 256
SIN_TAB
    .byte 0, 4, 8, 13, 17, 22, 26, 31, 35, 40
    .byte 44, 48, 53, 57, 61, 66, 70, 74, 79, 83
    .byte 87, 91, 95, 100, 104, 108, 112, 116, 120, 124
    .byte 128, 131, 135, 139, 143, 146, 150, 154, 157, 161
    .byte 164, 167, 171, 174, 177, 181, 184, 187, 190, 193
    .byte 196, 199, 201, 204, 207, 209, 212, 214, 217, 219
    .byte 221, 223, 226, 228, 230, 232, 234, 235, 237, 239
    .byte 240, 242, 243, 244, 246, 247, 248, 249, 250, 251
    .byte 252, 253, 253, 254, 254, 254, 255, 255, 255, 255
    .byte 255

; =============================================================================
; VARIABLES ET TABLES ADDITIONNELLES POUR LE TERRAIN ET LES CRATÈRES
; =============================================================================
ACC1            .word 0
ACC2            .word 0
ACC3            .word 0
ACC4            .word 0
SIN_SIGN        .byte 0
CUR_HEIGHT      .byte 0
TEMP_AMP        .byte 0
TEMP_SIGN       .byte 0
TEMP_SUB        .byte 0
CUR_X_LO        .byte 0
CUR_X_HI        .byte 0
CUR_Y           .byte 0
LOOP_IDX        .byte 0
ABS_DX          .byte 0
CRATER_DEPTH    .byte 0
Y_OLD           .byte 0
Y_NEW           .byte 0
IMPACT_X        .word 0
WAS_PLAYER_HIT  .byte 0
WAS_CPU_HIT     .byte 0

EXPLODE_X       .word 0
EXPLODE_Y       .byte 0
EXPLODE_RAD     .byte 0
EXP_X1_LO       .byte 0
EXP_X1_HI       .byte 0
EXP_X2_LO       .byte 0
EXP_X2_HI       .byte 0
EXP_Y1          .byte 0
EXP_Y2          .byte 0

EXP_DX          .byte 0
EXP_DY          .byte 0
EXP_CUR_Y       .byte 0
SMOKE_CX        .word 0
SMOKE_CY        .byte 0
SMOKE_R         .byte 0
SOUND_LFSR      .byte $6E
SOUND_OUTER     .byte 0
SOUND_PITCH     .byte 0

TANK_IS_P2      .byte 0
CPU_PREV_ANGLE  .byte 45
CPU_TARGET_ANGLE .byte 45
MUZZLE_X_LO     .byte 0
MUZZLE_X_HI     .byte 0
MUZZLE_Y        .byte 0
PREV_SHELL_X_LO .byte 0
PREV_SHELL_X_HI .byte 0
PREV_SHELL_Y    .byte 0
HAS_PREV_SHELL  .byte 0
FRAME_CNT       .byte 0
IMPACT_Y        .byte 0

; Tables de demi-largeurs pour boules de feu circulaires
FIRE_R4     .byte 4, 4, 3, 2, 1
FIRE_R6     .byte 6, 6, 6, 5, 4, 3, 1
FIRE_R8     .byte 8, 8, 8, 7, 7, 6, 5, 4, 1
FIRE_R12    .byte 12, 12, 12, 12, 11, 11, 10, 10, 9, 8, 7, 5, 2
FIRE_R18    .byte 18, 18, 18, 18, 18, 17, 17, 16, 16, 15, 15, 14, 13, 12, 11, 10, 8, 6, 3

TEMP_VX         .byte 0, 0, 0
TEMP_VY         .byte 0, 0, 0
TEMP_GRAV       .byte 0, 0, 0
SUBSTEP_CNT     .byte 0

CRATER_TAB      .byte 15, 14, 13, 12, 11, 10, 8, 7, 5, 4, 3, 2, 1

; Table de sinus pour un quadrant (64 pas = 90 degrés), valeurs 0..255
SIN_TAB_64
    .byte 0, 6, 13, 19, 25, 31, 37, 44, 50, 56, 62, 68, 74, 80, 86, 92, 98, 103, 109, 115, 120, 126, 131, 136, 142, 147, 152, 157, 162, 167, 171, 176, 180, 185, 189, 193, 197, 201, 205, 208, 212, 215, 219, 222, 225, 228, 231, 233, 236, 238, 240, 242, 244, 246, 247, 249, 250, 251, 252, 253, 254, 254, 255, 255, 255

; Buffers RAM non initialisés (après le binaire, hors fichier .bin)
.virtual *
P1_BUF1_LEN    .byte ?
P1_BUF1_X_LO   .fill 256, ?
P1_BUF1_X_HI   .fill 256, ?
P1_BUF1_Y      .fill 256, ?

P2_BUF1_LEN    .byte ?
P2_BUF1_X_LO   .fill 256, ?
P2_BUF1_X_HI   .fill 256, ?
P2_BUF1_Y      .fill 256, ?

TERRAIN_Y       .fill 280, ?
CRATER_MASK     .fill 280, ?
.endv
