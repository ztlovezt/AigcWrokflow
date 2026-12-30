import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  stage: z.string().min(1).max(8),
  reason: z.string().min(1).max(500),
  approved_by: z.string().min(1).max(64),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/skip", {
      project_id: req.body.project_id,
      stage: req.body.stage,
      reason: req.body.reason,
      approved_by: req.body.approved_by,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    // ACT: 平台侧是 fail-closed（不可跳阶段 → stage_not_skippable；缺 reason/approved_by 各自独立码）。
    // 这里保留它的状态码与原因码，不把失败伪装成成功——跳过是一次人工闸门决策，必须可追责。
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "跳过失败", { reason_code: cause.reasonCode }, status));
  }
});
