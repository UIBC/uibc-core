# 验证关系：列了钥匙，不等于批了用途

DID Core 的 document properties 表里，五个验证关系（`authentication`、`assertionMethod`、
`keyAgreement`、`capabilityInvocation`、`capabilityDelegation`）**全部标"非必需"**。这意味着
一份文档完全可以只列一把钥匙、却从不说它能干什么——而一个忽略关系的读取方，会拿"只批了
密钥协商"的钥匙去验签名。

本仓此前就是这样：`document_ed25519_key()` 只读 `verificationMethod`，取第一把能读的
Ed25519 钥匙，关系一个字没看。两条后果，一条是**误用**，一条是**误拒**：

* **误用**：文档把某把签名钥匙只列进 `keyAgreement`，本仓照样拿它验签名；
* **误拒**：DID Core 明确允许把方法**内嵌**在关系里而不进 `verificationMethod`——原话
  "this method is *only* approved for authentication, it may not be used for any other
  proof purpose, so its full description is embedded here rather than using only a
  reference"。这种文档没有 `verificationMethod` 数组，本仓当场判"文档没有 verificationMethod"。

## 现在怎么判

`relationship_methods(document, purpose)` 把关系拆成四样东西：**是否声明**、**引用到的 id**、
**内嵌的方法**、**悬空引用**。要点：

* 不是五个名字之一 → 拒，并列出五个合法名字；
* 关系不存在 ≠ 关系为空：`declared: False`，不是空列表——"没说"和"说了没有"是两件事；
* 关系存在但为空 → 拒（规范："MUST be a set of one or more verification methods"）；
* 引用解析成绝对 DID URL；引用的名字在 `verificationMethod` 里不存在 → 进 `dangling`，
  取钥匙时**直接拒**并点名，不许悄悄跳过（跳过等于"文档里写了但不算数"，读者无从知道）；
* 内嵌方法按方法本身算，带自己的 `id`。

`document_ed25519_key(document, fragment=None, purpose=...)`：

| 情形 | 行为 |
| --- | --- |
| 不给 `purpose` | 旧行为保留（全文档第一把可用钥匙）——这是所有既有调用方的用法，放宽是**opt-in** |
| 给 `purpose`，文档没声明该关系 | 拒："文档没声明 authentication 关系，所以这里没有钥匙被批准用于认证；列一把钥匙不等于批准一个用途" |
| 给 `purpose`，关系里有钥匙 | 只在该关系内选；形状不对则明说"关系里 N 个方法，没有一个带可用的 Ed25519 钥匙" |
| `purpose` + `fragment` 同时给 | 先按关系收敛，再按片段选；片段落在关系外 → 拒 |

`resolve_ed25519_key(..., purpose=...)` 把用途透传下去，所以"要那把能认证的钥匙"这句话
不会再拿到一把只批了密钥协商的钥匙。

## 读出来的数

* 16 条测试，**15 条先验红**；1 条绿的是"不给 purpose 时旧行为不变"，那是回归守，不假装它红。
* 既有 84 条 DID 相关测试（`did` / `wba` / `webvh` / `peer`）全绿——默认行为没动。

## 仍然不判

* 关系**冲突**（同一把钥匙既在 `authentication` 又在 `keyAgreement`）本仓不禁止：规范没有
  禁止，且无法从字节判断发布者的意图。
* `controller` 指向别的主体时，该钥匙是否可被本主体使用——外部控制 DID Core 允许，本仓不做
  策略判断。
* 关系引用指向**另一个文档**的钥匙（跨文档引用）仍按字符串比对，不做跨文档解析。
