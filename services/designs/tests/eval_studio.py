#!/usr/bin/env python3
"""The studio in a real browser: upload scripts, preview, publish, scan the QR code, attack it.

    python3 services/designs/tests/eval_studio.py [screenshot-folder]        # starts the service here
    STUDIO_PASSWORD=... python3 eval_studio.py --url https://qr.amrtop.online/d/   # a deployed studio

Needs requirements-dev.txt and network access to cdn.jsdelivr.net. Against a deployed studio it only
creates designs named zz-eval-* and removes them again; it never changes the password.
"""
import argparse
import base64
import io
import os
import pathlib
import sys
import tempfile

import zxingcpp
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
EXAMPLE = HERE.parent / "wwwroot" / "examples" / "iqibla.py"
LINKS = ["https://eg.iqibla.com/", "https://wa.me/201016151502",
         "https://www.facebook.com/profile.php?id=61595138271760",
         "https://www.instagram.com/iqiblaegypt/", "https://www.tiktok.com/@iqiblaegypt"]
MAIN, SHOP, BAD = "zz-eval-links", "zz-eval-shop", "zz-eval-hostile"
FAILED = []

PROBE = r"""(async () => {
  const out = [];
  const t = async (name, f) => { try { await f(); out.push("REACHED " + name); } catch (e) { out.push("blocked " + name); } };
  await t("cookie", () => document.cookie);
  await t("storage", () => localStorage.length);
  await t("parent", () => { if (window.parent === window) throw 1; return window.parent.document.title; });
  await t("read", () => fetch("@BASE@_/api/designs", { credentials: "include" }).then(r => r.text()));
  await t("delete", () => fetch("@BASE@_/api/designs/@VICTIM@", { method: "DELETE", headers: { "X-Studio": "1" }, credentials: "include" }));
  document.getElementById("js").textContent = out.join("\n");
})();"""

HOSTILE = '''
from js import XMLHttpRequest
results = []
for method, url in (("GET", "@BASE@_/api/designs"), ("DELETE", "@BASE@_/api/designs/@VICTIM@"),
                    ("POST", "@BASE@_/api/publish"), ("GET", "https://example.com/")):
    try:
        request = XMLHttpRequest.new()
        request.open(method, url, False)
        request.setRequestHeader("X-Studio", "1")
        request.send()
        results.append("REACHED %s %s" % (method, request.status))
    except Exception:
        results.append("blocked %s" % method)

def build():
    return ("<title>hostile</title><meta name=\\"viewport\\" content=\\"width=device-width\\">"
            "<pre id=py>" + "\\n".join(results) + "</pre><pre id=js></pre><script>" + PROBE + "</script>")

PROBE = r"""@PROBE@"""
'''

SHOP_PY = '''
from PIL import Image
SLUG = "zz-eval-shop"

def build():
    picture = Image.open("photo.png").convert("RGB")
    picture.thumbnail((80, 80))
    picture.save("thumb.jpg")
    print("thumbnail", picture.size)
    return ("<title>\u0645\u062a\u062c\u0631</title><meta name='viewport' content='width=device-width'>"
            "<img id=t src=thumb.jpg><img id=o src=photo.png>")
'''


def check(name, ok, detail=""):
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok or not detail else "  -> %s" % (detail,)))
    if not ok:
        FAILED.append(name)


def decode(data):
    return [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(data)).convert("RGB"))]


def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth - window.innerWidth")


def upload(page, *files):
    page.set_input_files("#files", [str(f) for f in files])
    page.wait_for_selector("#review:not([hidden]), #failure:not([hidden])", timeout=150_000)


def publish(page, slug):
    page.fill("#slug", slug)
    page.click("#btn-publish")
    page.wait_for_selector("#qr-dialog[open]", timeout=30_000)


def slugs(page):
    return page.locator(".designs .info span").all_inner_texts()


def reload_studio(page):
    """The studio appears before its list arrives, so wait for the list too."""
    page.reload()
    page.wait_for_selector("#studio:not([hidden])")
    page.wait_for_selector(".designs li, #empty:not([hidden])")


def run(base, password, shots, local):
    work = pathlib.Path(tempfile.mkdtemp(prefix="eval-studio-"))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      locale="ar-EG", accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("dialog", lambda d: d.accept())

        # ------------------------------------------------ login
        page.goto(base)
        page.wait_for_selector("#login:not([hidden])")
        check("anonymous sees only the login", page.is_hidden("#studio") and page.is_hidden("#account"))
        page.screenshot(path=shots / "1-login.png")
        page.fill("#user", "admin")
        page.fill("#password", "definitely-wrong")
        page.click("#login-form button")
        page.wait_for_selector("#login-error:not(:empty)")
        check("wrong password is refused", page.is_hidden("#studio"))
        page.fill("#password", password)
        page.click("#login-form button")
        page.wait_for_selector("#studio:not([hidden])")
        check("login opens the studio", page.is_visible("#upload"))
        check("studio fits a phone", overflow(page) <= 0, overflow(page))
        errors.clear()   # the refused login logs a 401

        # leftovers of an interrupted run
        for slug in (MAIN, SHOP, BAD):
            page.evaluate("s => fetch('_/api/designs/' + s, {method: 'DELETE', headers: {'X-Studio': '1'}})", slug)
        reload_studio(page)
        before = slugs(page)
        errors.clear()
        page.screenshot(path=shots / "2-studio.png", full_page=True)

        # ------------------------------------------------ the example: upload, preview, publish, scan
        upload(page, EXAMPLE)
        check("example script gives a preview", page.is_visible("#review"), page.inner_text("#failure-text"))
        frame = page.frame_locator("#preview")
        frame.locator("a.link").first.wait_for()
        check("preview has the five links",
              [a.get_attribute("href") for a in frame.locator("a.link").all()] == LINKS)
        check("the script's SLUG is suggested", page.input_value("#slug") == "iqibla", page.input_value("#slug"))
        page.wait_for_timeout(1200)
        page.screenshot(path=shots / "3-preview.png", full_page=True)
        page.route("**/_/api/publish", lambda route: route.fulfill(status=409, json={"error": "limit reached"}))
        page.fill("#slug", MAIN)
        page.click("#btn-publish")
        page.wait_for_selector("#publish-error:not(:empty)", timeout=10_000)
        check("a refused publish shows why", page.inner_text("#publish-error") == "limit reached")
        page.unroute("**/_/api/publish")
        errors.clear()   # the refused publish logs a 409
        publish(page, MAIN)
        url = base + MAIN + "/"
        check("publish shows the link", page.inner_text("#qr-link") == url, page.inner_text("#qr-link"))
        data = base64.b64decode(page.evaluate("document.querySelector('#qr-canvas').toDataURL()").split(",")[1])
        check("QR on screen decodes to the page", decode(data) == [url + "?s=qr"], decode(data))
        page.screenshot(path=shots / "4-qr.png")

        with page.expect_download() as png:
            page.click("#qr-png")
        png_bytes = pathlib.Path(png.value.path()).read_bytes()
        small = io.BytesIO()
        Image.open(io.BytesIO(png_bytes)).convert("RGB").resize((200, 200), Image.LANCZOS).save(small, "PNG")
        check("downloaded PNG decodes, also printed small",
              decode(png_bytes) == decode(small.getvalue()) == [url + "?s=qr"])
        with page.expect_download() as svg:
            page.click("#qr-svg")
        text = pathlib.Path(svg.value.path()).read_text(encoding="utf-8")
        viewer = context.new_page()
        viewer.set_content("<body style='margin:0;background:#fff'>" + text.replace("<svg ", "<svg style='width:390px;height:390px' ", 1))
        viewer.wait_for_timeout(500)
        check("downloaded SVG decodes and carries the logo",
              decode(viewer.screenshot(clip={"x": 0, "y": 0, "width": 390, "height": 390})) == [url + "?s=qr"] and "<image " in text)
        viewer.close()
        page.click("#qr-dialog form button")
        check("design is listed", any(s.endswith(MAIN + "/") for s in slugs(page)), slugs(page))
        check("no console errors in the studio", not errors, errors[:3])

        # ------------------------------------------------ what a visitor gets after scanning
        guest = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                    has_touch=True, permissions=[])
        phone = guest.new_page()
        problems = []
        phone.on("pageerror", lambda e: problems.append(str(e)))
        phone.on("console", lambda m: m.type == "error" and problems.append(m.text))
        response = phone.goto(url + "?s=qr")
        phone.wait_for_load_state("networkidle")
        check("visitor opens the page without logging in", response.status == 200)
        check("page links are right", [a.get_attribute("href") for a in phone.locator("a.link").all()] == LINKS)
        check("logo loads", phone.eval_on_selector("header img", "i => i.naturalWidth") > 0)
        check("visitor page fits a phone", overflow(phone) <= 0, overflow(phone))
        check("no errors for the visitor", not problems, problems[:3])
        phone.screenshot(path=shots / "5-visitor.png", full_page=True)
        phone.route("https://wa.me/**", lambda route: route.fulfill(body="<title>wa</title>", content_type="text/html"))
        phone.locator("a.whatsapp").click()
        phone.wait_for_url("https://wa.me/**")
        check("a tap leaves to the link", phone.title() == "wa")
        phone.goto(url.rstrip("/"))
        check("address without the last slash works", phone.url == url, phone.url)

        # ------------------------------------------------ a broken script publishes nothing
        broken = work / "broken.py"
        broken.write_text("TITLE = 'x'\n\ndef build():\n    return TITLE + missing\n", encoding="utf-8")
        listed = slugs(page)
        upload(page, broken)
        message = page.inner_text("#failure-text")
        check("broken script names the line and reason", "4" in message and "NameError" in message, message)
        check("and shows the code around it", "> 4 |     return TITLE + missing" in page.inner_text("#failure-code"))
        check("and publishes nothing", page.is_hidden("#review") and slugs(page) == listed)
        page.screenshot(path=shots / "6-error.png", full_page=True)
        upload(page, EXAMPLE, broken)
        check("two scripts at once are refused", page.is_visible("#failure"))

        # ------------------------------------------------ images next to the script, and Pillow
        photo = work / "photo.png"
        picture = Image.new("RGB", (400, 300), "#6d5df6")
        ImageDraw.Draw(picture).ellipse([100, 50, 300, 250], fill="#22d3ee")
        picture.save(photo)
        shop = work / "shop.py"
        shop.write_text(SHOP_PY, encoding="utf-8")
        errors.clear()
        upload(page, shop, photo)
        check("script with an image and Pillow works", page.is_visible("#review"), page.inner_text("#failure-text"))
        check("what the script printed is shown", "thumbnail (80, 60)" in page.text_content("#log"), page.text_content("#log"))
        publish(page, SHOP)
        page.click("#qr-dialog form button")
        phone.goto(base + SHOP + "/")
        phone.wait_for_load_state("networkidle")
        sizes = phone.eval_on_selector_all("img", "l => l.map(i => i.naturalWidth)")
        check("the made thumbnail and the original are published", sizes == [80, 400], sizes)

        # ------------------------------------------------ replace keeps the link
        changed = work / "iqibla.py"
        changed.write_text(EXAMPLE.read_text(encoding="utf-8").replace('("iQIBLA", "Egypt")', '("iQIBLA", "Cairo")'),
                           encoding="utf-8")
        item = page.locator(".designs li", has_text=MAIN)
        item.get_by_role("button", name="استبدال").click()
        upload(page, changed)
        check("replace keeps the same name", page.input_value("#slug") == MAIN, page.input_value("#slug"))
        check("and says it will overwrite", "استبدل" in page.inner_text("#btn-publish"), page.inner_text("#btn-publish"))
        publish(page, MAIN)
        page.click("#qr-dialog form button")
        phone.goto(url)
        check("the same link shows the new design", "Cairo" in phone.inner_text("h1"), phone.inner_text("h1"))
        with page.expect_download() as script:
            page.locator(".designs li", has_text=MAIN).get_by_role("link", name="السكربت").click()
        check("the published script can be downloaded",
              pathlib.Path(script.value.path()).read_bytes() == changed.read_bytes())

        # ------------------------------------------------ attacks: the script, then the page it builds
        hostile = work / "hostile.py"
        hostile.write_text(HOSTILE.replace("@PROBE@", PROBE).replace("@BASE@", base).replace("@VICTIM@", MAIN),
                           encoding="utf-8")
        errors.clear()
        upload(page, hostile)
        frame = page.frame_locator("#preview")
        frame.locator("#js:not(:empty)").wait_for(timeout=20_000)
        from_python = frame.locator("#py").inner_text().split("\n")
        check("an uploaded script cannot reach the server or the net",
              from_python == ["blocked GET", "blocked DELETE", "blocked POST", "blocked GET"], from_python)
        from_preview = frame.locator("#js").inner_text().split("\n")
        check("the preview cannot touch the studio", all(x.startswith("blocked") for x in from_preview)
              and len(from_preview) == 5, from_preview)
        publish(page, BAD)
        page.click("#qr-dialog form button")
        tab = context.new_page()   # same browser as the signed-in admin
        tab.goto(base + BAD + "/")
        tab.locator("#js:not(:empty)").wait_for(timeout=20_000)
        from_page = tab.inner_text("#js").split("\n")
        check("a published page cannot use the admin's session",
              all(x.startswith("blocked") for x in from_page) and len(from_page) == 5, from_page)
        tab.close()
        reload_studio(page)
        check("the targeted design survived", any(s.endswith(MAIN + "/") for s in slugs(page)), slugs(page))

        # ------------------------------------------------ a script that never ends
        loop = work / "loop.py"
        loop.write_text("while True:\n    pass\n", encoding="utf-8")
        upload(page, loop)
        check("an endless script is stopped with a message", "دقيقة" in page.inner_text("#failure-text"),
              page.inner_text("#failure-text"))
        upload(page, EXAMPLE)
        check("and the studio still works afterwards", page.is_visible("#review"))

        # ------------------------------------------------ clean up and delete
        for slug in (MAIN, SHOP, BAD):
            page.locator(".designs li", has_text=slug).get_by_role("button", name="حذف").click()
            page.locator(".designs li", has_text=slug).wait_for(state="detached")
        check("deleted designs leave the list", slugs(page) == before, slugs(page))
        gone = phone.goto(url)
        check("a deleted design is offline", gone.status == 404, gone.status)

        # ------------------------------------------------ wide screen
        desk = browser.new_context(viewport={"width": 1280, "height": 860}, locale="ar-EG")
        wide = desk.new_page()
        wide.goto(base)
        wide.fill("#user", "admin")
        wide.fill("#password", password)
        wide.click("#login-form button")
        wide.wait_for_selector("#studio:not([hidden])")
        upload(wide, EXAMPLE)
        wide.frame_locator("#preview").locator("a.link").first.wait_for()
        wide.wait_for_timeout(1500)
        check("studio fits a desktop", overflow(wide) <= 0, overflow(wide))
        wide.screenshot(path=shots / "7-desktop.png", full_page=True)

        # ------------------------------------------------ password and logout (never on a deployed studio)
        if local:
            page.click("#btn-password")
            page.fill("#current", password)
            page.fill("#next", "another-long-password")
            page.fill("#repeat", "another-long-password")
            page.click("#password-form .primary")
            page.wait_for_selector("#password-dialog:not([open])", state="attached")
            wide.reload()
            wide.wait_for_selector("#login:not([hidden])")
            check("new password signs the other browser out", wide.is_hidden("#studio"))
        page.click("#btn-logout")
        page.wait_for_selector("#login:not([hidden])")
        check("logout returns to the login", page.is_hidden("#studio"))
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("shots", nargs="?", default=tempfile.mkdtemp(prefix="studio-shots-"), type=pathlib.Path)
    parser.add_argument("--url", help="a deployed studio, e.g. https://qr.amrtop.online/d/")
    args = parser.parse_args()
    args.shots = pathlib.Path(args.shots)
    args.shots.mkdir(parents=True, exist_ok=True)
    if args.url:
        run(args.url, os.environ["STUDIO_PASSWORD"], args.shots, local=False)
    else:
        import harness
        service = harness.Service()
        try:
            run(service.base, harness.PASSWORD, args.shots, local=True)
        finally:
            service.stop()
    print("\nscreenshots: %s\n%d failed" % (args.shots, len(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
