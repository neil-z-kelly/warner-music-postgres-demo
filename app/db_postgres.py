import decimal
import os

import psycopg


def _connect():
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host={host} port={port} dbname={db} user={user} password={password}".format(
                host=os.environ.get("POSTGRES_HOST", "localhost"),
                port=os.environ.get("POSTGRES_PORT", "5432"),
                db=os.environ.get("POSTGRES_DB", "royalties"),
                user=os.environ.get("POSTGRES_USER", "royalties"),
                password=os.environ.get("POSTGRES_PASSWORD", "royalties"),
            ),
        )
    )


def _value(v):
    # The Oracle driver hands NUMBER back as float; psycopg hands numeric back as
    # Decimal. Normalise here so both backends render identically.
    if isinstance(v, decimal.Decimal):
        return float(v)
    return v


def _rows(cur):
    cols = [d.name.lower() for d in cur.description]
    return [{c: _value(v) for c, v in zip(cols, row)} for row in cur.fetchall()]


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
            return _rows(cur)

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
            rows = _rows(cur)
            if not rows:
                return None, []
            head = rows[0]

            cur.execute(lines_sql, [statement_id])
            lines = _rows(cur)
        return head, lines

    def regenerate(self, artist_id, period):
        with _connect() as con:
            # the procedure commits, which the driver's implicit transaction forbids
            con.autocommit = True
            cur = con.cursor()
            cur.execute(
                "CALL royalty_engine.generate_statement(%s, %s, NULL)", [artist_id, period]
            )
            return cur.fetchone()[0]
