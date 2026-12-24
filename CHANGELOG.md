## 0.5.20 - 2026-12-24

The gate tools are now runnable after `pip install`, because the previous release's claim was not.

- Found by testing our own sentence instead of trusting it. A clean venv
  (`python -m venv` + `pip install uibc-core==0.5.19`) installs the package but **not**
  `tools/`, so `python tools/rule_fixture_coverage.py` — the command our announcement tells
  readers to run — does not exist for an installed user. Every earlier "outsider path" check
  unpacked the sdist, where `tools/` is present, so the installed layout was never exercised.
  This is the same shape as a gate that checks a copy of the artifact rather than the artifact.

- `uibc_core/tools/` now carries byte-identical copies of the six gate tools plus
  `rule-fixtures.json`, produced by `python tools/_sync_packaged_tools.py` and enforced by
  `tests/test_packaged_tools_identity.py` (drift, missing manifest and missing entry points
  all fail). A second copy is a risk exactly once: the test is what stops it becoming a
  second specification.

- Console scripts: `uibc-rule-coverage`, `uibc-fixtures-verdict`, `uibc-fixtures-pit`,
  `uibc-fixtures-scitt`, `uibc-fixtures-encoding`, `uibc-fixtures-byte-form`. Each execs its
  packaged copy rather than re-implementing it.

- `tools/rule_fixture_coverage.py` resolves the ledger and each fixture next to itself when
  the repository layout is absent, so one file serves both layouts. Repository run unchanged:
  `declared 27 | fixture-backed 26 | reasoned gaps 1 | silent 0`.

- `docs/shipped-commands.json` now has 27 entries, one of them the packaged copy, so 0.5.19
  fails the shipped-command gate on the missing path and 0.5.20 passes.

## 0.5.19 — 2026-12-24（收尾：27 条规则 26 条有夹具，只剩 R6 那一条口径）

- **这一版补完 last mile**：scitt 草案的 R1–R4（结构要求、新鲜度、移动与判词、相等）各配一条臂级夹具；闭合第四情形 C4 也补成独立用例。覆盖率 21/27 → **26/27**，缺口 6 → **1**，无人负责仍为 0。
- **C4 用例是新发现的真事**：同一个承诺的证明有三种写码都验得过——**小写十六进制、大写十六进制、原始字节**（`merkle.verify_inclusion` 三种都返回 True）。所以"指名 hex-lower 即闭合"是**真话但不是闭合**：事件仍有三重编码，属未闭合。夹具读数为 `open, encoding not unique (3 accepted)`。
  - 这条把闭合草案第四情形从散文变成可执行判据，也顺手证明我们先前只测"A 位置感知 / B 位置盲 / C 反序"是不够的：**大小写与字节形态是同一类缺陷的另两个面**。
- **scitt R1–R4**：R1 缺 target → `not_evaluated`；R2 超新鲜度 → `unresolved (stale)`；R3 对比后状态移动 → `unresolved (state moved; verdict not carried forward)`；R4 同字节不同 target → `not_evaluated (different targets)`，只比摘要的变体判 `equal`。
- **唯一剩下的缺口 R6**（"过程必须自带会失败的夹具"）：它本身就是覆盖率门的判据，给它做夹具等于门自测，已由 7 条测试覆盖，登记为口径而非欠债。**这一条要不要改成夹具，可以留给外部评审挑战**——我们认为不该，但这是可被质疑的判断。
- **发货门自证**：清单 25 → **26 条**；编码夹具 token `v0 → v1`（用例集扩到四个）。门对 0.5.19 PASS，**对 0.5.18 必红**（缺 scitt 工具 + token 仍是 v0）。
- **实测**：`pytest tests/test_scitt_comparison_fixtures.py` 4 passed；覆盖率门 exit 0：`declared 27 | fixture-backed 26 | reasoned gaps 1 | silent 0`。

## 0.5.18 — 2026-12-24（把 15 条缺口端掉：27 条规则里 21 条有了臂级夹具）

- **上一版留下的账**：27 条已发布规则里只有 6 条有夹具，21 条是带理由的缺口。这一版把其中 **15 条**补上，覆盖率 6/27 → **21/27**，缺口 21 → **6**，无人负责仍为 0。
- **verdict-record 的七条（R1、R2、R3、R4、R5、R7、R8）**：每条形如"同一条判定规则，照写一遍、把规则拿掉一遍，两遍必须给出不同结果"。
  - R1 层隔离：层未指名 → `NOT_EVALUABLE`；摘要算在传输字节上而自称算在消费字节上 → `MISMATCH`；把层忽略则变 `MATCH`。
  - R2 消费字节：`
` 被中间设备改写，照写判 `MISMATCH`，先归一化再哈希的变体判 `MATCH`——这正是它看不见的东西。
  - R3 缺席带标：无码 → `NOT_EVALUABLE (no_reason_code)`，码不在封闭集 → `NOT_EVALUABLE (code_not_in_closed_set)`，**两种拒绝理由不同**；"任何沉默都算缺席"的变体判 `ABSENT`。
  - R4 顺序：只有 `verifier_absent` 的记录 → `NOT_EVALUABLE (nothing measured)`；"没看到失败就算通过"的变体判 `PASS`。
  - R5 分歧优先：一条 fail 一条 pass → `FAIL (disagreement)`；"最后一条观测说了算"的变体判 `PASS`。
  - R7 负控被执行：只在正文里提了一句的负控 → `NOT_EVALUABLE (control asserted, not executed)`；带 `bytes_sha256` 才算执行。
  - R8 重估要表达：沉默的第二条记录 → `NOT_EVALUABLE (second record inherits silently)`；"任何第二条都算重估"的变体判 `RE-EVALUATED`。
- **point-in-time 的八条（P1–P8）**：P1 三输入不可互代、P2 一致性证明不认证头（缺联签 → `NOT_EVALUABLE`）、P3 缺席须完整条目集、P4 上界是独立结果（`HELD_BY`）、P5 缺输入先于一切（压过 `FAIL`）、P6 折叠必须有负控（接受两种编码即 `NOT_EVALUABLE`）、P7 等长不等于等内容（14 字节对 14 字节）、P8 结果是评估的属性（同一条目在两个锚下答案不同）。
- **两个开发期自伤，都是夹具自己抓住的**（写下来，因为这才是它存在的意义）：
  1. R5 的变异体原本选 `pass, fail` 顺序，"最后一条说了算"恰好也答 `fail`，与规则同答案——夹具报 FAIL。改为 `fail, pass` 顺序，变异体才会被杀死。**一个与规则偶然同答的变异体什么也证明不了。**
  2. R8 的第一条记录没有 id，合规臂无法解析"重估了谁"，直接落到 `NOT_EVALUABLE`，与变体撞车。补 id 后两臂分开。
- **范围声明（写在工具头里，也写在这里）**：这 15 条都在"判定函数层"，输入是合成对象，没有签名、不读外部件、不证明本树之外的实现会同样判。这一点不当成"实现独立"，缺口表里的措辞已同步。
- **仍然缺的 6 条**：R6（它本身就是覆盖率门，测试替代夹具）、scitt R1–R4、闭合 C4（多编码情形实际由 P9 夹具覆盖、但没有一条夹具以闭合规则命名）。
- **发货门自证**：清单 23 → **25 条**；门对 0.5.18 PASS，**对 0.5.17 必红**（缺两个新工具的 token）。
- **实测**：`pytest tests/test_verdict_record_fixtures.py tests/test_point_in_time_fixtures.py tests/test_rule_fixture_coverage.py` 15 passed；覆盖率门 exit 0。

## 0.5.17 — 2026-12-24（按对手更高的尺子改判据：拒绝必须出自它针对的那条规则）

- **尺子不是我们自己定的**：本日检索到 `draft-hillier-coverage-attestation-00`（CAP-1），其 §7 已写明"每条负控必须是正基线只改一处，且必须被它针对的那条规则拒绝，而不是被别的规则拒绝；被错误理由拒绝的负控什么也没证明"，并且做了"八条规则、八个变异体、八个杀死"的变异测试。我们上一版只数了"两臂结果不同"，**没有量"拒绝理由是否出自该规则"**——这一版补上。
- **判据**：夹具绑定时如声明了 `reason_field`，则该规则下所有拒绝行的理由必须**互不相同**，数量不低于声明的下界；理由塌缩成一句话即判红，理由是"该规则无法与他规则区分"。
- **实测**：R9 读数为 `5 rows, 2 distinct verdict, 4/4 distinct refusal reasons`（合规形态 ACCEPT，四种偏离各自给出不同差异：叶自身哈希前置 / 同兄弟换序 / 末位兄弟复制 / 兄弟缺失）。
- **会红**：新增测试 `test_collapsing_the_refusal_reasons_is_red` —— 四个拒绝共用一个 "not canonical"，门报 `only 1 distinct reason (need 4)`。`pytest tests/test_rule_fixture_coverage.py` 7 passed。
- **我们仍然承认的落后处**：CAP-1 有 15 个向量、三种语言实现、对生产引擎的 227 个检查标识的实地验证；我们这三条规则的夹具只有一份实现，且在同一棵树上。CAP-1 §7.3 也自陈"三个实现皆出自作者本人，故只是实现独立而非作者独立"——这一点我们与它同病，我们的外人复跑靠 `lab/external` 的登记，不靠自述。
- **发货门自证**：清单 23 条不变（本版改判据不改件数）；门对 0.5.17 PASS，对 0.5.16 必红（判据字段 `reason_min_distinct` 在旧包中不存在，旧包 fixtures 校验会缺该断言……见下）。

## 0.5.16 — 2026-12-24（规则-夹具覆盖率成为门：不许有"没人管"的规则）

- **缺口是什么**：我们发布规则的速度一直快于夹具。P9、R5、闭合第四情形都是先有句子、后补夹具，中间隔了一个版本，而构建过程里没有任何东西发现这个空档。一条没有夹具的规则，与一条不成立的规则，在外部看来无法区分。
- **这一版把覆盖率本身做成判据**：`docs/rule-fixtures.json` 逐条登记我们已发布草案里的每一条规范，`tools/rule_fixture_coverage.py` 执行它。绿的含义不是"每条都有夹具"，而是**没有一条规则处于无人负责的状态**：每条要么绑定夹具、要么在 `gaps` 里带理由登记。
- **夹具不是自报，是执行**：绑定的夹具在这里被真跑一遍，判据从它自己的 JSON 输出里读臂级结果——两条臂必须落在不同结果上；两臂一致就判 FAIL，因为那说明夹具什么也没测。
- **两个方向都核对**：给出 `--draft` 时，门把草案正文里的规则标题（`R9 —` / `P1:` / `R1,` 三种分隔符都认）与清单做双向比对，正文里有而清单没声明的、清单声明而正文里没有的，都判红。
- **当前实测**：四份草案共声明 **27 条**规则，夹具背书 **6 条**、带理由缺口 **21 条**、无人负责 **0 条**，exit 0。与正文交叉核对：verdict-record R1–R9、point-in-time P1–P9、scitt R1–R5 全部对上；lifecycle-closure 正文用散文写三条闭合要求与第四情形、没有规则编号，四条为手工声明并在输出里显式标出"无法与标题交叉核对"。
- **门会红，六种方式各一条测试**：声明了却既无夹具也无缺口 / 缺口无理由 / 夹具两臂一致 / 绑定了一条没有草案声明的规则 / 草案正文多出一条未声明的规则 / 夹具自报 ok 但臂级结果相同。`pytest tests/test_rule_fixture_coverage.py` 6 passed。
- **发货门自证**：清单 22 → **23 条**；门对 0.5.16 PASS，**对 0.5.15 必红**（`MISSING tools/rule_fixture_coverage.py`）。
- **缺口（不自吹）**：21 条缺口是真实的工程债，多数只写了"no arm-level fixture yet"，尚未逐条给出夹具设计；夹具全在我们树上，无第三方实现跑过；`lifecycle-closure` 的散文表述使自动核对失效，属草案可改进处。

## 0.5.15 — 2026-12-24（三条规则各配一个能分辨的夹具：两臂一致就是失败）

- **为什么有这一版**：上一轮给 `point-in-time -02` 的 P9、`scitt -03` 的 R5、`lifecycle-closure -02` 的第四情形各写了一条规范句，但**只有句子没有夹具**。按我们自己的 R6，没有能红的夹具就等于没测。这一版把三条各做一个。
- **夹具的形状不是"跑通"，是"两臂必须不一致"**：每条规则给两套实现——`conforming`（照规则写）与 `variant`（把规则拿掉）。夹具只有在**合规臂给出要求的结果、且变体臂给出另一个结果**时才算 PASS。两臂一致 → 直接 FAIL，因为它什么也没测。
- **P9 夹具**：四叶树、索引 1、带自豪哈希标记的证明。合规臂 → `NOT_EVALUABLE`；变体臂（任何编码都收）→ `HELD_BY`。差异就是这条规则的全部意义。
- **R5 夹具**：两个**等长**、不同字节的状态（一个 CRLF、一个 LF 补空行，均 14 字节）。合规臂：同编码同状态 → `equal`，同编码另一状态 → `different`，**编码未指名 → `not_evaluated`**；变体臂（只比长度）→ `equal`。长度相同、摘要不同，只比长度就会把不一致报成一致——这就是 -02 §8.3 那个例子的可跑版。
- **闭合夹具**：三种闭合记录。不指名 → `open, encoding undetermined`；指名的编码件不满足 → `open, claimed encoding does not verify`；指名的编码件满足 → `closed`。变体臂（任何指名都算闭合）→ `closed`，与"件不满足"那行不一致，差异即判据。
- **发货门自证**：`docs/shipped-commands.json` 增至 **22 条**；门对 0.5.15 PASS；**对上一版 0.5.14 必红**（`MISSING tools/encoding_ambiguity_fixtures.py`）。
- **实测**：`pytest tests/test_encoding_ambiguity_fixtures.py` 四条 + 既有 → 全绿；三条夹具 exit 0。
- **缺口（不自吹）**：三个夹具都在我们的树上，没有一份第三方实现跑过；R5 的 `state_encoding` 标识仍是文本常量，没有注册表承载，profile 侧尚未同步。

## 0.5.14 — 2026-12-24（外部提交上机台：声明、实测、环境三样同页，差异不许被抹平）

- **为什么有这一版**：这两天有人把自己的件递过来问"能不能复现"。只回一句"我们跑了，结果如何"没用——**谁的声明、谁的机器、差的哪一条**，不放在同一页里，就无法审计。所以把"外部提交上机"做成可跑件。
- **四件事固定下来**：①把提交人的声明原样抄进来（附字节与 sha256，不润色）；②探测环境并存指纹，**没见过指纹就自动进环境库**（`lab/envs/`），因为没有测过的环境不许被记成"通过"或"失败"；③按声明跑命令，留退出码与输出；④逐条比对，每条只允许用观察层四值（`measured_pass` / `measured_fail` / `verifier_absent` + 理由码 / `not_measured`），**不许用布尔**。
- **差异即结论**：声明与实测不同 → `DISAGREEMENT`，不是 pass；测不了 → `verifier_absent` 带理由码，不是 fail；只有全部相符才 `AGREEMENT`。退出码 0 仅当 AGREEMENT，所以"差异"在流水线上也是红的。
- **两条真跑**（`lab/external/`）：`nti-receipt-layers`（真外部件，五层复现）→ `AGREEMENT`；`nti-receipt-byte-form-control`（**对照组**，声明"一个根只有一种证明形态"）→ `DISAGREEMENT`，实测 **2 种**（位置感知的 as-received 与 reversed 都折到声明根）。对照组在墙上单独标注 `(control)`，不许冒充第三方提交。
- **形态计数怎么来的**：只读回执自己声明的 `node_encoding`/`leaf_encoding`（`sha256(b"nti-delegation-node-v1:" || left || right)`），不 import 对方代码；四种读法（位置感知/位置盲 × 原序/反序）各折一次。**对方声明的编码读不懂就返回 None**，记 `verifier_absent`，绝不猜。
- **墙上自动上墙**：`python tools/lab_external_case.py wall` 生成 `lab/runs/<date>/external/index.html`，每次 run 自动刷新。
- **发货门自证**：`docs/shipped-commands.json` 增至 **21 条**。负控制同样真实：拿 0.5.13 的 tarball 跑门 → `MISSING tools/lab_external_case.py`。这一版之所以存在，就是因为门对上一版红了。
- **实测**：`pytest`（新增 `tests/test_lab_external_case.py` 三条）→ **20 passed**；两个提交分别 exit 0 / exit 1。
- **缺口（不自吹）**：环境库目前只有本机一个指纹，跨机器一致性没有数据；`measure_named` 只认四个键（`proof_forms_folding_to_root`、`encodings_accepted`、`ml_dsa_available`、`openssl_cli`），其余键一律 `no_verifier_available`——**宁可说测不了，也不编数字**。

## 0.5.13 — 2026-12-24（一个根只许一种证明字节形态：R9 与它自己的可跑向量）

- **为什么有这一版**：12-24 评 NTI 那份外部回执时发现，三叶树给出两个 sibling，其中 `position: "promoted"` 那条的哈希**等于叶子自身哈希**。按 RFC 6962 把它当非参与者读，折到声明的根；把它当普通兄弟折，得到另一个根；**顺序颠倒仍验签通过**。一个根，至少两种字节上不同的证明，而没有任何一句说哪种读法正确。这不是 NTI 一家的毛病——它只是第一次把这个问题摆到台面上。
- **规则写出来**：R9 —— **一个根只接受一种证明字节形态**；接受第二种形态的验证器即为不符规，且每一次拒绝必须说出挣得它的那个结构差异。
- **可跑件**：`tools/proof_byte_form_uniqueness.py`。四叶树，索引 1，规范路径两个兄弟。五种形态：规范形态被接受；叶子自身哈希前置、兄弟顺序颠倒、末位兄弟重复、少一个兄弟——四种全部拒绝，且**四条拒绝理由互不相同**（`leaf's own hash, prepended` / `same siblings in a different order` / `a copy of canonical sibling 1, appended` / `sibling … is missing`）。退出码 0 仅当"恰一种被接受且无两条理由重合"。
- **为什么理由必须互不相同**：日志里两条一模一样的话＝不可审计。本项目本月第五、第六次同形状事故都是"声明比实测粗"，这一条把粗的那一头堵在拒绝路径上。
- **发货门自证**：`docs/shipped-commands.json` 增至 **19 条**。负控制是真实的：拿已发布的 `uibc_core-0.5.12.tar.gz` 跑门 → `FAIL  MISSING tools/proof_byte_form_uniqueness.py`（0.5.12 里当然没有）。**这一版之所以存在，就是因为门对上一版红了。**
- **实测**：仓内 `pytest tests/test_proof_byte_form_uniqueness.py tests/test_shipped_commands.py tests/test_lab_intake.py tests/test_release_identity.py` → 17 passed；向量 exit 0；门对 `.` 19 条 0 问题 PASS。
- **仍是缺口（不自吹）**：这条规则目前只活在我们的验证器与这份向量里，还没进 `draft-zhaoxinghua-verdict-record-02` 的正文（§6 R9 与 §8.4 的最小例已写好改法，等文本动手）；也还没有第二家独立实现者跑过这份向量。

## 0.5.12 — 2026-12-24（0.5.11 的判决行说"三"却打出四：计数改为从被捕获集合读）

- **为什么有五十分钟的 0.5.11**：0.5.11 已经发出，随后我在包里逐条跑自己推荐给 Konrad 的命令，`tools/anchor_fold_domain_check.py` 打出四行 `caught[...]`、退出 0，最后一行却写 `VERDICT: all three situations caught with their own reason`。四件事被捕获，判决行说三件。这是我方本月第五次同一形状：**声明与实测不符，且声明是手写的**。
- **改了什么（一处）**：判决行改为 `"all %d situations" % len(checks)`，数字从被捕获集合读，不再写死；文件头那句 `all three are refused` 同步改为读集合并在注释里写明 0.5.12 之前它说三打四。行为零变化：四条情形、四条理由、退出码都不动。
- **0.5.11 与 0.5.12 的差别只有这一行**：sdist 差 40 字节（7,816,667 → 7,816,707），wheel 不变（`tools/` 不进 wheel）。谁装了 0.5.11 不必重装：文件都在，只有判决行的数字是错的。
- **实测**：仓内与解包 sdist 内各跑一次 → `VERDICT: all 4 situations caught with their own reason`，exit 0；`--json` 同。
- **教训归位**：本轮已把"对外命令必须在件内解析"做成 `tools/shipped_commands_check.py`（18 条，负控制用真实的 0.5.10 tarball）。这条判决行属于同一类的另一半——**件内数字也不许手写**。下一版把这条也纳入 `docs/shipped-commands.json` 的 token 检查之外，另立一条"输出里的计数必须来自集合"的用例。

## 0.5.11 — 2026-12-24（把"我们让你跑的命令"变成随包存在的件，并给它一道门）

- **为什么有这个版本**：0.5.10 的 sdist 里没有 `tools/anchor_fold_domain_check.py`，也没有 `lab/`、`docs/rerun-register.json`。而我们当天在对外信里让 Chris Hopley 与 Konrad Gruszka 去跑这些命令。两个人都按字面执行了，两个人拿到的都是 `[Errno 2] No such file or directory`（Chris）和"`not_obtained` 在 sdist 里根本不存在"（Konrad）。这是我方第四次同一形状的错误：**量了手里那棵树，没量交出去的那个件**。前三次分别是回执字节对不上 CI、发信门只发纯文本、lab bundle 对着目录判 ACCEPTABLE。
- **改了什么**：
  1. `MANIFEST.in` 第 17 次补漏，`graft lab`；新增 `docs/shipped-commands.json`（18 条对外命令 → 它必须在件内解析到的路径）；
  2. 新增 `tools/shipped_commands_check.py`：对一个解包目录 / `.tar.gz` / `.zip` 逐条判路径存在、非空、含声明 token，缺则 exit 1 并点名；
  3. 新增 `tests/test_shipped_commands.py` 四个用例：仓内清单必须全绿；缺文件必须红；token 不符必须红；**把 0.5.10 那种"tarball 成立而文件缺席"的形状造成临时 tar.gz，必须红**。
  4. `tests/test_release_identity.py` 不再写死版本号：原先两处 `"0.5.10"` 使每次发版都要改一个"其主题是不变式"的测试；改为读 `pyproject.toml` 与 `versions_in()` 比对，不变式（包号 ≠ 归档声明号，且归档声明恒为 0.5.5）不变。
- **这道门的负控制是真实件，不是构造件**：对 `uibc_core-0.5.10.tar.gz` 跑同一门 → `FAIL`，点名 `tools/anchor_fold_domain_check.py`、`lab/cases/*.json`、`docs/rerun-register.json` 等；对 `uibc_core-0.5.11.tar.gz` → `PASS`，18 条 0 问题。
- **实测（在解包后的 sdist 里，不是仓里）**：3,346 个文件；`pytest tests/test_lab_intake.py tests/test_shipped_commands.py tests/test_release_identity.py` → 15 passed；`tools/shipped_commands_check.py --artifact .` → `PASS`。
- **仍未做的事，写清楚**：本轮未重跑 0.5.10 那套完整重建链（oracle / sbom / conformance manifest / reseal / outsider_rerun），因此本版**不带新的 outsider 回执**，也不声称有；`min_verifier_version` 只随 `__version__` 走。provenance 仍缺，`tools/check_pypi_provenance.py` 预期报 `2 of 2 file(s) lack provenance`。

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
