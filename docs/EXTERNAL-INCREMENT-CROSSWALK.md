# 外部竞品与标准增量对照（2026-12-17，公司机内部离线备料）

> **证据纪律**：本件为内部只读调研。草案条目已标注 fetch 来源；开源/学术件为检索所见，测试例数、Grade、集成均为对方自述，我方未独立复跑。版本与可达性写入对外台账前须逐条复核。门禁未解除前不外发、不投稿、不联系第三方。
>
> **缩写撞车提醒**：仓内既有 `AAT` 指 sharif《Agent Audit Trail》审计链；本文件里 niyikiza 的 `AAT` 指 *Attenuating Authorization Tokens* 衰减授权令牌，两者不是一回事，引用时写全。

## 1. 本轮新增对象（清单 §2 此前未收录）

### 1.1 IETF Internet-Drafts（标准邻域）

| # | 草案 | 作者/标题 | 时点 | 我方已核程度 | URL |
|---|---|---|---|---|---|
| D1 | `draft-asor-wimse-agent-delegation-chain` (DT) | Verifiable Attenuated Delegation for AI Agent Chains | -00，2026-08；datatracker 到 -04（2026-12-06） | 已 fetch -00 原文核对算法与属父规则；-04 未逐条比对 | https://www.ietf.org/archive/id/draft-asor-wimse-agent-delegation-chain-00.html ; https://datatracker.ietf.org/doc/draft-asor-wimse-agent-delegation-chain/ |
| D2 | `draft-niyikiza-oauth-attenuating-agent-tokens` (AAT) | Attenuating Authorization Tokens for Agentic Delegation Chains | -00，2026-03-16 | 已 fetch 原文核对双类型、不变量 I2/I4/I5/I6、PoP 绑定 | https://www.ietf.org/archive/id/draft-niyikiza-oauth-attenuating-agent-tokens-00.html |
| D3 | `draft-prakash-aip` (AIP) | Agent Identity Protocol: Verifiable Delegation for AI Agent Systems | -02，2026-10-10（2027-04-13 过期） | **已 fetch -02 目录与摘要核对**：编码中立委托链模型 + 单一衰减不变量 + 规范验证算法；两编码=JWT 链（每链命名下一持方密钥）与 Biscuit token + Datalog 策略；验证 V1–V7（链完整性/根绑定/深度/结构衰减遍历/委托上下文/请求授权/有界陈旧性撤销）+ Verification Result；标识 DNS 与自证两方案，身份文档 RFC 8785 JCS 自签；绑定 MCP/A2A/HTTP；生命周期含有界深度、临时代理授予、密钥轮换、撤销；与 AIMS 并列；附录 A 跨组织委托需求映射；有 Python 参考实现与 Rust 实现（自述未复跑） | https://www.ietf.org/archive/id/draft-prakash-aip-02.html ; https://arxiv.org/pdf/2603.24775 |
| D4 | `draft-atakora-wimse-sadp-delegation` | Capability-Bound Delegation Chains with Scoped Context Disclosure | -01，2026-09-21 | 已 fetch 原文核对衰减六规则、caveat 累积、父承诺哈希、错误分类 | https://datatracker.ietf.org/doc/draft-atakora-wimse-sadp-delegation/ |
| D5 | `draft-fane-opena2a-aip` | OpenA2A Agent Identity Protocol（作者 A. Fane，Individual Submission，Standards Track） | -03，2026-09-30 发布，2027-04-03 过期 | **已逐条 fetch -03 核对**：五要素=多因子行为信任分、ATX 便携签名凭证、RFC 9162 Merkle 透明日志、DID、结构化能力词表；三符合级 Level1 Local / Level2 Managed / Level3 Federated；Ed25519 私钥 64/公钥 32，标识 `aim_`+SHA-256(公钥)前 8 hex；混合 ML-DSA-65 公钥 1952/私钥 4032，混合签名 64+3309 字节；DID 分 provider 层 did:web 与生态层 did:opena2a（informative）；旧自有方法（-00~-02）转 deprecated 别名；授权划归伴生 AAP（Agent Authorization Protocol），AIP 只管身份/能力声明/验证/信任；Appendix B 变更说明未逐条拆 | https://www.ietf.org/archive/id/draft-fane-opena2a-aip-03.html |
| D6 | `draft-drake-agent-identity-registry` | Agent Identity Registry System: Hardware-Anchored Identity | -02，2026-04-28 | 已 fetch 原文核对五信任层、三层治理、SD-JWT 选择性披露、签发与监控解耦 | https://datatracker.ietf.org/doc/draft-drake-agent-identity-registry/02/ |
| D7 | `draft-diaconu-agents-authz-info-sharing` | 跨域授权信息共享（`vc+jwt`、AAVC 配置档、域信任列表） | -01，2026-08-04 | 已 fetch 原文核对必填声明、域信任列表、跨域策略映射、委托记录字段与链哈希 | https://datatracker.ietf.org/doc/html/draft-diaconu-agents-authz-info-sharing-01 |
| D8 | `draft-burls-mtac` | Merkle Tree Agent Certificates（批量签发 + ML-DSA-65 签树头） | -00，2026-07-21，2027-01-22 过期 | 已 fetch 原文核对批量树头单签、对数 inclusion proof、witness 联署、declared scope 自报、邻近实现 CIRISVerify | https://www.ietf.org/archive/id/draft-burls-mtac-00.txt |

### 1.2 学术与开源（自述，未复跑）

| # | 对象 | 形态 | 要点 | URL |
|---|---|---|---|---|
| O1 | AuTHENA（arXiv 2612.19981v1，2026-12-12 提交，107 页 23 图，cs.CR；DOI 10.48550/arXiv.2612.19981，DataCite 待注册） | 学术论文（非可安装 SDK） | 作者 Yue Guo、Harish Karthikeyan、Leo de Castro、Antigoni Polychroniadou、Larry Ray Voss、Jeremy Wimmer、Brenden Lane、Zack Anderson、Sumitra Ganesh。四步可信执行框架：agent 不持长寿命密钥，持短期 scope token（OAuth 2.0 扩展细粒度机器可读 verifiable scope），绑用户/operator；敏感场景 ZK 证明在不泄露意图值/特征前提下验证动作落在授权范围内；NL 指令→机器可读 scope 解释器，用户审阅确认后签发，接收端点验证；形式化证明安全属性；实现走 OAuth 2.0 RAR、JWT access token、DPoP，现有授权服务器/网关可支持；论文指 Amazon AgentCore、PAP（Poppy，Sierra AI+Meta）未完全覆盖缺口。**论文件，无独立开源 SDK；此前"三对象"口径以本摘要为准** | https://arxiv.org/abs/2612.19981 |
| O2 | creduent（Rust SDK, crates.io） | 开源协议 SDK | **2.9.0**（H4 crates API 坐实；发布时点与全量下载量为自述，未复跑）；License Apache-2.0；Rust MSRV 1.75；4 版本；仓库 `github.com/idevsec/creduent-rs`，作者 Kashish Kanojia，IDevSec steward；Ed25519 + ed25519-dalek + RFC 8785 JCS 本地验签；可选 reqwest+tokio http feature；集成 rig/rmcp/langchain_rust/autoagents/tower/axum；含 admission 评估、沙箱守卫、PoP 头、IBRL 限流；协议站 idevsec.com/creduent | https://crates.io/api/v1/crates/creduent |
| O3 | `@agenticprimitives/delegation`（npm） | 开源委托原语 | **1.0.0-alpha.50**（H4 npm registry API 坐实；版本数/依赖/下游/周下载为自述，未复跑）；License MIT；仓库 `github.com/agentictrustlabs/agenticprimitives`；42 版本、2 依赖、11 下游、周下载 2101（自述未复跑）；**Alpha testnet-only，未上生产**（待第三方合约审计 + 治理密钥轮换）；EIP-712 签名授予，caveats（时间窗/价值上限/目标方法/法定人数），链上撤销，JTI 重放保护，fail-closed；SessionManager 绑会话签名密钥，私钥信封加密；principal 为 Smart Agent 地址，凭证轮换后委托存活；custody 与 delegation 结构隔离，委托不能升级账户控制；ERC-7710/1271 方向 | https://registry.npmjs.org/@agenticprimitives/delegation |
| O4 | `agent-passport-system`（PyPI） | 开源 SDK | **5.0.1**（H4 PyPI API 坐实；发布日期为页面自述，未复跑）；License Apache-2.0；Python 3；仓库 `github.com/agent-passport-system/agent-passport-python`；PyPI publish attestation（GitHub Actions 签发、PyPI 2026-11-28 验证）；5.0.x 迁移：reservations 需同 verifier 签发的 handle；确定性 JSON 序列化、身份创建/签名/验签/过期；版本史 0.1.0(Mar 7)→2.0.0(Apr 21)→5.0.0(Nov 29)→当前 5.0.1；**H4 包页坐实**：旧 `Delegation`（`create_delegation`/`sub_delegate`/`verify_delegation`）为 pre-draft 兼容面，**deprecated and frozen**，不在 draft-03 路径；新工作用 `AuthorityDelegationV1`（`aps:authority-delegation:v1`，draft-pidlisnyi-aps-03 §3.1，七面收窄，链验证返回 valid/invalid/indeterminate/unsupported 四态，显式 `now` 与 caller-supplied key，信任/撤销 resolver + 内存支出账本） | https://pypi.org/project/agent-passport-system/ |

### 1.3 本轮新增候选（2026-12-17 检索；D9–D12、O5–O8 已 fetch 摘要/包页复核，实现数字自述未复跑）

| # | 对象 | 形态 | 要点（fetch 复核；测试/性能数字自述） | URL |
|---|---|---|---|---|
| D9 | `draft-pidlisnyi-aps-00`（APS，Informational，2026-03-27，2026-09-28 过期） | IETF 个人提交草案 | **已 fetch 摘要/目录坐实**：Ed25519 护照 + `did:aps:z<base58btc 公钥>`；七面产品格衰减 Scope/Spend/Depth/Time/Reputation/Values/Reversibility，委托为格上单调函数；级联撤销、撤销不可逆、执行时复检；三签政策链 ActionIntent→PolicyDecision(allow/deny/escalate)→PolicyReceipt，政策引擎分确定性门（scope/signature/revocation/attribution/spend）与咨询路径（deception/proportionality）；八不变量 INV-1~8；三工件 AuthorizationWitness（执行时格位置快照）/ConstraintVector（逐维评估+余量）/ConstraintFailure（结构化拒绝定位失败维）；治理原语 Charter/OfficeRegistry/ApprovalPolicy/SuccessionEngine/Federation；威胁模型三类对手（adversarial agent/messaging/runtime），运行时入侵出协议保证。参考实现 TS v1.27.0（1,634 tests/421 suites）、Python v0.7.0、MCP v2.16.0（120 tools），Apache-2.0，自述未复跑；DOI 10.5281/zenodo.18932404 / 10.5281/zenodo.19260073 | https://www.ietf.org/archive/id/draft-pidlisnyi-aps-00.html |
| D10 | `draft-helixar-hdp-agentic-delegation-01`（HDP v0.1，2026-08-03） | IETF 个人提交草案 | **已 fetch 摘要坐实**：人授权事件绑会话，每跳签名 hop 进 append-only 链；仅用 issuer Ed25519 公钥 + session_id 离线验全链，无注册表/网络/第三方锚；token_id UUID v4、issued_at/expires_at 毫秒、默认 24h、`parent_token_id` 再授权链；hop 记录 action_summary/parent_hop；双防重放=短 TTL + 会话绑定（session_id ≥128 位熵）；定位为 UCAN/ZCAP-LD 等 capability 格式的执行审计 trail 补充；主体身份字段可与审计部分分离（隐私）。v0.1 hop 签名由 issuer 用与根签同密钥产生；链完整性（无尾随 hop 省略）为单独属性 §10.4 | https://datatracker.ietf.org/doc/html/draft-helixar-hdp-agentic-delegation-01 |
| D11 | `draft-sweeney-wimse-credential-delegation-01`（CDS，2026-10-13） | IETF WIMSE 草案 | **已 fetch 摘要坐实**：OAuth 组合 profile：RFC 8693 Token Exchange + RFC 9449 DPoP + RFC 9396 RAR + CIBA；临时密钥对；能力形令牌绑操作/资源；凭证包裹不暴露底层 OAuth 令牌；同意门控异步委托（CIBA 派生，同意记录留存 ≥90 天，放宽/过期/operator 变更/安全事件须重新同意）；实时级联撤销（1s 失效本 DT、5s 级联子树、401 `delegation_revoked`、不可变撤销事件）；审计链；链深上限 5；DT 默认 15 分钟、上限 1 小时；`prf`  receipt 交叉引用父子 jti + 双方 DID 防拼接；strict JSON（重复成员名/超 IEEE 754 范围整数拒）；模型身份/checksum 自证，运行时证明出范围。自述 20 条 ASOR 向量 + 4 条 scope-class 全过（commit 09f9488），未复跑 | https://www.ietf.org/archive/id/draft-sweeney-wimse-credential-delegation-01.html |
| D12 | `draft-singla-agent-identity-protocol-01`（AIP，2026-04-18，2026-10-20 过期） | IETF 个人提交草案 | **已 fetch 摘要坐实**：CC0；DID + capability 授权 + 密码委托链 + 确定性校验；`did:aip`；JWT/JWK/DPoP/CRL 模式；三安全档；对标 NIST SP 800-63-4 AAL2、零信任；最短权限；Capability Manifest；D-1 子不得获父不持有的能力；`max_delegation_depth` 默认 3。链校验 Step 8a–8j：合法 JWT；depth==index；depth 不超根 max；签名（i=0 iss=principal.id，i>0 iss=delegated_by）；链接 `delegated_by[i]==sub[i-1]`；代理撤销；**无重复 AID（无环/无重复）**；token 有效；**全链 principal.id 字节一致**；**principal 非代理（不以 did:aip 开头）**。链过期：父链过期则凭证结构性失效，须重获委托而非只刷新凭证；预期链刷新（最近到期 10% 或 24h 孰小） | https://www.ietf.org/archive/id/draft-singla-agent-identity-protocol-01.html |
| O5 | `authsec-sdk`（PyPI 4.7.3） | 开源 SDK | **已 fetch 包页坐实**：Python ≥3.10.11；OAuth+RBAC 保护 MCP 服务端；agent 侧取 M2M / on-behalf-of（XAA/ID-JAG）委托令牌；SPIFFE/SPIRE SVID；令牌缓存至近过期，401 清缓存重试一次；scope 必须在目标服务器 `scopes_supported` 登记，未知 scope 与"待批准"不可区分；`preferred_mode` 可硬错误拒绝静默降级到 M2M。许可证包页未明示 | https://pypi.org/project/authsec-sdk/ |
| O6 | `csp-agent-passport`（PyPI 0.2.1，Pre-Alpha，2026-05-27） | 开源 SDK（alpha） | **已 fetch 包页坐实**：Apache-2.0；OIDC/OAuth 2.0 Token Exchange/JWT/NIST SP 800-63-3 IAL/AAL/FAL 传播；链衰减签发 + 复核；Verifier `verify(token, chain=[...])` root-first 逐跳复核签名/时间窗/可信 issuer/受众精确匹配/IAL/AAL/FAL 下限/必需 scope；异常分 VerificationError / IssuanceError 两支；IAL 单调性沿链传播；示例对 hermetic mock OIDC 跑通，live CSP 集成待配置；未复跑 | https://pypi.org/project/csp-agent-passport/ |
| O7 | `agent-identity-bridge` AIB（PyPI 2.13.4；页注已有 2.16.0） | 开源协议/网关 | **已 fetch 包页坐实**：Apache-2.0，Python ≥3.11；单便携身份跨 MCP/A2A/ANP(DID)/AG-UI；凭证翻译 A2A Agent Card ↔ MCP Server Card ↔ DID Document；护照生命周期 permanent 365d / session 1–24h / ephemeral 5min；委托链 capability 子集；Merkle 审计链 SHA-256 + O(log N) 证明；M-of-N RSA-PSS 多签 + 90 天轮换；OIDC 绑定 Entra/Okta/Auth0/Keycloak；GDPR crypto-shredding；联邦 .well-known + JWKS 交换；27 错误码；29 模块；自述未复跑 | https://pypi.org/project/agent-identity-bridge/2.13.4/ |
| O8 | OAP（arXiv 2603.20953v1，2026-03；Apache-2.0，DOI 10.5281/zenodo.18901596） | 学术论文 + 参考实现 | **已 fetch 摘要坐实**：工具调用前同步拦截、声明式策略评估、签名审计记录；授权函数 `authorize(T,P,Π)→(D,L)`，D∈{ALLOW,DENY,ESCALATE}；五性质：确定性、完备性、fail-closed（P 无效/过期/挂起/策略不可用→DENY）、不可绕过、可审计。威胁模型：注入 / compromised sub-agent / 合法或非法凭证 / 参数操纵；信任假设：框架正确调 hook、策略引擎确定性、Ed25519 密钥未泄露。不防：授权范围内意外副作用、内容级攻击、框架运行时被攻破、侧信道、内核漏洞。自述中位 53ms（N=1,000）、对抗 4,437 决策/1,151 会话，宽松策略社工 74.6%、限制性策略 879 次 0%；对标 PCAS（Datalog 参考监控）/AgentGuardian/Safiron/Proof-of-Guardrail(TEE)，均未复跑 | https://arxiv.org/pdf/2603.20953v1 |
| O9 | HDP 论文（arXiv 2604.04522v1，2026-04） | 学术论文 | 与 D10 同源；要点已并入 D10 行；未单独 fetch 复核 | https://arxiv.org/pdf/2604.04522v1 |

## 2. 能力点 × 我方在位件 对照

> 在位件：`delegation_chain.py`（委托链读取）、`delegator_right.py`（授权来源）、`authority_quorum.py`（按方计数）、`authority_age.py`（授权年龄）、`holder-binding/`（持方指纹骨架）、撤销清单读取器、`scitt_cose.py`（RFC 9162 包含根）。

| 能力点 | 草案/对方做法 | 我方在位落点 | 对齐判断 | 备注 |
|---|---|---|---|---|
| 父子链字节承诺防拼接 | D1/D2 `par_hash` = base64url SHA-256(父 JWS Signing Input)；子不能改挂更宽父 | `delegation_chain.py` 父链摘要按父体 canonical 字节重算，不信记录自报；先验签名后对链序 | 同形在位 | 摘要口径差异：草案 digest 父 JWS Signing Input 字节；我方 digest 父体 canonical 字节，待核是否等价 |
| 验证步骤编排 | D3 V1–V7：链完整性→根绑定→深度→结构衰减遍历→委托上下文→请求授权→有界陈旧性撤销；Verification Result | 我方在位检查：摘要重算→根钉→depth_exceeded→子集衰减→派发上下文/绑定→派发授权八检查→撤销读取器；对账三值/七态 | 部分对位 | 步骤编排同构；我方额外有按方计票、历史迁移态与不可比分层；D3 V7 有界陈旧性（bounded staleness）的 stale 阈值口径待对齐 |
| 单调衰减（只能收窄） | D1 属父：actions/locations 子集、约束集合子集、父约束不得在子缺席（缺席=无界）、exp 不降、max_depth 不升；D2 I4 工具子集 + 参数键集合一致 + 约束属父 | `widens_tools / widens_arguments / widens_audience / widens_expiry / widens_budget` 子集衰减；`delegator_right` 越权/来源移除/祖先范围移除 | 核心在位 | 参数级结构化约束词表见 §3 缺口 G-A1 |
| 深度有界 | D1 `del_max_depth` 不被子抬高；D2 I2 深度恰好 +1、不跳层、不超根上限；D4 `max_delegation_depth` 子 ≤ 父 −1，结构嵌套上限 8 | `delegation_chain.py` `depth_exceeded`；祖先撤销传导 | 在位 | 我方上限语义（绝对上限 vs 剩余计数）待核与草案对齐 |
| D4 衰减六规则 | ① issuer 连续（子 issuer=父 holder）；② action 相等（本版不可扩大/替换）；③ resource 前缀收窄；④ expiry 收窄；⑤ depth 递减；⑥ caveat 累积（父 caveat 子必须保留，只能加不能丢；父不得含 `no_further_delegation`） | `delegation_chain` 工具/受众/有效期/预算子集衰减；`delegator_right` 来源移除；骨架 `d4-attenuation-rules-verify/` 补 issuer 连续/action 相等/resource 前缀/caveat 累积/禁再委托 | 部分在位→骨架已补 | 未知 caveat fail-closed 取值判定留位；与我方 UNKNOWN 分化一致 |
| D4 父承诺哈希 | `parent_grant_hash` = base64url SHA-256(完整父 grant 含签名的 canonical JSON) | 父链摘要按父体 canonical 字节重算，不信自报 | 同形在位 | 口径差异：D4 哈希含父签名整体；我方摘要重算口径待核是否覆盖签名段 |
| 委托/执行双类型结构分离 | D2 `aat_type: delegation`（派生用，不授权调用）/ `execution`（授权调用）；边界由令牌结构表达，不靠执行点判断 | 骨架 `delegation-token-type-verify/` 已补类型枚举、叶子须 execution、委托令牌不授权调用；链读取在位 `delegation_chain.py` | 骨架已补 | 是否对齐 D2 双类型的标准深度决策（清单 §6 第 3 项）不代决 |
| 持方绑定 / 类型转换换键 | D1 cnf + DPoP；D2 类型转换时子父 JWK 指纹必须不同（RFC 7638 比指纹，不比 raw JWK） | `holder-binding-verify/` 已做 RFC 7638 指纹重算与持方证明形状；跨类型换键检查未在位 | 部分在位 | G-A3 跨类型指纹分离检查位 |
| 闭世界参数约束 | D2 约束键在→参数必须在；参数在→约束键必须在；参数值满足约束 | `widens_arguments` 覆盖参数收窄；键集合双向一致性未单独成码 | 部分在位 | G-A4 参数键集合双向对账位 |
| 约束词表标准化 | D1 `max / one_of / not_one_of / prefix / rank`；未知约束 fail-closed | 我方约束偏工具/受众/有效期/预算维度；无统一参数约束词表 | 缺口位 G-A1 | 离线可备料词表与负对照；未知约束拒判口径与我方 UNKNOWN/DEFECT 分化一致 |
| 法定人数按方计数 | O3 caveat 含 quorum；D 族未细化 | `authority_quorum.py` 按 distinct attester 计数；二次作答只算刷新；fresh/stale/skewed 三态 | 在位且为我方窄缝 | 同一 attester 二次作答不凑票；重复拷贝不凑法定人数 |
| 撤销与子树传导 | D1 短 TTL + Status List；撤销可按本地策略连带子树；我方 `ancestor_revoked` 祖先撤销传导 | 撤销清单/密钥撤销读取器；祖先撤销传导 | 在位 | 撤销分发第三方独立确认仍卡外部（清单 §3.2） |
| 重放保护 | D2 PoP 绑本次请求参数（JCS 规范化哈希）；O3 JTI 重放保护 | 骨架 `freshness-silence-pop-verify/` 补 JTI 重放、arg_hash 摘要不符、绑定断裂；G3 持方绑定骨架含重放负对照 | 骨架已补 | 见 G-A5 |
| 身份文档自签规范化 | D3 身份文档 RFC 8785 JCS 自签，排除签名字段；O2 同 | `canonical.py` JCS；DI eddsa-jcs-2022；`agent_card_receipt` 去顶层 signatures 一次 | 在位 | — |
| 选择性披露 / 隐私分层 | D6 证明 trust tier 不泄露 URN（SD-JWT disclosure/VC）；D7 域信任列表：验签通过不等于隐式信任域 | `privacy.py` 分级脱敏；G2 SD-JWT 结构识别；骨架 `domain-trust-list-verify/` 补显式信任域配置（issuerDomain/VC type/scope/expiry） | 骨架已补 | 域信任归属属联邦边界决策（清单 §6 第 4 项） |
| D6 硬件信任分层 | 五信任层 sovereign/portable/enclave/virtual/declared；硬件指纹 SHA-256 SPKI DER；签发与行为监控解耦；信任层是起点信号非裁决，长期信任靠声誉 | 我方证据分级 C0–C5 按证据在场等级；七态封顶 INCONCLUSIVE | **不同轴，不可混称** | D6 测硬件锚定强度，我方测证据在场等级；不可把硬件 tier 等同于我方证据档；我方无 TPM/PIV 硬件核验位（卡外部） |
| D7 跨域委托记录 | 委托记录 `delegator_id/domain`、`delegatee_id/domain`、`timestamp`、`granted_scope`、`expiration`（不得超委托方 VC 过期）、`chain_hash` 跨域链承诺；跨域策略映射不得推定声明语义等价 | `delegation_chain` 链序与父承诺；`grant_not_in_window` 窗口判定；祖先撤销传导；骨架 `cross-domain-delegation-record-verify/` 补记录字段 schema、chain_hash 匹配、有效期不超父 | 骨架已补 | 跨域策略映射归属属联邦边界决策（清单 §6 第 5 项） |
| 批量凭证（Merkle 证书） | D8 批量为签发单位，ML-DSA-65 单签树头（RFC 9162 §2.1 树），每代理得对数 inclusion proof；离线四步本地算；witness 独立密钥联署批次根；`declared scope` 为签发时自报参数，本件不定运行时授权；邻近实现 CIRISVerify（AGPL-3.0）RFC 6962 树头混合 Ed25519+ML-DSA-65 双签、N-of-M 联署分视图检测 | 我方 Merkle/RFC 9162 包含证明在位；批量签发与树头单签未做；witness 联署卡外部第二独立见证 | 观察位 | 签发运营属外部动作；离线仅记形状位；D8 明示 declared 自报不可当授权——与我方"摘要重算不信自报"同向；batch identifier 未绑定 log_id，不可作认证标识 |
| 后量子混合签名 | D5/D8 ML-DSA-65；D1 可选 ML-DSA；D3 混合 Ed25519+ML-DSA-65 | `pq-hybrid-signature/` 留位；当前仅 Ed25519/SHA-256/RFC 6962 | 留位在位 | 上线时点与参数集待 owner 拍板（清单 §6 第 2 项） |
| 结果证据分级 / 信任升级 | D3 completion block 三级：self-reported / counter-signed / third-party attested | `claims.py` C0–C5 随凭证；缺证据不升档；self/干跑不冒充外人 | 在位且为我方窄缝 | 三级对应 C2 / C3 / C4–C5，映射可入 crosswalk |
| 裁决四态 / 五值分化 | O4 `AuthorityDelegationV1` 链验证返回 valid/invalid/indeterminate/unsupported | 我方七态 VERIFIED/INVALID/REVOKED/EXPIRED/INCONCLUSIVE/UNSUPPORTED/UNRESOLVED；对账三值 PASS/FAIL/INCONCLUSIVE；不可比三态 DEFECT/GAP/UNKNOWN | 部分对位 | 对方 indeterminate≈我方 INCONCLUSIVE，unsupported≈我方 UNSUPPORTED；我方额外保留 REVOKED/EXPIRED/UNRESOLVED 历史迁移态与不可比分层；四态语义映射待并入受控仓前逐条对齐 |
| 跨域身份链 vs 单域委托 | D1 明确 cross-domain 身份链与交易令牌不提供链式密码学衰减 | 我方委托链聚焦单信任域内衰减；跨组织联邦边界未定 | 边界位 | 对应清单 §6 第 5 项联邦边界 |
| D9 七面格衰减 | Scope/Spend/Depth/Time/Reputation/Values/Reversibility 七维产品格，委托为格上单调函数 | 我方在位收窄维：tools/arguments/audience/expiry/budget/depth；Reputation/Values/Reversibility 三维未单列 | 部分在位→留位 | 声誉/价值观/可逆性是否纳入委托衰减格属理论与选型决策，不代决；现有格可扩展位留痕 |
| D9 三签政策链 | ActionIntent→PolicyDecision(allow/deny/escalate)→PolicyReceipt；引擎分确定性门（scope/signature/revocation/attribution/spend）与咨询路径（deception/proportionality） | 我方承诺先于派发、`phantom.py` 拦截调用留痕哈希链、回执锚定；对账三值 PASS/FAIL/INCONCLUSIVE；不可比三态 DEFECT/GAP/UNKNOWN；决策词表 `ALLOW/HOLD/DENY` | 部分对位 | 对方咨询评估路径（非确定性）与我方不可比分层相邻；`escalate` 对位我方 `HOLD`（挂起待上级裁决，不静默放行），映射在位；意图-决策-回执绑定我方有回执链但未拆三签面 |
| D9 三工件 | AuthorizationWitness 执行时格位置签名快照；ConstraintVector 逐维评估+余量；ConstraintFailure 结构化拒绝定位失败维 | 我方 `phantom`/回执锚定做执行时刻留痕；`reason-locator` + 失败分化定位归因；`capabilities` 三态；`constraint-headroom-verify/` 逐维余量 | 部分在位 | 逐维余量已由 G-A9 覆盖；失败维清单由 reason-locator 定位到路径/行/子串；结构化失败维枚举可并入受控仓时随词表复算 |
| D9 治理原语 | InstitutionalCharter/OfficeRegistry/ApprovalPolicy/SuccessionEngine/Federation，宪章限职务、职务限委托、委托限动作 | 我方跨组织联邦边界未定；机构职务/继任/章程原语未做 | 观察位 | 属外部治理与联邦选型，离线仅记形状位；不对外主张 |
| D9 威胁模型 | 三类对手 adversarial agent/messaging/runtime；运行时入侵超出协议保证；无外部网关时保证以 agent 合作为条件 | 我方 `phantom` 拦截调用留痕；零证据运行期硬拒；独立第三方验证前结论标 self-attested | 部分对位 | 对方明示 runtime 失陷不担保；我方同样不担保被攻破的运行环境，phantom 只留痕不防篡改；边界口径一致 |
| D12 链无环/无重复主体 | Step 8g：同一 AID 不得在链上出现两次（无环/无重复），违者 `delegation_chain_invalid` | `delegation_chain.py` 有祖先撤销传导与父链摘要重算；重复主体/环检测由 `chain-subject-integrity-verify/` 覆盖 | 已备料 | 重复主体成环、同主体两跳混入负对照（G-A11） |
| D12 根主体一致性/主体非代理 | Step 8i：`principal.id` 全链字节一致；Step 8j：根主体不得是代理（不以 `did:aip` 开头） | 委托记录有 delegator/delegatee；根主体一致性/类型由 `chain-subject-integrity-verify/` 覆盖 | 已备料 | 根主体漂移、代理冒充根主体负对照（G-A12）；主体类型边界属选型口径 |
| D12 链过期传导 | 父链任一 Principal Token 过期，凭证结构性失效（非只刷新凭证），须重获委托；预期链刷新（近到期 10% 或 24h 孰小） | `authority_age.py`/`freshness.py` 判证据在窗口内；链级传导由 `chain-expiry-propagation-verify/` 覆盖 | 已备料 | 父链过期传导叶子失效、只刷新不重获委托负对照（G-A13） |
| D11 strict JSON 拒绝 | 重复成员名、超 IEEE 754 binary64 范围整数一律拒 | `canonical.py` JCS 规范化；拒绝夹具由 `strict-json-decode-verify/` 覆盖 | 已备料 | 重复成员名、越界整数负对照（G-A14）；规范化层复用在位 |
| O8 fail-closed 完备性 | 凭证无效/过期/挂起/策略不可用 → D=DENY；确定性、完备、不可绕过、可审计 | 我方零证据运行期硬拒；七态封顶 INCONCLUSIVE；不可比三态分化；不可用态夹具由 `fail-closed-admission-verify/` 覆盖 | 已备料 | 不可用态不折 PASS（G-A15）；运行时被攻破仍出保证范围；不可绕过/可审计由 phantom 留痕与在位门覆盖 |
| D10 会话绑定防跨会话重放 | token 仅在签发 session_id 内有效；非过期 token 不可跨会话重放；session_id ≥128 位熵 | `freshness-silence-pop-verify/` 覆盖 JTI 重放/arg_hash 不符；跨会话 session 由 `session-binding-verify/` 覆盖 | 已备料 | 跨会话重放、session 缺失/可预测负对照（G-A16） |

## 3. 内部可备料缺口位（离线、不重复底座，待 owner 点头后并入受控仓）

- **G-A1 参数约束词表与负对照**：对齐 D1 `max/one_of/not_one_of/prefix/rank` 形状，备料约束键集合、取值域与 fail-closed 负对照；未知约束不折算放行。**已备料骨架** `constraint-vocab-verify/`（12/12 PASS，rank 序比较留位待并入受控仓复算）。
- **G-A2 委托/执行类型位**：令牌类型枚举与"委派令牌不得直接授权调用"判定位；是否对齐 D2 双类型属标准深度决策。**已备料骨架** `delegation-token-type-verify/`（12/12 PASS：类型枚举、叶子须 execution、委托令牌不授权调用）。
- **G-A3 跨类型换键指纹分离**：类型转换时子父指纹必须不同的对账规则（比 RFC 7638 指纹，不比 raw JWK）。**已备料骨架** `cross-type-key-separation-verify/`（12/12 PASS：跨类型复用拦截、按归一化材料比对）。
- **G-A4 参数键集合双向对账**：约束键 ⊆ 参数键 且 参数键 ⊆ 约束键的闭世界规则成码。**已备料骨架** `param-key-closure-verify/`（12/12 PASS，缺键按方向分类）。
- **G-A5 PoP 请求参数绑定**：JCS 规范化参数哈希绑定本次调用；与 jti/aat_id 对账。**已备料骨架** `freshness-silence-pop-verify/`（12/12 PASS：JTI 重放、arg_hash 摘要不符、绑定断裂）。
- **G-A6 域信任列表读取位**：显式信任域配置（issuerDomain/VC type/scope/expiry）；验签通过不自动信任域。**已备料骨架** `domain-trust-list-verify/`（12/12 PASS：域/类型/范围/时效逐项匹配，分类拦截）。
- **G-A7 D4 衰减规则补位**：issuer 连续性、action 相等、resource 前缀收窄、caveat 集合累积（父 caveat 子必留，只能加不能丢）；未知 caveat fail-closed。**已备料骨架** `d4-attenuation-rules-verify/`（12/12 PASS，含禁再委托；未知 caveat 取值判定留位）。
- **G-A8 跨域委托记录位**：`delegator/delegatee id+domain`、时间戳、`granted_scope`、`expiration`（不超父 VC 有效期）、`chain_hash` 跨域承诺；跨域声明语义不推定等价。**已备料骨架** `cross-domain-delegation-record-verify/`（12/12 PASS：有效期/范围/链承诺三项合规校验）。
- **G-A9 逐维余量 headroom**：集合差与数值余量对账；放宽维余量不可定义；链上余量单调不增（D9 ConstraintVector 对位）。**已备料骨架** `constraint-headroom-verify/`（12/12 PASS）。
- **G-A10 政策链三段绑定**：意图/裁决/回执齐全与摘要串接；缺段/串段/不符/未知裁决分化；咨询路径分列（D9 三签政策链对位）。**已备料骨架** `policy-chain-binding-verify/`（12/12 PASS）。
- **G-A11 链无环/无重复主体**：链上同一 AID 不得出现两次；重复主体成环拦截（D12 Step 8g 对位）。**已备料骨架** `chain-subject-integrity-verify/`（12/12 PASS）。
- **G-A12 根主体一致性与主体类型**：`principal.id` 全链字节一致；根主体是人/组织而非代理（D12 Step 8i/8j 对位）。**已备料骨架** `chain-subject-integrity-verify/`（12/12 PASS；主体类型边界属选型口径）。
- **G-A13 链过期传导**：父链任一授权过期，叶子凭证结构性失效，须重获委托而非只刷新凭证（D12 8h 对位）。**已备料骨架** `chain-expiry-propagation-verify/`（12/12 PASS）。
- **G-A14 strict JSON 拒绝**：重复成员名、超 IEEE 754 binary64 范围整数一律拒（D11 对位）；规范化复用在位 `canonical.py`。**已备料骨架** `strict-json-decode-verify/`（12/12 PASS）。
- **G-A15 fail-closed 不可用态硬拒**：凭证无效/过期/挂起/策略不可用 → 硬拒，不可用态不折 PASS（O8 五性质对位）。**已备料骨架** `fail-closed-admission-verify/`（12/12 PASS）。
- **G-A16 跨会话 session 绑定**：token 仅在签发 session 内有效；session 缺失/可预测/跨会话重放拦截（D10 对位）。**已备料骨架** `session-binding-verify/`（12/12 PASS）。
- **G-A17 委托深度序号对齐**：`delegation_depth` 等于数组下标 i；根 `max_delegation_depth` 上限（缺省 3）；Depth 不超根上限（D12 Step 8b/8c 对位）。**已备料骨架** `delegation-depth-order-verify/`（12/12 PASS）。

### 3.1 D12 Step 8a–8j 在位对账（对照仓内 `delegation_chain.py`，2026-12-17 只读复核）

| D12 步 | 规则 | 在位状态 | 落点/缺口 |
|---|---|---|---|
| 8a | 合法 JWT / schema 形状 | 部分在位 | `_check_record` 成员/类型/形状校验在位（malformed_record）；JWT 解码不在本读取器（语料已解码），留对接 |
| 8b | `delegation_depth == index` | 已备料 | 在位只校验 maxDepth 递减；序号==下标由 `delegation-depth-order-verify/`（G-A17）覆盖 |
| 8c | depth 不超根 `max_delegation_depth`（缺省 3） | 部分在位+备料 | 递减在位；根上限值与缺省 3 由 `delegation-depth-order-verify/`（G-A17）占位覆盖；缺省值待 owner 对齐 |
| 8d | 签名：i=0 iss=principal.id，i>0 iss=delegated_by | 在位 | 签名验签 `signature_invalid`；i=0 root pinned、i>0 issuer==父 holderKey（`issuer_not_authorised`） |
| 8e | 链接 `delegated_by[i]==sub[i-1]` | 在位 | 父摘要重算链接 `parent_mismatch` + issuer==父 holderKey |
| 8f | 链上各代理撤销 | 在位 | `ancestor_revoked`，按重算摘要不信自报 |
| 8g | 无重复 AID（无环/无重复） | 已备料 | `chain-subject-integrity-verify/`（G-A11） |
| 8h | token 有效：exp>iat 且在未来 | 在位+备料 | `grant_not_in_window` 窗口在位；父链过期传导叶子失效见 `chain-expiry-propagation-verify/`（G-A13） |
| 8i | 全链 `principal.id` 字节一致 | 已备料 | `chain-subject-integrity-verify/`（G-A12） |
| 8j | 根主体非代理（不以 did:aip 开头） | 已备料 | `chain-subject-integrity-verify/`（G-A12）；主体类型边界属选型口径 |

> 以上均为规格骨架 + 确定性夹具 + 纯 stdlib 自检的离线备料位；不签发、不运营服务、不生成对外承诺。并入受控仓须 owner 逐项点头。

## 4. 我方理论窄缝对照（不跟竞品比工程宽度）

| 独占语义 | 在委托/身份件上的落点 | 对照草案 |
|---|---|---|
| 七态迁移合法性 + 非单调重估 | 撤销恢复须 reinstated；坏消息免许可；沉默不升档 | D 族多为令牌有效期/衰减检查，缺跨次判定历史迁移约束 |
| 证据分级 C0–C5 随凭证 | 缺证据不升档；self-reported 不等于第三方复跑 | D3 三级信任方向一致；我方分级更细且按声明逐案 |
| 计数按方不按文档 | 重复拷贝/二次作答不凑法定人数 | O3 有 quorum caveat；D 族未细化按方去重 |
| 静默≠声明 | 未提及不推定有效；撤销沉默不升档 | 多数状态列表把沉默当有效 |
| 失败分化 + 非成功留痕 | phantom 改/删/缺口可抓；不可比 ≠ 谁错（DEFECT/GAP/UNKNOWN） | D 族离线算法多为 permit/deny 二分，缺不可比层 |
| 委托子集衰减可复算 | 摘要重算不信自报；丢参数/丢受众=更宽；祖先撤销传导 | D1/D2 属父规则同构；我方额外按方计数与历史迁移 |

## 5. 待核与待拍板

**坐实状态（2026-12-17）**：D1/D2/D3/D4/D5/D6/D7/D8/D9/D10/D11/D12 已 fetch 草案目录/摘要核对；O1 已 fetch arXiv 摘要；O2/O3/O4/O5/O6/O7/O8 已 fetch 包页/论文摘要核对；**O4 委托链 deprecated/frozen 已由 H4 包页坐实（当前 5.0.1）**。**仍未复跑**：各 SDK/草案的测试例数、下载量、下游数、性能毫秒数、对抗成功率均为自述；O1/O8/O9 为论文件；草案 V1–V7、D9 八不变量、D12 Step 8a–8j 各步内部规则未逐条拆到断言层；O9 与 D10 同源未单独 fetch。

**待 owner 拍板**（AI 不代决，见主清单 §6）：
1. 委托令牌对齐 OAuth 标准族（D1/D2/RAR/PoP/Status List）到什么层级；自有 `uibc-delegation-v0` 与标准族映射边界。
2. 是否引入 D2 委托/执行双类型结构；参数约束词表是否标准化对齐 D1 五型。
3. 后量子混合签名上线时点与参数集。
4. 跨组织联邦边界与域信任列表归属。

## 6. 来源（检索 + 已 fetch 原文）

- D1: https://www.ietf.org/archive/id/draft-asor-wimse-agent-delegation-chain-00.html ; https://datatracker.ietf.org/doc/draft-asor-wimse-agent-delegation-chain/
- D2: https://www.ietf.org/archive/id/draft-niyikiza-oauth-attenuating-agent-tokens-00.html
- D3: https://www.ietf.org/archive/id/draft-prakash-aip-02.html ; https://arxiv.org/pdf/2603.24775
- D4: https://datatracker.ietf.org/doc/draft-atakora-wimse-sadp-delegation/
- D5: https://www.ietf.org/archive/id/draft-fane-opena2a-aip-03.html
- D6: https://datatracker.ietf.org/doc/draft-drake-agent-identity-registry/02/
- D7: https://datatracker.ietf.org/doc/html/draft-diaconu-agents-authz-info-sharing-01
- D8: https://www.ietf.org/archive/id/draft-burls-mtac-00.txt
- O1: https://arxiv.org/abs/2612.19981 ; https://arxiv.org/pdf/2612.19981 ; DOI 10.48550/arXiv.2612.19981（DataCite 待注册）
- O2: https://crates.io/api/v1/crates/creduent
- O3: https://registry.npmjs.org/@agenticprimitives/delegation
- O4: https://pypi.org/project/agent-passport-system/
- D9: https://www.ietf.org/archive/id/draft-pidlisnyi-aps-00.html ; DOI 10.5281/zenodo.18932404 ; DOI 10.5281/zenodo.19260073
- D10: https://datatracker.ietf.org/doc/html/draft-helixar-hdp-agentic-delegation-01
- D11: https://www.ietf.org/archive/id/draft-sweeney-wimse-credential-delegation-01.html
- D12: https://www.ietf.org/archive/id/draft-singla-agent-identity-protocol-01.html
- O5: https://pypi.org/project/authsec-sdk/
- O6: https://pypi.org/project/csp-agent-passport/
- O7: https://pypi.org/project/agent-identity-bridge/2.13.4/
- O8: https://arxiv.org/pdf/2603.20953v1
- O9: https://arxiv.org/pdf/2604.04522v1
