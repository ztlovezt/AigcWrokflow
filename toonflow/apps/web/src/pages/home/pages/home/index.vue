<template>
  <div class="homePanel">
    <section class="studioHero" aria-label="创作入口">
      <video class="heroVideo" autoplay muted loop playsinline preload="auto" poster="/media/studio-hero-poster.jpg" aria-hidden="true">
        <source src="/media/studio-hero-loop.mp4" type="video/mp4" />
      </video>
      <div class="heroShade" aria-hidden="true" />
      <div class="heroInner">
        <p class="heroEyebrow">AI STUDIO · 创作空间</p>
        <h1>你好，今天想要创作什么?</h1>
        <p class="heroSubtitle">故事、剧本、资产、镜头与视频提示词，踏进同一个项目。</p>
        <div class="segmented" role="tablist" aria-label="创作模式">
          <button type="button" role="tab" :aria-pressed="creationMode === 'generate'" @click="creationMode = 'generate'">生成</button>
          <button type="button" role="tab" :aria-pressed="creationMode === 'nineStage'" @click="creationMode = 'nineStage'">九阶段</button>
          <button type="button" role="tab" aria-pressed="false" @click="emit('showSection', 'trumanMap')">画布</button>
        </div>

        <div class="studioComposer" :class="{ draggingAttachments }" @dragenter.capture="dragEnterAttachments" @dragover.capture="dragOverAttachments" @dragleave.capture="dragLeaveAttachments" @drop.capture="dropAttachments">
          <div v-if="draggingAttachments" class="attachmentDropOverlay" role="status" aria-live="polite">
            <icon-paperclip :size="20" aria-hidden="true" />
            <strong>松开添加附件</strong>
            <span>图片、视频、文档或代码文件</span>
          </div>
          <input ref="attachmentInput" type="file" :accept="attachmentAccept" multiple hidden :disabled="disabled" @change="selectAttachments" />
          <button class="uploadTile" type="button" :disabled="disabled" aria-label="添加参考附件" title="添加参考附件" @click="attachmentInput?.click()">
            <icon-paperclip :size="18" aria-hidden="true" />
          </button>
          <div class="promptTextArea">
            <attachmentList v-if="promptAttachments.length" class="promptAttachments" :attachments="promptAttachments" removable restorable :disabled="disabled" @remove="promptAttachments.splice($event, 1)" @restore="restoreAttachment" />
            <el-input ref="promptInput" v-model="prompt" type="textarea" :autosize="{ minRows: 3, maxRows: 8 }" resize="none" :disabled="disabled" :placeholder="promptPlaceholder" aria-label="创作描述" @paste.capture="pasteAttachments" />
          </div>
          <div class="composerFooter">
            <div class="composerTools">
              <button class="composerChip accent" type="button" :disabled="disabled" @click="promptInput?.focus()">Agent 模式</button>
              <button class="composerChip" type="button" :disabled="disabled" @click="emit('showSection', 'pluginMarket')">技能</button>
              <workspacePicker ref="promptWorkspacePicker" v-model="workspaceDirectory" :disabled="disabled" />
            </div>
            <div class="sendActions">
              <modelPopover v-model="selectedModel" v-model:reasoningEffort="reasoningEffort" class="modelSelect" :disabled="disabled" />
              <el-button class="voiceButton" text circle :icon="IconMicrophone" :disabled="disabled" aria-label="语音输入" title="当前版本暂未开放语音输入" @click="ElMessage.info('当前版本暂未开放语音输入')" />
              <el-button class="sendButton" type="primary" :circle="!!workspaceDirectory" :icon="workspaceDirectory ? IconArrowUp : IconFolder" :loading="loading" :disabled="disabled || (!!workspaceDirectory && pendingPastes > 0)" :aria-label="workspaceDirectory ? '发送' : '选择工作目录'" @click="workspaceDirectory ? submit() : promptWorkspacePicker?.chooseDirectory()">
                <template v-if="!workspaceDirectory" #default>选择工作目录</template>
              </el-button>
            </div>
          </div>
        </div>
        <p v-if="!workspaceDirectory" class="workspaceHint" role="status">请先选择一个空文件夹作为工作目录，画布和素材会保存在这里。</p>

        <div class="studioPillRow">
          <button class="studioPill" type="button" @click="applyQuickPrompt('把这段故事拆成九阶段创作任务：')">/ 九阶段创作</button>
          <button class="studioPill" type="button" @click="applyQuickPrompt('为这个角色设计外形、性格与首图提示词：')">/ 角色设定 <span class="studioTag new">New</span></button>
          <button class="studioPill" type="button" @click="applyQuickPrompt('把这段文字拆成连贯的分镜画面：')">/ 分镜拆解 <span class="studioTag hot">Hot</span></button>
          <button class="studioPill" type="button" @click="applyQuickPrompt('写一段雨夜街头的电影感镜头：')">/ 电影感镜头</button>
          <button class="studioPill" type="button" @click="emit('showSection', 'explore')">/ 探索灵感</button>
          <button class="studioPill" type="button" @click="emit('showSection', 'pluginMarket')">更多技能 <icon-chevron-right :size="12" aria-hidden="true" /></button>
        </div>
      </div>
    </section>

    <section class="featureSection" aria-labelledby="featureTitle">
      <div class="studioSectionTitle" id="featureTitle">最近上新 <small>从想法到出片的入口</small></div>
      <div class="studioEntryGrid">
        <button class="studioEntryCard studioFeatureHero" type="button" @click="router.push('/original-workbench')">
          <h3>原创九阶段工作台</h3>
          <p>故事 → 锁稿 → 资产 → 分镜 → 拼接 → 工程导出</p>
        </button>
        <button class="studioEntryCard" type="button" @click="emit('showSection', 'trumanMap')">
          <h3>白模预演</h3>
          <p>一句话搭景，导出 GLB 与六视图</p>
        </button>
        <button class="studioEntryCard" type="button" @click="emit('showSection', 'assets')">
          <h3>资产和主体</h3>
          <p>角色 / 场景 / 道具的候选与选用</p>
        </button>
        <button class="studioEntryCard" type="button" @click="router.push('/original-workbench')">
          <h3>镜头墙与拼接</h3>
          <p>逐镜出片、重拍、跳过与工程导出</p>
        </button>
        <button class="studioEntryCard" type="button" @click="emit('showSection', 'projects')">
          <h3>项目</h3>
          <p>继续上次的工作目录与画布</p>
        </button>
        <button class="studioEntryCard" type="button" @click="emit('showSection', 'explore')">
          <h3>探索</h3>
          <p>看看社区正在创作什么</p>
        </button>
        <button class="studioEntryCard" type="button" @click="emit('showSection', 'pluginMarket')">
          <h3>AI 工具</h3>
          <p>节点、技能与外部工具入口</p>
        </button>
      </div>
    </section>

    <section class="contentSection" aria-label="内容区">
      <div class="feedTop">
        <div class="studioTabs" role="tablist" aria-label="内容筛选">
          <button type="button" role="tab" :aria-selected="activeFeed === 'projects'" :class="{ active: activeFeed === 'projects' }" @click="activeFeed = 'projects'">项目</button>
          <button type="button" role="tab" :aria-selected="activeFeed === 'explore'" :class="{ active: activeFeed === 'explore' }" @click="activeFeed = 'explore'">探索</button>
        </div>
        <label class="feedSearch">
          <icon-search :size="15" aria-hidden="true" />
          <input v-model="feedQuery" type="search" placeholder="搜索项目或作品" aria-label="搜索项目或作品" />
        </label>
      </div>
    </section>

    <section v-show="activeFeed === 'projects'" class="previewSection" aria-labelledby="homeProjectsTitle">
      <div class="studioSectionTitle" id="homeProjectsTitle">项目 <button class="moreButton" type="button" @click="emit('showSection', 'projects')">更多<icon-chevron-right :size="16" aria-hidden="true" /></button></div>
      <div class="previewGrid">
        <projectLaunchCard :disabled="disabled" :loading="loading" @create="emit('create')" />
        <projectCard v-for="project in filteredRecentProjects" :key="project.directory" :project="project" :disabled="disabled" @select="emit('open', project)" />
      </div>
    </section>
    <section v-show="activeFeed === 'explore' && filteredExploreProjects.length" class="previewSection" aria-labelledby="homeExploreTitle">
      <div class="studioSectionTitle" id="homeExploreTitle">探索 <button class="moreButton" type="button" @click="emit('showSection', 'explore')">更多<icon-chevron-right :size="16" aria-hidden="true" /></button></div>
      <div class="previewGrid exploreGrid">
        <exploreCard v-for="item in filteredExploreProjects" :key="item.id" :item="item" @click="selectedProjectId = item.id" />
      </div>
    </section>
    <exploreDetail v-if="selectedProjectId" :projectId="selectedProjectId" @close="selectedProjectId = ''" />
  </div>
</template>

<script setup lang="ts">
import { locale, translate } from "@toonflow/i18n/vue";
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from "vue";
import { ElMessage, type InputInstance } from "element-plus";
import { useRouter } from "vue-router";
import { getReadableFileMimeType, readableFileAccept } from "@toonflow/server/documentFormats";
import { getMediaMimeType } from "@toonflow/node-shared/mediaTypes";
import type { ExplorePage, ExploreProject } from "@toonflow/server/channel";
import { IconArrowUp, IconFolder, IconMicrophone, IconPaperclip, IconSearch } from "@tabler/icons-vue";
import modelPopover from "@/components/modelPopover.vue";
import attachmentList from "@/components/agent/attachmentList.vue";
import { createPastedTextFile, readTextAttachment } from "@/components/agent/textAttachments";
import type { AgentAttachment } from "@/components/agent/types";
import { useWorkspaceStore, type Project } from "@/stores/workspace";
import { getClipboardFiles } from "@/lib/clipboard";
import http from "@/lib/http";
import workspacePicker from "@/pages/home/workspacePicker.vue";
import projectCard from "../projects/projectCard.vue";
import projectLaunchCard from "../projects/projectLaunchCard.vue";
import exploreCard from "../explore/exploreCard.vue";
import exploreDetail from "../explore/exploreDetail.vue";

const props = defineProps<{ disabled: boolean; loading: boolean }>();
const emit = defineEmits<{
  // 新建项目卡片不传请求，由外壳选择文件夹新建或打开。
  create: [request?: { directory: string; prompt: string; attachments: AgentAttachment[]; model: string; reasoningEffort: string }];
  // 「九阶段」模式：把一句话创意直接送进原创工作台，不进画布工作区。
  createNineStage: [request: { directory: string; brief: string }];
  open: [project: Project];
  showSection: [section: string];
}>();
const workspaceStore = useWorkspaceStore();
const router = useRouter();
const pageLifetime = new AbortController();
const recentProjects = computed(() => [...workspaceStore.projectList].sort((left, right) => right.lastOpenedAt - left.lastOpenedAt).slice(0, 3));
const exploreProjects = shallowRef<ExploreProject[]>([]);
const activeFeed = ref<"projects" | "explore">("projects");
// 「生成」进画布工作区；「九阶段」把一句话创意送进原创工作台。
const creationMode = ref<"generate" | "nineStage">("generate");
const feedQuery = ref("");
const filteredRecentProjects = computed(() => {
  const query = feedQuery.value.trim().toLowerCase();
  if (!query) return recentProjects.value;
  return recentProjects.value.filter(project => `${project.name || ""} ${project.directory}`.toLowerCase().includes(query));
});
const filteredExploreProjects = computed(() => {
  const query = feedQuery.value.trim().toLowerCase();
  if (!query) return exploreProjects.value;
  return exploreProjects.value.filter(item => `${item.title} ${item.author?.name || ""}`.toLowerCase().includes(query));
});
const selectedProjectId = ref("");
const promptWorkspacePicker = ref<InstanceType<typeof workspacePicker>>();
const workspaceDirectory = ref(workspaceStore.project?.directory ?? "");
const selectedModel = ref("");
const reasoningEffort = ref("");
const prompt = ref("");
const promptInput = ref<InputInstance>();
const promptAttachments = ref<AgentAttachment[]>([]);
const pendingPastes = ref(0);
const attachmentInput = ref<HTMLInputElement>();
const attachmentAccept = `image/*,video/*,${readableFileAccept}`;
const draggingAttachments = ref(false);
let attachmentDragDepth = 0;
const placeholderPhrases = [
  "描述你想创作的内容，让灵感从这里开始…",
  "把一个故事灵感，变成一段精彩的短片…",
  "为你的主角设计独特的外形和性格…",
  "创作一段雨夜街头的电影感镜头…",
  "把这段文字拆解成连贯的分镜画面…",
  "为一场奇幻冒险生成场景和角色…",
  "为你的画面配上一段合适的音乐…",
  "写一段温暖的旁白，讲述这个故事…",
  "设计一支富有想象力的产品宣传片…",
  "从一句话开始，搭建你的创作工作流…",
];
const promptPlaceholder = ref(translate(placeholderPhrases[0]!));

onMounted(() => {
  void loadExploreProjects();
  window.addEventListener("dragend", clearAttachmentDrag, true);
  window.addEventListener("drop", clearAttachmentDrag, true);
  window.addEventListener("blur", clearAttachmentDrag);
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let phraseIndex = 0;
  watch([() => !!prompt.value, locale], ([hasInput], _previous, onCleanup) => {
    if (reduceMotion) {
      promptPlaceholder.value = translate(placeholderPhrases[0]!);
      return;
    }
    if (hasInput) return;
    const segmenter = new Intl.Segmenter(locale.value, { granularity: "grapheme" });
    const phrases = placeholderPhrases.map(phrase => [...segmenter.segment(translate(phrase))].map(part => part.segment));
    let characterCount = 0;
    let deleting = false;
    let timer: ReturnType<typeof setTimeout>;
    promptPlaceholder.value = "";

    function typePlaceholder() {
      const phrase = phrases[phraseIndex]!;
      characterCount += deleting ? -1 : 1;
      promptPlaceholder.value = phrase.slice(0, characterCount).join("");
      let delay = deleting ? 35 : 85;
      if (characterCount === phrase.length) {
        deleting = true;
        delay = 1800;
      } else if (characterCount === 0) {
        deleting = false;
        phraseIndex = (phraseIndex + 1) % placeholderPhrases.length;
        delay = 300;
      }
      timer = setTimeout(typePlaceholder, delay);
    }

    timer = setTimeout(typePlaceholder, 300);
    onCleanup(() => clearTimeout(timer));
  }, { immediate: true });
});

onUnmounted(() => {
  pageLifetime.abort();
  window.removeEventListener("dragend", clearAttachmentDrag, true);
  window.removeEventListener("drop", clearAttachmentDrag, true);
  window.removeEventListener("blur", clearAttachmentDrag);
});
watch(() => props.disabled, disabled => {
  if (disabled) clearAttachmentDrag();
}, { flush: "sync" });

// 首页只预览前 3 个作品：云端未开放或加载失败时不显示该区块，完整列表、错误提示与重试在探索面板。
async function loadExploreProjects() {
  try {
    const result = await http<ExplorePage>({ method: "POST", url: "/api/channel/community/getExploreProjects", signal: pageLifetime.signal, data: { limit: 3 } });
    exploreProjects.value = result.list.slice(0, 3);
  } catch (error) {
    if (!pageLifetime.signal.aborted) console.warn("加载探索作品失败", error);
  }
}

function submit() {
  if (pendingPastes.value) return;
  if (creationMode.value === "nineStage") {
    // 九阶段链路只吃一句话创意；附件没有承载口径，明说而不是静默丢弃。
    if (promptAttachments.value.length) ElMessage.warning("九阶段模式暂不支持附件，附件不会带入工作台；需要附件请改用「生成」模式。");
    emit("createNineStage", { directory: workspaceDirectory.value, brief: prompt.value });
    return;
  }
  emit("create", { directory: workspaceDirectory.value, prompt: prompt.value, attachments: [...promptAttachments.value], model: selectedModel.value, reasoningEffort: reasoningEffort.value });
}

function applyQuickPrompt(prefix: string) {
  prompt.value = prompt.value.trim() ? `${prompt.value.trim()}\n${prefix}` : prefix;
  void nextTick(() => promptInput.value?.focus());
}

async function pasteAttachments(event: ClipboardEvent) {
  if (props.disabled) return;
  pendingPastes.value++;
  try {
    const pending = getClipboardFiles(event, createPastedTextFile);
    if (!pending) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const files = await pending;
    if (!pageLifetime.signal.aborted) addAttachments(files);
  } catch (error) {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!pageLifetime.signal.aborted) ElMessage.error(error instanceof Error ? error.message : "添加附件失败，请重试");
  } finally {
    pendingPastes.value--;
  }
}

function selectAttachments(event: Event) {
  const input = event.target as HTMLInputElement;
  addAttachments(Array.from(input.files ?? []));
  input.value = "";
}

function clearAttachmentDrag() {
  attachmentDragDepth = 0;
  draggingAttachments.value = false;
}

function dragEnterAttachments(event: DragEvent) {
  if (!event.dataTransfer?.types.includes("Files")) return;
  event.preventDefault();
  event.stopPropagation();
  if (props.disabled) return clearAttachmentDrag();
  attachmentDragDepth++;
  draggingAttachments.value = true;
}

function dragOverAttachments(event: DragEvent) {
  if (!event.dataTransfer?.types.includes("Files")) return;
  event.preventDefault();
  event.stopPropagation();
  event.dataTransfer.dropEffect = props.disabled ? "none" : "copy";
  if (props.disabled) return clearAttachmentDrag();
  attachmentDragDepth = Math.max(1, attachmentDragDepth);
  draggingAttachments.value = true;
}

function dragLeaveAttachments(event: DragEvent) {
  if (!draggingAttachments.value) return;
  attachmentDragDepth = Math.max(0, attachmentDragDepth - 1);
  const target = event.currentTarget;
  if (!attachmentDragDepth || (target instanceof Node && event.relatedTarget instanceof Node && !target.contains(event.relatedTarget))) clearAttachmentDrag();
}

function dropAttachments(event: DragEvent) {
  if (!event.dataTransfer?.types.includes("Files")) return;
  event.preventDefault();
  event.stopPropagation();
  clearAttachmentDrag();
  addAttachments(Array.from(event.dataTransfer.files));
}

function addAttachments(files: File[]) {
  if (props.disabled) return;
  for (const file of files) {
    const readableMimeType = getReadableFileMimeType(file.name, file.type);
    const mimeType = readableMimeType ?? getMediaMimeType(file);
    if (!readableMimeType && !/^(image|video)\//.test(mimeType)) {
      ElMessage.warning("只支持图片、视频和受支持的文本或文档文件");
      continue;
    }
    if (!file.size || file.size > 100 * 1024 * 1024) {
      ElMessage.warning("附件不能为空且不能超过 100 MB");
      continue;
    }
    if (mimeType === "text/plain" && file.size > 400000) {
      ElMessage.warning("文本附件不能超过 400 KB（400000 字节），请缩减内容后重试。");
      continue;
    }
    if (promptAttachments.value.length >= 20) {
      ElMessage.warning("每条消息最多添加 20 个附件");
      break;
    }
    promptAttachments.value.push({ name: file.name, path: "", mimeType, file });
  }
}

async function restoreAttachment(index: number) {
  const attachment = promptAttachments.value[index];
  if (attachment?.mimeType !== "text/plain" || props.disabled) return;
  try {
    const text = await readTextAttachment(attachment);
    const currentIndex = promptAttachments.value.indexOf(attachment);
    if (currentIndex < 0 || props.disabled) return;
    prompt.value += `${prompt.value ? "\n" : ""}${text}`;
    promptAttachments.value.splice(currentIndex, 1);
    await nextTick();
    promptInput.value?.focus();
    promptInput.value?.textarea?.setSelectionRange(prompt.value.length, prompt.value.length);
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "取回文本失败，请重试");
  }
}
</script>

<style lang="scss" scoped>
.homePanel {
  max-width: 1040px;
  margin: clamp(32px, 6vh, 64px) auto 0;

  .creationPanel {
    margin-bottom: 56px;

    .brand {
      display: flex;
      align-items: center;
      gap: clamp(8px, 1vw, 12px);
      margin-bottom: 28px;

      .brandLogo {
        flex-shrink: 0;
        width: clamp(28px, 3.4vw, 44px);
        height: clamp(28px, 3.4vw, 44px);

        .dark & {
          filter: invert(1);
        }
      }

      h1 {
        margin: 0;
        font-size: clamp(22px, 3vw, 34px);
        font-weight: 500;
        line-height: 1.3;
        letter-spacing: -0.5px;
      }
    }

    .promptArea {
      position: relative;

      .promptCard {
        position: relative;
        border-radius: calc(var(--ui-radius) * 3);
        border-color: var(--el-border-color-light);
        background: color-mix(in srgb, var(--el-bg-color-overlay) 70%, transparent);
        box-shadow: 0 12px 36px rgb(0 0 0 / 6%), inset 0 1px 0 color-mix(in srgb, var(--el-text-color-primary) 4%, transparent);
        transition: border-color 0.2s, box-shadow 0.2s;

        &:focus-within, &.draggingAttachments {
          border-color: var(--el-color-primary-light-5);
          box-shadow: 0 12px 36px rgb(0 0 0 / 6%), 0 0 0 3px color-mix(in srgb, var(--el-color-primary) 8%, transparent);
        }

        :deep(.el-card__body) {
          padding: 20px 22px 8px;
        }

        .attachmentDropOverlay {
          position: absolute;
          inset: 0;
          z-index: 2;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 4px;
          border-radius: inherit;
          background: var(--el-bg-color);
          color: var(--el-text-color-primary);
          pointer-events: none;

          > svg { color: var(--el-text-color-secondary); }
          strong { font-size: 14px; font-weight: 500; }
          span { color: var(--el-text-color-secondary); font-size: 12px; }
        }

        .promptAttachments {
          margin-bottom: 12px;
        }

        :deep(.el-textarea__inner) {
          padding: 4px 0;
          box-shadow: none;
          background: transparent;
          font-size: 15px;
          line-height: 1.9;
        }

        :deep(.el-card__footer) {
          padding: 8px 14px 14px;
          border-top: 0;
          background: transparent;
        }

        .composerFooter {
          display: flex;
          align-items: center;
          justify-content: space-between;
          flex-wrap: wrap;
          gap: 10px;

          .composerTools {
            display: flex;
            align-items: center;
            flex: 1 1 160px;
            min-width: 0;
            gap: 6px;

            .attachmentButton {
              flex-shrink: 0;
              width: 36px;
              height: 36px;
              margin: 0;
              background: var(--el-fill-color-light);
              color: var(--el-text-color-regular);

              &:hover:not(:disabled) {
                background: var(--el-color-primary-light-9);
                color: var(--el-color-primary);
              }
            }

            :deep(.workspaceButton) {
              max-width: calc(100% - 42px);
              height: 36px;
              margin: 0;
              padding: 0 10px;
              border-radius: calc(var(--ui-radius) * 2);
              color: var(--el-text-color-secondary);
            }
          }

          .sendActions {
            display: flex;
            align-items: center;
            justify-content: flex-end;
            min-width: 0;
            max-width: 100%;
            margin-inline-start: auto;
            gap: 8px;

            .modelSelect {
              min-width: 0;
              max-width: 280px;

              :deep(.modelButton) {
                height: 36px;
                border-radius: calc(var(--ui-radius) * 2);
              }
            }

            .sendButton {
              flex-shrink: 0;
              height: 38px;
              margin: 0;
              border-radius: calc(var(--ui-radius) * 2);

              &.is-circle { width: 38px; border-radius: 50%; }
            }
          }

          @media (max-width: 560px) {
            .composerTools { flex-basis: 100%; }

            .sendActions {
              width: 100%;
              justify-content: space-between;

              .modelSelect { flex: 1; }
            }
          }
        }

        @media (prefers-reduced-motion: reduce) {
          transition: none;
        }
      }

      .workspaceHint {
        margin: 12px 16px 0;
        color: var(--el-text-color-secondary);
        font-size: 12px;
        line-height: 1.7;
      }
    }
  }

  .previewSection {
    margin-bottom: 40px;

    .sectionHeader {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 16px;

      h2 {
        margin: 0;
        font-size: 18px;
        font-weight: 600;
        line-height: 1.5;
      }

      .moreButton {
        display: inline-flex;
        align-items: center;
        flex-shrink: 0;
        gap: 4px;
        min-height: 32px;
        padding: 0 10px 0 12px;
        border: 0;
        border-radius: calc(var(--ui-radius) * 2);
        background: var(--el-color-primary-light-9);
        color: var(--el-color-primary);
        font: inherit;
        font-size: 14px;
        font-weight: 500;
        cursor: pointer;
        transition: background-color 0.2s;

        &:hover { background: var(--el-color-primary-light-8); }
        &:focus-visible { outline: 2px solid var(--el-color-primary); outline-offset: 2px; }
        &:dir(rtl) svg { transform: scaleX(-1); }

        @media (prefers-reduced-motion: reduce) { transition: none; }
      }
    }

    // 最宽 1040px 时项目区排 4 列（新建卡片加最近 3 个项目），卡片接近正方形；探索区 3 个作品排满一行。
    .previewGrid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr));
      gap: 16px;

      &.exploreGrid { grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); }
    }
  }
}
</style>

<style lang="scss" scoped>
.homePanel {
  max-width: 1240px;
  margin: 0 auto;
  // 主视觉按视频 16:9 比例向两侧外扩；外扩量始终小于页面栏距，不会产生横向滚动。
  --heroBleed: clamp(0px, 2.6vw, 44px);
}

.studioHero {
  position: relative;
  min-height: clamp(560px, 68vh, 700px);
  margin: 16px calc(-1 * var(--heroBleed)) 0;
  overflow: hidden;
  border: 1px solid var(--studio-hairline-soft);
  border-radius: 20px;
  background: #1b252a;
  box-shadow: var(--studio-shadow-card);

  .heroVideo,
  .heroShade { position: absolute; inset: 0; width: 100%; height: 100%; }

  .heroVideo {
    object-fit: cover;
    object-position: center 45%;
    opacity: 0.72;
    filter: saturate(0.92) contrast(1.02) brightness(1.04);
  }

  .heroShade {
    background:
      linear-gradient(90deg, rgb(12 16 18 / 62%) 0%, rgb(12 16 18 / 40%) 46%, rgb(12 16 18 / 12%) 100%),
      linear-gradient(180deg, rgb(18 18 18 / 22%) 0%, rgb(18 18 18 / 8%) 44%, rgb(18 18 18 / 72%) 100%);
  }

  .heroInner {
    position: relative;
    z-index: 1;
    padding: clamp(28px, 5vw, 56px);
  }

  .heroEyebrow {
    margin: 0 0 12px;
    color: #a9c9db;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.16em;
  }

  h1 {
    margin: 0;
    color: #fff;
    font-size: clamp(28px, 4vw, 44px);
    font-weight: 600;
    line-height: 1.2;
    letter-spacing: -0.8px;
    text-wrap: pretty;
  }

  .heroSubtitle {
    margin: 14px 0 24px;
    color: rgb(255 255 255 / 72%);
    font-size: 13px;
    line-height: 1.8;
  }

  .segmented {
    display: inline-flex;
    gap: 2px;
    height: 40px;
    padding: 2px;
    border-radius: 99px;
    background: rgb(255 255 255 / 12%);

    button {
      min-width: 96px;
      height: 36px;
      padding: 0 18px;
      border: 0;
      border-radius: 99px;
      background: transparent;
      color: var(--studio-text-secondary);
      font: inherit;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;

      &[aria-pressed="true"] { background: rgb(255 255 255 / 88%); color: #111; }
      &:hover:not([aria-pressed="true"]) { color: #fff; }
      &:focus-visible { outline: 2px solid var(--studio-accent); outline-offset: 2px; }
    }
  }
}

.studioComposer {
  position: relative;
  min-height: 196px;
  margin-top: 26px;
  border: 1px solid rgb(255 255 255 / 10%);
  border-radius: var(--studio-r-lg);
  background: rgb(20 28 32 / 74%);
  box-shadow: var(--studio-shadow-card);
  backdrop-filter: blur(12px);
  transition: border-color 0.16s ease, box-shadow 0.16s ease;

  &:focus-within,
  &.draggingAttachments {
    border-color: var(--studio-accent);
    box-shadow: 0 0 0 1px rgb(0 158 250 / 35%), var(--studio-shadow-card);
  }

  .attachmentDropOverlay {
    position: absolute;
    inset: 0;
    z-index: 3;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    border-radius: inherit;
    background: rgb(20 28 32 / 94%);
    color: #fff;
    pointer-events: none;

    > svg { color: rgb(255 255 255 / 55%); }
    strong { font-size: 14px; font-weight: 500; }
    span { color: rgb(255 255 255 / 55%); font-size: 12px; }
  }

  .uploadTile {
    position: absolute;
    top: 19px;
    left: 20px;
    display: grid;
    place-items: center;
    width: 56px;
    height: 70px;
    border: 0;
    border-radius: var(--studio-r-sm);
    background: rgb(255 255 255 / 7%);
    color: rgb(255 255 255 / 42%);
    cursor: pointer;
    transform: rotate(8deg);

    &:hover { background: rgb(255 255 255 / 14%); color: #fff; }
    &:focus-visible { outline: 2px solid var(--studio-accent); outline-offset: 2px; }
  }

  .promptTextArea {
    position: absolute;
    top: 16px;
    right: 24px;
    bottom: 62px;
    left: 92px;
    display: flex;
    flex-direction: column;
    min-width: 0;

    :deep(.el-textarea) { flex: 1; }
    :deep(.el-textarea__inner) {
      height: 100%;
      min-height: 100%;
      padding: 4px 0;
      border: 0;
      background: transparent;
      box-shadow: none;
      color: #fff;
      font-size: 15px;
      line-height: 1.9;
    }
    :deep(.el-textarea__inner::placeholder) { color: rgb(255 255 255 / 42%); }
  }

  .promptAttachments { margin-bottom: 8px; }

  .composerFooter {
    position: absolute;
    right: 16px;
    bottom: 16px;
    left: 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    height: 34px;

    .composerTools {
      display: flex;
      align-items: center;
      min-width: 0;
      gap: 6px;
    }

    .composerChip {
      height: 32px;
      padding: 0 10px;
      border: 0;
      border-radius: var(--studio-r-sm);
      background: transparent;
      color: rgb(255 255 255 / 78%);
      font: inherit;
      font-size: 12px;
      white-space: nowrap;
      cursor: pointer;

      &:hover { background: rgb(255 255 255 / 10%); color: #fff; }
      &.accent { color: var(--studio-accent); }
      &:focus-visible { outline: 2px solid var(--studio-accent); outline-offset: 2px; }
    }

    :deep(.workspaceButton) {
      max-width: 220px;
      height: 32px;
      margin: 0;
      padding: 0 10px;
      border-radius: var(--studio-r-sm);
      color: rgb(255 255 255 / 68%);
    }

    .sendActions {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      min-width: 0;
      gap: 6px;

      .modelSelect {
        min-width: 0;
        max-width: 240px;
        :deep(.modelButton) { height: 32px; border-radius: var(--studio-r-sm); }
      }

      .voiceButton { width: 32px; height: 32px; margin: 0; color: rgb(255 255 255 / 68%); }
      .sendButton { width: 34px; height: 34px; margin: 0; border-radius: 50%; &.is-circle { width: 34px; } }
    }
  }
}

.workspaceHint {
  margin: 10px 16px 0;
  color: rgb(255 255 255 / 55%);
  font-size: 12px;
  line-height: 1.7;
}

.studioPillRow { justify-content: flex-start; margin-top: 14px; }

.featureSection { margin-top: 40px; }

.studioEntryGrid {
  :deep(.studioEntryCard) { min-height: 152px; }
  :deep(.studioEntryCard:nth-child(3n + 2)) {
    background: linear-gradient(160deg, rgb(255 146 48 / 14%), rgb(26 26 26 / 94%) 58%), var(--studio-card);
  }
  :deep(.studioEntryCard:nth-child(3n + 3)) {
    background: linear-gradient(160deg, rgb(62 207 142 / 12%), rgb(26 26 26 / 94%) 58%), var(--studio-card);
  }
  :deep(.studioFeatureHero) { min-height: 184px; }
}

.contentSection { margin-top: 40px; }

.feedTop {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--studio-hairline-soft);

  .studioTabs {
    display: flex;
    gap: 22px;

    button {
      position: relative;
      height: 32px;
      padding: 0 2px;
      border: 0;
      background: transparent;
      color: var(--studio-text-tertiary);
      font: inherit;
      font-size: 14px;
      cursor: pointer;

      &.active { color: var(--studio-text); font-weight: 500; }
      &.active::after {
        content: "";
        position: absolute;
        right: 0;
        bottom: -11px;
        left: 0;
        height: 2px;
        border-radius: 2px;
        background: var(--studio-accent);
      }
    }
  }

  .feedSearch {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    height: 32px;
    padding: 0 10px;
    border: 1px solid var(--studio-hairline-soft);
    border-radius: var(--studio-r-sm);
    color: var(--studio-text-tertiary);

    input {
      width: 180px;
      border: 0;
      outline: 0;
      background: transparent;
      color: var(--studio-text);
      font: inherit;
      font-size: 12px;
      &::placeholder { color: var(--studio-text-tertiary); }
    }
  }
}

.previewSection { margin-top: 24px; }

.previewGrid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr));
  gap: 16px;

  &.exploreGrid { grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); }
}

.moreButton {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 0 8px 0 10px;
  border: 0;
  border-radius: var(--studio-r-sm);
  background: var(--studio-float);
  color: var(--studio-text-secondary);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
  &:hover { background: var(--studio-float-strong); color: var(--studio-text); }
}

@media (max-width: 760px) {
  .studioHero { min-height: 560px; }
  .studioHero .heroInner { padding: 24px; }
  .studioComposer {
    min-height: 220px;
    .uploadTile { width: 44px; height: 54px; }
    .promptTextArea { left: 74px; bottom: 88px; }
    .composerFooter {
      height: auto;
      flex-wrap: wrap;
      .sendActions { width: 100%; justify-content: space-between; }
    }
  }
  .feedTop { align-items: flex-start; flex-direction: column; }
  .feedSearch { width: 100%; input { width: 100%; } }
}

@media (prefers-reduced-motion: reduce) {
  .studioComposer { transition: none; }
  .heroVideo { display: none; }
}
</style>
