import { Router } from "express";
import { stat } from "@toonflow/file";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { z } from "zod";
import u from "@/utils";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";

const router = Router();
const run = promisify(execFile);

const videoExtensions = ["mp4", "mov", "m4v", "webm", "mkv", "avi"];
const audioExtensions = ["mp3", "wav", "m4a", "aac", "flac", "ogg", "opus", "aif", "aiff", "wma"];
const imageExtensions = ["png", "jpg", "jpeg", "gif", "webp", "bmp"];

function kindOf(path: string): "video" | "audio" | "image" {
  const ext = path.split(".").pop()?.toLowerCase() ?? "";
  if (videoExtensions.includes(ext)) return "video";
  if (audioExtensions.includes(ext)) return "audio";
  if (imageExtensions.includes(ext)) return "image";
  return "image";
}

/** ffprobe 取时长/分辨率/帧率/音轨；ffprobe 不可用时如实返回错误，不猜。 */
async function probeOne(path: string, ffprobe: string | null) {
  const kind = kindOf(path);
  if (!ffprobe) {
    return { path, kind, durationSec: 0, width: 0, height: 0, fps: 0, hasAudio: false, error: "ffprobe 不可用" };
  }
  try {
    const { stdout } = await run(ffprobe, [
      "-v", "error",
      "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
      "-of", "json",
      path,
    ], { maxBuffer: 8 * 1024 * 1024 });
    const parsed = JSON.parse(stdout) as {
      format?: { duration?: string };
      streams?: { codec_type?: string; width?: number; height?: number; r_frame_rate?: string }[];
    };
    const streams = parsed.streams ?? [];
    const video = streams.find(stream => stream.codec_type === "video");
    const hasAudio = streams.some(stream => stream.codec_type === "audio");
    const rate = video?.r_frame_rate ?? "0/1";
    const [num, den] = rate.split("/").map(Number);
    const fps = den ? Math.round((num / den) * 1000) / 1000 : 0;
    return {
      path,
      kind,
      durationSec: Math.round(Number(parsed.format?.duration ?? 0) * 1000) / 1000,
      width: Number(video?.width ?? 0),
      height: Number(video?.height ?? 0),
      fps,
      hasAudio,
      error: "",
    };
  } catch (err) {
    return { path, kind, durationSec: 0, width: 0, height: 0, fps: 0, hasAudio: false, error: err instanceof Error ? err.message : String(err) };
  }
}

export default router.post("/", validateFields({
  directory: z.string().min(1).max(4096),
  paths: z.array(z.string().min(1).max(4096)).max(50),
}, "body"), async (req, res) => {
  const directory = req.body.directory as string;
  const paths = req.body.paths as string[];
  let ffprobe: string | null = null;
  try {
    const tools = await u.ffmpeg.getStatus();
    ffprobe = tools.tools.ffprobe.path && !tools.tools.ffprobe.error ? tools.tools.ffprobe.path : null;
  } catch {
    ffprobe = null;
  }
  const results = [];
  for (const path of paths) {
    let resolved: string | null = null;
    try {
      const target = await u.workspaceFile.resolveWorkspacePath(directory, path, true);
      resolved = target.path;
    } catch {
      results.push({ path, kind: kindOf(path), durationSec: 0, width: 0, height: 0, fps: 0, hasAudio: false, error: "路径不在当前工作区内" });
      continue;
    }
    const info = await stat(resolved).catch(() => null);
    if (!info?.isFile()) {
      results.push({ path, kind: kindOf(path), durationSec: 0, width: 0, height: 0, fps: 0, hasAudio: false, error: "not_found" });
      continue;
    }
    const probed = await probeOne(resolved, ffprobe);
    // 回给前端的是**项目内相对路径**（与请求一致），绝对路径不该出服务端。
    results.push({ ...probed, path, size: info.size });
  }
  res.json(success({ results }));
});
