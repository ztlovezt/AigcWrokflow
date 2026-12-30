import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// U16 可取消作业：查状态（**只读**）。
export default Router().get("/", validateFields({
  project_id: z.string().min(1).max(64),
  job_id: z.string().min(1).max(64),
}, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("workbench/generate-jobs/status", {
      project_id: req.query.project_id as string,
      job_id: req.query.job_id as string,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "查询作业状态失败", { reason_code: cause.reasonCode }, status));
  }
});
