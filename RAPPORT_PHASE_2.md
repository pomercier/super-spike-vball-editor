# Phase 2 Report — Stages and Scenery

**Gate 2: PASS (safe scope, documented hardware limits).**

## Audit
- 13 stage selections / 9 unique scenery sets. 6 VS stages verified in match; VRAM and CHR banks match tournament stages (Las Vegas has animated palette).
- Safe tiles: 941 (906 exclusively used in decorative zone + 35 reserved). 522 safe 8x8 cells and 121 safe 16x16 attribute quadrants per stage.
- Camera measured at 0/72/136 px: visible area 392x240 (2 nametables = 512x240 canvas).

## RLE/Palettes
- Real CPU `$8419` decoder traced (PRG bank 2). 26,673 tile/attribute load writes matched byte-for-byte to actual PPU writes; both nametables reconstructed identically to VRAM for 13 stages.
- Shared floor streams (0x5E75/0x5F2F) not modified. Chicago has 15 zero bytes; US Navy has a partially overlapped stream. Real write order handled.
- 16 background palette indices mapped to CPU ED6F writes. Las Vegas has 4 observed variants (animated) — locked. Safe editable indices only: Chicago 3, Los Angeles 2,10,11.

## Names
- 6 VS place names editable (fixed tables at 0x1D5B8 + 12*i). Daytona duplicate confirmed at 0x7156.
- US map labels use 2-row tile font; validated PRG offsets. 15 free tiles in CHR bank 31 allow extra letters (original 5x7). QUEBEC test confirmed.
- Hawaii has a shared CHR title used by 5 world intros. US Navy/USSR/Exercise have no independent place label.

## Editing
- `data/stages.json` is editable config; proof mirror in `workspace/stage_layout.json`.
- `tools/apply_stages.py`: names, proven palette entries, `tile_swap`, `full_nametable` (overlay 512x240 with tile transparency). Dedup/allocation/16x16 quadrant palette choice/exact RLE recompression. No relocation.
- `tools/prepare_stage_image.py` prepares user image and masks protected areas.

## Validation
- Demos: LA->NANTES, HAWAII->QUEBEC, Daytona tile edit, Chicago original image import, all 9 stages modified (144 CHR bytes). 0 protected pixels changed.
- 15 phase 2 + 11 phase 1 tests passed. IPS reapplication verified.
- FCEUX runtime checks only, not real-hardware certification.
