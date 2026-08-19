#!/usr/bin/env python3
"""Diff the rendered pages served by both backends.

Renders every period page and every statement page through the real Flask app
and templates, once per backend, and diffs the HTML. Only the data-source badge
in the header is allowed to differ -- this is what catches float/Decimal
rounding drift that stored-value comparisons miss.

    .venv/bin/python tools/check_render_parity.py
"""
import difflib
import os
import re
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

from app import app as flask_app  # noqa: E402
from db_oracle import OracleRepo  # noqa: E402

BADGE_RE = re.compile(r'<div class="source (?:oracle|postgres)">.*?</div>', re.DOTALL)


def fetch(client, backend, path):
    os.environ["DB_BACKEND"] = backend
    resp = client.get(path)
    assert resp.status_code == 200, f"{backend} {path} -> {resp.status_code}"
    return resp.get_data(as_text=True)


def normalise(html):
    return BADGE_RE.sub('<div class="source BACKEND">BADGE</div>', html)


def main():
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()

    repo = OracleRepo()
    paths = []
    for period in repo.periods():
        paths.append(f"/period/{period}")
        paths.extend(f"/statement/{s['statement_id']}" for s in repo.statements(period))

    # The badge itself must differ, everything else must not.
    if 'class="source oracle"' not in fetch(client, "oracle", paths[0]):
        print("FAIL: oracle badge missing from the header")
        return 1
    if 'class="source postgres"' not in fetch(client, "postgres", paths[0]):
        print("FAIL: postgres badge missing from the header")
        return 1

    diffs = 0
    for path in paths:
        a = normalise(fetch(client, "oracle", path))
        b = normalise(fetch(client, "postgres", path))
        if a != b:
            diffs += 1
            if diffs <= 3:
                print(f"--- differs: {path}")
                for line in list(
                    difflib.unified_diff(
                        a.splitlines(), b.splitlines(), "oracle", "postgres", lineterm="", n=1
                    )
                )[:40]:
                    print(line)

    print(f"\ncompared {len(paths)} pages per backend")
    if diffs:
        print(f"FAIL: {diffs} pages differ beyond the backend badge")
        return 1
    print("PASS: rendered pages identical apart from the backend badge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
