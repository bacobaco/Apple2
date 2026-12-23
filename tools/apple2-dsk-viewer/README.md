# Apple II DSK Viewer (Extension Antigravity IDE v2.0.0)

Extension locale pour inspecter automatiquement les images disquettes Apple II (`.dsk`, `.do`, `.po`, `.d13`, `.2mg`, `.hdv`, `.img`, `.nib`, `.woz` — DOS 3.3, DOS 3.2, ProDOS, Apple Pascal et Brut/Protégé) d'un simple clic dans Antigravity IDE.

Elle réutilise le moteur d'analyse de [`list_cat.py`](../../list_cat.py) enrichi par [`disk_forensics.py`](scripts/disk_forensics.py).

## Fonctionnalités

- **Multi-formats universel** : conteneurs `RAW`, `2IMG` (en-tête & commentaire), `NIB` (décodage GCR 6-et-2 / 5-et-3), `WOZ1`/`WOZ2` (flux bitstream, `INFO`, `TMAP`, `TRKS`, `META`, rapport GCR par piste), `DiskCopy 4.2`, ainsi que les systèmes de fichiers `DOS 3.3`, `DOS 3.2 (13 sect.)`, `ProDOS`, `Apple Pascal` et un repli `Brut / Custom`.
- **Catalogue & Aperçu enrichi** : tableau filtrable et triable + aperçu instantané (Applesoft BASIC, Integer BASIC, Source S-C Assembler, Texte Apple II, Répertoire ProDOS, Désassemblage 6502, Hex Dump, Chaînes ASCII, Image HGR 280×192) + **Empreinte 6502** (appels ROM/I/O/Hardware Apple II détectés, CRC32, entropie, slack disque, dates/permissions ProDOS).
- **Explorateur Secteurs / Blocs & Recherche Globale** : inspection directe de n'importe quelle piste/secteur (`Txx/Syy`) ou bloc (`Bxxxx`) — décodage structurel automatique (VTOC, Catalogue, T/S List, Répertoire ProDOS), Hex+ASCII, désassemblage 6502 avec adresse de base réglable — et **recherche texte Apple II (bit 7) ou hexadécimale sur toute la disquette**.
- **Carte VTOC / Bitmap interactive** : détection en violet des secteurs/blocs **libres mais non-vides (données fantômes/cachées)**, clic sur n'importe quelle case pour inspecter le fichier ou ouvrir le secteur brut dans l'Explorateur.
- **Diagnostic, Analyse DOS & Mémoire 64 Ko** : vérification VTOC/Bitmap ↔ catalogue, détection du programme lancé au boot (`HELLO`), variante DOS, commandes DOS absentes/neutralisées, secteurs cachés/orphelins cliquables et carte mémoire 64 Ko.
- **Infos techniques** : empreintes (`CRC32`, `MD5`, `SHA-256`), métadonnées conteneur (`WOZ META/INFO`, `2IMG`, table GCR par piste), VTOC/ProDOS et **désassemblage 6502 complet du secteur de boot (`$0800`)**.

## Reconstruction & Réinstallation

```powershell
python build_vsix.py
antigravity-ide --install-extension apple2-dsk-viewer-2.0.0.vsix --force
```
