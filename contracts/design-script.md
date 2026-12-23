# Design script contract

A design is one `.py` file, plus any files it needs (images, fonts, csv...), uploaded together in the studio.
The script runs in the visitor's own browser (Pyodide, Python 3.14), never on the server.

## Output

Use either or both:

```python
SLUG = "menu"                      # optional: suggested name in the link, /d/menu/

def build():
    return "<!DOCTYPE html>..."    # str: becomes index.html
    # or {"index.html": "...", "style.css": "...", "qr-logo.png": b"..."}
```

...or write files into the current folder. `index.html` is required.

| File | What happens to it |
|---|---|
| returned by `build()` or written by the script | published |
| uploaded next to the script: png jpg jpeg webp gif svg ico css js woff woff2 ttf pdf mp4 webm mp3 vcf | published |
| uploaded next to the script: anything else (csv, txt, json...) | readable by the script, not published |
| `qr-logo.png` | also drawn in the middle of the QR code |

`<title>` becomes the design's name in the list. Uploaded files land in one folder next to the script.

## Limits

50 files, 10 MB together, 60 seconds to run. Names: letters (any language), digits, space and `_ . ( ) @ , = -`,
at most 3 levels (`assets/img/a.png`). One `.py` file per upload.

## Modules

The standard library, Pillow, jinja2, PyYAML, pandas, numpy, lxml, beautifulsoup4, fontTools.

Not available: segno and qrcode (the studio draws the QR itself), openpyxl, reportlab, markdown.
Pillow has no Arabic shaping there, so put Arabic text in the HTML, not inside an image.

## The published page

- It is sandboxed: cookies, localStorage, sessionStorage and IndexedDB throw. Scripts, links, forms and
  external https resources work.
- Use relative paths (`logo.png`, not `/logo.png`): the page lives under `/d/<name>/`.
- Add a viewport meta tag, or it looks tiny on phones.

## Check before uploading

```bash
python3 services/designs/check_design.py services/designs/wwwroot/examples/iqibla.py -o /tmp/page
```

An error prints its line and reason. Warnings name things that run here and fail in the studio.
