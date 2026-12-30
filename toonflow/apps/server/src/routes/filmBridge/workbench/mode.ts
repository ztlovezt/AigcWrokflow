import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), mode: z.string().min(1).max(16) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/mode", {
      project_id: req.body.project_id,
      mode: req.body.mode,
      current_mode: req.body.current_mode ?? "",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "切档失败", { reason_code: cause.reasonCode }, status));
  }
});
