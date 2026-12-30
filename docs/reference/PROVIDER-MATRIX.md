# Provider/CLI 全适配矩阵（P5-05 / Y16 / T4）

> **2026-12-15 补正（只增不改）**：`workbuddyCli` 已升 **`verified`** —— 绕过系统 CLI 1.0.10 + Node v26 崩溃后，实测读取 **17 个会员模型目录**，`hy4flash-free` 真实 S01 出稿成功（artifact 433）；`secretRef` 已修正为私有目录 session（原 `CODEBUDDY_AUTH_TOKEN` 为死常量）；**会员生图（`image`）已真实出图（1024×1024 / 36.2s）并接入媒体节点与资产库**（消耗会员积分，不自动切付费）。详见 `docs/handover/WorkBuddy-CLI前端接入与登录适配_2026-12-15.md`。

> 生成时间：2026-12-14T15:26:00.256Z ｜ 注册表版本：1.0.0 ｜ 事实源：`toonflow/config/providers/registry.json`（声明）+ 实时探测（currentEnv）
> 四态：已验证（实测证据）/ mock（本地模拟如实标注）/ 未验证（缺凭据预留）/ 阻断（不可用显式失败）。**不自动切付费**：任何通道不可用 ⇒ 显式失败 + 安装指引，不改道其它付费通道。
> **2026-12-14 重要更新**：WorkBuddy CLI 的程序黑名单阻断（reg.exe）**已解除**（见「异常路径用例」下方说明），当前仅剩 **CLI 登录态**待人工 `/login`。

## ✅ 已验证

| 通道 | 能力 | 预算模型 | 状态依据 | 当前环境 |
|---|---|---|---|---|
| 本机 ComfyUI（图片+视频）（comfyuiLocal） | image/video | free-local | P4-03 图片真机出图（768×768）/ P4-05、U4、T-08 视频真出片（107帧/4.458s/aac） | 当前环境可用 |
| MiniMax 云端 API（OpenAI 兼容）（minimaxApi） | text | pay-per-use | U3 一句话搭景端到端（50.2s 真实 GLB）+ fail-closed（key_missing 400）实测 | 当前环境可用 |
| 本机 Ollama（llama3:8b）（ollamaLocal） | text | free-local | 12-10 实测 /v1/models 200（llama3:8b）；U3 已改走 MiniMax，Ollama 保留为本地备选通道 | 当前环境受限（端点 http://127.0.0.1:11434/v1 不可达）；调用将显式失败，不切通道 |

## 🧪 mock（异常路径专用，如实标注）

| 通道 | 能力 | 预算模型 | 状态依据 | 当前环境 |
|---|---|---|---|---|
| 本地 mock LLM（异常路径用例专用）（mockLlm） | text | free-local | 如实标注：本地 mock，用于强制层与异常路径验证，不代表真实外部服务 | 当前环境可用 |

## ⏳ 未验证（预留位，缺凭据）

| 通道 | 能力 | 预算模型 | 状态依据 | 当前环境 |
|---|---|---|---|---|
| Google / Antigravity（预留）（googleAntigravity） | text/vision/image | subscription | 预留位：缺凭据，未安装/未实测；不做任何调用 | 当前环境可用 |
| Codex CLI（预留）（codexCli） | text | subscription | 预留位：缺凭据，未安装/未实测；不做任何调用 | 当前环境可用 |

## ⛔ 阻断（显式失败 + 安装指引）

| 通道 | 能力 | 预算模型 | 状态依据 | 当前环境 |
|---|---|---|---|---|
| WorkBuddy CLI（CodeBuddy Code）（workbuddyCli） | text/vision | subscription | 2026-12-14：程序黑名单已解除（移除 reg.exe）⇒ CLI 可正常启动并进入模型调用；当前唯一障碍是 CLI **登录态过期**（Authentication required，需人工执行 /login）。适配器已实现且全行为已验（mock 同契约 14/14） | 当前环境可用 |

## 安装指引

| 通道 | 检查命令 | 指引 |
|---|---|---|
| workbuddyCli | `codebuddy --version` | npm i -g @tencent-ai/codebuddy-code（本机已装 1.0.10） |
| comfyuiLocal | `curl http://127.0.0.1:8188/system_stats` | 本地部署 ComfyUI 并安装媒体 provider（localComfyui.ts 幂等安装路由） |
| minimaxApi | `检查 MINIMAX_API_KEY 是否注入（只查存在性）` | 用户注入环境变量后重启服务进程 |
| ollamaLocal | `curl http://127.0.0.1:11434/v1/models` | ollama serve + ollama pull llama3:8b |
| mockLlm | `—` | 随仓脚本，无需安装 |
| googleAntigravity | `—` | 按 Google 官方指引自装并自担条款；本项目不代装 |
| codexCli | `—` | 按官方指引自装并自担条款；本项目不代装 |

## 异常路径用例（适配器层，bun 实测 14/14）

- happy-path / invalid（parse_error）/ timeout（硬上限杀进程）/ limit（429⇒rate_limited 显式失败，**不重试不切付费**）/ cancel（协作取消）/ 重复订单（idempotencyKey 拦截）；
- **新增 `auth_required`**：CLI 输出含 `Authentication required` / `Session expired` / `Please use /login` 时，归为未登录错误码（stdout 与 stderr 均识别），**不误判为 parse_error**；
- 台账 `.agent/provider-calls.jsonl` 按值形态脱敏；预留通道（Google/Codex）显式 blocked 不发起调用；
- **真实 WorkBuddy CLI（2026-12-14 复测）**：程序黑名单已解除（`settings.json` 的 `sandbox.programBlacklist` 仅移除 `reg.exe`，其余五项保留；重启 WorkBuddy 生效）⇒ 真实调用已跑通（Bun.spawn npm shim，`--version` = 1.0.10，耗时约 32s 返回鉴权错误）。**当前仅剩 CLI 登录态过期**：需在普通终端执行 `codebuddy` → `/login` ⇒ 复跑 `codebuddy --print --output-format json "reply with the single word ok"` ⇒ 注册表 `state` 升 verified。

证据：`output/verification/p505/T13_report.json`（14/14）、`matrix_http.json`、`probe_workbuddy.json`、`cli_real_call.json`。
