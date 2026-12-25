---
name: nes-stage-editing
description: >-
  Reusable ROM-hacking and image-to-NES workflow for rapidly replacing or redesigning
  Super Spike V'Ball stages on real NES MMC3 hardware. Use when modifying any stage
  scenery, extending the stage editor/converter, adding MMC3 CHR splits, relocating
  nametable RLE streams, or debugging crowd/POINT restoration glitches.
---

# Super Spike V'Ball — Édition rapide et fidèle des niveaux NES

Consulter [rom-map.md](./references/rom-map.md) pour les adresses exactes des descripteurs, banques libres, registres shadow MMC3 et routines Bank 10.

## 1. Lever les goulots d'étranglement ROM (réutilisable sur tous les terrains)
1. **Budget RLE nametable/attributs** :
   - *Option sans code (7/8 terrains de match)* : fusionner le bloc contigu des 6 flux exclusifs (~654–731 o) en un pool unique et mettre à jour les 4 pointeurs du descripteur 30 octets en Bank 2 (`$8071`) pour éliminer les *attribute fallbacks*.
   - *Option sans limite* : relocaliser les flux dans les banques PRG vides `7` (`0x0E000`) ou `11` (`0x16000`, 8 191 o libres chacune).
2. **Budget de tuiles CHR (Split IRQ MMC3 en HBlank)** :
   - Le jeu n’utilise pas l’IRQ MMC3 (`$FF81 → $FE2C` = `RTI`). Utiliser les 118 o libres en Bank 15 (`$FF84–$FFF9`) et l’ID de terrain RAM `$0507`.
   - Armer l’IRQ en NMI à la scanline `72`, échanger uniquement `R2/R3` en HBlank vers 2 banques CHR 1 Ko libres (`102, 103, 122–127`), puis **restaurer `$E6 → $8000`** avant `RTI`.
   - Donne **128 tuiles dédiées** au paysage (`y=0..8`) + **128 tuiles dédiées** à public/bannière/logos (`y=9..13`) sans toucher à `R4/R5` (terrain, filet, sprites, panneau `POINT`).
3. **Cohérence runtime (`POINT` et public)** :
   - Recopier systématiquement les tuiles et attributs finaux de `x=20..29, y=10..21` dans les tables de restauration post-`POINT` du terrain (Bank 10).
   - Pour le public (`PC=$9C67`, Bank 10, `y=9..11`), choisir par terrain via `$0507` : soit un strip 4×2 propre + attributs `16×16` multi-palettes (public animé conservé), soit un bypass conditionnel de `$9C67` (public libre pixel-exact).

## 2. Pipeline Image → NES haute fidélité
1. **Auto-alignement** : caler l’image source sur la géométrie native `392×240` du court/scoreboard (recherche de recadrage sous-pixellique) avant quantification.
2. **Rééchantillonnage net** : mixer `LANCZOS` et `NEAREST` selon le contraste local (préserve joints 1 px, `?`, mâts et contours noirs).
3. **Palettes & attributs `16×16`** : respecter la palette sol verrouillée (`Pal 1 = 0F, 30, 37, 27`) et pondérer la distance chromatiquement pour protéger les teintes saturées (rouge, vert, brique).
4. **Dictionnaire CHR par clustering itératif (Lloyd / K-Medoids)** : 8–10 itérations en espace d’erreur palette NES avec poids sur contours, logos et bannière (au lieu d’un glouton en 1 passe).

## 3. Vérification obligatoire
- Vérifier `attribute_fallbacks == 0` et décompression identique via le décodeur original `$8419`.
- Tester la ROM dans **FCEUX** : vue initiale, défilement caméra gauche/centre/droite, et après un `POINT` + cycle d’animation du public.
