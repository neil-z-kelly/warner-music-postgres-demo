import os
from decimal import Decimal

import psycopg


def _connect(autocommit=False):
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        ),
        autocommit=autocommit,
    )


def _row(cols, row):
    # The Oracle driver hands NUMBER back as float; psycopg hands numeric back
    # as Decimal. Normalize here, once, so the templates render identically on
    # both backends.
    return {
        col: float(value) if isinstance(value, Decimal) else value
        for col, value in zip(cols, row)
    }


class PostgresRepo:
    backend_key = "postgres"
    backend_label = "PostgreSQL 16"

    def periods(self):
        with _connect() as con, con.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT usage_period FROM royalty_statements ORDER BY usage_period DESC"
            )
            return [r[0] for r in cur.fetchall()]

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
                   TO_CHAR(p.paid_on, 'DD Mon YYYY') AS paid_on
            FROM   royalty_statements s
            JOIN   artists a ON a.artist_id = s.artist_id
            LEFT   JOIN payments p ON p.statement_id = s.statement_id
            WHERE  s.usage_period = %s
            ORDER  BY s.net_amount DESC
        """
        with _connect() as con, con.cursor() as cur:
            cur.execute(sql, [period])
            cols = [d[0].lower() for d in cur.description]
            return [_row(cols, row) for row in cur.fetchall()]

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
                   TO_CHAR(s.generated_at, 'DD Mon YYYY HH24:MI') AS generated_at,
                   TO_CHAR(p.paid_on, 'DD Mon YYYY') AS paid_on,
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
            cols = [d[0].lower() for d in cur.description]
            row = cur.fetchone()
            if row is None:
                return None, []
            head = _row(cols, row)

            cur.execute(lines_sql, [statement_id])
            cols = [d[0].lower() for d in cur.description]
            lines = [_row(cols, r) for r in cur.fetchall()]
        return head, lines

    def regenerate(self, artist_id, period):
        # The procedure commits internally, mirroring the PL/SQL package, so the
        # call must not run inside an outer transaction block.
        with _connect(autocommit=True) as con, con.cursor() as cur:
            cur.execute(
                "CALL royalty_engine.generate_statement(%s, %s, NULL)", [artist_id, period]
            )
            return cur.fetchone()[0]
