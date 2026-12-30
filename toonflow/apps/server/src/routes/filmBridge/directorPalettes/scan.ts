import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

/** `POST /api/filmBridge/directorPalettes/scan` —— 挂载本地资料包目录并返回索引。 */
export default Router().post("/", validateFields({
  root: z.string().min(1).max(1024),
}, "body"), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("director-palettes/scan", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取导演风格资料包失败", { reason_code: cause.reasonCode }, status));
  }
});
