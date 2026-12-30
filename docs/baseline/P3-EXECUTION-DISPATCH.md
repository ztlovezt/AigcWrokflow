# P3 阶段安排与首批 Agent Team 派工单

> **依据**：主计划 §4.4「P3 · 创作主链、参考复刻总账与页面纵切」（v3.0，2026-12-06）
> **阶段目标**：从一句话、T1 brief、已有剧本或已有资产出发，跑通到锁定 ShotPackage 的完整必需链；把洋子工作台现有创作功能**真正落入原创工作台页面**。**只交付契约与后端脚本不算完成。**
> **授权前提**：负责人 2026-12-06 确认洋子工作台为已授权的主要复刻参考（实现者可读取/挂载/复制/索引安装目录，可使用 REA/craft-anything，可接收原始产物）；**但来源登记、第三方许可、P2 证据契约、D10 人工锁、安全与付费边界一律不变。**

---

## 1. 批次总览

| 批次 | 任务 | 主责 | 协作 | 前置 | 与其他任务的关系 |
|---|---|---|---|---|---|
| **批次 0** | P3-10 画布写路径 13 条 + UI 拖拽 2 条回归防线 | 集成与测试 owner | 前端 owner、运维/发布 owner | P1-07 画布契约基线 | **必须先于 P3-02 / P3-09**；与批次 1 并行 |
| **批次 0** | P3-11 平台测试基线收口 | 集成 owner | T5 拆解链 owner、安全/权利 owner | 无 | 与批次 1 并行；结果决定「833 全绿」能否成立 |
| **批次 1** | P3-08 参考功能总账与行为卡升级 | 参考复刻内容 owner | Toonflow 基线 owner、安全/权利 owner | P2-09 | **P3-01 的前置**；与批次 0 并行 |
| **批次 1** | P3-01 九阶段 schema 与 validator | 参考复刻内容 owner | 集成与测试 owner | P2-03、P3-08 | 阶段骨架可先起；**最终 validator 须等 P3-08 总账** |

**首批刻意不派 P3-02/03/04/05/09**：这五项都要改写锁稿链、阶段链或画布写路径。P3-10 的防线没就位、P3-01 的阶段定义没冻结就派工，等于让改写裸奔。

---

## 2. P3-10 · 画布写路径与 UI 拖拽回归防线（批次 0）

### 2.1 任务定义

| 项 | 内容 |
|---|---|
| **编号** | P3-10 |
| **来源** | P2 遗留 L-1：`platform/core/film_bridge/tests/` 实测 128 passed / 14 skipped / 0 failed，14 条 skip 全部属 T-B / T-C / D-2 环境边界 |
| **依赖** | P1-07（`docs/architecture/CANVAS-CONTRACT.md` 1560 行 / 259 项断言基线） |
| **主责** | 集成与测试 owner |
| **协作** | 前端 owner（T-C/T-B 装配与 stub 重定向）、运维/发布 owner（服务启动与端口） |
| **写范围** | 前端 owner：`toonflow/apps/web/**`（新增测试装配目录）；集成与测试 owner：`platform/core/film_bridge/tests/**`（新增独立测试文件）、`docs/baseline/P3-10-*.md` |
| **禁止** | 不得改 `docs/architecture/CANVAS-CONTRACT.md` 的既有结论；不得改上游 `apps/server` 业务逻辑；不得改 `patches/`；不得为通过而放宽断言；**环境缺失只能标 BLOCKED，不得 skip 后宣称覆盖** |

### 2.2 要覆盖的 15 条（出处以 CANVAS-CONTRACT.md 为准，不得自拟编号）

- **写路径 13 条**：`CANVAS-CONTRACT.md` §4.1.1 的 **18 个操作中 13 个写操作**，逐条经 **T-C 真实浏览器写路径**执行。T-C 口径已写明：`Bun.build` + 插件把 `@/lib/*`、`@/stores/*` 等 app 内部依赖**重定向到 stub**，其余**全部走上游真实实现**（含 `useCanvasTools.ts`）→ headless Chrome 执行真实 `CanvasContext.call`。
  - 断言锚点至少覆盖 §6.5 的 **RT-14**（端口集合收缩剪边）、**RT-17**（落库边字段恰为 5 个）、**RT-18**（写侧去重 vs 读侧保留）、**RQ-09**（写操作返回结构）、**RQ-10**（写操作原子性）、**RQ-11**（写操作落盘）、**RQ-12**（错误文案）、**W-01**（`connectNodes` 错误文案）、**W-02**（原子性）、**W-03**（落盘副作用）。
  - **以 §4.1.1 的 13 个写操作清单为最终准**，逐条编号并在本任务交付文档中列出「用例编号 ↔ 操作 ↔ 断言 ↔ 出处」对照表；不得只跑上述锚点就宣称 13 条齐备。
- **UI 拖拽 2 条**：**RT-15**（真实拖拽 `STRING`→`IMAGE`：`.vue-flow__edge` 计数 = 0，目标端口 class 不含 `valid`/`vue-flow__handle-valid`）、**RT-16**（`STRING`→多类型目标：`.vue-flow__edge` 计数 = 1，端口 class 含 `valid vue-flow__handle-valid`）。T-B 口径：bun build **已打补丁的** `@vue-flow/core@1.48.2` + 上游 `connection.ts` → headless Chrome（`channel="chrome"`）**真实鼠标拖拽端口**。

### 2.3 已知环境事实（不必重新摸索，但必须实测复核）

- bun 必须用 `.tools\bun-1.4.5\bun.exe`（PATH 上的 bun 是 1.1.38，版本不符）；**PATH 需前置**。
- `patches/` 里的 `@vue-flow/core@1.48.2` 补丁是 T-B 链路的前提；`bun.lock` 的 `patchedDependencies` 是**顶层键**（不在 `workspaces[""]` 下），解析需容忍尾逗号。
- 画布节点组件为**运行时动态加载的 UMD**，断言前须等组件就绪；`data.handles` 是类型判定唯一真源；画布 `type` 必须为 `remote-<name>`。
- 服务端口：3000 Toonflow / 8000 平台 / 8188 ComfyUI；可用 `scripts/start_toonflow_showcase.ps1` 拉起。
- PowerShell 5.1 读 UTF-8 无 BOM 中文会乱码并解析失败；新增 `.ps1` 必须存为 **UTF-8 BOM**，`.bat` 必须**纯 ASCII**。

### 2.4 执行动作

1. 先读 `docs/architecture/CANVAS-CONTRACT.md` §4.1.1、§4.2、§6.5，列出 **13 个写操作 + 2 个拖拽用例**的完整编号与断言，产出对照表。
2. 装配 **T-C**：Bun.build + stub 重定向插件 + headless Chrome；产出可重复执行的驱动脚本。
3. 装配 **T-B**：bun build（已打补丁的 `@vue-flow/core`）+ 真实鼠标拖拽。
4. 逐条执行，产出**机器可读结果**（每条：编号、结果、实际输出/错误原文、证据路径）。
5. 归入现有测试集，使 `pytest` 能一键复跑这 15 条，**不再处于 skip 状态**。
6. 出报告：15 条逐条结论 + 环境搭建说明 + 复现命令 + 已知限制。

### 2.5 交付物

| 交付物 | 路径 |
|---|---|
| T-C/T-B 测试装配 | `toonflow/apps/web/**` 下新增装配目录（由前端 owner 写） |
| 15 条可执行用例 | `platform/core/film_bridge/tests/` 下**新增独立测试文件**（不改动既有 16 个文件） |
| 执行报告 | `docs/baseline/P3-10-canvas-regression.md` |
| 机器结果 | `docs/baseline/P3-10-results.json`（逐条编号/结果/证据路径） |

### 2.6 验收标准

1. **15 条逐条给出实际结果**，无一条处于 skip 或「未执行」。
2. 归入测试集后，`pytest` 一键复跑通过；**不得以 skip 充当通过**。
3. 环境缺失或工具链不可复现时，结论写 **BLOCKED + 缺失项 + 已尝试步骤**，不算完成。
4. 既有 `docs/architecture/CANVAS-CONTRACT.md` **一字未改**；`toonflow/` fork 保持 clean（除测试装配目录外无改动）。
5. 报告含复现命令；他人按命令能复跑。

### 2.7 风险与回退

| 风险 | 回退 |
|---|---|
| headless Chrome / bun 1.4.5 不可用 | 标 BLOCKED 并列出缺失项；**不得降级为 skip 后宣称覆盖** |
| stub 重定向覆盖不全导致误判 | 缩小到最小可复现集，逐条标注「未覆盖原因」 |
| 既有 259 项断言与新用例冲突 | 以 CANVAS-CONTRACT.md 原文为准；冲突先报告，不自行改结论 |
| 端口被占用 | 用既有端口归属判定与 `--stop`，不误伤他人进程 |

---

## 3. P3-11 · 平台测试基线收口（批次 0）

### 3.1 任务定义

| 项 | 内容 |
|---|---|
| **编号** | P3-11 |
| **来源** | P2 遗留 L-2：`manage.py test` = `Ran 833 tests` / `FAILED (failures=1, skipped=2)`，唯一失败 `test_vertical_loop_freezes_plan`（`platform/core/test_p1_vertical.py` L165） |
| **依赖** | 无 |
| **主责** | 集成 owner |
| **协作** | T5 拆解链 owner（`platform/core/remake*.py` 属他人 owner 写范围）、安全/权利 owner（只读复核）、集成与测试 owner（复测口径） |
| **写范围** | 集成 owner：`platform/core/test_p1_vertical.py`、`platform/core/film_bridge/tests/**`（新增文件）、`docs/baseline/P3-11-*.md`；T5 拆解链 owner：`platform/core/remake_decompose.py` 等 remake 链文件 |
| **禁止** | **不得为了让测试变绿而改业务逻辑或弱化断言**；不得改测试夹具掩盖真实失配；不得触碰生产库 `platform/db.sqlite3`；不得删改他人 owner 的业务代码而不留痕 |

### 3.2 已知事实（主控已直接复现，可采信但仍需自证）

- 该用例**单独跑也失败**（非用例间干扰）。
- 失败内容是**纯业务计算**：「单元 G2：镜 #4,5 段长 4.033s → 107 帧，低于训练下限 124 帧（5.17s）」；约束出自 `platform/core/recipe_versioning.py` 的 `frame_grid_17k5` / `trained_frame_range_124_362`。
- 该用例与 P2-06 符号（`CreativeLock`/`film_bridge`/`lock_draft`/`lock_service`/`target_revision`/`handoff`）**关联 0 次**。
- **⑥ 2026-12-06 主控直接复现并锁定根因（更正此前「用例过期 / 他人 owner 改动」的归因）**：
  - 失败**不是**用例过期，也**不是**代码回归，而是**本机算力探针产物过期**。
  - `out/capability_probe.json` 的 `probed_at` = `2026-11-28T21:35:48`，已超 `local.probe_ttl_days = 7`（实测 **7.94 天**）。
  - `_tools/remake/constraint_solver.py` 判 `expired` → `reason_code = local_probe_expired` → **保守回退** `frames_max = 124`（= 训练下限，`source = fallback_conservative`）。
  - 求解器在 124 帧上限下切分 4.033s，产生 **107 帧**余数（< 训练下限 124）→ 冻结被阻断 → 用例失败。
  - 探针实测 length = `[141, 141, 209]`；**反事实验证**：仅把 `probed_at` 改为当前时间，`local_frames_cap` 即返回 `frames_max = 209` / `source = probe_measured`。
  - 机制在 `platform/core/test_p2_local_caps.py` 有既定契约可参照：`probe_ttl_days: 7`、`sample_frames_max_fallback: 124`、`local_probe_expired`。
- `decompose-heartbeat` 守护线程（`platform/core/remake_decompose.py` L810–816）在测试期写 `core_executionattempt`，产生 **63–67 行 `database table is locked`**；已复核**全部不在 FAIL/ERROR 上下文里，是 stderr 噪声不是失败**。

### 3.3 执行动作

1. **复现并确认根因**：单独跑该用例，取完整失败栈；确认 `local_frames_cap` 在本机返回 `frames_max = 124` / `source = fallback_conservative` / `reason_code = local_probe_expired`，且探针 `probed_at` 超过 TTL。
2. **立即恢复（运营性刷新，不改代码）**：**重新执行算力探测**，刷新 `out/capability_probe.json` 的 `probed_at` 与实测值，使其回到 TTL 内 → `frames_max = 209` → 该用例应恢复通过。**刷新探针是本机制设计内的正常运维动作**（探针本就该在 TTL 内刷新），不是绕过测试。
3. **根治时间依赖（本任务的真正价值）**：让 `test_vertical_loop_freezes_plan` 使用**确定性注入的探针**，不再依赖 7 天 TTL 的机器产物——参照 `platform/core/test_p2_local_caps.py` 的 `_constraints()` 覆盖法（显式传入 `sample_frames_max` / `probe_ttl_days`），使该用例**在任何机器状态下都稳定**。
   - **允许**：把机器态依赖换成测试内注入的确定性输入（**这正是「让测试测逻辑而非测机器」的正确做法**）。
   - **禁止**：改业务约束（`trained_frame_range_124_362`、`frame_grid_17k5`）、弱化断言、跳过或删除该用例、吞掉 `local_probe_expired` 告警。
4. **隔离心跳噪声**：让 `decompose-heartbeat` 在测试期不写生产/测试库，或将其输出分类为可过滤的 stderr；**不得通过吞异常掩盖真实写库错误**，原始 stderr 须归档。
5. **复测**：全量 `manage.py test` 重跑，产出前后对比（失败数、skip 数、耗时），确认无新增失败；并**额外验证**：在探针被人为置为过期时，该用例仍应通过（证明已与机器态解耦）。

### 3.4 交付物

| 交付物 | 路径 |
|---|---|
| 复现与根因报告 | `docs/baseline/P3-11-failure-analysis.md`（含完整失败栈、TTL 机制、过期→回退→107 帧→阻断的完整因果链） |
| 探针刷新证据 | 刷新前后 `probed_at` / `frames_max` / `source` / `reason_code` 对比 |
| 用例解耦改动 | `platform/core/test_p1_vertical.py`（注入确定性探针）+ 改动说明 |
| 心跳噪声隔离说明 | 报告独立小节 + 实测输出对比 |
| 复测报告 | `docs/baseline/P3-11-retest.md`（前后对比 + 明确「833 全绿」是否成立 + 探针过期场景下的稳定性验证） |

### 3.5 验收标准

1. 根因**明确且可复现**：报告给出「探针超 TTL → `local_probe_expired` → `frames_max=124` → 107 帧余数 → 冻结阻断」完整链，并附刷新前后的 `frames_max`/`source`/`reason_code` 实测值。
2. **探针刷新后该用例通过**；且**探针被人为置为过期时该用例仍通过**（证明已与机器态解耦，不再每 7 天复红）。
3. **业务逻辑与断言未被削弱**：`trained_frame_range_124_362`、`frame_grid_17k5` 与原断言逐字未改；改动仅限「探针输入来源」。
4. 心跳噪声处理后，`manage.py test` 输出中 `database table is locked` 不再与失败混淆；**真实写库错误仍须可见**。
5. **生产库 `platform/db.sqlite3` 零污染**：收尾时逐表计数与基线一致，并给出 SHA256 前后对比。
6. 复测报告明确回答：**当前是否可以表述「833 全绿」**（修复并复测通过前，答案是**否**）。

### 3.6 风险与回退

| 风险 | 回退 |
|---|---|
| 重探测时 ComfyUI/GPU 不可用 | 无法刷新探针时，先完成「用例解耦」改造（注入确定性探针）使测试稳定；探针刷新作为独立运维项延后，**不得**用修改业务约束替代 |
| 探针刷新时机器状态与当初不同（实测值变化） | 以新实测值为准并记录；解耦后的用例不依赖具体数值，只依赖「有效探针 → 采用实测上限」的逻辑 |
| 心跳隔离掩盖真实写库错误 | 只做分类与隔离，不做异常吞噬；保留原始 stderr 归档 |
| 测试污染生产库 | 复用 P2 的 `isolated_db()` 防线（`django.setup()` 之前改 `DATABASES['NAME']`）；收尾必测 SHA256 |

---

## 4. P3-08 · 参考功能总账与行为卡升级（批次 1）

### 4.1 任务定义

| 项 | 内容 |
|---|---|
| **编号** | P3-08 |
| **来源** | 主计划 §4.4 P3-08；P2-09 遗留「首批 5 张待签字、12 项证据缺口·待观察」 |
| **依赖** | P2-09（`spec/behavior-cards/` 已就位） |
| **主责** | 参考复刻内容 owner |
| **协作** | Toonflow 基线 owner（盘点可继承能力）、安全/权利 owner（来源与许可映射） |
| **写范围** | 参考复刻内容 owner：`docs/reference/YOKO-FEATURE-MAP.md`、`spec/behavior-cards/**`；Toonflow 基线 owner：`docs/reference/TOONFLOW-INHERITANCE.md`；安全/权利 owner：`docs/reference/SOURCE-LICENSE-MAP.md`（三者各写各的文件，**互不覆盖**） |
| **禁止** | **不得把首批 5 张卡标成已签字或已验收**；不得凭空补齐「未取证」缺口；不得发明 Y1–Y18 之外的参考功能 ID 而不登记；不得把目录存在当作功能已复刻 |

### 4.2 要盘点的三类对象

1. **洋子 Y1–Y18**（逐项，编号与定义取自 `[R]` §8.3，不得改号）：

| 编号 | 功能 | 编号 | 功能 |
|---|---|---|---|
| Y1 | 九阶段主链 | Y10 | 导演色卡 |
| Y2 | 绿勾锁稿 | Y11 | 本剧资产库（首图自动候选 + 人工锁，见 D10） |
| Y3 | 历史版本与切回 | Y12 | 全屏项目画布 |
| Y4 | 三档合作档位 | Y13 | 空间预演 / 3D 导演台 |
| Y5 | 两种工作模式 | Y14 | 分镜视频墙与多轨剪辑时间线 |
| Y6 | 本步需求 | Y15 | 站内 Agent 协作助手 |
| Y7 | 作品路线 | Y16 | 模型通道与 CLI 适配 |
| Y8 | 剧本知识库联合写稿 | Y17 | 日志自查与密钥打码 |
| Y9 | 71 项导演技能 | Y18 | 已有剧本/已有资产起步 |

2. **Toonflow 可继承能力**：逐项标 `fork 继承`，指向 `docs/architecture/CANVAS-CONTRACT.md`、`docs/baseline/BASELINE.md`、`docs/architecture/MULTITENANT-BOUNDARY.md` 等已实测证据。
3. **T1/T5 既有输入输出**：T1 brief、参考片、抽帧、拆解、资产、台账；T5 的 R0–R8、worker、Decision/Attempt/Outbox。**D2 不双写**须在总账中显式表达。

### 4.3 每个 Y 项必须落的字段

`功能 ID | 名称 | 参考来源与版本 | 行为（用户可见） | 现有实现位置 | 状态 | 适配差异 | 落点任务（P3/P4/P5） | 许可/授权 | 验收方式`

**状态枚举**（只用这六个，不得混用）：`fork继承 / 授权复刻 / 适配 / 差异实现 / 不做 / 未验证`。

### 4.4 首批 5 张行为卡的升级要求

| 卡号 | 升级重点 |
|---|---|
| BC-001 | 锁稿与上位约束 → 对接 P3-02；补实现证据（锁稿对象、状态可见表现）与适配差异 |
| BC-002 | 阶段 06 只出报告不改稿、可跳过 → 对接 P3-01 的 skip 语义 |
| BC-003 | 三档与自由模式 → 对接 P3-03；「切档不丢稿」与本项目锁稿边界的差异必须写清 |
| BC-004 | 知识库三态与索引更新 → 对接 P5-03 与 P2-03 知识版本 |
| BC-005 | 资产库首图候选与版本保留 → **D10 口径**（已确认）；补实现证据与「有意差异」标注 |

每张卡补齐：**实现证据**（来源、位置、可复用/需替换部分）、**来源与许可**（`source_ref`/`version`/`license_ref`/既有台账行）、**适配差异**（直接复刻 / 适配 / 有意差异 / 不做 / 未验证 + 理由 + 对 T1/T6/T5、锁稿、幂等、回执的影响）。

### 4.5 执行动作

1. 读 `[R]` §8.3 取 Y1–Y18 权威定义；读主计划 §1.5、§2.1、§2.3、§3；读 `spec/behavior-cards/README.md` v2.0。
2. **允许直接使用授权参考**（负责人 2026-12-06 确认）：可读取洋子安装目录 `C:\Users\Administrator\AppData\Local\local.aiStudio.yoko\stable\`、使用 REA / craft-anything 取证，作为实现证据登记；**大证据只登记路径、版本与摘要，不整体嵌入文档**。
3. 逐项填 Y1–Y18 + Toonflow 可继承 + T1/T5 接口，写 `docs/reference/YOKO-FEATURE-MAP.md`。
4. 协作方分别产出 `TOONFLOW-INHERITANCE.md` 与 `SOURCE-LICENSE-MAP.md`（**只回总账需要的内容，不自行改总账**；由主责合并）。
5. 升级首批 5 张卡（按 `spec/behavior-cards/_template/BEHAVIOR-CARD.template.md` 的现行结构）。
6. 更新 `cards/SIGN-OFF-LOG.md`：**首批仍 0 张已签**；只追加证据路径与状态说明。

### 4.6 交付物

| 交付物 | 路径 | 主责 |
|---|---|---|
| 参考功能总账 | `docs/reference/YOKO-FEATURE-MAP.md` | 参考复刻内容 owner |
| Toonflow 可继承能力盘点 | `docs/reference/TOONFLOW-INHERITANCE.md` | Toonflow 基线 owner |
| 来源与许可映射 | `docs/reference/SOURCE-LICENSE-MAP.md` | 安全/权利 owner |
| 升级后的首批卡 | `spec/behavior-cards/cards/BC-001..005-*.md` | 参考复刻内容 owner |
| 签字台账更新 | `spec/behavior-cards/cards/SIGN-OFF-LOG.md` | 参考复刻内容 owner |

### 4.7 验收标准

1. Y1–Y18 **每项**都有状态、来源、落点任务与验收方式；无空缺、无「以后再说」。
2. 每项可追到**手册行号 / 安装版证据 / 既有实物**三者之一；追不到的标 `未验证`。
3. 首批 5 张卡：实现证据、来源与许可、适配差异三区**均非空**；状态仍为「待签字 · 参考草案」。
4. 「不做」与「有意差异」**分列**，并注明是否需负责人签字。
5. 总账中 T1/T6/T5 责任**不重叠**（一项功能只有一个责任实现），D2 不双写显式成立。
6. `docs/reference/` 目录**新建**，三份文件互不覆盖；协作方内容由主责合并进总账。

### 4.8 风险与回退

| 风险 | 回退 |
|---|---|
| 漏项 | 退回补账；未覆盖项标 `未验证`，不以目录或卡片存在冒充完成 |
| 把参考行为当生产批准 | 适配差异必须显式；D10 等已确认口径单列为「有意差异」 |
| 许可与来源说不清 | 该项标 `未验证` 并列入 `SOURCE-LICENSE-MAP.md` 待办；不猜、不空转 |
| 首批卡被误标已签 | 台账纠正 + 总账标注；发现即更正并留痕 |

---

## 5. P3-01 · 九阶段 schema 与 validator（批次 1）

### 5.1 任务定义

| 项 | 内容 |
|---|---|
| **编号** | P3-01 |
| **来源** | 主计划 §4.4 P3-01；`[R]` §9.1.1 S01–S09 表、`[M]` L256–365 |
| **依赖** | P2-03（ContextManifest 契约已冻结）、**P3-08（总账落地后才能定稿）** |
| **主责** | 参考复刻内容 owner |
| **协作** | 集成与测试 owner（validator 用例与 fail-closed 验证） |
| **写范围** | 参考复刻内容 owner：`config/film/stages/*.json`（新建目录）、`platform/core/film_bridge/stages.py`（新建）；集成与测试 owner：`platform/core/film_bridge/tests/**`（新增阶段用例文件） |
| **禁止** | 不得缺输入时静默继续或填默认值兜底；不得省略 S04/S08；不得在 P3-08 总账落地前定稿；不得改 `docs/contract/**` 已冻结契约 |

### 5.2 九阶段与必做性（权威定义取自 `[R]` §8.3 Y1）

| 阶段 | 名称 | 必做性 | 备注 |
|---|---|---|---|
| S01 | 概念锚定 | 必做 | 已有剧本/资产导入时可标 `BYPASSED_IMPORT` |
| S02 | 角色圣经 | 必做 | 同上 |
| S03 | 世界观 | **可跳** | 跳过须留 `SKIPPED` 记录，不得静默 |
| S04 | 分场大纲 | **必做** | 台词秒数/分场不得缺失 |
| S05 | 正式剧本 | 必做 | |
| S06 | 剧本体检 | **可跳** | 只出诊断报告，**不修改已锁定 S05** |
| S07 | LIRA 图像资产 | 必做 | |
| S08 | ACTING 表演设计 | **必做** | 台词秒数不得缺失 |
| S09 | CINEDANCE 镜头与提示词 | 必做 | 产出 ShotPackage |

### 5.3 每个阶段文件必须定义

`阶段 ID | 名称 | required inputs（逐项可判定） | 输出 schema | validator（含语义层判定） | skip 语义 | invalidation 规则（上游变更如何标脏） | 证据来源 | 适配差异`

- **required inputs**：逐项可判定，缺失即 fail-closed；不得用默认值兜底。
- **skip 语义**：可跳阶段必须留下可查记录（`SKIPPED` + 理由 + 批准）。
- **invalidation**：上游改稿 → 下游标脏；`S05` 改稿 → 旧 `S06` 标 `stale`。
- **证据来源**：指向 `[M]` 行号 / 安装版观察 / 总账条目（P3-08 产）。

### 5.4 执行动作

1. **第一段（可立即开工）**：读 `[R]` §9.1.1 与 `[M]` L256–365，起草 S01–S09 的阶段清单、required inputs 骨架与 skip/invalidation 草案。
2. **第二段（须等 P3-08）**：`docs/reference/YOKO-FEATURE-MAP.md` 落地后，逐阶段对齐参考行为，补证据来源与适配差异，**定稿**。
3. 写 `config/film/stages/S01..S09.json`（新建目录）。
4. 实现 validator（含 P2-01 确立的**语义层判定**：`validator.passed=false` 无法用 draft-07 表达，需语义层 `semantic_failures()`）。
5. 协作方补可执行用例：每阶段至少覆盖「缺必填被拒」「可跳阶段留记录」「上游改稿标脏」「S06 不改 S05」。

### 5.5 交付物

| 交付物 | 路径 | 主责 |
|---|---|---|
| 九阶段定义 | `config/film/stages/S01..S09.json` | 参考复刻内容 owner |
| validator 实现 | `platform/core/film_bridge/stages.py` | 参考复刻内容 owner |
| 阶段用例 | `platform/core/film_bridge/tests/` 下新增阶段用例文件 | 集成与测试 owner |
| 阶段定义说明 | `docs/contract/STAGES.md` | 参考复刻内容 owner |

### 5.6 验收标准

1. **S04 / S08 为必做**；**S03 / S06 可跳**且跳过留 `SKIPPED` 记录。
2. **缺任一 required input 必须被拒**（fail-closed），且错误信息可定位到缺失项。
3. `S05` 改稿 → 旧 `S06` 标 `stale`；旧产物不被覆盖；切回不改历史。
4. `S06` **不修改**已锁定的 S05。
5. validator 的**语义层判定**与 schema 层判定分开且都被测试覆盖。
6. 每阶段的证据来源与适配差异**非空**；定稿时 `docs/reference/YOKO-FEATURE-MAP.md` 已存在。
7. `config/film/` 与 `platform/core/film_bridge/stages.py` 为**本次新建**，此前不存在。

### 5.7 风险与回退

| 风险 | 回退 |
|---|---|
| P3-08 未落地导致定义缺证据 | 第一段只出草案并显式标「待总账对齐」；**不得定稿、不得标记完成** |
| required inputs 写成主观描述 | 逐条改为可判定条件；无法判定的项移出必填并说明原因 |
| 缺输入被默认值兜底 | 一律拒绝；补负向用例证明不会兜底 |
| 阶段链过长拖期 | 可先交 S01→S02→S05→S09 子链，但**必须标注「非完整链」**，不得违反 D9 |

---

## 6. 全批次通用纪律

1. **不改已冻结基线**：`docs/upstream/BASELINE.md`、`docs/baseline/UPSTREAM-TEST-REPLAY.md`、`docs/baseline/AUTO-UPDATE-OFF.md`、`docs/architecture/CANVAS-CONTRACT.md`、`docs/architecture/MULTITENANT-BOUNDARY.md`、`docs/contract/**` 一字不动。
2. **不伪造**：失败、跳过、未验证一律如实记录并归因；不得编造测试通过数、锁号或哈希。
3. **依赖不满足不启动**：P3-01 定稿依赖 P3-08；P3-02/03/04/05/09 依赖 P3-10 与 P3-01。
4. **生产库零污染**：涉及 Django 测试一律走隔离库，收尾做逐表计数与 SHA256 对比。
5. **首批卡保持待签**：任何「已签字」表述都必须有负责人签字记录支撑。
6. **交付纪律**：每任务产出「文档 + 可执行用例 + 机器结果 + 复现命令」四件套；只交文档或只交脚本不算完成。
7. **变更留痕**：主计划与本文件同步更新，冲突以主计划为准；执行中发现的计划错误须回报，不自行改判据。

## 7. 里程碑与放行

| 里程碑 | 放行条件 |
|---|---|
| **M-P3-0**（批次 0 完成） | 15 条画布用例全部实际执行且非 skip；既有失败已修复或正式登记；心跳噪声已隔离；复测报告明确「833 全绿」是否成立 |
| **M-P3-1**（批次 1 完成） | Y1–Y18 总账落地且状态齐全；首批 5 张卡三区补齐且仍未签字；九阶段 schema 与 validator 定稿，fail-closed 与 skip/stale 语义通过用例 |
| **M-P3-2**（下一批派工前置） | M-P3-0 与 M-P3-1 同时达成，方可派 P3-02/03/04/05/09 |

---

## 8. 执行结果回写（2026-12-07，主控执行）

> **纪律回顾**：本轮由**主控本人执行**（负责人明确要求「主控执行任务不交接给其它 agent 完成」），
> 故各 owner 署名的交付物由主控代写，**内容口径与原派工一致**，未降低验收标准。

### 8.1 里程碑判定

> **口径边界（2026-12-07 冻结）**：**M-P3-2 只是批次 0/1 的闸门**，它只保证「P3-10 防线 / P3-01 阶段定义 / P3-08 总账」三件就位，
> **不解除**主计划 §4.4 任务表中各任务**自身的依赖**。逐项启动结论（**可启动 / 有条件启动 / 不可启动**）与四项冻结契约见
> 主计划 **§4.4.2** 与 `docs/contract/P3-FREEZE.md`。
>
> | 任务 | 启动结论 |
> |---|---|
> | P3-02 锁稿/版本/失效传播 | ✅ **可启动** |
> | P3-03 三档与自由模式 | 🟡 **有条件启动**（可见行为须先补安装版证据；BC-003 新增边界需负责人签字） |
> | P3-04 本步需求与作品路线 | ✅ **可启动** |
> | P3-05 ImportAnchor 与 T1 输入登记 | ✅ **可启动** |
> | P3-09 原创工作台页面纵切 | ❌ **不可启动（完整任务）** —— 依赖 P3-02/03/04/05 四项未完成 |

| 里程碑 | 放行条件 | 实测 | 判定 |
|---|---|---|---|
| **M-P3-0** | 15 条画布用例全部实际执行且非 skip；既有失败已修复或正式登记；心跳噪声已隔离；复测报告明确「833 全绿」是否成立 | 15 条**全部实跑通过**（34 条断言记录 / PASS 34 / FAIL 0）；既有失败**已修复**（根因=本机探针过期，非用例过期/代码回归）；心跳噪声 **63 → 0**；全量 **`Ran 833 tests` / `OK (skipped=2)` / 0 失败** | ✅ **达成** |
| **M-P3-1** | Y1–Y18 总账落地且状态齐全；首批 5 张卡三区补齐且仍未签字；九阶段 schema 与 validator 定稿，fail-closed 与 skip/stale 语义通过用例 | 总账 + Toonflow 盘点 + **本轮补出 `SOURCE-LICENSE-MAP.md`**；首批 5 张仍「待签字 · 参考草案」（**0 张已签**）；九阶段 `S01..S09` 定稿，**40 tests / OK** | ✅ **达成** |
| **M-P3-2** | M-P3-0 与 M-P3-1 同时达成，方可派 P3-02/03/04/05/09 | 两项均达成 | ✅ **可派工**（**但见 §8.1 注**） |

### 8.2 逐任务结果

| 任务 | 结果 | 证据 |
|---|---|---|
| **P3-10** | ✅ 15 条全实跑；**12 条 T-B/T-C 占位 skip 已替换为真实执行**；归入 pytest 后 `195 passed / 2 skipped / 0 failed` | `docs/baseline/P3-10-canvas-regression.md` · `docs/baseline/P3-10-results.json` · `output/verification/2026-12-07_p310_pytest_v2.txt` |
| **P3-11** | ✅ 既有失败**已修复**；噪声 **63 → 0**；生产库 SHA256 `a596fe30…d52f` 逐字节未变 | `docs/baseline/P3-11-failure-analysis.md` · `docs/baseline/P3-11-retest.md` · `output/verification/2026-12-07_p311_fullsuite_v2.txt` |
| **P3-08** | ✅ 总账 + Toonflow 盘点已就位；**本轮补出 `docs/reference/SOURCE-LICENSE-MAP.md`**（原「待补」）；首批卡仍待签 | `docs/reference/SOURCE-LICENSE-MAP.md` · `docs/reference/YOKO-FEATURE-MAP.md` §2.1.6 |
| **P3-01** | ✅ 九阶段 schema 与 validator 定稿（40 tests / OK） | `config/film/stages/` · `platform/core/film_bridge/stages.py` · `docs/contract/STAGES.md` |

### 8.3 与派工单的一处**写范围偏离**（**显式记录，不静默改判据**）

> §2.5「交付物」原本写的是：T-C/T-B 装配 → **`toonflow/apps/web/**` 下新增装配目录**（由前端 owner 写）。
> **实际改为项目侧 `tests/canvas/`**，理由三条：

1. **上游 `AGENTS.md` 明令禁止在项目代码中新增测试模块**，且新建文件/目录必须**小驼峰** ——
   前端 owner 留下的 `toonflow/apps/web/p3-10/` 目录名带短横线，**本身已违反上游规范**。
2. **`CANVAS-CONTRACT.md` §6.5.4 第 5 条**明确：「本项目自建的回归集应落在**本项目侧**（`tests/`），**不回写 `toonflow/`**」。
3. §2.6 验收标准第 4 条要求 `toonflow/` fork 保持 clean —— 迁出后 fork **全量 clean**
   （强于「除装配目录外无改动」），**P1 基线与 P6-05 升级回归**门禁更稳。

**代价与限制**（已登记在 `P3-10-canvas-regression.md` §5）：装配用**语义等价复刻**的自定义 TestNode
（非真实 UMD 节点插件，因上游 `nodeSkeleton.vue` 是 SFC、bun 打包器不解析）；
**RC-13 只覆盖离线可判部分**（`git apply -R --check`），stock 侧逐字节比对需联网取包。

### 8.4 尚未闭环 / 需负责人决定

| # | 事项 | 状态 |
|---|---|---|
| 1 | **P5-10**「有意差异」清单的签字版 | 待负责人（P5 阶段） |
| 2 | **P6 发布范围** | 待负责人 |
| 3 | **P7 是否启动桌面端** | 待负责人 |
| 4 | 首批 5 张行为卡**签字** | 待负责人（**当前 0 张已签**，主控不得代签） |
