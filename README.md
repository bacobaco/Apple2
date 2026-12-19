# 🍎 Rétro-Engineering & Jeux 6502 pour Apple II+ / Apple IIe

Bienvenue dans ce dépôt dédié au développement de jeux vidéo et d'expérimentations en **Assembleur 6502 pur** et **Applesoft BASIC** pour les micro-ordinateurs légendaires **Apple II, Apple II+ et Apple IIe**.

Ces créations combinent les contraintes matérielles d'époque (1 MHz, 48 Ko / 64 Ko de RAM, mémoire vidéo HGR entrelacée) avec des algorithmes modernes (physique balistique 24-bits, intelligence artificielle Monte Carlo Tree Search, page-flipping graphique et synthèse sonore).

---

## 🎮 Les Jeux Développés

### 1. 👾 Space Invaders 6502 (1978 Arcade Replica)
* **Dossier du projet** : [`invaders/`](file:///invaders/) (Documentation détaillée : [`invaders/README.md`](file:///invaders/README.md))
* **Fichiers sources** : [`invaders.asm`](file:///invaders/invaders.asm), [`invaders_data.asm`](file:///invaders/invaders_data.asm)
* **Mode graphique** : Haute Résolution (HGR 280×192) avec double page et page-flipping.
* **Moteur & Caractéristiques** :
  - 5 rangées d'aliens animés avec accélération progressive des pas de marche.
  - 4 bunkers destructibles avec dégradation réaliste des impacts de tirs.
  - Soucoupe volante mystère (*Mystery Saucer*) rapportant 50 à 300 points bonus.
  - Mode cinématique d'attraction (*Attract Mode*) et table des scores.

---

### 2. 🟩 Pipopipette (*Dots and Boxes*) — Le Fleuron
* **Dossier du projet** : [`pipopipette/`](file:///pipopipette/) (Documentation détaillée : [`pipopipette/README.md`](file:///pipopipette/README.md))
* **Fichiers sources** : [`pipopipette.asm`](file:///pipopipette/pipopipette.asm), [`fonttable.asm`](file:///pipopipette/fonttable.asm)
* **Mode graphique** : Haute Résolution (HGR 280×192) avec double tampon et page-flipping.
* **Moteur & Caractéristiques** :
  - Sélection de grille au lancement : **5×5**, **6×6** ou **7×7**.
  - Tracé de segments horizontaux et verticaux avec gestion des artefacts couleur NTSC.
  - Affichage HUD complet avec score en direct et police de caractères 8×8 personnalisée.
  - **IA Monaco Ver. 2** basée sur un algorithme Monte Carlo Tree Search (MCTS) avec barre de progression.
  - Cinématique d'adieu avec volet théâtral, iris zoom, fanfare Sol Majeur et retour propre au prompt `]` (`JMP $E003`).

---

### 3. 🎯 Duel d'Artillerie 6502 (*Artillery*)
* **Dossier du projet** : [`artillerie/`](file:///artillerie/) (Documentation complète : [`artillerie/artillerie.md`](file:///artillerie/artillerie.md))
* **Fichier source** : [`artillerie.asm`](file:///artillerie/artillerie.asm)
* **Mode graphique** : HGR 280×160 mixte (4 lignes de texte au bas de l'écran).
* **Moteur & Caractéristiques** :
  - **Physique balistique 24-bits** : Calcul sub-pixélique des coordonnées et vitesses avec gravité et vent dynamique.
  - **Relief procédural** généré par harmoniques de Fourier (Plaine, Colline, Montagne).
  - **Cratères géologiques dynamiques** déformant le relief en temps réel.
  - **Explosion cinématique en 6 étapes** et synthèse acoustique sur `$C030`.
* **Modes** : 1 Joueur contre Ordinateur (IA adaptative) ou Duel 2 Joueurs.

---

### 4. 🐦 Flappy Bird 6502
* **Dossier du projet** : [`flappy/`](file:///flappy/) (Documentation détaillée : [`flappy/README.md`](file:///flappy/README.md))
* **Fichiers sources** : [`flappy.asm`](file:///flappy/flappy.asm), [`flappy_data.asm`](file:///flappy/flappy_data.asm), [`build_flappy_assets.py`](file:///flappy/build_flappy_assets.py)
* **Mode graphique** : HGR 280×192 avec Double Buffering (Pages 1 & 2 `$2000`/`$4000`, implantation `$6000`).
* **Moteur & Caractéristiques** :
  - **Parallaxe 4 couches** : nuages, skyline urbain bleu avec fenêtres éclairées, buissons verts et bande d'herbe à chevrons diagonaux défilants.
  - **Physique & Animation fidèles** : physique 8.8 nerveuse, 3 tuyaux ombrés 3D à vitesse régulière, 6 poses masquées de l'oiseau, écrans Intro / *GET READY!* / *GAME OVER* avec médailles et sortie propre en BASIC via `ESC`.

---

### 5. 🐍 Anthologie Snake (4 Déclinaisons Assembleur 6502)
* **Dossier du projet** : [`snake/`](file:///snake/) (Documentation détaillée : [`snake/README.md`](file:///snake/README.md))
* **Fichiers sources** : [`snake-hgr.asm`](file:///snake/snake-hgr.asm), [`snake-gr.asm`](file:///snake/snake-gr.asm), [`snake-txt.asm`](file:///snake/snake-txt.asm), [`snake_kimi.asm`](file:///snake/snake_kimi.asm)
* **Script de compilation** : [`build.bat`](file:///snake/build.bat) & [`build_disk.py`](file:///snake/build_disk.py)
* **Déclinaisons complètes** :
  - **Snake HGR** : Haute Résolution 280×192, vitesse adaptative et formes personnalisées.
  - **Snake GR** : Basse Résolution (40×40 blocs) couleur avec bruitages dynamiques.
  - **Snake Texte** : Mode texte 40×24 avec adieu "SALUT L'ARTISTE!", compatible 100% avec l'Apple II de 1977.
  - **Snake Accélération (KIMI)** : Moteur nerveux avec accélération progressive et score BCD.
  - **Snake 2-Lignes** : Démonstration de compacité extrême en Applesoft BASIC ([`snake_2l.bas`](file:///snake/snake_2l.bas)).

---

### 6. 🏓 Apple Pong
* **Dossier du projet** : [`pong/`](file:///pong/) (Documentation détaillée : [`pong/README.md`](file:///pong/README.md))
* **Fichier source** : [`pong.asm`](file:///pong/pong.asm)
* **Mode graphique** : HGR 280×192 à 60 FPS sans bug ROM.
* **Caractéristiques** : Duel 1 Joueur vs Ordinateur ou 2 Joueurs. Support des paddles analogiques `$C064`/`$C065` et clavier.

---

### 7. 🚗 1000 Bornes 6502 (Adaptation Thomson MO5 1985)
* **Dossier du projet** : [`1000bornes/`](file:///1000bornes/) (Documentation détaillée : [`1000bornes/README.md`](file:///1000bornes/README.md))
* **Fichiers sources** : [`1000bornes.asm`](file:///1000bornes/1000bornes.asm), [`cards_gfx.asm`](file:///1000bornes/cards_gfx.asm)
* **Script de compilation** : [`build.bat`](file:///1000bornes/build.bat)
* **Mode graphique** : HGR 280×192 couleur (reproduction fidèle du tapis vert feutre, volets magenta et orange).
* **Moteur & Caractéristiques** :
  - **Fidélité historique intégrale** au jeu original MO5 de 1985 conçu par J.Y. Boucrot (Free Game Blot / Dujardin).
  - **Moteur de règles complet** : Les 110 cartes du jeu (Bornes 25 à 200, Attaques, Parades, Bottes, Coup-Fourré avec effet sonore et tour supplémentaire).
  - **Graphismes HGR soignés** : Dômes rouges sur toutes les bornes, feux tricolores avec voyants colorés, centrage parfait et lettres de repère.
  - **IA "Thomson" stratégique** : Gestion des priorités de pose de bottes, attaques directes, limitation 50 km/h et défausse intelligente.
  - **Affichage moderne des scores** : Chiffres haute lisibilité 14 scanlines et mention dynamique centrée `[Score] KMS`.

---

### 8. 🎼 Synthèse Polyphonique 2 Voix : Jukebox Apple II ($C030)
* **Dossier du projet** : [`musique/`](file:///musique/) (Documentation détaillée : [`musique/README.md`](file:///musique/README.md))
* **Fichiers sources** : [`bach.asm`](file:///musique/bach.asm), [`bach_duet_data.asm`](file:///musique/bach_duet_data.asm)
* **Mode d'affichage** : Mode Texte 40×24 avec visualiseur contrapuntique dynamique en temps réel.
* **Moteur & Caractéristiques** :
  - **Moteur Electric Duet de Paul Lutus (1981)** réimplanté en assembleur 6502 pur (boucle ultra-optimisée de 79 cycles, fréquence d'échantillonnage de 12,94 kHz).
  - **Multiplexage temporel (TDM) sans distorsion d'intermodulation** : deux voix indépendantes restituées avec une clarté cristalline sur le haut-parleur 1-bit `$C030`.
  - **Jukebox 4 titres au répertoire** :
    1. *J.S. Bach : Fugue No. 2 en Do mineur (BWV 847)* (*Le Clavecin bien tempéré I*, 154 événements contrapuntiques).
    2. *The Beatles : Hey Jude (1968)* (Paul McCartney - mélodie vocale, piano et refrain légendaire « Na-na-na »).
    3. *The Beatles : Let It Be (1970)* (Paul McCartney - accompagnement piano et chant).
    4. *The Beatles : I Want You (She's So Heavy) (1969)* (John Lennon - riff hypnotique 6/8 en Ré mineur et arpèges).
  - **Visualiseur dynamique 40×24** : Titres, voix actives, notes jouées en direct et tuyaux d'orgue animés.
  - **Contrôles interactifs** : Menu de sélection (`1` à `4`), interruption / retour au menu par n'importe quelle touche, et sortie propre vers DOS 3.3 (`Q`).

---
### 9. 🥧 Calculateur de $\pi$ en Streaming Sans Fin (Spigot LFT de Gibbons)
* **Dossier du projet** : [`pi/`](file:///pi/) (Documentation détaillée : [`pi/README.md`](file:///pi/README.md))
* **Version Apple II 6502** : [`pi.asm`](file:///pi/pi.asm) implanté en `$1000` (alloue dynamiquement 32 Ko de RAM de `$1000` à `$9000`), avec pause interactive sur toute touche et retour propre par `RTS` au menu `HELLO` sur `[ESC]`.
* **Version PC Moderne** : [`pi_stream.py`](file:///pi/pi_stream.py) & [`run_pi.bat`](file:///pi/run_pi.bat) exploitant **32 cœurs CPU** et le GPU **NVIDIA GeForce RTX 5080 (CUDA)** à **95%+ de charge**, générant jusqu'à 76 000 décimales/seconde avec cockpit télémétrique ANSI HUD, analyse spectrale d'entropie de Shannon et test statistique d'uniformité $\chi^2$.

---

### 10. 🎈 PANG! (Buster Bros Arcade 1989 HGR)
* **Dossier du projet** : [`pang!/`](file:///pang!/) (Documentation détaillée : [`pang!/README.md`](file:///pang!/README.md))
* **Fichiers sources** : [`pang.asm`](file:///pang!/pang.asm), [`pang_data.asm`](file:///pang!/pang_data.asm)
* **Mode graphique** : Haute Résolution HGR 280×192 avec Double Buffering (Pages 1 & 2), Dirty-Rectangles symétriques et 0 scintillement.
* **Moteur & Caractéristiques** :
  - **4 tailles de boules arcade** (Grosse, Moyenne, Petite, Très petite) avec scission physique en 2 lors des impacts.
  - **Rebonds anti-tunneling** précis au pixel près contre les murs bleus, le plafond et les plateformes surélevées.
  - **Grappin / Harpon vertical** avec câble animé, tête de pointeur, et son de tir synthétisé sur `$C030`.
  - **Échelles & Plateformes** : Navigation bidirectionnelle (haut/bas) avec tolérance naturelle, gel à l'arrêt sur les barreaux, pas de montée intempestive en marchant devant, et régénération automatique du décor après passage de grappin.
  - **Support Joystick Analogique & Clavier** : Détection sans faille des 4 directions (Gauche, Droite, Haut, Bas) et tir sur Boutons 0/1.

---

### 11. 🕵️ G.A.G. — Gang Anti-Gérard (Édition St-Joseph de Reims)
* **Dossier du projet** : [`gag/`](file:///gag/) (Documentation détaillée : [`gag/README.md`](file:///gag/README.md))
* **Générateur & Disquette** : [`build_gag.py`](file:///gag/build_gag.py) → [`gag.dsk`](file:///gag/gag.dsk)
* **Mode graphique** : HGR 280×160 mixte + 4 lignes texte (bascule plein écran texte 24 lignes via `[RETURN]`) et diaporama d'intro HGR double page.
* **Moteur & Caractéristiques** :
  - **10 salles & 5 intervenants** : refonte complète de l'aventure textuelle/graphique en français, avec sprites dynamiques 6502 (`SPRITE.BIN`) et compression LZ77+RLE (`LZ.BIN`).
  - **Diaporama aquarelle synchronisé** : `15` vues architecturales du collège St-Joseph rendues en lavis HGR, enchaînées au rythme de *Popcorn* (`MUSIC.BIN`).
  - **Parseur étendu (120 verbes / 120 noms) & vraie calculatrice** : opérations libres (`42*108`, `55/99`, `64+98`…), verbes autonomes et sauvegarde/chargement DOS 3.3 (`GAG.SAV`).

---

### 12. 🥬 Cabbage Patch Kids: Adventures in the Park (Konami / ColecoVision 1984)
* **Dossier du projet** : [`Cabbage Patch Kids - Adventure in Park/`](file:///Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/) (Documentation détaillée : [`Cabbage Patch Kids - Adventure in Park/README.md`](file:///Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/README.md))
* **Fichiers sources & Disquette** : [`cpk.asm`](file:///Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/cpk.asm) → [`CPK.DSK`](file:///Cabbage%20Patch%20Kids%20-%20Adventure%20in%20Park/CPK.DSK) & [`AI-ASM.DSK`](file:///AI-ASM.DSK)
* **Mode graphique** : Haute Résolution HGR NTSC 280×192 (cadrage fidèle 1:1 `224×192` centré) avec Double Buffering (Pages 1 & 2) et *Dirty Rectangles* zéro scintillement.
* **Moteur & Caractéristiques** :
  - **Fidélité visuelle ColecoVision restaurée** : 250 tuiles HGR dédupliquées sur les 3 tiers VRAM du TMS9918A (bornes cylindriques 3D colorées, ressorts en X, couchers de soleil avec montagnes vertes et prairies en perspective 3D, portail `"BABYLAND PARK"`, feu de camp animé) et 38 sprites masqués (cycle de marche d'Anna à 4 temps, chute horizontale animée, 4 visages expressifs du HUD).
  - **Physique & Gameplay Konami authentiques** : super-rebond de 88 pixels sur ressort permettant d'attraper la pomme bonus à 200 pts, bonus `+100 pts` de saut d'obstacles, distinction bitume / éclaboussure d'eau, modes 1 ou 2 joueurs (`1P / HI / 2P`) et *Skill 1–4*.
  - **Audio polyphonique 2 voix (*Electric Duet* sur `$C030`)** : fanfares Konami restituées à 2 voix indépendantes (79 cycles TDM) et musiques de stages impairs/pairs rythmées.
  - **Contrôles réactifs** : gestion clavier Apple //e *Any-Key-Down* (`$C010`), joystick analogique 2 axes et sortie propre vers DOS 3.3 via `[ESC]`.

---

## 🛠️ Boîte à Outils & Workflow Python

Le projet inclut une suite d'utilitaires Python pour faciliter le cycle de développement :

| Script | Rôle & Description |
| :--- | :--- |
| **`make_ai_asm.py`** | Recompile tous les jeux et génère l'image disquette unifiée amorçable [`AI-ASM.DSK`](file:///AI-ASM.DSK). |
| **`bas2dsk.py`** | Injecte des exécutables binaires (`.bin`) ou tokenise des scripts (`.bas`) dans une image DOS 3.3. |
| **`dsk2bas.py`** | Extrait et désassemble les programmes BASIC Applesoft d'une image disque. |
| **`list_cat.py`** | Analyse et affiche instantanément le catalogue DOS 3.3 d'une image disque. |

---

## 🚀 Compilation & Lancement

### 1. Prérequis
* Un assembleur 6502 moderne : **[64tass](https://tass64.sourceforge.net/)** (installé et accessible dans le PATH).
* **Python 3** pour l'injection disquette.
* Un émulateur Apple II : **AppleWin** (Windows), **LinApple** (Linux) ou **Virtual ][** (macOS).

### 2. Compiler un jeu en binaire
```bash
# Exemple avec Pipopipette (implanté en $6000) :
64tass -b pipopipette.asm -o pipopipette.bin

# Exemple avec Artillerie (implanté en $4000) :
64tass -b artillerie.asm -o artillerie.bin

# Exemple avec Flappy Bird (implanté en $6000) :
64tass -b flappy.asm -o flappy.bin
```

### 3. La Disquette Maître Unifiée : `AI-ASM.DSK`
Pour recompiler instantanément l'intégralité des jeux du projet et générer la disquette amorçable :
```bash
python make_ai_asm.py
```
Vérification du catalogue :
```bash
python list_cat.py AI-ASM.DSK
```

---

### 🎂 Disquette Spéciale Anniversaire : `ANNIVERSAIRE.DSK` (Autonome & Protégée)
Une disquette bootable spéciale créée comme cadeau surprise pour "Grand Frère" :
* **Dossier du projet** : [`anniversaire/`](file:///anniversaire/) (Documentation complète : [`anniversaire/README.md`](file:///anniversaire/README.md))
* **Fichier source** : [`anniversaire/birthday.asm`](file:///anniversaire/birthday.asm)
* **Génération** :
  ```bash
  python anniversaire/build_birthday_disk.py
  ```
* **Caractéristiques** :
  1. **Intro plein écran en GR couleur (40×48)** avec message `"BON ANNIV' GRAND FRERE !"` rendu en police 3×5 haute lisibilité.
  2. **Gâteau d'anniversaire animé** : 2 étages avec glaçage fraise/chocolat, bougies rayées, plat argenté et flammes vacillantes à 3 phases.
  3. **Animations festives & protection du décor** :
     - Pluie de confettis multicolores isolée strictement sur les marges latérales (`X=1..4` et `X=35..38`) pour **ne jamais effacer ni trouer le texte ou le gâteau**.
     - Rafraîchissement automatique de netteté du texte toutes les 64 frames.
     - Étoiles scintillantes aux angles de l'écran.
     - **Mélodie complète de "Joyeux Anniversaire"** (25 notes, 4 phrases musicales) sur le haut-parleur `$C030` avec animation rythmée entre chaque note.
  4. **Lancement instantané** : Dès qu'une touche est pressée, la musique se coupe instantanément et la disquette charge et lance immédiatement le jeu **Duel d'Artillerie** (`artillerie.bin`) à son point d'entrée `$4000`.
  5. **Touche Reset verrouillée** : Le vecteur Reset (`$03F2/$03F3` et `$03F4`) est verrouillé, rendant toute tentative d'interruption par Reset inopérante.
  6. **Disquette impénétrable (DOS Spécial)** :
     - La commande `CATALOG` est neutralisée dans la table DOS 3.3 (`?SYNTAX ERROR`).
     - Le jeu principal **Duel d'Artillerie** est stocké en secteurs bruts (Pistes 3..5) sans entrée au catalogue (100% invisible).
     - Fichiers système de démarrage verrouillés.

---

### 4. Jouer dans l'émulateur
Insérez l'image [`AI-ASM.DSK`](file:///AI-ASM.DSK) ou [`ANNIVERSAIRE.DSK`](file:///anniversaire/ANNIVERSAIRE.DSK) dans le lecteur 1 de votre émulateur :
- Un menu interactif démarre automatiquement au boot (`HELLO`) et vous permet de sélectionner n'importe quel jeu (`1` à `9`, `A`, `B`, `C`, `K`, `P`, `M`).
- Vous pouvez également lancer directement un jeu depuis le prompt Applesoft `]` :
```basic
BRUN INVADERS
BRUN FLAPPY
BRUN PONG
BRUN ARTILLERIE
BRUN PIPOPIPETTE
BRUN BORNES
BRUN SNAKE-HGR
BRUN SNAKE-GR
BRUN SNAKE-TXT
BRUN SNAKE-KIMI
BRUN SNAKE
RUN SNAKE_2L
BLOAD PI: CALL 4096
BRUN BACH
BRUN PANG
BRUN CPK
```

---

*Fait avec passion pour l'architecture 6502 et la formidable machine créée par Steve Wozniak !* 🍏✨