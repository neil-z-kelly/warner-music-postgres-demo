CONNECT royalties/royalties@//localhost:1521/FREEPDB1

CREATE OR REPLACE PACKAGE royalty_engine AS
  -- Commission retained by the label, as a percentage of gross.
  c_commission_pct CONSTANT NUMBER := 15;

  FUNCTION line_gross(p_streams   IN NUMBER,
                      p_rate_1k   IN NUMBER,
                      p_share_pct IN NUMBER) RETURN NUMBER;

  PROCEDURE generate_statement(p_artist_id    IN  NUMBER,
                               p_usage_period IN  VARCHAR2,
                               p_statement_id OUT NUMBER);

  PROCEDURE generate_period(p_usage_period IN VARCHAR2);
END royalty_engine;
/

CREATE OR REPLACE PACKAGE BODY royalty_engine AS

  FUNCTION line_gross(p_streams   IN NUMBER,
                      p_rate_1k   IN NUMBER,
                      p_share_pct IN NUMBER) RETURN NUMBER IS
  BEGIN
    RETURN ROUND((p_streams / 1000) * p_rate_1k * (p_share_pct / 100), 4);
  END line_gross;

  PROCEDURE generate_statement(p_artist_id    IN  NUMBER,
                               p_usage_period IN  VARCHAR2,
                               p_statement_id OUT NUMBER) IS

    CURSOR c_lines IS
      SELECT u.recording_id,
             u.platform_id,
             SUM(u.stream_count) AS streams,
             rs.share_pct,
             pf.rate_per_1k
      FROM   streaming_usage u
      JOIN   rights_splits  rs ON rs.recording_id = u.recording_id
      JOIN   platforms      pf ON pf.platform_id  = u.platform_id
      WHERE  u.usage_period = p_usage_period
      AND    rs.artist_id   = p_artist_id
      GROUP  BY u.recording_id, u.platform_id, rs.share_pct, pf.rate_per_1k;

    TYPE t_line IS RECORD (
      recording_id NUMBER,
      platform_id  NUMBER,
      streams      NUMBER,
      share_pct    NUMBER,
      rate_per_1k  NUMBER
    );
    TYPE t_lines IS TABLE OF t_line;
    l_lines  t_lines;
    l_gross  NUMBER(14,4) := 0;
    l_fees   NUMBER(14,2);
    l_net    NUMBER(14,2);
    l_stmt   NUMBER;
  BEGIN
    MERGE INTO royalty_statements s
    USING (SELECT p_artist_id AS artist_id, p_usage_period AS usage_period FROM dual) src
    ON    (s.artist_id = src.artist_id AND s.usage_period = src.usage_period)
    WHEN MATCHED THEN
      UPDATE SET s.generated_at = SYSTIMESTAMP, s.status = 'DRAFT'
    WHEN NOT MATCHED THEN
      INSERT (artist_id, usage_period, status)
      VALUES (src.artist_id, src.usage_period, 'DRAFT');

    SELECT statement_id INTO l_stmt
    FROM   royalty_statements
    WHERE  artist_id = p_artist_id AND usage_period = p_usage_period;

    DELETE FROM statement_lines WHERE statement_id = l_stmt;

    OPEN c_lines;
    FETCH c_lines BULK COLLECT INTO l_lines;
    CLOSE c_lines;

    FORALL i IN 1 .. l_lines.COUNT
      INSERT INTO statement_lines (statement_id, recording_id, platform_id,
                                   streams, share_pct, gross_amount)
      VALUES (l_stmt,
              l_lines(i).recording_id,
              l_lines(i).platform_id,
              l_lines(i).streams,
              l_lines(i).share_pct,
              line_gross(l_lines(i).streams, l_lines(i).rate_per_1k, l_lines(i).share_pct));

    SELECT NVL(SUM(gross_amount), 0) INTO l_gross
    FROM   statement_lines WHERE statement_id = l_stmt;

    l_fees := ROUND(l_gross * c_commission_pct / 100, 2);
    l_net  := ROUND(l_gross, 2) - l_fees;

    UPDATE royalty_statements
    SET    gross_amount = ROUND(l_gross, 2),
           fees_amount  = l_fees,
           net_amount   = l_net,
           status       = 'FINAL',
           generated_at = SYSTIMESTAMP
    WHERE  statement_id = l_stmt;

    p_statement_id := l_stmt;
    COMMIT;
  END generate_statement;

  PROCEDURE generate_period(p_usage_period IN VARCHAR2) IS
    l_stmt NUMBER;
  BEGIN
    FOR r IN (SELECT DISTINCT rs.artist_id
              FROM   rights_splits rs
              JOIN   streaming_usage u ON u.recording_id = rs.recording_id
              WHERE  u.usage_period = p_usage_period)
    LOOP
      generate_statement(r.artist_id, p_usage_period, l_stmt);
    END LOOP;
  END generate_period;

END royalty_engine;
/
