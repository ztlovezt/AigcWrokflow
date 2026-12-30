import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", validateFields({
  project_id: z.string().min(1).max(64),
  query: z.string().max(200).optional(),
  stage: z.string().regex(/^S\d{2}$/i).optional(),
  mode: z.enum(["A", "B", "C"]).optional(),
  limit: z.coerce.number().int().positive().max(10).optional(),
}, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("workbench/knowledge-search", {
      project_id: req.query.project_id as string,
      ...(req.query.query ? { query: req.query.query as string } : {}),
      ...(req.query.stage ? { stage: req.query.stage as string } : {}),
      ...(req.query.mode ? { mode: req.query.mode as string } : {}),
      ...(req.query.limit ? { limit: String(req.query.limit) } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "检索知识库失败", { reason_code: cause.reasonCode }, status));
  }
});
