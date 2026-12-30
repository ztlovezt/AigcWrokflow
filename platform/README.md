# AI 短视频流水线平台 · M1 交付说明与验收记录

| 项 | 内容 |
| --- | --- |
| 交付日期 | 2026-10-31 |
| 范围 | 设计方案 §9.2.5 六批执行序列的**批 1–4 + 批 5 封装**（批 5 真实在场验收待约窗口） |
| 依据 | 《AI短视频流水线平台设计方案_v1.0.md》§2 状态机 / §5 集成规则 / §6 产物定义 / §9.2 决策记录 |
| 测试 | **26/26 单元测试通过**（2026-11-02 补 4 个 N3 变体用例）+ 8 步真实 API 冒烟通过 |

## 1. 交付物清单

```
platform/
├── manage.py
├── config/settings.py          # SQLite 默认；PIPELINE_DB=mysql 一键切 MySQL 8.4（§8 同构）
├── core/
│   ├── models.py               # 四表 run/node_task/artifact/ledger_entry + circuit_breaker
│   ├── statemachine.py         # 8 态 15 迁移单一入口（§2.2 总表代码化）
│   ├── compliance.py           # 频次引擎 6 参数 + 熔断计数 + B3 注入钩子（单一真相源，约定 3）
│   ├── ledger.py               # N0 intent / N8 receipt 双段；缺 intent 标 violation
│   ├── artifact_store.py       # 注册幂等 + schema 校验 + material_class + partial 保留
│   ├── browser_manager.py      # CDP 三态探测（no_listen / cdp_error / ok）+ 三步修复卡文案
│                              #   ↑ N-03：探测**委托** scripts/lib/start_debug_browser.py（唯一真源），不再自带一份
│   ├── adapters.py             # MediaCrawlerAdapter：拆批命令计划 + 半托管 + 产物扫描注册
│   ├── orchestrator.py         # 启动守卫链（5 条判定）+ N3→N4 闭环 + Inbox 聚合 + 复跑
│   ├── views.py / urls.py      # 13 个 REST 端点
│   └── tests.py                # 26 个用例（含 N3 变体：detail 白名单 + 平台名映射）
```

## 2. 验收口径核对（§9.2.7 三条）

| 口径 | 状态 | 证据 |
| --- | --- | --- |
| ① 主用例：Run 跑完 N0→N3→N4 并注册产物 | **机械验证通过；N3-T1 已真跑通过（2026-11-02），N3-T3 待 11-03 12:45 窗口** | `FullFlowMechanicalTest.test_n0_n3_n4_flow`（mock 浏览器探测 + 真实 jsonl 注册 + N4 自动 DONE）；**真实在场**：N3-T1 于 11-02 12:37–12:46 跑通（9m13s，CDP 接管免扫码），N0→N3→N4 全链 DONE、2 个产物注册（contents 67 行 / comments 640 行）、台账 receipt 无违规 → 详见 §4.2；N3-T3 因 `interval_24h` 顺延 |
| ② 负向用例：未登记启动 N3 → BLOCKED + 原因码 + 出口 | ✅ **通过（单测 + API 实测）** | API 实测返回 `reason_code=no_ledger_intent` +「去 N0 登记（30 秒）」 |
| ③ 盲区用例：注入 fail_count/cool_until 验证熔断两迁移 + 倒计时 | ✅ **通过（5 个注入用例）** | 冷却 48h 倒计时 >47h 实测；当月第 2 次 fuse → 任务置 QUARANTINED；次月解冻需 confirm=true |

各批次完成判定（§9.2.5）均达成：批 1 `migrate` 通过 + 8 态单测；批 2 真实 jsonl 注册 / 坏文件拒绝 / partial 标灰；批 3 未登记 BLOCKED + Inbox 聚合 + 重复登记 409；批 4 三态探测实测（本机 9222 有监听但 CDP 404 时正确报 `cdp_error` + 修复命令）。

## 3. 真实数据冒烟中发现并已修的三处

1. **台账 CSV 混写**：真实台账有 `13（+130 条评论）` 这类手写值，`int()` 直接崩 → 改前导数字提取（`_lead_num`）。
2. **守卫顺序**：前置节点检查先于台账检查会把「未登记」报成「前置未完成」，验收负向用例过不了 → 台账 intent 判定前移（代码注释说明）。
3. **产物目录名**：真实 MediaCrawler 落盘是 `data/douyin/jsonl` 而非 `data/dy/` → 测试与扫描对齐。

## 4. 偏差与口径说明（如实记录）

| # | 偏差 | 原因与处置 |
| --- | --- | --- |
| 1 | TestHub 配置模板未复用 | 本机全盘检索无 TestHub 代码库（仅有评审文档）→ 按方案 §8 技术选型表**重建同构配置**；若日后找到模板可对比合入 |
| 2 | 默认 SQLite 而非 MySQL 8.4 | 本机无 MySQL/Redis 服务 → M1 用 SQLite + `circuit_breaker` 库表计数；`PIPELINE_DB=mysql` env 开关已备好，Q2 部署切换 |
| 3 | 频次余量实况 | 冒烟时 douyin 被正确拦截：`interval_24h`（T2-W1-01 为当日任务）+ 窗口外警告——证明引擎对真实台账生效 |
| 4 | `POST /api/runs` 实际路径为 `/api/runs/create` | 避免与 GET 列表同路径的方法路由，功能等价（API 草案 §10.1 实现细节） |
| 5 | N4 脱敏 | M1 平台库只存产物路径不存内容行，天然不落个人信息；字段裁剪随对外导出实现（M2 之后） |
| 7 | **N-04 真实在场验收结论（2026-11-03 补记）** | 主用例①**全达成** → **M1 由 🟡 翻 ✅**：N3-T1（11-02 12:37，9m13s）+ N3-T3（11-03 12:46，**1m52s**，rc=0）各真跑一次，两条 Run 的 **N0→N3→N4 全链 DONE**、产物均已注册（contents 67+1 行 / comments 640+10 行，均 `status=ok`、`material_class=public`）、台账 receipt 均 `violation=false`。**用例数 22 → 26**（detail 变体 / creator 拒绝 / detail 缺参 / 平台名映射），`python manage.py test core` **26/26 通过**（2026-11-03 复跑仍 26/26）。**口径订正**：引擎 `interval_24h` 实为**日期粒度**（`(today-last[0]).days < 1`，11-03 00:00 即放行），本次按**更严的真实 ≥24h 纪律**执行（距上次落产物约 24h00m）。**契约偏差作废**：交接单 §8.3 记「start 响应不含 `preflight` → 前端『前置脚本步骤』恒为空」**实测不成立**（现码返回 `preflight` 且 `node.progress.preflight` 为 1 步数组，浏览器实测弹层正常渲染）→ 该偏差结论作废，**前端未改一字** |
| 6 | **本机未装 Django**，平台代码当前无法在本机运行 | N-03 实测发现：本机三个 Python 环境（系统 3.13 / mediacrawler venv / SAD venv）**均无 django**，pip 安装因网络受限未完成 → 平台「22/22 单测通过」是**当时环境**的记录，非本机现状。故 N-03 的一致性验证改用**不依赖 Django** 的方式（stub 掉 `django.conf.settings`），验收标准本身没有被削弱：`scripts/tests/test_browser_manager_parity.py` 8 个用例覆盖三态一致性、字段契约、脚本缺失降级、「平台不得自带探测逻辑」四条。装上 Django 后可再跑 `python manage.py test core` 补齐平台侧全量<br>**【2026-11-02 已闭合】** 本机 pip 装齐 `django 5.2.18` + `djangorestframework 3.18.3` + `jsonschema 4.26.0`（§6 三项依赖齐备），`python manage.py test core` 实跑 **22/22 通过、0 失败**（2.5s）；`scripts/tests/test_browser_manager_parity.py` 由 skip（平台代码不在）转为 **8/8 PASSED**，全量 pytest 由 163 passed / 1 skipped 变为 **164 passed / 0 skipped**。偏差影响范围仅限「平台侧测试能否在本机复跑」，**设计结论未变** |

## 4.1 N-03 收尾（2026-11-01，`start_debug_browser.py` 平台化）

| # | 子任务 | 状态 | 实测证据 |
| --- | --- | --- | --- |
| 1 | `browser_manager.probe()` 改为调脚本的三态实现 | ✅ | 平台与脚本三态逐项一致（`no_listen`/`cdp_error`/`ok` × `state`/`cdp_ok`/`browser`/`douyin_page`）；8 个用例钉住（`test_browser_manager_parity.py`）。脚本加载失败时归入 `cdp_error` 并说明原因，**不假报 ok** |
| 2 | 收紧 `--kill-squatter` | ✅ | ① 占位者带 `--remote-debugging-port`（是**调试实例**）→ 拒绝 kill（杀掉用户正在用的调试浏览器不可逆）；② 需再加 `--yes-kill` 二次确认才结束进程；③ 单测覆盖两条路径 |
| 3 | `--run-batch` 批次清单 | ✅ | 生成 `output/review/batch_plan_*.md`：抖音 4 批 ×3 词 + 小红书 2 批 ×5 词，每批附 MediaCrawler 命令与台账登记命令；命令形态与 `adapters.build_commands` / `compliance.split_batches` 同口径（3 词/批、5 词/批） |
| 4 | 登录态失效自愈引导 | ✅ | 从「报告未登录」升级为三步可执行引导：① 给出带调试端口 + 登录页 URL 的完整命令 ② 明确「用小号扫、必须是这个窗口」③ 给出扫完的校验命令；并按 user-data-dir 里有无 cookie 库区分「曾登录过（cookie 过期）」与「第一次用」，两者都说明**扫完免扫码** |

**口径同源的实现方式**：平台用 `importlib` 按路径加载 `scripts/lib/start_debug_browser.py`（该目录不是 Python 包），缓存键 `_sdb_start_debug_browser`；
登录态校验仍留在平台侧（依赖 Django settings 与 playwright，是平台层职责，不进脚本层）。

**顺带修的一处健壮性**：`_douyin_page_open()` 原来假定 `/json/list` 返回 list of dict——
返回结构异常时 `probe()` 会抛异常。探活绝不该因数据格式异常而崩，现已加类型守卫。

## 4.2 N-04 真实在场验收（2026-11-02 首轮部分达成；**2026-11-03 全达成**）

**结论（R9 更新）**：**主用例①全达成 → M1 由 🟡 翻 ✅。** N3-T1 真跑通过（11-02 12:37，9m13s）；N3-T3 已于 **11-03 12:46 真实在场跑通**（1m52s，rc=0，contents 1 行 / comments 10 行，N0→N3→N4 全链 DONE，台账 receipt `violation=false`）。下方 §4.2 的「一 / 二 / 三」为 11-02 首轮记录（保留原文），**§4.2.1 为 11-03 T3 补记**。

**一、前置 4 条（实况核对）**

| # | 前置 | 实测 |
| --- | --- | --- |
| 1 | 与上次 douyin 任务间隔 ≥24h | 上次 11-01（11:51 / 12:15）→ 本次 11-02 12:37 起 = **24h22m** ✅ |
| 2 | W45 本周 douyin 预算 ≤3 次 | 引擎实测 `weekly_used=0/3` ✅（**订正**：11-01 的 4 次属 **W44**，W45 到本次为 0 次；此前文档写的「W45 已用 4/3」是周次错记） |
| 3 | N-03 完成 | 批次清单 `output/review/batch_plan_20261101_1910.md` ✅；本次命令改由平台 `adapters.build_commands` 生成 |
| 4 | 浏览器 + 登录态 | 脚本 WMI 拉起 Chrome 155（pid 8436）；`--check` → 登录态 **5/5 cookie**；平台 `GET /api/browser/state` → `state=ok, login_ok=true` ✅ |

**二、N3-T1 全链（真实在场）**

| 步骤 | 实测 |
| --- | --- |
| 平台下发 | `POST /api/runs/create` → `POST /api/ledger/intent` → `POST /api/runs/1/nodes/N3/start` 全 2xx；命令 `uv run main.py --platform dy --lt qrcode --type search --keywords "AI短剧,AI漫剧,短剧制作" --crawler_max_notes_count 20 --get_comment yes --save_data_option jsonl`，抖动 4.4s |
| 执行 | 本机终端跑 MediaCrawler（CDP 接管既有登录态，**免扫码**），**9m13s**，rc=0 |
| 收产物 | `POST /api/runs/1/nodes/N3/collect` → `collected=true`；**N3/N4 全链 DONE**；Run `current_node=N4` |
| 注册 | `search_contents_2026-11-02.jsonl`（67 行）、`search_comments_2026-11-02.jsonl`（640 行），`status=ok`、`material_class=public` |
| 台账 | `POST /api/ledger/receipt` → 201、`violation=false`；库内 intent+receipt 各 1 条；**CSV 未双写**（方案 §9.2.6 约定 2） |

**三、N3-T3 为何被拦（红线生效，非缺陷）**

`POST /api/runs/2/nodes/N3/start` → **409**，`reason_code=interval_24h`：
「与上次任务（T1-W1-02）同日，间隔 <24h（本周已用 1/3 次）」。

§5.2 规则 2-③ 要求两次任务间隔 ≥24h，而主用例①的「N3-T1 与 N3-T3 各跑一次」**各占一次频次预算** → 口径①实际需要**两个跨日窗口**（频次红线优先于验收进度）。平台侧准备已完成（Run id=2、N0 intent 已登记、detail 命令已验证生成正确），执行顺延至 **11-03 12:45**。

> **这是验收负向用例的现网（非 mock）实证**：守卫链对真实台账生效，返回 409 + 原因码 + 频次余量。

**四、随本次验收补齐的两处 M1 实现缺口**（批 5 兑现所必需，非预开发）

| # | 缺口 | 处置 |
| --- | --- | --- |
| 1 | `build_commands` 只认 `--keywords`，而 MediaCrawler 的 detail 变体用 `--specified_id` → 口径①的 N3-T3 根本无法下发 | 补 detail 变体；变体白名单：creator（T2）按 §9.5.3 明确 BLOCKED（`unsupported_mode`），detail 缺内容 ID → BLOCKED（`bad_params`） |
| 2 | Run 参数 `platform` 的两个口径混用：台账/落盘用 `douyin`，CLI 用 `dy`（jsonl 实际落在 `data/douyin/jsonl/`，`data/dy/` 只是媒体下载目录） | 加 `MC_PLATFORM_ID` 映射，Run 参数保持台账口径，CLI 侧转 `dy`；补单测钉住 |

**用例数 22 → 26**（新增 detail 变体 / creator 拒绝 / detail 缺参 / 平台名映射），`python manage.py test core` **26/26 通过**。

### 4.2.1 N3-T3 真实在场补记（2026-11-03，第二个跨日窗口）

**前置解锁**：`GET /api/compliance/quota?platform=douyin` → `blocks=[]`（`interval_24h` 放行）、`weekly_used=1/3`、`warns=[time_window]`（**仅告警不阻断**，§5.2 规则 2-⑤）；`python manage.py test core` → **26/26**；脚本 `--check` → **登录态就绪 5/5 cookie**；`GET /api/browser/state` → `state=ok, login_ok=true`；`GET /api/browser/preflight` → `ok=true, blocking=false`；`bash scripts/start_platform.sh --migrate` → 「端口已有实例在跑」→ **复用不重启**。

**执行链路（命令按平台返回原文执行，未改写）**

| 步骤 | 实测 |
| --- | --- |
| 启动 | `POST /api/runs/2/nodes/N3/start`（`{"semi_managed":true}`）→ **200**（平台先 `resolved` 再重走守卫链 → 放行）；下发 `uv run main.py --platform dy --lt qrcode --type detail --specified_id "7673851043746221352" --get_comment yes --save_data_option jsonl`（cwd=`Skills/mediacrawler`，抖动 5.10s） |
| 执行 | **1m52s**（12:46:33 → 12:48:25），**rc=0**，`Douyin Crawler finished`（CDP 接管既有登录态、**免扫码**） |
| 收产物 | `POST /api/runs/2/nodes/N3/collect` → `collected=true` → **N3/N4 全链 DONE**，Run#2 `status=DONE`、`current_node=N4` |
| 注册 | `detail_contents_2026-11-03.jsonl`（**1 行**）、`detail_comments_2026-11-03.jsonl`（**10 行**），均 `status=ok`、`material_class=public` |
| 台账 | `POST /api/ledger/receipt` → **201**、`violation=false`（`count=11` / `minutes=1.9`）；库内台账 **5 行** |

**采集内容**：《AI短片〈反正也没时间活〉》（aweme_id `7673851043746221352`，T1-W1-01 爆款候选）→ contents 1 条 + 评论 10 条（`creator_hash` 已哈希、昵称已脱敏）。

**两条口径订正（如实记录，不改设计结论）**

| # | 订正项 | 原记录 | 实测 |
| --- | --- | --- | --- |
| 1 | `interval_24h` 的判定粒度 | 按「真实 ≥24h」写「最早 11-03 12:37 后」 | 引擎实为**日期粒度**（`(today - last[0]).days < 1`）→ **11-03 00:00 后即放行**；本次按**更严的纪律** 12:46 起执行（距 11-02 12:47 落产物约 **24h00m**），未利用宽松粒度 |
| 2 | `POST /nodes/N3/start` 返回结构 / 前端「前置脚本步骤」 | 交接单 §8.3 记「不含 `preflight` → 该区块**恒为空**」 | **不成立**：现码返回 `{started, semi_managed, commands, preflight, node}`，`node.progress.preflight` 为 1 步数组；浏览器实测弹层该区块**正常渲染** → 偏差结论作废，**前端未改一字** |

**N-05b 联调实测（2026-11-03，系统 Chrome 驱动真实页面）**

| 验收点 | 判定 | 实测 |
| --- | --- | --- |
| 真实 Run 可追踪 | ✅ | Run #2 · P0 · DONE · douyin · detail · T3-W1-01 在列；N0/N3/N4 三节点 `st-DONE` **全绿**，与 API 一致 |
| 节点弹层 | ✅ | 「前置脚本步骤」与「采集命令计划」**两区块均正常渲染**，命令含 `--type detail --specified_id "7673851043746221352"` |
| 适配器徽标 | ✅ | N3 = `⚙ MediaCrawlerAdapter 采集执行` |
| Inbox 顶栏 | ✅ | **「🔔 待办 1」**（由 2 降为 1，剩余 Run#6 为预期演示态） |
| 产物 | ✅ | `GET /api/artifacts` → 4 条，T3-W1-01 的 detail 两条 `material_class=public` |
| 频次拦截可见 | ✅ | 真实模式到「启动 N3」被 `interval_24h` 拦截，页面显示原因码 + 出路文案 |
| 触发流闭环 | ✅ | mock 模式（`/static/workbench/index.html?mock=1`）五步**全走完**，末步「✓ 产物已登记，工作流闭环」 |

> **mock 模式用法提醒**：根路径 `/` 的 302 会**丢弃 query string** → 访问 `/?mock=1` 会落进**真实链路**（曾误造 2 条临时 Run + 1 条临时 intent，已全部清理）。mock 演示请直接访问 `/static/workbench/index.html?mock=1`。

## 4.3 【临时措施】interval_24h 联调期临时解除（2026-11-04 起）

开发及测试联调阶段，环境变量 `PIPELINE_RELAX_INTERVAL_24H=1` 把频次引擎第 ③ 组「两次任务间隔 ≥24h」由 **BLOCK 降级为 WARN**（原因码 `interval_24h_relaxed`，响应带 `interval_24h_relaxed=true` 字段），其余五组频次参数与熔断机制照旧生效。**恢复**：删除/置 0 该环境变量并重启服务；恢复条件与纪律详见 `P0_W1/P0-04_合规台账与频次约束.md` §六 与《P1 业务 × M2 平台 双轨并行执行方案_v1.0》§十。测试：`IntervalRelaxTest` 两用例（28/28 通过）。

## 5. 批 5 在场验收操作指引（约 40 分钟窗口）

```bash
# 0. 本人终端启动调试浏览器并扫码（一次性，§1.3）
#    用脚本而不是手打命令：它负责定位 chrome.exe（不在 PATH）、用 WMI 常驻启动
#    （活过会话清理）、三态探活，并在登录态失效时给出重扫码引导。
python scripts/lib/start_debug_browser.py --run-batch
#    ↑ 同时输出「采集批次清单」到 output/review/batch_plan_*.md —— 批 5 免看屏幕抄命令
#    底层等价于：chrome --remote-debugging-port=9222 --user-data-dir="C:\AI\chrome-debug"
#    只探活不启动：python scripts/lib/start_debug_browser.py --check

# 1. 启动平台
cd platform && python manage.py runserver 127.0.0.1:8000

# 2. 创建 Run → N0 登记 → 启动 N3（**服务端自动采集**，返回采集器状态）
POST /api/runs/create        {"stage":"P0","params":{...,"task_id":"T1-W2-01",...}}
POST /api/ledger/intent      {"run_id":1,"task_id":"T1-W2-01",...}
POST /api/runs/1/nodes/N3/start   # 起后台采集器（MediaCrawler 经 CDP 接管调试浏览器）

# 3. 轮询进度（前端 1.5s 一次；页面实时显示关键词/翻页/已落盘条数）
GET /api/runs/1/collect-status   # {running, phase, progress:{current_keyword,pages,done,elapsed_sec}}

# 4. 采集完成后由**本人点「接受产物」**才收产物（人工确认闸门保留）
POST /api/runs/1/nodes/N3/collect
#    → 扫描 data/douyin/jsonl 新产物 → schema 校验 → 注册 → N3/N4 自动 DONE

# （可选）中途要停：POST /api/runs/1/collect-stop → 只终止平台自己的采集子进程
```

注意：频次引擎对真实台账生效——若当日已有任务记录会被 `interval_24h` 拦截，验收请选间隔 ≥24h 的窗口。

## 6. 运行方式

### 6.1 一键启动脚本（推荐，2026-11-02 新增）

| 脚本 | 用途 | 调用 |
| --- | --- | --- |
| `scripts/start_platform.sh` | **后端**一键启动：依赖检查 → 端口检测 → 迁移 → 启动 → 日志 | `bash scripts/start_platform.sh [--port 8000] [--host 127.0.0.1] [--migrate]` |
| `scripts/start_demo.sh` | **前端演示**一键启动：页面定位 → 后端可达性检查 → 端口检测 → 静态服务 → 开浏览器 | `bash scripts/start_demo.sh [--port 8080] [--api http://127.0.0.1:8000] [--no-open]` |

**脚本自带的五件事**：

1. **依赖与运行环境检查**——自动在候选解释器中挑「装齐 django/rest_framework/jsonschema」的那个（mediacrawler venv 有 openai/jieba 但无 django，系统 python 3.13 反之）；缺依赖时直接给出安装命令并退出码 4。
2. **端口占用检测**——用 `netstat -ano` 找监听进程，再**探活本平台自己的 API** 判定端口上是「本平台实例」还是「外部进程」：是本平台就提示直接访问并退出 0；是外部进程就给出换端口命令与 `taskkill` 提示并退出 5。
   > 注：**不能用「PID 文件比对端口属主」**——Git Bash 的 `$!` 是 MSYS 侧 PID，`netstat` 报的是 Windows 侧 PID，实测两者不同（1411 vs 40904），比对必然失配。
3. **启动确认**——启动后轮询 `/api/inbox` 直到返回 200 才算就绪，最多 12.5 秒。
4. **日志输出**——日志写到 `output/logs/platform-<时间戳>.log`（演示同理 `demo-<时间戳>.log`）。
5. **失败回滚**——就绪失败时打印日志尾部、结束刚起的进程、删除 PID 文件，**不留占端口的僵尸**。

**跨端口演示**：演示服务（8080）与后端（8000）不同端口时，脚本会自动生成一份带 `__API_BASE__` 注入的副本到 `platform/core/static/demo/index.html`（**不改源文件**），页面据此改写 API 基址。

```bash
# 典型用法
bash scripts/start_platform.sh --migrate     # 起后端（含迁移）
bash scripts/start_demo.sh --no-open         # 起前端演示（不开浏览器）
# 纯 mock 演示（无后端也能看界面）
bash scripts/start_demo.sh --port 8081 --no-open   # → http://127.0.0.1:8081/?mock=1
```

### 6.2 手工方式

```bash
pip install "django>=5.0,<5.3" djangorestframework jsonschema
cd platform
python manage.py migrate
python manage.py test core        # 22/26（本机 2026-11-02 实测：Django 5.2.18 / DRF 3.18.3 / jsonschema 4.26.0，全绿）
python manage.py runserver 127.0.0.1:8000
```

### 6.3 工作台入口与端点（2026-11-02 新增）

| 路径 | 说明 |
| --- | --- |
| `/` | 302 → `/static/workbench/index.html`（工作台单文件静态页） |
| `/static/workbench/index.html` | 工作台本体；加 `?mock=1` 进入 mock 演示模式 |
| `GET /api/node-labels` | 业务节点命名 + T1–T4 任务卡定义（用户视角） |
| `GET /api/task-templates` | T1–T4 四张卡 + 各自频次余量（已用/总量/剩余/重置时刻） |
| `GET /api/browser/preflight` | 浏览器三态 + 登录态预检。**默认只探测不启动**；带 `?auto_launch=1` 才会自动拉起 |
| `POST /api/browser/ensure` | 确保调试浏览器可用：**自动拉起**（WMI）+ 等待 CDP 就绪 + 登录态自愈（R21） |
| `GET /api/browser/login-check` | 轻量登录态轮询（前端扫码等待用；`login_ok=true` 即自动继续） |

> **调试浏览器已改为平台自动拉起**（R21，2026-11-06）
>
> 原口径「平台不代劳启动 GUI」（§1.3）的真实理由是：`subprocess.Popen` 拉起的 GUI 属于当前会话
> 进程树，会话清理时会被一并收走。而 `start_debug_browser.py` 的 `launch()` 走 **WMI
> `Win32_Process.Create`**（父进程是 WmiPrvSE，不在本会话），能活过会话清理——障碍已被脚本层解决。
>
> 故自 R21 起：点「启动 N3 采集」→ 平台**自动拉起调试浏览器并等待 9222 就绪**（约 6–12s），
> 就绪后继续下发命令计划；登录态失效则**自动打开抖音页**并返回 `qr_required`，前端提示扫码
> 并每 2s 轮询，**扫完自动继续**。用户不再需要手敲 chrome 命令或手动 `--check` 探测。
>
> **边界**：MediaCrawler 采集命令仍按半托管下发到用户终端执行（长耗时任务，需人看进度与产物）；
> 自动化的只是「浏览器启动 + 登录态」这一段。

> **采集执行已改为服务端自动（R22，2026-11-06）**
>
> B8 步④（终端执行 + 收产物）原本要求**手动把命令复制到本地终端**跑，再回页面点收产物——
> 这与前端易用性主旨相违背。R22 起：点「启动 N3 采集」→ 服务端起后台采集进程
> （MediaCrawler 经 CDP 接管 R21 已自动拉起的**已登录**调试浏览器，在抖音页自动输入关键词检索），
> 页面实时反馈「当前关键词 / 翻页数 / 已落盘条数 / 用时 / 爬虫日志」，
> 采集完成后「接受产物」按钮由**灰（禁用）自动转蓝（可点）**，点一下才做收产物注册。
>
> **工作流衔接完全不变**：状态机仍是 `N3 RUNNING → 用户接受产物 → N3 DONE → N4 DONE`；
> 台账 intent/receipt 语义、Run 参数、产物落点均未动。人工确认闸门（点一下才收产物）保留。
>
> 新增端点：`GET /api/runs/{id}/collect-status`（进度轮询）、`POST /api/runs/{id}/collect-stop`（中止采集）。

### 6.3.1 产物附件链接（R24，2026-11-06）

产物早已在 `Artifact` 表中登记（`/api/artifacts` 端点也早就有），但 RUN 列表与
T1 弹窗都没接出口——用户拿不到可点击的附件链接。R24 补齐这条链路：

| 入口 | 位置 | 说明 |
| --- | --- | --- |
| **RUN 列表（主入口）** | 每个 Run 卡片时间线下方「产物附件（N）」区块 | 逐条列出：类型徽标 + **可点击文件名链接** + 行数 + 体积；Run 头部有 📎 数量徽标 |
| **节点详情弹窗** | 点节点 → 「产物附件（N）」区块 | 节点级明细（与上面的 Run 级总表层级不同，不重复渲染） |
| **T1 弹窗（辅助入口）** | 第 4 步「终端执行 + 收产物」与第 5 步「N4 产物登记」 | 「去 Run 列表查看 →」按钮：关弹层 → 展开目标 Run → 滚动定位 → 高亮 |

**附件链接按 `artifact.id` 定位**（`/api/artifacts/{id}/download`），不暴露裸 path——
因为 MediaCrawler 按日期累加写同一文件，不同 Run 可能登记**同一 path**，
按 path 链接会串到别的 Run 的产物上。

**失效处理**：文件已不在磁盘 → 序列化层 `exists=false` → 前端渲染为红色「附件已失效」
并**不渲染链接**（不出死链）；下载端点同时返回 404。下载端点只认已注册的
artifact id，且解析后的绝对路径必须仍在 `WORKSPACE_ROOT` 之内（防路径逃逸）。

> 新增端点：`GET /api/artifacts/{id}/download`（附件下载）、`GET /api/runs/{id}/artifacts`（Run 维度产物清单）。
> 端点 25 → 27。序列化层新增字段：`filename` / `size_bytes` / `line_count` / `download_url` / `exists`。

### 6.3.2 产物分析：N4.5 六段链路的服务端执行（R25，2026-11-06）

**问题**：`scripts/06_analyzer/analyzer.py` 的六段链路（两份 jsonl → 统计 → 两段式分析 →
报告 → 证据回查 → 待确认）早已完整，但平台**只读不跑**——`stage_progress._review_batches()`
只扫已落盘报告，页面上没有任何「发起分析」的入口。

**做法**：新增 `platform/core/analyzer_runner.py`（后台线程 + 子进程，与 `collector.py` 同模式），
**不改分析逻辑、不改产物格式**，只补「取文件 + 起进程 + 报进度」这一环：

```
点「产物分析」（Run 卡片的产物附件区右侧）
  → POST /api/runs/{id}/analyze         取该 Run 的 contents/comments 两个附件
      → 后台跑 analyzer.py --mode llm（失败按既有 auto 语义降级规则版）
      → 产物落 output/review/<批次>/{review_request.md, findings.json, stats.json}
  → GET  /api/runs/{id}/analyze-status  前端每 1.5s 轮询
  → 完成 → 弹窗（一句话结论 + 结论条数 + 证据回查）+ 三个下载链接
```

- **批次名** = 该 Run 的 `params.task_id`（如 `T1-20261106-马尔芙2`），与既有
  `T1-W1-00` / `P1-batch-1104` 命名一致，在「N4.5 批次报告」列表里一眼对上是哪次采集。
- 产物格式不变 → `_review_batches()` **无需改动**即可自动收录新批次。
- 缺输入附件时返回 409 + 可读原因（点名缺「视频内容表」还是「评论数据表」），不静默失败。

**顺带修掉的阻塞**：`--mode llm` 依赖 `openai` SDK，但本机三个解释器都没装、PyPI 不可达 →
LLM 模式直接 `ModuleNotFoundError`、`auto` 静默降级成规则版。已给 `analyzer.py` 加
**标准库兜底客户端**（`make_client()`：有 SDK 用 SDK，没有则用 urllib 直连 OpenAI 兼容
`/chat/completions` 的 SSE 流），`call_llm()` 一行未改。实测 LLM 模式在平台 Python 下可跑。
- 报告下载只允许该批次目录下的三份已知产物（`review_request.md` / `findings.json` / `stats.json`），
  批次名与解析路径都做逃逸校验。

> 新增端点：`POST /api/runs/{id}/analyze`、`GET /api/runs/{id}/analyze-status`、
> `GET /api/review/reports/{batch}/download`。端点 27 → 30。

### 6.4 工作台一键启动（桌面双击入口，2026-11-02 新增；2026-11-04 修依赖探测）

| 文件 | 位置 | 作用 |
| --- | --- | --- |
| `scripts/start_workbench.sh` | 仓库 `scripts/` | **主脚本**：依赖检查 → 静态页定位 → 端口归属判定 → 迁移 → 起后端 → **以展示页 HTTP 200 为就绪判据** → 自动打开浏览器 |
| `scripts/start_workbench.bat` | 仓库 `scripts/` | Windows 包装（**纯 ASCII**）：探测 bash.exe 后委派给上面那个 .sh；**退出码 4 时自动建 venv 并重试一次** |
| `scripts/setup_platform_env.sh` | 仓库 `scripts/` | **平台专用 venv 的一键安装/修复**（`platform/.venv`）：幂等；`--recreate` 强制重建 |
| `AI短视频工作台.bat` | 桌面 `C:\Users\Administrator\Desktop\` | **双击入口**：扫描 `C:\AI\Ai_Agent\*` 找到含 `platform\manage.py` 的仓库目录 → 调用 `scripts\start_workbench.bat` |
| `scripts/create_desktop_shortcut.ps1` | 仓库 `scripts/` | 生成真正的 `.lnk` 桌面快捷方式（需你在本机 PowerShell 跑一次；本会话环境禁止 COM 自动化，无法代为生成） |

**为什么不需要第二个静态服务器**（与 `start_demo.sh` 的 8080 方案的区别）：展示页是 Django 自带的单文件静态页，`runserver` 的 staticfiles 直接托管 `/static/workbench/index.html` → **页面与 API 同源**（都在 8000），页面里写死的相对路径 `fetch('/api/...')` 天然指向同一个后端；另放 8080 就得让页面改写 API 基址，多一层可错配的耦合（演示用途仍用 `start_demo.sh`）。

**三个分支与实测结果（2026-11-02）**：

| 分支 | 判据 | 行为 | 实测 |
| --- | --- | --- | --- |
| 端口空闲 | `netstat` 无监听 | 迁移 → 起后端 → 轮询展示页 200 → 开浏览器 | ✅ 8010 启动成功，**脚本退出后进程仍存活**（`disown` 是关键，漏了会被连带杀掉） |
| 端口已被**本平台**占用 | 展示页返回 200 | 复用不重启，直接开浏览器 | ✅ 8000（PID 33112）正确识别为复用，退出码 0 |
| 端口被**其他程序**占用 | 展示页非 200 | 明确报错 + 给换端口命令，退出码 2 | ✅ 8011 被 `http.server` 占用时正确报错并退出 2 |

**三个必须知道的坑（已在脚本里处理）**：

1. **本机装了 HTTP 代理**（`http_proxy=http://127.0.0.1:53846`）→ `curl` 的本地探测会走代理，服务已死时代理回 **502**，会让「端口归属」误判成「不是本平台」。脚本统一用 `probe()`（`curl --noproxy '*'`）探测本机地址。
2. **`.bat` 必须纯 ASCII**：cmd 按 ANSI 代码页（中文系统 936）解析 `.bat`，文件里的 UTF-8 中文可能被解成 `&`/`|`/`)` 从而**破坏 if 块结构**（实测报 `Git was unexpected at this time`）。因此桌面 `.bat` 不写字面中文路径，改用 `dir /b /ad` 扫描出仓库目录后以**变量展开**传参（展开值不参与语法解析）；所有中文提示由 `.sh` 输出（UTF-8 + `chcp 65001`）。
   > 附带发现：该 cmd 环境里 **`for /d` 枚举不出子目录**（无输出），`dir /b /ad` 正常——所以脚本用后者。
   > 再附带：该 cmd 环境里 **`timeout` 被 Git Bash 的 GNU 版抢占**（报 `invalid time interval '/t'`）——`.bat` 里一律用 `ping -n N 127.0.0.1 >nul` 代替 `timeout /t N`。

**★ 2026-11-04 修复：桌面双击报「缺少依赖 django rest_framework jsonschema」**

**现象**：桌面双击 `AI短视频工作台.bat` → `✘ 缺少依赖：django rest_framework jsonschema` → 退出码 4。

**根因**：平台此前靠「扫一遍候选解释器、看谁 import 得动 django」来定位 Python。候选里 `Skills/mediacrawler/.venv`（有 playwright 无 django）、`command -v python3/python`（桌面双击时 PATH 上是 `C:\Program Files\Python311`，**无 django**）全都不满足 → 探测全灭 → 误报缺依赖。而装了 django 的解释器是 **WorkBuddy 进程内部的 python 3.13**（`~/.workbuddy/binaries/python/...`），**不在桌面双击的 PATH 上**——即平台把「宿主 PATH 里恰好有个装好依赖的 python」当成了前提，这前提在桌面场景不成立。

**修法（两层）**：

| 层 | 改动 | 作用 |
| --- | --- | --- |
| ① 根治 | 新建 **`platform/.venv`**（平台自有虚拟环境：django 5.2.18 / DRF 3.18.3 / jsonschema 4.26.0 / playwright），并把它设为两个启动脚本候选的**第一位** | 平台不再依赖宿主 PATH，与宿主 Python 完全解耦 |
| ② 自愈 | `start_workbench.bat` 遇**退出码 4** → 自动跑 `setup_platform_env.sh` 建 venv → **重试一次**启动 | 全新机器/换机后首次双击即自愈，无需人工干预 |

**`setup_platform_env.sh` 的两条关键设计**（离线可用是硬要求）：

- **建 venv 用本机已有解释器**（`Skills/mediacrawler/.venv` → PATH 上的 python），**不让 uv 去下载 Python 发行版**——桌面环境常受限网，实测 `uv venv --python 3.13` 会尝试从 GitHub 下载 CPython 并失败（`Failed to download ... python-build-standalone`）。
- **装依赖优先 `uv pip install --offline`**（本机 uv 缓存已有全部 wheel，实测命中），未命中才退回在线模式。

**实测（模拟 Explorer 双击：PATH 只留 system32 + Git，无 WorkBuddy python、无 Python311）**：

```
✘ 缺少依赖： django rest_framework jsonschema
[INFO] Dependencies missing - building platform\.venv (one-time setup)...
› 用本机解释器建 venv：.../mediacrawler/.venv/Scripts/python.exe (Python 3.11.0)
✔ venv 就绪：.../platform/.venv/Scripts/python.exe
✔ 依赖已装（uv 离线缓存命中）
✔ 依赖验证通过：django / rest_framework / jsonschema
✔ Python：.../platform/.venv/Scripts/python.exe (Python 3.11.0)
✔ 展示页就绪（HTTP 200）
[DONE] Workbench is up.
```

退出码 **0**。另有回归：`manage.py test core` → **26/26 OK**（用 `.venv` 解释器）。

**桌面双击后的验证步骤**：

1. 弹出的黑色终端窗口应依次出现 `① 运行环境检查` → `② 端口占用判定` → `③ 数据库迁移` → `④ 启动后端` → `⑤ 等待展示页就绪`，最后一行是 **`✔ 展示页就绪（HTTP 200）`**；
2. 浏览器自动打开，标题应为 **「AI 短视频流水线 · 工作台（N-05a）」**；
3. 页面内自检：顶栏 Inbox 数字、浏览器通道徽标、`/api/task-templates` 的四张任务卡频次余量是否都有值；
4. 停止服务：终端里打印的 `kill <PID>`（或 `taskkill /PID <PID> /F`，PID 见 `output/logs/platform-8000.pid`）。

**手动用法**：

```bash
bash scripts/setup_platform_env.sh                  # 只建/修 venv（幂等）
bash scripts/setup_platform_env.sh --recreate       # 强制重建 venv
bash scripts/start_workbench.sh                      # 起后端 + 开浏览器
bash scripts/start_workbench.sh --port 8010          # 换端口
bash scripts/start_workbench.sh --no-open            # 只起不开浏览器
bash scripts/start_workbench.sh --no-migrate         # 跳过迁移
```

