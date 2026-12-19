# Apple II DSK Viewer (Extension Antigravity IDE)

Extension locale pour inspecter automatiquement les images disquettes Apple II (`.dsk`, `.do`, `.po` — DOS 3.3 et ProDOS) d'un simple clic dans Antigravity IDE.

Elle réutilise le moteur d'analyse de [`list_cat.py`](../../list_cat.py) (copié dans `scripts/list_cat.py` pour rester autonome quel que soit le dossier ouvert).

## Fonctionnalités

- **Catalogue & Aperçu** : tableau filtrable et triable + aperçu instantané selon le type (Applesoft BASIC, Integer BASIC, Source S-C Assembler, Texte Apple II, Répertoire ProDOS, Désassemblage 6502, Hex Dump, Chaînes ASCII, Image HGR 280×192 couleur / vert phosphore).
- **Export** : export binaire brut, export texte décodé/désassemblé, copie presse-papiers et export rapport JSON.
- **Carte VTOC / Bitmap interactive** : survol pour identifier le secteur/bloc et son fichier propriétaire, clic pour ouvrir le fichier, surbrillance des secteurs de données et listes T/S du fichier sélectionné.
- **Diagnostic & Mémoire 64 Ko** : vérification VTOC/Bitmap ↔ catalogue (doublons, chevauchements, orphelins, erreurs T/S, alertes `>$9600`) + visualisation graphique des zones de chargement par rapport à HGR1 (`$2000`), HGR2 (`$4000`), DOS 3.3 (`$9600`) et I/O (`$C000`).
- **Infos techniques** : métadonnées VTOC / volume ProDOS, secteur de boot (hex + chaînes détectées), répartition par type de fichier.
- **Actions rapides** : auto-rafraîchissement si la disquette change sur disque, ouverture dans `list_cat.py --interface` (Tkinter), lancement dans AppleWin (`rpwa2.emulator.path` ou `apple2DskViewer.appleWinPath`).

## Reconstruction & Réinstallation

```powershell
python build_vsix.py
antigravity-ide --install-extension apple2-dsk-viewer-1.0.0.vsix --force
```
