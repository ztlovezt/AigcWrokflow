import { appendToolAudit, type ToolAuditOutcome } from "@/agent/audit";

/**
 * T-07：A2A 任务级审计——远端任务与本地工具**同一审计口径**
 * （脱敏参数、outcome、耗时，落 `.agent/audit/YYYY-MM-DD.jsonl`）。
 * 任务正文只保留前 200 字符（可能含机密，由审计层按键名/值形态脱敏）。
 */
export function auditA2aTask(cwd: string, team: string, outcome: ToolAuditOutcome, taskId: string, userId: string, durationMs: number, note?: string, taskText?: string) {
  return appendToolAudit(cwd, {
    tool: `a2a:${team}`,
    outcome,
    sideEffects: "write",
    idempotent: false,
    approval: "none",
    durationMs,
    ...(note ? { reason: note } : {}),
    args: {
      taskId,
      userId,
      ...(taskText !== undefined ? { task: taskText.slice(0, 200) } : {}),
    },
  }, false);
}
