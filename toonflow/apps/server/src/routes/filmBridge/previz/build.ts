import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({ shot_package: z.record(z.string(), z.any()), render: z.boolean().optional() }), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("previz/build", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "构建预演清单失败", { reason_code: cause.reasonCode }, status));
  }
});
