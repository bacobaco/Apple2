# G.A.G. — Gang Anti-Gérard (Édition St-Joseph de Reims)

Jeu d'aventure graphique et textuelle en français pour **Apple II+ / Apple //e** (DOS 3.3, HGR 280×160 mixte + 4 lignes texte, bascule texte 24 lignes par `[RETURN]`).

Refonte complète de l'aventure originale [`extracted/GAG2022.bas`](extracted/GAG2022.bas) avec scénario d'enquête étendu à 10 salles, 5 intervenants, sprites dynamiques 6502, analyseur syntaxique enrichi (120 verbes / 120 noms, deux compléments), vraie calculatrice de poche intégrée et synthétiseur musical 6502 (*Popcorn*).

---

## Démarrage rapide

1. Ouvrir [`gag.dsk`](gag.dsk) dans **AppleWin** (ou tout émulateur Apple //e, lecteur 1).
2. Booter la disquette : `HELLO` lance `INTRO` (`GAG.PIC` avec barre de préchargement des 15 photos en RAM 128K, puis musique continue *Popcorn* et diaporama aquarelle HGR `PH1.PIC`..`PH15.PIC` en double page `$2000`/`$4000` **sans aucune coupure sonore** grâce à la décompression LZ77 entrelacée dans les silences staccato ; fallback 64K automatique ; appuyer sur une touche à tout moment pour lancer `GAG`).
3. Commandes de base :
   - **Déplacements** : `N`, `S`, `E`, `O` (ou `ALLER ...`, `REVENIR` / `RETOUR`)
   - **Actions** : `EXAMINER`, `FOUILLER`, `LIRE`, `PRENDRE`, `OUVRIR`, `TAPER <CODE>`, `PARLER` (`BONJOUR`, `SALUT`, `MERCI`), `ACHETER`, `DONNER ... A ...`, `CALCULER`, `SIFFLER`, `LANCER`, `DISTRAIRE`, `VERSER ... DANS ...`, `TUER`
   - **Calculatrice** *(dès qu'elle est dans votre sac)* : tapez directement n'importe quelle opération (`42*108`, `55/99`, `64+98`, avec ou sans `CALCULER` / `CALC` devant), ou `CALCULER CODE` pour le digicode du labo (`4536`)
   - **Verbes en 1 mot** : `DANSER`, `CHANTER`, `RIRE`, `FUMER`, `DORMIR`, `BOIRE`, `MANGER`, `SAUTER`, `PLEURER`, `PENSER`, `SIFFLER`, `BONJOUR`…
   - **Système** : `AIDE` (ou `?`), `I` (`INVENTAIRE` / `SAC`), `[RETURN]` (bascule vue HGR / texte 24 lignes)
   - **Sauvegarde sur la disquette DOS 3.3 courante (`gag.dsk`)** : `SAUVER` / `SAVE` (`GAG.SAV`) ou `SAUVER <NOM>` (`<NOM>.SAV`), puis `CHARGER` / `LOAD` / `CHARGER <NOM>`

---

## Architecture du dossier

- [`build_gag.py`](build_gag.py) : générateur complet de la disquette (assembleurs 6502 intégrés, rendu HGR + sprites Pillow, conversion aquarelle OpenCV des photos, compression LZ77+RLE, compactage/tokenisation Applesoft BASIC et écriture DOS 3.3).
- [`gag.dsk`](gag.dsk) : image disquette bootable prête à l'emploi (`33` fichiers, `534` secteurs occupés / `26` libres).
- [`photos/`](photos/) : `15` photos des bâtiments de Saint-Joseph de Reims converties en `PH1.PIC`..`PH15.PIC` sur la disquette.
- [`extracted/`](extracted/) : extraction des sources historiques (`GAG2022.bas`, `GAG.bas`, `HELLO.bas`, `FID.bas`).

### Reconstruction et vérification

```powershell
python gag/build_gag.py
python list_cat.py gag/gag.dsk -d --check
```

> **Note** : sous Windows, si `gag.dsk` est monté dans AppleWin, éjectez la disquette dans l'émulateur avant de relancer `build_gag.py`.

---

## Carte mémoire Apple II (64 Ko / DOS 3.3)

| Plage RAM | Fichier | Taille | Rôle |
| --- | --- | --- | --- |
| `$0300–$039A` | `LZ.BIN` | `155 o` | Décompresseur LZ77 + RLE 6502 (`$1360` -> `$2000` via `CALL 768`, ou `$6000` -> `$2000/$4000` via `CALL 784`) |
| `$0800–$1348` | `SPRITE.BIN` | `2 889 o` | Blitter HGR 6502 pour `12` sprites dynamiques (`CALL 2048`, chargé par `GAG`) |
| `$0E00–$11F2` | `SLIDE.BIN` | `1 011 o` | Moteur 6502 diaporama 128K sans coupure (`Aux RAM` + `LC1/LC2` + `Main` + décompression LZ entrelacée dans les silences de *Popcorn*, chargé par `INTRO`) |
| `$1360–$194F` | `*.PIC` | `max 1 519 o` | Scènes compressées (`GAG.PIC` + `ROOM1.PIC`..`ROOM10.PIC`) |
| `$1980–$1FEF` | `MUSIC.BIN` | `1 648 o` | Synthétiseur 6502 pulse 25% (*Popcorn* + mode diaporama synchronisé + anim HGR + SFX, `CALL 6528`) |
| `$2000–$3FFF` | Page HGR 1 | `8 192 o` | Mémoire vidéo haute résolution (Page 1) |
| `$4001–$8CA1` | `GAG` | `19 616 o` | Programme principal Applesoft BASIC compacté (`TXTTAB=$4001` sous `HIMEM=$9600`) |
| `$6000–$95FF` | `PH*.PIC` | `3,1–5,4 Ko` | Buffer de chargement du diaporama `INTRO` (`PH1.PIC`..`PH15.PIC` vers HGR Page 1 & 2) |

---

## Lieux et intervenants

- **10 salles (`R=1..10`)** :
  1. `Équipe Six` (`N` Permanence, `O` Fenêtre, `E` Couloir)
  2. `Fenêtre du 1er étage` (vue plongeante sur le préau, Lucas et Gros Klaus en contrebas)
  3. `Couloir 1ère Division` (`O` Équipe Six, `E` Loge, `S` Cour, `N` Salle 108)
  4. `Loge de Mme Michu` (conciergerie et vestiaire)
  5. `Cour & Préau` (`N` Couloir, `E` Aile des Sciences)
  6. `Salle 108` (classe d'anglais de Gérard, accessible avec le passe)
  7. `Aile des Sciences` (sas devant le labo, gardé par Gros Klaus)
  8. `Labo de Chimie` (paillasse, réactifs et coffre blindé à digicode)
  9. `Permanence` (tenue par Francis Perrin)
  10. `Victoire !` (fin du jeu)
- **5 personnages** : Francis Perrin, Mme Michu, Lucas, Gros Klaus et Gérard.

<details>
<summary>Solution complète (spoilers)</summary>

1. Dans l'**Équipe Six (`R=1`)**, examiner les tables ou le sol (`EXAMINER SOL`) et ramasser la pièce (`PRENDRE PIECE`).
2. Aller au nord (`N`) en **Permanence (`R=9`)** et acheter la photo à Francis (`ACHETER PHOTO`).
3. Lire le dos de la photo (`LIRE PHOTO`) pour trouver le code du casier 14 (`357`).
4. Retourner au **Couloir (`R=3`)** : lire le panneau (`LIRE PANNEAU`) pour noter la **Salle 108** et l'obligation de porter une **blouse blanche** au labo, puis déverrouiller le casier (`TAPER 357`) et prendre la calculatrice et les cigarettes.
5. Aller à l'est (`E`) dans la **Loge de Mme Michu (`R=4`)**, lui parler (`PARLER MICHU` ou `108`) puis prendre la blouse (`PRENDRE BLOUSE`).
6. Descendre dans la **Cour (`R=5`)** : fouiller le cartable (`FOUILLER CARTABLE`), ramasser le carnet et le pétard, lire le carnet (`LIRE CARNET`) et utiliser la calculatrice (`CALCULER` -> `108 x 42 = 4536`).
7. Donner les cigarettes à Lucas (`DONNER CIGARETTES A LUCAS`) pour obtenir le passe de la salle 108.
8. Remonter devant la **Fenêtre (`R=2`)** et lancer le pétard (`LANCER PETARD`) : Lucas attire Gros Klaus loin du labo.
9. Traverser l'**Aile des Sciences (`R=7`)** en blouse blanche vers le **Labo (`R=8`)**, ouvrir le coffre (`TAPER 4536`) et prendre la fiole (`PRENDRE FIOLE`).
10. Entrer en **Salle 108 (`R=6`)**, distraire Gérard avec Lucas (`DISTRAIRE GERARD`) puis verser la fiole dans sa tasse (`VERSER FIOLE DANS TASSE`).

</details>

