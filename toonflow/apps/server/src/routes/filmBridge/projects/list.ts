import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// 前缀缺失**不在代理层拦截**：放行到平台，让平台返回 400
// workspace_key_prefix_missing，前端才能同时看到状态码与 reason_code（BUG-06）。
export default Router().get("/", validateFields({
  workspace_key_prefix: z.string().max(128).optional(),
  limit: z.coerce.number().int().min(1).max(50).optional(),
}, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("projects/list", {
      workspace_key_prefix: (req.query.workspace_key_prefix as string | undefined) ?? "",
      limit: String(req.query.limit ?? 20),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    // ACT: 平台侧 fail-closed（缺前缀 ⇒ 400 workspace_key_prefix_missing）。
    // 这里保留它的状态码与原因码 —— 列表是跨项目入口，失败必须可追责。
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取项目列表失败", { reason_code: cause.reasonCode }, status));
  }
});
