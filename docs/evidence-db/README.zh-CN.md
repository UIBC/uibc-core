# 证据链读库（`docs/evidence-db`）

把**多条血缘**的每日证据链读数放在一套 PostgreSQL schema 里，让"哪条轨在红、红了几天、还有几行没被外锚承诺"变成一条 SQL，而不是翻一摞 JSON。

本目录是存储设计 + 入库脚本 + 实际跑过的查询，**不是判定器**：存的就是审计脚本产出的读数，原样保留，不重新判定，也不修证据。

## 目录内容

| 文件 | 作用 |
|---|---|
| `schema.sql` | `uibc` schema：11 张业务表 + 4 个视图，`IF NOT EXISTS` 可重跑 |
| `load_evidence.py` | 幂等入库（`ON CONFLICT DO NOTHING`），每个输入文件登记一条 sha256 |
| `queries.sql` | 15 组运维查询 + 3 条 `EXPLAIN (ANALYZE, BUFFERS)` 索引验证 |

## 导出目录结构

每个血缘一个子目录，命名 `<标签>_<YYYYMMDD>`；`--labels labels.json` 可改标签：

```
<root>/
  home-host_20261217/
    ip/anchor_log.jsonl            只增审计日志，一行一个 JSON
    ip/out/IP_VERIFY.json         verdict / problems / merkle 根 / 链头
    ip/out/HEALTH.json            逐轨级别
    ip/out/ANCHORS.json           OpenTimestamps 升级结果
    ip/out/{LOG_ANCHOR,STH,CLAIM_ANCHOR,INDEX_LEDGER,RECHECK_SCHEDULE,TSA_*}.json
  work-host_20261217/
    ip/...                        同结构
    landscape/out/landscape_tables.json   第三方台账行集（可选）
  briefs/                         人读简报，`YYYY-MM-DD_<标题>.md`
```

## 表

```
L0 原始件    source_artifact    一行一个输入文件：host、相对路径、字节数、sha256
L1 权属根    evidence_root      文件数、Merkle 深度、根哈希、root.txt 哈希
L2 读数      verify_run / health_run / health_track / recheck_item / tsa_token
L3 外锚      anchor_line / anchor_block / anchor_state
L4 台账      ls_entity / ls_dimension / ls_probe / ls_capability / ls_snapshot / ls_change
L5 人读      brief
```

视图：`v_latest_verify`、`v_anchor_now`、`v_recheck_open`、`v_ls_judgement`。

三个刻意的决定：

1. **血缘不合并**。`host` 是显式列。两条链头不同的哈希链就是两段历史，平均它等于造出第三段。
2. **时刻取自内容，不取 mtime**。`checked_at` 读 JSON 里的 `checked_at_local`；经过压缩包中转的文件带的是打包时间，不是测量时间。
3. **只追加**。所有业务插入都是 `ON CONFLICT DO NOTHING`：后来的巡检只能加读数，不能改写旧读数。

## 索引

| 索引 | 形式 | 回答什么 |
|---|---|---|
| `verify_run_problems` | 部分索引 `WHERE verdict='PROBLEMS'` | "哪几天红的"——索引体量跟红天数走，不跟总行数走 |
| `recheck_due` | 部分索引 `WHERE status IN ('OVERDUE','RECHECK_SOON')` | "接下来什么到期" |
| `anchor_line_heights` | `int[]` 上的 GIN | "哪个高度的区块被哪几条链承诺过"（`heights @> ARRAY[977354]`） |
| `ls_snapshot_detail` | `jsonb_path_ops` GIN | "哪些快照记下 stars = 468" |
| `anchor_line_time` | btree `INCLUDE (status, heights)` | 取最近 N 行不必回表 |
| `source_artifact` UNIQUE `(host, rel_path, sha256)` | 复合唯一 | 同一份字节不重复计数，字节变了才新增一行 |

演练读数：`verify_run_problems` 走 `Index Only Scan`（0.027 ms）、`recheck_due` 走 `Bitmap Index Scan`（0.084 ms）；33 行表上 `anchor_line_heights` **没有**被选中——33 行全表扫描本来就是正确答案，报告如实写着，没有拿索引冒充证明。

## 怎么跑

```bash
psql "$UIB_DSN" -f schema.sql
UIB_DSN="host=127.0.0.1 port=5432 dbname=uibc user=postgres password=***" \
  python load_evidence.py --root <导出目录> [--labels labels.json] \
                          [--briefs briefs] [--brief-host <标签>]
psql "$UIB_DSN" -f queries.sql
```

Python 依赖只有 `psycopg`（v3）。

## 如实标注

- schema 按 **OpenTenBase**（PostgreSQL 系、分布式）编写，实际演练在 **PostgreSQL 17.9**；本机尚未部署 OpenTenBase 实例，因此分片键（血缘表 `DISTRIBUTE BY HASH(host)`、台账表按 `entity_id`）是计划，不是实测。
- 部分索引与 GIN 是 PostgreSQL 常规能力，换目标版本后需各跑一次确认再依赖。
- 几百行的量级下规划器会选顺序扫描；这些索引是为几个月日更后的体量准备的，收益尚未测量。
- 库里存的是读数，包括 `PROBLEMS`。存下来的 `PROBLEMS` 是一条观察，不是对系统的结论；本目录自身不做任何主张。
