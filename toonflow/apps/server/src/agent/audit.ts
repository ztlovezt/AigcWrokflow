import { appendFile, mkdir } from "@toonflow/file";
import { dirname } from "node:path";
import { resolveWorkspacePath } from "@/utils/workspace/files";

/**
 * Agent 工具调用的**审计**（P5-06）。
 *
 * 目的：让「Agent 做了什么」可查、可追责、可复核 —— 尤其��**出稿（消耗额度）**
 * 与**采用（锁稿）**这两类有副作用的动作。
 *
 * 落盘：工作区内 `.agent/audit/YYYY-MM-DD.jsonl`（**每行一条 JSON**）——
 * 与 `.agent/sessions/` 同一套工作区约定，不写到工作区外。
 *
 * 脱敏（P5-11 打码口径的**子集**，此处先落最小可用集）：
 * * **按键名**打码：key/token/secret/password/authorization/cookie/credential/api-key；
 * * **按值形态**打码：`sk-…`、`ghp_…`、`Bearer …`、长十六进制串等疑似密钥。
 *
 * 失败语义：
 * * **读操作**审计写失败 ⇒ 只告警，**不阻断**调用（审计不可用不该让整个 Agent 瘫掉）；
 * * **写操作**审计写失败 ⇒ **阻断**调用（fail-closed：没有审计就不许产生副作用）。
 */

/** 需要打码的参数名（大小写不敏感）。 */
const secretKeyPattern = /(api[-_]?key|apikey|key|token|secret|password|passwd|authorization|cookie|credential|private[-_]?key)/i;

/** 疑似密钥的值形态（命中即整体打码）。 */
const secretValuePatterns = [
  /\bsk-[A-Za-z0-9_-]{12,}/g,
  /\bgh[pousr]_[A-Za-z0-9]{16,}/g,
  /\bBearer\s+[A-Za-z0-9._~+/-]{12,}=*/gi,
  /\bAKIA[0-9A-Z]{16}\b/g,
];

/** 打码后的占位符。 */
const masked = "[redacted]";

export type ToolAuditOutcome = "started" | "ok" | "failed" | "cancelled" | "timeout" | "blocked";

export type ToolAuditEntry = {
  /** 工具名。 */
  tool: string;
  /** 结果。 */
  outcome: ToolAuditOutcome;
  /** 副作用等级（来自 manifest）。 */
  sideEffects: string;
  /** 是否幂等（来自 manifest）。 */
  idempotent: boolean;
  /** 人工审批要求（来自 manifest）。 */
  approval: string;
  /** 耗时（毫秒）。 */
  durationMs: number;
  /** 关联项目（若有）。 */
  projectId?: string;
  /** 关联阶段（若有）。 */
  stage?: string;
  /** 失败原因（脱敏后）。 */
  reason?: string;
  /** 调用参数（脱敏后）。 */
  args?: Record<string, unknown>;
};

/** 单个值脱敏。 */
export function redactAuditValue(value: unknown): unknown {
  if (typeof value !== "string") return value;
  let text = value;
  for (const pattern of secretValuePatterns) text = text.replace(pattern, masked);
  return text;
}

/** 整份参数脱敏（**按键名**优先，命中即整体打码）。 */
export function redactAuditArgs(args: unknown): Record<string, unknown> | undefined {
  if (!args || typeof args !== "object" || Array.isArray(args)) return undefined;
  const output: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(args as Record<string, unknown>)) {
    if (secretKeyPattern.test(key)) {
      output[key] = masked;
      continue;
    }
    output[key] = typeof value === "string"
      ? redactAuditValue(value)
      : value && typeof value === "object" && !Array.isArray(value)
        ? redactAuditArgs(value)
        : value;
  }
  return output;
}

/** 审计文件路径（按天分文件）。 */
export function auditFileName(now = new Date()): string {
  const stamp = now.toISOString().slice(0, 10);
  return `.agent/audit/${stamp}.jsonl`;
}

/**
 * 追加一条审计记录。
 *
 * @param cwd 工作区目录
 * @param entry 记录内容
 * @param blocking `true` ⇒ 写失败**抛错**（写操作的 fail-closed 语义）
 */
export async function appendToolAudit(cwd: string, entry: ToolAuditEntry, blocking = false): Promise<void> {
  const record = {
    at: new Date().toISOString(),
    tool: entry.tool,
    outcome: entry.outcome,
    sideEffects: entry.sideEffects,
    idempotent: entry.idempotent,
    approval: entry.approval,
    durationMs: entry.durationMs,
    ...(entry.projectId ? { projectId: entry.projectId } : {}),
    ...(entry.stage ? { stage: entry.stage } : {}),
    ...(entry.reason ? { reason: redactAuditValue(entry.reason) } : {}),
    ...(entry.args ? { args: redactAuditArgs(entry.args) } : {}),
  };
  try {
    const { path } = await resolveWorkspacePath(cwd, auditFileName(), true);
    // 审计目录可能还不存在（首次调用）—— `appendFile` **不会**建目录。
    await mkdir(dirname(path), { recursive: true });
    await appendFile(path, `${JSON.stringify(record)}\n`, "utf8");
  } catch (error) {
    if (blocking) throw error;
    console.warn(`[audit] 工具调用审计写入失败：${error instanceof Error ? error.message : String(error)}`);
  }
}
