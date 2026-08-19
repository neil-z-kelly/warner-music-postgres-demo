"""Compare the pages the finance team sees on both backends.

Fetches every period screen and every statement screen from an Oracle-backed
app and a PostgreSQL-backed app and diffs the HTML. The data-source badge in
the header is the only difference allowed.

    DB_BACKEND=oracle   PORT=8080 python app/app.py
    DB_BACKEND=postgres PORT=8081 python app/app.py
    python tools/check_render_parity.py [--oracle-url ...] [--postgres-url ...]
"""

import argparse
import difflib
import re
import sys
import urllib.request

BADGE_RE = re.compile(r'<div class="source [^"]*">.*?</div>', re.DOTALL)


def get(url):
    with urllib.request.urlopen(url) as response:
        return response.read().decode()


def strip_badge(html):
    return BADGE_RE.sub('<div class="source">BADGE</div>', html)


def statement_ids(html):
    return sorted({int(m) for m in re.findall(r'/statement/(\d+)', html)})


def periods(html):
    return sorted(set(re.findall(r'/period/(\d{4}-\d{2})', html)))


def compare(path, oracle_url, postgres_url, failures):
    oracle_html = strip_badge(get(oracle_url + path))
    postgres_html = strip_badge(get(postgres_url + path))
    if oracle_html == postgres_html:
        return True
    diff = list(
        difflib.unified_diff(
            oracle_html.splitlines(), postgres_html.splitlines(), "oracle", "postgres", n=1, lineterm=""
        )
    )
    failures.append(f"{path} differs:\n" + "\n".join(diff[:40]))
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle-url", default="http://localhost:8080")
    parser.add_argument("--postgres-url", default="http://localhost:8081")
    args = parser.parse_args()

    failures = []
    checked = 0
    index = get(args.oracle_url + "/")
    for period in periods(index):
        path = f"/period/{period}"
        compare(path, args.oracle_url, args.postgres_url, failures)
        checked += 1
        for statement_id in statement_ids(get(args.oracle_url + path)):
            compare(f"/statement/{statement_id}", args.oracle_url, args.postgres_url, failures)
            checked += 1

    badges = {
        name: BADGE_RE.search(get(url + "/")).group(0)
        for name, url in (("oracle", args.oracle_url), ("postgres", args.postgres_url))
    }
    for name, badge in badges.items():
        print(f"{name} badge: {' '.join(re.sub('<[^>]+>', ' ', badge).split())}")

    print(f"compared {checked} pages")
    if failures:
        print("\nRENDER PARITY FAILED")
        for failure in failures:
            print(failure)
        return 1
    print("render parity ok (backend badge aside)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
