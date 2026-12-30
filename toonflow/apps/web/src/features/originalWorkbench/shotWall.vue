<template>
  <section class="shotWall">
    <header class="panelHead">
      <h2>镜头墙</h2>
      <span v-if="wall" class="wallMeta">
        共 {{ wall.shot_count }} 镜 · 已出 {{ wall.summary.generated }} · 缺 {{ wall.summary.missing }} · 跳过 {{ wall.summary.skipped }}
      </span>
    </header>
    <div class="wallBar">
      <el-input v-model="runIdText" size="small" class="runIdInput" placeholder="Run ID（original 链）" />
      <el-button size="small" :loading="busy" @click="load">加载镜头墙</el-button>
      <el-button
        size="small"
        type="primary"
        plain
        :loading="handoffBusy"
        :disabled="!props.projectId"
        title="S09 镜头清单 → ShotPackage → original 链（O0–O3），拿到 run_id 就能按镜序展示"
        @click="handoffOpen = true"
      >
        交接 → original 链
      </el-button>
      <el-button
        size="small"
        type="primary"
        :disabled="!wall || wall.summary.missing > 0"
        :loading="busyAssembly"
        @click="assemble"
      >一键拼接</el-button>
      <el-button
        size="small"
        :disabled="!wall || wall.summary.missing > 0"
        :loading="busyExport"
        @click="exportDavinci"
      >导出 DaVinci 工程</el-button>
      <el-button
        size="small"
        :disabled="!wall || wall.summary.missing > 0"
        @click="openDavinciGuide"
      >在 Resolve 中导入</el-button>
    </div>
    <p v-if="note" class="wallNote">{{ note }}</p>
    <el-dialog v-model="davinciGuide.visible" title="在 DaVinci Resolve 中导入工程" width="min(720px, 94vw)" appendToBody>
      <ol class="guideSteps">
        <li v-for="(step, index) in davinciGuide.steps" :key="index">{{ step }}</li>
      </ol>
      <p class="guideLabel">工程文件路径（可直接粘进 Resolve 的文件对话框路径栏）</p>
      <p v-if="davinciGuide.xmlPath" class="guidePath mono">{{ davinciGuide.xmlPath }}</p>
      <p v-if="davinciGuide.edlPath" class="guidePath mono">{{ davinciGuide.edlPath }}</p>
      <p v-if="davinciGuide.summary" class="guideSummary">{{ davinciGuide.summary }}</p>
      <p class="guideHint">{{ davinciGuide.hint }}</p>
      <template #footer>
        <el-button size="small" @click="copyDavinciPath">复制 XML 路径</el-button>
        <el-button size="small" @click="openDavinciFolder">打开所在文件夹</el-button>
        <el-button size="small" type="primary" @click="davinciGuide.visible = false">关闭</el-button>
      </template>
    </el-dialog>
    <table v-if="wall" class="wallTable">
      <thead>
        <tr>
          <th>镜序</th><th>shot_id</th><th>单元</th><th>状态</th><th>帧数</th><th>版本</th><th>QA</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="entry in wall.entries" :key="entry.shot_id" :class="'row-' + entry.status">
          <td>{{ entry.ordinal }}</td>
          <td class="mono">{{ entry.shot_id }}</td>
          <td class="mono">{{ entry.unit_id }}</td>
          <td>
            <el-tag size="small" :type="statusTagType(entry.status)">{{ statusLabel(entry.status) }}</el-tag>
          </td>
          <td>{{ entry.frames }}</td>
          <td>{{ entry.versions.length }}</td>
          <td>{{ entry.latest?.qa_verdict || "—" }}</td>
          <td>
            <el-button
              v-if="entry.status === 'generated'"
              size="small"
              :loading="busyUnit === entry.unit_id"
              @click="retake(entry)"
            >重拍</el-button>
            <el-button
              v-if="entry.status === 'missing'"
              size="small"
              type="warning"
              :loading="busyUnit === entry.unit_id"
              @click="skip(entry)"
            >人工跳过</el-button>
          </td>
        </tr>
      </tbody>
    </table>
  </section>

  <el-dialog v-model="handoffOpen" title="交接 → original 链" width="min(560px, 92vw)">
    <p class="panelNote">
      把 S09 的**已采用**镜头清单装配成 ShotPackage 并起跑 original 链（O0–O3），
      拿到 run_id 就能按镜序展示镜头墙。<br />
      出网许可必须由人声明（O0 只核对、不创造许可），下面三项都会随交接留痕。
    </p>
    <div class="handoffForm">
      <label class="handoffLabel">出网许可来源</label>
      <el-input v-model="handoffLicense" size="small" placeholder="如：本地生成链路" />
      <label class="handoffLabel">出网许可证据</label>
      <el-input v-model="handoffEvidence" size="small" placeholder="如：本地部署，无外部素材出网" />
      <label class="handoffLabel">批准人</label>
      <el-input v-model="handoffApprover" size="small" placeholder="如：本人" />
    </div>
    <template #footer>
      <el-button :disabled="handoffBusy" @click="handoffOpen = false">取消</el-button>
      <el-button
        type="primary"
        :loading="handoffBusy"
        :disabled="!handoffLicense.trim() || !handoffEvidence.trim() || !handoffApprover.trim()"
        @click="handoffOriginal"
      >确认交接</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { storeToRefs } from "pinia";
import { useOriginalWorkbenchStore, describeApiError } from "@/stores/originalWorkbench";
import type { ShotWallView } from "@/stores/originalWorkbench";

const props = defineProps<{ operator: string; projectId?: string }>();

const store = useOriginalWorkbenchStore();
const { wall, wallError, wallNote, wallLoading } = storeToRefs(store);
const { loadWall, assetAction, assetGet, setWallNote, setWallError } = store;

const runIdText = ref("");
const busy = computed(() => wallLoading.value);
const busyUnit = ref("");
const busyAssembly = ref(false);
const busyExport = ref(false);
const note = computed(() => wallError.value || wallNote.value);

/* 交接 → original 链（镜头墙的前置：S09 → ShotPackage → O0–O3） */
const handoffOpen = ref(false);
const handoffBusy = ref(false);
const handoffLicense = ref("");
const handoffEvidence = ref("");
const handoffApprover = ref(props.operator || "本人");

function statusLabel(status: string) {
  return { generated: "已出片", missing: "缺镜", skipped: "人工跳过" }[status] || status;
}
const statusTagTypes: Record<string, "success" | "danger" | "warning" | "info"> = {
  generated: "success", missing: "danger", skipped: "warning",
};
function statusTagType(status: string) {
  return statusTagTypes[status] || "info";
}

async function load() {
  try { await loadWall(runIdText.value); } catch { /* 错误已在 store 投影 */ }
}
async function handoffOriginal() {
  if (!props.projectId) { setWallNote("请先登记项目"); return; }
  handoffBusy.value = true;
  setWallNote("");
  try {
    const data = await assetAction("workbench/handoffOriginal", {
      project_id: props.projectId,
      source_ref: { origin: "original" },
      egress_policy: {
        allowed: true,
        license: handoffLicense.value.trim(),
        evidence: handoffEvidence.value.trim(),
      },
      approved_by: handoffApprover.value.trim(),
    });
    runIdText.value = String(data.run_id ?? "");
    handoffOpen.value = false;
    setWallNote(`已交接（run ${data.run_id} · ${data.shot_count} 镜 · ${String(data.state || "")}）—— 正在加载镜头墙`);
    await load();
  } catch (err) {
    setWallNote(describeApiError(err));
  } finally { handoffBusy.value = false; }
}
async function retake(entry: { unit_id: string; shot_id: string }) {
  busyUnit.value = entry.unit_id;
  setWallNote("");
  try {
    const data = await assetAction("shotwall/retake", {
      run_id: wall.value?.run_id, unit_id: entry.unit_id, operator: props.operator || "本人",
    });
    setWallNote(`已重拍：attempt_no=${data.attempt_no}，该镜现有 ${data.versions_total} 个版本（旧版本保留）`);
    await load();
  } catch (err) { setWallNote(describeApiError(err)); } finally { busyUnit.value = ""; }
}
async function skip(entry: { shot_id: string; unit_id: string }) {
  const approvedBy = props.operator || "本人";
  busyUnit.value = entry.unit_id;
  setWallNote("");
  try {
    await assetAction("shotwall/skip", {
      run_id: wall.value?.run_id, shot_id: entry.shot_id,
      approved_by: approvedBy, reason: "页面人工确认跳过",
    });
    setWallNote(`缺镜 ${entry.shot_id} 已人工确认跳过（Decision 已落库，可追责）`);
    await load();
  } catch (err) { setWallNote(describeApiError(err)); } finally { busyUnit.value = ""; }
}
async function assemble() {
  if (!wall.value) return;
  busyAssembly.value = true;
  setWallNote("");
  try {
    const data = await assetAction("assembly/assemble", {
      run_id: wall.value.run_id, operator: props.operator || "本人",
    });
    setWallNote(`已拼接 ${data.clip_count} 镜 → ${String(data.assembly_path || "")}`
      + `（${Math.round(Number(data.bytes || 0) / 1024)} KB，${String(data.output_kind || "")}——预览，非成片）`);
  } catch (err) { setWallNote(describeApiError(err)); } finally { busyAssembly.value = false; }
}
async function exportDavinci() {
  if (!wall.value) return;
  busyExport.value = true;
  setWallNote("");
  try {
    const data = await assetAction("assembly/exportDavinci", { run_id: wall.value.run_id });
    const importVerification = (data.import_verification || {}) as { status?: string };
    const edlNote = data.edl_path ? `；EDL：${String(data.edl_path)}` : "";
    setWallNote(`已导出 DaVinci 工程（FCP7 XML）：${String(data.xml_path || "")}`
      + `（${data.clip_count} 镜 / ${data.total_frames} 帧${edlNote}；`
      + `DaVinci 真实导入验证：${importVerification.status === "pending_manual" ? "待安装后人工确认（File → Import → Timeline，XML/EDL 任一）" : "已验证"}）`);
  } catch (err) { setWallNote(describeApiError(err)); } finally { busyExport.value = false; }
}
const davinciGuide = reactive({
  visible: false,
  steps: [] as string[],
  xmlPath: "",
  edlPath: "",
  summary: "",
  hint: "",
});
async function openDavinciGuide() {
  if (!wall.value) return;
  davinciGuide.visible = true;
  davinciGuide.steps = [];
  davinciGuide.xmlPath = "";
  davinciGuide.edlPath = "";
  davinciGuide.summary = "";
  davinciGuide.hint = "正在读取工程文件清单…";
  try {
    const data = await assetGet("assembly/davinciFiles", { run_id: String(wall.value.run_id) });
    davinciGuide.steps = (data.import_guide || []) as string[];
    davinciGuide.xmlPath = String(data.xml_path || "");
    davinciGuide.edlPath = String(data.edl_path || "");
    const frames = Number(data.total_frames || 0);
    davinciGuide.summary = `共 ${data.clip_count} 镜 / ${frames} 帧（24fps ⇒ ${(frames / 24).toFixed(2)} 秒）`;
    const verification = (data.import_verification || {}) as { status?: string; note?: string };
    davinciGuide.hint = verification.status === "pending_manual"
      ? `待安装后人工确认${verification.note || ""}` : (verification.note || "已验证真实导入");
  } catch (err) {
    davinciGuide.hint = describeApiError(err);
  }
}
async function copyDavinciPath() {
  try {
    await navigator.clipboard.writeText(davinciGuide.xmlPath);
    davinciGuide.hint = "已复制 XML 路径";
  } catch {
    davinciGuide.hint = `复制失败，请手动复制：${davinciGuide.xmlPath}`;
  }
}
async function openDavinciFolder() {
  if (!wall.value) return;
  try {
    const data = await assetAction("assembly/openFolder", { run_id: String(wall.value.run_id) });
    davinciGuide.hint = String(data.message || data.path || "已请求打开所在文件夹");
  } catch (err) { davinciGuide.hint = describeApiError(err); }
}
</script>

<style scoped>
.shotWall {
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  padding: 12px 16px;
  margin-top: 16px;
}
.panelHead {
  display: flex;
  align-items: center;
  gap: 12px;
}
.panelHead h2 {
  margin: 0;
  font-size: 16px;
}
.wallMeta {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.wallBar {
  display: flex;
  gap: 8px;
  margin: 10px 0;
}
.runIdInput {
  width: 240px;
}
.handoffForm {
  display: grid;
  gap: 6px;
  margin-top: 10px;
}
.handoffLabel {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.wallNote {
  color: var(--el-color-primary);
  font-size: 13px;
  margin: 4px 0;
}
.wallTable {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.wallTable th,
.wallTable td {
  border-bottom: 1px solid var(--el-border-color-lighter);
  padding: 6px 8px;
  text-align: left;
}
.wallTable th {
  color: var(--el-text-color-secondary);
  font-weight: 500;
}
.mono {
  font-family: monospace;
  font-size: 12px;
}
.row-missing {
  background: var(--el-color-danger-light-9);
}
.row-skipped {
  background: var(--el-color-warning-light-9);
}
.guideSteps {
  margin: 0 0 14px;
  padding-left: 20px;
  line-height: 1.8;
}
.guideLabel {
  margin: 0 0 6px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.guidePath {
  margin: 0 0 6px;
  padding: 6px 8px;
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  background: var(--el-fill-color-lighter);
  font-size: 12px;
  word-break: break-all;
  user-select: text;
}
.guideSummary {
  margin: 10px 0 4px;
  font-size: 13px;
}
.guideHint {
  margin: 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
  line-height: 1.7;
}
</style>
