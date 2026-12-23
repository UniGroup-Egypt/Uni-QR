"""Starts the real service on a free port with a throwaway data folder. Needs the .NET 10 SDK."""
import base64
import http.client
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time

SERVICE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE))
USER, PASSWORD = "admin", "local-test-password-1"
DOTNET = os.environ.get("DOTNET") or shutil.which("dotnet")


def b64(data):
    return base64.b64encode(data.encode() if isinstance(data, str) else data).decode()


class Service:
    def __init__(self):
        out = subprocess.run([DOTNET, "build", str(SERVICE / "Designs.csproj"), "-v", "q"], capture_output=True, text=True)
        if out.returncode:
            raise RuntimeError(out.stdout)
        self.data = tempfile.mkdtemp(prefix="designs-data-")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.base = "http://127.0.0.1:%d/d/" % self.port
        env = dict(os.environ, DataDir=self.data, PathBase="/d", CompanyUrl="",
                   ASPNETCORE_URLS="http://127.0.0.1:%d" % self.port)
        self.env = env
        dll = str(SERVICE / "bin" / "Debug" / "net10.0" / "Designs.dll")
        self.command("set-password", USER, input=PASSWORD + "\n", check=True)
        self.process = subprocess.Popen([DOTNET, dll], cwd=SERVICE, env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                if self.call("GET", "/d/_/api/ping")[0] == 200:
                    return
            except OSError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError("the service did not start")

    def command(self, *args, **kw):
        """The administrator's commands: set-password and publish."""
        dll = str(SERVICE / "bin" / "Debug" / "net10.0" / "Designs.dll")
        return subprocess.run([DOTNET, dll, *args], cwd=SERVICE, env=self.env, text=True, capture_output=True, **kw)

    def stop(self):
        self.process.terminate()
        self.process.wait(10)
        shutil.rmtree(self.data, ignore_errors=True)

    def call(self, method, path, body=None, headers=None, cookie=None):
        """Raw request: the path is sent exactly as written, so traversal attempts arrive unchanged."""
        headers = dict(headers or {})
        if cookie:
            headers["Cookie"] = cookie
        if method not in ("GET", "HEAD"):
            headers.setdefault("X-Studio", "1")
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
            return response.status, {k.lower(): v for k, v in response.getheaders()}, data
        finally:
            connection.close()

    def login(self, password=PASSWORD, visitor="203.0.113.1"):
        status, headers, _ = self.call("POST", "/d/_/api/login", {"user": USER, "password": password},
                                       {"CF-Connecting-IP": visitor})
        return status, headers.get("set-cookie", "").split(";")[0], headers.get("set-cookie", "")
