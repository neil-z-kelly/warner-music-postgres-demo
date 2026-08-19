#!/usr/bin/env python3
"""Rendered-page parity check between the two backends.

Fetches the same pages from the Oracle-backed app and the PostgreSQL-backed
app and diffs the HTML, ignoring only the data-source badge in the header.

Start both apps first:
    (cd app && DB_BACKEND=oracle   PORT=8080 ../.venv/bin/python app.py)
    (cd app && DB_BACKEND=postgres PORT=8081 ../.venv/bin/python app.py)

Exit code 0 means every page matched.
"""

import difflib
import os
import re
import sys
import urllib.request

ORACLE_BASE = os.environ.get("ORACLE_BASE", "http://localhost:8080")
POSTGRES_BASE = os.environ.get("POSTGRES_BASE", "http://localhost:8081")

BADGE_RE = re.compile(r'<div class="source .*?</div>', re.DOTALL)

PATHS = [
    "/period/2026-06",
    "/period/2026-05",
    "/period/2026-04",
] + [f"/statement/{i}" for i in range(1, 37)]


def fetch(base, path):
    with urllib.request.urlopen(base + path, timeout=30) as resp:
        return resp.read().decode("utf-8")


def normalize(html):
    return BADGE_RE.sub('<div class="source BACKEND-BADGE</div>', html)


def main():
    failures = []
    for path in PATHS:
        oracle = normalize(fetch(ORACLE_BASE, path))
        postgres = normalize(fetch(POSTGRES_BASE, path))
        if oracle == postgres:
            print(f"  ok    {path}")
            continue
        failures.append(path)
        print(f"  FAIL  {path}")
        diff = difflib.unified_diff(
            oracle.splitlines(), postgres.splitlines(),
            fromfile="oracle", tofile="postgres", lineterm="", n=1,
        )
        for line in list(diff)[:40]:
            print("        " + line)

    print()
    if failures:
        print(f"{len(failures)} of {len(PATHS)} pages differ: {', '.join(failures)}")
        return 1
    print(f"all {len(PATHS)} pages identical apart from the backend badge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
