import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  run_id: z.union([z.string().min(1), z.number().int()]),
  unit_id: z.string().min(1).max(64),
  operator: z.string().min(1).max(64),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("shotwall/retake", {
      run_id: req.body.run_id,
      unit_id: req.body.unit_id,
      operator: req.body.operator,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "重拍失败", { reason_code: cause.reasonCode }, status));
  }
});
