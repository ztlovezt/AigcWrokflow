/**
 * 剪辑工程模型（纯函数层）。
 *
 * == 依据 ==
 * 洋子原版「剪辑时间线」的实现（craft 取证，见 docs/reference/YOKO-FEATURE-MAP.md §9.10 第 9 行）：
 * 工程是**一个 plan JSON**，shots / clips / tracks / subtitles 同体共存，带 revision；
 * 时间线是受控组件（v-model clips / tracks / subtitles），撤销重做用全量快照。
 * 这里按同一口径落地，字段名保持一致，便于逐项对照。
 *
 * == 单位 ==
 * * `start` / `duration` 一律**帧**（整数），`trimStart` 是**秒**（素材内的起点）。
 *   帧为整数才能保证导出与预览的时间码对齐。
 * * 帧率来自 `format.fps`，改帧率不重算已排好的片段（改帧率等于换工程，另存处理）。
 */

export type TimelineMediaType = "video" | "audio" | "image";
export type TimelineTrackType = "video" | "audio";

export type TimelineFormat = {
  width: number;
  height: number;
  fps: number;
};

export type TimelineTrack = {
  id: string;
  name: string;
  type: TimelineTrackType;
  muted: boolean;
  locked: boolean;
};

export type TimelineClip = {
  id: string;
  /** 关联的镜头 id（镜头表语义）；外部导入素材为空串。 */
  shotId: string;
  trackId: string;
  /** 时间线位置（帧）。 */
  start: number;
  /** 素材在工作区内的相对路径。 */
  mediaPath: string;
  mediaType: TimelineMediaType;
  label: string;
  /** 素材起点（秒）—— 裁切时入点。 */
  trimStart: number;
  /** 保留时长（帧）。 */
  duration: number;
  muted: boolean;
  volume: number;
  color: string;
};

/**
 * 镜头表条目（画布派生的镜头）。
 * 片段卡靠它把成片路径对回镜头标题 —— 媒体池加入的视频只有文件路径，
 * 没有这条对应关系就只能显示哈希文件名。
 */
export type ShotSource = {
  id: string;
  label: string;
  imagePath: string;
  videoPath: string;
};

/** 采用的镜头（镜头表语义：镜序、时长、素材路径）。 */
export type TimelineShot = {
  id: string;
  ordinal: number;
  label: string;
  mediaPath: string;
  mediaType: TimelineMediaType;
  durationSec: number;
  /** 场次编号（如 S04-S01）。 */
  sceneId?: string;
  /** 画幅（16:9 / 9:16 …）。 */
  ratio?: string;
  /** 分辨率。 */
  resolution?: string;
  /** 视频提示词。 */
  prompt?: string;
  /** 关联的资产槽位 ID（角色卡 / 场景 / 道具 / 分镜图）。 */
  assetIds?: string[];
  /** 关联资产是否为手动勾选（手动的不被自动补齐改回）。 */
  referencePolicy?: "auto" | "manual";
};

export type TimelineCue = {
  id: string;
  /** 帧。 */
  start: number;
  /** 帧。 */
  end: number;
  chinese: string;
  original: string;
  laneId: string;
};

export type TimelineSubtitleLane = {
  id: string;
  name: string;
};

export type TimelineSubtitles = {
  cues: TimelineCue[];
  lanes: TimelineSubtitleLane[];
};

export type TimelinePlan = {
  toonflowTimeline: true;
  revision: string;
  updatedAt: string;
  format: TimelineFormat;
  shots: TimelineShot[];
  clips: TimelineClip[];
  tracks: TimelineTrack[];
  subtitles: TimelineSubtitles;
};

/** 主轨 id 与名称（洋子口径：主轨固定 `video1`，显示名 `V1 画面`）。 */
export const mainTrackId = "video1";
export const mainTrackName = "V1 画面";
/** 洋子口径：最多 32 条轨道。 */
export const maxTrackCount = 32;
/** 洋子口径：撤销栈保留最近 50 步。 */
export const undoStackLimit = 50;
/** 洋子口径：字幕上限 4000 条。 */
export const maxSubtitleCueCount = 4000;

export const defaultFormat: TimelineFormat = { width: 1920, height: 1080, fps: 24 };

const videoExtensions = ["mp4", "mov", "m4v", "webm", "mkv", "avi"];
const audioExtensions = ["mp3", "wav", "m4a", "aac", "flac", "ogg", "opus", "aif", "aiff", "wma"];
const imageExtensions = ["png", "jpg", "jpeg", "gif", "webp", "bmp"];

/** 按扩展名判定媒体类型；不认识的一律当图片（不可播放但可摆放）。 */
export function mediaTypeOf(path: string): TimelineMediaType {
  const ext = path.split(".").pop()?.toLowerCase() ?? "";
  if (videoExtensions.includes(ext)) return "video";
  if (audioExtensions.includes(ext)) return "audio";
  if (imageExtensions.includes(ext)) return "image";
  return "image";
}

/** 秒 → 帧（就近取整，最小 1 帧）。 */
export function secToFrame(sec: number, fps: number): number {
  return Math.max(1, Math.round(sec * fps));
}

/** 帧 → 秒。 */
export function frameToSec(frame: number, fps: number): number {
  return frame / fps;
}

export function clipEnd(clip: TimelineClip): number {
  return clip.start + clip.duration;
}

/** 时间码 `HH:MM:SS:FF`（洋子预览区右上角的样式）。 */
export function formatTimecode(frame: number, fps: number): string {
  const safe = Math.max(0, Math.round(frame));
  const frames = safe % fps;
  const totalSeconds = Math.floor(safe / fps);
  const seconds = totalSeconds % 60;
  const minutes = Math.floor(totalSeconds / 60) % 60;
  const hours = Math.floor(totalSeconds / 3600);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}:${pad(frames)}`;
}

/** 秒 → `MM:SS` 之类的短时长文案。 */
export function formatDuration(sec: number): string {
  const safe = Math.max(0, sec);
  const minutes = Math.floor(safe / 60);
  const seconds = Math.floor(safe % 60);
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

export function createPlan(format: Partial<TimelineFormat> = {}): TimelinePlan {
  return {
    toonflowTimeline: true,
    revision: "",
    updatedAt: "",
    format: { ...defaultFormat, ...format },
    shots: [],
    clips: [],
    tracks: [
      { id: mainTrackId, name: mainTrackName, type: "video", muted: false, locked: false },
    ],
    subtitles: {
      cues: [],
      lanes: [{ id: "subtitle-1", name: "字幕轨 1" }],
    },
  };
}

/**
 * 读取磁盘上的工程文件并补齐缺省字段。
 * 坏文件不静默吞掉：结构不对时退回空工程，但保留 format 与 shots（能认的认）。
 */
export function normalizePlan(raw: unknown): TimelinePlan {
  const base = createPlan();
  if (!raw || typeof raw !== "object") return base;
  const source = raw as Partial<TimelinePlan>;
  const mediaType = (value: unknown): TimelineMediaType =>
    value === "audio" || value === "image" ? value : "video";
  const trackType = (value: unknown): TimelineTrackType =>
    value === "audio" ? "audio" : "video";
  const tracks = Array.isArray(source.tracks) && source.tracks.length
    ? source.tracks.filter(Boolean).map(track => ({
        id: String(track.id ?? ""),
        name: String(track.name ?? ""),
        type: trackType(track.type),
        muted: !!track.muted,
        locked: !!track.locked,
      })).filter(track => track.id)
    : base.tracks;
  if (!tracks.some(track => track.id === mainTrackId)) tracks.unshift({ ...base.tracks[0] });
  return {
    toonflowTimeline: true,
    revision: String(source.revision ?? ""),
    updatedAt: String(source.updatedAt ?? ""),
    format: { ...defaultFormat, ...(source.format ?? {}) },
    shots: Array.isArray(source.shots) ? source.shots.filter(Boolean).map(shot => ({
      id: String(shot.id ?? ""),
      ordinal: Number(shot.ordinal ?? 0),
      label: String(shot.label ?? ""),
      mediaPath: String(shot.mediaPath ?? ""),
      mediaType: mediaType(shot.mediaType),
      durationSec: Number(shot.durationSec ?? 0),
      sceneId: String(shot.sceneId ?? ""),
      ratio: String(shot.ratio ?? ""),
      resolution: String(shot.resolution ?? ""),
      prompt: String(shot.prompt ?? ""),
      assetIds: Array.isArray(shot.assetIds) ? shot.assetIds.map(String) : [],
      referencePolicy: shot.referencePolicy === "manual" ? ("manual" as const) : ("auto" as const),
    })).filter(shot => shot.id) : [],
    clips: Array.isArray(source.clips) ? source.clips.filter(Boolean).map(clip => ({
      id: String(clip.id ?? ""),
      shotId: String(clip.shotId ?? ""),
      trackId: String(clip.trackId ?? mainTrackId),
      start: Math.max(0, Math.round(Number(clip.start ?? 0))),
      mediaPath: String(clip.mediaPath ?? ""),
      mediaType: mediaType(clip.mediaType),
      label: String(clip.label ?? ""),
      trimStart: Math.max(0, Number(clip.trimStart ?? 0)),
      duration: Math.max(1, Math.round(Number(clip.duration ?? 1))),
      muted: !!clip.muted,
      volume: typeof clip.volume === "number" ? clip.volume : 1,
      color: String(clip.color ?? ""),
    })).filter(clip => clip.id) : [],
    tracks,
    subtitles: {
      cues: Array.isArray(source.subtitles?.cues) ? source.subtitles!.cues.filter(Boolean).map(cue => ({
        id: String(cue.id ?? ""),
        start: Math.max(0, Math.round(Number(cue.start ?? 0))),
        end: Math.max(0, Math.round(Number(cue.end ?? 0))),
        chinese: String(cue.chinese ?? ""),
        original: String(cue.original ?? ""),
        laneId: String(cue.laneId ?? "subtitle-1"),
      })).filter(cue => cue.id) : [],
      lanes: Array.isArray(source.subtitles?.lanes) && source.subtitles!.lanes.length
        ? source.subtitles!.lanes.filter(Boolean).map(lane => ({ id: String(lane.id ?? ""), name: String(lane.name ?? "") })).filter(lane => lane.id)
        : base.subtitles.lanes,
    },
  };
}

/** 撤销/重做的快照：只含可编辑的三部分（洋子口径 `on()`）。 */
export function planSnapshot(plan: TimelinePlan): string {
  return JSON.stringify({ clips: plan.clips, tracks: plan.tracks, subtitles: plan.subtitles });
}

export function restoreSnapshot(plan: TimelinePlan, snapshot: string): TimelinePlan {
  const parsed = JSON.parse(snapshot) as Partial<TimelinePlan>;
  return {
    ...plan,
    clips: parsed.clips ?? plan.clips,
    tracks: parsed.tracks ?? plan.tracks,
    subtitles: parsed.subtitles ?? plan.subtitles,
  };
}

/**
 * 磁吸：把候选位置吸到邻近切点上。
 * 切点 = 所有片段的起止 + 播放头；阈值 = `snapTolerancePx / 每帧像素`（像素口径，与缩放无关）。
 * `altKey` 时跳过吸附（洋子：按住 Alt 可临时跳过吸附）。
 */
export function snapStart(
  candidateFrame: number,
  clips: TimelineClip[],
  playheadFrame: number,
  pixelsPerFrame: number,
  snapTolerancePx: number,
  excludeClipId = "",
  altKey = false,
): { start: number; snapped: number | null } {
  if (altKey) return { start: Math.max(0, Math.round(candidateFrame)), snapped: null };
  const tolerance = Math.max(1, snapTolerancePx / Math.max(0.5, pixelsPerFrame));
  let best = Math.max(0, Math.round(candidateFrame));
  let snapped: number | null = null;
  let distance = tolerance;
  const consider = (point: number) => {
    const delta = Math.abs(candidateFrame - point);
    if (delta <= tolerance && delta < distance) {
      distance = delta;
      best = point;
      snapped = point;
    }
  };
  consider(playheadFrame);
  for (const clip of clips) {
    if (clip.id === excludeClipId) continue;
    consider(clip.start);
    consider(clipEnd(clip));
  }
  return { start: Math.max(0, best), snapped };
}

/**
 * 重叠避让：把片段推到该轨末尾之后。
 * 洋子口径：跨轨拖回若遇已有片段会自动顺延腾位，**原文件保留**（这里只动片段位置，不动素材）。
 */
export function resolveOverlaps(clips: TimelineClip[], trackId: string, movingClipId: string, fps: number): TimelineClip[] {
  const trackClips = clips
    .filter(clip => clip.trackId === trackId && clip.id !== movingClipId)
    .sort((left, right) => left.start - right.start);
  let cursor = 0;
  const shifts = new Map<string, number>();
  for (const clip of trackClips) {
    const start = Math.max(clip.start, cursor);
    shifts.set(clip.id, start - clip.start);
    cursor = start + clip.duration;
  }
  return clips.map(clip => {
    if (clip.id === movingClipId) return clip;
    const shift = shifts.get(clip.id);
    return shift ? { ...clip, start: clip.start + shift } : clip;
  });
}

/** 该轨内容的最晚结束帧。 */
export function trackEndFrame(clips: TimelineClip[], trackId: string): number {
  return clips.filter(clip => clip.trackId === trackId).reduce((max, clip) => Math.max(max, clipEnd(clip)), 0);
}

/** 紧凑无缝对齐：消除同轨片段之间的空隙，按顺序紧密贴合。 */
export function compactTrack(clips: TimelineClip[], trackId: string): TimelineClip[] {
  const ordered = clips
    .filter(clip => clip.trackId === trackId)
    .sort((left, right) => left.start - right.start);
  const starts = new Map<string, number>();
  let cursor = 0;
  for (const clip of ordered) {
    starts.set(clip.id, cursor);
    cursor += clip.duration;
  }
  return clips.map(clip => {
    if (clip.trackId !== trackId) return clip;
    const start = starts.get(clip.id);
    return start === undefined ? clip : { ...clip, start };
  });
}

/** 在指定帧把片段拆成两段（右半段继承同一素材与轨道）。 */
export function splitClip(clip: TimelineClip, frame: number): [TimelineClip, TimelineClip] | null {
  const offset = frame - clip.start;
  if (offset <= 0 || offset >= clip.duration) return null;
  const left: TimelineClip = { ...clip, duration: offset };
  const right: TimelineClip = {
    ...clip,
    id: `${clip.id}-b${Math.random().toString(36).slice(2, 8)}`,
    start: frame,
    duration: clip.duration - offset,
    trimStart: clip.trimStart + offset / 24,
  };
  return [left, right];
}

/** 新建一条轨道；视频轨与音频轨分开计数（洋子：音频放入音频轨，视频和图片放入画面轨）。 */
export function addTrack(tracks: TimelineTrack[], type: TimelineTrackType): TimelineTrack | null {
  if (tracks.length >= maxTrackCount) return null;
  const sameType = tracks.filter(track => track.type === type).length;
  const track: TimelineTrack = {
    id: `${type}-${Math.random().toString(36).slice(2, 10)}`,
    name: type === "audio" ? `A${sameType + 1} 音频` : `V${sameType + 1} 画面`,
    type,
    muted: false,
    locked: false,
  };
  return track;
}

/**
 * 删除轨道。
 * `keepToMain` = 片段归位到主轨（自动顺延放回主轨）；否则 = 一并从时间线移除。
 * 两种都**不删素材**（洋子：原素材均保留）。
 */
export function removeTrack(
  clips: TimelineClip[],
  tracks: TimelineTrack[],
  trackId: string,
  keepToMain: boolean,
): { clips: TimelineClip[]; tracks: TimelineTrack[] } {
  const remaining = tracks.filter(track => track.id !== trackId);
  const moving = clips.filter(clip => clip.trackId === trackId);
  if (!moving.length) return { clips, tracks: remaining };
  if (!keepToMain) return { clips: clips.filter(clip => clip.trackId !== trackId), tracks: remaining };
  let cursor = trackEndFrame(clips, mainTrackId);
  const moved = moving
    .sort((left, right) => left.start - right.start)
    .map(clip => {
      const placed = { ...clip, trackId: mainTrackId, start: cursor };
      cursor += clip.duration;
      return placed;
    });
  const movedIds = new Set(moved.map(clip => clip.id));
  return {
    clips: [...clips.filter(clip => !movedIds.has(clip.id)), ...moved],
    tracks: remaining,
  };
}

/** 画面轨（含主轨）在内的轨序；音频轨排在最后。 */
export function orderedTracks(tracks: TimelineTrack[]): TimelineTrack[] {
  return [...tracks].sort((left, right) => {
    if (left.type !== right.type) return left.type === "video" ? -1 : 1;
    if (left.id === mainTrackId) return -1;
    if (right.id === mainTrackId) return 1;
    return 0;
  });
}
