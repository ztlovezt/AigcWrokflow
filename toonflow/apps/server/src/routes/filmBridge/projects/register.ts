import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ workspace_key: z.string().min(1).max(256) }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("projects/register", {
      workspace_key: req.body.workspace_key,
      display_name: req.body.display_name ?? "",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    // ACT: 平台侧是 fail-closed（缺 workspace_key → 400）。这里保留它的状态码与原因码，
    // 不把失败伪装成空数据——前端要能区分「登记失败」和「已登记」。
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "项目登记失败", { reason_code: cause.reasonCode }, status));
  }
});
