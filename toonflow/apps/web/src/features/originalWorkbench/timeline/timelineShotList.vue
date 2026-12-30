<template>
  <div class="shotList">
    <header class="shotHead">
      <div class="shotHeadText">
        <strong>分镜镜头</strong>
        <small>点开一条镜头，看关联资产、改提示词、单独生成</small>
      </div>
      <el-input
        v-model="keyword"
        size="small"
        placeholder="查找镜头或场次"
        clearable
        class="shotSearch" />
    </header>

    <p v-if="error" class="shotError">
      {{ error }}
      <el-button size="small" text @click="load">重试</el-button>
    </p>

    <p v-if="!shots.length && !loading" class="shotEmpty">
      09 完成镜头方案后进入这里，也可以添加或导入镜头表。
    </p>

    <div class="shotGrid">
      <article v-for="shot in visibleShots" :key="shot.id" class="shotTile">
        <div class="tileVisual">
          <img v-if="thumbUrl(shot.imagePath)" class="tileImage" :src="thumbUrl(shot.imagePath)" :alt="shot.label" />
          <span v-else class="tilePending">待生成</span>
        </div>
        <b class="tileCode">{{ String(shot.ordinal).padStart(2, "0") }} · {{ shot.sceneId || "—" }} / {{ shot.id }}</b>
        <em v-if="shot.source === 'shot'" class="tileSource">09 镜头</em>
        <!-- 本镜分镜图（洋子口径：分镜构图依据 —— 这一镜的画面来源，不冒充首帧）。 -->
        <em v-if="shot.storyboard" class="tileStoryboard" :title="`本镜分镜图：${shot.storyboard.label}`">
          分镜图 · {{ shot.storyboard.label.split("｜")[1] || shot.storyboard.label }}
        </em>
        <strong class="tileLabel">{{ shot.label }}</strong>
        <small class="tileMeta">
          {{ shot.duration }}秒 · {{ shot.ratio }} ·
          {{ shot.videoPath ? "✓ 已有视频，旧版保留" : "待生成 / 可导入" }}
        </small>
        <small v-if="shot.missingPrompt" class="tileMissing">缺视频提示词</small>
        <small v-else-if="shot.missingImages.length" class="tileMissing" :title="shot.missingImages.join('、')">
          缺图 · {{ shot.missingImages.join("、") }}
        </small>
        <div class="tileSlots">
          <button
            v-for="slot in shot.slots.slice(0, 6)"
            :key="slot.id"
            class="slotButton"
            :title="slot.label"
            @click="openSlot(shot, slot)">
            <img v-if="thumbUrl(slot.path)" class="slotImage" :src="thumbUrl(slot.path)" :alt="slot.label" />
            <span v-else class="slotPending">待出图</span>
          </button>
          <small class="slotCount">{{ shot.slots.length }}项资产</small>
        </div>
        <div class="tileActions">
          <el-button size="small" text :disabled="!shot.imagePath && !shot.videoPath" @click="addToTimeline(shot)">加入时间线</el-button>
          <el-button size="small" text @click="openShot(shot)">查看 / 修改此镜头</el-button>
        </div>
      </article>
    </div>

    <footer v-if="pageCount > 1" class="shotPager">
      <el-button size="small" text :disabled="page <= 1" @click="page -= 1">上一页</el-button>
      <span class="pageText">{{ page }} / {{ pageCount }} · {{ shots.length }}条镜头</span>
      <el-button size="small" text :disabled="page >= pageCount" @click="page += 1">下一页</el-button>
    </footer>

    <shotDetailDialog
      v-if="activeShot"
      :shot="activeShot"
      :shots="shots"
      :assets="assets"
      :directory="directory"
      @close="activeShot = null"
      @saved="load" />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import axios from "axios";
import useWorkspaceFiles from "@/lib/workspaceFiles";
import shotDetailDialog from "./shotDetailDialog.vue";
import type { TimelineClip } from "./timelinePlan";

type shotSlot = {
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
  imagePath: string;
  slots: shotSlot[];
  videoPath: string;
  missingPrompt: boolean;
  missingImages: string[];
  /** 镜头来源：`board`＝画布分镜图派生；`shot`＝S09 编译出的视频镜头节点。 */
  source?: "board" | "shot";
  /** 本镜分镜图（洋子口径：分镜构图依据，不冒充首帧）。 */
  storyboard?: shotSlot | null;
};

const props = defineProps<{
  directory: string;
  projectId?: string;
  operator?: string;
  active: boolean;
}>();

const emit = defineEmits<{
  addToTimeline: [payload: { mediaPath: string; mediaType: string; label: string; durationSec: number }];
}>();
const shots = ref<shotView[]>([]);
const assets = ref<shotSlot[]>([]);
const loading = ref(false);
const error = ref("");
const keyword = ref("");
const page = ref(1);
const activeShot = ref<shotView | null>(null);

const pageSize = 12;
const thumbUrls = ref<Record<string, string>>({});
const blobUrls: string[] = [];

const filteredShots = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  if (!text) return shots.value;
  return shots.value.filter(shot =>
    [shot.id, shot.label, shot.sceneId].some(field => field.toLowerCase().includes(text)));
});

const visibleShots = computed(() => {
  const total = Math.max(1, Math.ceil(filteredShots.value.length / pageSize));
  if (page.value > total) page.value = total;
  return filteredShots.value.slice((page.value - 1) * pageSize, page.value * pageSize);
});

const pageCount = computed(() => Math.max(1, Math.ceil(filteredShots.value.length / pageSize)));

function thumbUrl(path: string): string {
  if (!path) return "";
  return thumbUrls.value[path] ?? "";
}

function releaseThumbs() {
  for (const url of blobUrls.splice(0)) URL.revokeObjectURL(url);
}

async function loadThumbs(paths: string[]) {
  const files = useWorkspaceFiles(props.directory);
  const next: Record<string, string> = {};
  await Promise.all(paths.filter(Boolean).map(async path => {
    try {
      const buffer = await files.read(path);
      const url = URL.createObjectURL(new Blob([buffer]));
      blobUrls.push(url);
      next[path] = url;
    } catch {
      // 缩略图读不到不影响浏览。
    }
  }));
  thumbUrls.value = next;
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const { data } = await axios.post("/api/workspaces/shots", {
      directory: props.directory,
    });
    shots.value = (data?.data?.shots ?? []) as shotView[];
    assets.value = (data?.data?.assets ?? []) as shotSlot[];
    const paths = shots.value.flatMap(shot => [shot.imagePath, ...shot.slots.map(slot => slot.path)]);
    await loadThumbs(paths);
  } catch (err) {
    error.value = `读取镜头表失败：${err instanceof Error ? err.message : String(err)}`;
  } finally {
    loading.value = false;
  }
}

function openShot(shot: shotView) {
  activeShot.value = shot;
}

function openSlot(shot: shotView, slot: shotSlot) {
  activeShot.value = shot;
}

/**
 * 把这一镜加入时间线剪辑。
 *
 * 优先用**已生成的视频**（S09 镜头节点生成后回写的成片），
 * 没有视频才退回分镜图当占位画面 —— 否则剪辑里只会摆静态图。
 */
function addToTimeline(shot: shotView) {
  if (shot.videoPath) {
    onShotAdopted({
      shotId: shot.id,
      mediaPath: shot.videoPath,
      mediaType: "video",
      label: shot.label,
      durationSec: shot.duration,
    });
    return;
  }
  onShotAdopted({
    shotId: shot.id,
    mediaPath: shot.imagePath,
    mediaType: "image",
    label: shot.label,
    durationSec: shot.duration,
  });
}

function onShotAdopted(payload: { shotId: string; mediaPath: string; mediaType: string; label: string; durationSec: number }) {
  emit("addToTimeline", payload);
}
watch(() => props.active, value => { if (value) void load(); });
onMounted(() => { if (props.active) void load(); });

onBeforeUnmount(() => { releaseThumbs(); });
</script>

<style scoped>
.shotList {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  gap: 8px;
  padding: 8px;
}

.shotHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  /* 侧栏可拉窄 ⇒ 空间不够时搜索框换行，不挤出容器。 */
  flex-wrap: wrap;
}

.shotHeadText {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.shotHeadText strong {
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.shotHeadText small {
  font-size: 11px;
  color: var(--el-text-color-placeholder);
}

.shotSearch {
  width: 150px;
  flex: none;
}

.shotError {
  margin: 0;
  font-size: 12px;
  color: var(--el-color-danger);
}

.shotEmpty {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.8;
}

.shotGrid {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 8px;
  align-content: start;
}

.shotTile {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 6px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  background: var(--el-fill-color-blank);
}

.tileVisual {
  height: 96px;
  background: var(--el-fill-color);
  border-radius: 4px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.tileImage {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.tilePending {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}

.tileCode {
  font-size: 10px;
  color: var(--el-text-color-placeholder);
  font-weight: 400;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tileSource {
  align-self: flex-start;
  padding: 0 5px;
  border: 1px solid var(--el-color-primary-light-5);
  border-radius: 3px;
  font-size: 10px;
  font-style: normal;
  color: var(--el-color-primary);
}

/* 本镜分镜图：与「09 镜头」标签同一行语义，用另一种颜色区分职责（构图依据）。 */
.tileStoryboard {
  align-self: flex-start;
  max-width: 100%;
  padding: 0 5px;
  border: 1px solid var(--el-color-success-light-5);
  border-radius: 3px;
  font-size: 10px;
  font-style: normal;
  color: var(--el-color-success);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tileLabel {
  font-size: 12px;
  color: var(--el-text-color-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tileMeta {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.tileMissing {
  font-size: 11px;
  color: var(--el-color-warning);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tileSlots {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

.slotButton {
  width: 26px;
  height: 26px;
  padding: 0;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 3px;
  overflow: hidden;
  background: var(--el-fill-color);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

.slotImage {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.slotPending {
  font-size: 8px;
  color: var(--el-text-color-placeholder);
}

.slotCount {
  font-size: 10px;
  color: var(--el-text-color-placeholder);
}

.tileActions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}

.tileActions :deep(.el-button) {
  margin: 0;
  padding: 0;
}

.shotPager {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.pageText {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
