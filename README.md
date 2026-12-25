# Super Spike V'Ball — pipeline local d'édition

**Checkpoint 3 : équipes, terrains, carte, portraits et illustrations validés dans FCEUX. Éditeur Web local V0.3 disponible.** La phase 4 (livraison finale/publication) reste à réaliser.

## Démarrage

Source : `rom/original.nes` (copie en lecture seule, identique à `original.nes` laissé à son emplacement initial). Ne pas écraser ces deux fichiers. Aucun fichier ROM original n'est à publier.

```bash
python3 tools/phase0_audit.py
python3 tools/chr_export.py
python3 tests/run_all.py
python3 tools/build.py
python3 tests/test_phase1.py
```

FCEUX 2.8.1 est utilisé avec un dossier de configuration isolé, Qt offscreen et SDL dummy; `SPIKE_XVFB=1` permet de retenter Xvfb si l'environnement le supporte.

Pour reproduire intégralement les traces et la démo de la phase 1 (sans écraser une configuration éditée) :

```bash
python3 tests/reproduce_phase1.py
```

## Modifier les noms

Éditer uniquement les champs suivants dans `data/teams.json` :

- `teams[].new_display_name` : pour un duo, conserver le séparateur exact ` / ` (ex. `PIERRE / MARC`); pour un adversaire, saisir le nouveau nom.
- `teams[].occurrences[].new_text` : alternative aux champs de nom du duo; pour un adversaire mondial, l'occurrence `context: victory` définit séparément son abréviation (1–3 lettres A–Z). Une valeur contradictoire avec new_display_name est refusée.
- `affiliations[].new_text` et `new_abbreviation` : nom de l'État (A–Z et espaces, 14 caractères), et abréviation d'équipe (2 lettres). Les adversaires du circuit américain pointent vers cette même table et peuvent être renommés via leur new_display_name. Pour leur abréviation, utiliser l'affiliation liée.

Les limites des noms des duos sont conservatrices. Les adversaires en grand lettrage utilisent les glyphes CHR originaux vérifiés; `allowed_characters` et `max_tile_columns` sont autoritaires. Un libellé peut être refusé même si sa largeur est acceptable, car le flux RLE doit conserver exactement sa taille. Aucun agrandissement/relocalisation. Les accents sont refusés.

```bash
python3 tools/build.py
```

Le build repart toujours de la source et produit `build/patched.nes`, `build/patch.ips` (IPS de repli, vérifié par réapplication) et `build/diff_report.json`. Si une contrainte est violée, aucun nouveau build n'est produit.

Le patch d'exemple et sa configuration sont isolés dans `build/phase1_demo/`; la configuration principale et le build courant restent inchangés jusqu'au choix des noms définitifs.

## Preuves et audit

- Rapport : `RAPPORT_PHASE_1.md`.
- Inventaire : `data/teams.json`. Métadonnées prouvées dans `workspace/team_layout.json` (ne pas éditer).
- Planche d'inventaire : `build/screenshots/phase1_reference.png`.
- Planche des exemples avant/après : `build/screenshots/phase1_demo_comparison.png`.
- Journal des tests : `build/test_phase1_report.txt`.
- `workspace/traces/*_ppu.csv` : écritures PPU/MMC3 et registres CPU. Le champ ppu_candidate est une reconstruction des adresses (le dump VRAM direct fait foi).
- `workspace/savestates/*.fc2` : véritables états FCEUX persistants.

Les sondes de sélection de stage et de score sont exclusivement dans le harnais de test Lua. Elles ne modifient jamais la ROM; elles permettent d'atteindre les écrans avancés et d'observer le véritable code du jeu.


## Phase 2 — terrains, palettes et images

Consulter `RAPPORT_PHASE_2.md`, `PLAN_EDITEUR_WEB.md` et `data/stages.json`.

- Renommer via `stages[].name.new` : vérifier les limites (les labels spéciaux n'ont pas de nom de lieu indépendant).
- Éditer seulement les indices présents dans `palettes.editable_indices` via `new_16_bytes_hex`.
- Mode `tile_swap` : copier la planche `assets/stages/<id>_chr.png`, éditer les emplacements sûrs, renseigner `tile_sheet_png`.
- Mode `full_nametable` : fournir un overlay PNG 512×240, transparent hors des tuiles à modifier; renseigner `custom_asset_png`. Voir les guides et masques.

Exemple d'import original (choisir un chemin de sortie inexistant) :

```bash
python3 tools/prepare_stage_image.py chicago mon_image.png assets/stages/mon_chicago.png --region 16 16 64 64 --check
```

Le programme adapte l'image, masque les zones verrouillées et vérifie le budget du build en mémoire. Le résultat doit ensuite être référencé dans data/stages.json; la ROM n'est pas modifiée par la préparation. `python3 tools/build.py` assemble ensuite équipes + terrains depuis la source. Aucun code exécutable modifié.

Tests : `python3 tests/test_phase2.py`. Reproduction par `python3 tests/reproduce_phase2.py` (réutilise les configurations de démonstration et les PNG originaux générés, sans modifier les paramètres utilisateur). FCEUX, pas de validation sur console réelle.


## Phase 3 — SPIKE STUDIO

Lancer depuis le terminal utilisateur (hors sandbox) :

```bash
./launch_editor.sh
```

Puis ouvrir http://127.0.0.1:8766. Voir `web_editor/README.md` et `RAPPORT_PHASE_3.md`.
`data/map_screen.json` permet aussi la compilation CLI via `python3 tools/build.py`.
Les templates PNG sont dans `assets/map/`; la preuve combinée est dans `build/phase3_combined/`.
Tests : `python3 tests/test_phase3.py` et `python3 tests/test_web_editor.py`.
