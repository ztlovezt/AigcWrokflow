import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  run_id: z.number().int().positive(),
  operator: z.string().max(64).optional(),
  approved_by: z.string().min(1).max(64),
  allow_partial: z.boolean().optional(),
  partial_decision_id: z.number().int().positive().optional(),
  target_width: z.number().int().positive().optional(),
  target_height: z.number().int().positive().optional(),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("assembly/r8", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "R8 正式拼回失败", { reason_code: cause.reasonCode }, status));
  }
});
