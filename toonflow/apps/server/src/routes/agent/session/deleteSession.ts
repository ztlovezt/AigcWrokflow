import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { deleteFreeSession, ensureFreeSessionRoot, isFreeSessionRequest } from "@/agent/dsh/sessions";
import { lockWorkspaceFiles, resolveWorkspacePath } from "@/utils/workspace/files";
import { unlink } from "@toonflow/file";

/** 删除会话 JSONL（默认只操作免项目会话根；显式给 `directory` 时按工作区授权校验）。 */
export default Router().delete("/", validateFields({
  sessionFile: z.string().regex(/^[\w-]+\.jsonl$/),
  directory: z.string().trim().min(1).max(4096).optional(),
  sessionKind: z.enum(["standard", "repair"]).default("standard"),
}, "query"), async (req, res) => {
  if (!isFreeSessionRequest(req)) throw Object.assign(new Error("免项目会话仅限本机工作台使用"), { status: 403 });
  const { sessionFile, directory, sessionKind } = req.query as unknown as { sessionFile: string; directory?: string; sessionKind?: string };
  if (!directory) {
    const cwd = await ensureFreeSessionRoot(sessionKind === "repair" ? "repair" : "standard");
    res.set("Cache-Control", "no-store").json(success(await deleteFreeSession(cwd, sessionFile)));
    return;
  }
  const cwd = await u.workspace.resolveWorkspace(req, directory);
  const { path } = await resolveWorkspacePath(cwd, `.agent/sessions/${sessionFile}`);
  const release = lockWorkspaceFiles([path]);
  try {
    await unlink(path);
  } finally {
    release();
  }
  res.set("Cache-Control", "no-store").json(success({ deleted: true, sessionFile }));
});
