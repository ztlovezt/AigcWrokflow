import { Router } from "express";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", async (_req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("handoff/entries", {});
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取入口映射失败", { reason_code: cause.reasonCode }, status));
  }
});
