import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), asset_key: z.string().min(1).max(128), category: z.string().min(1).max(16), prompt: z.string().min(1).max(4000), provider: z.enum(["comfyui", "workbuddy"]).optional() }), async (req, res) => {
  try {
    // ACT: 走本机 ComfyUI 真实出图（Q4：本地优先，不自动切付费）；单张可达数分钟。
    const payload = await u.filmBridge.postFilmBridge("assets/generate", {
      project_id: req.body.project_id,
      asset_key: req.body.asset_key,
      category: req.body.category,
      prompt: req.body.prompt,
      ...(req.body.provider ? { provider: req.body.provider } : {}),
      width: req.body.width ?? 768,
      height: req.body.height ?? 768,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "出图失败", { reason_code: cause.reasonCode }, status));
  }
});
