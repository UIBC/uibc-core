# 版本类 DID 参数：要不到就拒，不拿当前版冒充

DID Core 3.2.1 先把参数的地位说清楚：

> "Adding a DID parameter to a DID URL means that the parameter becomes part of the
> identifier for a resource."

也就是说，`did:web:a.example?versionId=1` 标识的**不是**当前那份文档，而是"版本 1 那份"。三个参数都指向"另外一份东西"：

| 参数 | 3.2.1 的原文 | 本仓能不能给 |
|---|---|---|
| `versionId` | "Identifies a specific version of a DID document to be resolved" | 不能：没有版本历史 |
| `versionTime` | "the DID document that was valid for a DID at a certain time" | 不能：没有版本历史 |
| `hl` | "a resource hash of the DID document to add integrity protection, as specified in [HASHLINK]" | 不能：没有能与之对上的规范化字节 |

## 修之前是什么样

`resolve_with_metadata`、`resolve_representation`、`dereference` 三个入口都把这三个参数**解析出来、然后丢掉**，去解析当前文档，并报成功。实测（`did:web:a.example?versionId=1`）：

```
resolve_with_metadata   ok=True   error=None     <- 把当前版当成版本 1
resolve_representation  ok=True   error=None
dereference             ok=True   error=None
resolve 同时给 versionId 与 versionTime  ok=True   <- 两个选择器也照样"成功"
```

`resolve()` 那条其实是拒的，但拒的理由是解析器的（"this splitter... would silently drop the parameters"），不是"你要的版本我给不了"。同一个缺口，一处说得含糊，三处说成成功。

## 修之后

- `unavailable_parameter_problem(parts)` 一个判据，四个入口共用；
- 三个报码的函数给 `notFound`，`uibcDetail` 里带**原文句子**（读的人能自己找到依据），`resolve()` 抛 `DIDError` 带同样理由；
- `versionId` 与 `versionTime` **同时出现**也拒：3.2.1 没有给"版本 1 在时刻 T"的合成规则，挑一个用就是本仓自己发明；
- `service` / `relativeRef` **不在**拒绝名单里——它们是实现了的（第 94 轮的 `dereference`），不因为同属参数就被连坐；
- 语法错仍然是语法错：`versionTime=2020-12-20`（不是完整 XSD datetime）和 `.5` 亚秒精度在解析期就判 `invalidDid`，不会走到"版本要不要给"这一步；`versionId=`（空值）也是语法错；
- 未注册的参数（`?foo=bar`）继续读、继续放行：3.2.1 说"Support for all DID Parameters is OPTIONAL"，方法自定的参数名不归本仓判。

## 读数

| 项 | 改前 | 改后 |
|---|---|---|
| 新测试 | 12 failed / 6 passed（6 条是"不该拒"的守卫，本来就绿） | 18 passed |
| `resolve_with_metadata("…?versionId=1")` | `ok=True` | `notFound` + 原文理由 |
| 两个版本选择器同时给 | `ok=True` | `notFound`（无合成规则） |
| `?hl=…` | `ok=True` | `notFound`（无规范化可对） |
| `?service=…&relativeRef=…` | 正常 | 正常（不受影响） |

## 还没做的

- 真正的版本历史：需要方法侧给版本源（`did:webvh` 的日志是最接近的一个），今天一个都没有接。
- `hl` 的校验：HASHLINK 的哈希落在"资源表示"上，没有约定规范化就无从比较；等有了规范化再谈。
- `nextUpdate` / `nextVersionId` 相对"最新版"的语义，依旧依赖上一条。
