import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { ensureFreeSessionRoot, isFreeSessionRequest, cancelFreeSessionTurn } from "@/agent/dsh/sessions";

/** 取消正在运行的回合（按 `sessionFile` 或 `runIds`），返回前已等待中止落地。 */
export default Router().post("/", validateFields({
  directory: z.string().trim().min(1).max(4096).optional(),
  sessionKind: z.enum(["standard", "repair"]).default("standard"),
  sessionFile: z.string().regex(/^[\w-]+\.jsonl$/).optional(),
  runIds: z.array(z.uuid()).max(100).optional(),
}), async (req, res) => {
  if (!isFreeSessionRequest(req)) throw Object.assign(new Error("免项目会话仅限本机工作台使用"), { status: 403 });
  const body = req.body as { directory?: string; sessionKind: "standard" | "repair"; sessionFile?: string; runIds?: string[] };
  const cwd = body.directory ? await u.workspace.resolveWorkspace(req, body.directory) : await ensureFreeSessionRoot(body.sessionKind);
  if (body.directory) await u.agent.stopAgentRuns(cwd, body.runIds ?? []);
  res.set("Cache-Control", "no-store").json(success(await cancelFreeSessionTurn(cwd, {
    ...(body.sessionFile ? { sessionFile: body.sessionFile } : {}),
    ...(body.runIds ? { runIds: body.runIds } : {}),
  })));
});
