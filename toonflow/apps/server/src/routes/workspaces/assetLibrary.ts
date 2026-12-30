/**
 * POST /api/workspaces/assetLibrary —— **本剧资产库（画布视角）**。
 *
 * == 为什么要这个接口 ==
 * 平台侧的资产库（`core/film_bridge/assets.py`）只有**自己出图/自己导入**才会进表，
 * 于是 S07 在**画布**上出的图从不进资产库 ⇒ 清单永远空 ⇒ S08/S09 被
 * `asset_manifest_not_locked` 拦住（D10/Q2 决策本意是「人确认过才能出稿」，
 * 不是「画布出的图不算数」）。
 *
 * 本接口把**画布资产**（唯一事实源）与**平台资产库状态**（是否已同步/已确认/已选用）
 * 合成一份，前端一张表看完；同步动作由 `assetLibrarySync.ts` 负责。
 *
 * == 平台项目 id ==
 * 平台的 `project_id` 由 `workspace_key` 确定性派生（`sha256` 前 12 位），
 * 而 `workspace_key` 就是「目录路径」。这里直接复用平台的**登记**端点（幂等），
 * 所以路由跳转过来没登记过也能拿到 id。
 */
import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { readCanvasAssets } from "@/utils/workspace/canvasAssets";

const router = Router();

type platformAsset = {
  asset_key: string;
  category: string;
  display_name: string;
  candidate_count: number;
  candidates: { revision_id: number; revision: number; origin: string; approval: string; locked: boolean; content_sha256: string; path: string }[];
  selected_revision: number;
  selected_revision_id: number;
  all_confirmed: boolean;
};

export default router.post("/", validateFields({
  directory: z.string().min(1).max(4096),
}, "body"), async (req, res) => {
  const { directory: root } = await u.workspaceFile.resolveWorkspaceFile(req, req.body.directory as string, "");
  const assets = await readCanvasAssets(root);

  // 平台侧状态：登记 + 总览。平台不可用时**不阻断** —— 画布资产本身仍要看得到。
  let projectId = "";
  let platformAssets: platformAsset[] = [];
  let manifestLocked = false;
  let manifestEntries: { asset_id: string; approval: string }[] = [];
  let bridgeError = "";
  try {
    projectId = await u.filmBridge.resolveProjectId(root);
    const payload = await u.filmBridge.fetchFilmBridge("assets/overview", { project_id: projectId }) as {
      assets?: platformAsset[];
      manifest?: { locked?: boolean; entries?: { asset_id: string; approval: string }[] };
    };
    platformAssets = payload?.assets ?? [];
    manifestLocked = !!payload?.manifest?.locked;
    manifestEntries = payload?.manifest?.entries ?? [];
  } catch (err) {
    const cause = err as { reasonText?: string; message?: string };
    bridgeError = cause.reasonText || cause.message || "平台资产库不可用";
  }

  const platformByKey = new Map(platformAssets.map(item => [item.asset_key, item]));
  const entryByKey = new Map(manifestEntries.map(entry => [entry.asset_id, entry]));

  res.json(success({
    projectId,
    bridgeError,
    manifestLocked,
    assets: assets.map(asset => {
      const platform = platformByKey.get(asset.id);
      const entry = entryByKey.get(asset.id);
      return {
        ...asset,
        hasImage: !!asset.imagePath,
        /** 已登记进平台资产库（候选存在）。 */
        synced: !!platform && platform.candidate_count > 0,
        /** 人工已确认。 */
        confirmed: !!platform?.all_confirmed,
        /** 当前选用版本号（0＝未选用）。 */
        selectedRevision: platform?.selected_revision ?? 0,
        candidateCount: platform?.candidate_count ?? 0,
        /** manifest 里的确认状态。 */
        approval: entry?.approval ?? "",
        /** 候选版本明细（确认/选用按 revision_id 操作）。 */
        candidates: (platform?.candidates ?? []).map(candidate => ({
          revisionId: candidate.revision_id,
          revision: candidate.revision,
          origin: candidate.origin,
          approval: candidate.approval,
          locked: candidate.locked,
        })),
      };
    }),
    counts: {
      all: assets.length,
      generated: assets.filter(asset => asset.imagePath).length,
      missing: assets.filter(asset => !asset.imagePath).length,
      synced: assets.filter(asset => (platformByKey.get(asset.id)?.candidate_count ?? 0) > 0).length,
      pending: manifestEntries.filter(entry => entry.approval !== "human_confirmed").length,
    },
  }));
});
