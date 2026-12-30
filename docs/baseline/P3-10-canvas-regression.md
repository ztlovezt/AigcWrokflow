# P3-10 · 画布回归防线（写路径 13 条 + UI 拖拽 2 条 + 文件指纹 3 条）

> **任务**：P3-10（P2 遗留 L-1）—— 为画布**写路径 13 条**与 **UI 拖拽 2 条**补齐回归防线，
> 并纳入平台全量测试；**环境缺失不得降级为 skip**。
> **owner**：集成与测试 owner（主控代写，2026-12-07）。
> **编号出处**：`docs/architecture/CANVAS-CONTRACT.md` §6.5 —— **不得自生编号**。
> **结论**：**15 条全部实跑通过**（机器结果 **34 条断言记录 / PASS 34 / FAIL 0**）；
> 已归入 `pytest`，**一条命令**跑通，**不再处于 skip 状态**。

---

## 0. 结论速览

| 项 | 内容 |
|---|---|
| 覆盖 | **写路径 13 条**（T-C）+ **UI 拖拽 2 条**（T-B）+ **文件指纹 3 条**（RC-13/14/15） |
| 实跑结果 | **34 条断言记录 / PASS 34 / FAIL 0**（`docs/baseline/P3-10-results.json`） |
| 归入测试集 | `platform/core/film_bridge/tests/test_canvas_browser_regression.py`（**新增独立文件**） |
| 一条命令 | `cd platform && python -m pytest core/film_bridge/tests -v` → **195 passed / 2 skipped / 0 failed** |
| 既有占位 skip | **12 条 T-B/T-C 占位 skip 已全部替换为真实执行**（既有文件里只改 skip 动作，未动任何既有断言） |
| fork 状态 | `toonflow/` **clean**（装配迁至项目侧 `tests/canvas/`） |
| 契约文件 | `docs/architecture/CANVAS-CONTRACT.md` **一字未改** |
| 生产库 | `platform/db.sqlite3` SHA256 `a596fe30…d52f` —— 与 P2 基线**逐字节一致**（零污染） |

---

## 1. 15 条用例的编号与断言对照

> 编号**全部取自** `CANVAS-CONTRACT.md` §6.5（本表不新造编号）。

### 1.1 T-C —— 真实浏览器写路径（13 条）

| 编号 | 断言锚点 | 实测证据 | 结果 |
|---|---|---|---|
| **RT-14** | 端口集合收缩 → 指向它的边被 `removeEdges` 剪除 | 边数 `1 → 0`；端口集合 `[{in, target, STRING,IMAGE}] → []` | PASS |
| **RT-17** | 落库边字段**恰为** 5 个 | `['id','source','sourceHandle','target','targetHandle']` | PASS |
| **RT-18** | 写侧同端点去重（复用边 id、仅 1 条）；读侧保留重复边、顺序不变 | 写侧 `edgeCount=1` 且两次返回**同一 id**；读侧 `getTargetSources` 返回 **2** 项 | PASS |
| **RQ-09** | 写操作返回结构（9 个写操作各一条） | `addNode{node:{id,label,type,position}}` · `connectNodes{edges:[{id,source,target,sourceHandle,targetHandle}]}` · `moveNodes/renameNodes{nodes:[…]}` · `selectNodes{selectedNodeIds,selectedCount,truncated}` · `deleteEdges{edgeIds,nodes}` · `arrangeCanvas{arrangedNodeIds,arrangedCount,truncated,viewport}` · `fitCanvas{fitted,nodeIds,nodeCount,truncated,viewport}` · `nodeTools` 真实执行 · `deleteNodes{nodeIds,removedEdgeIds,removedEdgeCount,truncated}` | PASS ×10 |
| **RQ-10** | 写操作原子性（5 个写操作各一条） | `connectNodes` 批次含不兼容 → 边数 `0→0` 且抛错 · `moveNodes`/`renameNodes`/`deleteNodes` 含不存在 id → `节点不存在：…` · `deleteEdges` 含不存在边 → `连线不存在：…` | PASS ×5 |
| **RQ-11** | 除 `selectNodes` 外，**全部 13 个写操作**结束即 `flushSave()` | 13/13 覆盖；增量异常 **0**；`selectNodes` 增量 **0**，其余 **1** | PASS |
| **RQ-12** | 错误文案逐字断言（6 条） | `连接无效：…，请检查端口方向、数据类型以及目标节点的连接规则` · `节点不允许连接：…` · `节点不存在：…` · `请先选择画布` · `Agent 已禁止调用节点函数 node:generateImage，请在顶部节点工具控制中调整权限` · `目标画布已切换，请重新查询画布`（+ 附加条 `画布已再次切换，请重新发送消息`） | PASS ×7 |
| **W-01** | `connectNodes` 类型不兼容 → 错误文案 | 与期望**逐字相等**；`flush` 未变 | PASS |
| **W-02** | 批次含 1 组不兼容 → **整体抛错且不落任何边** | `ok=False`；边数 `0→0` | PASS |
| **W-03** | `selectNodes` **不**触发 `flushSave` | `flush 10→10` | PASS |

### 1.2 T-B —— 真实浏览器 UI 拖拽（2 条）

| 编号 | 断言锚点 | 实测证据 | 结果 |
|---|---|---|---|
| **RT-15** | `STRING` → `IMAGE`：`.vue-flow__edge` 计数 **= 0**，目标端口 class **不含** `valid` / `vue-flow__handle-valid` | 边数 `0`；拖拽中 class = `… connectionindicator connecting vue-flow__handle-connecting`（无 `valid`） | PASS |
| **RT-16** | `STRING` → `STRING,IMAGE`：边计数 **= 1**，端口 class **含** `valid vue-flow__handle-valid` | 边数 `1`；拖拽中 class = `… connecting vue-flow__handle-connecting valid vue-flow__handle-valid` | PASS |

### 1.3 文件指纹（3 条，不需启动服务）

| 编号 | 断言锚点 | 实测证据 | 结果 |
|---|---|---|---|
| **RC-13** | 补丁字节级等同性（离线可判部分） | `git apply -R --check`（cwd = `@vue-flow/core` 包根）**EXIT=0** | PASS |
| **RC-14** | 补丁特征串计数 | `createHandleIndex ×2` · `showConnectionIndicator ×2` · `activeHandleDrags ×5` · `isConnectionValid ×0` | PASS |
| **RC-15** | 补丁入口覆盖范围 | `exports["."].import` / `.require` 均已打补丁（`isConnectionValid=0`、`createHandleIndex=2`）；`iife`（CDN 入口，本项目不加载）未打补丁 | PASS |

---

## 2. 装配设计（**项目侧**，不回写 fork）

### 2.1 为什么装配不在 `toonflow/` 里

派工单 §2.5 的「写范围」原本写的是 `toonflow/apps/web/**` 下新增装配目录。
**本轮改为项目侧 `tests/canvas/`**，理由三条（**这是对派工单写范围的显式偏离，已记录**）：

1. **上游 `AGENTS.md` 明令禁止在项目代码中新增测试模块**，且**新建文件/目录必须小驼峰**
   —— 前端 owner 留下的 `toonflow/apps/web/p3-10/` 目录名带短横线，**已违反**。
2. **`CANVAS-CONTRACT.md` §6.5.4 第 5 条**明确：「本项目自建的回归集应落在**本项目侧**（`tests/`），
   **不回写 `toonflow/`**」。
3. **P3-10 验收标准第 4 条**要求 `toonflow/` fork 保持 clean —— 迁出后 fork **全量 clean**
   （比「除装配目录外无改动」更强），P1 基线与 **P6-05 升级回归**的门禁更稳。

> 迁出后 `git status` 在 `toonflow/` 内**无任何条目**（已实测）。

### 2.2 目录与文件

```
tests/canvas/
  build.mjs              # Bun.build 装配（stub 重定向插件 + VueFlow 样式拷贝）
  tsconfig.json          # paths → fork 的 node_modules（保证 vue/@vue-flow/core 单实例）
  entryTc.ts             # T-C 入口：<VueFlow> + Harness(useCanvasTools) + TestNode
  entryTb.ts             # T-B 入口：<VueFlow> + 3 节点（真值驱动）
  isolation.html         # T-C 隔离页
  ui.html                # T-B 拖拽页
  stubs/*.js             # 11 个浏览器宿主职责 stub（只读上游真身，不改画布语义）
  canvasRegression.py    # 驱动（headless Chrome 真实鼠标 / 真实 CanvasContext.call）
  dist/                  # 构建产物（tb.js / tc.js / style.css / theme-default.css）
```

平台侧：

```
platform/core/film_bridge/tests/
  _canvas_browser.py                    # 共享执行器 + fixture + 15 条 oracle 断言
  test_canvas_browser_regression.py     # 【新增独立文件】15 条 pytest 用例
  test_canvas_contract_regression.py    # 既有文件：12 条占位 skip → 真实执行（只改 skip 动作）
```

### 2.3 三条纪律的落实

| 纪律 | 落实 | 实测证据 |
|---|---|---|
| **被测模块必须是上游真身** | `useCanvasTools.ts` / `connection.ts` / `nodeInputs.ts` / `nodeTools.ts` / `nodeEvent.ts` / `canvasQueries.ts` / `packages/tools/canvas/src/runtime.ts` 全部**直接 import 上游源码**；stub 只覆盖浏览器宿主职责（文件读写 / HTTP / Pinia store / 插件弹窗 / ASR / 脚手架 barrel） | `tc.js`（918,161 B）中检出上游文案：`连接无效：` ✓ `请检查端口方向、数据类型以及目标节点的连接规则` ✓ `节点不允许删除：` ✓ `画布已再次切换` ✓ |
| **`vue` / `@vue-flow/core` 单实例** | `tests/canvas/tsconfig.json` 的 `paths` 指向 `toonflow/apps/web/node_modules/{vue,@vue-flow/core}`（bun 隔离安装的 symlink farm）→ 与上游解析到**同一物理目录** | 拖拽与写路径均正常（Vue provide/inject 跨得去） |
| **fork 不改** | 装配全在项目侧 | `toonflow/` `git status --porcelain` **无输出** |

---

## 3. 实测中踩到的三个坑（**都曾造成「假通过」**）

> 这三处若不查证，结论会是错的。逐条记录以免复现。

### 3.1 VueFlow **不自带建边** —— 少了 `@connect` 回调，拖拽全程 0 条边

* **现象**：RT-16 报「边数 = 0（应 1）」，而 RT-15「边数 = 0（应 0）」**看起来通过** —— 实为**假通过**。
* **根因**：补丁版 `useHandle` 的 `finish()` 里只做 `emits.connect(result.connection)`；
  **落边由宿主的 `onConnect` 回调负责**。装配页没提供 → 永远不建边。
* **修复**：`<VueFlow :onConnect="(p) => flow.setEdges(eds => addEdge(p, eds))">`。
* **教训**：拖拽类断言必须**同时**断言「边计数」与「端口高亮」，
  否则「什么都没发生」会被误判为「正确地拒绝了」。

### 3.2 高亮 class **松手即移除** —— 采样时机错了

* **现象**：拖拽中目标端口 class 已含 `valid vue-flow__handle-valid`，但松手后再读就没了。
* **根因**：补丁的 `finally` 里 `resetRecentHandle(activeElement)` —— `valid` / `vue-flow__handle-valid`
  **只在拖拽过程中存在**。
* **修复**：在**松手前**采样 class，边计数在**松手后**采样。
* **依据**：`CANVAS-CONTRACT.md` §4.2 E3 的原始 oracle 描述的就是拖拽中的 class
  （「仅 `connecting vue-flow__handle-connecting`」），与实测一致。

### 3.3 缺 VueFlow 样式 → 端口无尺寸 → headless Chrome 判为 hidden

* **现象**：`wait_for_selector` 超时，但元素**确实存在**（`data-nodeid="SRC"` 齐全）。
* **根因**：未引入 `@vue-flow/core/dist/style.css` + `theme-default.css` → handle 无尺寸。
* **修复**：`build.mjs` 在打包后**自动拷贝**这两个样式文件；`ui.html` / `isolation.html` 引用。

---

## 4. 「目标画布已切换，请重新查询画布」的可达性（**新发现**）

> 这条文案在 `RQ-12` 的清单里，但**经 agent 面路径不可达** —— 值得记录。

* 该文案出自**上游读层守卫** `apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts:158`：
  `if (args.canvasId !== undefined && args.canvasId !== canvasId) throw new Error("目标画布已切换，请重新查询画布")`。
* 而 `useCanvasTools.call()` **L96–104** 在委派前会**剥掉** `args.canvasId`
  （`const { canvasId: targetId, ...args } = request.args`）→ 读层拿到的 `args.canvasId` 恒为 `undefined`
  → **守卫永不触发**。
* 故该条**直接调用上游读层** `createCanvasQueries(...).read()`，用**不一致的** `canvasId` 验证守卫仍生效
  （用 `getCanvas` —— args 全可选，能先过 zod 校验抵达 L158；用 `getCanvasNodes` 会先抛
  `nodeIds` 必填的校验错）。
* **附带覆盖**：写层的 `画布已再次切换，请重新发送消息`（`useCanvasTools.ts` L140）也已作为附加条覆盖。

---

## 5. 已知限制（诚实登记）

| # | 限制 | 影响 | 后续 |
|---|---|---|---|
| L1 | **RC-13 只覆盖离线可判部分**：用 `git apply -R --check`（反向可应用 ⇒ 文件确已被补丁改写）证明「已打补丁」 | **未做** stock(npm tarball) 与已安装文件的**逐字节 SHA256 比对** | 需联网取 stock 包；`CANVAS-CONTRACT.md` §7.6.5 已给出复现步骤 |
| L2 | 装配用**自定义 TestNode**（等价上游 `nodeSkeleton.vue` 的端口同步与剪边语义），**不是**真实 UMD 节点插件 | 端口渲染、`data.handles` 写入、`removeEdges` 剪边均为**语义等价复刻**，非字节级同一实现 | 上游 `nodeSkeleton.vue` 是 SFC，bun 不解析 SFC，无法直接打包（见 `stubs/nodesScaffoldRuntime.js` 的说明） |
| L3 | T-B 的 3 个节点是**预置**的（不经写路径） | 只覆盖 UI 拖拽行为，不覆盖「UI 建边后再经写路径读写」 | 写路径侧已由 T-C 全覆盖 |
| L4 | RQ-06 的 64 KiB 上限分支**设计性不可达** | 该条仍为 skip | `CANVAS-CONTRACT.md` §4.3 D-2 结论（52 KiB 单页预算与 36 KiB 投影预算总是先触发）；留待 RQ-14 |
| L5 | 画布回归**不启动** Toonflow server / 平台后端 | 仅覆盖浏览器内的画布状态层 | 跨服务写路径由 P3-02+ 覆盖 |

---

## 6. 复现命令

```powershell
# 0) 前置：bun 1.4.5（PATH 上的 bun 是 1.1.38，版本不够）
$bun = 'C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe'

# 1) 构建 T-B / T-C 装配（+ 拷贝 VueFlow 样式）
cd C:\AI\Ai_Agent\AI自媒体赛道\tests\canvas
& $bun build.mjs

# 2) 直接跑驱动（产出机器结果）
& C:\AI\Ai_Agent\AI自媒体赛道\platform\.venv\Scripts\python.exe canvasRegression.py `
    --out C:\AI\Ai_Agent\AI自媒体赛道\docs\baseline\P3-10-results.json

# 3) 归入测试集后的「一条命令」（含既有契约回归）
cd C:\AI\Ai_Agent\AI自媒体赛道\platform
& .\platform\.venv\Scripts\python.exe -m pytest core/film_bridge/tests -v
```

**依赖**：bun 1.4.5（`.tools/bun-1.4.5/bun.exe`）· Python 3.11（`platform/.venv`）·
playwright（已在 venv 内）· **本机已安装 Chrome**（`channel="chrome"`）。

---

## 7. 证据文件

| 文件 | 内容 |
|---|---|
| `docs/baseline/P3-10-results.json` | **机器结果**：34 条断言记录（编号 / 结果 / 证据） |
| `output/verification/2026-12-07_p310_pytest_v2.txt` | pytest 全量输出（195 passed / 2 skipped） |
| `output/verification/2026-12-07_p310_pytest.txt` | 首次 pytest 输出（193 passed / 2 failed / 2 skipped —— RQ-11 断言写死条数，已修） |
| `tests/canvas/` | 装配 + 驱动（本项目侧，**不回写 fork**） |
| `platform/core/film_bridge/tests/_canvas_browser.py` | 共享执行器 + fixture + 15 条 oracle |
| `platform/core/film_bridge/tests/test_canvas_browser_regression.py` | **新增独立测试文件**（15 条） |

---

## 8. 修订记录

| 日期 | 修订 | 主责 |
|---|---|---|
| 2026-12-07 | **首次产出**：15 条实跑通过（34 条断言记录）；装配迁至项目侧 `tests/canvas/`（fork 保持全量 clean）；既有 12 条占位 skip 替换为真实执行；记录三个「假通过」坑与「目标画布已切换」可达性发现 | 集成与测试 owner（主控代写） |
