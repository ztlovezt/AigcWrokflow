import { Router } from "express";
import { readdir, readFile, stat } from "@toonflow/file";
import { execFile } from "node:child_process";
import { join, relative, sep } from "node:path";
import { promisify } from "node:util";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

const router = Router();
const run = promisify(execFile);

const videoExtensions = new Set(["mp4", "mov", "m4v", "webm", "mkv", "avi"]);
const audioExtensions = new Set(["mp3", "wav", "m4a", "aac", "flac", "ogg", "opus", "aif", "aiff", "wma"]);
const imageExtensions = new Set(["png", "jpg", "jpeg", "gif", "webp", "bmp"]);

/** 单次扫描的最大文件数 —— 防止超大工作区把一次请求拖死。 */
const maxScanFiles = 4000;
/** 单次扫描的最大目录深度。 */
const maxScanDepth = 6;

type mediaKind = "video" | "audio" | "image";

type mediaEntry = {
  path: string;
  name: string;
  kind: mediaKind;
  size: number;
  modifiedAt: number;
  /** 来源：项目资产（assets/ 下的画布产出）/ 剪辑媒体池（已导入或已采用）/ 项目文件。 */
  source: "asset" | "pool" | "project";
  /** 资产名（画布节点标签），没有就空串。 */
  assetLabel: string;
  /** 资产分类：角色卡 / 场景图 / 道具 / 分镜图。 */
  assetKind: string;
  /** 关联的分镜编号（如 S04-S01）。 */
  storyboard: string;
  /** 已被剪辑工程采用的片段数。 */
  usedCount: number;
  /** 视频/音频时长（秒）；图片为 0。 */
  durationSec: number;
};

/** 只探测音视频时长（图片不需要）；ffprobe 不可用时如实返回 0，不猜。 */
async function probeDuration(abs: string, ffprobe: string | null): Promise<number> {
  if (!ffprobe) return 0;
  try {
    const { stdout } = await run(ffprobe, [
      "-v", "error",
      "-show_entries", "format=duration",
      "-of", "default=noprint_wrappers=1:nokey=1",
      abs,
    ], { maxBuffer: 1024 * 1024 });
    return Math.round(Number(stdout.trim()) * 1000) / 1000;
  } catch {
    return 0;
  }
}

function kindOf(name: string): mediaKind | null {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  if (videoExtensions.has(ext)) return "video";
  if (audioExtensions.has(ext)) return "audio";
  if (imageExtensions.has(ext)) return "image";
  return null;
}

/** 递归收集工作区内的媒体文件；返回相对路径与绝对路径。 */
async function scanMedia(root: string, current: string, depth: number, out: { rel: string; abs: string }[]) {
  if (depth > maxScanDepth || out.length >= maxScanFiles) return;
  const entries = await readdir(current, { withFileTypes: true }).catch(() => []);
  for (const entry of entries) {
    if (out.length >= maxScanFiles) return;
    if (entry.name.startsWith(".")) continue;
    const abs = join(current, entry.name);
    if (entry.isDirectory()) {
      await scanMedia(root, abs, depth + 1, out);
      continue;
    }
    if (!entry.isFile()) continue;
    if (!kindOf(entry.name)) continue;
    out.push({ rel: relative(root, abs).split(sep).join("/"), abs });
  }
}

/**
 * 读画布里的资产节点，把 `assets/...` 路径映射成资产名与分类。
 * 画布节点的 `data.outputs.<输出名>.value.url` 就是落盘的相对路径。
 *
 * ACT: 输出名不固定（图片节点是 `image`，视频镜头节点是 `video`），这里遍历全部输出而不是只认 `image` ——
 * 否则视频成片拿不到镜头标题，媒体池与时间线里只剩哈希文件名。
 */
async function readCanvasAssets(root: string) {
  const map = new Map<string, { label: string; kind: string; storyboard: string }>();
  const names = (await readdir(root, { withFileTypes: true }).catch(() => []))
    .filter(entry => entry.isFile() && entry.name.endsWith(".json"))
    .map(entry => entry.name);
  for (const name of names) {
    let parsed: unknown;
    try {
      parsed = JSON.parse(await readFile(join(root, name), "utf-8") as string);
    } catch {
      continue;
    }
    const nodes = (parsed as { nodes?: { data?: Record<string, unknown>; label?: string }[] })?.nodes;
    if (!Array.isArray(nodes)) continue;
    for (const node of nodes) {
      const data = node.data ?? {};
      const outputs = data.outputs as Record<string, { value?: { url?: string } }> | undefined;
      const label = typeof node.label === "string" ? node.label : "";
      const kind = typeof data.assetKind === "string" ? data.assetKind : "";
      // 场次码（如 S04-S01）从标签末尾的场次列表里取 —— 洋子的媒体池按「画面 SH01-07」这样打标。
      const sceneCode = label.match(/S\d{2}-S\d{2}/)?.[0] ?? "";
      for (const output of Object.values(outputs ?? {})) {
        const url = output?.value?.url;
        if (!url) continue;
        map.set(url.split(sep).join("/"), { label, kind, storyboard: sceneCode });
      }
    }
  }
  return map;
}

/** 读剪辑工程，统计每个素材被采用了多少次。 */
async function readUsedCounts(root: string) {
  const counts = new Map<string, number>();
  const planPath = join(root, "剪辑工程", "工程.json");
  try {
    const parsed = JSON.parse(await readFile(planPath, "utf-8") as string) as {
      clips?: { mediaPath?: string }[];
    };
    for (const clip of parsed.clips ?? []) {
      const path = clip.mediaPath;
      if (!path) continue;
      counts.set(path, (counts.get(path) ?? 0) + 1);
    }
  } catch {
    // 工程还没建 ⇒ 没有采用记录。
  }
  return counts;
}

export default router.post("/", validateFields({
  directory: z.string().min(1).max(4096),
}, "body"), async (req, res) => {
  // 用 resolveWorkspaceFile 解析根目录（与 files/list 同一条路径），避免自己拼根目录解析规则。
  const { directory: root } = await u.workspaceFile.resolveWorkspaceFile(req, req.body.directory as string, "");

  const files: { rel: string; abs: string }[] = [];
  await scanMedia(root, root, 0, files);

  const [assetMap, usedCounts] = await Promise.all([
    readCanvasAssets(root),
    readUsedCounts(root),
  ]);

  let ffprobe: string | null = null;
  try {
    const tools = await u.ffmpeg.getStatus();
    ffprobe = tools.tools.ffprobe.path && !tools.tools.ffprobe.error ? tools.tools.ffprobe.path : null;
  } catch {
    ffprobe = null;
  }

  const entries: mediaEntry[] = [];
  for (const file of files) {
    const info = await stat(file.abs).catch(() => null);
    if (!info?.isFile()) continue;
    const asset = assetMap.get(file.rel);
    const source: mediaEntry["source"] = file.rel.startsWith("assets/")
      ? "asset"
      : file.rel.startsWith("剪辑工程/媒体池/")
        ? "pool"
        : "project";
    const fileName = file.rel.split("/").pop() ?? file.rel;
    entries.push({
      path: file.rel,
      name: fileName,
      kind: kindOf(fileName) ?? "image",
      size: Number(info.size ?? 0),
      modifiedAt: Math.floor(Number(info.mtime?.getTime?.() ?? Date.now()) / 1000),
      source,
      assetLabel: asset?.label ?? "",
      assetKind: asset?.kind ?? "",
      storyboard: asset?.storyboard ?? "",
      usedCount: usedCounts.get(file.rel) ?? 0,
      durationSec: 0,
    });
  }

  // 只探测音视频（图片没有时长）；并发探测，避免串行等待。
  const timed = entries.filter(entry => entry.kind !== "image");
  await Promise.all(timed.map(async entry => {
    const abs = join(root, entry.path.split("/").join(sep));
    entry.durationSec = await probeDuration(abs, ffprobe);
  }));

  entries.sort((a, b) => b.modifiedAt - a.modifiedAt || a.path.localeCompare(b.path));

  res.json(success({
    entries,
    total: entries.length,
    /** 扫描被上限截断时如实说明，不假装扫全了。 */
    truncated: files.length >= maxScanFiles,
  }));
});
