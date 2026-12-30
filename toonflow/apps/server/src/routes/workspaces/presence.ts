import { Router } from "express";
import { z } from "zod";
import u from "@/utils";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";

/**
 * T-07：跨窗口冲突提示（只读提示，不做自动合并）。
 * POST `/api/workspaces/presence`：心跳登记；返回同目录其他活跃窗口。
 * DELETE `/api/workspaces/presence?windowId=`：窗口关闭注销。
 *
 * `directory` 是**不透明冲突键**：本地项目用真实目录；无本地目录的页面
 * （如九阶段工作台）用 `<页面>:<项目id>` 形式。presence 只做提示，
 * 不碰文件系统，所以不需要 resolveWorkspace。
 */
const router = Router();

const heartbeatSchema = {
  windowId: z.string().min(1).max(64),
  directory: z.string().min(1).max(4096),
  panel: z.string().min(1).max(64),
};

router.post("/", validateFields(heartbeatSchema), async (req, res) => {
  if (!u.workspace.isLocalWorkspaceRequest(req)) return res.status(403).json(error("仅本机窗口可登记在线状态", null, 403));
  const { windowId, directory, panel } = req.body as { windowId: string; directory: string; panel: string };
  const others = u.workspacePresence.presenceHeartbeat(windowId, directory, panel);
  res.set("Cache-Control", "no-store").json(success({
    conflict: others.length > 0,
    others: others.map(item => ({ windowId: item.windowId, panel: item.panel })),
  }));
});

router.delete("/", validateFields({ windowId: z.string().min(1).max(64) }, "query"), (req, res) => {
  if (!u.workspace.isLocalWorkspaceRequest(req)) return res.status(403).json(error("仅本机窗口可注销在线状态", null, 403));
  u.workspacePresence.presenceLeave(req.query.windowId as string);
  res.json(success({ left: true }));
});

export default router;
