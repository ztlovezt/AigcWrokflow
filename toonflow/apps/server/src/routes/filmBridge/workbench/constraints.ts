import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), stage: z.string().min(1).max(8), items: z.record(z.string(), z.json()) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/constraints", {
      project_id: req.body.project_id,
      stage: req.body.stage,
      items: req.body.items,
      source: req.body.source ?? "manual",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "保存约束失败", { reason_code: cause.reasonCode }, status));
  }
});
