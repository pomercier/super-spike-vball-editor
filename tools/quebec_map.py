"""Replace the Super Spike V'Ball USA State Select map & 50 US states with
a pixel-perfect Québec map, 'CHOIX DE RÉGION' title, accented Bank 112 glyphs,
and 50 geographically localized Québec cities (exact real-NES MMC3 compatibility).
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

from common import ROOT, validate_source
from stage_assets import colors, decode_tile
from stage_codec import decode_stream, encode_chunk, chunks_from_packets

DEFAULT_QUEBEC_IMAGE = ROOT / "assets/map/quebec_map_source.jpg"

# 50 Québec cities sorted alphabetically (indices 0..49) matching the 50 US states.
# Each entry: (display_name <= 14 chars, 2-char victory abbr, screen_x, screen_y)
# screen_x, screen_y are exact pixel centers of the blinking cursor dot on the 256x240 map.
# OAM sprite tile $01 has its 4x4 dot centered at (OAM_X + 4, OAM_Y + 5), so:
#   OAM_X = screen_x - 4, OAM_Y = screen_y - 5.
QUEBEC_CITIES = [
    ("ALMA",           "AL", 115, 136),
    ("AMOS",           "AM",  85, 136),
    ("BAIE-COMEAU",    "BC", 132, 135),
    ("BLANC-SABLON",   "BS", 179, 124),
    ("CHIBOUGAMAU",    "CH", 103, 129),
    ("CHISASIBI",      "CS",  81, 109),
    ("DRUMMONDVILLE",  "DR", 111, 152),
    ("FERMONT",        "FE", 135, 117),
    ("GASPÉ",          "GP", 148, 137),
    ("GATINEAU",       "GA",  94, 151),
    ("GRANBY",         "GR", 110, 154),
    ("INUKJUAK",       "IN",  86,  84),
    ("IVUJIVIK",       "IV",  88,  68),
    ("JOLIETTE",       "JO", 105, 149),
    ("KUUJJUAQ",       "KJ", 130,  89),
    ("KUUJJUARAPIK",   "KR",  88, 100),
    ("LA MALBAIE",     "LM", 122, 142),
    ("LA SARRE",       "LS",  80, 135),
    ("LA TUQUE",       "LT", 110, 142),
    ("LAVAL",          "LV", 103, 152),
    ("LÉVIS",          "LE", 119, 148),
    ("LONGUEUIL",      "LG", 106, 155),
    ("MANIWAKI",       "MW",  92, 148),
    ("MATAGAMI",       "MA",  87, 130),
    ("MATANE",         "MN", 135, 138),
    ("MONT-LAURIER",   "ML",  95, 146),
    ("MONTRÉAL",       "MT", 105, 153),  # index 26 -> Default 1P
    ("NATASHQUAN",     "NA", 163, 128),
    ("PERCÉ",          "PE", 148, 139),
    ("PORT-CARTIER",   "PC", 138, 132),
    ("QUÉBEC",         "QC", 117, 146),  # index 30 -> Default 2P
    ("RIMOUSKI",       "RM", 131, 141),
    ("RIV.-DU-LOUP",   "RL", 127, 143),
    ("ROBERVAL",       "RO", 112, 136),
    ("ROUYN-NORANDA",  "RN",  81, 138),
    ("SAGUENAY",       "SG", 119, 137),
    ("SALLUIT",        "SA",  99,  69),
    ("SCHEFFERVILLE",  "SC", 134, 104),
    ("SEPT-ÎLES",      "SI", 141, 130),
    ("SHAWINIGAN",     "SW", 109, 146),
    ("SHERBROOKE",     "SH", 114, 155),
    ("SOREL-TRACY",    "ST", 108, 150),
    ("ST-GEORGES",     "GE", 120, 151),
    ("ST-HYACINTHE",   "HY", 108, 153),
    ("ST-JÉRÔME",      "SJ", 101, 151),
    ("TADOUSSAC",      "TA", 125, 140),
    ("THETFORD MINES", "TM", 117, 151),
    ("TROIS-RIVIÈRES", "TR", 111, 148),
    ("VAL-D'OR",       "VD",  87, 139),
    ("VICTORIAVILLE",  "VI", 113, 151),
]

assert len(QUEBEC_CITIES) == 50
DEFAULT_1P_IDX = next(i for i, c in enumerate(QUEBEC_CITIES) if c[0] == "MONTRÉAL")
DEFAULT_2P_IDX = next(i for i, c in enumerate(QUEBEC_CITIES) if c[0] == "QUÉBEC")

# State select font mapping (CHR Bank 112, PPU $0C00-$0FFF -> tile IDs $C0-$FF)
# Native tiles: C0-D9 = A-Z, EA='.', EF="'", F4='-', 48=space (in names), FF=space (in BG)
# Custom French accents installed in verified unused Bank 112 slots:
#   F6 = É, EB = È, F5 = Î
STATE_CHAR_TO_BYTE = {chr(ord("A") + i): 0xC0 + i for i in range(26)}
STATE_CHAR_TO_BYTE.update({
    " ": 0x48,
    ".": 0xEA,
    "'": 0xEF,
    "-": 0xF4,
    "É": 0xF6,
    "È": 0xEB,
    "Î": 0xF5,
    "Ô": 0xED,
})

# Crisp 8x8 glyphs matching Bank 112 bold style (color index 2 = bitplane 1)
ACCENT_GLYPHS_112 = {
    0xF6: [  # É
        "....22..",
        "...22...",
        "2222222.",
        "22......",
        "222222..",
        "22......",
        "2222222.",
        "........",
    ],
    0xEB: [  # È
        "..22....",
        "...22...",
        "2222222.",
        "22......",
        "222222..",
        "22......",
        "2222222.",
        "........",
    ],
    0xF5: [  # Î
        "...22...",
        "..2..2..",
        "..2222..",
        "...22...",
        "...22...",
        "...22...",
        "..2222..",
        "........",
    ],
    0xED: [  # Ô
        "..222...",
        ".2...2..",
        ".22222..",
        "22...22.",
        "22...22.",
        "22...22.",
        ".22222..",
        "........",
    ],
}

# Tiny 3x5 pixel font for sharpening map labels (ONTARIO, LABRADOR, U.S.A.) on 208x96 map
TINY_FONT = {
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "D": ["110", "101", "101", "101", "110"],
    "I": ["111", "010", "010", "010", "111"],
    "L": ["100", "100", "100", "100", "111"],
    "N": ["101", "111", "111", "111", "101"],
    "O": ["111", "101", "101", "101", "111"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    ".": ["0",   "0",   "0",   "0",   "1"],
}


def _encode_glyph_2bpp(rows: list[str]) -> bytes:
    out = bytearray(16)
    for r, row in enumerate(rows):
        p0 = p1 = 0
        for ch in row:
            v = int(ch) if ch in "0123" else 0
            p0 = (p0 << 1) | (v & 1)
            p1 = (p1 << 1) | ((v >> 1) & 1)
        out[r] = p0
        out[r + 8] = p1
    return bytes(out)


def _encode_tile_indices(idxs: np.ndarray) -> bytes:
    out = bytearray(16)
    for r in range(8):
        p0 = p1 = 0
        for c in range(8):
            v = int(idxs[r, c])
            p0 = (p0 << 1) | (v & 1)
            p1 = (p1 << 1) | ((v >> 1) & 1)
        out[r] = p0
        out[r + 8] = p1
    return bytes(out)


def _decode_tile_indices(raw: bytes) -> np.ndarray:
    arr = np.zeros((8, 8), dtype=np.uint8)
    for r in range(8):
        p0, p1 = raw[r], raw[r + 8]
        for c in range(8):
            arr[r, c] = ((p0 >> (7 - c)) & 1) | (((p1 >> (7 - c)) & 1) << 1)
    return arr


def _draw_tiny_text(img: np.ndarray, x0: int, y0: int, text: str, fg_rgb, bg_rgb, pad_y: int = 2, pad_x: int = 2):
    # Clean rectangular box around text with bg_rgb first, then draw crisp 1px letters
    w = sum(len(TINY_FONT[ch][0]) + 1 for ch in text) - 1
    img[max(0, y0 - pad_y):min(img.shape[0], y0 + 5 + pad_y), max(0, x0 - pad_x):min(img.shape[1], x0 + w + pad_x)] = bg_rgb
    x = x0
    for ch in text:
        g = TINY_FONT[ch]
        gw = len(g[0])
        for dy in range(5):
            for dx in range(gw):
                if g[dy][dx] == "1":
                    img[y0 + dy, x + dx] = fg_rgb
        x += gw + 1


def _encode_rle_stream(data: bytes, start_cpu: int) -> bytes:
    """Encode arbitrary nametable bytes using Super Spike V'Ball's exact RLE format
    (verified against stage_codec.decode_stream), automatically chaining chunks
    whenever indexed Y approaches 250 so 6502 Y never wraps past 255!
    Tokens:
      0x01..0x3F + byte            : repeat byte n times (1..63)
      0x41..0x7F + n bytes         : literal run of n bytes (1..63)
      0x81..0xBF + r + byte        : repeat byte (n * r) times (1<=n<=63, 1<=r<=255)
      0x00 lo hi (hi != 0)         : chain to next chunk at CPU address lo|hi<<8
      0x00 0x00 0x00               : end of stream
    """
    tokens: list[bytes] = []
    n = len(data)
    i = 0
    while i < n:
        j = i + 1
        while j < n and data[j] == data[i]:
            j += 1
        run = j - i
        if run >= 3:
            rem = run
            b = data[i]
            while rem > 0:
                if rem <= 63:
                    tokens.append(bytes([rem, b]))
                    rem = 0
                elif rem <= 255:
                    tokens.append(bytes([0x81, rem, b]))
                    rem = 0
                else:
                    take = min(rem, 63 * 255)
                    # Split into exact multiple if possible, else 1*255
                    r = min(255, take)
                    tokens.append(bytes([0x81, r, b]))
                    rem -= r
            i = j
            continue
        lit_start = i
        i += 1
        while i < n and (i - lit_start) < 63:
            k = i + 1
            while k < n and data[k] == data[i] and (k - i) < 3:
                k += 1
            if (k - i) >= 3:
                break
            i += 1
        lit = data[lit_start:i]
        tokens.append(bytes([0x40 | len(lit)]) + lit)

    out = bytearray()
    chunk_y = 0
    for tok in tokens:
        if chunk_y + len(tok) + 3 > 250:
            next_cpu = start_cpu + len(out) + 3
            out.extend(bytes([0x00, next_cpu & 0xFF, next_cpu >> 8]))
            chunk_y = 0
        out.extend(tok)
        chunk_y += len(tok)
    out.extend(b"\x00\x00\x00")
    return bytes(out)


def build_quebec_map_assets(image_path: Path = DEFAULT_QUEBEC_IMAGE, max_tiles: int = 165):
    """Sample, sharpen, quantize, and tile-optimize the 208x96 Québec map."""
    m = json.loads((ROOT / "data/map_screen.json").read_text())
    g = next(x for x in m["groups"] if x["id"] == "map")

    # Palette: change ONLY pal[9] (0x28 -> 0x1A) so subpal 2 = [Black, Green, White, Teal]
    # for the left white border column (x=2) sharing attribute cell with Ontario green (x=3).
    pal = bytearray.fromhex(g["palette_records"][0]["original_hex"])
    pal[9] = 0x1A
    rgb = colors()
    subpals = [np.array([rgb[pal[q * 4 + i]] for i in range(4)], dtype=np.float32) for q in range(4)]

    # Extract inner map box from uploaded image (white border detected dynamically)
    arr = np.array(Image.open(image_path).convert("RGB"))
    H, W, _ = arr.shape
    white = (arr[:, :, 0] > 220) & (arr[:, :, 1] > 220) & (arr[:, :, 2] > 220)
    border_rows = np.where(white.mean(axis=1) > 0.5)[0]
    y_in0 = int(border_rows[border_rows < H // 2].max()) + 1
    y_in1 = int(border_rows[border_rows > H // 2].min())
    col_white = white[y_in0:y_in1].mean(axis=0)
    x_in0 = int(np.where((col_white > 0.5) & (np.arange(W) < W // 2))[0].max()) + 1
    x_in1 = int(np.where((col_white > 0.5) & (np.arange(W) > W // 2))[0].min())

    crop = arr[y_in0:y_in1, x_in0:x_in1]
    h_in, w_in, _ = crop.shape
    px = np.zeros((96, 208, 3), dtype=np.uint8)
    for y in range(96):
        cy = int(round((y + 0.5) * h_in / 96.0))
        y0, y1 = max(0, cy - 1), min(h_in, cy + 2)
        for x in range(208):
            cx = int(round((x + 0.5) * w_in / 208.0))
            x0, x1 = max(0, cx - 1), min(w_in, cx + 2)
            px[y, x] = np.median(crop[y0:y1, x0:x1].reshape(-1, 3), axis=0).astype(np.uint8)

    # Sharpen the 3 small dark-green-on-green labels so they are 100% crisp 1px pixel art
    dark_green = np.array(rgb[0x0A], dtype=np.uint8)
    land_green = np.array(rgb[0x1A], dtype=np.uint8)
    # Clear old JPEG-blurred text first, then place crisp pixel labels cleanly inside 16x16 attr cells
    px[57:67, 8:42] = land_green
    _draw_tiny_text(px, 11, 58, "ONTARIO", dark_green, land_green, pad_y=1, pad_x=1)
    px[44:54, 113:150] = land_green
    _draw_tiny_text(px, 115, 47, "LABRADOR", dark_green, land_green, pad_y=1, pad_x=1)
    _draw_tiny_text(px, 95, 89, "U.S.A.", dark_green, land_green, pad_y=1, pad_x=1)

    # Choose best subpalette per 16x16 attribute cell (ax in 2..28, ay in 8..18)
    attr_grid = {}
    for ay in range(8, 20, 2):
        for ax in range(2, 30, 2):
            pts = []
            for ty in (ay, ay + 1):
                for tx in (ax, ax + 1):
                    if 3 <= tx <= 28:
                        mx, my = (tx - 3) * 8, (ty - 8) * 8
                        pts.append(px[my:my + 8, mx:mx + 8].reshape(-1, 3))
            pts = np.concatenate(pts, axis=0).astype(np.float32)
            allowed = [2] if ax == 2 else ([0] if ax == 28 else [0, 1, 2, 3])
            best_q, best_e = 0, 1e18
            for q in allowed:
                d = np.min(np.sum((pts[:, None, :] - subpals[q][None, :, :]) ** 2, axis=2), axis=1).sum()
                if d < best_e:
                    best_e, best_q = d, q
            attr_grid[(ax, ay)] = best_q

    # Quantize all 26x12 = 312 map cells into 2bpp tiles
    cell_idxs = {}
    cell_bytes = {}
    cell_q = {}
    for ty in range(12):
        for tx in range(26):
            sx, sy = tx + 3, ty + 8
            q = attr_grid[(sx & ~1, sy & ~1)]
            block = px[ty * 8:(ty + 1) * 8, tx * 8:(tx + 1) * 8].astype(np.float32)
            dists = np.sum((block[:, :, None, :] - subpals[q][None, None, :, :]) ** 2, axis=3)
            idxs = np.argmin(dists, axis=2).astype(np.uint8)
            cell_idxs[(tx, ty)] = idxs
            cell_bytes[(tx, ty)] = _encode_tile_indices(idxs)
            cell_q[(tx, ty)] = q

    # Protect text & compass tiles from merging when trimming to <= max_tiles
    def is_protected(tx: int, ty: int) -> bool:
        if 1 <= tx <= 6 and 2 <= ty <= 3:  # QUÉBEC
            return True
        if 1 <= tx <= 5 and 7 <= ty <= 8:  # ONTARIO
            return True
        if 13 <= tx <= 19 and 5 <= ty <= 6:  # LABRADOR
            return True
        if 11 <= tx <= 15 and 10 <= ty <= 11:  # U.S.A.
            return True
        if 22 <= tx <= 25 and 2 <= ty <= 6:  # Compass N
            return True
        return False

    # Build frequency & RGB table for unique tiles, then merge closest non-protected pairs
    def unique_list():
        counts = {}
        for k, b in cell_bytes.items():
            counts[b] = counts.get(b, 0) + 1
        return counts

    while True:
        counts = unique_list()
        if len(counts) <= max_tiles:
            break
        # Find tile pair (src -> dst) with minimal visual RGB error * count
        # Never modify a protected cell!
        protected_tiles = {cell_bytes[k] for k in cell_bytes if is_protected(*k)}
        tile_q = {}
        for k, b in cell_bytes.items():
            tile_q.setdefault(b, cell_q[k])
        uniq = list(counts.keys())
        decoded = {b: _decode_tile_indices(b) for b in uniq}

        best_cost = 1e18
        best_pair = None
        for b_src in uniq:
            if b_src in protected_tiles:
                continue
            q = tile_q[b_src]
            rgb_src = subpals[q][decoded[b_src]]
            cnt = counts[b_src]
            for b_dst in uniq:
                if b_dst == b_src:
                    continue
                rgb_dst = subpals[q][decoded[b_dst]]
                err = float(np.sum((rgb_src - rgb_dst) ** 2)) * cnt
                if err < best_cost:
                    best_cost = err
                    best_pair = (b_src, b_dst)
        b_src, b_dst = best_pair
        for k, b in list(cell_bytes.items()):
            if b == b_src and not is_protected(*k):
                cell_bytes[k] = b_dst
                cell_idxs[k] = decoded[b_dst]

    # Render final 208x96 NES preview
    preview = np.zeros((96, 208, 3), dtype=np.uint8)
    for ty in range(12):
        for tx in range(26):
            q = cell_q[(tx, ty)]
            preview[ty * 8:(ty + 1) * 8, tx * 8:(tx + 1) * 8] = subpals[q][cell_idxs[(tx, ty)]].astype(np.uint8)

    return {
        "palette": bytes(pal),
        "attr_grid": attr_grid,
        "cell_bytes": cell_bytes,
        "unique_tiles": sorted(set(cell_bytes.values())),
        "preview_208x96": preview,
    }


_BASE_MAP_CACHE = None

def _normalize_nes_french(text: str, max_len: int) -> str:
    """Normalize French text to the exact supported Bank 112 charset (A-Z, É, È, Î, Ô, -, ', ., space)."""
    repl = {"À": "A", "Â": "A", "Ä": "A", "Ç": "C", "Ê": "E", "Ë": "E", "Ï": "I", "Ö": "O", "Ù": "U", "Û": "U", "Ü": "U", "Œ": "OE", "Æ": "AE", "’": "'"}
    out = []
    for ch in (text or "").strip().upper():
        ch = repl.get(ch, ch)
        for sub in ch:
            if sub in STATE_CHAR_TO_BYTE:
                out.append(sub)
            elif sub == " ":
                out.append(" ")
    return "".join(out)[:max_len].strip()


def render_quebec_base_image(image_path: Path = DEFAULT_QUEBEC_IMAGE) -> Image.Image:
    """Return cached 256x240 base preview of the quantized Québec map (without city dots)."""
    global _BASE_MAP_CACHE
    if _BASE_MAP_CACHE is not None and image_path == DEFAULT_QUEBEC_IMAGE:
        return _BASE_MAP_CACHE.copy()
    res = build_quebec_map_assets(image_path)
    base = Image.open(ROOT / "assets/map/map_ref.png").convert("RGB")
    base.paste(Image.fromarray(res["preview_208x96"]), (24, 64))
    # Clear old "STATE SELECT", "1P : CALIFORNIA", "2P : OREGON" areas so JS renders live labels cleanly
    draw = ImageDraw.Draw(base)
    draw.rectangle([0, 0, 255, 55], fill=(0, 0, 0))
    draw.rectangle([0, 168, 255, 239], fill=(0, 0, 0))
    if image_path == DEFAULT_QUEBEC_IMAGE:
        _BASE_MAP_CACHE = base.copy()
    return base


def get_quebec_preset(rom: bytes | None = None) -> dict:
    """Return default 50 Québec cities + live ROM Québec map state for the editor."""
    defaults = [
        {"index": i, "name": n, "abbr": a, "x": sx, "y": sy}
        for i, (n, a, sx, sy) in enumerate(QUEBEC_CITIES)
    ]
    active = False
    rom_cities = [dict(c) for c in defaults]
    rom_1p = DEFAULT_1P_IDX
    rom_2p = DEFAULT_2P_IDX
    if rom is not None and len(rom) >= 16 + 131072:
        prg = rom[16:16 + 131072]
        # Detect Québec map patch via shared $A239 map pointer in State Select descriptor 0x4302
        state_map_ptr = prg[0x4302] | (prg[0x4303] << 8)
        active = (state_map_ptr == 0xA239)
        if active:
            rom_1p = prg[0x1C9CB] if prg[0x1C9CB] < 50 else DEFAULT_1P_IDX
            rom_2p = prg[0x1C9CF] if prg[0x1C9CF] < 50 else DEFAULT_2P_IDX
            inv = {v: k for k, v in STATE_CHAR_TO_BYTE.items()}
            rom_cities = []
            for i in range(50):
                ptr_off = 0x1D50C + 2 * (0x14 + i)
                cpu = prg[ptr_off] | (prg[ptr_off + 1] << 8)
                noff = 0x1C000 + (cpu - 0xC000) if 0xC000 <= cpu <= 0xFFFF else 0x1D630 + 15 * i
                name = "".join(inv.get(b, " ") for b in prg[noff:noff + 14]).rstrip() or defaults[i]["name"]
                aoff = 0x1DD59 + 3 * i
                araw = prg[aoff:aoff + 2]
                abbr = araw.decode("ascii") if all(65 <= b <= 90 for b in araw) else defaults[i]["abbr"]
                oy, ox = prg[0x1D41D + 2 * i], prg[0x1D41E + 2 * i]
                rom_cities.append({"index": i, "name": name, "abbr": abbr, "x": int(ox) + 4, "y": int(oy) + 5})
    return {
        "default_title": "CHOIX DE RÉGION",
        "default_1p": DEFAULT_1P_IDX,
        "default_2p": DEFAULT_2P_IDX,
        "default_cities": defaults,
        "active_in_rom": active,
        "rom_default_1p": rom_1p,
        "rom_default_2p": rom_2p,
        "rom_cities": rom_cities,
    }


def apply_quebec_map(
    rom_bytes: bytes,
    image_path: Path = DEFAULT_QUEBEC_IMAGE,
    cities: list | None = None,
    default_1p: int | None = None,
    default_2p: int | None = None,
    title: str = "CHOIX DE RÉGION",
) -> tuple[bytes, dict]:
    """Patch a Super Spike V'Ball ROM (256 KiB original OR 384 KiB MMC3 8-stage)
    with the Québec map, customizable title, accented glyphs, and 50 editable Québec cities.
    """
    out = bytearray(rom_bytes)
    m = json.loads((ROOT / "data/map_screen.json").read_text())
    g = next(x for x in m["groups"] if x["id"] == "map")
    teams = json.loads((ROOT / "data/teams.json").read_text())

    # Resolve 50 cities (fall back to defaults for any missing/partial entries)
    resolved_cities = []
    for i, (dn, da, dx, dy) in enumerate(QUEBEC_CITIES):
        if cities and i < len(cities) and cities[i]:
            item = cities[i]
            if isinstance(item, dict):
                rn = _normalize_nes_french(str(item.get("name", dn)), 14) or dn
                ra_raw = "".join(c for c in str(item.get("abbr", da)).upper() if "A" <= c <= "Z")
                ra = (ra_raw + da)[:2]
                rx = max(24, min(230, int(item.get("x", dx))))
                ry = max(64, min(160, int(item.get("y", dy))))
            else:
                rn = _normalize_nes_french(str(item[0]), 14) or dn
                ra_raw = "".join(c for c in str(item[1]).upper() if "A" <= c <= "Z")
                ra = (ra_raw + da)[:2]
                rx = max(24, min(230, int(item[2])))
                ry = max(64, min(160, int(item[3])))
            resolved_cities.append((rn, ra, rx, ry))
        else:
            resolved_cities.append((dn, da, dx, dy))

    p1_idx = DEFAULT_1P_IDX if default_1p is None else max(0, min(49, int(default_1p)))
    p2_idx = DEFAULT_2P_IDX if default_2p is None else max(0, min(49, int(default_2p)))
    if p2_idx == p1_idx:
        p2_idx = (p1_idx + 1) % 50
    title_str = _normalize_nes_french(title or "CHOIX DE RÉGION", 26) or "CHOIX DE RÉGION"

    safe_slots = g["safe_tiles"]
    # Also check which safe_tiles are untouched outside rect=[3,8,26,12] across all 6 contexts
    untouched = set()
    for ctx in g["contexts"]:
        nt = bytes.fromhex(ctx["nametable_hex"])
        for y in range(30):
            for x in range(32):
                if not (3 <= x < 29 and 8 <= y < 20):
                    untouched.add(nt[y * 32 + x])
    free_slots = [s for s in safe_slots if s["tile_id"] not in untouched]
    res = build_quebec_map_assets(image_path, max_tiles=len(free_slots))

    # 1. Assign unique map patterns to free CHR slots in Banks 28, 29, 30
    # First check if any pattern matches an existing non-safe tile in Banks 28, 29, 30
    pat_to_tid = {}
    banks0 = g["contexts"][0]["banks"]  # [28, 29, 30, 112]
    chr_base = 16 + 131072
    for tid in range(192):  # Banks 28, 29, 30 (tile IDs 0x00..0xBF)
        if tid in untouched:
            off = chr_base + banks0[tid // 64] * 1024 + (tid % 64) * 16
            pat = bytes(out[off:off + 16])
            if pat in res["unique_tiles"] and pat not in pat_to_tid:
                pat_to_tid[pat] = tid

    slot_iter = iter(free_slots)
    chr_written = 0
    for pat in res["unique_tiles"]:
        if pat in pat_to_tid:
            continue
        slot = next(slot_iter)
        tid = slot["tile_id"]
        off = int(slot["chr_file_offset_hex"], 16)
        out[off:off + 16] = pat
        pat_to_tid[pat] = tid
        chr_written += 1

    # 2. Write palette 0x1EEEB (pal[9]: 28 -> 1A)
    pal_prg_off = int(g["palette_records"][0]["prg_offset_hex"], 16)
    out[16 + pal_prg_off:16 + pal_prg_off + 16] = res["palette"]

    # 3. Install French accented glyphs É ($F6), È ($EB), Î ($F5) in unused CHR Bank 112 slots
    bank112_off = chr_base + 112 * 1024
    for tid, rows in ACCENT_GLYPHS_112.items():
        slot_idx = tid - 0xC0
        out[bank112_off + slot_idx * 16:bank112_off + (slot_idx + 1) * 16] = _encode_glyph_2bpp(rows)

    # 4. Build updated map nametable rows (PPU $20E0..$229F = 14 rows * 32 = 448 bytes, y=7..20)
    nt_state = bytearray.fromhex(g["contexts"][0]["nametable_hex"])
    for ty in range(12):
        for tx in range(26):
            sx, sy = tx + 3, ty + 8
            nt_state[sy * 32 + sx] = pat_to_tid[res["cell_bytes"][(tx, ty)]]
    map_448 = bytes(nt_state[7 * 32:21 * 32])

    # Build updated title stream for State Select (PPU $2000..$20DF = 224 bytes, y=0..6)
    title_224 = bytearray([0xFF] * 224)
    tx0 = (32 - len(title_str)) // 2
    for i, ch in enumerate(title_str):
        title_224[5 * 32 + tx0 + i] = 0xFF if ch == " " else STATE_CHAR_TO_BYTE[ch]

    # Build updated attribute tables (64 bytes each) for State Select and 5 USA circuit intros
    def patch_attrs_plain(orig_nt_hex: str) -> bytes:
        nt_a = bytearray.fromhex(orig_nt_hex)
        for (ax, ay), q in res["attr_grid"].items():
            a_idx = 960 + (ay // 4) * 8 + (ax // 4)
            shift = ((ay % 4) // 2) * 4 + ((ax % 4) // 2) * 2
            nt_a[a_idx] = (nt_a[a_idx] & ~(3 << shift)) | (q << shift)
        return bytes(nt_a[960:1024])

    state_attr_64 = patch_attrs_plain(g["contexts"][0]["nametable_hex"])
    intro_attr_64 = patch_attrs_plain(g["contexts"][1]["nametable_hex"])

    # Pack streams cleanly into the reclaimed Bank 3 region 0x6239..0x651B (739 contiguous bytes!)
    region_start = 0x6239
    region_end = 0x651C

    def write_b3_stream(off: int, plain: bytes) -> tuple[int, int]:
        cpu = 0xA000 + (off - 0x6000)
        blob = _encode_rle_stream(plain, cpu)
        if off + len(blob) > region_end:
            raise ValueError(f"Bank 3 map RLE overflow at 0x{off:04x}: need {len(blob)} B, have {region_end - off} B")
        out[16 + off:16 + off + len(blob)] = blob
        return cpu, off + len(blob)

    p = region_start
    map_cpu, p = write_b3_stream(p, map_448)
    intro_attr_cpu, p = write_b3_stream(p, intro_attr_64)
    title_cpu, p = write_b3_stream(p, bytes(title_224))
    state_attr_cpu, p = write_b3_stream(p, state_attr_64)
    total_needed = p - region_start
    # Zero remaining unused bytes in region for cleanliness
    out[16 + p:16 + region_end] = bytes(region_end - p)

    # Update Bank 2 screen descriptor pointers:
    # State select descriptor (0x42F7..0x430C):
    #   0x42FE = title_cpu (was $A224)
    #   0x4302 = map_cpu   (was $A3BB -> now shares $A239!)
    #   0x430A = state_attr_cpu (was $A52D)
    def put16(prg_off: int, val: int):
        out[16 + prg_off] = val & 0xFF
        out[16 + prg_off + 1] = (val >> 8) & 0xFF

    put16(0x42FE, title_cpu)
    put16(0x4302, map_cpu)
    put16(0x430A, state_attr_cpu)
    # 5 USA circuit intro descriptors: map_cpu at 0x421E,4234,424A,4260,4276; intro_attr at +8
    for base in (0x421E, 0x4234, 0x424A, 0x4260, 0x4276):
        put16(base, map_cpu)
        put16(base + 8, intro_attr_cpu)

    # 5. Patch all 50 Québec cities: names (0x1D630), 2-letter abbrs (0x1DD59), cursor coords (0x1D41D)
    victory_tbl = {}
    for line in (ROOT / "workspace/victory_font.tbl").read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            victory_tbl[v if v else " "] = int(k, 16)

    for i, ((city, abbr, sx, sy), aff) in enumerate(zip(resolved_cities, teams["affiliations"])):
        if len(city) > 14:
            raise ValueError(f"Nom de ville trop long (>14): {city}")
        if len(abbr) != 2:
            raise ValueError(f"Abréviation invalide: {abbr}")
        # Name (14 bytes padded with 0x48 + 0xFF terminator) written to the EXACT
        # PRG address referenced by the ROM's $D50C[0x14 + i] string pointer table!
        # (Indices 28..33 and 39..40 have non-monotonic pointers in the original ROM.)
        ptr_off = 0x1D50C + 2 * (0x14 + i)
        str_cpu = out[16 + ptr_off] | (out[16 + ptr_off + 1] << 8)
        name_off = 0x1C000 + (str_cpu - 0xC000)
        enc_name = bytearray([0x48] * 14 + [0xFF])
        for j, ch in enumerate(city):
            enc_name[j] = STATE_CHAR_TO_BYTE[ch]
        out[16 + name_off:16 + name_off + 15] = enc_name

        # Victory 2-char abbreviation (2 bytes + 0x5B space/terminator) — indexed directly by i
        abbr_off = 0x1DD59 + 3 * i
        out[16 + abbr_off:16 + abbr_off + 2] = bytes([victory_tbl[abbr[0]], victory_tbl[abbr[1]]])

        # Cursor (Y, X) in PRG 0x1D41D + 2*i (dot center is OAM_X+4, OAM_Y+5)
        oam_y = max(59, min(155, sy - 5))
        oam_x = max(20, min(228, sx - 4))
        out[16 + 0x1D41D + 2 * i] = oam_y
        out[16 + 0x1D41E + 2 * i] = oam_x

    # 6. Set default 1P = MONTRÉAL (index 26) and 2P = QUÉBEC (index 30)
    # 0x1C9CA: A9 04 85 7F A9 24 85 80
    assert out[16 + 0x1C9CA] == 0xA9 and out[16 + 0x1C9CC] == 0x85 and out[16 + 0x1C9CD] == 0x7F
    assert out[16 + 0x1C9CE] == 0xA9 and out[16 + 0x1C9D0] == 0x85 and out[16 + 0x1C9D1] == 0x80
    out[16 + 0x1C9CB] = p1_idx
    out[16 + 0x1C9CF] = p2_idx
    # Bank 10 tie-breaker fallback (0x157D0: A9 04 85 80) -> also p1_idx
    if out[16 + 0x157D0] == 0xA9 and out[16 + 0x157D2] == 0x85 and out[16 + 0x157D3] == 0x80:
        out[16 + 0x157D1] = p1_idx

    # 6b. Relocate the 5 American Circuit intro map pins (PRG 0x1C6E8..0x1C6F1, stored as
    #     (oam_x, 232 - oam_y) in reverse stage order: Stage 4 -> Stage 0) onto Québec cities!
    #     Stage 0 = Thetford Mines (117,151), Stage 1 = Québec (117,146),
    #     Stage 2 = Montréal (105,153), Stage 3 = Saguenay (119,137), Stage 4 = Gaspé (148,137).
    circuit_pins_rev = [
        (148, 137),  # Stage 4 (Gaspé)
        (119, 137),  # Stage 3 (Saguenay)
        (105, 153),  # Stage 2 (Montréal)
        (117, 146),  # Stage 1 (Québec)
        (117, 151),  # Stage 0 (Thetford Mines)
    ]
    for idx, (cx, cy) in enumerate(circuit_pins_rev):
        ox = cx - 4
        oy_inv = 232 - (cy - 5)
        out[16 + 0x1C6E8 + 2 * idx] = ox
        out[16 + 0x1C6E9 + 2 * idx] = oy_inv

    # 7. Verify RLE decompression roundtrip on the patched PRG!
    prg = bytes(out[16:16 + 131072])
    dec_map, _ = decode_stream(prg, map_cpu, [2, 3, 14, 15], 0x20E0)
    assert dec_map == map_448, f"Map RLE roundtrip mismatch: {len(dec_map)} vs {len(map_448)}"
    dec_title, _ = decode_stream(prg, title_cpu, [2, 3, 14, 15], 0x2000)
    assert dec_title == bytes(title_224), "Title RLE roundtrip mismatch"
    dec_sattr, _ = decode_stream(prg, state_attr_cpu, [2, 3, 14, 15], 0x23C0)
    assert len(dec_sattr) == 64, "State attr RLE length mismatch"

    report = {
        "cities_count": len(resolved_cities),
        "default_1p": (p1_idx, resolved_cities[p1_idx][0]),
        "default_2p": (p2_idx, resolved_cities[p2_idx][0]),
        "title": title_str,
        "unique_map_tiles": len(res["unique_tiles"]),
        "chr_slots_written": chr_written,
        "chr_slots_available": len(free_slots),
        "rle_bytes_used": total_needed,
        "rle_bytes_available": region_end - region_start,
        "map_cpu": f"${map_cpu:04X}",
        "title_cpu": f"${title_cpu:04X}",
        "state_attr_cpu": f"${state_attr_cpu:04X}",
        "intro_attr_cpu": f"${intro_attr_cpu:04X}",
    }
    return bytes(out), report


def render_verification_image(out_path: Path, image_path: Path = DEFAULT_QUEBEC_IMAGE):
    """Render a 4x zoomed visual check of the quantized Québec map + all 50 city pins."""
    res = build_quebec_map_assets(image_path)
    base = Image.open(ROOT / "assets/map/map_ref.png").convert("RGB")
    base.paste(Image.fromarray(res["preview_208x96"]), (24, 64))
    # Save native 256x240 preview
    zoom = base.resize((256 * 4, 240 * 4), Image.NEAREST)
    draw = ImageDraw.Draw(zoom)
    for i, (name, abbr, sx, sy) in enumerate(QUEBEC_CITIES):
        cx, cy = sx * 4 + 2, sy * 4 + 2
        col = (255, 40, 40) if i == DEFAULT_1P_IDX else ((0, 220, 255) if i == DEFAULT_2P_IDX else (255, 255, 255))
        draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=col, outline=(0, 0, 0), width=2)
    zoom.save(out_path)
    return res


def make_ips_expanded(orig: bytes, target: bytes) -> bytes:
    """Standard IPS encoder supporting ROM size expansion (256 KiB -> 384 KiB)."""
    out = bytearray(b"PATCH")
    n = len(target)
    i = 0
    while i < n:
        ob = orig[i] if i < len(orig) else None
        if ob == target[i]:
            i += 1
            continue
        j = i + 1
        while j < n and (orig[j] if j < len(orig) else None) != target[j] and (j - i) < 0x8000:
            j += 1
        if i == 0x454F46:
            i -= 1
        chunk = target[i:j]
        out.extend(i.to_bytes(3, "big"))
        out.extend(len(chunk).to_bytes(2, "big"))
        out.extend(chunk)
        i = j
    out.extend(b"EOF")
    return bytes(out)


if __name__ == "__main__":
    from patch_gen import apply_ips

    scratch = Path("/home/pomercier/.gemini/antigravity/brain/4aae906f-d4f0-4574-a95e-c58892144429/scratch")
    scratch.mkdir(parents=True, exist_ok=True)
    render_verification_image(scratch / "quebec_50_cities_verify.png")
    print("Rendered scratch/quebec_50_cities_verify.png")

    orig_rom = (ROOT / "rom/original.nes").read_bytes()
    src_rom = ROOT / "build/Super_Spike_VBall_8Stages_Complete_MMC3.nes"
    if not src_rom.exists():
        src_rom = ROOT / "rom/original.nes"
    patched, rep = apply_quebec_map(src_rom.read_bytes())

    # Strictly verify ALL 50 cities via exact ROM $D50C pointers & 0x1D41D coords
    inv = {v: k for k, v in STATE_CHAR_TO_BYTE.items()}
    prg = patched[16:16 + 131072]
    for i, (city, abbr, sx, sy) in enumerate(QUEBEC_CITIES):
        ptr_off = 0x1D50C + 2 * (0x14 + i)
        str_cpu = prg[ptr_off] | (prg[ptr_off + 1] << 8)
        name_off = 0x1C000 + (str_cpu - 0xC000)
        decoded = "".join(inv[b] for b in prg[name_off:name_off + 14]).rstrip()
        oy, ox = prg[0x1D41D + 2 * i], prg[0x1D41E + 2 * i]
        assert decoded == city, f"Idx {i}: decoded '{decoded}' != '{city}'"
        assert (ox + 4, oy + 5) == (sx, sy), f"Idx {i}: ({ox+4},{oy+5}) != ({sx},{sy})"
        assert 78 <= sx <= 183 and 67 <= sy <= 157, f"Idx {i} ({city}) out of Quebec bounds: ({sx},{sy})"

    patch_bytes = make_ips_expanded(orig_rom, patched)
    assert apply_ips(orig_rom, patch_bytes) == patched, "IPS roundtrip failed!"
    print("Patched ROM report:", json.dumps(rep, indent=2, ensure_ascii=False))
    for name in ("Super_Spike_VBall_8Stages_Complete_MMC3", "Super_Spike_VBall_8Stages_QuebecMap_MMC3"):
        (ROOT / "build" / f"{name}.nes").write_bytes(patched)
        (ROOT / "build" / f"{name}.ips").write_bytes(patch_bytes)
        print(f"Wrote build/{name}.nes ({len(patched)} B) & verified build/{name}.ips ({len(patch_bytes)} B)")
