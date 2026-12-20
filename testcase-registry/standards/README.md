# 标准元数据库 standards/

> 离线备料。把散在 crosswalk、对照备忘、邻紧候选里的法规/标准按**标准族**去重归集，登记版本、链接、依据类别、行业适配位与可达性；条款行留在用例主库，本库管"标准是什么、能否坐实"。

## 字段（standards.jsonl，一行一条）

- `std_id`：`STD-001` 起，稳定不复用。
- `org`：标准组织/法规来源（复用 `source_org` 枚举）。
- `title`：标准族名（如 21 CFR Part 11、EU MDR、IEC 62304、ISO 14971、NIST SP 800-53）。
- `url`：一手来源链接；`version` / `source_date` / `source_sha256`：版本、日期、工件摘要，未坐实则为 `null`。
- `source_date_basis`：`source_date` 的依据——`publisher_page`（出版方页面的日期）/ `work-prog timing (as imported)`（ITU work programme 的 planned timing）/ `retrieved`（页面没有可用日期，记抓取日 2026-12-20，**不是发布日期**）。
- `clauses`：该标准在库内映射到的条款行 ref 列表；`clause_count` 现读统计。
- `industries`：行业适配位（复用 `industry` 枚举）。
- `reachability`：`unverified`（未一手 fetch 坐实）/ `reachable` / `stale` / `unreachable`。
- `origin`：`local-crosswalk`（本地既有对照）/ `candidate-neighbor`（邻紧候选）。
- `status`：`draft` / `verified` / `gap`。

## 纪律

- 标准号/版本/URL/可达性须一手 fetch 坐实；旧快照数值作废，坐实前一律 `unverified`，不写已对齐、已兼容。
- 条款直达、版本时效是后续补强项；内部自定 TC 标 `INTERNAL`，不冒充外部标准。
- 多国法规适配位在此登记；行业映射可多标，未覆盖行业留空不猜。
