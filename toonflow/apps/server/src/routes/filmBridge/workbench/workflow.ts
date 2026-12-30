import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), workflow: z.string().min(1).max(16) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/workflow", {
      project_id: req.body.project_id,
      workflow: req.body.workflow,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "切换工作模式失败", { reason_code: cause.reasonCode }, status));
  }
});
