# P3-02 / P3-03 / P3-04 / P3-05 · 实现交付报告

> **状态**：**平台侧实现完成并实测通过**（30/30 用例）。
> **日期**：2026-12-07（主控）
> **冻结契约**：`docs/contract/P3-FREEZE.md`（§1–§4）· **派工单**：`docs/baseline/P3-BATCH2-DISPATCH.md`
> **机器结果**：`output/verification/2026-12-07_p3chain_results.json`
> **用例文件**：`platform/core/film_bridge/tests/test_fb_p3_chain.py`（30 条，**独立新增**，不改既有测试文件）

---

## 0. 总览

| 任务 | 实现模块 | 用例 | 冻结条目 | 结论 |
|---|---|---|---|---|
| **P3-02** 锁稿、版本与失效传播 | `platform/core/film_bridge/revisions.py` | 8 | F2-1 … F2-7 | ✅ **平台侧完成** |
| **P3-03** 三档与自由模式 | `platform/core/film_bridge/collab.py` | 8 | D-03-1 … D-03-11 | ✅ **平台侧完成**（文案槽位待取证） |
| **P3-04** 本步需求与作品路线 | `platform/core/film_bridge/constraints.py` | 6 | F4-1 … F4-10 | ✅ **A 线平台侧完成**；**出网待 Provider owner** |
| **P3-05** ImportAnchor 与 T1 登记 | `platform/core/film_bridge/import_anchor.py` | 8 | F5-1 … F5-15 | ✅ **平台侧完成** |

**关键工程决策**：**零新增模型、零新增迁移**。
stale 状态写在 `Artifact.meta["stage_state"]`，导入锚点写在 `Artifact.meta["import_anchor"]`；
「某阶段当前产物」经 **P2-06 的唯一当前锁**取 —— 与 P2-06 **同源**，**不构成双写**（D2）。
因此 **P2-06 已验收语义逐字未改**，生产库**结构零变更**。

---

## 1. P3-02 · 锁稿、版本与失效传播

### 1.1 实现范围与改动

| 改动 | 内容 |
|---|---|
| 新增模块 | `platform/core/film_bridge/revisions.py`（公共接口实现点） |
| 改动既有文件 | **无**。`lock_service.py` / `db_locking.py` / `scope.py` / `models.py` / 迁移**零改动** |
| 新增模型 / 迁移 | **无** |

### 1.2 公共接口（P3-03 / P3-04 / P3-09 一律调用这里）

| 接口 | 作用 | 冻结条目 |
|---|---|---|
| `revise_stage_artifact(project_id, stage, artifact, *, expected_revision, content_hash, …)` | **改稿 = 唯一 stale 触发入口**：CAS 更新内容（revision+1）→ 向下游传播 stale | F2-1 / F2-5 |
| `propagate_stale(project_id, upstream_stage, *, reason, from_revision)` | 向下游传播；范围取 **P3-01 的 `invalidation_plan`** | F2-2 / F2-3 |
| `restore_stage(project_id, stage, source_lock_id, …)` | 切回历史：委托 P2-06 `restore_lock`（新 head、不改历史）+ 清 stale | F2-4 |
| `consume_stage_artifact(project_id, stage)` | 下游消费入口；stale 且 blocking ⇒ **fail-closed 抛错** | fail-closed |
| `current_stage_artifact(project_id, stage)` | 取当前阶段产物（经唯一当前锁；**无锁即 None，不兜底**） | F2-3 |
| `stage_state(artifact)` / `is_stale` / `is_blocking` | 可观测字段：`stale` / `stale_reason` / `stale_from_revision` / `blocking` | §1.3 |
| `stale_overview(project_id)` | 项目内 stale 的**只读**投影（供 P3-09 渲染） | §1.3 |

### 1.3 关键口径与实现方式

| 口径 | 实现 | 冻结条目 |
|---|---|---|
| **stale 唯一触发源** | 只有 `revise_stage_artifact` 会触发；切档/导航/查看**不产生** stale | F2-1 |
| **传播范围** | 直接取 P3-01 已定稿的 `stages.invalidation_plan(stage)["stale"]`（S05 ⇒ S06/S07/S08/S09）—— **不另造规则** | F2-2 |
| **粒度** | 按 `(project_id, stage, artifact_revision)` 标记；**不整链清空** | F2-3 |
| **状态不 bump 内容版本** | 状态写 `Artifact.meta`，用 `filter(pk=…, revision=…)` 条件 UPDATE —— **不改内容、不改版本号** | F2-5 |
| **无产物不兜底** | 下游阶段没有当前产物 ⇒ 跳过，**不造产物** | fail-closed |
| **S06 特例** | S06 `counts_as_lock=false` ⇒ 不计入锁稿；但 S05 改稿时 S07/S08/S09 **仍按 P3-01 全标** | F2-7（**口径更正见 §5**） |

### 1.4 实测用例（8 条）

| # | 用例 | 期望 | 冻结条目 | 结果 |
|---|---|---|---|---|
| 1 | `test_p302_s05_revise_marks_downstream_stale` | S05 改稿 ⇒ S06/S07/S08/S09 标 stale，`reason=upstream_revised` | F2-1/F2-3 | ✅ |
| 2 | `test_p302_stale_only_propagates_downstream` | 上游（S02）与被改阶段自身**不受影响** | F2-2 | ✅ |
| 3 | `test_p302_old_artifact_not_overwritten` | 旧 Artifact 内容未覆盖；锁历史行仍在 | F2-5 | ✅ |
| 4 | `test_p302_restore_creates_new_head_keeps_history` | restore 产生**新行**、`supersedes` 指向源行、历史行仍在 | F2-4 | ✅ |
| 5 | `test_p302_s06_does_not_count_as_lock` | S06 `counts_as_lock=false`；S05 改稿含 S06 | F2-7 | ✅ |
| 6 | `test_p302_cas_conflict_does_not_overwrite` | **负向**：错 revision ⇒ 409，**不覆盖先提交者** | F2-5 | ✅ |
| 7 | `test_p302_consume_blocked_when_stale` | **负向**：stale 产物被拒消费（**不返回历史版本**） | fail-closed | ✅ |
| 8 | `test_p302_no_stale_without_revision_bump` | 切档**不**产生 stale | F2-1 | ✅ |

---

## 2. P3-03 · 三档合作档位与自由模式

### 2.1 实现范围与改动

| 改动 | 内容 |
|---|---|
| 新增模块 | `platform/core/film_bridge/collab.py` |
| 改动既有文件 | **无** |
| 取证 | 已在上一轮完成并登记（`P3-FREEZE.md` §5.4.1：`E-Y4-01`…`E-Y4-05`、`E-Y5-01`、`E-Y5-02`） |

### 2.2 档位规则（**全部取自安装版实测**，不是推测）

| 键 | 标签 | 关键行为（实测） | 冻结条目 |
|---|---|---|---|
| `beginner` | 新手 · 快速出片 | 少问关键问题、**不堆多套菜单**；05 采用后直接进 07；缺材料**只问真正阻塞的一项** | D-03-1 |
| `advanced` | 进阶 · 一起打磨 | 可跳步/返回/先试后定；**不要求按 01–09 顺序或先确认全部前序**；**不默认先列选项再停下来等选择** | D-03-2 |
| `expert` | 高手 · 自由掌镜 | **不锁阶段**；随时返回；保留作者拍法；**不把假设伪装为已确认事实** | D-03-3 |

工作模式：`guided` / `quick` / `free`；`free` **不走九阶段门禁**，但**原项目文件与确认稿保留**（D-03-6）。

### 2.3 锁稿边界（F3-4）

| 规则 | 实现 |
|---|---|
| 切档**不改写确认稿** | `switch_cooperation_mode()` 只**读** `current_stage_artifact` / `stage_state`，**不写** `CreativeLock` |
| 切档**不重问**已保存的路线/档位 | 返回 `reasks_saved_mode=False` |
| 切档**不产生** stale | 返回 `stale_triggered=False`（F2-1：stale 唯一触发源是上游新 revision） |
| **D-03-5b 未签字 ⇒ 不实现** | 返回 `pending_owner_signoff=["D-03-5b…"]`；**不伪写已签** |

### 2.4 文案槽位（**未取证 ⇒ 显式未定稿**）

| 槽位 | 状态 | 证据 |
|---|---|---|
| `question_slot`（提问/选项文案） | **`None`** ⇒ `question_slot_resolved=False` | D-03-9 待运行时取证 |
| `failure_slot`（上传失败文案） | **`None`** | D-03-10 待运行时取证 |

`collab_snapshot()` 把两者显式暴露为 `question_slot_resolved=False` / `copy_slots_resolved=False`
⇒ **页面不得显示为「已复刻可见行为」**。

### 2.5 实测用例（8 条）

| # | 用例 | 期望 | 结果 |
|---|---|---|---|
| 1 | `test_p303_profiles_from_installed_evidence` | 键/标签/规则与实测一致；进阶 `stacks_menu=False`；高手 `locks_stages=False`；三档 `needs_author_adoption=True` | ✅ |
| 2 | `test_p303_unknown_mode_fails_closed` | **负向**：未知档位/模式直接拒绝，**不回退默认档** | ✅ |
| 3 | `test_p303_ask_policy_only_one_blocking_question` | 三档均 `max_questions=1`、不堆菜单、先给可用内容 | ✅ |
| 4 | `test_p303_question_slot_unresolved_is_marked` | 文案槽位**未定稿**被显式标记 | ✅ |
| 5 | `test_p303_switch_preserves_locked_artifacts` | 切档后已采用稿 checksum 不变；锁仍在（只 1 行） | ✅ |
| 6 | `test_p303_switch_to_same_mode_rejected` | **负向**：切到同档直接拒绝 | ✅ |
| 7 | `test_p303_pending_owner_signoff_not_implemented` | 未签字 ⇒ 列出待签；签字后才清空 | ✅ |
| 8 | `test_p303_free_mode_policy` | 自由模式不走门禁；上传只解析、隔离可执行/密钥包、**不扩大白名单** | ✅ |

---

## 3. P3-04 · 本步需求与作品路线

### 3.1 实现范围与改动

| 改动 | 内容 |
|---|---|
| 新增模块 | `platform/core/film_bridge/constraints.py` |
| 改动既有文件 | **无**（`storyboard_llm.py` **未改** —— 平台真实出站只作**口径参照**） |

### 3.2 A 线：约束 → ContextManifest → 真实 payload / hash

| 接口 | 作用 | 冻结条目 |
|---|---|---|
| `StageConstraints(stage, items, saved, source, route_id)` | 「本步需求」；**`saved` 是硬门禁** | F4-1 |
| `effective_constraints()` | **未保存 ⇒ 空字典**（不半生效、不放行） | F4-1 |
| `build_creation_payload()` | 装配**创作侧** payload（不是手写 JSON） | F4-7 |
| `serialize_creation_payload()` | **真实序列化**：`json.dumps(…, sort_keys=True, ensure_ascii=False)` —— 与平台真实出站 `storyboard_llm.build_user_prompt()` **同口径** | F4-7 |
| `compute_payload_hash()` | 对**最终 payload**（序列化后）算 sha256 —— **不是**对约束片段 | F4-2 |
| `attach_constraints_to_manifest()` / `manifest_with_constraints()` | 约束经 **ContextManifest** 装配（唯一入口）+ 留 manifest hash + 装配后**校验**（不合法即拒绝） | F4-1 |
| `verify_replay()` | 重放一致性：hash 变 ⇒ **阻断** | F4-3 |
| `scan_payload_canary()` | canary 在**真实序列化 payload** 上查（**不只查 included 列表** —— P2-03 场景 5 反证） | F4-10 |

### 3.3 B 线：切路线（**复用 P3-02 公共接口**）

| 项 | 实现 |
|---|---|
| 接口 | `switch_route(project_id, route_id, *, previous_route_id, upstream_stage, from_revision)` |
| 复用 | 调 `revisions.propagate_stale(..., reason="route_changed")` —— **不新建**路线专用状态 | 
| 冻结条目 | F4-6 |
| 边界 | 路由切换**不改写**任何已采用产物（那是 P2-06 的 restore 面） |

### 3.4 实测用例（6 条）

| # | 用例 | 期望 | 结果 |
|---|---|---|---|
| 1 | `test_p304_unsaved_constraints_not_effective` | 未保存约束 ⇒ payload 里 `constraints={}` | ✅ |
| 2 | `test_p304_payload_hash_and_replay_consistency` | 重放两次 hash 相同；hash **确为**序列化结果的 sha256；错误 hash ⇒ False | ✅ |
| 3 | `test_p304_constraints_attached_to_manifest` | 约束进 `stage_constraints[S05]`；manifest hash 同步；**原 manifest 未被就地改** | ✅ |
| 4 | `test_p304_canary_scanned_on_real_serialized_payload` | canary 在最终 payload 命中 | ✅ |
| 5 | `test_p304_switch_route_reuses_p302_interface` | 切路线 ⇒ S09 标 stale，`reason=route_changed` | ✅ |
| 6 | `test_p304_route_switch_requires_ids` | **负向**：缺 project_id / route_id 拒绝 | ✅ |

### 3.5 **未覆盖**（如实登记，不用 mock 冒充）

| 项 | 状态 | 原因 |
|---|---|---|
| **F4-8 真实 provider 出网** | **未验证** | 创作链的 provider 适配在 Toonflow fork 侧（`packages/providers`），**平台侧无已注册的 provider 适配器**。本轮做到「真实序列化 + 内容寻址 hash + 重放一致 + canary」层，**出网调用**登记为 Provider owner 对齐项 |

---

## 4. P3-05 · ImportAnchor 与 T1 输入登记

### 4.1 实现范围与改动

| 改动 | 内容 |
|---|---|
| 新增模块 | `platform/core/film_bridge/import_anchor.py` |
| 改动既有文件 | **无**（资产库/资产版本库**未实现**，归 P4） |

### 4.2 三类输入与锚点

| 输入 | 必填 | 可选 | 冻结条目 |
|---|---|---|---|
| `existing_script`（已有剧本） | `source_path` / 真实字节 / `source` / `approved_by` | `source_version` / `mapping` | F5-1 |
| `existing_asset`（已有资产） | 同上 | 同上 | F5-2 |
| `t1_brief`（T1 brief） | 同上 **+ `source_version`** | `mapping` | F5-3 |

锚点落 `Artifact`（`type="raw"`，`checksum` = 原文 sha256，`meta["import_anchor"]`）——
**登记物，不是产物**；**不创建锁稿**。

### 4.3 `BYPASSED_IMPORT` 适用范围

| 阶段 | 处置 | 冻结条目 |
|---|---|---|
| **S01 / S02 / S04** | 标 `BYPASSED_IMPORT`，留**可查记录**（状态 + 理由 + 批准 + 锚点 + hash） | F5-8 / F5-14 |
| **S05** | **不跳过**（内容可来自导入，但仍走阶段校验与锁稿） | F5-9 |
| **S08** | **不跳过** | F5-10 |
| T1 brief | **不跳过任何阶段**（brief 是需求，不是成稿） | — |

> **口径澄清（本轮实现中修正）**：`mapping`（哪个阶段的**输入内容**来自这份锚点）
> 与「**跳过**哪个阶段」是**两件事**。因此 **S05/S08 允许被 `mapping` 指向**，
> 但**永不**出现在 `BYPASSED_IMPORT` 记录里。

### 4.4 三条硬纪律的落点

| 纪律 | 实现 | 冻结条目 |
|---|---|---|
| **不伪造绿勾** | `register_anchor()` **不创建** `CreativeLock`；采用仍走 P2-06 `lock_draft`（真实用户确认触发） | F5-12 |
| **不改原文字节** | `verify_anchor_bytes()` 用**真实样本**重新计算 sha256 并比对；篡改 ⇒ 失败 | F5-13 |
| **不静默跳过** | `build_bypass_records()` 每条必含 `reason` + `approved_by` + `content_hash`；缺理由 ⇒ 拒绝 | F5-14 |
| **不在 T1 侧另建采集** | 本模块只登记，不采集 | F5-15 |

### 4.5 供 P3-09 的导入入口契约

`import_entry_contract()` 返回：`anchor_key` / `input_kinds` / `bypassed_stages` /
`never_bypassed_stages` / 字段清单 / `immutable_source=true` / `creates_lock=false`。
页面**只读**这些事实，**不**自行判定「已完成 / 已锁稿」。

### 4.6 实测用例（8 条）

| # | 用例 | 期望 | 结果 |
|---|---|---|---|
| 1 | `test_p305_existing_script_anchor_keeps_bytes` | hash 由**真实字节**算出；篡改后核验失败；登记可读回 | ✅ |
| 2 | `test_p305_bypassed_import_stages_and_never_bypass` | S01/S02/S04 允许；S05/S08 **永不**跳过；brief 不跳任何阶段 | ✅ |
| 3 | `test_p305_bypass_records_are_traceable` | 每条记录含理由 + 批准 + hash；缺理由 ⇒ 拒绝 | ✅ |
| 4 | `test_p305_t1_brief_requires_version` | brief **必须**有版本，否则拒绝 | ✅ |
| 5 | `test_p305_import_does_not_create_lock` | 导入后 `CreativeLock` 计数 **0**（不伪造绿勾） | ✅ |
| 6 | `test_p305_negative_missing_fields` | **负向**：缺路径/空样本/缺来源/缺批准/未知阶段 ⇒ 各自拒绝 | ✅ |
| 7 | `test_p305_entry_contract_for_p309` | 契约字段齐备；`creates_lock=false` | ✅ |
| 8 | `test_p305_asset_anchor_does_not_implement_asset_library` | 本模块**不提供** `AssetIdentity`/`AssetRevision`（不越界 P4） | ✅ |

---

## 5. 口径更正与遗留

### 5.1 F2-7 的口径更正（**以 P3-01 已定稿为准**）

`P3-FREEZE.md` §1 的 F2-7 原文「S06 的 stale 不传播给 S07/S08/S09」与
**P3-01 已定稿**的 `S05.invalidation.stale_on_change = ["S06","S07","S08","S09"]` **不一致**。

**裁定**：**以 P3-01 定稿为准** —— S05 改稿时 S07/S08/S09 **仍全标**。
F2-7 的正确含义是「**S06 不计入锁稿**（`counts_as_lock=false`）、其产物不被下游**消费**」，
**不是**「S06 改稿不向下游传播」。
更正已追加记录于 `docs/contract/P3-FREEZE.md` §6（**不改写历史条目**）。

### 5.2 遗留待确认 / 待对齐

| # | 项 | 状态 | 归属 |
|---|---|---|---|
| 1 | **F4-8 真实 provider 出网** | **未验证** | Provider owner（出网适配在 fork 侧） |
| 2 | **D-03-9** 提问/选项文案 | **待运行时取证** | P3-03（槽位已留） |
| 3 | **D-03-10** 上传失败文案 | **待运行时取证** | P3-03（槽位已留） |
| 4 | **D-03-5b** 切档与锁稿的新增边界 | **待负责人签字** | 负责人（当前**不实现**） |
| 5 | **E-CONFLICT-01** 进阶选项行为 | 手册 vs 安装版冲突 | P5-10 对照阶段裁决（当前按安装版） |
| 6 | **P3-09** 页面端到端 | **未验证** | P3-09（依赖本轮接口落地） |
| 7 | 资产版本库 / D10 页面 | **不在本轮范围** | P4-01 / P4-02 / P4-08 |

---

## 6. 复现命令

```powershell
# ① 本轮 30 条用例（独立测试库，**不触生产库**）
cd C:\AI\Ai_Agent\AI自媒体赛道\platform
.\.venv\Scripts\python.exe -m pytest core/film_bridge/tests/test_fb_p3_chain.py -v --tb=line
# 预期：30 passed

# ② 机器可读结果（写 output/verification/）
cd C:\AI\Ai_Agent\AI自媒体赛道
.\platform\.venv\Scripts\python.exe platform\core\film_bridge\tests\make_p3chain_results.py
# 预期：EXIT=0，写出 2026-12-07_p3chain_results.json

# ③ 平台全量回归
cd C:\AI\Ai_Agent\AI自媒体赛道\platform
.\.venv\Scripts\python.exe manage.py test
# 预期：Ran N tests / OK

# ④ 契约回归集
.\.venv\Scripts\python.exe -m pytest core/film_bridge/tests -q --tb=line
```

> **环境**：Python `platform\.venv\Scripts\python.exe`（3.11.0）· pytest 9.0.2 · Django 5.2.18。
> **生产库**：本轮**零迁移、零结构变更**；测试全程用独立测试库。

---

## 7. 与冻结契约的对应关系（逐条）

| 冻结条目 | 实现落点 | 用例 |
|---|---|---|
| F2-1 | `revisions.revise_stage_artifact`（唯一触发源） | `test_p302_no_stale_without_revision_bump` |
| F2-2 | `revisions.propagate_stale`（范围取 P3-01） | `test_p302_stale_only_propagates_downstream` |
| F2-3 | `StaleMark`（`project_id, stage, artifact_revision`） | `test_p302_s05_revise_marks_downstream_stale` |
| F2-4 | `revisions.restore_stage` → P2-06 `restore_lock` | `test_p302_restore_creates_new_head_keeps_history` |
| F2-5 | `update_artifact_cas`（CAS）+ 条件 UPDATE 写状态 | `test_p302_old_artifact_not_overwritten` / `…cas_conflict…` |
| F2-6 | 本模块**不写** `CreativeLock`（采用面归 P2-06） | `test_p305_import_does_not_create_lock` |
| F2-7 | `stages.load_stage("S06").counts_as_lock` | `test_p302_s06_does_not_count_as_lock` |
| D-03-1…11 | `collab._PROFILES` / `ask_policy` / `switch_cooperation_mode` / `upload_policy` | 8 条 P3-03 用例 |
| F4-1 | `constraints.effective_constraints` + `attach_constraints_to_manifest` | `test_p304_unsaved…` / `…attached_to_manifest` |
| F4-2 | `constraints.compute_payload_hash`（对最终 payload） | `test_p304_payload_hash_and_replay_consistency` |
| F4-3 | `constraints.verify_replay` | 同上 |
| F4-4 | 本模块**不含**通道选择逻辑 ⇒ 无自动切付费路径 | —（**出网待对齐**） |
| F4-6 | `constraints.switch_route` → P3-02 | `test_p304_switch_route_reuses_p302_interface` |
| F4-7 | `build_creation_payload` + `serialize_creation_payload` | `test_p304_payload_hash_and_replay_consistency` |
| F4-10 | `constraints.scan_payload_canary`（真实序列化后查） | `test_p304_canary_scanned_on_real_serialized_payload` |
| F5-1…3 | `import_anchor.build_anchor`（真实字节 / 版本必填） | `test_p305_existing_script_anchor_keeps_bytes` / `…t1_brief_requires_version` |
| F5-4…7 | 本模块**不提供**资产版本库结构 | `test_p305_asset_anchor_does_not_implement_asset_library` |
| F5-8…11 | `bypassed_stages` / `never_bypassed_stages` / `build_bypass_records` | `test_p305_bypassed_import_stages_and_never_bypass` |
| F5-12 | `register_anchor`（**不创建锁**） | `test_p305_import_does_not_create_lock` |
| F5-13 | `verify_anchor_bytes`（真实样本重算） | `test_p305_existing_script_anchor_keeps_bytes` |
| F5-14 | `build_bypass_records`（理由/批准/hash 齐备） | `test_p305_bypass_records_are_traceable` |
| F5-15 | 本模块只登记不采集 | 同 F5-4…7 |
