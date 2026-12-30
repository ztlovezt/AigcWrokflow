import { Router } from "express";
import { readFile } from "@toonflow/file";
import { join } from "node:path";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { canvasKindLabel, readCanvasAssets, readCanvasShotNodes } from "@/utils/workspace/canvasAssets";

const router = Router();

type canvasSlot = {
  id: string;
  label: string;
  kind: string;
  path: string;
  prompt: string;
  ratio: string;
};

type shotView = {
  id: string;
  ordinal: number;
  sceneId: string;
  label: string;
  duration: number;
  ratio: string;
  prompt: string;
  /** 分镜图（镜头的画面来源）；没有就空串。 */
  imagePath: string;
  /** 关联的全部资产槽位（角色卡 / 场景 / 道具 / 分镜图）。 */
  slots: canvasSlot[];
  /**
   * 本镜的**分镜图**（洋子口径：分镜构图依据 —— 这一镜的画面来源，不冒充首帧）。
   * 没有分镜图时是空数组。
   */
  storyboard: canvasSlot | null;
  /** 已出的视频（项目内相对路径）；没有就空串。 */
  videoPath: string;
  /** 视频提示词是否缺失。 */
  missingPrompt: boolean;
  /** 缺少画面的资产名。 */
  missingImages: string[];
  /** 镜头来源：`board`＝画布分镜图派生；`shot`＝S09 编译出的视频镜头节点。 */
  source: "board" | "shot";
};

/**
 * 镜头表的数据源是画布上的资产（分镜图＝镜头画面，角色卡/场景/道具＝关联资产），
 * 与洋子的「slot 网格」一致：镜头引用的是同一批资产槽位。
 * 解析规则与本剧资产库共用（`utils/workspace/canvasAssets.ts`），避免两处漂移。
 */
function kindLabel(kind: string) {
  return canvasKindLabel(kind);
}

/**
 * 镜头 ⇒ 关联资产。
 * 关联规则与洋子一致（fnd_10）：**分镜图自带镜头**；角色卡/场景/道具按**场次**关联 ——
 * 画布标签末尾带场次（如「场景图｜漆黑星港道路｜S04-S01、S04-S04」），
 * 分镜图的编号里也带场次（如 SB-S04-S01-A ⇒ S04-S01），场次相同即关联。
 */
function sceneCodes(label: string) {
  const codes = label.match(/S\d{2}-S\d{2}/g);
  return new Set(codes ?? []);
}

function buildShots(slots: canvasSlot[]): shotView[] {
  const storyboards = slots.filter(slot => slot.kind === "storyboard" || slot.kind === "shotFrame");
  const shots: shotView[] = [];
  storyboards.forEach((board, index) => {
    const boardScenes = sceneCodes(board.id) .size
      ? sceneCodes(board.id)
      : sceneCodes(board.label);
    const related = slots.filter(slot => {
      if (slot.id === board.id) return false;
      const scenes = sceneCodes(slot.label);
      if (!scenes.size) return false;
      return [...scenes].some(code => boardScenes.has(code));
    });
    const missingImages = related
      .filter(slot => !slot.path)
      .map(slot => slot.label.split("｜")[1] ?? slot.label);
    shots.push({
      id: board.id,
      ordinal: index + 1,
      sceneId: [...boardScenes][0] ?? "",
      label: board.label.split("｜")[1] ?? board.label,
      duration: 5,
      ratio: board.ratio,
      prompt: board.prompt,
      imagePath: board.path,
      slots: [
        { ...board, kind: kindLabel(board.kind) },
        ...related.map(slot => ({
          id: slot.id,
          label: slot.label,
          kind: kindLabel(slot.kind),
          path: slot.path,
          prompt: slot.prompt,
          ratio: slot.ratio,
        })),
      ],
      videoPath: "",
      missingPrompt: !board.prompt.trim(),
      missingImages,
      source: "board",
      // 分镜镜头本身就是那张分镜图。
      storyboard: { ...board, kind: kindLabel(board.kind) },
    });
  });
  return shots;
}

/**
 * S09 编译出的镜头节点 → 镜头表条目。
 *
 * == 为什么与分镜镜头并列 ==
 * 分镜镜头给的是**画面与关联资产**（还要人出图），S09 镜头给的是**成片单元**
 * （提示词 + 时长 + 已生成的视频）。时间线要的是后者，所以两者都要在镜头表里。
 *
 * 关联资产靠**连线**判定（我方参考图是连线式）：镜头节点的入边来源节点即关联资产。
 */
function buildShotNodes(
  shotNodes: Awaited<ReturnType<typeof readCanvasShotNodes>>,
  slots: canvasSlot[],
  assetNodeIdById: Map<string, string>,
): shotView[] {
  return shotNodes.map(shot => {
    const related = shot.assetNodeIds
      .map(nodeId => assetNodeIdById.get(nodeId))
      .filter((id): id is string => !!id)
      .map(id => slots.find(slot => slot.id === id))
      .filter((slot): slot is canvasSlot => !!slot);
    const board = related.find(slot => slot.kind === "storyboard" || slot.kind === "shotFrame");
    // 本镜分镜图：镜头节点登记的 `storyboardAssetIds` 优先（同步时按场次写定），
    // 没有登记时才退回「连入的分镜图节点」。
    const declaredBoards = shot.storyboardAssetIds
      .map((id) => slots.find(slot => slot.id === id))
      .filter((slot): slot is canvasSlot => !!slot);
    const storyboard = declaredBoards[0] ?? board ?? null;
    return {
      id: shot.id,
      ordinal: 0,
      sceneId: shot.sceneId,
      label: shot.label || shot.id,
      duration: shot.durationSec,
      ratio: shot.ratio,
      prompt: shot.prompt,
      imagePath: board?.path ?? "",
      slots: [
        ...(storyboard ? [{ ...storyboard, kind: kindLabel(storyboard.kind) }] : []),
        ...related
          .filter(slot => slot.id !== storyboard?.id)
          .map(slot => ({
            id: slot.id,
            label: slot.label,
            kind: kindLabel(slot.kind),
            path: slot.path,
            prompt: slot.prompt,
            ratio: slot.ratio,
          })),
      ],
      storyboard: storyboard ? { ...storyboard, kind: kindLabel(storyboard.kind) } : null,
      videoPath: shot.videoPath,
      missingPrompt: !shot.prompt.trim(),
      missingImages: related
        .filter(slot => !slot.path)
        .map(slot => slot.label.split("｜")[1] ?? slot.label),
      source: "shot",
    };
  });
}

/**
 * 读剪辑工程里已保存的镜头修改（label / 时长 / 提示词 / 关联资产 / 镜序）。
 * 画布资产是**来源**，工程里的镜头表是**用户的编辑结果** —— 后者优先。
 */
async function readPlanShots(root: string) {
  try {
    const parsed = JSON.parse(await readFile(join(root, "剪辑工程", "工程.json"), "utf-8") as string) as {
      shots?: Record<string, unknown>[];
    };
    return new Map((parsed.shots ?? [])
      .filter(shot => shot.id)
      .map(shot => [String(shot.id), shot]));
  } catch {
    // 工程还没建 ⇒ 没有已保存的镜头修改。
    return new Map<string, Record<string, unknown>>();
  }
}

/** 把工程里的镜头修改覆盖到画布派生的镜头上，并按工程里的镜序排。 */
function applyPlanShots(shots: shotView[], planShots: Map<string, Record<string, unknown>>) {
  for (const shot of shots) {
    const saved = planShots.get(shot.id);
    if (!saved) continue;
    if (typeof saved.label === "string" && saved.label) shot.label = saved.label;
    if (typeof saved.durationSec === "number" && saved.durationSec > 0) shot.duration = saved.durationSec;
    if (typeof saved.ratio === "string" && saved.ratio) shot.ratio = saved.ratio;
    if (typeof saved.prompt === "string" && saved.prompt) shot.prompt = saved.prompt;
    if (Array.isArray(saved.assetIds) && saved.assetIds.length) {
      const wanted = new Set(saved.assetIds.map(String));
      shot.slots = shot.slots.filter(slot => wanted.has(slot.id));
    }
    shot.missingPrompt = !shot.prompt.trim();
  }
  // 镜序：工程里保存过的按工程排；没保存过的保持在画布顺序、排在已排过的之后。
  const ordered = shots
    .map((shot, index) => ({
      shot,
      saved: Number(planShots.get(shot.id)?.ordinal ?? 0) || Number.MAX_SAFE_INTEGER,
      canvasIndex: index,
    }))
    .sort((a, b) => a.saved - b.saved || a.canvasIndex - b.canvasIndex);
  ordered.forEach((item, index) => { item.shot.ordinal = index + 1; });
  return ordered.map(item => item.shot);
}

export default router.post("/", validateFields({
  directory: z.string().min(1).max(4096),
  run_id: z.union([z.number().int().positive(), z.string().min(1).max(64)]).optional(),
}, "body"), async (req, res) => {
  const { directory: root } = await u.workspaceFile.resolveWorkspaceFile(req, req.body.directory as string, "");
  const assets = await readCanvasAssets(root);
  const slots = assets.map(asset => ({
    id: asset.id,
    label: asset.label,
    kind: asset.kind,
    path: asset.imagePath,
    prompt: asset.prompt,
    ratio: asset.ratio || "16:9",
  }));
  const planShots = await readPlanShots(root);
  const shotNodes = await readCanvasShotNodes(root);
  // 关联资产：镜头节点的入边来源节点 → 资产槽位。
  const assetNodeIdById = new Map<string, string>();
  for (const asset of assets) assetNodeIdById.set(asset.nodeId, asset.id);
  // S09 镜头排在前面（它们是成片单元），分镜镜头接在后面。
  const shots = applyPlanShots(
    [...buildShotNodes(shotNodes, slots, assetNodeIdById), ...buildShots(slots)],
    planShots,
  );

  // 有 Run 时把样片状态接上（已出片 ⇒ 有视频路径）。
  const runId = req.body.run_id;
  if (runId && shots.length) {
    try {
      const payload = await u.filmBridge.fetchFilmBridge("shotwall", { run_id: String(runId) }) as {
        entries?: { shot_id: string; latest?: { video_path?: string } | null }[];
      };
      const byShot = new Map((payload.entries ?? []).map(entry => [entry.shot_id, entry.latest?.video_path ?? ""]));
      for (const shot of shots) {
        const videoPath = byShot.get(shot.id);
        if (videoPath) shot.videoPath = videoPath;
      }
    } catch {
      // 桥接不可用 ⇒ 镜头表仍可看（只少了样片状态），不整体失败。
    }
  }

  res.json(success({
    shots,
    total: shots.length,
    assets: slots.map(slot => ({
      id: slot.id,
      label: slot.label,
      kind: slot.kind,
      kindLabel: kindLabel(slot.kind),
      path: slot.path,
      prompt: slot.prompt,
      ratio: slot.ratio,
    })),
  }));
});
