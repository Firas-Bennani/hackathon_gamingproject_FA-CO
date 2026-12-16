"""Tiny headless Chrome driver (Chrome DevTools Protocol over websockets; no Selenium / Playwright needed).

    with Chrome() as ch:
        ch.size(1440, 900)
        ch.goto("http://127.0.0.1:8000/dashboard/index.html?lang=ar#/supply")
        ch.wait("document.body.dataset.rendered === 'supply'")
        ch.shot("out.png")

Used by scripts/screenshot_collab.py and backend/tests/test_collab_ui.py (skipped when Chrome is missing).
"""
from __future__ import annotations

import base64
import itertools
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory

CANDIDATES = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def find_chrome() -> str | None:
    for c in CANDIDATES:
        if c and Path(c).exists():
            return c
    return shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium")


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Chrome:
    def __init__(self, path: str | None = None):
        self.path = path or find_chrome()
        if not self.path:
            raise RuntimeError("Chrome / Edge not found (set CHROME_PATH)")
        self.ids = itertools.count(1)

    def __enter__(self) -> "Chrome":
        from websockets.sync.client import connect

        self.port = free_port()
        self.profile = tempfile.mkdtemp(prefix="remedina_chrome_")
        self.proc = subprocess.Popen([self.path, "--headless=new", f"--remote-debugging-port={self.port}",
                                      f"--user-data-dir={self.profile}", "--no-first-run", "--disable-gpu",
                                      "--hide-scrollbars", "--force-device-scale-factor=1", "--lang=fr",
                                      "--window-size=1440,900", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        ws_url = None
        while time.time() < deadline and not ws_url:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=1) as r:
                    pages = [t for t in json.loads(r.read()) if t.get("type") == "page"]
                    ws_url = pages[0]["webSocketDebuggerUrl"] if pages else None
            except OSError:
                time.sleep(0.2)
        if not ws_url:
            self.__exit__(None, None, None)
            raise RuntimeError("Chrome did not start")
        self.ws = connect(ws_url, max_size=64 * 1024 * 1024, open_timeout=10)
        self.call("Page.enable")
        self.call("Runtime.enable")
        return self

    def __exit__(self, *exc) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)

    def call(self, method: str, **params):
        i = next(self.ids)
        self.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv(timeout=60))
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def size(self, w: int, h: int, mobile: bool = False) -> None:
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)

    def goto(self, url: str) -> None:
        self.call("Page.navigate", url=url)

    def js(self, expr: str, await_promise: bool = True):
        r = self.call("Runtime.evaluate", expression=expr, awaitPromise=await_promise, returnByValue=True)
        if r.get("exceptionDetails"):
            raise RuntimeError(f"JS error in {expr[:80]!r}: {r['exceptionDetails'].get('exception', {}).get('description')}")
        return r.get("result", {}).get("value")

    def wait(self, cond: str, timeout: float = 15.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.js(f"!!({cond})", await_promise=False):
                    return
            except RuntimeError:
                pass
            time.sleep(0.15)
        raise TimeoutError(cond)

    def shot(self, path: str | Path, full: bool = True) -> None:
        if full:  # grow the viewport to the page height (works the same in LTR and RTL), then restore it
            w, h = self.js("[window.innerWidth, window.innerHeight]", await_promise=False)
            full_h = self.js("Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)",
                             await_promise=False)
            self.size(w, max(h, full_h))
            time.sleep(0.3)
            r = self.call("Page.captureScreenshot", format="png")
            self.size(w, h)
        else:
            r = self.call("Page.captureScreenshot", format="png")
        Path(path).write_bytes(base64.b64decode(r["data"]))
