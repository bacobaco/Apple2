# 🐦 Flappy Bird 6502 pour Apple II

Adaptation fidèle en **Assembleur 6502 pur** du classique Flappy Bird, optimisée pour le mode Haute Résolution (HGR 280×192) de l'Apple II avec double buffering, parallaxe 4 couches et synthèse sonore `$C030`.

---

## 📁 Contenu du dossier

| Fichier | Description |
| :--- | :--- |
| [`flappy.asm`](file:///flappy.asm) | **Flappy Bird Authentic Arcade** : Double buffering HGR (`$2000`/`$4000`), parallaxe 4 couches, physique sub-pixélique 8.8, audio `$C030` et écrans Intro / Get Ready / Game Over (implantation `$6000`) |
| [`flappy_data.asm`](file:///flappy_data.asm) | Données graphiques HGR NTSC pré-décalées générées par [`build_flappy_assets.py`](file:///build_flappy_assets.py) |
| [`build_flappy_assets.py`](file:///build_flappy_assets.py) | Générateur d'assets HGR NTSC (sprites masqués, tuyaux 3D, parallaxe, médailles, police) |
| [`flappy.bin`](file:///flappy.bin) | Binaire assemblé de Flappy Bird (`$6000`) |
| [`build.bat`](file:///build.bat) | Script de génération d'assets, compilation et injection automatique dans `AI-ASM.DSK` |

---

## 🕹️ Caractéristiques

- **Mode Haute Résolution (HGR 280×192) Double Buffering** : Rendu sur Pages 1 (`$2000`) et 2 (`$4000`) sans aucun scintillement, avec cadence régulière constante sur 0, 1, 2 ou 3 tuyaux.
- **Décor parallaxe 4 couches** :
  - **1/16×** : Banc de nuages d'horizon et nuage d'altitude.
  - **1/8×** : Skyline urbain bleu avec fenêtres éclairées.
  - **1/4×** : Buissons verts vallonnés.
  - **1× (vitesse des tuyaux)** : Bande d'herbe à chevrons diagonaux défilants + terre sablée.
- **Physique & Animation fidèles à l'original** : Physique 8.8 nerveuse, 3 tuyaux espacés régulièrement (`GAP_H = 40`), 6 poses masquées de l'oiseau (3 phases de battement d'ailes, vol plané, piqué 45° et chute verticale 90°).
- **Audio synthétisé sur `$C030`** : Battement d'ailes ascendant (*fwoop*), carillon de score **Si5 → Mi6**, choc LFSR (*hit*), sifflement de chute (*die*), transitions (*swoosh*) et fanfare nouveau record.
- **Cycle complet d'arcade** : Écran d'introduction animé, écran *GET READY!*, chute après collision avec flash d'impact, et carte *GAME OVER* avec médailles (Bronze / Argent / Or / Platine) et badge `NEW!`.

---

## ⌨️ Commandes

| Touche | Action |
| :--- | :--- |
| **Barre d'espace / Entrée / Bouton manette** | Battre des ailes / Lancer / Rejouer |
| **ESC** | Quitter proprement vers le prompt Applesoft BASIC (`$03D0`) |

---

## 🔨 Compilation & Lancement

```cmd
build.bat
```
Dans l'émulateur avec [`AI-ASM.DSK`](file:///../AI-ASM.DSK) :
```basic
BRUN FLAPPY
```
