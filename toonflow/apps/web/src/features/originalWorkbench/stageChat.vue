<template>
  <section class="stageChat" aria-label="创作对话">
    <header class="chatHeader">
      <div class="chatStage">
        <strong class="chatStageName">{{ stageName }}</strong>
        <span v-if="stageId" class="chatStageId">{{ stageId }}</span>
      </div>
      <div class="chatTools">
        <el-button size="small" text @click="workbuddyDialogVisible = true">连接配置</el-button>
        <el-button size="small" text :disabled="!hasContent" @click="emit('toggleContent')">
          {{ contentExpanded ? "收起稿件" : "阅读与确认当前稿" }}
        </el-button>
        <el-button size="small" text :aria-pressed="focused" @click="emit('toggleFocus')">
          {{ focused ? "退出专注" : "专注对话" }}
        </el-button>
      </div>
    </header>

    <div v-if="contentExpanded" class="chatContent" aria-label="当前稿正文">
      <p v-if="contentLoading" class="chatHint">正在载入稿件正文…</p>
      <p v-else-if="contentError" class="chatHint chatHintError">正文载入失败：{{ contentError }}</p>
      <p v-else-if="!hasContent" class="chatHint">本阶段暂无正文 —— 先点「出稿」。</p>
      <pre v-else class="chatContentBody">{{ contentText }}</pre>
    </div>

    <div class="chatMessages" aria-live="polite">
      <p v-if="!messages.length" class="chatHint chatHintEmpty">
        说一句话，或点「出稿」让 AI 写一稿。写完可在下方「阅读与确认当前稿」里核对。
      </p>
      <article
        v-for="(message, index) in messages"
        :key="index"
        class="chatMessage"
        :class="message.role === 'user' ? 'chatMessageUser' : 'chatMessageAi'">
        <p v-if="message.artifactTitle" class="chatMessageTitle">{{ message.artifactTitle }}</p>
        <p class="chatMessageText">{{ message.text }}</p>
        <!-- 出稿记录：**正文不进气泡**（会和上下文挤在一起），
             改由「打开完整稿」进审阅窗口看。**每一条带 artifact_id 的消息都有这个入口**
             —— 本次会话新出的稿与刷新后回填的历史稿走同一渲染分支（固定机制）。 -->
        <el-button
          v-if="message.artifact_id"
          class="chatOpenDraft"
          size="small"
          text
          @click="emit('openArtifact', message.stage, message.artifact_id)">
          打开完整稿
        </el-button>
      </article>
      <p v-if="busy" class="chatHint">AI 正在写稿…</p>
    </div>

    <footer class="chatFooter">
      <div class="chatModelBar">
        <modelPopover v-model="chatModel" class="chatModelSelect" :disabled="busy" />
      </div>
      <el-input
        ref="inputRef"
        :model-value="draft"
        class="chatInput"
        type="textarea"
        :rows="2"
        :maxlength="instructionMaxLength"
        :disabled="busy"
        :placeholder="inputPlaceholder"
        @update:model-value="emit('update:draft', String($event))"
        @keydown.enter.exact.prevent="submit" />
      <div class="chatActions">
        <el-button
          class="chatAdopt"
          type="primary"
          :disabled="!canAdopt"
          :loading="busy"
          @click="emit('adopt')">
          确认当前稿 / 采用
        </el-button>
        <el-button :disabled="busy" @click="emit('generate')">出稿</el-button>
        <!-- **对齐轮**（批次 B）：先讨论方案（自由文本），拍板后再出正式稿。 -->
        <el-button :disabled="busy" @click="emit('clarify')">对齐方案</el-button>
        <el-button :disabled="busy" @click="emit('regenerate')">修改本阶段</el-button>
        <!-- U16（负责人裁决 ②）：busy 时给出**两个**不同语义的出口 ——
             「不再等待」只停本端等待（平台可能仍在完成）；「取消出稿」才是**真取消**
             （出网途中断流、出网后丢弃，不落库也不锁稿）。 -->
        <template v-if="busy">
          <el-button class="chatAbandon" text @click="emit('abandon')">不再等待</el-button>
          <el-button class="chatCancel" text @click="emit('cancelGenerate')">取消出稿</el-button>
        </template>
      </div>
    </footer>
    <workbuddyConnectDialog v-model="workbuddyDialogVisible" />
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { ChatMessage } from "@/stores/originalWorkbench";
import modelPopover from "@/components/modelPopover.vue";
import workbuddyConnectDialog from "@/components/workbuddyConnectDialog.vue";

const chatModel = defineModel<string>("chatModel", { default: "" });
const workbuddyDialogVisible = ref(false);

const props = withDefaults(defineProps<{
  draft?: string;
  focused?: boolean;
  messages?: ChatMessage[];
  stageId?: string;
  stageName?: string;
  contentText?: string;
  contentLoading?: boolean;
  contentError?: string;
  busy?: boolean;
  contentExpanded?: boolean;
  canAdopt?: boolean;
  instructionMaxLength?: number;
  /** 输入框提示语（父组件按当前阶段的**真实语义**给：首阶段是创意、其余是指令）。 */
  inputPlaceholder?: string;
}>(), {
  draft: "",
  focused: false,
  messages: () => [],
  stageId: "",
  stageName: "",
  contentText: "",
  contentLoading: false,
  contentError: "",
  busy: false,
  contentExpanded: false,
  canAdopt: false,
  instructionMaxLength: 2000,
  inputPlaceholder: "Enter发送，Shift + Enter换行；本阶段修改指令会单独传给 AI",
});

const emit = defineEmits<{
  (event: "update:draft", draft: string): void;
  (event: "submit", draft: string): void;
  (event: "generate"): void;
  (event: "clarify"): void;
  (event: "regenerate"): void;
  (event: "adopt"): void;
  // U16（负责人裁决 ②）：「不再等待」只停本端等待；「取消出稿」是真取消。
  (event: "abandon"): void;
  (event: "cancelGenerate"): void;
  (event: "toggleContent"): void;
  (event: "toggleFocus"): void;
  (event: "openArtifact", stage: string, artifactId: number): void;
}>();

const inputRef = ref<{ focus: () => void }>();

const hasContent = computed(() => !!props.contentText);

function submit() {
  const text = props.draft.trim();
  if (!text || props.busy) return;
  emit("submit", text);
  emit("update:draft", "");
}

function focusInput() {
  inputRef.value?.focus();
}

defineExpose({ focusInput });
</script>

<style scoped lang="scss">
.stageChat {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  min-width: 0;
}

.chatHeader {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.chatStage {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.chatStageName {
  font-size: 14px;
  color: var(--el-text-color-primary);
}

.chatStageId {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chatTools {
  display: flex;
  gap: 4px;
  flex: none;
}

.chatContent {
  padding: 10px 12px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  max-height: 38%;
  overflow-y: auto;
}

.chatContentBody {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.6;
  color: var(--el-text-color-primary);
}

.chatMessages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.chatMessage {
  max-width: 82%;
  padding: 9px 12px;
  border-radius: var(--ui-radius, 8px);
}

/* ACT: 手册五章 —— 用户蓝框在**右**，AI 深色在**左**。 */
.chatMessageUser {
  align-self: flex-end;
  background: var(--el-color-primary-light-9);
  border: 1px solid var(--el-color-primary-light-5);
}

.chatMessageAi {
  align-self: flex-start;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
}

/* 出稿记录的主标题：阶段全名 + artifact 号，与普通对话文案区分。 */
.chatMessageTitle {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  color: var(--el-text-color-primary);
}

/* 有主标题时，原始摘要退为次要信息（仍保留，审计可追）。 */
.chatMessageTitle + .chatMessageText {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chatMessageText {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.65;
  color: var(--el-text-color-primary);
}

.chatOpenDraft {
  margin: 4px 0 0;
  padding: 0;
  font-size: 12px;
}

.chatHint {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chatHintEmpty {
  padding: 20px 4px;
  text-align: center;
}

.chatHintError {
  color: var(--el-color-danger);
}

.chatFooter {
  flex: none;
  padding: 10px 12px;
  border-top: 1px solid var(--el-border-color-lighter);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chatModelBar {
  display: flex;
  align-items: center;
  min-height: 28px;
}

.chatModelSelect {
  max-width: 100%;
}

.chatActions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}
</style>
