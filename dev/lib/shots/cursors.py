# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Mouse cursors of GNOME Adwaita theme, read from the theme installed on host
(Xcursor files) and converted to PNG images for the cursor overlay."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

THEME_DIR = Path("/usr/share/icons/Adwaita/cursors")
# Cursor size in CSS pixels, default of GNOME (org.gnome.desktop.interface
# cursor-size)
SIZE = 24

XCURSOR_MAGIC = b"Xcur"
XCURSOR_IMAGE_TYPE = 0xFFFD0002


@dataclass(frozen=True)
class Cursor:
    png: bytes
    # Hotspot in CSS pixels
    hotspot: tuple[float, float]
    # Size in CSS pixels
    size: int


def _png(width: int, height: int, rgba: bytes) -> bytes:
    """Encode RGBA pixels in PNG format."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    stride = width * 4
    raw = b"".join(
        b"\x00" + rgba[row * stride : (row + 1) * stride] for row in range(height)
    )
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _images(path: Path) -> dict[int, tuple[int, int, int, int, bytes]]:
    """Return images of the Xcursor file by nominal size: width, height, hotspot
    coordinates and premultiplied ARGB pixels (little-endian)."""
    data = path.read_bytes()
    magic, _, _, ntoc = struct.unpack_from("<4sIII", data, 0)
    if magic != XCURSOR_MAGIC:
        raise ValueError(f"{path} is not a Xcursor file")
    images = {}
    for index in range(ntoc):
        kind, _, position = struct.unpack_from("<III", data, 16 + 12 * index)
        if kind != XCURSOR_IMAGE_TYPE:
            continue
        _, _, nominal, _, width, height, xhot, yhot, _ = struct.unpack_from(
            "<9I", data, position
        )
        start = position + 36
        images.setdefault(
            nominal,
            (width, height, xhot, yhot, data[start : start + width * height * 4]),
        )
    return images


def _rgba(argb: bytes) -> bytes:
    """Convert premultiplied little-endian ARGB pixels to straight RGBA."""
    result = bytearray(len(argb))
    for offset in range(0, len(argb), 4):
        blue, green, red, alpha = argb[offset : offset + 4]
        if alpha:
            red, green, blue = (
                min(255, round(component * 255 / alpha))
                for component in (red, green, blue)
            )
        result[offset : offset + 4] = bytes((red, green, blue, alpha))
    return bytes(result)


@lru_cache
def load(name: str, scale: float = 1) -> Cursor:
    """Load the cursor with the given CSS name (ex: pointer, text), falling back
    to the default arrow, with the image matching the device scale factor."""
    if not THEME_DIR.exists():
        raise RuntimeError(
            f"Adwaita cursors not found in {THEME_DIR} (Debian/Ubuntu package "
            "adwaita-icon-theme)"
        )
    path = THEME_DIR / name
    if not path.exists() or name in ("auto", "inherit", "initial"):
        path = THEME_DIR / "default"
    images = _images(path)
    wanted = round(SIZE * scale)
    nominal = min(images, key=lambda size: (size < wanted, abs(size - wanted)))
    width, height, xhot, yhot, argb = images[nominal]
    ratio = nominal / SIZE
    return Cursor(
        _png(width, height, _rgba(argb)),
        (xhot / ratio, yhot / ratio),
        round(width / ratio),
    )
