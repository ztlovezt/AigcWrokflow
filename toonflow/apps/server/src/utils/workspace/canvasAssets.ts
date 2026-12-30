/**
 * 画布资产解析（工作区级共享）。
 *
 * == 为什么单独成文件 ==
 * 镜头表（`workspaces/shots.ts`）与本剧资产库（`workspaces/assetLibrary.ts`）
 * 读的是**同一批画布资产节点**，解析规则必须只有一份 —— 两边各写一套就会漂移。
 *
 * == 画布资产节点的形状（实测 liantiao01）==
 * `data.assetKind`   分类：character / scene / prop / storyboard（与平台资产库 category 1:1）
 * `data.assetSlotId` 资产标识：`CHR-S04-01` / `LOC-S04-01` / `PRP-S04-01` / `SB-S04-S01-A`
 * `data.assetStateId` 状态标识：`CHR-S04-01-STATUS-01`
 * `data.prompt`      画面提示词
 * `data.ratio`       画幅；`data.size` 出图尺寸
 * `outputs.image.value.url` 已出图路径（工作区相对路径）；没有就是**待出图**
 * `label`            `角色卡｜老陈｜S04-S01、S04-S04`（分类｜名称｜场次列表）
 */
import { readdir, readFile } from "@toonflow/file";
import { join } from "node:path";

export type canvasAsset = {
  /** 资产标识（`assetSlotId`）—— 全局唯一，跨画布稳定。 */
  id: string;
  /** 画布节点 id（跳转画布定位用）。 */
  nodeId: string;
  /** 资产状态标识（`assetStateId`）。 */
  stateId: string;
  /** 分类：character / scene / prop / storyboard。 */
  kind: string;
  /** 分类中文名。 */
  kindLabel: string;
  /** 资产名（label 的第二段；没有则用整段）。 */
  name: string;
  /** 完整标签（分类｜名称｜场次）。 */
  label: string;
  /** 关联场次码（如 `S04-S01`）；「全剧」不算场次。 */
  scenes: string[];
  prompt: string;
  ratio: string;
  size: string;
  /** 已出图的工作区相对路径；空串＝待出图。 */
  imagePath: string;
};

/**
 * 画布上的 **09 镜头节点**（`remote-videoGenerationNode`）。
 *
 * == 与画布资产节点的区别 ==
 * 资产节点（`data.assetKind`）是「画面来源」——分镜图/角色卡/场景/道具；
 * 镜头节点（`data.shotId`）是「视频镜头」——S09 编译出的逐镜提示词与时长。
 * 两者都会进镜头表：资产派生的镜头提供画面与关联资产，镜头节点提供提示词与成片。
 *
 * == 形状（实测 liantiao01）==
 * `data.shotId`      镜头 ID（如 `S04-S01-01`），全局唯一
 * `data.shotOrder`   镜序（1 起）
 * `data.prompt`      视频提示词
 * `data.duration`    时长（秒）
 * `data.ratio`       画幅；`data.resolution` 分辨率
 * `data.promptStatus` 提示词状态（planning / compiled）
 * `data.promptFormat` 模型专用格式（MiniMax H3 / Seedance 2.5 …）
 * `outputs.video.value.url` 已生成的视频（工作区相对路径）；没有就是待生成
 */
export type canvasShotNode = {
  /** 镜头 ID（`shotId`）。 */
  id: string;
  /** 画布节点 id。 */
  nodeId: string;
  /** 镜序（1 起）。 */
  order: number;
  label: string;
  /** 来源场次（从镜头 ID 解析，如 `S04-S01-01` → `S04-S01`）。 */
  sceneId: string;
  prompt: string;
  ratio: string;
  resolution: string;
  /** 时长（秒）。 */
  durationSec: number;
  promptStatus: string;
  promptFormat: string;
  /** 已生成的视频（工作区相对路径）；空串＝待生成。 */
  videoPath: string;
  /** 关联的画布资产节点 id（连入该镜头节点的边）。 */
  assetNodeIds: string[];
  /**
   * 本镜的**分镜图**资产槽 id（`assetSlotId`）。
   *
   * == 两个来源 ==
   * ① 镜头节点自己登记的 `data.storyboardAssetIds`（同步时按场次写入）；
   * ② 没有登记时，从连入边的资产节点里**按分类**回推
   *    （`assetKind` 为 `storyboard` / `shotFrame` 的那几张）。
   */
  storyboardAssetIds: string[];
};

const kindLabels: Record<string, string> = {
  character: "角色卡",
  scene: "场景图",
  prop: "道具",
  storyboard: "分镜图",
  shotFrame: "分镜图",
};

export function canvasKindLabel(kind: string) {
  return kindLabels[kind] ?? "资产";
}

/** 场次码：`S04-S01`。「全剧」不算场次（它表示该资产贯穿全剧）。 */
function sceneCodes(text: string) {
  return [...new Set(text.match(/S\d{2}-S\d{2}/g) ?? [])];
}

/**
 * 读工作区里所有画布 JSON 的资产节点。
 *
 * 多个画布文件时按文件顺序追加（画布内节点顺序即数组顺序）。
 */
export async function readCanvasAssets(root: string): Promise<canvasAsset[]> {
  const assets: canvasAsset[] = [];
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
    const nodes = (parsed as { nodes?: { id?: string; label?: string; data?: Record<string, unknown> }[] })?.nodes;
    if (!Array.isArray(nodes)) continue;
    for (const node of nodes) {
      const data = node.data ?? {};
      const kind = typeof data.assetKind === "string" ? data.assetKind : "";
      if (!kind) continue;
      const outputs = data.outputs as { image?: { value?: { url?: string } } } | undefined;
      const label = typeof node.label === "string" ? node.label : "";
      const parts = label.split("｜");
      assets.push({
        id: typeof data.assetSlotId === "string" ? data.assetSlotId : String(node.id ?? ""),
        nodeId: String(node.id ?? ""),
        stateId: typeof data.assetStateId === "string" ? data.assetStateId : "",
        kind,
        kindLabel: canvasKindLabel(kind),
        name: parts[1] ?? label,
        label,
        scenes: sceneCodes(label),
        prompt: typeof data.prompt === "string" ? data.prompt : "",
        ratio: typeof data.ratio === "string" ? data.ratio : "",
        size: typeof data.size === "string" ? data.size : "",
        imagePath: outputs?.image?.value?.url ?? "",
      });
    }
  }
  return assets;
}

/**
 * 读工作区里所有画布 JSON 的 09 镜头节点。
 *
 * 关联资产靠**连线**判定（我方参考图是连线式）：连入镜头节点的边，其来源节点
 * 就是该镜头的关联资产节点。
 */
export async function readCanvasShotNodes(root: string): Promise<canvasShotNode[]> {
  const shots: canvasShotNode[] = [];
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
    const canvas = parsed as {
      nodes?: { id?: string; label?: string; data?: Record<string, unknown> }[];
      edges?: { source?: string; target?: string }[];
    };
    const nodes = canvas.nodes;
    if (!Array.isArray(nodes)) continue;
    const edges = Array.isArray(canvas.edges) ? canvas.edges : [];
    // 资产节点 → 分类与槽位 id（用来认领「本镜分镜图」）。
    const assetByNodeId = new Map<string, { kind: string; slotId: string }>();
    for (const node of nodes) {
      const data = node.data ?? {};
      const kind = typeof data.assetKind === "string" ? data.assetKind : "";
      if (!kind) continue;
      const slotId = typeof data.assetSlotId === "string" ? data.assetSlotId
        : typeof data.assetId === "string" ? data.assetId : "";
      assetByNodeId.set(String(node.id ?? ""), { kind, slotId });
    }
    const storyboardKinds = new Set(["storyboard", "shotFrame"]);
    for (const node of nodes) {
      const data = node.data ?? {};
      const shotId = typeof data.shotId === "string" ? data.shotId : "";
      if (!shotId) continue;
      const outputs = data.outputs as { video?: { value?: { url?: string } } } | undefined;
      const label = typeof node.label === "string" ? node.label : "";
      const nodeId = String(node.id ?? "");
      const assetNodeIds = edges.filter(edge => edge.target === nodeId && !!edge.source).map(edge => edge.source as string);
      // 本镜分镜图：优先取节点自己登记的；没有就按分类从连入的资产节点里回推。
      const declared = Array.isArray(data.storyboardAssetIds)
        ? data.storyboardAssetIds.filter((id): id is string => typeof id === "string" && !!id)
        : [];
      const storyboardAssetIds = declared.length
        ? declared
        : assetNodeIds
          .map(source => assetByNodeId.get(source))
          .filter((asset): asset is { kind: string; slotId: string } => !!asset && storyboardKinds.has(asset.kind) && !!asset.slotId)
          .map(asset => asset.slotId);
      shots.push({
        id: shotId,
        nodeId,
        order: Number(data.shotOrder) || 0,
        // 镜头标签形如「镜头 2｜S04-S02｜中近景」⇒ 去掉镜序前缀，留场次 + 景别。
        label: label.split("｜").slice(1).join("｜") || shotId,
        sceneId: shotId.match(/S\d{2}-S\d{2}/)?.[0] ?? "",
        prompt: typeof data.prompt === "string" ? data.prompt : "",
        ratio: typeof data.ratio === "string" ? data.ratio : "",
        // 镜头专属字段名（不是节点自己的 duration/resolution —— 那两个会被节点规范化覆盖）。
        resolution: typeof data.shotResolution === "string" ? data.shotResolution : "",
        durationSec: Number(data.shotDurationSec) || 0,
        promptStatus: typeof data.promptStatus === "string" ? data.promptStatus : "",
        promptFormat: typeof data.promptFormat === "string" ? data.promptFormat : "",
        videoPath: outputs?.video?.value?.url ?? "",
        assetNodeIds,
        storyboardAssetIds,
      });
    }
  }
  return shots.sort((left, right) => left.order - right.order || left.id.localeCompare(right.id));
}
