# Super Spike V'Ball (NES) — Hardware Dissection, Reverse-Engineering & MMC3 Engine

> **Target hardware**: Nintendo Entertainment System (Ricoh 2A03 / 6502 CPU @ 1.789773 MHz · 2C02 PPU · Mapper 4 Nintendo MMC3)  
> **Audited source ROM**: `Super Spike V'Ball (USA)` — 262,160 bytes (`128 KiB PRG` + `128 KiB CHR` + 16-byte iNES header · SHA-256 `48f3ebb95f2436b9ba9f50ab4fe9d3509409f38727a56e6e4f376ce2f03849f9`)

This document dissects the internal engine architecture of **Super Spike V'Ball** (Technōs Japan, 1989/1990) as verified directly through 6502 disassembly and PPU/MMC3 traces in FCEUX, and explains how **SPIKE STUDIO** extends the engine to faithfully replace stage scenery, edit assembled character sprites, convert real audio into native 2A03 bytecode, and replace the 50-location map while staying **100% compatible with physical NES hardware** without altering gameplay mechanics.

---

## 1. Hardware & Memory Overview

The game runs on a **Nintendo MMC3 (iNES Mapper 4)** cartridge configured in **horizontal mirroring** (`$2000` and `$2400` side-by-side, forming a `512 × 240` pixel panoramic plane). During matches, the horizontal camera scrolls between `X = 0` and `X = 136`, exposing a total playable scene of **`392 × 240` pixels** (`49 × 30` tiles of `8×8`).

Technōs sets bit 7 of the MMC3 bank-select register (`$8000`) to **`1`** (inverted CHR mode, identical to *Super Mario Bros. 3* and *Kirby's Adventure*):
- **Sprites (`$0000–$0FFF`)**: two **2 KiB** banks (`R0`, `R1`) — players, volleyball, shadows, referee.
- **Background (`$1000–$1FFF`)**: four independent **1 KiB** banks (`R2`, `R3`, `R4`, `R5`) — scenery, crowd, court, net, scoreboard.
- **Key hardware consequence**: during each scanline, the PPU fetches BG tiles with `A12 = 1` (dots `1..256`), then sprites with `A12 = 0` (dots `257..320`), then returns to BG with `A12 = 1` at dot `321`. The MMC3 hardware scanline counter clocks on that rising edge `A12: 0 → 1` **once per scanline at dot 324** — and the original game **never** uses MMC3 IRQs (`$FF81 → $FE2C = RTI`, zero writes to `$C000/$C001/$E000/$E001` anywhere in the ROM).

---

## 2. The Technōs Architecture Secret: "UNROM-on-MMC3" & `$BFFF` Bank Tags

Inspecting all 16 PRG banks (8 KiB each) reveals a remarkable fact: **PRG Banks 7 (`0x0E000`) and 11 (`0x16000`) contain 8,191 bytes of `0x00` and ONE single non-zero byte at the very end** (`0x0FFFF = 0x03` and `0x17FFF = 0x05`).

Technōs structured its engine as **16 KiB logical bank pairs** (`R6 = 2N` at `$8000–$9FFF`, `R7 = 2N+1` at `$A000–$BFFF`), stamping each pair's logical ID (`0x00..0x06`) in the final byte **`$BFFF`** of the upper bank. Any cross-bank trampoline (such as the 60 Hz audio tick at `$FE53`) saves and restores the interrupted bank pair in 3 instructions:

```asm
$FE53: AD FF BF    LDA $BFFF     ; Read currently mapped 16 KiB logical pair ID
       48          PHA           ; Save on stack
       A9 00       LDA #$00      ; Logical pair 0 = Audio Engine (PRG Banks 0 + 1)
       20 75 EC    JSR $EC75     ; Map R6=0, R7=1 (updates shadows $E7/$E8)
       20 03 80    JSR $8003     ; Execute 60 Hz APU music + SFX tick
       68          PLA           ; Pop interrupted logical pair ID
       20 75 EC    JSR $EC75     ; Restore original R6/R7
       60          RTS
```

| PRG Bank (8 KiB) | PRG Offset | 16 KiB Pair | `$BFFF` Tag | Used | Free (`0x00`) | Verified Role |
|---:|---|---:|:---:|---:|---:|---|
| **0** | `0x00000` | 0 | — | 96.8% | 162 B | APU audio engine (`$4000–$4015`, entry points `$8000/$8003`, period table `$88F8/$8939`) |
| **1** | `0x02000` | 0 | `0x00` | 96.3% | 290 B | Music bytecode sequences (44 tracks: 20 BGM + 24 SFX), envelopes & SFX tables |
| **2** | `0x04000` | 1 | — | 93.5% | 4 B | Stage loader (`$8010`), descriptor pointer table (`$8071`), RLE decoder (`$8419`), nametable streams |
| **3** | `0x06000` | 1 | `0x01` | 93.5% | 21 B | Nametable streams, State Select & American Circuit map streams |
| **4** | `0x08000` | 2 | — | 96.5% | 6 B | Metasprite pointer tables (`$8048`) & player/ball animation frames |
| **5** | `0x0A000` | 2 | `0x02` | 58.0% | 3,373 B | Extended metasprites + free reserve |
| **6** | `0x0C000` | 3 | — | 73.7% | 669 B | Menus, team select, VS mode & map screen logic |
| **7** | `0x0E000` | 3 | `0x03` | **0.0%** | **8,191 B** | **Completely empty** (used by our MMC3 engine for lossless RLE streams of stages 0–4) |
| **8** | `0x10000` | 4 | — | 94.2% | 125 B | Match main loop, 3D ball physics, opponent AI & collisions |
| **9** | `0x12000` | 4 | `0x04` | 7.5% | 7,513 B | AI/physics tables + large free reserve |
| **10** | `0x14000` | 5 | — | 82.0% | 699 B | Live match rendering: crowd wave (`$9C0C/$9C67`), `POINT` overlay & restoration tables |
| **11** | `0x16000` | 5 | `0x05` | **0.0%** | **8,191 B** | **Completely empty** (used for NMI hook `$A000`, stage tables `$A100`, lossless RLE stages 5–7) |
| **12** | `0x18000` | 6 | — | 95.5% | 104 B | Tournament progression, cutscenes, intro/ending screens |
| **13** | `0x1A000` | 6 | `0x06` | 79.4% | 1,520 B | Text strings, victory credits & tournament data |
| **14** | `0x1C000` | Fixed | — | 96.9% | 17 B | Fixed low bank (`$C000–$DFFF`): dynamic HUD writer (`$D4B0`), 50-state cursor table (`$D41D`) & names (`$D630`) |
| **15** | `0x1E000` | Fixed | `0xFF` | 96.1% | **118 B** | Fixed high bank (`$E000–$FFFF`): RESET (`$FC4F`), NMI (`$FCF7`), MMC3 helpers (`$EBF0–$ECEF`), **118 free bytes at `$FF84–$FFF9`** |

In **CHR-ROM (128 banks of 1 KiB = 8,192 tiles)**, 8 banks are completely empty (`0x00`) and unreferenced in any trace: **`102, 103, 122, 123, 124, 125, 126, 127`**.

---

## 3. Real-Time Core: NMI (`$FCF7`) & 6-Bit VBlank Scheduler (`$0516`)

Every NTSC frame (60 Hz), the NMI executes a strictly ordered VBlank pipeline (~2,273 CPU cycles) driven by a 6-bit task bitmask in RAM **`$0516`** (`$FD9A–$FDDA`):

```mermaid
sequenceDiagram
    participant PPU as 2C02 PPU
    participant NMI as NMI ($FCF7, Bank 15)
    participant MMC3 as MMC3 Mapper
    participant B10 as Bank 10 (Live Match)
    participant APU as Bank 0 (Audio)

    PPU->>NMI: VBlank Start (scanline 241)
    NMI->>PPU: OAM DMA ($4014) + save shadows $E6/$E7/$E8
    Note over NMI: 6-bit scheduler ($0516) via LSR $0516
    NMI->>MMC3: Bit 0 ($EBEC): Sprite CHR banks R0/R1
    NMI->>PPU: Bit 1 ($EDDF): Palette DMA $3F00 (table 0x1EE5B)
    NMI->>B10: Bit 2 ($FF05 -> $8006): Crowd wave ($9C0C/$9C67)
    NMI->>B10: Bit 3 ($FEF0 -> $8003): POINT overlay & restoration
    NMI->>PPU: Bit 4 ($D4B0): Dynamic score / state name digits
    NMI->>PPU: Bit 5 ($E945): Clean PPU enable ($E3 |= $18)
    NMI->>PPU: Camera scroll ($0503->$2005 X, $0505->$2005 Y, $0504/$0506->$2000)
    Note over NMI,MMC3: MMC3 Engine Hook ($FDFA -> still in VBlank!)
    NMI->>MMC3: Load Band 0 (R2..R5) + Arm IRQ scanline 47 ($C000/$C001/$E001)
    NMI->>APU: JMP $FE53 (60 Hz music/SFX tick in Bank 0)
    PPU->>PPU: Render scanlines 0..47 (Band 0 sky/top scenery)
    MMC3->>NMI: A12 rising edge #47 -> IRQ $FF84 (HBlank dots 249-318)
    NMI->>MMC3: Switch R2/R3 -> Band 1 -> Band 2 (live crowd flip) -> Band 3, restore $E6->$8000, RTI
```

> **Critical hardware detail verified in FCEUX**: the IRQ arming hook must run **before** `JSR $FE53` (at `$FD25` and `$FDFA`) while the PPU is still inside VBlank. Arming the IRQ at the end of NMI (`$FE0E`) happens ~12 active scanlines late because the audio tick consumes ~1,400 cycles!

---

## 4. Stage Anatomy: 30-Byte Descriptors & `$8419` RLE Codec

Each stage descriptor (Bank 2, pointer table `$8071`) is 30 bytes read by `$8010`:
- **Bytes `0..3`**: 4 BG 1 KiB CHR banks `[R2, R3, R4, R5]` copied to `$031E..$0321`.
- **Byte `4`**: palette ID copied to `$0510`.
- **Bytes `5..28`**: 6 entries `(ppu_le16, cpu_le16)` decoded by `$8419`:
  1. `$2000`: left nametable (`y=0..13`, 448 B)
  2. `$21C0`: shared left court (`$9E75`, 512 B)
  3. `$23C0`: left attribute table (64 B)
  4. `$2400`: right nametable (`y=0..13`, 448 B)
  5. `$25C0`: shared right court (`$9F2F`, 512 B)
  6. `$27C0`: right attribute table (64 B)
- **Byte `29`**: sentinel `0xFF`.

### 6502 RLE Decoder (`$8419`)
| Opcode | Type | Binary Layout | Behavior |
|---|---|---|---|
| `0x01..0x3F` | Short run | `[n, v]` | Repeat byte `v` `n` times (`1..63`) |
| `0x41..0x7F` | Literal | `[0x40+n, b0..b(n-1)]` | Copy `n` literal bytes (`1..63`) |
| `0x81..0xBF` | Extended run | `[0x80+a, r, v]` | Repeat byte `v` `a × r` times |
| `0xC1..0xFF` | Repeated block | `[0xC0+p, r, b0..b(p-1)]` | Repeat `p`-byte pattern `r` times |
| `0x00` | Chain / End | `[0x00, lo, hi]` | Stop if `hi == 0`, else jump to CPU pointer `(hi<<8)|lo` |

> **6502 Y-index limit**: `$8419` reads streams using `LDA ($2F),Y` (8-bit `Y`). Any unchained segment exceeding **255 compressed bytes** wraps `Y` to 0 and hangs the loader. Our encoder automatically chains segments at `<= 250` bytes.

---

## 5. Crowd Wave (`$9C0C/$9C67`) & `POINT` Restoration Tables (Bank 10)

| Stage | `$0507` ID | Bank 2 Descriptor | Banks `[R2,R3,R4,R5]` | Tile Restore (120 B) | Attr Restore (6 B) | PRG Palette |
|---|---:|---|---|---:|---:|---|
| **Daytona** | `0` | `0x40D9` | `[12, 13, 4, 10]` | `0x15102` | `0x15582` | `0x1EE5B` |
| **New York** | `1` | `0x40F7` | `[14, 15, 4, 10]` | `0x1517A` | `0x1558E` | `0x1EE6B` |
| **Chicago** | `2` | `0x4115` | `[16, 17, 4, 9]` | `0x151F2` | `0x1559A` | `0x1EE7B` |
| **Las Vegas** | `3` | `0x4133` | `[18, 19, 4, 9]` | `0x1526A` | `0x155A6` | `0x1EE8B` (+3 animated `0x1EEFB/0B/1B`) |
| **Los Angeles** | `4` | `0x4151` | `[20, 21, 4, 10]` | `0x152E2` | `0x155B2` | `0x1EE9B` |
| **Hawaii** | `5..7` | `0x416F/8D/AB` | `[22, 23, 4, 6..8]` | `0x1535A` | `0x155BE` | `0x1EEAB` |
| **US Navy** | `8` (`$0054=10`) | `0x41C9` | `[24, 25, 4, 5]` | `0x153D2` | `0x155CA` | `0x1EEBB` |
| **USSR** | `9` (`$0054=11`) | `0x41E7` | `[26, 27, 4, 11]` | `0x1544A` | `0x155D6` | `0x1EECB` |

---

## 6. Ultimate 4-Band Multi-Split MMC3 Engine (100% Physical NES TLROM)

To push visual fidelity to the physical ceiling of the 2C02 PPU **without ever performing mid-frame palette swaps** (which disable `$2001` and corrupt sprites/ball on real hardware), [mmc3_stage_engine.py](../tools/mmc3_stage_engine.py) expands CHR-ROM to the standard **Nintendo MMC3 TLROM 256 KiB CHR** layout (`header[5] = 0x20`, 256 banks of 1 KiB) and chains **3 cycle-exact HBlank scanline IRQs per frame (`y=48, 72, 96`)**:

```mermaid
flowchart LR
    VBL["VBlank NMI ($FD25/$FDFA)<br/>Bank 11 Hook $A000<br/>Load Band 0 (orig R2/R3)<br/>Arm IRQ latch = 47 ($07F9 = 2)"] --> B0["Band 0 · y=0..47 (6 rows)<br/>127 unique tiles (sky, top scenery)"]
    B0 -->|"IRQ #1 · dot 260 line 46<br/>HBlank switch dots 249-318 line 47"| B1["Band 1 · y=48..71 (3 rows)<br/>127 unique tiles (base+4/+5)"]
    B1 -->|"IRQ #2 · latch 22 -> line 70<br/>HBlank switch dots 249-318 line 71"| B2["Band 2 · y=72..95 (3 rows)<br/>127 unique tiles · Live crowd!<br/>Rest (base+2/+3) <-> Cheer (base+6/+7)"]
    B2 -->|"IRQ #3 · latch 22 -> line 94<br/>HBlank switch dots 249-318 line 95"| B3["Band 3 · y=96..239<br/>127 unique tiles (base+0/+1)<br/>Banner + logos + side stands y=12..17"]
```

- **508 unique tiles displayed simultaneously + 127 animation tiles = 635 dedicated tiles per stage**, with **all 8 match stages coexisting simultaneously** in a single 384 KiB ROM (`CHR 128..191`).
- **Cycle-exact HBlank timing (`Bank 15 $FF84`, 77 bytes)**: constant-time 56-cycle delay loop places `R2` (`STX $8001`) inside dots `249..282` and `R3` inside dots `285..318` of line `y-1`, guaranteeing **0-pixel seams** under worst-case 6502 IRQ latency (`7..13` cycles), followed by mandatory **`LDA $E6; STA $8000`** before `RTI`.

---

## 7. Native 2A03 Audio Engine (`tools/nes_audio.py`) & Metasprites (`PRG Bank 4`)

- **Audio Engine (`PRG Banks 0–1`)**:
  - Song/SFX pointer table at `$8A00` (**44 tracks**: 20 BGM + 24 SFX; 17 unique editable BGM blocks).
  - Exact NTSC period tables at `$88F8` (lo) and `$8939` (hi) for 64 notes; tempo accumulator `$0739/$073B` (`$CC`); envelopes `$CD` (`$8A97`, `$8A6C`, `$8B1D`); loops `$CE/$CF`; infinite jump `$D0`.
  - Audio-to-NES transcription uses **HPSS (Harmonic-Percussive Source Separation)**, 64-note NES harmonic salience, **Krumhansl-Schmuckler 24-key detection**, **Viterbi dynamic programming** for smooth lead/bass tracking, and consonant Pulse 2 harmony packed strictly inside each song's original byte budget.
- **Assembled Metasprites (`PRG Bank 4 $8048`)**:
  - 3-pointer metasprite tables (`tiles`, `attrs`, `coords`) driving 25 unique match poses (character 2 KiB bank pairs `64..100`) and 4 victory poses (`110+111`), plus the 4-palette assembled PLAY/POINT referee portrait (`104+105`).
- **50-Location Map (`PRG Bank 3 & Bank 14`)**:
  - Map RLE streams at `$A239/$A3BB` (Bank 2 descriptors `0x421E..0x430C`), 50 cursor coordinates `(Y, X)` at `0x1D41D`, string pointer table `$D50C[0x14 + i]` pointing to 15-byte names at `0x1D630`, 2-letter victory abbreviations at `0x1DD59`, and 5 American Circuit intro pins at `0x1C6E8..0x1C6F1`.

---

## 8. Key Engine RAM Map

| RAM Address | Role |
|---|---|
| `$0054` | Requested stage ID from menu / tournament |
| `$007B / $007C` | Current match score Team 1 / Team 2 |
| `$007F / $0080` | Selected state/city index (0..49) for 1P / 2P |
| `$00E2 / $00E3` | PPUCTRL (`$2000`) / PPUMASK (`$2001`) shadows |
| `$00E6 / $00E7 / $00E8` | MMC3 shadows: `$8000` bank select, `R6`, `R7` |
| `$031E–$0321` | Active BG 1 KiB CHR banks (`R2, R3, R4, R5`) |
| `$0324–$0325` | Active Sprite 2 KiB CHR banks (`R0, R1`) |
| `$0503–$0506` | Camera scroll X, Y & active nametable |
| `$0507` | Active match stage ID (`0..12`) |
| `$0509 / $050B` | Crowd animation phase & divider (`$9C0C / $9D45`) |
| `$0510` | Active stage palette index |
| `$0516` | 6-bit VBlank NMI task scheduler bitmask |
| `$07F9–$07FB` | 4-Band MMC3 engine state: IRQ phase (`2..0`), CHR base (`128..184`), crowd anim mask (`0` or `2`) |
