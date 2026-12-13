# did:webvh 版本选择：历史本来就算了，只是被扔掉

第 95 轮把 `versionId` / `versionTime` 全拒了，理由是"本仓没有版本历史"。这句话对**文档**成立，对**一个方法**不成立：

```python
# uibc_core/did_webvh.py, before this round
versions.append({"versionId": version_id, "versionTime": entry.get("versionTime"),
                 "state": state})
...
return {"document": versions[-1]["state"], "versions": len(versions),
        "latest": versions[-1], ...}
```

`verify_log` 逐条走哈希链，**每一版都验了签名、验了编号、验了时间严格递增**，然后把除最后一版以外的全丢掉。历史算出来了，只是没交出来——和"没算"是两件事，但对外表现一样：问版本 1 没东西可选。

## 现在

| 请求 | 结果 |
|---|---|
| `did:webvh:…`（无参数） | 当前文档，`didDocumentMetadata` 不带 `versionId` |
| `…?versionId=<日志里的 id>` | 该版状态；`didDocumentMetadata.versionId` 就是日志里那个字符串 |
| `…?versionId=<不存在的 id>` | `notFound`，detail 里列出日志有的全部 id |
| `…?versionTime=<T>` | **T 时刻有效的那一版**——即 `versionTime <= T` 里最晚的一版 |
| `…?versionTime=<早于创世>` | `notFound`，detail 里给最早一版的 id 和时间 |
| `…?versionId=…&versionTime=…` | 仍拒：3.2.1 没给合成规则 |
| `…?hl=…` | 仍拒：没有规范化可比哈希 |
| `did:web` / `did:key` / 其它方法带版本参数 | 仍拒，理由改说"该方法不交版本历史" |

`resolve` / `resolve_with_metadata` / `resolve_representation` / `dereference` 四个入口一致：

- `resolve` 返回选中那一版的状态，选不到抛 `VersionNotFound`；
- `resolve_with_metadata` 给 `notFound` + 详情（成功时 `didDocumentMetadata = {"versionId": …}`，这正是 7.1.3 里"a string"的那个属性）；
- `resolve_representation` 序列化的是**选中那一版**，不是当前版；
- `dereference` 的 `#key` 也在选中那一版里查——`?versionId=<v1>#key-3` 会 `notFound`，因为 v1 里根本没有 `key-3`。这一条是关键：不选版本就会拿后一版的键冒充前一版。

## 两处刻意的决定

1. **`versionId` 当不透明字符串比**。3.2.1 说"the version ID could be sequential, or a UUID, or method-specific"，把序号解析成整数会让 `01-x` 和 `1-x` 变成同一版。
2. **`versionTime` 用"**`<= T` 里最晚的一版**"**。原文是"the DID document that was valid for a DID at a certain time"——一份文档的有效期到下一版取代它为止，所以 `T` 正好等于某版时间点时属于那一版，落在两版之间属于前一版，晚于最后一版属于最后一版。

时间比较用字符串序：两侧都是 3.2.1 要求的 UTC 归一无亚秒 XML datetime，`verify_log` 对每一版都强制了这个格式，定宽字符串的字典序就是时间序。

## 读数

| 项 | 改前 | 改后 |
|---|---|---|
| 新测试 | 17 failed / 5 passed（5 条是"不改行为"的守卫） | 22 passed |
| `verify_log` 返回 | 只有 `latest` | `latest` + `history`（N 项，每项带 state） |
| `?versionId=<v1>` | `notFound`（"没有版本历史"） | v1 状态 + metadata 里的 versionId |
| `?versionTime=T` | `notFound` | T 时刻有效那版 |
| `did:web?versionId=1` | `notFound` | `notFound`（理由更准） |

## 还没做的

- `did:webvh` 之外没有第二个有版本的方法：`did:plc` 的日志（`did_plc.py`）同样是链，但还没有接到这套选择器上——下一轮最自然的接续。
- `hl` 校验、`nextUpdate`/`nextVersionId` 相对最新版的语义仍未做。
- 版本状态里的 `deactivated` 不参与选择：日志末版若已 `deactivated`，`versionTime` 仍会选它，而不是报"该时间点已停用"。
