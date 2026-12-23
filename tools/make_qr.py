#!/usr/bin/env python3
"""Build the iQIBLA QR code (PNG and SVG) and the share image from iqibla/assets/logo.png.

Usage: python3 tools/make_qr.py        (needs requirements-dev.txt)
"""
import base64
import pathlib

import segno
from PIL import Image, ImageDraw

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "iqibla" / "assets"
# "?s=qr" lets the web server log tell scans apart from typed or shared links.
URL = "https://qr.amrtop.online/iqibla/?s=qr"          # live today
COMPANY_URL = "https://qr.unigroup.eg/iqibla/?s=qr"    # print only once this address opens
CODES = {"iqibla-qr": URL, "iqibla-qr-unigroup": COMPANY_URL}
DARK, EYE, LIGHT, PLATE = "#111111", "#7a5410", "#ffffff", "#101011"
SCALE, BORDER = 40, 4      # pixels per module, quiet zone in modules
PLATE_MODULES = 9          # logo plate; error level H survives this with a wide margin


def modules(url=URL):
    """Return (size, [(x, y, is_eye)]) for every dark module, quiet zone excluded."""
    matrix = segno.make(url, error="h", micro=False, boost_error=False).matrix
    size = len(matrix)

    def is_eye(x, y):
        return (x < 7 and y < 7) or (x >= size - 7 and y < 7) or (x < 7 and y >= size - 7)

    return size, [(x, y, is_eye(x, y)) for y, row in enumerate(matrix) for x, v in enumerate(row) if v]


def plate_box(size):
    """Top-left corner and width of the logo plate, in modules including the quiet zone."""
    return BORDER + (size - PLATE_MODULES) / 2, PLATE_MODULES


def png(logo, url, stem):
    size, dark = modules(url)
    side = (size + 2 * BORDER) * SCALE
    img = Image.new("RGB", (side, side), LIGHT)
    draw = ImageDraw.Draw(img)
    for x, y, eye in dark:
        left, top = (x + BORDER) * SCALE, (y + BORDER) * SCALE
        draw.rectangle([left, top, left + SCALE - 1, top + SCALE - 1], fill=EYE if eye else DARK)

    start, width = plate_box(size)
    a, b = int(start * SCALE), int((start + width) * SCALE)
    draw.rectangle([a, a, b - 1, b - 1], fill=LIGHT)
    draw.rounded_rectangle([a + SCALE // 2, a + SCALE // 2, b - SCALE // 2, b - SCALE // 2],
                           radius=SCALE * 2, fill=PLATE)
    mark = logo.resize((int(width * SCALE * 0.66),) * 2, Image.LANCZOS)
    at = (side - mark.width) // 2
    img.paste(mark, (at, at), mark)
    img.save(ASSETS / (stem + ".png"), optimize=True)


def svg(url, stem):
    size, dark = modules(url)
    side = size + 2 * BORDER

    def path(eyes):
        return "".join("M%d %dh1v1h-1z" % (x + BORDER, y + BORDER) for x, y, eye in dark if eye == eyes)

    start, width = plate_box(size)
    mark = width * 0.66
    data = base64.b64encode((ASSETS / "logo.png").read_bytes()).decode()
    (ASSETS / (stem + ".svg")).write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s} {s}" width="{p}" height="{p}">\n'
        '<rect width="{s}" height="{s}" fill="{light}"/>\n'
        '<path fill="{dark}" shape-rendering="crispEdges" d="{d}"/>\n'
        '<path fill="{eye}" shape-rendering="crispEdges" d="{e}"/>\n'
        '<rect x="{a}" y="{a}" width="{w}" height="{w}" fill="{light}"/>\n'
        '<rect x="{ia}" y="{ia}" width="{iw}" height="{iw}" rx="2" fill="{plate}"/>\n'
        '<image x="{m}" y="{m}" width="{mw}" height="{mw}" href="data:image/png;base64,{data}"/>\n'
        '</svg>\n'.format(s=side, p=side * SCALE, light=LIGHT, dark=DARK, eye=EYE, plate=PLATE,
                          d=path(False), e=path(True), a=start, w=width, ia=start + 0.5, iw=width - 1,
                          m=(side - mark) / 2, mw=mark, data=data),
        encoding="utf-8")


def share_image(logo):
    img = Image.new("RGB", (600, 600), PLATE)
    mark = logo.resize((380, 380), Image.LANCZOS)
    img.paste(mark, (110, 110), mark)
    img.save(ASSETS / "share.png", optimize=True)


def main():
    logo = Image.open(ASSETS / "logo.png").convert("RGBA")
    for stem, url in CODES.items():
        png(logo, url, stem)
        svg(url, stem)
        print("built %s for %s" % (stem, url))
    share_image(logo)


if __name__ == "__main__":
    main()
