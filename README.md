# AigcWrokflow

> AI 影视创作工作流 · 工程与代码同步仓库（自 `AI自媒体赛道` 工作区快照）
> 同步时间：2026-12-29

## 目录结构

| 路径 | 说明 |
|---|---|
| `platform/` | Django 平台侧（`core/film_bridge` 桥接、总导演 4 写工具、代理会话 API、测试） |
| `toonflow/` | Toonflow 前端/服务端 fork（含 P8 批次一与 P6-06 关闭态硬闸改动） |
| `rea-video/` | rea-video 逆向拆解与复刻工具包 |
| `docs/` | 总账与许可台账（`reference/YOKO-FEATURE-MAP.md`、`legal/*`、`upstream/*`） |
| `scripts/` `tools/` `config/` `spec/` `tests/` | 脚本、工具、配置、规格与测试 |
| `output/` | 交付报告与验收证据（`verification/p606_20261229/` 为 P6-06 关闭态实测证据） |
| `kaiji-local/` `Skills/` `comfy_workflows/` `social-account-doctor/` | 配套工具与素材 |

## 关键文档

- **总账**：`docs/reference/YOKO-FEATURE-MAP.md`（Y19–Y28 与开放项登记见 §1.3 / §1.3.1；实施记录见 §9.11–§9.13）
- **许可台账**：`docs/legal/SKILL-SOURCE-LEDGER.md`（§10 技能包哈希、§11 色值、§12 第三方依赖）、`docs/legal/AUTHORIZED-REPLICA-NOTICE.md`
- **上游合并**：`docs/upstream/CONTINUOUS-MERGE.md`（R1–R10 回归清单、C1–C9 定制保护清单）
- **迭代方案**：`output/reports/2026-12-28_洋子V3.5V3.6_迭代方案_v2_负责人确认修订版.md`（含「批次执行记录」章节）

## 排除口径（有意不纳入）

本仓库只同步**工程路径与代码**，以下内容按运行态/大体积/凭据风险排除：

- **凭据**：`.env` / `*.key` / `*.pem` / `*.p12` / 令牌与凭据 JSON
- **运行数据**：`apps/data/`、`data/nativeAccounts/`（CLI 登录态）、浏览器 `AppData/`、`data/tools/` 运行时缓存
- **本地数据库**：`*.sqlite3` / `*.db` / `output/backups/`
- **依赖与构建产物**：`node_modules/`、`.venv/`、`__pycache__/`、`dist/`、`build/`
- **中间产物**：`out/`、`.film-backups/`、`restored/`、`_bili_work/`、`_qa_g1/`、`downloads/`
- **大体积媒体与模型**：视频/PSD/模型权重/归档包；第三方 `.exe` 二进制
- **可再生成的验证历史**：`output/verification/` 仅保留 `p606_20261229/`

> `toonflow/` 与 `rea-video/` 在本仓库中以**普通文件树**形式纳入（不含各自内层 `.git`），以便克隆后即可直接浏览与构建；两者的完整提交历史仍保留在各自上游与本地裸库 `.git/forks/toonflow.git`。

## 构建与验证（toonflow）

```bash
bun install --frozen-lockfile
bun run routes      # 路由生成（勿手改 router.ts）
bun run typecheck
bun run build
```

> 仓库要求 `bun@1.4.5`。`typecheck` 在上游基线上存在 1 条 `.hutch/devkit` 错误，属既有问题。

## 平台侧测试

```bash
cd platform
python -m pytest core/film_bridge/tests -q
```
