<template>
  <el-dialog
    v-model="visible"
    title="WorkBuddy · 官方CLI连接"
    width="560px"
    :appendToBody="true"
    class="workbuddyConnectDialog"
    @open="onOpen"
    @close="onClose">
    <div class="dialogBody">
      <p class="dialogLead">首次点登录 / 扫码，用自己的 WorkBuddy 账号授权后选模型聊天。</p>

      <div class="statusLine" :class="{ statusOk: loginStatus === 'connected', statusErr: loginStatus === 'failed' }">
        {{ statusMessage }}
      </div>

      <div v-if="accountLabel" class="accountLine">
        当前账号：<strong>{{ accountLabel }}</strong>
        <span v-if="runtimeVersion" class="runtimeTag">CLI {{ runtimeVersion }}</span>
      </div>

      <div class="formRow">
        <span class="formLabel">官方登录站点</span>
        <el-select v-model="methodId" size="small" class="siteSelect" :disabled="loginStatus === 'checking' || loginStatus === 'awaitingUser'">
          <el-option v-for="item in siteOptions" :key="item.id" :label="item.name || item.id" :value="item.id" />
        </el-select>
      </div>

      <div class="actionRow">
        <el-button type="primary" :loading="loginStatus === 'checking' || loginStatus === 'awaitingUser'" :disabled="busyOther" @click="onLoginClick">
          {{ accountLabel ? "登录 / 扫码 / 换号" : "登录 / 扫码" }}
        </el-button>
        <el-button v-if="loginStatus === 'checking' || loginStatus === 'awaitingUser'" text @click="cancelLogin">取消等待</el-button>
        <el-button :disabled="!accountLabel || busyOther" @click="doLogout">退出登录</el-button>
        <el-button :loading="refreshing" :disabled="busyOther" @click="refreshModels()">刷新模型</el-button>
      </div>

      <div v-if="loginStatus === 'awaitingUser' && officialAuthUrl" class="qrSection">
        <q-r-code :value="officialAuthUrl" :size="220" type="svg" color="#18181b" bgColor="#ffffff" />
        <p class="qrHint">用手机微信扫描上方二维码，或点击下方按钮在浏览器打开本次登录页。</p>
        <div class="qrActions">
          <el-button size="small" type="primary" @click="openAuthPage">用此浏览器打开本次登录页</el-button>
          <el-button size="small" text @click="copyAuthUrl">复制链接</el-button>
        </div>
      </div>

      <div class="localToolsNote">
        <strong>可选：让 WorkBuddy 调用本机工具</strong>
        <p>MCP 工具连接独立于本窗口聊天，不负责拉取会员模型。会员登录只保存在本软件专用目录，不自动复用系统账号；换号不删除聊天。</p>
        <p v-if="healthText" class="healthLine">{{ healthText }}</p>
      </div>

      <p v-if="errorText" class="errorText">{{ errorText }}</p>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import axios from "axios";
import { ElMessage, ElMessageBox } from "element-plus";
import { QRCode } from "tdesign-vue-next";
import { invalidateNodeModels } from "@toonflow/nodes-scaffold/nodeAi";
import { writeClipboardText } from "@/lib/clipboard";
import { refreshModelChoices } from "@/stores/settings";

type AuthMethod = { id: string; name?: string; description?: string };
type LoginState = {
  status: "idle" | "checking" | "awaitingUser" | "connected" | "failed" | "cancelled";
  loginId: string;
  message: string;
  officialAuthUrl?: string;
  expiresAt?: number;
  accountLabel?: string;
  reasonCode?: string;
};
type StatusPayload = {
  available: boolean;
  authenticated: boolean;
  accountLabel: string;
  runtimeVersion: string;
  authMethods: AuthMethod[];
  models: Array<{ id: string; label: string }>;
  message: string;
  reasonCode?: string;
  login: LoginState;
};

const visible = defineModel<boolean>({ default: false });
const emit = defineEmits<{ (event: "connected"): void }>();

const loginStatus = ref<LoginState["status"]>("idle");
const loginId = ref("");
const statusMessage = ref("正在检测…");
const accountLabel = ref("");
const runtimeVersion = ref("");
const authMethods = ref<AuthMethod[]>([]);
const methodId = ref("internal");
const officialAuthUrl = ref("");
const errorText = ref("");
const refreshing = ref(false);
const busyOther = ref(false);
const healthText = ref("");
let pollTimer: ReturnType<typeof setTimeout> | undefined;
let pollToken = 0;

const siteOptions = computed<AuthMethod[]>(() => {
  if (authMethods.value.length) return authMethods.value;
  return [{ id: "internal", name: "国内站 · 微信" }];
});

const requestHeaders = { "x-toonflow-workspace": "1" };

function stopPolling() {
  pollToken++;
  if (pollTimer) clearTimeout(pollTimer);
  pollTimer = undefined;
}

function applyStatus(data: StatusPayload) {
  if (data.authMethods?.length) authMethods.value = data.authMethods;
  if (authMethods.value.length && !authMethods.value.some(item => item.id === methodId.value)) {
    methodId.value = authMethods.value[0]!.id;
  }
  if (data.runtimeVersion) runtimeVersion.value = data.runtimeVersion;
  if (data.login && (data.login.status === "checking" || data.login.status === "awaitingUser" || data.login.status === "failed" || data.login.status === "connected")) {
    applyLogin(data.login);
  } else if (data.authenticated) {
    accountLabel.value = data.accountLabel;
    loginStatus.value = "connected";
    statusMessage.value = data.message;
  } else {
    loginStatus.value = "idle";
    statusMessage.value = data.message || "未登录";
  }
}

function applyLogin(state: LoginState) {
  loginStatus.value = state.status;
  loginId.value = state.loginId || loginId.value;
  statusMessage.value = state.message;
  if (state.status === "awaitingUser" && state.officialAuthUrl) {
    officialAuthUrl.value = state.officialAuthUrl;
  } else if (state.status !== "awaitingUser") {
    officialAuthUrl.value = "";
  }
  if (state.status === "connected") {
    if (state.accountLabel) accountLabel.value = state.accountLabel;
    stopPolling();
    void refreshModels(true);
  } else if (state.status === "failed") {
    stopPolling();
    errorText.value = state.message;
  }
}

async function pollStatus(token: number) {
  try {
    const { data } = await axios.get<{ code: number; data: StatusPayload }>(
      "/api/providers/workbuddy/status", { params: { cached: 1 }, headers: requestHeaders, timeout: 10000 },
    );
    if (token !== pollToken) return;
    const state = data.data.login;
    if (!state) return;
    applyLogin(state);
    if (state.status === "checking" || state.status === "awaitingUser") {
      pollTimer = setTimeout(() => void pollStatus(token), 1200);
    }
  } catch {
    if (token === pollToken) pollTimer = setTimeout(() => void pollStatus(token), 1800);
  }
}

function startPolling() {
  stopPolling();
  const token = pollToken;
  pollTimer = setTimeout(() => void pollStatus(token), 800);
}

async function loadHealthSummary() {
  try {
    const { data } = await axios.get<{ data?: { state?: string; desktopRunning?: boolean; desktopProcesses?: number; lastCheckedAt?: string } }>(
      "/api/providers/workbuddy/health", { headers: requestHeaders, timeout: 10000 },
    );
    const h = data.data;
    if (!h?.lastCheckedAt) return;
    const time = new Date(h.lastCheckedAt).toLocaleTimeString("zh-CN", { hour12: false });
    const desktop = h.desktopRunning ? `桌面客户端在线（${h.desktopProcesses} 进程）` : "桌面客户端未运行";
    healthText.value = `健康监控：每 60s 自动巡检 · 最近 ${time} · ${desktop}`;
  } catch { /* 健康摘要不可用时静默 */ }
}

async function onOpen() {
  errorText.value = "";
  officialAuthUrl.value = "";
  statusMessage.value = "正在检测…";
  stopPolling();
  void loadHealthSummary();
  const token = pollToken;
  // 先用缓存态秒开弹窗；正在登录/等待扫码时继续轻量轮询，未登录时展示可点击的登录入口。
  try {
    const { data } = await axios.get<{ code: number; data: StatusPayload }>(
      "/api/providers/workbuddy/status", { params: { cached: 1 }, headers: requestHeaders, timeout: 10000 },
    );
    if (token !== pollToken) return;
    const state = data.data.login;
    if (state && (state.status === "checking" || state.status === "awaitingUser")) {
      applyLogin(state);
      startPolling();
    } else if (data.data.authenticated) {
      accountLabel.value = data.data.accountLabel;
      loginStatus.value = "connected";
      statusMessage.value = "已读取本机 WorkBuddy 登录态。";
    } else {
      accountLabel.value = "";
      loginStatus.value = "idle";
      statusMessage.value = "未检测到本软件内的 WorkBuddy 登录态，请点击「登录 / 扫码」完成本人授权。";
    }
  } catch (err) {
    if (token === pollToken) errorText.value = describeError(err, "读取 WorkBuddy 状态失败");
  }
}

function onClose() {
  stopPolling();
}

async function onLoginClick() {
  if (accountLabel.value) {
    try {
      await ElMessageBox.confirm(
        `当前已登录「${accountLabel.value}」。换号会先退出当前 WorkBuddy 账号（不删除项目与聊天记录），再弹出新的授权二维码。`,
        "更换 WorkBuddy 账号",
        { confirmButtonText: "换号并扫码", cancelButtonText: "保留当前账号", type: "warning" },
      );
    } catch {
      return;
    }
    await startLogin(true);
    return;
  }
  await startLogin(false);
}

async function startLogin(switchAccount: boolean) {
  stopPolling();
  errorText.value = "";
  officialAuthUrl.value = "";
  loginStatus.value = "checking";
  statusMessage.value = "正在检查本机 WorkBuddy 登录状态…";
  busyOther.value = true;
  try {
    const { data } = await axios.post<{ code: number; data: LoginState }>(
      "/api/providers/workbuddy/login",
      { methodId: methodId.value, switchAccount },
      { headers: requestHeaders, timeout: 30000 },
    );
    applyLogin(data.data);
    if (data.data.status === "checking" || data.data.status === "awaitingUser") startPolling();
    else if (data.data.status === "connected") void refreshModels(true);
  } catch (err) {
    errorText.value = describeError(err, "发起登录失败");
  } finally {
    busyOther.value = false;
  }
}

async function cancelLogin() {
  try {
    await axios.post("/api/providers/workbuddy/loginCancel", { loginId: loginId.value }, { headers: requestHeaders, timeout: 10000 });
    stopPolling();
    loginStatus.value = "cancelled";
    officialAuthUrl.value = "";
    statusMessage.value = "本次授权已取消，未更改账号状态。";
  } catch (err) {
    errorText.value = describeError(err, "取消登录失败");
  }
}

async function doLogout() {
  busyOther.value = true;
  errorText.value = "";
  try {
    await axios.post("/api/providers/workbuddy/logout", {}, { headers: requestHeaders, timeout: 45000 });
    stopPolling();
    accountLabel.value = "";
    loginStatus.value = "idle";
    officialAuthUrl.value = "";
    statusMessage.value = "已退出登录，项目和聊天记录保留。";
    invalidateNodeModels("language");
    await refreshModelChoices(true).catch(() => {});
  } catch (err) {
    errorText.value = describeError(err, "退出登录失败");
  } finally {
    busyOther.value = false;
  }
}

async function refreshModels(fromLogin = false) {
  refreshing.value = true;
  if (!fromLogin) errorText.value = "";
  try {
    const { data } = await axios.get<{ code: number; data: Omit<StatusPayload, "login"> }>(
      "/api/providers/workbuddy/models", { params: { force: 1 }, headers: requestHeaders, timeout: 90000 },
    );
    const payload = data.data;
    if (payload.authenticated) {
      accountLabel.value = payload.accountLabel;
      loginStatus.value = "connected";
      statusMessage.value = payload.message;
      invalidateNodeModels("language");
      await refreshModelChoices(true);
      // 幂等安装媒体供应商，让媒体节点 / 画布图片节点可直接选「WorkBuddy · 会员生图」。
      void axios.post("/api/providers/media/installWorkbuddyImage", {}, { headers: requestHeaders, timeout: 30000 })
        .catch(() => { /* 安装失败不阻断聊天；媒体节点会提示未安装 */ });
      if (fromLogin) {
        ElMessage.success(`WorkBuddy 已连接，已加载 ${payload.models.length} 个会员模型`);
        emit("connected");
      }
    } else if (!fromLogin) {
      errorText.value = payload.message;
    }
  } catch (err) {
    if (!fromLogin) errorText.value = describeError(err, "刷新模型失败");
  } finally {
    refreshing.value = false;
  }
}

function openAuthPage() {
  if (officialAuthUrl.value) window.open(officialAuthUrl.value, "_blank", "noopener,noreferrer");
}

async function copyAuthUrl() {
  if (!officialAuthUrl.value) return;
  try {
    await writeClipboardText(officialAuthUrl.value);
    ElMessage.success("登录链接已复制");
  } catch {
    ElMessage.warning("复制失败，请手动复制浏览器地址栏链接");
  }
}

function describeError(err: unknown, fallback: string): string {
  const resp = (err as { response?: { data?: { message?: string; data?: { reason_code?: string } } } })?.response?.data;
  const msg = resp?.message || (err instanceof Error ? err.message : fallback);
  const code = resp?.data?.reason_code;
  return code ? `${msg}（${code}）` : msg;
}

onBeforeUnmount(stopPolling);
</script>

<style scoped lang="scss">
.dialogBody {
  display: flex;
  flex-direction: column;
  gap: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.dialogLead {
  margin: 0;
}

.statusLine {
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
}

.statusOk {
  background: var(--el-color-success-light-9);
  color: var(--el-color-success-dark-2);
}

.statusErr {
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
}

.accountLine {
  display: flex;
  align-items: center;
  gap: 8px;
}

.runtimeTag {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.formRow {
  display: flex;
  align-items: center;
  gap: 10px;
}

.formLabel {
  flex: none;
  color: var(--el-text-color-primary);
}

.siteSelect {
  flex: 1;
}

.actionRow {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.qrSection {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: #fff;
}

.qrHint {
  margin: 0;
  text-align: center;
  font-size: 12px;
  color: #606266;
}

.qrActions {
  display: flex;
  gap: 8px;
}

.localToolsNote {
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
  color: var(--el-text-color-secondary);
  font-size: 12px;

  p {
    margin: 4px 0 0;
    line-height: 1.6;
  }

  .healthLine {
    color: var(--el-text-color-secondary);
    font-size: 12px;
  }
}

.errorText {
  margin: 0;
  color: var(--el-color-danger);
  word-break: break-word;
}
</style>
