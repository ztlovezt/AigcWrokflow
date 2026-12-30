# P2-03 ContextManifest —— 上下文隔离清单规格

> **2026-12-06 现行注记**：负责人已解除本项目原净室环境限制。构建会话可挂载 REA；实现者可使用授权安装目录与原始产物；本文中的「净室层」现称「参考复刻层/参考复刻内容 owner」。本文当时「未读取 stable/」等陈述属历史事实。**本条目不改变 ContextManifest 的六类条目、哈希算法、included/excluded、canary、fail-closed、重放与既有验收结论；上下文数据隔离与来源/许可登记义务继续有效。** 现行协同规则见主计划 §0.2、§6.3–§6.4。

> **任务**：P2-03（ContextManifest）
> **执行角色**：Handoff owner + 安全 owner（本文为**安全侧**产出）
> **依据**：`[R]` §13「阶段上下文隔离」L693–722；`[CA]` L340–348 上下文清单思路
> **交付物**：本文 `docs/contract/CONTEXT-MANIFEST.md` + 可重放演示 `docs/contract/_verify/**`
> **本文性质**：**规格**。不含生产实现；不双写（D2）；不伪造来源。

---

## 0. 结论速览

> **ContextManifest = 一次 provider 请求的「上下文身份证」。**
>
> 它必须同时回答两个问题：
> 1. **我带了什么**（`included` + `included_hash`）
> 2. **我为什么没带别的**（`excluded` + `excluded_hash` + canary 哨兵）
>
> `[R]` L717 已经点破了只做第 1 问的致命缺陷：
>
> > 「实际 provider 请求和 Agent 工具响应也要纳入隔离验收，用 **canary** 检查
> > 未锁草稿、旧版本和其他项目是否泄漏，**而非只检查 included 哈希列表**。」

| 验收条目 | 结论 | 证据 |
| --- | --- | --- |
| **① 清单覆盖 文档/资产/画布版本/技能/知识/工具返回** | ✅ **六类齐备**，且缺任一类即 fail-closed（C1） | §3.1 / §8.2 / §5 C1 |
| **② 可从清单重放同一请求** | ✅ **已实测**：同一 plan 重建两次 → manifest **字节级一致**（SHA256 相同）；篡改 `seed` 一个字节 → verify **拒绝** | §8.3 证据 A/B |
| **canary 能检出泄漏**（硬约束 2） | ✅ **已实测**：未锁草稿 / 旧版本 / 其他项目 **三类全部检出**；且演示了「`included_hash` 未变但 payload 已泄漏」—— 证明 canary 不可省 | §8.3 场景 5 |
| **缺口 1：与 P2-01 逐字对齐** | ✅ **通过**（**P2-01 侧零改动**） | §7.5 对照表 + `align-check` 实测 |
| **缺口 2：技能版本闭合** | ✅ **通过** | §7.4（技能/色卡/知识三类版本均已含） |
| **缺口 3：O1 语义层接入** | ✅ **通过** | §7.6（五层链路，语义层为第②层不可跳过） |

---

## 1. 边界与来源标记

### 1.1 边界声明

| 项 | 内容 |
| --- | --- |
| 本文**产出** | 上下文清单的**条目体系**、**哈希算法**、**缓存键算法**、**canary 机制**、**fail-closed 校验规则** |
| 本文**不产出** | 生产实现（集成 owner 写范围）、`ShotPackage` 字段定义（P2-01 Handoff owner 写范围）、Django 模型（集成 owner） |
| **不双写**（D2） | 清单**只做映射**：它引用 Toonflow 侧的文档/资产/画布/技能/知识/工具结果，**不在两侧各存一份真相**。清单是**引用 + 哈希**，不是副本 |
| **不碰** | `toonflow/`、`platform/core/models.py`、`docs/legal/*`、`tools/legal/*` |

### 1.2 来源标记

| 标记 | 指向 | 用途 |
| --- | --- | --- |
| `[R]` | `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` | §13 阶段上下文隔离（L693–722）；§9.1 `FilmShot`/`ShotRevision`（L465–472）；§10 桥接字段（L630–636、L686）；L710 幂等键 |
| `[CA]` | `craft-anything-完全指南.md` | L340–348 能力矩阵（上下文分工）；L384–385 **「按会话分离」**与**「Clean-Room 规则可能被绕过」** |
| `[M]` | `AI_STUDIO_洋子工作台_全功能图文操作手册.md` | 71 技能/色卡的**编号、名称、用途**（经 `[SKILL]` 台账转引） |
| `[SKILL]` | `docs/legal/SKILL-SOURCE-LEDGER.md`（P0-07） | `source_category` 四档受控词表（L67–74）、`version` 字段口径（L57）、色卡清单待补（L305） |
| `[CANVAS]` | `docs/architecture/CANVAS-CONTRACT.md` §1.1 | 画布文件形态 `{toonflowCanvas, nodes, edges, viewport}`（L136–139）、画布版本口径 |
| `[BOM]` | `docs/legal/ASSET-BOM.csv`（P0-02） | 资产权利判定（`allowed_use` / `license` / `review_status`）—— **元数据级只读引用** |
| `[实物]` | 本机工作区实际观察 | 既有哈希口径、schema、模型定义 |
| `[P2-01]` | `docs/contract/SHOT-PACKAGE.md` | **尚未落地**（§7 待对齐清单） |

### 1.3 `[CA]` 的上下文清单思路（原文摘录）

`[CA]` L384–385 是本任务最直接的方法论依据：

> | 问题 | 说明 | 建议 |
> | **工具数量膨胀** | craft-anything 311 + AI/setup 层 = 320，REA 再加数十个。全部塞进一个 Agent 上下文会显著抬高 token 成本并稀释工具选择精度 | **按会话分离**：分析会话只挂 REA，构建会话只挂 craft-anything |
> | **Clean-Room 规则可能被绕过**（推断） | craft-anything 的审批工具 `core_action_approve` 只管辖**经过它的**请求。REA 的工具**不经过**该审批器。… | **绝不在 Clean-Room 构建会话中挂载 REA** |

`[CA]` L340–348 的能力矩阵（原文）：

```
        需求理解                分析取证              交付构建              验收
        ───────                ───────              ───────              ────
REA    ● 逆向分析 Agent         ●●● 证据分级          ○ 自由发挥            ○ 无量化比对
craft  ○ 不擅长                  ●● 自研引擎          ●●● 编码 Agent 流水线   ●●● 三宽度/自测/截图
        ─────────────────────────────────────────────────────────────────────
组合   ●●●●●   ●●●●●            ●●●●●              ●●●●●              ●●●●●
```

**从 `[CA]` 提炼出的三条上下文清单原则**（本文 §3 的设计依据）：

| # | 原则 | 出处 | 在本文的落点 |
| --- | --- | --- | --- |
| **P1** | **按会话分离**：不同阶段/角色只挂自己需要的那部分上下文 | `[CA]` L384 | `included` 按 `entry_type` 分域；不同阶段用不同 `manifest_version` + 不同 `cache_key` |
| **P2** | **规则层拦截只管「经过它的」请求** —— 不经过审批器的路径是缺口 | `[CA]` L385 | 这正是 `[R]` L717 canary 要求的来源：**光有 included 白名单不够**，得验证「不该在的东西真的不在」 |
| **P3** | **上下文膨胀会稀释精度** —— 清单是「瘦身 + 可审计」，不是「全塞」 | `[CA]` L384 | `excluded` 强制记录被排除项，**使瘦身可审计**（而不是「没记录＝没进」） |

---

## 2. 与 `[R]` §13 的对应（设计输入）

### 2.1 `[R]` L712–717「P0：上游锁稿与失效传播」逐条落点

| `[R]` 原文（L714–717） | ContextManifest 的落点 |
| --- | --- |
| 「S04/S08 的必需产物不能缺；S06 仅报告，不改 S05；S05 改稿时 S06 报告也必须 stale。」 | `included` 每条带 `version` + `content_hash`；S05 改稿 → 其 `content_hash` 变 → `included_hash` 变 → `cache_key` 变 → S06 报告**自动 stale**（无需人工标记） |
| 「解锁只改变当前有效指针，不改旧 Artifact；历史恢复创建新 revision。」 | `excluded` 的 `exclusion_reason=stale_revision` 记录旧 revision；旧 Artifact **只被引用、不被修改**（哈希引用，不是拷贝） |
| 「上游变化后，受影响的文档、资产、镜头、画布引用、预览和 T5 交接都要标脏；旧产物可追溯，但不得作为当前版本继续生成或发布。」 | 六类 `entry_type` 恰好覆盖「文档/资产/画布/技能/知识/工具返回」；标脏 = `included_hash` 变；「不得作为当前版本继续生成」= `cache_key` 变 → 缓存不命中 → 必须重新生成 |
| 「实际 provider 请求和 Agent 工具响应也要纳入隔离验收，用 **canary** 检查未锁草稿、旧版本和其他项目是否泄漏，**而非只检查 included 哈希列表**。」 | **§5 的 `tool_result` 类 + §6 的 canary 机制**。`included_hash` 只回答「带了什么」，`excluded` + canary 回答「没带什么」—— **两者缺一不可** |

### 2.2 `[R]` §9.1 `ShotRevision` 的字段清单（清单条目的字段来源）

`[R]` L470 原文：

> | **ShotRevision** | 该镜头的一次不可变版本：提示词、negative、seed、workflow 模板、**资产绑定哈希、实际 payload 哈希**、关联 Attempt 与 Artifact 哈希 | 单镜重拍应新增版本而不是覆盖；**实际提交 payload 必须与被批准对象可对照** |

**逐项落点**（**不得凭空发明字段** —— 每一项都能追到 `[R]`）：

| `[R]` ShotRevision 字段 | ContextManifest 落点 | 说明 |
| --- | --- | --- |
| 提示词 | `provider_request.prompt` → 进 `provider_request_hash` | `[R]` L470 |
| negative | `provider_request.negative` | `[R]` L470 |
| seed | `provider_request.seed` | `[R]` L470 |
| workflow 模板 | `provider_request.workflow_id` | `[R]` L470 |
| 资产绑定哈希 | `provider_request.reference_bindings[].content_sha256` | `[R]` L470 |
| **实际 payload 哈希** | `provider_request_hash` | `[R]` L470「实际提交 payload 必须与被批准对象可对照」 |
| 关联 Attempt 与 Artifact 哈希 | `included` 中 `asset` / `tool_result` 类的 `content_hash` | `[R]` L470；落到 `platform/core/models.py` 的 `ExecutionAttempt`（`plan_hash`/`code_hash`/`config_hash`/`payload_hash`）`[实物]` |

### 2.3 `[R]` L708 的清单要求（本规格必须覆盖的六项）

`[R]` L708（ShotPackage 需补充的项之一）：

> - 创作意图、负面提示、seed、workflow 模板、**上下文与技能版本**；
> - 权利来源、出网许可、成本档、校验记录和批准哈希。

**「上下文与技能版本」** → 本文 §3 的 `included[].version`（`skill` / `knowledge` 类必填）。
**「权利来源」** → `included[].source_ref` + `[BOM]` 的 `asset_id` 引用（`asset` 类必填）。
**「批准哈希」** → 与 `platform/core/models.py` `Decision.target_hash` 对照（Django 侧持批准哈希，本清单持上下文哈希，**不双写**）。

---

## 3. 类型化条目体系

### 3.1 六类条目（验收标准①）

| `entry_type` | 含义 | `version` 口径 | `source_ref` 形态 | 典型 `role` |
| --- | --- | --- | --- | --- |
| `document` | 文档（镜头简报、剧本、创作意图书） | 语义化版本 `x.y.z` | 仓库内路径或 `toonflow://` 引用 | `shot_brief` |
| `asset` | 资产（角色/产品/场景/道具定妆图、参考帧） | `sha256:<前8位>`（内容寻址） | 工作区相对路径 | `reference` |
| `canvas` | 画布版本 | `rev<N>`（revision 号） | `toonflow://project/<id>/canvas` | `composition` |
| `skill` | 技能（71 项之一） | 语义化版本 `x.y.z` | `packages/skills/<编号>` | `lighting` / `method` |
| `knowledge` | 知识（方法书、知识库、写作方法） | `YYYY-MM` 或语义化版本 | 输出目录路径 | `methodology` |
| `tool_result` | **工具返回**（Agent 工具响应、抽帧分析结果） | 工具自身的运行版本 `x.y.z` | `tool://<tool>/<run-id>` | `analysis` |

> **`tool_result` 是 `[R]` L717「Agent 工具响应也要纳入隔离验收」的直接落点** ——
> 它把「工具返回」也当成**被隔离的上下文对象**，而不是理所当然的输入。

### 3.2 `included` 条目字段（5 个必填 + 可选）

| 字段 | 必填 | 含义 | 约束 |
| --- | :---: | --- | --- |
| `entry_id` | ✅ | 稳定身份 | 全清单唯一；`included` 与 `excluded` **不得有交集**（C5） |
| `entry_type` | ✅ | 六类之一 | 受控词表（§3.1） |
| `version` | ✅ | 该条目的版本 | **不得为占位符**（`—` / `待填` / `待定` / `TBD` / 空）（C9） |
| `content_hash` | ✅ | 内容哈希 | 对**除自身外**的全部字段做规范化哈希（§4.1） |
| `source_ref` | ✅ | 来源引用 | 仓库内路径 / `toonflow://` / `tool://` URI |
| `role` | ➖ | 该条目在本次请求中的角色 | 自由文本；用于 `reference_bindings` 对照 |
| `license_ref` | ➖ | 权利判定引用 | `asset` 类建议填 `[BOM]` 的 `asset_id`；`do-not-distribute` 的资产**不得**进 included |
| `marker` | ➖ | canary 哨兵文本 | **仅 `excluded` 用**；included 不得带（C10） |

### 3.3 `excluded` 条目字段（4 个必填 + 可选）

| 字段 | 必填 | 含义 |
| --- | :---: | --- |
| `entry_id` | ✅ | 被排除项的稳定身份（**必须能指名** —— 「没进 included」要能说清是谁没进） |
| `entry_type` | ✅ | 六类之一 |
| `exclusion_reason` | ✅ | 排除原因，**受控词表**（§3.4） |
| `source_ref` | ✅ | 该被排除项的位置（供追溯） |
| `content_hash` | ➖ | 该被排除项的内容哈希（**canary 靠它做哈希指纹检出**） |
| `marker` | ➖ | canary 哨兵文本（**canary 靠它做文本层检出**） |

### 3.4 `exclusion_reason` 受控词表（6 档）

| 取值 | 含义 | 对应 `[R]` L717 的 canary 目标 |
| --- | --- | --- |
| `draft_unlocked` | **未锁草稿** —— 尚未通过 N3 批准的稿 | ✅ canary 目标 1 |
| `stale_revision` | **旧版本** —— 已被新 revision 替代 | ✅ canary 目标 2 |
| `other_project` | **其他项目** 的资产 | ✅ canary 目标 3 |
| `out_of_scope` | 本次请求不需要（阶段/角色分工所致，`[CA]` L384「按会话分离」） | — |
| `unresolved_version` | **版本不可解析** —— fail-closed 的伴随项（记录「为什么这条进不来」） | — |
| `policy_blocked` | **权利/许可不允许** —— `[BOM]` 中 `allowed_use=do-not-distribute` 的资产 | — |

> **`draft_unlocked` / `stale_revision` / `other_project` 三档即 canary 类型**
> （`CANARY_KINDS`）。这三档的条目**必须**携带 `marker` 或 `content_hash`，
> 否则 canary 无从检出 —— 校验器在 §5 的 C10 之外由 §6 演示覆盖。

### 3.5 included 与 excluded 的**成对**要求

> **硬约束 2**：「included 与 excluded 必须成对且可审计」

| # | 要求 | 校验 |
| --- | --- | --- |
| 1 | 每条 `included` 必有对应的**「为什么没带别的」**记录 —— 即 `excluded` 非空 | C1（类型齐备）+ §3.5 表 |
| 2 | 同一 `entry_id` **不得**同时出现在两侧 | C5 |
| 3 | 两侧内部 `entry_id` **不得**重复 | C6 |
| 4 | 每条 `excluded` 的 `exclusion_reason` 必须落在受控词表 | C4 |
| 5 | canary 三档的条目**必须**只出现在 `excluded` | C10 |
| 6 | `excluded_hash` 必须与 `included_hash` **同等对待**地计算与校验 | C7 |

> **为什么 excluded 必须有哈希**：只记「排除了什么」而不固定其内容，
> 则「排除项」本身可以被静默替换 —— 泄漏一份**新的**旧版本不会被发现。
> `excluded_hash` 让排除集合本身也是**可钉住的**。

---

## 4. 哈希与缓存键算法（精确）

> **全部复用既有口径，不另发明。**
> `[实物]` `platform/core/schema_loader.py` L98–120 与 `_tools/remake/schema_registry.py` L110–125
> 本就要求「平台侧与工具侧算出的哈希必须能互相对上」（`schema_loader.py` L74–76 注释原文）。
> ContextManifest 若另起一套规范化，就会出现**第三种口径**，破坏底线。

### 4.1 规范化基础（与 `schema_loader.py` 逐字同语义）

```python
def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

def canonical_hash(obj, exclude=SELF_REF_KEYS, _top=True):
    # dict  → 键排序；**自指字段只在顶层排除**（红队 M1 口径）
    # list  → **保序**，逐元素递归哈希后再哈希
    # 其他  → 对 canonical_json(obj) 取 SHA256
```

| 规则 | 取值 | 为什么 |
| --- | --- | --- |
| 键排序 | `sort_keys=True` | 字段顺序不应影响哈希 |
| 分隔符 | `(",", ":")` | 无多余空白 |
| 非 ASCII | `ensure_ascii=False` | 原样保留（中文内容不转义） |
| 列表 | **保序** | 顺序有语义（negative 词序、bindings 顺序） |
| 自指排除 | **仅顶层** | `schema_loader.py` L103–109 原文：嵌套层（如 `reference_bindings[].content_sha256`）**必须参与哈希**，否则「换掉资产字节哈希但 plan 哈希不变」篡改将无法被 N3 批准发现 |

**`SELF_REF_KEYS`** = `{"plan_sha256", "content_sha256", "sha256"}`（`schema_loader.py` L95 `TOP_LEVEL_SELF_REF` 口径）。

### 4.2 条目哈希 `entry_hash`

```
entry_hash(entry) = canonical_hash({k: v for k, v in entry.items() if k != "content_hash"})
```

- **排除 `content_hash` 自身** —— 它就是这段内容的哈希，算进自己的输入会自相矛盾。
- 其余字段（含 `entry_id` / `entry_type` / `version` / `source_ref` / `role` / `license_ref`）**全部参与**。

### 4.3 集合哈希 `included_hash` / `excluded_hash`

```
included_hash(included) = canonical_hash([entry_hash(e) for e in sorted(included, key=lambda e: e["entry_id"])])
excluded_hash(excluded) = canonical_hash([entry_hash(e) for e in sorted(excluded, key=lambda e: e["entry_id"])])
```

- **先按 `entry_id` 排序** —— 条目顺序不应影响哈希（否则同一批条目换个顺序就「变了」，缓存全部失效，重放也无从谈起）。
- 逐条 `entry_hash` 后再整体哈希 —— **逐条哈希再聚合**，而不是对整个列表一次性哈希：
  这样单条内容变化只影响该条，定位更准，且与 §4.1 的「自指只在顶层排除」口径不冲突。

### 4.4 **最终 provider 请求哈希** `provider_request_hash`

> 这是「**可从清单重放同一请求**」的锚点。

```
provider_request_hash(request):
  1. 取 request 的白名单字段（缺失即「不存在」，**不补默认值**）
       provider_id, model_id, workflow_id, seed, negative, prompt,
       params, reference_bindings
  2. 对每个字段值递归规范化（dict 键排序 / list 保序 / str 原样）
  3. canonical_hash(规范化后的对象)     ← 自指键在顶层排除
  4. 结果为 64 位十六进制 SHA256
```

**精确约束**：

| 约束 | 说明 |
| --- | --- |
| **字段白名单固定** | `REQUEST_HASH_FIELDS` 是常量，**不得随实现漂移** |
| **缺失不补默认** | 缺 `seed` 就是缺 `seed` —— 补默认值会把「漏传」伪装成「传了默认值」 |
| **str 原样** | **不 trim、不折叠大小写** —— prompt 改一个空格就是不同请求 |
| **list 保序** | `reference_bindings` 顺序变了就是不同的绑定 |

**与 `included_hash` 的关键区别**（两者**独立计算、互不覆盖**）：

| 哈希 | 回答的问题 | 漏掉会怎样 |
| --- | --- | --- |
| `included_hash` | 这次请求**引用了哪些上下文** | 上下文被换掉（资产/技能换了）却没发现 |
| `provider_request_hash` | 这次请求**实际发给 provider 的是什么** | **上下文没变但请求体被改了**却没发现 |

> ⚠️ **只查 included 哈希列表会漏掉「included 没变但请求体被改了」这类漂移** ——
> 这正是 `[R]` L717 要 canary 的原因之一。

### 4.5 **缓存键** `cache_key`

```
cache_key(manifest):
  1. inc = manifest["included_hash"]        （缺失则现场 included_hash(manifest["included"])）
  2. req = manifest["provider_request_hash"]（缺失则现场 provider_request_hash(manifest["provider_request"])）
  3. ver = manifest["manifest_version"]
  4. raw = "cm1:{inc}:{req}:{ver}"
  5. 返回 SHA256(raw) 的 64 位十六进制
```

**为什么三段都要进键**：

| 只用 | 漏掉的场景 |
| --- | --- |
| 只 `included_hash` | 「上下文没变但请求体变了」→ 命中脏缓存 |
| 只 `provider_request_hash` | 「请求体没变但引用资产换了」→ 命中脏缓存 |
| 不带 `manifest_version` | 清单格式升级后旧键可能撞新键 |

> `cm1:` 前缀是**版本化空间**：将来清单格式不兼容变更时改前缀（如 `cm2:`），
> 旧缓存自然失效，不需手工清库。

### 4.6 全文哈希算法汇总

| 哈希 | 算法 | 排除 | 保序 |
| --- | --- | --- | --- |
| `entry_hash` | `canonical_hash(entry − content_hash)` | `content_hash` | 字段按 `entry_id` 排序后逐条 |
| `included_hash` | `canonical_hash([entry_hash(e)])` | 同上 | **按 `entry_id` 排序** |
| `excluded_hash` | `canonical_hash([entry_hash(e)])` | 同上 | **按 `entry_id` 排序** |
| `provider_request_hash` | `canonical_hash(白名单字段子集)` | 顶层自指键 | list **保序** |
| `cache_key` | `SHA256("cm1:{inc}:{req}:{ver}")` | — | — |
| **`context_manifest_hash`** | `flat_hash({ver, project, shot_set, inc, exc, req})` = `SHA256(canonical_json(...))` | — | — |
| 文件内容 | `file_sha256`（`asset_registry.py` L66–87 同语义：全文件流式，**不用前 1MiB、不用路径+大小**） | — | — |

### 4.7 **`context_manifest_hash`** —— 交给 P2-01 的单一哈希

> `[P2-01]` L47：`context_manifest_hash` 是 ShotPackage 的**包级必填**字段（`^[0-9a-f]{64}$`）。
> `[P2-01]` L155：它与 `shot_set_hash` **独立演进** —— 上下文变了但镜头没变时，
> `shot_set_hash` 不变而 `context_manifest_hash` 变。

```
context_manifest_hash(manifest):
  payload = {
    "manifest_version":      manifest["manifest_version"],
    "project_id":            manifest["project_id"],
    "shot_set_hash":         manifest["shot_set_hash"],
    "included_hash":         manifest["included_hash"],
    "excluded_hash":         manifest["excluded_hash"],
    "provider_request_hash": manifest["provider_request_hash"],
  }
  return flat_hash(payload)      ← **平铺**：SHA256(canonical_json(payload))
```

> ⚠️ **必须用 `flat_hash`（平铺），不能用 `canonical_hash`（递归逐层）** ——
> 这是 P2-03 与 P2-01 对齐时**实测发现的真实差异**（详见 §7.5.2）：
> `[P2-01]` 的 `sha256_of()` 是平铺实现，若本文用递归版，
> ShotPackage 侧复算**验不通**。**`flat_hash` 与 `[P2-01]` 的 `sha256_of` 逐字同义。**

**设计取舍**（详见 §7.3 的完整论证）：

| 包含 | 不含 | 理由 |
| --- | --- | --- |
| `included_hash` ✅ | | 上下文「带了什么」变了 → 必须变 |
| `excluded_hash` ✅ | | 上下文「没带什么」变了（如换了一份旧版本草稿）→ 也必须变；**这是与 `included_hash` 的关键区别** |
| `provider_request_hash` ✅ | | 实际请求体变了 → 必须变（`[R]` L470「实际提交 payload 必须与被批准对象可对照」） |
| `project_id` ✅ | | 跨项目的上下文不可互相冒用 |
| `shot_set_hash` ✅ | | 绑定到具体镜头集合（交接侧口径） |
| | `cache_key` ❌ | 它是前三个哈希的**派生**函数，算进去只是重复信息 |
| | `knowledge_versions` ❌ | 已由 `included` 的 `knowledge` 条目承载，进哈希会**产生第二份真相** |

> ⚠️ **它与 `cache_key` 不是一回事**：
> `cache_key` 用于**缓存命中**（三个哈希 + 版本）；
> `context_manifest_hash` 用于**交接对照**（覆盖 included + excluded）。
> 两者不可互相替代 —— 缓存命中不代表上下文等价，交接对照不代表缓存可用。

### 4.8 **两套哈希原语的职责分家**（重要）

| 原语 | 算法 | 用于 | 对端同源要求 |
| --- | --- | --- | --- |
| `canonical_hash` | **递归逐层**：叶子先各自 SHA256，再拼进 JSON 二次哈希 | `entry_hash` / `included_hash` / `excluded_hash` / `provider_request_hash` | **平台侧** `platform/core/schema_loader.py#canonical_hash`（`[实物]` L103–120）—— D2「同一份事实在两边是同一份」 |
| `flat_hash` | **一次性平铺**：`SHA256(canonical_json(obj))` | `context_manifest_hash` | **交接契约侧** `[P2-01]` `validate_contract.py#sha256_of`（L65–68）—— 否则 ShotPackage 验不通 |

> ⚠️ **两者即使对纯标量 dict 也给出不同结果**（实测见 §7.5.2）。
> **不要混用**：内部哈希一律 `canonical_hash`，跨契约字段一律 `flat_hash`。

---

## 5. fail-closed 校验规则（C1–C10）

> **硬约束 1**：清单缺项、版本不可解析、哈希不匹配 → **一律拒绝**，不得「尽力而为」。

| # | 检查 | 拒绝条件 | 依据 |
| --- | --- | --- | --- |
| **C1** | 六类条目类型齐备 | 任一 `entry_type` 在 `included` 中缺席 | 验收标准① |
| **C2** | included 必填字段 | 任一必填字段为空 | — |
| **C3** | excluded 必填字段 | 任一必填字段为空 | — |
| **C4** | `exclusion_reason` 受控 | 不在 §3.4 词表 | — |
| **C5** | 两侧 `entry_id` 无交集 | 同一 id 既含又排除 | — |
| **C6** | 两侧内部无重复 | 同侧 id 重复 | — |
| **C7** | 四个哈希与重算一致 | `included_hash` / `excluded_hash` / `provider_request_hash` / `cache_key` 任一不符 | 「哈希不匹配 → 拒绝」 |
| **C8** | included 条目 `content_hash` 与重算一致 | 任一条不符 | 「哈希不匹配 → 拒绝」 |
| **C9** | **版本可解析** | `version` 为空或占位符（`—`/`待填`/`待定`/`TBD`） | 「版本不可解析 → 拒绝」 |
| **C10** | canary 不在 included | 任一 canary 哨兵出现在 `included` | `[R]` L717 |
| **C11** | **`context_manifest_hash` 与重算一致** | 与 §4.7 算法重算不符 | `[P2-01]` L47（ShotPackage 必填字段，交接对照锚点） |

**C9 的现实来源** `[实物]`：`[SKILL]` 台账 L57 规定模板阶段 `version=—`、L59 规定
`source_category`/`license`=`待定`，L154 规定「`version=—`；`body_ref`/`evidence`/
`similarity_review`/`test`=`待填`」。**若不把占位符当作拒绝条件，模板期的条目会
被静默当成正式版本进入清单** —— 这正是 C9 要拦的。

---

## 6. canary 机制（`[R]` L717 的落点）

### 6.1 机制定义

> **canary 哨兵** = 一条**被排除**的条目，它携带 `marker`（可搜文本）
> 与/或 `content_hash`（内容哈希指纹），用于在**实际 payload** 中检出泄漏。

**扫描对象**：**实际 provider 请求** 与 **Agent 工具响应** —— 即
`[R]` L717 点名的两个对象，**不是** included 哈希列表。

**扫描算法**（`scan_canary`）：

```
1. 把 payload 规范化成 JSON 文本（canonical_json）
2. 对每个 canary：
     a. 搜 marker      （文本层）
     b. 搜 content_hash（哈希层）
3. 任一命中 → 报告 {entry_id, entry_type, exclusion_reason, matched_by}
```

**为什么 marker 和 content_hash 都要搜**：

| 只搜 | 漏掉 |
| --- | --- |
| 只搜 `marker` | 泄漏进来的是**旧资产的内容哈希**（用于 `reference_bindings`）而哨兵文本已被换掉 |
| 只搜 `content_hash` | 泄漏进来的是**旧草稿的文本**而其哈希未被带入 |

### 6.2 三类 canary 目标（`[R]` L717 点名的三类）

| canary 目标 | `exclusion_reason` | 典型泄漏形态 |
| --- | --- | --- |
| **未锁草稿** | `draft_unlocked` | prompt 里混进了未经 N3 批准的补充描述 |
| **旧版本** | `stale_revision` | `reference_bindings` 里挂着 rev2 的资产哈希 |
| **其他项目** | `other_project` | 引用了另一个 Toonflow 项目的资产 |

### 6.3 演示脚本

```bash
python docs/contract/_verify/context_manifest.py canary
```

---

﻿## 7. 与 P2-01（SHOT-PACKAGE.md）的对齐

> **依赖状态**：**P2-01 已落地**（`docs/contract/SHOT-PACKAGE.md`，366 行；
> 配套 `docs/contract/SHOT-UNIT-MAP.md`、`docs/contract/schemas/shot-package.schema.json`）。
> 本节记录**对齐结果**；§7.10 保留对齐前的待对齐清单以供追溯。

### 7.1 P2-01 侧的四个关键事实

| # | 事实 | 出处 |
| ---: | --- | --- |
| 1 | `context_manifest_hash` 是 **ShotPackage 包级必填字段**，类型 `^[0-9a-f]{64}$` | `[P2-01]` L47 |
| 2 | 它与 `shot_set_hash` **分开且独立演进**：「上下文变了但镜头没变是常见情形（换了一段参考图），此时 `shot_set_hash` 不变而 `context_manifest_hash` 变」 | `[P2-01]` L155 |
| 3 | **`[R]` L707 的「技能版本」被显式委托给 ContextManifest 的定义方**（本文）：「**不要**在本文臆造字段；由 ContextManifest 的定义方（净室层）明确其是否已含技能版本」 | `[P2-01]` L210–215 |
| 4 | `references[].kind` 枚举 = `node` \| `edge` \| `skill` \| `asset`，且 `references` **不参与生产证据** | `[P2-01]` schema L291 / L287 |

### 7.2 对齐结论（**已收敛**）

| # | 待对齐项 | **对齐结论** | 依据 |
| ---: | --- | --- | --- |
| **A1** | **`context_manifest_hash` 的口径** | ✅ **定稿：它等于本文的 `context_manifest_hash`**（见 §4.7 新增字段）—— 一个**单一的、覆盖上下文全集**的哈希，**不是** `included_hash` / `provider_request_hash` / `cache_key` 中的任何一个<br>理由：① `[P2-01]` L47 要求它是**一个** 64 位哈希；② `[P2-01]` L155 要求它**随上下文变化而变**，故必须**覆盖 excluded**（否则「换了一份旧版本草稿」这类上下文变化不会被它感知） | `[P2-01]` L47 / L155 |
| **A2** | `shot_set_hash` 的取值来源 | ✅ **收敛**：由 **P2-01 侧**计算（ShotPackage 的 `shots` 规范化哈希）；**本文不引入该字段的计算**，只接受 `shot_set_hash` 作为**外部传入标识**用于分区与审计 | `[P2-01]` L46 / L710 |
| **A3** | `shot_id` / `ordinal` 是否进清单条目 | ✅ **收敛：不进**。ContextManifest 按**上下文对象**组织，不按镜头组织；镜头身份由 ShotPackage 持有。<br>两者用 `shot_set_hash` + `project_id` **关联**，不互相复制（**不双写** D2） | `[P2-01]` L52–54 |
| **A4** | `target_pipeline_version` | ✅ **收敛：归交接，不进本文的请求哈希**。它是「交接目标管线版本」，不是「provider 请求内容」 | `[P2-01]` L50 / `[R]` L710 |
| **A5** | `source_project` ↔ `project_id` | ✅ **收敛：本文的 `project_id` 保留**（本文的清单是**上下文**级，不是**交接**级）；对齐时在本文的 `source_ref` 侧使用 `[P2-01]` 的 `toonflow_project_id` / `film_project_id` 双 id<br>**注**：`[R]` L686 明确「两系统模型不能直接互认」，故**两个 id 都要留**，不能压成一个 | `[P2-01]` L49–50 / `[R]` L686 |
| **A6** | `reference_bindings` 的结构 | ✅ **收敛：本文不做子结构校验**。ShotPackage 的 `asset_bindings[].slot`/`asset_id`/`asset_sha256`（`[P2-01]` L71–73）与 Django 的 `reference_bindings[]` 是**证据域**的结构；本文的 `provider_request.reference_bindings` 只作为**整体参与哈希**。<br>理由：结构一旦在校验器里硬编码，就与 P2-01 / 证据域产生**第二份真相** —— 违反 D2「不双写」 | `[P2-01]` L71–73 |

### 7.3 对齐后新增的字段：`context_manifest_hash`

> **这是本次对齐的唯一新增算法口径**，其余全部沿用 §4。

```
context_manifest_hash(manifest):
  1. payload = {
       "manifest_version":         manifest["manifest_version"],
       "project_id":               manifest["project_id"],
       "shot_set_hash":            manifest["shot_set_hash"],
       "included_hash":            manifest["included_hash"],
       "excluded_hash":            manifest["excluded_hash"],
       "provider_request_hash":    manifest["provider_request_hash"],
     }
  2. 返回 flat_hash(payload)     ← **平铺**，与 [P2-01] 的 sha256_of 同口径（§4.8）
```

> ⚠️ **注意**：算法**不是** `canonical_hash`（递归逐层）——
> 与 P2-01 的实测差异见 §7.5.2；`flat_hash` 与 `[P2-01]` 的 `sha256_of` **逐字同义**。

| 为什么必须**包含** `excluded_hash` | 理由 |
| --- | --- |
| 排除集合变了 = 上下文变了 | `[P2-01]` L155：「上下文变了但镜头没变是常见情形……此时 `shot_set_hash` 不变而 `context_manifest_hash` 变」 |
| 只含 `included_hash` 会漏 | 「换了一份旧版本草稿」—— included 没变，excluded 变了（多了一条 `stale_revision`）→ 上下文**确实**变了，但 `included_hash` 纹丝不动 |

| 为什么**不含** `cache_key` | 理由 |
| --- | --- |
| `cache_key` 是**派生**值 | 它 = SHA256(`cm1:{included}:{req}:{ver}`)，是三个哈希的函数；把它再算进 `context_manifest_hash` 只是重复信息 |
| 避免**双重哈希** | 双重哈希不增加任何隔离强度，只增加理解成本 |

| 为什么**不含** `knowledge_versions` | 理由 |
| --- | --- |
| 它已由 `included` 的 `knowledge` 类条目承载 | 每条 knowledge 条目自带 `version`；`knowledge_versions` 只是**便捷视图**，不进哈希（否则会与 included 重复，且产生第二份真相） |

### 7.4 缺口 2 的闭合：技能 / 色卡 / 知识版本的表达方式

> `[P2-01]` L210–215：「**不要**在本文臆造字段；由 ContextManifest 的定义方（净室层）
> 明确其是否已含技能版本，再决定是否在 ShotPackage 内冗余携带。」
>
> **本文的答复：ContextManifest 已含技能版本、色卡版本与知识版本。**

#### 7.4.1 三类版本在 included/excluded 中的表达

| 载体 | `entry_type` | `entry_id` 形态 | `version` 口径 | `source_ref` | 台账依据 |
| --- | --- | --- | --- | --- | --- |
| **71 项技能** | `skill` | `skill:<编号>@<版本>`，如 `skill:07-F@2.1.0` | 语义化 `x.y.z` | `packages/skills/<编号>` | `[SKILL]` L59 `skill_id` / L57 `version` |
| **色卡** | `skill` | `skill:<色卡编号>@<版本>` | 语义化 `x.y.z` | `packages/skills/<色卡编号>` | `[SKILL]` §4 色卡台账（清单待 P5-02 补齐） |
| **知识（方法书/知识库）** | `knowledge` | `knowledge:<名称>@<版本>` | `YYYY-MM` 或语义化 | 输出目录路径 | `[SKILL]` L57；本文 §3.1 |

> **色卡为什么归 `skill` 而不是新开一类**：
> 色卡在 `[M]` 的自述里就是「按资产挂载电影大师色调与构图参考」的**导演风格增强**，
> 与 71 项技能同属「**创作方法/风格**」这一族；`[SKILL]` 台账 §4「色卡来源台账」
> 与 §3「技能表」是**并列的两张表，但同属一个台账文件、同一个 `source_category`
> 四档词表、同一个 `version` 口径** `[实物]`。
> ⚠️ **若后续 P5-02 的色卡清单给出独立的 `colorcard_id` 命名空间**，
> 则应新开 `entry_type = "colorcard"` —— **该项列为 §9 的 N9（新增·待裁决）**，
> 理由是「色卡是权利资产（LIRA 导演色卡，200 位导演肖像），权利台账口径与技能正文不同」
> `[BOM]`。**当前先按 `skill` 承载，不阻塞。**

#### 7.4.2 与 P2-01 `references[]` 的对应

`[P2-01]` schema 的 `references[].kind` 枚举 = `node` | `edge` | `skill` | `asset`，
且 `references` **不参与生产证据** `[P2-01]` schema L287/L291。

| P2-01 `references[]` | ContextManifest | 关系 |
| --- | --- | --- |
| `kind == "skill"` | `included[].entry_type == "skill"` 的条目 | **同一技能的两种视角**：ShotPackage 侧是「创作现场回指」，清单侧是「版本钉住」。**不互相复制内容** |
| `kind == "asset"` | `included[].entry_type == "asset"` | 同上（创作回指 vs 版本钉住） |
| `kind == "node"` | `included[].entry_type == "canvas"`（画布 revision）+ `provider_request.prompt_ir` 侧的 `node_ref` | 画布节点由画布版本钉住；节点级细节属 ShotPackage |
| `kind == "edge"` | `included[].entry_type == "canvas"` | 同上；边不单独成条 |

**为什么两侧并存不违反 D2「不双写」**：

| 事实 | 存在哪一侧 | 理由 |
| --- | --- | --- |
| 技能的**版本号** | **清单侧**（`included[].version`） | 清单是「上下文锁定」的载体 |
| 技能的**创作现场引用** | ShotPackage 侧（`references[]`） | `[P2-01]` L287 明确它「仅用于回指创作现场，**不参与生产证据**」 |
| 两者**不重复存同一份内容** | — | 一侧存**引用 + 哈希**，另一侧存**引用**；无内容副本 |

#### 7.4.3 结论

| # | 结论 |
| ---: | --- |
| 1 | ✅ **技能版本已含**（`skill` 类条目的 `version`，必填且 C9 强制可解析） |
| 2 | ✅ **色卡版本已含**（同走 `skill` 类；命名空间若细化走 N9 裁决） |
| 3 | ✅ **知识版本已含**（`knowledge` 类条目的 `version`） |
| 4 | ✅ **ShotPackage 无需冗余携带 skill 版本** —— `context_manifest_hash` 已把它们钉住 |
| 5 | ✅ **模板期条目进不来** —— `[SKILL]` 模板期 `version=—`（L154）→ **被 C9 拒绝**，不会带着占位符混进清单 |

### 7.5 缺口 1 的闭合：`context_manifest_hash` **逐字对齐对照表**

> **Lead 要求**：「ShotPackage 的 `context_manifest_hash` 字段必须与你的清单哈希口径
> **严格一致**（同层同算法），否则 `context_manifest_hash` 会变成一个验不通的占位符。」
>
> **本文是该字段的产出方**（`[P2-01]` L214–215 明示「由 ContextManifest 的定义方
> （净室层）明确」），因此**不一致时改本文**。

#### 7.5.1 逐字对照

| 项 | `[P2-01]` ShotPackage 侧定义 | 本 ContextManifest 侧定义 | **一致性** |
| --- | --- | --- | --- |
| **字段名** | `context_manifest_hash` | `context_manifest_hash` | ✅ **逐字相同** |
| **类型** | `^[0-9a-f]{64}$` | 64 位十六进制 SHA256 | ✅ **同格式** |
| **必填性** | 包级**必填** ✅ `[P2-01]` L47 | 清单侧**必算**（`build_manifest` 无条件写入） | ✅ **同必填** |
| **语义** | 「ContextManifest（创作上下文锁定清单）的哈希」`[P2-01]` L47/L155 | 「本次上下文全集（included + excluded + 请求体 + 项目/镜头绑定）的单一哈希」 | ✅ **同层**（都指**上下文清单本身**，不是其中某个子集） |
| **独立性** | 「与 `shot_set_hash` 分开，因为二者会**独立演进**」`[P2-01]` L155 | 本哈希**不含** `shot_set_hash` 的算法，只把它作为**绑定值**纳入 payload | ✅ **同语义**：上下文变→本哈希变；镜头变→`shot_set_hash` 变 |
| **演进触发** | 「上下文变了但镜头没变……`shot_set_hash` 不变而 `context_manifest_hash` 变」`[P2-01]` L155 | excluded 集合变（如换了一份旧版本草稿）→ 本哈希变（**因含 `excluded_hash`**） | ✅ **可感知** |
| **序列化口径** | `[P2-01]` L151 声明「具体序列化函数……属实现细节，但**同一实现内必须稳定**」 | 本文 §4.1：**复用** `platform/core/schema_loader.py#canonical_hash`（键排序 / 紧凑分隔符 / 非 ASCII 原样 / 自指顶层排除） | ✅ **同口径**（本文已把「实现细节」固定为既有平台口径） |
| **参考实现** | `[P2-01]` `_verify/validate_contract.py` 的 `stable_json()` + `sha256_of()` | 本文 `_verify/context_manifest.py` 的 `canonical_hash()` + `context_manifest_hash()` | ⚠️ **见 7.5.2** |

#### 7.5.2 ⚠️ 对齐中发现的**真实算法差异**（已修正）

**首次实测结论：两法不一致** —— 这正是 Lead 所说「变成一个验不通的占位符」的具体形态。

| 项 | `[P2-01]` 侧 | 本文侧（初版） | 实测 |
| --- | --- | --- | --- |
| **实现** | `stable_json()` + `sha256_of()` `[P2-01]` L60–68 | `canonical_hash()`（递归逐层） `[实物]` `schema_loader.py` L103–120 | ❌ **输出不同** |
| **语义** | `SHA256(json(v))` —— **一次性平铺** | `SHA256(json({k: SHA256(v)}))` —— **叶子先各自哈希再二次哈希** | ❌ |

> ⚠️ **关键事实**：`canonical_hash` 与 `sha256_of` 的差异**与「是否含嵌套结构」无关** ——
> 即使 payload 是**纯标量 dict**，两者也不同
> （前者对 6 个叶子各取一次 SHA256 再拼进 JSON 二次哈希；后者直接对 JSON 取一次 SHA256）。
> 我在首稿曾误判「全标量即等价」，**实测推翻**。

**修正（改本文，不改 P2-01）**：

| # | 处置 |
| ---: | --- |
| 1 | 新增 `flat_hash(obj) = SHA256(canonical_json(obj))` —— **平铺**，与 `[P2-01]` 的 `sha256_of` **逐字同义** |
| 2 | `context_manifest_hash` 改用 `flat_hash` |
| 3 | **职责分家**：<br>· **跨契约交接字段**（`context_manifest_hash`）→ `flat_hash`（与 P2-01 同源）<br>· **清单内部哈希**（`entry_hash` / `included_hash` / `excluded_hash` / `provider_request_hash`）→ `canonical_hash`（与**平台侧** `schema_loader.py` 同源） |
| 4 | **为什么分家不冲突**：两处同源要求面向的是**不同的对端** —— 内部哈希要对齐**平台侧**（D2「同一份事实在两边是同一份」）；交接字段要对齐**交接契约侧**（否则验不通）。若把交接字段也改成递归版，就与 P2-01 脱节；若把内部哈希改成平铺版，就与平台侧脱节 |
| 5 | `P2-01` 侧**无需任何改动** ✅ |

#### 7.5.3 实测：两法在 `context_manifest_hash` 上输出**完全一致**

```powershell
$env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
$py="platform\.venv\Scripts\python.exe"
& $py docs\contract\_verify\context_manifest.py align-check --manifest docs\contract\_verify\samples\manifest.json
```

输出（实测，修正后）：

```
  payload 顶层字段数 = 6（全部为标量 string）
  本文 flat_hash(...)                = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
  P2-01 stable_json+sha256_of(...)   = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
  两法一致 = True
```

> ✅ **结论**：修正后两侧**输出逐字符相同** —— `context_manifest_hash` **不是**占位符，
> ShotPackage 侧用 `sha256_of` 即可验通。
>
> ⚠️ 修正前的对照值（保留供追溯）：递归版 `canonical_hash` 会给出
> `b98d3ae5…` ≠ 平铺版 `dc63f9f3…`。**差异真实存在，不是理论问题。**

#### 7.5.4 对齐结论

| # | 结论 |
| ---: | --- |
| 1 | ✅ **字段名、类型、必填性、语义、演进触发、序列化口径全部一致** |
| 2 | ✅ **实测两法输出相同**（payload 全标量，两种规范化实现等价） |
| 3 | ✅ 本文采用 `canonical_hash`（与平台侧同源），**不改 P2-01**（P2-01 侧无需任何改动） |
| 4 | ✅ **交叉校验已落地**：O1 第④层比对 `ShotPackage.context_manifest_hash` vs 清单实算值，不一致即拒（stage=`cross`）—— 见 §7.6 |

### 7.6 缺口 3 的闭合：**O1 消费路径**（schema + 语义层 + 清单 + 交叉 + canary）

> `[R]` L573：`O0 → O1["O1 ShotPackage 与上下文校验"] → O2 → O3`。
> **O1 = 「ShotPackage 与上下文校验」** —— 它同时校验**交接包**与**上下文清单**。

#### 7.6.1 五层执行顺序（**不可颠倒，缺一即拒**）

| 层 | 名称 | 执行内容 | 失败即 | 依据 |
| ---: | --- | --- | --- | --- |
| ① | **schema 层** | `shot-package.schema.json`（draft-07）结构与类型校验 | 拒（stage=`schema`） | `[P2-01]` L112 |
| ② | **语义层** | **复用 P2-01 的 `semantic_failures()`** —— 跨字段/跨元素不变量 | 拒（stage=`semantic`） | `[P2-01]` L71–106 / L210–215 |
| ③ | **清单层** | 本文的 C1–C11（§5） | 拒（stage=`manifest`） | 本文 §5 |
| ④ | **交叉层** | `ShotPackage.context_manifest_hash` == 清单实算值 | 拒（stage=`cross`） | `[P2-01]` L47 + 本文 §7.3 |
| ⑤ | **canary 层** | 实际 provider 请求 / 工具响应无 canary 泄漏 | 拒（stage=`canary`） | `[R]` L717 |

> **每层只在上层通过后才执行** —— 既省算力，也避免用下游噪声掩盖根因
> （返回的 `stage` 字段直接指出**最早失败的那一层**）。

#### 7.6.2 ⚠️ 语义层**不可省略**（这是 P2-01 发现的关键洞）

> `[P2-01]` L111–112：
> 「**draft-07 的局限与应对**：JSON Schema draft-07 **无法**表达
> 『数组中所有元素的 `passed` 都为 `true`』。这不是可以忽略的 ——
> **忽略就等于给 fail-closed 开一个洞**。应对：schema 保证结构与类型，
> **跨字段/跨元素语义由校验器的语义层承担**。**两层都通过才算通过。**」
>
> `[P2-01]` L303：
> 「**顺带暴露的一个契约设计问题**：`validator.passed=false` 在 draft-07 里
> **无法**用 schema 表达拒绝。若只做 schema 校验，这会是一个**静默放行的 fail-closed 洞**。」

**本文的处置**：

| # | 处置 | 实现 |
| ---: | --- | --- |
| 1 | **复用** P2-01 的 `semantic_failures()`，**不重写** | `_load_p2_01_semantic_layer()` 动态加载 `validate_contract.py` 的该函数 |
| 2 | **加载失败即 fail-closed** | 语义层不可用 → **拒绝**（stage=`semantic`），**绝不降级为「跳过」** |
| 3 | 语义层**定为契约组成部分** | O1 的五层顺序里，它是**第②层**，不可跳过、不可配置关闭 |

> **为什么必须复用而不是重写**：
> 语义层是**契约语义**的一部分（P2-01 的定性）。重写一份就产生**第二份真相**
> —— 违反 D2「不双写」；且 P2-01 增删不变量时，O1 若自己一份就会**漏掉新不变量**。

#### 7.6.3 O1 的 fail-closed 语义

| 场景 | O1 行为 |
| --- | --- |
| schema 失败 | **拒**，stage=`schema` |
| `validator.passed=false`（schema 放行、语义层拦截） | **拒**，stage=`semantic` |
| 包级/镜头级 `source_mode` 不一致 | **拒**，stage=`semantic` |
| `shot_id` 重复 | **拒**，stage=`semantic` |
| 清单缺项 / 版本不可解析 / 哈希不匹配 | **拒**，stage=`manifest` |
| `context_manifest_hash` 与清单实算值不一致 | **拒**，stage=`cross` |
| 实际 payload 含 canary | **拒**，stage=`canary` |
| 全部通过 | **放行**（stage=`passed`） |

#### 7.6.4 实测证据（`_verify/context_manifest.py o1-demo`）

```
演示④  O1 消费路径：ShotPackage 与上下文校验（五层，缺一即拒）
  [PASS] 场景1 五层全过 → ok=True（stage=passed）
  [PASS] 场景2 validator.passed=false → 被拒（stage=semantic）
        validators[0](shotpackage.shape.v1).passed != true：校验未通过的包不得进入交接
  [PASS] 场景3 context_manifest_hash 不一致 → 被拒（stage=cross）
        context_manifest_hash 不一致：ShotPackage=0000…0000，清单实算=b9…
  [PASS] 场景4 payload 含 canary → 被拒（stage=canary）

  结论：✅ O1 五层链路正确
```

> **场景 2 是关键证据**：它证明语义层**确实被执行**，
> 而非「只接了 schema」（`validator.passed=false` 在 draft-07 里是**合法**的，
> 只有语义层能拒它）。

#### 7.6.5 命令行用法

```powershell
# O1 联合校验（ShotPackage + ContextManifest [+ 实际 payload]）
$env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
$py="platform\.venv\Scripts\python.exe"
& $py docs\contract\_verify\context_manifest.py o1 `
    --manifest docs\contract\_verify\samples\manifest.json `
    --shot-package docs\contract\_verify\samples\shot-package.valid.json `
    --payload docs\contract\_verify\samples\payload_leaky.json
# 退出码：0 = O1 通过；1 = 被拒（stdout 逐层列出）
```

### 7.8 对齐时**未改动**本文的部分（守口径）

| # | 项 | 状态 |
| ---: | --- | --- |
| 1 | 六类 `entry_type` 词表 | **未改** |
| 2 | `included` / `excluded` 条目字段 | **未改**（`context_manifest_hash` 是**清单级**字段，不是条目字段） |
| 3 | `exclusion_reason` 六档词表 | **未改** |
| 4 | `canonical_hash` / `file_sha256` 规范化口径 | **未改**（§4.1 复用既有） |
| 5 | `included_hash` / `excluded_hash` / `provider_request_hash` / `cache_key` 四个算法 | **未改** |
| 6 | fail-closed C1–C10 | **未改**（新增 `context_manifest_hash` 的 C11 重算校验） |
| 7 | canary 机制与扫描算法 | **未改** |

### 7.9 对齐的残留动作

| # | 动作 | 归属 | 状态 |
| ---: | --- | --- | --- |
| 1 | 在实现侧补 `context_manifest_hash` 的计算与校验（**C11**） | 集成 owner | 本规格已给出算法（§7.3），实现侧落地 |
| 2 | P2-01 的 `validate_contract.py` 增加「`context_manifest_hash` 与 ContextManifest 实算值一致」的交叉校验 | Handoff owner | 需 Handoff owner 决定是否纳入 |
| 3 | 重跑 §8 的全部演示 | 双方 | 对齐**未改动**既有算法 → 演示结果不变（§8.3 证据已给出） |

### 7.10 对齐前的待对齐清单（**已收敛，保留供追溯**）

| # | 待对齐项 | 对齐前的临时处理 | 收敛结果 |
| ---: | --- | --- | --- |
| A1 | `context_manifest_hash` 口径 | 标「待对齐」，不自行假设 | §7.2 A1 + §7.3 |
| A2 | `shot_set_hash` 取值来源 | 只当外部标识，不自算 | §7.2 A2 |
| A3 | `shot_id`/`ordinal` 是否进清单 | 不进 | §7.2 A3 |
| A4 | `target_pipeline_version` 归属 | 不进请求哈希 | §7.2 A4 |
| A5 | `source_project` ↔ `project_id` | 用 `project_id` | §7.2 A5 |
| A6 | `reference_bindings` 结构 | 只做整体哈希，不校验子结构 | §7.2 A6 |

---

## 8. 验收结论与实测证据

### 8.1 验收标准逐条结论

| 验收条目 | 结论 | 实测证据 |
| --- | --- | --- |
| **① 清单覆盖 文档/资产/画布版本/技能/知识/工具返回** | ✅ **通过** | 样例 `manifest.json` 的 `included` 恰好 6 条，`entry_type` 分别为 `document` / `asset` / `canvas` / `skill` / `knowledge` / `tool_result`；删掉任一类 → verify 报 **C1 六类条目类型未覆盖，缺：skill** 并退出 1 |
| **② 可从清单重放同一请求** | ✅ **通过** | 同一 `plan.json` 重建两次 → manifest **SHA256 完全相同**（`2456AC82381496ACB0DD9FE742CBCC3DE8B90152289A0C6A0007394100D33C1D`）；四个内部哈希 + `context_manifest_hash` 稳定；篡改 `seed` 一个字节 → verify 报 **C7 provider_request_hash 与重算不一致** 并退出 1 |
| **canary 能检出泄漏**（硬约束 2） | ✅ **通过** | 场景1 干净 → 检出 0；场景2 未锁草稿 → 检出 1（`draft_unlocked`，`matched_by=marker`）；场景3 旧版本（**仅哈希指纹**）→ 检出 1（`stale_revision`，`matched_by=\|content_hash`）；场景4 其他项目 → 检出 1（`other_project`）；**场景5 反证**：`included_hash` 未变而 payload 已泄漏 → canary 仍检出，证明「只查 included 哈希列表」不足 |
| **缺口 1：与 P2-01 逐字对齐** | ✅ **通过** | `align-check` 实测：本文 `flat_hash` 与 P2-01 `sha256_of` **输出逐字符相同**（`dc63f9f3…`）；对照表见 §7.5.1；**P2-01 侧零改动** |
| **缺口 2：技能版本闭合** | ✅ **通过** | 技能/色卡走 `skill` 类、知识走 `knowledge` 类，版本均**必填且 C9 强制可解析**；与 P2-01 `references[]` 的对应见 §7.4.2 |
| **缺口 3：O1 语义层接入** | ✅ **通过** | `o1-demo` 场景2 证明 `validator.passed=false` **被语义层拦截**（stage=`semantic`）—— 该场景在 draft-07 里是**合法的**，只有语义层能拒它 |

### 8.2 六类条目实例清单（验收标准① 逐类）

> 来源：`docs/contract/_verify/samples/manifest.json`（由 `plan.json` build 产出，**实际运行结果**）。

| # | `entry_type` | `entry_id` | `version` | `source_ref` | `role` |
| ---: | --- | --- | --- | --- | --- |
| 1 | `document` | `doc:shot-brief@1.0.0` | `1.0.0` | `docs/contract/_verify/samples/brief.md` | `shot_brief` |
| 2 | `asset` | `asset:character-a@sha` | `sha256:7f3a` | `output/assets/character_a.png` | `reference` |
| 3 | `canvas` | `canvas:proj-p1@rev3` | `rev3` | `toonflow://project/proj-p1/canvas` | `composition` |
| 4 | `skill` | `skill:07-F@2.1.0` | `2.1.0` | `packages/skills/07-F` | `lighting` |
| 5 | `knowledge` | `knowledge:script-method@2026-11` | `2026-11` | `output/knowledge/script_method` | `methodology` |
| 6 | `tool_result` | `tool:frame-analysis@1.0.0` | `1.0.0` | `tool://frame_analysis/run-7` | `analysis` |

**excluded 四条实例**（成对可审计，§3.5）：

| # | `entry_id` | `entry_type` | `exclusion_reason` | canary? |
| ---: | --- | --- | --- | --- |
| 1 | `doc:shot-brief-draft@0.9.0` | `document` | `draft_unlocked` | ✅ marker=`CANARY-DRAFT-9c1e` |
| 2 | `canvas:proj-p1@rev2` | `canvas` | `stale_revision` | ✅ marker=`CANARY-STALE-4b77` |
| 3 | `asset:character-b@sha` | `asset` | `other_project` | ✅ marker=`CANARY-OTHER-2a55` |
| 4 | `knowledge:stylebook-legacy@0.3` | `knowledge` | `out_of_scope` | ➖ 非 canary 类型 |

### 8.3 实测命令与输出

```powershell
# 用平台 venv
$env:PYTHONIOENCODING="utf-8"
$env:PYTHONUTF8="1"
$py = "platform\.venv\Scripts\python.exe"

# 演示① 重放一致性
& $py docs\contract\_verify\context_manifest.py replay
#   [PASS] included_hash / excluded_hash / provider_request_hash / cache_key
#   [PASS] 反证：改 skill 版本后 included_hash/cache_key 均变化
#   结论：✅ 重放一致，版本敏感

# 演示② canary 检出
& $py docs\contract\_verify\context_manifest.py canary
#   [PASS] 场景1 干净请求 → 检出 0 条（期望 0）
#   [PASS] 场景2 未锁草稿泄漏 → 检出 1 条（期望 1，draft_unlocked）
#         entry_id=doc:shot-brief-draft@0.9.0 reason=draft_unlocked matched_by=marker
#   [PASS] 场景3 旧版本（仅哈希指纹）泄漏 → 检出 1 条（期望至少 1）
#         entry_id=canvas:proj-p1@rev2 reason=stale_revision matched_by=|content_hash
#   [PASS] 场景4 其他项目泄漏 → 检出 1 条（期望 1，other_project）
#   [INFO] 场景5 反证：included_hash 未变 = True；仅靠 included 哈希列表**无法**发现泄漏 = True
#   结论：✅ canary 能检出三类泄漏

# 演示③ fail-closed
& $py docs\contract\_verify\context_manifest.py failclosed
#   [PASS] 缺 skill 类型 → 拒绝（C1 六类条目类型未覆盖，缺：skill）
#   [PASS] 版本=待填 → 拒绝（C9 …）
#   [PASS] content_hash 被篡改 → 拒绝（C8 …）
#   [PASS] 同一 entry_id 既含又排除 → 拒绝（C5 …）
#   [PASS] canary 哨兵进了 included → 拒绝（C10 …）
#   结论：✅ 五类违规全部 fail-closed

# 全量演示（四个演示串跑）
& $py docs\contract\_verify\context_manifest.py demo
#   总结果：✅ 全部通过    EXIT=0

# 演示④ O1 消费路径（五层）
& $py docs\contract\_verify\context_manifest.py o1-demo
#   [PASS] 场景1 五层全过 → ok=True（stage=passed）
#   [PASS] 场景2 validator.passed=false → 被拒（stage=semantic）
#         validators[0](shotpackage.shape.v1).passed != true：校验未通过的包不得进入交接
#   [PASS] 场景3 context_manifest_hash 不一致 → 被拒（stage=cross）
#   [PASS] 场景4 payload 含 canary → 被拒（stage=canary）
#   结论：✅ O1 五层链路正确

# 对齐证据（本文 flat_hash vs P2-01 sha256_of）
& $py docs\contract\_verify\context_manifest.py align-check --manifest "$V\samples\manifest.json"
#   payload 顶层字段数 = 6（全部为标量 string）
#   本文 flat_hash(...)                = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
#   P2-01 stable_json+sha256_of(...)   = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
#   两法一致 = True

# build → verify → canary 端到端
$V = "docs\contract\_verify"
& $py "$V\context_manifest.py" build --plan "$V\samples\plan.json" --out "$V\samples\manifest.json"
#   included_hash         = 3eaaf839f9cf5635fb7e730c17b8b6a4937a382c6bbf9318e1f478e6d67e3c56
#   excluded_hash         = fb667f2a6748d95c1177651f4bd07a8c3070f0e0d36d2982a11717eb4dd10abe
#   provider_request_hash = 899b2736008581614eaf96c53e71eb189edd40cbbbf27ccb19d6ef80593284f8
#   context_manifest_hash = dc63f9f3ff8c68de973eb261bc92de75c074b424bb75925dd5bc87ddf3bda8f7
#   cache_key             = 3fbfd7a97587510a3632bc126767727ca584be7bba038a46ad58ab543a84ee28

& $py "$V\context_manifest.py" verify --manifest "$V\samples\manifest.json"
#   清单校验通过。  EXIT=0

& $py "$V\context_manifest.py" verify --manifest "$V\samples\manifest.json" --payload "$V\samples\payload_leaky.json"
#   canary 检出泄漏：
#     - doc:shot-brief-draft@0.9.0 (draft_unlocked) matched_by=marker
#   EXIT=1

# O1 联合校验（ShotPackage + ContextManifest + 实际 payload）
& $py "$V\context_manifest.py" o1 `
    --manifest "$V\samples\manifest.json" `
    --shot-package "$V\samples\shot-package.valid.json" `
    --payload "$V\samples\payload_leaky.json"
#   退出码 1（canary 层拦截），stdout 逐层列出
```

### 8.4 「重放同一请求」的具体含义

`[R]` L470：「实际提交 payload 必须与被批准对象可对照」。本规格的可对照性由**三段**保证：

| 对照 | 锚点 | 变更时 |
| --- | --- | --- |
| 上下文没变？ | `included_hash` | 变 → `cache_key` 变 → 缓存不命中 |
| 请求体没变？ | `provider_request_hash` | 变 → `cache_key` 变 → 缓存不命中 |
| 清单格式没变？ | `manifest_version` | 变 → `cache_key` 变 → 缓存不命中 |

**重放流程**（规格层面）：

```
1. 从 manifest 取 provider_request（原文，不重算）
2. 重算 provider_request_hash → 必须 == manifest.provider_request_hash   否则拒绝
3. 逐条 included 重算 entry_hash → 必须 == 各条 content_hash              否则拒绝
4. 重算 included_hash / excluded_hash / cache_key → 必须全等               否则拒绝
5. 扫描实际 payload → canary 必须零命中                                    否则拒绝
6. 以上全过 → 该请求可重放，且重放得到的是同一个请求
```

### 8.4 `_verify/` 目录清单

| 文件 | 作用 |
| --- | --- |
| `context_manifest.py` | 参考实现 + 三个演示（`replay` / `canary` / `failclosed`）+ `build` / `verify` 子命令 |
| `samples/plan.json` | 样例 plan（6 类 included + 4 条 excluded + provider_request） |
| `samples/brief.md` | 样例 document 条目的真实文件（让 `source_ref` 指向存在的文件） |
| `samples/manifest.json` | build 产出的样例 manifest（可直接 `verify`） |
| `samples/payload_leaky.json` | **故意含 canary 哨兵**的 payload —— `verify --payload` 应检出并退出 1 |

---

## 9. 「新增·待裁决」清单

> **硬约束 4**：无依据的标「新增·待裁决」。以下每一项**都没有** `[R]`/`[M]`/`[CA]`/`[REA]` 直接依据，
> 是本规格为闭合 fail-closed 链而提出的，**需裁决后才可进生产**。

| # | 新增项 | 为什么新增 | 缺少它会怎样 | 建议 |
| ---: | --- | --- | --- | --- |
| **N1** | `exclusion_reason` 的 **`out_of_scope`** 档 | `[R]` L717 只点名三类 canary 目标（draft/stale/other）；但 `[CA]` L384「按会话分离」必然产生「本阶段不需要」的排除项，若无处安放，excluded 列表会失真 | excluded 列表被 `policy_blocked` 之类混装，无法审计「阶段分工」 | **保留**，明确它**不是** canary 类型 |
| **N2** | `exclusion_reason` 的 **`unresolved_version`** 档 | 「版本不可解析 → 拒绝」是硬约束 1；但被拒的条目本身需要**留痕**（否则「为什么这条没进」无从回答） | 版本不可解析的条目只能消失，无法审计 | **保留** |
| **N3** | `exclusion_reason` 的 **`policy_blocked`** 档 | `[BOM]` 有 `allowed_use=do-not-distribute` 的资产；它们进不了 included，但**必须**在 excluded 留痕（否则等于「不存在」，权利台账与上下文台账脱节） | 权利受限的资产在上下文层「凭空消失」，与 `[BOM]` 脱节 | **保留**，并建议 `source_ref` 指向 `[BOM]` 的 `asset_id` |
| **N4** | `included[].license_ref` 字段 | `[R]` L708 要求「权利来源」进清单；但 `[R]` 未指定字段名 | 权利判定只能靠外部查 `[BOM]`，清单自身不可审计 | **保留**，值为 `[BOM]` 的 `asset_id`（**元数据级引用，不复制许可正文**） |
| **N5** | `excluded[].marker` 字段 | `[R]` L717 要求用 canary 检查，但**未规定 canary 的载体形态**；只靠 `content_hash` 检不出「文本被换掉」的泄漏 | canary 只能覆盖哈希层泄漏，文本层泄漏漏检 | **保留**（本规格已实测两类都能检出） |
| **N6** | `cache_key` 的 **`cm1:` 前缀** | 清单格式未来可能不兼容变更；无版本前缀则旧键可能撞新键 | 格式升级需手工清缓存 | **保留**，格式变更时改前缀 |
| **N7** | `provider_request_hash` 的**字段白名单机制** | `[R]` L470 列了字段但没说「白名单」这个机制；白名单能防「多传字段导致哈希漂移」 | 上游多塞一个无关字段 → 哈希变 → 缓存全失效 | **保留**（白名单常量已固定在实现里） |
| **N8** | `tool_result` 作为**独立 `entry_type`** | `[R]` L717 提到「Agent 工具响应也要纳入隔离验收」；但未说它属哪一类 | 工具返回要么混进 `document`（语义错），要么不记（漏检） | **保留** |
| **N9** | 色卡的 `entry_type` 归属（**暂借 `skill`**） | `[SKILL]` §4「色卡来源台账」与 §3「技能表」是**并列两张表**，但同属一个台账、同一个 `source_category` 四档词表、同一个 `version` 口径 `[实物]`。但**色卡是权利资产**（LIRA 导演色卡，200 位导演肖像），其 `[BOM]` 权利口径与技能正文不同 `[BOM]` | 色卡与技能混在一类 → 权利台账对不上；或新开一类 → 六类变七类，与验收标准①的「六类」不符 | **暂借 `skill` 承载**（不阻塞）；待 P5-02 色卡清单落地后，若给出独立 `colorcard_id` 命名空间，则**新开 `entry_type = "colorcard"`** 并同步更新 §3.1 词表与 C1 |
| **N10** | `flat_hash` / `canonical_hash` **双原语并存** | 实测发现二者**即使对纯标量 dict 也给出不同值**（§7.5.2）。若只保留一种，则另一侧（平台侧 / 交接侧）必然有一边验不通 | 交接字段与 P2-01 脱节（验不通），或内部哈希与平台侧脱节 | **保留双原语**，但**严格分家**：跨契约字段一律 `flat_hash`，内部哈希一律 `canonical_hash`（§4.8）；并保留 `align-check` 子命令做**持续回归** |

> **N1–N8 均不改变「不双写」**：全部是**引用 + 哈希 + 判定**，不复制内容、不复制许可正文。

---

## 10. 风险与未覆盖场景

### 10.1 风险

| # | 风险 | 等级 | 说明 | 缓解 |
| --- | --- | --- | --- | --- |
| **K1** | ~~P2-01 未落地 → A1/A2/A5 无法收敛~~ | ✅ **已关闭** | P2-01 已落地，六项待对齐**已全部收敛**（§7.2），`context_manifest_hash` 口径**逐字对齐并实测一致**（§7.5） | 已闭合 |
| **K2** | **canary 只覆盖「被排除项」** | 🟠 P2 | 若泄漏物**从未进入过 excluded**（例如另一个项目直接被 include），canary 无从检出 | 需在**构建期**保证「任何可能进请求的资产先登记进 excluded 或 included」；**构建期审计**属新增，见 N9（待裁决） |
| **K3** | **`provider_request` 的结构未约束** | 🟠 P2 | 本文只做整体哈希，不校验 `reference_bindings` 内部结构 | P2-01 落地后若结构稳定，增 C11 子结构校验（§7.2 A6） |
| **K4** | **工具返回的 `marker` 依赖工具作者配合** | 🟠 P2 | 工具返回若不含可搜哨兵，只能靠哈希层检出 | §6.1 已双通道（marker + content_hash）；仍依赖工具侧**保留原内容哈希** |
| **K5** | **`excluded` 列表可能膨胀** | 🟡 P3 | 每次请求都记全量排除项，清单会变大 | 可对 `excluded` 做**分区裁剪**（只记本次相关的）；**裁剪规则待裁决**（属新增） |
| **K6** | **清单格式升级未定义迁移** | 🟡 P3 | `manifest_version` 变了，旧清单怎么办 | N6 的 `cm1:` 前缀机制：改前缀即自然失效；但**旧清单的归档策略**待裁决 |
| **K7** | **哈希口径与既有体系分叉** | 🟡 P3 | 若生产实现另起规范化，与 `schema_loader` 对不上 | 本文**已复用**既有口径并在 §4.1 给出源码位置；实现时必须沿用 |
| **K8** | **双哈希原语被混用** | 🔴 **P1** | 实测证明 `canonical_hash` 与 `flat_hash` **即使对纯标量 dict 也不同**（§7.5.2）。实现方若在 `context_manifest_hash` 上误用递归版 → **ShotPackage 侧验不通**，正是 Lead 担心的「占位符」 | ① §4.8 明确**职责分家**；② `align-check` 子命令做**持续回归**（`EXIT=0` 即两侧一致）；③ O1 第④层 `cross` 会在运行时再拦一道 |
| **K9** | **P2-01 语义层被绕过** | 🔴 **P1** | `validator.passed=false` 在 draft-07 里**合法**，只做 schema 校验会**静默放行**（`[P2-01]` L111–112、L303 明确定性为「fail-closed 的洞」） | O1 把语义层定为**第②层，不可跳过**；语义层**加载失败即拒绝**（绝不降级为「跳过」）；`o1-demo` 场景2 提供回归证据 |

### 10.2 未覆盖场景（明确声明，不假装覆盖）

| # | 未覆盖 | 为什么 |
| ---: | --- | --- |
| 1 | **真实业务数据的重放** | 本规格只提供**样例**（`_verify/samples/`）；真实数据需 P2-01 的 ShotPackage 落地后才有 |
| 2 | **工具响应的实际采集** | 本文只定义了「工具返回要作为 `tool_result` 类登记」与**扫描算法**；**采集机制**（怎么把工具返回抓进清单）属实现方写范围 |
| 3 | **provider 请求的抓包/取证** | 本文定义「对**实际发出**的 payload 做 canary 扫描」；**怎么拿到实际 payload**（代理/拦截/SDK 钩子）未规定 |
| 4 | **跨项目泄漏的完整性** | canary 只能检出「**已知**被排除项」的泄漏；「另一项目的某个从未登记过的资产」无法检出 —— 需 §10.1 K2 的构建期审计 |
| 5 | **与 N3 批准哈希的联动** | `[R]` L708 的「批准哈希」与本清单的 `cache_key` 的对应关系未定义（Django `Decision.target_hash` 持批准哈希，本清单持上下文哈希，**不双写**） |
| 6 | **多模态 / 二进制 payload** | `provider_request_hash` 只处理 JSON 可表达结构；二进制（图片/视频字节）靠 `reference_bindings[].content_sha256` 间接覆盖 |

### 10.3 回退方案

| 场景 | 回退 |
| --- | --- |
| 本规格与 P2-01 冲突 | **以 P2-01 为准**，本文按 §7.3 的原则只改命名与映射；口径不动 |
| 哈希口径与既有 `canonical_hash` 不一致 | **以 `schema_loader.py` 为准**（本文已复用，不应发生） |
| canary 在真实环境误报率过高 | 降级为「**记录 + 告警**」而非「阻断」，但**保留扫描**；阻断阈值由 P6 裁决 |
| 六类类型在某些阶段用不满（如无 `tool_result`） | C1 提供 `--no-strict` 降级开关（**仅排查用**，生产不得开） |
| 整体不可用 | 退回 `[R]` L701–710 的现状：ShotPackage 仍为**待 spike 验证的候选共享契约**，不强行上清单 |

---

## 11. 复现取证

```powershell
# 平台 venv
$env:PYTHONIOENCODING="utf-8"
$py = "platform\.venv\Scripts\python.exe"
$V = "docs\contract\_verify"

# 三个演示
& $py "$V\context_manifest.py" replay       # 重放一致性
& $py "$V\context_manifest.py" canary       # canary 检出
& $py "$V\context_manifest.py" failclosed   # fail-closed
& $py "$V\context_manifest.py" demo         # 全量（EXIT=0 为全过）

# 端到端
& $py "$V\context_manifest.py" build --plan "$V\samples\plan.json" --out "$V\samples\manifest.json"
& $py "$V\context_manifest.py" verify --manifest "$V\samples\manifest.json"
& $py "$V\context_manifest.py" verify --manifest "$V\samples\manifest.json" --payload "$V\samples\payload_leaky.json"   # 期望 EXIT=1
```

**核对本文引用的既有口径**（只读）：

```bash
grep -n "def canonical_json\|def canonical_hash\|TOP_LEVEL_SELF_REF" platform/core/schema_loader.py
grep -n "def canonical_json\|def canonical_hash" _tools/remake/schema_registry.py
grep -n "def file_sha256" platform/core/asset_registry.py
grep -n "source_category" docs/legal/SKILL-SOURCE-LEDGER.md | head -3
grep -n "toonflowCanvas" docs/architecture/CANVAS-CONTRACT.md
```

---

## 12. 交付边界声明

- 本文是**规格 + 可重放演示**，**不含生产实现**。
- 本轮**未改动** `platform/core/models.py`（集成 owner 写范围）、**未改动** `toonflow/`。
- 本轮**未改动** `docs/legal/*`（P0-02/P0-05 已冻结）、**未改动** `tools/legal/*`。
- 本轮**未改动** `docs/baseline/`、`docs/upstream/`、`docs/architecture/CANVAS-CONTRACT.md`。
- 本文**未读取** `stable/` 下任何洋子专有层内容（净室纪律，§6.1）。
- 本文所有上游事实引用带**固定到 commit 的可点击 URL + 行号**；所有 `[实物]` 标注均可在本机复现。

---

*（完）*
