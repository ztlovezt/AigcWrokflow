# P1 前端页面与画布能力基线 · 可查看演示记录

> **任务**：P1-03 Server 启动、P1-04 前端页面、P1-07 画布能力基线（typed edges）的实机查看与功能展示
> **执行**：主控 agent（2026-12-05 00:20–01:05，Asia/Shanghai）
> **结论**：**三项均通过** —— 后端正常启动、前端页面可正常打开与操作、画布 typed edges 判据在**真实运行的应用**中复现
> **复现脚本**：`docs/baseline/_p1_demo.mjs`（全流程走查）、`_p1_reject.mjs`（类型拒绝 A/B）、`_p1_inspect.mjs` / `_p1_load.mjs`（运行时取证）

---

## 0. 结论先行

| 项 | 状态 | 实测证据 |
|---|---|---|
| **Server 启动** | ✅ 通过 | `127.0.0.1:3000` LISTEN，PID 31724；`/api/assets/list` → 200；`/api/ai/models` → 200 |
| **前端页面** | ✅ 通过 | 登录页 → 首页 → 目录浏览器 → 工作区全链路可操作，截图 5 张 |
| **画布能力基线** | ✅ 通过 | 4 节点 / 2 边 / 8 端口（带真实 id 与 dataType）渲染；**类型不兼容连线被拒绝**、**类型兼容连线放行**，与 P1-07 的 D17 **A 档**结论一致 |

**本轮同时修正了 P1-07 的一处取证口径问题**（见 §5），并**新增一条对 P2 至关重要的实测事实**（见 §6）。

---

## 1. Server 启动（P1-03）

### 1.1 启动方式

```powershell
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$env:PATH = "$root\.tools\bun-1.4.5;$env:PATH"      # 必须前置 bun 1.4.5
Set-Location "$root\toonflow"
Start-Process -FilePath "$root\.tools\bun-1.4.5\bun.exe" `
              -ArgumentList 'run','start:server' -WorkingDirectory "$root\toonflow" -WindowStyle Hidden
```

> **为什么用 `Start-Process` 而非后台作业**：harness 的后台作业在 turn 结束/上下文回收时会**收割整棵进程树**（此前 `pwsh-beea6c470888448e` 的 PID 41032 即因此消失，非 server 自身崩溃）。`Start-Process` 创建独立进程树，不受该机制影响。

### 1.2 实测输出

```
LocalAddress LocalPort OwningProcess  State
------------ --------- -----------  ------
127.0.0.1         3000         31724 Listen
```

```
GET /api/assets/list -> 200 {"code":200,"data":{"entries":[]},"message":"成功"}
GET /api/ai/models   -> 200 {"code":200,"data":[],"message":"成功"}
```

**监听地址为 `127.0.0.1` 而非 `0.0.0.0`** —— P1-03 的 loopback 加固（commit `246d1fcd`）在真实启动中生效。

---

## 2. 前端页面走查（P1-04）

### 2.1 完整路径

```
/  →  #/hello（登录页，图形验证码登录门）
   →  点「稍后配置」（上游提供的合法入口）
   →  #/home（首页：项目 / 探索 / 素材库 / 插件市场 / 白模预演）
   →  点「打开已有项目」→ 应用内目录浏览器（native:false，走自建浏览器）
   →  进入 myProject → 选「选择此目录」
   →  #/workspace（工作区：左侧画布列表 + 中部 VueFlow 画布 + 右侧 Agent 对话面板）
```

### 2.2 截图索引

| 文件 | 内容 |
|---|---|
| `_shot_01_hello.png` | 登录页：登录/注册表单、图形验证码、配置第三方模型/稍后配置、设备互联入口 |
| `_shot_02_home.png` | 首页：顶部导航（首页/项目/探索/素材库/插件市场/白模预演/更多）、工作目录选择、项目卡片区 |
| `_shot_03_picker.png` | 目录浏览器：服务器工作区 / myProject，可见 `p1TypedEdges.json` |
| `_shot_04_workspace.png` | 工作区全貌：画布 + 4 节点 + 2 边 + 右侧 Agent 面板 + 底部画布工具条 |
| `_shot_08_reject_string_to_image_dragging.png` | **类型不兼容**拖拽中：目标端口红 ✕ |
| `_shot_09_allow_string_to_multi_dragging.png` | **类型兼容**拖拽中：目标端口蓝色高亮 |

### 2.3 登录门实证

登录页真实存在**手机号/邮箱 + 密码 + 图形验证码**。这印证了 P1-04 登记的 **N7 未覆盖项**（「应用装配层未端到端验证 —— 登录门 + 图形验证码」）：**本轮同样无法无人值守进入应用本体**，故采用上游自带的「稍后配置」入口进入，不绕过验证码、不改认证逻辑。

> **注**：`/api/workspaces/selectDirectory` 在本机返回 `{"native":false}`，因此走应用内自建的目录浏览器（`workspacePicker.vue`），而非原生系统选择器 —— 这也是能脚本化走查的前提。

---

## 3. 画布能力基线（P1-07）

### 3.1 演示画布

`toonflow/data/workspaces/myProject/p1TypedEdges.json`，4 节点 / 2 边，全部使用**上游真实节点类型**与**真实端口定义**：

| 节点 id | type | 端口（id · type · dataType） |
|---|---|---|
| `text1` | `remote-textNode` | in · target · VIDEO/IMAGE/STRING/FILE　／　text · source · STRING |
| `imgGen1` | `remote-imageGenerationNode` | in · target · IMAGE/STRING　／　image · source · IMAGE |
| `img1` | `remote-imageNode` | in · target · IMAGE　／　image · source · IMAGE |
| `text2` | `remote-textNode` | 同 `text1`（作为类型不兼容演示源） |

边：`text1.text → imgGen1.in`（STRING ⊂ IMAGE|STRING ✅）、`imgGen1.image → img1.in`（IMAGE ⊂ IMAGE ✅）

### 3.2 渲染实测

```
nodes: 4 | edges: 2 | handles: 8
nodeIds: ["text1","imgGen1","img1","text2"]
```

端口 DOM 实测（真实 id 与类型标注）：

```html
<div data-handleid="in"    data-handlepos="left"  class="vue-flow__handle vue-flow__handle-left vue-flow__handle-in  … target … nodeHandle connected"
     title="来源图片 · IMAGE" aria-label="来源图片 · IMAGE"></div>
<div data-handleid="image" data-handlepos="right" class="vue-flow__handle vue-flow__handle-right vue-flow__handle-image … source … nodeHandle"
     title="图片输出 · IMAGE" aria-label="图片输出 · IMAGE"></div>
<div data-handleid="text"  data-handlepos="right" class="vue-flow__handle vue-flow__handle-right vue-flow__handle-text … source … nodeHandle"
     title="视频、图片、文本、文件输入 · VIDEO / IMAGE / STRING / FILE"></div>
```

> **端口 `title` / `aria-label` 直接标注 `dataType`** —— 这是 typed edges 在 UI 层的直接呈现，也是 P1-07 契约「类型信息在节点端口而非边上」的可视证据。
> `connected` 类只出现在已连线的端口上。

### 3.3 类型判定 A/B 实测（核心）

| 用例 | 连线 | 拖拽中 `vue-flow__handle-valid` | 释放后边数 | 判定 |
|---|---|---|---|---|
| ① | `text2.text` (STRING) → `img1.in` (IMAGE) | **0**（目标端口显示**红 ✕**） | 2 → 2（**delta 0**） | ✅ **不兼容被拒绝，不生成边** |
| ② | `text1.text` (STRING) → `imgGen1.in` (IMAGE\|STRING) | **1**（目标端口**蓝色高亮**） | 2 → 2 | ✅ **兼容放行**；未新增因该边已存在（**写侧去重**，符合契约） |

**结论：P1-07 的 D17「A 档 —— 满足要求，无需另选型」在真实运行的应用中成立，且本轮补上了「应用装配层」的实测缺口。**

---

## 4. 一处必须澄清的坑（避免复盘误判）

### 4.1 现象

若画布 JSON 里的 `type` 写成上游节点**裸名**（`textNode`），而不是宿主注册的 **`remote-textNode`**：

- 节点渲染为 `vue-flow__node-default`（VueFlow 默认节点），只显示 `data.label`；
- 端口退化为 VueFlow 默认的 top/bottom，**`id` 为字面量 `null`**（class `vue-flow__handle-null`）；
- 新建边的 `sourceHandle` / `targetHandle` 全部写成 `null`；
- 类型判定因**找不到端口**而无法执行 → 表现为「任意类型都能连」。

### 4.2 根因

- `apps/web/src/pages/workspace/panels/canvas/index.vue` L1402：`const nodeType = \`remote-${name}\`;` —— 宿主把远程节点组件注册在 **`remote-<name>`** 键下；
- L1467：`nodeOptions.value = enabledNodes.map(node => ({ type: \`remote-${node.name}\`, label: node.displayName }))`；
- `components/remoteNode.vue` 用 `remoteNode` 包装器渲染真实组件，并 `:handles="node.data.handles"` 传给骨架 —— 故 `data.handles` 里的 id/dataType 必须齐备。

### 4.3 对本项目的影响（**重要**）

> **P2 及以后凡是自己写画布 JSON（如从平台侧生成 ShotPackage → 画布），`type` 必须是 `remote-<name>`，否则 typed edges 静默失效（表现为「能连但无类型约束」）。**

已把该约定补入 `docs/architecture/CANVAS-CONTRACT.md` 的风险登记（见 §6）。

---

## 5. 对 P1-07 取证口径的修正

| 原结论 | 本轮复核 | 说明 |
|---|---|---|
| 「`isValidConnection` 是 VueFlow 原生 API，stock 包里本就有 37 处 → 不能证明补丁生效」 | ✅ **成立** | 本轮实测确认：`isValidConnection` 确实由**上游补丁**改造（补丁新增 `createHandleIndex` / `activeHandleDrags` / `showConnectionIndicator`，并移除 stock 的 `isConnectionValid(isInsideConnectionRadius, isHandleValid)`），stock 命中 37 处不能作为证据 —— 前端 owner 的更正正确 |
| 「STRING→IMAGE 不生成边、目标端口不亮 valid」 | ✅ **成立，且本轮在真实运行的应用中复现** | 见 §3.3；此前为隔离页实测，本轮补上装配层 |
| 「端口判定按 `dataType` 不按 `id`」 | ✅ **成立** | 端口 `title` 标注类型；STRING→IMAGE 拒绝、STRING→IMAGE\|STRING 放行 |
| 「写侧 `connectNodes` 去重」 | ✅ **成立** | 用例②兼容放行但未新增边 |

**无需修改 P1-07 的 D17 结论。**

---

## 6. 新增实测事实（须进入 P2 约束）

| # | 事实 | 影响 |
|---|---|---|
| **F-1** | 画布节点 `type` 必须是 `remote-<name>`；写成裸名会**静默退化**为 VueFlow 默认节点（端口无 id、类型判定失效、边丢失端口绑定） | **P2-01 ShotPackage → 画布映射的强制字段校验项**；建议在 `docs/contract/SHOT-PACKAGE.md` 中把 `node.type` 的取值域显式定义为 `remote-*` |
| **F-2** | 上游节点组件为**运行时动态加载的 UMD**（`/api/nodes/files?name=<type>`），画布打开时按需加载；组件未就绪时先渲染骨架 | P2 造画布后**必须等组件加载完成**再断言 typed edges 行为，否则会读到默认节点的假象 |
| **F-3** | `data.handles` 是类型判定的唯一真源；宿主会把它同步回 `node.data.handles`（`nodeSkeleton.vue` L696），故画布文件里的 `handles` 必须**完整且与节点自身声明一致** | P2 写画布时不能只写 `data.handles` 而不同步节点插件定义 |

---

## 7. 复现步骤

```powershell
# 0) 环境前置
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$env:PATH = "$root\.tools\bun-1.4.5;$env:PATH"

# 1) 启动 server（独立进程树，不受 harness 作业收割影响）
Set-Location "$root\toonflow"
Start-Process -FilePath "$root\.tools\bun-1.4.5\bun.exe" -ArgumentList 'run','start:server' -WorkingDirectory "$root\toonflow" -WindowStyle Hidden

# 2) 全流程走查 + 截图
node "$root\docs\baseline\_p1_demo.mjs"

# 3) 类型拒绝 A/B 验证
node "$root\docs\baseline\_p1_reject.mjs"
```

> **注意**：`_p1_demo.mjs` 依赖 `toonflow/data/workspaces/myProject/p1TypedEdges.json` 存在（演示画布）。删除后重新运行会走「创建空画布」路径。
> 演示画布位于 `data/` 目录（上游 `.gitignore` 已忽略），**不进入 fork 跟踪范围**，不影响 `git status`。

---

## 8. 清理与状态

| 项 | 状态 |
|---|---|
| headless Chrome 进程 | 每次脚本结束即 `browser.close()` 并删除临时 profile；无残留 |
| 后台作业 | 未使用（改用 `Start-Process` 分离进程） |
| 3000 server | **保持运行**，PID 31724，`127.0.0.1:3000` |
| fork 工作树 | clean（`data/` 不入跟踪） |
| 其他端口 | 8000 Django、8188 ComfyUI 未受影响 |
