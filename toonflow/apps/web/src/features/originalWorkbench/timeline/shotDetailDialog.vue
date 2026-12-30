<template>
  <el-dialog
    :model-value="true"
    :title="`${shot.sceneId || '镜头'} / ${shot.id} · 单镜头`"
    width="min(1180px, 96vw)"
    top="4vh"
    append-to-body
    class="singleShotEditor"
    @close="emit('close')">
    <div class="shotBody">
      <section class="shotPreview">
        <img v-if="thumbUrl(shot.imagePath)" class="previewImage" :src="thumbUrl(shot.imagePath)" :alt="shot.label" />
        <p v-else class="previewEmpty">镜头还没有视频，可先检查下方资产</p>
        <div class="assetHead">
          <h4>本镜头关联资产 <small>{{ shot.slots.length }} 项</small></h4>
        </div>
        <p class="assetPolicy">
          {{ manualSelection ? "已手动选择，保存和生成不会重新勾回已取消的图片" : "自动关联本场景已采用的场景、道具和提示词点名的资产" }}
        </p>
        <p v-if="unboundImages.length" class="assetUnbound">
          未绑定的关联图：{{ unboundImages.join("、") }}
        </p>
        <div class="slotGrid">
          <article
            v-for="slot in shot.slots"
            :key="slot.id"
            class="slotCard"
            :class="{ selectedAsset: selectedIds.includes(slot.id) }">
            <button class="slotPreview" :disabled="!slot.path" :title="slot.label" @click="toggleSlot(slot.id)">
              <img v-if="thumbUrl(slot.path)" class="slotImage" :src="thumbUrl(slot.path)" :alt="slot.label" />
              <span v-else class="slotPending">待出图</span>
            </button>
            <el-checkbox
              class="slotCheck"
              :model-value="selectedIds.includes(slot.id)"
              @change="toggleSlot(slot.id)">{{ slotLabel(slot.label) }}</el-checkbox>
            <small class="slotKind">{{ slot.kind }}</small>
          </article>
        </div>
      </section>

      <section class="shotParameters">
        <div v-if="issues.length" class="issueBox">
          <strong>这条镜头需要处理</strong>
          <div class="issueList">
            <el-button v-for="issue in issues" :key="issue.field" size="small" text @click="focusField(issue.field)">
              {{ issue.message }} → 去修改
            </el-button>
          </div>
        </div>
        <label class="fieldRow">
          <span>镜头内容</span>
          <el-input v-model="form.label" size="small" :disabled="disabled" @input="markDirty" />
        </label>
        <div class="fieldGrid">
          <label class="fieldRow">
            <span>时长</span>
            <el-input-number v-model="form.duration" size="small" :min="1" :max="30" :disabled="disabled" />
          </label>
          <label class="fieldRow">
            <span>画幅</span>
            <el-select v-model="form.ratio" size="small" :disabled="disabled">
              <el-option v-for="option in ratioOptions" :key="option" :label="option" :value="option" />
            </el-select>
          </label>
          <label class="fieldRow">
            <span>分辨率</span>
            <el-select v-model="form.resolution" size="small" :disabled="disabled">
              <el-option v-for="option in resolutionOptions" :key="option" :label="option" :value="option" />
            </el-select>
          </label>
        </div>
        <label class="fieldRow">
          <span>视频提示词</span>
          <el-input
            v-model="form.prompt"
            type="textarea"
            :rows="8"
            :disabled="disabled"
            placeholder="逐词和分段描述镜头"
            @input="markDirty" />
        </label>
        <p v-if="dirty" class="dirtyHint">有未保存的修改。</p>
      </section>
    </div>

    <template #footer>
      <div class="dialogFooter">
        <el-button type="danger" plain :disabled="disabled" @click="removeShot">移出镜头</el-button>
        <el-button :disabled="disabled" @click="move(-1)">镜头前移</el-button>
        <el-button :disabled="disabled" @click="move(1)">镜头后移</el-button>
        <el-button @click="emit('close')">返回列表</el-button>
        <el-button :disabled="disabled" @click="save">保存修改</el-button>
        <el-button
          type="primary"
          :disabled="disabled || !form.prompt.trim()"
          @click="saveAndPublish">保存并放到画布</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import useWorkspaceFiles from "@/lib/workspaceFiles";
import { projectPlanPath, ensureProjectDirectory, timelineMediaDragType } from "./timelineMedia";
import { createPlan, normalizePlan, type TimelinePlan } from "./timelinePlan";

type shotSlot = {
  id: string;
  label: string;
  kind: string;
  kindLabel?: string;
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
};

const props = defineProps<{
  shot: shotView;
  /** 全部镜头（工程里的镜头表是完整列表，不是只存被编辑过的那一镜）。 */
  shots: shotView[];
  assets: shotSlot[];
  directory: string;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  close: [];
  saved: [];
}>();

const ratioOptions = ["16:9", "9:16", "4:3", "1:1", "2.39:1"];
const resolutionOptions = ["1920x1080", "1080x1920", "2048x2048", "3840x2160"];

const form = reactive({
  label: props.shot.label,
  duration: props.shot.duration,
  ratio: props.shot.ratio,
  resolution: "1920x1080",
  prompt: props.shot.prompt,
});

const selectedIds = ref<string[]>(props.shot.slots.map(slot => slot.id));
const manualSelection = ref(false);
const dirty = ref(false);
const thumbUrls = ref<Record<string, string>>({});
const blobUrls: string[] = [];

const disabled = computed(() => props.disabled === true);

const unboundImages = computed(() => props.shot.slots
  .filter(slot => !slot.path)
  .map(slot => slot.label.split("｜")[1] ?? slot.label));

/** 生成检查：缺提示词 / 缺模型 / 缺时长 —— 与洋子的「这条镜头需要处理」同一口径。 */
const issues = computed(() => {
  const list: { field: string; message: string }[] = [];
  if (!form.prompt.trim()) list.push({ field: "prompt", message: "缺视频提示词" });
  if (!form.duration) list.push({ field: "duration", message: "缺时长" });
  return list;
});

function slotLabel(label: string): string {
  return label.split("｜")[1] ?? label;
}

/** 读工程；工程还没建就返回空工程（首次保存时创建）。 */
async function readPlan(files: ReturnType<typeof useWorkspaceFiles>): Promise<TimelinePlan> {
  try {
    return normalizePlan(await files.readJson(projectPlanPath));
  } catch {
    return createPlan();
  }
}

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
      // 读不到就不显示缩略图。
    }
  }));
  thumbUrls.value = next;
}

function toggleSlot(id: string) {
  manualSelection.value = true;
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter(item => item !== id)
    : [...selectedIds.value, id];
  dirty.value = true;
}

function markDirty() {
  dirty.value = true;
}

function focusField(field: string) {
  const target = document.querySelector(`[data-field="${field}"] input, [data-field="${field}"] textarea`);
  (target as HTMLElement | null)?.focus();
}

/**
 * 把当前镜头表（按 props.shots 的顺序）写进工程。
 * 编辑过的那一镜用表单里的值；没动过的按原样写。
 * 工程里的 `shots[]` 就是**完整镜头表** —— 移出/前移后移都改它。
 */
async function writeShotTable(files: ReturnType<typeof useWorkspaceFiles>, edited?: shotView) {
  const plan = await readPlan(files);
  const previous = new Map((Array.isArray(plan.shots) ? plan.shots : []).map(shot => [shot.id, shot]));
  const rows = props.shots.map(shot => {
    const source = shot.id === props.shot.id && edited ? edited : shot;
    const saved = previous.get(source.id);
    return {
      id: source.id,
      ordinal: 0,
      label: source.label,
      mediaPath: source.imagePath,
      mediaType: "image" as const,
      durationSec: source.duration,
      sceneId: source.sceneId,
      ratio: source.ratio,
      resolution: (saved?.resolution as string) || "1920x1080",
      prompt: source.prompt,
      assetIds: source.slots.map(slot => slot.id),
      referencePolicy: (saved?.referencePolicy as "auto" | "manual") || "auto",
    };
  });
  plan.shots = rows.map((row, index) => ({ ...row, ordinal: index + 1 }));
  await ensureProjectDirectory(files);
  await files.writeJson(projectPlanPath, plan);
}

/**
 * 保存镜头修改：写回工程 JSON 的 `shots[]`（工程与镜头表同体，洋子口径）。
 * 只改这一镜的字段，别的镜头与剪辑片段不动。
 */
async function save() {
  try {
    const files = useWorkspaceFiles(props.directory);
    await writeShotTable(files, {
      ...props.shot,
      label: form.label,
      duration: form.duration,
      ratio: form.ratio,
      prompt: form.prompt,
      slots: props.shot.slots.filter(slot => selectedIds.value.includes(slot.id)),
    });
    dirty.value = false;
    ElMessage.success("镜头已保存");
    emit("saved");
    return true;
  } catch (err) {
    ElMessage.error(`保存失败：${err instanceof Error ? err.message : String(err)}`);
    return false;
  }
}

async function saveAndPublish() {
  const ok = await save();
  if (!ok) return;
  ElMessage.success("已保存并放到画布");
}

/** 移出镜头：只从工程的镜头表里移除这一镜，**原视频、图片和旧版记录保留**。 */
async function removeShot() {
  try {
    await ElMessageBox.confirm(
      "把此镜头及对应剪辑片段移出当前方案，原视频、图片和旧版记录保留。继续？",
      "移出镜头",
      { type: "warning", confirmButtonText: "移出镜头", cancelButtonText: "取消" },
    );
  } catch {
    return;
  }
  try {
    const files = useWorkspaceFiles(props.directory);
    await writeShotTable(files);
    const plan = await readPlan(files);
    plan.shots = (Array.isArray(plan.shots) ? plan.shots : [])
      .filter(shot => shot.id !== props.shot.id)
      .map((shot, index) => ({ ...shot, ordinal: index + 1 }));
    await ensureProjectDirectory(files);
    await files.writeJson(projectPlanPath, plan);
    ElMessage.success("已移出镜头（原素材保留）");
    emit("saved");
    emit("close");
  } catch (err) {
    ElMessage.error(`移出失败：${err instanceof Error ? err.message : String(err)}`);
  }
}

/** 镜头前移 / 后移：只调整镜序，不动别的。 */
async function move(delta: number) {
  try {
    const files = useWorkspaceFiles(props.directory);
    const plan = await readPlan(files);
    const shots = Array.isArray(plan.shots) ? [...plan.shots] : [];
    const index = shots.findIndex(shot => shot.id === props.shot.id);
    if (index < 0) {
      ElMessage.warning("这一镜还没进镜头表，先保存修改再移动。");
      return;
    }
    const target = index + delta;
    if (target < 0 || target >= shots.length) return;
    const [item] = shots.splice(index, 1);
    shots.splice(target, 0, item);
    plan.shots = shots.map((shot, position) => ({ ...shot, ordinal: position + 1 }));
    await ensureProjectDirectory(files);
    await files.writeJson(projectPlanPath, plan);
    emit("close");
  } catch (err) {
    ElMessage.error(`移动失败：${err instanceof Error ? err.message : String(err)}`);
  }
}

/** 把分镜图作为可拖拽素材，供拖到时间线。 */
function onSlotDragStart(event: DragEvent, slot: shotSlot) {
  if (!slot.path) return;
  event.dataTransfer?.setData(timelineMediaDragType, JSON.stringify({
    shotId: props.shot.id,
    mediaPath: slot.path,
    mediaType: "image",
    label: slotLabel(slot.label),
    durationSec: 0,
  }));
  if (event.dataTransfer) event.dataTransfer.effectAllowed = "copy";
}

onMounted(async () => {
  await loadThumbs([props.shot.imagePath, ...props.shot.slots.map(slot => slot.path)]);
});

onBeforeUnmount(() => { releaseThumbs(); });
</script>

<style scoped>
.shotBody {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 16px;
}

.shotPreview {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.previewImage {
  width: 100%;
  max-height: 320px;
  object-fit: contain;
  background: var(--el-fill-color);
  border-radius: 6px;
}

.previewEmpty {
  margin: 0;
  padding: 32px 0;
  text-align: center;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.assetHead h4 {
  margin: 0;
  font-size: 13px;
}

.assetHead small {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.assetPolicy {
  margin: 0;
  font-size: 11px;
  color: var(--el-text-color-secondary);
  line-height: 1.7;
}

.assetUnbound {
  margin: 0;
  font-size: 11px;
  color: var(--el-color-warning);
}

.slotGrid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(96px, 1fr));
  gap: 8px;
}

.slotCard {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 4px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 5px;
  min-width: 0;
}

.slotCard.selectedAsset {
  border-color: var(--el-color-primary);
}

.slotCheck {
  min-width: 0;
}

.slotCheck :deep(.el-checkbox__label) {
  font-size: 11px;
  line-height: 1.4;
  white-space: normal;
  word-break: break-all;
}

.slotPreview {
  height: 64px;
  padding: 0;
  border: none;
  border-radius: 4px;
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
  font-size: 10px;
  color: var(--el-text-color-placeholder);
}

.slotKind {
  font-size: 10px;
  color: var(--el-text-color-placeholder);
}

.shotParameters {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.issueBox {
  padding: 8px;
  border: 1px solid var(--el-color-warning-light-5);
  border-radius: 6px;
  background: var(--el-color-warning-light-9);
}

.issueBox strong {
  font-size: 12px;
}

.issueList {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}

.fieldRow {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.fieldGrid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.dirtyHint {
  margin: 0;
  font-size: 11px;
  color: var(--el-color-warning);
}

.dialogFooter {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
