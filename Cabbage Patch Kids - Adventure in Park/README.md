# 🥬 Cabbage Patch Kids: Adventures in the Park — Édition Améliorée (Apple II 6502)

Portage natif et refonte complète du jeu d'arcade/console **Cabbage Patch Kids: Adventures in the Park** (Konami / ColecoVision, 1984), développé en **Assembleur 6502 pur** pour Apple II+ (64 Ko) et Apple //e.

Disponible en disquette dédiée auto-amorçable ([`CPK.DSK`](file:///C:/Users/baco/Documents/Dev/Apple2/Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/CPK.DSK)) ainsi que sur la disquette maître unifiée du dépôt ([`../AI-ASM.DSK`](file:///C:/Users/baco/Documents/Dev/Apple2/AI-ASM.DSK), choix **`K`** au menu).

---

## 📁 Contenu du dossier

| Fichier | Description |
| :--- | :--- |
| [`cpk.asm`](file:///C:/Users/baco/Documents/Dev/Apple2/Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/cpk.asm) | Code source complet 6502 autonome : bootloader, moteur HGR double-buffer, blitter masqué, physique Konami, audio polyphonique 2 voix et tables graphiques/musicales |
| [`cpk.bin`](file:///C:/Users/baco/Documents/Dev/Apple2/Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/cpk.bin) | Exécutable binaire DOS 3.3 implanté en `$1000` (avec relocalisation automatique vers `$0800`, `$6000` et la Language Card `$D000`) |
| [`CPK.DSK`](file:///C:/Users/baco/Documents/Dev/Apple2/Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/CPK.DSK) | Image disquette DOS 3.3 dédiée et amorçable (`HELLO` → `BRUN CPK`) |
| [`cabbage.col`](file:///C:/Users/baco/Documents/Dev/Apple2/Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/cabbage.col) | Image ROM de référence ColecoVision (16 Ko, Z80 + TMS9918A + SN76489) |

---

## ✨ Améliorations & Fidélité ColecoVision / Konami

### 1. Graphismes HGR NTSC Haute Fidélité (Cadrage 1:1 `224×192`)
* **Extraction exacte des 3 tiers VRAM du TMS9918A** : reconstruction intégrale des tables de motifs (`$2000/$2800/$3000`) et de couleurs (`$0000/$0800/$1000`) dédupliquées en **250 tuiles HGR NTSC** avec compensation de phase colonne paire / colonne impaire.
* **Décors restaurés sans artefacts** :
  - **5 bornes cylindriques 3D colorées** (cyan, bleu roi, vert émeraude, rouge-orangé, cyan à dômes blancs) au-dessus des fosses.
  - **4 ressorts hélicoïdaux en X** fidèles au motif d'origine.
  - **Scènes au coucher de soleil** complètes avec dégradés célestes, **chaînes de montagnes vertes** et **prairies/clôtures en perspective 3D** à point de fuite (zéro trou noir).
  - **Portail `"BABYLAND PARK"`** net sur plaque noire encadrée de bleu, sans frangeage orange parasite, souche d'arbre boisée et feu de camp animé à 2 phases.
* **38 Sprites Multi-Couleurs Masqués (7 décalages sub-octets précalculés)** :
  - **18 poses d'Anna Lee** : cycle de marche fluide à 4 temps avec rebond vertical de foulée, grand saut bras levés, liane, saut groupé / glissade en bord de fosse, et chute horizontale sur le dos avec battement de pieds animé (droite et gauche).
  - **20 sprites d'objets et d'interface** : bogue épineuse (*Burr*), pomme rouge à feuille verte, abeille bicolore animée, boule de feu vacillante, éclaboussures et les **4 expressions faciales Cabbage Patch Kid** dans le HUD (*Joyeuse*, *Inquiète*, *En pleurs*, *Triomphante*).

### 2. Gameplay, Physique & Règles d'Origine
* **Super-Rebond sur Ressort (`88 pixels`, routine Z80 `$A400`)** : maintenir ou presser le saut au contact d'un ressort propulse Anna jusqu'au sommet de l'écran (`Y = $0C`), rendant enfin accessible la **pomme bonus à 200 points** suspendue en hauteur.
* **Bonus de Franchissement (`+100 pts`)** : sauter proprement par-dessus la souche, le feu de camp ou les balles rebondissantes octroie les 100 points réglementaires.
* **Collisions & Chutes Différenciées** : distinction fidèle entre l'assommement sur le bitume (entre deux bornes ou ressorts) et le plongeon avec gerbe d'eau dans les mares, fosses d'eau et pontons mobiles.
* **Chronomètre & Modes Konami** : barre `TIME` calibrée sur la cadence 60 Hz ColecoVision avec vrai *Time-Out*, écran **`SELECT GAME OPTION`** à 8 choix (*Skill 1 à 4*, **1 ou 2 joueurs en alternance** avec scores `1P / HI / 2P` simultanés et clignotement du joueur actif).

### 3. Audio Polyphonique 2 Voix (*Electric Duet* sur `$C030`) & Synthèse Continue
* **Synthétiseur TDM 79 cycles de Paul Lutus (12,94 kHz)** intégré au moteur (`50 %` carré sur la mélodie + `25 %` impulsion sur l'harmonie, silences 100 % muets sans sifflement porteur) pour toutes les fanfares Konami extraites du SN76489 : thème d'accueil sur l'écran-titre, *Stage Start / Clear*, *Player Ready* et *Game Over*, avec ré-articulation fidèle des notes répétées.
* **Musique de fond (BGM) en duo Basse + Mélodie & bruitages 60 Hz** : synthèse continue à budget de cycles constant (`PlayToneStrict`, zéro bourdonnement à 30 Hz), alternant fidèlement les deux marches du parc Konami selon les niveaux impairs (`$8E`) et pairs (`$8F`), bruitages cadencés à 60 Hz, et synthèse LFSR bruit blanc temps réel pour l'éclaboussure d'eau et les chutes, avec coupure à la volée via **`M`**.

---

## 🧠 Architecture Mémoire (Apple II 64 Ko)

| Plage d'adresses | Rôle |
| :--- | :--- |
| `$0800 – $1ECF` | **Low Data** : 250 tuiles HGR (paires/impaires), police `7×8`, tables d'adresses HGR et division/modulo par 7 |
| `$2000 – $3FFF` | **HGR Page 1** (tampon vidéo A, `280×192`, zone utile centrée colonnes `4..35`) |
| `$4000 – $5FFF` | **HGR Page 2** (tampon vidéo B, page-flipping sans scintillement avec *Dirty Rectangles*) |
| `$6000 – $8BDF` | **Moteur Principal 6502** : physique, IA de démo multi-scènes, blitter masqué 21 px, HUD et audio |
| `$9080 – $95FF` | **BSS Runtime & Sauvegarde Système** : sauvegarde intégrale de la Page Zéro DOS (`$00..$5F`), `StaticMap` (640 octets), listes *Dirty Rects* et états 1P/2P |
| `$9600 – $BFFF` | **DOS 3.3 préservé** (reconnexion `$03EA` et retour 100 % propre au menu `HELLO` via `[ESC]`) |
| `$D000 – $FEFF` | **Language Card RAM Bank 2** : 10 gabarits RLE, patchs de scènes, sprites, partitions et tables *Shift-7* (`$F800..$FEFF`) |

---

## 🎮 Commandes de Jeu

Le moteur détecte automatiquement le modèle de machine (`$FBB3 == $06` pour exploiter le bit *Any-Key-Down* `$C010` sur Apple //e sans faux positifs du bus flottant sur Apple II+), et n'active le joystick analogique 2 axes que lorsque le joueur presse réellement un bouton de tir (**`PB0`/`PB1`**), évitant toute dérive ou marche involontaire liée à l'émulation souris-joystick.

| Périphérique | Touche / Axe | Action |
| :--- | :--- | :--- |
| **Clavier** | **`←` / `A` / `Q` / `J`** | Courir vers la gauche / balancer la liane |
| **Clavier** | **`→` / `D` / `L`** | Courir vers la droite / balancer la liane |
| **Clavier** | **`Espace` / `↑` / `W` / `Z` / `I`** | Sauter / Super-rebond sur ressort / Lâcher la liane |
| **Clavier** | **`↓` / `S` / `K`** | Descendre d'une liane |
| **Clavier** | **`1` – `8`**, Flèches + **`Entrée`** | Choisir le mode (*1P/2P*, *Skill 1–4*) sur l'écran d'options |
| **Clavier** | **`M`** | Activer / couper la musique de fond en cours de partie |
| **Clavier** | **`ESC`** | Quitter proprement vers le menu DOS 3.3 (`HELLO`) |
| **Joystick** | **Axe X (`PADDL0`)** | Courir à gauche / droite |
| **Joystick** | **Bouton 0 / Bouton 1** (ou **Axe Y Haut**) | Sauter / Super-rebond / Valider menu |

---

## 🎁 Astuces : Vies infinies (ou presque)

Le compteur de vies `p_lives` est stocké en **`$9430`** (initialisé à 3 dans `InitPlayerDefaults`, décrémenté dans `HandleAnnaDeath`).

### 1. Sans modifier le code (débogueur AppleWin)
En pleine partie, appuyez sur **F7**, tapez `9430:09` puis **F7** pour reprendre → 9 vies (répétable à volonté).

> [!NOTE]
> Un `POKE` depuis BASIC avant `BRUN CPK` est inutile : le jeu remet la valeur à 3 à chaque nouvelle partie.

### 2. Vies infinies (patch du source)
Dans `HandleAnnaDeath` :
```asm
HandleAnnaDeath:
        ;DEC p_lives            ; supprimée = vies infinies
        JMP _had_respawn        ; saut forcé (sinon le BNE suivant mènerait au Game Over)
```

### 3. « Presque infini » (plus de vies au départ)
Dans `InitPlayerDefaults` :
```asm
        LDA #$63                ; 99 vies au lieu de #$03
        STA p_lives
```
Le HUD n'affiche que 3 visages de réserve maximum.

> [!IMPORTANT]
> `cpk.asm` est généré par script : reportez le patch dans le générateur ou réappliquez-le après régénération, puis recompilez avec `python make_ai_asm.py`.

---

## 🚀 Compilation & Lancement

### Recompiler le binaire seul
```bash
64tass -b -o "Cabbage Patch Kids - Adventure in Park/cpk.bin" "Cabbage Patch Kids - Adventure in Park/cpk.asm"
```

### Regénérer la disquette maître `AI-ASM.DSK`
```bash
python make_ai_asm.py
```

### Jouer sous émulateur (AppleWin, Virtual ][, LinApple)
* **Disquette dédiée** : insérez [`CPK.DSK`](file:///C:/Users/baco/Documents/Dev/Apple2/Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/CPK.DSK) dans le lecteur 1 et démarrez.
* **Disquette anthologie** : insérez [`../AI-ASM.DSK`](file:///C:/Users/baco/Documents/Dev/Apple2/AI-ASM.DSK) et appuyez sur **`K`** au menu principal (ou tapez `BRUN CPK` depuis le prompt `]`).
