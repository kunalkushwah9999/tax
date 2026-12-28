"""Generate crisp stdlib-only PNG PWA icons (192x192, 512x512, maskable-512) for Play Store TWA.

Zero external dependencies (pure struct + zlib). Run during Docker/OCI/Bubblewrap build
so binary PNG blobs do not bloat Git or trigger repo binary scanners.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import struct
import zlib

# Crisp 5x7 glyph bitmap for 'R'
_GLYPH_R = (
    "11110",
    "10001",
    "10001",
    "11110",
    "10100",
    "10010",
    "10001",
)


def _chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def render_icon_png(size: int, *, maskable: bool = False) -> bytes:
    rows = bytearray()
    glyph_scale = max(1, int(size * (0.42 if maskable else 0.54)) // 7)  # not money
    gw = 5 * glyph_scale
    gh = 7 * glyph_scale
    gx0 = (size - gw) // 2
    gy0 = (size - gh) // 2
    rad = 0 if maskable else size // 5

    for y in range(size):
        rows.append(0)  # filter type 0
        t = y / max(1, size - 1)  # not money
        bg_r = int(15 + (79 - 15) * t)  # #0f172a -> #4f46e5 gradient
        bg_g = int(23 + (70 - 23) * t)
        bg_b = int(42 + (229 - 42) * t)
        for x in range(size):
            # Rounded corner alpha mask for non-maskable icons
            alpha = 255
            if rad > 0:
                cx = rad if x < rad else (size - 1 - rad if x >= size - rad else x)
                cy = rad if y < rad else (size - 1 - rad if y >= size - rad else y)
                if (x - cx) ** 2 + (y - cy) ** 2 > rad * rad:
                    alpha = 0
            r, g, b = bg_r, bg_g, bg_b
            if gx0 <= x < gx0 + gw and gy0 <= y < gy0 + gh:
                px = (x - gx0) // glyph_scale
                py = (y - gy0) // glyph_scale
                if _GLYPH_R[py][px] == "1":
                    r, g, b = 255, 255, 255
            rows.extend((r, g, b, alpha))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate ReduceTaxPe PNG icons for Play Store TWA / PWA.")
    ap.add_argument("--out-dir", type=Path, default=Path("autoca/web"), help="Output directory")
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for fname, sz, mask in (
        ("icon-192.png", 192, False),
        ("icon-512.png", 512, False),
        ("icon-maskable-512.png", 512, True),
    ):
        dest = args.out_dir / fname
        data = render_icon_png(sz, maskable=mask)
        dest.write_bytes(data)
        print(f"wrote {dest} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
