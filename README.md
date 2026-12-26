# Super Spike V'Ball — NES ROM Editor (Spike Studio DX)

Local + web editor for modifying **Super Spike V'Ball (NES, MMC3 / 2C02)** while preserving 100% real physical NES hardware compatibility.

## Modified Gameplay Showcase (Captured Live in FCEUX)

| Quebec Map & 50 Cities (`CHOIX DE REGION`) | Colosses (Daytona · 4-Band MMC3) | Canadiens (Chicago · 4-Band MMC3) |
| :---: | :---: | :---: |
| ![Quebec Map 50 Cities](docs/screenshots/quebec_map_select.png) | ![Colosses Gameplay](docs/screenshots/stage_0_colosses.png) | ![Canadiens Gameplay](docs/screenshots/stage_2_canadiens.png) |

| Super Mario (Los Angeles · 4-Band MMC3) | Vice City (Hawaii · 4-Band MMC3) | Springfield (US Navy · 4-Band MMC3) |
| :---: | :---: | :---: |
| ![Mario Gameplay](docs/screenshots/stage_4_mario.png) | ![Vice City Gameplay](docs/screenshots/stage_5_vice_city.png) | ![Springfield Gameplay](docs/screenshots/stage_10_springfield.png) |

| Black Lake (USSR · 4-Band MMC3) |
| :---: |
| ![Black Lake Gameplay](docs/screenshots/stage_11_black_lake.png) |

## What this is

- **Local editor (full)**: Python + web UI. Loads a ROM, shows the real ROM state, edits stages/sprites/screens/text/music data, previews the actual NES PPU render, and exports a modified ROM/IPS.
- **Web editor (GitHub Pages)**: runs in the browser. Load your own `.nes` ROM, edit palettes/names/CHR tiles, and download the modified ROM. No ROM upload to a server.

> **Legal/ownership note:** Do not publish original ROM files. The web editor requires you to provide your own legally obtained ROM.

## Quick start (local, full editor)

```bash
./launch_editor.sh
```

Then open: http://127.0.0.1:8766

### If you want to edit an already-modified ROM
1. Start the editor.
2. Click **“📥 Load a modified ROM (.nes)”**.
3. Open **1. Stages (backgrounds)**.
4. The preview shows the **actual loaded ROM state** (not the default original).

Important: if you changed code, **restart the server** so the latest editor logic is used.

## Web version (online)

https://pomercier.github.io/super-spike-vball-editor/

- Load a `.nes` ROM in the browser.
- View the real rendered stage state from the ROM.
- Edit palette / name / CHR tiles.
- Download the modified ROM.

## What can be edited

- **Stages/backgrounds**: image import (local full engine), palette, nametable/tile data, **Ultimate 4-Band Multi-Split MMC3 engine** (256 KiB CHR TLROM, 3 cycle-exact HBlank IRQs at `y=48/72/96`, 508 unique tiles/stage, live non-repetitive crowd bank-flip, all 8 match stages simultaneously).
- **Sprites / Characters (Assembled Metasprites)**: full-body character editor decoded from PRG Bank 4 (`$8048`, 25 unique match poses + 4 Victory poses on Bank 110+111), direct painting & PNG import, **1-click single-pose → all-animations generator** with explicit rollback, plus readable `128×64` 2 KiB sheets (ball, referee, `KABOOOM!!`, victory).
- **Music & SFX (NES 2A03 APU)**: live in-browser 2A03 chiptune player for all 44 tracks (20 BGM + 24 SFX, Pulse 1/2, Triangle, Noise) + **Audio/MIDI (`.mp3`, `.wav`, `.ogg`, `.flac`, `.m4a`, `.mid`) → native NES 2A03 bytecode converter** fitting cleanly in-place inside PRG Banks 0–1.
- **Online IPS Patcher** (`docs/` GitHub Pages): apply any `.ips` patch (including 384 KiB MMC3 4-Band 256 KiB CHR expansion patches) directly in your browser.
- **Screens/map/portraits/intros**: mapped screen groups and live ROM palettes.
- **Names/text**: team/location/affiliation text fields (live decoded from the loaded ROM).

## Real NES compatibility rules (must keep)

- 100% compatible with real NES hardware (MMC3 / PPU 2C02).
- No mid-frame palette swaps.
- MMC3 IRQ handler must restore `$E6 -> $8000` before `RTI`.
- Only proven-free CHR/PRG banks may be used.
- No gameplay/physics/controls/AI/score/audio/match-flow behavior changes.
- RLE stream changes must decode/encode exactly (format/size constraints).

## Validation

After visual changes, validate in FCEUX:
1. Initial view
2. Camera scroll (left/center/right)
3. After `POINT` + crowd animation tick

## Repository layout

- `web_editor/` — local Flask UI/server
- `docs/` — GitHub Pages web editor (static)
- `tools/` — ROM analysis/build/patch/conversion tools
- `workspace/` — verified layouts/metadata
- `data/` — editable JSON configs
- `assets/` — extracted reference assets
- `tests/` — tests/scripts

## Build (CLI)

```bash
python3 tools/build.py
```

Outputs are written under `build/` (not committed).

## Notes

- The original ROM is never modified.
- The full automatic image-to-NES conversion is in the local Python editor.
