CONNECT royalties/royalties@//localhost:1521/FREEPDB1
SET DEFINE OFF

INSERT INTO platforms (platform_id, name, rate_per_1k) VALUES (1, 'Spotify',      3.180000);
INSERT INTO platforms (platform_id, name, rate_per_1k) VALUES (2, 'Apple Music',  4.940000);
INSERT INTO platforms (platform_id, name, rate_per_1k) VALUES (3, 'YouTube',      1.260000);
INSERT INTO platforms (platform_id, name, rate_per_1k) VALUES (4, 'Amazon Music', 3.720000);
INSERT INTO platforms (platform_id, name, rate_per_1k) VALUES (5, 'Deezer',       2.540000);

INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 1, 'Nova Vale',           'US', DATE '2015-05-18', 'Atlantic Records', 'nova.vale@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 2, 'The Brass Hours',     'GB', DATE '2016-02-11', 'Warner Records',   'brass.hours@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 3, 'Marisol Reyes',       'DE', DATE '2016-11-04', 'Parlophone',       'marisol.reyes@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 4, 'Kite & Anchor',       'FR', DATE '2017-07-29', 'Elektra',          'kite.anchor@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 5, 'Dominic Ashworth',    'JP', DATE '2018-04-22', 'Atlantic Records', 'dominic.ashworth@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 6, 'Saffron Lake',        'BR', DATE '2019-01-15', 'Warner Records',   'saffron.lake@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 7, 'Pale Kingdom',        'CA', DATE '2019-10-09', 'Parlophone',       'pale.kingdom@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 8, 'Yuki Tanabe',         'AU', DATE '2020-07-03', 'Elektra',          'yuki.tanabe@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES ( 9, 'The Longshore Choir', 'US', DATE '2021-03-28', 'Atlantic Records', 'longshore.choir@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES (10, 'Adaeze Nwosu',        'GB', DATE '2021-12-21', 'Warner Records',   'adaeze.nwosu@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES (11, 'Fennel',              'DE', DATE '2022-09-15', 'Parlophone',       'fennel@example.com');
INSERT INTO artists (artist_id, name, country, signed_on, label, payee_email) VALUES (12, 'Rue Delacroix',       'FR', DATE '2023-06-09', 'Elektra',          'rue.delacroix@example.com');
COMMIT;

DECLARE
  l_artist_name  VARCHAR2(200);
  l_work_id      NUMBER;
  l_recording_id NUMBER;
  l_title        VARCHAR2(300);
  l_streams      NUMBER;
  l_terr         VARCHAR2(2);
  l_period       VARCHAR2(7);
  l_featured     NUMBER;
BEGIN
  FOR a IN 1 .. 12 LOOP
    SELECT name INTO l_artist_name FROM artists WHERE artist_id = a;

    FOR w IN 1 .. 5 LOOP
      l_title := CASE w
                   WHEN 1 THEN 'Silver Hours'
                   WHEN 2 THEN 'Low Tide'
                   WHEN 3 THEN 'Paper Cathedral'
                   WHEN 4 THEN 'Northbound'
                   ELSE 'Everything Louder'
                 END;

      INSERT INTO works (title, iswc)
      VALUES (l_artist_name || ' - ' || l_title,
              'T-' || LPAD(TO_CHAR(a * 10 + w), 9, '0') || '-1')
      RETURNING work_id INTO l_work_id;

      INSERT INTO recordings (work_id, artist_id, isrc, title, duration_sec, released_on)
      VALUES (l_work_id, a,
              'US' || LPAD(TO_CHAR(a), 3, '0') || LPAD(TO_CHAR(w), 2, '0') || '24001',
              l_title,
              150 + MOD(a * 17 + w * 31, 140),
              DATE '2023-06-01' + (a * 11 + w * 5))
      RETURNING recording_id INTO l_recording_id;

      l_featured := MOD(a, 12) + 1;

      INSERT INTO rights_splits (recording_id, artist_id, role, share_pct)
      VALUES (l_recording_id, a, 'PRIMARY', 70 + MOD(a + w, 20));

      INSERT INTO rights_splits (recording_id, artist_id, role, share_pct)
      VALUES (l_recording_id, l_featured, 'FEATURED', 30 - MOD(a + w, 20));

      FOR p IN 1 .. 3 LOOP
        l_period := CASE p WHEN 1 THEN '2026-04' WHEN 2 THEN '2026-05' ELSE '2026-06' END;
        FOR pf IN 1 .. 5 LOOP
          FOR t IN 1 .. 8 LOOP
            l_terr := CASE t
                        WHEN 1 THEN 'US' WHEN 2 THEN 'GB' WHEN 3 THEN 'DE' WHEN 4 THEN 'FR'
                        WHEN 5 THEN 'JP' WHEN 6 THEN 'BR' WHEN 7 THEN 'CA' ELSE 'AU'
                      END;
            l_streams := 4000
                       + MOD(a * 7919 + w * 104729 + p * 1301 + pf * 613 + t * 97, 180000)
                       - (p * 250);
            INSERT INTO streaming_usage (recording_id, platform_id, usage_period, territory, stream_count)
            VALUES (l_recording_id, pf, l_period, l_terr, l_streams);
          END LOOP;
        END LOOP;
      END LOOP;
    END LOOP;
  END LOOP;
  COMMIT;
END;
/

BEGIN
  royalty_engine.generate_period('2026-04');
  royalty_engine.generate_period('2026-05');
  royalty_engine.generate_period('2026-06');
END;
/

INSERT INTO payments (statement_id, paid_on, amount, method, reference)
SELECT statement_id,
       CASE usage_period WHEN '2026-04' THEN DATE '2026-05-28' ELSE DATE '2026-06-27' END,
       net_amount,
       'ACH',
       'PMT-' || LPAD(TO_CHAR(statement_id), 6, '0')
FROM   royalty_statements
WHERE  usage_period IN ('2026-04', '2026-05');
COMMIT;
