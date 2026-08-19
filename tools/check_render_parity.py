#!/usr/bin/env python3
"""Rendered-page parity check between the two backends.

Fetches the same pages from the Oracle app (default :8080) and the PostgreSQL
app (default :8081) and diffs the HTML. The pages must be identical apart from
the data-source badge in the header, which is expected to differ.

Start both apps first:
    (cd app && DB_BACKEND=oracle   PORT=8080 ../.venv/bin/python app.py)
    (cd app && DB_BACKEND=postgres PORT=8081 ../.venv/bin/python app.py)
"""

import difflib
import os
import re
import sys
import urllib.request

ORACLE_BASE = os.environ.get("ORACLE_APP", "http://localhost:8080")
POSTGRES_BASE = os.environ.get("POSTGRES_APP", "http://localhost:8081")

PATHS = [
    "/period/2026-06",
    "/period/2026-05",
    "/period/2026-04",
    "/statement/28",
    "/statement/1",
]

BADGE_RE = re.compile(
    r'<div class="source (?:oracle|postgres)">.*?</div>', re.DOTALL
)


def fetch(base, path):
    with urllib.request.urlopen(base + path, timeout=30) as resp:
        return resp.read().decode()


def strip_badge(html):
    return BADGE_RE.sub('<div class="source BACKEND">BACKEND BADGE</div>', html)


def main():
    failures = []
    for path in PATHS:
        oracle = fetch(ORACLE_BASE, path)
        postgres = fetch(POSTGRES_BASE, path)
        if '<div class="source oracle">' not in oracle:
            failures.append(f"{path}: oracle badge missing")
        if '<div class="source postgres">' not in postgres:
            failures.append(f"{path}: postgres badge missing")

        o, p = strip_badge(oracle), strip_badge(postgres)
        if o == p:
            print(f"PASS  {path} identical apart from the backend badge")
        else:
            failures.append(path)
            print(f"FAIL  {path}")
            diff = difflib.unified_diff(
                o.splitlines(), p.splitlines(), "oracle", "postgres", lineterm="", n=1
            )
            for line in list(diff)[:40]:
                print("        " + line)

    if failures:
        print(f"\n{len(failures)} page(s) FAILED: {', '.join(failures)}")
        return 1
    print("\nall pages identical apart from the backend badge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
