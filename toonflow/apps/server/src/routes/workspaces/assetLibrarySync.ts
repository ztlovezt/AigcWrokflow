/**
 * POST /api/workspaces/assetLibrarySync —— **把画布上已出的图同步进平台资产库**。
 *
 * == 为什么需要这一步 ==
 * 平台侧资产库只认「自己出图/自己导入」的候选；S07 在**画布**上出的图从不进库，
 * 于是 manifest 永远空 ⇒ `asset_manifest_not_locked` 把 S08/S09 全拦住。
 * 这一步把画布的图**登记为候选**（`approval=pending`），
 * **不自动确认、不自动选用** —— 确认与锁定仍是人工动作（D10 纪律不变）。
 *
 * == 幂等 ==
 * 同一张图（同 sha256）重复同步会被跳过（平台候选里已有同 sha 的版本就不再登记），
 * 所以可以放心重复点「同步」。
 */
import { Router } from "express";
import { readFile } from "@toonflow/file";
import { createHash } from "node:crypto";
import { basename } from "node:path";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { readCanvasAssets } from "@/utils/workspace/canvasAssets";

const router = Router();

const maxImageSize = 20 * 1024 * 1024;

export default router.post("/", validateFields({
  directory: z.string().min(1).max(4096),
}, "body"), async (req, res) => {
  const { directory: root } = await u.workspaceFile.resolveWorkspaceFile(req, req.body.directory as string, "");
  const projectId = await u.filmBridge.resolveProjectId(root);
  const assets = await readCanvasAssets(root);

  // 已有候选的 sha 集合（asset_key → sha 集合）——用于幂等跳过。
  const overview = await u.filmBridge.fetchFilmBridge("assets/overview", { project_id: projectId }) as {
    assets?: { asset_key: string; candidates?: { content_sha256: string }[] }[];
  };
  const known = new Map<string, Set<string>>();
  for (const item of overview?.assets ?? []) {
    known.set(item.asset_key, new Set((item.candidates ?? []).map(c => c.content_sha256).filter(Boolean)));
  }

  const imported: { assetKey: string; revisionId: number; revision: number }[] = [];
  const skipped: { assetKey: string; reason: string }[] = [];
  const failed: { assetKey: string; reason: string }[] = [];

  for (const asset of assets) {
    if (!asset.imagePath) {
      skipped.push({ assetKey: asset.id, reason: "待出图（画布上还没有图）" });
      continue;
    }
    let bytes: Buffer;
    try {
      const { path } = await u.workspaceFile.resolveWorkspacePath(root, asset.imagePath);
      bytes = Buffer.from(await readFile(path));
    } catch (err) {
      const cause = err as { message?: string };
      failed.push({ assetKey: asset.id, reason: cause.message || "读取画布图片失败" });
      continue;
    }
    if (!bytes.length || bytes.length > maxImageSize) {
      failed.push({ assetKey: asset.id, reason: "图片为空或超过 20 MB" });
      continue;
    }
    const sha256 = createHash("sha256").update(bytes).digest("hex");
    if (known.get(asset.id)?.has(sha256)) {
      skipped.push({ assetKey: asset.id, reason: "已同步（同图不重复登记）" });
      continue;
    }
    try {
      const payload = await u.filmBridge.postFilmBridge("assets/import", {
        project_id: projectId,
        asset_key: asset.id,
        category: asset.kind,
        filename: basename(asset.imagePath) || "image.png",
        content_base64: bytes.toString("base64"),
        display_name: asset.name,
        // 画布上的图是**系统产出**（S07 生成），不是用户自己导入的 ⇒ 记 SYSTEM_AUTO。
        origin: "SYSTEM_AUTO",
      }) as { candidate?: { revision_id: number; revision: number } };
      imported.push({
        assetKey: asset.id,
        revisionId: payload?.candidate?.revision_id ?? 0,
        revision: payload?.candidate?.revision ?? 0,
      });
    } catch (err) {
      const cause = err as { reasonText?: string; message?: string };
      failed.push({ assetKey: asset.id, reason: cause.reasonText || cause.message || "登记候选失败" });
    }
  }

  res.json(success({
    projectId,
    imported,
    skipped,
    failed,
    note: "已登记为**候选**（待确认）；仍需人工确认并选用、锁定整份清单，S08/S09 才可出稿。",
  }));
});
