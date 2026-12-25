# Super Spike V'Ball — NES ROM Editor (Spike Studio)

Local + web editor for modifying **Super Spike V'Ball (NES, MMC3 / 2C02)** while preserving real-hardware compatibility.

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

- **Stages/backgrounds**: image import (local full engine), palette, nametable/tile data, MMC3 4-band high-fidelity path for supported stages.
- **Sprites/CHR**: CHR banks/tiles (2bpp), palette preview, export/import.
- **Screens/map/portraits/intros**: mapped screen groups and palettes.
- **Names/text**: team/location/affiliation text fields (validated).
- **Music/PRG (expert, safe mode)**: raw PRG bank export/import with **same-size only** replacement (no pointer relocation).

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
