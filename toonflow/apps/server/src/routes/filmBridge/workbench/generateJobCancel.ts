import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// U16 可取消作业：**真取消**（出网前 ⇒ 零成本；出网中 ⇒ 断流；出网后 ⇒ 丢弃结果）。
export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  job_id: z.string().min(1).max(64),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/generate-jobs/cancel", {
      project_id: req.body.project_id,
      job_id: req.body.job_id,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "取消出稿作业失败", { reason_code: cause.reasonCode }, status));
  }
});
