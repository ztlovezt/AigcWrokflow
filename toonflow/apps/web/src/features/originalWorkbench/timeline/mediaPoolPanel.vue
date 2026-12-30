<template>
  <div class="mediaPool">
    <header class="poolHead">
      <span class="poolTitle">媒体池 {{ entries.length }} 项</span>
      <div class="poolActions">
        <el-button size="small" text :loading="loading" @click="refresh">刷新</el-button>
        <el-button size="small" text :loading="importing" @click="pickFiles">导入素材</el-button>
        <input ref="fileInput" class="hiddenInput" type="file" multiple accept="image/*,video/*,audio/*" @change="onFilePicked" />
      </div>
    </header>

    <div class="poolFilters">
      <div class="filterRow">
        <el-radio-group v-model="kindFilter" size="small">
          <el-radio-button label="">全部</el-radio-button>
          <el-radio-button label="video">视频</el-radio-button>
          <el-radio-button label="image">图片</el-radio-button>
          <el-radio-button label="audio">音频</el-radio-button>
        </el-radio-group>
        <el-select v-model="sourceFilter" size="small" class="sourceSelect" placeholder="全部来源">
          <el-option label="全部来源" value="" />
          <el-option v-for="option in sourceOptions" :key="option" :label="sourceLabel(option)" :value="option" />
        </el-select>
      </div>
      <el-input v-model="keyword" size="small" placeholder="搜索名称、路径、资产或分镜" clearable />
    </div>

    <p v-if="error" class="poolError">
      {{ error }}
      <el-button size="small" text @click="refresh">重试</el-button>
    </p>

    <p class="poolHint">
      拖入外部文件可复制到本项目；拖动素材卡或点击「加入时间线」用于剪辑。
    </p>

    <div v-if="!filteredEntries.length && !loading" class="poolEmpty">
      媒体池还是空的。点「导入素材」把图片、视频或音频放进项目，或在「镜头表」里采用已出片的镜头。
    </div>

    <div class="poolGrid">
      <figure v-for="entry in visibleEntries" :key="entry.path" class="poolCard">
        <div class="cardThumb">
          <img v-if="entry.kind === 'image'" class="thumbImage" :src="thumbUrl(entry.path)" :alt="entry.name" />
          <video v-else-if="entry.kind === 'video'" class="thumbImage" :src="thumbUrl(entry.path)" muted preload="metadata"></video>
          <span v-else class="thumbAudio">♪</span>
        </div>
        <figcaption class="cardBody">
          <span class="cardName" :title="entry.assetLabel || entry.name">{{ entry.assetLabel || entry.name }}</span>
          <span class="cardPath" :title="entry.path">{{ entry.path }}</span>
          <span class="cardTags">
            <el-tag size="small" :type="sourceTagType(entry.source)">{{ sourceLabel(entry.source) }}</el-tag>
            <el-tag v-if="entry.storyboard" size="small" type="warning">{{ entry.storyboard }}</el-tag>
            <el-tag v-if="entry.usedCount > 0" size="small" type="success">已采用</el-tag>
          </span>
          <span class="cardMeta">
            <span v-if="entry.durationSec">{{ entry.durationSec.toFixed(2) }} 秒</span>
            <span v-else>{{ formatBytes(entry.size) }}</span>
          </span>
          <el-button
            size="small"
            text
            draggable="true"
            @dragstart="onDragStart($event, entry)"
            @click="addToTimeline(entry)">加入时间线</el-button>
        </figcaption>
      </figure>
    </div>

    <footer class="poolPager">
      <el-button size="small" text :disabled="page <= 1" @click="page -= 1">上一页</el-button>
      <span class="pageText">第 {{ page }} / {{ pageCount }} 页 · 每页 {{ pageSize }} 项</span>
      <el-button size="small" text :disabled="page >= pageCount" @click="page += 1">下一页</el-button>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import axios from "axios";
import useWorkspaceFiles from "@/lib/workspaceFiles";
import { mediaTypeOf, type TimelineClip } from "./timelinePlan";
import { formatBytes, timelineMediaDragType } from "./timelineMedia";

const props = defineProps<{
  directory: string;
  modelValue: TimelineClip[];
  active: boolean;
}>();

const emit = defineEmits<{
  addToTimeline: [payload: { mediaPath: string; mediaType: string; label: string; durationSec: number }];
  importFiles: [files: File[]];
}>();

type poolSource = "asset" | "pool" | "project";

type PoolEntry = {
  path: string;
  name: string;
  kind: "video" | "audio" | "image";
  size: number;
  durationSec: number;
  source: poolSource;
  assetLabel: string;
  assetKind: string;
  storyboard: string;
  usedCount: number;
};

const entries = ref<PoolEntry[]>([]);
const loading = ref(false);
const importing = ref(false);
const error = ref("");
const keyword = ref("");
const kindFilter = ref("");
const sourceFilter = ref("");
const page = ref(1);
const fileInput = ref<HTMLInputElement>();

const pageSize = 24;
/** 图片缩略图走 blob（体积小）；视频走服务端签名直链（支持 Range，浏览器自己取首帧）。 */
const thumbUrls = ref<Record<string, string>>({});
const blobUrls: string[] = [];

const sourceOptions = computed(() => {
  const set = new Set<string>();
  for (const entry of entries.value) set.add(entry.source);
  return [...set];
});

const filteredEntries = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  return entries.value.filter(entry => {
    if (kindFilter.value && entry.kind !== kindFilter.value) return false;
    if (sourceFilter.value && entry.source !== sourceFilter.value) return false;
    if (!text) return true;
    // 搜索范围：名称、路径、资产名、分镜编号（洋子口径：搜索名称、路径、资产或分镜）。
    return [entry.name, entry.path, entry.assetLabel, entry.storyboard]
      .some(field => field.toLowerCase().includes(text));
  });
});

const visibleEntries = computed(() => {
  const total = Math.max(1, Math.ceil(filteredEntries.value.length / pageSize));
  if (page.value > total) page.value = total;
  return filteredEntries.value.slice((page.value - 1) * pageSize, page.value * pageSize);
});

const pageCount = computed(() => Math.max(1, Math.ceil(filteredEntries.value.length / pageSize)));

function sourceLabel(source: string): string {
  return { asset: "项目资产", pool: "已采用视频", project: "项目文件" }[source] ?? source;
}

function sourceTagType(source: string): "success" | "warning" | "info" {
  const map: Record<string, "success" | "warning" | "info"> = {
    asset: "info",
    pool: "success",
    project: "warning",
  };
  return map[source] ?? "info";
}

function thumbUrl(path: string): string {
  return thumbUrls.value[path] ?? "";
}

/** 释放上一轮为图片创建的 blob URL（避免反复刷新泄漏）。 */
function releaseThumbs() {
  for (const url of blobUrls.splice(0)) URL.revokeObjectURL(url);
}

async function loadThumbs(list: PoolEntry[]) {
  const files = useWorkspaceFiles(props.directory);
  const next: Record<string, string> = {};
  await Promise.all(list.map(async entry => {
    try {
      if (entry.kind === "image") {
        const buffer = await files.read(entry.path);
        const url = URL.createObjectURL(new Blob([buffer]));
        blobUrls.push(url);
        next[entry.path] = url;
        return;
      }
      if (entry.kind === "video") {
        const { data } = await axios.post("/api/workspaces/files/link", {
          directory: props.directory,
          path: entry.path,
        });
        next[entry.path] = String(data?.data?.url ?? "");
      }
    } catch {
      // 缩略图读不到不影响加入时间线，静默跳过。
    }
  }));
  thumbUrls.value = next;
}

/**
 * 媒体池读的是**整个工作区的媒体文件**（不是某个新建目录）——
 * S07 的图像资产落在 `assets/<uuid>/`，样片与导入件落在 `剪辑工程/媒体池/`。
 * 服务端已经打好来源/资产/分镜标签，这里只做呈现。
 */
async function refresh() {
  loading.value = true;
  error.value = "";
  try {
    releaseThumbs();
    const { data } = await axios.post("/api/workspaces/media/list", {
      directory: props.directory,
    });
    const listed = (data?.data?.entries ?? []) as (Partial<PoolEntry> & { path: string })[];
    entries.value = listed.map(entry => ({
      path: entry.path,
      name: entry.name ?? entry.path.split(/[\\/]/).pop() ?? entry.path,
      kind: (entry.kind as PoolEntry["kind"]) ?? mediaTypeOf(entry.path),
      size: Number(entry.size ?? 0),
      durationSec: Number(entry.durationSec ?? 0),
      source: (entry.source as poolSource) ?? "project",
      assetLabel: entry.assetLabel ?? "",
      assetKind: entry.assetKind ?? "",
      storyboard: entry.storyboard ?? "",
      usedCount: Number(entry.usedCount ?? 0),
    }));
    await loadThumbs(entries.value);
  } catch (err) {
    error.value = `读取媒体池失败：${err instanceof Error ? err.message : String(err)}`;
  } finally {
    loading.value = false;
  }
}

function pickFiles() {
  fileInput.value?.click();
}

function onFilePicked(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = Array.from(input.files ?? []);
  input.value = "";
  if (!files.length) return;
  importing.value = true;
  emit("importFiles", files);
  importing.value = false;
}

function addToTimeline(entry: PoolEntry) {
  emit("addToTimeline", {
    mediaPath: entry.path,
    mediaType: entry.kind,
    // 资产名（镜头标题）优先；外部导入的文件没有资产名，只能用文件名。
    label: entry.assetLabel || entry.name,
    durationSec: entry.durationSec,
  });
}

function onDragStart(event: DragEvent, entry: PoolEntry) {
  event.dataTransfer?.setData(timelineMediaDragType, JSON.stringify({
    mediaPath: entry.path,
    mediaType: entry.kind,
    label: entry.assetLabel || entry.name,
    durationSec: entry.durationSec,
  }));
  if (event.dataTransfer) event.dataTransfer.effectAllowed = "copy";
}

watch(() => props.active, active => { if (active) void refresh(); });
onMounted(() => { if (props.active) void refresh(); });

onBeforeUnmount(() => { releaseThumbs(); });
</script>

<style scoped>
.mediaPool {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  gap: 8px;
  padding: 8px;
}

.poolHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.poolTitle {
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.poolActions {
  display: flex;
  align-items: center;
}

.hiddenInput {
  display: none;
}

.poolFilters {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.filterRow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  /* 侧栏可拉窄 ⇒ 空间不够时让来源下拉换行，不挤出容器。 */
  flex-wrap: wrap;
}

.sourceSelect {
  width: 118px;
  flex: none;
}

.poolError {
  margin: 0;
  font-size: 12px;
  color: var(--el-color-danger);
}

.poolHint {
  margin: 0;
  font-size: 11px;
  color: var(--el-text-color-placeholder);
  line-height: 1.7;
}

.poolEmpty {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.8;
}

.poolGrid {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 8px;
  align-content: start;
}

.poolCard {
  margin: 0;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  overflow: hidden;
  background: var(--el-fill-color-blank);
  display: flex;
  flex-direction: column;
}

.cardThumb {
  height: 84px;
  background: var(--el-fill-color);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.thumbImage {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.thumbAudio {
  font-size: 28px;
  color: var(--el-text-color-placeholder);
}

.cardBody {
  padding: 6px 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cardName {
  font-size: 12px;
  color: var(--el-text-color-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cardPath {
  font-size: 10px;
  color: var(--el-text-color-placeholder);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cardMeta {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.cardTags {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}

.poolPager {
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
