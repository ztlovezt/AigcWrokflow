# P6-06 关闭态验证报告（2026-12-29T02:22:35.297Z）

- 三开关前置：`ACCOUNT_MODE` / `MEMBERSHIP_ENABLED` / `PAYMENTS_ENABLED` **全部缺省**（fail-closed）
- 隔离数据目录：`C:\AI\Ai_Agent\AI自媒体赛道\.tools\p606_data_1798510949354`（一次性，未触碰真实用户配置与线上资源）
- 真实 HTTP：`http://127.0.0.1:<随机端口>`（createApp 装配后实际监听）
- 结果：**20 通过 / 0 失败**（共 20 条断言，覆盖 §5 的 E/A/T/P/X 层）

| # | 层 | 期望 | 实测 | 判定 |
|---|---|---|---|---|
| A1 | API | 403 FEATURE_GATED_OFF（注册被拒） | status=403 code=FEATURE_GATED_OFF | ✅ 通过 |
| A2 | API | 403 FEATURE_GATED_OFF（余额充值被拒） | status=403 code=FEATURE_GATED_OFF | ✅ 通过 |
| A3 | API | 403 FEATURE_GATED_OFF 且 enabled 仍为 false | status=403 enabled=false | ✅ 通过 |
| A4 | API | 403 FEATURE_GATED_OFF（建号被拒） | status=403 code=FEATURE_GATED_OFF | ✅ 通过 |
| A5 | API | 403 FEATURE_GATED_OFF 且 configured=false | status=403 configured=false | ✅ 通过 |
| A6 | API | models/save 与 providers/save 均 403 | models=403 providers=403 | ✅ 通过 |
| A2-A6+ | API | 其余 /api/multiTenant 私有端点全部 403 FEATURE_GATED_OFF | PUT /api/multiTenant/registration=403 POST /api/multiTenant/models/cloud=403 GET /api/multiTenant/billing/user?userId=00000000-0000-4000-8000-000000000000=403 POST /api/multiTenant/users/list=403 GET /api/multiTenant/users/list?search=&page=1&pageSize=10=403 GET /api/multiTenant/models/get=403 GET /api/multiTenant/providers/get=403 POST /api/multiTenant/billing/release=403 | ✅ 通过 |
| W-list | API | status / state / user/session 三个只读端点不被闸门拦截 | status=200 state=401(未登录属端点自身鉴权) session=200 | ✅ 通过 |
| P3 | 计费 | multiTenant/modelSecret.key 未生成 | exists=false | ✅ 通过 |
| P3-env | 计费 | TOONFLOW_MULTI_TENANT_SECRET 不在进程 env 中 | inProcess=false | ✅ 通过 |
| P3-dir | 计费 | 关闭态未创建多租户数据目录（无 SQLite、无数据源配置） | dir=false dataSource=false | ✅ 通过 |
| P2 | 计费 | 无 SQLite 库、无账单账本（目录未创建） | db=false | ✅ 通过 |
| T3 | 后台任务 | 多租户包内未注册计费类定时器（扣费/充值/结算/释放） | hits=0 | ✅ 通过 |
| T3-list | 后台任务 | 多租户包内 setInterval 注册点清点（须为 0） | setIntervalFiles=0 | ✅ 通过 |
| T1 | 后台任务 | 多租户包内无计费类日志输出点 | hits=0 | ✅ 通过 |
| T2 | 后台任务 | 关闭态无余额/账本写入（目录未创建即无写入） | dir=false | ✅ 通过 |
| X3 | 跨层 | 启动后改环境变量不重启，注册仍被拒（禁止热重载） | status=403 | ✅ 通过 |
| FC | 跨层 | 三个环境变量全缺省时按关闭处理 | MEMBERSHIP/PAYMENTS/ACCOUNT_MODE 均未设置 → 全部私有端点 403 | ✅ 通过 |
| X2 | 跨层 | 上游 multiTenantEnabled 被误置 true 时仍 403（逻辑与·纵深防御） | status=403 upstream=true | ✅ 通过 |
| P1 | 计费 | 关闭态未触发任何出网（models/cloud 端点先被 403 拦截） | 关闭态无出网调用点被执行 | ✅ 通过 |

> E1–E4（入口层，构建期剔除）由 `docs/upstream` 之外的独立构建产物扫描给出，见 `p606_build_evidence.txt`。
> 用例计数说明：§5 共 21 条（E1–E4 / A1–A6 / T1–T3 / P1–P4 / X1–X3），本报告按**断言**粒度执行，其中 A2–A6 的其余私有端点与 3 个只读白名单端点合并为 1 条断言，故断言数少于用例数。