import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  text: z.string().min(1).max(65536),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("palettes/import", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "自定义色卡导入失败", { reason_code: cause.reasonCode }, status));
  }
});
