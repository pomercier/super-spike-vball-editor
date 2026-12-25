# Spike Studio — Local Web Editor

Local editor for Super Spike V'Ball (NES). It uses the verified Python toolchain and the original ROM as a read-only source.

## Start

From the project root:

```bash
./launch_editor.sh
```

Open: http://127.0.0.1:8766

## Load a modified ROM

1. Click **📥 Load a modified ROM (.nes)**.
2. Select your ROM.
3. Open a stage/screen page — the editor shows the **actual loaded ROM state**.

If you updated the code, restart the server.

## Notes

- The original ROM is never modified.
- Exports are generated locally (ROM/IPS/project JSON).
- For real hardware safety, keep MMC3/2C02 constraints and validate in FCEUX (initial view, camera scroll, post-POINT + crowd tick).
