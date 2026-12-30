import { createHash } from "node:crypto";
import { Router } from "express";
import { z } from "zod";
import { mkdir } from "@toonflow/file";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";
import { resolveWorkspacePath, writeWorkspaceFile } from "@/utils/workspace/files";

const bridgeOrigin = `http://127.0.0.1:${process.env.FILM_BRIDGE_PORT || 8000}`;
const maxImageSize = 20 * 1024 * 1024;

function imageExtension(bytes: Buffer): string {
  if (bytes.length >= 8 && bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))) return "png";
  if (bytes.length >= 3 && bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255) return "jpg";
  if (bytes.length >= 12 && bytes.toString("ascii", 0, 4) === "RIFF" && bytes.toString("ascii", 8, 12) === "WEBP") return "webp";
  throw Object.assign(new Error("资产图片格式不支持（仅 PNG / JPEG / WebP）"), { status: 400 });
}

export default Router().post("/", validateFields({
  directory: z.string().min(1).max(4096),
  revision_id: z.number().int().positive(),
}), async (req, res) => {
  try {
    const directory = await u.workspace.resolveWorkspace(req, req.body.directory);
    const upstream = await fetch(`${bridgeOrigin}/api/film-bridge/assets/file?revision_id=${req.body.revision_id}`, {
      signal: AbortSignal.timeout(30000),
    });
    if (!upstream.ok) {
      const text = await upstream.text().catch(() => "");
      return res.status(upstream.status || 502).json(error(text || "平台侧读取资产图片失败", {}, upstream.status || 502));
    }
    const bytes = Buffer.from(await upstream.arrayBuffer());
    if (!bytes.length || bytes.length > maxImageSize) {
      return res.status(400).json(error("资产图片为空或超过 20 MB", {}, 400));
    }
    const extension = imageExtension(bytes);
    const sha256 = createHash("sha256").update(bytes).digest("hex");
    const relativePath = `assets/filmBridge/${sha256}.${extension}`;
    const output = await resolveWorkspacePath(directory, "assets/filmBridge", true);
    await mkdir(output.path, { recursive: true });
    const target = await resolveWorkspacePath(directory, relativePath);
    await writeWorkspaceFile(target.path, bytes, true).catch((err: NodeJS.ErrnoException) => {
      if (err.code !== "EEXIST") throw err;
    });
    res.json(success({ path: relativePath, sha256, bytes: bytes.length, note: "已收集到工作区（画布可直接引用该相对路径）" }));
  } catch (err) {
    const cause = err as { status?: number; message?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.message || "收集到工作区失败", {}, status));
  }
});
