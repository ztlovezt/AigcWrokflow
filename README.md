# AI 影视创作工作流 · AigcWrokflow

本仓是 **AI 自媒体赛道**工程体的**公开发布镜像**。

## 仓库分工

| 仓库 | 内容 | 可见性 |
| --- | --- | --- |
| `ztlovezt/Toonflow-app` | Toonflow fork 主体代码与完整提交历史 | private |
| `ztlovezt/AigcPlatform` | platform 主体代码（Django/DRF 证据与业务事实权威层） | private |
| `ztlovezt/AigcContract` | 共享契约（config/）与阶段脚本库（scripts/） | private |
| `ztlovezt/AigcGovernance` | 治理文档（docs/ 台账全集）与验收证据（output/） | private |
| `ztlovezt/AigcWrokflow` | **本仓**：公开镜像（门面） | public |

## 目录说明

| 路径 | 内容 |
| --- | --- |
| `docs/architecture/` | 画布契约、多租户边界 |
| `docs/contract/` | ContextManifest、冻结、阶段、ShotPackage |
| `docs/reference/` | 总账 YOKO-FEATURE-MAP、Provider 矩阵、来源许可图 |
| `docs/verification/` | E2E 验证报告 |
| `docs/upstream/` | 上游持续合并 Runbook 与检查清单 |
| `docs/legal/` | 许可与授权声明（SBOM、资产清单、授权复刻声明、Tela 许可备注） |
| `docs/governance/COMMIT-CONVENTION.md` | **四仓提交规范** —— 贡献者与自动化 Agent 的操作手册 |
| `platform/` | Django/DRF 后端 + film_bridge 证据层 + 平台前端工作台 |
| `toonflow/` | Toonflow fork 的 TypeScript 主体（apps/ 与 packages/） |
| `output/reports/` | 交付报告 |

## 内部文档去哪了

治理台账全集、阶段执行计划、基线证据与验收报告在 **private** 的 `ztlovezt/AigcGovernance`。
其中 `SKILL-SOURCE-LEDGER.md` 登记了洋子专有资产的逐包 SHA-256，
属于**授权随包分发**范围而非**公开索引**范围，故不落在本公开仓。

## 架构要点

两个后端、两套前端，不是同一进程：

- **`platform/`（端口 8000）** —— Django 5 + DRF，负责采集证据链（T1/N0–N8）、
  视频复刻链（T5/R0–R8）、原创九阶段的证据与锁稿层（T6/film_bridge）。
  它是**证据与业务事实权威**。
- **`toonflow/`（端口 3000）** —— Bun + Express + Vue 3 的本地 fork，
  提供主界面、Agent 运行时、媒体/节点/插件体系、filmBridge 代理。
  它是**页面与执行宿主**。

双向调用：

- `toonflow:3000 /api/filmBridge/*` → `platform:8000 /api/film-bridge/*`
- `platform → toonflow:3000 /api/agent/session/*`、`/api/providers/workbuddy/v1`
- 两者共享同一份 `config/` 契约与 `toonflow/data` 只读数据

## 参与开发

先读 [`docs/governance/COMMIT-CONVENTION.md`](docs/governance/COMMIT-CONVENTION.md)：
四仓速查、落点前缀约定（`tf:` / `pf:` / `ct:` / `gv:`）、分支策略、提交信息格式、
提交前三道门禁、跨仓协同规则与已知故障排查。

## 许可

第三方依赖清单见 `docs/legal/SBOM.csv`。