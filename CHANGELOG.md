## 0.5.10 — 2026-12-24（零代码改动：把派生件的版本戳对齐到 0.5.10）

- **为什么有这个版本（这是唯一理由，写清楚比藏起来好）**：0.5.9 的 sdist 里 `pyproject.toml`、`uibc_core/__init__.py`、`server.json` 已经是 `0.5.10`，而派生件（`conformance/oracle`、`examples/sample-package`、`sbom.spdx.json`、`conformance/MANIFEST.sha256`、`governance/reseal-run.json`）仍盖 `0.5.9`。后果是可复跑的：外人 `pip download uibc-core==0.5.9 --no-binary :all:`、解包、`pytest tests/test_release_identity.py` 会看到"包说 0.5.9、仓说 0.5.10"的红。0.5.10 只做一件事——按 0.5.10 的源重生成全部派生件并重封，使"解包即可跑绿"成立。
- **代码零改动**：`uibc_core/` 下除 `__init__.py` 的版本字面量外无一字节变化；判词语义、信封结构、封签格式、`min_verifier_version` 跟随 `__version__` 的规则都不动，故仍是 patch（`VERSIONING.md` §2）。
- **重建链（可逐条复跑）**：`examples/build_example.py` → `tools/oracle_check.py --emit conformance/oracle`（30 case，round-trip mismatches 0）→ `tools/gen-sbom.py`（180 文件）→ `tools/build_conformance_manifest.py`（888 文件）→ `tools/build_parity_table.py`（58 case）→ `tools/reseal.py --run`（`RESEAL OK: 8 step(s), 17 artefact(s)`）→ `tools/outsider_rerun.py --inventory-write/--run/--stamp`。
- **provenance 仍无，照旧写明**：本次仍用长期 API token 上传，`tools/check_pypi_provenance.py --pkg uibc-core --version 0.5.10` 预期报 `2 of 2 file(s) lack provenance`。

## 0.5.9 — 2026-12-23（修订版：两个哑入口 + 一处文档与现实不符）

- **发布事实（先写字节，因为读者先要的是字节和哈希）**：`uibc_core-0.5.9-py3-none-any.whl` **721,067 B** / `sha256:D1114729…DCDB`，`uibc_core-0.5.9.tar.gz` **7,769,282 B** / `sha256:B3F702B8…9985`；语料归档 `conformance/uibc-conformance-0.5.9.zip` **858,356 B** / `sha256:38a14042…C130`，pin 见 `anchors/pins/uibc-conformance-0.5.9.sha256`。发布记录七字段见 `docs/RELEASE-0.5.9.md`。
- **改了什么（只有一处代码）**：`uibc_core.mcp_server.main` 从"无参数、只读 stdin"改成有参数的入口。此前 `uibc-mcp --help` 与 `uibc-core --help` **退出 0 且零输出**——两个已安装的名字对"你是什么"这个问题答沉默。现在：`--help/-h` 打 USAGE 退 0；`--version` 打 `<prog> <version>` 退 0；未知参数打 stderr 退 2；stdin 是终端时退 2 而不是静默阻塞；管道一个字节都没给就关闭时打 stderr 退 **3**。stdout 始终只有 JSON-RPC 回复，传输不被日志污染。
- **为什么只升 patch**：`VERSIONING.md` §1 的五项协议元素（信封结构、逐项摘要链与根、封签格式与 `key_id` 派生、三值判词、缺必需元素必为 `INCONCLUSIVE` 的优先规则）一项未动，§2 允许 patch 改工具但**不得改判词**。改判词的是 `-02` 稿；把四道判词搬进包是 **0.6.0**；把三值改四值是 **major**（§2 明写"改判词语义＝major"）。三条线各自有名字，不挤在同一个号上。
- **语料没动的证据（逐成员比，不是声明）**：0.5.8 归档 462 个成员、0.5.9 归档 461 个，其中 **459 个逐字节相同**，不同的只有 `run.py` 与 `uibc_core.pyz`（带版本串），少掉的一个是 0.5.8 构建器多写的 `uibc_core.sha256` 边车。**case 文件零处不同。** 0.5.9 归档在空目录、`PYTHONPATH` 空、什么都没装的情况下实跑：`strict 58/58`、写出 `receipt.json`、退 0。
- **为什么 wheel 比 0.5.8 大 3.2 倍——这是本版真正修的东西**：PyPI 上的 0.5.8 与仓库里的 0.5.8 是**两棵树**（装到的 `cli.py` 868 行，仓内 2094 行），即 `docs/RESILIENCE.md` 的 `CORE-007` 一号两树，也正是 `docs/INVARIANTS.md` 不得不说"文档里这个开关不在你装的包里"的原因。0.5.9 让这个缺口按构造消失：装机实测 `uibc_core/cli.py` **2610 行**，与 `e529f7d` 上仓库的 `cli.py` 逐行同数。装到的就是发布记录点名的这棵树，不再靠一句注解圆场。
- **一处纠正（旧文本是错的，留着比删掉更危险）**：本文件与 `README.md` 原写"0.5.8 已构建并写 pin、未上传"。实测 PyPI 自 **2026-11-27 11:08:34Z** 起就有 0.5.8（wheel 226,567 B / `sha256:d8897a6b…f1cf`，sdist 4,411,257 B / `sha256:7b9cbc44…527d`，2026-12-23 由 JSON API 取）。0.5.7 才是那个"建了没发"的版本。GitHub release 仍是 draft 这件事与 PyPI 已上传是两件事，原句把两件事合成了一句，于是把真的说成假的。
- **provenance 仍然没有，照旧写清楚**：本次仍用长期 API token 上传（与 0.5.0–0.5.8 同），PyPI 上本仓仍无 trusted publisher 条目，故 0.5.9 两件产物**依旧无 attestation**；`tools/check_pypi_provenance.py --pkg uibc-core --version 0.5.9` 预期报 `2 of 2 file(s) lack provenance`。"已发布"不等于"已被证"，补它需要 PyPI 账号侧的发布者条目，不是代码能改的。
## 未发布 — 2026-12-20（AER-1 1.6.2：从 1.5.7 的 143 推进到当前 144/144）

- 按上游 corpus manifest 下载并逐文件核对 **73 文件 sha256**；`vector_count=144, check_count=147`，evaluated-set digest `sha256:90ad…305d`。两个独立工具（不 import `uibc_core`、不 import 发布方 runner）：`aer1_vector_replay.py` **49/49**、`aer1_receipt_verifier.py` **95/95**，合计 **144/144**。
- 修复三处：① Windows `open()` 未显式 `encoding="utf-8"` 会误解 `€ / \n / U+007F`，导致修正后的 `x-encoding-reference` 向量假红；② 1.6.2 新增的 `optional-inner-version` / `optional-inner-provenance` 表明 inner members 可选——单边缺失不再判 mismatch，只有两边都有且不等才红；③ verifier 写死 `94` 改为 `passed == total`，否则 1.6.2 是「95/95 却 exit 1」。
- 记录: `docs/AER1-REPLAY-1.6.2.md`；旧 1.5.7 记录保留。类级 crosswalk 仍是 1.5.7 的 33 COVERED + 1 PARTIAL，未把 144/144 冒称 full conformance。

## 未发布 — 2026-12-20（docker-verify base-pin 401：官方镜像缺 library/ 命名空间）

- **根因不是 Docker Hub 宕机，而是仓库名写短了**：`docker/base-image.pin` 的 pull reference 是 `python:3.13-slim-bookworm@sha256:…`；`check_base_image_pin.py` 把 `python` 原样用进了 token scope `repository:python:pull` 和 Registry 路径 `/v2/python/manifests/…`。Docker Hub 的官方镜像在 `library/python`，所以 Registry 回了 401 `authentication required`（错误 detail 里写的就是 `Name: python`）。
- 新增 `registry_repository(repo)`：无斜杠的官方名扩成 `library/<name>`，已带命名空间的 `org/tool` / `library/python` 原样；`_token` 与 manifest URL 都用它。新增两条单测（expansion + token scope）。
- 还需要 CI 的 `base-pin --registry` 实际确认该 digest 能解析（本机到 Docker Hub 的连接超时，无法本地证实）；这一步把“肯定是网络红”改成了可解释的请求错误，不再靠接受外部红。

## 未发布 — 2026-12-20（关闭 30 条 gap：14 条补 probe + 16 条 not-applicable/归档；54 候选复核）

- **14 条 gap 用例补上已有真实 probe**：11 条 failure-corpus（TC-FC-001…011）各绑定覆盖其回归的现有测试文件（`test_seal_v03.py` / `test_uibc_core.py` / `stress_test.py` / `test_certificate.py` / `test_quickstart.py` / `test_fixture_expectations.py` / `test_identity_in_lifecycle.py` / `test_field_coverage.py` / `test_compare_sut_results.py`）；3 条场景夹具绑定 `tools/probe_record_binding.py`、`tools/check_bid_vectors.py`、`tests/test_rec734_fixtures.py`。相关测试已实跑全过（99 passed, 1 skipped; rec734 7 passed）。
- **16 条改判 `strength=not-applicable`**（owner 同意）：8 条 crosswalk 是记录层范围外（保留边界说明与 `out-of-scope` tag）；8 条 v0.3 archive UIBI 夹具不再作为现行 verifier 覆盖（`status=deprecated`、`archived` tag）。没有加假 PASS probe，也不再计入 gap。
- 主库读数：有 probe **364 → 378 / 394**；strength: partial 373 / carried 5 / not-applicable 16 / **gap 0**；status: draft 386 / deprecated 8。`tests/test_testcase_registry.py` 同步。
- **54 条候选用 owner 同意口径处理**：全部有 `candidate_state=rejected`、`review_decision=rejected-for-promotion`；原因逐条写明「只有来源元数据，无断言/probe/verdict/fixture，不满足提升条件」。保留作参考，不冒充已提升用例。`inbox/README.md` 记录。

## 未发布 — 2026-12-20（standards 四个字段全补齐；44/44 reachable）

- **关闭最后 3 条 source_sha256 / reachability 缺口**：IEC 62304（STD-003）、ISO 14971:2019（STD-004）和 ISO/IEC 42001:2023（STD-044）改用官方 IEC Webstore 页面（HTTP 200），回填页面 sha256 与出版日期/版次。44/44 `reachable`、field_gap 全 0（url/version/source_date/source_sha256）。
- 补齐 15 条 `version`（eCFR current、EU 2017/745、NIST SP 800-53 Rev.5、内部 main snapshot、RFC 编号、DID 1.0 等）及 31 条 `source_date`。**日期来源分层**：3 条 publisher_page、13 条 ITU work-prog timing、28 条为抓取日 2026-12-20 并新增 `source_date_basis=retrieved`，明确不是发布日期。`status` 仍全部 `gap`：元数据有值 ≠ 条款规范性对齐 verified。

## 未发布 — 2026-12-20（ITU-T 13 条 work item 页面接入；URL gap 归零）

- **13 条 ITU-T under-study 工作项**（`X.crta` … `X.cramms`，STD-024–036）补了 ITU work programme 官方 URL（`wp_item.aspx?isn=…`），13/13 HTTP 200；`reachability=reachable`、`source_sha256` 回填页面 sha256。页面确认 `Status=Under study`、`Timing` 与现有 `source_date` 一致；页面 Version 为 `New` 的 12 条回填 `version=New`（STD-026 页面没有版本值，保持 null）。
- 现在 44/44 有 URL、**41 reachable / 3 unverified**（3 条 ISO 仍 403）；coverage: p1_url_ready 43 / p2_no_url 0；field gap: url 0 / version 15 / source_date 31 / source_sha256 3（之前 13 / 27 / 31 / 16）。work-programme 页面不是已发布 Recommendation，`status` 仍全部 `gap`；URL 可达仍不等于版本/日期/规范性对齐已核实。

## 未发布 — 2026-12-20（标准 URL 可达性第一手：28 reachable / 16 unverified）

- **对 31 条有 URL 的标准记录做了一次 HTTP GET**（timeout 25s，跟重定向）：28 条 200，3 条 ISO 页面 403。证据逐条写在 `testcase-registry/standards/reachability-check-20261220.json`（status/final_url/bytes/sha256/elapsed）；相应 28 条 `reachability` 从 `unverified` → `reachable`，`source_sha256` 回填为响应体 sha256。另为 8 条原本无 URL 的记录补了一手来源链接（RFC 8032/9162/9942/8785/9421/9530、W3C DID Core、ISO/IEC 42001）。`status` 仍全为 `gap`：**URL 可达不等于版本/日期/哈希已核实**；version 仍缺 27、source_date 31、url 13、source_sha256 16。
- `build_standards_coverage.py` 的 meta 增加 `reachability_counts` 并更新 note，指向该证据文件；README 的 44 条标准段落同步。`tests/test_testcase_registry.py` 改为接受 reachable/unverified 并要求恰好 28 reachable。

## 未发布 — 2026-12-20（343 条向量用例逐例可跑，不再只是目录行）

- **看门狗补上逐例入口**：`run_authority_age_vectors.py`、`run_authority_age_boundary.py`、`run_authority_quorum.py`、`run_tlog_inclusion.py` 都新增 `--case <id>`，单例命令仍按该 case 的 expected state 给退出码 0/非 0；原全量运行路径不变。
- **343 条 TC-VEC 都绑定 probe**：authority-age 12、authority-age-boundary 59、authority-quorum 24、tlog-inclusion 248，每条 `probe.cmd` 是 `python <runner> --case <id>`、`expect.exit=0`。2026-12-20 本机逐条自跑 **343/343 exit 0**（self-run，非第三方；未另存 rerun receipt）。有 probe 的用例从 21 → **364/394**；其余 30 条 gap 仍无。
- `tests/test_testcase_registry.py` 同步到 364 probe，并新增 `test_every_vector_case_has_one_scoped_probe`；README 的 AI/请求者入口改写为「21 条旧探针带 receipt、343 条逐例 runner、30 条 gap 无 probe」。

## 未发布 — 2026-12-20（走不进去的门：tamper 的 PROBLEM 仍是 rc=0，hook 跑的只是 44 条）

- **tamper 门在 PROBLEM 时仍退 0**：`tools/bundle_tamper_check.py` 的 `--check` / write 模式只在 stale 时退 1，`summary.state == PROBLEM`（例如 Node 不在 PATH 时 0/11 rejected）也照退 0；`reseal.py --run` 只看 rc，于是宣布 `RESEAL CONVERGED`。现在两种模式都在 `state != OK` 时退 1；`tests/test_bundle_tamper_exit.py` 用假 summary 覆盖两个分支和一个负控。
- **pre-push hook 不再假装是完整门**：旧 hook 只跑 `unittest tests.test_uibc_core`（44 条 / 3.6 s），CONTRIBUTING 却说它就是完整本地门。现在 hook 先跑 `tools/check_prepush_obligations.py`，再跑 `python -m pytest -q`；CONTRIBUTING 写明 hook 需 `git config core.hooksPath .githooks` 启用（新 clone 默认不启用），并写明 Node 在 PATH 是前置条件。`tests/test_pre_push_hook.py` 加一条守卫。
- **testcase-registry 快照有第一道回归门**：`tests/test_testcase_registry.py` 检查 21 条 MANIFEST hash、394 个唯一 case、21 个 probe / 31 个无 verdict / 30 个 gap 的读数、44 条 unverified standards 与 54 条候选，并在临时副本里证明 `build_registry.py` 幂等、audit 0 error / 1 warning、seal_check 过。`build_registry.py` 在 `standards/standards.jsonl` 不存在时不再重造 `exports/standards.json`（此前重跑会把 `e392528` 删掉的文件复活并改 MANIFEST）。
- **缺的库放进快照**：`testcase-registry/standards/` 放入 44 族（全 `reachability=unverified`、`status=gap`）与 `inbox/` 54 条候选（`needs-classification`、`strength=gap`，不是主库用例）；`exports/standards.json`、`exports/standards-coverage.json` 随之生成。29 条 std_id 待挂接警告清零（剩 1 条上游重复 id）；README 明说不等于已核实，并加了 AI/请求者只读入口。

## 未发布 — 2026-12-09（本仓那一行的"计数"是十二个提交前的，而 `--check` 不管它）

- **一条指向不存在的取证**：`docs/COMPETITOR-GATE-PARITY.md` 第三节把"RFC-011 本轮前没有公开实现"的证据指到 `docs/CODEC.md`；`git log --all -- docs/CODEC.md` 一条都没有——这个文件从来没有存在过。取证其实在 `docs/COMPETITOR-EVIDENCE.md` 的"附：RFC-011"一节（四个 code search 查询 `total_count` 全是 1、全站 `unitId bidDocument` 51 条只命中正文）。已改指过去，并且是在**生成器字符串**里改的，重渲染后文档与生成器不会再说两套话。
- **重渲染顺手暴露的第二个洞**：`docs/competitor-parity.json` 的 `ours` 块记的是 `commit fb727c69` 的读数（`code_files 2031 / test_files 284 / test_text_kb 1108`），而当前树是 `2495 / 419 / 1692`——十二个提交的漂移。分数 10/10 没变，所以 `--check` 一直说 `PARITY OK`：它只重算五维，不重算计数。
- **`--check` 现在重算计数**：新增"本仓计数现算"一条，五个字段（`code_files` / `test_files` / `test_text_kb` / `test_hits` / `nontest_hits`）任一与树现算不符即 `FAIL ... counts are stale (...): snapshot ..., tree now ... (re-run --render)`。`tests/test_ours_score.py` 新增第 6 条：把 `code_files` 加 100，`check()` 必须返回 1 并点名这个字段。
- **这条新门第一次跑就自己红了，红得有用**：`--run` 的四个步骤是在**没有 `.git` 的树副本**里跑的（`copy_tree` 按 `IGNORE` 排除 `.git`），我在副本里重算计数，`_git_head()` 返回 `unknown`，`--check` 于是判红——`FAIL parity rc=1`。也就是说这条门在克隆里成立、在副本里成立不了。改法是让它说清楚：SKIP counts: this copy has no .git, only a clone can recompute them，而不是在没法算的地方假装算过。同一轮顺手发现一致性的第二层：快照里本仓那一行的 `commit` 一变，`docs/refs-report.json` 覆盖的引用集就不再等于快照——`tools/refs_check.py --run` 重跑 42 条引用，0 条死链，本仓旧名 `zhaoxinghua09-cell/uibc-core` 301 到 `UIBC/uibc-core`（新名 200）。
- **两条口径能在 CI 上红，是因为它们量的是我的磁盘**：`--check` 加的计数一上 CI 就 `test_clean_tree_passes` 红——`code_files` 快照 2495、干净检出 2494。差的那一个不是代码，是 `.pytest_cache/README.md`：`survey_tree()` 按磁盘走，`CODELIKE` 里含 `.md`，于是本地跑过一次测试就把读数顶上去。改法：`build_ours()` 与 `--check` 都只数 `git ls-files -z` 给出的路径（用 `-z` 是因为不带它 git 会把中文文件名转义成 C 字面，`docs/LGD-MedAI_问题应对手册.md` 这类名字会被集合悄悄丢掉，实测 2492 vs 2494）；`SKIP_DIRS` 另加 `.pytest_cache`/`.ruff_cache`/`.mypy_cache`/`__pycache__`。重算后 2495 是干净检出也能得到的数。
- **引用不能指向还没推的提交**：本仓那一行的 `commit` 原先取 `HEAD`，于是本地提交 `d3cd521` 在 `refs_check --run` 里是 **404**（引用集里出现一条死链）。改成优先 `origin/main`、只在没有远端时退回 `HEAD`：`commit` 现在指已推送的提交（实测 `23d95b3b` 在新名下 200）。
- **读数不能以自己为输入**：计数门一上 CI 又红，这次是 `property_based` 快照 14、树 13。差额不在代码里——`docs/competitor-parity.json` 与 `docs/COMPETITOR-GATE-PARITY.md` 都写着上一次的计数，而它们自己也在被数的集合里，于是每次重渲染都在拿上一次的读数当输入，同一棵树能给出 14 和 13。改法：这四张发布表（`.md`/`.json`/`.svg`/`parity-board.html`）从本仓那一行的测量集里剔除（`SELF_OUTPUTS`），并加一条测试证明剔除真的起作用（带发布表 2495 / 不带 2493，`nontest_hits` 必须不同）。竞品行不受影响：这些路径只属于本仓。剔除后连续两次渲染逐字节相同。
- **引用的提交必须是装着这棵树的那个提交**：`ours.commit` 取 `origin/main`，而本行是在合并前的树上量的，于是读者按 `commit` 取到的树比被量的树少 13 个文件。合并前这个提交并不存在，只能引用"最近的已推提交"；合并后重渲染一次，`commit` 就落到真正装着这棵树的合并提交上（计数不变，因为树没变）。
- **CRLF 的代价说清楚**：这四份生成物（`docs/COMPETITOR-GATE-PARITY.md`、`.svg`、`docs/competitor-parity.json`、`docs/parity-board.html`）在仓里是 CRLF。直接 `--render` 会把整文件 LF 化（上一次假 diff 2851 行）。这次先渲染、再按字节把 LF 还原成 CRLF，diff 收敛到 `docs/COMPETITOR-GATE-PARITY.md` 3 行、`docs/competitor-parity.json` 26 行，`svg` 与 `parity-board.html` **零字节变化**——说明还原是无损的，也说明以后的渲染改动可以按这个办法做。

## 未发布 — 2026-12-09（读者那页的"自检"原先只查形状，现在查什么就说什么）

- **实测发现的谎话**：`node tools/board_check.js docs/OUTSIDER-BOARD.html` 在 main 上返回 `1`（判器写死只认 `#sc` 和行数），而把读者页自己的脚本单独跑起来，它打印 `SELF-CHECK PASS: three digests, 2969 files, 4 steps, 10 gates`。于是做了一件更不客气的事：把 `tree_sha256` 里**一个十六进制字符**改掉，页面**仍然说 PASS**——因为那三条"digest"它只匹配 `/^[0-9a-f]{64}$/`，验的是长度和字符集，不是值。读者页是唯一对外公示的看板，"three digests"四个字读起来像"三个摘要都对上了"。
- **判器改成页面上报**：`tools/board_check.js` 不再写死 `#sc` / `rows`，改成"页面自己的脚本把哪个元素填成 `SELF-CHECK` 开头的行，那个元素就是判词"，并要求**恰好一处**（两处即两套判据、谁也不权威）。同一支命令现在对两页都适用：`docs/parity-board.html` → `rows=42, verdict=sc, rc=0`；`docs/OUTSIDER-BOARD.html` → `verdict=verdict, rc=0`。退出码补成六档（`0` 通过 / `1` 页面判自己错 / `2` 行数不符 / `3` 有外链 / `4` 缺快照或脚本 / `5` 页面根本不自检）。
- **页面改成查能查的**：新增"三条摘要互不相同"和"步骤必须四条"两条断言；判词改为 `SELF-CHECK PASS: three digests in 64-hex shape and mutually distinct, ...`——它没有文件可哈希，就不说"验过摘要"，只说"形状对、且互不相同"。改一个字符仍不会被它发现，这一句现在写明了。
- **测试证明它能失败**：新增 `tests/test_board_selfchecks.py`（7 条）：两页各自 `rc=0`；把 `content_lf_sha256` 抄成 `content_sha256` → `rc=1`（新增的重复摘要检查真能拦）；把某一步 `rc` 改成 `1` → `rc=1` 并指出哪一步；造一页"自己说 PASS 但只渲染 2 行" → `rc=2`；无判词元素 → `rc=5`；加一条外链 → `rc=3`；去掉快照 → `rc=4`。
## 未发布 — 2026-12-19（#807：跟踪文本统一 LF，固定证据保持字节）

- **行尾基线**：当前 main 上 3,412 个跟踪文件中，`conformance/` 外有 111 个未受 `-text` 保护、未被二进制后缀跳过的文本文件 blob 仍为 CRLF；`conformance/` 的 4 个固定字节文本与 `tests/fixtures/anchor/` 的 2 个 `-text` 令牌前像保留原字节。逐文件分类在任务的 reports/UIBC-807-LINE-ENDINGS-CLASSIFICATION-20261219.json。
- **改动**：这 111 个文件仅把 CRLF 转成 LF，`git diff --ignore-cr-at-eol` 为空，证明无内容改动。`.gitattributes` 追加 `CITATION.cff text eol=lf`、`CITATION.bib text eol=lf`，不再依赖 `text=auto` 猜。
- **门禁**：新增 `tests/test_line_endings.py`，遍历 `git ls-files`，任何非 `conformance/`、非 `-text`、非二进制后缀的跟踪文本带 CRLF 就报出文件名；并断言两个 CITATION 文件显式声明 `eol: lf`。
- **回执**：`tools/outsider_rerun.py` 的 `GENERATED` 增 `governance/five-minute.json`：其 `as_of` 与每项 `seconds` 是测量机器的时钟；七项读数仍由 `tests/test_five_minute_check.py` 断言，判据不放宽。交付单据仍保留时间字段，只是不被树摘要/ outsiders receipt 覆盖。
- **顺序**：提交内容 → `--inventory-write`（如有增删文件）→ `--run` → `--stamp` → `render_outsider_board --write` → 提交 receipt/digest/proof/page/board → `--check`。本分支基于 main d44f11c6，不混入 #756 的 canonical digest 改造；合并排序时后到的一方需按其分支重新生成派生件。
## 未发布 — 2026-12-19（#756：被 OTS 证明的字节不再含墙钟和耗时）

- **问题**：`docs/outsider-rerun-receipt.json` 里的 `generated_at`、每步 `seconds` 和 `tail` 是观测数据；同一棵树重跑两次，测量相同但原始文件字节不同，因而被 `.ots` 证明的原始回执不能由重跑复现。修复把两类字节分开：完整原始回执照旧保留全部可读字段；新增 `docs/outsider-rerun-receipt.digest`（一行 canonical digest），只对回执去掉 `generated_at`、每步仅保留 `step/rc/ok/stdout_sha256` 后的规范 JSON 取 sha256。
- **证明对象迁移**：`--run` 写回执时同步写 canonical digest；`--stamp` 只把 digest 文件提交给 OpenTimestamps，证明写到 `docs/outsider-rerun-receipt.digest.ots`；`--check` 重算 canonical digest 文件的 sha256 并核对证明。旧版对易变原始 JSON 盖的 `docs/outsider-rerun-receipt.json.ots` 退役删除，旧值保留在 git 历史，`--restamp` 仍需显式才替换带区块的证明。
- **回归**：`tests/test_receipt_canonical_digest.py` 证明同一测量、不同墙钟/耗时/尾行/解释器路径的 canonical digest 一致；`tree_sha256`、`content_lf_sha256`、步骤 `rc/ok` 或 `stdout_sha256` 任一变化则摘要必变。`tests/test_outsider_stamp_guard.py` 与 `tests/test_stamp_refuses_stale_proof.py` 更新为以 canonical digest 文件为证明对象，保留非零退出、foreign proof 和区块保护。
## 未发布 — 2026-12-19（#580：交付渠道是来源，不是内容失败）

- **问题**：同内容的交付物只因生成回执的机器有没有 `.git`，`--check` 就打印 `FAIL DELIVERY ... receipt names delivery '...', this tree is another one`。虽然退出码已经是 0，但把来源渠道差异写成了失败，与 `content_lf_sha256` 已确认内容一致相矛盾；外部读者按文字判断会以为字节损坏。
- **改动**：`tools/outsider_rerun.py` 的 `check()` 不再把 delivery-only 差异塞进 `fails`；改为打印 `NOTE DELIVERY: ... content identity agrees ... provenance, not a content failure`。`VERDICT: DELIVERY MATCH` 现在明确写出 receipt channel 与 current channel。严格摘要完全匹配但渠道标签不同的情况在 `OUTSIDER OK` 后追加 `NOTE: delivery provenance differs ...`，内容身份仍按摘要判定。
- **边界**：不改 `--run` 写入的 `delivery` provenance 标签，不改 `content_sha256` / `content_lf_sha256` / 树摘要的算法，不放宽任何真实内容漂移；负向篡改（内容字节变化）仍是 FAIL。测试 `test_a_delivery_difference_is_named_and_not_called_a_blood_edit` 增加断言：不得出现 `FAIL DELIVERY`，必须说明 provenance 与 channel。
## 未发布 — 2026-12-19（#911：gate 四态、退出码与单密钥轮换限制写全）

- 新增 `docs/assurance/FOUR-DECISION-VALUES.md`：按 `uibc_core/gate.py` 与 CLI help 写明 `ALLOW`/`ALLOW_DISPUTED`/`DENY`/`HOLD`、退出码 `0/0/2/3`、`HOLD` 的触发条件（无覆盖、过期、畸形或不可验签的撤销/覆盖、dispute 不可判定等）、`--coverage-max-age` 单位是**秒**，以及单 owner key 没有 key set/epoch，跨 epoch 撤销只能 `HOLD + UNVERIFIABLE`，需重配验签者。
- 更正 `docs/assurance/ADMISSION.md` 的两值叙述与 `DENY` 退出码：实际是四态，`DENY` 为 2、`HOLD` 为 3，`ALLOW` 与 `ALLOW_DISPUTED` 同为 0、由 receipt 的 `decision` 区分；并链接新页。
- 撤回 `docs/assurance/DECISION-RECEIPT.md` 中英文页里“对手完全没有”的不可验证比较说法；保留“钉住 overlay digest 让 PASS→DENY 可复算”的技术论点。新页同时引用公开的相邻工作 `draft-sirkkavaara-vaara-receipt` 与 `draft-romo-scitt-agentic-commerce-receipts-00`。未改 gate 逻辑/接口，仅文档口径、无新增认证或独立性声明。
## 未发布 — 2026-12-19（#958：tests/subprocess 编码棘轮，210 → 196）

- 新增 `tools/assert_test_encoding.py`：AST 扫描 `subprocess.run/call/check_call/check_output/Popen` 的 `text=True`/`universal_newlines=True` 且无 `encoding=`（或显式 `encoding=None`）调用；支持 `--max` 预算、`--fail-on-findings`、`--json`。在 main d44f11c6 上实算 `tests/` 为 **210 调用 / 103 文件**，全仓为 329 / 183（与 issue #958 的 329 基线一致）。
- 先修最高欠债的 `tests/test_portability.py` 全部 14 处 `subprocess.run(..., text=True)`，加显式 `encoding="utf-8"`；`pytest tests/test_portability.py` 43 passed / 1 warning（该模块的 tamper 测试依赖 PATH 上有真实 Node 与 git，单独首跑曾因环境路径不稳后重跑通过；最终全套 43 通过）。
- CI `lint` 作业新增 `python tools/assert_test_encoding.py --max 196`：当前预算 196 调用 / 102 文件，新增无 encoding 的 text-mode 调用超过预算即红；预算只能随清理下降，到 0 时去掉 `--max` 并改为 `--fail-on-findings`。
- 新增 `tests/test_assert_test_encoding.py`：检测 `text=True`、`universal_newlines=True`、`subprocess as sp`、`from subprocess import check_output`，忽略显式 encoding 与 `text=False`；验证预算 1 拒绝 2 调用、预算 2 通过；并断言当前仓库测试基线为 196。
- 边界：只处理 text-mode 且无 encoding 的测试调用，不改被测协议逻辑；`tools/` 下 119 处同类欠债不在本棘轮范围内，未声称已清零。二进制调用、显式 encoding 的调用不受影响。
## 未发布 — 2026-12-19（S19：被拒包不得写高水位，既有标记不得被不可定位的头覆盖）

- **修复 S19 / `uibc_core.verify`**：S19 原来在 S5/S6 和最终聚合之前就调用 `freshness.record`，导致最终结果为 FAIL 的包也会成为 "last accepted observation"。现在只在所有其他终态检查（除 S19 外的 S0–S18 等）均为 PASS 后写基线；首次观察仍然会写基线（S19 报 INCONCLUSIVE，下一次同头才 PASS），这正是规范 §7.6 的 trust-on-first-use。被拒绝的包不再占用标记，下一次合法包能正常 bootstrap。
- **`freshness.record` 防覆盖**：对已有 subject 的 marker，先调用 `evaluate`；只有同 head 或可定位的合法推进（更高 sequence，`prev_head` 匹配若提供）才允许替换。不同头无 sequence、sequence 回退、同 sequence 不同 head、`prev_head` 不匹配均抛 `ValueError`，磁盘上的旧 head 保持不变；`Busy` 仍表示并发锁。`record` 新增可选 `prev_head` 参数并透传 verify 的值。
- **回归**：`tests/test_freshness.py` 增至 18 条：新增拒绝覆盖不可定位/回退/分叉 head，以及“被拒绝包不写基线 → 合法包首次 INCONCLUSIVE 并写入 → 第二次 PASS”。`python -X utf8 -m pytest -q tests/test_freshness.py` → 18 passed。
- **边界**：只改 S19 本地 freshness 状态机/verify 调用顺序，不改包格式、验签或判定枚举；高水位仍是本地 replay marker，不等于 rollback/freeze 保护。该分支基于 main d44f11c6，未推 main、未发布版本、未关闭 issue。
