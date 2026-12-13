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
| rotationKeys 列表 | 1–5 把、不得重复；每次走的每一步报出 `signer_index`（谁的排位签的） | `MAX_ROTATION_KEYS` / `rotation_key_authority()` / `signer_index()` |
| 数据字段类型 | `verificationMethods` 是 id→**任意语法合法 `did:key`** 的映射；`alsoKnownAs` 是 URI 字符串列表；`services` 是 id→带 `type`/`endpoint` 字符串的映射 | `_check_data_fields()` / `_did_key_syntax()` |
| DID 文档 | 从日志末状态渲染文档，与注册表**实际服务的那一份逐字段相同** | `document()`（对照 `tests/fixtures/plc_document.json`） |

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

## 第 75 轮：列表上限、去重、以及"谁排第几"

规范把三件事写在同一句里：

> `rotationKeys` (array of strings): priority-ordered list of public keys in `did:key` encoding. must include least 1 key and at most 5 keys, with no duplication.

此前一句都没接：`_check_shape` 只问"是不是非空、是不是 `did:key:z…` 列表"。于是一条**列 6 把钥匙**的操作、或**同一把钥匙列两遍**的操作，照样能验成 `VERIFIED`。这两样都不是策略问题——注册表说过它不会接受这样的日志。

现在 `MAX_ROTATION_KEYS = 5`，`rotation_key_authority()` 与 `_check_shape()` 都拒超过 5 把、都拒重复，并把重复的那把**点名**；`verify_operation()` 与 `verify_log()` 报的是同一句话，两种入口不会对同一个列表给出不同判决。

第二件事是排位。规范写：

> Keys are listed in the `rotationKeys` field of operations in order of descending authority.
> … The PLC server will accept this recovery operation as long as … the key used for the signature has a lower index in the `rotationKeys` array than the key that signed the to-be-invalidated operation

"低索引=高权限"这条不是修辞，它是 72 小时恢复窗口的判据。现在做到了两半里的**一半**：

| 半条规则 | 能不能从字节判 | 怎么判 |
|---|---|---|
| 恢复操作必须由**排位更高**的那把钥匙签（`index` 更小） | 能——两把钥匙都在在任列表里，签名能定位到位置 | `rewrite_authority()`，给 `allowed: True / False`，并把两个排位都写出来 |
| 必须在被覆盖操作后 **72 小时内** | **不能**——时间戳不在签名覆盖的字节里 | `window_decided: False`，理由写进返回值的 `not_checked` |

第二行是**实测出来的**，不是推的：公开的 4 条操作里，`createdAt` 一条都没有（`tests/test_plc_rotation_order.py` 的最后一条测试就钉住这一点）。时间在注册表的审计元数据里，签名字节只说明"谁写了什么"，不说明"什么时候交的"。所以 `rewrite_authority()` 只判索引，且**明确写着自己没判钟**——把"没判"印成"判了"，比不判更坏。

`verify_log()` 的每一步现在多一个 `signer_index`。夹具那 4 条操作是**第 2 把**签的，于是读数是 `{1}`——这是读数，不是假设。

`tests/test_plc_rotation_order.py` 15 条。红先验过：把这一轮的模块改动 `git stash` 掉再跑，**13 条红**；恢复后 15 条全绿。其中一条专门防我自己：`test_five_rotation_keys_still_pass`——只测"6 把被拒"不测"5 把通过"，等于允许一个 off-by-one 把合法日志判成非法。

## 第 76 轮：四个数据字段的"类型"与"应该"的分界

规范逐个给了类型：

> `verificationMethods` (map with string keys and values): maps services to public keys, stored in `did:key` encoding. The service id strings should not include a `#` prefix …
> `alsoKnownAs` (array of strings): priority-ordered list of URIs …
> `services` (map with string keys; values are maps with `type` and `endpoint` string fields) …
> - `handle` (string): single value, indicating atproto handle, instead of `alsoKnownAs`. bare handle, with no `at://` prefix

此前 `_check_shape()` 只问**字段在不在**，不问是什么。于是这些都能验成 `VERIFIED`：`services` 写成 `"https://pds.test"`；`services` 里那个条目只有 `type`、没有 `endpoint`；`verificationMethods` 写成列表；`verificationMethods` 的值写 `"ssh-rsa AAAAB3"`；`alsoKnownAs` 写成裸字符串；旧格式创世的 `handle` 写成 `at://alice.test`。

现在这些是拒，并报出是**哪个字段、哪个 id**：

| 字段 | 必须 | 只是 advisory（规范用的词是 should） |
|---|---|---|
| `verificationMethods` | 是映射；值是**语法合法**的 `did:key`（可解析、multicodec 前缀与长度对得上） | 前缀是本版不推导的键型；id 带 `#` |
| `alsoKnownAs` | 列表，每项非空字符串 | 某项没有 scheme（只是字符串，不是 URI） |
| `services` | 是映射；每个值带 `type`、`endpoint` 两个字符串 | id 带 `#`；`endpoint` 不是 http(s) |
| 旧格式 `handle` / `service` | `handle` 是**裸 handle**（带 `://` 即拒）；`service` 是一个 URL | `service` 不是 http(s) |

两个判断值得单独说：

1. **`verificationMethods` 的键可以是任意语法合法的 `did:key`**。规范的措辞是 *"whereas `verificationMethods` keys can be any syntactically-valid `did:key`"*——这比 rotation key（只 secp256k1 / P-256）宽。所以一条 Ed25519 的 `atproto` 键必须通过，本测试里就有一条 `did:key:z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp` 在验。反过来，**本版推导不了**的键型（前缀不在表里）给 advisory 而不是拒——格式检查不能变成能力检查。
2. **SHOULD 不拒，但也不吞**。服务 id 的 `#` 前缘、非 http(s) 的 endpoint、没有 scheme 的别名，都是规范用 "should" 或描述性语言写的。把 SHOULD 判成拒，等于让校验方拒掉注册表收过的日志——第 73、74 轮修的是**误拒**，这一轮不能自己再造一批。所以它们进 `advisories`：`verify_operation()` 与 `verify_log()` 都返回这个字段，日志里逐条带位置（`operation 0 …`）。

读数：公开那 4 条操作的 `advisories` 是 **空**——真实日志不违反任何 SHOULD，这条是实测不是假设。

`tests/test_plc_data_fields.py` 19 条。红先验：把这一轮的模块改动 `git stash` 掉再跑，**19 条全红**；恢复后 19 条全绿。

## 第 77 轮：把 DOM 渲染出来，与注册表服务的那一份逐字段比

规范说这份状态 "is sufficient to render a valid DID document"，但没说**渲染后的形状**：上下文列表写哪几个 URI、`verificationMethod` 的 id 带不带 DID、`service` 的 id 带不带。这些只能读别人的输出。

做法：取 `plc.directory/did:plc:ewvi7nxzyoun6zhxrhs64oiz` 的文档（796 字节，2026-12-13，带 `User-Agent`），存成 `tests/fixtures/plc_document.json`；`document(did, operations)` 从日志末状态渲染，测试断言**结构性相等**：`plc.document(...)["document"] == fixture`，键序不同也算相等（JSON 对象比较），字段多一个少一个就红。

四处是读出来的，不是设计出来的：

| 读出来的事实 | 说明 |
|---|---|
| 上下文四个、按序 | `did/v1` → `multikey/v1` → `secp256k1-2019` → `ecdsa-2019`；后两个**按实际键型**加：只有 secp256k1 键时**不加** ecdsa 上下文（测试钉住） |
| `verificationMethod.id` 带整个 DID | `did:plc:…#atproto` |
| `service.id` **不带** DID | 只有 `#atproto_pds`——同一份文档里两种 id 写法，这是注册表的行为，照抄不改 |
| `publicKeyMultibase` 去掉前缀 | `did:key:zQ3sh…` → `zQ3sh…` |
| `rotationKeys` 一个字都不出现 | 规范原文 "not included in DID document"：控制身份的钥匙故意不公开；测试在整份文档文本里搜它 |

两个判定点：

1. **无效日志不渲染**。`document()` 先跑 `verify_log()`，不 `VERIFIED` 就抛，而不是渲染一份"看起来像"的文档。被墓碑注销的日志也抛——规范说墓碑 "clears all of the data fields"，没有数据就没有文档；说"没有"和"渲染一份空的"是两件事。
2. **旧格式创世的服务类型是补的**。旧字节只有 `service` 一个 URL，没有 `type` 字符串；渲染时填 `AtprotoPersonalDataServer`，并在 `notes` 里写明这是补的，不冒充操作自带的字段。

本版命名不了的键型（例如 Ed25519 `verificationMethods`）照出条目，但**不加**它没有观测到的 suite 上下文，并写一条 note——不猜。

`tests/test_plc_document.py` 13 条。红先验：把模块改动 `git stash` 掉跑，**13 条全红**；恢复后 13 条全绿。PLC 家族合计 **106 条**。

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

## handle 这一字段，此前只查了一层

上一轮以前，本仓对 handle 只做了两件事：不能带 scheme（`://`），以及新旧格式各自的位置。
但 handle 是**读者唯一会看到的那个名字**，它的语法一直没人读过。规范指向
<https://atproto.com/specs/handle>（2026-12-13 取回原文），逐句落成判据：

| 规范原句 | 本仓判据 |
| --- | --- |
| "at most 253 characters" | 超 253 拒 |
| "at least two segments. That is, 'bare' top-level domains are not allowed" | 单段拒 |
| "No proceeding or trailing ASCII periods are allowed" | 首尾句点拒；空段拒 |
| 每段 "at least 1 and at most 63 characters" | 段长 0 或 >63 拒 |
| "ASCII letters (a-z), digits (0-9), and hyphens (-)" | 其它字符拒（含非 ASCII） |
| "Segments can not start or end with a hyphen" | 段首尾连字符拒 |
| "the last segment ... can not start with a numeric digit" | TLD 以数字开头拒（IPv4 顺带落网） |
| "IPv6 addresses are separated by colons" | 带冒号拒（端口同理） |
| "Handles are not case-sensitive, and should be normalized to lowercase" | 大小写混写**通过**，回报 `normalized` |

一句必须分开判的话："Reserved top-level domains **should not fail syntax validation**
... but they **must immediately fail any attempt at registration, resolution**."
所以 `.test` / `.local` 这类保留 TLD：语法过，另出一条"注册与解析不成立"的 advisory，
**不**升级成拒。两个判定拆成 `handle_syntax()` 与 `handle_registration_note()`。

接进操作的两处：`alsoKnownAs` 里 `at://…` 的 handle 部分语法不合法即**拒**（一个不是
handle 的 handle 永远解析不出来）；旧格式创世的 `handle` 同样。保留 TLD 只出 advisory。
另外 `alsoKnownAs` 是"priority-ordered list"，重复列出同一个别名加不了第二个名字，
报一条 advisory。

**这一改把本仓自己的夹具打响了。** `tests/fixtures` 与多处测试用 `alice.test`——
`.test` 正是保留 TLD，于是原先"零 advisory"的几条断言变成 1 条。这不是误报：
一个 `.test` 域名在真实解析里永远不会成立，此前只是没人说。断言按实测改，并在注释里
写明原因；新加一条用 `alice.bsky.social` 的用例，保证"真实域名仍然干净"这一半也被钉住。

还有一处**只有两条上限放一起才看得见**：7500 字节的操作上限塞不进一个合法 handle。
253 字符的 handle 撑不到 7500 字节，所以"把操作撑到上限附近"这件事只能靠 `endpoint`
这类没有长度约束的字段来做。原先的尺寸测试正是拿一个 6500 字符的单段别名去撑——
那在语法上从来不是 handle，只是没人判过。测试改成用 PDS 端点填充，字节上限才真的在量
字节上限，而不是在量 handle 判器。

## 两个"看起来安全"的变换

规范里有两处听起来只是整理工作：标识符"the entire identifier is lower-case (and
should be normalized to lower-case)"，旧格式创世的转换"is relatively straight-forward"。
两句话都对，两件事都不是纯整理。

**归一化不偷偷做。** `normalize_identifier()` 把大小写混写的形式降到小写并**明确**告诉
调用方"改过"，`changed: True`；小写形式则 `changed: False`。它**不**被塞进
`_split()`：读者悄悄给输入降大小写，等于报出一个调用方从没写过的 DID。验证仍然严格——
`DID:PLC:` 开头的输入照旧 `INVALID`，要吃小写形式请先自己调归一化。降大小写也不是修复：
`0`、`1`、`8`、`9` 根本不在 base32 字母表里（`l`、`i` 在），归一化后照样拒。

**转换会废掉签名和标识符。** `from_legacy()` 按规范映射字段
（`rotationKeys` 依次 `[recoveryKey, signingKey]`、`verificationMethods` 的 `atproto`
取 `signingKey`、`alsoKnownAs` 取 `at://<handle>`、`services.atproto_pds` 的
`type` 填 `AtprotoPersonalDataServer`、`prev` 为 `None`、`sig` 原样带上），然后如实报告
两件后果，不悄悄替换：

* **签名验不过了**——`sig` 覆盖的是旧格式那些字节，转换后是另一些字节；
* **标识符变了**——DID 是旧字节的摘要，规范自己也说"many `did:plc` identifiers where
  the DID identifier itself is based on the hash of the old format"。实测：同一份创世，
  旧格式摘要与转换后摘要不同，所以转换后的形态**不能**顶替日志里的那一条。

返回结构里 `identifier_changed`、`legacy_identifier`、`converted_identifier` 三个字段
把这件事写成数据，`notes` 三条把上限写明。转换后形态的字段照样过
`_check_data_fields()`——它是阅读辅助，不是伪造：形状是干净的，证据是旧的。

顺带一条实测（2026-12-13）：`https://atproto.com/.well-known/atproto-did` 返回
**404 的 Next.js HTML 页**，`https://bsky.social/.well-known/atproto-did` 返回
**网关错误文本**（`upstream connect error … connection timeout`）。两边都不是 DID 文本，
所以 handle↔DID 的"解析成功"这一侧本轮**没有**正例读数，本仓继续不判
（`not_proven` 第 3 条照旧）。

## 判定上限与"证明了什么"

`verify_operation()` 只有三件事同时成立才给 `VERIFIED`，并把 `proven` 逐条写出来：

1. 标识符确实等于这条操作的摘要（创世才成立；更新操作走 `genesis=False`，不比标识符）；
2. 出版 CID 与本地重算一致（调用方给了才比）；
3. 签名能由**它自己列出的** rotation key 验过，且 low-S、尾位为零、64 字节。

同时 `not_proven` 永远带五条，不打折：

- 目录服务器**有没有接受**这条操作（注册表的事实）；
- 交出来的日志**是不是整条日志**：服务器扣下后段，留下的前缀照样验得过；
- 任何 handle / `at://` 名字**是否解析**到这个 DID；
- 恢复窗口的**72 小时这一半**没有判：时间戳在注册表审计元数据里，不在签名覆盖的字节里；索引那一半由 `rewrite_authority()` 判（`window_decided: False`）；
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
