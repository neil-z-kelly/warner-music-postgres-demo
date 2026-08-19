---
name: testing-dual-backend
description: How to run and side-by-side test the royalty-statements Flask app against both the Oracle and PostgreSQL backends (parity testing for the NEI-11 migration).
---

# Testing the Oracle / PostgreSQL royalty-statements app

## Bring the stack up
```bash
docker compose up -d          # royalties-oracle (1521/FREEPDB1), royalties-postgres (5432); both royalties/royalties
                              # Oracle can take 15-60s from cold — wait for `docker ps` to show (healthy)
(cd app && DB_BACKEND=oracle   PORT=8080 ../.venv/bin/python app.py &)
(cd app && DB_BACKEND=postgres PORT=8081 ../.venv/bin/python app.py &)
```
`DB_BACKEND` is read per request (`app/app.py:get_repo`), so the only way to see both backends at once is
two processes on two ports.

## Parity harness (fast first check, run before any UI work)
```bash
.venv/bin/python tools/check_parity.py         # stored values, ordering, statement lines, write path
.venv/bin/python tools/check_render_parity.py  # diffs rendered HTML of both apps, badge excluded
```
`check_render_parity.py` needs both apps already listening on 8080/8081. These two exiting 0 is a strong
signal; the browser run is for visual proof, not for discovery.

## Side-by-side browser setup (Linux/Plasma, 1600x1200)
Chrome runs as a single CDP-controlled instance, so `google-chrome --new-window` from a shell silently
does nothing. Open the second window with Ctrl+N inside the existing window, then tile:
```bash
wmctrl -lG                                       # get the two window ids
wmctrl -i -r <id> -b remove,maximized_vert,maximized_horz
wmctrl -i -r <id1> -e 0,0,0,800,1150             # left  = Oracle :8080
wmctrl -i -r <id2> -e 0,800,0,800,1150           # right = PostgreSQL :8081
```

## What to look at
- Header badge: `Oracle Database 23ai` (red dot) vs `PostgreSQL 16` (blue dot) — the only expected difference.
- Acceptance values: 2026-06 = 12 artists / 688,181 / 584,953; 2026-05 = 694,309 / 590,163;
  2026-04 = 697,168 / 592,593.
- Likely divergence points worth probing: rounding on statement detail lines, `TO_CHAR` date formatting on
  paid statements (e.g. `/statement/1` → "Paid 28 May 2026", PMT-000001), and row ordering (net desc).

## Write path
There is **no regenerate button in the UI** — routes are only `/`, `/period/<period>`, `/statement/<int:id>`.
Trigger the ported procedure through the app's own repo layer and then reload the page:
```bash
cd app && ../.venv/bin/python -c "from db_postgres import PostgresRepo; print(PostgresRepo().regenerate(4, '2026-06'))"
```
Regeneration must be idempotent (same gross/fees/net, same line count) and must not touch Oracle.

## Reset / re-migrate
```bash
./tools/reset_demo.sh
docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
.venv/bin/python tools/migrate_data.py
```

## Devin Secrets Needed
None — all databases are local containers with the fixed royalties/royalties credentials.
