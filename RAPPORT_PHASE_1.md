# Phase 1 Report — Teams

**Gate 1: PASS (FCEUX).** The source ROM is unchanged. No experimental art or temporary names in the main config.

## Audit
- 15 teams / 23 source contexts: 4 playable US teams, 7 world circuit opponents (3 intro + 3 victory abbreviation/1 no-match), 4 playable world teams.
- 7 names appear in two blocks: 0x42A7 menu table and 0x5B28 load table.
- Scoreboard uses a dedicated 5x7 font; 3 verified variants (D, E, R).

## Build
- `data/teams.json` is the only editable config; `workspace/team_layout.json` is the proof mirror.
- `tools/apply_teams.py` applies exact-size, same-position, same-length replacements only.
- `tools/build.py` produces `build/patched.nes`, `build/patch.ips` (IPS reapplication verified), and `build/diff_report.json`.

## Validation
- 11 tests passed (`build/test_phase1_report.txt`), including recompilation, SHA, tile diffs, anchored edits, and IPS reapplication.
- FCEUX screenshots/traces/savestates captured for menus/matches/score.
- No real-hardware NES certification.
