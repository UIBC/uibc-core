# `did:plc`：标识符就是摘要，这一条能被外人离线重算

`did:plc` 是 AT Protocol 的身份标识，2022 年起由 Bluesky 启用，规范称已有超过 4000 万个账号用它。它是这里接过的**第一个标识符本身带算术的方法**——不是形状校验，而是可复算的绑定：

```
did:plc:<base32(SHA-256(DAG-CBOR(创世操作)))[:24]>
```

规范原文（`did-method-plc` 仓库 `website/spec/v0.1/did-plc.md`）：

> The DID itself is derived from the hash of the first operation in the log, called the "genesis" operation. The signed operation is encoded in DAG-CBOR; the bytes are hashed with SHA-256; the hash bytes are `base32`-encoded … and that string is truncated to 24 chars …

所以一个 `did:plc` 字符串和创建它的那条操作，被算术绑在一起；任何人在任何年后都能离线重算，不需要目录服务器。

## 落了什么（`uibc_core/did_plc.py`，23 条测试）

| 层 | 规则 | 怎么做 |
|---|---|---|
| 语法 | 段长 24，整体 32，仅小写 base32 字母表 `a-z2-7`（因此 `0 1 8 9` 不出现），不归一化大写 | 逐条拒，并说清是哪一项不满足 |
| 规范编码 | DAG-CBOR 确定性形式：map 键**先按编码长度、再按字节序**；整数取最短形式 | `encode_dag_cbor()` |
| 摘要一：CID | CIDv1 + dag-cbor(0x71) + sha256(0x12) + multibase base32（`b…`） | `operation_cid()` |
| 摘要二：标识符 | 同一个 SHA-256，取 base32 前 24 字符 | `identifier_from_operation()` |
| 签名 | ECDSA-SHA256，raw `r‖s` 64 字节，base64url 无填充且尾位为零，必须 low-S；被签字节是**去掉 `sig` 字段**的 DAG-CBOR | `_decode_signature()` / `_verify_with()` |
| 整条日志 | 逐条 CID、逐条 `prev` 链接、逐条签名，**权限取自上一状态** | `verify_log()`（`log_is_a_chain()` 转调它） |
| 操作类型 | 类型字段只有 `plc_operation` / `create`（旧格式创世）/ `plc_tombstone`；create/update/rotate 由字节推出来 | `operation_kind()` |
| 墓碑 | 合法地结束一条日志：清空数据并注销该 DID，其后不得再有操作 | `verify_log()` 的 `tombstoned` |
| 旧格式创世 | `create` + `signingKey`/`recoveryKey`/`handle`/`service`，规范要求校验方必须支持（很多既有 DID 的标识符哈希的是这版字节） | `authority_keys()` |
| 大小上限 | 一条操作 DAG-CBOR 后不得超过 7500 字节 | `MAX_OPERATION_BYTES` |

## 日志级校验：权限不能由被校验的操作自己说

第 63 轮的 `log_is_a_chain()` 有个真缺陷：它逐条验签，但**权限取的是那条操作自己列出的 rotationKeys**。于是"把 rotationKeys 改成我的钥匙、再拿我的钥匙签"这种伪造操作，在它眼里完全合格——自己授权自己。

现在 `verify_log()` 的规则是：

| 规则 | 判据 |
|---|---|
| 创世无 `prev` | 公开的创世操作写的是 `"prev": null`，所以判的是**值**不是键在不在；有 `prev` 值就不是创世 |
| 首条必须是创世 | 标识符必须等于这条操作的摘要，否则"这根本不是创建该标识符的那条" |
| 每条后手带 `prev` | 且等于前一条重算出的 CID |
| **签名者必须是"此前在任"的钥匙** | 创世用自己的钥匙；其后一律用**上一状态**的 rotationKeys，操作自称的钥匙不产生权限 |
| rotate 只能靠改键识别 | 类型字段里没有 create/rotate，`prev` 存在且 `rotationKeys` 与上一状态不同，才是 rotate |
| 重复操作不是链 | 同一 CID 第二次出现即拒（这一条实际先被 `prev` 链接判掉，两规则都指向同一个拒绝） |
| 键形状 | `rotationKeys` 必须是 `did:key:z…` 的**列表**；写成字符串给拒绝，不抛栈 |

`tests/test_plc_authority.py` 17 条，钥匙与签名都在本地用 `cryptography` 现造（secp256k1、low-S 归一），不依赖夹具。其中最关键一条把两种判法的差别钉在一起：同一条伪造 rotate，单操作校验给 `VERIFIED`（它只看得见"自洽"），日志校验给 `INVALID` 并写明"self-naming confers no authority"。

## 规范里写着、我先前没接的三条

这三条都是**读规范读出来的**，不是我推的；第 74 轮补上，其中两条原本是**误拒**——合法的输入被判成非法。

1. **墓碑（`plc_tombstone`）**。规范原文：*"A special operation type is a 'tombstone', which clears all of the data fields and permanently deactivates the DID."* 一个 DID 被注销后，它的日志以一条墓碑结尾，这是**合法状态**。上一版的写法是按类型名拒绝，于是"这条日志是有效的且已注销"被报成"INVALID"。现在墓碑可以由当时在任的钥匙签、必须带 `prev`、只能出现在末尾，日志判 `VERIFIED` 且 `tombstoned: true`。
2. **旧格式创世（`type: "create"`）**。规范原文：*"Legacy `create` operations are stored in the PLC registry and may be returned in responses, so validating software needs to support that format … there exist many `did:plc` identifiers where the DID identifier itself is based on the hash of the old format."* 这份旧格式只有 `signingKey`、`recoveryKey`、`handle`、`service`，没有 `rotationKeys`。上一版按未知类型拒，等于把一大批真实 DID 判成非法。现在认这个格式，两把钥匙都算该身份的在任钥（**哪一把能签什么是注册表策略，不是字节能回答的**，这句写进了 `not_checked`）。
3. **7500 字节上限**。规范原文：*"As an anti-abuse mechanism, operations have a maximum size when encoded as DAG-CBOR. The current limit is 7500 bytes."* 此前只写在纸上，没有任何一处检查。现在 `verify_operation()` 与 `verify_log()` 都拒超限，并报出实际字节数。

`tests/test_plc_terminators.py` 17 条覆盖这三块，其中"刚好 7500 以下仍然通过"这一条是用来防我自己：只测拒、不测准，很容易把合法的大操作一起拒掉。

## 两处只有做出来才知道的细节

1. **标识符哈希的是含 `sig` 的操作，签名哈希的是不含 `sig` 的。** 两种读法都试过，只有这一种能复现公开值；写进模块文档字符串与 `docs/PLC.md`，不靠记忆。
2. **`prev` 在签名覆盖的字节里。** 因此"改历史"不是改一个字段，而是必须重签——`did:plc` 的 72 小时恢复窗口之所以有意义，靠的就是这条。测试里把 `prev` 改指向首条操作，签名立刻验不过，并且报出**位置 2**。

## 用的公开钉

`tests/fixtures/plc_log.json` 是一条公开身份的 4 条操作（2026-12-12 从 `plc.directory/<did>/log/audit` 取回，原样保留；裸请求曾返回 503，带 `User-Agent` 才 200）。用途只有一个：**这些 CID 是别人的编码器算的**，如果本模块的键序、整数形式、base32 或签名读法有一处错，这四个字符串就出不来。

| 位置 | 复现的 CID | 签名者 |
|---|---|---|
| 0（创世） | `bafyreibfvkh3n6od…` | 第 2 把 rotation key |
| 1 | `bafyreihljrd4zlm…` | 第 2 把 |
| 2 | `bafyreihevsrjgmed…` | 第 2 把 |
| 3 | `bafyreibubop456c…` | 第 2 把 |

四条全过：CID 逐位复现、`prev` 首尾相接、签名全部验过；`log_is_a_chain()` 返回 `VERIFIED`。

关于夹具只说一句：号本身是公开的，本仓**不主张**它属于谁，也没做任何归属查询。

## 判定上限与"证明了什么"

`verify_operation()` 只有三件事同时成立才给 `VERIFIED`，并把 `proven` 逐条写出来：

1. 标识符确实等于这条操作的摘要（创世才成立；更新操作走 `genesis=False`，不比标识符）；
2. 出版 CID 与本地重算一致（调用方给了才比）；
3. 签名能由**它自己列出的** rotation key 验过，且 low-S、尾位为零、64 字节。

同时 `not_proven` 永远带五条，不打折：

- 目录服务器**有没有接受**这条操作（注册表的事实）；
- 交出来的日志**是不是整条日志**：服务器扣下后段，留下的前缀照样验得过；
- 任何 handle / `at://` 名字**是否解析**到这个 DID；
- rotationKeys 的**排序规则**（第一把权限最高）没有施加：日志校验接受"当时在任"的任一把，不只第一把；
- 旧格式创世的**两把钥匙各能签什么**（`signingKey` 与 `recoveryKey` 的分工是注册表策略，字节里没有）。

"签名时那把钥匙是否在任"已从这张表里**移出**——单条操作判不了，`verify_log()` 按上一状态判得了。

换句话说：单条操作的 `VERIFIED` 证的是"自洽"——标识符是这条操作的摘要，这条操作由它自己点名的钥匙签过；整条日志的 `VERIFIED` 多证一层——每一步的签名者在那一步之前**确实在任**。它不证"这个身份被发过"。上一轮 LEI 的上限是"校验位只证字符串错"，这一轮的上限是"摘要只证字符串与操作对上"——两件事同构。

## 来源

* `did-method-plc` 规范 v0.1（标识符语法、DAG-CBOR 推导、签名编码、low-S、`prev` 为 CID、rotation key 仅 secp256k1/P-256）：
  `https://raw.githubusercontent.com/did-method-plc/did-method-plc/main/website/spec/v0.1/did-plc.md`
* 方法总述（4000 万账号、2026 年 PLC Organization 中立托管）：
  `https://atproto.com/specs/did-plc`
* 目录服务器实测（文档与操作日志，2026-12-12）：
  `https://plc.directory/did:plc:ewvi7nxzyoun6zhxrhs64oiz` 与 `…/log/audit`
