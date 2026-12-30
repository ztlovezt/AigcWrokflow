import { Router } from "express";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

/** `GET /api/filmBridge/directorPalettes/card` —— 单张导演色卡详情（含风格锚文本）。 */
export default Router().get("/", async (req, res) => {
  const root = String(req.query.root ?? "");
  const path = String(req.query.path ?? "");
  if (!root || !path) {
    return res.status(400).json(error("资料包目录与色卡路径都不能为空", { reason_code: "card_params_invalid" }, 400));
  }
  try {
    const payload = await u.filmBridge.fetchFilmBridge("director-palettes/card", { root, path });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取导演色卡失败", { reason_code: cause.reasonCode }, status));
  }
});
