-- Royalty statements platform -- PostgreSQL program units
-- Port of the ROYALTY_ENGINE package in db/oracle/02_packages.sql.
-- The Oracle package becomes a schema of the same name so call sites keep the
-- form royalty_engine.generate_statement(...).
--
-- All arithmetic is numeric (never float) and rounds at exactly the same points
-- as the PL/SQL: per line to 4 dp, fees to 2 dp, net as round(gross,2) - fees.
-- PostgreSQL round(numeric, int) is half-up, matching Oracle ROUND.
--
-- Unlike the PL/SQL, generate_statement does not COMMIT; the caller owns the
-- transaction (a COMMIT inside a procedure is illegal when CALL runs inside an
-- explicit transaction block, which is how the drivers call it).

CREATE SCHEMA IF NOT EXISTS royalty_engine;

-- Commission retained by the label, as a percentage of gross.
CREATE OR REPLACE FUNCTION royalty_engine.c_commission_pct() RETURNS numeric
LANGUAGE sql IMMUTABLE AS $$ SELECT 15::numeric $$;

CREATE OR REPLACE FUNCTION royalty_engine.line_gross(p_streams   numeric,
                                                     p_rate_1k   numeric,
                                                     p_share_pct numeric)
RETURNS numeric
LANGUAGE sql IMMUTABLE AS $$
  SELECT round((p_streams / 1000) * p_rate_1k * (p_share_pct / 100), 4)
$$;

CREATE OR REPLACE PROCEDURE royalty_engine.generate_statement(p_artist_id    integer,
                                                              p_usage_period varchar,
                                                              INOUT p_statement_id integer DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
  l_gross numeric(14,4) := 0;
  l_fees  numeric(14,2);
  l_net   numeric(14,2);
  l_stmt  integer;
BEGIN
  INSERT INTO royalty_statements (artist_id, usage_period, status)
  VALUES (p_artist_id, p_usage_period, 'DRAFT')
  ON CONFLICT (artist_id, usage_period) DO UPDATE
    SET generated_at = localtimestamp,
        status       = 'DRAFT';

  SELECT statement_id INTO l_stmt
  FROM   royalty_statements
  WHERE  artist_id = p_artist_id AND usage_period = p_usage_period;

  DELETE FROM statement_lines WHERE statement_id = l_stmt;

  INSERT INTO statement_lines (statement_id, recording_id, platform_id,
                               streams, share_pct, gross_amount)
  SELECT l_stmt,
         u.recording_id,
         u.platform_id,
         SUM(u.stream_count),
         rs.share_pct,
         royalty_engine.line_gross(SUM(u.stream_count), pf.rate_per_1k, rs.share_pct)
  FROM   streaming_usage u
  JOIN   rights_splits  rs ON rs.recording_id = u.recording_id
  JOIN   platforms      pf ON pf.platform_id  = u.platform_id
  WHERE  u.usage_period = p_usage_period
  AND    rs.artist_id   = p_artist_id
  GROUP  BY u.recording_id, u.platform_id, rs.share_pct, pf.rate_per_1k;

  SELECT COALESCE(SUM(gross_amount), 0) INTO l_gross
  FROM   statement_lines WHERE statement_id = l_stmt;

  l_fees := round(l_gross * royalty_engine.c_commission_pct() / 100, 2);
  l_net  := round(l_gross, 2) - l_fees;

  UPDATE royalty_statements
  SET    gross_amount = round(l_gross, 2),
         fees_amount  = l_fees,
         net_amount   = l_net,
         status       = 'FINAL',
         generated_at = localtimestamp
  WHERE  statement_id = l_stmt;

  p_statement_id := l_stmt;
END;
$$;

CREATE OR REPLACE PROCEDURE royalty_engine.generate_period(p_usage_period varchar)
LANGUAGE plpgsql AS $$
DECLARE
  r      record;
  l_stmt integer;
BEGIN
  FOR r IN SELECT DISTINCT rs.artist_id
           FROM   rights_splits rs
           JOIN   streaming_usage u ON u.recording_id = rs.recording_id
           WHERE  u.usage_period = p_usage_period
  LOOP
    CALL royalty_engine.generate_statement(r.artist_id, p_usage_period, l_stmt);
  END LOOP;
END;
$$;
