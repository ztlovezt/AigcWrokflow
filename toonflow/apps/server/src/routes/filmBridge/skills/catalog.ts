import { Router } from "express";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

/** P5-01：GET `/api/filmBridge/skills/catalog` —— 转发平台 71 项技能目录。 */
export default Router().get("/", async (_req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("skills/catalog", {});
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取技能目录失败", { reason_code: cause.reasonCode }, status));
  }
});
