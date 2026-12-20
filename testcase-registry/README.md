# 测试用例库 · testcase-registry（受控仓闭环子集快照）

> 状态：**内部自跑（self-run）/ self-attested**。本目录是闸内离线备料 `testcase-registry-offline` 的闭环子集快照，
> 仅证明本轮离线备料可复跑；**不含第三方/外人实测**，不代表已外发、已公开或获独立背书。
> 本批次已于 2026-12-20 并入 `UIBC/uibc-core` main（#982）；对外主张仍须过保留门禁与逐件授权。

## 1. 纳入范围（闭环子集，2026-12-19 快照）

| 库 | 文件 | 条数 | 说明 |
|---|---|---|---|
| 用例主库 | `cases/local-core.jsonl` | 394 | 本地既有套件映射（crosswalk 29 / vectors 343 / failure 11 / fixtures 11） |
| 探针/判据库 | `probes/probes.jsonl` | 8 | 可执行检查脚本与判据族 |
| 预言机/期望值库 | `oracle/oracle.jsonl` | 30 | 钉版 outcome、预期判词、参考输出（PASS 10 / FAIL 20） |
| 失败码词典库 | `codes/codes.jsonl` | 38 | reason code 枚举、归属与三值口径 |
| 证据/回执索引 | `evidence/evidence-index.jsonl` | 4 类 | 只索引不复制原件 |
| 适配器注册表 | `adapters/adapters.jsonl` | 6 | 协议族/框架/注册表 parity 登记 |
| 环境与依赖矩阵 | `environments/environments.jsonl` | 9 | host-os/解释器/工具链/依赖 extras |
| 缺陷/回归库 | `defects/defects.jsonl` + `defects/coverage.jsonl` | 11 + 20 | 已知缺陷与覆盖矩阵（UNTESTED 不改判） |
| 术语/本体库 | `ontology/terms.jsonl` + `ontology/state-machine.jsonl` | 19 + 49 | 信任等级、状态机转移边 |
| 标准元数据库 | `standards/standards.jsonl` | 44 | 标准族登记；44/44 url/reachable/version/source_date/source_sha256 有值，`status=gap`（未做规范性对齐） |
| 候选区 | `inbox/neighbors.jsonl` + `inbox/competitors.jsonl` | 38 + 16 | 2026-12-20 复核后全部 `candidate_state=rejected`（rejected-for-promotion），保留作参照、不是主库用例 |
| schema / 枚举 | `schema/case-schema.json`、`enums.json` | — | 单条用例字段定义与冻结枚举 |

导出快照见 `exports/`（由 `tools/build_registry.py` 现读聚合；计数以脚本现读为准，不手编）。

## 2. 已放入快照、但未验证/未提升的材料

- **标准元数据 44 族**（`standards/standards.jsonl`）：`status=gap`（仍不是规范性对齐的 verified）；`reachability` 现为 **44 reachable / 0 unverified**，`url` / `version` / `source_date` / `source_sha256` 四字段现已全部有值（field_gap 全 0）。3 条 ISO 记录改用官方 IEC Webstore 页面（HTTP 200；iso.org 对脚本返回 403）：IEC 62304 Edition 1.0 (2006-05-09)、ISO 14971:2019 Edition 3.0 (2019-12-10)、ISO/IEC 42001:2023 Edition 1.0 (2023-12-18)。日期规范：`source_date_basis=publisher_page` 3 条、`work-prog timing (as imported)` 13 条、`retrieved` 28 条（后者是抓取日 2026-12-20，**不是发布日期**）。证据在 `standards/reachability-check-20261220.json`；29 条 `links.std_id` 只是能解析到对应待核记录，不是「已对齐」。
- **候选区 54 条**（邻紧标准 38 + 竞品 16）：2026-12-20 逐条复核后全部 `candidate_state=rejected`（`review_decision=rejected-for-promotion`），无 verdict/probe，保留作参考、不是主库用例。**候选不是主库用例**：经 schema/枚举/指纹/可复跑复核并提升后才进 `cases/local-core.jsonl`，编号 TC-NB-* / TC-CP-* 不占用主库 id。
- 离线互链对照（缺陷↔用例、夹具↔断言、预言机↔缺陷）为**离线候选台账**，须人工复核后才回填主库链接；本目录快照保留对照件，未视作已绑定结论。

## 3. 复跑回执与 AITB seal

- 本地复跑 21 条探针：PASS 18 / FAIL 3 / INCONCLUSIVE 0，探针行为全部一致；3 条 FAIL 为篡改包负向控制（按设计检出）。回执：`exports/rerun-results.json`。
- 向量逐例 probe：343 条 `TC-VEC-*` 已绑定对应 runner 的 `--case <id>` 命令，2026-12-20 本地逐条自跑 **343/343 exit 0**（self-run，非第三方）；这份逐条结果没有另存进 `exports/rerun-results.json`（那份仍只含上面的 21 条）。
- AITB（Assurance Instrument Test Bench）strict seal 全绿：`aitb_run=20261219T174952`，PASS 2 / FAIL 0 / SKIP 0 / BLOCKED 0；回执指针见 `exports/aitb-seal.json`。证据类别 `self-run`、关系 `internal`、运行者 `internal-self`。
- 一致性总检：错误 0、警告 1（仅剩 TC-VEC-017/018 上游重复 id，待回源核对）。标准库并入后，此前 29 条 std_id 待挂接警告清零（不是判作已核实）。

## 4. 复算方式

```bash
# 聚合 jsonl -> registry.json / cases.csv / MANIFEST
python tools/build_registry.py
# 一致性总检（悬空引用、指纹唯一、枚举合法、双向一致、计数现读）
python tools/audit_consistency.py
# seal 自检判据
python tools/seal_check.py
```

脚本均显式 `encoding='utf-8'`；判据在代码、不在清单。

## 5. 证据与表述纪律（硬规矩）

- 内部自检/维护者自测/干跑只记 `self-run`，**不得记为外人实测/独立验证**；第三方独立复核前结论只标 `self-attested`。
- 独立第三方验证数据齐备前，不使用"最先进 / 全面超越 / 整体领先 / 断崖式领先 / 排名"等绝对化或比较性主张；"超越竞品"仅作为内部对标目标，落到可逐条核验的断言覆盖与边界。
- 判词三值 + 跳过：PASS / FAIL / INCONCLUSIVE / SKIP；生命周期状态（CURRENT/CHANGED）是独立维度，不并入判词。
- 自动发现只进候选，不自动进主库；闸内提升须 owner/人工复核。

## 6. 边界声明

本目录不替代制造商/部署者的 QMS、验证计划与报告、风险分析活动；记录层验包器不承担这些活动。
夹具本身不是结论；未达到可执行条件的条目不凑成可执行用例（本轮：16 条 `not-applicable`，0 条 `gap`、0 条 `needs-classification`）。

## 7. AI / 请求者入口（只读，无需网络与账号）

- **一次读全**：`exports/registry.json` 的 `cases` 数组即 394 条主库（`meta.count` 可核对）；`exports/cases.csv` 是同一批的表格；`cases/local-core.jsonl` 是源文件，为什么是这些数可回看 `tools/build_registry.py`。
- **哪些能跑**：**378** 条有 `probe`（21 条旧的直接探针，带 `evidence.receipt_ref`；343 条向量用例各自绑定 `python tools/run_*.py --case <id>`；11 条 failure-corpus 绑定回归测试文件；3 条场景夹具绑定已有 probe）。余下 16 条 `strength=not-applicable` 没有 probe：8 条 crosswalk 是记录层范围外，8 条旧 UIBI 夹具是 v0.3 archive。**0 条 gap**。请按 `strength`、`probe`、`verdict_expect` 过滤，不要把 394 条全部当成已对外验证的断言。
- **看证据边界**：所有 `evidence.evidence_class` 都是 `self-run`、`relationship=internal`；`status` 为 `draft` 386 条、`deprecated` 8 条（归档夹具）。`exports/rerun-results.json` 有 21 条复跑结果（PASS 18 / FAIL 3，后者是篡改包负控）；本轮新增的 14 条 probe 已各自实跑通过，没有另存 receipt。
- **标准与补缺**：待核标准读 `standards/standards.jsonl`（44/44 reachable，status 仍是 gap；`source_date_basis=retrieved` 不是发布日期）；新候选进 `inbox/*.jsonl`，复核提升后才改 `cases/`；本轮 54 条已复核并全部拒绝提升（rejected-for-promotion）。
- **改数据后**：在 `testcase-registry/` 下跑 `python tools/build_registry.py`、`python tools/audit_consistency.py`、`python tools/seal_check.py`；要重建标准覆盖读 `python tools/build_standards_coverage.py`。不要手改 `exports/` 或 `MANIFEST.sha256`。
