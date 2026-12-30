import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  stage: z.string().min(1).max(8),
  // 路线三参数（B5 闭合）：平台侧早就支持读它们，代理不透传就永远收不到。
  // 这里只校验形状，是否属受控词表由**平台**判定（fail-closed 在平台侧）。
  route_id: z.string().min(1).max(32).optional(),
  target_duration_sec: z.number().int().positive().optional(),
  aspect_ratio: z.string().min(3).max(16).optional(),
  // 本阶段修改指令（Phase 1 · 1.3）：**可选**，与 brief 严格分开。
  // 上限 2000 字由平台侧判定（fail-closed 在平台侧），代理只挡明显超长。
  instruction: z.string().max(4000).optional(),
}), async (req, res) => {
  try {
    // ACT: 「AI 出稿」走平台侧真实出网（storyboard_llm），单阶段可达数十秒 ⇒
    // 桥接侧写操作超时 180 s；失败时保留平台的状态码与 reason_code。
    const payload = await u.filmBridge.postFilmBridge("workbench/generate", {
      project_id: req.body.project_id,
      stage: req.body.stage,
      brief: req.body.brief ?? "",
      operator: req.body.operator ?? "",
      // 不传 ⇒ 平台读项目已存的路线 / 受控词表默认值（见 generation_api.generate_stage）。
      ...(req.body.route_id ? { route_id: req.body.route_id } : {}),
      ...(req.body.target_duration_sec ? { target_duration_sec: req.body.target_duration_sec } : {}),
      ...(req.body.aspect_ratio ? { aspect_ratio: req.body.aspect_ratio } : {}),
      ...(req.body.instruction ? { instruction: req.body.instruction } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "出稿失败", { reason_code: cause.reasonCode }, status));
  }
});
