# DID URL：一个本仓能解析、却会写坏的名字

DID Core v1.0 给 DID URL 一个 ABNF：

```
did-url = did path-abempty [ "?" query ] [ "#" fragment ]
```

本仓此前**没有**把 DID 和它后面的部分分开。`_DID_RE` 的字符类接受 `#`，于是
`did:web:example.com#key-1` 被解析成方法 `web`、方法特定标识 `example.com#key-1`，
`did_web_url()` 据此拼出：

```
https://example.com#key-1/.well-known/did.json
```

片段被焊进了主机名。这个 URL 在任何客户端都不会拿到文档——但本仓此前既不拒它，也不报
告它，等于把"我要第 2 把钥匙"翻译成"我要 example.com 上的 fragment key-1"。

## 现在怎么判

**拆分**：`split_did_url()` 返回 `(基础 DID, 片段)`。片段只允许一个，空片段拒，片段里
出现空白或引号类字符拒。**路径与查询不猜**：`?query` 与 `/path` 一律拒，并说明理由——
查询选的是表示形式（服务端点），路径选的是资源，两者都不是身份的一部分，猜错比拒更糟。

**URL 构造器不再接受片段**：`did_web_url()` / `did_wba_url()` 遇到片段直接拒，理由是
"片段指的是文档里的一把钥匙，不是要取的文档"。`did:web:example.com:user:alice` 与
`did:web:example.com%3A8443` 这两条既有形态照旧（回归守）。

**相对方法 id 要落到绝对**：DID Core 说

> If the `id` property ... is a relative URI, it is resolved against the document's `id`.

所以文档里写 `#key-1`、文档 id 是 `did:web:example.com` 时，这个方法的名字是
`did:web:example.com#key-1`。以前 `document_ed25519_key()` 把 `#key-1` 原样返回，
调用方拿它和封条里的 `kid`（绝对形式）比对，就会把一把好钥匙判成"钥匙对不上"——这正是
本仓反复在修的那类**误拒**。现在 `verification_method_ids()` 与
`document_ed25519_key()` 都返回绝对形式。

**片段真的选那把钥匙**：`document_ed25519_key(document, fragment=...)` 只考虑名字对上
的那一个。对上了但不是 Ed25519 → 明说"名字对上了，但这把钥匙本版读不了"，不再悄悄回退到
第一把能用的；名字完全没对上 → "文档里没有这个名字"。`resolve()` 拿到片段后照常取文档
（URL 不受片段影响），再校验片段确实指向文档声明的方法之一；`resolve_ed25519_key()` 把
片段透传下去。

## 读出来的数

* 21 条测试，**19 条先验红**；剩下 2 条是本就成立的（`%3A` 端口形态、路径形态的 URL
  构造），留作回归守——红先验不该假装它们也红。
* 首把可用钥匙的旧行为保留（`fragment=None` 时仍取第一个能读的 Ed25519），所以这不是
  一次行为反转，而是"给了名字就按名字取"。

## 仍然不判

* 片段指向的钥匙是否**被授权**做某件事（`authentication` / `assertionMethod` 关系引用
  未读）：DID 文档里 `verificationMethod` 只是登记，`authentication` 才说明用途。
* 文档里声明的方法 `controller` 与主体不一致时如何处理（外部控制是 DID Core 允许的，
  本仓不做策略判断）。
* `did:web` 取文档的真实网络路径：本仓的取数只在注入式 fetcher 下测过，真网络取数
  仍不在本轮的读数额度里。
