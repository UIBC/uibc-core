# PASSPORT-LAYER.zh-CN.md — 一本护照，三个地方露面

版本 2.0 · 2026-12-28 · 所有者：赵兴华（Steven Zhao）· ORCID 0009-0001-0512-1237

> 本页 1.0 版写过"护照实现在 `nomos-agent`"。**那句是错的**，这里更正：护照是 **LGD Passport**
> （`lgd-passport`，Python + TypeScript 双实现）。`nomos-agent` 里装的是它的**一个 profile**，
> 不是护照本身。

## 1. 三个实体，哪个才是护照

| 实体 | 在哪 | 是什么 | 版本身份 |
|---|---|---|---|
| **LGD Passport —— 护照本体** | `lgd-passport` 树（`src/lgd_passport/`、`js/lgd_passport_ts.mjs`、`vectors/`、`interop/`） | 凭证本体：签发 / 离线验 / 委派链 / Token Status List / 撤销清单 / 标识解析 | 树里 `pyproject.toml` = 2.0.2；**2.0.3** 已构建（`lgd_passport-2.0.3-py3-none-any.whl` + sdist）并上了索引 |
| **规范 + 语料** | 本仓 | 护照必须含什么、哪几项检查强制、每种失败落哪个判词、前向规则、语料 | `0.6.0`（本树） |
| **任务 profile** | `nomos-agent` | `nomos.passport-claim/1`：护照形状、绑一张工单的声明——工单摘要、五项检查、四条负控 | `0.98.0`（那棵树） |

**一本护照，三种角色。** 护照不在每棵树里各造一遍，不同的树装的是它不同的**角色**：
想知道"护照是什么"看本页；想装来跑就装 `lgd-passport`；想知道"护照绑上工单长什么样"读 profile。

## 2. 测了什么，在哪测的

`tools/lgd_six.py` 用 `docs/PASSPORT-MATRIX.md` 对五家厂商**同一套六项**来跑护照自己，
每条预期都在跑之前写死（钟点固定 `1770000000`）：

| 检查 | 事先声明 | 实测 | 依据行 |
|---|---|---|---|
| C1 签名可离线验 | PASS | **PASS** | 用钉住的信任根 `verify_passport`，不联网 |
| C2 内容绑定 | REJECT | **REJECT** | 改一个字段 → `SIGNATURE_INVALID` |
| C3 规范化确定 | SAME_BYTES | **SAME_BYTES** | 键序打乱同串；刁钻数字同串 |
| C4 标识可解析 | SPLIT | **SPLIT** | `IDENTIFIER_MALFORMED` → `IDENTIFIER_UNRESOLVABLE` → `RESOLVED` |
| C5 吊销可追 | VERIFIABLE | **VERIFIABLE** | 签名清单离线验通且含该 jti；超龄问询 → `REVOCATION_STALE` |
| C6 第三方可跑 | UNMEASURED | **UNMEASURED** | 有可安装产物；**无任何无关系方跑过** → ◐ |

C6 是这一页唯一不能由本仓给自己下结论的项：它保持 ◐，直到一个与我们无关系的人跑完并把输出寄回来。

## 3. 让我们保持诚实的几条分工

- **规范在这、结果在那。** `uibc-core` 里没有任何页面把某实现的通过率当成合规结论。
  `PASSPORT-MATRIX.md` 判**厂商**；`lgd_six.py` 判**我们**，并且在输出里自己写明。
- **profile 不是第二本护照。** `nomos.passport-claim/1` 可以把护照内容收窄（工单摘要、范围子集），
  但不得另造一套竞争的凭证格式。两者冲突时以 LGD Passport 为准，改的是 profile。
- **版本号互不借用。** 这里的 `0.6.0`、那边的 `2.0.3`、profile 树的 `0.98.0`：三个身份，永不互相引用。

## 4. 统一规划（按这个顺序）

1. **六项进矩阵，作为标明的第六行** —— 用 `lgd_six.py` 的输出，标签写"自家体系、自我实测"，
   让那张对照表不再默默把我们自己排除在外。**尚未做。**
2. **profile 建在护照上** —— 把任务声明重新表达成基于 `lgd_passport` 签发的 profile，而不是并行的一套
   claim 格式；四条负控改用护照的判词词汇。**尚未做；要你拍板，因为它会改 profile 的字节。**
3. **护照用例进语料** —— 五条必备用例（没绑工单、范围升级、时效超父、已吊销、未知字段→`INCONCLUSIVE`）。
   **尚未做。**
4. **一个归档身份** —— 护照自己的 DOI / 版本记录，让"哪一版护照"有可引用的答案。**尚未做；外部动作。**

第 1–3 步在本地；第 4 步是外部动作，和所有对外件一样要逐笔批准。

## 5. 现状（2026-12-28 实测）

- `lgd-passport` 树：`pyproject.toml` 2.0.2；已发布构建 2.0.3；TS 伴随实现在场；一致性工具
  `tools_parity_check.py` 在场；**本次测量所用的 Python 里没装它** —— `lgd_six.py` 是经 `PYTHONPATH`
  指向 `src/` 导入的。
- `uibc-core`：0.6.0，版本闸 `GATE PASS`，`STATUS.md` `CURRENT`；`conformance/` 里**还没有护照用例**。
- `nomos-agent`：`nomos.passport-claim/1`，刻度跑 28 护照 / 6 片，四条负控全绿 —— **同操作者干跑，非第三方**。
- 没有任何树、任何护照相关件有过第三方跑。本页内容不得被引作"已被独立验证"。

## 6. 英文页

[PASSPORT-LAYER.md](PASSPORT-LAYER.md) —— 同内容；两页冲突时以英文页为准，且必须修中文页。
