import { Router } from "express";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

/** P5-01：`/api/filmBridge/skills/selection` —— GET 读勾选 / POST 保存勾选（转发平台）。 */
const router = Router();

router.get("/", async (req, res) => {
  try {
    const payload = await u.filmBridge.fetchFilmBridge("skills/selection", {
      project_id: String(req.query.project_id ?? ""),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "读取技能勾选失败", { reason_code: cause.reasonCode }, status));
  }
});

router.post("/", async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("skills/selection", req.body);
    res.json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "保存技能勾选失败", { reason_code: cause.reasonCode }, status));
  }
});

export default router;
