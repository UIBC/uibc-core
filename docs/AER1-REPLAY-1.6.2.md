# AER-1 1.6.2 逐向量复跑：144 / 144

- 日期：2026-12-20
- 上游：`draft-zambo-aer1-26`，corpus **kit 1.6.2**
- Manifest：`https://zambo.dev/aer1/corpus.json`
- Evaluated-set digest：`sha256:90adb2fa49d6c5552c3884b18b34f66d1a00ec31414e551c5b7357276903b05d`
- 下载：73 个清单文件逐一与 manifest 的 SHA-256 相等；`vector_count=144, check_count=147`。
- 工具：`tools/aer1_vector_replay.py` + `tools/aer1_receipt_verifier.py`（二者都不 import `uibc_core`，也不 import 发布方 runner）。

## 结果

```text
python tools/aer1_vector_replay.py --kit <kit>
  49/49 vectors reproduced
  exit 0

python tools/aer1_receipt_verifier.py --kit <kit>
  95/95 vectors reproduced
  exit 0
```

**合计 144/144 个向量；按清单声明的 check_count 为 147（上面是向量级结果，不把未单独计数的 check 冒称已逐项报告）。**

## 1.6.2 新暴露并修掉的三件事

1. **Windows 读取语料默认编码**：`aer1_vector_replay.py` 的 `open()` 未指定 UTF-8，导致 `€ / \n / U+007F` 的 `x-encoding-reference` 向量被系统 locale 解码坏而误判 invalid。现在四个语料读取显式 `encoding="utf-8"`。这是本机环境问题，不是 AER-1 的缺陷。
2. **draft-26 可选 inner member**：1.6.2 新向量 `optional-inner-version` 与 `optional-inner-provenance` 允许 `canonical_bytes` 里的 `issuer_claims`/`receipt_schema_version` 缺省；仅当两边都有且不等才判 mismatch。旧文本把“单边缺失”当 mismatch，已按 1.6.2 行为收紧为“不能把缺失捏造成冲突”。
3. **旧固定计数**：receipt verifier 的结果门原来写死总数 94；1.6.2 增至 95。改为 `passed == total`，避免版本升级时出现“95/95 但 exit 1”的假失败。

## 边界

- 这是 **向量级 replay**，不等于 UIBC 收据格式获得 AER-1 conformance/认证。
- `docs/AER1-CROSSWALK-RESULT.md` 的 **33 类 COVERED + 1 类 PARTIAL** 是 2026-11-17/19 对 kit v1.5.7 的**类别级**交叉映射；它不是本次 1.6.2 逐向量结果的替代。
- 上游仍是 individual Internet-Draft；不是 RFC 或 WG 标准。
- 旧 1.5.7 记录保留在 [`AER1-REPLAY-FULL.md`](AER1-REPLAY-FULL.md)，不覆写历史。

## 复跑

```bash
# 从 corpus.json 的 files[] 下载全部 73 文件到 <kit>，逐个核对 sha256
python tools/aer1_vector_replay.py --kit <kit>
python tools/aer1_receipt_verifier.py --kit <kit>
```
