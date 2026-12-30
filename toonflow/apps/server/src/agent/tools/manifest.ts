import { z } from "zod";
import type { ToolDefinition } from "@earendil-works/pi-coding-agent";
import type { QuestionContext, QuestionRequest } from "@toonflow/tools-scaffold/runtime";
import { appendToolAudit, type ToolAuditOutcome } from "@/agent/audit";

/**
 * Agent 工具的**权限清单（manifest）**与**统一强制层**（P5-06）。
 *
 * 为什么要有一层：出稿会**真实消耗额度**、采用会**锁稿** —— 这类工具
 * 不能只靠「工具作者自觉」。manifest 把每个工具的边界**声明**出来，
 * 由这一层**统一强制**（而不是每个工具各写一遍各漏一遍）。
 *
 * manifest 五项（对应 P5-06 验收口径）：
 * * `scope` —— 作用域：`project` 表示只能碰**当前工作区解析出的那个项目**；
 * * `sideEffects` —— 副作用等级（none/read/write/create/destructive）；
 * * `timeoutMs` —— 硬性超时上限（超时即中止并记审计）；
 * * `idempotent` —— 重复调用是否安全（决定重放是否被允许）；
 * * `approval` —— 是否需要**人工审批**（`author` ⇒ 必须在统一层走 question 桥）。
 */

/** 作用域：能碰哪些对象。 */
export type ToolScope = "none" | "project" | "workspace";
/** 副作用等级。 */
export type ToolSideEffect = "none" | "read" | "write" | "create" | "destructive";
/** 人工审批要求。 */
export type ToolApproval = "none" | "author";

export type ToolManifest = {
  scope: ToolScope;
  sideEffects: ToolSideEffect;
  timeoutMs: number;
  idempotent: boolean;
  approval: ToolApproval;
};

export type ToolApprovalRequest = (args: Record<string, unknown>) => QuestionRequest;

/** 工具可以额外声明「怎么向作者要审批」。 */
export type ManifestedTool = ToolDefinition & {
  /** `approval: "author"` 时**必须**提供：怎么构造审批问题。 */
  approvalRequest?: ToolApprovalRequest;
  /** 解析本项目 id（`scope: "project"` 时用于校验参数里的 projectId）。 */
  resolveProjectId?: (explicit?: string) => Promise<string>;
  /** 从参数里取项目 id（用于审计与作用域校验）。 */
  projectIdArg?: string;
};

const manifestByTool = new Map<string, ToolManifest>();

/** 登记一个工具的 manifest。 */
export function registerToolManifest(name: string, manifest: ToolManifest): void {
  manifestByTool.set(name, manifest);
}

/** 取工具的 manifest（**未登记 ⇒ undefined**，由调用方决定是否放行）。 */
export function toolManifest(name: string): ToolManifest | undefined {
  return manifestByTool.get(name);
}

/** manifest 缺失时是否放行：默认**不放行**（fail-closed）。 */
export function requireManifest(name: string): ToolManifest {
  const manifest = manifestByTool.get(name);
  if (!manifest) throw new Error(`工具「${name}」没有登记权限清单，已拒绝执行`);
  return manifest;
}

export type ToolEnforcementContext = {
  /** 工作区目录（审计落盘与项目解析）。 */
  cwd: string;
  /** 人工审批用的 question 桥。 */
  question?: QuestionContext;
};

/**
 * 给工具套上 manifest 强制层。
 *
 * 强制内容：
 * 1. **超时** —— `manifest.timeoutMs` 硬上限，超时 ⇒ 中止 + 审计记 `timeout`；
 * 2. **人工审批** —— `approval: "author"` ⇒ 由**这一层**统一发起 question；
 *    工具**没提供** `approvalRequest` ⇒ **拒绝执行**（fail-closed）；
 * 3. **作用域** —— `scope: "project"` ⇒ 参数里的 projectId 必须等于当前工作区
 *    解析出的项目 id（**防跨项目**）；不匹配 ⇒ 拒绝 + 审计记 `blocked`；
 * 4. **审计** —— 每次调用写一条（脱敏参数、结果、耗时）；
 *    **写操作**审计写失败 ⇒ 阻断（fail-closed）；读操作 ⇒ 只告警；
 * 5. **幂等** —— 记进审计，供重放复核。
 */
export function withToolManifest(tool: ManifestedTool, context: ToolEnforcementContext): ToolDefinition {
  const manifest = requireManifest(tool.name);
  const original = tool.execute;
  return {
    ...tool,
    async execute(toolCallId, params, signal, onUpdate, ctx) {
      const started = Date.now();
      const args = (params ?? {}) as Record<string, unknown>;
      let outcome: ToolAuditOutcome = "ok";
      let reason: string | undefined;
      const audit = (final: ToolAuditOutcome, note?: string) => appendToolAudit(context.cwd, {
        tool: tool.name,
        outcome: final,
        sideEffects: manifest.sideEffects,
        idempotent: manifest.idempotent,
        approval: manifest.approval,
        durationMs: Date.now() - started,
        ...(typeof args[tool.projectIdArg ?? "projectId"] === "string" ? { projectId: args[tool.projectIdArg ?? "projectId"] as string } : {}),
        ...(typeof args.stage === "string" ? { stage: args.stage } : {}),
        ...(note ? { reason: note } : {}),
        args,
      }, false);

      try {
        signal?.throwIfAborted();

        // 作用域：只允许碰当前工作区解析出的项目。
        if (manifest.scope === "project" && tool.resolveProjectId) {
          const expected = await tool.resolveProjectId();
          const requested = typeof args[tool.projectIdArg ?? "projectId"] === "string"
            ? String(args[tool.projectIdArg ?? "projectId"])
            : "";
          if (requested && requested !== expected) {
            outcome = "blocked";
            reason = `拒绝跨项目操作：参数项目 ${requested} 与当前工作区项目 ${expected} 不一致`;
            await audit(outcome, reason);
            throw new Error(reason);
          }
        }

        // 人工审批：统一在**这一层**发起，工具自己不再各写一遍。
        if (manifest.approval === "author") {
          if (!context.question) {
            outcome = "blocked";
            reason = "该操作需要作者确认，但当前没有可用的确认通道";
            await audit(outcome, reason);
            throw new Error(reason);
          }
          if (!tool.approvalRequest) {
            outcome = "blocked";
            reason = "该操作声明需要人工审批，但没有提供审批请求构造器";
            await audit(outcome, reason);
            throw new Error(reason);
          }
          const answer = await context.question.ask(toolCallId, tool.approvalRequest(args), signal);
          signal?.throwIfAborted();
          if (answer.skipped || answer.values?.approved !== true) {
            outcome = "blocked";
            reason = "作者未确认，操作未执行";
            await audit(outcome, reason);
            return { content: [{ type: "text" as const, text: JSON.stringify({ approved: false, reason: "userDeclined" }) }], details: { approved: false } };
          }
          args.approvedBy = String(answer.values?.approvedBy ?? "").trim();
        }

        // 超时：硬性上限。
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(new Error(`工具「${tool.name}」超时`)), manifest.timeoutMs);
        const onAbort = () => controller.abort(signal?.reason);
        signal?.addEventListener("abort", onAbort, { once: true });
        // ⚠️ **有副作用的工具先落一条「started」再执行**（**阻断式**）。
        // 理由：审计若只在**执行后**写，一旦写失败就会出现「操作已生效但工具报失败」——
        // 作者据此重试就会造成**重复副作用**（重复出稿 = 重复烧额度）。
        // 前置记录失败 ⇒ 干脆**不执行**；只有 started 没有结果行 ⇒ 结果未知，可人工复核。
        if (manifest.sideEffects !== "none" && manifest.sideEffects !== "read") {
          await appendToolAudit(context.cwd, {
            tool: tool.name,
            outcome: "started",
            sideEffects: manifest.sideEffects,
            idempotent: manifest.idempotent,
            approval: manifest.approval,
            durationMs: Date.now() - started,
            ...(typeof args[tool.projectIdArg ?? "projectId"] === "string" ? { projectId: args[tool.projectIdArg ?? "projectId"] as string } : {}),
            ...(typeof args.stage === "string" ? { stage: args.stage } : {}),
            args,
          }, true);
        }
        try {
          const result = await original(toolCallId, args, controller.signal, onUpdate, ctx);
          await audit("ok");
          return result;
        } catch (error) {
          const aborted = controller.signal.aborted;
          const timedOut = aborted && !signal?.aborted;
          outcome = timedOut ? "timeout" : signal?.aborted ? "cancelled" : "failed";
          reason = error instanceof Error ? error.message : String(error);
          await audit(outcome, reason);
          throw error;
        } finally {
          clearTimeout(timer);
          signal?.removeEventListener("abort", onAbort);
        }
      } catch (error) {
        if (outcome === "ok") {
          outcome = "failed";
          reason = error instanceof Error ? error.message : String(error);
          await audit(outcome, reason);
        }
        throw error;
      }
    },
  };
}

/** 供工具声明审批问题时复用的 zod 取值器（避免各处重复写枚举）。 */
export const approvedByField = z.string().max(64);
