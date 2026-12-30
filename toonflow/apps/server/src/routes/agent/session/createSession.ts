import { Router } from "express";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { sessionCreateInputSchema } from "@/agent/dsh/turnInput";
import { createFreeSession, isFreeSessionRequest, writeSessionMeta } from "@/agent/dsh/sessions";

/**
 * 新建会话（免项目会话入口）。
 *
 * - 不带 `directory`（或 `sessionKind: "repair"`）⇒ 落在独立免项目会话目录，
 *   不写任何用户项目目录；`sessionKind: "repair"` 与普通会话物理隔离。
 * - 显式带 `directory` 且 `sessionKind` 非 `repair` ⇒ 在该工作区 `.agent/sessions` 下建会话
 *   （仍走平台 `resolveWorkspace` 的路径授权）。
 */
export default Router().post("/", validateFields(sessionCreateInputSchema.shape), async (req, res) => {
  if (!isFreeSessionRequest(req)) throw Object.assign(new Error("免项目会话仅限本机工作台使用"), { status: 403 });
  const input = sessionCreateInputSchema.parse(req.body);
  if (input.directory && input.sessionKind !== "repair") {
    const cwd = await u.workspace.resolveWorkspace(req, input.directory);
    const session = await u.agent.createAgentConversation(cwd) as { file: string };
    await writeSessionMeta(cwd, session.file, {
      sessionKind: input.sessionKind,
      zeroSkill: input.zeroSkill,
      mode: input.mode,
      ...(input.permissionPreset ? { permissionPreset: input.permissionPreset } : {}),
      ...(input.enabledSkillIds ? { enabledSkillIds: input.enabledSkillIds } : {}),
    });
    res.json(success({ ...session, sessionKind: input.sessionKind, zeroSkill: input.zeroSkill, mode: input.mode }));
    return;
  }
  res.json(success(await createFreeSession({
    sessionKind: input.sessionKind,
    zeroSkill: input.zeroSkill,
    mode: input.mode,
    ...(input.permissionPreset ? { permissionPreset: input.permissionPreset } : {}),
    ...(input.enabledSkillIds ? { enabledSkillIds: input.enabledSkillIds } : {}),
    ...(input.title ? { title: input.title } : {}),
  })));
});
