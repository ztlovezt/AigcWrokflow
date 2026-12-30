# 洋子「候选板」与「剧本 OCR 工作区」调研结论（2026-12-20 第十一轮）

> 取证对象：本机 `local.aiStudio.yoko`（`resources/app/bun/index.js` 服务端 + `resources/app/views/mainview/assets/yokoWorkspaceCache-BtSkwIwF.js` 前端）。
> 方法：/craft-anything 静态取证（deep 模式），证据 id 见文末。
> 目的：回答负责人「这两个功能到底是什么、怎么用、值不值得做、怎么接进九阶段」。

---

## 〇、一句话结论

- **候选板（candidateBoard）** = **画布待选区**：把「还没被任何资产槽位采用的图片候选」集中放到画布上，供人挑。它不是数据库功能，是**画布上的一种图片状态标记**（`candidate.onCandidateBoard`），配合 `slotFromImage` 反向把候选转成资产。
- **剧本 OCR 工作区（localProjectScan / assets/migrate）** = **已有剧本/资产的导入与盘点流水线**：扫描一个文件夹 → 抽出可读剧本文字（扫描件列入待 OCR）→ 盘出图片候选 → 视觉匹配到资产槽位 → 把候选登记进项目的 `state.localProjectScan`。
- 两者共同点：**都以「项目工作区状态」为中心**（`state.assets / state.slots / state.candidates / state.localProjectScan`），不是独立数据库。**这决定了我方不能照抄它们的表结构，而应复用我方已有的画布资产与平台资产库。**

---

## 一、功能清单

### 1.1 候选板（画布待选区）

| # | 功能 | 服务端契约 / 字段 | 说明 |
|---|---|---|---|
| 1 | 单张放入待选区 | `candidateBoard {ids:[...], visible:true}` | 前端「放到待选区」/「移出待选区」按钮，映射到 `visible` |
| 2 | 批量放入待选区 | 同上，`ids` 上限 50000 | 资产库「**全部待选图上画布**」按钮，只选 `!onCandidateBoard` 的候选 |
| 3 | 打开待选区视图 | 前端 `emit('candidateBoard')` | 资产库「**查看画布待选区**」按钮（仅当存在已在待选区的候选时显示） |
| 4 | 候选 → 资产 | `slotFromImage {id, candidateId, label, kind, scenes[]}` | 服务端写 `candidate.suggestedSlotId` / `manualSlotId`；槽位无 `currentCandidateId` 时设 `preferredCandidateId` |
| 5 | 回收站 | `candidateTrash {id, trashed}` / `assetTrash {slotIds[], candidateIds[], trashed}` | 资产库「回收站 · N」「撤销删除」 |
| 6 | 并发保护 | 所有写操作带 `state.revision` | revision 不匹配 ⇒ 拒绝（「图片候选已变化，请刷新后重试」） |
| 7 | 一致性校验 | `visible=true` 且候选已 `trashedAt` ⇒ 拒绝 | 回收站里的图不能再进待选区 |

**关键语义**：`state.candidates[]` 里一条候选同时可能带 `suggestedSlotId`（自动匹配到的槽位）、`manualSlotId`（人工指定的槽位）、`onCandidateBoard`（是否在画布待选区）。左栏「**未归属原图**」= 既无 `suggestedSlotId`、也未被任何槽位 `currentCandidateId/preferredCandidateId` 采用的候选。

### 1.2 剧本 OCR / 扫描已有剧本·资产

**端点（`bun/index.js` 注册表）**

| 端点 | 方法 | 作用 |
|---|---|---|
| `/api/yoko/assets/migrate` | POST | 启动扫描/迁移（长任务） |
| `/api/yoko/assets/migrationStatus` | GET | 「读取已有剧本与资产扫描进度和缺项，**不启动模型或重新扫描**」 |
| `/api/yoko/assets/migrationCancel` | POST | 取消 |
| `/api/yoko/assets/migrationResume` | POST | 续跑（断点恢复） |
| `/api/yoko/assets/scriptPreview` | GET | 按 `sourceSha256` 预览剧本内容 |
| `/api/yoko/assets/sync` | POST | 画布 ↔ 资产库同步 |
| `/api/yoko/assetPrompt` | PUT | 改槽位提示词（带 `expectedRevision` + `expectedPromptVersion`） |
| `/api/yoko/assetRequirements` | POST | 登记资产需求（系列/单集） |

**`yokoAssets` 模块的完整能力清单**（服务端导出，可直接对照我方缺口）：
`migrateLocalProject` / `migrationStatus` / `cancelLocalMigration` / `resumeLocalMigration` / `localScanProgress` / `previewLocalScript` / `addManualScript` / `rematchLocalImages` / `importAssetInventory` / `executeAssetTool` / `nativeAssetTools` / `prepareLiraFromScreenplay` / `ensureImportedLiraDraft` / `registerRequirements` / `registerSeriesRequirements` / `requirementsFromDraft` / `normalizeAssetRequirements` / `changeLatestProject` / `returnImage`。

**扫描流水线（实现语义）**
1. 遍历工作区/选定目录 → 候选剧本文件，按 `score / modifiedAt / bytes` 排序，**上限 200**。
2. 逐文件调 `VY1(managementDirectory, path)` → 返回 `{script, ocr}`：
   - **可读剧本直接提取文字**；
   - **扫描件（pdf/图片）列入待 OCR**（不在本地跑 OCR，交给模型）。
3. 剧本文件与 OCR 文档分别写入 `state.localProjectScan.scripts[]` / `.ocrDocuments[]`，**按 `sourceSha256` 去重**；`manuallyChosen` 的项在重扫时**保留不被覆盖**（人工优先）。
4. 图片：先按内容去重 → 再按**编号和名称匹配**文件与图片 → 产出 `imageSources[{candidateId,path}]`、`imageFileMatches[]`。
5. **视觉匹配**（用户主动触发，才把图片发给模型）：产出 `imageAnalyses[{candidateId, matchedSlotId, viewType, kind, scenes[]}]` 与 `imageCandidateIds[]`。
6. 进度：`imageAnalysisProgress{status: running|completed|failed|cancelled, analyzed, total, message}`。

**视觉匹配的分类口径**（前端据此显示候选标签）：
- `viewType=turnaround` ⇒ **三视图候选**（角色卡）
- `viewType=emptyScene` ⇒ **空景候选**（无人场景）
- `kind=shotFrame` 或路径含「分镜图/storyboard」⇒ **分镜参考 · 待确认**
- 其余 ⇒ **视觉匹配 · 待确认**

**资产表与批量导入**：`assetTables[]`（CSV/Excel 等资产表）、`assetFiles[]`、`seriesSources[]`、`warnings[]`；资产表可批量登记（`importAssetInventory`）。

---

## 二、关键交互

### 2.1 候选板

| 交互 | 触发点 | 反馈 |
|---|---|---|
| 放入/移出待选区 | 资产库「可替换图片」列表每张图下方的按钮（文案随状态切换：「放到待选区」/「移出待选区」） | 该候选的 `onCandidateBoard` 翻转；画布上出现/消失该图 |
| 批量上画布 | 资产库工具条「全部待选图上画布」 | 把所有未占用的候选批量置 `visible=true` |
| 查看待选区 | 资产库工具条「查看画布待选区」（仅当已有候选在待选区时可用） | 切到画布待选视图 |
| 选为当前基准 | 候选图旁的「✓ 当前基准」/「换成这张图」 | 槽位 `currentCandidateId` 改写 |
| 撤销 | 工具条「撤销删除」 | 取消回收站标记 |

### 2.2 剧本 OCR 工作区

| 交互 | 触发点 | 反馈 |
|---|---|---|
| 扫描 / 追加文件夹 | 资产库工具条「扫描 / 追加文件夹」 | 扫描当前工作文件夹或选择新文件夹 |
| 重新选择剧本 / OCR | 「重新选择剧本 / OCR」 | 打开多剧本选择与 OCR 处理 |
| 重扫当前工作文件夹 | 脚本选择器内「重扫当前工作文件夹」 | 重新盘点（保留人工选择项） |
| 重新匹配已导入图片 | 「重新匹配已导入图片」 | 只重跑视觉匹配，不重扫 |
| 选择其他文件夹 | 脚本选择器内「选择其他文件夹」 | 切换扫描源 |
| 视觉匹配 / 继续未完成图片 | 资产库工具条（有 `imageCandidateIds` 且 05 已完成时出现） | 启动/续跑匹配 |
| 停止视觉匹配 | 进度区「停止视觉匹配」 | `migrationCancel` |
| 查看全部原图候选 | 进度区「查看全部原图候选」 | 左栏切到「全部原图 / 候选」 |
| 导入 JSON / Excel 清单 | 工具条 | 批量登记资产与图片引用（原件存入项目） |
| 打开资产文件夹 | 工具条 | 系统文件管理器 |

---

## 三、信息结构

### 3.1 洋子的项目工作区状态（`state`）

```
state = {
  settings: { stage },                    // 当前阶段 01..09
  workflow: {
    completed: { "05": {path, sha256, ...} },   // 各阶段已采用产物（05 = 正式剧本）
    conclusion: { outcome, screenplaySha256 },
    navigationNotice: { id },
  },
  slots: [                              // 资产槽位（角色/场景/道具/分镜）
    { id, kind, label, scenes[], stateId, prompt, promptVersion,
      promptOverride, history[],
      currentCandidateId, preferredCandidateId },
  ],
  candidates: [                         // 图片候选
    { id, kind, label, path, sourceNodeId, createdAt, trashedAt,
      suggestedSlotId, manualSlotId, onCandidateBoard },
  ],
  localProjectScan: {
    scripts:        [{ sourcePath, sourceSha256, title, manuallyChosen }],
    ocrDocuments:   [{ sourcePath, sourceSha256, title, manuallyChosen }],
    selectedScript: { sourceSha256 },
    imageSources:   [{ candidateId, path }],
    imageAnalyses:  [{ candidateId, matchedSlotId, viewType, kind, scenes[] }],
    imageCandidateIds: [],
    imageFileMatches: [],
    imageAnalysisProgress: { status, analyzed, total, message },
    assetTables: [], assetFiles: [], seriesSources: [], warnings: [],
  },
}
```

**落盘位置**：全部在**项目工作区目录**内（洋子的 `managementDirectory`），前端通过 `state.revision` 做乐观并发。

### 3.2 与我方现状的对照

| 概念 | 洋子 | 我方 | 差距 |
|---|---|---|---|
| 资产槽位 | `state.slots[]` | 画布节点 `data.assetSlotId/assetKind/assetStateId`（10 个节点） | ✅ 已有等价物，且**更贴近画布** |
| 图片候选 | `state.candidates[]` | 画布节点 `outputs.image.value.url` + 平台 `AssetRevision` | ✅ 两边都有，但**未打通**（上一轮已打通同步） |
| 候选板 | `candidate.onCandidateBoard` | **无** | ❌ 缺 |
| 候选→资产 | `slotFromImage` | 无直接等价（我方人工在画布上建节点） | ⚠️ 语义不同：我方是「人在画布上建槽位」，洋子是「图变成槽位」 |
| 剧本扫描/OCR | `localProjectScan` + 5 个 migrate 端点 | **无**；我方 S01–S05 产物由平台 `StageArtifact` 管理 | ❌ 缺（详见 §五） |

---

## 四、与九阶段工作流的关联

### 4.1 洋子的阶段键与耦合点

| 阶段 | 键 | 与候选板/OCR 的关系 |
|---|---|---|
| 01 故事方向 | `01` | 无直接关系 |
| 02 角色圣经 | `02` | 无直接关系（角色卡内容来源） |
| 03 世界观 | `03` | 无直接关系 |
| 04 分镜大纲 | `04` | 无直接关系 |
| **05 正式剧本** | `05` | **唯一硬耦合点**。`workflow.completed['05']` 带 `path` + `sha256`；`workflow.conclusion.screenplaySha256` 与之比对判断剧本是否被改过 |
| 06 剧本压力测试 | `06` | 无直接关系 |
| **07 图像资产（LIRA）** | `07` | **候选板的主场**。`slots[]` 与 `candidates[]` 都是 07 的产物；「从本集剧本整理 LIRA」建立角色/场景/道具卡 |
| 08 ACTING | `08` | 消费 07 的资产（我方平台上还有 D10 锁定门禁） |
| 09 正式成片 | `09` | 消费 07/08 产物 |

**关键链条（洋子原文口径）**：
- 扫描登记剧本 ⇒ 「迁移剧本：{0} · **已登记 05**，当前可在 **07 LIRA** 打磨」
- 有候选剧本但 05 未确认 ⇒ 「剧本已就绪，点击『从本集剧本整理 LIRA』建立角色、场景和道具卡」
- 「**多剧本选择、OCR 和视觉匹配请从首页『已有资产 / 剧本迁移继续做』进入**」—— 也就是说：**OCR/多剧本选择不在资产库弹窗里做，而在首页的独立入口做**。

### 4.2 入口分布

| 入口 | 位置 | 内容 |
|---|---|---|
| 工作台快捷入口 | 洋子顶栏 | 「资产库 · N」（有 `state.slots` 时）/「扫描已有剧本/资产 · N」（有 `localProjectScan` 时）⇒ emit `showAssets` |
| 首页入口 | 洋子首页 | 「已有资产 / 剧本迁移继续做」⇒ 多剧本选择 + OCR + 视觉匹配 |
| 画布顶栏 | 资产画布模式 | 「本剧资产 · LIRA生图」 |

---

## 五、可落地实现建议

### 5.1 建议做（高价值、低风险）

| 建议 | 落点 | 理由 |
|---|---|---|
| **A. 候选板（画布待选区）** | 我方画布节点加 `data.onCandidateBoard` 标记；资产库弹窗加「放到待选区 / 移出待选区」「全部待选图上画布」「查看画布待选区」三个动作 | 我方已有画布资产节点与缩略图，**只差一个布尔标记**；价值明确：把「扫进来的图但还没决定归属的」集中起来，是 S07 之后人工整理的刚需 |
| **B. 资产库「未归属原图」分类** | 复用我方 `canvasAssets.ts`：未被任何 `assetId` 引用、且不在待选区的图 | 与候选板配套；洋子已有同口径分类，我方画布里确实存在这种图 |
| **C. 「全部待选图上画布」的批量动作** | 批量把候选节点标记为待选区 | 一次操作替代逐张点 |
| **D. 视觉匹配的四类标签** | 三视图候选 / 空景候选 / 分镜参考·待确认 / 视觉匹配·待确认 | 我方已有 `assetKind`，可按文件名/编号启发式给候选打标，**不需要真的调模型** |

### 5.2 建议**暂不做**（成本高、收益依赖前置条件）

| 建议 | 不做的理由 |
|---|---|
| **E. 真正的 OCR（扫描件转文字）** | 洋子把扫描件丢给**模型**做 OCR；我方平台已有 S01–S05 的文本产出链路，引入本地 OCR 只会造出第二套剧本事实源。若要做，应复用平台 `StageArtifact`，而不是另开一条 |
| **F. 视觉匹配（把图发给模型判定归属）** | 依赖多模态模型调用 + 逐图匹配 + 人工复核，成本高；我方当前的资产归属是**人工在画布上直接建节点**（`assetSlotId`），路径更短。若要做，建议先做 D 的**规则打标**（文件名/编号启发式），不够再升级 |
| **G. 多剧本选择 + 剧集/分集管理（`episodes`）** | 我方九阶段是**单集线性**流程，没有分集概念；引入会与平台阶段链冲突 |
| **H. 资产表批量导入（CSV/Excel）** | 我方资产来自画布节点，批量导入会造出「不经画布」的资产 —— 这正是上一轮「资产库与画布毫无关联」的根源 |
| **I. 回收站 / 撤销删除 / 回收站计数** | 我方资产节点在画布上有自己的删除语义；再套一层回收站会产生两套删除口径 |

### 5.3 与我方九阶段的挂接建议

| 阶段 | 建议挂接 |
|---|---|
| 05 正式剧本 | 若将来支持「导入已有剧本」，落点应是**平台的 S05 产物 + 锁稿链**（我方已有 `workbench/adopt` 的证据链），**不要**另建 `localProjectScan` 那样的第二份剧本事实源 |
| 07 图像资产 | **候选板的挂接点**。洋子的候选板本质是「07 阶段的待分配图片区」，我方对应「画布上已出图但尚未归入 `assetSlotId` 的节点」 |
| 08 ACTING | 候选板里的图若被采用 ⇒ 走我方已实现���「同步画布资产到资产库 → 人工确认 → 选用 → 锁定清单」，然后 S08 才放行 |

---

## 六、我方落地实现（2026-12-20 第十二轮，负责人采纳 §5.1 四项）

### 6.1 落地结果

| 采纳项 | 实现位置 | 说明 |
|---|---|---|
| **① 候选板** | 画布节点 `data.onCandidateBoard`（洋子同名语义） | 标记写在**画布节点**上 —— 画布是我方唯一事实源，画布保存自然带它 |
| **②「未归属原图」分类** | 资产库弹窗左栏新增两个分类 | 「未归属原图」= 不是资产的图；「画布待选区」= 带标记的节点 |
| **③「全部待选图上画布」** | 资产库弹窗工具条 | 批量把未归属原图变成画布节点并打标记；同图不重复建 |
| **④ 四类视觉匹配标签** | `classifyCandidate()`（文件名规则打标） | 三视图候选 / 空景候选 / 分镜参考·待确认 / 视觉匹配·待确认 |

### 6.2 关键架构决策：标记的**唯一写入路径在画布内核**

画布保存是「整份覆盖 + 500ms 防抖」，**服务端直改 `画布*.json` 会被画布内核的自动保存覆盖回去**。
所以：

```
读：POST /api/workspaces/assetCandidates   （服务端只读磁盘画布，算候选与待选区）
写：画布内核 addCandidateNodes / removeFromBoard （建节点、打/摘标记）
```

服务端接口因此被刻意做成**只读** —— 最初写了一版带写动作的接口，
实测会被自动保存覆盖，果断删掉（不留下两套写路径）。

### 6.3 归属判定（口径）

```
未归属原图 = 工作区里的图 − 资产节点引用的图 − 画布待选区节点引用的图
画布待选区 = 带 data.onCandidateBoard 的画布节点
```

**移出待选区的图仍算「未归属原图」** —— 它在画布上只是张普通图，没归入任何资产槽位，
所以还能再放回待选区（闭环），而不是消失在资产库视野之外。
（第一版按「画布是否引用」判定，导致移出待选区的图在资产库里无处可见，已修正。）

### 6.4 与既有资产链路的隔离（关联验证）

候选节点建的是 `remote-imageNode`，**不带 `assetKind` / `assetSlotId`**：

- `readCanvasAssets()` 依赖 `data.assetKind` 判定资产 ⇒ 候选节点**不会**进入资产库列表；
- 「同步画布资产到资产库」同样走 `readCanvasAssets` ⇒ 候选节点**不会**被误登记到平台；
- 实测：3 个候选节点在画布上时，资产库仍是 **10 项**（`counts.all=10`），零污染。

### 6.5 四类标签的规则打标与其天花板

规则（`classifyCandidate`，纯文件名匹配，不调模型）：

| 命中 | 标签 |
|---|---|
| `三视图` / `设定图` / `角色卡` / `turnaround` | 三视图候选 |
| `空景` / `无人` / `场景图` / `empty[-_]?scene` | 空景候选 |
| `分镜图` / `storyboard` / `镜头` / `shot[-_]?board` | 分镜参考 · 待确认 |
| 其余 | 视觉匹配 · 待确认 |

**天花板（如实说明）**：洋子的分类依据是**视觉内容**（模型判定 turnaround/emptyScene）；
我方规则只看文件名 ⇒ 命名规范的图能分对，**哈希命名的图一律落进「视觉匹配 · 待确认」**。
当前 `liantiao01` 的候选全是哈希文件名，所以三类都判不出来 —— 这是规则打标的固有上限，
不是 bug。要进一步提升只能上多模态模型（§5.2 的 F，当前明确不做）。

### 6.6 已验证行为（浏览器 + 磁盘 + 接口三方交叉）

| 场景 | 结果 |
|---|---|
| 「放到待选区」单张 | 新建节点 + 打标记，落盘 `画布1.json` 带 `onCandidateBoard` + `class=canvasCandidateNode` |
| 「全部待选图上画布」 | 3 张全部上画布；节点 10 → 13；未归属 3 → 0；待选区 0 → 3 |
| 「移出待选区」 | 待选区 3 → 2；**节点保留**（13 个不变，只摘标记 + 去虚线框）；该图回到「未归属原图」 |
| 再次「放到待选区」（同一张） | **不新建节点**（仍 13 个），只补标记；待选区 2 → 3 |
| 画布视觉标识 | 待选区节点显示**蓝色虚线框**；移出后虚线框消失 |
| 弹窗数据新鲜度 | 弹窗每次打开都重读；候选板操作后先 `flushSave` 落盘再刷新面板 |
| 资产库隔离 | 3 个候选节点在画布上时，资产库仍 10 项，未污染 |

---

## 七、证据

| 证据 id | 内容 |
|---|---|
| `ev_e64507c51bdb1959216c3e53c022e44218e2b868586489fec8c42c7325f006ac` | `yokoWorkspaceCache-BtSkwIwF.js` 第 15 行：资产库弹窗、候选板 UI、`localProjectScan` 状态、阶段耦合文案 |
| `ev_983774d711fe33ad44442742d3dc2c4d4b6501895bb991e9a2e170023218ae3f` | `bun/index.js`：候选板 zod 操作表、扫描实现、`assets/migrate` 等端点、`yokoAssets` 能力清单 |
| `ev_c545ccbbf078d874eb3e8bc38ea1e9167468ae0218f0b76d8d217afdf6c37763` | 前几轮取证（媒体池/镜头表/资产库弹窗的字段契约） |
