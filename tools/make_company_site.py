#!/usr/bin/env python3
"""Zip the company site for Cloudflare Pages drag and drop: the links page, plus a small forwarder
(tools/company_worker.js) so that designs published in the studio also open under the company address.

Usage: python3 tools/make_company_site.py [out.zip]
"""
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = ('<!DOCTYPE html>\n<meta charset="UTF-8">\n<title>iQIBLA Egypt</title>\n'
        '<meta http-equiv="refresh" content="0; url=/iqibla/">\n'
        '<a href="/iqibla/">iQIBLA Egypt</a>\n')


def build(out):
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("index.html", HOME)
        z.write(ROOT / "tools" / "company_worker.js", "_worker.js")
        # the forwarder only runs for designs; everything else is served as a plain file
        z.writestr("_routes.json", '{"version": 1, "include": ["/d", "/d/*"], "exclude": []}\n')
        for path in sorted((ROOT / "iqibla").rglob("*")):
            name = path.relative_to(ROOT).as_posix()
            # only the company code ships, so nobody downloads the other one from this site
            if not path.is_file() or path.name in ("iqibla-qr.png", "iqibla-qr.svg"):
                continue
            if name == "iqibla/index.html":
                page = path.read_text(encoding="utf-8")
                page = page.replace("https://qr.amrtop.online/", "https://qr.unigroup.eg/")
                z.writestr(name, page.replace("iqibla-qr.", "iqibla-qr-unigroup."))
            else:
                z.write(path, name)
    return out


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist" / "qr-unigroup-site.zip"))
