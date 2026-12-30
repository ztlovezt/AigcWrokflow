/**
 * S09 CINEDANCE 镜头 → 画布节点（纯函数，**不依赖 Vue**，便于复用与审查）。
 *
 * == 洋子原版链路（craft 取证）==
 * 洋子「采用并将07资产和09镜头放到画布」= publishStageToCanvas(directory, stageId)：
 * ①先采用（锁稿）→ ②同步 07 资产节点 → ③从采用稿构建 videos 数组 → ④推送到画布的
 * 「shots 分区」（remote-videoGenerationNode，node:bindShot 写 shotId/order/ratio/
 * duration/promptStatus/promptFormat/modelId，node:setPrompt 写提示词）→
 * 提示「已放到画布 · N 项资产、M 条镜头。可以逐卡修改提示词和参考图。」
 *
 * == 我方映射 ==
 * 画布是工作区 JSON（Vue Flow 结构）；镜头节点用 `remote-videoGenerationNode`；
 * 参考图按我方**连线式**体系映射：同步时按 `assetId` 找 S07 已同步的资产节点
 * （`remote-imageGenerationNode`），建边 `asset:image → shot:in`（参考图即连入边）。
 *
 * == 幂等是硬要求 ==
 * 同一份稿重复点「放到画布」**不得产生重复节点/边**：
 * 镜头节点按 `data.shotId` 判定，边按 source+target 对判定。
 */

/** 画布节点（与 stageAssets.ts 同款结构，Vue Flow 兼容）。 */
export type CanvasShotNode = {
  id: string;
  type: string;
  position: { x: number; y: number };
  label?: string;
  /** 所属分组节点 id（画布内核按 parentNode 解析相对坐标）。 */
  parentNode?: string;
  /** 分组尺寸（仅 canvasGroup 用）。 */
  style?: { width: string; height: string };
  /** 分组不可连线。 */
  connectable?: boolean;
  /** 子节点不撑开分组。 */
  expandParent?: boolean;
  data: Record<string, unknown>;
};

export type CanvasEdge = {
  id: string;
  source: string;
  target: string;
  sourceHandle?: string;
  targetHandle?: string;
};

/** 从 S09 payload 提取的一个「可上画布镜头」。 */
export type ShotCanvasItem = {
  shotId: string;
  order: number;
  label: string;
  /** 来源场次（`scene_id`，如 `S04-S01`）—— 分镜图按场次匹配到镜头靠它。 */
  sceneId: string;
  prompt: string;
  promptStatus: string;
  promptFormat: string;
  modelId: string;
  providerId: string;
  ratio: string;
  duration: number;
  resolution: string;
  /** 关联的 07 资产 id（用于在画布上找资产节点连线）。 */
  assetIds: string[];
};

export type MergeShotsResult = {
  nodes: CanvasShotNode[];
  edges: CanvasEdge[];
  created: number;
  updated: number;
  linked: number;
  skipped: number;
  /** 分区组卡是否新建。 */
  groupCreated: boolean;
};

/** 视频生成节点类型（画布内核按 `remote-${nodeName}` 解析节点组件）。 */
export const videoGenerationNodeType = "remote-videoGenerationNode";

/** 分区组卡类型（画布内核的通用分组节点）。 */
export const canvasGroupType = "canvasGroup";

/** 「视频镜头」分区的幂等键（写在分组节点的 data 上）。 */
export const shotSectionKey = "shots";

/** 分区组卡的标题与描述（洋子口径：标题 + 编号说明 + 一句职责说明）。 */
export const shotSectionTitle = "视频镜头";
export const shotSectionEyebrow = "02 · 09分镜提示词 · 资产生视频与锁定槽";
export const shotSectionSubtitle = "对齐角色卡设计：自动挂载09提示词与图片资产，可改图改词接任意API生视频并锁定分镜顺序";

/** 分区组卡内节点的占位估算尺寸（视频生成卡片含预览图与输入区，高约 600px）。 */
const groupNodeWidth = 360;
const groupNodeHeight = 620;
const groupGapY = 32;
const groupPadX = 24;
const groupPadY = 72;

/**
 * 新建分区组卡的绝对位置。
 *
 * == 为什么取「未入组镜头的现有位置」而不是画布最底部 ==
 * 用户找镜头靠的是**它原来在哪里**。若把分组放到画布最底部（实测曾落在 y=5677，
 * 而镜头原本在 y≈280 附近）再把这些镜头塞进去，用户在原位置就找不到镜头了。
 * 所以：分组框直接套在现有镜头的包围盒左上角外扩一点 —— **原地入组，视觉位置不变**。
 * 没有已存在的镜头节点时，才退回排在资产下方。
 */
function groupPosition(nodes: CanvasShotNode[]) {
  const ungroupedShots = nodes.filter(node => !node.parentNode && typeof node.data?.shotId === "string");
  if (ungroupedShots.length) {
    return {
      x: Math.min(...ungroupedShots.map(node => node.position?.x ?? 0)) - groupPadX,
      y: Math.min(...ungroupedShots.map(node => node.position?.y ?? 0)) - groupPadY,
    };
  }
  const assets = nodes.filter(node => typeof node.data?.assetId === "string");
  if (assets.length) {
    const bottom = assets.reduce((max, node) => Math.max(max, (node.position?.y ?? 0) + groupNodeHeight), 0);
    return { x: Math.min(...assets.map(node => node.position?.x ?? 0)), y: bottom + 80 };
  }
  const bottomMost = nodes.reduce((max, node) => Math.max(max, (node.position?.y ?? 0) + 260), 0);
  return { x: 80, y: Math.max(bottomMost + 80, 420) };
}

/** 新建镜头节点在组内的位置：排在组内已有镜头下方，避免与现有摆位重叠。 */
function newNodePosition(nodes: CanvasShotNode[], groupId: string) {
  const members = nodes.filter(node => node.parentNode === groupId);
  if (!members.length) return { x: groupPadX, y: groupPadY };
  return {
    x: groupPadX,
    y: Math.max(...members.map(node => (node.position?.y ?? 0) + groupNodeHeight)) + groupGapY,
  };
}

/** 提示词分段（与节点 `promptModel` 同构：`Write` 纯文本 / `Custom` 行内芯片）。 */
export type ShotPromptTag = { type: "Write"; text: string } | { type: "Custom"; html: string };

/** `<Picture N>` → 画布上的资产节点（芯片要绑到**资产**，不是绑到编号）。 */
export type PictureBinding = { key: string; label: string; number: number };

/**
 * 提示词的行数组（`promptModel`）：把平台稿里的 `<Picture N>` **变成绑定到资产的芯片**。
 *
 * == 为什么不能只留纯文本 ==
 * 洋子口径：提示词里的资产引用是**资产本身**，不是裸编号 —— 卡片上显示成行内芯片
 * （缩略图 + 资产名），提交时由节点按**当前顺序**换算成 `{{ref N}}`。
 * 只留 `<Picture 1>` 纯文本有两个后果：① 用户看不出那串数字指哪张图；
 * ② 参考顺序一变（用户拖动、新增参考），编号就指向别的资产 ⇒ 身份与画面再次错位。
 *
 * 绑到资产（`data-reference-id`）后，编号由节点在提交那一刻按当前顺序算，**不会错位**。
 */
export function shotPromptModel(prompt: string, bindings: Map<number, PictureBinding>): ShotPromptTag[][] {
  return prompt.split("\n").map(line => {
    const tags: ShotPromptTag[] = [];
    for (const piece of line.split(/(<Picture\s+\d+>)/g)) {
      if (!piece) continue;
      const matched = /^<Picture\s+(\d+)>$/.exec(piece);
      const binding = matched ? bindings.get(Number(matched[1])) : undefined;
      if (!binding) {
        tags.push({ type: "Write", text: piece });
        continue;
      }
      tags.push({ type: "Custom", html: pictureChipHtml(binding) });
    }
    return tags.length ? tags : [{ type: "Write", text: "" }];
  });
}

/**
 * 提示词的纯文本形态：绑定了资产的 `<Picture N>` 换成节点的引用标记 `{{ref N}}`
 * （与编辑器写回 `data.prompt` 的形态一致 ⇒ 纯文本与芯片永远说同一件事）。
 */
export function shotPromptText(prompt: string, bindings: Map<number, PictureBinding>): string {
  return prompt.replace(/<Picture\s+(\d+)>/g, (match, number) => {
    const binding = bindings.get(Number(number));
    return binding ? `{{ref ${binding.number}}}` : match;
  });
}

/**
 * 行内资产芯片的 HTML（与 `promptInput` 的 `referenceHtml` 同构）。
 * 缩略图不写进来 —— 节点运行时按 `data-reference-id` 从当前参考表取预览图注入。
 */
function pictureChipHtml(binding: PictureBinding) {
  const escape = (text: string) => text.replace(/[&<>"]/g, char => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[char] ?? char
  ));
  return `<span style="display: inline-block;"><span class="imageReference" data-reference-id="${binding.key}" data-value="{{ref ${binding.number}}}">${escape(binding.label)}</span></span>`;
}

/** 分镜图的资产分类（洋子口径：资产槽 `kind == "shotFrame"`；我方清单用 `storyboard`）。 */
const storyboardKinds = new Set(["storyboard", "shotFrame"]);

/** 场次码：`S04-S01`。 */
function sceneCodes(text: string) {
  return new Set(text.match(/S\d{2}-S\d{2}/g) ?? []);
}

/**
 * 画布上的**分镜图资产节点**（角色卡 / 场景图 / 道具图之外的第四类）。
 *
 * == 为什么镜头要单独记住分镜图 ==
 * 连线只能表达「这张图是参考图」；分镜图在洋子口径里是**独立职责**
 * （「分镜构图依据」，不冒充首帧），且是「这一镜的画面来源」——
 * 镜头节点上写明 `storyboardAssetIds`，镜头表与画布才能说清「本镜用哪张分镜图」。
 */
function storyboardAssets(nodes: CanvasShotNode[]) {
  const out: { assetId: string; scenes: Set<string> }[] = [];
  for (const node of nodes) {
    const kind = node.data?.assetKind;
    if (typeof kind !== "string" || !storyboardKinds.has(kind)) continue;
    const assetId = node.data?.assetId ?? node.data?.assetSlotId;
    if (typeof assetId !== "string" || !assetId) continue;
    out.push({ assetId, scenes: sceneCodes(`${node.label ?? ""} ${assetId}`) });
  }
  return out;
}

/** 从 S09 payload 构建镜头项列表（顺序 = shots[] 顺序）。 */
export function readShotCanvasItems(content: unknown): ShotCanvasItem[] {
  if (!content || typeof content !== "object") return [];
  const payload = content as Record<string, unknown>;
  const shots = Array.isArray(payload.shots) ? payload.shots as Record<string, unknown>[] : [];
  const units = Array.isArray(payload.generation_units)
    ? payload.generation_units as Record<string, unknown>[] : [];
  const compiled = payload.compiled_prompts as { items?: Record<string, unknown>[] } | undefined;
  const yokoShots = Array.isArray(compiled?.items) ? compiled.items : [];
  const targetModel = String(payload.target_model_id || "");

  // 单元 → 关联资产（单元资产关联在第 3 轮编译时产出）。
  const unitAssets = new Map<string, string[]>();
  for (const unit of yokoShots) {
    if (!unit || typeof unit !== "object") continue;
    const ids = Array.isArray(unit.assetIds) ? unit.assetIds.map(String) : [];
    unitAssets.set(String(unit.id || ""), ids);
  }
  const shotUnitAssets = (shotId: string): string[] => {
    for (const unit of units) {
      const ids = Array.isArray(unit.shot_ids) ? unit.shot_ids.map(String) : [];
      if (ids.includes(shotId)) {
        return unitAssets.get(String(unit.unit_id || "")) ?? [];
      }
    }
    return [];
  };

  const items: ShotCanvasItem[] = [];
  shots.forEach((shot, index) => {
    if (!shot || typeof shot !== "object") return;
    const shotId = String(shot.shot_id || "");
    if (!shotId) return;
    const prompt = String(shot.video_prompt || "").trim();
    if (!prompt) return; // 未编译的镜头不上画布（洋子口径：没有可上画布的镜头则报错）。
    const duration = Number(shot.duration_sec) || 0;
    const sceneId = String(shot.scene_id || "");
    const shotSize = String(shot.shot_size || "");
    const label = `镜头 ${index + 1}｜${sceneId}｜${shotSize}`.slice(0, 200);
    // 优先用**逐镜关联的资产**（`asset_ids`，平台按本镜场次回填）；
    // 老稿没有该字段时才退回单元级 `assetIds`（单元含多镜时，单元级会把别镜的资产也算进来）。
    const perShotAssets = Array.isArray(shot.asset_ids) ? shot.asset_ids.map(String).filter(Boolean) : [];
    // 平台给的「真正喂图的那几张」（`feed_asset_ids`，顺序即提示词里的 <Picture N>）——
    // **优先用它**，卡片上的参考图排位就与提示词、与实际喂图顺序严格一致。
    const perShotFeed = Array.isArray(shot.feed_asset_ids) ? shot.feed_asset_ids.map(String).filter(Boolean) : [];
    // 参考顺序 = **身份图（角色卡）优先**，其余按稿内顺序。
    // 平台提示词里 `<Picture 1>` 指身份图（平台口径：只有已采用角色参考图可作 <Picture 1>），
    // 参考图按顺序占 ref_image_N 槽 ⇒ 顺序错位就是身份与画面错位。
    const categories = new Map<string, string>();
    for (const ref of Array.isArray(shot.references) ? shot.references as Record<string, unknown>[] : []) {
      const id = String(ref.asset_id ?? "");
      if (id) categories.set(id, String(ref.category ?? ""));
    }
    const identityFirst = (ids: string[]) => [
      ...ids.filter(id => categories.get(id) === "character"),
      ...ids.filter(id => categories.get(id) !== "character"),
    ];
    items.push({
      shotId,
      order: index + 1,
      label,
      sceneId: String(shot.scene_id || ""),
      prompt,
      promptStatus: String(shot.prompt_status || "planning"),
      promptFormat: String(shot.prompt_format || ""),
      modelId: targetModel,
      providerId: "",
      ratio: "9:16",
      duration,
      resolution: "1080x1920",
      assetIds: perShotFeed.length
        ? perShotFeed
        : identityFirst(perShotAssets.length ? perShotAssets : shotUnitAssets(shotId)),
    });
  });
  return items;
}

/**
 * 幂等合并：把镜头项写进画布节点/边数组。
 *
 * == 节点 ==
 * 已存在（data.shotId 命中）⇒ 只更新 data（保留用户摆好的 position）；
 * 不存在 ⇒ 新建 remote-videoGenerationNode，网格布局排在已有内容下方。
 *
 * == 参考图连线 ==
 * 每个关联资产在画布上有节点（S07 同步的 remote-imageGenerationNode，data.assetId 命中）
 * ⇒ 建边 `asset:image → shot:in`（已存在则跳过）。找不到资产节点不报错（镜头照常上画布）。
 */
export function mergeShotsIntoCanvas(
  nodes: CanvasShotNode[],
  edges: CanvasEdge[],
  items: ShotCanvasItem[],
): MergeShotsResult {
  const result = [...(Array.isArray(nodes) ? nodes : [])];
  const resultEdges = [...(Array.isArray(edges) ? edges : [])];
  let created = 0;
  let updated = 0;
  let linked = 0;
  let skipped = 0;
  let groupCreated = false;

  // 资产 id → 画布资产节点 id（只取第一个命中，避免多状态资产重复连线）。
  const assetNodeById = new Map<string, string>();
  for (const node of result) {
    const assetId = node.data?.assetId;
    if (typeof assetId === "string" && assetId && !assetNodeById.has(assetId)) {
      assetNodeById.set(assetId, node.id);
    }
  }

  // 已有 shotId → 节点。
  const shotNodeById = new Map<string, CanvasShotNode>();
  for (const node of result) {
    const shotId = node.data?.shotId;
    if (typeof shotId === "string" && shotId) shotNodeById.set(shotId, node);
  }

  // 画布上的分镜图资产（按场次匹配到镜头）。
  const boards = storyboardAssets(result);
  const boardsForShot = (sceneId: string) => boards
    .filter(board => !board.scenes.size || !sceneId || board.scenes.has(sceneId))
    .map(board => board.assetId);
  // 画布上所有分镜图节点的 id（用于清理「不属于本镜」的分镜图连线）。
  const boardNodeIds = new Set(result
    .filter(node => storyboardKinds.has(String(node.data?.assetKind ?? "")))
    .map(node => node.id));

  // 已有边对（source|target）幂等判定。
  let edgePairs = new Set(resultEdges.map(e => `${e.source}|${e.target}`));

  // 分区组卡：镜头节点挂在「视频镜头」分组里（洋子口径：分区有标题与职责说明）。
  let group = result.find(node => node.data?.shotSection === shotSectionKey);
  if (!group) {
    // 原地入组：分组框位置先取未入组镜头的左上角，下面再用它把镜头坐标转成相对坐标，
    // 镜头的绝对位置保持不变（用户原来的摆位不被打乱）。
    const anchor = groupPosition(result);
    group = {
      id: crypto.randomUUID(),
      type: canvasGroupType,
      position: anchor,
      label: shotSectionTitle,
      style: { width: `${groupPadX * 2 + groupNodeWidth}px`, height: `${groupPadY * 2 + groupNodeHeight}px` },
      connectable: false,
      expandParent: false,
      data: {
        label: shotSectionTitle,
        shotSection: shotSectionKey,
        title: shotSectionTitle,
        eyebrow: shotSectionEyebrow,
        subtitle: shotSectionSubtitle,
      },
    };
    result.push(group);
    groupCreated = true;
  } else {
    // 已存在的分组：补齐标题与描述文案（旧版曾把标题写成一长串，描述藏在 data 里没显示），
    // 位置与缩放完全不动。
    group.label = shotSectionTitle;
    group.data = {
      ...(group.data ?? {}),
      label: shotSectionTitle,
      shotSection: shotSectionKey,
      title: shotSectionTitle,
      eyebrow: shotSectionEyebrow,
      subtitle: shotSectionSubtitle,
    };
  }
  const groupId = group.id;

  // 本次稿里的全部镜头 ID（洋子口径：不在本次列表里、且**没有已生成视频**的旧镜头节点要清掉，
  // 否则旧稿残留镜头会与新稿并存）。有视频的节点一律保留。
  const currentShotIds = new Set(items.map(item => item.shotId));
  for (let i = result.length - 1; i >= 0; i -= 1) {
    const node = result[i]!;
    const shotId = node.data?.shotId;
    if (typeof shotId !== "string" || !shotId) continue;
    if (currentShotIds.has(shotId)) continue;
    const outputs = node.data?.outputs as { video?: { value?: { url?: string } } } | undefined;
    if (outputs?.video?.value?.url) continue;
    const removedId = node.id;
    result.splice(i, 1);
    for (let j = resultEdges.length - 1; j >= 0; j -= 1) {
      if (resultEdges[j]!.source === removedId || resultEdges[j]!.target === removedId) resultEdges.splice(j, 1);
    }
  }

  for (const item of items) {
    if (!item.shotId || !item.prompt.trim()) {
      skipped += 1;
      continue;
    }
    let node = shotNodeById.get(item.shotId);
    // `<Picture N>` → 资产节点的绑定：编号来自平台稿的**规范喂图顺序**（= 卡片参考序）。
    // 绑到资产（而不是编号）⇒ 用户之后拖动参考顺序，芯片仍指向同一张图。
    const pictureBindings = new Map<number, PictureBinding>();
    item.assetIds.forEach((assetId, index) => {
      const assetNodeId = assetNodeById.get(assetId);
      if (!assetNodeId) return;
      const assetNode = result.find(entry => entry.id === assetNodeId);
      pictureBindings.set(index + 1, {
        key: encodeURIComponent(JSON.stringify([assetNodeId, "image"])),
        label: assetNode?.label || assetId,
        number: index + 1,
      });
    });
    // ⚠️ 不要在这里写 `model: ""` / `other: {}` —— 那会**每次同步都把用户在卡片上
    // 选好的模型与自定义配置清空**。洋子 `node:bindShot` 的口径就是「后续保留节点手动调整」。
    const dataPatch: Record<string, unknown> = {
      label: item.label,
      // 纯文本先写平台原文（`<Picture N>`）；编辑器渲染后会把它投影成宿主约定
      // 的 `{{ref N}}`（芯片的 data-value）—— 二者始终指同一批资产。
      prompt: item.prompt,
      promptModel: shotPromptModel(item.prompt, pictureBindings),
      // ⚠️ 字段名**不能**用 `duration` / `resolution` —— 那是视频生成节点自己管理的两个
      //    字段（生成设置面板读写的就是它们），节点规范化自己的 data 时会把外来同名字段
      //    覆盖掉 ⇒ 镜头的时长与分辨率会丢。改用镜头专属字段名。
      shotDurationSec: item.duration,
      shotResolution: item.resolution,
      // 本镜的来源场次（分镜图按场次匹配）。
      shotSceneId: item.sceneId,
      // 本镜的**分镜图**（洋子口径：分镜构图依据，不冒充首帧）与全部关联资产。
      storyboardAssetIds: boardsForShot(item.sceneId),
      referenceAssetIds: item.assetIds,
      shotId: item.shotId,
      shotOrder: item.order,
      shotScene: item.label,
      promptStatus: item.promptStatus,
      promptFormat: item.promptFormat,
      modelId: item.modelId,
      providerId: item.providerId,
    };
    if (node) {
      node.data = { ...(node.data ?? {}), ...dataPatch };
      // 画幅比例尊重用户在卡片上的选择：只在缺失时补默认，不强行覆盖成稿里的 9:16。
      if (!node.data.ratio) node.data.ratio = item.ratio;
      if (node.label !== item.label) node.label = item.label;
      updated += 1;
    } else {
      node = {
        id: crypto.randomUUID(),
        type: videoGenerationNodeType,
        position: newNodePosition(result, groupId),
        label: item.label,
        data: { ...dataPatch, model: "", other: {}, ratio: item.ratio },
      };
      result.push(node);
      shotNodeById.set(item.shotId, node);
      created += 1;
    }
    // 纳入分区组卡（子节点坐标相对分组）。**只有尚未在本组里的节点才写位置** ——
    // 已在本组的保留用户拖好的位置；首次入组则按「绝对位置不变」换算相对坐标。
    if (node.parentNode !== groupId) {
      node.position = {
        x: (node.position?.x ?? 0) - (group.position?.x ?? 0),
        y: (node.position?.y ?? 0) - (group.position?.y ?? 0),
      };
      node.parentNode = groupId;
      node.expandParent = false;
    }
    // 参考图连线（幂等）。分镜图**必定**连到本镜 ——
    // 它是这一镜的画面来源（洋子口径：构图依据），不能只挂在单元级清单里。
    // 同时清掉**不是本镜分镜图**的分镜图连线（例如旧稿误连到别的场次分镜图），
    // 只清分镜图这一类，不动用户手连的角色卡 / 场景 / 道具边。
    const wantedBoardIds = new Set<string>();
    for (const assetId of boardsForShot(item.sceneId)) {
      const nodeId = assetNodeById.get(assetId);
      if (nodeId) wantedBoardIds.add(nodeId);
    }
    let removedBoardEdge = false;
    for (let i = resultEdges.length - 1; i >= 0; i -= 1) {
      const edge = resultEdges[i]!;
      if (edge.target !== node.id) continue;
      if (!boardNodeIds.has(edge.source)) continue;
      if (wantedBoardIds.has(edge.source)) continue;
      resultEdges.splice(i, 1);
      removedBoardEdge = true;
    }
    if (removedBoardEdge) edgePairs = new Set(resultEdges.map(e => `${e.source}|${e.target}`));
    const linkedAssetIds = [...new Set([...item.assetIds, ...boardsForShot(item.sceneId)])];
    const linkedNodeIds: string[] = [];
    for (const assetId of linkedAssetIds) {
      const assetNodeId = assetNodeById.get(assetId);
      if (!assetNodeId) continue;
      linkedNodeIds.push(assetNodeId);
      const pair = `${assetNodeId}|${node.id}`;
      if (edgePairs.has(pair)) continue;
      resultEdges.push({
        id: crypto.randomUUID(),
        source: assetNodeId,
        sourceHandle: "image",
        target: node.id,
        targetHandle: "in",
      });
      edgePairs.add(pair);
      linked += 1;
    }
    // 卡片上的参考图顺序 = 稿里的 <Picture N> 顺序（角色身份图在前）。
    // 只在用户还没手动排过序时写入 —— 用户拖过的顺序不覆盖。
    const existingOrder = (node.data?.referenceOrder as { in?: string[] } | undefined)?.in;
    if (!existingOrder?.length && linkedNodeIds.length) {
      node.data = {
        ...(node.data ?? {}),
        referenceOrder: {
          ...((node.data?.referenceOrder as Record<string, unknown>) ?? {}),
          in: linkedNodeIds.map(source => encodeURIComponent(JSON.stringify([source, "image"]))),
        },
      };
    }
  }
  // 「分镜图」分区（洋子 `asset-shotFrame` 分区口径：标题「分镜图」、副标题「01 · 图片资产」，
  // 位于图片资产末位、视频镜头分区之前）—— 让图片分镜在画布上**有独立、一眼可见的区块**，
  // 而不是和角色卡/道具卡混在一起散落在画布各处。
  mergeBoardSection(result, group);

  // 分组尺寸包住组内全部镜头（按实际相对坐标计算，不强行网格化用户的摆位）。
  const members = result.filter(node => node.parentNode === groupId);
  const maxRight = members.reduce((max, node) => Math.max(max, (node.position?.x ?? 0) + groupNodeWidth), groupPadX + groupNodeWidth);
  const maxBottom = members.reduce((max, node) => Math.max(max, (node.position?.y ?? 0) + groupNodeHeight), groupPadY + groupNodeHeight);
  // 用户手动拉大过的框不缩小，只保证包住内容。
  const prevWidth = parseFloat(String(group.style?.width ?? "0")) || 0;
  const prevHeight = parseFloat(String(group.style?.height ?? "0")) || 0;
  group.style = {
    width: `${Math.ceil(Math.max(maxRight + groupPadX, prevWidth))}px`,
    height: `${Math.ceil(Math.max(maxBottom + groupPadY, prevHeight))}px`,
  };
  return { nodes: result, edges: resultEdges, created, updated, linked, skipped, groupCreated };
}

/** 「分镜图」分区的幂等标识与文案（洋子 `asset-shotFrame` 分区口径）。 */
export const boardSectionKey = "storyboards";
export const boardSectionTitle = "分镜图";
export const boardSectionEyebrow = "01 · 图片资产";
export const boardSectionSubtitle = "每镜画面构图依据 · 连线到下方视频镜头作参考，不冒充首帧";

const boardCardWidth = 760;
const boardCardHeight = 660;
// ACT: 分镜图卡宽度随图片比例变化（16:9 与 1:1 卡宽不同），多列网格容易横向压住相邻卡；
// 用**一列纵向排**（与分镜阅读顺序一致）彻底避免横向重叠。
const boardCols = 1;
const boardGapX = 24;
const boardGapY = 32;
const boardPadX = 24;
const boardPadY = 76;

/** 两个矩形是否重叠（带 16px 余量）。 */
function rectsOverlap(
  a: { x: number; y: number; w: number; h: number },
  b: { x: number; y: number; w: number; h: number },
) {
  return a.x - 16 < b.x + b.w && a.x + a.w + 16 > b.x && a.y - 16 < b.y + b.h && a.y + a.h + 16 > b.y;
}

/**
 * 把画布上的分镜图资产卡收进「分镜图」专属分区。
 *
 * 幂等与摆位原则：
 * * 分组已存在 ⇒ 保留用户拖动的分组位置与组内卡片的相对位置（只补齐文案和最小尺寸）；
 * * 首次入组的分镜图卡 ⇒ 在分区内按 2 列网格排齐（原本它们散落在画布各处、没有分区标识）；
 * * 新建分区的位置 ⇒ 紧贴「视频镜头」分区上方（洋子：图片资产区在视频镜头区之前），
 *   若与其它节点重叠则向上避让。
 */
function mergeBoardSection(result: CanvasShotNode[], shotGroup: CanvasShotNode) {
  const boards = result.filter(node => storyboardKinds.has(String(node.data?.assetKind ?? "")));
  if (!boards.length) return;
  const boardIds = new Set(boards.map(node => node.id));

  let group = result.find(node => node.data?.boardSection === boardSectionKey);
  // ⚠️ 注意：group 不存在时 group?.id 是 undefined，直接比 parentNode === undefined
  // 会把所有「未入组节点」都误算成组成员 ⇒ 必须把空组单独判成空数组。
  const existingGroupId = group?.id;
  const membersInGroup = existingGroupId ? result.filter(node => node.parentNode === existingGroupId) : [];
  const rows = Math.max(1, Math.ceil(Math.max(boards.length, membersInGroup.length) / boardCols));
  const minWidth = boardCols * boardCardWidth + (boardCols - 1) * boardGapX + boardPadX * 2 + 80;
  const minHeight = boardPadY + rows * boardCardHeight + (rows - 1) * boardGapY + 24;

  if (!group) {
    const baseX = shotGroup.position?.x ?? 80;
    let candidateY = (shotGroup.position?.y ?? 600) - minHeight - 80;
    // 向上避让已有节点，避免盖住角色卡/场景卡。
    const others = result.filter(node => !boardIds.has(node.id) && !node.parentNode && node.type !== canvasGroupType);
    for (let attempt = 0; attempt < 30; attempt += 1) {
      const box = { x: baseX, y: candidateY, w: minWidth, h: minHeight };
      const hit = others.some(node => rectsOverlap(box, {
        x: node.position?.x ?? 0,
        y: node.position?.y ?? 0,
        w: groupNodeWidth,
        h: groupNodeHeight,
      }));
      if (!hit) break;
      candidateY -= minHeight + 80;
    }
    group = {
      id: crypto.randomUUID(),
      type: canvasGroupType,
      position: { x: baseX, y: candidateY },
      label: boardSectionTitle,
      style: { width: `${minWidth}px`, height: `${minHeight}px` },
      connectable: false,
      expandParent: false,
      data: {
        label: boardSectionTitle,
        boardSection: boardSectionKey,
        eyebrow: boardSectionEyebrow,
        subtitle: boardSectionSubtitle,
      },
    };
    result.push(group);
  } else {
    group.label = boardSectionTitle;
    group.data = {
      ...(group.data ?? {}),
      label: boardSectionTitle,
      boardSection: boardSectionKey,
      eyebrow: boardSectionEyebrow,
      subtitle: boardSectionSubtitle,
    };
  }
  const groupId = group.id;

  let nextSlot = 0;
  for (const node of boards) {
    if (node.parentNode === groupId) continue;
    // 首次入组：排进下一个空位（绝对位置变为相对分组坐标）。
    let position = {
      x: boardPadX + (nextSlot % boardCols) * (boardCardWidth + boardGapX),
      y: boardPadY + Math.floor(nextSlot / boardCols) * (boardCardHeight + boardGapY),
    };
    nextSlot += 1;
    // 避开组内已有成员占用的位置。
    const occupied = () => result.some(other => other.id !== node.id && other.parentNode === groupId
      && Math.abs((other.position?.x ?? 0) - position.x) < boardCardWidth
      && Math.abs((other.position?.y ?? 0) - position.y) < boardCardHeight);
    while (occupied()) {
      position = {
        x: boardPadX + (nextSlot % boardCols) * (boardCardWidth + boardGapX),
        y: boardPadY + Math.floor(nextSlot / boardCols) * (boardCardHeight + boardGapY),
      };
      nextSlot += 1;
    }
    node.position = position;
    node.parentNode = groupId;
    node.expandParent = false;
  }

  const finalMembers = result.filter(node => node.parentNode === groupId);
  const maxRight = finalMembers.reduce((max, node) => Math.max(max, (node.position?.x ?? 0) + boardCardWidth), minWidth - boardPadX);
  const maxBottom = finalMembers.reduce((max, node) => Math.max(max, (node.position?.y ?? 0) + boardCardHeight), minHeight - 24);
  const prevWidth = parseFloat(String(group.style?.width ?? "0")) || 0;
  const prevHeight = parseFloat(String(group.style?.height ?? "0")) || 0;
  group.style = {
    width: `${Math.ceil(Math.max(maxRight + boardPadX, minWidth, prevWidth))}px`,
    height: `${Math.ceil(Math.max(maxBottom + 24, minHeight, prevHeight))}px`,
  };
}
