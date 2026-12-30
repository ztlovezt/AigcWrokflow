<template>
  <el-dialog
    v-model="visible"
    :title="detail ? `${detail.nameZh} · 风格与提示词` : '导演风格与色卡 · 当前节点'"
    width="min(1080px, 96vw)"
    top="3vh"
    append-to-body
    class="directorStyleDialog"
    :style="{ maxHeight: '94vh' }"
    @closed="closeDetail">
    <template v-if="!detail">
      <p class="libraryHint">
        与 LIRA 使用同一资料库。先看色卡、参考图和提示词，再应用到当前节点；保留角色、场景和镜头时间。
      </p>
      <div class="libraryToolbar">
        <el-input
          v-model="keyword"
          class="searchInput"
          :prefixIcon="IconSearch"
          placeholder="搜索导演、风格或视觉关键词"
          aria-label="搜索导演、风格或视觉关键词"
          clearable />
        <el-select
          v-model="categoryId"
          class="categorySelect"
          placeholder="请选择"
          aria-label="按分类筛选"
          clearable>
          <el-option label="全部分类" value="" />
          <el-option v-for="category in index?.categories ?? []" :key="category.id" :label="category.name" :value="category.id" />
        </el-select>
        <span class="cardCount">{{ filteredCards.length }} 份</span>
      </div>
      <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" class="libraryAlert" />
      <el-empty v-else-if="!loading && !filteredCards.length" description="这个资料包里没有匹配的导演色卡" />
      <el-skeleton v-else-if="loading" :rows="6" animated class="librarySkeleton" />
      <div v-else class="cardGrid">
        <article v-for="card in pageCards" :key="card.relativePath" class="styleCard">
          <div class="cardHeader">
            <span class="cardNumber">#{{ card.id }}</span>
            <span class="cardIdentity">导演</span>
          </div>
          <h3 class="cardTitle">{{ card.nameZh }}</h3>
          <p class="cardNameEn">{{ card.nameEn }}</p>
          <div class="cardThumb">
            <img v-if="card.thumbnail" :src="directorImageUrl(libraryRoot, card.thumbnail)" :alt="`${card.nameZh} 参考图`" loading="lazy" />
            <span v-else class="cardThumbEmpty">无参考图</span>
          </div>
          <div class="cardSwatches">
            <span v-for="swatch in card.swatches.slice(0, 6)" :key="swatch.code" class="swatch" :style="{ background: swatch.hex }" :title="`${swatch.code} ${swatch.name} ${swatch.hex}`" />
          </div>
          <p class="cardSummary">{{ card.summary || "（这份色卡没有写一句话概述）" }}</p>
          <div class="cardActions">
            <el-button link type="primary" @click="openDetail(card)">查看风格与提示词</el-button>
            <el-button link @click="emit('search', card)">搜索资料↗</el-button>
          </div>
        </article>
      </div>
    </template>

    <template v-else>
      <div class="detailSwatches">
        <span v-for="swatch in detail.swatches" :key="swatch.code" class="swatch" :style="{ background: swatch.hex }" :title="`${swatch.code} ${swatch.name} ${swatch.hex}`" />
      </div>
      <el-tabs v-model="detailTab" class="detailTabs">
        <el-tab-pane label="光色与构图" name="light">
          <h2 class="detailHeading">导演色卡 #{{ detail.id }} — {{ detail.nameEn }} {{ detail.nameZh }}</h2>
          <dl class="detailMeta">
            <div><dt>分类</dt><dd>{{ detail.category }}</dd></div>
            <div><dt>编号</dt><dd>{{ detail.id }}</dd></div>
            <div><dt>国籍</dt><dd>{{ detail.nationality || "—" }}</dd></div>
            <div><dt>活跃年代</dt><dd>{{ detail.activeYears || "—" }}</dd></div>
          </dl>
          <h3 class="detailSectionTitle">一、核心风格一句话</h3>
          <blockquote class="detailQuote">{{ detail.summary || "—" }}</blockquote>
          <h3 class="detailSectionTitle">二、色板构成</h3>
          <el-table :data="detail.swatches" size="small" class="swatchTable">
            <el-table-column prop="code" label="色号" width="70" />
            <el-table-column label="HEX" width="110">
              <template #default="{ row }"><span class="hexValue"><i class="hexDot" :style="{ background: row.hex }" />{{ row.hex }}</span></template>
            </el-table-column>
            <el-table-column prop="name" label="色彩名称" width="120" />
            <el-table-column label="占比" width="80">
              <template #default="{ row }">{{ row.ratio == null ? "—" : `${Math.round(row.ratio * 100)}%` }}</template>
            </el-table-column>
            <el-table-column prop="emotion" label="情绪含义" minWidth="140" />
          </el-table>
          <h3 class="detailSectionTitle">光影特征</h3>
          <ul class="detailList">
            <li v-for="(value, key) in detail.lighting" :key="key">{{ key }}：{{ value }}</li>
          </ul>
          <el-collapse class="sourceCollapse">
            <el-collapse-item title="来源与引用" name="source">
              <ul class="detailList">
                <li v-for="(value, key) in detail.avoid" :key="key">避免：{{ value }}</li>
              </ul>
              <p class="detailNote">{{ detail.note }}</p>
            </el-collapse-item>
          </el-collapse>
        </el-tab-pane>

        <el-tab-pane :label="`影视截图 · ${detail.filmStills.length}`" name="stills">
          <div v-if="detail.filmStills.length" class="stillGrid">
            <figure v-for="still in detail.filmStills" :key="still" class="stillItem">
              <img :src="directorImageUrl(libraryRoot, `${detail.relativePath}/assets/film_stills/${still}`)" :alt="still" loading="lazy" />
              <figcaption>{{ still }}</figcaption>
            </figure>
          </div>
          <el-empty v-else description="这份色卡没有收集影视截图" />
        </el-tab-pane>

        <el-tab-pane label="图片提示词" name="prompts">
          <div class="promptTabs">
            <el-radio-group v-model="promptFile" size="small">
              <el-radio-button v-for="file in detail.promptFiles" :key="file.name" :value="file.name">{{ file.label }}</el-radio-button>
            </el-radio-group>
          </div>
          <pre class="promptText">{{ promptContent || "（这份色卡没有提示词文件）" }}</pre>
        </el-tab-pane>

        <el-tab-pane label="节点应用预览" name="preview">
          <p class="previewHint">{{ previewHint }}</p>
          <pre class="promptText previewText">{{ previewText }}</pre>
          <p class="detailNote">{{ detail.note }}</p>
        </el-tab-pane>
      </el-tabs>
    </template>
    <template #footer>
      <div v-if="!detail" class="libraryFooter">
        <el-button :disabled="page <= 1" @click="page--">上一页</el-button>
        <span class="pageIndicator">{{ page }} / {{ totalPages }}</span>
        <el-button :disabled="page >= totalPages" @click="page++">下一页</el-button>
        <span class="footerSpacer" />
        <el-button :loading="mounting" @click="mountLibrary">挂载 / 管理资料</el-button>
      </div>
      <template v-else>
        <el-button @click="closeDetail">返回资料库</el-button>
        <el-button type="primary" @click="applyDetail">应用到当前节点</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  ElAlert,
  ElButton,
  ElCollapse,
  ElCollapseItem,
  ElDialog,
  ElEmpty,
  ElInput,
  ElMessage,
  ElOption,
  ElRadioButton,
  ElRadioGroup,
  ElSelect,
  ElSkeleton,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
} from "element-plus";
import { IconSearch } from "@tabler/icons-vue";
import {
  directorImageUrl,
  readDirectorCard,
  readDirectorLibraryRoot,
  saveDirectorLibraryRoot,
  scanDirectorLibrary,
  type DirectorCardDetail,
  type DirectorCardSummary,
  type DirectorLibraryIndex,
} from "../directorPalettes";

const visible = defineModel<boolean>({ default: false });
const root = defineModel<string>("root", { default: "" });
// 应用目标类型：资产卡片（图片）与视频镜头的影调段落不同，预览要分别显示。
const targetKind = defineProps<{ targetKind?: "asset" | "video" }>();
const emit = defineEmits<{
  apply: [card: DirectorCardDetail];
  search: [card: DirectorCardSummary];
}>();

const index = ref<DirectorLibraryIndex>();
const loading = ref(false);
const mounting = ref(false);
const errorMessage = ref("");
const keyword = ref("");
const categoryId = ref("");
const page = ref(1);
const pageSize = 16;
const detail = ref<DirectorCardDetail>();
const detailTab = ref("light");
const promptFile = ref("");
// 实际使用的资料包目录。`root` 是对外的 model，写入后要等父组件回传才生效，
// 所以请求与图片一律用这份本地值，不读 model 的即时值。
const libraryRoot = ref("");

const filteredCards = computed(() => {
  const cards = index.value?.cards ?? [];
  const query = keyword.value.trim().toLowerCase();
  return cards.filter(card => {
    if (categoryId.value && card.categoryId !== categoryId.value) return false;
    if (!query) return true;
    const haystack = [card.nameZh, card.nameEn, card.summary, card.categoryName, ...card.swatches.map(item => item.name)]
      .join(" ").toLowerCase();
    return haystack.includes(query);
  });
});

const totalPages = computed(() => Math.max(1, Math.ceil(filteredCards.value.length / pageSize)));
const pageCards = computed(() => filteredCards.value.slice((page.value - 1) * pageSize, page.value * pageSize));

const promptContent = computed(() => {
  if (!detail.value || !promptFile.value) return "";
  return detail.value.promptFiles.find(file => file.name === promptFile.value)?.content ?? "";
});

// 视频镜头：影调风格并进 `detailed_description:` 段；资产卡片：追加到提示词末尾的三行。
const isVideoTarget = computed(() => targetKind.targetKind === "video");
const previewText = computed(() => {
  if (!detail.value) return "";
  return isVideoTarget.value ? detail.value.videoStyleBlock : detail.value.nodePrompt;
});
const previewHint = computed(() => isVideoTarget.value
  ? "应用到视频镜头后并进提示词的 detailed_description 段（光色与运镜风格，不改动其余段落）："
  : "应用到资产卡片后追加到提示词末尾的三行（不改动原提示词）：");

watch([keyword, categoryId], () => { page.value = 1; });
watch(visible, async (open) => {
  if (!open) { detail.value = undefined; return; }
  libraryRoot.value = root.value || "";
  if (!libraryRoot.value) {
    try { libraryRoot.value = await readDirectorLibraryRoot(); }
    catch { /* 没挂载过就保持空，页面会提示去挂载。 */ }
  }
  if (!libraryRoot.value) { errorMessage.value = "还没有挂载资料包，请点「挂载 / 管理资料」选择 directorStyleLibrary 文件夹。"; return; }
  root.value = libraryRoot.value;
  await loadIndex();
});

async function loadIndex() {
  loading.value = true;
  errorMessage.value = "";
  try {
    index.value = await scanDirectorLibrary(libraryRoot.value);
  } catch (error) {
    index.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "读取资料包失败";
  } finally {
    loading.value = false;
  }
}

async function openDetail(card: DirectorCardSummary) {
  try {
    detail.value = await readDirectorCard(libraryRoot.value, card.relativePath);
    detailTab.value = "light";
    promptFile.value = detail.value.promptFiles.find(file => file.name === "conversational_prompts.md")?.name ?? detail.value.promptFiles[0]?.name ?? "";
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "读取色卡详情失败");
  }
}

function closeDetail() {
  detail.value = undefined;
}

function applyDetail() {
  if (!detail.value) return;
  emit("apply", detail.value);
  visible.value = false;
}

/** 挂载 / 管理资料：选文件夹 → 重新扫描（目录改动后平台侧缓存会自动失效）。 */
async function mountLibrary() {
  mounting.value = true;
  try {
    const payload = await fetch("/api/workspaces/selectDirectory", {
      method: "POST",
      headers: { "x-toonflow-workspace": "1" },
    }).then(response => response.json() as Promise<{ data?: { native?: boolean; directory?: string | null } }>);
    const directory = payload?.data?.directory;
    if (!directory) {
      ElMessage.warning(payload?.data?.native === false
        ? "当前不是本机环境，导演风格资料包需要选择本机文件夹"
        : "没有选择文件夹");
      return;
    }
    const scanned = await scanDirectorLibrary(directory);
    libraryRoot.value = await saveDirectorLibraryRoot(directory);
    root.value = libraryRoot.value;
    index.value = scanned;
    errorMessage.value = "";
    ElMessage.success(`已挂载 ${scanned.cardCount} 份导演色卡`);
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "挂载资料包失败");
  } finally {
    mounting.value = false;
  }
}
</script>

<style scoped lang="scss">
.libraryHint {
  margin: 0 0 14px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.libraryToolbar {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-bottom: 14px;
  .searchInput { flex: 1; }
  .categorySelect { width: 200px; }
  .cardCount { color: var(--el-text-color-secondary); font-size: 13px; white-space: nowrap; }
}

.libraryAlert { margin-bottom: 14px; }
.librarySkeleton { padding: 8px 0; }

.cardGrid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.styleCard {
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  padding: 10px 12px 8px;
  background: var(--el-bg-color-overlay);
  display: flex;
  flex-direction: column;
  gap: 6px;
  .cardHeader { display: flex; align-items: center; gap: 8px; }
  .cardNumber { color: var(--el-text-color-secondary); font-size: 12px; }
  .cardIdentity {
    font-size: 11px;
    color: var(--el-color-primary);
    border: 1px solid var(--el-color-primary-light-5);
    border-radius: 4px;
    padding: 0 5px;
  }
  .cardTitle { margin: 0; font-size: 14px; }
  .cardNameEn { margin: 0; font-size: 12px; color: var(--el-text-color-secondary); }
  .cardThumb {
    aspect-ratio: 16 / 9;
    border-radius: 6px;
    overflow: hidden;
    background: var(--el-fill-color-light);
    display: flex;
    align-items: center;
    justify-content: center;
    img { width: 100%; height: 100%; object-fit: cover; display: block; }
  }
  .cardThumbEmpty { font-size: 12px; color: var(--el-text-color-secondary); }
  .cardSummary {
    margin: 0;
    font-size: 12px;
    line-height: 1.5;
    color: var(--el-text-color-regular);
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
    min-height: 54px;
  }
  .cardActions { display: flex; align-items: center; justify-content: space-between; }
}

.cardSwatches, .detailSwatches {
  display: flex;
  gap: 3px;
  .swatch {
    flex: 1;
    height: 12px;
    border-radius: 2px;
    min-width: 10px;
  }
}

.detailSwatches {
  margin-bottom: 14px;
  .swatch { height: 22px; }
}

.libraryFooter {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 16px;
  .pageIndicator { color: var(--el-text-color-secondary); font-size: 13px; }
  .footerSpacer { flex: 1; }
}

.detailHeading { margin: 0 0 12px; font-size: 16px; }
.detailMeta {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  margin: 0 0 16px;
  div { display: flex; gap: 6px; }
  dt { color: var(--el-text-color-secondary); margin: 0; }
  dd { margin: 0; }
}
.detailSectionTitle { margin: 18px 0 8px; font-size: 14px; }
.detailQuote {
  margin: 0;
  padding: 10px 14px;
  border-left: 3px solid var(--el-color-primary);
  background: var(--el-fill-color-light);
  border-radius: 0 6px 6px 0;
  line-height: 1.7;
}
.detailList { margin: 0; padding-left: 20px; line-height: 1.9; font-size: 13px; }
.detailNote { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.7; }
.swatchTable { margin-bottom: 8px; }
.hexValue { display: inline-flex; align-items: center; gap: 6px; }
.hexDot { width: 12px; height: 12px; border-radius: 3px; display: inline-block; }
.sourceCollapse { margin-top: 14px; }

.stillGrid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  .stillItem { margin: 0; }
  img { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 6px; display: block; }
  figcaption { font-size: 11px; color: var(--el-text-color-secondary); margin-top: 4px; overflow-wrap: anywhere; }
}

.promptTabs { margin-bottom: 10px; }
.promptText {
  margin: 0;
  padding: 12px 14px;
  background: var(--el-fill-color-light);
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  max-height: 46vh;
  overflow: auto;
}
.previewHint { margin: 0 0 10px; color: var(--el-text-color-secondary); font-size: 13px; }
.previewText { border-left: 3px solid var(--el-color-primary); }
</style>
