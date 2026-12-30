import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// U16 可取消作业：建作业（**立即返回** job_id，不等待出稿）。
// `mode`（批次 B）：`draft`（缺省，出稿轮）/ `clarify`（对齐轮，自由文本、零落库）。
export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  stage: z.string().min(1).max(8),
  brief: z.string().max(4000).optional(),
  route_id: z.string().min(1).max(32).optional(),
  target_duration_sec: z.number().int().positive().optional(),
    aspect_ratio: z.string().max(16).optional(),
    instruction: z.string().max(4000).optional(),
    provider_id: z.string().max(32).optional(),
    model_id: z.string().max(128).optional(),
    mode: z.enum(["draft", "clarify"]).optional(),
  }), async (req, res) => {
    try {
      const payload = await u.filmBridge.postFilmBridge("workbench/generate-jobs", {
      project_id: req.body.project_id,
      stage: req.body.stage,
      brief: req.body.brief ?? "",
      ...(req.body.route_id ? { route_id: req.body.route_id } : {}),
      ...(req.body.target_duration_sec ? { target_duration_sec: req.body.target_duration_sec } : {}),
        ...(req.body.aspect_ratio ? { aspect_ratio: req.body.aspect_ratio } : {}),
        ...(req.body.instruction ? { instruction: req.body.instruction } : {}),
        ...(req.body.provider_id ? { provider_id: req.body.provider_id } : {}),
        ...(req.body.model_id ? { model_id: req.body.model_id } : {}),
        ...(req.body.mode ? { mode: req.body.mode } : {}),
      });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "创建出稿作业失败", { reason_code: cause.reasonCode }, status));
  }
});
