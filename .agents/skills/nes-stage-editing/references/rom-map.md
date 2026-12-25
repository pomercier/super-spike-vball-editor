# Super Spike V'Ball — Carte ROM réutilisable (Niveaux & MMC3)

## Descripteurs de terrains (Bank 2, table `$8071`, stride 30 o)
Format : `[R2, R3, R4, R5, pal_id]`, puis 6 entrées `(ppu_le16, cpu_le16)` pour `$2000, $21C0($9E75), $23C0, $2400, $25C0($9F2F), $27C0`, terminées par `$FF`.

| ID | Terrain | Adresse | CHR `[R2,R3,R4,R5]` | Pool RLE exclusif | Contigu |
|---:|---|---|---|---|---|
| 0 | Daytona | `$80D9` | `[12, 13, 4, 10]` | 690 o | Oui |
| 1 | New York | `$80F7` | `[14, 15, 4, 10]` | 689 o | Oui |
| 2 | Chicago | `$8115` | `[16, 17, 4, 9]` | 688 o | Oui |
| 3 | Las Vegas | `$8133` | `[18, 19, 4, 9]` | 654 o (pal animée) | Oui |
| 4 | Los Angeles | `$8151` | `[20, 21, 4, 10]` | 731 o (`0x53AD–0x5688`) | Oui |
| 5–7 | Hawaii / World | `$816F–$81AB` | `[22, 23, 4, 6..8]` | 695 o | Oui |
| 8 | US Navy | `$81C9` | `[24, 25, 4, 5]` | 682 o | Non (flux chevauchant) |
| 9 | USSR | `$81E7` | `[26, 27, 4, 11]` | 704 o | Oui |
| — | Exercise | — | `[113, 114, 115, 116]` | 968 o | Oui |

## Espaces libres vérifiés (ROM source SHA-256 `48f3ebb9...`)
- **CHR 1 Ko vides** : banques `102, 103, 122, 123, 124, 125, 126, 127` (8 Ko).
- **PRG vides** : Bank 7 (`0x0E000`, 8 191 o), Bank 11 (`0x16000`, 8 191 o), Bank 9 (`0x12000`, 7 513 o), Bank 5 (`0x0A000`, 3 373 o).
- **Bank 15 fixe libre** : `$FF84–$FFF9` (118 o).

## Vecteurs, RAM & routines MMC3 clés
- **Vecteurs** : NMI `$FF7E → $FCF7`, RESET `$FF7B`, IRQ `$FF81 → $FE2C` (`RTI`, aucun accès `$C000/$C001/$E000/$E001` dans la ROM).
- **RAM** : `$0507` = ID terrain actif ; `$031E–$0321` = banques BG `R2..R5` (rechargées par `$EC0C`) ; `$E6` = shadow `$8000` ; `$E7/$E8` = shadow PRG `$8000/$A000` (restaurés par `$ECAC`).
- **Bank 10** : copie PPU public animé en `$9C67` (`0x15C67`, écrit `C4..CB / D4..DB` sur `y=9..11`, `x=7..18` et `31..43`) ; tables de restauration post-`POINT` LA en `0x152E2` (tuiles) et `0x155B2` (attributs).
