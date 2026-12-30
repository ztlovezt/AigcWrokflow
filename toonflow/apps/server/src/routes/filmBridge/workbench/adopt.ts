import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), stage: z.string().min(1).max(8), artifact_id: z.coerce.number().int().positive() }), async (req, res) => {
  try {
    // ACT: 采用/锁稿由平台侧 P2-06 唯一当前锁承担；这里只代理并保留状态码。
    const payload = await u.filmBridge.postFilmBridge("workbench/adopt", {
      project_id: req.body.project_id,
      stage: req.body.stage,
      artifact_id: req.body.artifact_id,
      operator: req.body.operator ?? "",
      approved_by: req.body.approved_by ?? "",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "采用失败", { reason_code: cause.reasonCode }, status));
  }
});
