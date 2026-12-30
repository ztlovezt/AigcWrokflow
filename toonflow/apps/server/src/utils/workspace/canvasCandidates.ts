/**
 * 画布候选（洋子「候选板 / 未归属原图」口径）。
 *
 * == 概念对齐（洋子 fnd_3/fnd_4/fnd_5）==
 * * **候选（candidate）** = 一张已经存在、但**还没有归属到任何资产槽位**的图片。
 *   我方对应「工作区里的图片文件，但画布上没有引用它的节点」。
 * * **候选板（画布待选区）** = 候选在画布上的展示区。
 *   我方用画布节点上的 `data.onCandidateBoard` 标记实现（洋子同名字段）。
 * * **未归属原图** = 候选里「既没被槽位采用、也不在候选板上」的那些。
 *
 * == 为什么候选板标记放在画布节点上 ==
 * 洋子的 `candidate.onCandidateBoard` 与画布**同源**（同一份工作区状态）；
 * 我方的画布就是 `画布*.json` ⇒ 标记必须写在**画布节点**里，
 * 这样「画布保存」自然带它，不另造第二套事实源。
 *
 * == 四类视觉匹配标签（规则打标，不调模型）==
 * 洋子用多模态模型判定 `viewType`（turnaround / emptyScene / shotFrame / 其它）。
 * 我方用**文件名与画布标签的规则**近似，够用且零成本：
 * * `turnaround`  —— 名字含「三视图/设定图/角色卡」 ⇒ **三视图候选**
 * * `emptyScene`  —— 场景类且名字含「空景/无人/场景图」 ⇒ **空景候选**
 * * `shotFrame`   —— 名字含「分镜图/storyboard/镜头」 ⇒ **分镜参考 · 待确认**
 * * 其它                                ⇒ **视觉匹配 · 待确认**
 */
import { readdir, stat } from "@toonflow/file";
import { join, relative, sep } from "node:path";

const imageExtensions = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"]);

/** 候选（= 画布未引用的图片文件）。 */
export type canvasCandidate = {
  /** 工作区相对路径（正斜杠）。 */
  path: string;
  /** 文件名（不含目录）。 */
  name: string;
  /** 字节数。 */
  size: number;
  /** 四类标签。 */
  matchType: "turnaround" | "emptyScene" | "shotFrame" | "unknown";
  /** 标签中文名。 */
  matchLabel: string;
};

const matchLabels: Record<canvasCandidate["matchType"], string> = {
  turnaround: "三视图候选",
  emptyScene: "空景候选",
  shotFrame: "分镜参考 · 待确认",
  unknown: "视觉匹配 · 待确认",
};

/** 分类 → 标签（与 `classifyCandidate` 配套）。 */
export function candidateMatchLabel(matchType: canvasCandidate["matchType"]): string {
  return matchLabels[matchType];
}

/** 四类标签（规则打标）。 */
export function classifyCandidate(name: string): canvasCandidate["matchType"] {
  const text = name.toLowerCase();
  if (/三视图|设定图|角色卡|turnaround/.test(text)) return "turnaround";
  if (/分镜图|storyboard|镜头|shot[-_]?board/.test(text)) return "shotFrame";
  if (/空景|无人|场景图|empty[-_]?scene/.test(text)) return "emptyScene";
  return "unknown";
}

/** 目录级扫描上限（避免误扫超大目录）。 */
const maxScanDepth = 6;
const maxCandidates = 2000;

/** 不作为候选的目录（聊天附件、系统文件不是项目资产）。 */
const ignoredDirs = new Set([".agent", "node_modules", ".git"]);

/** 递归列出工作区里的图片文件（相对路径，正斜杠）。 */
async function listImages(root: string): Promise<{ path: string; size: number }[]> {
  const out: { path: string; size: number }[] = [];
  async function walk(dir: string, depth: number) {
    if (depth > maxScanDepth || out.length >= maxCandidates) return;
    const entries = await readdir(dir, { withFileTypes: true }).catch(() => []);
    for (const entry of entries) {
      if (out.length >= maxCandidates) return;
      const full = join(dir, entry.name);
      if (entry.isDirectory()) {
        if (ignoredDirs.has(entry.name)) continue;
        await walk(full, depth + 1);
        continue;
      }
      if (!entry.isFile()) continue;
      const dot = entry.name.lastIndexOf(".");
      if (dot < 0) continue;
      if (!imageExtensions.has(entry.name.slice(dot).toLowerCase())) continue;
      const info = await stat(full).catch(() => null);
      out.push({ path: relative(root, full).split(sep).join("/"), size: info?.size ?? 0 });
    }
  }
  await walk(root, 0);
  return out;
}

/**
 * 列出**候选**（工作区里有、画布没引用的图片）。
 *
 * `referencedPaths` = 画布节点已引用的工作区相对路径（由 `readCanvasAssets` 给出）。
 */
export async function listCanvasCandidates(root: string, referencedPaths: Set<string>): Promise<canvasCandidate[]> {
  const files = await listImages(root);
  const candidates = files
    .filter(file => !referencedPaths.has(file.path))
    .map(file => {
      const name = file.path.slice(file.path.lastIndexOf("/") + 1);
      const matchType = classifyCandidate(name);
      return { path: file.path, name, size: file.size, matchType, matchLabel: matchLabels[matchType] };
    });
  return candidates;
}

export { matchLabels };
