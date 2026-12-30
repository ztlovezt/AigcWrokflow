import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), revision_id: z.coerce.number().int().positive() }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("assets/select", {
      project_id: req.body.project_id,
      revision_id: req.body.revision_id,
      selected_by: req.body.selected_by ?? "",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "选用失败", { reason_code: cause.reasonCode }, status));
  }
});
