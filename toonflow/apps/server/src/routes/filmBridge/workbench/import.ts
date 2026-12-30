import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), input_kind: z.string().min(1).max(24), content: z.string().min(1).max(200000), approved_by: z.string().min(1).max(64) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/import", {
      project_id: req.body.project_id,
      input_kind: req.body.input_kind,
      content: req.body.content,
      source_path: req.body.source_path ?? "",
      source_version: req.body.source_version ?? "",
      approved_by: req.body.approved_by,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "导入失败", { reason_code: cause.reasonCode }, status));
  }
});
