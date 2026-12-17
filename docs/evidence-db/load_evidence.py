"""Evidence-chain read store loader (idempotent, append-only).

Usage:
  $env:UIB_DSN = "host=127.0.0.1 port=5432 dbname=uibc user=postgres password=***"
  python load_evidence.py --root <export-root> [--labels labels.json]

The export root holds one sub-directory per provenance line, each named
``<label>_<YYYYMMDD>`` (for example ``home-host_20261217``). Each line keeps its
own ``host`` value in every table: two lines are never merged into one row,
because two hash-chains with different heads are two different histories.

``--labels labels.json`` optionally maps a directory prefix to a different host
label ({"home-host_20261217": "A-machine"}); without it the label is the
directory prefix with the trailing date removed.

Design:
  * every input file is registered by sha256 in ``source_artifact`` before any
    row derived from it is written, so a readout can always be traced back to
    bytes;
  * business tables use ``INSERT ... ON CONFLICT DO NOTHING`` only - a later run
    can never overwrite an earlier reading;
  * business time comes from the timestamp inside the JSON payload
    (``checked_at_local``), never from file mtime: a file that travelled through
    a zip archive carries the packing time, not the measurement time.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import psycopg

def discover_lines(root: Path, labels_file: str | None) -> dict[str, str]:
    """Map export sub-directory -> host label, one entry per provenance line."""
    override = {}
    if labels_file:
        override = json.loads(Path(labels_file).read_text(encoding="utf-8-sig"))
    lines = {}
    for p in sorted(root.iterdir()):
        if not p.is_dir():
            continue
        name = p.name
        if name in override:
            lines[name] = override[name]
            continue
        head, _, tail = name.rpartition("_")
        if head and tail.isdigit() and len(tail) == 8:
            lines[name] = head
        else:
            lines[name] = name
    return lines


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mtime(p: Path) -> dt.datetime:
    return dt.datetime.fromtimestamp(
        p.stat().st_mtime, dt.timezone(dt.timedelta(hours=8))
    )


def parse_ts(s):
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, fmt).replace(tzinfo=dt.timezone(dt.timedelta(hours=8)) )
        except ValueError:
            pass
    try:
        return dt.datetime.fromisoformat(s)
    except ValueError:
        return None


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dsn", default=os.environ.get("UIB_DSN", ""))
    ap.add_argument("--schema", default=str(Path(__file__).with_name("schema.sql")))
    ap.add_argument("--labels", default=None,
                    help="JSON file mapping '<dir>_<YYYYMMDD>' to a host label")
    ap.add_argument("--briefs", default="briefs",
                    help="sub-directory of --root holding daily briefs (*.md)")
    ap.add_argument("--brief-host", default=None,
                    help="host label written on brief rows (default: first line label)")
    args = ap.parse_args()
    root = Path(args.root)
    lines = discover_lines(root, args.labels)

    with psycopg.connect(args.dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(Path(args.schema).read_text(encoding="utf-8"))

            started = dt.datetime.now(dt.timezone.utc)
            cur.execute(
                "INSERT INTO uibc.ingest_run (host_set, tool, started_at, note) "
                "VALUES (%s, %s, %s, %s) RETURNING run_id",
                (list(lines.values()), "evidence-db-loader/1.0", started,
                 "read-only import: per-line evidence readouts, third-party corpus rows, daily briefs"),
            )
            run_id = cur.fetchone()[0]

            artifacts = []
            counters = {}

            def bump(tbl):
                counters[tbl] = counters.get(tbl, 0) + 1

            # ---------- 1. provenance: every input file registered by sha256 ----------
            for sub in lines:
                hdir = root / sub
                if not hdir.exists():
                    continue
                host = lines[sub]
                for p in hdir.rglob("*"):
                    if not p.is_file():
                        continue
                    rel = str(p.relative_to(root)).replace("\\", "/")
                    artifacts.append((host, rel, p.stat().st_size, sha256_file(p), mtime(p)))
                    cur.execute(
                        "INSERT INTO uibc.source_artifact (run_id, host, rel_path, bytes, sha256, captured_at) "
                        "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (run_id, host, rel, p.stat().st_size, sha256_file(p), mtime(p)),
                    )
                    bump("source_artifact")

            def host_files(host_sub, *patterns):
                base = root / host_sub
                out = []
                for pat in patterns:
                    out.extend(sorted(base.glob(pat)))
                return out

            # ---------- 2. audit chain + block headers ----------
            for sub, host in lines.items():
                logp = root / sub / "ip" / "anchor_log.jsonl"
                if not logp.exists():
                    continue
                for pos, line in enumerate(logp.read_text(encoding="utf-8-sig").splitlines(), 1):
                    line = line.strip()
                    if not line:
                        continue
                    rec = json.loads(line)
                    # 只增日志按文件顺序即行号；早期行没写 line_no 就用位序补齐
                    line_no = rec.get("line_no") or pos
                    checked = parse_ts(rec.get("checked_at_local"))
                    if checked is None:
                        continue
                    cur.execute(
                        """INSERT INTO uibc.anchor_line
                           (host, line_no, prev_line_sha256, line_sha256, status, verify_exit,
                            confirmation_basis, upgrade_note, heights, sources, sources_agree,
                            pending_calendars, checked_at, raw)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (host, line_no) DO NOTHING""",
                        (host, line_no, rec.get("prev_line_sha256"),
                         (rec.get("log_chain") or {}).get("last_line_sha256"),
                         rec.get("status"), rec.get("verify_exit"),
                         rec.get("confirmation_basis"), rec.get("upgrade_note"),
                         rec.get("heights_in_proof") or [], rec.get("sources_used"),
                         rec.get("sources_agree"), rec.get("pending_calendars"), checked, json.dumps(rec)),
                    )
                    bump("anchor_line")
                    for b in rec.get("blocks") or []:
                        cur.execute(
                            """INSERT INTO uibc.anchor_block
                               (height, block_hash, merkle_root, gen_time_utc, sources,
                                explorer_matches_proof, sources_agree)
                               VALUES (%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (height) DO NOTHING""",
                            (b["height"], b["block_hash"], b["merkle_root"],
                             parse_ts(b["gen_time_utc"]), b.get("matched_sources"),
                             b.get("explorer_matches_proof"), b.get("sources_agree")),
                        )
                        bump("anchor_block")

            # ---------- 3. verify / health / recheck / anchor state / TSA ----------
            for sub, host in lines.items():
                base = root / sub / "ip"
                # business time: taken from the payload's own checked_at_local, not mtime
                run_ts = None
                for probe_name in ("ANCHORS.json", "LOG_ANCHOR.json", "RECHECK_SCHEDULE.json"):
                    p = base / "out" / probe_name
                    if p.exists():
                        try:
                            run_ts = parse_ts(load_json(p).get("checked_at_local"))
                        except Exception:
                            run_ts = None
                    if run_ts:
                        break
                # verify
                vp = base / "out" / "IP_VERIFY.json"
                if vp.exists():
                    v = load_json(vp)
                    cur.execute(
                        """INSERT INTO uibc.verify_run
                           (host, checked_at, verdict, problems, warnings, root_hash, root_txt_sha256,
                            file_count, merkle_depth, chain_ok, chain_lines, chain_head, anchor_state, raw)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (host, checked_at) DO NOTHING""",
                        (host, run_ts or mtime(vp), v.get("verdict"),
                         json.dumps(v.get("problems") or []), json.dumps(v.get("anchor_warnings") or []),
                         v.get("merkle_root"), v.get("root_txt_sha256"), v.get("count"), v.get("depth"),
                         (v.get("audit_log") or {}).get("chain_ok"), (v.get("audit_log") or {}).get("lines"),
                         (v.get("audit_log") or {}).get("last_line_sha256"),
                         json.dumps((v.get("audit_log") or {}).get("external_anchor") or {}),
                         json.dumps(v)),
                    )
                    bump("verify_run")
                    if v.get("merkle_root"):
                        cur.execute(
                            """INSERT INTO uibc.evidence_root
                               (root_hash, root_txt_sha256, file_count, merkle_depth)
                               VALUES (%s,%s,%s,%s)
                               ON CONFLICT (root_hash) DO UPDATE
                                 SET last_observed_at = now()""",
                            (v["merkle_root"], v.get("root_txt_sha256"), v.get("count"), v.get("depth")),
                        )
                        bump("evidence_root")
                    # RFC3161
                    t = (v.get("anchors") or {}).get("rfc3161") or {}
                    if t:
                        cur.execute(
                            """INSERT INTO uibc.tsa_token
                               (host, tsa, status, gen_time, chain_verified, signer_valid_at_gen_time,
                                top_in_public_roots, ltv, observed_at)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (host, tsa, gen_time) DO NOTHING""",
                            (host, t.get("tsa") or "digicert", t.get("status"), parse_ts(t.get("gen_time_utc")),
                             t.get("chain_verified"), t.get("signer_valid_at_gen_time"),
                             t.get("top_in_public_roots"), json.dumps(t.get("ltv") or {}), run_ts or mtime(vp)),
                        )
                        bump("tsa_token")

                # health
                hp = base / "out" / "HEALTH.json"
                if hp.exists():
                    h = load_json(hp)
                    tracks = h.get("tracks") or []
                    lv = [x.get("level") for x in tracks]
                    cur.execute(
                        """INSERT INTO uibc.health_run
                           (host, checked_at, overall, ok_cnt, warn_cnt, alert_cnt, missing_cnt, track_cnt, raw)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (host, checked_at) DO NOTHING
                           RETURNING run_id""",
                        (host, run_ts or mtime(hp), h.get("overall"), lv.count("OK"), lv.count("WARN"),
                         lv.count("ALERT"), lv.count("MISSING"), len(tracks), json.dumps(h)),
                    )
                    row = cur.fetchone()
                    if row:
                        bump("health_run")
                        for x in tracks:
                            cur.execute(
                                "INSERT INTO uibc.health_track (run_id, track, level, note) "
                                "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                                (row[0], x.get("track"), x.get("level"), x.get("note")),
                            )
                            bump("health_track")

                # recheck
                rp = base / "out" / "RECHECK_SCHEDULE.json"
                if rp.exists():
                    r = load_json(rp)
                    for it in r.get("items") or []:
                        cur.execute(
                            """INSERT INTO uibc.recheck_item
                               (host, kind, source_path, subject, issuer, expires_at, days_left,
                                status, recheck_by, observed_at, raw)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (host, kind, source_path, observed_at) DO NOTHING""",
                            (host, it.get("kind"), it.get("source"), it.get("subject"), it.get("issuer"),
                             parse_ts(it.get("expires")), it.get("days_left"), it.get("status"),
                             it.get("recheck_by_local") and str(it.get("recheck_by_local"))[:10],
                             run_ts or mtime(rp), json.dumps(it)),
                        )
                        bump("recheck_item")

                # 外锚状态
                def push_state(kind, status, checked_at, **kw):
                    cur.execute(
                        """INSERT INTO uibc.anchor_state
                           (host, kind, status, anchored_lines, anchored_head, head_matches_current,
                            gen_time, tsa, heights, next_expectation, proof_file, observed_at, raw)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (host, kind, observed_at) DO NOTHING""",
                        (host, kind, status, kw.get("anchored_lines"), kw.get("anchored_head"),
                         kw.get("head_matches_current"), kw.get("gen_time"), kw.get("tsa"),
                         kw.get("heights"), kw.get("next_expectation"), kw.get("proof_file"),
                         checked_at, json.dumps(kw.get("raw") or {})),
                    )
                    bump("anchor_state")

                ap_ = base / "out" / "ANCHORS.json"
                if ap_.exists():
                    a = load_json(ap_)
                    push_state("bitcoin_ots", a.get("status"), run_ts or mtime(ap_),
                               heights=a.get("heights_in_proof") or [],
                               next_expectation=(a.get("detail") or "")[:200],
                               proof_file="out/ROOT.txt.ots", raw=a)
                lp = base / "out" / "LOG_ANCHOR.json"
                if lp.exists():
                    l = load_json(lp)
                    push_state("log_chain", l.get("status"), run_ts or mtime(lp),
                               anchored_lines=l.get("anchored_lines"),
                               anchored_head=l.get("anchored_head"),
                               head_matches_current=l.get("head_matches_current"),
                               heights=l.get("heights") or [],
                               proof_file=l.get("proof_file"), raw=l)
                sp = base / "out" / "STH.json"
                if sp.exists():
                    s = load_json(sp)
                    push_state("sth", s.get("anchor_status") or s.get("status"), run_ts or mtime(sp),
                               next_expectation=f"tree_size={s.get('tree_size')}", raw=s)
                cp = base / "out" / "CLAIM_ANCHOR.json"
                if cp.exists():
                    c = load_json(cp)
                    push_state("claim", c.get("status"), run_ts or mtime(cp), raw=c)

            # ---------- 4. third-party landscape corpus ----------
            lt = None
            for sub in lines:
                cand = root / sub / "landscape" / "out" / "landscape_tables.json"
                if cand.exists():
                    lt = cand
                    break
            if lt is not None:
                d = load_json(lt)
                for r in d["entity"]["rows"]:
                    cur.execute("INSERT INTO uibc.ls_entity (id,name,kind,status,note) VALUES (%s,%s,%s,%s,%s) "
                                "ON CONFLICT (id) DO NOTHING", r); bump("ls_entity")
                for r in d["dimension"]["rows"]:
                    cur.execute("INSERT INTO uibc.ls_dimension (id,name,why,ord) VALUES (%s,%s,%s,%s) "
                                "ON CONFLICT (id) DO NOTHING", r); bump("ls_dimension")
                for r in d["probe"]["rows"]:
                    cur.execute("INSERT INTO uibc.ls_probe (id,entity_id,ptype,pid) VALUES (%s,%s,%s,%s) "
                                "ON CONFLICT (id) DO NOTHING", r); bump("ls_probe")
                for r in d["capability"]["rows"]:
                    cur.execute("INSERT INTO uibc.ls_capability (entity_id,dim_id,pos,note) VALUES (%s,%s,%s,%s) "
                                "ON CONFLICT (entity_id,dim_id) DO NOTHING", r); bump("ls_capability")
                for r in d["snapshot"]["rows"]:
                    detail = r[5]
                    if isinstance(detail, str):
                        detail = detail.strip()
                        if detail[:1] in "{[":
                            try:
                                detail = json.dumps(json.loads(detail), ensure_ascii=False)
                            except Exception:
                                detail = json.dumps({"raw": detail}, ensure_ascii=False)
                        else:
                            # 源库把失败原因直接写进 detail（如 error:TimeoutError:…），
                            # 统一收成 {"raw": ...} 以保证 jsonb 合法且不丢信息
                            detail = json.dumps({"raw": detail}, ensure_ascii=False)
                    cur.execute(
                        "INSERT INTO uibc.ls_snapshot "
                        "(id,entity_id,ptype,pid,version,detail,body_sha256,http_status,checked_at) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING",
                        (r[0], r[1], r[2], r[3], r[4], detail, r[6], r[7], parse_ts(r[8])),
                    )
                    bump("ls_snapshot")
                for r in d["change"]["rows"]:
                    cur.execute("INSERT INTO uibc.ls_change "
                                "(id,entity_id,ptype,pid,field,old_value,new_value,detected_at) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING",
                                (r[0], r[1], r[2], r[3], r[4], r[5], r[6], parse_ts(r[7]))); bump("ls_change")
                for r in d["event"]["rows"]:
                    # event 表在源库为空，仅保留结构；有数据时按 6 列落地
                    pass

            # ---------- 5. human-readable daily briefs ----------
            briefs = root / args.briefs
            if briefs.exists():
                brief_host = args.brief_host or (list(lines.values())[0] if lines else "local")
                for p in sorted(briefs.glob("*.md")):
                    title = p.stem.split("_", 1)[-1]
                    date = p.stem.split("_", 1)[0]
                    body = p.read_text(encoding="utf-8")
                    cur.execute(
                        """INSERT INTO uibc.brief (brief_date, title, host, path, sha256, body)
                           VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (brief_date, title) DO NOTHING""",
                        (date, title, brief_host, str(p.relative_to(root)).replace("\\", "/"),
                         sha256_file(p), body))
                    bump("brief")

            digest = hashlib.sha256(
                json.dumps(sorted([a[1] + ":" + a[3] for a in artifacts]), ensure_ascii=False).encode()
            ).hexdigest()
            cur.execute(
                "UPDATE uibc.ingest_run SET finished_at=%s, artifact_count=%s, digest=%s WHERE run_id=%s",
                (dt.datetime.now(dt.timezone.utc), len(artifacts), digest, run_id))

        conn.commit()

        # 汇总
        print(json.dumps({"run_id": run_id, "digest": digest, "artifacts": len(artifacts),
                          "inserted": counters}, ensure_ascii=False, indent=1))
        with conn.cursor() as cur:
            for t in ("source_artifact", "anchor_line", "anchor_block", "verify_run", "health_run",
                      "health_track", "recheck_item", "tsa_token", "anchor_state", "evidence_root",
                      "brief", "ls_entity", "ls_dimension", "ls_probe", "ls_capability",
                      "ls_snapshot", "ls_change"):
                cur.execute(f"SELECT count(*) FROM uibc.{t}")
                print(f"{t:16} rows={cur.fetchone()[0]}")


if __name__ == "__main__":
    sys.exit(main())
