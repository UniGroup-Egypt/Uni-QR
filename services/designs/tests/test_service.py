"""Service tests over real HTTP: access, upload, publish and attacks. Skipped without the .NET SDK."""
import contextlib
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import harness
from harness import b64
import publish_design


def draft(html="<title>T</title>v1", files=None, **extra):
    body = {"script": {"name": "menu.py", "data": b64("def build(): pass")}, "inputs": [],
            "files": [{"name": n, "data": b64(d)} for n, d in (files or {"index.html": html}).items()], "title": "T"}
    body.update(extra)
    return body


@unittest.skipUnless(harness.DOTNET, "set DOTNET=/path/to/dotnet")
class ServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = harness.Service()
        cls.cookie = cls.s.login()[1]

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def api(self, method, path, body=None, cookie="", **kw):
        status, _, data = self.s.call(method, "/d/_/api/" + path, body, cookie=self.cookie if cookie == "" else cookie, **kw)
        return status, json.loads(data) if data.startswith((b"{", b"[")) else None

    def publish(self, slug, replace=False, **kw):
        status, made = self.api("POST", "drafts", draft(**kw))
        self.assertEqual(status, 200, made)
        return self.api("POST", "publish", {"draft": made["id"], "slug": slug, "replace": replace})

    def test_studio_page_and_redirects(self):
        status, headers, data = self.s.call("GET", "/d/")
        self.assertEqual((status, headers["x-frame-options"]), (200, "DENY"))
        self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])
        self.assertIn(b"_/studio.js", data)
        self.assertEqual(self.s.call("GET", "/d")[1]["location"], "/d/")
        worker = self.s.call("GET", "/d/_/worker.js")[1]["content-security-policy"]
        self.assertIn("connect-src https://cdn.jsdelivr.net;", worker)
        self.assertNotIn("'self'", worker)
        for name in ("studio.js", "studio.css", "design_runner.py", "examples/iqibla.py"):
            self.assertEqual(self.s.call("GET", "/d/_/" + name)[0], 200, name)

    def test_anonymous_is_refused_everywhere_that_matters(self):
        for method, path, body in (("GET", "designs", None), ("POST", "drafts", draft()),
                                   ("POST", "publish", {"draft": "0" * 32, "slug": "x", "replace": True}),
                                   ("DELETE", "designs/x", None), ("GET", "designs/x/script", None),
                                   ("POST", "password", {"current": "a", "next": "b" * 12})):
            self.assertEqual(self.api(method, path, body, cookie=None)[0], 401, path)
        self.assertEqual(self.api("GET", "designs", cookie="__Host-qrstudio=forged")[0], 401)

    def test_login_cookie_and_wrong_password(self):
        status, _, raw = self.s.login(visitor="203.0.113.2")
        self.assertEqual(status, 200)
        for flag in ("httponly", "secure", "samesite=strict", "path=/"):
            self.assertIn(flag, raw.lower())
        self.assertEqual(self.s.login("wrong-password", "203.0.113.2")[0], 401)
        stored = pathlib.Path(self.s.data, "auth.json").read_text()
        self.assertNotIn(harness.PASSWORD, stored)
        self.assertIn("pbkdf2-sha256$600000$", stored)

    def test_brute_force_is_throttled_per_visitor(self):
        codes = [self.s.login("guess-%d" % i, "198.51.100.9")[0] for i in range(10)]
        self.assertEqual(codes, [401] * 8 + [429] * 2)
        self.assertEqual(self.s.login(visitor="198.51.100.9")[0], 429, "a locked visitor stays locked")
        self.assertEqual(self.s.login(visitor="198.51.100.10")[0], 200)

    def test_one_ipv6_network_is_one_visitor(self):
        codes = [self.s.login("guess", "2001:db8:1:2::%x" % i)[0] for i in range(1, 10)]
        self.assertEqual(codes, [401] * 8 + [429])
        self.assertEqual(self.s.login(visitor="2001:db8:1:3::1")[0], 200, "the next network is someone else")

    def test_login_body_is_small(self):
        self.assertEqual(self.api("POST", "login", {"user": "a", "password": "x" * 9000}, cookie=None)[0], 413)

    def test_cross_site_writes_are_refused(self):
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"X-Studio": "0"}):
            self.assertEqual(self.api("POST", "drafts", draft(), headers=headers)[0], 403, headers)
        same = {"Origin": "http://127.0.0.1:%d" % self.s.port}
        self.assertEqual(self.api("POST", "drafts", draft(), headers=same)[0], 200)

    def test_http_visitors_go_to_https(self):
        status, headers, _ = self.s.call("GET", "/d/menu/?s=qr", headers={"X-Forwarded-Proto": "http"})
        self.assertEqual(status, 301)
        self.assertEqual(headers["location"], "https://127.0.0.1:%d/d/menu/?s=qr" % self.s.port)
        self.assertEqual(self.s.call("POST", "/d/_/api/login", {}, {"X-Forwarded-Proto": "http"})[0], 403)

    def test_bad_uploads(self):
        for name, body in {
            "no index": draft(files={"a.html": "x"}),
            "web.config": draft(files={"index.html": "x", "web.config": "x"}),
            "python published": draft(files={"index.html": "x", "a.py": "x"}),
            "up": draft(files={"index.html": "x", "../a.html": "x"}),
            "absolute": draft(files={"index.html": "x", "/a.html": "x"}),
            "backslash": draft(files={"index.html": "x", "a\\..\\b.html": "x"}),
            "stream": draft(files={"index.html": "x", "a.html::$DATA.html": "x"}),
            "device": draft(files={"index.html": "x", "con.html": "x"}),
            "hidden by iis": draft(files={"index.html": "x", "bin/a.js": "x"}),
            "file and folder": draft(files={"index.html": "x", "a.txt": "x", "A.txt/b.txt": "x"}),
            "script path": draft(script={"name": "../a.py", "data": ""}),
            "not python": draft(script={"name": "a.exe", "data": ""}),
            "bad base64": draft(script={"name": "a.py", "data": "***"}),
        }.items():
            with self.subTest(name):
                self.assertEqual(self.api("POST", "drafts", body)[0], 400)
        self.assertEqual(self.api("POST", "drafts", draft("x" * (11 * 1024 * 1024)))[0], 413)
        self.assertEqual(self.api("POST", "drafts", b"{not json", headers={"Content-Type": "application/json"})[0], 400)

    def test_preview_publish_replace_delete(self):
        status, made = self.api("POST", "drafts", draft(files={"index.html": "v1", "a.svg": "<svg/>", "m.pdf": "%PDF"}))
        status, headers, data = self.s.call("GET", "/d/" + made["preview"])
        self.assertEqual((status, data, headers["x-frame-options"]), (200, b"v1", "SAMEORIGIN"))
        self.assertIn("sandbox allow-scripts", headers["content-security-policy"])
        self.assertNotIn("allow-same-origin", headers["content-security-policy"])
        self.assertIn("frame-ancestors 'self'", headers["content-security-policy"])
        self.assertEqual(self.s.call("GET", "/d/flow/")[0], 404, "a draft is not published")

        for bad in ("Flow", "_", "a/b", "-a", "a" * 41, "con", "bin", ""):
            self.assertEqual(self.api("POST", "publish", {"draft": made["id"], "slug": bad})[0], 400, bad)
        self.assertEqual(self.api("POST", "publish", {"draft": "../../x", "slug": "flow"})[0], 404)
        self.assertEqual(self.api("POST", "publish", {"draft": made["id"], "slug": "flow"})[0], 200)

        status, headers, data = self.s.call("GET", "/d/flow/?s=qr")
        self.assertEqual((status, data), (200, b"v1"))
        self.assertIn("sandbox", headers["content-security-policy"])
        self.assertEqual((headers["access-control-allow-origin"], headers["x-content-type-options"]), ("*", "nosniff"))
        self.assertEqual(headers["cache-control"], "no-cache")
        again = self.s.call("GET", "/d/flow/", headers={"If-Modified-Since": headers["last-modified"]})
        self.assertEqual((again[0], again[2]), (304, b""), "revalidation is cheap")
        self.assertEqual(self.s.call("GET", "/d/flow?s=qr")[1]["location"], "/d/flow/?s=qr")
        self.assertIn("sandbox", self.s.call("GET", "/d/flow/a.svg")[1]["content-security-policy"])
        self.assertNotIn("sandbox", self.s.call("GET", "/d/flow/m.pdf")[1]["content-security-policy"])
        self.assertEqual(self.s.call("HEAD", "/d/flow/")[0], 200)

        self.assertEqual(self.publish("flow", html="v2")[0], 409)
        self.assertEqual(self.s.call("GET", "/d/flow/")[2], b"v1")
        self.assertEqual(self.publish("flow", replace=True, html="v2")[1]["replaced"], True)
        self.assertEqual(self.s.call("GET", "/d/flow/")[2], b"v2")
        versions = json.loads(pathlib.Path(self.s.data, "designs", "flow", "design.json").read_text())["versions"]
        self.assertEqual(len(versions), 2, "the previous version is kept")
        self.assertIn("flow", [d["slug"] for d in self.api("GET", "designs")[1]])
        status, headers, data = self.s.call("GET", "/d/_/api/designs/flow/script", cookie=self.cookie)
        self.assertEqual((status, data), (200, b"def build(): pass"))
        self.assertIn("filename=flow.py", headers["content-disposition"])

        self.assertEqual(self.api("DELETE", "designs/flow")[0], 200)
        self.assertEqual(self.s.call("GET", "/d/flow/")[0], 404)
        self.assertEqual(self.api("DELETE", "designs/flow")[0], 404)

    def test_publish_from_the_server_shell(self):
        example = harness.SERVICE / "wwwroot" / "examples" / "iqibla.py"
        _, request = publish_design.build_request(example, [])
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder, "request.json")
            file.write_text(json.dumps(request))
            first = self.s.command("publish", str(file), "from-shell")
            self.assertEqual(first.returncode, 0, first.stderr)
            again = self.s.command("publish", str(file), "from-shell")
            self.assertEqual((again.returncode, "--replace" in again.stderr), (3, True))
            self.assertEqual(self.s.command("publish", str(file), "from-shell", "--replace").returncode, 0)
            self.assertEqual(self.s.command("publish", str(file), "Bad Slug").returncode, 1)
        status, _, data = self.s.call("GET", "/d/from-shell/")
        self.assertEqual(status, 200)
        self.assertIn(b"https://wa.me/201016151502", data)
        self.assertIn("server-shell publish from-shell", pathlib.Path(self.s.data, "studio.log").read_text())

    def test_publish_over_ssh_sends_one_command_and_cleans_up(self):
        uploaded, scripts = [], []
        amr = mock.MagicMock()
        amr.redact = lambda text: text
        sftp = amr.ssh.return_value.open_sftp.return_value
        sftp.open.return_value.__enter__.return_value.write.side_effect = uploaded.append
        amr.powershell.side_effect = lambda client, script: (scripts.append(script) or (3, "taken: add --replace\n", ""))
        with mock.patch.dict(sys.modules, {"amr": amr}), mock.patch.object(sys, "path", list(sys.path)), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(publish_design.send({"title": "t"}, "shop", False), 3)
            publish_design.send({"title": "t"}, "shop", True)
        self.assertEqual(json.loads(uploaded[0]), {"title": "t"})
        self.assertEqual(printed.getvalue().splitlines()[0], "taken: add --replace")
        self.assertIn("publish $f 'shop' 2>&1 |", scripts[0])
        self.assertIn("publish $f 'shop' --replace 2>&1 |", scripts[1])
        self.assertIn('ForEach-Object { "$_" }', scripts[0])
        self.assertIn("finally { Remove-Item $f -Force }", scripts[0])
        self.assertEqual(amr.ssh.return_value.close.call_count, 2)

    def test_a_replaced_design_is_never_reported_unchanged(self):
        older = self.api("POST", "drafts", draft("older"))[1]["id"]
        time.sleep(1.1)   # HTTP dates have one-second steps
        self.assertEqual(self.publish("swap", html="newer")[0], 200)
        seen = self.s.call("GET", "/d/swap/")[1]["last-modified"]
        time.sleep(1.1)
        self.assertEqual(self.api("POST", "publish", {"draft": older, "slug": "swap", "replace": True})[0], 200)
        status, _, data = self.s.call("GET", "/d/swap/", headers={"If-Modified-Since": seen})
        self.assertEqual((status, data), (200, b"older"), "the browser must get the new content, not a 304")

    def test_commands_find_the_data_folder_from_anywhere(self):
        with tempfile.TemporaryDirectory() as folder:
            app = pathlib.Path(folder, "app")
            shutil.copytree(harness.SERVICE / "bin" / "Debug" / "net10.0", app)
            env = {k: v for k, v in self.s.env.items() if k != "DataDir"}
            out = subprocess.run([harness.DOTNET, str(app / "Designs.dll"), "set-password", "admin"], cwd="/",
                                 env=env, input="a-password-for-this-test\n", text=True, capture_output=True)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertTrue(pathlib.Path(folder, "data", "auth.json").is_file(), out.stdout)

    def test_no_way_out_of_the_design_folder(self):
        self.assertEqual(self.publish("jail")[0], 200)
        for path in ("/d/jail/../../auth.json", "/d/jail/%2e%2e/%2e%2e/auth.json", "/d/jail/..%2f..%2fauth.json",
                     "/d/jail/..%5c..%5cauth.json", "/d/jail/design.json", "/d/jail/../source/menu.py",
                     "/d/_/preview/../../auth.json", "/d/_/../appsettings.json", "/d/_/..%2fappsettings.json",
                     "/d/auth.json", "/d/jail/index.html::$DATA", "/d/_/preview/" + "0" * 32 + "/index.html"):
            status, _, data = self.s.call("GET", path)
            self.assertIn(status, (400, 404), path)
            self.assertIsNone(re.search(rb"pbkdf2|DataDir|def build", data), path)

    def test_zz_password_change_ends_other_sessions(self):
        other = self.s.login(visitor="203.0.113.50")[1]
        self.assertEqual(self.api("POST", "password", {"current": "no", "next": "n" * 12})[0], 400)
        self.assertEqual(self.api("POST", "password", {"current": harness.PASSWORD, "next": "short"})[0], 400)
        status, headers, _ = self.s.call("POST", "/d/_/api/password",
                                         {"current": harness.PASSWORD, "next": "a-new-long-password"}, cookie=self.cookie)
        self.assertEqual(status, 200)
        fresh = headers["set-cookie"].split(";")[0]
        self.assertEqual(self.api("GET", "designs", cookie=other)[0], 401)
        self.assertEqual(self.api("GET", "designs", cookie=self.cookie)[0], 401)
        self.assertEqual(self.api("GET", "designs", cookie=fresh)[0], 200)
        self.assertEqual(self.s.login(visitor="203.0.113.51")[0], 401)
        self.assertEqual(self.s.login("a-new-long-password", "203.0.113.51")[0], 200)


if __name__ == "__main__":
    unittest.main()
