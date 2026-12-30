import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), approved_by: z.string().min(1).max(64) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("assets/lock", {
      project_id: req.body.project_id,
      approved_by: req.body.approved_by,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "锁定资产清单失败", { reason_code: cause.reasonCode }, status));
  }
});
