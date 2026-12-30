import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

const itemSchema = z.strictObject({
  asset_key: z.string().min(1).max(64),
  category: z.string().min(1).max(16),
  prompt: z.string().min(1).max(4000),
  width: z.number().int().optional(),
  height: z.number().int().optional(),
  display_name: z.string().max(128).optional(),
});

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  items: z.array(itemSchema).min(1).max(20),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("assets/batch-generate", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "批量出图失败", { reason_code: cause.reasonCode }, status));
  }
});
