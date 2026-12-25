"""Exercise the normal web endpoints on original, varied input images."""
import base64
import io
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web_editor"))
from server import ORIGINAL, SHA, STAGES, app, stage_preview
from panorama_fit import region_mask
from patch_gen import apply_ips

OUT = ROOT / "build/scenery_fidelity/release"
RNG = np.random.default_rng(42)


def encode(image, fmt):
    stream = io.BytesIO()
    image.save(stream, format=fmt)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(stream.getvalue()).decode()


def example(index):
    if index == 0:
        return Image.new("RGB", (1, 1), "black"), "PNG", "scene"
    w, h = [(392, 240), (160, 280), (512, 112), (128, 128)][index % 4]
    y, x = np.indices((h, w))
    if index % 3 == 0:
        rgb = RNG.integers(0, 256, (h, w, 3), dtype=np.uint8)
    else:
        rgb = np.stack(((x * 5 + y) % 256, (x + y * 3) % 256, (x * 3 + y * 7) % 256), axis=2).astype(np.uint8)
    img = Image.fromarray(rgb)
    if index % 3 == 2:
        img.putalpha(Image.fromarray(np.where(x < w // 3, 0, 200).astype(np.uint8)))
        return img, "PNG", "backdrop"
    return img, ("JPEG" if index % 3 == 1 else "WEBP"), ("backdrop" if index % 2 else "scene")


def request(client, path, payload):
    response = client.post(path, json=payload)
    assert response.status_code == 200, (path, response.status_code, response.json)
    return response.json


def pixels(value):
    img = Image.open(io.BytesIO(base64.b64decode(value.split(",", 1)[1])))
    return np.asarray(img.convert("RGB"))


def main():
    client = app.test_client()
    project = {"source_sha256": SHA, "stages": {}}
    evidence = {}
    for index, (ident, stage) in enumerate(STAGES.items()):
        if ident == "los_angeles":
            entry = json.loads((OUT / "project.json").read_text())["stages"][ident]
            fmt, placement = "WEBP", "scene"
            result = json.loads((OUT / "optimization.json").read_text())
        else:
            image, fmt, placement = example(index)
            entry = {"image_kind": "panorama", "mode": "panorama", "image": encode(image, fmt),
                     "panorama_options": {"placement": placement, "preserve_animated": True}}
            separate = {"source_sha256": SHA, "stages": {ident: entry}}
            response = request(client, "/api/stage-optimize", {"project": separate, "id": ident})
            entry["panorama_options"] = response["options"]
            result = response["optimization"]
        project["stages"][ident] = entry
        assert result["winner"]["runtime_stable_profile"], ident
        evidence[ident] = {"format": fmt, "placement": placement, "candidates": result["tested"]}
        print(ident, evidence[ident], flush=True)

    built = request(client, "/api/compile", project)
    rom = base64.b64decode(built["rom"])
    assert apply_ips(ORIGINAL, base64.b64decode(built["patch"])) == rom
    assert built["report"]["code_logic_untouched_verified"]
    assert len(rom) == len(ORIGINAL) and rom[:16] == ORIGINAL[:16]

    baseline = {"source_sha256": SHA}
    for ident, stage in STAGES.items():
        row = evidence[ident]
        if row["placement"] == "backdrop":
            before = np.asarray(stage_preview(ORIGINAL, stage))
            after = np.asarray(stage_preview(rom, stage))
            mask = np.asarray(region_mask(stage, placement="backdrop")) > 0
            assert np.array_equal(before[~mask], after[~mask]), ident
            assert np.any(before[mask] != after[mask]), ident
        before = request(client, "/api/stage-emulator", {"project": baseline, "id": ident})
        after = request(client, "/api/stage-emulator", {"project": project, "id": ident})
        assert before["score"] == after["score"], (ident, before["score"], after["score"])
        assert after["sha256"] == built["report"]["patched_sha256"]
        row["score"] = after["score"]
        row["captures"] = len(after["captures"])
        row["lower_pixels_different"] = sum(
            int(np.any(pixels(before["captures"][key])[176:] != pixels(after["captures"][key])[176:], axis=2).sum())
            for key in after["captures"]
        )
        assert row["lower_pixels_different"] == 0, (ident, row)
        print(ident, "FCEUX", row["score"], row["lower_pixels_different"], flush=True)

    (OUT / "compatibility.json").write_text(json.dumps(evidence, indent=2))
    (OUT / "compatibility_diff.json").write_text(json.dumps(built["report"], indent=2))


if __name__ == "__main__":
    main()
