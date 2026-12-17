#!/usr/bin/env python3
"""The SP's own fonts, read from the firmware, for drawing true previews of our pages on the PC.

    python3 app1/tools/spfont.py out.png ["SAMPLE TEXT"]      # every font (needs Pillow)

Font header (g_fonts[id], 20 bytes): name, +4 u16 ?, +6 first char, +8 last char, +0xA char used for
others, +0xC cell width, +0xD height, +0x10 glyphs. Glyph (12 bytes): bitmap, +4 u16 width,
+6 u16 height, +8 u16 bytes per row; rows from the top, leftmost pixel in bit 7 or 0 (see glyph()).
"""
import inspect
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fwmem  # noqa: E402

G_FONTS = 0x80249A68
MEM = next(c for _, c in inspect.getmembers(fwmem, inspect.isclass) if hasattr(c, "word"))()


def glyph(font, ch):
    """(width, rows), each row a list of 0/1."""
    head = MEM.word(G_FONTS + 4 * font)
    first, last, other = struct.unpack("<HHH", MEM.read(head + 6, 6))
    c = ord(ch)
    if not first <= c <= last and "a" <= ch <= "z":
        c -= 32
    if not first <= c <= last:
        c = other
    bits, w, h, stride, _ = struct.unpack("<IHHHH", MEM.read(MEM.word(head + 0x10) + 12 * (c - first), 12))
    data = MEM.read(bits, h * stride)
    return w, [[data[y * stride + x // 8] >> (7 - x % 8) & 1 for x in range(w)] for y in range(h)]


def draw(put, font, x, y, text):
    for ch in text:
        w, rows = glyph(font, ch)
        for r, row in enumerate(rows):
            for c, on in enumerate(row):
                if on:
                    put(x + c, y + r)
        x += w
    return x


def main():
    from PIL import Image
    text = sys.argv[2] if len(sys.argv) > 2 else "ABCDEF 4/4 50%"
    img = Image.new("L", (420, 31 * 16 + 200), 0)
    y = 2
    for f in range(31):
        if f in (25, 26, 27, 28):
            continue
        draw(lambda a, b: 0 <= a < 420 and b < img.height and img.putpixel((a, b), 150), 0, 0, y, f"{f}")
        draw(lambda a, b: 0 <= a < 420 and b < img.height and img.putpixel((a, b), 255), f, 18, y, text)
        y += len(glyph(f, "A")[1]) + 4
    img = img.crop((0, 0, 420, y))
    img.resize((img.width * 3, img.height * 3), Image.NEAREST).save(sys.argv[1])


if __name__ == "__main__":
    main()
