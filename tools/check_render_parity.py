import difflib
import os
import re
import sys
from urllib.request import urlopen

import oracledb


PERIODS = ["2026-04", "2026-05", "2026-06"]
BACKEND_BADGE = re.compile(
    r'<div class="source (?:oracle|postgres)">.*?</div>', re.DOTALL
)


def fetch(base_url, path):
    with urlopen(f"{base_url}{path}") as response:
        return response.read().decode("utf-8")


def without_badge(html):
    return BACKEND_BADGE.sub('<div class="source"></div>', html)


def compare_page(path, oracle_html, postgres_html):
    oracle_normalized = without_badge(oracle_html)
    postgres_normalized = without_badge(postgres_html)
    if oracle_normalized == postgres_normalized:
        return
    diff = "".join(
        difflib.unified_diff(
            oracle_normalized.splitlines(keepends=True),
            postgres_normalized.splitlines(keepends=True),
            fromfile=f"oracle{path}",
            tofile=f"postgres{path}",
        )
    )
    raise AssertionError(f"render mismatch for {path}:\n{diff}")


def statement_ids():
    oracledb.defaults.fetch_decimals = True
    with oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    ) as con, con.cursor() as cur:
        cur.execute(
            """
            SELECT usage_period, statement_id
            FROM royalty_statements
            WHERE usage_period IN ('2026-04', '2026-05', '2026-06')
            ORDER BY statement_id
            """
        )
        return [(period, int(statement_id)) for period, statement_id in cur.fetchall()]


def main():
    oracle_url = os.environ.get("ORACLE_APP_URL", "http://localhost:8080")
    postgres_url = os.environ.get("POSTGRES_APP_URL", "http://localhost:8081")
    paths = [f"/period/{period}" for period in PERIODS]
    paths.extend(f"/statement/{statement_id}" for _, statement_id in statement_ids())
    for path in paths:
        compare_page(path, fetch(oracle_url, path), fetch(postgres_url, path))
        print(f"match: {path}")
    print(f"RENDER PARITY PASS ({len(paths)} pages)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise
