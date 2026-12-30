import { Router } from "express";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { z } from "zod";
import u from "@/utils";
import { validateFields } from "@/lib/middleware";

const router = Router();
const run = promisify(execFile);

// ACT: 帧缓存只留最近 96 张（每张约几十 KB），够一屏片段反复取用；超出即丢弃，避免长时间占用内存。
const frameCache = new Map<string, Buffer>();
const frameCacheLimit = 96;

/** 取视频在指定秒数的一帧（PNG）。时间线片段卡用它画缩略图帧带。 */
export default router.get("/", validateFields({
  directory: z.string().min(1).max(4096),
  path: z.string().min(1).max(4096),
  at: z.coerce.number().min(0).max(86400),
}, "query"), async (req, res) => {
  const { path } = await u.workspaceFile.resolveWorkspaceFile(req, req.query.directory as string, req.query.path as string);
  const at = Math.round(Number(req.query.at) * 100) / 100;
  const key = `${path}#${at}`;
  const cached = frameCache.get(key);
  if (cached) {
    res.set("Cache-Control", "private, max-age=600");
    res.type("image/png").send(cached);
    return;
  }
  const { ffmpeg } = await u.ffmpeg.prepareWorkspaceFfmpeg();
  // ACT: 缩到 320 宽即可当缩略图；`-protocol_whitelist file` 挡住网络协议，只读本地文件。
  const { stdout } = await run(ffmpeg, [
    "-hide_banner", "-v", "error", "-nostdin",
    "-protocol_whitelist", "file",
    "-ss", at.toFixed(3),
    "-i", path,
    "-map", "0:v:0", "-frames:v", "1", "-an", "-sn",
    "-vf", "scale=320:-2",
    "-f", "image2pipe", "-c:v", "png", "pipe:1",
  ], { encoding: "buffer", maxBuffer: 8 * 1024 * 1024, windowsHide: true });
  if (!stdout.length) throw Object.assign(new Error("无法从该视频读取画面"), { status: 422 });
  frameCache.set(key, stdout);
  if (frameCache.size > frameCacheLimit) frameCache.delete(frameCache.keys().next().value as string);
  res.set("Cache-Control", "private, max-age=600");
  res.type("image/png").send(stdout);
});
