import { Router } from "express";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

/** P5-01：POST `/api/filmBridge/skills/injectPreview` —— 预演某阶段技能注入文本与 hash。 */
export default Router().post("/", async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("skills/inject-preview", req.body);
    res.json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "预演技能注入失败", { reason_code: cause.reasonCode }, status));
  }
});
