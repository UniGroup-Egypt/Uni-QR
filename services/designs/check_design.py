#!/usr/bin/env python3
"""Run a design script on this machine exactly as the studio does, and save the page it builds.

Usage: python3 services/designs/check_design.py script.py [images and other files...] [-o folder]
"""
import argparse
import pathlib
import re
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "wwwroot"))
import design_runner  # noqa: E402


def warnings(files):
    """Things that run fine here and then surprise on the published page."""
    page = files["index.html"].decode("utf-8", "replace")
    found = []
    if 'name="viewport"' not in page:
        found.append("index.html has no viewport meta tag: it will look tiny on phones")
    if re.search(r"localStorage|sessionStorage|document\.cookie|indexedDB", page):
        found.append("published pages are sandboxed: storage and cookies throw an error there")
    if re.search(r"""(?:href|src)=["']/(?!/)""", page):
        found.append("a link starts with '/': the page lives under /d/<name>/, use relative paths")
    if "qr-logo.png" not in files:
        found.append("no qr-logo.png: the QR code will have no logo in the middle (that is fine)")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("script", type=pathlib.Path)
    parser.add_argument("companions", type=pathlib.Path, nargs="*")
    parser.add_argument("-o", "--out", type=pathlib.Path, help="folder to write the page to")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory() as work:
        for path in [args.script, *args.companions]:
            shutil.copy(path, pathlib.Path(work) / path.name)
        try:
            result = design_runner.run(work, args.script.name)
        except design_runner.DesignError as error:
            print("ERROR%s: %s" % (" line %d" % error.line if error.line else "", error))
            return 1

    if result["log"]:
        print(result["log"].rstrip())
    print("title: %s\nslug:  %s" % (result["title"] or "-", result["slug"] or "-"))
    for name, data in sorted(result["files"].items()):
        print("  %-30s %8d bytes" % (name, len(data)))
        if args.out:
            target = args.out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    for text in warnings(result["files"]):
        print("warning: " + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
