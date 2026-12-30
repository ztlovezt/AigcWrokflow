<template>
  <div class="timelineTracks" :style="{ '--trackHeadWidth': `${trackHeadWidth}px` }">
    <div class="trackScroll" ref="scrollRef" @wheel="onWheel">
      <div class="trackCanvas" :style="{ width: `${contentWidth}px` }">
        <!-- 时间标尺 -->
        <div class="rulerRow">
          <div class="trackHead rulerHead">时间标尺</div>
          <div class="rulerLane" :style="{ width: `${contentWidth}px` }" @pointerdown="onRulerPointerDown">
            <span
              v-for="tick in ticks"
              :key="tick.frame"
              class="rulerTick"
              :class="{ major: tick.major }"
              :style="{ left: `${tick.frame * pixelsPerFrame}px` }">
              {{ tick.label }}
            </span>
          </div>
        </div>

        <!-- 轨道行 -->
        <div
          v-for="track in tracks"
          :key="track.id"
          class="trackRow"
          :class="{ locked: track.locked }"
          :data-track-id="track.id">
          <div class="trackHead">
            <span class="trackName">{{ track.name }}</span>
            <span class="trackFlags">
              <button class="trackFlag" type="button" :aria-pressed="track.locked" title="锁定轨道" @click="$emit('toggleTrackLock', track.id)">锁定</button>
              <button class="trackFlag" type="button" :aria-pressed="track.muted" title="静音轨道" @click="$emit('toggleTrackMute', track.id)">静音</button>
            </span>
          </div>
          <div
            class="trackLane"
            :class="{ dropTarget: dropTrackId === track.id }"
            :style="{ width: `${contentWidth}px` }"
            @pointerdown="onLanePointerDown"
            @pointermove="onLanePointerMove"
            @dragover.prevent
            @drop.prevent="onDrop">
            <article
              v-for="clip in clipsOfTrack(track.id)"
              :key="clip.id"
              class="clipBlock"
              :class="{ selected: selectedClipIds.includes(clip.id), muted: clip.muted || track.muted }"
              :style="clipStyle(clip)"
              :data-clip-id="clip.id"
              :title="`${clipTitle(clip)} · ${formatDuration(clip.duration / fps)}`"
              @pointerdown.stop="onClipPointerDown($event, clip)">
              <span
                class="clipTrim clipTrimLeft"
                @pointerdown.stop="onClipPointerDown($event, clip, 'trimLeft')"></span>
              <timelineFrames
                v-if="isVideoClip(clip)"
                class="clipFrames"
                :directory="directory"
                :path="clip.mediaPath"
                :start="clip.trimStart"
                :duration="clip.duration / fps" />
              <strong class="clipTitle">{{ clipTitle(clip) }}</strong>
              <small class="clipMeta">{{ clipMeta(clip) }}</small>
              <span
                class="clipTrim clipTrimRight"
                @pointerdown.stop="onClipPointerDown($event, clip, 'trimRight')"></span>
            </article>
          </div>
        </div>

        <!--
          播放指针：直接挂在画布上而不是单独一行 ——
          这样指针才能同时贯穿「时间标尺」与下面所有轨道（洋子口径），指针位置也随画布横向滚动。
        -->
        <div class="playhead" :style="{ left: `${trackHeadWidth + playhead * pixelsPerFrame}px` }">
          <button
            class="playheadGrip"
            type="button"
            aria-label="拖动时间线指针"
            title="按住左右拖动指针"
            @pointerdown.stop="onPlayheadPointerDown"></button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import timelineFrames from "./timelineFrames.vue";
import {
  clipEnd,
  formatDuration,
  formatTimecode,
  orderedTracks,
  snapStart,
  type TimelineClip,
  type ShotSource,
  type TimelineTrack,
} from "./timelinePlan";

const props = defineProps<{
  clips: TimelineClip[];
  tracks: TimelineTrack[];
  shots: ShotSource[];
  directory: string;
  fps: number;
  playhead: number;
  pixelsPerFrame: number;
  selectedClipIds: string[];
  snapEnabled: boolean;
  pointerMode: "select" | "marquee" | "cut";
}>();

const emit = defineEmits<{
  "update:selectedClipIds": [ids: string[]];
  "update:playhead": [frame: number];
  moveClip: [payload: { id: string; trackId: string; start: number }];
  trimClip: [payload: { id: string; trackId: string; start: number; duration: number; trimStart: number }];
  toggleTrackLock: [trackId: string];
  toggleTrackMute: [trackId: string];
  dropMedia: [payload: { shotId?: string; mediaPath: string; mediaType: string; label: string; durationSec: number; frame: number; trackId: string }];
  gestureStart: [];
  gestureEnd: [];
  scrub: [payload: { clipId: string; offsetFrame: number }];
}>();

const scrollRef = ref<HTMLElement>();
const dropTrackId = ref("");

/** 轨道头列宽：指针要排在它右边，CSS 里的 --trackHeadWidth 也用它。 */
const trackHeadWidth = 132;

const tracks = computed(() => orderedTracks(props.tracks));
const contentWidth = computed(() => Math.max(1200, (contentEnd.value + 120) * props.pixelsPerFrame));
const contentEnd = computed(() => {
  const clipEndMax = props.clips.reduce((max, clip) => Math.max(max, clipEnd(clip)), 0);
  return Math.max(clipEndMax, props.playhead);
});

/** 标尺刻度：按每帧像素选一个不重叠的步长。 */
const ticks = computed(() => {
  const stepSeconds = props.pixelsPerFrame >= 8 ? 1 : props.pixelsPerFrame >= 3 ? 2 : 5;
  const majorEvery = stepSeconds >= 5 ? 1 : 5;
  const totalSeconds = Math.ceil(contentEnd.value / props.fps / stepSeconds) + 1;
  const result: { frame: number; label: string; major: boolean }[] = [];
  for (let index = 0; index <= totalSeconds; index += 1) {
    const seconds = index * stepSeconds;
    result.push({
      frame: Math.round(seconds * props.fps),
      label: formatTimecode(Math.round(seconds * props.fps), props.fps).slice(3),
      major: index % majorEvery === 0,
    });
  }
  return result;
});

function clipsOfTrack(trackId: string): TimelineClip[] {
  return props.clips.filter(clip => clip.trackId === trackId).sort((left, right) => left.start - right.start);
}

function clipStyle(clip: TimelineClip) {
  return {
    left: `${clip.start * props.pixelsPerFrame}px`,
    width: `${Math.max(6, clip.duration * props.pixelsPerFrame)}px`,
  };
}

function isVideoClip(clip: TimelineClip) {
  return clip.mediaType === "video" && !!clip.mediaPath;
}

/**
 * 片段对应的镜头：先按 shotId 找，再按成片路径反查。
 * 媒体池直接加入的视频没有 shotId，靠路径反查才能显示镜头标题而不是哈希文件名。
 */
function shotOf(clip: TimelineClip): ShotSource | undefined {
  if (clip.shotId) {
    const byId = props.shots.find(shot => shot.id === clip.shotId);
    if (byId) return byId;
  }
  return props.shots.find(shot =>
    (!!shot.videoPath && shot.videoPath === clip.mediaPath)
    || (!!shot.imagePath && shot.imagePath === clip.mediaPath));
}

/** 片段标题：镜头标题优先，其次素材名，最后退回片段 id。 */
function clipTitle(clip: TimelineClip): string {
  return shotOf(clip)?.label || clip.label || clip.id;
}

/** 片段副标题：时长 · 素材类型（静音时追加标记）。 */
function clipMeta(clip: TimelineClip): string {
  const kind = clip.mediaType === "image" ? "图片" : clip.mediaType === "audio" ? "音频" : "视频";
  return `${(clip.duration / props.fps).toFixed(2)}秒 · ${kind}${clip.muted ? " · 静音" : ""}`;
}

function onWheel(event: WheelEvent) {
  if (!event.ctrlKey && !event.metaKey) return;
  event.preventDefault();
  emit("update:playhead", Math.max(0, Math.round(props.playhead + (event.deltaY > 0 ? 1 : -1) * props.fps)));
}

function onRulerPointerDown(event: PointerEvent) {
  const lane = event.currentTarget as HTMLElement;
  const rect = lane.getBoundingClientRect();
  emit("update:playhead", Math.max(0, Math.round((event.clientX - rect.left) / props.pixelsPerFrame)));
  lane.setPointerCapture(event.pointerId);
  const onMove = (move: PointerEvent) => {
    emit("update:playhead", Math.max(0, Math.round((move.clientX - rect.left) / props.pixelsPerFrame)));
  };
  const onUp = () => {
    lane.removeEventListener("pointermove", onMove);
    lane.removeEventListener("pointerup", onUp);
  };
  lane.addEventListener("pointermove", onMove);
  lane.addEventListener("pointerup", onUp);
}

/** 拖动指针顶端的抓手：与点标尺同一套换算，标尺轨道就是内容坐标的原点。 */
function onPlayheadPointerDown(event: PointerEvent) {
  const root = event.currentTarget as HTMLElement;
  const lane = root.closest(".timelineTracks")?.querySelector(".rulerLane") as HTMLElement | null;
  if (!lane) return;
  const rect = lane.getBoundingClientRect();
  const toFrame = (clientX: number) => Math.max(0, Math.round((clientX - rect.left) / props.pixelsPerFrame));
  emit("update:playhead", toFrame(event.clientX));
  root.setPointerCapture(event.pointerId);
  const onMove = (move: PointerEvent) => { emit("update:playhead", toFrame(move.clientX)); };
  const onUp = () => {
    root.removeEventListener("pointermove", onMove);
    root.removeEventListener("pointerup", onUp);
  };
  root.addEventListener("pointermove", onMove);
  root.addEventListener("pointerup", onUp);
}

function onLanePointerDown(event: PointerEvent) {
  const lane = event.currentTarget as HTMLElement;
  const rect = lane.getBoundingClientRect();
  emit("update:playhead", Math.max(0, Math.round((event.clientX - rect.left) / props.pixelsPerFrame)));
  if (props.pointerMode !== "marquee") {
    emit("update:selectedClipIds", []);
    return;
  }
  // 框选多选：在空轨道处拖框，Ctrl/⌘ 或 Shift 加选。
  const originX = event.clientX;
  const originY = event.clientY;
  const additive = event.ctrlKey || event.metaKey || event.shiftKey;
  const base = additive ? [...props.selectedClipIds] : [];
  const onMove = (move: PointerEvent) => {
    const left = Math.min(originX, move.clientX);
    const top = Math.min(originY, move.clientY);
    const right = Math.max(originX, move.clientX);
    const bottom = Math.max(originY, move.clientY);
    const hit = props.clips.filter(clip => {
      const node = document.querySelector(`[data-clip-id="${clip.id}"]`);
      if (!node) return false;
      const box = node.getBoundingClientRect();
      return box.right >= left && box.left <= right && box.bottom >= top && box.top <= bottom;
    }).map(clip => clip.id);
    emit("update:selectedClipIds", [...new Set([...base, ...hit])]);
  };
  const onUp = () => {
    document.removeEventListener("pointermove", onMove);
    document.removeEventListener("pointerup", onUp);
  };
  document.addEventListener("pointermove", onMove);
  document.addEventListener("pointerup", onUp);
}

/** 跟随鼠标预览：鼠标扫过片段时把预览画面定到对应位置。 */
function onLanePointerMove(event: PointerEvent) {
  const target = event.target as HTMLElement;
  const clipNode = target.closest("[data-clip-id]") as HTMLElement | null;
  if (!clipNode) return;
  const clipId = clipNode.dataset.clipId ?? "";
  const clip = props.clips.find(item => item.id === clipId);
  if (!clip) return;
  const lane = clipNode.closest(".trackLane") as HTMLElement | null;
  if (!lane) return;
  const rect = lane.getBoundingClientRect();
  const frame = Math.round((event.clientX - rect.left) / props.pixelsPerFrame);
  emit("scrub", { clipId, offsetFrame: Math.max(0, Math.min(clip.duration - 1, frame - clip.start)) });
}

type DragMode = "move" | "trimLeft" | "trimRight";

function onClipPointerDown(event: PointerEvent, clip: TimelineClip, mode: DragMode = "move") {
  if (event.button !== 0) return;
  const track = tracks.value.find(item => item.id === clip.trackId);
  if (track?.locked) return;
  const lane = (event.currentTarget as HTMLElement).closest(".trackLane") as HTMLElement | null;
  if (!lane) return;

  if (!props.selectedClipIds.includes(clip.id)) emit("update:selectedClipIds", [clip.id]);

  const originX = event.clientX;
  const origin = { start: clip.start, duration: clip.duration, trimStart: clip.trimStart, trackId: clip.trackId };
  (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
  emit("gestureStart");

  const onMove = (move: PointerEvent) => {
    const deltaFrames = Math.round((move.clientX - originX) / props.pixelsPerFrame);
    if (mode === "move") {
      const raw = Math.max(0, origin.start + deltaFrames);
      const snapped = props.snapEnabled
        ? snapStart(raw, props.clips, props.playhead, props.pixelsPerFrame, 10, clip.id, move.altKey)
        : { start: raw, snapped: null };
      let targetTrackId = origin.trackId;
      const laneUnder = document.elementFromPoint(move.clientX, move.clientY)?.closest(".trackLane") as HTMLElement | null;
      if (laneUnder) {
        const row = laneUnder.closest(".trackRow") as HTMLElement | null;
        const id = row?.dataset.trackId ?? "";
        const candidate = tracks.value.find(item => item.id === id);
        if (candidate && !candidate.locked) {
          targetTrackId = id;
          dropTrackId.value = id;
        }
      }
      emit("moveClip", { id: clip.id, trackId: targetTrackId, start: snapped.start });
      return;
    }
    if (mode === "trimLeft") {
      const raw = Math.max(0, origin.start + deltaFrames);
      const snapped = props.snapEnabled
        ? snapStart(raw, props.clips, props.playhead, props.pixelsPerFrame, 10, clip.id, move.altKey)
        : { start: raw, snapped: null };
      const newStart = Math.min(snapped.start, origin.start + origin.duration - 1);
      const shift = newStart - origin.start;
      emit("trimClip", {
        id: clip.id,
        trackId: origin.trackId,
        start: newStart,
        duration: origin.duration - shift,
        trimStart: Math.max(0, origin.trimStart + shift / props.fps),
      });
      return;
    }
    const rawEnd = Math.max(origin.start + 1, origin.start + origin.duration + deltaFrames);
    const snapped = props.snapEnabled
      ? snapStart(rawEnd, props.clips, props.playhead, props.pixelsPerFrame, 10, clip.id, move.altKey)
      : { start: rawEnd, snapped: null };
    emit("trimClip", {
      id: clip.id,
      trackId: origin.trackId,
      start: origin.start,
      duration: Math.max(1, snapped.start - origin.start),
      trimStart: origin.trimStart,
    });
  };

  const onUp = () => {
    dropTrackId.value = "";
    document.removeEventListener("pointermove", onMove);
    document.removeEventListener("pointerup", onUp);
    emit("gestureEnd");
  };

  document.addEventListener("pointermove", onMove);
  document.addEventListener("pointerup", onUp);
}

/** 从媒体池拖素材到轨道：在落点插入片段。 */
function onDrop(event: DragEvent) {
  const raw = event.dataTransfer?.getData("application/x-toonflow-timeline-media");
  if (!raw) return;
  let payload: { shotId?: string; mediaPath: string; mediaType: string; label: string; durationSec: number };
  try {
    payload = JSON.parse(raw);
  } catch {
    return;
  }
  const lane = event.currentTarget as HTMLElement;
  const rect = lane.getBoundingClientRect();
  const frame = Math.max(0, Math.round((event.clientX - rect.left) / props.pixelsPerFrame));
  const row = lane.closest(".trackRow") as HTMLElement | null;
  emit("dropMedia", { ...payload, frame, trackId: row?.dataset.trackId ?? tracks.value[0]?.id ?? "" });
}
</script>

<style scoped>
.timelineTracks {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
}

.trackScroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  background: var(--el-fill-color-lighter);
}

.trackCanvas {
  position: relative;
  min-width: 100%;
}

.rulerRow,
.trackRow {
  display: flex;
  align-items: stretch;
}

.trackHead {
  position: sticky;
  left: 0;
  z-index: 3;
  flex: none;
  width: var(--trackHeadWidth, 132px);
  padding: 6px 10px;
  background: var(--el-bg-color);
  border-right: 1px solid var(--el-border-color-lighter);
  border-bottom: 1px solid var(--el-border-color-lighter);
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
}

.rulerHead {
  flex-direction: row;
  align-items: center;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.trackName {
  font-size: 12px;
  color: var(--el-text-color-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trackFlags {
  display: flex;
  gap: 4px;
}

.trackFlag {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 3px;
  background: transparent;
  color: var(--el-text-color-secondary);
  font-size: 11px;
  padding: 0 4px;
  cursor: pointer;
}

.trackFlag[aria-pressed="true"] {
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
}

.rulerLane,
.trackLane {
  position: relative;
  flex: none;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.rulerLane {
  height: 24px;
  cursor: ew-resize;
  touch-action: none;
  background: var(--el-bg-color);
}

.rulerTick {
  position: absolute;
  top: 0;
  height: 100%;
  padding-left: 3px;
  border-left: 1px solid var(--el-border-color-lighter);
  font-size: 10px;
  line-height: 24px;
  color: var(--el-text-color-placeholder);
  pointer-events: none;
  white-space: nowrap;
}

.rulerTick.major {
  border-left-color: var(--el-border-color);
  color: var(--el-text-color-secondary);
}

.trackLane {
  /* 片段卡高 68px（洋子口径），缩略图帧带才有地方铺。 */
  min-height: 80px;
  background: var(--el-bg-color);
}

.trackLane.dropTarget {
  background: var(--el-color-primary-light-9);
}

.clipBlock {
  position: absolute;
  top: 6px;
  bottom: 6px;
  border-radius: 6px;
  border: 1px solid var(--el-color-primary);
  background: var(--el-color-primary-light-8);
  color: var(--el-text-color-primary);
  overflow: hidden;
  cursor: grab;
  user-select: none;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 3px;
  padding: 4px 8px;
  font-size: 11px;
}

.clipBlock.selected {
  border-width: 2px;
  box-shadow: 0 0 0 1px var(--el-color-primary);
}

.clipBlock.muted {
  opacity: 0.5;
}

/** 缩略图帧带铺满整张卡，上面压一层暗色渐变，标题才看得清（洋子口径）。 */
.clipFrames {
  opacity: 0.65;
  position: absolute;
  inset: 0;
}

.clipFrames::after {
  content: "";
  background: linear-gradient(90deg, rgba(9, 20, 35, 0.92) 0%, rgba(9, 20, 35, 0.55) 55%, rgba(9, 20, 35, 0.3) 100%);
  position: absolute;
  inset: 0;
}

.clipTitle,
.clipMeta {
  position: relative;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  pointer-events: none;
}

.clipTitle {
  font-size: 12px;
  font-weight: 600;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.6);
}

.clipMeta {
  font-size: 10px;
  color: #b5cbe5;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.6);
}

.clipTrim {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 6px;
  cursor: ew-resize;
  z-index: 2;
}

.clipTrimLeft {
  left: 0;
}

.clipTrimRight {
  right: 0;
}

/**
 * 播放指针：挂在画布上、贯穿标尺与所有轨道。
 * 抓手是倒五边形（上宽下尖），可以直接按住拖动（洋子口径）。
 */
.playhead {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  margin-left: -1px;
  background: #ffd16d;
  box-shadow: 0 0 6px rgba(255, 209, 109, 0.55);
  z-index: 5;
  pointer-events: none;
}

.playheadGrip {
  clip-path: polygon(0 0, 100% 0, 100% 62%, 50% 100%, 0 62%);
  cursor: ew-resize;
  pointer-events: auto;
  touch-action: none;
  background: #ffd16d;
  border: 0;
  width: 18px;
  height: 22px;
  padding: 0;
  position: absolute;
  top: 0;
  left: -8px;
}
</style>
