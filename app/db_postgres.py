import os
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _connect():
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=%s port=%s dbname=%s user=%s password=%s"
            % (
                os.environ.get("POSTGRES_HOST", "localhost"),
                os.environ.get("POSTGRES_PORT", "5432"),
                os.environ.get("POSTGRES_DB", "royalties"),
                os.environ.get("POSTGRES_USER", "royalties"),
                os.environ.get("POSTGRES_PASSWORD", "royalties"),
            ),
        ),
        row_factory=dict_row,
    )


def _floats(row):
    """Match the Oracle driver, which hands NUMBER columns to the templates as
    floats -- Decimal would round half-to-even on exact halves and shift the
    odd rendered line by a cent."""
    for key, value in row.items():
        if isinstance(value, Decimal):
            row[key] = float(value)
    return row


def _fmt_date(value):
    if value is None:
        return None
    return "%02d %s %04d" % (value.day, MONTHS[value.month - 1], value.year)


def _fmt_datetime(value):
    if value is None:
        return None
    return "%s %02d:%02d" % (_fmt_date(value), value.hour, value.minute)


class PostgresRepo:
    backend_key = "postgres"
    backend_label = "PostgreSQL 16"

    def periods(self):
        with _connect() as con, con.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT usage_period FROM royalty_statements ORDER BY usage_period DESC"
            )
            return [r["usage_period"] for r in cur.fetchall()]

    def statements(self, period):
        sql = """
            SELECT s.statement_id,
                   a.name,
                   a.label,
                   COALESCE(a.payee_email, 'no payee on file') AS payee_email,
                   s.gross_amount,
                   s.fees_amount,
                   s.net_amount,
                   s.status,
                   p.paid_on
            FROM   royalty_statements s
            JOIN   artists a ON a.artist_id = s.artist_id
            LEFT   JOIN payments p ON p.statement_id = s.statement_id
            WHERE  s.usage_period = %s
            ORDER  BY s.net_amount DESC
        """
        with _connect() as con, con.cursor() as cur:
            cur.execute(sql, [period])
            rows = cur.fetchall()
        for row in rows:
            row["paid_on"] = _fmt_date(row["paid_on"])
            _floats(row)
        return rows

    def statement(self, statement_id):
        head_sql = """
            SELECT s.statement_id,
                   a.name,
                   a.label,
                   a.country,
                   COALESCE(a.payee_email, 'no payee on file') AS payee_email,
                   s.usage_period,
                   s.gross_amount,
                   s.fees_amount,
                   s.net_amount,
                   s.status,
                   s.generated_at,
                   p.paid_on,
                   p.reference
            FROM   royalty_statements s
            JOIN   artists a ON a.artist_id = s.artist_id
            LEFT   JOIN payments p ON p.statement_id = s.statement_id
            WHERE  s.statement_id = %s
        """
        lines_sql = """
            SELECT r.title       AS recording,
                   r.isrc,
                   pf.name       AS platform,
                   l.streams,
                   l.share_pct,
                   l.gross_amount
            FROM   statement_lines l
            JOIN   recordings r  ON r.recording_id = l.recording_id
            JOIN   platforms  pf ON pf.platform_id = l.platform_id
            WHERE  l.statement_id = %s
            ORDER  BY l.gross_amount DESC
        """
        with _connect() as con, con.cursor() as cur:
            cur.execute(head_sql, [statement_id])
            head = cur.fetchone()
            if head is None:
                return None, []
            cur.execute(lines_sql, [statement_id])
            lines = cur.fetchall()
        head["generated_at"] = _fmt_datetime(head["generated_at"])
        head["paid_on"] = _fmt_date(head["paid_on"])
        return _floats(head), [_floats(line) for line in lines]

    def regenerate(self, artist_id, period):
        with _connect() as con, con.cursor() as cur:
            cur.execute(
                "SELECT royalty_engine.generate_statement(%s, %s) AS statement_id",
                [artist_id, period],
            )
            statement_id = cur.fetchone()["statement_id"]
            con.commit()
            return statement_id
