# Phase 3 Report — Map / Screens / Web Editor

**Gate 3 PASS in FCEUX for mapped resources. Local web editor V0.3 implemented.**

## Audit
- State selection map (1P/2P), 5 US circuit intro maps: shared BG CHR 28,29,30; bank 112 state selection font; bank 31 title/US labels.
- Illustrated window tiles x=3..28, y=8..19 (208x96 px). Engine protects frame, headers, dynamic labels, OAM sprites.
- 50 cursor coordinates (Y,X) at PRG 0x1D41D verified by 50 visible cursor captures. OAM blink hides Y to 0xF0 without moving position.
- 4 duo portraits (128x80, banks 52–59, 8px PPU offset) and 7 world/special intro illustrations (banks 32–45), same 128x80 zone. Titles/names protected.
- 17 screen contexts mapped into 12 groups. 17,426 RLE loader writes verified; palettes, exact offsets, editable indices, 16x16 attributes, chained data, banks, and zones recorded.
- 1,505 editable CHR slots for map/screen groups (+941 stage slots). 92/128 banks identified in traces.

## Conversion and tests
- `tools/apply_map.py`: original PNG 256x240, 128x128 sheets, safe palettes, tile replacement/rearrangement. Canonical dedup, exclusive slot allocation, one palette per 16x16 quadrant, NES 2bpp encoding, exact-size RLE. No relocation.
- Demos: abstract map/portrait/intro original art (1,736 bytes changed), original templates for all 12 groups (5,688 bytes), combined demo via web API (1,844 bytes).
- 50+50 affiliations × (original ROM + demo ROM) = 200 real match confirmations/launches verified (real match BG, RAM affiliation, OAM cursors). Map screenshots outside modified window identical.
- 13 phase 3 + 6 web API + 15 phase 2 + 11 phase 1 = 45 tests passed. Source and main build unchanged (0 bytes).

## Web editor
- `web_editor/`: local HTML/CSS/JS + Flask server, uses tested Python engine. Supports names, 9 stages, 12 screens, palettes, real build preview, image import/simplification, grid/camera/masks, tile drawing, expert CHR editing, export JSON/ROM/IPS/diff.
- Run `./launch_editor.sh` then open http://127.0.0.1:8766.
- No ROM upload to internet. Localhost only.
