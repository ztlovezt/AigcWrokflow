import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", validateFields({ run_id: z.string().min(1) }, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("shotwall", { run_id: String(req.query.run_id) });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取镜头墙失败", { reason_code: cause.reasonCode }, status));
  }
});
