# 验签底座合并规划（内部离线 SELF 备料 · 纯规划文档）

> 门禁未解除前不外发；本件只做能力盘点与分层规划，不实现密码学、不并入受控仓文件。
> 目标：把 G1–G10 各备料包留下的摘要重算/签名校验/包含证明复算缺口，归并到一个可复用的验签底座，明确哪些本地可做、哪些依赖外部库或在线件、哪些留位待拍板。

## 1. 在位验签能力盘点（仓内实测口径）

| 层 | 模块 | 在位能力 | 边界 |
|---|---|---|---|
| 规范化 | `canonical.py` | RFC 8785 JCS 确定性序列化；证据根摘要 | 浮点/非有限数拒绝； astral 键按 UTF-16 序 |
| 不对称签名 | `ed25519.py`、`signing.py` | Ed25519/EdDSA 验签（RFC 8032 钉官方向量）；HMAC-SHA256 对称 | 纯 Python 非常量时间；侧信道抗性须换原生实现 |
| DI 证明 | `di_eddsa.py` | Data Integrity `eddsa-jcs-2022` 双哈希 + EdDSA 验签 | 仅该 cryptosuite；浮点文档拒绝 |
| COSE/SCITT | `cose_min.py`、`scitt_cose.py` | 自有 COSE_Sign1(EdDSA) 验签；外部 SCITT/COSE 读取；RFC 9162 独立复算包含根 | 自有封印够验；外部 corpus 仍有未读标签；不写外部信封 |
| 其他签名族 | `sm2.py`、`rsa.py`、`p384.py`、`eth_sig.py`、`keccak.py`、`jwk_curves.py` | SM2/RSA/P-256/384/eth 签名与曲线读取 | 部分止步标识侧，未闭环验签 |
| 透明锚定 | `merkle.py`、`tlog.py`、`anchor.py`、`tsa.py` | Merkle 树、OTS/tlog 锚定、时间戳 RFC 3161 校验 | 不运营透明服务；无第二独立见证联署 |
| 判定归一层 | `verify.py`、`interop_result.py`、`answer_schema.py` | PASS/FAIL/INCONCLUSIVE 与七态；作用域报告；checked/not_checked 分离 | 验签失败不回退 ALLOW；INCONCLUSIVE 不升 VERIFIED |

## 2. 备料包留下的验签缺口（归并）

| 来源包 | 形状层已备 | 待补验签件 | 归类 |
|---|---|---|---|
| G2 SD-JWT | `_sd`/Disclosures/vct/status/cnf/presentation 识别 | `_sd` 披露摘要 SHA-256 重算；JWS 签名校验 | A 本地密码学件 |
| G3 持方绑定 | cnf/proof/挑战一致性与缺失分化 | KB-JWT/presentation 签名校验；JWK Thumbprint（RFC 7638）指纹重算 | A 本地密码学件 |
| G4 X.509 | 链闭合/锚匹配/有效期/撤销状态分化 | 证书链签名密码学校验；信任锚路径构建；OCSP/CRL 在线拉取 | B 外部库 + 在线件 |
| G8 SCITT 收据 | 信封要素/摘要匹配/锚定形状/证明完整性 | 收据签名校验对接 `scitt_cose`；包含证明复算复用独立 RFC 9162 walk | A 本地（复用在位） |
| G9 后量子 | 传统+PQ 组合一致性与算法留位 | ML-DSA-65/87、FN-DSA 混合双验 | C 留位件（时点待拍板） |
| G7 委托回执 | 回执形状/失败分化/理由定位 | 回执签名校验（复用 `agent_card_receipt` Ed25519 路径） | A 本地（复用在位） |
| G5 状态列表 | 位串/状态词/回退拒绝/群体隐私 | 列表签名与颁发方校验（外部签名清单读取器在位） | A 本地 + B 在线分发 |

## 3. 目标底座分层（自底向上）

1. **编码与规范化层**：JCS canonical；base64url / multibase / CBOR 编解码；字节绑定与摘要口径统一。
2. **摘要与指纹层**：payload hash、JWK thumbprint、`_sd` 披露摘要；摘要按 canonical 重算，不信自报。
3. **单算法验签层**：Ed25519/EdDSA、SM2、RSA、P-256/384、eth 签名；逐算法隔离失败码。
4. **组合/混合层**：传统 + 后量子双验门（G9）；两类齐备方可准入，缺一类分化；PQ 算法在位前留位不实现。
5. **透明与包含层**：Merkle/RFC 9162 独立 walk、OTS/tlog 锚定；第二实现同向量对照，避免共享算术。
6. **撤销与新鲜度层**：状态列表、OCSP/CRL、有效期；撤销来源缺失记 INCONCLUSIVE，不折 PASS。
7. **判定归一层**：七态/证据分级/失败分化/非成功留痕；统一作用域与 checked-not_checked。

## 4. 统一接口口径（规划，不写代码）

- **输入信封**：`{digest, hash_alg, alg, key_ref, signature, binding, revocation, policy}`。
- **输出报告**：`{verdict, evidence[], problems[], checked[], not_checked[], scope, self_attested/self_run/external_run}`。
- **校验纪律**：
  - 验签失败或不可验 → 不回退 ALLOW；`INCONCLUSIVE` 不升 `VERIFIED`。
  - UNKNOWN/SKIP/403/挑战页/超时不计 PASS；缺证据不升档。
  - 每条拒绝理由定位到跳/主体/时点/键；非成功行动留痕。
  - 独立复算路径不与输入构造共享算术；第二实现同向量对照。
  - 在线端点必须调用方给，无默认 URL；不运营注册中心/透明服务/根锚。

## 5. 依赖与待拍板项

- **纯 stdlib 边界**：Ed25519/JCS/哈希在位；后量子（ML-DSA/FN-DSA）无 stdlib 实现，需外部库（选型待 owner 拍板）。
- **X.509 链构建**：依赖 `cryptography` 路径构建与锚评估；当前仓内仅只读解析。
- **在线撤销**：OCSP/CRL 拉取属在线件，端点、时效、缓存策略待定。
- **待拍板**：签名根选型、后量子参数集与时点、SD-JWT/DI 承载优先级、外部密码学库引入边界、验签件并入受控仓的次序。

## 6. 门禁依赖

- 本规划为内部离线件，可继续备料；不产生外部动作。
- 验签件实现、并入仓内、对外引用前：过十二门 + AITB strict seal 出回执 + pre_push_gate 登录=owner 核对 + 逐件 L3 原话授权；落款只取 `signature.py`。
- 独立第三方干净克隆复跑前，所有验签结论记 self-attested/self-run，`external_run=false`；不宣称"最先进/全面超越/整体领先/断崖式领先"。
- 回传家机须走交班包/`home_sync` 并做 SHA256 校验；分叉不得擅自覆盖。
