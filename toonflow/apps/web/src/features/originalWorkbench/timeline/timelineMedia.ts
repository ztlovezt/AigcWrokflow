/**
 * 剪辑工程的**项目内路径常量**与媒体小工具。
 *
 * 路径都是**项目目录内的相对路径**（宿主前端的工作区文件接口按项目目录解析）。
 * 样片视频本身落在平台侧的 `out/runs/…`，不在项目里 ⇒ 采用时必须复制进
 * `mediaPoolDirectory`，之后时间线只引用项目内相对路径（洋子口径：媒体池＝项目资产）。
 */

/** 剪辑工程文件（工程模型：一个 JSON，shots/clips/tracks/subtitles 同体）。 */
export const projectPlanPath = "剪辑工程/工程.json";
/** 项目媒体池目录。 */
export const mediaPoolDirectory = "剪辑工程/媒体池";
/** 导出产物目录（成片 MP4、SRT、达芬奇工程）。 */
export const projectExportDirectory = "剪辑工程/成片";

/** 拖拽进时间线时用的自定义 MIME（洋子用 dataTransfer 传素材）。 */
export const timelineMediaDragType = "application/x-toonflow-timeline-media";

/** 剪辑工程所在目录（工程文件与媒体池的父目录）。 */
export const projectTimelineDirectory = "剪辑工程";

/**
 * 确保剪辑工程目录存在（写入工程文件前必须先建目录 ——
 * 工作区写接口不会自动创建父目录）。
 */
export async function ensureProjectDirectory(files: { mkdir: (path: string) => Promise<void> }) {
  try {
    await files.mkdir(projectTimelineDirectory);
  } catch {
    // 目录已存在时 mkdir 会报冲突，忽略即可。
  }
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
}
