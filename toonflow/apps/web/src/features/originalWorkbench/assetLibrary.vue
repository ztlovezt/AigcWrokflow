<template>
  <section class="assetPanel" aria-label="本剧资产库">
    <header class="panelHead">
      <h2>本剧资产库</h2>
      <span class="d10Badge" :class="{ locked: manifestLocked }">
        {{ manifestLocked ? "清单已人工锁定" : "清单未锁定 · S08/S09 不得出稿" }}
      </span>
      <span v-if="counts.all" class="countNote">
        共 {{ counts.all }} 项 · 已出图 {{ counts.generated }} · 待出图 {{ counts.missing }} ·
        已登记 {{ counts.synced }}
      </span>
    </header>

    <p v-if="bridgeError" class="panelError">平台资产库不可用：{{ bridgeError }}（画布资产仍可查看）</p>

    <div class="toolRow">
      <el-button size="small" type="primary" :loading="syncing" :disabled="!directory" @click="syncCanvasAssets">
        同步画布资产到资产库
      </el-button>
      <el-button size="small" :loading="locking" :disabled="!projectId || counts.synced === 0" @click="lockManifest">
        人工锁定清单
      </el-button>
      <el-button size="small" :loading="loading" :disabled="!directory" @click="reload">重新加载</el-button>
      <el-input v-model="keyword" class="searchInput" size="small" placeholder="搜索名称、编号、状态或场次" />
    </div>

    <!-- 候选板（洋子「画布待选区」）：未归属原图 + 批量上画布 -->
    <div class="boardRow">
      <span class="boardLabel">
        候选板：未归属原图 {{ candidates.length }} 张 · 画布待选区 {{ board.length }} 项
      </span>
      <el-button
        size="small"
        :loading="boardBusy"
        :disabled="!candidates.length"
        @click="putAllOnBoard">
        全部待选图上画布
      </el-button>
      <el-button size="small" :disabled="!board.length" @click="emit('view-board')">查看画布待选区</el-button>
    </div>

    <p class="hintNote">
      资产来源是**画布**：S07 在画布上出的图就是这里的资产。登记为候选后仍需人工确认并选用、
      锁定整份清单，S08/S09 才可出稿。
    </p>

    <div class="panelBody">
      <!-- 左栏：分类与计数（洋子口径） -->
      <nav class="categoryRail" aria-label="资产分类">
        <button
          v-for="item in categories"
          :key="item.id"
          class="categoryItem"
          :class="{ active: category === item.id }"
          type="button"
          @click="category = item.id">
          <span class="categoryName">{{ item.label }}</span>
          <span class="categoryCount">{{ item.count }}</span>
        </button>
      </nav>

      <!-- 中栏：候选板（未归属原图 / 画布待选区） -->
      <div v-if="category === 'candidates' || category === 'board'" class="assetArea">
        <!-- 未归属原图：工作区里有、画布上还没有的图 -->
        <div v-if="category === 'candidates'">
          <div v-if="visibleCandidates.length" class="assetGrid">
            <article v-for="item in visibleCandidates" :key="item.path" class="assetCard">
              <header class="cardHead">
                <span class="cardName">{{ item.name }}</span>
              </header>
              <div class="cardThumb">
                <img v-if="thumbUrls[item.path]" :src="thumbUrls[item.path]" :alt="item.name" loading="lazy" />
                <p v-else class="cardPlaceholder">载入中</p>
              </div>
              <p class="cardMeta">{{ item.matchLabel }}</p>
              <p class="cardScenes">{{ item.path }}</p>
              <p class="cardStatus statusPending">未归属 · 未上画布</p>
              <div class="cardActions">
                <el-button size="small" text @click="putOnBoard(item.path)">放到待选区</el-button>
              </div>
            </article>
          </div>
          <el-empty
            v-else
            :description="loading ? '载入中' : '没有未归属的原图（工作区里的图都已被画布引用）'" />
        </div>

        <!-- 画布待选区：带 onCandidateBoard 标记的画布节点 -->
        <div v-else>
          <div v-if="visibleBoard.length" class="assetGrid">
            <article v-for="item in visibleBoard" :key="item.nodeId" class="assetCard">
              <header class="cardHead">
                <span class="cardName">{{ item.label }}</span>
              </header>
              <div class="cardThumb">
                <img v-if="thumbUrls[item.path]" :src="thumbUrls[item.path]" :alt="item.label" loading="lazy" />
                <p v-else class="cardPlaceholder">载入中</p>
              </div>
              <p class="cardMeta">{{ item.matchLabel }}</p>
              <p class="cardScenes">{{ item.path }}</p>
              <p class="cardStatus statusSelected">已在画布待选区</p>
              <div class="cardActions">
                <el-button size="small" text @click="removeFromBoard(item.path)">移出待选区</el-button>
                <el-button size="small" text @click="emit('goto-canvas', item.nodeId)">在画布中查看</el-button>
              </div>
            </article>
          </div>
          <el-empty v-else :description="loading ? '载入中' : '画布待选区还是空的'" />
        </div>
      </div>

      <!-- 中栏：资产网格 -->
      <div v-else class="assetArea">
        <div v-if="visibleAssets.length" class="assetGrid">
          <article
            v-for="asset in visibleAssets"
            :key="asset.id"
            class="assetCard"
            :class="{ active: selectedId === asset.id }"
            @click="selectedId = asset.id">
            <header class="cardHead">
              <el-checkbox
                :model-value="selectedIds.includes(asset.id)"
                @click.stop
                @change="togglePick(asset.id)" />
              <span class="cardName">{{ asset.name }}</span>
            </header>
            <div class="cardThumb">
              <img v-if="thumbUrls[asset.imagePath]" :src="thumbUrls[asset.imagePath]" :alt="asset.name" loading="lazy" />
              <p v-else class="cardPlaceholder">{{ thumbPlaceholder(asset) }}</p>
            </div>
            <p class="cardMeta">{{ asset.kindLabel }} · {{ asset.id }}</p>
            <p class="cardScenes">{{ asset.scenes.length ? asset.scenes.join("、") : "全剧" }}</p>
            <p class="cardStatus" :class="statusClass(asset)">{{ statusText(asset) }}</p>
          </article>
        </div>
        <el-empty v-else :description="loading ? '载入中' : '没有符合筛选条件的资产'" />
      </div>

      <!-- 右栏：详情与操作 -->
      <aside class="detailPane" aria-label="资产详情">
        <template v-if="activeAsset">
          <h3 class="detailTitle">{{ activeAsset.kindLabel }} · {{ activeAsset.name }}</h3>
          <p class="detailMeta">{{ activeAsset.id }} · {{ activeAsset.scenes.length ? activeAsset.scenes.join("、") : "全剧" }}</p>
          <p class="detailStatus" :class="statusClass(activeAsset)">{{ statusText(activeAsset) }}</p>

          <div class="detailThumb">
            <img v-if="thumbUrls[activeAsset.imagePath]" :src="thumbUrls[activeAsset.imagePath]" :alt="activeAsset.name" />
            <p v-else class="cardPlaceholder">{{ thumbPlaceholder(activeAsset) }}</p>
          </div>

          <p class="detailLabel">画面提示词</p>
          <p class="detailPrompt">{{ activeAsset.prompt || "（画布上还没有提示词）" }}</p>

          <div class="detailActions">
            <el-button
              size="small"
              type="primary"
              :disabled="!activeAsset.nodeId"
              @click="gotoCanvas(activeAsset)">
              {{ activeAsset.hasImage ? "去画布修改" : "去画布生成" }}
            </el-button>
            <el-button
              size="small"
              :loading="busy"
              :disabled="!activeAsset.synced"
              @click="confirmActive">
              人工确认
            </el-button>
            <el-button
              size="small"
              type="success"
              :loading="busy"
              :disabled="!confirmableRevision"
              @click="selectActive">
              {{ activeAsset.selectedRevision ? "重新选用" : "选用" }}
            </el-button>
          </div>

          <template v-if="activeAsset.candidates.length">
            <p class="detailLabel">候选版本</p>
            <ul class="candidateList">
              <li v-for="cand in activeAsset.candidates" :key="cand.revisionId">
                <span>rev{{ cand.revision }}</span>
                <span class="candidateOrigin">{{ originLabel(cand.origin) }}</span>
                <span :class="cand.approval === 'human_confirmed' ? 'okText' : 'pendingText'">
                  {{ cand.approval === "human_confirmed" ? "已确认" : "待确认" }}
                </span>
              </li>
            </ul>
          </template>
        </template>
        <p v-else class="detailEmpty">在左边选一项资产查看详情。</p>
      </aside>
    </div>

    <footer class="batchRow">
      <el-checkbox v-model="selectAllCurrent" :indeterminate="someSelected" @change="toggleSelectAll">
        全选当前筛选中有提示词的资产
      </el-checkbox>
      <el-button size="small" text :disabled="!selectedIds.length" @click="selectedIds = []">清空选择</el-button>
      <span class="batchNote">已选 {{ selectedIds.length }} 项</span>
      <span v-if="counts.pending" class="pendingNote">待确认 {{ counts.pending }} 项 —— 全部确认并锁定后 S08/S09 才可出稿。</span>
    </footer>

    <p v-if="panelNote" class="panelNote">{{ panelNote }}</p>
    <p v-if="panelError" class="panelError">{{ panelError }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import axios from "axios";
import { ElMessage } from "element-plus";
import useWorkspaceFiles from "@/lib/workspaceFiles";
import { describeApiError } from "@/stores/originalWorkbench";

type candidateView = {
  revisionId: number;
  revision: number;
  origin: string;
  approval: string;
  locked: boolean;
};

type assetView = {
  id: string;
  nodeId: string;
  stateId: string;
  kind: string;
  kindLabel: string;
  name: string;
  label: string;
  scenes: string[];
  prompt: string;
  ratio: string;
  size: string;
  imagePath: string;
  hasImage: boolean;
  synced: boolean;
  confirmed: boolean;
  selectedRevision: number;
  candidateCount: number;
  approval: string;
  candidates: candidateView[];
};

type candidateItem = {
  /** 工作区相对路径。 */
  path: string;
  name: string;
  size: number;
  /** 四类视觉匹配标签（规则打标）。 */
  matchType: "turnaround" | "emptyScene" | "shotFrame" | "unknown";
  matchLabel: string;
};

/** 画布待选区里的一个节点。 */
type boardItem = candidateItem & {
  nodeId: string;
  label: string;
};

const props = defineProps<{ directory: string; projectId?: string }>();
const emit = defineEmits<{
  (event: "goto-canvas", nodeId: string): void;
  (event: "view-board", paths?: string[], visible?: boolean): void;
  (event: "refresh"): void;
}>();

const assets = ref<assetView[]>([]);
const counts = ref({ all: 0, generated: 0, missing: 0, synced: 0, pending: 0 });
const manifestLocked = ref(false);
const projectId = ref("");
const bridgeError = ref("");

/* 候选板（洋子「画布待选区」）：未归属原图 + 待选区节点。 */
const candidates = ref<candidateItem[]>([]);
const board = ref<boardItem[]>([]);
const boardBusy = ref(false);

const category = ref("all");
const keyword = ref("");
const selectedId = ref("");
const selectedIds = ref<string[]>([]);
const selectAllCurrent = ref(false);

const loading = ref(false);
const syncing = ref(false);
const locking = ref(false);
const busy = ref(false);
const panelNote = ref("");
const panelError = ref("");

/** 图片缩略图走 blob（工作区文件不进 URL 历史，也便于统一释放）。 */
const thumbUrls = ref<Record<string, string>>({});
/** 读不到的图（文件被删/改名）—— 显示明确提示，不停在「载入中」。 */
const thumbFailed = ref<Record<string, boolean>>({});
const blobUrls: string[] = [];

const categoryDefinitions = [
  { id: "all", label: "全部资产" },
  { id: "character", label: "角色卡" },
  { id: "scene", label: "场景" },
  { id: "prop", label: "道具" },
  { id: "storyboard", label: "分镜图" },
  { id: "missing", label: "暂无图片" },
  { id: "unsynced", label: "未登记" },
  { id: "candidates", label: "未归属原图" },
  { id: "board", label: "画布待选区" },
];

const categories = computed(() => categoryDefinitions.map(item => ({
  ...item,
  count: item.id === "candidates"
    ? candidates.value.length
    : item.id === "board"
      ? board.value.length
      : assets.value.filter(asset => {
    if (item.id === "all") return true;
    if (item.id === "missing") return !asset.hasImage;
    if (item.id === "unsynced") return !asset.synced;
    return asset.kind === item.id;
  }).length,
})));

const filteredAssets = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  return assets.value.filter(asset => {
    if (category.value === "missing" && asset.hasImage) return false;
    if (category.value === "unsynced" && asset.synced) return false;
    if (["character", "scene", "prop", "storyboard"].includes(category.value) && asset.kind !== category.value) return false;
    if (!text) return true;
    return [asset.name, asset.id, asset.label, ...asset.scenes]
      .some(field => field.toLowerCase().includes(text));
  });
});

const visibleAssets = computed(() => filteredAssets.value);

/* 候选（未归属原图）相关计算。 */
const visibleCandidates = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  if (!text) return candidates.value;
  return candidates.value.filter(item =>
    [item.name, item.path, item.matchLabel].some(field => field.toLowerCase().includes(text)));
});

const visibleBoard = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  if (!text) return board.value;
  return board.value.filter(item =>
    [item.label, item.path, item.matchLabel].some(field => field.toLowerCase().includes(text)));
});

const activeAsset = computed(() => assets.value.find(asset => asset.id === selectedId.value) ?? null);

const someSelected = computed(() => {
  const current = filteredAssets.value;
  const picked = current.filter(asset => selectedIds.value.includes(asset.id)).length;
  return picked > 0 && picked < current.length;
});

/** 当前选中资产里「已人工确认」的候选 —— 只有确认过的才能选用（D10）。 */
const confirmableRevision = computed(() => {
  const asset = activeAsset.value;
  if (!asset) return null;
  return asset.candidates.find(cand => cand.approval === "human_confirmed") ?? null;
});

function statusText(asset: assetView): string {
  if (!asset.hasImage) return "待出图";
  if (asset.selectedRevision) return `已选用 rev${asset.selectedRevision}`;
  if (asset.confirmed) return "已人工确认 · 待选用";
  if (asset.synced) return "已登记为候选 · 待人工确认";
  return "画布已出图 · 未登记到资产库";
}

function statusClass(asset: assetView): string {
  if (!asset.hasImage) return "statusMissing";
  if (asset.selectedRevision) return "statusSelected";
  if (asset.confirmed) return "statusConfirmed";
  return "statusPending";
}

function originLabel(origin: string): string {
  return { SYSTEM_AUTO: "系统产出", user_import: "用户导入", generated: "人工触发" }[origin] ?? origin;
}

function releaseThumbs() {
  for (const url of blobUrls.splice(0)) URL.revokeObjectURL(url);
  thumbUrls.value = {};
  thumbFailed.value = {};
}

async function loadThumbs(list: assetView[]) {
  const files = useWorkspaceFiles(props.directory);
  const next: Record<string, string> = {};
  const failed: Record<string, boolean> = {};
  await Promise.all(list.map(async asset => {
    if (!asset.imagePath) return;
    try {
      const buffer = await files.read(asset.imagePath);
      const url = URL.createObjectURL(new Blob([buffer]));
      blobUrls.push(url);
      next[asset.imagePath] = url;
    } catch {
      // 图片读不到（被删/改名）⇒ 明确标注，不让卡片永远停在「载入中」。
      failed[asset.imagePath] = true;
    }
  }));
  thumbUrls.value = next;
  thumbFailed.value = failed;
}

/** 缩略图占位文案：没出图 / 读不到 / 载入中，三态分明。 */
function thumbPlaceholder(asset: assetView): string {
  if (!asset.hasImage) return "暂无图片";
  if (thumbFailed.value[asset.imagePath]) return "图片读不到";
  return "载入中";
}

async function reload() {
  if (!props.directory) return;
  loading.value = true;
  panelError.value = "";
  try {
    // 资产是主数据、候选板是附加信息 ⇒ 候选板取不到时**降级为空**，
    // 不能让可选接口的失败把整份资产也拖成空（那会变成「请求失败 · 无资产」）。
    const [assetResult, candidateResult] = await Promise.allSettled([
      axios.post("/api/workspaces/assetLibrary", { directory: props.directory }),
      axios.post("/api/workspaces/assetCandidates", { directory: props.directory }),
    ]);
    if (assetResult.status === "rejected") {
      panelError.value = describeApiError(assetResult.reason);
      return;
    }
    const { data } = assetResult.value;
    const payload = data.data as {
      projectId: string;
      bridgeError: string;
      manifestLocked: boolean;
      assets: assetView[];
      counts: typeof counts.value;
    };
    projectId.value = payload.projectId || props.projectId || "";
    bridgeError.value = payload.bridgeError || "";
    manifestLocked.value = payload.manifestLocked;
    assets.value = payload.assets ?? [];
    counts.value = payload.counts ?? counts.value;
    if (!assets.value.some(asset => asset.id === selectedId.value)) {
      selectedId.value = assets.value[0]?.id ?? "";
    }
    if (candidateResult.status === "fulfilled") {
      loadCandidates(candidateResult.value.data.data as {
        candidates?: candidateItem[];
        board?: boardItem[];
      });
    } else {
      candidates.value = [];
      board.value = [];
      panelNote.value = "候选板暂时读不到（资产库其余内容不受影响）。";
    }
    // 资产、候选、待选区共用一份缩略图缓存；loadThumbs 是**整体赋值**，
    // 所以必须一次把三类都传进去 —— 分两次加载会把前一次的缓存清空。
    await loadThumbs([
      ...assets.value,
      ...candidates.value.map(item => ({ imagePath: item.path } as assetView)),
      ...board.value.map(item => ({ imagePath: item.path } as assetView)),
    ]);
  } catch (err) {
    panelError.value = describeApiError(err);
  } finally {
    loading.value = false;
  }
}

/** 读候选（未归属原图）与画布待选区。 */
function loadCandidates(payload: { candidates?: candidateItem[]; board?: boardItem[] }) {
  candidates.value = payload.candidates ?? [];
  board.value = payload.board ?? [];
}

/** 把一张候选图放到画布待选区。 */
function putOnBoard(path: string) {
  boardBusy.value = true;
  emit("view-board", [path], true);
}

/** 「全部待选图上画布」：把所有未归属原图放到画布待选区。 */
function putAllOnBoard() {
  if (!candidates.value.length) return;
  boardBusy.value = true;
  emit("view-board", candidates.value.map(item => item.path), true);
}

/** 把一张图移出画布待选区（文件保留，只取消标记）。 */
function removeFromBoard(path: string) {
  boardBusy.value = true;
  emit("view-board", [path], false);
}

/** 把画布上已出的图登记为平台候选（不自动确认、不自动选用）。 */
async function syncCanvasAssets() {
  if (!props.directory) return;
  syncing.value = true;
  panelError.value = "";
  panelNote.value = "";
  try {
    const { data } = await axios.post("/api/workspaces/assetLibrarySync", { directory: props.directory });
    const payload = data.data as { imported: unknown[]; skipped: unknown[]; failed: { reason: string }[] };
    const failed = payload.failed ?? [];
    panelNote.value = failed.length
      ? `已登记 ${payload.imported.length} 项，跳过 ${payload.skipped.length} 项，失败 ${failed.length} 项：${failed[0].reason}`
      : `已登记 ${payload.imported.length} 项，跳过 ${payload.skipped.length} 项（已登记过的不会重复登记）。`;
    await reload();
  } catch (err) {
    panelError.value = describeApiError(err);
  } finally {
    syncing.value = false;
  }
}

async function platformAction(path: string, body: Record<string, unknown>) {
  const { data } = await axios.post(`/api/filmBridge/${path}`, body);
  return data.data;
}

/** 人工确认：确认画布同步进来的那版候选（D10）。 */
async function confirmActive() {
  const asset = activeAsset.value;
  if (!asset || !projectId.value) return;
  const candidate = asset.candidates.find(cand => cand.approval !== "human_confirmed") ?? asset.candidates[0];
  if (!candidate) return;
  busy.value = true;
  panelError.value = "";
  try {
    await platformAction("assets/confirm", {
      project_id: projectId.value,
      revision_id: candidate.revisionId,
      approved_by: "本人",
    });
    panelNote.value = `已人工确认 ${asset.id} rev${candidate.revision}。`;
    await reload();
  } catch (err) {
    panelError.value = describeApiError(err);
  } finally {
    busy.value = false;
  }
}

/** 选用：下游（S08/S09）唯一读入口。 */
async function selectActive() {
  const asset = activeAsset.value;
  const candidate = confirmableRevision.value;
  if (!asset || !candidate || !projectId.value) return;
  busy.value = true;
  panelError.value = "";
  try {
    await platformAction("assets/select", {
      project_id: projectId.value,
      revision_id: candidate.revisionId,
      selected_by: "本人",
    });
    panelNote.value = `已选用 ${asset.id} rev${candidate.revision}。`;
    await reload();
  } catch (err) {
    panelError.value = describeApiError(err);
  } finally {
    busy.value = false;
  }
}

/** 锁定整份清单 —— 锁上之后 S08/S09 才可出稿（Q2 决策）。 */
async function lockManifest() {
  if (!projectId.value) {
    panelError.value = "还没有平台项目编号（平台不可用时无法锁定清单）。";
    return;
  }
  locking.value = true;
  panelError.value = "";
  try {
    await platformAction("assets/lock", { project_id: projectId.value, approved_by: "本人" });
    panelNote.value = "清单已人工锁定，S08/S09 现在可以出稿。";
    await reload();
  } catch (err) {
    panelError.value = describeApiError(err);
  } finally {
    locking.value = false;
  }
}

function togglePick(id: string) {
  const index = selectedIds.value.indexOf(id);
  if (index >= 0) selectedIds.value.splice(index, 1);
  else selectedIds.value.push(id);
}

function toggleSelectAll(checked: unknown) {
  const wanted = filteredAssets.value.filter(asset => asset.prompt.trim()).map(asset => asset.id);
  if (checked === true) selectedIds.value = [...new Set([...selectedIds.value, ...wanted])];
  else selectedIds.value = selectedIds.value.filter(id => !wanted.includes(id));
}

/** 跳到画布：生成或修改都在画布上做。 */
function gotoCanvas(asset: assetView) {
  if (!asset.nodeId) {
    ElMessage.warning("这个资产没有对应的画布节点。");
    return;
  }
  emit("goto-canvas", asset.nodeId);
}

watch(() => props.directory, () => {
  releaseThumbs();
  void reload();
});

/** 弹窗每次打开都重新读一次 —— 候选板状态会随画布操作变化。 */
function refresh() {
  boardBusy.value = false;
  releaseThumbs();
  void reload();
}

onMounted(() => { void reload(); });

defineExpose({ refresh });

onBeforeUnmount(() => { releaseThumbs(); });
</script>

<style scoped>
.assetPanel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  height: 100%;
  padding: 12px;
  box-sizing: border-box;
}

.panelHead {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;

  h2 {
    margin: 0;
    font-size: 15px;
  }
}

.d10Badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 10px;
  color: var(--el-color-warning);
  background: var(--el-color-warning-light-9);

  &.locked {
    color: var(--el-color-success);
    background: var(--el-color-success-light-9);
  }
}

.countNote {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.toolRow {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.searchInput {
  flex: 1;
  min-width: 160px;
}

.boardRow {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.boardLabel {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cardActions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

.hintNote {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.6;
}

.panelBody {
  flex: 1;
  min-height: 0;
  display: flex;
  gap: 10px;
}

.categoryRail {
  width: 116px;
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow-y: auto;
}

.categoryItem {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 8px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--el-text-color-regular);
  font-size: 13px;
  cursor: pointer;
  text-align: left;

  &:hover {
    background: var(--el-fill-color-light);
  }

  &.active {
    background: var(--el-color-primary-light-9);
    color: var(--el-color-primary);
  }
}

.categoryCount {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.assetArea {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
}

.assetGrid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 10px;
}

.assetCard {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  padding: 8px;
  cursor: pointer;
  background: var(--el-bg-color);

  &.active {
    border-color: var(--el-color-primary);
  }
}

.cardHead {
  display: flex;
  align-items: center;
  gap: 6px;
}

.cardName {
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cardThumb {
  margin-top: 6px;
  aspect-ratio: 4 / 3;
  border-radius: 4px;
  background: var(--el-fill-color-lighter);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;

  img {
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
}

.cardPlaceholder {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}

.cardMeta,
.cardScenes,
.cardStatus {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cardStatus {
  &.statusMissing { color: var(--el-color-warning); }
  &.statusSelected { color: var(--el-color-success); }
  &.statusConfirmed { color: var(--el-color-primary); }
}

.detailPane {
  width: 248px;
  flex: none;
  overflow-y: auto;
  border-left: 1px solid var(--el-border-color-lighter);
  padding-left: 10px;
}

.detailTitle {
  margin: 0;
  font-size: 14px;
}

.detailMeta {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.detailStatus {
  margin: 6px 0 0;
  font-size: 12px;
}

.detailThumb {
  margin-top: 8px;
  aspect-ratio: 4 / 3;
  background: var(--el-fill-color-lighter);
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;

  img {
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
}

.detailLabel {
  margin: 10px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.detailPrompt {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.6;
  max-height: 140px;
  overflow-y: auto;
}

.detailActions {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.detailEmpty {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}

.candidateList {
  margin: 4px 0 0;
  padding-left: 16px;
  font-size: 12px;

  li {
    display: flex;
    gap: 8px;
  }
}

.candidateOrigin {
  color: var(--el-text-color-secondary);
}

.okText { color: var(--el-color-success); }
.pendingText { color: var(--el-color-warning); }

.batchRow {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
  font-size: 12px;
}

.batchNote {
  color: var(--el-text-color-secondary);
}

.pendingNote {
  color: var(--el-color-warning);
}

.panelNote {
  margin: 0;
  font-size: 12px;
  color: var(--el-color-success);
}

.panelError {
  margin: 0;
  font-size: 12px;
  color: var(--el-color-danger);
}
</style>
