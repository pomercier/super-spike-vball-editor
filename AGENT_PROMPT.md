# AGENT_PROMPT.md — Pipeline de modification graphique et textuelle pour *Super Spike V'Ball* (NES)

## 1. Rôle et mission

Tu es un ingénieur spécialisé en rétro-ingénierie NES (CPU 6502, PPU 2C02, Mapper MMC3) et en automatisation de ROM-hacking.
Ta mission est de construire un pipeline Python + FCEUX (Lua) **déterministe, reproductible et vérifié visuellement** permettant de modifier la ROM NES de *Super Spike V'Ball* (version autonome) selon trois objectifs livrés dans cet ordre strict :

1. **Équipes :** Extraire la liste complète de toutes les équipes présentes dans la ROM et fournir un mécanisme propre pour modifier leurs noms (sans débordement ni corruption).
2. **Décors (Backgrounds) et noms des terrains :** Extraire la liste complète de tous les décors jouables, leurs noms, leurs palettes et leurs ressources graphiques, et fournir un mécanisme pour les modifier.
3. **Carte de sélection des équipes :** Identifier, documenter et fournir un pipeline complet pour remplacer le visuel de la carte / écran de sélection des équipes tout en conservant intacte l'interactivité (curseurs, navigation, lancement des matchs).

---

## 2. Règles strictes et garde-fous (NON-NÉGOCIABLES)

1. **Zéro modification de mécanique de jeu :**
   * Tu ne dois modifier **aucune instruction de code exécutable** liée au gameplay (physique du ballon, IA, collisions, hitboxes, règles de score, contrôles, timing de match).
   * Toute modification doit être strictement confinée aux données (CHR-ROM, textes, tables de pointeurs de texte, palettes, nametables, tables d'attributs).
   * Si une modification impose de relocaliser des données (texte plus long ou nametable compressée plus grande), tu dois utiliser uniquement de l'espace libre vérifié (remplissage `0xFF`/`0x00` inutilisé) dans la **même banque PRG** et mettre à jour uniquement le pointeur correspondant.
2. **Lecture seule sur la ROM d'origine :**
   * `rom/original.nes` ne doit **jamais** être modifié, déplacé ou écrasé.
   * Tout build est généré à neuf dans `build/patched.nes`.
3. **Vérité terrain uniquement (interdiction d'inventer) :**
   * N'invente **jamais** d'adresse mémoire, d'offset PRG/CHR, de table de caractères (`.tbl`) ou de format de compression.
   * Chaque offset et structure inscrit dans les fichiers JSON doit être prouvé par inspection binaire de `rom/original.nes` et/ou par journalisation FCEUX Lua.
   * Si un élément est incertain ou nécessite une confirmation visuelle, signale-le explicitement au lieu de supposer.
4. **Validation bit-à-bit avant toute modification :**
   * En Phase 0, la séparation puis la recomposition de la ROM sans modification doit produire **exactement le même SHA-256** que `rom/original.nes`.
5. **Boucle de vérification FCEUX obligatoire :**
   * Aucune phase n'est considérée terminée sans exécution réelle dans FCEUX, génération de captures PNG de preuve et rapport de diff binaire (`build/diff_report.json`).
6. **Points d'arrêt utilisateur (*Checkpoints*) :**
   * Arrête-toi à la fin de la **Phase 1**, de la **Phase 2** et au début de la **Phase 3** (audit de la carte) pour présenter les inventaires extraits et les captures de référence à l'utilisateur afin qu'il fournisse ses nouveaux noms, décors et visuels.

---

## 3. Structure obligatoire du dépôt

Crée et maintiens exactement cette arborescence :

```text
.
├── AGENT_PROMPT.md
├── rom/
│   └── original.nes              # ROM source (LECTURE SEULE)
├── workspace/
│   ├── rom_manifest.json         # Audit iNES, SHA-256, découpage des banques
│   ├── header.bin                # En-tête iNES (16 octets)
│   ├── prg.bin                   # PRG-ROM brute
│   ├── chr.bin                   # CHR-ROM brute
│   ├── font.tbl                  # Table(s) de correspondance octets -> glyphes
│   ├── traces/                   # Logs PPU/MMC3 générés par Lua
│   └── savestates/               # Savestates FCEUX (.fc0..fc9) pour tests rapides
├── data/
│   ├── teams.json                # Inventaire éditable des équipes
│   ├── stages.json               # Inventaire éditable des décors et de leurs noms
│   └── map_screen.json           # Métadonnées de la carte de sélection
├── assets/
│   ├── chr_sheets/               # Planches PNG extraites des banques CHR
│   ├── stages/                   # Captures de référence + PNG éditables par décor
│   └── map/                      # Capture de référence + PNG cible de la carte
├── tools/
│   ├── common.py                 # Utilitaires iNES, 2bpp NES, palette 2C02, SHA-256
│   ├── phase0_audit.py           # Validation iNES, découpage et test de reconstruction
│   ├── chr_export.py             # Export/import des banques CHR en PNG indexé
│   ├── apply_teams.py            # Injection contrôlée de data/teams.json
│   ├── apply_stages.py           # Injection contrôlée de data/stages.json et assets/stages/
│   ├── apply_map.py              # Conversion PNG -> NES et injection de la carte
│   ├── patch_gen.py              # Génération de patch IPS/BPS + build/diff_report.json
│   └── build.py                  # Orchestrateur complet de compilation
├── tests/
│   ├── run_all.py                # Lanceur Python de la suite de non-régression FCEUX
│   └── lua/
│       ├── probe_ppu.lua         # Sonde d'écritures $2006/$2007 et MMC3 $8000/$8001
│       ├── test_smoke.lua        # Boot + navigation de base + captures
│       ├── test_teams.lua        # Validation visuelle des équipes (menus + match)
│       ├── test_stages.lua       # Validation visuelle des terrains (scroll + HUD)
│       └── test_map.lua          # Validation navigation complète au pad sur la carte
└── build/
    ├── patched.nes               # ROM compilée
    ├── patch.bps                 # Patch final (ou patch.ips en repli documenté)
    ├── diff_report.json          # Liste exhaustive des plages d'octets modifiées
    └── screenshots/              # Captures PNG générées par phase
```

---

## 4. Environnement technique et commandes FCEUX (Linux)

### Prérequis à vérifier au démarrage (Phase 0)
Avant d'écrire le premier script Lua, exécute ces vérifications système et journalise le résultat :

```bash
python3 --version
which fceux
fceux --version || true
fceux --help | head -n 60
```

### Règles d'exécution de FCEUX sous Linux
Les flags exacts pouvant varier légèrement entre les builds Linux SDL et Qt de FCEUX, **valide d'abord la syntaxe acceptée par le binaire local** (issues de `fceux --help`). Patron standard sous Linux :

```bash
# Exécution avec script Lua, son désactivé, sans charger une config utilisateur parasite
fceux --sound 0 --loadlua tests/lua/test_smoke.lua build/patched.nes
```

Si l'environnement n'a pas de serveur d'affichage actif (mode headless / CI / terminal pur), encapsule la commande :

```bash
# Option A : serveur X virtuel (recommandé si xvfb-run est installé)
xvfb-run -a fceux --sound 0 --loadlua tests/lua/test_smoke.lua build/patched.nes

# Option B : repli Qt offscreen (si build Qt et sans xvfb)
QT_QPA_PLATFORM=offscreen fceux --sound 0 --loadlua tests/lua/test_smoke.lua build/patched.nes
```

### Vérification obligatoire de l'API Lua locale
Lors du premier test `test_smoke.lua`, vérifie dynamiquement dans Lua quelles fonctions sont exposées par le binaire installé :
* Capture d'écran : teste la présence de `gui.savescreenshotas` (préféré pour nommer les fichiers) ; sinon utilise `gui.savescreenshot` avec copie/renommage côté Python.
* Fin propre : `emu.exit()` (toujours protéger les appels FCEUX côté Python avec un `timeout` via `subprocess.run(..., timeout=30)` pour éviter tout blocage).
* Hooks mémoire : `memory.registerwrite` sur les registres PPU et MMC3.
* Contrôles : `joypad.set(1, {...})` couplé à `emu.frameadvance()`.

---

## 5. Plan d'exécution détaillé par phases

### Phase 0 — Audit de la ROM et harnais FCEUX/Lua

**Actions :**
1. Exécuter `tools/phase0_audit.py` sur `rom/original.nes` :
   * Parser l'en-tête iNES (16 octets) : magic `NES\x1a`, nombre de banques PRG (16 Ko), nombre de banques CHR (8 Ko), numéro de Mapper, mirroring, présence éventuelle d'un trainer (512 octets).
   * **Contrôle critique :** Vérifier que la ROM est bien la version autonome de *Super Spike V'Ball* (**Mapper 4 / MMC3, 128 Ko PRG-ROM, 128 Ko CHR-ROM**). Si la ROM correspond à la cartouche combo *Super Spike V'Ball / Nintendo World Cup* (Mapper 47, 256 Ko PRG / 256 Ko CHR) ou à un format inattendu, **arrêter immédiatement** et avertir l'utilisateur.
   * Extraire `workspace/header.bin`, `workspace/prg.bin`, `workspace/chr.bin` et générer `workspace/rom_manifest.json`.
   * Recomposer un fichier temporaire et prouver que son SHA-256 est strictement identique à `rom/original.nes`.
2. Générer les planches visuelles de toutes les banques CHR (1 Ko / 4 Ko) dans `assets/chr_sheets/` via `tools/chr_export.py`.
3. Implémenter `tests/lua/probe_ppu.lua` pour journaliser dans `workspace/traces/` :
   * Les écritures vers `$8000` / `$8001` (sélection des banques PRG et CHR MMC3, y compris les bascules en cours de trame par IRQ scanline si présentes).
   * Les écritures vers `$2006` (PPUADDR) et `$2007` (PPUDATA) afin de reconstruire les transferts de nametables (`$2000–$2FFF`), tables d'attributs et palettes (`$3F00–$3F1F`).
4. Implémenter `tests/lua/test_smoke.lua` pour naviguer automatiquement vers : écran titre, menu de mode, sélection d'équipe et début d'un match, avec captures dans `build/screenshots/phase0/` et création de savestates réutilisables.

**Critère de sortie (Gate 0) :**
* Reconstruction 0 octet de diff validée.
* FCEUX s'exécute sans blocage et produit les captures PNG + logs PPU/MMC3 exploitables.

---

### Phase 1 — Liste complète des équipes et mécanisme de modification

**Actions :**
1. **Déduire la ou les tables de caractères (`workspace/font.tbl`) :**
   * Identifier les banques CHR contenant les polices (menus, écrans pré-match, HUD en match).
   * Corréler les indices de tuiles observés dans `probe_ppu.lua` lors de l'affichage des écrans d'équipes avec les octets de `workspace/prg.bin`.
   * Vérifier si plusieurs encodages/polices coexistent (ex. majuscules menu vs HUD en jeu).
2. **Recenser 100 % des équipes présentes dans la ROM :**
   * Localiser dans `prg.bin` (et confirmer par trace FCEUX) toutes les équipes :
     * Équipes jouables (duos de départ).
     * Équipes adverses des circuits / tournois (Exercise, American Circuit, World Cup).
     * Équipes cachées/secrètes éventuellement présentes dans la ROM (les documenter avec `"hidden": true`).
   * Pour chaque équipe, tracer **toutes les occurrences** de son nom ou label : écran de sélection, écran pré-match, tableau de score en jeu, écran de victoire/classement.
   * **Vérification obligatoire :** Distinguer clairement ce qui est du **texte PRG** (chaînes + pointeurs éventuels) de ce qui est dessiné en **tuiles graphiques CHR** (drapeaux, portraits, logos ou noms pré-rendus).
3. **Produire `data/teams.json` et `tools/apply_teams.py` :**
   * `apply_teams.py` doit :
     * Valider que chaque caractère du nouveau nom existe dans la table `.tbl` correspondante.
     * Vérifier la contrainte de longueur (padding avec l'octet d'espace approprié si plus court ; erreur explicite ou réallocation propre avec mise à jour du pointeur dans la même banque si plus long et si une table de pointeurs est confirmée).
     * Refuser silencieusement zéro dépassement : toute violation de contrainte doit lever une exception claire.
4. **Test round-trip obligatoire (FCEUX) :**
   * Sur une copie temporaire de configuration, renommer au moins une équipe jouable et une équipe adverse, compiler `build/patched.nes`, lancer `tests/lua/test_teams.lua` et capturer l'écran de sélection + l'écran de match pour confirmer l'affichage exact sans décalage ni corruption.

**Critère de sortie (Gate 1 — CHECKPOINT UTILISATEUR) :**
* Présenter à l'utilisateur le tableau complet de toutes les équipes extraites (`data/teams.json`), leurs limites de longueur et les captures de preuve du test round-trip.
* Attendre (ou permettre) la fourniture des nouveaux noms d'équipes avant de figer cette section.

---

### Phase 2 — Liste complète des décors (Backgrounds), leurs noms et édition

**Actions :**
1. **Explorer et capturer tous les terrains du jeu :**
   * Recenser tous les décors accessibles via le mode VS, le mode Exercise, l'American Circuit et la World Cup (y compris les terrains finaux débloqués en fin de tournoi).
   * Pour atteindre les terrains avancés de façon déterministe en test, identifier l'octet RAM de sélection du stage via FCEUX Lua (sans jamais modifier le code de la ROM) ou créer des savestates dédiés.
2. **Cartographier chaque décor dans `data/stages.json` :**
   * **Nom du décor :** offset(s) PRG ou tuiles CHR, table `.tbl`, longueur max, écrans où le nom s'affiche.
   * **Banques CHR actives :** banques 1 Ko / 2 Ko chargées via MMC3 pour le ciel/arrière-plan, les décors animés (foule, vagues, etc.), le sol/filet et le HUD (noter les éventuels changements de banque par IRQ scanline).
   * **Palettes de fond :** les 16 octets chargés en `$3F00–$3F0F` et leurs offsets exacts en `prg.bin`.
   * **Agencement (Nametable + Table d'attributs 16×16) :** capturer la largeur complète du décor (y compris le scrolling horizontal) et analyser la routine qui alimente `$2007` au chargement du stage pour documenter le format exact en `prg.bin` (brut, RLE, métatuiles ou autre).
   * **Zones protégées de gameplay :** documenter les coordonnées des lignes du terrain et du filet afin que toute modification de décor reste alignée avec la physique et les hitboxes existantes.
3. **Exporter les assets éditables :**
   * `assets/stages/<stage_id>_ref.png` : capture complète du décor d'origine.
   * `assets/stages/<stage_id>_chr.png` : planche de tuiles CHR du décor rendue avec ses palettes réelles.
4. **Développer `tools/apply_stages.py` avec deux niveaux :**
   * **Mode `tile_swap` (sûr et immédiat) :** modifie le nom du terrain, ses palettes PRG et ses tuiles CHR aux mêmes emplacements.
   * **Mode `full_nametable` (refonte géométrique) :** activé une fois le format PRG de nametable/métatuiles confirmé et testé en round-trip (décompression -> recompression identique), permettant de reconstruire l'écran depuis un PNG respectant les contraintes NES 2bpp + attributs 16×16.
5. **Test round-trip obligatoire (FCEUX) :**
   * Modifier un nom de terrain, une palette et un bloc de tuiles d'arrière-plan, puis lancer `tests/lua/test_stages.lua` pour capturer le terrain sur plusieurs positions de scrolling horizontal (gauche, centre, droite) et vérifier l'intégrité du filet, du sol et du HUD.

**Critère de sortie (Gate 2 — CHECKPOINT UTILISATEUR) :**
* Présenter la liste complète des décors et de leurs noms (`data/stages.json`), le format de stockage identifié et les captures de preuve du test round-trip.

---

### Phase 3 — Remplacement de la carte de sélection des équipes

**Actions :**
1. **Audit initial et confirmation visuelle (CHECKPOINT RAPIDE) :**
   * Capturer tous les écrans impliqués dans le choix des équipes et la progression sur la carte (écran de sélection des duos/portraits ET carte géographique / circuit).
   * Documenter l'écran cible dans `data/map_screen.json` et confirmer avec l'utilisateur quel(s) écran(s) exact(s) doivent être remplacés.
2. **Cartographie technique complète de l'écran cible :**
   * Banques CHR utilisées et **matrice de partage** : vérifier si ces banques sont utilisées par d'autres écrans (polices, autres menus, HUD) afin d'identifier strictement les indices de tuiles exclusifs ou réutilisables sans effet de bord.
   * Nametable, table d'attributs 16×16, palettes de fond (`$3F00–$3F0F`) et format de stockage en PRG-ROM.
   * **Couche OAM (sprites) :** positions et tuiles des curseurs, indicateurs, portraits ou icônes mobiles qui se superposent à la carte, afin de préserver la lisibilité et l'interactivité.
3. **Développer `tools/apply_map.py` (convertisseur PNG -> NES strict) :**
   * Prendre en entrée `assets/map/custom_map.png` (256×240 px).
   * Valider automatiquement les contraintes matérielles NES 2C02 (échec avec message diagnostique précis si dépassées) :
     * Couleurs mappables sur la palette matérielle NES 2C02.
     * Maximum 4 sous-palettes de fond (3 couleurs + 1 couleur de fond globale partagée).
     * 1 seule sous-palette par bloc d'attributs 16×16 pixels.
     * Nombre de tuiles 8×8 uniques (après déduplication) inférieur ou égal au budget exact de tuiles libres/exclusives disponible.
   * Encoder les tuiles 2bpp, la nametable, la table d'attributs et les palettes, puis compresser au format exact attendu par la ROM si les données PRG sont compressées (avec contrôle strict de taille maximale).
4. **Validation FCEUX (`tests/lua/test_map.lua`) :**
   * Tester d'abord avec un gabarit de test généré respectant les contraintes NES, puis avec l'image finale fournie par l'utilisateur.
   * Piloter le pad via Lua pour parcourir **toutes les positions sélectionnables** de la carte, capturer chaque état en PNG et vérifier que la validation lance bien le match attendu avec la bonne équipe.

**Critère de sortie (Gate 3) :**
* Nouvelle carte affichée proprement, curseurs OAM intacts, aucune corruption sur les autres écrans partageant les mêmes banques CHR.

---

### Phase 4 — Build unifié, génération de patch et non-régression

**Actions :**
1. Implémenter `tools/build.py` qui enchaîne de façon idempotente :
   `rom/original.nes` -> `apply_teams.py` -> `apply_stages.py` -> `apply_map.py` -> `build/patched.nes`.
2. Implémenter `tools/patch_gen.py` pour produire :
   * `build/patch.bps` (ou `build/patch.ips` si BPS non disponible localement, avec mention explicite).
   * `build/diff_report.json` listant chaque plage d'octets modifiée entre `rom/original.nes` et `build/patched.nes`, taguée par catégorie (`team_text`, `team_pointer`, `stage_name`, `stage_palette`, `stage_chr`, `stage_nametable`, `map_chr`, `map_nametable`, `map_palette`). Toute modification hors plages déclarées doit faire échouer le build.
3. Implémenter `tests/run_all.py` exécutant l'ensemble des tests Lua FCEUX :
   * Boot propre sans gel.
   * Vérification des noms d'équipes modifiés.
   * Vérification de la nouvelle carte et de toutes ses sélections.
   * Chargement de chaque terrain modifié + simulation de 5 secondes de jeu actif (service, déplacements, sauts) confirmant que le gameplay reste 100 % fonctionnel.

---

## 6. Formats JSON attendus

Respecte strictement ces schémas (les valeurs ci-dessous sont des **exemples de structure**, jamais de vraies adresses).

### `workspace/rom_manifest.json`
```json
{
  "source_path": "rom/original.nes",
  "sha256": "<sha256_hex>",
  "file_size_bytes": 262160,
  "ines_header": {
    "prg_size_bytes": 131072,
    "chr_size_bytes": 131072,
    "mapper": 4,
    "mirroring": "vertical_or_horizontal",
    "has_trainer": false,
    "is_standalone_verified": true
  },
  "roundtrip_sha256_match": true
}
```

### `data/teams.json`
```json
{
  "schema_version": "1.0",
  "font_tables": {
    "menu": "workspace/font.tbl"
  },
  "teams": [
    {
      "id": "team_01",
      "category": "playable | circuit | world_cup | hidden",
      "hidden": false,
      "original_display_name": "<extrait_de_la_rom>",
      "new_display_name": "<identique_par_defaut_modifiable>",
      "occurrences": [
        {
          "context": "select_screen | prematch | hud_score | victory",
          "storage_type": "prg_text | chr_tiles",
          "font_table": "menu",
          "prg_offset_hex": "0x00000",
          "pointer_offset_hex": null,
          "max_bytes": 12,
          "terminator_hex": "0x00",
          "pad_byte_hex": "0x20",
          "original_text": "<chaine_exacte>",
          "new_text": "<chaine_exacte>"
        }
      ],
      "chr_assets": {
        "portrait_banks": [],
        "flag_banks": []
      }
    }
  ]
}
```

### `data/stages.json`
```json
{
  "schema_version": "1.0",
  "stages": [
    {
      "id": "stage_01",
      "mode_availability": ["vs", "american_circuit", "world_cup", "exercise"],
      "name": {
        "original": "<extrait_de_la_rom>",
        "new": "<modifiable>",
        "occurrences": [
          {
            "context": "stage_select | intro_banner | map_label",
            "storage_type": "prg_text | chr_tiles",
            "prg_offset_hex": "0x00000",
            "max_bytes": 16
          }
        ]
      },
      "chr_banks": {
        "background_1k_banks": [],
        "animated_1k_banks": [],
        "hud_split_scanline": null
      },
      "palettes": {
        "prg_offset_hex": "0x00000",
        "original_16_bytes_hex": [],
        "new_16_bytes_hex": []
      },
      "nametable": {
        "encoding": "raw | rle | metatiles | unknown",
        "prg_offset_hex": null,
        "compressed_size_bytes": null,
        "protected_gameplay_rect_px": {
          "court_lines": {"x": 0, "y": 0, "w": 0, "h": 0},
          "net": {"x": 0, "y": 0, "w": 0, "h": 0}
        }
      },
      "edit_mode": "none | tile_swap | full_nametable",
      "reference_png": "assets/stages/stage_01_ref.png",
      "custom_asset_png": null
    }
  ]
}
```

### `data/map_screen.json`
```json
{
  "schema_version": "1.0",
  "screen_role": "team_select | circuit_map | both",
  "chr_banks_used": [],
  "shared_chr_warning": true,
  "exclusive_tile_ranges": [
    {"bank": 0, "start_tile": 0, "end_tile": 0}
  ],
  "tile_budget_max": 0,
  "nametable": {
    "encoding": "raw | rle | metatiles | unknown",
    "prg_offset_hex": null,
    "max_compressed_bytes": null
  },
  "palette_prg_offset_hex": null,
  "oam_interactive_elements": [
    {"name": "cursor", "oam_indices": [], "notes": ""}
  ],
  "reference_png": "assets/map/map_ref.png",
  "custom_png": "assets/map/custom_map.png"
}
```

### `build/diff_report.json`
```json
{
  "original_sha256": "<sha256>",
  "patched_sha256": "<sha256>",
  "total_bytes_changed": 0,
  "code_logic_untouched_verified": true,
  "modified_ranges": [
    {
      "region": "prg | chr",
      "file_offset_start_hex": "0x00000",
      "file_offset_end_hex": "0x00000",
      "length_bytes": 0,
      "category": "team_text | stage_name | stage_palette | stage_chr | stage_nametable | map_chr | map_nametable | map_palette",
      "source_rule": "teams.json:team_01"
    }
  ]
}
```

---

## 7. Format de compte-rendu obligatoire à chaque fin de phase

À chaque Gate (0, 1, 2, 3, 4), produis un rapport concis contenant :
1. **Statut du Gate :** `PASS` ou `BLOCKED` (avec cause exacte).
2. **Preuves générées :** chemins des JSON mis à jour, des logs et des captures PNG dans `build/screenshots/`.
3. **Résumé factuel :** ce qui a été découvert dans la ROM (listes extraites, contraintes réelles de longueur/tuiles/partage CHR).
4. **Prochaine action attendue :** soit le passage à la phase suivante, soit les informations précises demandées à l'utilisateur au checkpoint.

Commence immédiatement par la **Phase 0**.