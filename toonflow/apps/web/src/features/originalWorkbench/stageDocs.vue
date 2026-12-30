<template>
  <section class="stageDocs" aria-label="成果文档">
    <header class="docsHeader">
      <h2>成果文档</h2>
      <span class="docsHint">01 → 09 · 绿色为已采用正式版</span>
    </header>
    <p v-if="!stages.length" class="docsEmpty">尚未登记项目。</p>
    <article
      v-for="stage in stages"
      :key="stage.stage"
      class="docItem"
      :class="{ docItemCurrent: stage.stage === currentStageId, docItemStale: stage.stale }">
      <header class="docItemHead">
        <span class="docStageId">{{ stage.stage }}</span>
        <strong class="docStageName">{{ stage.name }}</strong>
        <span v-if="stage.has_current_artifact && !stage.stale" class="docBadge adopted">✓ 已采用</span>
        <span v-else-if="stage.skipped" class="docBadge skipped">已跳过（未锁稿）</span>
        <span v-else-if="stage.latest_draft?.artifact_id" class="docBadge draft">有草稿（未采用）</span>
        <span v-else class="docBadge">未开始</span>
      </header>
      <p class="docFacts">
        当前产物：{{ stage.has_current_artifact ? `revision ${stage.artifact_revision}` : "无" }}
        <template v-if="stage.stale"> · 需重做：{{ stage.stale_reason }}</template>
      </p>
      <div class="docActions">
        <el-button size="small" text @click="toggleArtifact(stage.stage)">
          {{ expanded === stage.stage ? "收起正文" : "展开正文" }}
        </el-button>
        <el-button size="small" text @click="openFullText(stage.stage)">展开查看</el-button>
        <el-button size="small" text @click="toggleVersions(stage.stage)">
          {{ versionsFor === stage.stage ? "收起历史版本" : "历史版本" }}
        </el-button>
      </div>
      <!-- S09：三轮复核面板（镜头规划 → 生成单元 → 模型专用提示词）。 -->
      <cinedanceReview
        v-if="stage.stage === 'S09' && expanded === stage.stage"
        :payload="stagePayloads[stage.stage] ?? null"
        :projectId="projectId"
        @compiled="refresh(stage.stage)" />
      <pre v-if="expanded === stage.stage" class="docBody">{{ artifactText(stage.stage) }}</pre>
      <div v-if="versionsFor === stage.stage" class="docVersions">
        <p v-if="versionsNote" class="docError">{{ versionsNote }}</p>
        <p v-if="!versions.length" class="docsEmpty">暂无历史版本。</p>
        <div v-for="row in versions" :key="row.lock_id" class="versionItem">
          <span class="versionRev">r{{ row.revision }}</span>
          <span class="versionCurrent" v-if="row.is_current">当前采用</span>
          <span class="versionMeta">{{ row.operator }} · {{ row.reason || "—" }}</span>
          <el-button size="small" text @click="emit('restore', row.lock_id, versionsFor)">切回此版</el-button>
        </div>
      </div>
    </article>

    <!-- 「展开查看」：正文放大弹窗（右栏太窄，长正文读不全）。 -->
    <el-dialog
      v-model="fullTextVisible"
      :title="fullTextTitle"
      width="min(1000px, 92vw)"
      top="5vh"
      append-to-body
      class="docFullTextDialog"
      :style="{ maxHeight: '88vh' }">
      <pre class="docFullTextBody">{{ fullTextContent }}</pre>
    </el-dialog>
  </section>
</template>

<script setup lang="ts">
import { ref } from "vue";
import axios from "axios";
import { stageArtifactContent } from "@/stores/originalWorkbench";
import type { StageRow, VersionRow } from "@/stores/originalWorkbench";
import cinedanceReview from "./cinedanceReview.vue";

const props = defineProps<{ projectId: string; stages: StageRow[]; currentStageId: string }>();
const emit = defineEmits<{ (event: "restore", lockId: number, stage: string): void }>();

const expanded = ref("");
const versionsFor = ref("");
const versions = ref<VersionRow[]>([]);
const versionsNote = ref("");
const artifacts = ref<Record<string, string>>({});
/** S09 的**完整 payload**（三轮复核面板要结构化字段，正文只有 document 文本）。 */
const stagePayloads = ref<Record<string, Record<string, unknown> | null>>({});
/* 「展开查看」弹窗：右栏宽度有限，长正文在栏里读不全 ⇒ 单独放大展示。 */
const fullTextVisible = ref(false);
const fullTextStage = ref("");
const fullTextTitle = ref("");
const fullTextContent = ref("");

function artifactText(stage: string): string {
  return artifacts.value[stage] || "正在载入正文…";
}

/** 打开放大弹窗：没缓存就先拉正文，拉完再显示（不显示「正在载入…」占位）。 */
async function openFullText(stage: string) {
  fullTextStage.value = stage;
  const row = props.stages.find(item => item.stage === stage);
  fullTextTitle.value = row ? `${stage} · ${row.name}` : stage;
  fullTextContent.value = artifactText(stage);
  fullTextVisible.value = true;
  if (!artifacts.value[stage]) {
    artifacts.value = { ...artifacts.value, [stage]: "正在载入正文…" };
    const next = await reloadArtifact(stage);
    artifacts.value = { ...artifacts.value, ...next.artifacts };
    if (fullTextStage.value === stage) fullTextContent.value = next.artifacts[stage] ?? "";
  }
}

/**
 * 外部写操作（编辑修订 / 采用 / 切回）后**作废正文缓存**并重新拉。
 * 不这样右栏会一直显示修订前的旧正文（本地缓存命中，永远不刷新）。
 */
async function refresh(stage: string) {
  const { artifacts: next } = await reloadArtifact(stage);
  artifacts.value = { ...artifacts.value, ...next };
}

async function reloadArtifact(stage: string): Promise<{ artifacts: Record<string, string> }> {
  try {
    const { data } = await axios.get<{ data: { current?: { content?: Record<string, unknown> }; latest_draft?: { content?: Record<string, unknown> } } }>(
      "/api/filmBridge/workbench/stageArtifact",
      { params: { project_id: props.projectId, stage } },
    );
    const text = stageArtifactContent(data.data);
    // S09 的三轮复核要结构化字段 ⇒ 顺手留一份 payload（正文与结构同源）。
    const content = data.data?.current?.content ?? data.data?.latest_draft?.content ?? null;
    stagePayloads.value = { ...stagePayloads.value, [stage]: content };
    return { artifacts: { [stage]: text || "本阶段暂无正文。" } };
  } catch (err) {
    const cause = err as { response?: { data?: { message?: string } } };
    return { artifacts: { [stage]: `正文载入失败：${cause.response?.data?.message || "请求失败"}` } };
  }
}

defineExpose({ refresh });

async function toggleArtifact(stage: string) {
  if (expanded.value === stage) { expanded.value = ""; return; }
  expanded.value = stage;
  if (!artifacts.value[stage]) {
    artifacts.value = { ...artifacts.value, [stage]: "正在载入正文…" };
    const next = await reloadArtifact(stage);
    artifacts.value = { ...artifacts.value, ...next.artifacts };
  }
}

async function toggleVersions(stage: string) {
  if (versionsFor.value === stage) { versionsFor.value = ""; return; }
  versionsFor.value = stage;
  versionsNote.value = "";
  versions.value = [];
  try {
    const { data } = await axios.get<{ data: { versions: VersionRow[] } }>(
      "/api/filmBridge/workbench/versions",
      { params: { project_id: props.projectId, stage } },
    );
    versions.value = data.data?.versions ?? [];
  } catch (err) {
    const cause = err as { response?: { data?: { message?: string } } };
    versionsNote.value = cause.response?.data?.message || "读取历史版本失败";
  }
}
</script>

<style scoped lang="scss">
.stageDocs { display: flex; flex-direction: column; gap: 8px; }
.docsHeader { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.docsHeader h2 { margin: 0; font-size: 14px; }
.docsHint, .docsEmpty, .docFacts { color: var(--el-text-color-secondary); font-size: 11px; }
.docItem { padding: 8px; border: 1px solid var(--el-border-color-lighter); border-radius: var(--ui-radius, 8px); background: var(--el-bg-color); }
.docItemCurrent { border-color: var(--el-color-primary); }
.docItemStale { border-color: var(--el-color-warning); }
.docItemHead { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.docStageId { color: var(--el-color-primary); font-size: 12px; font-weight: 600; }
.docStageName { font-size: 12px; }
.docBadge { padding: 1px 6px; border: 1px solid var(--el-border-color-lighter); border-radius: 999px; font-size: 10px; color: var(--el-text-color-secondary); }
.docBadge.adopted { border-color: #1a9e6c; color: #1a9e6c; }
.docBadge.skipped { border-color: var(--el-color-warning); color: var(--el-color-warning); }
.docBadge.draft { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.docFacts { margin: 4px 0 0; }
.docActions { display: flex; gap: 4px; }
.docBody { max-height: 180px; overflow: auto; margin: 4px 0 0; padding: 6px; border-radius: var(--ui-radius, 8px); background: var(--el-fill-color-lighter); font-size: 11px; white-space: pre-wrap; word-break: break-word; }
.docVersions { display: flex; flex-direction: column; gap: 4px; }
.versionItem { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 11px; }
.versionRev { font-family: monospace; }
.versionCurrent { color: #1a9e6c; }
.versionMeta { color: var(--el-text-color-secondary); min-width: 0; word-break: break-all; }
.docError { color: var(--el-color-danger); font-size: 11px; }

/* 「展开查看」弹窗正文：整屏可滚，字号比右栏内正文大一号。 */
.docFullTextBody {
  max-height: 74vh;
  overflow: auto;
  margin: 0;
  padding: 12px 14px;
  border-radius: var(--ui-radius, 8px);
  background: var(--el-fill-color-lighter);
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
