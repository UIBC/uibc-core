# did:plc 选一版只要走一遍日志——顺带改掉上一轮我自己写错的复杂度

上一轮报告里我写了"版本选择在 plc 上是每次重验前缀，长日志会退化成 **O(n²)**"。这句是**我编的**，不是量出来的。真实的代价是**走两遍**：`document_for_version` 先验一遍整条日志，再把前缀交给 `document()`，后者又验一遍前缀。代价是 O(n) + O(k)，也就是同一道题的**两倍**开销，不随长度平方增长。

这轮做两件事，顺序是"先量、再改"：

1. 把"一遍"变成可数的量：`verify_log` 调用次数。一次选版应该只走 **1 遍**。
2. 改到 1 遍，并且证明答案一模一样。

## 怎么改

- 从 `document()` 里抽出 `_render_state(did, last)`：一个状态的文档只由**结束那个状态的操作**决定（每条 `plc_operation` 自带完整的 `verificationMethods` / `alsoKnownAs` / `services`，所以"前缀渲染的文档"与"它最后一条操作渲染的文档"逐字段相同——这一条有测试逐版比对，不是推断）。
- `document_for_version` 改用 `_render_state(operations[position])`，不再构造前缀。
- 新增可选参数 `verdict=None`：调用方**已经有验过的结论**就交进来，不再重复验。`did.py::_selected_version` 现在把 `plc.resolve` 拿到的 `verdict` 直接传下去。
- `plc.resolve()` 自己也不再走两遍：它已经验完整条日志，就用 `_render_state(operations[-1])` 渲染，而不是再调一次 `document()` 让后者重验。

## 读数

| 路径 | 改前（`verify_log` 次数） | 改后 |
|---|---|---|
| `document_for_version(第 k 版)` | 2 | **1** |
| 经 `did.resolve("…?versionId=…")` | 2 | **1** |
| `plc.resolve()`（不选版本） | 2 | **1** |
| 6 条操作的本地日志，选第 4 版 | 2 | **1** |
| 输出文档 | 与前缀渲染逐字段相同 | 相同（有逐版比对测试） |
| 新测试 `tests/test_plc_version_cost.py` | **5 failed / 2 passed**（2 条是"答案不能变"的守卫，本来就绿） | **7 passed** |

计数用 `unittest.mock` 包住 `plc.verify_log`，只数遍数；**不测墙钟时间**——秒数说的是机器，不是代码。

## 一条防呆

"少干活"不能变成"少判"。`verdict` 参数只在结论是 `VERIFIED` 时被接受：调用方递一个 `state="INVALID"` 的结论进来，照样拒绝，不是照样出文档。这条单独一个测试。

## 还没做的

- 上一轮报告里的 O(n²) 说法仍留在那份交付件里（已交付的 md 不改），这里更正：**是两遍，不是平方**。
- `did:webvh` 一侧没有同型的重复 walk（`verify_log` 一次构建全部状态），所以不需要同样的改法。
- plc 的 72 小时时钟那一半仍未判；"日志是否完整"仍未判。
