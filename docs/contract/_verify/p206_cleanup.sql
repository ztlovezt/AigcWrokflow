-- P2-06 R-3：生产库测试残留清理（**由 Lead 执行**）
--
-- 生成时间：2026-12-05
-- 目标库：platform/db.sqlite3
-- 基线库：output/backups/db.sqlite3.bak_20261205_144631
--         （sha256 = 68f23f62565edc5c9be7b542a4d9de2679695dbddaa92a296fbab7ed6edae1f4）
--
-- ═══════════════════════════════════════════════════════════════════════
-- ⚠️ 执行前必读
-- ═══════════════════════════════════════════════════════════════════════
-- ① **先备份**：
--      Copy-Item platform\db.sqlite3 output\backups\db.sqlite3.bak_pre_p206_clean_<stamp>
-- ② 本脚本**只删测试残留**，不碰任何既有业务行。
-- ③ 每条 DELETE 前都有对应的 SELECT 计数 —— **先看计数，再执行 DELETE**。
-- ④ 判定条件已逐条核对（见每段的「判定依据」），**不依赖时间戳**。
--    （`target_id=''` 这类条件**不可靠**：既有 39 行真实 Decision 也是
--      `target_id=''`，见 §说明 2。）
-- ⑤ 全部语句在**一个事务**里执行，任何异常即整体回滚。

PRAGMA foreign_keys = ON;
BEGIN TRANSACTION;

-- ═══════════════════════════════════════════════════════════════════════
-- 【第 1 段】core_creativelock —— 全部 4 行都是测试残留
-- ═══════════════════════════════════════════════════════════════════════
-- 判定依据：本批次**没有**任何真实创作锁（真实锁的 scope 用真实 project_id，
--           且必带 dependency_manifest_hash 与 target_hash 的真实内容哈希）。
--           本表 4 行的 scope 全部是测试用的占位 project_id：
--             proj-diag / proj-p206 / proj-rej-A / proj-rej-B
--           —— 这些字符串**只可能**由 P2-06 的验收脚本产生。
--
-- 期望删除行数：4    期望清理后行数：0
SELECT 'core_creativelock (to delete)' AS item, COUNT(*) AS n
  FROM core_creativelock
 WHERE project_id IN ('proj-diag','proj-p206','proj-rej-A','proj-rej-B')
    OR scope LIKE '%proj-diag%' OR scope LIKE '%proj-p206%'
    OR scope LIKE '%proj-rej%';

DELETE FROM core_creativelock
 WHERE project_id IN ('proj-diag','proj-p206','proj-rej-A','proj-rej-B')
    OR scope LIKE '%proj-diag%' OR scope LIKE '%proj-p206%'
    OR scope LIKE '%proj-rej%';

-- ═══════════════════════════════════════════════════════════════════════
-- 【第 2 段】core_artifact —— 9 行测试残留（已被 Lead 清过一次；此段幂等）
-- ═══════════════════════════════════════════════════════════════════════
-- 判定依据：`path` 前缀。P2-06 验收脚本只写这三种 path：
--           out/runs/p206/...  out/runs/rej/...  out/runs/diag/...
--           且 `type` 恒为 'film_stage'（平台既有产物没有这个 type）。
-- 期望删除行数：0（已清过；此段为幂等保险）  期望清理后行数：69
SELECT 'core_artifact (to delete)' AS item, COUNT(*) AS n
  FROM core_artifact
 WHERE path LIKE 'out/runs/p206/%'
    OR path LIKE 'out/runs/rej/%'
    OR path LIKE 'out/runs/diag/%';

DELETE FROM core_artifact
 WHERE path LIKE 'out/runs/p206/%'
    OR path LIKE 'out/runs/rej/%'
    OR path LIKE 'out/runs/diag/%';

-- ═══════════════════════════════════════════════════════════════════════
-- 【第 3 段】core_run —— 9 行测试残留（**当前仍在，需清**）
-- ═══════════════════════════════════════════════════════════════════════
-- 判定依据：`params` 里的**测试标记**。P2-06 验收脚本造的 Run 一律带
--           params = {"p206": true} / {"diag": true} / {"rej": "A"|"B"}。
--           这些键名只可能来自本任务。真实 Run 的 params 是采集参数
--           （platform/mode/task_id/keywords 等），不会含这三个键。
--
-- ⚠️ 注意：删 Run 前必须先删掉**引用它的** Artifact（否则 FK 报错）。
--           本次 Artifact 已由第 2 段清空，但保险起见把删除顺序写成
--           「先 Artifact 后 Run」。
--
-- 期望删除行数：9（当前 79 → 70，与基线库的 70 一致）
SELECT 'core_run (to delete)' AS item, COUNT(*) AS n
  FROM core_run
 WHERE params LIKE '%"p206"%'
    OR params LIKE '%"diag"%'
    OR params LIKE '%"rej"%';

DELETE FROM core_run
 WHERE params LIKE '%"p206"%'
    OR params LIKE '%"diag"%'
    OR params LIKE '%"rej"%';

-- ═══════════════════════════════════════════════════════════════════════
-- 【第 4 段】core_decision —— 当前 0 行残留（已被 Lead 清过；此段幂等）
-- ═══════════════════════════════════════════════════════════════════════
-- 判定依据：**必须**用「带作用域」这一条，不能用 target_id=''。
--           迁移给既有 58 行填的 run_id/project_id/stage **全空**，
--           而 P2-06 写的 Decision 带 run_id + project_id + stage。
--           → 「有作用域」就是测试残留的**充要**特征。
--
-- ⚠️ 不要用 `target_id=''`：既有 39 行真实 Decision（id 27..77）也是
--    target_id=''，用那个条件会**误删 39 行真实业务数据**。
--
-- 期望删除行数：0（已清过）  期望清理后行数：58
SELECT 'core_decision (to delete)' AS item, COUNT(*) AS n
  FROM core_decision
 WHERE run_id IS NOT NULL
    OR project_id <> ''
    OR stage <> '';

DELETE FROM core_decision
 WHERE run_id IS NOT NULL
    OR project_id <> ''
    OR stage <> '';

-- ═══════════════════════════════════════════════════════════════════════
-- 【第 5 段】core_ledgerentry —— 22 行测试残留（**当前仍在，需清**）
-- ═══════════════════════════════════════════════════════════════════════
-- 判定依据：`task_id` 的**测试标记前缀** + 配套的 operator/date 组合。
--           P2-06 的 SQLite 锁诊断脚本写入的 task_id 是：
--             w0_read-then-write / w2_pure-write / i0..i19_BEGIN-IMMEDIATE
--           它们的共同特征：date='2026-01-01' 且 platform='dy' 且 mode='x'
--           且 operator='me'。
--
-- ⚠️ 既有真实台账行（id 19,27,30,31,33,35..40）**绝不能删** ——
--    它们的 task_id 是 'T1-2026...' 形式，date 是真实日期，operator='本人'。
--    本段条件已刻意排除它们。
--
-- 期望删除行数：22（当前 40 → 18，与基线库的 18 一致）
SELECT 'core_ledgerentry (to delete)' AS item, COUNT(*) AS n
  FROM core_ledgerentry
 WHERE task_id LIKE 'w%_read-then-write'
    OR task_id LIKE 'w%_pure-write'
    OR task_id LIKE 'i%BEGIN-IMMEDIATE';

DELETE FROM core_ledgerentry
 WHERE task_id LIKE 'w%_read-then-write'
    OR task_id LIKE 'w%_pure-write'
    OR task_id LIKE 'i%BEGIN-IMMEDIATE';

COMMIT;

-- ═══════════════════════════════════════════════════════════════════════
-- 【第 6 段】清理后核对（期望值来自基线库 db.sqlite3.bak_20261205_144631）
-- ═══════════════════════════════════════════════════════════════════════
-- core_decision    期望 58   （基线 58）
-- core_artifact    期望 69   （基线 69）
-- core_run         期望 70   （基线 70）
-- core_nodetask    期望 414  （基线 414）
-- core_asset       期望 32   （基线 32）
-- core_ledgerentry 期望 18   （基线 18）
-- core_executionattempt 期望 137（基线 137）
-- core_outbox      期望 137  （基线 137）
-- core_circuitbreaker   期望 1  （基线 1）
-- core_creativelock 期望 0   （本批次无真实锁）
SELECT 'core_decision' t, COUNT(*) n FROM core_decision
UNION ALL SELECT 'core_artifact', COUNT(*) FROM core_artifact
UNION ALL SELECT 'core_run', COUNT(*) FROM core_run
UNION ALL SELECT 'core_nodetask', COUNT(*) FROM core_nodetask
UNION ALL SELECT 'core_asset', COUNT(*) FROM core_asset
UNION ALL SELECT 'core_ledgerentry', COUNT(*) FROM core_ledgerentry
UNION ALL SELECT 'core_executionattempt', COUNT(*) FROM core_executionattempt
UNION ALL SELECT 'core_outbox', COUNT(*) FROM core_outbox
UNION ALL SELECT 'core_circuitbreaker', COUNT(*) FROM core_circuitbreaker
UNION ALL SELECT 'core_creativelock', COUNT(*) FROM core_creativelock;

-- 新增列初值核对（迁移未回填 → 应全为空；artifact.revision 应统一为 1）
SELECT 'artifact.revision<>1' AS item, COUNT(*) AS n FROM core_artifact WHERE revision <> 1
UNION ALL SELECT 'artifact.revision IS NULL', COUNT(*) FROM core_artifact WHERE revision IS NULL
UNION ALL SELECT 'decision.run_id NOT NULL', COUNT(*) FROM core_decision WHERE run_id IS NOT NULL
UNION ALL SELECT 'decision.project_id nonempty', COUNT(*) FROM core_decision WHERE project_id <> ''
UNION ALL SELECT 'decision.stage nonempty', COUNT(*) FROM core_decision WHERE stage <> ''
UNION ALL SELECT 'decision.target_revision NOT NULL', COUNT(*) FROM core_decision WHERE target_revision IS NOT NULL;
-- 期望：全部为 0
