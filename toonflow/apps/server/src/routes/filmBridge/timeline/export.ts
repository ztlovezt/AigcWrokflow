import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(128),
  workspace_dir: z.string().min(1).max(4096),
  plan: z.record(z.string(), z.any()),
  targets: z.array(z.enum(["preview", "davinci"])).optional(),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("timeline/export", req.body);
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "导出剪辑工程失败", { reason_code: cause.reasonCode }, status));
  }
});
