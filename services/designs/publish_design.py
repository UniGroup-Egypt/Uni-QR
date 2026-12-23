#!/usr/bin/env python3
"""Build a design script here and publish it on the server. No studio password needed: it goes over SSH.

Usage: python3 services/designs/publish_design.py script.py [images...] [--slug name] [--replace]
Needs the project's .amr/amr.py. The script runs on this machine, never on the server.
"""
import argparse
import base64
import json
import pathlib
import re
import secrets
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "wwwroot"))
import design_runner  # noqa: E402

ROOT = r"E:\Projects\qrhtml"
PUBLIC = "https://qr.amrtop.online/d/%s/"
SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")


def build_request(script, companions):
    """Run the script and return (result, the upload the server expects)."""
    with tempfile.TemporaryDirectory() as work:
        for path in [script, *companions]:
            shutil.copy(path, pathlib.Path(work) / path.name)
        result = design_runner.run(work, script.name)

    def upload(name, data):
        return {"name": name, "data": base64.b64encode(data).decode()}

    return result, {
        "script": upload(script.name, script.read_bytes()),
        "inputs": [upload(p.name, p.read_bytes()) for p in companions],
        "files": [upload(name, data) for name, data in result["files"].items()],
        "title": result["title"],
    }


def send(request, slug, replace):
    """Copy the upload to the server and let the service publish it. Returns the exit code."""
    toolkit = HERE.parent.parent / ".amr"
    sys.path.insert(0, str(toolkit))
    # amr.py keeps paramiko in its own venv. Only the path is added: the design script itself already ran in this
    # Python, with whatever packages (Pillow...) are installed here.
    sys.path.extend(str(p) for p in toolkit.glob("venv/lib/python%d.%d/site-packages" % sys.version_info[:2]))
    import amr

    name = "design-%s.json" % secrets.token_hex(8)
    client = amr.ssh()
    try:
        sftp = client.open_sftp()
        with sftp.open("/%s/%s" % (ROOT.replace("\\", "/"), name), "wb") as handle:
            handle.write(json.dumps(request).encode())
        sftp.close()
        code, out, err = amr.powershell(client, "\n".join([
            "$f = '%s\\%s'" % (ROOT, name),
            "try { Set-Location '%s\\designs-app'" % ROOT,
            "  & 'C:\\Program Files\\dotnet\\dotnet.exe' Designs.dll publish $f '%s'%s 2>&1 |"
            % (slug, " --replace" if replace else ""),
            # As plain text, or PowerShell buries the service's one-line refusal under its own error report.
            "    ForEach-Object { \"$_\" } }",
            "finally { Remove-Item $f -Force }"]))
    finally:
        client.close()
    print(amr.redact(out + err).strip())
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("script", type=pathlib.Path)
    parser.add_argument("companions", type=pathlib.Path, nargs="*")
    parser.add_argument("--slug", help="name in the link; defaults to SLUG in the script")
    parser.add_argument("--replace", action="store_true", help="overwrite a design that is already published")
    args = parser.parse_args(argv)
    try:
        result, request = build_request(args.script, args.companions)
    except design_runner.DesignError as error:
        print("ERROR%s: %s" % (" line %d" % error.line if error.line else "", error))
        return 1
    slug = args.slug or result["slug"]
    if not SLUG.fullmatch(slug or ""):
        print("ERROR: give --slug (small English letters, digits and '-', up to 40)")
        return 1
    code = send(request, slug, args.replace)
    if code == 0:
        print(PUBLIC % slug)
    return code


if __name__ == "__main__":
    sys.exit(main())
