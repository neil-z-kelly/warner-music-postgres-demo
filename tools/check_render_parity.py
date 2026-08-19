"""Compare the rendered HTML of every page across both backends.

Renders each page twice through the Flask test client -- once with
DB_BACKEND=oracle, once with DB_BACKEND=postgres -- and diffs the HTML after
normalising the data-source badge, which is the only intended difference.

Usage: python tools/check_render_parity.py
"""

import difflib
import os
import re
import sys

APP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
sys.path.insert(0, APP_DIR)

import app as flask_app  # noqa: E402

BADGE_RE = re.compile(
    r'<div class="source [^"]*">.*?</div>', re.DOTALL
)


def render(backend, path):
    os.environ["DB_BACKEND"] = backend
    with flask_app.app.test_client() as client:
        response = client.get(path, follow_redirects=True)
        assert response.status_code == 200, f"{backend} {path} -> {response.status_code}"
        return response.get_data(as_text=True)


def normalise(html):
    return BADGE_RE.sub('<div class="source">BACKEND BADGE</div>', html)


def badge(html):
    match = BADGE_RE.search(html)
    return " ".join(match.group(0).split()) if match else "none"


def main():
    sys.path.insert(0, APP_DIR)
    from db_oracle import OracleRepo

    ora = OracleRepo()
    paths = ["/"]
    for period in ora.periods():
        paths.append(f"/period/{period}")
        for row in ora.statements(period):
            paths.append(f"/statement/{row['statement_id']}")

    problems = []
    for path in paths:
        o_html, p_html = render("oracle", path), render("postgres", path)
        if normalise(o_html) != normalise(p_html):
            problems.append(path)
            print(f"MISMATCH {path}")
            diff = difflib.unified_diff(
                normalise(o_html).splitlines(),
                normalise(p_html).splitlines(),
                "oracle",
                "postgres",
                lineterm="",
                n=1,
            )
            for line in list(diff)[:40]:
                print(line)
        if badge(o_html) == badge(p_html):
            problems.append(f"{path} badge")
            print(f"MISMATCH {path}: backend badge is identical on both backends")

    print(f"\n{len(paths)} pages compared")
    print(f"oracle badge:   {badge(render('oracle', '/'))}")
    print(f"postgres badge: {badge(render('postgres', '/'))}")
    if problems:
        print(f"{len(problems)} difference(s)")
        return 1
    print("rendered pages identical apart from the backend badge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
