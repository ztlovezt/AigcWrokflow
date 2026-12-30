import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  run_id: z.union([z.string().min(1), z.number().int()]),
  shot_id: z.string().min(1).max(64),
  approved_by: z.string().min(1).max(64),
  reason: z.string().max(500).optional(),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("shotwall/skip", {
      run_id: req.body.run_id,
      shot_id: req.body.shot_id,
      approved_by: req.body.approved_by,
      reason: req.body.reason || "",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "缺镜跳过失败", { reason_code: cause.reasonCode }, status));
  }
});
