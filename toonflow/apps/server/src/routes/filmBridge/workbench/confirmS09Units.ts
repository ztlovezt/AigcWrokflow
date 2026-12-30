import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// S09 第 2 轮：人工确认（或取消确认）生成单元。
// 洋子口径：单元是**候选**，确认之后才允许编译正式提示词。
export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  unit_ids: z.array(z.string().max(64)).max(200).optional(),
  confirmed: z.boolean().optional(),
}, "body"), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/confirm-s09-units", {
      project_id: req.body.project_id,
      confirmed: req.body.confirmed ?? true,
      ...(req.body.unit_ids ? { unit_ids: req.body.unit_ids } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "确认生成单元失败", { reason_code: cause.reasonCode }, status));
  }
});
