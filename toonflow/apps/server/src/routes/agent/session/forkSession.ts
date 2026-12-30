import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { sessionForkInputSchema } from "@/agent/dsh/turnInput";
import { ensureFreeSessionRoot, forkFreeSession, isFreeSessionRequest } from "@/agent/dsh/sessions";

/** 从任意一轮（`fromMessageId` 或 `entryId`）分叉出新会话。 */
export default Router().post("/", validateFields({
  ...sessionForkInputSchema.shape,
  sessionFile: z.string().regex(/^[\w-]+\.jsonl$/),
  directory: z.string().trim().min(1).max(4096).optional(),
  sessionKind: z.enum(["standard", "repair"]).default("standard"),
}), async (req, res) => {
  if (!isFreeSessionRequest(req)) throw Object.assign(new Error("免项目会话仅限本机工作台使用"), { status: 403 });
  const body = req.body as { sessionFile: string; directory?: string; sessionKind: "standard" | "repair"; fromMessageId?: string; entryId?: string; title?: string };
  const cwd = body.directory ? await u.workspace.resolveWorkspace(req, body.directory) : await ensureFreeSessionRoot(body.sessionKind);
  res.set("Cache-Control", "no-store").json(success(await forkFreeSession(cwd, body.sessionFile, {
    ...(body.fromMessageId ? { fromMessageId: body.fromMessageId } : {}),
    ...(body.entryId ? { entryId: body.entryId } : {}),
    ...(body.title ? { title: body.title } : {}),
  })));
});
