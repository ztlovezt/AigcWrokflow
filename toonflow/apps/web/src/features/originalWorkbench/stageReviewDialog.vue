<template>
  <el-dialog
    v-model="visible"
    class="stageReviewDialog"
    top="3vh"
    append-to-body
    :close-on-click-modal="false"
    :title="editing ? `编辑修订 ${stageName}` : `${stageName} · 完整稿审阅`"
    width="min(1100px, 94vw)">
    <template v-if="editing">
      <p class="reviewHint">
        原文保留。保存并采用后，旧稿仍留在「历史版本」里，可随时切回；
        下游阶段会按「上游已修订」标脏。
      </p>
      <el-input
        v-model="editText"
        class="editTextarea"
        type="textarea"
        :rows="22"
        spellcheck="false"
        aria-label="完整交付稿正文" />
      <p v-if="editError" class="editError">{{ editError }}</p>
    </template>
    <template v-else>
      <p class="reviewHint">
        先看完整稿，不满意就在下方输入修改意见。
        <strong>关闭窗口不会采用或推进</strong>。
      </p>
      <!-- S09：三轮复核面板（镜头规划 → 生成单元 → 模型专用提示词）。
           洋子口径：CINEDANCE 的确认动作**发生在这个审阅窗口里**，
           不是在旁边的成果文档栏 ⇒ 这里必须给出逐轮复核入口。 -->
      <cinedanceReview
        v-if="stageId === 'S09'"
        class="reviewCinedance"
        :payload="payload ?? null"
        :projectId="projectId"
        @compiled="emit('compiled', $event)"
        @resolve-dialogue="emit('resolveDialogue', $event)" />
      <div class="reviewBody">
        <messageMarkdown v-if="documentText" class="reviewDocument" :content="documentText" />
        <pre v-else class="reviewPlain">{{ contentText || "本阶段暂无正文。" }}</pre>
      </div>
    </template>
    <template #footer>
      <template v-if="editing">
        <el-button :loading="saving" @click="cancelEdit">取消修改</el-button>
        <el-button
          type="primary"
          :loading="saving"
          :disabled="saving || !editText.trim() || editText.trim() === documentText.trim()"
          @click="saveAndAdopt">
          保存并采用
        </el-button>
      </template>
      <template v-else>
        <el-button @click="visible = false">稍后再看</el-button>
        <el-button
          v-if="canEdit"
          :disabled="!documentText"
          @click="startEdit">
          编辑修订
        </el-button>
        <el-button :disabled="busy || !canAdopt" @click="emit('adopt')">仅采用这一版</el-button>
        <!-- 「先做08表演设计」：洋子 07 审窗同组按钮（先锁表演，再回头出图）。 -->
        <el-button
          v-if="stageId === 'S07'"
          :disabled="busy || publishing"
          @click="emit('adoptAndContinue', 'S08')">
          先做08表演设计
        </el-button>
        <!--
          「采用本稿到画布」：只在 S07（图像资产）出现；动作由父组件实现，弹窗内不碰业务。

          ⚠️ **不绑 `canAdopt`**：那是有没有「可采用的草稿」的口径；
          这一版**已经被采用**（当前锁稿）时同样要能放到画布 ——
          否则用户打开当前稿反而用不了这个出口（洋子：已同步后按钮变
          「在画布查看和同步」，仍可点）。
        -->
        <el-button
          v-if="stageId === 'S07'"
          type="primary"
          :loading="publishing"
          :disabled="busy || publishing"
          @click="publishToCanvas">
          {{ publishedToCanvas ? "在画布查看和同步" : "采用本稿到画布" }}
        </el-button>
        <!--
          S09：把 07 已采用资产 + 09 编译好的镜头一起同步到画布（洋子同款
          「采用并将07资产和09镜头放到画布」）。动作由父组件实现，弹窗内不碰业务；
          同样**不绑 canAdopt** —— 已采用的稿也要能重复同步（幂等，不重复建节点）。
        -->
        <el-button
          v-if="stageId === 'S09'"
          type="primary"
          :loading="publishing"
          :disabled="busy || publishing"
          @click="publishToCanvas">
          {{ publishedToCanvas ? "07资产和09镜头已在画布" : "采用并将07资产和09镜头放到画布" }}
        </el-button>
        <el-button
          v-if="nextStageName"
          type="primary"
          :loading="busy"
          :disabled="busy || !canAdopt"
          @click="emit('adoptAndContinue', nextStageId)">
          采用并继续到 {{ nextStageId }} {{ nextStageName }}
        </el-button>
      </template>
      <p v-if="publishError" class="publishError">{{ publishError }}</p>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import messageMarkdown from "@/components/messageMarkdown.vue";
import cinedanceReview from "./cinedanceReview.vue";

const visible = defineModel<boolean>({ default: false });

const props = withDefaults(defineProps<{
  stageId?: string;
  stageName?: string;
  /** 阶段正文（平台结构化 payload 的可读文本）。 */
  contentText?: string;
  /** 阶段交付稿全文（Markdown）；有它就渲染 Markdown，没有才退回纯文本。 */
  documentText?: string;
  /** S09：结构化产物正文（三轮复核面板的数据源）。 */
  payload?: Record<string, unknown> | null;
  /** S09：三轮复核的写操作要带项目 id。 */
  projectId?: string;
  /** 当前正在查看的 artifact id —— 编辑修订必须明确改的是哪一版。 */
  artifactId?: number;
  nextStageId?: string;
  nextStageName?: string;
  canAdopt?: boolean;
  busy?: boolean;
  /** 是否允许编辑修订（历史稿只读；仅当前稿可改）。 */
  canEdit?: boolean;
  /** 保存并采用：由父组件实现写请求 + 刷新，返回 Promise 以便本组件捕获失败。 */
  saveRevision?: (document: string) => Promise<void>;
  /** 采用本稿到画布（S07）：由父组件实现，本组件不碰画布与业务接口。 */
  publishToCanvas?: () => Promise<void>;
}>(), {
  stageId: "",
  stageName: "",
  contentText: "",
  documentText: "",
  payload: null,
  projectId: "",
  artifactId: 0,
  nextStageId: "",
  nextStageName: "",
  canAdopt: false,
  busy: false,
  canEdit: false,
  saveRevision: undefined,
  publishToCanvas: undefined,
});

/** 编译完成事件的载荷（洋子口径：含给对话 agent 的引导指令）。 */
export type CinedanceCompiledPayload = {
  guidance?: string;
  versionId?: string;
  unitCount?: number;
  shotCount?: number;
  referenceUnitCount?: number;
  textUnitCount?: number;
  assetCount?: number;
};

const emit = defineEmits<{
  (event: "adopt"): void;
  (event: "adoptAndContinue", nextStageId: string): void;
  /** 编译完成（带引导指令等，供父组件推入对话流 —— 洋子口径）。 */
  (event: "compiled", payload?: CinedanceCompiledPayload): void;
  /** 对白超载裁决（延长 / 拆镜 / 精简），父组件据此推进对话流。 */
  (event: "resolveDialogue", payload: { unitId: string; action: "extend" | "split" | "trim"; chars?: number; availableSec?: number; budget?: number[]; note?: string }): void;
}>();

const stageName = computed(() => props.stageName || props.stageId || "阶段");

const editing = ref(false);
const editText = ref("");
const editError = ref("");
const saving = ref(false);
const publishing = ref(false);
const publishError = ref("");
/** 已经放到过画布 ⇒ 按钮文案改为「在画布查看和同步」（洋子口径）。 */
const publishedToCanvas = ref(false);

// 每次打开审阅窗口都回到「只读」态，避免上一次的未保存编辑串到下一稿。
watch(visible, (open) => {
  if (open) {
    editing.value = false;
    editText.value = "";
    editError.value = "";
    saving.value = false;
    publishing.value = false;
    publishError.value = "";
    publishedToCanvas.value = false;
  }
});

function startEdit() {
  editText.value = props.documentText || props.contentText || "";
  editError.value = "";
  editing.value = true;
}

function cancelEdit() {
  editing.value = false;
  editText.value = "";
  editError.value = "";
}

async function saveAndAdopt() {
  if (saving.value || !editText.value.trim()) return;
  saving.value = true;
  editError.value = "";
  try {
    if (!props.saveRevision) throw new Error("未配置保存回调");
    await props.saveRevision(editText.value);
    // 父组件负责刷新 overview / 正文；只有成功后才退出编辑态。
    editing.value = false;
    visible.value = false;
  } catch (err) {
    editError.value = err instanceof Error ? err.message : "保存失败，请重试";
  } finally {
    saving.value = false;
  }
}

/** 「采用本稿到画布」：父组件负责写画布，本组件只负责转调与报错。 */
async function publishToCanvas() {
  if (publishing.value) return;
  publishing.value = true;
  publishError.value = "";
  try {
    if (!props.publishToCanvas) throw new Error("未配置画布发布回调");
    await props.publishToCanvas();
    publishedToCanvas.value = true;
  } catch (err) {
    publishError.value = err instanceof Error ? err.message : "放到画布失败，请重试";
  } finally {
    publishing.value = false;
  }
}
</script>

<style scoped lang="scss">
.reviewHint {
  margin: 0 0 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.reviewBody {
  max-height: 66vh;
  overflow-y: auto;
  padding: 4px 2px;
}

/* 三轮复核面板在弹窗里独占一行，内容多 ⇒ 正文区让位。 */
.reviewCinedance {
  margin-bottom: 12px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-blank);
}

.reviewDocument {
  font-size: 13px;
  line-height: 1.7;
}

.reviewPlain {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.7;
  color: var(--el-text-color-primary);
}

.editTextarea {
  width: 100%;

  :deep(.el-textarea__inner) {
    min-height: 52vh;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px;
    line-height: 1.65;
  }
}

.editError {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--el-color-danger);
}

.publishError {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--el-color-danger);
}
</style>
