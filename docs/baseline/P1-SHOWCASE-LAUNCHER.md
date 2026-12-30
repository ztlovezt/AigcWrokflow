# P1 成果集中展示 · 桌面一键启动器

> **用途**：负责人双击桌面图标 → 自动按依赖顺序拉起 Toonflow 前端 / 后端 / 画布相关服务 → 打开浏览器直达画布演示。
> **边界**：**不改上游 fork 源码、不改既有基线验证结论、不扩大功能范围**。本启动器只做「进程编排 + 状态展示 + 展示态预置」。

---

## 1. 交付物

| 文件 | 作用 |
|---|---|
| `scripts/start_toonflow_showcase.ps1` | 主启动器（Windows PowerShell 5.1，**UTF-8 with BOM**） |
| `scripts/start_toonflow_showcase.bat` | 双击入口（**纯 ASCII**），负责自愈 BOM 并转发参数 |
| `scripts/_fix_bom.ps1` | BOM 修复助手（纯 ASCII，无中文，保证任何代码页下都能运行） |
| `scripts/create_desktop_shortcut.ps1` | 桌面快捷方式创建器（**已扩展**，新增第 3 个快捷方式） |
| 桌面 `Toonflow基座展示.lnk` | 负责人双击入口 → `start_toonflow_showcase.bat` |

---

## 2. 使用

### 双击（推荐）

桌面双击 **`Toonflow基座展示.lnk`**。

### 命令行

```powershell
# 完整启动（起服务 + 开浏览器）
scripts\start_toonflow_showcase.bat

# 参数
scripts\start_toonflow_showcase.bat --no-browser      # 不开浏览器
scripts\start_toonflow_showcase.bat --no-comfy        # 不拉起 ComfyUI
scripts\start_toonflow_showcase.bat --with-platform   # 一并拉起 Django 平台(8000)
scripts\start_toonflow_showcase.bat --port 3010        # 换端口
scripts\start_toonflow_showcase.bat --timeout 180      # 就绪等待秒数

# 停止本启动器拉起的服务（不影响非本启动器拉起的进程）
scripts\start_toonflow_showcase.bat --stop
```

---

## 3. 启动顺序（依赖优先）

```
① 环境与依赖检查
     bun 1.4.5 / node_modules / build\server / build\web / build\nodes\*.umd.js
     └ 演示画布缺失则自动生成（写在 data/ 下，不进 fork 跟踪范围）
② 端口占用判定
     3000（必需）· 8188（可选）· 8000（可选）
     └ 端口上是「本项目实例」→ 复用；是「别的程序」→ 明确报错，不擅自换端口
③ 启动（依赖顺序）
     ① ComfyUI   8188  画布的图片/视频生成执行端
     ② Toonflow  3000  前端 + 后端 API + 画布 + 节点脚本（一个进程全包）
     ③ Django    8000  仅 --with-platform 时
④ 就绪判据（HTTP 探活，不是「进程存在」）
⑤ 预置展示状态（用应用自身 API 写 settings）
⑥ 打开浏览器 → http://127.0.0.1:3000/#/workspace
⑦ 服务状态汇总表
```

**为什么 ComfyUI 在 Toonflow 之前**：ComfyUI 是画布「图片生成 / 视频生成」节点的执行端，先把它拉起来，Toonflow 一就绪即可直接生成，无需再等。

---

## 4. 预置展示状态（一步直达的关键）

画布演示要能被负责人**直接看到**，需绕过两道门：

| 门 | 解法 | 原理 |
|---|---|---|
| 首次设置 / 登录页 | 设置 `settings.helloCompleted = true` | `/hello` 的路由守卫读它，为真则直接跳 `/home` |
| 未选工作目录 → 画布列表为空 | 写入 `settings.stores["toonflow.projectList"]` | pinia 持久化插件用的是 `settingsStorage`，它**读写服务端** `settings.json` 的 `stores` 键，不是浏览器 localStorage |

**关键**：因此**任何浏览器、任何新 profile 打开都会直达工作区**，不需要预先在浏览器里点过「稍后配置」。

> 实测（全新 Chrome profile，localStorage 为空）：打开 `http://127.0.0.1:3000/#/workspace` → 直接渲染 4 节点 / 2 边 / 8 带类型端口的画布，**未出现登录页**。

预置走的是**应用自身的 HTTP API**（`GET /api/settings/get` → 合并 → `PUT /api/settings/save`），不手工改文件格式，也不改上游源码。

---

## 5. 退出码

| 码 | 含义 | 实测 |
|---|---|---|
| 0 | 成功（已启动或复用） | ✅ |
| 2 | 参数错 | ✅ |
| 3 | 目录/构建产物缺失（`build\server`、`build\web`、`build\nodes`） | ✅ 缺 `build\server\index.js` → 3 |
| 4 | 依赖缺失（bun 1.4.5、`node_modules`） | ✅ 缺 bun → 4；缺 node_modules → 4 |
| 5 | 端口被**其他程序**占用且不是本项目实例 | ✅ 3011 被占 → 5 |
| 6 | 启动后未就绪（打印日志尾部） | ✅ |

错误提示均含：**缺什么 / 为什么 / 怎么修**（三行式：现象 → 根因 → 处理建议）。

---

## 6. 可靠性要点（实测踩坑固化）

| # | 坑 | 处置 |
|---|---|---|
| 1 | **PS 5.1 读无 BOM 的 .ps1 会按 GBK 解码** → 中文变乱码 → 解析崩溃（`鏂囨湰杈撳嚭`） | `.ps1` 一律带 UTF-8 BOM；`.bat` 每次运行前用 `_fix_bom.ps1` **自愈补 BOM**（编辑器重写文件剥掉 BOM 也能自动修复） |
| 2 | **`.bat` 的 `shift` 会连 `%0` 一起移位** → 解析参数后 `%~dp0` 变成当前目录 → 助手脚本找错位置 | 在任何 `shift` 之前先 `set "SCRIPTDIR=%~dp0"` 固化目录 |
| 3 | **`Start-Process` 启浏览器会让其继承控制台句柄** → `cmd /c` 一直等不到 EOF 而挂住 | 改用 `cmd /c start "" "<url>"` 完全分离；实测 `cmd /c` 19.4 s 返回、退出码 0 |
| 4 | **服务用 `Start-Process` 启动时仍在调用方的作业对象里** → 终端会话关闭、或 agent 框架收割作业树，服务跟着一起消失（实测 3000 与 8188 同时消失） | 改用 **WMI `Win32_Process.Create`** 拉起，新进程挂在 `WmiPrvSE.exe` 下，与调用方完全无关 |
| 5 | **WMI 进程不继承环境变量** → 内层 `bun` 命中 PATH 上的 **1.1.38** → `SyntaxError: Export named 'globSync' not found in module 'fs'` | 把 `PATH`（前置目标 bun）、`TOONFLOW_SERVER_PORT/HOST` 显式写进 WMI 命令行（`set "K=V" && …`） |
| 6 | **WMI 创建的 cmd 用系统 OEM 代码页(936)** → 命令行里的**非 ASCII 路径**被误解码 → 重定向落错位置 → **ComfyUI 启动后随即静默退出**（自身日志无任何报错） | 日志路径做非 ASCII 检测，命中则回落到 `%TEMP%`（必然 ASCII）；实测：中文日志路径 → 启动后死亡，ASCII 路径 → 25~30 s 就绪并稳定存活 |
| 7 | `.bat` 含中文会被 cmd 按代码页(936)误解 → `&`/`|`/`)` 破坏块结构 | `.bat` **保持纯 ASCII**，中文输出全部交给 PowerShell（`chcp 65001`） |
| 8 | `.ps1` 里含逗号/空格的哈希表字面量在 PS 5.1 下易误解析 | 值一律用括号包裹（`Icon = ('C:\...,0')`） |
| 9 | 本机装了代理时 HTTP 探活会失真 | 探活显式 `-Proxy $null` |
| 10 | bun 写的日志是 UTF-8，PS 5.1 按 GBK 读会乱码 | 读日志尾部显式 `-Encoding UTF8` |

---

## 7. 与既有资产的关系

| 项 | 关系 |
|---|---|
| `scripts/start_workbench.sh` / `.bat` | **不动**。那是 Django 流水线平台的工作台启动器；本启动器只在 `--with-platform` 时调它（带 `--no-open`） |
| `scripts/start_comfyui.ps1` | **复用**。本启动器只负责调用并传递 `-TimeoutSec`；其中**仅改了一处启动方式**：`Start-Process` → WMI `Win32_Process.Create`（否则服务会随调用方的作业树被收割），并加了日志路径的非 ASCII 回落。其探测与等待逻辑未动 |
| `scripts/create_desktop_shortcut.ps1` | **扩展**：从 2 个快捷方式增加到 3 个，原有 2 个行为不变 |
| `toonflow/` fork | **零改动**。`git status` 始终 clean |
| 基线验证结论 | **零改动**。`docs/upstream/BASELINE.md`、`docs/baseline/*` 的结论与数据一字未动 |

> 顺带修复：`scripts/create_desktop_shortcut.ps1` 原本**无 UTF-8 BOM**，在 PS 5.1 下同样会解析崩溃（此前从未被 PS 5.1 跑过）。已补 BOM，现三个 `.ps1` 均可正常解析。

---

## 8. 复现

```powershell
# 1) 建/更新桌面快捷方式
powershell -ExecutionPolicy Bypass -File scripts\create_desktop_shortcut.ps1

# 2) 启动
scripts\start_toonflow_showcase.bat

# 3) 验证负责人视角（全新浏览器 profile 一步直达画布）
node docs\baseline\_p1_owner_view.mjs

# 4) 停止
scripts\start_toonflow_showcase.bat --stop
```

---

## 9. 日志

| 文件 | 内容 |
|---|---|
| `output/logs/toonflow-showcase-server-3000.log` / `.err` | Toonflow server 标准输出 / 错误输出 |
| `output/logs/toonflow-showcase-server-3000.pid` | Toonflow 监听进程 pid（供 `--stop`） |
| `output/logs/toonflow-showcase-comfyui.pid` | ComfyUI 监听进程 pid（供 `--stop`） |
| `%TEMP%\comfyui-showcase.log` | ComfyUI 日志（**在 %TEMP%**，因为 WMI 建的 cmd 按代码页 936 解释命令行，含中文的日志路径会让 ComfyUI 启动后即死 —— 见 §6 第 6 条；启动器会在日志里打印实际路径） |

启动失败时，启动器会**自动打印日志尾部 15 行**（按 UTF-8 读），无需另行查文件。
