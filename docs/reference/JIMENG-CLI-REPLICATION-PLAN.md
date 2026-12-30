# 即梦画布 CLI 与即梦短剧创作 CLI 深度解析与结构化复刻方案

| 项 | 内容 |
|---|---|
| **文档日期** | 2026-12-24 |
| **读者** | 项目负责人、架构/适配/前端 Agent 团队 |
| **解析依据优先级** | **① 安装实现与二进制源码产物**（安装脚本 + 解包二进制 + schema 契约 + 随包 Skill/JS 运行时）> ② 两份官方使用指南全文 > ③ 本项目现有架构文档 |
| **对照文档** | `AI影视创作工作流_架构与移植落地执行计划.md`、`docs/reference/YOKO-FEATURE-MAP.md`、`platform/` 当前代码 |
| **一句话结论** | 两个 CLI 都是**薄 Go 客户端 + 即梦云端控制面**：本地只负责参数拼装、幂等与恢复、画布/本地文件操作与部分本地渲染，**模型目录、参数合法性、会员/团队权限与积分全部在字节服务端裁决**；**不能直接接入本地 ComfyUI/自定义权重模型作为生成引擎**，但可以通过 `--import-kind external_generated` 把本地/外部模型产出作为素材导入画布复用其编排与后编辑。 |

---

## 0. 证据方法与边界声明（先读）

### 0.1 本次实际获取并验证的安装源码产物

| 目标 | 入口 | 真实产物与校验值（本次下载实测） | 存放/证据路径 |
|---|---|---|---|
| **即梦画布 CLI** | `https://jimeng.jianying.com/canvas-cli/install.ps1`（HTTP 200，13,317 B） | 默认下载基址 `https://jimeng.jianying.com/canvas-cli/install/1_6_1_636510180`；二进制 `dreamina-canvas_windows_amd64.exe`（37,676,408 B，SHA-256 `01ab780c7f63081fc004d3466d56266f0195c6e1c0dc0699464588dea69487fc`）；Skill `skill.tar.gz`（139,397 B） | `output/jimeng_cli_research/canvas_install.ps1`、`dreamina-canvas.exe`、`canvas_skill/` |
| **即梦短剧创作 CLI** | `https://jimeng.jianying.com/novel-cli`（HTTP 200，`text/x-sh`，51,921 B，`#!/usr/bin/env bash` + 内嵌 base64 Windows PowerShell + Python `install.py`） | 外层包 `…/jimeng-novel/versions/1.0.24/scm-1.0.0.1142/general/package.tar.gz`（71,043,903 B）；Windows 产物 `jimeng-novel-1.0.24-windows-amd64.zip`（SHA-256 `f2d58c7db610da5d43b78c55789835a842bb1817b5daa27e8cef655ba7ec238c`，与包内 `checksums.txt` 完全一致） | `output/jimeng_cli_research/novel_cli_download.bin`、`novel_win/jimeng-novel-1.0.24-windows-amd64/` |
| **两份官方指南全文** | 飞书 Wiki `QO66wGahSiakEHkJbxIcNBtDnAc`（画布，更新至 12-19）与 `FVTwwm0bGiishxkKOoScdHR2nsg`（短剧，更新至 12-23）及附带命令参考 `M9ejwOcQwizqezkUhJEc4hc7nxf` | 飞书为虚拟列表懒加载，已用 Playwright 逐屏滚动按 `data-block-id` 去重抓全（`reachedEnd=True`：画布 1046 blocks / 短剧 753 blocks / 命令参考 1072 blocks） | `output/jimeng_cli_research/doc_*_full.txt` |

### 0.2 深度分析手段与诚实声明

1. **离线契约导出（只读执行，未登录）**：
   - `dreamina-canvas --format json version` 返回版本 **1.6.1**（commit `be699c4e`，buildTime `2026-12-23T09:07:13Z`，releaseNotes「支持视频原片复刻、支持获取素材下载链接、bug修复」，apiOrigin `https://jimeng.jianying.com`）。
   - `dreamina-canvas --format json schema` 导出 **752,268 B** 完整命令契约（`canvas_schema_root.json`，整理为 679 行命令树 `canvas_schema_tree.txt`）。
   - `jimeng-novel schema get --command "<cmd>" -j` 与 `node tool list --recursive -j` 离线返回全部参数 schema、notes、错误码与 58 项节点工具目录（无需登录）。
2. **离线 `--dry-run` 边界实测**：`dreamina-canvas` 的 `--dry-run` 在 schema 中明确承诺「local validation only; no runtime, network, draft write, credit estimate, approval, journal, dispatch, or credit side effects」。本次用其做了 5 组模型边界实验（见 §3.1），**零联网、零扣费**。
3. **二进制静态分析**：用 Craft Anything（Deep 模式）打开两个 PE 二进制（`dreamina-canvas.exe` 31,265 函数 / 98,712 字符串，`ev_06b46bce…`），并解析 Go `.gopclntab` 函数符号与 `.rdata` 字符串，定位自有包 `code.byted.org/videocut-aigc/dreamina-canvas-cli/internal/*` 与 `code.byted.org/capcut-business/dreamina_novel_cli/internal/*`。
4. **JS 运行时源码**：直接阅读短剧包内 `runtime/xyq-canvas-command-runtime.cjs`（1,495,980 B）、`canvas.cjs`（544 行）、`edit.cjs`（142 行）。
5. **未做与未验证的事（如实声明）**：
   - **未登录、未提交任何付费生成**：模型清单中的价格区间、各模型「当前账号可用性」与生成效果未做真实生成验证；下文模型表来自官方指南文档（标 `[文档]`），命令参数约束来自离线 schema（标 `[schema]`），本地行为实测标 `[实测]`。
   - **用户提供的本地 REA 路径已不存在**：`C:\Users\Administrator\AppData\Local\npm-cache\_npx\835b8951bf0c19bb\node_modules\rea-agents\scripts\rea.mjs` 在本机 `Test-Path` 为 `False`（`_npx` 下已无任何 `rea-agents` 缓存），故未使用 REA，改用 Craft Anything + Go 符号/字符串解析，结论均附源码/schema/实测证据。
   - **逆向许可未确认**：两个 CLI 均为字节**闭源分发**的编译二进制与打包 JS，安装包与 `SKILL.md` 中**未见开源许可证（MIT/Apache 等）**（`three.min.js` 等第三方 vendor 附带各自 LICENSE）。因此本方案采用「**官方 CLI 子进程 / JSON 契约集成 + 借鉴工作流机制自研**」，**不建议反编译复制其二进制代码再分发**（许可细节列为约束 C8）。

---

## 1. 即梦画布 CLI（`dreamina-canvas` v1.6.1）完整梳理

### 1.1 定位与创作、编辑能力

它是面向 Agent 与人共用的**画布优先（Canvas-first）媒体生成与编辑客户端**。核心抽象不是「单次 API 调用」，而是**一块云端画布（`projectId`）上的 typed 节点图（Node Graph）**：节点有稳定 `nodeId`、类型、生成参数、typed 引用关系、版本（`updateId` / `savedDraftVersion`）与产物（`resourceId`）。

**Typed 节点类型与生成模式**（`[schema]` `canvas_schema_tree.txt`）：

| 节点类型 | 子命令 | 生成/操作模式 | 说明 |
|---|---|---|---|
| 图片 `image` | `node create/edit image` | `--mode t2i`（文生图）、`i2i`（图生图） | 支持 `--ratio`+`--resolution` **或** `--width`+`--height` 自定义像素尺寸（与 ratio/resolution 互斥）；`--background`、`--quality`（精细度，可选值随模型）；**导演工具参数**（相机 `--camera-model/lens/focal/aperture`、风格 `--style`、色卡 `--palette-preset` 或 `--palette-id`） |
| 视频 `video` | `node create/edit video` | `--mode t2v`（文生视频）、`first_last_frame`（首尾帧）、`m2v`（多模态参考生视频） | `--duration`（秒，数值型）、`--ratio`、`--resolution`、`--count`；`--ref` 类型化引用（首尾帧传 1 个首帧或按序首+尾两个引用）；`--sample`（样片模式） |
| 音频 `audio` | `node create/edit audio` | 子模式（TTS / 音乐生成等） | `--voice-id` / `--speaker`（TTS 音色）、`--lyrics`（歌词）；`voice ls --model <m>` 分页查音色 |
| 主体 `element` | `node create/edit element` | 主体组织 | 把同一个角色、商品或环境的主素材与辅助素材组织成一个主体节点，后续用 `node:` 引用，保持跨画面一致性 |
| 时间轴 `timeline` | `node create/edit timeline` | 非破坏时间线 | 把已有图片/视频/音频片段组合到时间轴，设置片段时长、裁剪（in/out）、速度与音量；创建前须读素材实际时长；字幕与复杂剪辑建议交给专业剪辑工具 |
| 数据表 `table` | `node create/edit table` | 模板 `storyboard` / `asset` / `product` / `blank` | 分镜表逐镜记录画面与台词、素材表汇总角色场景；`--ops @table-ops.json` 按行列 ID 批量改，支持 `--dry-run` 预检 |
| 导演台 `director` | `director create/apply/...` | 3D 白模场景 | 见 §1.9 |
| 工作流/分组 | `node group` / `workflow` | 分组复用 | 分组可保存为工作流模板（见 §1.9） |

**通用引用语法**：`--ref node:<nodeId>`（引用节点当前选中素材并保留上游连线）、`res:<resourceId>`（引用具体某份素材）、`uri:<value>`、`vid:<value>`；提示词内写作 `{{node:node_xxx}}`、`{{res:resourceId}}`，字面 `{{` 用 `\{{` 转义。**导入节点**用 `--resource-id <id>` + `--import-kind local_upload|external_generated`（多资源同批候选，首个为主选）。

### 1.2 Agent 优化（面向 Agent 的工程设计，最值得借鉴的部分）

从 `schema`、二进制符号与 `SKILL.md` 看，即梦把「给 Agent 用」做成了协议级契约，而非只加一个聊天入口：

1. **自描述契约 `schema`**：任意子命令（如 `dreamina-canvas schema "node create image"`）返回 JSON 形式的参数类型、必填、默认值、互斥约束、枚举与描述，`schemaVersion: "2"`。Agent 不用解析人类可读 help 文本。
2. **本地零副作用预检 `--dry-run`**：输出执行计划 `plan`（`steps: ["save","quote","approve","run"]` 与 `generation` 参数结构），同时**显式列出 `unverified` 数组**（`authentication`、`project_access`、`model_specification`、`credit_quote`、`dispatch_and_generation` 等），防止 Agent 把「本地预检通过」误判为「服务端一定能跑」。
3. **统一 JSON Envelope 与排查 ID**：`{"schemaVersion":"2","ok":true|false,"data":…,"error":…,"meta":{"invocationId":"…"}}`。所有命令可关联 `invocation_id`（`jimeng-novel` 还有 `logId`）反馈排障。
4. **会话简报 `briefing` + 上下文优先**：Skill 规定首次会话并发读 `briefing`（渠道默认模型/活动/打开方式覆盖）、`auth account`（会员与权益）、`canvas current`（已绑定画布）。默认模型由会员身份 + briefing 决定（会员图片 Seedream 5.5、视频 Seedance 2.5；非会员图片 Seedream 5.0 Lite、视频 Seedance 1.0 Fast）。
5. **简单任务短路径 + 幂等复用**：简单生图直接 `node create image … --run`，不强制先跑 `model ls` 或 `quote`；跨进程任务维护**最小 job state**（`jobKey / canvasId / nodeId / submitId / operationRef / selectedResourceId`），且**明确禁止在 job state 中保存 access token、signed URL、provider payload、prompt 或素材内容**。
6. **并发规则**：无依赖的读/写命令在同一轮并发发起；有依赖但无需决策的步骤用 `&&` 串联；需要人工确认或 Agent 决策处必须断开。

### 1.3 创作 Skill

| 层次 | 内容 | 来源/机制 |
|---|---|---|
| **基础 CLI Skill** | `dreamina-canvas-cli`（随安装器自动写入 `~/.agents/skills/dreamina-canvas-cli/`，Windows 也可 `~/.agents/skills`） | 安装脚本 `install.ps1` 下载 `skill.tar.gz` 并带锁原子替换（拒绝 junction/符号链接） |
| **子 Skill / 参考文档** | 自带 **导演审美子 Skill** `references/director/jimeng-director-aesthetic/`（`SKILL.md` 15 KB + `shot-recipes.md` 54 KB 镜头配方 + 美学/人物动作/故事镜头/时间节奏/校验回归等 10 份文档），以及 **深度动作捕捉子 Skill** `references/post-edit/depth-motion-capture/` | 随包 `canvas_skill/` 解包可见 |
| **在线创作 Skill 目录** | `dreamina-canvas skill list --source official / personal --keyword <词> --status active / disabled --limit 1..50 --cursor <游标>` | 查询官方或个人预设方法（CLI ≥ 1.5.0）；只读查询命令，对应后端 `/canvas_cli/v1/skill/list` |

### 1.4 资产查询与管理

- **上传与建节点**：`resource upload --project-id <id> --file ./x.png --as-node`（一步上传并建节点）；或不加 `--as-node` 先拿 `resourceId`，再 `node create … --resource-id <id> --import-kind local_upload`（两步精确控制位置与类型）。已上传素材补建节点传 `--resource-id` + `--type`，**不重传**。外链图片支持 `--source-url <URL> --download-timeout 10s`（1–20s）。
- **资源查询与下载**：`resource get <resourceId>`（详情、源项目、状态）、`resource download <resourceId> --output <path>`（下载扩展名应与实际媒体类型匹配）；画布内 `node ls --query <词> --type image --status success --limit 20`（`--query` 匹配标题/描述/正文/提示词）与 `node show --node-id <id1> --node-id <id2>` 批量读取。
- **跨画布引用**：`--resource-source <ResourceID>@<SourceProjectUUID>` 或资源自带的 `sourceProjectId`——素材跨项目时**必须保留真实来源画布**，避免权限/血缘丢失（`[schema]` L35）。
- **节点生命周期与删除保护**：`node edit` 不带 `--run` 只改草稿不生成；删除有专门保护文档 `node-deletion.md` 与 `nodes/delete_summary` / `delete_confirm` / `delete_result` 接口（先预览影响再确认）。颜色标签 `--tag default-tag-1..5`（最多 5 个）。

### 1.5 快速开始

- **安装（源码依据 `install.ps1`）**：
  - 仅支持 Windows AMD64 原生 PowerShell 5.1（WSL 用 `install.sh`）；默认装到 `%USERPROFILE%\bin\dreamina-canvas.exe`，可用 `DREAMINA_CANVAS_INSTALL_DIR` 覆盖。
  - **安全机制值得借鉴**：强制 HTTPS 下载 → SHA-256 强校验（不符即拒）→ 二进制与 Skill 双向目录锁（`.dreamina-canvas.install-lock` / `.binary.lock`）→ 备份回滚（失败恢复旧二进制与旧 Skill）→ 拒绝符号链接/junction → 自动更新 User PATH。
- **登录（设备码 OAuth）**：`dreamina-canvas auth login --format json`（默认尝试打开官方浏览器，可用 `--no-browser` 只拿链接）→ 取 `data.challenge.deviceCode` → `dreamina-canvas auth wait --device-code '<deviceCode>' --timeout 5m --format json`。支持 `--profile <name>` **隔离多套本地登录态**、支持 `auth refresh` / `auth logout` / `auth account` / `auth status`（注意 Skill 明确：**`auth wait` 才算完成授权，不能靠轮询 `auth status` 替代**）。
- **手动最短路径**：`canvas create/use` 确定画布 → `node create image --mode t2i --model seedream_5.5 --ratio 1:1 --resolution 2K --count 1 --prompt "…" --run --format json` → 回执拿 `submitId` → `operation wait` → `resource download`。

### 1.6 支持模型（文档快照 vs 实时目录）

> **口径**：下表逐字摘自飞书指南 §3.1–3.4（`[文档]`，截至 12-19）。指南原文特别强调：「下方表格仅供参考，可能未及时反映最新模型。**根据账号命中的实验，可访问的模型可能比表格更多或更少**；模型列表、支持参数与使用权限以当前账号、空间及服务端实际返回结果为准。」查询命令：`dreamina-canvas model ls --type image|video|audio|model3d --refresh` 或 `model <model> --type <type>` 查规格；`--model` 须填查询返回的 `model`（canonical 标识），如 `seedream_5.5`。

**① 图片模型（§3.1 全部 17 款）**（均为文生图、图生图）：

| 模型展示名 | 主要规格 | 模型展示名 | 主要规格 |
|---|---|---|---|
| Seedream 5.5 | 1.5K / 2K / 3K | 图片模型 N-Pro | 1K / 2K / 4K |
| Seedream 5.0 Pro | 1.5K / 2K / 4K | 图片模型 N-3.0 | 1K / 2K / 4K / 8K |
| Seedream 5.0 Flash | 1.5K / 2K / 4K | 图片模型 N-2.1 | 1K / 2K / 4K |
| Seedream 5.0 Lite | 2K / 4K | 图片模型 2.6 Pro | 1K / 2K / 4K |
| Seedream 4.7 | 1K / 2K / 4K | 图片模型 2.6 Flash | 1K / 2K / 4K |
| Seedream 4.5 | 2K / 4K | 图片模型 2.5 Pro | 1K / 2K / 4K |
| 即梦 ImageMax 1.0 | 1K / 2K / 4K | 图片模型 2.5 Flash | 1K / 2K / 4K |
| Anycook 1.0 | 2K / 4K | 图片模型 2 | 1K / 2K / 4K |
| **图片美学模型 V8.2** | 1K / 2K（**固定 4 张**，单次生成数量须显式设 4） | — | — |

（注：短剧模型表进一步给出了这些图片模型的部分 canonical ID 对照，如 `Seedream 5.0 Lite` → `seedream_5.0`（1 张图上限 2K）、`图片模型 2.6 Pro` → `gpt_image_2_6_sunburst`、`图片美学模型 V8.2` → `ali_midjourney_8_2` 等；`Seedream 5.0 Pro` 在短剧表标 1K/1.5K/2K/4K，与画布表 1.5K/2K/4K 略有差异，**再次证明必须查实时规格**）。

**② 视频模型（§3.2 全部 22 款）**：

| 模型展示名 | 适用方式 | 主要规格 |
|---|---|---|
| 即梦 Seedance 2.6 | 文生视频、首帧/首尾帧、多模态参考 | 720p / 1080p / 4k；4–30 秒 |
| 即梦 Seedance 2.6 Flash | 文生视频、首帧/首尾帧、多模态参考 | 720p / 1080p；4–30 秒 |
| 即梦 Seedance 2.5 | 文生视频、首帧/首尾帧、多模态参考 | 480p / 720p / 1080p / 4k；4–30 秒 |
| 即梦 Seedance 2.5 Flash | 文生视频、首帧/首尾帧、多模态参考 | 480p / 720p；4–30 秒 |
| 即梦 Seedance 2.5 (样片模式) | 文生视频、首帧/首尾帧、多模态参考 | 480p；4–30 秒 |
| 即梦 Seedance 2.0 VIP / Fast VIP / mini | 文生视频、首帧/首尾帧、多模态参考 | VIP：480p–4k（4–15s）；Fast/mini：480p/720p（4–15s） |
| 即梦 Seedance 1.0 Fast | 文生视频、首帧 | 720p / 1080p；5–10 秒 |
| Vidu Q4 / Q3 / Q2 | Q4：首帧、图片与音频参考；Q3/Q2：文生、首尾帧、多模态 | Q4：720P–4K（4–16s）；Q3：720p/1080p（4–16s）；Q2：4–10s |
| HappyWan / HappyWan Prime | 文生视频、首帧/首尾帧、多模态参考 | 480P / 720P / 1080P；4–45 秒 |
| Kling 4.5 Preview / 样片模式 | 文生视频、首帧/首尾帧（注意：**无多模态 m2v**） | 正式 1080P；样片 480p；均 4–45 秒 |
| Kling 4.0 | 文生视频、首帧/首尾帧、多模态参考 | 720P / 1080P；4–30 秒 |
| PixVerse V7 | 文生视频、首帧、多模态参考（无首尾帧） | 480P / 720P / 1080P / 2K；4–60 秒 |
| HappyHorse 1.1 / 1.0 | 文生视频、首帧、多模态参考（无首尾帧） | 720P / 1080P；4–15 秒 |
| Wan 3.0 Prime / Wan 3.0 | 文生视频、首帧/首尾帧、多模态参考 | 720P / 1080P；4–15 秒 |

（从模式支持表可直接看出模型差异：Kling 4.5 Preview 支持首尾帧但不支持 `m2v` 多模态；PixVerse V7 与 HappyHorse 支持 `m2v` 但仅首帧不支持首尾帧——这就是服务端按模型模式投影 `validateModelModeProjection` 裁决的具体例子）。

**③ 音频模型（§3.3 全部 11 款）**：

| 模型 | 适用方式 | 主要规格 |
|---|---|---|
| Seed TTS 3.0 / Seed TTS | 文本转语音 | 文本上限分别 10,000 / 300 字符 |
| Seed Audio 1.5 | 朗读、全能配音 | 朗读上限 300 字符，全能配音上限 10,000 字符，**支持视频参考** |
| Seed Audio 1.0 | 朗读、全能配音 | 文本上限 3,000 字符 |
| SeedMusic 1.0 Preview | 音乐生成 | 30–360 秒 |
| MiniMax Speech 2.8 HD / 2.8 Turbo / 2.6 HD / 2.6 Turbo | 文本转语音 | 文本上限均 10,000 字符（即梦平台代理提供第三方模型） |
| 音频模型 Labs V3 / 音频模型 Labs V4 | 文本转语音 | 文本上限分别 2,000 / 10,000 字符 |

**④ 3D 模型（§3.4 全部 4 款）**：

| 模型 | 适用方式 | 精度规格 |
|---|---|---|
| Hyper Rodin Gen-2.5 | 文生 3D、图生 3D | low / medium |
| Seed3D 3.0 | 图生 3D、加纹理 | 图生 3D：low / medium / high（含加纹理） |
| Tripo P2 | 文生 3D、图生 3D | low / medium |
| Tripo V3.1 | 文生 3D、图生 3D | low / medium / high |

**⑤ 后编辑专用模型**：视频超清火山四模型 `video_upscale_mediakit_fast`（快速）、`_standard`（标准）、`_professional`（专业）、`_generative`（生成式），超清目标分辨率 **1080P / 2K / 4K / 6K / 8K**；补帧目标帧率 30 / 60 FPS。

### 1.7 常用创作能力（§4.1–4.9）

1. **图片生成**：文生图 `t2i`、图生图 `i2i`（参考图改图/重绘）；相机/镜头/焦距/光圈预设（`preset ls --kind camera`）、风格与色卡（官方 `--palette-preset` 与个人 UUID `--palette-id` 二选一）。
2. **视频生成**：文生视频 `t2v`、首尾帧 `first_last_frame`、多模态参考 `m2v`（参考图/视频/音频混合输入，数量与格式受模型规格约束，错误串包含「参考视频像素数/宽高比/帧率/时长不符合模型要求」）。
3. **音频生成**：TTS（指定 `--voice-id`）与音乐/音效生成。
4. **样片模式（低成本试错，与画布关联）**：用样片参数先生成低分辨率 Draft（如画布上带 sample 标记），预览满意后用 **`sample confirm` / `node finalize` / `promote/video-sample` 系列接口**（`/canvas_cli/v1/nodes/promote/video-sample/quote|confirm|run`，`[二进制字符串]`）把样片任务转为 1080p / 4K 正式成片——**转片时不重新输入提示词与参考，沿用样片任务身份**，两个阶段分别计费。指南明确「7 天内有效（Seedance 2.5）」「Kling 4.5 Preview 仅转 1080p」。
5. **后处理能力**（均针对画布已有可用素材，提交即执行、无 `--run`，可能耗积分，支持 `--dry-run` 与 `--credit-ceiling`）：

   | 命令入口 | 功能 | 参数边界（schema） |
   |---|---|---|
   | `node upscale image` / `node upscale video` | 图片/视频超清 | 视频超清需 `--model`（可选火山四模型）+ `--resolution 1080P..8K`；支持 `--dry-run`（只本地校验，不校验源素材与权益） |
   | `node cutout image` | 图片抠图分离主体 | 源图片节点 ID |
   | `node interpolate video` | 视频补帧 | `--fps 30\|60`（具体以 `model interpolate` 为准） |
   | `node video-edit` | 提示词编辑视频 | 对已生成视频提出内容修改要求 |
   | `node depth-capture video` | 视频深度动作捕捉 | 从视频提取深度/动作供后续参考（配套 `depth-motion-capture` Skill） |
   | `node recreate video`（原片复刻，v1.6.1 新增亮点） | 对源视频做变体复刻 | 必填 `--model` + `--sub-mode object_swap\|motion_transfer\|creative_recast`（**物体替换 / 动作迁移 / 创意改写**）+ `--ref` 参考图 |
   | `node translate video`（视频多语种翻译） | 多语字幕/翻配后处理 | `--target-language` 1–20 个 BCP-47 语种代码；`node translate video inspect` 先查源视频可译性与当前地区支持语种 |

6. **剪辑能力**：`node create/edit timeline` 构建时间轴（时长、裁剪 in/out、速度、音量），适合简单拼接预览。
7. **画布操控**：`canvas create/ls/current/use/rename`（`canvas` 管理）、`node ls/show/edit/move`、数据表 `table`、智能排版（默认无需指定坐标，也可手动移动坐标）；支持把其他产品画布**迁移**到全能画布。
8. **素材与资产导入**（见 §1.4，特别强调 `--import-kind external_generated` 外部平台产物导入）。
9. **创作 Skill**（见 §1.3）。

### 1.8 个人与团队空间

- **命令**：`team ls`（列团队及订阅/成员额度信息，**不自动切换**）→ `space use team <teamId>` / `space use personal` → `space current`（查当前空间与已选画布实时权限）→ `canvas ls` → `canvas use <projectId>`。
- **与样片模式独立**：空间决定「用哪里的画布和谁的积分」，样片模式决定「怎么生成视频」。
- **计费与权限纪律**（指南原文重点强调）：
  - 团队成员可用额度 **≠** 团队总积分池；
  - 个人会员资格 **不能代替** 目标团队权限；
  - 空间权限失败时**处理原团队条件，不自动改用个人积分**（与本项目「不自动切付费/切通道」原则完全一致）。

### 1.9 进阶创作（工作流与导演台）

**A. 工作流（`workflow` 子命令族，对应后端 `/canvas_cli/v1/workflow/...`）**
- **两种来源**：画布上已有的分组（group）或已保存模板（template）；也支持互不依赖节点直接批量运行（不必为每个批量任务搭工作流）。
- **执行闭环**：`workflow capabilities`（查限额）→ `workflow quote --source template|group … --run-kind batch --combos-file combos.json`（按变量组合报价）→ `workflow confirm`（批准预算）→ `workflow run` → `workflow get` / `workflow wait` / `workflow ls` 追踪 → `workflow cancel` 请求取消。可复用未变更节点的产物（DAG 缓存式重跑）。
- **模板生命周期**（`[workflow.md]`）：
  `template ls --scope mine|recent` → `template get <id>` → 从分组保存时先 `template prepare-save`（只读，返回固定 head 快照的 **`snapshotDigest`** 与 `inputSlots`）→ `template create --expected-snapshot-digest <摘要> --name … --cover-resource-id …`（**快照摘要乐观并发控制**：分组中途改过则创建失败）→ `template instantiate`（实例化为可编辑节点）/ `template instantiation <id>`（中断恢复查询）。
  幂等键统一 `--request-id`，结果未知时禁止换新 ID 重试。

**B. 导演台（`director` 子命令族，3D 白模与镜头调度）**

| 命令 | 功能 | 本机依赖边界（关键） |
|---|---|---|
| `director create` / `pull` / `show` / `push` | 在画布创建导演台节点；把场景 JSON 拉到本地文件编辑再原子推回（`push` 带版本号原子更新） | 云端读写 |
| `director apply` | **原子应用**场景、镜头、姿势、动画或分镜命令（如改人物站位、加关键帧、排分镜） | 云端版本 |
| `director catalog` | 发现内置几何体、预设、人物与动作（`catalog/list`、`catalog/resolve`） | 云端目录 |
| `director preview` / `freeze` / `export` | 截图预览、定格动画帧到摆拍、导出图片/视频（**均需本机浏览器渲染 three.js 场景**）或导出 **FBX 动作**；`resume-export` 恢复中断导出 | **本机浏览器**（指南明示：「图片、视频导出与部分预览操作需要本机浏览器；具体导出方式还包括 FBX 动作」） |

> 指南明确口径：导演台用于**预演与参考设计，不保证视频模型逐帧还原预演**（与本项目 Q5「白模预演不冒充成片」高度一致）。二进制字符串中还发现 `本地剪映导出`（错误串「当前画布不支持本地剪映导出」），说明剪映本地客户端导出属于桌面宿主环境能力，CLI 非桌面环境下不可用。

### 1.10 任务管理（积分、进度、下载与异常恢复）

**积分协议（`credits-and-hitl.md`，服务端强制而非客户端提示）**：
```
保存最新草稿 → 权威报价(node quote) → 需要时用户批准 ceiling
→ 服务端在运行前按【最新草稿】裁决总价 ≤ 已批准 ceiling → 通过才执行
```
- **`node quote`** 只读报价，不签发 token。
- **`node confirm --credit-ceiling <n>`** 在用户明确批准后签发短期 **`creditConfirmationToken`**（opaque，禁止写日志或 job state）。
- **三种预算控制方式**：
  - `--credit-ceiling <n>`：报价超上限即停止（即使服务端本来免确认也检查上限）；
  - `--credit-token <t>`：复用已批准 token（与 ceiling 互斥）；
  - `--yes`：仅回答本地 y/N 提示，**不带金额上限**，不能替代预算批准。
- **退出码 `10`（Agent 友好挂起）**：非 TTY 且未提供 token/ceiling/`--yes` 时，命令**停在报价之后、未扣费**（节点已保存），返回退出码 **10** 及报价失败 envelope，由上层 Agent 拿报价向用户请示后再带 `--credit-ceiling` 续跑。
- **批准语义**：运行以**最新草稿**为准——用户报价后改了草稿，只要最新报价仍 ≤ 已批准 ceiling，批准继续有效；超 ceiling 必须停下重新批准，**不能静默降低 count 或质量**。
- **幂等与进度**：`submitId`（稳定 UUID）与 `operationRef` 贯穿全流程；`operation status <submitId>` / `operation wait <submitId> --project-id <id>` 查询/等待原任务。等待超时 **≠ 生成失败，也不取消服务端任务**；继续用原 `submitId` 查询，绝不盲目重跑生成。只有能确认未受理时才可重新提交。

---

## 2. 即梦短剧创作 CLI（`jimeng-novel` v1.0.24）完整梳理

### 2.1 定位与核心优势

官方定义（指南原文）：「**你的 Agent 工作流里内置的短剧剧组**。它能承接已有创作上下文、复用本地剧本与视听资产，并批量推进多集生产，让规模化创作依然专业、可控、可返修。」

**三大核心优势（指南「👍 核心优势」）**：
1. **规模化批量成剧**：有稿无稿都能起，Agent 贯通剧本、资产、分镜和成片，批量推进多集生产。
2. **上下文直接开拍**：承接对话、文档和本地剧本与视听素材，无需重写 Brief。
3. **效果专业、生产可控**：短剧自研模型结合多模态能力，支持画布编辑、生成前样片预览和问题片段单独重做。

**四个核心价值（指南「🎖️ 四个核心价值」）**：

| 核心价值 | 机制落地 |
|---|---|
| 1. 统筹全剧，按需单点修改 | 有稿直接拆资产/分镜，无稿从一句话写剧本；改一句台词或补一个镜头只重跑对应节点，不整集重来 |
| 2. 自由调用，灵活编排流程 | 命令就是「指令积木」，既可让 Agent 按完整剧组流程编排，也可只调「写大纲」「出角色三视图」「超分」单步；兼容外部 Agent（Claude Code / Codex / WorkBuddy / Antigravity —— 二进制含 `JIMENG_NOVEL_CLAUDE_SESSION_ID`、`JIMENG_NOVEL_CODEX_TOOL_CONTEXT`、`JIMENG_NOVEL_WORKBUDDY_SESSION_ID`、`JIMENG_NOVEL_AGENT_TRACE_IDANTIGRAVITY_CONVERSATION_ID` 等宿主会话透传环境变量） |
| 3. 本地审片，低成本返修 | `frames` 本地抽帧拼审片图（不花积分）、`compose` 本地拼接加字幕成片（不花积分），先看效果再决定是否转高清/重跑 |
| 4. 多集批量推进，资产持续复用 | 角色 `cast/<角色>.<造型或版本>`、场景 `scene/<名>.<版本>`、分集 `E01/S01` 稳定可读 key 跨集复用；分组与自动连线组织画布 |

### 2.2 亮点能力（结合二进制、JS 运行时与随包 Skill 深挖）

1. **角色 / 场景卡（`role` / `scene`）是头等公民**：
   - 节点类型枚举：`image | video | audio | text | role | scene`（`[schema]` `inputSchema`）。
   - `role`/`scene` 卡本身携带名字、描述、`voice`（音色：mode=`description|preset|resource`）与造型/版本 `viewName`（如 `cast/主角.默认`），可直接用图片模型在卡上生图（`--model`、`--prompt`、`--param ratio/resolution/count`），结果写入卡片外观（`appearance`），**保留角色设定和音色**；后续分镜直接 `--ref '角色=node:cast/主角.默认'` 引用。
   - 支持 `--prompt-template none|image_generation|character` 控制服务端生图模板（角色/场景卡默认 `none` 不套模板，构图完全由提示词控制）。
2. **`node batch` 一次事务批量建卡 + 排组 + 自动连线**：
   - 输入 JSON `{nodes:[{key,type,model,promptFile,refs:["甲=file:..."],params:{ratio,duration}}], groups:[{name,columns,origin,nodes:[[...]]}]}`；整批先校验再一次性提交卡片与分组，**无效输入不写入、全量未变化不提交**。
   - **自动建边（`edge`）**：写了 `node:<key>` 参考后，CLI 自动从被引用画布节点连线到本节点，配置与自动边一并保存（`edge sync/create/update/delete`）。
   - **分组与自动布局**：`group create/arrange/update/move/dissolve` + `layout move/align/distribute/arrange/auto`。
3. **Draft 样片 → 成片两段式（省积分核心）**：
   - 样片模型：`Seedance_2.5_draft`（480p 样片 → **1080p 或 4k** 成片）、`kling_4.5_preview_draft`（480p 样片 → **仅 1080p** 成片）（`[JS 运行时]` 常量 `IC` 硬编码兜底 + 服务端 `draftConfig.isDraft` 覆盖）。
   - 直出用 `generate-video --model Seedance_2.5_draft --draft` 出样片 → `query-result` 取 `draft_task_id` → 再 `generate-video --model Seedance_2.5_draft --draft-task-id "<id>" --resolution 4k` 转成片（**不传提示词/时长/参考**）。画布上用 `node finalize --key E01/S01 [--resolution 4k]`（只创建成片节点 `<key>.final` / `<key>.final.4k`，**本身不扣费**），再单独 `credit estimate` → `node run`。
4. **`node tool` 58 项节点工具矩阵**（`node tool list --recursive -j` 离线实测导出，`novel_node_tools.json`）：

   | 类别 | 具体工具 |
   |---|---|
   | **图片基础与人物派生** | `upscale`（超分）、`lighting`（主光方向/软硬/色调/亮度）、`three-view`（角色三视图）、`close-up`（特写）、`expression-grid`（多表情宫格）、`cutout`（抠图，透明/绿幕）、`outpaint`（四边扩图）、`analyze`（解析图片写回描述文本）、`layer-decompose`（**图片图层拆分并回写层级**） |
   | **宫格切分** | `split-grid`（按原像素切开宫格并排画布节点）、`split-grid-hd`（切格并逐格超分） |
   | **人像精细调整（portrait）** | `portrait expression`（参考图+强度调表情）、`portrait makeup`（妆容迁移）、`portrait texture`（人像质感预设+强度）；`portrait presets list/describe`（外观预设目录） |
   | **图片本地/派生编辑（edit）** | `annotate`（结构化标注渲染回 PNG）、`partial`（**按源图矩形区域+提示词局部重绘**）、`crop`、`rotate`（保留透明通道）、`collage`（多图等比网格拼图）、`grade`（调色预设或参数） |
   | **镜头与设定图（camera / board）** | `camera shot`（俯仰、环绕、景别、构图调整）；`board character`（角色设定图）、`board scene`（场景设定图）、`board multi-camera`（**多机位九宫格**）、`board plot-grid`（**连续剧情四宫格**） |
   | **视频处理与编辑（video）** | `upscale`（超分+提帧率）、`interpolate`（补帧）、`analyze`（视频内容分析）、`breakdown`（**全片拆解写回画布分组**，**注：公开渠道新任务提交仍受限**）、`cutout`（视频抠像黑底/绿幕）、`erase-subtitles`（擦硬字幕）、`frames`（抽帧上传分组）、`extract-audio`（提取首音轨 MP3/WAV） |
   | **视频 edit 子类** | `edit prompt`（提示词 AI 改视频）、`edit lighting`（视频调光）、`edit crop` / `trim`（毫秒级截段）/ `rotate` / `mirror` / `speed`（变速含音轨）/ `reverse`（倒放含音轨） |
   - 通用机制：源节点保留不动，生成**派生节点**；`request-id` 幂等，本地目录 `.jimeng/node-tools/` 记录状态；`node tool estimate` 只读报价；`--target-key` 可指定派生节点 key（多产物自动 `.2`/`.3` 后缀）。
5. **本地零积分后期与低成本服务端音频工具**：
   - **`frames`（本地）**：从视频抽帧拼成带文件名和时间码的审片图，或拼资产图；支持 `--detect-subs` 粗筛烧录字幕（二进制在本地用阈值判定，如 `-50dB` 音频检测等逻辑）；**不花积分**，需本机 **ffmpeg ≥ 4.0**。
   - **`compose`（本地）**：拼接多段 MP4、统一编码/分辨率/帧率、烧入硬字幕（`--clip-srt`）；**不花积分、不读创作文件**（`schema` 与 FAQ 双重确认）。
   - **`transcribe`（服务端）**：语音识别输出逐句时间戳文本并写 SRT，支持多段并发对齐（`--text-file` 对齐原台词）；计费规则官方标注「待确认」，故调用前需报价/谨慎。
   - **`upscale`（服务端扣积分）** 与 **`translate-video`（仅个人空间）**：视频翻译配音支持 4–360 秒单视频、单目标语种，下载翻配视频 + 独立音频 + 目标语 SRT；支持 `--subtitle-mode bilingual`（双语字幕）/`--no-remove-subtitles`（免擦除费）与 `--glossary-file`（术语表，限目标语种、最多 20 条，固定人名/专有词译法）。
   - **`seedaudio_1.5` 音频高级任务**：`--parameters '{"task_type":"separate"}'` 分离对白与配乐；`'{"task_type":"dubbing","target_language":"en"}'` 视频对白翻配（输出原文+译文两份 SRT，链接 24h 有效）。
6. **剧本工具 DreamScript（`script`）与「自己写」的双轨选择**：
   - `script outline`（分集大纲：`--idea` / `--ref-content` 至少一个非空，`--episode-num` 集数，`--model-key` **留空默认 `script_bird`**）与 `script episode`（单集正文：`--characters` 角色信息、`--story-engine-file` 故事引擎、`--current-episode-summary-file` 本集梗概、前情、上一集正文、后续梗概、要求等）与 `script result`（按 `--thread-id`/`--run-id` 或 `--request-id` 恢复查询）。
   - **计费特殊**：官方 Skill 明确 DreamScript **按实际产出字数扣积分**（约每 500 字 1 积分），`credit estimate` **估不准总价**，只能报单价 + 余额；且 **DreamScript 没有「按修改意见局部改稿」能力**（只能整集重生成重新计费，或由 Agent/用户直接改文件）。这对我们已完成的「两段式 clarify/draft + 人工修订 manual_revision」架构是重要对照参考。
7. **白模预演脚本（Skill 附带的本地 previs）**：
   - 短剧包 `skills/jimeng-drama/scripts/previs/` 自带 `blender_previs.py`（17 KB，Blender 脚本）、`render.mjs`（15 KB，Node + three.js 渲染）、`from_storyboard.py`（从分镜 JSON 生成 previs 场景）、`previs_view.js` 及示例 `standoff.previs.json` / `standoff.mp4`（vendor 含 `three.min.js`）。
   - 即提供一条**不依赖云端画布的本地白模预演链路**（输入分镜 → 角色摆位/运镜 JSON → Blender 或 three.js 本地渲染 MP4）。

### 2.3 快速开始（安装源码与依赖链）

- **一键安装**：`(set -o pipefail; curl -fsSL https://jimeng.jianying.com/novel-cli | bash)`（Windows Git Bash 自动解出内嵌 base64 PowerShell 执行；也可 `install.ps1` 逻辑直接用 Python ≥3.10 解包）。
- **安装器安全设计（`novel_cli_download.bin` 内嵌 `install.py`）**：
  - 外层 `package.tar.gz` 内含 5 个平台子包 + `checksums.txt`（SHA-256）；先验子包哈希 → 解内层 tar 时**拒绝绝对路径、`..` 穿越、符号链接与非普通文件** → 写入临时目录再原子替换目标目录与 Skill。
- **运行依赖**：**Python 3.10+**（脚本辅助）+ **Node.js 18+**（画布命令运行时 `xyq-canvas-command-runtime.cjs` 需在 Node 下运行；环境变量 `JIMENG_NOVEL_NODE` 指定 node 路径）；安装器只检查依赖，**不自动下载 Node**。
- **登录**：`jimeng-novel login [--no-browser] [--timeout 10m]`（PKCE 授权流，官方 Skill 提到 PKCE S256）；`status [--exit-code]`（`--exit-code` 模式：已登录 exit 0，未登录 exit 1，便于脚本判断）；`logout` 清本机登录。
  - **凭据存储**：优先用 Windows 系统凭据管理器（Credential Store），回退到文件（受 `JIMENG_NOVEL_CONFIG_DIR`、`JIMENG_NOVEL_CREDENTIAL_DIR`、`JIMENG_NOVEL_CREDENTIAL_STORE` 控制）。
- **目录绑定与空间**：`init --title <标题>` 新建画布并写当前目录 `.jimeng/config.json`（含 `projectId` 与空间归属）；`init --project-id <ID>` 绑定已有画布（`--force` 改绑）。`space list` / `space use <TEAM_ID>`（`0` 回个人）保存默认空间；`--team-id` 只作用于单次命令。已有画布与任务沿用原空间（`SPACE_CONFLICT` 时核对原空间），网页端切换空间不影响 CLI 目录绑定。

### 2.4 模型列表（逐字型号与真实 model ID）

> **口径**：下表逐字摘自飞书短剧指南「模型列表」（`[文档]`，更新至 12-23，含完整 model ID）。官方明确要求：以 `jimeng-novel model list --json --full` 返回的模型 ID 为准（CLI 按账号可见性和支持范围筛选），再用 `jimeng-novel model describe --model-id <模型ID>` 核对分辨率、时长和参考素材限制。

**① 视频模型（16 款）**：

| 模型 | 模型 ID（`--model` 传此值） | 分辨率 / 时长 |
|---|---|---|
| Seedance 2.6 | `Seedance_2.6` | 720p / 1080p / 4K，4–30 秒 |
| Seedance 2.6 Flash | `Seedance_2.6_flash` | 480p / 720p / 1080p，4–30 秒 |
| Seedance 2.5 | `Seedance_2.5` | 480p / 720p / 1080p / 4K |
| Seedance 2.5 样片模式 | `Seedance_2.5_draft` | 480p 样片，可转 1080p 或 4K 成片 |
| Seedance 2.5 Flash | `Seedance_2.5_flash` | 480p / 720p |
| Seedance 2.0 VIP | `seedance2.0_vision` | 480p / 720p / 1080p / 4K |
| Seedance 2.0 Fast VIP | `seedance2.0_fast_vision` | 480p / 720p |
| Seedance 2.0 mini | `Seedance_2.0_mini` | 480p / 720p |
| HappyWan Prime | `happywan_prime` | 480p / 720p / 1080p |
| HappyWan | `happywan` | 480p / 720p / 1080p |
| Wan 3.0 | `wan3.0` | 480p / 720p / 1080p |
| HappyHorse 1.1 | `happyhorse-1.1` | 720p / 1080p |
| PixVerse V7 | `pixverse_v7` | 480p / 720p / 1080p / 2K |
| Kling 4.5 Preview | `kling_4.5_preview` | 1080p |
| Kling 4.5 Preview（样片模式） | `kling_4.5_preview_draft` | 480p 样片转 1080p 成片（以账号可用模型为准） |
| Kling 4.0 | `kling_4.0` | 720p / 1080p |

**② 图片模型（19 款）**：

| 模型 | 模型 ID | 分辨率 | 模型 | 模型 ID | 分辨率 |
|---|---|---|---|---|---|
| Seedream 5.5 | `seedream_5.5` | 1.5K/2K/3K | 图片模型 2.6 Pro | `gpt_image_2_6_sunburst` | 1K/2K/4K |
| Seedream 5.0 Pro | `seedream_5.0_pro` | 1K/1.5K/2K/4K | 图片模型 2.6 Flash | `gpt_image_2_6_flare` | 1K/2K/4K |
| Seedream 5.0 Flash | `seedream_5.0_flash` | 1.5K/2K | 智能图片 V2.5 Pro | `gpt_image_2_5_sunburst` | 1K/2K/4K |
| Seedream 5.0 Lite | `seedream_5.0` | 2K | 智能图片 V2.5 Fast | `gpt_image_2_5_flare` | 1K/2K/4K |
| Seedream 4.5 | `seedream_4.5` | 2K/4K | 智能图片 V2 | `gpt_image_2` | 1K/2K/4K |
| 图片模型 N-3.0 | `nova3` | 1K/2K/4K/8K | 旗舰生图 V2-Pro | `nova_pro` | 1K/2K/4K |
| 旗舰生图 V2.1-Flash | `nova2_1` | 1K/2K/4K | 旗舰生图 V2-Flash | `nova2` | 1K/2K/4K |
| 图片美学模型 V8.2 | `ali_midjourney_8_2` | 1K/2K | Qwen Image 3.0 Pro | `qwen_image_3.0_pro` | 1K/2K |
| Qwen Image 3.0 | `qwen_image_3.0` | 1K/2K | AnyCook | `AnyDream_2.0` | 3K/4K |
| Anycook标准版 | `anycook_1_standard` | 3K/4K | Anycook创意版 | `anycook_1_creative` | 以详情为准 |

（注意模型 ID 透露的真实底层映射：标「图片模型 2.6」的 ID 是 `gpt_image_2_6_*`，标「图片美学模型 V8.2」的 ID 是 `ali_midjourney_8_2`，标「N-3.0」的 ID 是 `nova3`——**它们都是即梦服务端托管的模型路由 key，与本地或自带 key 无关**。）

**③ 音频模型（5 款）**：

| 模型 | 模型 ID | 说明 |
|---|---|---|
| SeedAudio 1.5 | `seedaudio_1.5` | 支持参考生成、音轨分离（`separate`）和视频翻配（`dubbing`），可下原文/译文 SRT；`--speaker` 选音色 |
| SeedAudio 1.0 | `seed_audio` | 最多支持 3 个音频、1 张图片参考 |
| 标准生成 | `qwen_tts` | 无参考素材参数 |
| SeedTTS 3.0 | `seedtts_3.0` | 文本转语音 |
| 音频模型 Labs V4 | `elevenlabs-v4` | 音频生成（对应画布「音频模型 Labs V4」） |

**④ 文本（剧本）模型（3 款明确命名 + 文档有 1 空白行）**：

| 模型 | 模型 ID（`--model-key` 传此值） | 说明 |
|---|---|---|
| DreamScript（默认） | `script_bird` | `script outline` 留空 `--model-key` 时的默认值；按产出字数计费 |
| 观星语言模型 4 Neon | `Gemini-4-Neon-Script` | 剧本生成（即梦云端封装的 Gemini 系剧本模型） |
| 旗舰模型 Fast 1.1 | `GPT-6.1-Sol` | 剧本生成（即梦云端封装的 GPT 系剧本模型） |

> **对模型边界的重要补充（直接回应用户问题）**：短剧文本模型清单里出现了 `Gemini-4-Neon-Script` 和 `GPT-6.1-Sol`，**但它们同样是即梦服务端托管的模型 key，通过即梦账号扣积分调用**——**不是**让你填自己的 OpenAI/Gemini API Key 或指向本地 Ollama 接口！在图像表中出现的 `gpt_image_2_6_sunburst`、音频表中的 `elevenlabs-v4` / `qwen_tts` 同理：即梦平台内部聚合了多家模型，统一以它的模型 ID 与云端权限/积分结算，**CLI 层面没有「自带模型服务地址 / 本地模型」的入口**。

### 2.5 开启短剧制作（四步流）与使用指令

**四步流（指南「✍️ 开启短剧制作」）**：

| 步骤 | 目标 | 关键命令与产物 |
|---|---|---|
| **第一步：准备故事** | 有稿导入或让 Agent 直接写 / 选 DreamScript | 本地 `story/setting.md`、`story/outline.md`、`story/E01.md`；或 `jimeng-novel script outline --episode-num 10 --idea-file … --out …` 与 `script episode …`（先报价确认） |
| **第二步：确认剧本** | 人工确认台词与节奏（用户原文逐字只读） | Agent 整理成统一格式写入画布文本节点：`node create --key story/E01 --type text --prompt-file 'story/E01.md#正文'` |
| **第三步：角色与场景资产生成** | 建角色/场景卡、三视图、设定图并确认 | `node create --key cast/主角.默认 --type role --model <图模型> --prompt … --ref … --param ratio=1:1`；`node tool image three-view`；先 `credit estimate` 再 `node run --key cast/… --wait 120 --out …` |
| **第四步：分镜生成与合成** | 拆镜头、样片试拍、审片、返修、转成片合成 | 写 `shots/E01.md`（每段 `## S01` 小节，正文用 `{{主角}}` 引用参考别名）→ `node batch` 批量建视频节点 → 480p 样片 `--draft` 试拍 → `frames` 本地审片拼图 → 问题镜头单独改 `--prompt` 重跑该节点 → `node finalize` 或 `generate-video --draft-task-id` 转 1080p/4K → `transcribe` 字幕 → `compose --clip-srt` 本地合成整集（不花积分） |

**使用指令核心规则**：

1. **基本格式**：`jimeng-novel <对象> <动作> [flags]`；默认人类可读文本（末行附「下一步:」可复制命令），`-j`/`--json` 输出 `{status, data, error, context}`，`--jq` 提取字段，`JIMENG_NOVEL_FORMAT=json` 设默认；长文本默认截断，`--full` 看全量。
2. **提示词与参考**：
   - 提示词**原样提交，不拼接任何文字**；`{{别名}}` 绑定 `--ref '别名=来源'`。
   - 来源四种：`file:<本地路径>`、`node:<key>`、`resource:<assetId>`（素材 ID）、`https://...` 直链（可加 `--cloud-fetch` 由服务端拉取，免本机下载再上传）。
   - 本地文件与 HTTPS 直链自动上传并按**内容哈希缓存**（重复引用不重传）；CLI 自己下载过的产物再次作为参考时直接复用服务端原图（**不带下载件上的「AI生成」角标**）。
   - **参考替换规则（极易踩坑）**：只要传了 `--ref`、`--first-frame`、`--last-frame` 中任意一个，就**整体替换**节点原有全部参考（要保留的旧参考必须一并再传）；三者都不传才原样保留。首尾帧与普通 `--ref` 不能混用（尾帧需同时给首帧）。
   - `--prompt-file '<文件.md>#<小节标题>'` 按 Markdown 标题读正文（长文本强制走文件，避免 shell 转义丢字）；用 `--prompt '--以两个横杠开头的话'` 防 flag 误判。
3. **参数透传 `--param k=v`**：`ratio`、`resolution`、`duration`（秒，编辑可 `-1` 表示模型默认）、`count`、`effort`、`taskType`、`generateAudio=true|false|default`；也可走 `--input` JSON 的 `generation` 对象（`[schema]` `inputSchema`：`modelId`、`prompt`、`ratio`、`resolution`、`duration`（≥1 整数或 `-1`）、`count`（≥1）、`seed`、`draft`、`draftTaskId`、`effort`、`generateAudio`、`taskType`、`references:[{ref:"^(node|resource):.+$", usage:"reference|firstFrame|lastFrame", name}]`）。
4. **一条命令直出与查询**：`generate-image` / `generate-video` / `generate-audio` 默认建画布与节点（也支持 `--project-id` 复用画布），加 **`--no-canvas`**（或设 `JIMENG_NOVEL_NO_CANVAS=1`）**跳过画布和 Node.js 直接提交**（互斥于 `--project-id`）。查询用 `query-result --thread-id <T> --run-id <R>`，批查用 `--pair '<T1>:<R1>' --pair '<T2>:<R2>'`（最多 **200** 对，顺序对应返回 `data.items`）。
5. **三层状态严格区分（命令参考核心）**：
   - **`data.submissionStatus`（提交态）**：`not_submitted`（未提交）/ `submitted`（已受理）/ `rejected`（服务端明确拒绝，未建任务未扣费，`SUBMIT_REJECTED`）/ `unknown`（提交结果不确定，可能已受理已扣费，`SUBMISSION_UNKNOWN`）。
   - **`data.status`（任务执行态）**：`running` / `succeeded` / `failed` / `canceled` / `input_required` / `interrupted` / `unknown`；**`completed: true` 只表示结束，不表示成功**。
   - **`data.canvas.status`（画布回写态）**：`applied` / `running` / `failed` / `not_bound` / `deleted` / `superseded`（已有更新任务或人工改动，不覆盖）/ `unknown`。
   - 顶层 `status: success` 也可能只是「查询命令成功执行」，需同时看 `data.status`。
6. **本地审片与只改问题镜头**：`node list`/`canvas get` 只读快照（不逐个刷任务）；`node get` 会对进行中且有完整任务标识的节点尝试查询并同步结果；`node result` 查询原任务并下载（**断点续传**）。改单个问题镜头：更新该节点的提示词/参考/首尾帧 → 只对该节点重新 `credit estimate` 和 `node run`，其他已确认镜头不动。生成中的节点**不可改提示词/参考或删除**（报 `GUARD_REJECTED`），只能改名称和布局。

---
## 3. 模型与底层调用边界专题评估（用户重点问题）

> 以下结论以**源码产物 + 离线实测**为主要依据，明确区分三层：**① CLI 客户端本地层**、**② 即梦云端服务层**、**③ 桌面宿主（Electron/剪映/XYQ）专属层**。

### 3.1 问题一：是否局限于清单模型？

**结论**：**分两层看——CLI 客户端本地【不校验清单】，但真实生成受【服务端模型目录 + 当前账号/团队权限 + 会员等级】严格约束；文档中的模型清单只是动态快照，不是全集上限，也不保证每个都可用。**

| 层 | 证据类型 | 观察事实 |
|---|---|---|
| **CLI 本地层（画布 CLI）** | `[实测]` | 用 `--dry-run` 分别传入：① 官方模型 `seedream_5.5`；② 编造模型 `totally-custom-model-xyz`；③ 本地文件路径 `D:/models/qwen_image.safetensors` 作为 `--model`；④ 非 16 步长奇数宽高 `1001×777`；⑤ 视频自定义模型 + `duration=7.3, resolution=360p, ratio=5:4` —— **5 次全部返回 `ok: true`**，`generation.model` 原样写入 `plan`，`unverified` 数组明确包含 `"model_specification"`（模型规格）、`"credit_quote"`、`"dispatch_and_generation"`。CLI 本地只做类型/必填/互斥检查（如 `--width` 与 `--ratio` 互斥），**不在本地核对模型名清单**。 |
| **CLI 本地层（短剧 CLI）** | `[schema]` | `jimeng-novel schema get --command "node create"` 的 `notes` 原文：**「不在本地校验模型参数，参数不合法由服务端在 node run 时报错」**。本地 JSON schema 只做通用结构约束（如 `duration` 为 ≥1 整数或 `-1`、`count ≥ 1`），不核对模型 key 是否在目录里。 |
| **服务端权威层** | `[schema]` + `[二进制字符串]` | `--model` 在 schema 中的正式定义是「**服务端登记的图片/视频模型标识**」（`--recreate` 为 `Canonical video model supporting recreate`）。真正执行 `save_and_run` / `quote_runs` / `nodes/run`（画布）或 `agent/submit_run`（短剧）时，服务端 Core 校验模型目录、模型模式投影（`validateModelModeProjection`）、参数档位与尺寸（报错串：「图片宽高比不符合模型要求」「所选模型不支持此参考素材类型」「提示词包含所选模型不支持的生成参数」），以及账号/团队权限与积分。 |
| **清单的动态性** | `[文档]` + `[实测]` | `model ls`（`--refresh` 从服务端重拉）与 `jimeng-novel model list` 都是**实时目录查询**，需登录态（未登录实测 `model describe` 直接返回 `AUTH_FAILED / not_logged_in`）。文档模型表是 12-19 / 12-23 的快照；更新日志显示模型频繁上下线（如 1.5.2 新增 HappyWan、Vidu Q4、图片 N-3.0、Seed TTS 3.0）。短剧字符串明确：「**目录可见表示服务端已下发；各模型生成能力需逐项确认**」「**目录可见与生成能力验收分别确认**」。 |
| **剧本模型特例** | `[schema]` + `[字符串]` | `script outline` 的 `--model-key` 默认 `script_bird`（DreamScript），还可选 `Gemini-4-Neon-Script`、`GPT-6.1-Sol`；它们都是即梦云端模型 key，但字符串 `resolution is not enabled for this model` 等表明同样受服务端剧本模型规格约束。 |

**推论（标 `[推断]`，未实测）**：向 `--model` 传一个「未出现在当前 `model ls` 里、但字节服务端实际已上线并对你账号开放」的新模型 key，CLI 大概率会原样透传给服务端并有机会成功（因为本地不拦截）；但传未上线/未对账号开放的模型 key，服务端在提交阶段就会 `rejected`。这一点需登录测试账号后实测确认（本次未登录，不宣称已实测）。

### 3.2 问题二：能否使用项目本地模型或自定义模型？

**结论**：**作为「推理引擎」——不能；作为「素材来源」——能（官方显式支持 `external_generated` 导入）。**

1. **不能用本地模型作为云端画布的推理引擎**：
   - 两个 CLI 均无本地推理代码（无 ComfyUI/safetensors/diffusers/ONNX 执行器），也没有指向本地推理服务的参数或环境变量。
   - 画布 CLI 的全部环境变量（二进制提取 `DREAMINA_CANVAS_*` 共 20 个）只有安装/更新开关（`INSTALL_DIR`、`DOWNLOAD_BASE`、`SKILL_DIR`、`SKIP_PATH`、`NO_UPDATE_NOTIFIER`）、企业凭据（`ENTERPRISE_ACCESS_KEY/SECRET_KEY`）、状态目录（`STATE_DIR`）与渠道标记，**没有 `API_BASE` / `MODEL_ENDPOINT` 自定义生成端点开关**（`DREAMINA_CANVAS_DOWNLOAD_BASE` 只改安装包下载地址）。
   - 短剧 CLI 环境变量中有 `JIMENG_NOVEL_DEV_WEB_API`、`JIMENG_NOVEL_PPE_ENV`（开发/PPE 预发环境入口）与 `JIMENG_NOVEL_NO_CANVAS`、`JIMENG_NOVEL_NODE`，**均无自定义本地推理模型入口**。
2. **`localModel` 字段真相（防误读，重点源码考证）**：
   - 在短剧包 `runtime/xyq-canvas-command-runtime.cjs` 的宿主 agent 参数 schema（偏移 ~1061945）中确实存在：
     `localModel: { task: string, model: { modelId: string, releaseVersion: string, variantId: string } }`，旁边还有 `handleByServer: boolean`、`agentName: string`。
   - 但经核实：① **`localModel` 在 `dreamina-canvas.exe` 与 `jimeng-novel.exe` 两个 Go 二进制中出现次数均为 0**；② 它**不在** CLI 的 `generation` 参数 schema 中（CLI 的 generation 只有 `prompt/model/mode/ratio/resolution/count/durationSeconds/sample/tools/references`）；③ 它属于打包进运行时供上游桌面宿主（XYQ / 即梦桌面客户端）Agent 调用的协议校验字段（模型仍带 `releaseVersion`/`variantId` 平台版本号，并非本地 `.safetensors` 路径）。
   - ⇒ **不能通过给 CLI 传 `localModel` JSON 来调用本地模型**。
3. **本地 / 自定义模型产出进入画布的官方正道（边界清楚）**：
   - **路径 A（推荐，官方原生语义）**：本地 ComfyUI / 自训练 LoRA / 任意外部模型生成图片或视频 → `dreamina-canvas resource upload --file ./out.png` 拿 `resourceId` → `node create image --resource-id <id> --import-kind external_generated`（或 `local_upload`）导入画布（可一次传多个 `--resource-id` 作为候选批次，首个为主选）→ 在画布中建立引用连线，供后续 `m2v` 参考、后编辑（超清/抠图/补帧/视频编辑/原片复刻）、时间轴剪辑或工作流使用。短剧 CLI 对应 `node create --asset "file:<本地路径>"` 或 `--ref '别名=file:<路径>'`（自动上传并按内容哈希去重）。
   - **边界**：导入后的素材是「已生成结果」；对它们做**云端 AI 后编辑**（超清、改视频、抠图等）仍然调用即梦云端模型并**消耗即梦积分**（本地纯命令行处理如本地 ffmpeg 剪辑不在画布内，只有 `compose`/`frames` 不扣积分）。

### 3.3 问题三：能否绕开清单直接调用底层全部特性能力？及其边界

**结论**：**技术上可以直接发 HTTP 请求调底层接口（本方案列出了端点清单），但「绕开 CLI」只能绕过客户端的参数格式与流程限制，【绕不开服务端】的模型目录、权益、积分与主机专属边界；且有部分能力不在服务端，在桌面宿主本地。**

**底层接口地图（二进制字符串与 JS 运行时观察，`[observed]`）**：

| 面 | 接口前缀与代表端点 | 鉴权 |
|---|---|---|
| **画布 CLI 控制面**（`apiOrigin = https://jimeng.jianying.com`） | `/canvas_cli/v1/`：`account/whoami`、`briefing`、`capability/model_voices`、`context`、`projects`、`nodes/save`、`nodes/save_and_run`、`nodes/run`、`nodes/quote_runs`、`nodes/confirm_runs`、`nodes/query`、`nodes/find`、`nodes/table/create`、`nodes/table/edit`、`nodes/post-edit/run`、`nodes/post-edit/inspect`、`nodes/upscale/image/run`、`nodes/delete`、`nodes/delete_summary`、`nodes/delete_confirm`、`nodes/promote/video-sample/{quote,confirm,run}`、`operations/status`、`resources/upload`、`resources/get`、`resource/search`、`skill/list`、`teams`、`workflow/{capabilities,quote,confirm,run,cancel,list}`、`workflow/templates/{list,get,instantiate,prepare_save,get_instantiation}`、`director/{access,read,body/save,catalog/list,catalog/resolve}`、`usage/summary`、`telemetry/events`；另有上传令牌 `/mweb/v1/get_upload_token` | Passport 登录态（`/passport/cli/get_device_code`、`/passport/open/refresh_token` 刷新令牌，请求头含 `X-Tt-Cli-*` 标识） |
| **企业 OpenAPI**（独立通道） | `/agent_openapi/v1/models/list`（查企业 OpenAPI 可用模型列表）、`/agent_openapi/v1/video/submit`、`/agent_openapi/v1/file/upload`、`/agent_openapi/v1/usage/summary` | 企业 AK/SK：`DREAMINA_CANVAS_ENTERPRISE_ACCESS_KEY` / `DREAMINA_CANVAS_ENTERPRISE_SECRET_KEY`（短剧为 `DREAMINA_ENTERPRISE_*`）。二进制含独立包 `internal/adapters/enterpriseapi`，但**公开 CLI 命令树未暴露 enterprise 子命令**（内部适配器） |
| **短剧业务面** | `/api/biz/v1/skill/novel/...`（含 `script` 剧本工具、`telemetry` 遥测）、画布与任务提交走 `agent/submit_run`（`web_novel_script`、`web_novel_canvas` 来源标识）+ 本地 Node 运行 `xyq-canvas-command-runtime.cjs` 调画布接口 | Passport 浏览器授权登录（PKCE，存系统凭据库） |

**绕开 CLI 直接调底层 API 的 5 条硬边界**：

1. **模型与参数闸门在服务端，不在客户端**：即使你自己写脚本 POST `/canvas_cli/v1/nodes/run`，服务端仍按当前账号权益、模型目录规格、输入素材限制（像素/时长/格式）和积分规则校验；未在服务端登记的模型 ID 不会被当成自定义模型接受。
2. **积分与人工批准协议服务端强制执行**：报价、ceiling 上限校验、`creditConfirmationToken` 签发都由服务端裁决；客户端绕过 `--credit-ceiling` 并不会让高价任务免费通过（非交互无批准会停在报价后，或服务端拒跑）。
3. **「桌面宿主专属」能力绕不到服务端**（重要）：
   - **导演台图片/视频导出与 freeze/preview**：官方明确**需要本机浏览器渲染 three.js 场景**，服务端只存场景 JSON（`director/body/save`），不负责替你渲染成片；
   - **本地剪映导出**（字符串「当前画布不支持本地剪映导出」）与 **`localModel` 本地模型任务**：属于桌面宿主环境（本机装剪映专业版或宿主本地算力），纯云端 API 调不通；
   - **工作流模板的原子保存**：依赖 `snapshotDigest` 与草稿版本乐观锁，盲调接口不改对版本会撞版本冲突（`version conflict`）。
4. **部分服务端能力本身受限或按空间封闭**：例如 `node tool video breakdown`（全片视频拆解）官方命令参考明确写「**视频拆解的新任务提交在公开渠道仍受限**」；`translate-video` 仅支持**个人空间**（团队空间不支持）；企业 OpenAPI 需企业资质开通 AK/SK，不是拿个人 cookie 就能调。
5. **合规与稳定性边界**：直接逆向调用未公开私有 HTTP 接口（尤其用抓包 cookie 模仿客户端请求）可能触及字节服务条款与风控（二进制内含 `DREAMINA_CANVAS_OUTSIDE_AGENT`、`X-Tt-Cli-*` 客户端识别与遥测上报）；接口随版本变更无兼容承诺。**因此复刻到本项目时，强烈建议把官方 CLI 当作受控子进程通过其 JSON 协议调用，而不是绕过 CLI 去拼私有 HTTP 请求。**

---

## 4. 能力清单汇总与对照（用于排期选型）

### 4.1 两类 CLI 能力对照速查

| 能力域 | 即梦画布 CLI（`dreamina-canvas`） | 即梦短剧 CLI（`jimeng-novel`） | 备注 |
|---|---|---|---|
| 定位 | 通用画布生成、编辑、资产、工作流、导演台 | 短剧多集批量生产 + 剧组 Skill + 本地审片合成 | 共用同一账号 passport 与云端画布体系，但 CLI 配置目录不同 |
| 节点类型 | `image` / `video` / `audio` / `model3d` / `timeline` / `table` / `element` / `director` | `image` / `video` / `audio` / `text` / `role` / `scene`（`role`/`scene` 自带音色与造型外观） | 角色卡（`role`）概念比通用画布 `element` 更贴合短剧 |
| 文本/剧本生成 | 无专门剧本生成命令（靠外部 Agent 写或导入） | `script outline / episode / result`（DreamScript 按字数计费） | 可替代部分 LLM 出稿（但计费不预估总价） |
| 视频模式 | `t2v` / `first_last_frame` / `m2v`；`sample` 样片 | `auto / reference / edit / extend`；`--draft` / `--draft-task-id` 样片转正片；`generateAudio` 同步音频 | 画布 CLI 的 `m2v` 多模态参考与我方 H3 Ref2V 思路一致 |
| 3D 生成 | 文生 3D / 图生 3D / 加纹理（模型规格校验网格数） | 未见 3D 生成模型（有本地 Blender/three.js 白模 previs） | 画布 CLI 补足了我方 3D 资产生成空白 |
| 后编辑/工具 | `upscale` / `cutout` / `interpolate` / `video-edit` / `depth-capture` / `recreate` / `translate` | `node tool` **58 项**（三视图、表情/妆容/质感、局部重绘、扩图、图层拆分、宫格/多机位九宫格/剧情四宫格、打光、镜头构图、抠像、擦字幕、变速/倒放等） | 短剧 `node tool` 颗粒度远细于通用画布后编辑 |
| 剪辑与时间线 | 云端 `timeline` 节点（时长/裁剪/速度/音量，简单拼接） | 本地 `compose`（ffmpeg 拼接/编码/硬字幕，**零积分**）+ 服务端 `transcribe` 字幕 | 与本项目「多轨剪辑工程 + ffmpeg 渲染」可互补 |
| 工作流批量 | `workflow`（DAG 变量组合批量报价/运行/复用未变更节点产物/模板快照锁） | `node batch`（一次事务写节点+分组）+ `node run --all-pending` / `--key E01/` 按集批量 | 画布 `workflow` 是正式的可复用 DAG 模板 |
| 本地零积分能力 | 无专门本地成片命令（导演台导出需浏览器） | `frames` 抽帧审片拼图（含烧录字幕粗筛）+ `compose` 合成 + `previs` Blender/three.js 白模预演脚本 | 对我方镜头墙审片与预览成片极有价值 |
| 空间与账号 | 个人 / 团队空间切换（`space use team/personal`），企业 OpenAPI 凭据环境变量 | 个人 / 团队（`--team-id`），`translate-video` 限个人空间 | 二者均不做「自建多租户计费」 |
| 积分闸门 | `quote` → `confirm`（签发 token）→ `run`，`--credit-ceiling` 硬上限，**退出码 10** 挂起 | `credit estimate` / `credit get` / `credit runs`（预扣/实扣/退还明细），Skill 铁律先报价后提交 | 画布 CLI 的退出码 10 与 ceiling token 更适合程序集成 |

### 4.2 模型支持矩阵（云侧模型 vs 本地/自定义）

| 模型来源 | 能否在 CLI 中用于生成 | 依据与约束 |
|---|---|---|
| **即梦当前账号实时目录内的模型** | ✅ 支持（需登录、且受账号/团队权限约束） | `model ls` / `model list` 查询，服务端校验 |
| **文档列出但当前账号未开放的模型** | ❌ 服务端拒绝（提交阶段 `rejected` / `SUBMIT_REJECTED`） | 目录可见 ≠ 账号有权限生成 |
| **未列在文档、但服务端已上线且对你账号开放的模型** | 🟡 CLI 本地不拦截（可透传），服务端按目录放行则可用 | 5 组 `--dry-run` 实测 + schema notes（未登录未做真生成验证，标待实测） |
| **本地 ComfyUI / Stable Diffusion / 自训练 LoRA / `.safetensors` 权重** | ❌ **不能作为生成模型**；✅ **产物可作为素材导入** | 本地无推理引擎；用 `resource upload` + `--import-kind external_generated` 导入 |
| **其他云端供应商模型（如 OpenAI Sora / Runway / 自有 API）** | ❌ **不能作为生成模型**；✅ **产物可下载后以 `external_generated` 导入画布** | 同上 |
| **企业 OpenAPI 可用模型列表** | ✅ 仅限持有企业 AK/SK 的企业通道（`/agent_openapi/v1/models/list` 查询） | 需企业开通凭据，CLI 公开子命令未直接暴露，需自行 HTTP 调用或封装 |


---

## 5. 与本项目的适配分析（对照当前真实架构与 YOKO 总账）

### 5.1 本项目现状锚点（已按 2026-12-24 代码与文档复核，非 12-10 旧快照）

- **主架构**：Django 平台（`platform/core/film_bridge/`，证据态、锁稿、账本、Decision/Artifact）+ Toonflow fork（`toonflow/`，Vue3 画布、节点 UI、本地媒体 provider）。**D2 不双写**：证据与锁稿在平台，画布与交互在 fork。
- **已完成的资产与方法论文本链（2026-12-15 至 12-21 已落地）**：
  - 方法论移植：`methodology.py` + `config/film/yoko-skills/`（12 个技能包）+ `stage_sessions.py` + **两段式出稿 `mode=clarify|draft`**（对齐轮不出 Artifact 不锁稿，出稿轮过 schema 且 `auto_lock=False`）；
  - S07 资产清单：`asset_manifest.py` 解析 ```` ```yoko-assets ```` 块并与模型字段合并，S07 审阅窗「采用本稿到画布」；
  - S08/S09 门禁：`D10`（首图自动候选、人工确认与锁清单后才可消费，`asset_manifest_not_locked` 闸门）、S09 `cinedance.py` / `cinedance_compile.py`（三轮复核 + Seedance 2.5 五段 / Seedance 2.0 十二段 / MiniMax H3 五段模型专用提示词编译）；
  - 71 技能勾选注入：`skill_catalog.py`（平台按 id 解析正文，未勾选零上下文）；知识库三态 `knowledge.py`；色卡 `palettes.py`。
- **剪辑与成片链**：剪辑工程（媒体池 + 多轨时间线 + 分镜镜头网格 + 非破坏编辑 + `timeline_export.py` 导出带裁切/多轨的 FCP7 XML 与成片）；R8 正式 Final `r8_final.py`（2K 转码 + `Decision(gate="N6")` 发布批准，`preview`/`final_video` 分型）；`assembly.py`（预览 concat）。
- **画布 / 白模 / 通道**：Toonflow 无限画布（T1 typed edges、跨窗口 presence 已验于 P6-03）；白模预演 T2 `trumanMap` + Kiln 1.6.0 已跑通真实 GLB，平台 `previz.py` 负责关键帧规格与 ShotPackage hash 关联（无渲染器时降级 `degraded_specs_only`）；P5-05 Provider 四态矩阵 `toonflow/config/providers/registry.json`（`verified/mock/unverified/blocked`）与 T-13 适配器（幂等、超时取消、不自动切付费）；已接入 MiniMax 云端 API、本机 ComfyUI（图像+视频 H3）、Ollama、WorkBuddy CLI 会员通道。
- **总账未闭合/红线（YOKO T1–T7 与约束）**：
  - T7 多租户/会员登录/支付：**确认不做**（D7，保持 `FEATURE_GATED_OFF`）；
  - Q4：**本地优先、不自动切付费**（任何付费/积分通道切换须人工批准）；
  - 所有外部渠道接入均需登记「能力 / 价格口径 / `secretRef`」，且**人工闸门（D10 资产采用、N6 发布批准）不能被 Agent 代签**；
  - 批次 D（S01→S09 新方法论下完整端到端）按 YOKO §9.9 标记为尚未执行（客观状态）；Y9 已实现按阶段勾选注入（YOKO §9.7 变更，负责人已补签）。

### 5.2 能力适配映射表（即梦能力 → 本项目模块与落点）

| 即梦能力（来源） | 本项目现状对应 | 适配策略（推荐落点） | 优先级 |
|---|---|---|---|
| **即梦云端媒体模型作为新 Provider 通道**（Seedream 图 / Seedance 视频 / SeedAudio 音频 / 3D） | 已有本地 ComfyUI、MiniMax API、WorkBuddy CLI 会员；P5-05 四态矩阵 `registry.json`；S09 提示词编译已支持 Seedance 2.5 / 2.0（`cinedance_compile.py`）但**没有对应出图/出片执行通道** | **作为「付费云端候选 Provider」接入 fork 媒体生成与平台 `image_provider`**（标 `budget.model="subscription"`，不自动切）；调用走**官方 CLI 子进程**（`node create … --run --credit-ceiling` / `jimeng-novel generate-* --no-canvas`），回执接 `provider`/`model_id`/`elapsed_sec` 入平台 Artifact | **P0（核心价值）** |
| **预算上限 `--credit-ceiling` + 退出码 10（HITL 报价暂停）** | 平台已有 `Decision` / `approved_by` / `generation_jobs`（可取消作业）与 U16 取消；缺「外部积分预算上限与报价暂停回执」 | 平台新增报价审批挂起状态：CLI 返回退出码 10 ⇒ 转成平台的 `credit_approval_required` 作业状态（不落锁、不扣费），展示报价给用户，用户确认上限后写 `Decision` 并带 `--credit-ceiling` 续跑 | **P0** |
| **本地模型产出导入云端画布做后编辑（`--import-kind external_generated`）** | 本地 ComfyUI 出图/出片已通；S07 资产可上 Toonflow 画布；但**没有云端超清/视频改图/原片复刻后编辑** | 打通「**本地低成本出样 → 导入即梦画布做精选后编辑/超清**」混合链路：本地 ComfyUI 生成 → 上传即梦 `external_generated` → 调 `upscale` / `cutout` / `recreate`（仍须积分确认）→ 产物回平台资产库走 **D10 自动候选**（`SYSTEM_AUTO`/`pending`/`locked=false`） | **P0/P1** |
| **角色/场景卡（`role`/`scene`）+ `cast/<角色>.<造型>` 可读 key + 自动连线** | 平台 D10 资产 `asset_key` + `asset_manifest`（kind 为 `character/scene/prop/shotFrame`）；Toonflow 画布节点有 `asset_key` 关联但无造型/版本可读路径体系 | 借鉴 `key` 命名规范（`cast/<角色>.<造型>`、`scene/<场景>.<版本>`、`E<集>/S<镜>`）映射到平台 `AssetIdentity.asset_key` 与画布节点 `data.assetRef`；`node batch` 一次事务建多卡思路复用到 S07「批量把资产上画布」的幂等写入 | **P1** |
| **58 项 `node tool`（三视图、表情宫格、局部重绘、扩图、图层拆分、多机位九宫格、擦字幕、抠像等）** | 平台/ fork 目前只有基础生图、超分能力零散；缺少角色三视图/表情一致性工具矩阵 | 不接全部 58 项（防膨胀）。**精选短剧刚需 8 项**：`three-view`（S07 角色三视图）、`expression-grid`、`close-up`、`outpaint`、`partial`（局部重绘，配合 D10 生成新候选）、`multi-camera`（多机位九宫格，配合 T2 机位参考）、`erase-subtitles`、`upscale`；封装为 fork 媒体节点工具或平台后编辑接口，结果一律登记为 **D10 候选** | **P1** |
| **Draft 样片 → Final 两段式省积分** | S09 CINEDANCE 有「生成单元候选 vs 确认」；P5-08 有 PreviewMP4（但它是拼接样片，不是模型级低清试拍）；R8 是正式 2K 拼回 | 把 **480p 样片试拍**接入镜头墙：先用 `Seedance_2.5_draft` / 本地 H3 出低清样片（标 `output_kind=preview`）→ 人工确认 → `node finalize` / `--draft-task-id` 转 1080p/4K → 才进入 `r8_final.py` 正式 Final 候选（符合「Preview 不冒充 Final」） | **P1** |
| **本地零积分审片 `frames` 与合成 `compose` + 字幕对齐 `transcribe`** | 平台 `assembly.py` / `timeline_export.py` 已用 ffmpeg 合成，`sample_qa.py` 有抽帧 QA；缺「给人工看的带时间码多镜审片拼图」与「服务端台词对齐字幕」 | 复刻 `frames` 思路到 `shotWall` / 镜头墙审片弹窗（ffmpeg 抽帧拼 3×3 审片图带时间码与文件名，本地零成本、可离线跑 pytest）；`compose` 的「自动把冲突旧文件移入 `old/` 不覆盖」逻辑吸收进时间线导出；`transcribe` 对齐字幕列为可选云端增强 | **P1（审片拼图）/ P2** |
| **工作流模板（`workflow` + `snapshotDigest` 快照锁）** | 平台 `original_chain.py` / `orchestration.py` 有原创 DAG 链，`handoff_t5.py` 有幂等三元组；无「画布分组 → 模板 → 按变量组合批量运行」 | 暂不照搬云端 `workflow`（避免在平台之外再造第二套 DAG，违背 D2）。**借鉴两点**：① 用 `expected-snapshot-digest`（等价于平台已有的 `content_hash` / `expected_revision` CAS）保护批量模板实例化；② 「变量组合 `combos` 批量报价确认后一次跑」用于电商/海报类多 SKU 资产批产 | **P2** |
| **导演台（`director`：3D 场景 JSON + `apply` 原子改场景 + 本机浏览器导出）** | T2 白模预演已有 `trumanMap`（three.js）+ Kiln 渲染 + `previz.py`（与 ShotPackage 关联、hash 留痕）；S09 有「场景空间图」草稿 | **不重复建设**：继续用我方 `trumanMap`（无第三方 ToS 风险、本地零积分）。借鉴导演台交互：把 `director apply` 的「声明式原子场景操作列表（改站位/改机位/加关键帧 → 版本原子递增）」引入 `trumanMap` 的 agent 工具，并让 `previz.py` 关键帧规格可回指 S09 的 `generation_units` | **P2（机制借鉴）** |
| **短剧白模预演脚本 `previs/`（Blender / three.js 本地渲染 MP4）** | `previz.py` 目前无渲染器时 `render_status=degraded_specs_only`（只产规格不产视频） | 参考其「分镜 JSON → 场景布局 → 本地渲染器输出 MP4」机制，优先在 **fork `trumanMap`（已有 three.js）** 补齐按 `generation_units` 自动播放运镜并录制 MP4 的能力（避免强制用户装 Blender），保持零云端积分 | **P2** |
| **DreamScript `script outline/episode` 云端写剧本** | 我方九阶段 `generation.py` + `methodology.py`（已移植洋子 yoko-skills）+ 两段式 clarify/draft + 本地修订 `manual_revision_api.py`（支持按意见改稿、不额外按字数扣云端剧本费） | **不建议作为主链替代**：DreamScript 按字数扣费且总价不可预估、不支持按意见局部修改，与我方「锁稿版本 + 人工修订 + 九阶段锁稿链」冲突。仅在负责人明确指定「用即梦 DreamScript 写」时作为可选输入源 | **不纳入主链（候选可选）** |
| **个人/团队空间（`space`）与企业 OpenAPI** | D7 / T7 已定：**不做多租户/会员支付**；平台只有本地单用户/项目边界 | 平台侧**不引入团队空间租户概念**（守 T7 决策）。若用户用即梦团队积分，CLI `--team-id` / `space use team` 只作为**外部 CLI 通道的运行参数**传给即梦，不写进平台租户表 | **守 D7 边界** |
| **官方随包 Skill 与 Agent 协议设计** | `skill_catalog.py` 已有 71 项按 id 白名单注入；`skills_api.py` 技能接口 | 借鉴三点：① 所有媒体/工具接口补 `--dry-run` 式「只返回计划与未验证项」能力，让前端「预演注入」也能预演出图计划；② 统一错误 envelope 保留 `invocationId`/`reason_code`；③ 结果文件冲突**不覆盖、自动移 `old/` 留档**（平台已有版本不覆盖纪律，文件落盘同样沿用） | **P0（低成本高价值）** |

### 5.3 集成架构拓扑（建议）

遵循 **D2（证据在平台，画布在 fork）** 与 **Q4（不自动切付费）**：

```
前端（原创工作台 / 镜头墙 / 画布）
  ├─ 预算确认弹窗：展示外部报价（积分）→ 用户点确认（approved_by）→ 平台落 Decision（或 job 批准记录）
  └─ Provider 切换选择：本地 ComfyUI（默认免费） / WorkBuddy 会员 / 即梦云端（付费候选，人工选择）
        ▼
平台 Django（platform/core/film_bridge/）
  ├─ generation_jobs.py / assets_api.py：加 provider="jimeng" 分支（只增不改）
  ├─ jimeng_bridge.py（新增薄封装）：平台侧记账与作业编排，调用 fork 本地媒体/CLI 执行路由
  │    · 结果只登记 D10 自动候选（assets.add_candidate(origin="SYSTEM_AUTO", approval="pending")）
  │    · 写回执 provider="jimeng.cli" / model_id / credit_quoted / credit_actual（只记用户授权额度内实扣）
  └─ image_provider.py：登记 ProviderEndpoint（endpoint_id="jimeng.canvas.cli", kind="subscription",
       price_note="即梦积分（以服务端报价与实扣为准）", secret_ref="oauth:cli-profile:<name>"）——不存 token
        ▼
Toonflow fork（apps/server）：
  └─ utils/providers/jimengCli.ts + registry.json 新增通道：
       · adapter="cli"，四态按真实探测（未安装→unverified/blocked、未登录→unverified 提示授权、实测出片→verified）
       · 以受控子进程调官方 CLI（--non-interactive --format json），复用 P5-05 的幂等 / 超时杀进程树 / 参数脱敏机制
```

> **进程调用安全细节（直接借鉴本次安装源码分析）**：调 `dreamina-canvas` 务必带 `--non-interactive --format json` 与显式 `--credit-ceiling`，**绝不传 `--yes`**（`--yes` 无金额上限）；传超时或用 `AbortSignal` 取消时，**杀整棵进程树后必须再用 `submitId` 查原任务**（取消本地子进程不会取消服务端已受理的任务——与 WorkBuddy CLI 的教训同理）；下载文件写临时目录再原子落位，绝不覆盖已有交付文件。

---

## 6. 可参考建议与分批复刻路线图

### 6.1 按 ROI 排序的三批建议

**第一批 P0：低耦合、不碰生产锁稿语义、立即见效**
1. **把「退出码 10 + `--credit-ceiling`」的报价挂起机制移植到平台出稿/出图作业**：外部付费通道报价超预算或需确认时，返回结构化 `credit_approval_required`（附单价、预计积分、余额），人工确认后落 `Decision` 续跑。与已有的 U16 可取消作业自然衔接。
2. **即梦画布 CLI 作为「付费云端候选 Provider」接入四态矩阵**（`registry.json` 声明 + fork 子进程适配器 + 平台 `ProviderEndpoint` 登记）：
   - 默认不自动使用（`Q4`），用户显式选「即梦云端」才调用；
   - 四态口径：`mock`（本地假 CLI 脚本测异常路径）/ `unverified`（已安装未登录或未真出片）/ `blocked`（未装 CLI / 未登录调用被拦）/ `verified`（真实出图且核对文件 sha256 与回执）；
   - 登录沿用 CLI 官方 `auth login` + `auth wait`（或短剧 `login`），复用我们刚做熟的「连接配置弹窗 + 链接展示 + 轮询状态」交互模式。
3. **即梦后编辑小闭环（验证 `external_generated` 导入价值）**：本地 ComfyUI 出 1 张图 → `resource upload` → `node create --import-kind external_generated` → 用户批准积分上限后 `node upscale image` → 产物下载回平台登记为 D10 候选。用这一条最小链验证跨平台素材回流与权利链。

**第二批 P1：把短剧剧组方法论吸收进 S07/S09 与镜头墙（机制自研 + 部分调 CLI）**
4. **角色造型/版本命名与造型卡参考**：在平台 `asset_key` 与画布 `assetRef` 引入 `cast/<角色>.<造型>` 语义，并在 S09 `reference-map`（素材职责）里支持「造型版本锁定」；角色一致性工具优先调 `three-view` / `expression-grid` / `close-up`（结果全走 D10 候选）。
5. **镜头墙「本地零积分审片拼图」+「480p 样片试拍 → 人工确认转高清」**：前者纯本地 ffmpeg 实现（自研代码、零外部依赖风险）；后者接入样片模型（或先用本地 H3 低分辨率样片实现，再按用户批准接即梦 Draft）。
6. **精选节点工具接入画布右键菜单**：把局部重绘（框选矩形 → 填提示词 → 报价确认 → 生成新候选节点）、扩图、多机位九宫格、打光、擦字幕接入 Toonflow 画布节点的派生动作（保留源节点不动，产物作为新节点/新候选，与画布不可变版本语义一致）。

**第三批 P2：进阶编排与 3D 深化（有明确业务需求再做）**
7. **多 SKU 变量组合批产（借鉴 `workflow` combos 与快照锁）**：用于电商海报/多角色物料批量生成，复用平台 CAS `expected_revision` 与 `content_hash` 做快照校验，不在平台外另造 DAG。
8. **白模预演出片本地化**：借鉴短剧 `previs/` 的「分镜 → 运镜时间轴 → 本地 MP4」，在 fork `trumanMap` 里按 S09 生成单元自动运镜并渲染参考视频，输出显式标 `output_kind=preview` 并挂 `shot_set_hash` 到 ShotPackage。
9. **云端剧本 DreamScript**：保持默认走我方九阶段方法论出稿；DreamScript 仅在负责人明确批准「按字数扣即梦积分写剧本」时作为可选输入源，产物导入后仍须走我方阶段 schema 与人工采用锁稿。

### 6.2 复刻验收判据建议（写入对应任务计划时直接可用）

- **模型边界诚实标注**：所有前端模型下拉与文档必须区分「模型目录可见」与「本账号实测生成可用」；未真机出片的模型状态标 `unverified`，严禁因为 `model ls` 返回就标 `verified`（直接采纳即梦「目录可见与生成能力验收分别确认」的原则）。
- **积分审计可追溯**：每次即梦渠道生成在平台 Artifact `meta` 记录 `credit_quoted`、`credit_ceiling`、`credit_actual`（取回执实扣，不用余额差推算——即梦 Skill 也明确禁止用余额差推算扣费）、`submitId`、`invocationId`、`teamId`（若用团队积分）。
- **零自动切通道测试**：即梦未登录 / 额度不足 / 返回 `SUBMIT_REJECTED` 时，平台作业必须显式失败并给中文原因，**不得自动回落到 WorkBuddy 或 MiniMax API**。
- **D10 闭环测试**：即梦生成的每张图进入资产库后均为 `approval=pending`、`locked=false`，未经 `assets/confirm` + `assets/lock` 不得进入 S08/S09 消费集。

---

## 7. 约束说明（红线与风险）

| # | 约束类别 | 具体约束（必须遵守） |
|---|---|---|
| **C1** | **付费与积分红线** | 即梦云端生成、后编辑（超清/抠图/补帧/改视频/复刻/翻译）、短剧 `node tool`、DreamScript 均**消耗真实积分/资金**。调试与自动化测试阶段只用 `--dry-run`、`credit estimate`、`quote`、`schema` 或本地 mock CLI；真实付费联调须负责人单独批准预算上限（`--credit-ceiling`），Agent 绝不自行传 `--yes` 或 `--credit-token`。 |
| **C2** | **不自动切付费（Q4）** | 本地 ComfyUI 与即梦云端互为人工可选候选；本地失败不自动切即梦，即梦失败也不自动切其他付费 API。切换必须由用户在界面显式选择并留痕。 |
| **C3** | **D2 不双写与人工闸门** | 外部画布节点 ID（即梦 `projectId`/`nodeId`/`resourceId`）与外部任务 ID（`submitId`/`thread_id`/`run_id`）只作为平台 `Run.params` / `Artifact.meta` 的**外部引用字段**存储，证据与采用状态仍以平台锁稿、`Decision`、资产确认/锁定为准。平台不能因画布已生成而自动锁稿。 |
| **C4** | **T7 不做多租户 / 会员支付** | 平台不自建团队空间、充值、会员售卖（D7 已签字确认不做）。即梦团队积分只作为外部通道属性透传，不在平台内实现团队账本或钱包。 |
| **C5** | **模型边界不夸大** | 不得声称「即梦支持本地模型/自定义模型」——它只支持**服务端目录内且账号有权使用的模型**；外部模型产出只能以素材身份导入。`localModel` 字段属于桌面宿主协议，禁止包装成「已打通本地模型调用」写进验收。 |
| **C6** | **AI 水印与合规标识** | 官方 Skill 与指南明确：产物角落「AI生成」水印是**法规要求的合规标识**。我方后处理、剪辑、导出流程**不得抹除、裁切、遮盖该标识**；短剧 CLI 会自动复用服务端原图（不带下载件角标），后续成片合成与导出仍须按法规保留显式 AI 生成标识与说明。 |
| **C7** | **肖像权、IP 与真人授权** | 借鉴即梦 Skill 底线：不生成真实名人/公众人物/未授权 IP 角色形象；用户提供真人照片/声音须确认本人授权；我们的镜头与提示词检查（`cinedance` / `rights.py`）继续保留该约束，不因为换用即梦渠道而放松。 |
| **C8** | **第三方软件许可与 ToS 边界** | ① `dreamina-canvas` 与 `jimeng-novel` 为**闭源二进制**（附带 Skill 文档与 JS 运行时，未见开源许可证声明，许可状态标 **待确认**）：可安装调用，但**不可反编译复制其二进制代码作为我方代码分发**；若未来要做进桌面安装包随产品分发，须向字节官方确认再分发授权（当前建议让用户按需运行官方安装器，我方只做探测与调用）。② 不绕过官方 CLI 去抓包伪造私有 HTTP 请求头（`X-Tt-Cli-*`），避免违反服务条款与触发风控。③ 短剧 `previs/` 里的 `blender_previs.py` / `render.mjs` 等脚本同属闭源包一部分，只借鉴其工作流机制自研，不直接拷贝分发。 |
| **C9** | **桌面环境与依赖约束** | 导演台图片/视频导出需要本机浏览器渲染（且非桌面 CLI 不支持「本地剪映导出」）；`jimeng-novel` 需要 **Python ≥3.10 + Node ≥18 + ffmpeg ≥4.0**（本地 `frames`/`compose` 需要 ffmpeg）；Windows 凭据库依赖同一系统用户会话。若纳入 `启动项目.ps1` 的健康检查，只能做「CLI 文件存在 + `--version` / `schema` 只读探活 + 登录状态只读查询」，**绝不在开机脚本里触发任何生成或积分消耗**。 |
| **C10** | **未验证项清单（不臆造）** | ① 各云端模型当前真实积分单价与视频秒数成本未实测；② 未列文档但已上线的模型 key 能否透传成功（§3.1 推断）未实测；③ `transcribe` 语音转写具体积分计费规则官方标注「待确认」；④ 官方二进制再分发授权未确认。以上在拿到负责人登录与预算授权前保持「待验证」。 |

---

*附：本次全部原始证据已留档于 `output/jimeng_cli_research/`（安装脚本原文、`canvas_schema_root.json` 752KB 契约、`canvas_schema_tree.txt`、`novel_schema_*.json`、`novel_node_tools.json`、两份 SKILL.md、完整飞书文本 `doc_*_full.txt`、Go 符号与错误串提取结果），可供后续实现 Agent 直接查阅核对。*

> **后续深化拓展（2026-12-24）**：以本方案 §5.2 为基准点的四大能力域深度适配策略已独立成文，见 `docs/reference/JIMENG-DEEP-ADAPTATION-STRATEGY.md`（九阶段工作流 / 平台 Agent / 平台画布 / 专业生成 Skills 的具体字段、状态机与实施路线）。
