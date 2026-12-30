/**
 * S07 图像资产 → 画布节点（纯函数，**不依赖 Vue**，便于复用与审查）。
 *
 * == 为什么单独成文件 ==
 * 合并规则（尤其是幂等判定）是资产链路最容易出错的一环，
 * 抽成纯函数后：审阅弹窗只管按钮、工作台只管取数与写盘、规则本身可单独阅读。
 *
 * == 画布节点契约 ==
 * 画布是工作区里的一个 JSON 文件（`{ toonflowCanvas, nodes, edges, viewport }`），
 * 图片生成节点的类型是 `remote-imageGenerationNode`，
 * 它的 `data` 里 `prompt`（字符串）与 `promptModel`（行数组）**必须同步**，
 * 否则节点里的提示词输入框是空的（见 packages/nodes/imageGenerationNode/src/index.vue）。
 */

/** 平台 S07 资产清单条目（`asset_manifest.entries[]`）。 */
export type StageAssetEntry = {
  asset_id: string;
  label: string;
  category: string;
  state_id: string;
  scenes: string[];
  descriptor?: string;
  prompt: string;
  /** 平台契约里没有；给了才用（画布节点的比例默认 16:9）。 */
  ratio?: string;
  origin?: string;
  approval?: string;
  approved_by?: string;
  revision?: number;
};

/** 画布节点（结构上与 vue-flow 的 `Node` 兼容，这里不引 Vue 类型）。 */
export type CanvasAssetNode = {
  id: string;
  type: string;
  position: { x: number; y: number };
  label?: string;
  data: Record<string, unknown>;
};

export type MergeAssetsResult = {
  nodes: CanvasAssetNode[];
  created: number;
  updated: number;
  skipped: number;
};

/** 图片生成节点类型（画布内核按 `remote-${nodeName}` 解析节点组件）。 */
export const imageGenerationNodeType = "remote-imageGenerationNode";

/** 分类 → 中文标签（与洋子口径一致）。 */
const assetKindLabels: Record<string, string> = {
  character: "角色卡",
  scene: "场景图",
  prop: "道具",
  storyboard: "分镜图",
  shotFrame: "分镜图",
};

/** 画布节点的默认比例（图片生成节点自身的默认值）。 */
const defaultRatio = "16:9";

/** 分类 → 中文标签；未知分类原样返回，不丢信息。 */
export function assetKindLabel(category: string): string {
  return assetKindLabels[category] || category || "资产";
}

/** 节点标签：`${中文分类}｜${label}｜${场次}`，场次为空写「全剧」，最长 200 字符。 */
export function assetNodeLabel(entry: StageAssetEntry): string {
  const scenes = Array.isArray(entry.scenes) ? entry.scenes.filter(Boolean).join("、") : "";
  const label = `${assetKindLabel(entry.category)}｜${entry.label || entry.asset_id}｜${scenes || "全剧"}`;
  return label.slice(0, 200);
}

/**
 * 提示词的行数组（`promptModel`）。
 * 与图片生成节点 `node:setPrompt` 的写法一致：按行拆，每行一个 Write 标签。
 */
export function assetPromptModel(prompt: string): { type: "Write"; text: string }[][] {
  return prompt.split("\n").map(text => [{ type: "Write", text }]);
}

/**
 * 资产在画布里的稳定槽位 ID。
 *
 * * 一个资产只有一个状态 ⇒ 槽位就是 `asset_id`；
 * * 同一资产有多个状态 ⇒ 槽位是 `${asset_id}--${state_id}`（与平台一致）。
 */
export function assetSlotId(assetId: string, stateId: string, multiState: boolean): string {
  return multiState ? `${assetId}--${stateId}` : assetId;
}

/**
 * 找到「这一个资产状态」已有的画布节点。
 *
 * == 幂等判定依据 ==
 * ① 主判据：`data.assetSlotId` 等于该资产状态的槽位 ID；
 * ② 兜底：`data.assetId` + `data.assetStateId` 一致 ——
 *    槽位规则会随清单变化（例如资产从单状态变成多状态，槽位从 `a` 变成 `a--default`），
 *    光看槽位会把同一个资产当成新资产 ⇒ 重复节点。
 */
function findAssetNode(
  nodes: CanvasAssetNode[],
  slotId: string,
  assetId: string,
  stateId: string,
): CanvasAssetNode | undefined {
  return nodes.find(node => {
    const data = node.data ?? {};
    if (data.assetSlotId === slotId) return true;
    return data.assetId === assetId && data.assetStateId === stateId;
  });
}

/**
 * 幂等合并：把资产清单写进画布节点数组。
 *
 * == 幂等是硬要求 ==
 * 同一份稿重复点「采用本稿到画布」**不得产生重复节点**：
 * 已存在的节点只更新提示词与标签，不新建。
 *
 * == 返回值 ==
 * `created` 新建节点数、`updated` 更新节点数、`skipped` 被跳过的条目数（缺 ID 或缺提示词）。
 */
export function mergeAssetsIntoCanvas(
  nodes: CanvasAssetNode[],
  entries: StageAssetEntry[],
  options: { ratio?: string; startPosition?: { x: number; y: number } } = {},
): MergeAssetsResult {
  const list = Array.isArray(entries) ? entries : [];
  const result = [...(Array.isArray(nodes) ? nodes : [])];
  let created = 0;
  let updated = 0;
  let skipped = 0;

  // 同一资产有几个状态 ⇒ 决定槽位 ID 的写法。
  const states = new Map<string, Set<string>>();
  for (const entry of list) {
    if (!entry?.asset_id) continue;
    const set = states.get(entry.asset_id) ?? new Set<string>();
    set.add(entry.state_id || "");
    states.set(entry.asset_id, set);
  }

  // 新节点排在已有节点右边，避免盖住用户已经摆好的节点。
  const rightMost = result.reduce((max, node) => Math.max(max, node.position?.x ?? 0), 0);
  const baseX = rightMost + 340;
  const baseY = options.startPosition?.y ?? 80;

  for (const entry of list) {
    if (!entry?.asset_id) {
      skipped += 1;
      continue;
    }
    const prompt = typeof entry.prompt === "string" ? entry.prompt : "";
    if (!prompt.trim()) {
      skipped += 1;
      continue;
    }
    const stateId = entry.state_id || "";
    const slotId = assetSlotId(entry.asset_id, stateId, (states.get(entry.asset_id)?.size ?? 1) > 1);
    const label = assetNodeLabel(entry);
    const existing = findAssetNode(result, slotId, entry.asset_id, stateId);
    if (existing) {
      const data = { ...(existing.data ?? {}) };
      const changed = data.prompt !== prompt;
      data.prompt = prompt;
      data.promptModel = assetPromptModel(prompt);
      // 平台清单默认没有比例 ⇒ 保留用户在画布里选的比例，只在缺失时补默认值。
      data.ratio = entry.ratio || data.ratio || options.ratio || defaultRatio;
      if (data.label !== label) data.label = label;
      data.assetSlotId = slotId;
      data.assetId = entry.asset_id;
      data.assetStateId = stateId;
      data.assetKind = entry.category;
      if (entry.descriptor) data.assetDescriptor = entry.descriptor;
      // 提示词变了才涨版本号；没变就不动（重复点不会无意义地涨版）。
      data.assetPromptVersion = changed
        ? (Number(data.assetPromptVersion) || 0) + 1
        : (Number(data.assetPromptVersion) || 1);
      existing.data = data;
      if (existing.label !== label) existing.label = label;
      updated += 1;
      continue;
    }
    const node: CanvasAssetNode = {
      id: crypto.randomUUID(),
      type: imageGenerationNodeType,
      position: {
        x: baseX + (created % 4) * 340,
        y: baseY + Math.floor(created / 4) * 260,
      },
      label,
      data: {
        label,
        prompt,
        promptModel: assetPromptModel(prompt),
        inpaintPrompt: "",
        inpaintPromptModel: [],
        model: "",
        size: "",
        ratio: entry.ratio || options.ratio || defaultRatio,
        other: {},
        assetSlotId: slotId,
        assetId: entry.asset_id,
        assetStateId: stateId,
        assetKind: entry.category,
        assetPromptVersion: 1,
        ...(entry.descriptor ? { assetDescriptor: entry.descriptor } : {}),
      },
    };
    result.push(node);
    created += 1;
  }
  return { nodes: result, created, updated, skipped };
}

/** 从阶段 payload 里取出资产清单条目（只取形状对的，坏的跳过）。 */
export function readStageAssetEntries(content: unknown): StageAssetEntry[] {
  if (!content || typeof content !== "object") return [];
  const manifest = (content as { asset_manifest?: { entries?: unknown } }).asset_manifest;
  const entries = Array.isArray(manifest?.entries) ? manifest.entries : [];
  return entries.filter((entry): entry is StageAssetEntry =>
    !!entry && typeof entry === "object" && typeof (entry as StageAssetEntry).asset_id === "string");
}
