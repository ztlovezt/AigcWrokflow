import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  source_ref: z.record(z.string(), z.any()),
  egress_policy: z.object({
    allowed: z.boolean(),
    license: z.string().min(1).max(200),
    evidence: z.string().min(1).max(500),
  }),
  approved_by: z.string().min(1).max(64),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/handoff-original", {
      project_id: req.body.project_id,
      source_ref: req.body.source_ref,
      egress_policy: req.body.egress_policy,
      approved_by: req.body.approved_by,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    // ACT: 平台侧 fail-closed（缺 source_ref / egress_policy / approved_by ⇒ 400；
    // ShotPackage 不合法 ⇒ 400；O0 闸门不通过 ⇒ 400/409）。保留状态码与原因码，
    // 不把失败伪装成成功 —— 交接要起跑生产链，必须可追责。
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "交接失败", { reason_code: cause.reasonCode }, status));
  }
});
