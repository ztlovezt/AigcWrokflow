import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", validateFields({ project_id: z.string().min(1).max(64) }, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("projects/lookup", {
      project_id: req.query.project_id as string,
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    // ACT: 平台侧是 fail-closed（未登记 → 404 project_not_registered）。这里保留它的状态码与
    // 原因码，不把「查不到」伪装成空数据——前端要据此判断上次的工作区是否已失效。
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "查询项目失败", { reason_code: cause.reasonCode }, status));
  }
});
