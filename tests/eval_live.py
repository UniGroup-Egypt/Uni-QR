#!/usr/bin/env python3
"""End-to-end check in a phone-sized browser. Usage: python3 tests/eval_live.py [base-url] [shot-dir]"""
import io
import mimetypes
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

import zxingcpp
from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import make_qr  # noqa: E402
from test_iqibla import EXPECTED_LINKS  # noqa: E402

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://qr.amrtop.online").rstrip("/")
SHOTS = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "/tmp/iqibla/critique")
FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" " + str(detail) if detail else ""))
    if not ok:
        FAILED.append(name)


def fetch(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 eval"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def decode(png_bytes):
    return [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(png_bytes)).convert("RGB"))]


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    for path in ("/", "/iqibla/", "/iqibla/assets/logo.png", "/iqibla/assets/share.png",
                 "/iqibla/assets/iqibla-qr.svg",
                 "/iqibla/assets/iqibla-qr-unigroup.svg"):
        status = fetch(path)[0]
        check("200 " + path, status == 200, status)
    for path in ("/.git/config", "/repo/.git/config", "/web.config", "/CLAUDE.md", "/deploy/deploy.ps1"):
        status = fetch(path)[0]
        check("not served " + path, status == 404, status)
    check("served QR decodes", decode(fetch("/iqibla/assets/iqibla-qr.png")[1]) == [make_qr.URL])

    check("served company QR decodes",
          decode(fetch("/iqibla/assets/iqibla-qr-unigroup.png")[1]) == [make_qr.COMPANY_URL])

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, width, height in (("phone", 390, 844), ("small-phone", 320, 568), ("desktop", 1280, 800)):
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=2)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))
            page.goto(BASE + "/iqibla/?s=qr", wait_until="networkidle")
            links = page.eval_on_selector_all("a.link", "els => els.map(e => e.href)")
            check(name + ": all links", links == EXPECTED_LINKS, links)
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check(name + ": no sideways scroll", overflow <= 0, overflow)
            page.screenshot(path=str(SHOTS / (name + ".png")), full_page=True)
            page.click("#show-qr")
            page.wait_for_function("document.querySelector('dialog img').complete && "
                                   "document.querySelector('dialog img').naturalWidth > 0")
            shot = page.screenshot(path=str(SHOTS / (name + "-qr.png")))
            check(name + ": QR on screen decodes", decode(shot) == [make_qr.URL])
            check(name + ": no script errors", not errors, errors)
            page.close()

        # Every button really navigates to its own site (the request is stopped at the edge).
        page = browser.new_page(viewport={"width": 390, "height": 844})
        for index, target in enumerate(EXPECTED_LINKS):
            page.goto(BASE + "/iqibla/")
            seen = []
            page.route(lambda url: not url.startswith(BASE) and "fonts." not in url,
                       lambda route: (seen.append(route.request.url), route.fulfill(body="ok")))
            page.locator("a.link").nth(index).click()
            page.wait_for_load_state()
            check("tap goes to " + target, seen[:1] == [target], seen[:1])
            page.unroute_all()

        svg_page = browser.new_page(viewport={"width": 1700, "height": 1700})  # the SVG opens at 1640px
        svg_page.goto(BASE + "/iqibla/assets/iqibla-qr.svg")
        check("served SVG decodes", decode(svg_page.screenshot()) == [make_qr.URL])

        # The same files served under the company host must offer the company code.
        def as_company(route):
            path = urllib.parse.urlsplit(route.request.url).path
            status, body = fetch(path)
            kind = "text/html; charset=utf-8" if path.endswith("/") else mimetypes.guess_type(path)[0]
            route.fulfill(status=status, body=body, content_type=kind)

        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.route("https://qr.unigroup.eg/**", as_company)
        page.goto("https://qr.unigroup.eg/iqibla/", wait_until="networkidle")
        page.click("#show-qr")
        page.wait_for_function("document.querySelector('dialog img').naturalWidth > 0")
        check("company host: QR on screen", decode(page.screenshot()) == [make_qr.COMPANY_URL])
        files = page.eval_on_selector_all("dialog a", "els => els.map(e => e.getAttribute('href'))")
        check("company host: downloads", files == ["assets/iqibla-qr-unigroup.png",
                                                   "assets/iqibla-qr-unigroup.svg"], files)
        page.close()

        # A share sheet that refuses must still hand the visitor the link.
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.add_init_script("navigator.share = () => Promise.reject(new DOMException('no', 'NotAllowedError'))")
        prompts = []
        page.on("dialog", lambda d: (prompts.append(d.default_value), d.accept()))
        page.goto(BASE + "/iqibla/", wait_until="networkidle")
        page.click("#share")
        page.wait_for_timeout(700)
        label = page.inner_text("#share").strip()
        check("refused share still gives the link", prompts == [BASE + "/iqibla/"] or label == "تم نسخ الرابط",
              prompts or label)
        page.close()

        # The existing card maker still produces a readable code.
        page = browser.new_page(viewport={"width": 1200, "height": 900})
        page.goto(BASE + "/", wait_until="networkidle")
        page.evaluate("sessionStorage.setItem('isAuthenticated', 'true')")
        page.reload(wait_until="networkidle")
        page.fill("#input-name", "Eval User")
        page.wait_for_timeout(800)
        data = page.evaluate("document.getElementById('qr-canvas').toDataURL()")
        with urllib.request.urlopen(data) as r:
            found = decode(r.read())
        check("root app builds a QR", bool(found) and found[0].startswith(BASE + "/?d="), found[:1])
        if BASE.startswith("https://"):
            page = browser.new_page()
            page.goto("http://" + BASE[8:] + "/iqibla/?s=qr", wait_until="networkidle")
            check("http is upgraded to https", page.url == BASE + "/iqibla/?s=qr", page.url)
        browser.close()

    print("\n%d failed" % len(FAILED))
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
