# did:plc 现在能自己取日志了，也能量出其中一版

上一轮把 `did:webvh` 的历史交了出来，并写下一句我自己的评语："`did:plc` 的日志也是链，但还没接到这套选择器上——下一轮最自然的接续。" 这轮就是接续，但接续时发现缺口比"选择器没接"大一层：**`did:plc` 在解析器里根本不存在**。`did.resolve("did:plc:…")` 直接返回 `UnsupportedMethod`，理由是"本仓没有该方法的解析规则"。所以这轮不是接线，是补一条本来就缺的路径。

## 做了什么

`uibc_core/did_plc.py` 新加四个入口：

| 名称 | 作用 |
|---|---|
| `DEFAULT_ENDPOINT` / `AUDIT_PATH` | `https://plc.directory` + `/log/audit`——夹具当初就是从这条路径取的 |
| `audit_url(did, endpoint=None)` | 该 DID 的日志地址；endpoint 从不默认到别处，调用方要换就自己说 |
| `resolve(did, timeout, fetcher, endpoint)` | 取日志 → `verify_log` 逐条验 → 渲染当前文档，**把验过的东西一起交回** |
| `document_for_version(did, operations, version_id, published_cids=None)` | 只渲染某一版 |

`uibc_core/did.py` 里 `_resolve_document` 新增 `plc` 分支，`VERSIONED_METHODS` 变成 `("webvh", "plc")`，并新增 `VERSION_TIME_METHODS = ("webvh",)`——**两者不同**，这是本轮的核心判据，下面说。

## 三个刻意的决定

**一、版本 id 是那条操作的 CID。** 规范原话是"each operation referencing a prior version of the identity state **by hash**"，一条操作的哈希就是它的 CID，所以版本号不是序号而是 CID。比较按**不透明字符串**做——CID 不是数字，截断一位就说的是别的字节。测试里 `?versionId=<CID 前 20 位>` 必须 `notFound`。

**二、`versionTime` 对 `did:plc` 仍然拒，而且理由换成了这个方法自己的理由。** 上一轮的理由是"本仓没有版本历史"，对 plc 已不成立；真正的理由是：公开的 4 条操作里 **`createdAt` 一条都没有**（`docs/PLC.md` 早有实测记录），目录记下的时间在审计元数据里、**不在签名字节里**。拿未签名的元数据回答 3.2.1 的"某一时刻有效的那一版"，等于用没人签过的数据充当证据。所以 `versionTime` 在 plc 上返回 `notFound`，detail 写"该方法日记账的签名字节里没有时间"。

同时补了一道下层的守卫：`select_version()` 现在**跳过** `versionTime` 为 `None` 的历史条目。"没记时间"不是"一个时间"，直接比较要么崩、要么把空值当时间用。

**三、退役的 DID 不是"找不到字节"，而是"没有文档"。** tombstone 清空数据字段并退休身份，所以 tombstone 那一版**没有文档可渲染**；它前一版仍然有。为此加了 `DIDRefused`（`DIDError` 的子类），语义是"方法拒绝了该标识，并说得清为什么"——不用 `invalidDid` 顶替（标识完全合法），也不用 `UnsupportedMethod` 顶替（方法支持它）。四个入口把它映射成 `notFound`，理由进 detail。

## 载荷形状：两种都收，第三种拒

陌生人在目录上真正能拿到两种形状，都接受，但**不接受"看着像"的第三种**：

- 审计形状 `[{cid, operation}, …]`——有 `cid`，就**逐条比对**：`cid` 与重算值不符即拒（"不是发布的那一个"）；
- 裸操作列表——没有 `cid` 可比，那就**只重算**，绝不假装比过（`published_cids` 返回 `None`）；
- 不是列表、不是非空、条目不是对象——直接拒。

## 读数

| 项 | 改前 | 改后 |
|---|---|---|
| `tests/test_plc_resolution.py` | **18 failed / 2 passed**（2 条"仍须拒"的守卫） | **20 passed** |
| `did.resolve("did:plc:…")` | `UnsupportedMethod` | 渲染出与目录服务**逐字段相同**的文档 |
| `?versionId=<第 2 条 CID>` | 无此路径 | 第 2 版文档 + `didDocumentMetadata.versionId` |
| `?versionId=<CID 前 20 位>` | — | `notFound`（不透明比较） |
| `?versionTime=…` | — | `notFound` + "签名字节里没有时间" |
| tombstone 版 | — | `notFound`，detail 点名 tombstone；前一版仍可渲染 |
| 点名复跑（plc + 版本四件套） | — | **253 passed / 0 failed** |

## 还没做的

- `resolve()` 只能读 `https://plc.directory/<did>/log/audit` 一种地址；`did:plc` 的 `#atproto` 等片段、以及 `alsoKnownAs` 句柄反查，仍未接。
- 72 小时恢复窗口的时钟那一半仍未判（时间不在签名字节里，这是同一件事的另一个面）。
- 日志"是不是完整日志"仍然不判：服务器少给几条，剩下的前缀照样验得过。
- 版本选择在 plc 上是**每次重验前缀**（`document()` 内部再跑一遍 `verify_log`）；4 条操作无所谓，长日志会变成 O(n²)，下一轮若大量用版本选择应改成单遍构建。
