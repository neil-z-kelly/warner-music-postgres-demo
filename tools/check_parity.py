import os
import sys
from decimal import Decimal

import oracledb
import psycopg

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db_oracle import OracleRepo
from app.db_postgres import PostgresRepo


PERIODS = ["2026-04", "2026-05", "2026-06"]
EXPECTED = {
    "2026-04": (12, Decimal("697168"), Decimal("592593")),
    "2026-05": (12, Decimal("694309"), Decimal("590163")),
    "2026-06": (12, Decimal("688181"), Decimal("584953")),
}
TABLES = [
    "artists",
    "works",
    "recordings",
    "rights_splits",
    "platforms",
    "streaming_usage",
    "royalty_statements",
    "statement_lines",
    "payments",
]


def oracle_connect():
    return oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )


def oracle_decimal_connect():
    con = oracle_connect()

    def output_type_handler(cursor, metadata):
        if metadata.type_code is oracledb.DB_TYPE_NUMBER:
            return cursor.var(Decimal, arraysize=cursor.arraysize)
        return None

    con.outputtypehandler = output_type_handler
    return con


def postgres_connect():
    return psycopg.connect(
        host=os.environ.get("PG_HOST", "localhost"),
        port=int(os.environ.get("PG_PORT", "5432")),
        dbname=os.environ.get("PG_DB", "royalties"),
        user=os.environ.get("PG_USER", "royalties"),
        password=os.environ.get("PG_PASSWORD", "royalties"),
    )


def db_counts(connect):
    with connect() as con, con.cursor() as cur:
        counts = {}
        for table in TABLES:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            counts[table] = int(cur.fetchone()[0])
        return counts


def db_period_totals(connect, period, placeholder):
    with connect() as con, con.cursor() as cur:
        cur.execute(
            f"""
            SELECT COUNT(*), SUM(gross_amount), SUM(net_amount)
            FROM royalty_statements
            WHERE usage_period = {placeholder}
            """,
            (period,),
        )
        return cur.fetchone()


def statement_ids(connect):
    with connect() as con, con.cursor() as cur:
        cur.execute("SELECT statement_id FROM royalty_statements ORDER BY statement_id")
        return [int(row[0]) for row in cur.fetchall()]


def assert_equal(label, expected, actual):
    if expected != actual:
        raise AssertionError(f"{label} mismatch:\nOracle: {expected!r}\nPostgres: {actual!r}")


def compare_repos():
    oracle_repo = OracleRepo()
    postgres_repo = PostgresRepo()
    for period in PERIODS:
        oracle_rows = oracle_repo.statements(period)
        postgres_rows = postgres_repo.statements(period)
        assert_equal(f"statements({period})", oracle_rows, postgres_rows)
        print(f"statements({period}): 12 rows match")

    ids = statement_ids(oracle_connect)
    if ids != statement_ids(postgres_connect):
        raise AssertionError("statement ID lists differ")
    for statement_id in ids:
        oracle_head, oracle_lines = oracle_repo.statement(statement_id)
        postgres_head, postgres_lines = postgres_repo.statement(statement_id)
        assert_equal(f"statement({statement_id}) head", oracle_head, postgres_head)
        assert_equal(f"statement({statement_id}) lines", oracle_lines, postgres_lines)
    print(f"statement detail: {len(ids)} heads and line sets match")


def compare_write_path():
    artist_id, period = 1, "2026-06"
    oracle_id = OracleRepo().regenerate(artist_id, period)
    postgres_id = PostgresRepo().regenerate(artist_id, period)
    assert_equal("regenerate statement ID", oracle_id, postgres_id)
    oracle_head, oracle_lines = OracleRepo().statement(oracle_id)
    postgres_head, postgres_lines = PostgresRepo().statement(postgres_id)
    oracle_head.pop("generated_at", None)
    postgres_head.pop("generated_at", None)
    assert_equal("write-path statement head excluding generated_at", oracle_head, postgres_head)
    assert_equal("write-path statement lines", oracle_lines, postgres_lines)
    print(
        "write path: artist 1 / 2026-06 matches; generated_at excluded because "
        "regeneration time legitimately differs"
    )


def main():
    oracle_counts = db_counts(oracle_connect)
    postgres_counts = db_counts(postgres_connect)
    assert_equal("row counts", oracle_counts, postgres_counts)
    print("row counts:", oracle_counts)

    for period in PERIODS:
        oracle_totals = db_period_totals(oracle_decimal_connect, period, ":1")
        postgres_totals = db_period_totals(postgres_connect, period, "%s")
        assert_equal(f"database totals {period}", oracle_totals, postgres_totals)
        count, gross, net = oracle_totals
        expected_count, expected_gross, expected_net = EXPECTED[period]
        if (count, gross.quantize(Decimal("1")), net.quantize(Decimal("1"))) != (
            expected_count,
            expected_gross,
            expected_net,
        ):
            raise AssertionError(
                f"acceptance totals {period} mismatch: {(count, gross, net)!r}"
            )
        print(
            f"database totals {period}: "
            f"Oracle count={count}, gross={gross}, net={net}; "
            f"PostgreSQL count={postgres_totals[0]}, gross={postgres_totals[1]}, "
            f"net={postgres_totals[2]}; "
            f"rounded acceptance values={count}/{gross.quantize(Decimal('1'))}/"
            f"{net.quantize(Decimal('1'))}"
        )

    compare_repos()
    compare_write_path()
    print("PARITY PASS")


if __name__ == "__main__":
    main()
