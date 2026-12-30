import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

/**
 * 人工修订完整交付稿（编辑修订 → 保存并采用）。
 *
 * 只做代理与字段校验：新建草稿 + 采用锁稿的语义全在平台侧
 * `manual_revision_api.revise_stage_document`，这里不另写一套。
 * document 上限与平台一致按 200000 字符；失败时保留平台状态码与 reason_code。
 */
export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  stage: z.string().min(1).max(8),
  artifact_id: z.coerce.number().int().positive(),
  document: z.string().min(1).max(200000),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/revise", {
      project_id: req.body.project_id,
      stage: req.body.stage,
      artifact_id: req.body.artifact_id,
      document: req.body.document,
      operator: req.body.operator ?? "",
      approved_by: req.body.approved_by ?? "",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "修订失败", { reason_code: cause.reasonCode }, status));
  }
});
