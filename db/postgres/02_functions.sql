-- Royalty statements platform -- PL/pgSQL port of the ROYALTY_ENGINE package.
-- The Oracle package becomes a schema of the same name holding the same three
-- routines; arithmetic and rounding follow db/oracle/02_packages.sql exactly.

CREATE SCHEMA IF NOT EXISTS royalty_engine;

-- Commission retained by the label, as a percentage of gross.
CREATE OR REPLACE FUNCTION royalty_engine.commission_pct()
RETURNS NUMERIC
LANGUAGE sql IMMUTABLE
AS $$ SELECT 15::numeric $$;

CREATE OR REPLACE FUNCTION royalty_engine.line_gross(p_streams   NUMERIC,
                                                     p_rate_1k   NUMERIC,
                                                     p_share_pct NUMERIC)
RETURNS NUMERIC
LANGUAGE sql IMMUTABLE
AS $$
  SELECT ROUND((p_streams / 1000) * p_rate_1k * (p_share_pct / 100), 4)
$$;

CREATE OR REPLACE FUNCTION royalty_engine.generate_statement(p_artist_id    INTEGER,
                                                             p_usage_period VARCHAR)
RETURNS INTEGER
LANGUAGE plpgsql
SET search_path = public, royalty_engine
AS $$
DECLARE
  l_stmt   INTEGER;
  l_gross  NUMERIC(14,4);
  l_fees   NUMERIC(14,2);
  l_net    NUMERIC(14,2);
BEGIN
  INSERT INTO royalty_statements (artist_id, usage_period, status)
  VALUES (p_artist_id, p_usage_period, 'DRAFT')
  ON CONFLICT (artist_id, usage_period) DO UPDATE
    SET generated_at = LOCALTIMESTAMP,
        status       = 'DRAFT'
  RETURNING statement_id INTO l_stmt;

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
  GROUP  BY u.recording_id, u.platform_id, rs.share_pct, pf.rate_per_1k
  ORDER  BY u.recording_id, u.platform_id;

  SELECT COALESCE(SUM(gross_amount), 0) INTO l_gross
  FROM   statement_lines WHERE statement_id = l_stmt;

  l_fees := ROUND(l_gross * royalty_engine.commission_pct() / 100, 2);
  l_net  := ROUND(l_gross, 2) - l_fees;

  UPDATE royalty_statements
  SET    gross_amount = ROUND(l_gross, 2),
         fees_amount  = l_fees,
         net_amount   = l_net,
         status       = 'FINAL',
         generated_at = LOCALTIMESTAMP
  WHERE  statement_id = l_stmt;

  RETURN l_stmt;
END;
$$;

CREATE OR REPLACE PROCEDURE royalty_engine.generate_period(p_usage_period VARCHAR)
LANGUAGE plpgsql
SET search_path = public, royalty_engine
AS $$
DECLARE
  r RECORD;
BEGIN
  FOR r IN SELECT DISTINCT rs.artist_id
           FROM   rights_splits rs
           JOIN   streaming_usage u ON u.recording_id = rs.recording_id
           WHERE  u.usage_period = p_usage_period
  LOOP
    PERFORM royalty_engine.generate_statement(r.artist_id, p_usage_period);
  END LOOP;
END;
$$;
