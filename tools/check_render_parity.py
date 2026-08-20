#!/usr/bin/env python3
"""Rendered-page parity check between the Oracle and PostgreSQL backends.

Renders the same pages through the Flask app twice, once per backend, and diffs
the HTML. The only difference allowed is the data-source badge in the header.

    .venv/bin/python tools/check_render_parity.py

Exits non-zero on any other difference.
"""

import difflib
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))

PAGES = [
    "/period/2026-06",
    "/period/2026-05",
    "/period/2026-04",
    "/statement/28",
    "/statement/1",
]

BADGE_RE = re.compile(
    r'<div class="source \w+">.*?</div>', re.S
)


def render(backend):
    os.environ["DB_BACKEND"] = backend
    for module in ("app", "db_oracle", "db_postgres"):
        sys.modules.pop(module, None)
    import app as flask_app  # noqa: PLC0415  (re-imported per backend on purpose)

    client = flask_app.app.test_client()
    out = {}
    for page in PAGES:
        response = client.get(page)
        assert response.status_code == 200, f"{backend} {page} -> {response.status_code}"
        out[page] = response.get_data(as_text=True)
    return out


def strip_badge(html):
    return BADGE_RE.sub('<div class="source">BACKEND BADGE</div>', html)


def main():
    oracle = render("oracle")
    postgres = render("postgres")

    failures = []
    for page in PAGES:
        o, p = oracle[page], postgres[page]
        if o == p:
            failures.append(page)
            print(f"  FAIL {page}: pages are identical including the badge")
            continue
        if strip_badge(o) == strip_badge(p):
            print(f"  OK   {page}: identical apart from the backend badge")
            continue
        failures.append(page)
        print(f"  FAIL {page}:")
        diff = difflib.unified_diff(
            strip_badge(o).splitlines(), strip_badge(p).splitlines(),
            "oracle", "postgres", lineterm="", n=1,
        )
        for line in list(diff)[:60]:
            print("         " + line)

    if failures:
        print(f"\n{len(failures)} page(s) FAILED: {', '.join(failures)}")
        return 1
    print(f"\nall {len(PAGES)} pages match")
    return 0


if __name__ == "__main__":
    sys.exit(main())
