import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ project_id: z.string().min(1).max(64), route_id: z.string().min(1).max(32) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/route", {
      project_id: req.body.project_id,
      route_id: req.body.route_id,
      previous_route_id: req.body.previous_route_id ?? "",
      upstream_stage: req.body.upstream_stage ?? "S01",
      // 切回原路线 ⇒ 清除 route_changed 造成的标脏（2026-12-12 E2E 修 BUG-05）。
      // 平台侧按 `meta.route_origin_id` 自行判定是否真的切回；这里只透传意图。
      ...(req.body.revert_to_origin ? { revert_to_origin: true } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "切换路线失败", { reason_code: cause.reasonCode }, status));
  }
});
