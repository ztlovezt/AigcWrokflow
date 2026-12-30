import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", validateFields({
  mode: z.string().min(1).max(32).optional(),
  workflow: z.string().min(1).max(32).optional(),
}, "query"), async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("workbench/collab", {
      mode: (req.query.mode as string | undefined) ?? "beginner",
      workflow: (req.query.workflow as string | undefined) ?? "guided",
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    if (cause.status === 400) return res.status(400).json(error(cause.reasonText || "请求参数不正确", { reason_code: cause.reasonCode }, 400));
    return res.status(cause.status ?? 502).json(error(cause.reasonText || "桥接服务不可用", { reason_code: cause.reasonCode }, cause.status ?? 502));
  }
});
