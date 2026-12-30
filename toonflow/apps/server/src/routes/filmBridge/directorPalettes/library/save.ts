import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

/** 保存挂载的导演风格资料包目录（洋子原版：左侧「参考资料 → 导演风格与色卡 → 选择文件夹」）。 */
export default Router().put("/", validateFields({
  root: z.string().min(1).max(1024),
}, "body"), async (req, res) => {
  const root = String(req.body.root).trim();
  u.conf.set("directorStyleLibrary", { root });
  res.set("Cache-Control", "no-store").json(success({ root }));
});
