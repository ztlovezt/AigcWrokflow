import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", validateFields({ project_id: z.string().min(1).max(64), stage: z.string().min(1).max(8) }, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("workbench/versions", {
      project_id: req.query.project_id as string,
      stage: req.query.stage as string,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取历史版本失败", { reason_code: cause.reasonCode }, status));
  }
});
