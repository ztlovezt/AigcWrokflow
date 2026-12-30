import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  run_id: z.number().int().positive(),
  operator: z.string().max(64).optional(),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("assembly/assemble", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "拼接失败（缺镜时请先补拍或人工跳过）", { reason_code: cause.reasonCode }, status));
  }
});
