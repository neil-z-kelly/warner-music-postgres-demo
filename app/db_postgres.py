import os

import psycopg

# psycopg returns numeric as Decimal while oracledb returns NUMBER as float, so
# every numeric column is cast to float8 in SQL. That keeps the two repositories
# returning the same Python types and the rendered pages byte-identical.


def _connect():
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host={} port={} dbname={} user={} password={}".format(
                os.environ.get("POSTGRES_HOST", "localhost"),
                os.environ.get("POSTGRES_PORT", "5432"),
                os.environ.get("POSTGRES_DB", "royalties"),
                os.environ.get("POSTGRES_USER", "royalties"),
                os.environ.get("POSTGRES_PASSWORD", "royalties"),
            ),
        )
    )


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
                   s.gross_amount::float8 AS gross_amount,
                   s.fees_amount::float8  AS fees_amount,
                   s.net_amount::float8   AS net_amount,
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
            cols = [d.name.lower() for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def statement(self, statement_id):
        head_sql = """
            SELECT s.statement_id,
                   a.name,
                   a.label,
                   a.country,
                   COALESCE(a.payee_email, 'no payee on file') AS payee_email,
                   s.usage_period,
                   s.gross_amount::float8 AS gross_amount,
                   s.fees_amount::float8  AS fees_amount,
                   s.net_amount::float8   AS net_amount,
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
                   l.share_pct::float8    AS share_pct,
                   l.gross_amount::float8 AS gross_amount
            FROM   statement_lines l
            JOIN   recordings r  ON r.recording_id = l.recording_id
            JOIN   platforms  pf ON pf.platform_id = l.platform_id
            WHERE  l.statement_id = %s
            ORDER  BY l.gross_amount DESC
        """
        with _connect() as con, con.cursor() as cur:
            cur.execute(head_sql, [statement_id])
            cols = [d.name.lower() for d in cur.description]
            row = cur.fetchone()
            if row is None:
                return None, []
            head = dict(zip(cols, row))

            cur.execute(lines_sql, [statement_id])
            cols = [d.name.lower() for d in cur.description]
            lines = [dict(zip(cols, r)) for r in cur.fetchall()]
        return head, lines

    def regenerate(self, artist_id, period):
        with _connect() as con, con.cursor() as cur:
            cur.execute(
                "CALL royalty_engine.generate_statement(%s, %s, NULL)",
                [artist_id, period],
            )
            statement_id = cur.fetchone()[0]
            con.commit()
            return statement_id
