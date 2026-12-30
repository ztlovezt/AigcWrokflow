import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// S09 第 3 轮：按所选视频模型的规则编译正式提示词（洋子口径的独立动作）。
// ⚠️ 真实出网、消耗真实额度 —— 与出稿同一条通道。
export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  model_id: z.enum(["seedance-2.5", "seedance-2.0", "minimax-h3"]),
  aspect_ratio: z.string().max(16).optional(),
  resolution: z.string().max(16).optional(),
}, "body"), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/compile-s09-prompts", {
      project_id: req.body.project_id,
      model_id: req.body.model_id,
      ...(req.body.aspect_ratio ? { aspect_ratio: req.body.aspect_ratio } : {}),
      ...(req.body.resolution ? { resolution: req.body.resolution } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "编译正式提示词失败", { reason_code: cause.reasonCode }, status));
  }
});
