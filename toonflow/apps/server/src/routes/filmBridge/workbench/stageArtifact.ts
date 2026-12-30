import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", validateFields({
  project_id: z.string().min(1).max(64),
  stage: z.string().min(1).max(8),
  artifact_id: z.string().regex(/^\d+$/).optional(),
}, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("workbench/stage-artifact", {
      project_id: req.query.project_id as string,
      stage: req.query.stage as string,
      ...(req.query.artifact_id ? { artifact_id: req.query.artifact_id as string } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    // ACT: 平台侧是 fail-closed（缺 project_id → 400）。这里保留它的状态码与原因码，
    // 不把失败伪装成空数据——页面要能区分「这一阶段没稿」和「请求失败」。
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "查询阶段产物失败", { reason_code: cause.reasonCode }, status));
  }
});
