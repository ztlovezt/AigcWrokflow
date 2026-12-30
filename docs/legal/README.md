# docs/legal/ —— 合规与权利台账

> **owner**：安全/权利 owner（asset-rights）
> **对应执行计划**：P0-02（Asset BOM 与媒体授权闸）、P0-03（Higgs Field 许可证据或回落决定）

---

## 1. 目录内容

| 文件 | 对应执行计划项 | 说明 |
| --- | --- | --- |
| `ASSET-BOM.csv` | **P0-02** | 资产权利台账（UTF-8 with BOM，Excel 直开）。**D6 硬前提的判定载体** |
| `HIGGSFIELD-LICENSE.md` | **P0-03** | Higgs Field 许可证据与引用边界（**D14 硬前提的判定载体**） |
| `BASELINE-LICENSE.md` | **P0-01** | Toonflow fork 基线（v2.0.12 / `2112d7cd…`）的 LICENSE 原文、tag→commit 映射、许可变更历史、第三方依赖归属摘要与传染性许可核查结论（**D1 基点与许可快照的归档载体**） |
| `SBOM.csv` | **P0-01** | 第三方依赖清单（109 项），逐项含版本/作用域包/许可标识/许可证证据链接（**「第三方依赖逐项有归属」的载体**） |
| `PLUGIN-OPEN-PREREQ.md` | **P0-04** | 插件开放四项前提提交方案（**不在安全/权利 owner 的写范围，仅列出，不改动**） |

> 本目录共 5 份 owner 交付物 + 1 份主控记录，分属三位 owner，**文件名互不重叠**：
>
> - **安全/权利 owner**：P0-02 `ASSET-BOM.csv`、P0-03 `HIGGSFIELD-LICENSE.md`
> - **Toonflow 基线 owner**：P0-01 `BASELINE-LICENSE.md`、P0-01 `SBOM.csv`
> - **Agent/插件安全 owner**：P0-04 `PLUGIN-OPEN-PREREQ.md`（不在本 owner 写范围，**不要动它**）
>
> 另外 `P0-ACCEPTANCE.md` 是**主控 agent 的复核记录**（非 owner 交付物）。

---

## 2. 两个硬前提闸门（执行计划 §3.1）

### 2.1 D6 —— 媒体授权闸

> **判定方式**：`ASSET-BOM.csv` **每行非空且有许可字段**；
> 不满足则该媒体**不进入交付包**。

台账里的「不进入交付包」用两个字段表达：

- `allowed_use = do-not-distribute` → **禁止**进交付包
- `submission_path` 留空 → 该资产**不进入交付包**

当前 64 行台账中，**32 行**为 `do-not-distribute`（洋子专有层、品牌标识、官方媒体、
第三方再发布整理稿、Higgsfield 商标资产），**全部 `submission_path` 留空**。

#### 2.1.1 原 UNKNOWN 资产：2026-12-03 负责人裁决已解除禁止分发

> **本节为裁决后的现行口径**（原「UNKNOWN 待审」状态已被负责人裁决取代）。

台账中原 **33 行** `license=UNKNOWN` 的资产——洋子 12 个专有技能正文、
`film-lira-assets/references/*.md`（含 `source.md` 21917 B 的 LIRA 提示词方法来源）、
200 位导演色卡肖像、洋子品牌标识与官方影片/二维码/公示图、飞书知识库整理稿译文、
Higgsfield 自有 logo/icon——**2026-12-03 负责人裁决：确认能用（本地安装使用中），
无需「禁止分发」，全部进行复刻和构建**。

裁决已落入台账（33 行全部更新）：

| 字段 | 裁决后取值 |
| --- | --- |
| `license` | `PROPRIETARY（洋子专有·负责人授权）`；Higgsfield logo/icon 为 `MIT（版权）·商标权保留（负责人确认使用）`——**如实记录授权来源，不虚构 SPDX** |
| `allowed_use` | `distributable` |
| `review_status` | `APPROVED`（含撤销 yokoMark.svg 原 `REJECTED`——原 D6「Logo 仍不使用」由负责人裁决解除） |
| `reviewed_by` / `reviewed_at` | `负责人（2026-12-03 裁决）` / `2026-12-03` |
| `submission_path` | 按计划 §6.2 工作区布局填复刻落地位置（`toonflow/packages/skills/…` 等）；仓库内已有文件保持原路径 |

**保留的风险提示（写入各行 `notes`，不随裁决消失）**：

- 社群二维码（yokoQqGroup/yokoWechat）指向洋子官方社群，复刻会将用户引流至第三方社群，建议 P5 落地时替换为自有入口；
- 定价/公示截图（shouling*/x6*）为洋子商业内容，复刻展示需自行确认时效与准确性；
- `yokoMark.svg` 与 Higgsfield logo/icon 涉及**商标权**（不随使用授权/MIT 转移）；
- `directorPortraits/` 含真实导演肖像/姓名，涉及**肖像权与姓名权**。

以上四项对外分发以律师复核为准（负责人确认律师已复核）。

**台账维护注意**：`tools/legal/build_asset_bom.py` 的硬编码事实表仍是裁决前的
`UNKNOWN` 口径；重跑时**必须带 `--merge-existing`**（默认保留人工审核列），
本裁决记录在 CSV 中不会被脚本重置；**禁止用 `--force` 重建**（会丢失裁决）。

### 2.2 D14 —— Higgs Field 许可闸

> **判定方式**：`HIGGSFIELD-LICENSE.md` 含**可点击仓库地址、版本、LICENSE 原文**，
> 或明确的「回落自撰」决议。

**当前结论：✅ 成立（许可证据成立，可直接引用）。**
详见 [`HIGGSFIELD-LICENSE.md`](./HIGGSFIELD-LICENSE.md)。

---

## 3. ⭐ 构建强制调用点（**已接入**）

> **强制调用点 = `scripts/start_workbench.sh` 的「①c」步骤**
> （内部调用 `scripts/08_legal/check_asset_bom.sh`，Windows 另配 `.bat`）
>
> **位置：前端构建之后、runserver 之前** —— 正是「产物里可能混入未登记媒体」的时刻。
> 闸门失败 → **退出码 1 → 中止启动** → 不可能带着未授权资产对外提供。

| 项 | 值 |
| --- | --- |
| 强制调用点 | `scripts/start_workbench.sh` ①c 步骤 |
| 闸门脚本 | `scripts/08_legal/check_asset_bom.sh` / `.bat` |
| 底层检查器 | `tools/legal/asset_bom_check.py` |
| 薄封装 | `tools/legal/check_asset_bom.py` |
| 台账 | `docs/legal/ASSET-BOM.csv` |
| 默认扫描目录 | `platform/core/static` |
| 默认模式 | strict（`PENDING` 即违规） |
| 退出码 | `0` 干净可打包 / `1` 有违规不得打包 / `2` 用法或环境错误 / `4` 缺依赖 |
| 逃生阀 | `ASSET_BOM_SKIP=1`（仅本地排查，**不得用于交付/打包**） |

### 已裁决

- **`scripts/start_platform.sh` 不接入。** 该脚本是纯后端启动，不产出前端静态资源，
  不存在「产物混入未登记媒体」的时机；Asset BOM 闸门针对的是**交付包/前端产物**，
  挂在前端构建链路上是正确的位置。
- **`platform/core/management/commands/` 不加 Django 管理命令** —— 会改
  `platform/core` 业务代码，超出 §6.1 授权范围，明确不做。

完整说明见 [`../../tools/legal/README.md`](../../tools/legal/README.md) §2。

---

## 4. 快速自查

```bash
# 跑闸门
bash scripts/08_legal/check_asset_bom.sh

# 重建台账（改事实请改 tools/legal/build_asset_bom.py 的 _rows()，别手改 CSV）
python tools/legal/build_asset_bom.py

# 机读结果
python tools/legal/asset_bom_check.py --bom docs/legal/ASSET-BOM.csv \
    --scan platform/core/static --json --strict
```

---

## 5. 登记与授权纪律（原「净室纪律」，2026-12-06 更新）

本目录登记**来源、版本、许可/授权、内容指针或正文、哈希与判定结果**。负责人已确认本项目授权范围内可读取、复刻洋子安装目录与已授权正文；当时「未读取 stable/」的历史记录不改变。

- ✅ 已授权内容可复刻与导入，但必须在 `SKILL-SOURCE-LEDGER.md`、`ASSET-BOM.csv` 或其他对应台账登记
- ✅ 记录文件名、版本、来源、字节大小、SHA256、许可/授权、适配差异与验收证据
- ❌ 新增第三方内容不因洋子授权自动获得许可；未登记/未授权内容不得进入交付包
- ❌ 不伪造来源、许可、签字或实测证据；秘密不得进入台账或日志
- ✅ 上游 LICENSE 全文抄录属许可证文本本身，为满足 MIT「随副本保留声明」的要求所必需

> 原净室环境隔离已解除；解除的是「不得读/不得给实现者」的流程限制，不是登记与发布义务。现行规则见主计划 §0.2、§1.5 与 P6-07。
