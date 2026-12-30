<template>
  <section class="timelineEditor">
    <header class="timelineToolbar">
      <div class="toolbarGroup">
        <el-button size="small" :loading="loading" @click="loadPlan">刷新工程</el-button>
        <el-button size="small" type="primary" :loading="saving" @click="savePlanNow">保存剪辑工程</el-button>
        <el-button size="small" :loading="exporting" @click="exportProject">导出工程</el-button>
        <span class="saveState">{{ dirty ? "有待保存修改" : "已保存" }}</span>
      </div>
      <div class="toolbarGroup">
        <el-button size="small" :disabled="!undoStack.length" @click="undo">撤销</el-button>
        <el-button size="small" :disabled="!redoStack.length" @click="redo">重做</el-button>
        <span class="revisionTag">{{ plan.revision ? `rev ${plan.revision.slice(0, 8)}` : "尚未保存" }}</span>
      </div>
    </header>

    <p v-if="message" class="timelineMessage">{{ message }}</p>

    <div ref="bodyRef" class="timelineBody">
      <aside class="timelineSide" :style="{ width: `${sideWidth}px` }">
        <el-tabs v-model="sideTab" class="sideTabs">
          <el-tab-pane label="媒体池" name="media">
            <mediaPoolPanel
              :directory="directory"
              :model-value="plan.clips"
              :active="sideTab === 'media'"
              @add-to-timeline="onMediaAdded"
              @import-files="onImportFiles" />
          </el-tab-pane>
          <el-tab-pane label="镜头表" name="shots">
            <timelineShotList
              :directory="directory"
              :project-id="projectId"
              :operator="operator"
              :active="sideTab === 'shots'"
              @add-to-timeline="onMediaAdded" />
          </el-tab-pane>
        </el-tabs>
      </aside>

      <!-- 侧栏把手：左右拖动调宽；方向键微调；双击恢复默认宽度 -->
      <div
        class="sideResizer"
        role="separator"
        aria-orientation="vertical"
        :aria-valuenow="sideWidth"
        :aria-valuemin="sideWidthMin"
        :aria-valuemax="sideWidthMax"
        tabindex="0"
        title="左右拖动调宽；方向键微调；双击恢复默认宽度"
        @pointerdown="onResizerPointerDown"
        @keydown="onResizerKeyDown"
        @dblclick="resetSideWidth"></div>

      <section class="timelineStage">
        <div class="stageTop">
          <div class="previewPane">
            <div class="previewHead">
              <span class="previewLabel">多轨同步预览</span>
              <span class="previewMode">{{ previewModeText }}</span>
            </div>
            <div class="previewScreen">
              <video
                ref="previewVideoRef"
                class="previewVideo"
                v-show="!!activeVideoClip"
                playsinline
                muted
                @error="previewError = '视频无法预览：素材可能不支持当前浏览器解码'"></video>
              <audio ref="previewAudioRef" class="previewAudio"></audio>
              <p v-if="!activeVideoClip" class="previewEmpty">
                当前时间没有画面；音频轨仍可播放
              </p>
              <p v-if="previewError" class="previewError">{{ previewError }}</p>
            </div>
          </div>
          <clipInspector
            :clip="selectedClip"
            :tracks="plan.tracks"
            :fps="plan.format.fps"
            @patch="onClipPatch" />
        </div>

        <div class="transport">
          <div class="transportRow">
            <el-button size="small" text @click="addSubtitleLane">＋字幕轨</el-button>
            <el-button size="small" text :disabled="!selectedClip" @click="addSubtitleCue">＋字幕</el-button>
            <el-button size="small" text @click="toggleSubtitleVisible">
              {{ subtitleVisible ? "隐藏字幕" : "显示字幕" }}
            </el-button>
            <el-button
              size="small"
              text
              :type="pointerMode === 'marquee' ? 'primary' : undefined"
              @click="pointerMode = 'marquee'">框选多选</el-button>
            <el-button
              size="small"
              text
              :type="pointerMode === 'cut' ? 'primary' : undefined"
              @click="pointerMode = 'cut'">剪刀</el-button>
            <el-button size="small" text @click="pointerMode = 'select'">选择</el-button>
            <el-button size="small" type="primary" @click="togglePlay">
              {{ playing ? "⏸ 暂停" : "▶ 播放" }}
            </el-button>
            <span class="timecode">{{ formatTimecode(playhead, plan.format.fps) }}</span>
            <el-checkbox v-model="snapEnabled" size="small">自动吸附</el-checkbox>
          </div>
          <div class="transportRow">
            <el-button size="small" text @click="splitAtPlayhead">在播放头分割</el-button>
            <el-button size="small" text :disabled="!selectedClipIds.length" @click="removeSelected">移出片段</el-button>
            <el-button size="small" text @click="compactSelectedTrack">紧凑无缝对齐</el-button>
            <el-button size="small" text :disabled="!plan.shots.length" @click="arrangeByShotOrder">
              按镜序排入 V1
            </el-button>
            <el-button size="small" text :disabled="plan.tracks.length >= 32" @click="addVideoTrack">
              ＋视频轨
            </el-button>
            <el-button size="small" text :disabled="plan.tracks.length >= 32" @click="addAudioTrack">
              ＋音频 / BGM 轨
            </el-button>
            <span class="zoomGroup">
              <span class="zoomLabel">缩放</span>
              <el-slider v-model="pixelsPerFrame" :min="1" :max="24" :step="1" class="zoomSlider" />
            </span>
          </div>
        </div>

        <div class="tracksPane">
          <timelineTracks
            :clips="plan.clips"
            :tracks="plan.tracks"
            :shots="shotSources"
            :directory="directory"
            :fps="plan.format.fps"
            :playhead="playhead"
            :pixels-per-frame="pixelsPerFrame"
            :selected-clip-ids="selectedClipIds"
            :snap-enabled="snapEnabled"
            :pointer-mode="pointerMode"
            @update:selected-clip-ids="selectedClipIds = $event"
            @update:playhead="playhead = $event"
            @move-clip="onMoveClip"
            @trim-clip="onTrimClip"
            @gesture-start="onGestureStart"
            @gesture-end="onGestureEnd"
            @toggle-track-lock="onToggleTrackLock"
            @toggle-track-mute="onToggleTrackMute"
            @drop-media="onDropMedia"
            @scrub="onScrub" />
        </div>

        <div v-if="plan.subtitles.cues.length" class="subtitlePane">
          <span
            v-for="cue in plan.subtitles.cues"
            :key="cue.id"
            class="subtitleChip"
            :class="{ active: cue.start <= playhead && cue.end > playhead }">
            {{ cue.chinese || cue.original }}
          </span>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import axios from "axios";
import useWorkspaceFiles from "@/lib/workspaceFiles";
import mediaPoolPanel from "./mediaPoolPanel.vue";
import timelineShotList from "./timelineShotList.vue";
import timelineTracks from "./timelineTracks.vue";
import clipInspector from "./clipInspector.vue";
import {
  addTrack,
  clipEnd,
  compactTrack,
  createPlan,
  formatTimecode,
  mainTrackId,
  normalizePlan,
  planSnapshot,
  removeTrack,
  resolveOverlaps,
  restoreSnapshot,
  splitClip,
  undoStackLimit,
  type TimelineClip,
  type TimelinePlan,
  type TimelineTrackType,
  type ShotSource,
} from "./timelinePlan";
import { projectPlanPath, ensureProjectDirectory, mediaPoolDirectory } from "./timelineMedia";

const props = defineProps<{
  directory: string;
  projectId?: string;
  operator?: string;
}>();

const plan = ref<TimelinePlan>(createPlan());
/** 镜头表（画布派生的镜头）：片段卡靠它把成片路径对回镜头标题。 */
const shotSources = ref<ShotSource[]>([]);
const undoStack = ref<string[]>([]);
const redoStack = ref<string[]>([]);
const pendingSnapshot = ref("");
const dirty = ref(false);
const saving = ref(false);
const loading = ref(false);
const exporting = ref(false);
const message = ref("");
const sideTab = ref("media");
/* 侧栏宽度：可向右拉伸（媒体池/镜头表卡片越多越需要），按项目目录记住。 */
const bodyRef = ref<HTMLElement>();
const sideWidthMin = 320;
const sideWidthDefault = 380;
const sideWidth = ref(sideWidthDefault);
/**
 * 上限跟着容器走：舞台区（预览 + 片段检查器）至少留 640px，
 * 侧栏最多占剩下的部分 ⇒ 拉宽侧栏不会把预览挤没。
 */
const stageMinWidth = 640;
const bodyWidth = ref(0);
const sideWidthMax = computed(() => {
  const total = bodyWidth.value;
  return total > 0 ? Math.max(sideWidthMin, total - stageMinWidth) : 1200;
});
const playhead = ref(0);
const selectedClipIds = ref<string[]>([]);
const pixelsPerFrame = ref(4);
const snapEnabled = ref(true);
const pointerMode = ref<"select" | "marquee" | "cut">("select");
const playing = ref(false);
const subtitleVisible = ref(true);
const previewError = ref("");
const previewVideoRef = ref<HTMLVideoElement>();
const previewAudioRef = ref<HTMLAudioElement>();

let autosaveTimer: ReturnType<typeof setTimeout> | undefined;
let rafId = 0;
let bodyObserver: ResizeObserver | undefined;
let lastTick = 0;
const mediaUrls = new Map<string, { url: Promise<string>; release: () => void }>();

const selectedClip = computed(() => {
  if (selectedClipIds.value.length !== 1) return null;
  return plan.value.clips.find(clip => clip.id === selectedClipIds.value[0]) ?? null;
});

const activeVideoClip = computed(() => {
  const frame = playhead.value;
  const track = plan.value.tracks.find(item => item.id === mainTrackId);
  if (!track || track.muted) return null;
  return plan.value.clips.find(clip =>
    clip.trackId === mainTrackId && clip.start <= frame && clipEnd(clip) > frame) ?? null;
});

const activeAudioClip = computed(() => {
  const frame = playhead.value;
  const audioTrackIds = new Set(plan.value.tracks.filter(item => item.type === "audio" && !item.muted).map(item => item.id));
  return plan.value.clips.find(clip =>
    audioTrackIds.has(clip.trackId) && !clip.muted && clip.start <= frame && clipEnd(clip) > frame) ?? null;
});

const previewModeText = computed(() => {
  if (pointerMode.value === "marquee") return "框选多选";
  if (pointerMode.value === "cut") return "剪刀（点击片段在播放头处切开）";
  return "自由点击拖拽";
});

/* ------------------------------------------------------------------ 工程读写 */

/**
 * 读镜头表（画布派生的镜头）。
 * 片段卡显示镜头标题靠它把成片路径对回镜头 —— 读不到不影响剪辑，只是标题退回素材名。
 */
async function loadShotSources() {
  try {
    const { data } = await axios.post("/api/workspaces/shots", { directory: props.directory });
    shotSources.value = (data?.data?.shots ?? []).map((shot: Partial<ShotSource>) => ({
      id: String(shot.id ?? ""),
      label: String(shot.label ?? ""),
      imagePath: String(shot.imagePath ?? ""),
      videoPath: String(shot.videoPath ?? ""),
    }));
  } catch {
    shotSources.value = [];
  }
}

async function loadPlan() {
  loading.value = true;
  try {
    const files = useWorkspaceFiles(props.directory);
    try {
      plan.value = normalizePlan(await files.readJson(projectPlanPath));
      message.value = "已载入剪辑工程。";
    } catch {
      plan.value = createPlan();
      message.value = "还没有剪辑工程，已新建空工程。";
    }
    undoStack.value = [];
    redoStack.value = [];
    dirty.value = false;
    void loadShotSources();
  } finally {
    loading.value = false;
  }
}

function scheduleAutosave() {
  clearTimeout(autosaveTimer);
  autosaveTimer = setTimeout(() => { void savePlanNow(); }, 650);
}

async function savePlanNow() {
  if (saving.value) return;
  saving.value = true;
  try {
    const files = useWorkspaceFiles(props.directory);
    plan.value.updatedAt = new Date().toISOString();
    plan.value.revision = `${Date.now().toString(16)}`;
    // 写入前先确保工程目录存在（工作区写接口不会自动建父目录）。
    await ensureProjectDirectory(files);
    await files.writeJson(projectPlanPath, plan.value);
    dirty.value = false;
  } catch (err) {
    message.value = `保存失败：${err instanceof Error ? err.message : String(err)}`;
  } finally {
    saving.value = false;
  }
}

/** 所有编辑都走这里：先压撤销栈，再改，再标脏并防抖自动保存。 */
function commit(mutate: (current: TimelinePlan) => TimelinePlan) {
  undoStack.value = [...undoStack.value, planSnapshot(plan.value)].slice(-undoStackLimit);
  redoStack.value = [];
  plan.value = mutate(plan.value);
  dirty.value = true;
  scheduleAutosave();
}

/** 拖拽过程中不压栈；手势结束时只压一次。 */
function onGestureStart() {
  pendingSnapshot.value = planSnapshot(plan.value);
}

function onGestureEnd() {
  if (!pendingSnapshot.value) return;
  if (pendingSnapshot.value === planSnapshot(plan.value)) {
    pendingSnapshot.value = "";
    return;
  }
  undoStack.value = [...undoStack.value, pendingSnapshot.value].slice(-undoStackLimit);
  redoStack.value = [];
  pendingSnapshot.value = "";
  dirty.value = true;
  scheduleAutosave();
}

function undo() {
  const snapshot = undoStack.value.pop();
  if (!snapshot) return;
  redoStack.value.push(planSnapshot(plan.value));
  plan.value = restoreSnapshot(plan.value, snapshot);
  dirty.value = true;
  scheduleAutosave();
}

function redo() {
  const snapshot = redoStack.value.pop();
  if (!snapshot) return;
  undoStack.value.push(planSnapshot(plan.value));
  plan.value = restoreSnapshot(plan.value, snapshot);
  dirty.value = true;
  scheduleAutosave();
}

/* ------------------------------------------------------------------ 片段编辑 */

function onMoveClip(payload: { id: string; trackId: string; start: number }) {
  plan.value = {
    ...plan.value,
    clips: resolveOverlaps(
      plan.value.clips.map(clip => clip.id === payload.id ? { ...clip, trackId: payload.trackId, start: payload.start } : clip),
      payload.trackId,
      payload.id,
      plan.value.format.fps,
    ),
  };
}

function onTrimClip(payload: { id: string; trackId: string; start: number; duration: number; trimStart: number }) {
  plan.value = {
    ...plan.value,
    clips: plan.value.clips.map(clip => clip.id === payload.id ? { ...clip, ...payload } : clip),
  };
}

function onClipPatch(patch: Partial<TimelineClip>) {
  const id = selectedClipIds.value[0];
  if (!id) return;
  commit(current => ({
    ...current,
    clips: current.clips.map(clip => clip.id === id ? { ...clip, ...patch } : clip),
  }));
}

function removeSelected() {
  const ids = new Set(selectedClipIds.value);
  if (!ids.size) return;
  commit(current => ({ ...current, clips: current.clips.filter(clip => !ids.has(clip.id)) }));
  selectedClipIds.value = [];
}

function splitAtPlayhead() {
  const frame = playhead.value;
  // 分割只作用在**选中的片段**上；没选中时只切主画面轨（video1）上播放头处的片段 ——
  // 否则同一刻压在播放头下的 BGM 会被连带切开（洋子的剪刀作用于当前编辑对象）。
  const selected = plan.value.clips.filter(clip => selectedClipIds.value.includes(clip.id));
  const targets = selected.length
    ? selected
    : plan.value.clips.filter(clip =>
        clip.trackId === mainTrackId && clip.start <= frame && clipEnd(clip) > frame);
  if (!targets.length) {
    ElMessage.warning("播放头下没有可分割的片段。");
    return;
  }
  commit(current => {
    const clips = [...current.clips];
    for (const clip of targets) {
      const result = splitClip(clip, frame);
      if (!result) continue;
      const index = clips.findIndex(item => item.id === clip.id);
      if (index < 0) continue;
      clips.splice(index, 1, result[0], result[1]);
    }
    return { ...current, clips };
  });
}

function compactSelectedTrack() {
  const trackId = selectedClip.value?.trackId ?? mainTrackId;
  commit(current => ({ ...current, clips: compactTrack(current.clips, trackId) }));
}

function arrangeByShotOrder() {
  const ordered = [...plan.value.shots].sort((left, right) => left.ordinal - right.ordinal);
  if (!ordered.length) {
    ElMessage.warning("还没有采用任何镜头，无法按镜序排列。");
    return;
  }
  ElMessageBox.confirm(
    `将按镜序重新排列 V1 画面轨（${ordered.length} 镜）。其它视频轨、BGM 与原素材都会保留，但 V1 上的人工剪辑会被覆盖。`,
    "按镜序排入 V1",
    { type: "warning", confirmButtonText: "确定排列", cancelButtonText: "取消" },
  ).then(() => {
    commit(current => {
      const others = current.clips.filter(clip => clip.trackId !== mainTrackId);
      const main = ordered
        .map((shot, index) => {
          const duration = Math.max(1, Math.round(shot.durationSec * current.format.fps));
          return {
            id: `shot-${shot.id}`,
            shotId: shot.id,
            trackId: mainTrackId,
            start: index,
            mediaPath: shot.mediaPath,
            mediaType: shot.mediaType,
            label: shot.label || shot.id,
            trimStart: 0,
            duration,
            muted: false,
            volume: 1,
            color: "",
          } as TimelineClip;
        })
        .reduce((acc, clip) => {
          const previous = acc[acc.length - 1];
          if (previous) clip.start = previous.start + previous.duration;
          acc.push(clip);
          return acc;
        }, [] as TimelineClip[]);
      return { ...current, clips: [...others, ...main] };
    });
  }).catch(() => { /* 用户取消：不排列 */ });
}

/* ------------------------------------------------------------------ 轨道 */

function addVideoTrack() {
  const track = addTrack(plan.value.tracks, "video");
  if (!track) {
    ElMessage.warning("最多 32 条轨道，请先整理空轨。");
    return;
  }
  commit(current => ({ ...current, tracks: [...current.tracks, track] }));
}

function addAudioTrack() {
  const track = addTrack(plan.value.tracks, "audio");
  if (!track) {
    ElMessage.warning("最多 32 条轨道，请先整理空轨。");
    return;
  }
  commit(current => ({ ...current, tracks: [...current.tracks, track] }));
}

function onToggleTrackLock(trackId: string) {
  commit(current => ({
    ...current,
    tracks: current.tracks.map(track => track.id === trackId ? { ...track, locked: !track.locked } : track),
  }));
}

function onToggleTrackMute(trackId: string) {
  commit(current => ({
    ...current,
    tracks: current.tracks.map(track => track.id === trackId ? { ...track, muted: !track.muted } : track),
  }));
}

function removeTrackById(trackId: string) {
  const track = plan.value.tracks.find(item => item.id === trackId);
  if (!track) return;
  ElMessageBox.confirm(
    `此轨道上有片段。删除轨道只会把片段从时间线移走，**原素材全部保留**。`,
    `删除轨道 · ${track.name}`,
    {
      type: "warning",
      distinguishCancelAndClose: true,
      confirmButtonText: "归位到 V1 画面",
      cancelButtonText: "一并移出",
      showCancelButton: true,
    },
  ).then(() => {
    commit(current => {
      const result = removeTrack(current.clips, current.tracks, trackId, true);
      return { ...current, clips: result.clips, tracks: result.tracks };
    });
  }).catch((action: string) => {
    if (action !== "cancel") return;
    commit(current => {
      const result = removeTrack(current.clips, current.tracks, trackId, false);
      return { ...current, clips: result.clips, tracks: result.tracks };
    });
  });
}
void removeTrackById;

/* ------------------------------------------------------------------ 字幕 */

function addSubtitleLane() {
  commit(current => {
    const laneId = `subtitle-${current.subtitles.lanes.length + 1}`;
    return {
      ...current,
      subtitles: { ...current.subtitles, lanes: [...current.subtitles.lanes, { id: laneId, name: `字幕轨 ${current.subtitles.lanes.length + 1}` }] },
    };
  });
}

function addSubtitleCue() {
  const frame = playhead.value;
  commit(current => ({
    ...current,
    subtitles: {
      ...current.subtitles,
      cues: [
        ...current.subtitles.cues,
        {
          id: `cue-${Date.now().toString(36)}`,
          start: frame,
          end: frame + Math.round(current.format.fps * 2),
          chinese: "",
          original: "",
          laneId: current.subtitles.lanes[0]?.id ?? "subtitle-1",
        },
      ],
    },
  }));
}

function toggleSubtitleVisible() {
  subtitleVisible.value = !subtitleVisible.value;
}

/* ------------------------------------------------------------------ 媒体接入 */

function onMediaAdded(payload: { shotId?: string; mediaPath: string; mediaType: string; label: string; durationSec: number }) {
  const fps = plan.value.format.fps;
  const duration = Math.max(1, Math.round((payload.durationSec || 5) * fps));
  const trackId = payload.mediaType === "audio"
    ? plan.value.tracks.find(track => track.type === "audio")?.id ?? ensureAudioTrack()
    : mainTrackId;
  const clip: TimelineClip = {
    id: `clip-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
    shotId: payload.shotId ?? "",
    trackId,
    start: trackEndOf(trackId),
    mediaPath: payload.mediaPath,
    mediaType: payload.mediaType === "audio" || payload.mediaType === "image" ? payload.mediaType : "video",
    label: payload.label,
    trimStart: 0,
    duration,
    muted: false,
    volume: 1,
    color: "",
  };
  commit(current => ({ ...current, clips: [...current.clips, clip] }));
  selectedClipIds.value = [clip.id];
  if (!payload.durationSec) {
    message.value = "暂时无法读取素材时长，先按 5 秒加入；可在片段右侧调整，导出前会校验真实长度。";
  }
}

function ensureAudioTrack(): string {
  const track = addTrack(plan.value.tracks, "audio");
  if (!track) return mainTrackId;
  plan.value = { ...plan.value, tracks: [...plan.value.tracks, track] };
  return track.id;
}

function trackEndOf(trackId: string): number {
  return plan.value.clips
    .filter(clip => clip.trackId === trackId)
    .reduce((max, clip) => Math.max(max, clipEnd(clip)), 0);
}

function onDropMedia(payload: { shotId?: string; mediaPath: string; mediaType: string; label: string; durationSec: number; frame: number; trackId: string }) {
  const fps = plan.value.format.fps;
  const duration = Math.max(1, Math.round((payload.durationSec || 5) * fps));
  const clip: TimelineClip = {
    id: `clip-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
    shotId: payload.shotId ?? "",
    trackId: payload.trackId || mainTrackId,
    start: payload.frame,
    mediaPath: payload.mediaPath,
    mediaType: payload.mediaType === "audio" || payload.mediaType === "image" ? payload.mediaType : "video",
    label: payload.label,
    trimStart: 0,
    duration,
    muted: false,
    volume: 1,
    color: "",
  };
  commit(current => ({ ...current, clips: [...current.clips, clip] }));
  selectedClipIds.value = [clip.id];
}

async function onImportFiles(files: File[]) {
  if (!files.length) return;
  message.value = `正在导入 ${files.length} 个文件……`;
  const imported: { mediaPath: string; mediaType: string; label: string; durationSec: number }[] = [];
  for (const file of files) {
    try {
      const entry = await importMediaFile(file);
      imported.push(entry);
    } catch (err) {
      message.value = `导入失败：${err instanceof Error ? err.message : String(err)}`;
    }
  }
  for (const entry of imported) onMediaAdded(entry);
  message.value = imported.length ? `已导入 ${imported.length} 个文件到媒体池。` : "没有导入任何文件。";
}

/** 分块上传到项目媒体池（与洋子一致：8MB 一块）。 */
async function importMediaFile(file: File): Promise<{ mediaPath: string; mediaType: string; label: string; durationSec: number }> {
  const files = useWorkspaceFiles(props.directory);
  const safeName = file.name.replace(/[\\/<>:"|?*\x00-\x1f]/g, "_").slice(-150);
  const mediaPath = `剪辑工程/媒体池/${Date.now().toString(36)}-${safeName}`;
  // 媒体池目录要先建出来（工作区写接口不会自动建父目录）。
  await ensureProjectDirectory(files);
  try {
    await files.mkdir(mediaPoolDirectory);
  } catch {
    // 目录已存在时 mkdir 会报冲突，忽略即可。
  }
  const chunkSize = 8 * 1024 * 1024;
  for (let offset = 0; offset < file.size; offset += chunkSize) {
    const chunk = file.slice(offset, Math.min(file.size, offset + chunkSize));
    await axios.put("/api/workspaces/media/importChunk", chunk, {
      params: { directory: props.directory, path: mediaPath, offset, size: file.size },
      headers: { "Content-Type": "application/octet-stream" },
    });
  }
  const probe = await axios.post("/api/workspaces/media/probe", { directory: props.directory, paths: [mediaPath] });
  const result = probe.data?.data?.results?.[0];
  return {
    mediaPath,
    mediaType: result?.kind ?? "video",
    label: safeName,
    durationSec: Number(result?.durationSec ?? 0),
  };
}

/* ------------------------------------------------------------------ 预览 */

async function mediaUrl(clip: TimelineClip): Promise<string> {
  const existing = mediaUrls.get(clip.id);
  if (existing) return existing.url;
  const files = useWorkspaceFiles(props.directory);
  const entry = files.acquireUrl(clip.mediaPath, clip.mediaType === "audio" ? "audio/mpeg" : "video/mp4");
  mediaUrls.set(clip.id, entry);
  return entry.url;
}

watch(activeVideoClip, async clip => {
  previewError.value = "";
  const element = previewVideoRef.value;
  if (!element) return;
  if (!clip) {
    element.pause();
    element.removeAttribute("src");
    return;
  }
  const url = await mediaUrl(clip);
  if (element.src !== url) element.src = url;
});

watch(activeAudioClip, async clip => {
  const element = previewAudioRef.value;
  if (!element) return;
  if (!clip) {
    element.pause();
    element.removeAttribute("src");
    return;
  }
  const url = await mediaUrl(clip);
  if (element.src !== url) element.src = url;
  element.volume = Math.max(0, Math.min(1, clip.volume));
});

/** 跟随鼠标预览：鼠标扫过片段时把预览画面定到对应位置。 */
async function onScrub(payload: { clipId: string; offsetFrame: number }) {
  const clip = plan.value.clips.find(item => item.id === payload.clipId);
  const element = previewVideoRef.value;
  if (!clip || !element || clip.mediaType === "audio") return;
  const url = await mediaUrl(clip);
  if (element.src !== url) element.src = url;
  const target = clip.trimStart + payload.offsetFrame / plan.value.format.fps;
  if (Number.isFinite(target)) element.currentTime = target;
}

function togglePlay() {
  playing.value = !playing.value;
  if (playing.value) {
    lastTick = performance.now();
    rafId = requestAnimationFrame(tick);
  } else {
    cancelAnimationFrame(rafId);
    previewVideoRef.value?.pause();
    previewAudioRef.value?.pause();
  }
}

function tick(now: number) {
  if (!playing.value) return;
  const delta = (now - lastTick) / 1000;
  lastTick = now;
  playhead.value += delta * plan.value.format.fps;
  // 播到内容末尾就停 —— 洋子的播放头不会无限往前跑。
  const contentEnd = plan.value.clips.reduce((max, clip) => Math.max(max, clipEnd(clip)), 0);
  if (contentEnd > 0 && playhead.value > contentEnd) {
    playhead.value = contentEnd;
    togglePlay();
    return;
  }
  const video = previewVideoRef.value;
  const audio = previewAudioRef.value;
  const vClip = activeVideoClip.value;
  if (video && vClip) {
    const target = vClip.trimStart + (playhead.value - vClip.start) / plan.value.format.fps;
    if (Number.isFinite(target) && Math.abs(video.currentTime - target) > 0.25) video.currentTime = target;
    if (video.paused) void video.play().catch(() => { previewError.value = "请再次点击播放，或检查素材是否能正常解码"; });
  }
  if (audio && activeAudioClip.value) {
    const target = activeAudioClip.value.trimStart + (playhead.value - activeAudioClip.value.start) / plan.value.format.fps;
    if (Number.isFinite(target) && Math.abs(audio.currentTime - target) > 0.25) audio.currentTime = target;
    if (audio.paused) void audio.play().catch(() => { /* 音频自动播放被拦：等用户再点一次播放 */ });
  }
  rafId = requestAnimationFrame(tick);
}

/* ------------------------------------------------------------------ 导出 */

async function exportProject() {
  if (!props.projectId) {
    ElMessage.error("缺少项目标识，无法导出。");
    return;
  }
  exporting.value = true;
  try {
    const { data } = await axios.post("/api/filmBridge/timeline/export", {
      project_id: props.projectId,
      workspace_dir: props.directory,
      plan: plan.value,
    });
    const payload = data?.data ?? {};
    message.value = `已导出：${payload.output_path ?? payload.xml_path ?? "（见成片目录）"}`;
  } catch (err) {
    const body = err instanceof axios.AxiosError ? err.response?.data as { message?: string } | undefined : undefined;
    message.value = `导出失败：${body?.message ?? (err instanceof Error ? err.message : String(err))}`;
  } finally {
    exporting.value = false;
  }
}

/* ---------------------------------------------------------------- 侧栏宽度 */

const sideWidthStorageKey = computed(() => `toonflow.timeline.sideWidth.${props.directory}`);

function persistSideWidth() {
  try {
    localStorage.setItem(sideWidthStorageKey.value, String(sideWidth.value));
  } catch {
    // 存储不可用（隐私模式等）⇒ 只是不记住宽度，不阻断。
  }
}

function restoreSideWidth() {
  try {
    const raw = localStorage.getItem(sideWidthStorageKey.value);
    if (!raw) return;
    const saved = Number(raw);
    if (Number.isFinite(saved) && saved >= sideWidthMin) sideWidth.value = Math.round(saved);
  } catch {
    // 内容损坏 ⇒ 用默认值。
  }
}

function setSideWidth(value: number) {
  const next = Math.round(value);
  if (!Number.isFinite(next)) return;
  sideWidth.value = Math.min(sideWidthMax.value, Math.max(sideWidthMin, next));
  persistSideWidth();
}

/** 拖动把手：按指针横向位移调宽（往右拉 ⇒ 侧栏更宽）。 */
function onResizerPointerDown(event: PointerEvent) {
  event.preventDefault();
  const startX = event.clientX;
  const startWidth = sideWidth.value;
  document.body.style.userSelect = "none";
  document.body.style.cursor = "col-resize";
  // 监听挂在 window 上：指针很快就会移出 8px 的把手，
  // 只在把手上监听会让拖拽在一移出边缘就断掉。
  const onMove = (move: PointerEvent) => setSideWidth(startWidth + (move.clientX - startX));
  const onUp = () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    document.body.style.userSelect = "";
    document.body.style.cursor = "";
  };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onUp);
}

/** 键盘可达：方向键微调（Shift 加速），Home/End 到两端。 */
function onResizerKeyDown(event: KeyboardEvent) {
  const step = event.shiftKey ? 48 : 16;
  if (event.key === "ArrowLeft") setSideWidth(sideWidth.value - step);
  else if (event.key === "ArrowRight") setSideWidth(sideWidth.value + step);
  else if (event.key === "Home") setSideWidth(sideWidthMin);
  else if (event.key === "End") setSideWidth(sideWidthMax.value);
  else return;
  event.preventDefault();
}

/** 双击 ⇒ 恢复默认宽度（与工作台左栏把手一致）。 */
function resetSideWidth() {
  sideWidth.value = sideWidthDefault;
  persistSideWidth();
}

onMounted(() => {
  restoreSideWidth();
  void loadPlan();
  // 容器宽度变了 ⇒ 侧栏上限跟着变（窗口缩放、面板布局变化）。
  if (bodyRef.value && typeof ResizeObserver !== "undefined") {
    bodyObserver = new ResizeObserver(entries => {
      bodyWidth.value = Math.round(entries[0]?.contentRect.width ?? 0);
      // 已保存的宽度超过新上限 ⇒ 夹紧（不静默丢弃用户的意图，而是保证舞台区可用）。
      if (sideWidth.value > sideWidthMax.value) setSideWidth(sideWidthMax.value);
    });
    bodyObserver.observe(bodyRef.value);
  }
});

onBeforeUnmount(() => {
  clearTimeout(autosaveTimer);
  cancelAnimationFrame(rafId);
  bodyObserver?.disconnect();
  bodyObserver = undefined;
  for (const entry of mediaUrls.values()) entry.release();
  mediaUrls.clear();
});
</script>

<style scoped>
.timelineEditor {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  background: var(--el-bg-color);
  overflow: hidden;
}

.timelineToolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  flex: none;
}

.toolbarGroup {
  display: flex;
  align-items: center;
  gap: 8px;
}

.saveState,
.revisionTag {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.timelineMessage {
  margin: 0;
  padding: 6px 12px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  background: var(--el-fill-color-lighter);
  flex: none;
}

.timelineBody {
  flex: 1;
  min-height: 0;
  display: flex;
}

.timelineSide {
  width: 380px;
  flex: none;
  border-right: 1px solid var(--el-border-color-lighter);
  display: flex;
  min-height: 0;
}

/* 侧栏把手：可向右拉伸侧栏（媒体池/镜头表卡片更多列）。 */
.sideResizer {
  flex: none;
  width: 8px;
  margin-left: -4px;
  cursor: col-resize;
  background: transparent;
  position: relative;
  z-index: 2;
  touch-action: none;
}

.sideResizer::after {
  content: "";
  position: absolute;
  inset: 0 3px;
  border-radius: 1px;
  background: var(--el-border-color-lighter);
  transition: background-color 0.15s ease;
}

.sideResizer:hover::after,
.sideResizer:focus-visible::after {
  background: var(--el-color-primary);
}

.sideResizer:focus-visible {
  outline: 2px solid var(--el-color-primary);
  outline-offset: -2px;
}

.sideTabs {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.timelineStage {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.stageTop {
  display: flex;
  border-bottom: 1px solid var(--el-border-color-lighter);
  min-height: 0;
}

.previewPane {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.previewHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 12px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.previewScreen {
  position: relative;
  flex: 1;
  min-height: 200px;
  background: #000;
  display: flex;
  align-items: center;
  justify-content: center;
}

.previewVideo {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.previewAudio {
  display: none;
}

.previewEmpty,
.previewError {
  position: absolute;
  color: #cfd3dc;
  font-size: 13px;
  text-align: center;
  padding: 0 20px;
  margin: 0;
}

.previewError {
  bottom: 10px;
  color: #f89898;
}

.transport {
  flex: none;
  border-bottom: 1px solid var(--el-border-color-lighter);
  padding: 4px 8px;
}

.transportRow {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  min-height: 30px;
}

.timecode {
  font-family: monospace;
  font-size: 12px;
  color: var(--el-text-color-primary);
  margin: 0 8px;
}

.zoomGroup {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}

.zoomLabel {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.zoomSlider {
  width: 120px;
}

.tracksPane {
  flex: 1;
  min-height: 220px;
  display: flex;
}

.subtitlePane {
  flex: none;
  display: flex;
  gap: 6px;
  padding: 6px 12px;
  overflow-x: auto;
  border-top: 1px solid var(--el-border-color-lighter);
}

.subtitleChip {
  flex: none;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 10px;
  background: var(--el-fill-color);
  color: var(--el-text-color-secondary);
  white-space: nowrap;
}

.subtitleChip.active {
  background: var(--el-color-primary-light-8);
  color: var(--el-color-primary);
}
</style>
