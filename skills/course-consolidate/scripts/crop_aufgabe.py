#!/usr/bin/env python3
"""Crop single Aufgabe pages of an Altklausur PDF into partial images: removes the header (running header + page
number), trims the surrounding whitespace automatically and writes PNGs.

Usage:
    python crop_aufgabe.py <pdf path> <first page (1-based)> <last page> <output prefix> [--dpi 200] [--header-pt 85]

One image per page: <output prefix>_01.png, _02.png, ...
"""
import sys
import fitz
from PIL import Image
import io


def autotrim(img: Image.Image, pad=12, bg_thresh=250):
    gray = img.convert("L")
    bbox = gray.point(lambda p: 0 if p >= bg_thresh else 255).getbbox()
    if bbox is None:
        return img
    l, t, r, b = bbox
    l = max(0, l - pad)
    t = max(0, t - pad)
    r = min(img.width, r + pad)
    b = min(img.height, b + pad)
    return img.crop((l, t, r, b))


def main():
    args = sys.argv[1:]
    dpi = 200
    header_pt = 85
    pos = []
    i = 0
    while i < len(args):
        if args[i] == "--dpi":
            dpi = int(args[i + 1]); i += 2
        elif args[i] == "--header-pt":
            header_pt = float(args[i + 1]); i += 2
        else:
            pos.append(args[i]); i += 1
    pdf_path, p_start, p_end, out_prefix = pos[0], int(pos[1]), int(pos[2]), pos[3]

    doc = fitz.open(pdf_path)
    n = 0
    for pno in range(p_start - 1, p_end):
        page = doc[pno]
        rect = page.rect
        clip = fitz.Rect(rect.x0, rect.y0 + header_pt, rect.x1, rect.y1)
        pix = page.get_pixmap(dpi=dpi, clip=clip)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        img = autotrim(img)
        n += 1
        out_path = f"{out_prefix}_{n:02d}.png"
        img.save(out_path)
        print("saved", out_path, img.size)


if __name__ == "__main__":
    main()
