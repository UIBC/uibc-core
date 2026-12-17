-- =====================================================================
-- UIBC 证据链数据底座 · 建表与索引（OpenTenBase / PostgreSQL 兼容语法）
-- 目标库：腾讯开源数据库 OpenTenBase（PG 系）；本文件在 PostgreSQL 17 上做过实跑校验
-- 规则：只读导入、可重跑（幂等）、任何唯一键冲突不覆盖历史值，只追加
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS uibc;

-- ---------------------------------------------------------------------
-- 0. 批次与原始件留痕（证据纪律：入了哪些字节，必须可回指）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.ingest_run (
    run_id          bigserial PRIMARY KEY,
    host_set        text[]      NOT NULL,
    tool            text        NOT NULL,
    started_at      timestamptz NOT NULL,
    finished_at     timestamptz,
    artifact_count  int         NOT NULL DEFAULT 0,
    digest          text,
    note            text
);

CREATE TABLE IF NOT EXISTS uibc.source_artifact (
    id           bigserial PRIMARY KEY,
    run_id       bigint      NOT NULL REFERENCES uibc.ingest_run(run_id),
    host         text        NOT NULL,
    rel_path     text        NOT NULL,
    bytes        bigint      NOT NULL,
    sha256       char(64)    NOT NULL,
    captured_at  timestamptz,
    UNIQUE (host, rel_path, sha256)
);
CREATE INDEX IF NOT EXISTS source_artifact_lookup ON uibc.source_artifact (host, rel_path);

-- ---------------------------------------------------------------------
-- 1. 权属根（文件→Merkle→ROOT.txt）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.evidence_root (
    root_hash        char(64) PRIMARY KEY,
    root_txt_sha256  char(64)    NOT NULL,
    file_count       int         NOT NULL,
    merkle_depth     int         NOT NULL,
    first_observed_at timestamptz NOT NULL DEFAULT now(),
    last_observed_at  timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 2. 每次 verify_ip 的判定
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.verify_run (
    run_id        bigserial PRIMARY KEY,
    host          text        NOT NULL,
    checked_at    timestamptz NOT NULL,
    verdict       text        NOT NULL CHECK (verdict IN ('OK','PROBLEMS')),
    problems      jsonb       NOT NULL DEFAULT '[]'::jsonb,
    warnings      jsonb       NOT NULL DEFAULT '[]'::jsonb,
    root_hash     char(64),
    root_txt_sha256 char(64),
    file_count    int,
    merkle_depth  int,
    chain_ok      boolean,
    chain_lines   int,
    chain_head    char(64),
    anchor_state  jsonb,
    raw           jsonb,
    UNIQUE (host, checked_at)
);
CREATE INDEX IF NOT EXISTS verify_run_recent   ON uibc.verify_run (host, checked_at DESC);
CREATE INDEX IF NOT EXISTS verify_run_problems ON uibc.verify_run (host, checked_at DESC)
    WHERE verdict = 'PROBLEMS';
CREATE INDEX IF NOT EXISTS verify_run_problems_gin ON uibc.verify_run USING GIN (problems jsonb_path_ops);

-- ---------------------------------------------------------------------
-- 3. 健康总览与逐轨级别
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.health_run (
    run_id      bigserial PRIMARY KEY,
    host        text        NOT NULL,
    checked_at  timestamptz NOT NULL,
    overall     text        NOT NULL CHECK (overall IN ('OK','WARN','ALERT')),
    ok_cnt      int         NOT NULL,
    warn_cnt    int         NOT NULL,
    alert_cnt   int         NOT NULL,
    missing_cnt int         NOT NULL,
    track_cnt   int         NOT NULL,
    raw         jsonb,
    UNIQUE (host, checked_at)
);
CREATE INDEX IF NOT EXISTS health_run_recent ON uibc.health_run (host, checked_at DESC);

CREATE TABLE IF NOT EXISTS uibc.health_track (
    run_id bigint NOT NULL REFERENCES uibc.health_run(run_id) ON DELETE CASCADE,
    track  text   NOT NULL,
    level  text   NOT NULL CHECK (level IN ('OK','WARN','ALERT','MISSING')),
    note   text,
    PRIMARY KEY (run_id, track)
);
CREATE INDEX IF NOT EXISTS health_track_red ON uibc.health_track (track, level)
    WHERE level <> 'OK';

-- ---------------------------------------------------------------------
-- 4. 审计链（anchor_log.jsonl 一行一条，按 host + 行号唯一）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.anchor_line (
    host              text        NOT NULL,
    line_no           int         NOT NULL,
    prev_line_sha256  char(64),
    line_sha256       char(64),
    status            text        NOT NULL,
    verify_exit       int,
    confirmation_basis text,
    upgrade_note      text,
    heights           int[]       NOT NULL DEFAULT '{}',
    sources           text[],
    sources_agree     boolean,
    pending_calendars text[],
    checked_at        timestamptz NOT NULL,
    raw               jsonb,
    PRIMARY KEY (host, line_no)
);
CREATE INDEX IF NOT EXISTS anchor_line_time   ON uibc.anchor_line (host, checked_at DESC) INCLUDE (status, heights);
CREATE INDEX IF NOT EXISTS anchor_line_status ON uibc.anchor_line (status);
CREATE INDEX IF NOT EXISTS anchor_line_heights ON uibc.anchor_line USING GIN (heights);
CREATE INDEX IF NOT EXISTS anchor_line_chain  ON uibc.anchor_line (host, line_sha256);

-- ---------------------------------------------------------------------
-- 5. 比特币区块（同一高度只应有一份区块头，冲突即 ALERT）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.anchor_block (
    height             int         PRIMARY KEY,
    block_hash         char(64)    NOT NULL UNIQUE,
    merkle_root        char(64)    NOT NULL,
    gen_time_utc       timestamptz NOT NULL,
    sources            text[]      NOT NULL,
    explorer_matches_proof boolean,
    sources_agree      boolean,
    first_seen_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS anchor_block_time ON uibc.anchor_block (gen_time_utc DESC);

-- ---------------------------------------------------------------------
-- 6. 三类外锚的当前状态快照（bitcoin_ots / rfc3161 / log_chain / sth / claim）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.anchor_state (
    id                    bigserial PRIMARY KEY,
    host                  text        NOT NULL,
    kind                  text        NOT NULL
        CHECK (kind IN ('bitcoin_ots','rfc3161','log_chain','sth','claim')),
    status                text        NOT NULL,
    anchored_lines        int,
    anchored_head         char(64),
    head_matches_current  boolean,
    gen_time              timestamptz,
    tsa                   text,
    heights               int[],
    next_expectation      text,
    proof_file            text,
    observed_at           timestamptz NOT NULL,
    raw                   jsonb,
    UNIQUE (host, kind, observed_at)
);
CREATE INDEX IF NOT EXISTS anchor_state_latest ON uibc.anchor_state (host, kind, observed_at DESC);

-- ---------------------------------------------------------------------
-- 7. 吊销/时效重查日程（CRL / OCSP / 证书有效期）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.recheck_item (
    id          bigserial PRIMARY KEY,
    host        text        NOT NULL,
    kind        text        NOT NULL,
    source_path text        NOT NULL,
    subject     text,
    issuer      text,
    expires_at  timestamptz,
    days_left   int,
    status      text        NOT NULL,
    recheck_by  date,
    observed_at timestamptz NOT NULL,
    raw         jsonb,
    UNIQUE (host, kind, source_path, observed_at)
);
CREATE INDEX IF NOT EXISTS recheck_due   ON uibc.recheck_item (expires_at, status)
    WHERE status IN ('OVERDUE','RECHECK_SOON');
CREATE INDEX IF NOT EXISTS recheck_recent ON uibc.recheck_item (host, observed_at DESC);
CREATE INDEX IF NOT EXISTS recheck_kind   ON uibc.recheck_item (kind, status);

-- ---------------------------------------------------------------------
-- 8. RFC3161 时间戳令牌
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.tsa_token (
    id                      bigserial PRIMARY KEY,
    host                    text        NOT NULL,
    tsa                     text        NOT NULL,
    status                  text        NOT NULL,
    gen_time                timestamptz,
    chain_verified          boolean,
    signer_valid_at_gen_time boolean,
    top_in_public_roots     boolean,
    ltv                     jsonb,
    observed_at             timestamptz NOT NULL,
    UNIQUE (host, tsa, gen_time)
);
CREATE INDEX IF NOT EXISTS tsa_token_recent ON uibc.tsa_token (host, observed_at DESC);

-- ---------------------------------------------------------------------
-- 9. 巡检简报（四份中文简报入库，正文可检索）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.brief (
    id         bigserial PRIMARY KEY,
    brief_date date        NOT NULL,
    title      text        NOT NULL,
    host       text,
    path       text,
    sha256     char(64),
    body       text,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (brief_date, title)
);

-- ---------------------------------------------------------------------
-- 10. 竞品台账（landscape 七张表）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uibc.ls_entity (
    id     text PRIMARY KEY,
    name   text NOT NULL,
    kind   text,
    status text,
    note   text
);
CREATE INDEX IF NOT EXISTS ls_entity_name ON uibc.ls_entity (name);

CREATE TABLE IF NOT EXISTS uibc.ls_dimension (
    id   text PRIMARY KEY,
    name text NOT NULL,
    why  text,
    ord  int
);

CREATE TABLE IF NOT EXISTS uibc.ls_probe (
    id        int PRIMARY KEY,
    entity_id text  NOT NULL REFERENCES uibc.ls_entity(id),
    ptype     text NOT NULL,
    pid       text NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ls_probe_target ON uibc.ls_probe (entity_id, ptype, pid);

-- 能力判级：每个(实体,维度)只允许一条
CREATE TABLE IF NOT EXISTS uibc.ls_capability (
    entity_id text  NOT NULL REFERENCES uibc.ls_entity(id),
    dim_id    text  NOT NULL REFERENCES uibc.ls_dimension(id),
    pos       text,
    note      text,
    PRIMARY KEY (entity_id, dim_id)
);
CREATE INDEX IF NOT EXISTS ls_capability_pos ON uibc.ls_capability (dim_id, pos);

CREATE TABLE IF NOT EXISTS uibc.ls_snapshot (
    id          int PRIMARY KEY,
    entity_id   text NOT NULL REFERENCES uibc.ls_entity(id),
    ptype       text NOT NULL,
    pid         text NOT NULL,
    version     text,
    detail      jsonb,
    body_sha256 char(64),
    http_status int,
    checked_at  timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ls_snapshot_time   ON uibc.ls_snapshot (entity_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS ls_snapshot_target ON uibc.ls_snapshot (ptype, pid, checked_at DESC);
CREATE INDEX IF NOT EXISTS ls_snapshot_detail ON uibc.ls_snapshot USING GIN (detail jsonb_path_ops);

CREATE TABLE IF NOT EXISTS uibc.ls_change (
    id          int PRIMARY KEY,
    entity_id   text NOT NULL REFERENCES uibc.ls_entity(id),
    ptype       text,
    pid         text,
    field       text,
    old_value   text,
    new_value   text,
    detected_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ls_change_time   ON uibc.ls_change (detected_at DESC);
CREATE INDEX IF NOT EXISTS ls_change_entity ON uibc.ls_change (entity_id, detected_at DESC);
CREATE INDEX IF NOT EXISTS ls_change_field  ON uibc.ls_change (field);

CREATE TABLE IF NOT EXISTS uibc.ls_event (
    id        int PRIMARY KEY,
    entity_id text,
    dim_id    text,
    kind      text,
    detail    text,
    at        timestamptz
);

-- ---------------------------------------------------------------------
-- 11. 常用视图
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW uibc.v_latest_verify AS
SELECT DISTINCT ON (host) host, checked_at, verdict, problems, warnings,
       file_count, merkle_depth, chain_ok, chain_lines, chain_head
FROM uibc.verify_run
ORDER BY host, checked_at DESC;

CREATE OR REPLACE VIEW uibc.v_anchor_now AS
SELECT DISTINCT ON (host, kind) host, kind, status, anchored_lines, anchored_head,
       head_matches_current, gen_time, tsa, heights, observed_at
FROM uibc.anchor_state
ORDER BY host, kind, observed_at DESC;

CREATE OR REPLACE VIEW uibc.v_recheck_open AS
SELECT DISTINCT ON (host, kind, source_path)
       host, kind, source_path, subject, issuer, expires_at, days_left, status, recheck_by, observed_at
FROM uibc.recheck_item
ORDER BY host, kind, source_path, observed_at DESC;

CREATE OR REPLACE VIEW uibc.v_ls_judgement AS
SELECT d.name AS dimension, c.entity_id, e.name AS entity, c.pos
FROM uibc.ls_capability c
JOIN uibc.ls_dimension d ON d.id = c.dim_id
JOIN uibc.ls_entity    e ON e.id = c.entity_id;
