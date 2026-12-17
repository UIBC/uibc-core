# Evidence-chain read store (`docs/evidence-db`)

A small PostgreSQL schema for keeping **daily evidence-chain readouts** of more than one
provenance line in one place, so that "which track is red, for how many days, with how many
uncovered lines" is one query instead of a folder of JSON files.

This directory is a storage design plus the loader and the queries that were actually run.
It is **not** a verdict engine: the values it stores are the readouts the auditing scripts
produced, unchanged. Nothing here re-judges them, and nothing here repairs evidence.

## What is in the box

| File | Role |
|---|---|
| `schema.sql` | `uibc` schema: 11 business tables + 4 views, idempotent (`IF NOT EXISTS`) |
| `load_evidence.py` | idempotent loader (`ON CONFLICT DO NOTHING`), one sha256 per input file |
| `queries.sql` | 15 operator queries + 3 `EXPLAIN (ANALYZE, BUFFERS)` index checks |

## Export root layout

The loader expects one sub-directory per provenance line, named `<label>_<YYYYMMDD>`
(`--labels labels.json` overrides the label):

```
<root>/
  home-host_20261217/
    ip/anchor_log.jsonl            append-only audit log, one JSON object per line
    ip/out/IP_VERIFY.json          verdict, problems, merkle root, chain head
    ip/out/HEALTH.json             per-track levels
    ip/out/ANCHORS.json            opentimestamps upgrade result
    ip/out/{LOG_ANCHOR,STH,CLAIM_ANCHOR,INDEX_LEDGER,RECHECK_SCHEDULE,TSA_*}.json
  work-host_20261217/
    ip/...                         same shape
    landscape/out/landscape_tables.json   third-party corpus rows (optional)
  briefs/                          human-readable daily briefs, `YYYY-MM-DD_<title>.md`
```

## Tables

```
L0 provenance      source_artifact    one row per input file: host, rel_path, bytes, sha256
L1 root            evidence_root      file count, merkle depth, root hash, root.txt hash
L2 readouts        verify_run / health_run / health_track / recheck_item / tsa_token
L3 anchor state    anchor_line / anchor_block / anchor_state
L4 corpus          ls_entity / ls_dimension / ls_probe / ls_capability / ls_snapshot / ls_change
L5 human           brief
```

Views: `v_latest_verify`, `v_anchor_now`, `v_recheck_open`, `v_ls_judgement`.

Three deliberate choices:

1. **Lines are never merged.** `host` is an explicit column everywhere. Two hash-chains with
   different heads are two histories; averaging them would fabricate a third.
2. **Time comes from the payload, not the file.** `checked_at` is read from the JSON
   (`checked_at_local`) because a file that travelled through an archive carries the packing
   time, not the measurement time.
3. **Append only.** Every business insert is `ON CONFLICT DO NOTHING`; a later run can add
   readings but cannot rewrite an earlier one.

## Indexes

| Index | Form | Question it answers |
|---|---|---|
| `verify_run_problems` | partial `WHERE verdict='PROBLEMS'` | "which days were red" — index cost tracks the number of red days, not total rows |
| `recheck_due` | partial `WHERE status IN ('OVERDUE','RECHECK_SOON')` | "what expires next" |
| `anchor_line_heights` | GIN on `int[]` | "which chains committed block 977354" (`heights @> ARRAY[977354]`) |
| `ls_snapshot_detail` | GIN `jsonb_path_ops` | "which snapshots recorded stars = 468" |
| `anchor_line_time` | btree `INCLUDE (status, heights)` | latest N lines without a heap fetch |
| `source_artifact` UNIQUE `(host, rel_path, sha256)` | composite | same bytes do not count twice; changed bytes earn a new row |

Rehearsal readings: `verify_run_problems` gave `Index Only Scan` (0.027 ms) and `recheck_due` a
`Bitmap Index Scan` (0.084 ms). `anchor_line_heights` was **not** chosen by the planner at 33
rows — a sequential scan over 33 rows is the correct plan there, and the report says so rather
than pretending an index proved itself.

## Running it

```bash
psql "$UIB_DSN" -f schema.sql
UIB_DSN="host=127.0.0.1 port=5432 dbname=uibc user=postgres password=***" \
  python load_evidence.py --root <export-root> [--labels labels.json] \
                          [--briefs briefs] [--brief-host <label>]
psql "$UIB_DSN" -f queries.sql
```

`psycopg` (v3) is the only Python dependency.

## Honest state of this design

- The schema was written for **OpenTenBase** (PostgreSQL-family, distributed) but rehearsed on
  **PostgreSQL 17.9**; no OpenTenBase instance has been built yet, so distributed placement
  (`DISTRIBUTE BY HASH(host)` for line tables, `entity_id` for corpus tables) is a plan, not a
  measurement.
- Partial and GIN indexes are ordinary PostgreSQL features; they need one confirmation run on
  the target build before being relied on.
- At a few hundred rows the planner prefers sequential scans. The indexes exist for the volume
  that daily runs produce over months, and their benefit is currently unmeasured.
- The store holds readouts, including rows that say `PROBLEMS`. A stored `PROBLEMS` is an
  observation, not a claim about the system, and this directory makes no claim of its own.
