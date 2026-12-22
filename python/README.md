# 🐍 Python //e — Interpréteur Python 100 % Assembleur 6502 pour Apple //e

Un interpréteur **Python** complet, écrit **intégralement en assembleur 6502 pur** (`64tass`), avec **REPL interactif**, **éditeur plein écran 40×24**, **7 démos intégrées**, **types `dict` et `tuple`**, **extensions matérielles Apple //e** (graphismes Lo-Res & Hi-Res 280×192, son `$C030`, clavier temps réel, `peek`/`poke`, `rnd`) et **sauvegarde/chargement DOS 3.3** (`.PY`).

> 📦 **Taille du binaire** : **Bank 0** `5 746` o (`$0800–$1E71`) + **Bank 1** `15 230` o (`$4000–$7B7D`) + **Language Card Bank 2** `2 751` o (`$D000–$DABF`) — **`HGR Page 1` (`$2000–$3FFF`, 8 Ko) 100 % libre** sous DOS 3.3 (`$9600`), compatible **Apple //e** 64 Ko avec Language Card (standard sur tout //e).

---

## 🚀 Lancer sur Apple //e ou AppleWin

1. Ouvrez l'image disquette bootable [`PYTHON.DSK`](file:///c:/Users/baco/Documents/Dev/Apple2/python/PYTHON.DSK) dans le lecteur 1 d'**AppleWin** (ou sur un vrai Apple //e).
2. Le programme `HELLO` charge et lance automatiquement `BRUN PYTHON`.
3. Vous arrivez directement sur l'invite `>>> ` (majuscules **et** minuscules gérées nativement sur Apple //e).

### Recompiler / régénérer la disquette

```bat
cd python
build.bat
```
Ou manuellement :
```bash
python build_disk.py
```

---

## 🖥️ Commandes du REPL (`>>> `)

Le mode interactif exécute immédiatement toute expression ou instruction Python. Lorsqu'une ligne se termine par `:`, l'invite passe automatiquement en `... ` pour saisir un bloc multi-lignes (validez avec une ligne vide pour exécuter).

| Commande | Action |
| :--- | :--- |
| `edit` | Ouvre l'**éditeur plein écran 40×24** sur le programme en mémoire |
| `run` | Exécute le programme présent dans le buffer (`$7B80–$81FF`) |
| `list` | Affiche le programme avec les numéros de ligne |
| `new` | Efface le programme et réinitialise les variables/le heap |
| `demos` | Liste les 7 démos intégrées |
| `demo N` | Charge la démo `1` à `7` dans l'éditeur/buffer |
| `save NOM` | Sauvegarde `NOM.PY` sur la disquette DOS 3.3 (`BSAVE ... ,A$7B80`) |
| `load NOM` | Charge `NOM.PY` depuis la disquette DOS 3.3 (`BLOAD ... ,A$7B80`) |
| `cat` | Affiche le catalogue DOS 3.3 |
| `mem` | Affiche l'utilisation mémoire (code source, heap libre, variables) |
| `help` | Aide rapide directement sur l'Apple //e |
| `quit` / `exit` | Retour propre vers DOS 3.3 (`]`) |

Trois programmes sont pré-enregistrés sur `PYTHON.DSK` :
- `load BONJOUR` puis `run`
- `load CARRES` puis `run`
- `load TETRIS` puis `run` (**Tetris Lo-Res 10×19** : `A`/`D` ou flèches `←`/`→`, `W`/flèche `↑` rotation, flèche `↓`/`S`/`Espace` chute directe, `Q` quitter)

---

## ✏️ Éditeur plein écran (`edit`)

Conçu spécialement pour l'écran 40×24 de l'Apple //e :

- **Barre de statut inversée** en haut : numéro de ligne `L:courante/total` et colonne `C:col`.
- **Numéros de ligne** dans la marge gauche (`01: `), défilement vertical et horizontal automatique.
- **Auto-indentation Python** : appuyer sur `RETURN` recopie l'indentation courante et ajoute **+2 espaces** après `:`.

| Touche | Action |
| :--- | :--- |
| `Flèches Haut / Bas / Gauche / Droite` | Déplacer le curseur |
| `RETURN` | Couper la ligne (avec auto-indentation) |
| `DEL` | Effacer le caractère à gauche (fusionne avec la ligne précédente en col 0) |
| `Ctrl-G` | Effacer le caractère sous le curseur (*Suppr* / fusionne avec la ligne suivante en fin de ligne) |
| `TAB` | Insérer 2 espaces |
| `Ctrl-D` / `Ctrl-Y` | Supprimer la ligne courante (`Ctrl-K` = flèche Haut sur Apple //e) |
| `Ctrl-R` | Lancer immédiatement le programme (puis touche pour revenir) |
| `ESC` ou `Ctrl-X` | Revenir au REPL `>>> ` (en conservant le programme) |

---

## 🧩 Sous-ensemble Python supporté

- **Types** :
  - `int` : **entiers signés 24 bits** (`-8 388 608` à `+8 388 607`)
  - `str` : chaînes avec échappements `\n`, `\t`, `\r`, `\\`, `\'`, `\"`
  - `bool` : `True`, `False`
  - `list` : listes dynamiques `[a, b, c]` (jusqu'à 63 éléments par liste)
  - `tuple` : tuples immuables `()`, `(x,)`, `(a, b, ...)` (égalité structurelle, utilisables comme clés de `dict`)
  - `dict` : dictionnaires `{k: v, ...}` (jusqu'à 31 paires, redimensionnement auto, clés immuables uniquement)
  - `None` et `range`
- **Opérateurs** (précédence Python 3 exacte via *precedence climbing*) :
  - Arithmétique : `+`, `-`, `*`, `/`, `//` (*floor div* Python), `%` (modulo Python), `**` (associatif à droite), unaires `+`, `-`, `~`
  - Bit à bit : `&`, `|`, `^`, `<<`, `>>`
  - Littéraux : décimal, hexadécimal `0x...`, binaire `0b...`
  - Chaînes/listes/tuples : concaténation `+`, répétition `"ab" * 3`, indexation (y compris négative `s[-1]`), *slicing* `x[a:b]`, `[:b]`, `[a:]`
  - Dictionnaires : accès `d[k]`, affectation/insertion `d[k] = v`, test d'appartenance `k in d` (`KeyError` si clé absente)
  - Comparaisons & logique : `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `not in`, `and`, `or` (avec **court-circuit**), `not`
- **Structures de contrôle** (indentation réelle) :
  - `if` / `elif` / `else` (imbriquables)
  - `while` avec `break` et `continue`
  - `for x in ...` sur `range(...)` (1, 2 ou 3 arguments, pas négatif), chaînes, listes, tuples et clés de dictionnaires
  - `def nom(p1, p2, ...):` avec **variables locales**, **récursivité** (31 niveaux) et `return`
  - `global x`, `pass`, assignations augmentées `+=`, `-=`, `*=`, `//=`, `%=`, affectation `a[i] = val` et `d[k] = val`
  - Commentaires `# ...`, instructions multiples séparées par `;`
  - Interruption propre par `Ctrl-C` (`KeyboardInterrupt`)
- **Fonctions intégrées (builtins)** :
  - `print(..., sep=..., end=...)`, `input(prompt)`
  - `len`, `range`, `int`, `str`, `bool`, `abs`, `min`, `max`, `sum`, `pow`
  - `chr`, `ord`, `hex`, `bin`, `type`, `list`, `tuple`, `dict`
- **Méthodes** :
  - Listes : `.append(v)`, `.pop()`, `.pop(i)`, `.clear()`
  - Dictionnaires : `.get(k[, def])`, `.pop(k[, def])`, `.keys()`, `.values()`, `.clear()`
  - Chaînes : `.upper()`, `.lower()`
- **Extensions matérielles Apple //e** :
  - `cls()` / `home()` : effacer l'écran texte
  - `gr()` / `text()` : basculer entre Lo-Res 40×40 couleur et texte 40×24
  - `color(c)` / `plot(x, y)` / `plot(x, y, w, h)` : dessiner un pixel ou un rectangle plein en Lo-Res (`c` = 0..15, `x,y` = 0..39)
  - `hgr()` / `hgr(1)` : activer **Hi-Res 280×160 mixte** (`0`) ou **280×192 plein écran** (`1`)
  - `hcolor(c)` : couleur Hi-Res (`0..7` : noir, vert, violet, blanc, noir2, orange, bleu, blanc2)
  - `hplot(x, y)` / `hplot(x1, y1, x2, y2)` / `hline(x1, y1, x2, y2)` : pixel ou segment Bresenham 280×192
  - `hclear([c])` : effacer la page HGR 1 (noir ou couleur `0..7`)
  - `htab(x)` / `vtab(y)` : positionner le curseur texte (`x`=1..40, `y`=1..24)
  - `peek(addr)` / `poke(addr, val)` / `poke(addr, val, n)` : lire/écrire (ou remplir `n` octets) en mémoire Apple //e
  - `beep()` / `tone(periode, duree)` : synthèse sonore sur `$C030`
  - `key()` : lecture clavier non bloquante (0 si aucune touche, sinon ASCII)
  - `wait(n)` : temporisation ROM `$FCA8`
  - `rnd(n)` / `rnd(a, b)` : entier aléatoire `0..n-1` ou `a..b` inclusif (LFSR Galois 24 bits primitif, 24 décalages/appel + entropie clavier Apple //e `$4E/$4F`)
- **Messages d'erreur clairs avec numéro de ligne** : `SyntaxError`, `NameError`, `TypeError`, `IndexError`, `KeyError`, `ZeroDivisionError`, `ValueError`, `OverflowError`, `MemoryError`, `RecursionError`, `KeyboardInterrupt`.

---

## 🎮 Les 7 démos intégrées

| Commande | Nom | Ce qu'elle montre |
| :--- | :--- | :--- |
| `demo 1` | `hello` | `input()`, `print()`, boucle `for` |
| `demo 2` | `fibo` | Suite de Fibonacci récursive (`def fib(n):`) |
| `demo 3` | `primes` | Nombres premiers `< 100` (25 trouvés) avec `list.append()` |
| `demo 4` | `fizzbuzz` | FizzBuzz 1..20 (`if`/`elif`/`else`, `%`) |
| `demo 5` | `guess` | Jeu du nombre mystère (`rnd`, `while`, `input`) |
| `demo 6` | `art` | Spirale animée en couleurs **Lo-Res** + musique `$C030` |
| `demo 7` | `hgr` | Étoile géométrique **Hi-Res 280×192** en 6 couleurs (`hplot`) |

---

## 🏗️ Architecture & Carte mémoire

| Fichier | Rôle |
| :--- | :--- |
| `python.asm` | Point d'entrée, REPL multi-lignes, commandes, gestion d'erreurs |
| `defs.asm` | Constantes, Zero Page (sûre sous DOS 3.3), carte mémoire RAM |
| `io.asm` | Écran/clavier Apple //e maj/min, formatage décimal/hex/bin, pont DOS 3.3 |
| `math24.asm` | Arithmétique signée 24 bits, *floor div* Python, `**`, bitwise, LFSR |
| `heap.asm` | Valeurs taguées 4 octets, pile, variables scopées + `global`, listes/chaînes |
| `lexer.asm` | Lexer Python (commentaires, échappements, `0x`/`0b`, mots-clés, opérateurs) |
| `expr.asm` | Évaluateur *precedence climbing*, indexation, *slicing*, méthodes, appels |
| `exec.asm` | Exécuteur de blocs par indentation, `for`/`while`/`if`/`def`/`return`/`break` |
| `builtins.asm` | Builtins Python + extensions matérielles Apple //e + méthodes |
| `hgr.asm` | Moteur Hi-Res 280×192 (`$2000–$3FFF`, 6 couleurs NTSC, Bresenham) |
| `editor.asm` | Éditeur plein écran 40×24 avec auto-indentation |
| `demos.asm` / `pydata.asm` | Accesseur Language Card Bank 2 (`$C080/$C082/$C083`) + 7 démos, bannière, aide et messages d'erreur (`$D000–$DABF`) |
| `tetris.py` | Jeu Tetris complet en Python //e (`10×19`, cadre gris en U, prévisualisation, score/niveau, `1 655` o) |
| `build_disk.py` / `build.bat` | Assemblage `64tass` + création de `PYTHON.DSK` bootable (Bank 0 + Bank 1 + LC) |
| `test_python.py` | Émulateur 6502 (avec simulation LC Bank 2) + suite automatisée (39/39 tests PASS) |

### Carte RAM (Apple //e 64 Ko + DOS 3.3, HGR Page 1 libre)

```text
$0050-$00DF  Zero Page interpréteur (évite $20-$4F utilisé par Monitor/DOS)
$0800-$1E71  Bank 0 : PYTHON (python, io, math24, editor, hgr, demos) — 5 746 o
$1E80-$1FFF  Buffers REPL (192 o), ligne (128 o), conversions (64 o)
$2000-$3FFF  *** HGR PAGE 1 (8 192 o, 100 % LIBRE pour 280×192!) ***
$4000-$7B7D  Bank 1 : PYCORE (heap, lexer, expr, exec, builtins) — 15 230 o
$7B80-$81FF  Buffer programme source Python (1 664 o)
$8200-$85FF  Table des variables SoA (128 slots × 8 octets)
$8600-$86FF  Pool de noms variables/fonctions (256 o, libéré au return)
$8700-$87AF  Table des fonctions def (16 fonctions)
$87C0-$8BFF  Heap chaînes / listes / tuples / dicts / ranges (1 088 o)
$8C00-$8FFF  Pile d'appels récursifs (32 niveaux + pagination pile 6502)
$9000-$90FF  Pile de valeurs (64 entrées SoA)
$9100-$92FF  Piles de blocs (32, isolées via blk_base) et boucles FOR (16)
$9300-$94FF  Banques de pagination pile matérielle 6502 (2 × 256 o)
$9500-$95FF  Zone de travail (arguments, commandes DOS)
$9600-$BFFF  DOS 3.3 (intact)
$D000-$DABF  Language Card Bank 2 : PYDATA (démos, bannière, aide, erreurs) — 2 751 o
```

---

## ✅ Tests automatisés

```bash
python test_python.py
```
Vérifie 39 suites de tests directement sur les binaires `python.bin` et `pydata.bin` compilés via un émulateur 6502 intégré (`39 PASS, 0 FAIL`).
