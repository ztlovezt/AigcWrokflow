import type { ToolDefinition } from "@earendil-works/pi-coding-agent";
import type { QuestionRequest } from "@toonflow/tools-scaffold/runtime";
import { translateMessage } from "@/lib/i18n";
import {
  registerToolManifest,
  type ManifestedTool,
  type ToolManifest,
  withToolManifest,
  type ToolEnforcementContext,
} from "./manifest";

/**
 * P5-06/T-07：**MCP 远端工具的 manifest 派生与统一强制层接入**。
 *
 * 口径（与 Y15「不因 MCP/A2A 扩大权限」一致）：
 * * MCP 工具是**外部进程**提供的，权限边界**不能信任服务方自报**——
 *   注解（annotations）只是提示；**缺省一律按写操作从严处理**。
 * * `readOnlyHint: true` ⇒ `sideEffects: "read"` + 免审批 + 幂等；
 * * `destructiveHint: true` ⇒ `sideEffects: "destructive"` + **必须人工审批**；
 * * 无注解（最常见）⇒ `sideEffects: "write"` + **必须人工审批** + 不幂等；
 * * `idempotentHint` 仅在提供了注解时采纳，缺省 `false`（重放可见）。
 * * 超时与 `createMcpAgentTools` 内层调用一致（30 分钟硬上限）。
 */

/** MCP 工具注解（MCP 规范 ToolAnnotations，服务方可选提供）。 */
export type McpToolAnnotations = {
  readOnlyHint?: boolean;
  destructiveHint?: boolean;
  idempotentHint?: boolean;
  openWorldHint?: boolean;
};

/** 挂在 ToolDefinition 上的扩展信息（由 servers.ts 在构建时附上）。 */
export type McpToolCarrier = ToolDefinition & {
  mcpServerName?: string;
  mcpAnnotations?: McpToolAnnotations;
};

const MCP_TIMEOUT_MS = 30 * 60_000;

/** 由注解派生 manifest（缺省从严）。 */
export function manifestForMcpTool(name: string, annotations?: McpToolAnnotations): ToolManifest {
  if (annotations?.readOnlyHint === true) {
    return {
      scope: "workspace",
      sideEffects: "read",
      timeoutMs: MCP_TIMEOUT_MS,
      idempotent: annotations.idempotentHint !== false,
      approval: "none",
    };
  }
  return {
    scope: "workspace",
    sideEffects: annotations?.destructiveHint === true ? "destructive" : "write",
    timeoutMs: MCP_TIMEOUT_MS,
    idempotent: annotations?.idempotentHint === true,
    // 未知副作用的外部调用一律要作者确认 —— 没有确认通道的环境（A2A）自动 fail-closed。
    approval: "author",
  };
}

/** 连接失败占位工具的 manifest（无副作用、免审批）。 */
export function manifestForMcpConnectionError(name: string): ToolManifest {
  return { scope: "workspace", sideEffects: "none", timeoutMs: 10_000, idempotent: true, approval: "none" };
}

/** MCP 工具的统一审批表单（批准人 + 确认开关；展示服务器与工具名）。 */
function mcpApprovalRequest(serverName: string, toolLabel: string) {
  return (args: Record<string, unknown>): QuestionRequest => ({
    title: translateMessage("确认调用外部 MCP 工具"),
    question: [
      translateMessage("服务器"),
      serverName,
      translateMessage("工具"),
      toolLabel,
      translateMessage("该调用由外部进程执行，参数已脱敏记录；确认后将真实发起。"),
      `\n${translateMessage("参数")}：${JSON.stringify(args).slice(0, 500)}`,
    ].join(" "),
    fields: [
      { field: "approvedBy", title: translateMessage("批准人"), type: "input" as const, required: true, placeholder: translateMessage("本人") },
      { field: "approved", title: translateMessage("确认"), type: "switch" as const, required: true },
    ],
  });
}

/**
 * 给 MCP 工具登记 manifest 并套上统一强制层。
 * 与 filmBridge / knowledge 工具**完全同一口径**：超时 / 审批 / 审计 / 脱敏。
 */
export function withMcpManifest(tool: McpToolCarrier, context: ToolEnforcementContext): ToolDefinition {
  const isConnectionError = tool.name.endsWith("connectionError") || tool.name.includes("connectionError");
  const manifest = isConnectionError
    ? manifestForMcpConnectionError(tool.name)
    : manifestForMcpTool(tool.name, tool.mcpAnnotations);
  registerToolManifest(tool.name, manifest);
  const manifested: ManifestedTool = {
    ...tool,
    ...(manifest.approval === "author"
      ? { approvalRequest: mcpApprovalRequest(tool.mcpServerName ?? "MCP", tool.label ?? tool.name) }
      : {}),
  };
  return withToolManifest(manifested, context);
}
