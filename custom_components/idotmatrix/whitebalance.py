"""Per-device white balance for panels whose white has a color cast.

The white point is the RGB value that looks neutral white on the panel
(e.g. (255, 210, 100) for a panel that shows pure white as bluish). Every
color sent by the integration is scaled channel by channel with
white_point / 255, so white becomes the white point and black stays black.
(255, 255, 255) means "off": inputs are returned unchanged.

GIFs are corrected by rewriting only their color tables, so the rest of
the file (frame layout, LZW data, extensions) stays byte-identical to what
the device-safe encoder produced.
"""
from __future__ import annotations

from collections.abc import Sequence

from PIL import Image

NEUTRAL = (255, 255, 255)


def normalize_white_point(value: Sequence[int] | None) -> tuple[int, int, int]:
    """Return a valid (r, g, b) white point, NEUTRAL for missing input."""
    if not value or len(value) != 3:
        return NEUTRAL
    return tuple(max(0, min(255, int(v))) for v in value)


def is_neutral(white_point: Sequence[int] | None) -> bool:
    return normalize_white_point(white_point) == NEUTRAL


def _luts(white_point: Sequence[int]) -> tuple[list[int], list[int], list[int]]:
    wp = normalize_white_point(white_point)
    return tuple([round(v * w / 255) for v in range(256)] for w in wp)


def scale_color(color: Sequence[int], white_point: Sequence[int] | None) -> tuple[int, int, int]:
    """Correct a single RGB color."""
    r, g, b = (int(c) for c in color[:3])
    if is_neutral(white_point):
        return (r, g, b)
    lr, lg, lb = _luts(white_point)
    return (lr[r], lg[g], lb[b])


def apply_to_image(image: Image.Image, white_point: Sequence[int] | None) -> Image.Image:
    """Correct a PIL image (RGB/RGBA/P/L are converted to RGB, alpha kept)."""
    if is_neutral(white_point):
        return image
    lr, lg, lb = _luts(white_point)
    if image.mode == "RGBA":
        r, g, b, a = image.split()
        return Image.merge("RGBA", (r.point(lr), g.point(lg), b.point(lb), a))
    rgb = image if image.mode == "RGB" else image.convert("RGB")
    return rgb.point(lr + lg + lb)


def _patch_table(out: bytearray, start: int, entries: int, luts) -> None:
    lr, lg, lb = luts
    for i in range(start, start + entries * 3, 3):
        out[i], out[i + 1], out[i + 2] = lr[out[i]], lg[out[i + 1]], lb[out[i + 2]]


def _skip_sub_blocks(data: bytes, pos: int) -> int:
    while True:
        size = data[pos]
        pos += 1
        if size == 0:
            return pos
        pos += size


def apply_to_gif(gif_bytes: bytes, white_point: Sequence[int] | None) -> bytes:
    """Correct the global and local color tables of a GIF."""
    if is_neutral(white_point):
        return gif_bytes
    if gif_bytes[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("not a GIF")
    luts = _luts(white_point)
    out = bytearray(gif_bytes)
    flags = out[10]
    pos = 13
    if flags & 0x80:
        entries = 2 << (flags & 0x07)
        _patch_table(out, pos, entries, luts)
        pos += entries * 3
    while pos < len(out):
        block = out[pos]
        if block == 0x3B:          # trailer
            break
        if block == 0x21:          # extension: label + sub-blocks
            pos = _skip_sub_blocks(out, pos + 2)
        elif block == 0x2C:        # image descriptor
            flags = out[pos + 9]
            pos += 10
            if flags & 0x80:
                entries = 2 << (flags & 0x07)
                _patch_table(out, pos, entries, luts)
                pos += entries * 3
            pos = _skip_sub_blocks(out, pos + 1)   # LZW min code size + data
        else:
            raise ValueError(f"unexpected GIF block 0x{block:02x}")
    return bytes(out)
