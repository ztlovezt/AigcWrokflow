# P2 权利与许可台账对接说明（O0「来源与权利校验」消费指南）

> **任务**：P2-04 的 O0「来源与权利校验」台账对接（**权利侧产出**）
> **消费者**：P2-04（`config/pipelines/original.h3.local_to_api.v1.json` + `platform/core/film_bridge/**`，**Handoff owner 写范围**）
> **本文性质**：**对接说明 + 判定规则**。**不改任何台账数据**；只按 2026-12-05 裁决在 `SKILL-SOURCE-LEDGER.md` §4.2 加了一行标记。
> **fail-closed 基调**：**判不出 → 拒**。本文的每一个「无法判定」都给出处置，不给「尽力而为」的余地。

---

## 0.1 ⚠️ 2026-12-06 修订注记（**现行口径，优先于本文其余部分**）

> **2026-12-06 负责人确认：洋子工作台为「已授权的主要复刻参考」。**
> 由此**解除**了此前对实现者的三项净室限制：
> ① 实现者**不可见** `stable/`；② **不安装** REA；③ **原始产物不得进入**实现环境。
>
> **同时不变**（本文全部判定规则继续有效）：
> - **P2 证据契约**（`docs/contract/**`）不变；
> - **第三方许可**（`SBOM.csv` / `BASELINE-LICENSE.md`）不变；
> - **Asset BOM 登记**义务不变；
> - **D10** 不变；
> - **安全 / 付费边界**不变。

### 本次修订改了什么（逐条）

| # | 旧口径（已废止） | **现行口径（2026-12-06）** | 位置 |
| ---: | --- | --- | --- |
| **M1** | 「`body_ref` 内联正文 → 拒绝该条目，**并按安全事件处理**」—— 视为净室纪律被破坏 | ✅ **授权正文不再当安全事件**。经授权复刻取得的正文**可以**进入文档层；台账仍**只登记指针**（`body_ref` 保持「路径 + SHA256」形态），但**内联已授权正文不构成拒绝理由** | §1.5 |
| **M2** | 「净室约束」作为**独立的一类权利事实**，且是 O0 的判定项 | ✅ **不再以净室约束阻断 O0**。净室前提已解除；「登记与授权纪律」**仍然有效**（来源登记、许可判定、证据可引用、相似性复核、适配差异说明） | §1.5 整节重写 |
| **M3** | 技能/色卡**一律拒绝**（G1/G2：71 项 `status=template`、色卡清单待补） | ✅ **技能/色卡可按 P5-01 / P5-02 与授权台账参与** —— 阻断原因从「净室未解除」改为「**登记 / 来源 / 版本 / 许可 / 适配差异是否齐备**」 | §1.1 / §3 G1、G2 |
| **M4** | 「色卡取证路径的净室约束（**阻塞**）」作为独立阻塞项 | ✅ **该阻塞项解除**；色卡仍须满足**登记与授权**要求（§4.2 的清单待补状态按 P5-02 推进） | §1.5 附注 / §3 G2 |

### 本次修订**没有**放宽什么（**这些继续 fail-closed**）

> ⚠️ **这是本文最重要的一段。** 解除净室限制 **≠** 解除权利校验。

| # | 仍然 fail-closed 的事 | 说明 |
| ---: | --- | --- |
| **K1** | **不在 Asset BOM / 来源台账中的条目，仍拒** | 「洋子已授权」**只覆盖洋子自己的内容**；一个**从未登记**的条目，无论它像不像洋子的东西，**都必须拒绝** —— 否则「未登记」就变成了「默认放行」 |
| **K2** | **第三方内容不因洋子授权自动获得许可** | 洋子的授权**不传递**给第三方依赖、第三方资产、第三方 skill 仓库。`SBOM.csv` 的 109 行仍逐项独立判定；`HIGGSFIELD-LICENSE.md` 的引用边界（D14）不变 |
| **K3** | **无来源 / 无版本 / 无许可 / 无适配差异说明，仍 fail-closed** | `source_category` 四档、`version`、`license`、`evidence`、`similarity_review`（授权复刻时写「逐字复刻，无相似性问题」+ **适配差异说明**）**一个都不能少** |

### 历史事实（**保留**，不作废）

> 以下是**当时发生的事**，不因本次修订而失效：
> - `SKILL-SOURCE-LEDGER.md` §0 L17「本任务**未做**：**未读取** `stable/` 源码与专有正文；**未接触**反编译结果；未使用 REA / craft-anything 观测工具」—— **历史事实，保留**；
> - 本台账**当时**只登记 WHAT 与指针，**不复制正文文本** —— **历史事实，保留**；
> - 色卡逐条清单**当时**未建（§4.2「清单待补」）—— **当时状态，保留**；后续由 P5-02 推进。
>
> **换言之**：**过去没有读 `stable/`，不代表现在不能读**；
> **过去台账只登记指针，不代表现在可以内联未授权内容**。

### 角色称谓变更（仅称谓，不改职责边界）

| 旧称谓 | **现称谓** | 说明 |
| --- | --- | --- |
| 净室内容 owner | **参考复刻内容 owner** | 净室前提已解除；「登记与授权纪律」的职责**不变** |
| 净室层 | **参考复刻层** | 同上；**P2 证据契约的边界不变** |

---

## 0. 一句话结论

> **6 类权利事实里，4 类有台账可依（权利来源 / 资产授权 / 依赖许可 / 登记与授权纪律），
> 1 类半有（**出网许可 —— 台账里没有，但平台侧 `asset_registry` 有执行口径**），
> 1 类明确不归本台账（**批准哈希 —— 属证据域 Django**）。**

| # | 权利事实 | 台账可依性 | 判定可执行性 |
| ---: | --- | --- | --- |
| 1 | **权利来源** | ✅ `SKILL-SOURCE-LEDGER.md` §1.2 四档 | 🟢 **可执行** |
| 2 | **出网许可** | ⚠️ **台账无此项**；平台侧 `asset_registry.egress_of()` 有 | 🟡 **可执行，但需资产侧字段** |
| 3 | **资产授权** | ✅ `ASSET-BOM.csv` 64 行 | 🟢 **可执行** |
| 4 | **依赖许可** | ✅ `SBOM.csv` 109 行 + `BASELINE-LICENSE.md` | 🟢 **可执行** |
| 5 | **登记与授权纪律**（原「净室约束」，2026-12-06 改名） | ✅ `SKILL-SOURCE-LEDGER.md` §1.2 / §1.4 / §4.2 | 🟢 **可执行** |
| 6 | **批准哈希** | ➖ **不属本台账**（证据域 `Decision`/`Artifact`） | 🔵 **O0 不校验**，交 O1/O3 |

---

## 1. 6 类权利事实逐条映射表

> 每条给出：**台账文件 → 具体字段 → 判定规则（pass / fail / 无法判定）→ 无法判定时的 fail-closed 处置**。

### 1.1 权利来源

| 项 | 内容 |
| --- | --- |
| **台账文件** | `docs/legal/SKILL-SOURCE-LEDGER.md` §1.2（`source_category` 受控词表，4 档） |
| **具体字段** | `source_category`（受控枚举）→ 决定 `license`（§1.3）→ `evidence`（必填，§1.1 L61）→ `similarity_review` → `test` → `status` → `version` → `body_ref` → `notes` |
| **取值** | `自撰` / `负责人授权复刻` / `授权导入` / `上游MIT继承`（**一行一档，不得混合**，§1.2 规则 1） |

| 判定 | 规则 | 依据 |
| --- | --- | --- |
| **pass** | `source_category` 落在四档内 **且** `license` 与 §1.3 的对应表一致 **且** `evidence` 非空（模板期 `待填` 除外，见下） | §1.2 / §1.3 |
| **fail** | ①`source_category` 不在四档内；②`license` 与 §1.3 对应关系不符；③`evidence` 为空但 `status != template`；④`source_category=自撰` 却 `license=PROPRIETARY`（**不得伪装**，§1.2 规则 2）；⑤`source_category=负责人授权复刻` 却 `evidence` 不含 `[裁决]` 引用 + `[BOM]` `asset_id` + 交付通道记录（§1.2 证据要求列） | §1.2 规则 2/3/4 |
| **无法判定** | `status = template`（**台账交付时 71 行全部为此值**） | §1.4 L96 |
| **fail-closed 处置** | ⚠️ **`status = template` 一律 `无法判定` → O0 拒绝该技能进入任何一次可出网/可发布的生成**。<br>理由：`[R]` L708 要求交接「权利来源」；`evidence=待填` 时判定「有权利」就是**编造**。<br>**建议 O0 口径**：`status ∈ {template, open}` → 拒绝（**未实现/未关闭的技能不得参与生产**）；`status = implemented` → 走 pass/fail；`status = deprecated` → 拒绝。<br>理由锚点：`[SKILL]` §1.4 L97「未实现标 `open`，**不以名称存在关闭**」——即「名字在台账里」不等于「有权用」。<br>✅ **2026-12-06 澄清**：此处的阻断**不是**因为净室未解除（**已解除**）—— 阻断理由纯粹是**登记与授权要素不齐**（来源 / 版本 / 许可 / 适配差异说明），由 **P5-01** 回填后**即解除**。**技能可按 P5-01 与授权台账参与**（§0.1 M3）。 | §1.4 / `[R]` L708 / §0.1 M3 |

> **P2-04 必须注意**：`source_category` 有 4 档，但**只有 1 档（`负责人授权复刻`）在模板期就有实体证据**
> ——`[BOM]` 的 33 行裁决。其余 3 档在模板期一律 `待填`。
> ✅ **2026-12-06 后**：授权实现者**可以**取证、可以导入正文、可以补齐 `evidence`，
> 因此 P5-01 回填的**可行性已解除** —— 见 §3 缺口 G1。

### 1.2 出网许可 ⚠️（**台账无此项**）

#### 1.2.1 明确的结论

> **结论：`docs/legal/` 下的三本台账（`SKILL-SOURCE-LEDGER.md` / `ASSET-BOM.csv` / `SBOM.csv`）
> **都没有记录「出网许可」这一项。**
> —— 这是**如实结论**，不是「暂时没找到」。

**核对方法与结果**（可复现）：

```bash
# 台账内是否有 egress / 出网 / local_only 字样
grep -n '出网\|egress\|local_only' docs/legal/SKILL-SOURCE-LEDGER.md     # → 0 命中
grep -n '出网\|egress\|local_only' docs/legal/ASSET-BOM.csv              # → 0 命中（14 列中无此列）
grep -n '出网\|egress\|local_only' docs/legal/SBOM.csv                   # → 0 命中
```

`ASSET-BOM.csv` 的 14 列为：`asset_id, asset_path, asset_type, source, source_url,
license, license_evidence_url, author, allowed_use, submission_path, review_status,
reviewed_by, reviewed_at, notes` —— **没有 `egress` 列**。

#### 1.2.2 但出网纪律**在平台侧有执行口径**（不是没有，是不在台账里）

`platform/core/asset_registry.py`：

| 项 | 位置 | 内容 |
| --- | --- | --- |
| **常量** | L39–40 | `EGRESS_LOCAL_ONLY = "local_only"` / `EGRESS_EXTERNAL_OK = "external_ok"` |
| **载体** | L194 | `asset.source`（JSONField）里的 `egress` 键 —— **`Asset.source` 是 JSONField**（`models.py` L497） |
| **推断缺省** | L192–197 `egress_of()` | 无 `egress` 键时：`material_class == "client"` → `local_only`；否则 → `external_ok` |
| **判定** | L200–202 `egress_allowed()` | 该资产是否允许出网（client 素材恒为否） |
| **守卫点** | L209–225 `require_egress()` | 「要把素材送到外部服务」的**唯一执行闸**（红队 M8）；命中 `local_only` 即抛 `EgressBlocked` |
| **类别** | L46 `MATERIAL_CLASSES` | `public` / `own` / `client`（`Asset.material_class`，`models.py` L500） |
| **公理** | L23–25 | 「客户素材（`material_class=client`）**可以登记**，但只能标为 `local_only`；任何试图把它登记成可出网资产的调用一律拒绝（**公理 A4**）」 |

> **关键区分**：
> `allowed_use = distributable`（`ASSET-BOM.csv`）是**「能不能分发」**；
> `egress` / `material_class` 是**「能不能送到外部服务」**。
> **两者不是一回事** —— 一个 `distributable` 的资产完全可以是 `material_class=client`（客户素材，恒不可出网）。
> ⚠️ **O0 不得用 `allowed_use` 代替 `egress` 判定** —— 那会把客户素材放出去。

#### 1.2.3 O0 的判定规则与 fail-closed 处置

| 判定 | 规则 | 依据 |
| --- | --- | --- |
| **pass** | 资产已登记到平台 `Asset` 表，且 `egress_of(asset) == "external_ok"`（即 `source.egress == "external_ok"` 或 `material_class != "client"` 且无 `egress` 键） | `asset_registry.py` L192–202 |
| **fail** | `egress_of(asset) == "local_only"` → 该资产**不得**参与任何出网动作 | `asset_registry.py` L200–202 / L209–225 |
| **无法判定** | 资产**未登记**到 `Asset` 表；或 `Asset.source` 不是 dict / 缺 `egress` 键**且** `material_class` 为空或非三档之一 | `models.py` L497/L500 |
| **fail-closed 处置** | ⚠️ **无法判定 → 拒绝该资产进入任何出网请求**；同时**拒绝整条 O0 校验**（不是「跳过这一项继续」）。<br>**理由**：`require_egress()` 的注释原文（L211–213）说得很直接 ——「`egress_allowed` 此前**全仓没有消费者**——『客户素材默认不出网』只是一张标签，**没有任何执行点**；P2/P4 接外部调用时会**默认放行**」。<br>**O0 必须是那个执行点**：它要在**发出去之前**判定，而不是让 `require_egress()` 在**调用时**才拦（那时钱已经花了、内容已经出网了）。 | `asset_registry.py` L209–225 |

#### 1.2.4 建议口径（**新增·待裁决**，供 P2-04 与我共同收敛）

> ⚠️ **以下是建议，不是既有事实。** 台账里没有这一列，所以我**不提议**擅自给
> `ASSET-BOM.csv` 加列（那会改既有台账的**数据**，超出我的写范围，且会牵动
> `tools/legal/build_asset_bom.py` 的生成逻辑 —— README L72–74 明确「**禁止用 `--force` 重建**」）。

| # | 建议 | 理由 | 归属 |
| ---: | --- | --- | --- |
| **S1** | **台账侧不动**。出网许可以**平台侧 `Asset.source.egress` + `Asset.material_class` 为唯一事实源** | 台账是**仓库文件**的事实；出网是**运行时资产**的事实 —— 同一资产在平台上可以有多次登记（如 `material_class` 升级）。**双写会失配** | 集成 owner（`platform/**`） |
| **S2** | O0 的判定**直接复用** `asset_registry.egress_allowed()`，**不自行重算** | 重算即第二份真相（D2「不双写」）；且守卫点 `require_egress()` 与判定函数必须同源 | P2-04 |
| **S3** | `ASSET-BOM.csv` 的 `allowed_use` 增加一档 `egress_constraint`（**可选**） | 只在需要「仓库级预筛」时用；**不得作为出网判定的唯一依据** | 待裁决 |
| **S4** | `ASSET-BOM.csv` 的 `notes` 列**追加**一条每资产的口径标注（**不改已有数据**，只是追加） | 现有 `notes` 已有「[自撰] …」等标注风格，追加不破坏生成脚本 | 待裁决 |

### 1.3 资产授权

| 项 | 内容 |
| --- | --- |
| **台账文件** | `docs/legal/ASSET-BOM.csv`（**64 行 × 14 列**） |
| **可判定字段** | `asset_id`（主键，`AST-<sha1[:8]>`）· `asset_type` · `license` · `license_evidence_url` · `author` · `allowed_use` · `review_status` · `reviewed_by` · `reviewed_at` · `source` · `source_url` · `submission_path` · `notes` · `asset_path` |

**实测现状**（`[实物]`，本机统计）：

| 字段 | 实际分布 |
| --- | --- |
| `license` | `MIT`×21、`PROPRIETARY（洋子专有·负责人授权）`×31、`CC-BY`×6、`OFL-1.1`×2、`MIT（版权）·商标权保留（负责人确认使用）`×2、`CC-BY-SA`×1、`CC0`×1 |
| `allowed_use` | `distributable`×62、`placeholder`×2 |
| `review_status` | `APPROVED`×62、`FALLBACK_PLACEHOLDER`×2 |
| `license` = `UNKNOWN` | **0 行**（原 33 行已由 2026-12-03 负责人裁决解除，见 `docs/legal/README.md` §2.1.1 L43–61） |
| `review_status` = `PENDING` | **0 行** |

| 判定 | 规则 | 依据 |
| --- | --- | --- |
| **pass** | `review_status == "APPROVED"` **且** `license` ∈ {`MIT`, `CC0`, `CC-BY`, `CC-BY-SA`, `OFL-1.1`, `Apache-2.0`, `PROPRIETARY（洋子专有·负责人授权）`, `MIT（版权）·商标权保留（负责人确认使用）`} **且** `license_evidence_url` 非空 **且** `allowed_use == "distributable"` | `README.md` §2.1.1 L55–61；`SKILL-SOURCE-LEDGER.md` §1.2 规则 4（L81） |
| **fail** | ①`review_status != "APPROVED"`；②`license` 为空或 `UNKNOWN`；③`allowed_use == "placeholder"`（**占位图不是可交付资产**）；④`license` 不在上表白名单内（含 `GPL-*` / `AGPL-*` / `NOASSERTION` 等 —— 见 §1.4 依赖侧）；⑤`PROPRIETARY` 行缺 `submission_path`（**授权范围有边界**，§1.2 规则 4） | 同上 |
| **无法判定** | 资产**不在** `ASSET-BOM.csv` 中（按 `asset_path` 或 `asset_id` 查不到）；或 `license_evidence_url` 为空 | — |
| **fail-closed 处置** | ⚠️ **不在 `ASSET-BOM.csv` 中的资产 → 拒绝进入 O0**（不是「先放行，回头补登记」）。<br>**理由**：`[R]` L708 要求「权利来源」进交接；资产未登记 = 权利链断在入口。README L28–30「**两个硬前提闸门**」的设定就是：**先过闸，再干活**。<br>**附带的正确行为**：`platform/core/asset_registry.py` 的登记本身**只登记元数据**（路径/字节数/文件数，**不复制内容**）—— `[SKILL]` L30「**仅经 `[BOM]` 登记的元数据**」。**登记 ≠ 获准使用** —— O0 必须在登记**之外**再判一次。 | README §2 / `[R]` L708 |

> ⚠️ **「分发」与「出网」必须分开判**（呼应 §1.2.2）：
> `allowed_use=distributable` ✅ **不代表** `egress_allowed() == True`。
> O0 应**两道都判**：分发闸（台账）+ 出网闸（平台资产）。

### 1.4 依赖许可

| 项 | 内容 |
| --- | --- |
| **台账文件** | `docs/legal/SBOM.csv`（**109 行 × 10 列**，全部 `ecosystem=npm`）+ `docs/legal/BASELINE-LICENSE.md`（上游 MIT 快照） |
| **具体字段** | `component_name` · `component_version` · `ecosystem` · `dependency_type` · `scope_package` · `license_declared` · `license_evidence_url` · `license_status` · `source_commit` · `notes` |
| **基线身份** | 上游 `HBAI-Ltd/Toonflow-app` release tag `v2.0.12` → commit **`2112d7cd65374d11ce67f64790705618c261f597`**（`BASELINE-LICENSE.md` L22）；仓库级 license = **MIT**（L17）；根 `package.json` `license` 字段 = `MIT`（L18） |

**实测现状**（`[实物]`）：

| 字段 | 实际分布 |
| --- | --- |
| `license_declared` | `MIT`×95、`Apache-2.0`×8、`(npm registry license 字段为空，由 LICENSE 原文判定)`×2、`LGPL-3.0`×1、`(MPL-2.0 OR Apache-2.0)`×1、`BSD-3-Clause`×1、`ISC`×1 |
| `license_status` | `MIT`×91、`Apache-2.0`×8、`MIT AND Apache-2.0`×4、`BSD-3-Clause`×2、`LGPL-3.0`×1、`MPL-2.0 OR Apache-2.0`×1、`MIT AND BSD-3-Clause`×1、`ISC`×1 |

| 判定 | 规则 | 依据 |
| --- | --- | --- |
| **pass** | `license_status` ∈ **允许清单** = {`MIT`, `Apache-2.0`, `BSD-3-Clause`, `ISC`, `MIT AND Apache-2.0`, `MIT AND BSD-3-Clause`, `MPL-2.0 OR Apache-2.0`} | `SBOM.csv` 实测分布 |
| **fail** | ①`license_status == "LGPL-3.0"`（**强 copyleft**，且本项目**未做** LGPL 的动态链接/静态链接/`--copyleft` 义务评估）→ **需裁决**（见 §3 缺口 G3）；②`license_status` 为空；③`license_declared` 为空且 `license_evidence_url` 也为空（**无证据**）；④`source_commit` 与基线 commit `2112d7cd…` 不符（**来源漂移**） | `BASELINE-LICENSE.md` L22 / `SBOM.csv` 列定义 |
| **无法判定** | `license_declared` 为 `(npm registry license 字段为空，由 LICENSE 原文判定)` 这类**说明文字**（2 行）而 `notes` 未给出实际 LICENSE 原文哈希 | `SBOM.csv` 实测 |
| **fail-closed 处置** | ⚠️ **无法判定 → 拒绝该依赖进入本次构建的 SBOM 覆盖范围**；若该依赖是**运行时必需**（`dependency_type` 含 `dependencies`）→ **拒绝整次 O0**。<br>**理由**：SBOM 是「可分发性」的凭据；无法判定的依赖 = 不可证明可分发。而 `LGPL-3.0` 那 1 行**已经**是可判定的 —— 它判为 **fail（需裁决）**，不是「无法判定」。 | `SBOM.csv` / `BASELINE-LICENSE.md` |

> **基线锁定**：`BASELINE-LICENSE.md` L32「**`v2.0.12` 精确指向基线提交 `2112d7cd…`，无偏移**」。
> L37–40 记录了**两跳链**（annotated tag → tag 对象 → commit）—— 复现时**两跳都要跑**，
> 只查 `git/ref/tags/v2.0.12` 会停在 tag 对象上，得到错误的 commit。
> **O0 应把基线 commit 当作不变量**，而不是每次重新解析 tag。

### 1.5 登记与授权纪律（原「净室约束」· 2026-12-06 改名）

> ⚠️ **本节已按 2026-12-06 修订重写**（见 §0.1 的 M1/M2）。
> **净室前提已解除**；本节现在约束的是**登记与授权**，**不再**以「是否读过 `stable/`」作为判定项。

| 项 | 内容 |
| --- | --- |
| **台账文件** | `docs/legal/SKILL-SOURCE-LEDGER.md` §1.2（`source_category` 四档）· §1.1（字段定义）· §1.4（`status` 受控词表）· §4.2（色卡清单待补状态）· §7 R5（授权范围边界） |
| **具体规则** | ①`source_category` 四档（`自撰` / `负责人授权复刻` / `授权导入` / `上游MIT继承`）；②`version` 必须可解析；③`license` 与 `source_category` 对应；④`evidence` 必须可引用；⑤`similarity_review` 自撰时写「与参考的差异说明」，授权复刻时写「逐字复刻，无相似性问题」**+ 适配差异说明**；⑥`status` 必须已关闭（`implemented`） |
| **不变的部分** | 「台账只登记**指针 + 许可判定 + 来源**」这条**登记纪律**依然有效 —— `body_ref` 的**形态**仍是「路径 + SHA256」，**不复制正文文本**。<br>⚠️ **但**：**已授权复刻**取得的正文**可以**进入文档层 —— **内联已授权正文不再是拒绝理由，也不再是安全事件**（§0.1 M1）。 |

| 判定 | 规则 | 依据 |
| --- | --- | --- |
| **pass** | ①`source_category` ∈ 四档；②`license` 与 §1.3 对应表一致；③`version` 可解析（**非** `—` / `待填` / `待定` / `TBD`）；④`evidence` 非空且可引用（授权复刻档须含 `[裁决]` 引用 + `[BOM]` `asset_id` + 交付通道记录）；⑤`similarity_review` 非空且与 `source_category` 匹配（自撰→差异说明 / 授权复刻→逐字复刻 + **适配差异说明**）；⑥`status == "implemented"` | §1.2 / §1.3 / §1.4 |
| **fail** | ①`source_category` 越出四档；②`license` 与 §1.3 对应关系不符；③`evidence` 为空但 `status != template`；④`similarity_review` 为空但 `status != template`；⑤`similarity_review` 与 `source_category` **矛盾**（自撰却写「逐字复刻」）；⑥`source_category=自撰` 却 `license=PROPRIETARY`（**不得伪装**，§1.2 规则 2）；⑦`status` 已过 `deprecated` | §1.2 规则 2/3/4 / §1.4 |
| **无法判定** | `status == "template"`（**台账交付时 71 行全部为此值**）；`status == "open"`（未实现 / 未关闭）；`version` / `evidence` / `similarity_review` 任一为 `待填` | §1.4 L96/L97 |
| **fail-closed 处置** | ⚠️ **「无法判定」→ 拒绝该条目参与生产**（不是「当作通过」）。<br>**理由**：`[SKILL]` §1.4 L97「未实现标 `open`，**不以名称存在关闭**」—— **名字在台账里 ≠ 有权用**。<br>⚠️ **注意**：这**不是**因为「净室未解除」—— 净室已解除。现在的阻断理由纯粹是**登记与授权要素不齐**（来源 / 版本 / 许可 / 适配差异说明），由 **P5-01（技能）/ P5-02（色卡）** 回填后解除。<br>⚠️ **粒度**：拒绝**按条目**生效，**不连带拒绝整次 O0** —— 见 §1.5.1。 | §1.4 / §0.1 M3 |

#### 1.5.1 ⚠️ 判定粒度：**按条目**，不按类目（2026-12-06 补充）

> **Lead 边界要求**：O0 的技能判定必须是「**按条目**」而不是「**按类目**」的。

| # | 情形 | O0 行为 | 理由 |
| ---: | --- | --- | --- |
| **E1** | 上下文里**没有任何技能条目**（`included` 中无 `entry_type == "skill"`） | ✅ **pass** | **不得**因为「71 项技能全是 `template`」而判定整条管线失败。台账的**整体状态**与**本次请求用到的条目**是两件事 |
| **E2** | 存在技能条目，且该条目 `status == "implemented"` 且来源 / 版本 / 许可 / 适配差异**齐备** | ✅ 按常规 pass/fail 逐条判 | 正常路径 |
| **E3** | 存在技能条目，但该条目未实现或要素不齐 | ⚠️ **只拒该条目**，**不得连带拒绝整次 O0** | 逐条目判定 |

> **依据（硬约束）**：**P3-06 的单文本通道端到端（S01→S09 → ShotPackage）
> 在 P5-01 之前不得因技能台账状态被阻塞。**
> —— 若 O0 采取「台账里存在 `template` 档技能 → 整体 REJECT」，
> 则一条**完全不涉及技能**的端到端链路会被 71 行无关台账记录挡死，
> 属**过度阻断**，且与 E1 的口径直接矛盾。
>
> **推论**：O0 的技能校验是 **per-entry 过滤器**，不是 **per-ledger 门禁**。
> 台账整体状态只影响**能否凑齐 pass 条目**，不构成对**未涉及技能的请求**的阻断。

> ⚠️ **与「无法判定 → 拒」的边界划分**（避免混淆）：
>
> | 范围 | 处置 |
> | --- | --- |
> | **单个技能条目**的要素不齐 | **拒该条目**（该条目不进入生产），**不拒整次 O0** |
> | **本次上下文全部条目**都判不出 | 整次 O0 **没有可放行的内容** → 拒绝整次 O0（此时「拒条目」自然导致「整体无可用」） |
> | **资产 / 依赖**类条目判不出 | 同上，**逐条目**拒（§1.3 / §1.4 的 fail-closed 处置同样按条目生效） |
>
> 即：**fail-closed 是「这条内容没资格进生产」，不是「整条管线停摆」。**

> ✅ **已废止的旧规则**（不再作为拒绝理由）：
> - ❌「`body_ref` 内联正文 → 拒绝 + **按安全事件处理**」→ **已废止**（§0.1 M1）。授权正文可入文档层；台账的**登记形态**要求不变，但**内联本身不再触发拒绝**。
> - ❌「以『未读 `stable/`』作为通过条件」→ **已废止**。**过去未读是历史事实**（§0.1「历史事实」段），**现在可读、可取证、可导入**。

> ⚠️ **色卡的登记状态**（`SKILL-SOURCE-LEDGER.md` §4.2）**当时**为「清单待补」；
> 该阻塞项**已随净室前提解除**（§0.1 M4）。
> 色卡**仍须**满足 §1.5 的 pass 条件（登记 / 来源 / 版本 / 许可 / 适配差异说明），
> 逐条清单由 **P5-02** 推进 —— **这是登记义务，不是净室限制**。

### 1.6 批准哈希 —— **不属本台账**

| 项 | 内容 |
| --- | --- |
| **归属** | **证据域（Django）** —— `[R]` D2：创作态归 Toonflow，**证据态归 Django** |
| **载体** | `platform/core/models.py`：`Decision`（L187）· `Artifact` · `ExecutionAttempt` |
| **相关字段** | `Decision.target_hash`（L229，64 位）· `Decision.gate` · `Decision.verdict` · `Decision.target_type` · `Decision.target_id` · `Decision.review_evidence`（L238）· `Decision.is_formal_only`（L309–332） |

| 判定 | 规则 | 依据 |
| --- | --- | --- |
| **O0 不判定** | O0 只管**来源与权利**；批准哈希是**下游闸门**的产物 | `[R]` L699 O0 定义 / `[P2-01]` L217–225「批准哈希……**批准是证据域的事**（`[R]` D2：证据态归 Django）」 |
| **O0 的正确行为** | **不读、不写、不校验** `Decision`；**不因「还没有批准哈希」而拒绝 O0**（那是 O1/N3 的事） | 同上 |
| **与上下文清单的关系** | 批准哈希与本文的 `context_manifest_hash` 是**两个不同的哈希**，**不得互相替代**：<br>· `context_manifest_hash` = **上下文锁定**（`docs/contract/CONTEXT-MANIFEST.md` §4.7）<br>· `Decision.target_hash` = **被批准对象**的哈希<br>**O0 若发现二者被混用 → 拒绝**（属 P4/P6 的篡改面） | `CONTEXT-MANIFEST.md` §4.7 / §4.8 |

> ⚠️ **给 P2-04 的一条边界提醒**：`Decision.is_formal_only`（L309–332）说明**「有 Decision 记录」≠「有效批准」**
> —— 缺 `review_evidence` 的 Decision 是**形式批准**，不计入有效决策。
> O0 虽不判批准，但如果 O0 的实现里**顺带**读了 `Decision`（例如「看看有没有批准过」），
> **必须用 `is_formal_only` 过滤**，否则会把形式批准当成真批准。

---

## 2. O0 可直接消费的判定规则汇总（伪码）

> ⚠️ **这是给 O0 实现方的口径建议**，不是生产代码（`platform/**` 不在我的写范围）。

```
O0 校验（来源与权利）：
  # ⚠️ 2026-12-06 现行口径：净室前提已解除，O0 **不再**以「是否读过 stable/」为判定项。
  #    仍 fail-closed 的是：K1 未登记 / K2 第三方不因洋子授权而获许可 / K3 要素不齐。
  # ⚠️ 判定粒度：**逐条目**（per-entry）。拒绝某条目 ≠ 拒绝整次 O0。见 §1.5.1。

  rejected = []          # 收集被拒条目（逐条）

  # ① 技能/色卡：权利来源 + 登记与授权纪律（原「净室约束」）
  #    E1：若本次上下文**无** skill 条目 → 本段**直接通过**（不得因台账整体状态而拒）
  for entry in 清单.included where entry_type in {skill, knowledge}:
      row = SKILL_LEDGER.lookup(entry.skill_id)
      if row is None:                        → REJECT_ENTRY(entry)「未登记」（K1）
      if row.status != "implemented":        → REJECT_ENTRY(entry)「未实现/未关闭」（无法判定）
      if row.source_category not in FOUR:    → REJECT_ENTRY(entry)
      if row.license != LICENSE_MAP[row.source_category]: → REJECT_ENTRY(entry)
      if row.version 不可解析:               → REJECT_ENTRY(entry)（K3）
      if row.evidence empty:                → REJECT_ENTRY(entry)（K3）
      if row.similarity_review 为空或与档矛盾: → REJECT_ENTRY(entry)（K3：授权复刻档须含适配差异说明）
      # ✅ 2026-12-06：body_ref 内联已授权正文 **不再** REJECT、**不再**当安全事件（M1）
      #    登记形态要求（指针 + SHA256）仍是**台账填写规范**，不是 O0 拒绝项
  # ⚠️ E3：上面每个 REJECT_ENTRY 只拒**该条目**；不连带拒绝整次 O0。

  # ② 资产：授权（台账）
  for entry in 清单.included where entry_type == "asset":
      row = ASSET_BOM.lookup(entry.asset_id or entry.asset_path)
      if row is None:                        → REJECT_ENTRY(entry)「未登记」（无法判定）
      if row.review_status != "APPROVED":    → REJECT_ENTRY(entry)
      if row.allowed_use != "distributable": → REJECT_ENTRY(entry)
      if row.license not in ASSET_ALLOWLIST: → REJECT_ENTRY(entry)
      if row.license_evidence_url empty:     → REJECT_ENTRY(entry)（无法判定）

  # ③ 出网（平台侧，不在台账）
  for entry in 清单.included where entry_type == "asset":
      asset = Asset.lookup(entry.asset_id)
      if asset is None:                      → REJECT_ENTRY(entry)「未登记」（无法判定）
      if not egress_allowed(asset):          → REJECT_ENTRY(entry)「client 素材不可出网」
      # egress_allowed = asset_registry.egress_allowed（复用，不重算）

  # ④ 依赖：SBOM（逐依赖判定）
  for dep in 当前构建的第三方依赖:
      row = SBOM.lookup(dep.name, dep.version)
      if row is None:                        → REJECT_DEP(dep)「未登记」
      if row.license_status empty:           → REJECT_DEP(dep)（无法判定）
      if row.license_status not in SBOM_ALLOWLIST: → REJECT_DEP(dep)
      if row.source_commit != BASELINE_COMMIT:      → REJECT_DEP(dep)「来源漂移」

  # ⑤ 批准哈希：O0 不判（属证据域）
  #    ⚠️ 若实现里顺带读 Decision，必须过滤 is_formal_only

  # ── 终判（**逐条目**粒度） ──────────────────────────────────────
  if rejected 为空:
      → O0 通过
  else:
      # 被拒条目**不进入生产**（不得被使用、不得被 provider 引用）
      # ⚠️ 但**不连带拒绝整次 O0**（§1.5.1 E1/E3）
      # ⚠️ 若**全部**条目都被拒 → 无可放行内容 → 拒绝整次 O0
      if rejected 覆盖了清单.included 的全部条目:
          → O0 拒绝（无可放行内容）
      else:
          → O0 通过，但把 rejected 条目**剔除**出生产上下文
            （并记入 validators[].detail，便于回溯）
```

**贯穿原则**：**「无法判定」与「fail」同等处置 —— 都是拒绝。**
理由（`[R]` L717 精神 + 本仓一贯口径）：只有「可判定且判定为可」才放行；
「判不出」不是「默认可以」。

> ⚠️ **但拒绝的粒度是「条目」，不是「管线」**（§1.5.1）：
> **被拒条目不进入生产**；**其余条目照常走**；
> 只有「**全部条目都被拒**」才等于「整次 O0 无可放行内容」。
> 这正是 **P3-06 单文本通道（S01→S09 → ShotPackage）在 P5-01 之前不被阻塞**的实现保证。

---

## 3. 台账缺口清单（**O0 必须 fail-closed 的地方**）

| # | 缺口 | 现状 | 影响的权利事实 | O0 处置 | 归属 |
| ---: | --- | --- | --- | --- | --- |
| **G1** | **71 项技能的 `status` 全为 `template`** | `SKILL-SOURCE-LEDGER.md` §1.4 L96 明载「**本文件交付时 71 行全部为此值**」；`version=—`、`evidence=待填`、`similarity_review=待填`、`test=待填` | **权利来源、登记与授权纪律** | ⚠️ **逐条目拒绝**（§1.5.1）：<br>· 上下文**无**技能条目 → **pass**（E1）<br>· 有技能条目且要素不齐 → **只拒该条目**（E3），**不连带拒绝整次 O0**<br>· **全部条目都被拒** → 才拒绝整次 O0<br>✅ **2026-12-06 更新**：阻断原因**已从「净室未解除」改为「登记要素不齐」**；净室前提已解除，授权实现者**可取证、可导入、可回填** → **此缺口可由 P5-01 实质推进**（原为「无法推进」的软阻塞）<br>⚠️ **硬约束**：**P3-06 单文本通道（S01→S09 → ShotPackage）在 P5-01 之前不得被阻塞** | P5-01（回填 `version`/`evidence`/`similarity_review`/`test`） |
| **G2** | **色卡清单未建**（200 位导演逐条清单 / 10 大分类中 6 个未列全 / 每张色卡参数内容 / 色卡与 `directorPortraits/` 肖像对应关系） | `SKILL-SOURCE-LEDGER.md` §4.2「**清单待补**」；§4.7「色卡取证路径的净室约束（**阻塞**）」 | **权利来源、登记与授权纪律** | ⚠️ **色卡条目全部拒绝**；**不得**凭手册「200 位导演」的声明编造逐条台账（§4.3 明文「**不得编造**」）<br>✅ **2026-12-06 更新**：§4.7 的**净室阻塞项已解除**（M4）→ 余下的是**登记义务**（逐条清单 + 来源 + 许可 + 肖像口径），由 **P5-02** 推进 | P5-02（色卡清单）+ 肖像权口径 |
| **G3** | **`LGPL-3.0` 依赖 1 行未做 copyleft 义务评估** | `SBOM.csv` 实测 `license_status=LGPL-3.0`×1 | **依赖许可** | ⚠️ 判为 **fail**（不是「无法判定」）→ 该依赖**不可进入可分发产物**；若它是运行时必需 → 拒绝整次 O0 | 集成 owner（义务评估）or 替换该依赖 |
| **G4** | **出网许可无台账列** | `ASSET-BOM.csv` 14 列中无 `egress`；`SBOM.csv` / `SKILL-SOURCE-LEDGER.md` 亦无 | **出网许可** | 事实源取**平台侧** `Asset.source.egress` + `material_class`（§1.2.2）；**台账侧不动**（建议 S1） | 集成 owner（运行时字段） |
| **G5** | **`material_class` 与 `allowed_use` 是两套口径，无映射表** | 台账只有 `allowed_use`（`distributable`/`placeholder`）；平台侧只有 `material_class`（`public`/`own`/`client`） | **资产授权 × 出网许可** | **不推断映射**（`distributable` ≠ 可出网）；两道闸**分别判**（§1.3 附注） | 待裁决 |
| **G6** | **`license_declared` 有 2 行是「说明文字」而非许可名** | 实测 `(npm registry license 字段为空，由 LICENSE 原文判定)`×2 | **依赖许可** | ⚠️ 判为**无法判定** → 该依赖**拒绝**；除非 `notes` 给出 LICENSE 原文哈希（现有 2 行**已给**，见 `SBOM.csv` `notes` 的 sha256）→ 实测这 2 行**已由 notes 补足**，可判 pass | 已闭合（按 notes 判定） |
| **G7** | **`source_category` 4 档中 3 档在模板期无实体证据** | `自撰` / `授权导入` / `上游MIT继承` 的 `evidence` 均为 `待填` | **权利来源** | 与 G1 同批处置（P5-01 回填） | P5-01 |
| **G8** | **「授权范围有边界」——台账之外的洋子素材仍无授权** | `SKILL-SOURCE-LEDGER.md` §1.2 规则 4（L81）明载：「`[裁决]` 覆盖的是 `[BOM]` 中原 `license=UNKNOWN` 的 **33 行**……**台账之外的洋子素材仍无授权，只能自撰**」 | **权利来源** | ⚠️ **不在 `[BOM]` 里的洋子素材 → 拒绝**（不得按「同属洋子」类推授权） | 已由规则覆盖，O0 只需执行 |

> **G1/G2 是当前 O0 的两个硬阻塞** —— 在 P5-01 / P5-02 回填之前，
> **技能类与色卡类上下文条目一律无法通过 O0**。这不是 O0 的缺陷，是台账的诚实状态。

---

## 4. 决策 1 的落实：色卡 ≠ 技能的标记行

> 2026-12-05 Lead 裁决：「**不新开 `colorcard` 类，暂借 `skill`**；但色卡是**权利资产**，
> 权利口径与技能正文不同 → **在 `docs/legal/SKILL-SOURCE-LEDGER.md` 的色卡表上加一行显式标记**，
> 说明「色卡条目在 ContextManifest 中暂借 `skill` 类型，权利核验仍走色卡自己的口径」。
> **这行标记要能让人一眼看出色卡不是技能。**」

### 4.1 标记行原文（**已写入**）

**位置**：`docs/legal/SKILL-SOURCE-LEDGER.md` **§4.2「⚠️ 清单待补」的「当前状态」表**（L326–335）**最后一行**。

| 项 | 内容 |
| --- | --- |
| **表** | §4.2 → 「**当前状态**」表 |
| **行序** | 该表**最后一行**（在「落位目录 \| **已定**（见 §4.5）」之后） |
| **性质** | **表格新增一行**（不改任何既有行的数据） |

```markdown
| **⚠️ 色卡 ≠ 技能（在 ContextManifest 中的类型归属）** | **色卡条目在 `docs/contract/CONTEXT-MANIFEST.md` 中**暂借 `entry_type = "skill"` 承载**（2026-12-05 裁决：验收标准写死「六类」，不新开 `colorcard` 类）；但**权利核验仍走色卡自己的口径**，即本表 §1.2 的 `source_category` 四档 + §1.3 的 `license` 规则 + 本节的「清单待补」状态，**不适用 §3 技能表的口径**。**色卡是权利资产**（LIRA 导演色卡含 200 位导演肖像，肖像权与著作权分离），与「技能正文」的权利性质不同 —— 见 `docs/legal/P2-RIGHTS-LEDGER-MAP.md` §3 |
```

### 4.2 为什么放在这里（而不是别处）

| 候选位置 | 判断 |
| --- | --- |
| §4.2「当前状态」表 | ✅ **选中** —— 该表本就是**色卡专属**的状态表（§4 是「色卡来源台账」）；标记行紧邻「清单待补」「落位目录」，读者**先看到状态、后看到归属标记**，自然 |
| §3 技能表（71 行） | ❌ 会让**技能表**里出现色卡条目 —— 反而**制造**「色卡是技能」的错觉，与裁决意图相反 |
| §4.6（落位目录） | ❌ 那是路径信息，与权利口径无关 |
| §1.2 四档表 | ❌ 四档是 `source_category` 的**取值**定义，与「在上下文清单里怎么承载」是**两个维度** |

### 4.3 标记行满足的三个要求

| Lead 要求 | 落实 |
| --- | --- |
| ①「色卡条目暂借 `skill` 类型」 | 行内明写「**暂借 `entry_type = "skill"` 承载**（2026-12-05 裁决：验收标准写死「六类」，不新开 `colorcard` 类）」 |
| ②「权利核验仍走色卡自己的口径」 | 行内明写「**权利核验仍走色卡自己的口径**……**不适用 §3 技能表的口径**」 |
| ③「一眼看出色卡不是技能」 | 行首加粗 **`⚠️ 色卡 ≠ 技能`** + 结尾点名「**色卡是权利资产**……**肖像权与著作权分离**」，并指向本文 §3（G2 色卡缺口） |

### 4.4 未改动的东西（严守）

| 项 | 状态 |
| --- | --- |
| `SKILL-SOURCE-LEDGER.md` 的**任何既有行的数据** | ✅ **未改**（只新增一行） |
| `SKILL-SOURCE-LEDGER.md` 的 71 行技能表 | ✅ **未动** |
| `ASSET-BOM.csv` / `SBOM.csv` / `BASELINE-LICENSE.md` / `HIGGSFIELD-LICENSE.md` / `README.md` / `P0-ACCEPTANCE.md` | ✅ **未动**（本次只写了两个文件） |
| `docs/contract/**` / `platform/**` / `config/**` / `toonflow/` | ✅ **未动** |

> ⚠️ **README.md L72–74 的警告仍然有效**：「`tools/legal/build_asset_bom.py` 的硬编码事实表仍是裁决前的……**禁止用 `--force` 重建**（会丢失裁决）」——
> 本次**没有**运行任何 `tools/legal/**` 脚本。

---

## 5. 供测试接入的 `align-check` 锚点

> 2026-12-05 Lead 决策 2：「把 `align-check` 纳入 **P2-08 的测试集**……写成一段可直接被 pytest 调用的小节
> （在 `CONTEXT-MANIFEST.md` 里标注「**供测试接入**」的锚点），并告诉我测试 owner 该怎么接。」

### 5.1 锚点位置

**文件**：`docs/contract/CONTEXT-MANIFEST.md`
**小节**：**§8.6「供测试接入：`align-check` 回归用例」**（新增，标注 ⛔ **供测试接入**）

### 5.2 测试 owner 怎么接（三步）

#### 第 1 步：直接调子命令（最简）

```python
# tests/test_p203_context_manifest.py
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]      # 仓库根
PY   = ROOT / "platform/.venv/Scripts/python.exe"  # Windows；Linux 用 "python3"

def test_align_check_receipt_hash_primitive():
    """P2-03 §8.6：context_manifest_hash 的哈希原语必须与 P2-01 的 sha256_of 一致。

    回归目标：K8「双哈希原语被混用」——
    canonical_hash（递归逐层）与 flat_hash（平铺）**即使对纯标量 dict 也不同**。
    若有人把 context_manifest_hash 改回 canonical_hash，本用例会红。
    """
    cmd = [str(PY), str(ROOT / "docs/contract/_verify/context_manifest.py"),
           "align-check",
           "--manifest", str(ROOT / "docs/contract/_verify/samples/manifest.json")]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8",
                                             "PYTHONUTF8": "1"})
    assert r.returncode == 0, f"align-check 应通过，实际 exit={r.returncode}\n{r.stdout}\n{r.stderr}"
    assert "两法一致 = True" in r.stdout
```

#### 第 2 步：直接调函数（更快，可加更细的断言）

```python
import sys
from pathlib import Path
sys.path.insert(0, str(ROOT / "docs/contract/_verify"))
import context_manifest as cm

def test_context_manifest_hash_equals_p2_01_sha256_of():
    manifest = json.loads((ROOT / "docs/contract/_verify/samples/manifest.json")
                          .read_text(encoding="utf-8"))
    payload = {
        "manifest_version": manifest["manifest_version"],
        "project_id": manifest["project_id"],
        "shot_set_hash": manifest["shot_set_hash"],
        "included_hash": manifest["included_hash"],
        "excluded_hash": manifest["excluded_hash"],
        "provider_request_hash": manifest["provider_request_hash"],
    }
    # 本文：平铺
    assert cm.flat_hash(payload) == cm.context_manifest_hash(manifest)
    # P2-01：平铺（复用其模块，不重写）
    p2 = cm._load_p2_01_validator_module()
    assert p2 is not None, "P2-01 validate_contract.py 必须可加载"
    assert cm.flat_hash(payload) == p2.sha256_of(payload)

def test_recursive_and_flat_primitives_differ():
    """**防回退**：确认两种原语确实不同 —— 若哪天它们变得相同，
    说明规范被改坏，本用例必须先红。"""
    payload = {"a": "1", "b": "2"}
    assert cm.canonical_hash(payload, exclude=frozenset()) != cm.flat_hash(payload)
```

#### 第 3 步：建议再加一条**反向**用例（可选，但推荐）

```python
def test_context_manifest_hash_changes_when_excluded_changes():
    """P2-03 §4.7：context_manifest_hash 必须覆盖 excluded_hash。
    场景：换了旧版本草稿 → included 没变，excluded 变 → 清单哈希必须变。"""
    m = json.loads((ROOT / "docs/contract/_verify/samples/manifest.json")
                   .read_text(encoding="utf-8"))
    before = m["context_manifest_hash"]
    m["excluded"].append({"entry_id": "doc:new-stale@1.0.0", "entry_type": "document",
                           "exclusion_reason": "stale_revision",
                           "source_ref": "x://y", "marker": "CANARY-NEW"})
    m["excluded_hash"] = cm.excluded_hash(m["excluded"])
    m["context_manifest_hash"] = cm.context_manifest_hash(m)
    assert m["context_manifest_hash"] != before
```

### 5.3 期望输出（测试 owner 的**判定基准**）

```
$ platform\.venv\Scripts\python.exe docs\contract\_verify\context_manifest.py align-check \
      --manifest docs\contract\_verify\samples\manifest.json
  payload 顶层字段数 = 6（全部为标量 string）
  本文 flat_hash(...)                = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
  P2-01 stable_json+sha256_of(...)   = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
  两法一致 = True
```

| 判定 | 条件 |
| --- | --- |
| ✅ **通过** | 退出码 `0` **且** stdout 含 `两法一致 = True` |
| ❌ **失败** | 退出码 `≠ 0`；或 stdout 含 `两法一致 = False`；或 stderr 非空（含加载失败） |

> ⚠️ **环境提醒**：必须用 `platform/.venv/Scripts/python.exe`（Windows），
> 并设 `PYTHONIOENCODING=utf-8` + `PYTHONUTF8=1` ——
> 否则 Windows GBK 会在中文输出上抛 `UnicodeEncodeError`。
> `align-check` 需要 `jsonschema`（P2-01 模块 import 时要），故**必须用平台 venv**。

### 5.4 同时可纳入 P2-08 的其他现成用例

| 命令 | 断言 | 覆盖 |
| --- | --- | --- |
| `context_manifest.py demo` | 退出码 `0`；stdout 含 `总结果：✅ 全部通过` | 四个演示全绿（重放 / canary / fail-closed / O1 五层） |
| `context_manifest.py o1-demo` | 退出码 `0`；stdout 含 `结论：✅ O1 五层链路正确` | 缺口 3：语义层确实被执行 |
| `context_manifest.py align-check` | 退出码 `0`；stdout 含 `两法一致 = True` | 缺口 1：哈希原语一致（**N10 裁决：纳入**） |
| `context_manifest.py verify --manifest …/manifest.json` | 退出码 `0` | 清单自身自洽 |
| `context_manifest.py verify --manifest …/manifest.json --payload …/payload_leaky.json` | 退出码 `1`；stderr 含 `canary 检出泄漏` | 负例：canary 必须能拦住泄漏 |
| `validate_contract.py`（P2-01 的） | 退出码 `0`；stdout 含 `通过 52 项，失败 0 项` | 不得被 P2-03 改坏 |

---

## 6. 风险、未覆盖场景、回退方案

### 6.1 风险

| # | 风险 | 等级 | 说明 | 缓解 |
| --- | --- | --- | --- | --- |
| **R1** | **G1/G2 在 P5-01/P5-02 回填前挡住技能与色卡** | 🟠 P2（**已降级**） | 71 项技能 `status=template`、色卡清单待建 → 技能类条目逐条被拒 | ✅ **2026-12-06**：阻断原因已从「净室未解除」改为「**登记要素不齐**」；净室前提解除后，授权实现者**可取证 / 可导入 / 可回填** → **此缺口可由 P5-01 / P5-02 实质推进**。<br>✅ **粒度保障**：拒绝**按条目**生效（§1.5.1 E1/E3）—— **不涉及技能的请求不被阻塞**；**P3-06 单文本通道在 P5-01 之前可跑通**。<br>⚠️ **可执行的推进动作（依赖项）**：**P5-01 至少回填 1 条 `implemented` 技能样本**（含 `version` / `evidence` / `similarity_review` / `test`），**供 O0 实跑验收使用** —— 否则 O0 的 pass 分支（E2）**无样本可验**。这是 **P5-01 → P3-04/O0** 的**前置依赖**，需在派发中显式登记 |
| **R2** | **`LGPL-3.0` 依赖未做义务评估** | 🔴 P1 | 1 行依赖判为 fail；若运行时必需 → 拒绝整次 O0 → **可能挡住全部构建** | 需确认该依赖是否运行时必需；若必需 → 替换或完成义务评估 |
| **R3** | **`egress` 在平台侧、台账侧没有对应列** | 🟠 P2 | O0 若自行用 `allowed_use` 推断出网 → **客户素材会被放出去** | §1.2.2 明写「**不得用 `allowed_use` 代替 `egress` 判定**」；建议 S2（复用 `egress_allowed()`，不重算） |
| **R4** | **台账数据与平台数据可能失配** | 🟠 P2 | `ASSET-BOM.csv`（仓库文件事实）vs `Asset` 表（运行时事实）—— 同一资产多次登记时 `material_class` 可不同 | §1.2.4 S1：**台账侧不动**，出网以平台侧为唯一事实源 |
| **R5** | **`SBOM.csv` 的 `source_commit` 可能随依赖升级漂移** | 🟡 P3 | 依赖升级 → commit 变 → 触发「来源漂移」fail | 这是**有意的**（基线锁定）；但需明确「升级依赖」的流程会连带更新 SBOM |
| **R6** | **P2-04 实现方若自行重算 `egress`** | 🟠 P2 | 与 `require_egress()` 不同源 → 守卫点与判定点漂移 | 建议 S2；并在 P2-04 派发中明写「复用 `asset_registry.egress_allowed()`」 |
| **R7** | **本文的口径可能被 O0 实现方「顺手简化」** | 🟡 P3 | 如「无法判定就跳过」—— 那就等于给 fail-closed 开洞 | §2 的伪码把「无法判定 → REJECT」写死；P2-08 用测试锁住 |

### 6.2 未覆盖场景（明确声明）

| # | 未覆盖 | 为什么 |
| ---: | --- | --- |
| 1 | **色卡的逐条权利判定** | 清单本身待补（§4.2）—— 属**登记义务**，由 P5-02 推进。✅ **2026-12-06**：取证路径的**净室限制已解除**，现在可取证 —— 余下的是**逐条清单与肖像权口径**的建立 |
| 2 | **导演肖像权与著作权的分离判定** | `[M]` 只声明「200 位导演色卡」，**未见肖像授权文件**；权利性质需法务口径，不在本文 |
| 3 | **`Asset` 表的实时数据** | 本文只读**字段定义**与**判定函数**（`asset_registry.py`）；未连数据库取实例数据 —— `platform/**` 不在我的写范围 |
| 4 | **`stable/` 下的实际资产字节** | ✅ **2026-12-06**：净室前提已解除，**现在可读**。本文**当次撰写时**未读（§0.1「历史事实」），O0 的判定不依赖读内容 —— 依赖的是 `[BOM]` 登记的**元数据 + 许可判定** |
| 5 | **非 npm 生态的依赖** | `SBOM.csv` 实测 **109 行全部 `ecosystem=npm`**；Python/pip、系统包、模型权重**不在 SBOM 内** —— 见 §6.3 G9（本文新增缺口） |
| 6 | **模型权重与训练数据的许可** | 平台侧的 `provider_id`/`model_id`（`CONTEXT-MANIFEST.md` §4.4 白名单）指向的模型，其权重许可**不在任何台账内** —— 见 §6.3 G10 |
| 7 | **出网许可的「用户授权」维度** | `material_class=client` 是**默认**；用户是否**明确授权**出网，无字段记录 |

### 6.3 本文新增识别的缺口（在既有台账缺口之上）

| # | 缺口 | 状态 |
| ---: | --- | --- |
| **G9** | **SBOM 只覆盖 npm**（109/109 行 `ecosystem=npm`）；Python 依赖（`platform/.venv` 内）、系统二进制、字体、模型权重**均不在任何许可台账内** | ⚠️ **O0 无法判定 → fail-closed**；建议：若原创链用到 Python 侧依赖，需扩 SBOM 范围（**归属：集成 owner / P2-04 派发时决定**） |
| **G10** | **模型权重与训练数据许可无台账** | ⚠️ O0 若校验「provider 请求」，**模型许可**无处可查 → 无法判定 → fail-closed；这意味着 **O0 无法完整校验出网请求的许可面** —— 需明确 O0 的校验边界（建议：O0 校验**资产与技能**，模型许可由 provider 注册表负责） |

> **G9/G10 是本文在执行映射任务时新发现的**，此前未在任何台账中登记。

### 6.4 回退方案

| 场景 | 回退 |
| --- | --- |
| §1.2 的出网口径与集成 owner 的实现冲突 | 以**集成 owner** 为准（运行时字段归平台）；本文 §1.2 的**规则**（复用 `egress_allowed()`、不重算、无法判定即拒）不变 |
| O0 因 G1/G2 被全量拒绝 | ① 缩小 O0 的验收范围到「**资产类 + 依赖类**」（这两类 G1/G2 不影响）；② 技能类待 P5-01 回填后再纳入 —— **不得**为跑通而把 `template` 当成 pass |
| O0 因 R2（LGPL）被全量拒绝 | 确认该依赖是否运行时必需；必需 → 替换或完成义务评估；非必需 → 移出 SBOM 覆盖范围（**记录在案**） |
| 本文的判定规则与 P2-04 实现口径冲突 | 走**实测对齐**（像 `align-check` 那样做一条可运行的比对），**不靠文档措辞**统一 |
| 整体不可用 | 退回 `[R]` L699 的现状：O0 **尚无实现**，ShotPackage 仍为**待 spike 验证的候选共享契约**（`[P2-01]` L34），不强上 O0 |

---

## 7. 边界声明

- 本文**只产出对接说明与判定规则**，**不含生产实现**（`platform/**`、`config/**` 不在我的写范围）。
- 本文**未修改**任何既有台账的**数据**；只在 `SKILL-SOURCE-LEDGER.md` §4.2 **新增一行标记**（§4）。
- 本文**未运行** `tools/legal/**` 的任何脚本（README L72–74：**禁止用 `--force` 重建**）。
- 本文**当次撰写时未读取** `stable/` 下任何专有正文（**历史事实**，见 §0.1「历史事实」段）；✅ **2026-12-06 后**净室前提已解除，授权实现者可取证 / 可导入。
- 本文**未触碰** `docs/contract/**`（除 §5 的 `align-check` 锚点小节，由 Lead 决策 2 明确授权）、`platform/**`、`config/**`、`toonflow/`。
- 本文的所有上游事实引用带**文件 + 字段名 + 行号**；所有分布统计为**本机实测**（`[实物]`）。

---

*（完）*
