# 候选区 inbox/

> 台子或他人使用时发现的**主库未覆盖用例**先落这里，不直接进主库。
> 自动发现 ≠ 自动放行：候选须过 schema/枚举/必填校验、指纹去重、归类建议与可复跑性检查，复核提升后才进入 `cases/` 主库。

## 条目格式

每行一条 JSON，字段同 `schema/case-schema.json`，另带候选元数据：

- `origin`：`bench-self-run` / `third-party-run` / `competitor` / `regulation-source` / `standard-source` / `other`
- `discovered_at`：UTC 时间 `YYYY-MM-DDTHH:MM:SSZ`
- `discovered_by`：发现者（外部跑件须留名，不得匿名记 external）
- `candidate_state`：`new` / `duplicate` / `needs-classification` / `promoted` / `rejected`

## 纪律

- 外部运行产出的候选，`evidence_class=third-party`、`relationship=external`；**不得**自动标成 `self-run` 通过。
- 自己或脚本"模拟外人"干跑只记 `self-run`，不得记外人实测。
- 无探针、预期判词不明的候选保持 `gap` / `needs-classification`，不凑成可执行用例。
- 提升为主库前，受控条目仍须随件登记哈希、台账行带 `aitb_run/aitb_receipt`；闸内不自动推送远端。
