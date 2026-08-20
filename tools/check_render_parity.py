#!/usr/bin/env python3
"""Rendered-page parity check between the Oracle and PostgreSQL backends.

Starts the Flask app twice -- once per backend -- fetches the same pages from
both and diffs the HTML. The only tolerated difference is the data-source badge
in the header, which is expected to name the active backend.

    .venv/bin/python tools/check_render_parity.py

Exits non-zero if any page differs by anything other than the badge.
"""

import difflib
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

APP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")

PATHS = [
    "/period/2026-06",
    "/period/2026-05",
    "/period/2026-04",
    "/statement/28",
    "/statement/1",
]

BACKENDS = {"oracle": 18080, "postgres": 18081}

# The header badge is the one intentional difference.
BADGE_RE = re.compile(
    r'<div class="source (?:oracle|postgres)">.*?</div>', re.DOTALL
)


def start_app(backend, port):
    env = dict(os.environ, DB_BACKEND=backend, PORT=str(port))
    return subprocess.Popen(
        [sys.executable, "app.py"],
        cwd=APP_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def wait_ready(port, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/period/2026-06", timeout=5).read()
            return True
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(1)
    return False


def fetch(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as resp:
        return resp.read().decode()


def strip_badge(html):
    return BADGE_RE.sub('<div class="source BACKEND">BADGE</div>', html)


def badge_text(html):
    match = BADGE_RE.search(html)
    return " ".join(match.group(0).split()) if match else "<no badge>"


def main():
    procs = {}
    failures = []
    try:
        for backend, port in BACKENDS.items():
            procs[backend] = start_app(backend, port)
        for backend, port in BACKENDS.items():
            if not wait_ready(port):
                print(f"FAIL  {backend} app did not come up on port {port}")
                return 1

        for backend, port in BACKENDS.items():
            print(f"{backend:9s} badge: {badge_text(fetch(port, PATHS[0]))}")
        print()

        for path in PATHS:
            oracle_html = fetch(BACKENDS["oracle"], path)
            postgres_html = fetch(BACKENDS["postgres"], path)
            if strip_badge(oracle_html) == strip_badge(postgres_html):
                print(f"PASS  {path}  ({len(oracle_html)} bytes, identical apart from badge)")
                continue
            failures.append(path)
            print(f"FAIL  {path}")
            diff = difflib.unified_diff(
                strip_badge(oracle_html).splitlines(),
                strip_badge(postgres_html).splitlines(),
                "oracle",
                "postgres",
                lineterm="",
                n=1,
            )
            for line in list(diff)[:60]:
                print(f"        {line}")
    finally:
        for proc in procs.values():
            proc.terminate()
        for proc in procs.values():
            proc.wait(timeout=10)

    if failures:
        print(f"\n{len(failures)} page(s) differ: {', '.join(failures)}")
        return 1
    print("\nall rendered pages identical apart from the data-source badge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
