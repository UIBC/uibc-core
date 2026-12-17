-- =====================================================================
-- UIBC 证据链数据底座 · 常用查询与索引验证
-- 用法：psql -U <user> -d uibc -f 03_queries.sql
-- =====================================================================

-- 0. 入库批次与留痕（谁、什么时候、入了哪些字节）
SELECT run_id, host_set, started_at, finished_at, artifact_count, left(digest, 16) AS digest16
FROM uibc.ingest_run ORDER BY run_id DESC;

SELECT host, count(*) AS artifacts, sum(bytes) AS bytes
FROM uibc.source_artifact GROUP BY host ORDER BY host;

-- 1. 两台机的最新判定（家机 PROBLEMS / 公司机 OK，分开看，不合并）
SELECT host, checked_at, verdict, problems FROM uibc.v_latest_verify ORDER BY host;

-- 2. 只看出问题的日子（走 verify_run_problems 部分索引）
SELECT host, checked_at, problems
FROM uibc.verify_run
WHERE verdict = 'PROBLEMS'
ORDER BY checked_at DESC;

-- 3. 健康度：最近一次 overall 与逐轨级别
WITH latest AS (
  SELECT host, max(checked_at) AS ts FROM uibc.health_run GROUP BY host
)
SELECT h.host, h.checked_at, h.overall, h.ok_cnt, h.warn_cnt, h.alert_cnt, h.missing_cnt
FROM uibc.health_run h JOIN latest l ON l.host = h.host AND l.ts = h.checked_at
ORDER BY h.host;

-- 4. 当前非 OK 的轨道（走 health_track_red 部分索引）
SELECT h.host, h.checked_at, t.track, t.level
FROM uibc.health_track t JOIN uibc.health_run h USING (run_id)
WHERE t.level <> 'OK'
ORDER BY h.host, t.level, t.track;

-- 5. 审计链连续性：每台机最大行号、链头、状态分布
SELECT host, max(line_no) AS lines, count(*) FILTER (WHERE status = 'CONFIRMED') AS confirmed,
       count(*) FILTER (WHERE status = 'PENDING') AS pending
FROM uibc.anchor_line GROUP BY host ORDER BY host;

SELECT host, line_no, checked_at, status, heights, left(line_sha256, 12) AS head12
FROM uibc.anchor_line ORDER BY host, line_no DESC LIMIT 6;

-- 6. 某高度被哪些链承诺过（走 anchor_line_heights GIN 索引）
SELECT host, line_no, checked_at, status
FROM uibc.anchor_line
WHERE heights @> ARRAY[977354]
ORDER BY host, line_no;

-- 7. 外锚现状（三类 + 日志链头承诺了多少行）
SELECT host, kind, status, anchored_lines, head_matches_current, observed_at
FROM uibc.v_anchor_now ORDER BY host, kind;

-- 8. 日志链“已承诺行数” vs “审计链实际行数”的缺口（当前 10 vs 21、12 vs 12）
SELECT a.host,
       (SELECT max(line_no) FROM uibc.anchor_line x WHERE x.host = a.host) AS audit_lines,
       max(a.anchored_lines) AS anchored_lines,
       (SELECT max(line_no) FROM uibc.anchor_line x WHERE x.host = a.host) - max(a.anchored_lines) AS uncovered
FROM uibc.anchor_state a
WHERE a.kind = 'log_chain'
GROUP BY a.host;

-- 9. 吊销/时效重查：只看还没补上的（走 recheck_due 部分索引）
SELECT host, kind, source_path, expires_at, days_left, status, recheck_by
FROM uibc.v_recheck_open
WHERE status IN ('OVERDUE','RECHECK_SOON')
ORDER BY expires_at;

-- 10. RFC3161 令牌与 LTV
SELECT host, tsa, status, gen_time, chain_verified,
       (ltv->>'crl_count') AS ltv_crl, (ltv->>'ocsp_verified') AS ltv_ocsp,
       (ltv->>'signer_revoked') AS revoked
FROM uibc.tsa_token ORDER BY host;

-- 11. 竞品台账：12 维度判定分布（本方 vs 对手）
SELECT d.ord, d.name AS dimension,
       count(*) FILTER (WHERE c.entity_id = 'uibc') AS ours_row,
       max(CASE WHEN c.entity_id = 'uibc' THEN c.pos END) AS ours_pos,
       count(*) FILTER (WHERE c.pos = 'BEST' AND c.entity_id <> 'uibc') AS rival_best
FROM uibc.ls_capability c JOIN uibc.ls_dimension d ON d.id = c.dim_id
GROUP BY d.ord, d.name ORDER BY d.ord;

-- 12. 最近一轮探测变化（按天聚合，40+ 条 change）
SELECT date_trunc('day', detected_at) AS day, count(*) AS changes,
       count(DISTINCT entity_id) AS entities
FROM uibc.ls_change GROUP BY 1 ORDER BY 1;

-- 13. 漂移检索：某个页面正文哈希第几次变（走 ls_change_entity / ls_change_field）
SELECT detected_at, entity_id, pid, old_value, new_value
FROM uibc.ls_change
WHERE field = 'body_sha256' AND pid LIKE '%c2pa%'
ORDER BY detected_at DESC LIMIT 10;

-- 14. 明细检索：snapshot 里 stars 变化的实体（走 ls_snapshot_detail GIN）
SELECT entity_id, pid, version, detail->>'stars' AS stars, checked_at
FROM uibc.ls_snapshot
WHERE detail @> '{"stars": 468}'::jsonb
ORDER BY checked_at DESC LIMIT 5;

-- 15. 简报全文检索（原生全文索引可按需再加）
SELECT brief_date, title, length(body) AS chars
FROM uibc.brief ORDER BY brief_date DESC;

-- =====================================================================
-- 索引有效性验证（在 PG 17 演练库上实跑，结果见 04_verify_report.txt）
-- =====================================================================
EXPLAIN (ANALYZE, BUFFERS)
SELECT host, checked_at FROM uibc.verify_run
WHERE verdict = 'PROBLEMS' AND host = '赵兴华的台式机'
ORDER BY checked_at DESC;

EXPLAIN (ANALYZE, BUFFERS)
SELECT host, line_no FROM uibc.anchor_line
WHERE heights @> ARRAY[977354];

EXPLAIN (ANALYZE, BUFFERS)
SELECT host, source_path, expires_at FROM uibc.recheck_item
WHERE status IN ('OVERDUE','RECHECK_SOON') ORDER BY expires_at;
