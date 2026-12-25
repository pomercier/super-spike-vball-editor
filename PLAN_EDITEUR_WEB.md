# Web Editor Plan (Spike Studio)

## Goal
Provide a web-based editor for Super Spike V'Ball (NES) where a user can load their own ROM, edit graphics/text/music data, preview the real NES result, and download a modified ROM.

## Current status
- **Local editor (full):** implemented (Flask + Python tools). Supports real ROM-state preview, stage/sprite/screen/text editing, and ROM/IPS export.
- **GitHub Pages editor (static):** implemented (browser-only). Supports ROM loading, real MMC3/original stage rendering, palette/name/CHR edits, and modified ROM download.

## Web constraints
- Do not publish the original ROM.
- User provides their own ROM locally in browser.
- All processing happens client-side for the GitHub Pages version.

## Compatibility (real NES)
- MMC3 / PPU 2C02 only.
- No mid-frame palette swaps.
- MMC3 IRQ must restore `$E6 -> $8000` before `RTI`.
- No gameplay/physics/controls/AI/score/audio/match-flow changes.
- Same-size PRG/CHR replacements for raw expert edits.

## Next improvements
- Full browser-side image-to-NES conversion (Pyodide/ported engine).
- More complete name/map-label editing in browser.
- FCEUX trace/validation helpers in local mode.
