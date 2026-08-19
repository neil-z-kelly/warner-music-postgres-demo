-- Migrated from the Oracle package ROYALTY_ENGINE.
-- The package becomes a schema; package constants become an immutable function.

CREATE SCHEMA IF NOT EXISTS royalty_engine;

CREATE OR REPLACE FUNCTION royalty_engine.commission_pct()
RETURNS numeric LANGUAGE sql IMMUTABLE AS $$ SELECT 15::numeric $$;

CREATE OR REPLACE FUNCTION royalty_engine.line_gross(p_streams   bigint,
                                                     p_rate_1k   numeric,
                                                     p_share_pct numeric)
RETURNS numeric LANGUAGE sql IMMUTABLE AS $$
  SELECT round((p_streams::numeric / 1000) * p_rate_1k * (p_share_pct / 100), 4)
$$;

CREATE OR REPLACE FUNCTION royalty_engine.generate_statement(p_artist_id    integer,
                                                             p_usage_period varchar)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
  l_stmt  integer;
  l_gross numeric(14,4);
  l_fees  numeric(14,2);
  l_net   numeric(14,2);
BEGIN
  -- Oracle MERGE ... ON (artist_id, usage_period) -> upsert on the unique key.
  INSERT INTO royalty_statements (artist_id, usage_period, status)
  VALUES (p_artist_id, p_usage_period, 'DRAFT')
  ON CONFLICT (artist_id, usage_period)
  DO UPDATE SET generated_at = clock_timestamp(), status = 'DRAFT'
  RETURNING statement_id INTO l_stmt;

  DELETE FROM statement_lines WHERE statement_id = l_stmt;

  -- The Oracle body used an explicit cursor with BULK COLLECT + FORALL; in
  -- PL/pgSQL the set-based insert is the equivalent (and faster).
  INSERT INTO statement_lines (statement_id, recording_id, platform_id,
                               streams, share_pct, gross_amount)
  SELECT l_stmt,
         u.recording_id,
         u.platform_id,
         SUM(u.stream_count),
         rs.share_pct,
         -- sum(bigint) is numeric in PostgreSQL, which will not implicitly narrow.
         royalty_engine.line_gross(SUM(u.stream_count)::bigint, pf.rate_per_1k, rs.share_pct)
  FROM   streaming_usage u
  JOIN   rights_splits  rs ON rs.recording_id = u.recording_id
  JOIN   platforms      pf ON pf.platform_id  = u.platform_id
  WHERE  u.usage_period = p_usage_period
  AND    rs.artist_id   = p_artist_id
  GROUP  BY u.recording_id, u.platform_id, rs.share_pct, pf.rate_per_1k;

  SELECT COALESCE(SUM(gross_amount), 0) INTO l_gross
  FROM   statement_lines WHERE statement_id = l_stmt;

  l_fees := round(l_gross * royalty_engine.commission_pct() / 100, 2);
  l_net  := round(l_gross, 2) - l_fees;

  UPDATE royalty_statements
  SET    gross_amount = round(l_gross, 2),
         fees_amount  = l_fees,
         net_amount   = l_net,
         status       = 'FINAL',
         generated_at = clock_timestamp()
  WHERE  statement_id = l_stmt;

  RETURN l_stmt;
END;
$$;

CREATE OR REPLACE FUNCTION royalty_engine.generate_period(p_usage_period varchar)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
  r record;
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
