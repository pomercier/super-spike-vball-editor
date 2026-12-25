# Rapport Gate 2 — Terrains et décors

**Gate 2 : PASS pour le périmètre sûr, avec limites matérielles documentées.** Arrêt avant phase 3. La source est intacte. Aucun décor expérimental ni nom temporaire dans la configuration principale.

## Audit et inventaire

13 sélections de terrain, 9 décors uniques. 6 terrains VS vérifiés non seulement dans le sélecteur, mais aussi en match; leur VRAM et leurs banques CHR correspondent aux terrains du tournoi (Las Vegas a une palette animée). Exercise atteint par menu; les stages avancés via la fixture RAM de Gate 1. Les 5 matchs mondiaux partagent Hawaii.

| Sélections RAM | Terrain | Banques BG 1K | Tuiles sûres incl. réserve | Palette sûre (indices) |
|---|---|---|---:|---|
| 0 | Daytona | 12,13,4,10 | 100 | aucune |
| 1 | New York | 14,15,4,10 | 101 | aucune |
| 2 | Chicago | 16,17,4,9 | 97 | 3 |
| 3 | Las Vegas | 18,19,4,9 | 109 | aucune (animée) |
| 4 | Los Angeles | 20,21,4,10 | 114 | 2,10,11 |
| 5–9 | Hawaii | 22,23,4,6 | 104 | aucune |
| 10 | US Navy | 24,25,4,5 | 104 | aucune |
| 11 | USSR | 26,27,4,11 | 108 | aucune |
| 12 | Exercise | 113,114,115,116 | 104 | aucune |

941 emplacements de tuiles (906 utilisés exclusivement dans la zone décorative, 35 non observés dans les nametables ou écritures PPUDATA et réservés). La sécurité est fondée sur les contextes et traces observés; ce n'est pas une preuve de tous les comportements possibles sur matériel réel. 522 cellules de 8×8 et 121 quadrants d'attribut 16×16 sûrs par décor. Caméra mesurée à 0, 72 et 136 pixels: zone visible totale 392×240. Deux nametables 256×240, soit canevas mémoire 512×240.

## Décompression et palettes

Le vrai décodeur CPU $8419 (banque PRG 2) est tracé. Les paquets courts RLE 01–3F (run) et 41–7F (littéral), paquets étendus 81–BF (run répété), C1–FF (bloc littéral répété), 00 lo hi (fin si hi=0, sinon chaîne) sont identifiés. Les cas de longueur nulle non observés sont refusés. Les sources/pointeurs PRG sont enregistrés dès l'entrée du décodeur. **26 673 écritures de tuiles/attributs de chargement comparées octet par octet aux écritures PPU effectives**, plus reconstruction des deux nametables finale identique à la VRAM pour les 13 stages. Les deux flux de sol communs (0x5E75/0x5F2F) ne sont pas modifiés. Chicago comporte 15 octets laissés à zéro; US Navy a un flux partiellement recouvert par le flux du bas. Ces cas sont gérés en ordre réel des écritures.

Les 16 indices de palette de fond sont corrélés avec les écritures CPU ED6F. Las Vegas possède 4 variantes observées, aux offsets PRG 0x1EE8B, 0x1EEFB, 0x1EF0B, 0x1EF1B. Les autres palettes ont une seule variante observée. Le mode sûr n'autorise que quatre indices ne touchant pas les pixels protégés : Chicago 3 et Los Angeles 2,10,11. Le fond universel et les couleurs impliquées dans terrain, scoreboard et zones de gameplay sont verrouillés. Palette NES entière documentée, mais libérer d'autres couleurs sans altération requiert une nouvelle stratégie de découplage des attributs.

## Noms

Les 6 noms de lieu de la configuration VS sont éditables, tables fixes à 0x1D5B8 + 12×i. DAYTONA possède un doublon initial confirmé à 0x7156. Une autre chaîne à 0x6F62 appartient à un écran de configuration alternatif (non observé dans les modes testés); non patchée par prudence. Les cinq labels de carte américaine utilisent une police en deux rangées de tuiles, offsets PRG validés dans les traces. Une réserve de 15 tuiles de la banque CHR31 inutilisées dans les écrans observés permet de dessiner des lettres supplémentaires avec une police originale 5×7; test QUEBEC confirmé à l'écran. Si trop de nouvelles lettres sont demandées simultanément, le build refuse le dépassement. DAYTONA limité à 7 caractères, autres noms limités par largeur réelle et max 11. Hawaii possède un titre CHR partagé par les 5 introductions mondiales, dont la portion lieu peut être remplacée par un label original. US Navy, USSR et Exercise n'ont pas de libellé de lieu indépendant; utiliser les équipes ou l'édition graphique des enseignes. Les inscriptions intégrées aux décors ne se réécrivent pas automatiquement lors du renommage (ex. L.A. sur la bannière).

## Édition

- `data/stages.json` : configuration éditable. Métadonnées de preuve miroir dans `workspace/stage_layout.json`.
- `assets/stages/<id>_ref.png` : référence panoramique locale; `_chr.png` : planche de slots sûrs; `_template.png` : canevas transparent 512×240; `_editable_mask.png` : masque; `_guide.png` : guide local.
- `tools/apply_stages.py` prend en charge le nom, les entrées de palette prouvées, les modes tile_swap (planche 128×128 ou overlay) et full_nametable (overlay 512×240 à transparence par tile).
- `tools/prepare_stage_image.py` prépare une image utilisateur à la dimension/région choisie et masque automatiquement les zones protégées. Le mode --check compile en mémoire et signale les dépassements.
- full_nametable quantifie chaque bloc, sélectionne une sous-palette lorsqu'un quadrant est entièrement éditable, alloue/déduplique les tuiles et recomprime les segments RLE à taille exacte. Recomposition des deux pages après modification vérifiée. Budget déterministe : pas de relocalisation ni de création de banques. Toute image trop complexe ou incompatible est refusée clairement plutôt que de corrompre la ROM.

## Tests et preuves

1. Démo phase2 : LOS ANGELES → NANTES (menu + carte), HAWAII → QUEBEC (VS + titre), changement de palette et bloc de 4 tuiles CHR à Los Angeles. 230 octets modifiés; 0 pixel protégé changé.
2. Démo police : DAYTONA → QUEBEC (menu + carte), 74 octets modifiés.
3. Démo nametable : une tuile Daytona, 1 octet PRG.
4. Démo import image originale géométrique 16×16 Chicago : 234 octets, catégories stage_nametable + stage_chr.
5. Démo tous les 9 décors : 144 octets CHR; captures aux 3 positions de caméra, 0 pixel protégé modifié sur 45 comparaisons.
6. 15 tests phase 2 + 11 tests phase 1 = 26 réussis. IPS vérifiés par réapplication. Les tests FCEUX vérifient le runtime observé, pas une certification matérielle NES.

Preuves : `build/screenshots/phase2_reference.png`, `build/screenshots/phase2_comparison.png`, `build/test_phase2_report.txt`, `build/test_phase1_regression.txt`, `build/phase2_demo/diff_report.json`, captures p2_stage_*/p2_demo_*/p2_all_* et traces/savestates correspondants. Source SHA-256 inchangé. Build par défaut 0 octet modifié.

## Checkpoint suivant

L'utilisateur choisit les noms et images originaux. Les exemples ne sont pas appliqués au build principal. Phase 3 carte non entamée. L'étude de faisabilité Web est `PLAN_EDITEUR_WEB.md` : hébergement statique et conversion locale, nom/terrain/décor/affiliations, puis carte après Gate 3. Pas de publication de page ou de ROM.
