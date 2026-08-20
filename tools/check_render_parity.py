#!/usr/bin/env python3
"""Rendered-page parity check: the Flask app on Oracle vs on PostgreSQL.

Starts the app twice (DB_BACKEND=oracle on 8080, DB_BACKEND=postgres on 8081),
fetches the same pages from both and diffs the HTML. The only accepted
difference is the data-source badge in the header.

Usage: .venv/bin/python tools/check_render_parity.py
Exit code 0 = parity, 1 = mismatch.
"""
import difflib
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "app")
PYTHON = os.path.join(ROOT, ".venv", "bin", "python")

PAGES = ["/period/2026-06", "/period/2026-05", "/period/2026-04", "/statement/28", "/statement/1"]

BADGE_RE = re.compile(
    r'<div class="source \w+">.*?</div>', re.S
)
# generated_at is a timestamp written when the statement was produced; it is
# per-row data, not presentation, and is compared by check_parity.py instead.


def start(backend, port):
    env = dict(os.environ, DB_BACKEND=backend, PORT=str(port))
    return subprocess.Popen(
        [PYTHON, "app.py"], cwd=APP_DIR, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def wait_for(port, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/period/2026-06", timeout=2).read()
            return True
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(0.5)
    return False


def get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as r:
        return r.read().decode()


def normalize(html):
    return BADGE_RE.sub("<div class=\"source BACKEND\">BADGE</div>", html)


def main():
    procs = [start("oracle", 8080), start("postgres", 8081)]
    try:
        for port in (8080, 8081):
            if not wait_for(port):
                print(f"app on port {port} did not come up")
                return 1

        failures = []
        for path in PAGES:
            ora, pg = get(8080, path), get(8081, path)
            if normalize(ora) == normalize(pg):
                print(f"PASS  {path}  ({len(ora)} bytes, identical apart from backend badge)")
                continue
            failures.append(path)
            print(f"FAIL  {path}")
            diff = difflib.unified_diff(
                normalize(ora).splitlines(), normalize(pg).splitlines(),
                "oracle", "postgres", lineterm="", n=1,
            )
            for line in list(diff)[:40]:
                print("        " + line)

        if failures:
            print(f"\n{len(failures)} page(s) FAILED")
            return 1
        print("\nall pages identical apart from the data-source badge")
        return 0
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait()


if __name__ == "__main__":
    sys.exit(main())
