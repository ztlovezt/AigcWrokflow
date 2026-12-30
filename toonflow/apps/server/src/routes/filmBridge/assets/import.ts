import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  asset_key: z.string().min(1).max(64),
  category: z.string().min(1).max(16),
  filename: z.string().min(1).max(256),
  content_base64: z.string().min(1),
  display_name: z.string().max(128).optional(),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("assets/import", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "导入资产失败", { reason_code: cause.reasonCode }, status));
  }
});
