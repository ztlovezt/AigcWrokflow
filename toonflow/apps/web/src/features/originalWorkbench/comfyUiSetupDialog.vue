<template>
  <el-dialog
    v-model="visible"
    title="ComfyUI 配置助手"
    width="min(760px, calc(100vw - 32px))"
    alignCenter
    appendToBody
    destroyOnClose
    :closeOnClickModal="false"
    :closeOnPressEscape="!busy"
    :showClose="!busy">
    <el-tabs v-model="activeTab" class="setupTabs">
      <el-tab-pane label="连接 ComfyUI" name="connect">
        <div class="fieldRow">
          <el-input
            v-model="endpointInput"
            class="endpointInput"
            placeholder="http://127.0.0.1:8188"
            aria-label="ComfyUI 地址"
            :disabled="busy" />
          <el-button :icon="IconPlugConnected" :loading="detecting" :disabled="busy" @click="detectEndpoint">检测地址</el-button>
        </div>

        <el-alert
          v-if="detectState !== 'idle'"
          class="detectAlert"
          :title="detectMessage"
          :type="detectState === 'ok' ? 'success' : 'error'"
          :closable="false"
          showIcon />

        <p class="fieldHint">
          这个检查只校验地址格式并探测连通性：服务端 <code>POST /api/providers/media/validate</code>
          只校验供应商源码格式（请求体是源码文本，不接受地址），服务端也没有探测任意地址的接口；
          下面的连通性由当前界面直接访问该地址得出（跨域限制下只能确认「连得上」，读不到正文）。
        </p>

        <div class="actionRow">
          <el-button type="primary" :icon="IconPlugConnected" :loading="connecting" :disabled="busy" @click="connectAndSave">
            连接并保存
          </el-button>
        </div>

        <p class="fieldHint">
          「连接并保存」调用 <code>POST /api/providers/media/installLocalComfyui</code>
          安装或原地更新本地 ComfyUI 供应商（无需密钥），并把上面的地址写入连接配置
          <code>settings.mediaProviderConfigs.comfyuiLocal.endpoint</code>；
          供应商源码里的默认地址仍是 <code>http://127.0.0.1:8188</code>。
        </p>
      </el-tab-pane>

      <el-tab-pane label="模型与工作流" name="models">
        <div class="actionRow">
          <el-button :icon="IconRefresh" :loading="loadingModels" :disabled="busy" @click="loadProviderInfo">刷新</el-button>
          <el-text size="small" type="info">来自服务端已安装的本地 ComfyUI 供应商</el-text>
        </div>

        <el-alert
          v-if="providerError"
          class="detectAlert"
          :title="providerError"
          type="error"
          :closable="false"
          showIcon />
        <el-alert
          v-else-if="!provider"
          class="detectAlert"
          title="服务端尚未安装本地 ComfyUI 供应商，请先在「连接 ComfyUI」页签点击「连接并保存」。"
          type="warning"
          :closable="false"
          showIcon />

        <template v-else>
          <h4 class="sectionTitle">可用模型 <el-text type="info">{{ modelRows.length }}</el-text></h4>
          <el-table v-if="modelRows.length" class="modelTable" size="small" :data="modelRows">
            <el-table-column prop="id" label="模型 ID" />
            <el-table-column prop="label" label="显示名称" />
            <el-table-column prop="type" label="类型" width="88" />
          </el-table>
          <el-text v-else type="info">该供应商暂无可用模型</el-text>

          <h4 class="sectionTitle">内置工作流概要</h4>
          <el-alert
            v-if="workflowError"
            class="detectAlert"
            :title="workflowError"
            type="error"
            :closable="false"
            showIcon />
          <template v-else-if="workflowSummary">
            <p class="summaryLine">
              内置工作流 {{ workflowSummary.graphCount }} 段图，共 {{ workflowSummary.nodeCount }} 个节点
            </p>
            <div class="classTagList">
              <el-tag v-for="item in workflowSummary.classTypes" :key="item.name" size="small" type="info">
                {{ item.name }} × {{ item.count }}
              </el-tag>
            </div>
          </template>
          <p class="fieldHint">
            工作流 JSON 由服务端供应商源码内置（<code>apps/server/src/utils/media/localComfyui.ts</code>），
            服务端没有「读取工作流」接口，所以这里只展示概要，不提供该按钮。
          </p>
        </template>
      </el-tab-pane>
    </el-tabs>
  </el-dialog>
</template>

<script setup lang="ts">
import axios from "axios";
import { computed, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import { IconPlugConnected, IconRefresh } from "@tabler/icons-vue";
import { saveSettings, settings } from "@/stores/settings";
import type { MediaProvider, MediaProviderModel } from "@toonflow/provider-web/types";

const visible = defineModel<boolean>({ default: false });
const emit = defineEmits<{ saved: [provider: MediaProvider] }>();

/** 本地 ComfyUI 供应商 ID（与服务端 localComfyuiProviderSource 的 id 一致）。 */
const providerId = "comfyuiLocal";
const defaultEndpoint = "http://127.0.0.1:8188";

const activeTab = ref("connect");
const endpointInput = ref(defaultEndpoint);
const detecting = ref(false);
const connecting = ref(false);
const loadingModels = ref(false);
const detectState = ref<"idle" | "ok" | "fail">("idle");
const detectMessage = ref("");
const provider = ref<MediaProvider>();
const models = ref<MediaProviderModel[]>([]);
const providerError = ref("");
const workflowError = ref("");
const workflowSummary = ref<{ graphCount: number; nodeCount: number; classTypes: { name: string; count: number }[] }>();

const busy = computed(() => detecting.value || connecting.value || loadingModels.value);

const modelRows = computed(() => models.value.map(item => ({
  id: item.id,
  label: item.label,
  type: modelTypeLabel(item.type),
})));

watch(visible, (open) => {
  if (!open) return;
  activeTab.value = "connect";
  detectState.value = "idle";
  detectMessage.value = "";
  void loadProviderInfo();
});

function modelTypeLabel(type: string) {
  return { image: "图片", video: "视频", audio: "音频", text: "文本" }[type] ?? type;
}

function messageOf(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) {
    const payload = error.response?.data as { message?: string } | undefined;
    return payload?.message || error.message || fallback;
  }
  return error instanceof Error ? error.message : fallback;
}

/** 地址格式校验：必须是可解析的 http/https 地址，且不能带账号密码。 */
function parseEndpoint(value: string) {
  let url: URL;
  try { url = new URL(value); }
  catch { throw new Error("地址格式不正确，请填写完整地址，例如 http://127.0.0.1:8188"); }
  if (!["http:", "https:"].includes(url.protocol)) throw new Error("地址只支持 http 或 https");
  if (url.username || url.password) throw new Error("地址不能包含账号密码");
  return url;
}

/**
 * 连通性探测：当前界面直接访问该地址。
 * ACT: 服务端没有探测任意地址的接口（唯一会抓取外链的 /api/providers/media/add 明确拒绝本机与内网地址），
 * 所以这里用 no-cors 的简单请求判「连不连得上」：网络失败会 reject，收到响应即视为可达，
 * 跨域导致的「读不到正文」不算失败，界面上也如实写明这一点。
 */
async function probeEndpoint(endpoint: string) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    await fetch(endpoint, { mode: "no-cors", cache: "no-store", signal: controller.signal });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function detectEndpoint() {
  if (busy.value) return;
  detectState.value = "idle";
  detectMessage.value = "";
  const endpoint = endpointInput.value.trim();
  try { parseEndpoint(endpoint); }
  catch (error) {
    detectState.value = "fail";
    detectMessage.value = messageOf(error, "地址格式不正确");
    ElMessage.error(detectMessage.value);
    return;
  }
  detecting.value = true;
  try {
    if (!(await probeEndpoint(endpoint))) {
      detectState.value = "fail";
      detectMessage.value = `地址无法连接：${endpoint}。请确认本机 ComfyUI 已启动、端口正确，且没有被防火墙拦截。`;
      ElMessage.error(detectMessage.value);
      return;
    }
    await loadProviderInfo();
    detectState.value = "ok";
    detectMessage.value = provider.value
      ? `地址可达（收到 HTTP 响应，跨域限制下读不到正文）；服务端已安装「${provider.value.label}」，可用模型 ${models.value.length} 个。`
      : "地址可达（收到 HTTP 响应，跨域限制下读不到正文）；服务端尚未安装本地 ComfyUI 供应商，请点击「连接并保存」。";
    ElMessage.success("检测完成");
  } catch (error) {
    detectState.value = "fail";
    detectMessage.value = messageOf(error, "检测失败，请重试");
    ElMessage.error(detectMessage.value);
  } finally {
    detecting.value = false;
  }
}

async function connectAndSave() {
  if (busy.value) return;
  const endpoint = endpointInput.value.trim();
  try { parseEndpoint(endpoint); }
  catch (error) {
    ElMessage.error(messageOf(error, "地址格式不正确"));
    return;
  }
  connecting.value = true;
  let installed = false;
  try {
    const { data } = await axios.post<{ code: number; data?: { installed: boolean; updated: boolean; id: string; label: string; revision: string; models: string[] }; message?: string }>(
      "/api/providers/media/installLocalComfyui", {},
    );
    if (data.code !== 200 || !data.data) throw new Error(data.message || "安装本地 ComfyUI 供应商失败");
    installed = true;
    // ACT: 地址写在连接配置里（供应商源码里的 rules 只是默认值），与「设置 → 媒体模型」保存配置同源。
    await saveSettings(current => {
      const configs = current.mediaProviderConfigs as Record<string, Record<string, unknown>> | undefined;
      const previous = configs?.[providerId];
      if (previous !== undefined && (!previous || typeof previous !== "object" || Array.isArray(previous))) {
        throw new Error("媒体供应商配置格式无效");
      }
      if (previous?.endpoint === endpoint) return;
      return { mediaProviderConfigs: { ...configs, [providerId]: { ...previous, endpoint } } };
    });
    ElMessage.success(`已连接并保存：${data.data.label}（${data.data.models.length} 个模型）`);
    await loadProviderInfo();
    if (provider.value) emit("saved", provider.value);
  } catch (error) {
    const message = messageOf(error, "连接失败，请重试");
    ElMessage.error(installed ? `供应商已安装，但地址配置未保存：${message}` : message);
  } finally {
    connecting.value = false;
  }
}

async function loadProviderInfo() {
  loadingModels.value = true;
  providerError.value = "";
  workflowError.value = "";
  try {
    const { data } = await axios.get<{ code: number; data?: MediaProvider[]; message?: string }>("/api/providers/media/list");
    if (data.code !== 200 || !Array.isArray(data.data)) throw new Error(data.message || "读取媒体供应商失败");
    provider.value = data.data.find(item => item.id === providerId);
    models.value = provider.value?.models ?? [];
    const configs = settings.value.mediaProviderConfigs as Record<string, Record<string, unknown>> | undefined;
    const saved = configs?.[providerId]?.endpoint;
    if (typeof saved === "string" && saved.trim()) endpointInput.value = saved.trim();
    await loadWorkflowSummary();
  } catch (error) {
    provider.value = undefined;
    models.value = [];
    providerError.value = messageOf(error, "读取本地 ComfyUI 供应商失败");
  } finally {
    loadingModels.value = false;
  }
}

/** 工作流概要来自服务端内置的供应商源码（源码里没有独立的工作流接口）。 */
async function loadWorkflowSummary() {
  workflowSummary.value = undefined;
  workflowError.value = "";
  try {
    const { data } = await axios.get<{ code: number; data?: { source: string }; message?: string }>("/api/providers/media/source", {
      params: { fileName: `${providerId}.ts` },
      headers: { "x-toonflow-workspace": "1" },
    });
    if (data.code !== 200 || !data.data?.source) throw new Error(data.message || "读取供应商源码失败");
    const counts = new Map<string, number>();
    for (const match of data.data.source.matchAll(/class_type:\s*"([^"]+)"/g)) {
      counts.set(match[1]!, (counts.get(match[1]!) ?? 0) + 1);
    }
    const graphCount = (data.data.source.match(/const graph = \{/g) ?? []).length;
    const classTypes = [...counts.entries()]
      .map(([name, count]) => ({ name, count }))
      .sort((left, right) => right.count - left.count || left.name.localeCompare(right.name));
    workflowSummary.value = {
      graphCount,
      nodeCount: classTypes.reduce((sum, item) => sum + item.count, 0),
      classTypes,
    };
  } catch (error) {
    workflowError.value = messageOf(error, "读取内置工作流概要失败");
  }
}
</script>

<style scoped lang="scss">
.fieldRow {
  display: flex;
  align-items: center;
  gap: 10px;
}

.endpointInput {
  flex: 1;
  min-width: 0;
}

.detectAlert {
  margin-top: 12px;
}

.fieldHint {
  margin: 12px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--el-text-color-secondary);

  code {
    padding: 1px 4px;
    border-radius: 4px;
    background: var(--el-fill-color-light);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 11px;
  }
}

.actionRow {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}

.sectionTitle {
  margin: 20px 0 10px;
  font-size: 14px;
}

.modelTable {
  width: 100%;
}

.summaryLine {
  margin: 0 0 10px;
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.classTagList {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
