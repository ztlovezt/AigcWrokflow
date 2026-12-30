import { Router } from "express";
import { mkdir, open, rename, rm, stat } from "@toonflow/file";
import { dirname } from "node:path";
import { z } from "zod";
import u from "@/utils";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";

const router = Router();

/**
 * 分块导入媒体（洋子口径：`PUT /importMedia`，8MB 一块）。
 *
 * 每块写到 `path` 的 `offset` 处；**全部块写完**（offset + 块长 === size）时
 * 把临时文件改名为正式文件。中途断掉可以同 offset 续传 —— 临时文件保留，
 * 不主动删除（删除素材不在本接口的授权范围内）。
 */
export default router.put("/", validateFields({
  directory: z.string().min(1).max(4096),
  path: z.string().min(1).max(4096),
  offset: z.coerce.number().int().min(0),
  size: z.coerce.number().int().min(1),
}, "query"), async (req, res) => {
  if (!req.is("application/octet-stream") || !Buffer.isBuffer(req.body)) {
    throw Object.assign(new Error("请发送文件原始内容"), { status: 400 });
  }
  const { directory, path } = await u.workspaceFile.resolveWorkspaceFile(req, req.query.directory as string, req.query.path as string);
  // ACT: validateFields 只校验不写回 ⇒ query 里的数字仍是字符串，这里自己转。
  const offset = Number(req.query.offset);
  const size = Number(req.query.size);
  if (!Number.isSafeInteger(offset) || offset < 0) {
    throw Object.assign(new Error("offset 必须是非负整数"), { status: 400 });
  }
  if (!Number.isSafeInteger(size) || size < 1) {
    throw Object.assign(new Error("size 必须是正整数"), { status: 400 });
  }
  const chunk = req.body as Buffer;
  const tempPath = `${path}.partial`;
  const release = u.workspaceFile.lockWorkspaceFiles([path]);
  try {
    await mkdir(dirname(path), { recursive: true });
    const existing = await stat(tempPath).catch(() => null);
    if (!existing) await mkdir(dirname(tempPath), { recursive: true });
    if (existing && existing.size > offset) {
      throw Object.assign(new Error("分块位置与已有进度不一致，请重新导入"), { status: 409, code: "ESTALE" });
    }
    const handle = await open(tempPath, "a");
    try {
      await handle.write(chunk, 0, chunk.length, offset);
    } finally {
      await handle.close();
    }
    const received = offset + chunk.length;
    const complete = received === size;
    if (complete) await rename(tempPath, path);
    res.json(success({ received, complete, path: req.query.path }));
  } catch (err) {
    // 写入失败时把临时文件清掉，避免留下半截素材冒充完整文件。
    await rm(tempPath, { force: true }).catch(() => { });
    throw err;
  } finally { release(); }
});
