"""Runs a design script and returns the page it builds.

One file for all three places a script runs (the studio in the browser, services/designs/check_design.py and the
tests), so a script behaves the same everywhere. Contract: contracts/design-script.md.
"""
import base64
import contextlib
import io
import json
import os
import re
import runpy
import sys
import traceback

MAX_FILES = 50
MAX_BYTES = 10 * 1024 * 1024
# Uploaded next to the script and published next to the page. Other uploads (csv, txt, json...) are
# only readable by the script.
ASSET_TYPES = {"png", "jpg", "jpeg", "webp", "gif", "svg", "ico", "css", "js", "woff", "woff2", "ttf",
               "pdf", "mp4", "webm", "mp3", "vcf"}
OUTPUT_TYPES = ASSET_TYPES | {"html", "json", "txt"}
_SEGMENT = re.compile(r"[\w][\w .()@,=-]{0,80}")
_RESERVED = {"con", "prn", "aux", "nul"} | {p + str(i) for p in ("com", "lpt") for i in range(10)}


# IIS refuses to serve these path segments.
_HIDDEN = {"bin", "app_code", "app_data", "app_browsers", "app_globalresources", "app_localresources",
           "app_webreferences"}


class DesignError(Exception):
    def __init__(self, message, line=None):
        super().__init__(message)
        self.line = line


def extension(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def check_name(name):
    parts = name.split("/")
    good = 0 < len(parts) <= 3 and all(
        _SEGMENT.fullmatch(p) and not p.endswith((".", " ")) and p.split(".")[0].lower() not in _RESERVED and p.lower() not in _HIDDEN
        for p in parts)
    if not good:
        raise DesignError("اسم ملف غير مسموح: %r" % name)


def _walk(root):
    found = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
        for name in names:
            path = os.path.join(folder, name)
            if not name.startswith(".") and os.path.isfile(path) and not os.path.islink(path):
                found[os.path.relpath(path, root).replace(os.sep, "/")] = path
    return found


def _read(path):
    with open(path, "rb") as handle:
        return handle.read()


def _as_bytes(name, value):
    if isinstance(value, str):
        return value.encode("utf-8")
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    raise DesignError("محتوى %r لازم يكون str أو bytes" % name)


def _script_line(error, script):
    if isinstance(error, SyntaxError) and error.filename == script:
        return error.lineno
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == script]
    return lines[-1] if lines else None


def run(workdir, script_name):
    """Run workdir/script_name. Returns {"files": {name: bytes}, "title", "slug", "log"}."""
    workdir = os.path.abspath(workdir)
    script = os.path.join(workdir, script_name)
    inputs = {name: _read(path) for name, path in _walk(workdir).items()}
    log = io.StringIO()
    previous_dir, previous_path = os.getcwd(), list(sys.path)
    os.chdir(workdir)
    sys.path.insert(0, workdir)
    returned, namespace = None, {}
    try:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                namespace = runpy.run_path(script, run_name="__main__")
                if callable(namespace.get("build")):
                    returned = namespace["build"]()
            except SystemExit as stop:
                if stop.code not in (None, 0):
                    raise DesignError("السكربت وقف بكود %r" % stop.code) from None
    except DesignError:
        raise
    except BaseException as error:
        raise DesignError("%s: %s" % (type(error).__name__, getattr(error, "msg", None) or error),
                          _script_line(error, script)) from None
    finally:
        os.chdir(previous_dir)
        sys.path[:] = previous_path

    files = {n: data for n, data in inputs.items() if extension(n) in ASSET_TYPES}
    # Whatever the script wrote (new or changed) is part of the page.
    for name, path in _walk(workdir).items():
        data = _read(path)
        if inputs.get(name) != data and extension(name) in OUTPUT_TYPES:
            files[name] = data
    if isinstance(returned, dict):
        for name, value in returned.items():
            name = str(name)
            if extension(name) not in OUTPUT_TYPES:
                raise DesignError("نوع الملف %r مش مسموح في الصفحة" % name)
            files[name] = _as_bytes(name, value)
    elif returned is not None:
        files["index.html"] = _as_bytes("index.html", returned)

    if not files.get("index.html", b"").strip():
        raise DesignError("السكربت ما طلّعش صفحة: اعمل دالة build() ترجّع الـ HTML، أو اكتب ملف index.html")
    if len(files) > MAX_FILES or sum(map(len, files.values())) > MAX_BYTES:
        raise DesignError("الصفحة كبيرة: الحد %d ملف و %d ميجا" % (MAX_FILES, MAX_BYTES // 1048576))
    for name in files:
        check_name(name)
    if len({n.lower() for n in files}) != len(files):
        raise DesignError("فيه ملفين بنفس الاسم مع اختلاف الحروف الكبيرة بس")
    lowered = [n.lower() for n in files]
    if any(other.startswith(name + "/") for name in lowered for other in lowered):
        raise DesignError("فيه ملف ومجلد بنفس الاسم")

    html = files["index.html"].decode("utf-8", "replace")
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    slug = namespace.get("SLUG")
    return {"files": files, "title": " ".join(title.group(1).split())[:120] if title else "",
            "slug": slug if isinstance(slug, str) else "", "log": log.getvalue()[-4000:]}


def run_to_json(workdir, script_name):
    """The browser worker's entry point: everything as one JSON string."""
    try:
        result = run(workdir, script_name)
    except DesignError as error:
        return json.dumps({"error": str(error), "line": error.line})
    result["files"] = {n: base64.b64encode(d).decode("ascii") for n, d in result["files"].items()}
    return json.dumps(result)
