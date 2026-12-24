"""Gate tests: local, deterministic, no network. Run: python3 -m unittest discover tests"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from html.parser import HTMLParser

import zxingcpp
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = ROOT / "iqibla"
sys.path.insert(0, str(ROOT / "tools"))
import make_company_site  # noqa: E402
import make_qr  # noqa: E402

EXPECTED_LINKS = [
    "https://eg.iqibla.com/",
    "https://wa.me/201016151502",
    "https://www.facebook.com/profile.php?id=61595138271760",
    "https://www.instagram.com/iqiblaegypt/",
    "https://www.tiktok.com/@iqiblaegypt",
]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.local, self.canonical = [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and "link" in a.get("class", "").split():
            self.links.append(a["href"])
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a["href"]
        for key in ("href", "src"):
            if a.get(key, "").startswith("assets/"):
                self.local.append(a[key])


def decode(image):
    return [r.text for r in zxingcpp.read_barcodes(image)]


class IqiblaPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = Page()
        cls.page.feed((PAGE / "index.html").read_text(encoding="utf-8"))

    def test_links_in_order_without_tracking(self):
        self.assertEqual(self.page.links, EXPECTED_LINKS)

    def test_every_local_asset_exists(self):
        self.assertTrue(self.page.local)
        for name in self.page.local:
            self.assertTrue((PAGE / name).is_file(), name)

    def test_qr_points_at_this_page(self):
        self.assertEqual(make_qr.COMPANY_URL.split("?")[0], self.page.canonical)

    def test_every_qr_png_decodes_full_size_and_small(self):
        for stem, url in make_qr.CODES.items():
            image = Image.open(PAGE / "assets" / (stem + ".png")).convert("RGB")
            for side in (image.width, 600, 300, 180):
                self.assertEqual(decode(image.resize((side, side), Image.LANCZOS)), [url], (stem, side))

    def test_every_svg_holds_every_module_of_its_url(self):
        for stem, url in make_qr.CODES.items():
            svg = (PAGE / "assets" / (stem + ".svg")).read_text(encoding="utf-8")
            drawn = {(int(x), int(y)) for x, y in re.findall(r"M(\d+) (\d+)h1v1h-1z", svg)}
            want = {(x + make_qr.BORDER, y + make_qr.BORDER) for x, y, _ in make_qr.modules(url)[1]}
            self.assertEqual(drawn, want, stem)


class CompanySiteTest(unittest.TestCase):
    def test_zip_is_self_contained_for_the_company_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(make_company_site.build(pathlib.Path(tmp) / "site.zip")) as z:
                names, page = set(z.namelist()), z.read("iqibla/index.html").decode("utf-8")
                routes = json.loads(z.read("_routes.json"))
                worker = z.read("_worker.js")
        self.assertEqual(routes["include"], ["/d", "/d/*"])
        self.assertEqual(worker, (ROOT / "tools" / "company_worker.js").read_bytes())
        parsed = Page()
        parsed.feed(page)
        self.assertEqual(parsed.links, EXPECTED_LINKS)
        self.assertEqual(parsed.canonical, make_qr.COMPANY_URL.split("?")[0])
        self.assertNotIn("https://qr.amrtop.online", page)
        self.assertIn("index.html", names)
        self.assertNotIn("iqibla/assets/iqibla-qr.png", names)
        for name in parsed.local:
            self.assertIn("iqibla/" + name, names)


@unittest.skipUnless(shutil.which("node"), "needs node")
class CompanyWorkerTest(unittest.TestCase):
    def test_forwarder(self):
        run = subprocess.run(["node", "--test", str(ROOT / "tests" / "company_worker_test.mjs")],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


class RootAppTest(unittest.TestCase):
    def test_both_pages_upgrade_http_to_https(self):
        # crypto.subtle (login) and navigator.share only work on https
        for path in (ROOT / "index.html", PAGE / "index.html"):
            source = path.read_text(encoding="utf-8")
            self.assertIn('location.replace("https:"', source, path)
            self.assertIn('"qr.unigroup.eg"', source, path)

    def test_a_refused_share_sheet_falls_back_to_copying(self):
        # behaviour is checked in a browser by tests/eval_live.py
        for path in (PAGE / "index.html", ROOT / "services/designs/wwwroot/examples/iqibla.py"):
            self.assertIn('error.name === "AbortError"', path.read_text(encoding="utf-8"), path)

    def test_card_maker_page_is_whole(self):
        # an edit once cut everything from a script tag to a much later one
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        for part in ("<style>", "</style>", "</head>", "<body", 'class="navbar"', "function renderLogin(",
                     "function renderEditor(", "function decodeProfileData(", "</body>", "</html>"):
            self.assertIn(part, source, part)

    def test_card_maker_scripts_are_pinned(self):
        # it shares an origin with the signed-in studio, so a changed CDN file must not run
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        tags = re.findall(r"<script[^>]*\bsrc=[^>]*>", source)
        self.assertTrue(tags)
        for tag in tags:
            self.assertIn('integrity="sha384-', tag)

    def test_no_plaintext_password_in_the_served_page(self):
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"password:\s*[\"']", source, re.I))


if __name__ == "__main__":
    unittest.main()
