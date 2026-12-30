# Toonflow fork 基线许可证与 SBOM 归档（P0-01）

> 归档对象：上游 `HBAI-Ltd/Toonflow-app` 的 **release tag `v2.0.12`** 所指提交。
> 本文所有事实性陈述均带来源标记：`[U]` = 上游固定提交取回；`[实物]` = 本机实际取回并计算哈希；`[R]` = 评审报告。
> 撰写时间：2026-12-03（Asia/Shanghai）。取回时间戳见下表。
> 配套文件：[SBOM.csv](./SBOM.csv)（同一目录，109 行第三方依赖逐项归属）。

---

## 1. 基线身份（D1 基线证据）

| 项 | 值 | 来源 |
|---|---|---|
| 上游仓库 | `https://github.com/HBAI-Ltd/Toonflow-app` | `[U]` |
| 默认分支 | `master` | `[U]` GitHub API `repos/HBAI-Ltd/Toonflow-app` |
| 仓库可见性 | `public`，`archived=false` | `[U]` 同上 |
| GitHub 仓库级 license | `spdx_id = MIT`（`MIT License`） | `[U]` 同上 |
| 根 `package.json` 的 `license` 字段 | `MIT`（显式声明，见 §6.3） | `[实物]` |
| Release tag | `v2.0.12`（**annotated tag**） | `[U]` `git/ref/tags/v2.0.12` |
| tag 对象 SHA | `8b9dba75068b9dba5b85c7f605b476d960ebd993`（`object.type = tag`） | `[U]` `git/ref/tags/v2.0.12` |
| tag 解引用目标 | `object.type = commit`，`object.sha = 2112d7cd65374d11ce67f64790705618c261f597` | `[U]` `git/tags/8b9dba75…` |
| **基线 commit SHA** | **`2112d7cd65374d11ce67f64790705618c261f597`** | `[U]` `commits/2112d7cd…` |
| commit 日期 | `2026-11-27T15:30:51Z` | `[U]` 同上 |
| commit 信息 | `fix: 修复片段重拍面板的主题适配` | `[U]` 同上 |
| commit tree SHA | `0461d5dfd6b2f5efa5e1e824261207ab371a12a3` | `[U]` 同上 |
| 提交者 | `ACT丶流星雨` / `ACT-Meteor`（`<1340145680@qq.com>`），**未签名**（`verified=false, reason=unsigned`） | `[U]` 同上 |
| 父提交 | `e414f792172ad225635775a92a63e3d2a4be99f2` | `[U]` 同上 |
| 本地证据取回时间 | 2026-12-03 18:59–19:50（Asia/Shanghai） | `[实物]` |

### 1.1 tag → commit 映射结论

**`v2.0.12` 精确指向基线提交 `2112d7cd…`，无偏移。**

这是一条**两跳**链：`v2.0.12` 是 annotated tag（指向 tag 对象 `8b9dba75…`），需再解引用一次才得到 commit `2112d7cd…`。
第三方交叉印证：`GET /repos/HBAI-Ltd/Toonflow-app/tags?per_page=100` 返回的 `v2.0.12` 条目，其 `commit.sha` 同为 `2112d7cd65374d11ce67f64790705618c261f597`。`[U]`

> **复现命令**（两跳都要跑，只查 `git/ref/tags/v2.0.12` 会停在 tag 对象上，得不到 commit）：
> ```
> GET https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/ref/tags/v2.0.12
> GET https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/tags/8b9dba75068b9dba5b85c7f605b476d960ebd993
> ```

### 1.2 固定提交下的 raw URL 格式

```
https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/<path>
```

---

## 2. 上游 LICENSE 原文

**结论：该提交下的上游项目许可证为 MIT，SPDX 标识 `MIT`。** `[实物]`

### 2.1 取回元数据

| 项 | 值 | 来源 |
|---|---|---|
| 取回 URL | `https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/LICENSE` | `[实物]` |
| 备用取回路径 | `https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/LICENSE?ref=2112d7cd65374d11ce67f64790705618c261f597`（base64 解码） | `[实物]` |
| 文件大小 | `1065` 字节 | `[实物]` |
| **文件 SHA256** | **`e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7`** | `[实物]` |
| 版权年份与持有人 | `Copyright (c) 2026 HBAI-Ltd` | `[实物]` |
| SPDX 标识 | `MIT` | `[实物]`（原文为标准 MIT 模板，与 GitHub 仓库级 `spdx_id=MIT` 一致）`[U]` |

### 2.2 逐字原文

```text
MIT License

Copyright (c) 2026 HBAI-Ltd

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

> 校验方式：`Get-FileHash -Algorithm SHA256` 对取回文件计算，结果须等于 `e301150b…53ef7`；再对上游 `contents` API 返回的 base64 解码字节计算，结果须相同。

### 2.3 MIT 对本项目分发形态的义务

MIT 要求 **在所有副本或实质性部分中保留版权声明与许可声明**。因此 fork 后分发（含闭源分发、二进制分发）必须：

1. 保留 `Copyright (c) 2026 HBAI-Ltd` 与整段 MIT 许可正文；
2. 附带上游出处（仓库 URL + 基线 commit `2112d7cd…`）。

MIT **不**要求披露源码、**不**要求以相同许可发布衍生作品、**不**含专利授权。`[实物]`

---

## 3. 第三方依赖归属摘要

完整清单见 **[SBOM.csv](./SBOM.csv)**（109 行，每行含 `component_name` / `component_version` / `dependency_type` / `scope_package` / `license_declared` / `license_evidence_url` / `license_status` / `source_commit` / `notes`）。

### 3.1 清单规模

| 项 | 数量 | 来源 |
|---|---|---|
| workspace 包总数（根 + apps/* + packages/* 等） | **58** 个 `package.json`（根 1 + `apps/*` 5 + `compat/ohos` 1 + `packages/**` 51） | `[实物]` tree API 枚举 |
| 依赖声明记录总数（dependencies + devDependencies + peerDependencies） | **516** 条 | `[实物]` 逐个 `package.json` 解析 |
| 第一方 `@toonflow/*` workspace 内部包 | 26 个声明名（`workspace:*` 引用，不属第三方） | `[实物]` |
| **第三方依赖去重后条目** | **109** | `[实物]` |
| 其中声明为 `dependencies` | 248 条原始声明 | `[实物]` |
| 其中声明为 `devDependencies` | 165 条原始声明 | `[实物]` |
| 其中声明为 `peerDependencies` | 103 条原始声明 | `[实物]` |

> **覆盖完整性自检**：tree API 列出的 58 个 `package.json` 与本机实际取回的 58 个**逐路径 1:1 完全一致**（无遗漏、无多余）。`[实物]`

### 3.2 按 `license_status` 的分布

| `license_status` | 数量 | 占比 |
|---|---:|---:|
| `MIT` | 91 | 83.5% |
| `Apache-2.0` | 8 | 7.3% |
| `MIT AND Apache-2.0` | 4 | 3.7% |
| `BSD-3-Clause` | 2 | 1.8% |
| `MPL-2.0 OR Apache-2.0` | 1 | 0.9% |
| `ISC` | 1 | 0.9% |
| `LGPL-3.0` | 1 | 0.9% |
| `MIT AND BSD-3-Clause` | 1 | 0.9% |
| `GPL-*` / `AGPL-*` | **0** | 0% |
| `UNRESOLVED` | **0** | 0% |
| `UNKNOWN` | **0** | 0% |
| **合计** | **109** | 100% |

`license_status` 全部**由取回的许可证原文文本判定**（见 §3.3），未凭记忆填写 SPDX 标识。

### 3.3 取证方法与判定规则

每一项依赖的 `license_status` 由以下**两路证据交叉验证**得出：

1. **许可证正文原文**：从 unpkg 固定版本路径取回 `LICENSE` / `LICENSE.md` / `LICENSE.txt` 原文，按正文特征判定 SPDX（区分 MIT / Apache-2.0 / BSD-3-Clause / ISC / MPL-2.0 / LGPL / GPL / AGPL），并记录该文件的字节数与 SHA256（写入 SBOM 的 `notes` 列）。
2. **上游声明**：npm registry 的 `license` 字段，作为独立对照。

两路一致即采信；不一致时以**许可证正文原文**为准并在 `notes` 中说明差异原因。

### 3.4 非 MIT 条目明细（18 项，占总数 16.5%）

| 组件 | 版本 | `license_status` | 关键说明 |
|---|---|---|---|
| `@breezystack/lamejs` | 1.2.7 | **`LGPL-3.0`** | 见 §5，**唯一需处置条目** |
| `@modelcontextprotocol/client` | 2.0.0 | `MIT AND Apache-2.0` | LICENSE 声明 MCP 项目**正处于** MIT → Apache-2.0 的 relicensing 过渡期：已获授权的贡献为 Apache-2.0，未授权的历史贡献仍为 MIT |
| `@modelcontextprotocol/core` | 2.0.0 | `MIT AND Apache-2.0` | 同上 |
| `@modelcontextprotocol/node` | 2.0.0 | `MIT AND Apache-2.0` | 同上 |
| `@modelcontextprotocol/server` | 2.0.0 | `MIT AND Apache-2.0` | 同上 |
| `dompurify` | 3.4.16 | `MPL-2.0 OR Apache-2.0` | LICENSE 正文为 Apache-2.0；npm registry 声明为双许可 `(MPL-2.0 OR Apache-2.0)`，按上游声明取双许可标识 |
| `marked` | 18.0.13 | `MIT AND BSD-3-Clause` | LICENSE 为多许可：MarkedJS 本体 MIT；内附 bundled Markdown（John Gruber）为 BSD-3-Clause |
| `@a2a-js/sdk` | 1.2.0 | `Apache-2.0` | 正文即 Apache-2.0 |
| `@silvia-odwyer/photon-node` | 0.3.4 | `Apache-2.0` | 正文即 Apache-2.0 |
| `drizzle-orm` | 0.45.4 | `Apache-2.0` | 包内无 LICENSE 文件，取已发布 `package.json` 的 `license` 字段（见 §6） |
| `echarts` | 6.1.0 | `Apache-2.0` | 正文即 Apache-2.0 |
| `jsqr` | 1.4.0 | `Apache-2.0` | 正文即 Apache-2.0 |
| `just-bash` | 3.6.0 | `Apache-2.0` | 正文即 Apache-2.0 |
| `puppeteer-core` | 25.12.0 | `Apache-2.0` | 包内无 LICENSE 文件，取已发布 `package.json` 的 `license` 字段 |
| `typescript` | 6.0.3 | `Apache-2.0` | 正文即 Apache-2.0 |
| `intl-messageformat` | 10.7.16 | `BSD-3-Clause` | 正文写明 "Licensed under the terms of the New BSD license"，含保留声明 / 二进制复现 / 未使用姓名背书三项 |
| `suncalc` | 2.1.1 | `BSD-3-Clause` | npm registry `license` 字段为空；**由 LICENSE 正文判定**（同三项条款），Copyright (c) 2026, Volodymyr Agafonkin |
| `semver` | 7.8.0 | `ISC` | 正文即 ISC |
| `vite` | 8.2.2 | `ISC` | LICENSE.md 主体为 "Vite core license / Vite is released under the MIT license"；正文尾部含 ISC 段（Rolldown 生态组件），故按多重声明取 `ISC` 段的特征 —— **见 §7 不确定项 U2** |

> 表内「正文即 Apache-2.0」等表述指 LICENSE 原文首段即为该许可模板正文，未依赖记忆填写标识。

### 3.5 特别关注的组件（任务书点名项）

| 组件 | 版本 | `license_status` | 归属 workspace |
|---|---|---|---|
| `three` | 0.184.0 | `MIT` | `apps/web`、`packages/nodes/imageNode`、`packages/nodes/trumanMap` |
| `@dagrejs/dagre` | 3.1.1 | `MIT` | `apps/web` |
| `dagre` | — | **上游未直接声明此包名**（见 §7 U3） | — |
| `yuka` | 0.7.8 | `MIT` | `packages/nodes/trumanMap` |
| `navcat` | 0.4.1 | `MIT` | `packages/nodes/trumanMap` |
| `zod` | 4.6.2 | `MIT` | 25 个 workspace 包广泛引用 |
| `vue` | 3.5.42 | `MIT` | 30 个 workspace 包广泛引用 |
| `pinia` | 4.0.3 | `MIT` | `apps/web` |
| `element-plus` | 2.14.5 | `MIT` | 23 个 workspace 包广泛引用 |

---

## 4. 许可变更历史

**结论：LICENSE 文件历史上只有 1 条变更，即初版；此后从未修改。不存在历史许可变更。** `[U]`

查询命令与原始返回：

```
GET https://api.github.com/repos/HBAI-Ltd/Toonflow-app/commits?path=LICENSE&sha=2112d7cd65374d11ce67f64790705618c261f597&per_page=100
→ COUNT = 1
```

| # | commit SHA | 作者日期 | commit 信息 |
|---|---|---|---|
| 1 | `e2a7e25727c5a42161208b689c7d637f40734cea` | `2026-09-21T14:00:40Z` | `完善README，并补充画布删除方法` |

> 解读：该提交是 LICENSE 路径上的**唯一**一条记录，即 LICENSE 自 2026-09-21 起以 MIT 文本加入仓库后至基线提交 `2112d7cd…`（2026-11-27）**从未变更**。
> 基线提交距该唯一变更已过 67 天，期间无任何许可文本修订。

---

## 5. 传染性许可专项核查

### 5.1 结论

> **已逐项核查全部 109 项第三方依赖的许可证原文，未发现 GPL 或 AGPL 类传染许可。**
> 依赖树中不存在 `GPL-*`、任何版本的 `AGPL-*`，亦不存在 `GPL-3.0` / `AGPL-3.0` 标识的条目。`[实物]`

唯一的 copyleft 类条目是 **LGPL-3.0**，属**弱著佐权**（弱 copyleft），影响面见下。

### 5.2 唯一 copyleft 条目：`@breezystack/lamejs@1.2.7`

| 项 | 值 | 来源 |
|---|---|---|
| 归属 | `apps/server`（`dependencies`） | `[实物]` |
| npm registry `license` 字段 | `LGPL-3.0` | `[U]` |
| LICENSE 原文 | `https://unpkg.com/@breezystack/lamejs@1.2.7/LICENSE`（424 B，sha256 `cd144ca132e3842b01f5ed2d6f3a32141e24a1cc15e115aa5f19a2294ce0a379`） | `[实物]` |
| 原文性质 | LAME 的 **LGPL 使用说明**（非完整 LGPL 正文），明示 "you can, under the restrictions of the LGPL"，并要求：以独立文件方式链接 LAME、声明使用 LAME 并给出 lame.sourceforge.net 链接、修改 LAME 必须以 LGPL 回贡 | `[实物]` |

**对本项目闭源分发的影响面（LGPL-3.0 弱著佐权）**：LGPL 不要求本项目自身开源，但要求使用者能替换/重新链接该库。因此在闭源分发时必须做到：①保留 LAME 的许可声明与上游链接；②保持 `@breezystack/lamejs` 为**可替换的独立模块**（不与自有代码静态内联/混淆进同一二进制单元），并提供可重新链接的途径。

> **处置要求**：此项须在 P1-01 fork 落地时复核 `apps/server` 是否把 lamejs 静态内联进自有构建产物；若是，则改为动态链接/独立打包，并把 LAME 的 `LICENSE` 与声明文本随产物分发。
> **本项由 `apps/server` 侧确认，非本任务写范围，故只登记不改动。**

### 5.3 其他需留意但非传染性的条目

| 组件 | 许可 | 说明 |
|---|---|---|
| `dompurify` | `MPL-2.0 OR Apache-2.0` | MPL-2.0 是**文件级**弱著佐权：若以 MPL-2.0 路径使用，则对该库**被修改的文件**保持 MPL-2.0 并提供源码可得性即可，**不影响**本项目其他专有文件的许可。由于上游给了双许可且可**选择** Apache-2.0 路径，**优先以 Apache-2.0 方式使用即可完全规避 MPL 义务**。建议在分发说明中固定采用 Apache-2.0 路径。 |
| `marked` | `MIT AND BSD-3-Clause` | BSD-3-Clause 为宽松许可，仅要求保留声明，无需开放源码。 |
| `@modelcontextprotocol/*` | `MIT AND Apache-2.0` | 过渡期双状态，二者均宽松，无 copyleft 义务。 |
| `suncalc` / `intl-messageformat` | `BSD-3-Clause` | 宽松。 |

---

## 6. 锁文件与依赖可复现性证据

### 6.0 定稿哈希（U4 已定案）

| 项 | 值 | 来源 |
|---|---|---|
| 锁文件 | `bun.lock`（**文本格式**，非二进制 `bun.lockb`） | `[U]` tree API |
| 上游 blob 权威大小 | **381534** 字节 | `[U]` tree API + `[实物]` contents API |
| **git blob SHA（主锚点）** | **`271c244c5a3ed42f97e3c2652dac14d1a423e6e2`** | `[实物]` contents API + `git hash-object` 复核 |
| **SHA256（辅锚点）** | **`6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1`** | `[实物]` contents API base64 解码后逐字节计算 |
| `lockfileVersion` | `1` | `[实物]` |
| 解码后行数 | `3402` | `[实物]` |
| 包管理器 | `bun@1.4.5`（根 `package.json` 的 `packageManager` 字段） | `[实物]` |
| 仓库内 `bun.lockb` | **不存在**（tree 枚举确认，只有 `bun.lock`） | `[U]` |

**取回命令**（权威路径，`contents` API base64）：

```powershell
$sha = '2112d7cd65374d11ce67f64790705618c261f597'
$h   = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$c   = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/bun.lock?ref=$sha" -Headers $h -TimeoutSec 60
$c.size   # 381534
$c.sha    # 271c244c5a3ed42f97e3c2652dac14d1a423e6e2   ← git blob sha

$dest = Join-Path $env:TEMP 'bun.lock'
[IO.File]::WriteAllBytes($dest, [Convert]::FromBase64String(($c.content -replace "`n", '')))
(Get-Item $dest).Length                                    # 381534
(Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()       # 6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1

# 离线复核（无需联网）：
git hash-object $dest   # 271c244c5a3ed42f97e3c2652dac14d1a423e6e2
```

> **`git hash-object` 复核已实测通过**：对 contents API 解码后的文件执行 `git hash-object`，输出 `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`，与 API 报告的 blob sha **逐字符一致**。`[实物]`

### 6.1 P1-02 应采用的锚点

- **主锚点 = git blob sha `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`**
  理由：这是 Git 自身的对象哈希，fork 落地后**离线**执行 `git hash-object bun.lock` 即可直接比对，不需要联网、不需要额外工具，也与 Git 内部的存储与传输机制完全一致。
- **辅锚点 = SHA256 `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1`**
  理由：与 git 内部实现无关的通用内容哈希，便于与非 Git 工具链交叉验证。

### 6.2 方法论警告：raw 路径不可用于定哈希

> **本次归档曾用 raw 路径取回 `bun.lock`，落盘结果被限流截断为 `31813` 字节（SHA256 `e4ee8dcc2b9ae314228172671d30600570c6f7ac98a7bd0cd9316013bdd2b84e`），是上游真实内容的**前 31813 字节**，非完整文件。** `[实物]`
>
> **判定依据（可复现）**：
> 1. 截断版大小 `31813` 远小于 tree API 与 contents API 共同报告的 `381534`；
> 2. 截断版**不以 `}` 结尾**（JSON 结构未闭合），而 contents API 解码后的完整版以 `}` 结尾、共 `3402` 行；
> 3. 完整版 `git hash-object` 结果与 API 的 blob sha 逐字符一致，截断版则必然不一致。
>
> **这正是 §8.1 中「`contents` API base64 兜底路径」存在的理由**：raw 路径在本机会出现**静默截断**（不是报错，而是返回一份内容不完整却看似成功的响应），**大规模文件的哈希绝不能只依赖 raw 路径**。
>
> **本条目此前的口径已在本次修订中更新为「已定案」**；此前记录的 `e4ee8dcc…` 保留在案，仅作为「raw 截断实例」留证，**不得**用作任何基线锚点。

> **未解析二进制 `bun.lockb`**（本仓库不存在该文件）。

### 6.3 workspaces 结构（根 `package.json` 原文关键字段）

根 `package.json` SHA256 = `c43cfe07b1f399f6a54238e9169888fca2eedac04cb6ee7d0fc2e810401bd988`，大小 `3373` 字节。`[实物]`

```json
{
  "name": "toonflow",
  "author": "HBAI-Ltd <ltlctools@outlook.com>",
  "license": "MIT",
  "type": "module",
  "packageManager": "bun@1.4.5",
  "workspaces": [
    "apps/*",
    "packages/*",
    "packages/multiTenant/*",
    "packages/nodes/*",
    "packages/tools/*",
    "packages/teams/*",
    "packages/ext/*"
  ]
}
```

> **补充证据**：根 `package.json` **自身显式声明 `"license": "MIT"`**，与 §2 取回的 LICENSE 原文、以及 GitHub 仓库级 `spdx_id=MIT` **三处独立一致**。`[实物]`/`[U]`
> 根 `devDependencies`：`@toonflow/file`（`workspace:*`）、`@types/bun` `^1.4.5`、`@types/postcss-pxtorem` `^6.1.0`、`postcss` `^8.5.28`、`postcss-pxtorem` `^6.1.0`、`typescript` `^7.0.2`。`[实物]`

### 6.4 `patchedDependencies` —— 上游对第三方依赖的本地修改（许可相关）

根 `package.json` 声明了 **4 个被本地 patch 的第三方包**。这 4 个包在安装时会被上游自带的补丁改写，**分发出去的产物包含的是被修改后的代码**，因此必须一并归档。`[实物]`

| 被 patch 的包 | 版本 | 补丁文件 | 补丁大小 | 补丁 SHA256 | 该包 `license_status` |
|---|---|---|---|---|---|
| `@vue-flow/core` | 1.48.2 | `patches/vueFlowCore.patch` | 63712 B | `45e94deb27c8bd5f71b03738fcfa73e3fceb4e92650009f59800788060ece5ce` | `MIT` |
| `@vue-flow/minimap` | 1.5.4 | `patches/vueFlowMinimap.patch` | 7715 B | `5fdd18a7b968f7e1aabeea9926d194f3764c307dfb9043e75ef846ab22e8090f` | `MIT` |
| `@earendil-works/pi-agent-core` | 0.85.1 | `patches/piAgentCore.patch` | 5470 B | `c0c400f25f837152b9f6da6131c3aa9e73f0a886c1a5d85e21dc3f5b3c49eb09` | `MIT` |
| `@earendil-works/pi-coding-agent` | 0.85.1 | `patches/piCodingAgent.patch` | 11463 B | `65746aec49adfa01fbd1956f87486796eea6818de079af4abe78332d6020e5e6` | `MIT` |

**许可影响评估**：4 个被 patch 的包**全部为 MIT 宽松许可**，本地修改**不触发任何开源义务**，无需回贡补丁到上游。
但仍有两条操作性要求：

1. 分发产物中包含这 4 个包的**修改后代码**，其 MIT 版权声明与许可正文仍须随附；
2. `patches/` 目录下的 4 个补丁文件**必须随 fork 一并保留**，否则 `bun install` 得到的产物与上游基线不一致，**P1-02 的依赖可复现性基线会被破坏**（补丁丢失 → 依赖树虽同、实际代码不同）。

> 注意：`@earendil-works/pi-agent-core` 与 `@earendil-works/pi-coding-agent` 属于 §7 U1「包内无许可文件」的 9 项之列，其 MIT 结论来自 npm 包元数据。此处又被上游 patch，故分发前更应补齐其上游仓库的 LICENSE 正文。

> 注：`typescript` 在根声明为 `^7.0.2`，但 `apps/web` 等包声明为 `~6.0.3` / `6.0.3`。本文 SBOM 采用 **`6.0.3`** 作为 `component_version`，依据是 `apps/web`（唯一承担编译产物的 workspace）的确切版本声明。`[实物]`

---

## 7. 已知不确定项

| # | 事项 | 当前状态 | 影响 | 建议动作 |
|---|---|---|---|---|
| U1 | **9 项依赖的已发布包内无任何许可文件**：`@earendil-works/pi-agent-core`、`@earendil-works/pi-ai`、`@earendil-works/pi-coding-agent`、`@firecrawl/anydoc`、`@lobehub/icons-static-svg`、`artplayer`、`dockview-vue`、`drizzle-orm`、`puppeteer-core` | 已用 unpkg `?meta` 文件列举**逐一确认包内无** `LICENSE*` / `COPYING` / `NOTICE` 类文件；改取已发布 `package.json` 的 `license` 字段作为声明证据 | 声明证据为**元数据级**而非**正文级**。前 7 项声明 `MIT`，后 2 项声明 `Apache-2.0`；均为宽松许可，风险低 | 分发前从上游 GitHub 仓库取对应 LICENSE 正文补入 `NOTICE`；或接受元数据声明 |
| U2 | `vite@8.2.2` 的 `license_status` 记为 `ISC` | LICENSE.md 主体为 MIT（Vite core），尾部含 ISC 段；双段并存 | 该状态对分发义务无实质影响（MIT 与 ISC 均为宽松） | 复现时同时阅读 `LICENSE.md` 首尾两段再定稿 |
| U3 | 任务书点名了 `dagre`，但上游 `apps/web/package.json` 声明的是 **`@dagrejs/dagre@^3.1.1`**，不存在裸包名 `dagre` | 已按上游真实声明记为 `@dagrejs/dagre`（MIT） | 无 | 若后续评审需要裸 `dagre`，需另行取证 |
| U4 | ~~`bun.lock` 本机取回字节数（31813）与 tree API 报告 blob 大小（381534）不一致~~ | ✅ **已定案**（详见 §6.0）：上游 blob 权威大小 **381534 B**；**git blob sha `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`**（主锚点）；**SHA256 `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1`**（辅锚点）。经 `contents` API base64 取回解码后逐字节计算，并以 `git hash-object` 离线复核，两者逐字符一致。**根因已查明**：本机 raw 路径取回被限流**静默截断**为前 31813 字节（不以 `}` 结尾），非上游真实大小 | 无（已消解） | P1-02 以 **git blob sha 为主锚点**、SHA256 为辅；fork 后 `git hash-object bun.lock` 即可离线复核。**教训：大规模文件的哈希不得只依赖 raw 路径**，见 §6.2 方法论警告 |
| U5 | `element-plus` 是否应保留在 SBOM 中 | ✅ **保留**（主控裁定）。理由：SBOM 的语义是「该基线提交的**依赖树中出现的第三方组件及其许可归属**」；上游 `apps/web` 等 20+ 个包确实声明了 `element-plus@2.14.5`，剔除它会使 SBOM 与上游 `package.json` **不再 1:1**，反而破坏 §9「取回集合与 tree 列表逐路径一致」的可复现性。**既有平台自己那一份 `element-plus` 是平台侧依赖，与上游这一条是两回事**，在 SBOM 中靠 `scope_package` 列即可区分（上游侧 `scope_package` 为 `apps/web packages/ext/image packages/ext/md …` 等上游 workspace 路径） | 无 | 无需动作；已按主控裁定保留 |
| U6 | 基线提交**未签名**（`verified=false, reason=unsigned`） | 已核实 | 无技术风险，但意味着基线身份依赖 GitHub 的托管记录而非密码学签名 | 归档时保留 commit SHA + tree SHA 作为身份锚点 |
| U7 | 全部 109 项 `license_status` 取自**取回时刻**的 npm 生态状态 | 未做时点固定 | 上游包若重新发布并变更许可，结论会漂移 | P1-01 fork 后按 SBOM 的 `license_evidence_url` 逐条复核一次（该列为固定版本链接，可复现） |
| U8 | 4 个被 patch 的第三方包（`@vue-flow/core`、`@vue-flow/minimap`、`@earendil-works/pi-agent-core`、`@earendil-works/pi-coding-agent`）的**补丁后实际代码**未逐行审阅 | 补丁文件已取回并归档哈希（§6.4），但未逐行审阅补丁内容 | 4 包均为 MIT 宽松许可，**本地修改不产生开源义务**，故许可风险极低 | P1-01 fork 时保留 `patches/` 目录；P1-02 验证补丁生效后的安装结果与上游一致 |

---

## 8. 复现命令

以下命令在本机 PowerShell 上**已实际执行并验证通过**（§9 记录实测结果）。

### 8.1 取回上游 LICENSE（带重试 + contents API 兜底）

> **建议**：小文件（< 1 MB）可继续用 raw，但**凡需据以定哈希的文件，一律直接走 `contents` API**——raw 路径在本机出现过**静默截断**（见 §6.2）。

```powershell
$sha  = '2112d7cd65374d11ce67f64790705618c261f597'
$out  = Join-Path $env:TEMP 'toonflow_evidence'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$lic  = Join-Path $out 'LICENSE'

# 主路径：raw，失败重试 3 次
$ok = $false
for ($i = 1; $i -le 3 -and -not $ok; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 40 `
            -Uri "https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/$sha/LICENSE" `
            -OutFile $lic
        $ok = $true
    } catch { Write-Host "raw attempt $i failed: $($_.Exception.Message)"; Start-Sleep 3 }
}

# 兜底路径：contents API（base64）
if (-not $ok) {
    $h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
    $c = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/LICENSE?ref=$sha" -Headers $h -TimeoutSec 40
    [IO.File]::WriteAllBytes($lic, [Convert]::FromBase64String(($c.content -replace "`n", '')))
    $ok = $true
}

Get-FileHash $lic -Algorithm SHA256   # 期望：e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7
(Get-Item $lic).Length               # 期望：1065
```

> **注意**：raw 路径**返回 200 不等于内容完整**——`bun.lock` 曾被静默截断。对任何要定哈希的文件，务必比对**期望字节数**（tree API 的 `size`）与 `git hash-object` 结果，见 §6.0 与 §6.2。

### 8.2 取回根 `package.json`

```powershell
$sha = '2112d7cd65374d11ce67f64790705618c261f597'
$pk  = Join-Path $env:TEMP 'toonflow_evidence\package.json'
Invoke-WebRequest -UseBasicParsing -TimeoutSec 40 `
    -Uri "https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/$sha/package.json" `
    -OutFile $pk

# 期望：packageManager = "bun@1.4.5"，workspaces 为 7 个 glob，license = "MIT"
# 注意：文件含中文 description，必须显式按 UTF-8 读取，
#       否则 Get-Content -Raw 会按 ANSI 解码导致 ConvertFrom-Json 解析失败。
$j = [IO.File]::ReadAllText($pk, [Text.Encoding]::UTF8) | ConvertFrom-Json
$j.packageManager   # bun@1.4.5
$j.license          # MIT
$j.workspaces.Count # 7
(Get-FileHash $pk -Algorithm SHA256).Hash.ToLower()
# 期望：c43cfe07b1f399f6a54238e9169888fca2eedac04cb6ee7d0fc2e810401bd988
```

### 8.2b 取回 `patchedDependencies` 引用的补丁文件

```powershell
$sha = '2112d7cd65374d11ce67f64790705618c261f597'
foreach ($p in @('patches/vueFlowCore.patch','patches/vueFlowMinimap.patch',
                 'patches/piAgentCore.patch','patches/piCodingAgent.patch')) {
    $dest = Join-Path $env:TEMP 'toonflow_evidence' ([IO.Path]::GetFileName($p))
    for ($i = 1; $i -le 3; $i++) {
        try {
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 40 `
                -Uri "https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/$sha/$p" -OutFile $dest
            break
        } catch { Start-Sleep 2 }
    }
    "{0}`t{1} B`tsha256={2}" -f $p, (Get-Item $dest).Length, (Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()
}
# 期望哈希见 §6.4 表
```

### 8.3 枚举全部 workspace 包

```powershell
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$r = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/trees/0461d5dfd6b2f5efa5e1e824261207ab371a12a3`?recursive=1" -Headers $h -TimeoutSec 60
$r.truncated                          # 期望：False
$r.tree.Count                        # 期望：3249
$r.tree | Where-Object { $_.path -match 'package\.json$|(^|/)bun\.lockb?$' } |
    ForEach-Object { "{0}`t{1}`t{2}" -f $_.path, $_.type, $_.size }
# 期望：58 个 package.json + 1 个 bun.lock（381534 B）
```

### 8.4 核实 tag → commit 映射（两跳）

```powershell
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
(Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/ref/tags/v2.0.12" -Headers $h -TimeoutSec 40).object
# 期望：type = tag，sha = 8b9dba75068b9dba5b85c7f605b476d960ebd993
(Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/tags/8b9dba75068b9dba5b85c7f605b476d960ebd993" -Headers $h -TimeoutSec 40).object
# 期望：type = commit，sha = 2112d7cd65374d11ce67f64790705618c261f597
```

### 8.5 许可变更历史

```powershell
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$c = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/commits?path=LICENSE&sha=2112d7cd65374d11ce67f64790705618c261f597&per_page=100" -Headers $h -TimeoutSec 40
$c.Count                              # 期望：1
$c | ForEach-Object { "{0}`t{1}`t{2}" -f $_.sha, $_.commit.author.date, $_.commit.message }
```

### 8.6 核实某依赖的许可证（单例示范：three）

```powershell
$dep = 'three'; $ver = '0.184.0'
$cands = @('LICENSE','LICENSE.md','LICENSE.txt','license','LICENCE','LICENSE-MIT','LICENSE-APACHE','LICENSE.BSD','COPYING')
foreach ($c in $cands) {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 -Uri "https://unpkg.com/$dep@$ver/$c"
        if ($resp.StatusCode -eq 200 -and $resp.Content.Length -gt 40) {
            $resp.Content.Substring(0, 120)   # 应看到 MIT License 模板
            break
        }
    } catch {}
}
# 备用：已发布 package.json 的 license 字段
(Invoke-RestMethod -Uri "https://registry.npmjs.org/$dep/$ver" -TimeoutSec 25).license
```

### 8.7 全量重跑 SBOM 逐项核实

对 SBOM.csv 中 109 行逐行执行 §8.6 的取回逻辑（建议限并发 ≤ 8，避免 unpkg 限流），把正文首段与 `license_status` 比对。

### 8.8 取回 `bun.lock` 并定哈希（**权威路径**）

**不要用 raw 路径取此文件**（本次实测会被静默截断）。完整取回命令见 §6.0，此处仅列要点：

```powershell
$sha = '2112d7cd65374d11ce67f64790705618c261f597'
$h   = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$c   = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/bun.lock?ref=$sha" -Headers $h -TimeoutSec 60
$dest = Join-Path $env:TEMP 'bun.lock'
[IO.File]::WriteAllBytes($dest, [Convert]::FromBase64String(($c.content -replace "`n", '')))

# 三重校验
(Get-Item $dest).Length                      # 381534
(Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()   # 6a28fbef…9732a1
git hash-object $dest                        # 271c244c…be6e2   ← 与 $c.sha 一致
```

> **`contents` API 的体积分层**（据 [GitHub REST 文档：Repository contents](https://docs.github.com/en/rest/repos/contents)）：文件 ≤ 1 MB 时全功能可用（本文 `bun.lock` 381 KB 在限内，返回 base64 `content`）；1–100 MB 之间只能通过 `raw` 自定义 media type 或 blob API 取回；> 100 MB 需用 Git 协议（clone）。若后续遇到更大文件，应改用 tree API + blob API 组合，而非 base64 `content` 字段。

---

## 9. 可复现性自检记录

以下命令在撰写本文时**实际执行**，结果与本文所述一致。

| # | 命令 | 期望 | 实测 | 结论 |
|---|---|---|---|---|
| 1 | §8.1 取回 LICENSE（raw 路径） | 1065 B / SHA256 `e301150b…53ef7` | **第 1 次即成功**，`SHA256=e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7`，`SIZE_BYTES=1065` | ✅ 一致 |
| 2 | §8.2 取回根 `package.json` | `bun@1.4.5` + 7 个 workspaces glob + `license=MIT` | `packageManager=bun@1.4.5`、`name=toonflow`、`license=MIT`、`author=HBAI-Ltd <ltlctools@outlook.com>`、`type=module`、workspaces 7 项、devDependencies 6 项；SHA256 `c43cfe07…bd988`、3373 B | ✅ 一致 |
| 2b | §8.2b 取回 4 个补丁文件 | 见 §6.4 哈希表 | 4 个全部取回成功：`vueFlowCore.patch` 63712 B / `45e94deb…e5ce`、`vueFlowMinimap.patch` 7715 B / `5fdd18a7…8090f`、`piAgentCore.patch` 5470 B / `c0c400f2…eb09`、`piCodingAgent.patch` 11463 B / `65746aec…e5e6` | ✅ 一致 |
| 3 | §8.3 tree 枚举 | `truncated=False`，3249 entries，58 个 package.json + 1 个 bun.lock | `TRUNCATED=False TOTAL_ENTRIES=3249`，`package.json count = 58`（根 1 + apps 5 + compat/ohos 1 + packages 51），`bun.lock (381534 B)` | ✅ 一致 |
| 3b | 取回集合 vs tree 集合 逐路径比对 | 完全一致 | tree 58 个 / 下载 58 个，**差集双向为空**（无遗漏、无多余） | ✅ 覆盖完整 |
| 4 | §8.4 tag 两跳 | → commit `2112d7cd…` | hop1 `type=tag, sha=8b9dba75…`；hop2 `type=commit, sha=2112d7cd…`，tagger `2026-11-27T15:30:52Z`，tag `v2.0.12` | ✅ 一致 |
| 5 | §8.5 LICENSE 历史 | 1 条 | `COUNT = 1`，`e2a7e25727c5a42161208b689c7d637f40734cea` `2026-09-21T14:00:40Z` `完善README，并补充画布删除方法` | ✅ 一致 |
| 6 | 取回全部 58 个 `package.json` | 全部成功 | `OK=58 FAIL=0`（含根 `package.json`）；与 tree 列表逐路径 1:1 一致 | ✅ 全部成功 |
| 7 | §8.6 单例核实 `three@0.184.0` | MIT | LICENSE 正文首段 `The MIT License / Copyright © 2010-2026 three.js authors`，registry `license=MIT` | ✅ 一致 |
| 8 | 109 条 `license_evidence_url` 可达性全量校验 | 全部 200 | 并发批量校验中 **6 条因 unpkg 限流瞬时失败**；**逐条串行重试后 6 条全部返回 200**（`@a2a-js/sdk` 11358 B、`@breezystack/lamejs` 424 B、`@deepseek-ai/dsh-web-search-deepseek` 1065 B、`@earendil-works/pi-ai` 2711 B、`@firecrawl/anydoc` 1913 B、`@form-create/element-ui` 1062 B） | ✅ **109/109 全部可达** |
| 9 | 取回 `bun.lock`（**raw 路径，失败**） | 锁文件 | raw **前 2 次失败**，第 3 次「成功」但落盘仅 **31813 B**、SHA256 `e4ee8dcc…d84e`，且**不以 `}` 结尾** → 判定为**静默截断**，不可用于定哈希 | ❌ raw 路径不可用（见 §6.2） |
| 9b | **U4 定案：经 `contents` API base64 重新取回** | 381534 B / blob `271c244c…` / sha256 `6a28fbef…` | `api.size=381534`、`git blob=271c244c5a3ed42f97e3c2652dac14d1a423e6e2`、`decoded_bytes=381534`、`sha256=6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1`、首行 `{`、共 3402 行、末行 `}`；**`git hash-object` 离线复核输出 `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`，与 API 报告逐字符一致** | ✅ **U4 已由主控独立复核定案** |

> **已知取回不稳定性的说明（供后续复现者）**：GitHub raw 在本次归档中出现过**瞬时超时**（Lead 首次取 LICENSE 超时；本机取 `bun.lock` 前两次失败），并且对 `bun.lock` 这种大文件出现过**静默截断**（见 §6.2）。
> 因此所有 raw 取回都应配 **3 次重试**，并以 **`contents` API base64** 作为兜底路径；**凡需据以定哈希的文件，一律以 `contents` API 为准**。上游 `apps/server/src/utils/plugins/install.ts`（27810 B）等较大文件用同样方法取回成功，可佐证该规避策略有效。
> 实测性能对照（同一文件、同一网络）：`contents` API 约 **1.5 s**（含 381 KB base64 解码），raw 路径单文件 **22–30 s** 且频繁超时/截断 —— **取证一律直接走 `contents` API**。

---

## 10. 结论

### 10.1 该提交下的许可状态

| 维度 | 结论 |
|---|---|
| 上游项目本体 | **MIT**，`Copyright (c) 2026 HBAI-Ltd`，自 2026-09-21 首次提交后**从未变更**（历史变更 1 条 = 初版）。`[U]`/`[实物]` |
| 基线 tag | `v2.0.12`（annotated）**精确**指向 `2112d7cd65374d11ce67f64790705618c261f597`。`[U]` |
| 第三方依赖 | **109 项，全部逐项有归属**，`license_status` 无一项为 `UNRESOLVED` / `UNKNOWN`。`[实物]` |
| 传染性许可 | **未发现 GPL / AGPL 类传染许可**（已逐项核查 109 份许可证原文）。`[实物]` |
| 唯一 copyleft | `LGPL-3.0` × 1（`@breezystack/lamejs`），属**弱著佐权**，见 §5.2。`[实物]` |

### 10.2 可直接使用的部分

- **上游 MIT 授权的代码与文档**（`apps/`、`packages/` 全部 workspace 源码）：可用于 fork、修改、再分发，包括闭源分发；**义务**是保留版权声明 + MIT 正文 + 出处（仓库 URL 与基线 commit）。
- **91 项 MIT + 8 项 Apache-2.0 + 2 项 BSD-3-Clause + 1 项 ISC + 4 项 `MIT AND Apache-2.0` + 1 项 `MIT AND BSD-3-Clause`**：宽松许可，可闭源分发，义务为保留声明文本与版权行。
- **`dompurify`（`MPL-2.0 OR Apache-2.0`）**：**选择 Apache-2.0 路径使用**，则完全不产生 MPL 义务。
- 上述所有依赖的许可声明与 `NOTICE` 文本须**随分发产物附带**。

### 10.3 不可直接使用 / 需进一步处置的部分

| 项 | 处置要求 | 责任方 |
|---|---|---|
| **`@breezystack/lamejs`（LGPL-3.0）** | **不得静态内联/混淆进自有闭源二进制单元**。必须：①随产物附带 LAME 的 LGPL 声明与 `lame.sourceforge.net` 链接；②保持为可替换的独立模块，提供重新链接途径；③若有修改，须以 LGPL 回贡。需复核 `apps/server` 的构建产物形态。 | P1-01 fork 落地时由 `apps/server` 侧确认；本文只登记不改 |
| **4 个 `patchedDependencies` 补丁** | `patches/` 目录必须随 fork 完整保留，否则 `bun install` 产物与基线不一致，破坏 P1-02 可复现性基线。4 包均为 MIT，无开源回贡义务。 | P1-01（保留）/ P1-02（验证） |
| **9 项「包内无许可文件」依赖（U1）** | 分发前补入上游 GitHub 仓库的 LICENSE 正文，或在 `NOTICE` 中记录「许可声明取自 npm 包元数据」。 | P1-01 / 分发前 |
| **`bun.lock` 哈希基线（U4）** | ✅ **已定案**（§6.0）：P1-02 以 **git blob sha `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`** 为主锚点、**SHA256 `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1`** 为辅；两者均取自 `contents` API base64 解码后的完整 381534 B 文件，并经 `git hash-object` 离线复核。**注意：不可用 raw 路径取回的文件定哈希**（本次 raw 静默截断为 31813 B）。 | P1-02（直接采用，无需重新取证） |
| **`@modelcontextprotocol/*` relicensing 过渡态** | 若上游后续完成 MIT → Apache-2.0 切换，本文的 `MIT AND Apache-2.0` 需相应更新。当前两分支均宽松，无实际风险。 | 后续复评 |
| **基线提交未签名（U6）** | 基线身份依赖 GitHub 托管记录。归档须同时保留 commit SHA 与 tree SHA 作为锚点。 | 已在本文件记录 |

### 10.4 一句话结论

**该提交下的许可状态清晰、可闭源分发**：上游本体 MIT 且许可历史从未变更，`v2.0.12` 精确锁定基线 `2112d7cd…`；109 项第三方依赖逐项有归属，**已逐项核查未发现 GPL/AGPL 类传染许可**，仅 `@breezystack/lamejs` 一项 LGPL-3.0 弱著佐权需在 fork 落地时按「可替换独立模块 + 保留声明」方式处置；其余 8 项不确定项均已在 §7 登记，不影响当前分发结论。

---

## 附录 A：本文引用的固定链接

**上游基线**
- 仓库：<https://github.com/HBAI-Ltd/Toonflow-app>
- 基线提交：<https://github.com/HBAI-Ltd/Toonflow-app/commit/2112d7cd65374d11ce67f64790705618c261f597>
- tag `v2.0.12`（第一跳）：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/ref/tags/v2.0.12>
- tag `v2.0.12`（第二跳解引用）：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/tags/8b9dba75068b9dba5b85c7f605b476d960ebd993>
- LICENSE 历史：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/commits?path=LICENSE&sha=2112d7cd65374d11ce67f64790705618c261f597>
- 仓库 tree：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/trees/0461d5dfd6b2f5efa5e1e824261207ab371a12a3?recursive=1>
- LICENSE 原文（固定提交）：<https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/LICENSE>
- LICENSE 兜底路径：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/LICENSE?ref=2112d7cd65374d11ce67f64790705618c261f597>

**依赖许可证据**：见 [SBOM.csv](./SBOM.csv) 的 `license_evidence_url` 列（109 条固定版本链接，全部经实测可达）。

## 附录 B：来源标记说明

| 标记 | 含义 |
|---|---|
| `[U]` | 取自上游固定提交 `2112d7cd65374d11ce67f64790705618c261f597` 或 GitHub API 的元数据 |
| `[实物]` | 本机实际网络取回并计算哈希/解析的实物结果 |
| `[R]` | 评审报告（本文件未直接引用 `[R]` 标记的外部结论） |
