"""Hunch's application icon (spec Stage 2 app icon, I1, I2, I6, I8).

The icon is the tray's green "monitoring" dot. ``ico_bytes`` computes it from
the circle's geometry alone, in integer arithmetic, with no Pillow, no camera
and no file input, so it is identical on every run and every machine.
``scripts/make_icon.py`` writes it to ``ICON_PATH``, and a test checks that the
committed file still equals it.

Every user of the icon reads ``icon.ICON_PATH`` at call time, never a copy, so
tests can point it at a temporary or missing file.
"""

from __future__ import annotations

import logging
import math
import struct
from functools import cache
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

#: The committed icon file, inside the package so it ships with it.
ICON_PATH = Path(__file__).resolve().parent / "assets" / "hunch.ico"
#: Windows picks among these for the shell's small/large icons at 100-250 % scaling;
#: 256 is the size Explorer and Start use for large views (spec I1).
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
#: The tray's "monitoring" green, tray.COLOURS[GREEN] (spec decision 1). Kept as a
#: literal so this module imports nothing from the app; a unit test keeps them equal.
GREEN = (46, 160, 67)
#: The tray draws a 64 px dot with a 4 px margin (tray.icon_image): radius 28/64 of
#: the side, i.e. 7/8 of the half side. Stored as a fraction for integer maths.
RADIUS_NUM, RADIUS_DEN = 7, 8
#: Sub-samples per pixel along each axis for anti-aliased edges (4 x 4 = 16
#: coverage levels, enough that the edge shows no visible steps even at 256 px).
SUPERSAMPLE = 4
#: BITMAPINFOHEADER size; the ICO format stores each image as a headerless DIB.
_DIB_HEADER_SIZE = 40
#: ICONDIR is 6 bytes, then one 16-byte ICONDIRENTRY per image.
_DIR_SIZE, _ENTRY_SIZE = 6, 16


def _coverage_rows(side: int) -> list[list[int]]:
    """For each pixel, how many of its SUPERSAMPLE**2 sub-samples fall inside the dot.

    Sub-sample k along an axis sits at (2k + 1) / (2 * SUPERSAMPLE) px. Measured in
    those half-sub-sample units the centre is at ``side * SUPERSAMPLE`` and the
    radius is ``side * SUPERSAMPLE * 7/8``, so the test stays in integers.
    """
    s = SUPERSAMPLE
    centre = side * s
    # (8 d)^2 <= (7 side s)^2  <=>  d <= radius, for d in half-sub-sample units.
    radius_sq = (RADIUS_NUM * side * s) ** 2
    rows: list[list[int]] = []
    for y in range(side):
        counts = [0] * side
        for j in range(s):
            dy = 2 * (y * s + j) + 1 - centre
            room = radius_sq - (RADIUS_DEN * dy) ** 2
            if room < 0:
                continue
            half = math.isqrt(room // RADIUS_DEN**2)  # largest |dx| still inside
            # Sub-sample columns k with |2k + 1 - centre| <= half.
            first = -((half - centre + 1) // 2)  # ceil((centre - half - 1) / 2)
            last = (centre + half - 1) // 2
            for x in range(max(first // s, 0), min(last // s, side - 1) + 1):
                lo, hi = max(first, x * s), min(last, x * s + s - 1)
                counts[x] += max(hi - lo + 1, 0)
        rows.append(counts)
    return rows


def _image(side: int) -> bytes:
    """One ICO entry: BITMAPINFOHEADER, 32-bit BGRA pixels bottom-up, then the AND mask."""
    samples = SUPERSAMPLE**2
    rows = _coverage_rows(side)
    pixels = bytearray()
    for counts in reversed(rows):  # DIBs store the bottom row first
        for count in counts:
            alpha = (510 * count + samples) // (2 * samples)  # round(255 * count / samples)
            if alpha:
                pixels += bytes((GREEN[2], GREEN[1], GREEN[0], alpha))
            else:
                pixels += b"\x00\x00\x00\x00"
    # 1-bit mask, rows padded to 32 bits; a set bit marks a fully transparent pixel.
    mask_row_bytes = (side + 31) // 32 * 4
    mask = bytearray()
    for counts in reversed(rows):
        row = bytearray(mask_row_bytes)
        for x, count in enumerate(counts):
            if count == 0:
                row[x // 8] |= 0x80 >> (x % 8)
        mask += row
    header = struct.pack(
        "<IiiHHIIiiII",
        _DIB_HEADER_SIZE,
        side,
        2 * side,  # an ICO DIB's height counts the colour image and the mask
        1,  # planes
        32,  # bits per pixel
        0,  # BI_RGB, uncompressed
        len(pixels) + len(mask),
        0,
        0,
        0,
        0,
    )
    return header + bytes(pixels) + bytes(mask)


@cache
def ico_bytes() -> bytes:
    """The whole .ico file: every size in SIZES (spec I1, I2)."""
    images = [_image(side) for side in SIZES]
    directory = struct.pack("<HHH", 0, 1, len(SIZES))  # reserved, type 1 = icon, count
    offset = _DIR_SIZE + _ENTRY_SIZE * len(SIZES)
    for side, image in zip(SIZES, images, strict=True):
        stored = 0 if side == 256 else side  # a byte field: 0 means 256
        directory += struct.pack("<BBBBHHII", stored, stored, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    return directory + b"".join(images)


def existing_icon() -> Path | None:
    """``ICON_PATH`` if the file exists; otherwise log a warning and return None (I6)."""
    path = ICON_PATH
    if path.is_file():
        return path
    log.warning("icon file %s is missing; using the default Windows icon", path)
    return None


def set_window_icon(root: Any) -> None:
    """Give a Tk window (and its dialogs) the Hunch icon; never raises (spec I8)."""
    path = ICON_PATH
    if not path.is_file():
        return
    try:
        root.iconbitmap(default=str(path))
    except Exception as error:  # tkinter.TclError, or anything else: keep Tk's icon
        log.warning("could not set the window icon: %r", error)
