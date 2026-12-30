import { Router } from "express";
import { z } from "zod";
import { mkdtemp, rm, writeFile } from "@toonflow/file";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { randomUUID } from "node:crypto";
import { validateFields } from "@/lib/middleware";
import u from "@/utils";

function detectExt(bytes: Buffer): "png" | "jpg" | "webp" | undefined {
  if (bytes.length >= 8 && bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))) return "png";
  if (bytes.length >= 3 && bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255) return "jpg";
  if (bytes.length >= 12 && bytes.toString("ascii", 0, 4) === "RIFF" && bytes.toString("ascii", 8, 12) === "WEBP") return "webp";
  return undefined;
}

/**
 * 本机回环生图接口：`POST /api/providers/workbuddy/v1/images/generations`。
 * 供 fork 媒体供应商（媒体节点）与平台资产库 `image_provider.py` 共用。
 * 仅接受 loopback 来源；消耗 WorkBuddy 会员积分，失败显式返回非 200，不自动切付费。
 */
export default Router().post("/", validateFields({
  prompt: z.string().trim().min(1).max(100000),
  size: z.string().max(32).optional(),
  ratio: z.string().max(16).optional(),
  model: z.string().max(128).optional(),
  images: z.array(z.object({
    data: z.string().min(1),
    mimeType: z.string().max(128).optional(),
    name: z.string().max(256).optional(),
  })).max(3).optional(),
}), async (req, res) => {
  const remote = req.socket.remoteAddress ?? "";
  if (!["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(remote)) {
    return res.status(403).json({ error: { message: "WorkBuddy 本地生图桥仅接受本机回环请求", code: "forbidden" } });
  }

  let workDir = "";
  try {
    const catalog = u.workbuddyNative.getCachedWorkbuddyModels().length
      ? { authenticated: true, models: u.workbuddyNative.getCachedWorkbuddyModels() }
      : await u.workbuddyNative.fetchWorkbuddyModels();
    if (!catalog.authenticated || !catalog.models.length) {
      return res.status(401).json({ error: { message: "WorkBuddy 尚未登录，请先在「连接配置」扫码登录", code: "auth_required" } });
    }
    const modelId = req.body.model
      ?? catalog.models.find((m: { id: string }) => m.id === "hy4-preview")?.id
      ?? catalog.models.find((m: { id: string }) => m.id === "auto")?.id
      ?? catalog.models[0]!.id;

    workDir = await mkdtemp(join(tmpdir(), "toonflow-wb-refs-"));
    const referencePaths: string[] = [];
    for (const [index, img] of (req.body.images ?? []).entries()) {
      const raw = String(img.data).replace(/^data:[^;]+;base64,/, "");
      if (raw.length > 14 * 1024 * 1024) {
        return res.status(400).json({ error: { message: "单张参考图不能超过 10 MB", code: "image_too_large" } });
      }
      const bytes = Buffer.from(raw, "base64");
      const ext = detectExt(bytes);
      if (!ext) {
        return res.status(400).json({ error: { message: "参考图仅支持 PNG / JPEG / WebP", code: "unsupported_image" } });
      }
      const filePath = join(workDir, `reference-${index + 1}.${ext}`);
      await writeFile(filePath, bytes, { flag: "wx" });
      referencePaths.push(filePath);
    }

    const result = await u.workbuddyNative.generateWorkbuddyImage({
      prompt: String(req.body.prompt),
      modelId,
      ...(req.body.size ? { size: String(req.body.size) } : {}),
      ...(req.body.ratio ? { ratio: String(req.body.ratio) } : {}),
      ...(referencePaths.length ? { referencePaths } : {}),
      signal: AbortSignal.timeout(240000),
    });
    if (!result.ok || !result.images.length) {
      const status = result.reasonCode === "auth_required" ? 401 : result.reasonCode === "timeout" ? 504 : 502;
      return res.status(status).json({ error: { message: result.error ?? "WorkBuddy 生图失败", code: result.reasonCode } });
    }
    res.set("Cache-Control", "no-store").json({
      id: `wb-img-${randomUUID()}`,
      model: modelId,
      elapsedMs: result.elapsedMs,
      data: result.images.map(img => ({ b64_json: img.data, mimeType: img.mimeType })),
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    const code = (err as { reasonCode?: string }).reasonCode ?? "cli_error";
    res.status(500).json({ error: { message, code } });
  } finally {
    if (workDir) await rm(workDir, { recursive: true, force: true }).catch(() => {});
  }
});
