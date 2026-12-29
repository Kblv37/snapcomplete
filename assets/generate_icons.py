"""Build snapcomplete multi-resolution ICO files using only the standard library."""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


SIZES = (16, 32, 48, 256)
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


def _segment_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    amount = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_squared))
    return math.hypot(px - (ax + amount * dx), py - (ay + amount * dy))


def _png(size: int, paused: bool) -> bytes:
    scale = 4
    background = (100, 116, 139) if paused else (37, 99, 235)
    glyph = (226, 232, 240) if paused else (255, 255, 255)
    amber = (245, 158, 11)
    points = ((0.65, 0.30), (0.40, 0.30), (0.32, 0.37), (0.32, 0.44),
              (0.39, 0.50), (0.61, 0.50), (0.68, 0.56), (0.68, 0.63),
              (0.61, 0.70), (0.35, 0.70))
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            totals = [0, 0, 0, 0]
            for sy in range(scale):
                py = (y + (sy + 0.5) / scale) / size
                for sx in range(scale):
                    px = (x + (sx + 0.5) / scale) / size
                    dx = min(px, 1 - px)
                    dy = min(py, 1 - py)
                    inside = (dx >= 0.20 or dy >= 0.20
                              or (dx - 0.20) ** 2 + (dy - 0.20) ** 2 <= 0.20 ** 2)
                    if not inside:
                        continue
                    color = background
                    if any(_segment_distance(px, py, *a, *b) <= 0.047
                           for a, b in zip(points, points[1:])):
                        color = glyph
                    if paused and (px - 0.77) ** 2 + (py - 0.23) ** 2 <= 0.075 ** 2:
                        color = amber
                    totals[0] += color[0]
                    totals[1] += color[1]
                    totals[2] += color[2]
                    totals[3] += 255
            if totals[3]:
                samples = scale * scale
                covered = totals[3] / 255
                row.extend((round(totals[0] / covered), round(totals[1] / covered),
                            round(totals[2] / covered), round(totals[3] / samples)))
            else:
                row.extend((0, 0, 0, 0))
        rows.append(bytes(row))
    raw = b"".join(rows)
    ihdr = struct.pack(">2I5B", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def build_icon(destination: Path, paused: bool) -> None:
    images = [_png(size, paused) for size in SIZES]
    header_size = 6 + 16 * len(images)
    offset = header_size
    entries = []
    for size, image in zip(SIZES, images):
        dimension = 0 if size == 256 else size
        entries.append(struct.pack("<BBBBHHII", dimension, dimension, 0, 0,
                                   1, 32, len(image), offset))
        offset += len(image)
    destination.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + b"".join(images))


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    build_icon(ASSETS / "snapcomplete.ico", paused=False)
    build_icon(ASSETS / "snapcomplete_paused.ico", paused=True)
