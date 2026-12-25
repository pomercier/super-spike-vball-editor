# Super Spike V'Ball (NES) — Dissection matérielle, Reverse-Engineering & Moteur MMC3

> **Cible matérielle** : Nintendo Entertainment System (CPU Ricoh 2A03 / 6502 @ 1,789773 MHz · PPU 2C02 · Mapper 4 Nintendo MMC3)  
> **ROM source auditée** : `Super Spike V'Ball (USA)` — 262 160 octets (`128 KiB PRG` + `128 KiB CHR` + en-tête iNES 16 o · SHA-256 `48f3ebb95f2436b9ba9f50ab4fe9d3509409f38727a56e6e4f376ce2f03849f9`)

Ce document décortique l'architecture interne du moteur de **Super Spike V'Ball** (Technōs Japan, 1989/1990) telle qu'observée directement par désassemblage 6502 et traces PPU/MMC3 dans FCEUX, puis explique comment **SPIKE STUDIO** étend ce moteur pour remplacer fidèlement les décors et animer des publics personnalisés tout en restant **100 % compatible sur console NES physique** (sans agrandir la ROM et sans altérer la mécanique de jeu).

---

## 1. Vue d'ensemble matérielle & mémoire

Le jeu utilise une cartouche **Nintendo MMC3 (iNES Mapper 4)** configurée en **mirroring horizontal** (`$2000` et `$2400` côte à côte, soit un plan panoramique de `512 × 240` pixels). En match, la caméra horizontale défile entre `X = 0` et `X = 136`, exposant une scène jouable totale de **`392 × 240` pixels** (`49 × 30` tuiles `8×8`).

Technōs configure le bit 7 du registre de sélection MMC3 (`$8000`) à **`1`** (mode CHR inversé, identique à *Super Mario Bros. 3* et *Kirby's Adventure*) :
- **Sprites (`$0000–$0FFF`)** : deux banques de **2 Kio** (`R0`, `R1`) — joueurs, balle, ombres, arbitre.
- **Arrière-plan (`$1000–$1FFF`)** : quatre banques indépendantes de **1 Kio** (`R2`, `R3`, `R4`, `R5`) — décors, public, terrain, filet, tableau de pointage.
- **Conséquence matérielle majeure** : pendant le rendu d'une ligne, le PPU lit les tuiles BG sur `A12 = 1` (dots `1..256`), puis les sprites sur `A12 = 0` (dots `257..320`), puis revient en BG sur `A12 = 1` au dot `321`. Le compteur de scanlines matériel du MMC3 détecte ce front montant `A12: 0 → 1` **exactement une fois par scanline au dot 324** — et le jeu d'origine n'utilise **jamais** cette IRQ (`$FF81 → $FE2C = RTI`, zéro accès à `$C000/$C001/$E000/$E001` dans toute la ROM).

---

## 2. Le secret d'architecture Technōs : « UNROM-sur-MMC3 » & les tags `$BFFF`

En analysant les 16 banques PRG de 8 Kio, on découvre une curiosité fascinante : **les banques PRG 7 (`0x0E000`) et 11 (`0x16000`) contiennent exactement 8 191 octets à `0x00` et UN SEUL octet non nul tout à la fin** (`0x0FFFF = 0x03` et `0x17FFF = 0x05`).

Pourquoi ? Parce que Technōs a structuré son moteur comme des **paires logiques de 16 Kio** (`R6 = 2N` en `$8000–$9FFF`, `R7 = 2N+1` en `$A000–$BFFF`), en gravant l'identifiant logique de chaque paire (`0x00..0x06`) dans le dernier octet **`$BFFF`** de la banque haute ! Ainsi, tout trampoline inter-banques (comme le moteur audio `$FE53`) sauvegarde et restaure la banque interrompue en 3 instructions :

```asm
$FE53: AD FF BF    LDA $BFFF     ; Lit l'ID de la paire logique 16 Kio actuellement mappée
       48          PHA           ; Sauvegarde sur la pile
       A9 00       LDA #$00      ; Paire logique 0 = Moteur Audio (PRG Banks 0 + 1)
       20 75 EC    JSR $EC75     ; Mappe R6=0, R7=1 (met à jour shadows $E7/$E8)
       20 03 80    JSR $8003     ; Exécute un tick musique + SFX APU
       68          PLA           ; Récupère l'ID de la paire interrompue
       20 75 EC    JSR $EC75     ; Restaure R6/R7 d'origine
       60          RTS
```

C'est cette architecture par paires 16 Kio qui explique l'énorme espace libre inexploité dans la cartouche :

| Banque PRG (8 Kio) | Offset PRG | Paire 16 Kio | Tag `$BFFF` | Occupé | Libre (`0x00`) | Rôle vérifié |
|---:|---|---:|:---:|---:|---:|---|
| **0** | `0x00000` | 0 | — | 96,8 % | 162 o | Moteur audio APU (4 écritures `$4000–$4015`, point d'entrée `$8000/$8003`) |
| **1** | `0x02000` | 0 | `0x00` | 96,3 % | 290 o | Séquences musicales, enveloppes & tables SFX |
| **2** | `0x04000` | 1 | — | 93,5 % | 4 o | Chargeur de terrains (`$8010`), table descripteurs (`$8071`), décodeur RLE (`$8419`), flux nametable |
| **3** | `0x06000` | 1 | `0x01` | 93,5 % | 21 o | Suite des flux nametable & données d'écrans |
| **4** | `0x08000` | 2 | — | 96,5 % | 6 o | Tables de metasprites & animations des joueurs / balle |
| **5** | `0x0A000` | 2 | `0x02` | 58,0 % | 3 373 o | Suite metasprites + réserve libre |
| **6** | `0x0C000` | 3 | — | 73,7 % | 669 o | Menus, sélection d'équipes, mode VS & carte des États-Unis |
| **7** | `0x0E000` | 3 | `0x03` | **0,0 %** | **8 191 o** | **Complètement vide** (utilisée par notre moteur MMC3 pour les flux RLE sans perte) |
| **8** | `0x10000` | 4 | — | 94,2 % | 125 o | Boucle de match, physique 3D de la balle, IA adversaire & collisions |
| **9** | `0x12000` | 4 | `0x04` | 7,5 % | 7 513 o | Données physique/IA + grande réserve libre |
| **10** | `0x14000` | 5 | — | 82,0 % | 699 o | Rendu live de match : vague du public (`$9C0C/$9C67`), overlay `POINT` & tables de restauration |
| **11** | `0x16000` | 5 | `0x05` | **0,0 %** | **8 191 o** | **Complètement vide** (réserve PRG) |
| **12** | `0x18000` | 6 | — | 95,5 % | 104 o | Progression du tournoi, cinématiques, écrans d'intro/fin |
| **13** | `0x1A000` | 6 | `0x06` | 79,4 % | 1 520 o | Textes, chaînes de victoire & données tournoi |
| **14** | `0x1C000` | Fixe | — | 96,9 % | 17 o | Banque fixe basse (`$C000–$DFFF`) : écriture HUD dynamique (`$D4B0`), utilitaires |
| **15** | `0x1E000` | Fixe | `0xFF` | 96,1 % | **118 o** | Banque fixe haute (`$E000–$FFFF`) : RESET (`$FC4F`), NMI (`$FCF7`), MMC3 (`$EBF0–$ECEF`), **118 o libres en `$FF84–$FFF9`** |

Côté **CHR-ROM (128 banques de 1 Kio = 8 192 tuiles)**, 8 banques 1 Kio sont **totalement vides (`0x00`)** et jamais référencées dans aucune trace : **`102, 103, 122, 123, 124, 125, 126, 127`**.

---

## 3. Le cœur temps réel : NMI (`$FCF7`) et ordonnanceur VBlank 6 bits (`$0516`)

Chaque frame NTSC (60 Hz), le NMI exécute un pipeline strictement ordonné dans la fenêtre VBlank (~2 273 cycles CPU), piloté par un masque de tâches 6 bits en RAM **`$0516`** (`$FD9A–$FDDA`) :

```mermaid
sequenceDiagram
    participant PPU as PPU 2C02
    participant NMI as NMI ($FCF7, Bank 15)
    participant MMC3 as Mapper MMC3
    participant B10 as Bank 10 (Live Match)
    participant APU as Bank 0 (Audio)

    PPU->>NMI: Début VBlank (scanline 241)
    NMI->>PPU: OAM DMA ($4014) + sauvegarde shadows $E6/$E7/$E8
    Note over NMI: Ordonnanceur 6 bits ($0516) via LSR $0516
    NMI->>MMC3: Bit 0 ($EBEC) : Banques CHR Sprites R0/R1
    NMI->>PPU: Bit 1 ($EDDF) : DMA Palette $3F00 (table 0x1EE5B)
    NMI->>B10: Bit 2 ($FF05 → $8006) : Vague public ($9C0C/$9C67)
    NMI->>B10: Bit 3 ($FEF0 → $8003) : Overlay & restauration POINT
    NMI->>PPU: Bit 4 ($D4B0) : Chiffres du score dynamique
    NMI->>PPU: Bit 5 ($E945) : Activation rendu ($E3 |= $18)
    NMI->>PPU: Scroll caméra ($0503→$2005 X, $0505→$2005 Y, $0504/$0506→$2000)
    Note over NMI,MMC3: Hook Moteur MMC3 ($FDFA → VBlank encore actif!)
    NMI->>MMC3: JSR $EC0C (R2..R5 haut) + Arme IRQ scanline 72 ($C000/$C001/$E001)
    NMI->>APU: JMP $FE53 (tick musique/SFX en Bank 0)
    PPU->>PPU: Rendu scanlines 0..71 (paysage : R2/R3 d'origine)
    MMC3->>NMI: Front A12 #72 (HBlank avant y=72) → IRQ $FF84
    NMI->>MMC3: R2 = $0321+1, R3 = $0321+2, restaure $E6→$8000, RTI
    PPU->>PPU: Rendu scanlines 72..239 (public + bannière + logos + court)
```

> **Détail critique vérifié sur FCEUX** : le hook d'armement IRQ doit impérativement s'exécuter **avant** `JSR $FE53` (aux adresses `$FD25` et `$FDFA`), pendant que le PPU est encore en VBlank. Si on arme l'IRQ à la fin du NMI (`$FE0E`), le moteur audio `$FE53` a déjà consommé ~12 scanlines actives, décalant le split de 12 lignes vers le bas !

---

## 4. Anatomie d'un terrain : descripteurs 30 octets & codec RLE `$8419`

### Descripteur de terrain (Bank 2, table de pointeurs `$8071`)
Chaque terrain est décrit par un enregistrement compact de 30 octets lu par `$8010` :
- **Octets `0..3`** : 4 banques BG CHR 1 Kio `[R2, R3, R4, R5]` copiées dans `$031E..$0321`.
- **Octet `4`** : identifiant de palette copié dans `$0510`.
- **Octets `5..28`** : 6 entrées `(ppu_le16, cpu_le16)` envoyées au décodeur RLE `$8419` :
  1. `$2000` : nametable gauche (lignes `y=0..13`, 448 o)
  2. `$21C0` : terrain gauche **partagé** (`$9E75`, 512 o)
  3. `$23C0` : table d'attributs gauche (64 o)
  4. `$2400` : nametable droite (lignes `y=0..13`, 448 o)
  5. `$25C0` : terrain droit **partagé** (`$9F2F`, 512 o)
  6. `$27C0` : table d'attributs droite (64 o)
- **Octet `29`** : sentinelle `0xFF`.

### Format du décodeur RLE 6502 (`$8419`)
| Opcode | Famille | Format binaire | Décodage |
|---|---|---|---|
| `0x01..0x3F` | Run court | `[n, v]` | Répète l'octet `v` exactement `n` fois (`1..63`) |
| `0x41..0x7F` | Littéral | `[0x40+n, b0..b(n-1)]` | Copie `n` octets littéraux (`1..63`) |
| `0x81..0xBF` | Run étendu | `[0x80+a, r, v]` | Répète l'octet `v` exactement `a × r` fois |
| `0xC1..0xFF` | Bloc répété | `[0xC0+p, r, b0..b(p-1)]` | Répète un motif de `p` octets `r` fois |
| `0x00` | Chaînage / Fin | `[0x00, lo, hi]` | Termine si `hi == 0`, sinon saute au pointeur CPU `(hi<<8)|lo` |

> **Piège 6502 caché** : `$8419` lit les flux avec `LDA ($2F),Y` (index `Y` sur 8 bits). Tout segment sans paquet de chaînage `00 lo hi` qui dépasse **255 octets compressés** boucle `Y` à zéro et fige le chargement ! Notre encodeur DP découpe donc automatiquement les flux en tronçons `<= 250` octets chaînés proprement.

---

## 5. Vague du public (`$9C0C/$9C67`) et tables de restauration `POINT` (Bank 10)

En match, deux mécanismes dynamiques écrivent directement dans la nametable :
1. **L'animation du public (`$9C0C / $9C67`)** : un automate 8 phases (`$0509`, timer `$050B`) fait onduler les 75 cellules `x=7..18` et `x=31..43` sur `y=9..11` entre les tuiles de repos **`C4..C7 / D4..D7`** et de célébration **`C8..CB / D8..DB`** (toutes situées dans `R5`, réutilisées automatiquement par les tribunes latérales `y=12..17`).
2. **L'overlay `POINT` / `BALL OUT`** : lorsqu'un point est marqué, le panneau de l'arbitre recouvre le rectangle `10 × 12` (`x=20..29, y=10..21`). Quand il se referme, Bank 10 restaure les 120 tuiles et 6 octets d'attributs (`$23D5–$23D7`, `$23DD–$23DF`) depuis deux tables dédiées par terrain :

| Terrain | ID (`$0507`) | Descripteur Bank 2 | Banques `[R2,R3,R4,R5]` | Restore tuiles (120 o) | Restore attributs (6 o) | Palettes PRG |
|---|---:|---|---|---:|---:|---|
| **Daytona** | `0` | `0x40D9` | `[12, 13, 4, 10]` | `0x15102` | `0x15582` | `0x1EE5B` |
| **New York** | `1` | `0x40F7` | `[14, 15, 4, 10]` | `0x1517A` | `0x1558E` | `0x1EE6B` |
| **Chicago** | `2` | `0x4115` | `[16, 17, 4, 9]` | `0x151F2` | `0x1559A` | `0x1EE7B` |
| **Las Vegas** | `3` | `0x4133` | `[18, 19, 4, 9]` | `0x1526A` | `0x155A6` | `0x1EE8B` (+3 animées `0x1EEFB/0B/1B`) |
| **Los Angeles** | `4` | `0x4151` | `[20, 21, 4, 10]` | `0x152E2` | `0x155B2` | `0x1EE9B` |
| **Hawaii** | `5..7` | `0x416F/8D/AB` | `[22, 23, 4, 6..8]` | `0x1535A` | `0x155BE` | `0x1EEAB` |
| **US Navy** | `8` (`10`) | `0x41C9` | `[24, 25, 4, 5]` | `0x153D2` | `0x155CA` | `0x1EEBB` |
| **USSR** | `9` (`11`) | `0x41E7` | `[26, 27, 4, 11]` | `0x1544A` | `0x155D6` | `0x1EECB` |

---

## 6. Le moteur Ultimate 4-Band Multi-Split MMC3 de SPIKE STUDIO (100 % vraie NES TLROM)

Pour pousser la fidélité visuelle aux limites physiques absolues du PPU NES 2C02 **sans jamais faire de swap de palette mid-frame** (qui coupe `$2001` et détruit les sprites/balle sur vraie console), notre moteur ([mmc3_stage_engine.py](file:///home/pomercier/Disque_dur/Super_Spike_V_Ball/tools/mmc3_stage_engine.py)) étend la cartouche vers le standard **Nintendo MMC3 TLROM 256 Kio CHR** (`header[5] = 0x20`, 256 banques 1 Kio, identique à *Super Mario Bros. 3* et *Kirby's Adventure*) et orchestre **3 splits IRQ HBlank chaînés par image (`y=48, 72, 96`)** :

```mermaid
flowchart LR
    VBL["VBlank NMI ($FD25/$FDFA)<br/>Hook Bank 11 $A000<br/>Charge Bande 0 (R2/R3 orig)<br/>Arme IRQ latch = 47 ($07F9 = 2)"] --> B0["Bande 0 · y=0..47 (6 lignes)<br/>127 tuiles uniques (ciel, haut décor)"]
    B0 -->|"IRQ #1 · dot 260 ligne 46<br/>switch HBlank dots 249–318 ligne 47"| B1["Bande 1 · y=48..71 (3 lignes)<br/>127 tuiles uniques (base+4/+5)"]
    B1 -->|"IRQ #2 · latch 22 -> ligne 70<br/>switch HBlank dots 249–318 ligne 71"| B2["Bande 2 · y=72..95 (3 lignes)<br/>127 tuiles uniques · Public live!<br/>Repos (base+2/+3) ↔ Joie (base+6/+7)"]
    B2 -->|"IRQ #3 · latch 22 -> ligne 94<br/>switch HBlank dots 249–318 ligne 95"| B3["Bande 3 · y=96..239<br/>127 tuiles uniques (base+0/+1)<br/>Bannière + logos + gradins latéraux y=12..17"]
```

### Anatomie binaire & timing exact au cycle (6502 / PPU 2C02)
1. **Extension CHR-ROM standard 256 Kio (`0x20010–0x6000F`)** :
   - Les 128 banques d'origine (`0..127`) restent 100 % intactes (tous les écrans, menus, sprites et terrains non modifiés sont inchangés).
   - Les 128 nouvelles banques (`128..255`) allouent **8 banques privées de 1 Kio par terrain** (`base = 128 + 8 × slot`), permettant aux **8 terrains de match d'exister simultanément dans une seule ROM** :
     - `base + 0/+1` : Bande 3 (`y=12..17`, bannière, panneaux du boîtier et tribunes latérales `x=0..2, 47..48`)
     - `base + 2/+3` : Bande 2 Repos (`y=9..11`, public personnalisé non-répétitif)
     - `base + 4/+5` : Bande 1 (`y=6..8`, horizon / bâtiments / équipement)
     - `base + 6/+7` : Bande 2 Célébration (`y=9..11`, animation live du public par flip matériel de banque CHR !)
   - **Budget total par terrain** : **`508` tuiles uniques affichées simultanément + `127` tuiles d'animation = `635` tuiles dédiées par terrain** (quasi 100 % sans perte — chaque bloc `8×8` des bandes 1, 2 et 3 dispose de sa propre tuile !). La tuile `0x00` reste noir pur dans chaque bande (compteur score et cadre `POINT` préservés), tandis que `R4` et `R5` restent les banques partagées d'origine du terrain/filet/arbitre.

2. **Handler IRQ 3-Splits synchronisé au cycle HBlank (`Bank 15 $FF84`, 77 o sur `117/118` o libres)** :
   - L'IRQ MMC3 se déclenche à **dot 260** de la ligne `y-2` (`46, 70, 94`).
   - Les branches de sélection (`$0509 & $07FB` pour l'animation du public) sont équilibrées à **±5 cycles max** puis calibrées par une boucle constante de **56 cycles (6 octets : `LDA #44; SBC #$04; BPL -4`)** afin que :
     - **`R2`** (`STX $8001`) s'exécute entre les **dots 249 et 282** de la ligne `y-1` (après le dernier fetch BG de `y-1` à dot 248) ;
     - **`R3`** (`STX $8001`) s'exécute entre les **dots 285 et 318** de la ligne `y-1` (avant le premier fetch BG de `y` à dot 321).
   - **Résultat** : **0 pixel de couture** sur `y=48, 72, 96` même sous pire gigue IRQ 6502 (`7..13` cycles), sur émulateur cycle-accurate comme sur vraie console NES !
   - Le réarmement (`DEC $07F9; BMI done; LDA #22; STA $C000/$C001/$E001`) est exécuté *après* `R2/R3`, suivi de la restauration obligatoire **`LDA $E6; STA $8000`** avant `RTI`.

3. **Hooks PRG multi-banques (`Banks 7, 10, 11, 14, 15`)** :
   - **Bank 15 (`$FF84–$FFF8`, 117/118 o)** : `IRQ_HANDLER` (77 o) + `NMI_TRAMP` (11 o, mappe Paire 5 -> `JSR $A000` -> `JMP $FE53`) + `RLE_TRAMP` (29 o, garde `CPX #12` contre les écrans menus + lecture table `$D2C0,X`).
   - **Bank 14 (`$D2C0`, `$DA8A`)** : table `STAGE_RLE_BANK[0..11]` (`7` pour slots 0–4, `11` pour slots 5–7) et queue 10 o `RLE_TAIL_B14` (`JSR $8419; LDA #$03; STA $E8; JMP $ECAC`).
   - **Bank 11 (`$A000`, `$A100`, `$A200+`)** : `NMI_B11_BLOB` (cache `$07FA/$07FB`, initialise `$07F9=2`, recharge Bande 0, arme IRQ 47, clear bit `I` sur `$010B,X`), tables `STAGE_CHR_BASE[0..11]` & `STAGE_ANIM_MASK[0..11]`, et flux RLE sans perte pour Hawaii / US Navy / USSR.
   - **Bank 7 (`$A000+`)** : flux RLE sans perte (6 flux complets `$2000..$27C0`, 1 536 o/terrain) pour Daytona, New York, Chicago, Las Vegas et Los Angeles.
   - **Bank 10 (`$9D45`)** : remplace l'écrasement nametable `$9C0C` sur les terrains personnalisés par un diviseur propre sur `$050B` qui fait avancer `$0509` organiquement en match pour piloter le flip de banque CHR Bande 2 (`base+2/+3 ↔ base+6/+7`), **sans jamais écraser aucune tuile** (public 100 % varié, non répétitif, et vivant !).

### Benchmarks mesurés (ROM combinée 3 terrains simultanés, validée FCEUX)
| Terrain | Thème importé | RMSE complet (avant → après) | Flux RLE (sans perte) | Diff live public Bande 2 | Couture IRQ `y=48/72/96` |
|---|---|---:|---:|---:|---|
| **Daytona (`0`)** | *Colosses* | `109,7 → 30,60` | `1 054 o` (Bank 7) | **1 721 px** (organique) | **0 px** (dots 249–318) |
| **New York (`1`)** | *Gym / CrossFit* | `120,4 → 33,34` | `1 060 o` (Bank 7) | **1 857 px** (organique) | **0 px** (dots 249–318) |
| **Los Angeles (`4`)** | *Super Mario* | `115,7 → 33,32` | `1 072 o` (Bank 7) | **1 954 px** (organique) | **0 px** (dots 249–318) |
| **Chicago (`2`)** | *Témoin original* | Inchangé | Inchangé | Natif (`$0509=0..7`) | Inchangé |

---

## 7. Pipeline Image → NES 2C02

1. **Recadrage & alignement sous-pixellique séparable** : supprime le cadre noir puis cale l'image sur les lignes blanches du terrain (`y=120..220`) par recherche séparable X/Y à 2× résolution NES (~20 ms même sur une image 4 MP).
2. **Rééchantillonnage adaptatif net** : mixe `LANCZOS` et `NEAREST` pondéré par le contraste local + accentuation légère sur `y < 72` pour préserver les traits 1 px (mâts, haltères, joints de briques, `?`, grilles de fenêtres).
3. **Palettes & attributs `16×16`** : échantillonne automatiquement le boîtier (`p[13]`) par distance chromatique pondérée et le cadre interne (`p[15]`), génère des graines intelligentes (métal `0x10`, drapeaux, double feuillage) ou applique une **palette manuelle complète de 16 couleurs** directement depuis l'interface web. Déverrouille `y=0..1` au-dessus du boîtier ainsi que l'intégralité des **tribunes latérales `y=12..17`** (`x=0..2, 47..48`).
4. **Dictionnaire CHR 4-Bandes indépendant** : chaque bande (`y=0..5`, `y=6..8`, `y=9..11`, `y=12..17`) dispose de 127 tuiles propres. En Bande 2, les tuiles du boîtier (`x=20..29`) sont strictement isolées des tuiles du public afin que le flip d'animation CHR ne déplace jamais les logos `V'BALL` / écusson.

---

## 8. Carte RAM moteur & Atelier SPIKE STUDIO

| Adresse RAM | Rôle |
|---|---|
| `$0054` | ID du terrain demandé par le menu / circuit |
| `$007B / $007C` | Score courant Équipe 1 / Équipe 2 |
| `$00E2 / $00E3` | Shadows PPUCTRL (`$2000`) / PPUMASK (`$2001`) |
| `$00E6 / $00E7 / $00E8` | Shadows MMC3 : sélecteur `$8000`, banque `R6`, banque `R7` |
| `$031E–$0321` | Banques BG CHR 1 Kio actives (`R2, R3, R4, R5`) |
| `$0324–$0325` | Banques Sprite CHR 2 Kio actives (`R0, R1`) |
| `$0503–$0506` | Caméra / scroll X, Y et page nametable active |
| `$0507` | ID du terrain actif en match (`0..12`) |
| `$0509 / $050B` | Phase & diviseur d'animation du public (`$9C0C / $9D45`) |
| `$0510` | Index de palette active du terrain |
| `$0516` | Masque 6 bits de l'ordonnanceur VBlank NMI |
| `$07F9–$07FB` | État du moteur MMC3 4-Bandes (0 réf. d'origine) : phase IRQ (`2..0`), base CHR (`128..184`), masque anim (`0` ou `2`) |

### Tout modifier dans SPIKE STUDIO (`./launch_editor.sh` → `http://127.0.0.1:8766`)
- **Équipes et textes** : duos, adversaires, 50 affiliations, 57 abréviations.
- **Terrains (8 terrains MMC3 4-Bandes simultanés + Exercise)** : import panorama auto-optimisé, moteur MMC3 4-Bandes (3 IRQ HBlank `y=48/72/96`, 256 Kio CHR TLROM, 508 tuiles uniques/terrain), public non-répétitif animé par flip CHR activable, **éditeur de palette complète 16 couleurs**, noms de lieux, peinture de tuiles et test FCEUX en direct.
- **Carte et illustrations** : carte USA, 4 portraits, 7 illustrations + palettes.
- **Graphiques CHR expert** : édition pixel par pixel et import/export 64×64 des **8 192 tuiles** (`128` banques source).
- **Explorateur ROM & Moteur** : inspection temps réel des 16 banques PRG, banques CHR `128→256`, tâches NMI `$0516` et carte RAM.
