---
description: Garde-fous matériels NES (MMC3/2C02) et qualité pour le ROM hacking Super Spike V'Ball.
---

# Règles du projet — Super Spike V'Ball (NES)

## Compatibilité matérielle réelle & mécanique de jeu
- **Mécanique 100 % préservée** : les modifications moteur sont autorisées pour le rendu des décors, mais ne doivent jamais altérer la physique de balle, les contrôles, l’IA, le score, l’audio ou le déroulement des matchs.
- **Vraie NES physique (MMC3 / PPU 2C02) obligatoire** :
  - Ne jamais faire de swap de palette mid-frame (coupe `$2001` et corrompt les sprites/joueurs/balle sur matériel réel).
  - Tout handler IRQ scanline MMC3 doit restaurer le registre shadow `$E6` dans `$8000` avant `RTI` afin d’éviter toute race condition avec les bank-switches du thread principal.
  - Utiliser uniquement des banques CHR/PRG prouvées libres sans casser la structure iNES / Mapper 4.

## Qualité visuelle & validation
- Ne jamais considérer un décor comme valide s’il présente des `attribute_fallbacks`, une troncature RLE de bannière/logo, un désalignement sur la grille `8×8`/`16×16` ou une corruption de ligne de transition (ex. `y=8..9`).
- Toujours valider visuellement la ROM générée dans **FCEUX** en 3 temps : chargement initial, défilement caméra (gauche/centre/droite) et état post-`POINT` + tick d’animation du public.
