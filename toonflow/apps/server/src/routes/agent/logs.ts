/**
 * P5-11 · 中文日志与密钥打码（Y17）：读取工作区 Agent 审计日志，返回**中文可读**
 * 的操作记录（含原因与恢复建议），参数/结果**复用** `agent/audit.ts` 的
 * `redactAuditArgs` / `redactAuditValue` 打码（**不另写第二套**）。
 *
 * 数据口径：`.agent/audit/YYYY-MM-DD.jsonl`（B1 落地后 13 个工具的真实审计）。
 * 只读不写；`workspace` 仅接受工作区**目录名**（禁路径分隔符，防路径穿越）。
 */
import { Router } from "express";
import { z } from "zod";
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import { redactAuditArgs, redactAuditValue } from "@/agent/audit";

const outcomeText: Record<string, string> = {
  started: "已开始", ok: "成功", failed: "失败",
  cancelled: "已取消", timeout: "超时", blocked: "已阻断",
};
const toolText: Record<string, string> = {
  filmKnowledgeSearch: "知识库检索",
  filmKnowledgePick: "知识库勾选",
  filmStageGenerate: "阶段出稿",
  filmStageAdopt: "采用锁稿",
  filmStageSkip: "跳过阶段",
  filmWorkbenchOverview: "读取工作台",
  filmWorkbenchCollab: "读取合作设置",
  filmProjectRegister: "登记项目",
  filmAssetGenerate: "资产生成",
  filmAssetSelect: "资产选用",
  filmAssetConfirm: "资产确认",
  filmAssetLock: "锁定资产清单",
  filmShotWall: "读取镜头墙",
  filmAssembly: "拼接镜头",
  filmExportDavinci: "导出工程",
};

function adviseFor(outcome: string, reason?: string): string {
  if (outcome === "ok") return "";
  if (outcome === "blocked") return "被权限/范围闸门拦截：请确认在当前工作区与授权范围内操作后重试。";
  if (outcome === "timeout") return "执行超时：请检查网络与模型通道后重试；持续超时可改用本地通道。";
  if (outcome === "cancelled") return "已取消：任务可能已在服务端执行，请勿盲目重复提交以免重复扣费。";
  if (reason) return "失败：请按上方原因修正后重试；持续失败请查看平台日志。";
  return "请检查输入后重试。";
}

export default Router().get(
  "/",
  validateFields({
    workspace: z.string().regex(/^[a-zA-Z0-9_-]+$/, "工作区名只能含字母/数字/下划线/短横线").optional(),
    limit: z.coerce.number().int().min(1).max(200).default(50),
  }, "query"),
  async (req, res) => {
    const workspace = (req.query.workspace as string | undefined) ?? "e2e_y1_demo";
    const limit = Number(req.query.limit ?? 50);
    const root = join(process.env.TOONFLOW_DATA_DIR ?? "", "workspaces", workspace, ".agent", "audit");
    try {
      let files: string[] = [];
      try {
        files = (await readdir(root)).filter((f) => f.endsWith(".jsonl")).sort().reverse();
      } catch {
        files = [];
      }
      const entries: unknown[] = [];
      for (const file of files) {
        if (entries.length >= limit) break;
        const text = await readFile(join(root, file), "utf8");
        const lines = text.split("\n").filter(Boolean).reverse();
        for (const line of lines) {
          if (entries.length >= limit) break;
          try {
            const rec = JSON.parse(line) as {
              at?: string; tool?: string; outcome?: string; reason?: string;
              args?: Record<string, unknown>; durationMs?: number; projectId?: string;
            };
            const outcome = rec.outcome ?? "ok";
            entries.push({
              at: rec.at ?? "",
              tool: rec.tool ?? "",
              tool_label: toolText[rec.tool ?? ""] ?? rec.tool ?? "",
              outcome,
              outcome_label: outcomeText[outcome] ?? outcome,
              summary: `${toolText[rec.tool ?? ""] ?? rec.tool ?? "操作"} · ${outcomeText[outcome] ?? outcome}`,
              reason: rec.reason ? redactAuditValue(rec.reason) : "",
              advice: adviseFor(outcome, rec.reason),
              args: rec.args ? redactAuditArgs(rec.args) : undefined,
              durationMs: rec.durationMs ?? 0,
              projectId: rec.projectId ?? "",
            });
          } catch { /* 跳过坏行（不阻断整份日志） */ }
        }
      }
      res.json(success({ workspace, count: entries.length, entries }));
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      res.status(502).json(error(`读取日志失败：${message}`, { reason_code: "logs_read_failed" }, 502));
    }
  },
);
