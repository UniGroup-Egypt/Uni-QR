import json
import pathlib
import sys
import tempfile
import unittest

SERVICE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE / "wwwroot"))
import design_runner as runner  # noqa: E402

sys.path.insert(0, str(SERVICE))
import check_design  # noqa: E402

PAGE = "<title>صفحة</title><h1>hi</h1>"


def run(script, **inputs):
    with tempfile.TemporaryDirectory() as folder:
        pathlib.Path(folder, "design.py").write_text(script, encoding="utf-8")
        for name, data in inputs.items():
            pathlib.Path(folder, name.replace("__", ".")).write_bytes(data)
        return runner.run(folder, "design.py")


class WorkerTest(unittest.TestCase):
    def test_pyodide_is_loaded_under_the_worker_policy(self):
        # A static import is checked against the studio page's CSP, so Python never loads.
        source = (SERVICE / "wwwroot" / "worker.js").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?m)^\s*import\s[^(]")
        self.assertIn('import("https://cdn.jsdelivr.net/pyodide/', source)


class CheckToolTest(unittest.TestCase):
    def test_warns_about_modules_the_studio_does_not_have(self):
        found = check_design.studio_imports("import os, segno\nfrom PIL import Image\nfrom openpyxl.styles import Font\n")
        self.assertEqual([text.split(":")[0] for text in found], ["imports openpyxl", "imports segno"])


class RunnerTest(unittest.TestCase):
    def test_build_returns_html(self):
        out = run("SLUG='menu'\ndef build():\n    print('ok')\n    return %r\n" % PAGE)
        self.assertEqual(list(out["files"]), ["index.html"])
        self.assertEqual((out["title"], out["slug"], out["log"]), ("صفحة", "menu", "ok\n"))

    def test_build_returns_dict(self):
        out = run("def build():\n    return {'index.html': %r, 'a.css': 'x{}'}\n" % PAGE)
        self.assertEqual(sorted(out["files"]), ["a.css", "index.html"])

    def test_script_that_only_writes_files(self):
        out = run("import os\nos.makedirs('assets')\nopen('assets/a.svg','w').write('<svg/>')\n"
                  "open('index.html','w').write(%r)\nopen('debug.log','w').write('x')\nraise SystemExit(0)\n" % PAGE)
        self.assertEqual(sorted(out["files"]), ["assets/a.svg", "index.html"])

    def test_assets_are_published_and_data_files_are_not(self):
        out = run("def build():\n    return '<p>' + open('prices.csv').read()\n",
                  logo__png=b"img", prices__csv=b"secret,1")
        self.assertEqual(sorted(out["files"]), ["index.html", "logo.png"])

    def test_runtime_error_names_the_line(self):
        with self.assertRaises(runner.DesignError) as caught:
            run("x = 1\ndef build():\n    return x / 0\n")
        self.assertEqual(caught.exception.line, 3)
        self.assertIn("ZeroDivisionError", str(caught.exception))

    def test_syntax_error_names_the_line(self):
        with self.assertRaises(runner.DesignError) as caught:
            run("x = 1\ndef build(:\n")
        self.assertEqual(caught.exception.line, 2)

    def test_rejected_outputs(self):
        for script in ("x = 1\n",
                       "def build():\n    return 5\n",
                       "def build():\n    return {'index.html': 'a', 'web.config': 'b'}\n",
                       "def build():\n    return {'index.html': 'a', '../x.html': 'b'}\n",
                       "def build():\n    return {'index.html': 'a', '/x.html': 'b'}\n",
                       "def build():\n    return {'index.html': 'a', 'con.txt': 'b'}\n",
                       "def build():\n    return {'index.html': 'a', 'A.html': 'b', 'a.html': 'c'}\n",
                       "def build():\n    return {'index.html': 'a', 'a.txt': 'b', 'A.txt/c.txt': 'd'}\n",
                       "def build():\n    return 'x' * (11 * 1024 * 1024)\n",
                       "import sys\nsys.exit(3)\n"):
            with self.subTest(script=script), self.assertRaises(runner.DesignError):
                run(script)

    def test_json_entry_point(self):
        with tempfile.TemporaryDirectory() as folder:
            pathlib.Path(folder, "d.py").write_text("def build():\n    return 'a'\n")
            self.assertEqual(json.loads(runner.run_to_json(folder, "d.py"))["files"], {"index.html": "YQ=="})
            pathlib.Path(folder, "d.py").write_text("boom\n")
            self.assertEqual(json.loads(runner.run_to_json(folder, "d.py"))["line"], 1)


if __name__ == "__main__":
    unittest.main()
