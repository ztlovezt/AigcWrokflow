import { Router } from "express";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

/**
 * 当前挂载的导演风格资料包目录。
 *
 * 资料包是**本机资源**（用户自己选的文件夹），不属于工作区，也不进设置全量覆盖的 `settings.json`，
 * 单独存一个 conf 键，避免前端保存设置时把它冲掉。
 */
export default Router().get("/", async (_req, res) => {
  const library = u.conf.get("directorStyleLibrary", { root: "" });
  res.set("Cache-Control", "no-store").json(success({ root: library.root || "" }));
});
