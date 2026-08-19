import os

import psycopg
from psycopg.rows import dict_row


def _connect():
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        ),
        row_factory=dict_row,
    )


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
                   to_char(p.paid_on, 'DD Mon YYYY') AS paid_on
            FROM   royalty_statements s
            JOIN   artists a ON a.artist_id = s.artist_id
            LEFT   JOIN payments p ON p.statement_id = s.statement_id
            WHERE  s.usage_period = %s
            ORDER  BY s.net_amount DESC
        """
        with _connect() as con, con.cursor() as cur:
            cur.execute(sql, [period])
            return cur.fetchall()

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
                   to_char(s.generated_at, 'DD Mon YYYY HH24:MI') AS generated_at,
                   to_char(p.paid_on, 'DD Mon YYYY') AS paid_on,
                   p.reference
            FROM   royalty_statements s
            JOIN   artists a ON a.artist_id = s.artist_id
            LEFT   JOIN payments p ON p.statement_id = s.statement_id
            WHERE  s.statement_id = %s
        """
        lines_sql = """
            SELECT r.title AS recording,
                   r.isrc,
                   pf.name AS platform,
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
        return head, lines

    def regenerate(self, artist_id, period):
        with _connect() as con, con.cursor() as cur:
            cur.execute(
                "SELECT royalty_engine.generate_statement(%s, %s) AS statement_id",
                [artist_id, period],
            )
            row = cur.fetchone()
            con.commit()
            return row["statement_id"]
