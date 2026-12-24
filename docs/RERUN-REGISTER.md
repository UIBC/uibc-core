# 复跑登记（RERUN-REGISTER）

这里登记“谁真的跑了什么”。我方按外人路径自跑（PyPI 包、匿名 tarball、对方自己的树）记 E3，**不得**写成外人实测；只有与我没有关系的第三方亲自跑出结果才记 E4，且必须带对方的 message id 或 URL。未登记的数字不得在对外材料中出现。

| id | 级别 | 谁跑的 | 跑的是什么 | 结果 | 证据 |
|---|---|---|---|---|---|
| `uibc-0.5.10-sdist-stranger-path` | **E3** | us - stranger path only (download from PyPI into a clean venv, no local source) | 从 PyPI 取 uibc_core-0.5.10 sdist，解包，跑身份与可复现性测试 | 15 passed, 1 skipped; 0.5.9 同一路径为 2 failed（已修，代码零改动） | https://pypi.org/project/uibc-core/0.5.10/, sha256 sdist 07772f3c0db89add671ef4c4f0942ccd2678faf2fcaf8037e9a2b01c6ef8e39b, sha256 wheel 1cdb0e5e76c9c07b4ce6652cf4b4a2206f8158b89f8bef6c8688a62363274372 |
| `claims-kit-anon-tarball` | **E3** | us - anonymous tarball, no account, no local source | 匿名取 uibc-claims-kit tarball，跑 check_all.py | kit=0.9.0, 7/7 gates returned their documented answer; mutations 11/11 killed; 54 records / 54 checks | sha256 tarball 6415a5854e2da24d285ce8359a84cb7220b02fe7cc51355e8af010259719da4d, bytes 52731 |
| `aae-vectors-encoding-newline` | **E3** | us - on the counterpart's own tree, Windows, Python 3.13 | 在 Lars 仓的副本（b77dd95）上补 encoding+newline 四处，重跑四个 build 脚本，比对工作树差异 | 补丁前 100 个文件差异，补丁后 0；产量不变（37/42/26/6） | patch sha256 (git diff --output) 2362 B, CRLF 0, git apply --check rc=0, counterpart repo head b77dd95 |
| `anchor-fold-four-situations` | **E1** | us - our code, our fixtures | 四种 fold 拒绝分支各构一个敌对锚，要求各得其名的理由 | 4/4 捕获且理由各不相同；退出码 0 | tools/anchor_fold_domain_check.py |
| `lab-intake-four-cases` | **E1** | us - our cases, our runner | 四封来信落成四个 case 并跑，出报告与可核包 | 3 answered / 1 open；bundle ACCEPTABLE；archive 1f88853eb511… | lab/runs/20261224/lab_bundle.json, lab/REPORT-20261224.md |
| `lars-reproduced-vectors-89` | **E4** | third party - no relationship to us | Lars 在他自己的机器上复跑我方自包含向量集 | 89/89 通过（他自己的运行；我方未参与执行） | his letter 2026-12-23 18:22 +0800 |
| `francesco-january-rerun` | **E4** | third party - scheduled, not yet run | Francesco 预定 2026-01 用 0.5.10 复跑（两条前置：先给哈希、issue 明写“我跑他发”） | 未跑：他明确说一月再接；不得写成已复跑 | his letter 2026-12-23 18:23 +0800, our reply 2026-12-24 03:33 |
| `lars-pr-36-37-encoding-class` | **E4** | third party - his repository, his commits, his CI | Lars 在他自己的仓里开 PR#36（四个 vector builder 的写模式与编码）与 PR#37（Windows 跑 npm test 的路径引号） | PR#36 head 3abe3a3e7535 与 PR#37 head 1479ca3f4248：各 3 个 check-run 全部 completed/success（validate-and-verify、rebuild-and-verify、reserved names）；两 PR 仍 open，他计划 12-29 合并 | https://api.github.com/repos/MoltyCel/aae-conformance-vectors/pulls/36, https://api.github.com/repos/MoltyCel/aae-conformance-vectors/pulls/37, check-runs verified through the public API without a token, 2026-12-24 06:5x |

## 级别含义

- **E1** — own corpus, our fixtures
- **E2** — own tooling on own artefacts
- **E3** — stranger path, our hands
- **E4** — third party, no relationship

## 禁止写法

- 不得把 E3 写成“外人实测”“第三方复跑”“独立验证”；正确写法是“按外人路径自跑（runner 为我方）”。
- 不得在对外材料里单独引用 E1/E2 作为“可被他人复现”的证据；它们只证明我们自己能跑通。
- E4 必须有可点的对方 message id 或 URL；没有出处的“第三方说”一律不写。


## 升到 E4 的路线（每条自跑都写清谁能把它变成第三方结果）

- **uibc-0.5.10-sdist-stranger-path**（现 E3）→ Francesco Marinoni Moretto（已约一月；两条前置已锁）或任何在 IETF/SCITT 列表上回信的人：pip download uibc-core==0.5.10 --no-binary :all: → 解包 → pytest tests/test_release_identity.py；他把输出贴出来即升 E4
- **claims-kit-anon-tarball**（现 E3）→ Chris（他已在读 fold 与判词）：curl 匿名 tarball → python check_all.py，贴 7 行 gate 答案与 11/11 kill 计数即升 E4
- **aae-vectors-encoding-newline**（现 E3）→ Lars Kroehl（他的树）：git apply 我发的补丁 → 跑四个 build 脚本 → git status --porcelain -- vectors interop 应为空；由他在自己机器上贴结果即升 E4
- **anchor-fold-four-situations**（现 E1）→ Chris：跑 tools/anchor_fold_domain_check.py；若他造出第五种情形而门没红，那是他的 E4 且是我的缺陷
- **lab-intake-four-cases**（现 E1）→ Deonté 或 Konrad：把自己那条反对写成 case JSON 交回来（六个字段 + 一条可跑命令），由他们提交即升 E4
- **lars-pr-36-37-encoding-class**（现 E4）→ 已达成；待 12-29 合并后以其 merge commit 替换 head sha，把“已合并”这一层也钉进去
