"""Sanity check: every page the app renders must be byte-identical on both backends.

check_parity.py compares what the databases store; this compares what the business
actually sees, which is where driver-level numeric differences show up.
"""

import difflib
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

from app import app, get_repo  # noqa: E402

# The backend badge is the one thing that is meant to differ between the two.
BADGE = re.compile(r'<div class="source \w+">.*?</div>', re.DOTALL)


def render(backend, path):
    os.environ["DB_BACKEND"] = backend
    response = app.test_client().get(path)
    if response.status_code != 200:
        raise SystemExit(f"{backend} {path} returned {response.status_code}")
    return BADGE.sub("<!-- backend badge -->", response.get_data(as_text=True))


def paths():
    os.environ["DB_BACKEND"] = "oracle"
    repo = get_repo()
    yield from (f"/period/{p}" for p in repo.periods())
    for period in repo.periods():
        for statement in repo.statements(period):
            yield f"/statement/{statement['statement_id']}"


def main():
    failures = 0
    checked = 0
    for path in paths():
        oracle, postgres = render("oracle", path), render("postgres", path)
        checked += 1
        if oracle == postgres:
            continue
        failures += 1
        print(f"FAIL {path}")
        diff = difflib.unified_diff(
            oracle.splitlines(), postgres.splitlines(), "oracle", "postgres", lineterm="", n=0
        )
        for line in list(diff)[:12]:
            print(f"     {line}")

    if not failures:
        print(f"OK   rendered pages identical on both backends ({checked} pages)")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
