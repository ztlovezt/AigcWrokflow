/**
 * 导演风格与色卡 · 资料包客户端（复刻洋子工作台 V3.2 的「导演风格与色卡」）。
 *
 * == 口径 ==
 * * 资料包由**用户在本机挂载**（选择文件夹），只读、只解析，不执行也不改写资料包；
 * * 风格锚与节点提示词由平台侧从资料包的 `palette.json` 与主文档生成，不在前端拼色值；
 * * 挂载路径存在**工作区设置**里（跟着工作区走），不写进全局设置。
 */

import { getPromptText } from "./promptText";
import type { AnyTagProps, WriteProps } from "x-sender";

export type DirectorSwatch = {
  code: string;
  hex: string;
  name: string;
  nameEn: string;
  ratio: number | null;
  group: "primary" | "emotional";
  emotion: string;
};

export type DirectorCategory = {
  id: string;
  name: string;
  directory: string;
  count: number;
};

export type DirectorCardSummary = {
  id: string;
  categoryId: string;
  category: string;
  categoryName: string;
  nameZh: string;
  nameEn: string;
  summary: string;
  swatches: DirectorSwatch[];
  thumbnail: string;
  hasDocument: boolean;
  hasPaletteJson: boolean;
  hasStylePrompt: boolean;
  hasPaletteImage: boolean;
  relativePath: string;
};

export type DirectorLibraryIndex = {
  root: string;
  categories: DirectorCategory[];
  cards: DirectorCardSummary[];
  cardCount: number;
  categoryCount: number;
  readOnly: boolean;
  note: string;
};

export type DirectorCardDetail = {
  id: string;
  nameZh: string;
  nameEn: string;
  category: string;
  nationality: string;
  activeYears: string;
  summary: string;
  swatches: DirectorSwatch[];
  lighting: Record<string, string>;
  compositionKeywords: string[];
  colorKeywords: string[];
  moodKeywords: string[];
  styleAnchor: string;
  nodePrompt: string;
  videoStyleBlock: string;
  stylePromptDocument: string;
  avoid: string[];
  sections: Record<string, string>;
  filmStills: string[];
  promptFiles: { name: string; label: string; content: string }[];
  paletteImages: { name: string; path: string }[];
  relativePath: string;
  hasPaletteImage: boolean;
  note: string;
};

type ApiEnvelope<T> = { code: number; data: T | null; message: string };

async function readEnvelope<T>(response: Response): Promise<T> {
  const body = (await response.json().catch(() => undefined)) as ApiEnvelope<T> | undefined;
  if (!response.ok || !body || body.code !== 200) {
    throw new Error(body?.message || "导演风格资料包请求失败");
  }
  return body.data as T;
}

/** 扫描（挂载）资料包目录，返回分类与卡片索引。 */
export async function scanDirectorLibrary(root: string): Promise<DirectorLibraryIndex> {
  const response = await fetch("/api/filmBridge/directorPalettes/scan", {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-toonflow-workspace": "1" },
    body: JSON.stringify({ root }),
  });
  return readEnvelope<DirectorLibraryIndex>(response);
}

/** 读取单张导演色卡详情（含风格锚与节点提示词）。 */
export async function readDirectorCard(root: string, path: string): Promise<DirectorCardDetail> {
  const query = new URLSearchParams({ root, path });
  const response = await fetch(`/api/filmBridge/directorPalettes/card?${query}`, {
    headers: { "x-toonflow-workspace": "1" },
  });
  const body = await readEnvelope<{ card: DirectorCardDetail }>(response);
  return body.card;
}

/** 资料包图片的宿主地址（宿主代理到平台，浏览器不直连平台端口）。 */
export function directorImageUrl(root: string, path: string): string {
  const query = new URLSearchParams({ root, path });
  return `/api/filmBridge/directorPalettes/image?${query}`;
}

/** 读当前挂载的资料包目录（宿主设置里记的绝对路径）。 */
export async function readDirectorLibraryRoot(): Promise<string> {
  const response = await fetch("/api/filmBridge/directorPalettes/library/get", { headers: { "x-toonflow-workspace": "1" } });
  const body = await readEnvelope<{ root: string }>(response);
  return body.root;
}

/** 保存挂载的资料包目录。 */
export async function saveDirectorLibraryRoot(root: string): Promise<string> {
  const response = await fetch("/api/filmBridge/directorPalettes/library/save", {
    method: "PUT",
    headers: { "Content-Type": "application/json", "x-toonflow-workspace": "1" },
    body: JSON.stringify({ root }),
  });
  const body = await readEnvelope<{ root: string }>(response);
  return body.root;
}

/**
 * 把风格提示词并进资产卡片提示词。
 *
 * == 口径（洋子原版）==
 * 风格增强是**追加在原提示词之后**的一段，三行：
 * 「视觉风格：…」「色板：…」「仅借鉴光色与所选技术参数；…」。
 * 原提示词不动 ⇒ 角色、场景、动作、时间都不被改写。
 */
export function appendDirectorPrompt(prompt: string, nodePrompt: string): string {
  const base = prompt.trim();
  const addition = nodePrompt.trim();
  if (!addition) return base;
  return base ? `${base}\n\n${addition}` : addition;
}

/** 提示词行模型（与 promptInput 的 modelValue 同形）。 */
export type DirectorPromptModel = AnyTagProps[][];

/** 一行纯文本标签。 */
function writeRow(text: string): WriteProps[] {
  return [{ type: "Write", text }];
}

/**
 * 把风格增强并进提示词**并同时更新行模型**。
 *
 * 只**追加行**、不整体重建：行模型里可能有参考图 / 提及标签（Custom、Mention），
 * 按纯文本 split 重建会把这些引用标签丢掉。
 */
export function applyDirectorPrompt(prompt: string, promptModel: DirectorPromptModel, nodePrompt: string) {
  const addition = nodePrompt.trim();
  if (!addition) return { prompt, promptModel };
  const rows: DirectorPromptModel = addition.split("\n").map(writeRow);
  if (!prompt.trim()) return { prompt: addition, promptModel: rows };
  // 行模型里没有对应行时（只存了纯文本的节点）按文本补齐，行为与节点的 setPrompt 一致。
  const base = promptModel.length ? promptModel : prompt.split("\n").map(writeRow);
  return {
    prompt: `${prompt}\n\n${addition}`,
    promptModel: [...base, writeRow(""), ...rows],
  };
}

/** 视频镜头提示词里承载光色风格的小节（H3 Ref2VA 六段结构）。 */
export const videoStyleSection = "detailed_description:";

/**
 * 把影调风格段并进**视频镜头**提示词。
 *
 * == 口径 ==
 * 洋子的视频提示词把光色风格放在画面描述段开头（H3 Ref2VA 结构里
 * `detailed_description:` 段 = 一句风格光线短语 + 看得见的构图与动作），
 * 所以插在该段标题之后；提示词没有这个结构时退回末尾追加。
 */
export function applyDirectorVideoPrompt(
  prompt: string,
  promptModel: DirectorPromptModel,
  styleBlock: string,
  section: string = videoStyleSection,
) {
  const block = styleBlock.trim();
  if (!block) return { prompt, promptModel };
  const base = promptModel.length ? promptModel : prompt.split("\n").map(writeRow);
  const rows: DirectorPromptModel = block.split("\n").map(writeRow);
  const index = base.findIndex((row) => row.some((tag) => tag.type === "Write" && (tag.text ?? "").trim() === section));
  if (index < 0) {
    return { prompt: `${prompt}\n\n${block}`, promptModel: [...base, writeRow(""), ...rows] };
  }
  const next = [...base.slice(0, index + 1), ...rows, ...base.slice(index + 1)];
  // 提示词文本要从行模型重建：参考图在行模型里是 Custom 标签，纯文本要保留 {{ref N}} 占位。
  return { prompt: getPromptText(next), promptModel: next };
}

