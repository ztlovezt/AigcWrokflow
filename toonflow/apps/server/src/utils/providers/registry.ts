import { readFile } from "@toonflow/file";
import { resolve } from "node:path";
import { z } from "zod";

/**
 * P5-05 统一 Provider/CLI 注册表（Y16/T4）。
 *
 * 口径：
 * * `config/providers/registry.json` 是**唯一声明事实源**（能力/secret_ref/预算/四态/安装指引）；
 * * 四态：`verified`（实测通过）/ `mock`（本地模拟，如实标注）/ `unverified`（缺凭据预留位）/ `blocked`（不可用显式失败）；
 * * **不自动切付费**：探测只做存在性检查（命令是否可执行、服务是否可达、env 是否注入——只查存在性，不读值），
 *   任何通道**不可用 ⇒ 显式失败并给安装指引**，不静默降级到其它付费通道；
 * * secret_ref 只存**环境变量名/凭证种类**，永远不存值。
 */

export type ProviderState = "verified" | "mock" | "unverified" | "blocked";

const capabilitiesSchema = z.strictObject({
  text: z.boolean(), vision: z.boolean(), image: z.boolean(), video: z.boolean(), audio: z.boolean(),
});

const channelSchema = z.strictObject({
  id: z.string().min(1).max(64),
  name: z.string().min(1).max(200),
  type: z.enum(["cli", "api", "local", "mock"]),
  transport: z.enum(["cli-stdio", "http", "local-process"]),
  adapter: z.string().min(1).max(64),
  command: z.string().max(256).optional(),
  /** CLI 参数前缀（如 mock 通道的脚本路径；支持 `{toonflowRoot}` 占位）。 */
  commandArgs: z.array(z.string().max(2048)).optional(),
  endpoint: z.string().max(2048).optional(),
  capabilities: capabilitiesSchema,
  secretRef: z.strictObject({
    kind: z.enum(["none", "env", "subscription"]),
    env: z.string().max(128).optional(),
    note: z.string().max(500),
  }),
  budget: z.strictObject({
    model: z.enum(["free-local", "subscription", "pay-per-use"]),
    note: z.string().max(500),
  }),
  state: z.enum(["verified", "mock", "unverified", "blocked"]),
  stateReason: z.string().max(1000),
  installGuide: z.strictObject({
    checkCommand: z.string().max(500),
    installHint: z.string().max(500),
    verifyCommand: z.string().max(500).optional(),
  }),
  lastVerifiedAt: z.string().max(32).nullable(),
});

const registrySchema = z.strictObject({
  registry_version: z.string(),
  generated: z.string(),
  purpose: z.string(),
  channels: z.array(channelSchema).min(1),
});

export type ProviderChannel = z.infer<typeof channelSchema>;
export type ProviderRegistry = z.infer<typeof registrySchema>;

/** 环境探测结果（只查存在性，不读任何密钥值）。 */
export type ChannelProbe = {
  channelId: string;
  commandPresent?: boolean;
  endpointReachable?: boolean;
  secretEnvPresent?: boolean;
  effectiveState: ProviderState;
  probeNote: string;
};

const registryPath = () => resolve(
  process.env.TOONFLOW_DATA_DIR ? resolve(process.env.TOONFLOW_DATA_DIR, "..") : resolve(import.meta.dirname, "../../../../.."),
  "config/providers/registry.json",
);

export async function loadProviderRegistry(): Promise<ProviderRegistry> {
  const raw = await readFile(registryPath(), "utf8");
  return registrySchema.parse(JSON.parse(raw));
}

export function getChannel(registry: ProviderRegistry, id: string): ProviderChannel {
  const channel = registry.channels.find(item => item.id === id);
  if (!channel) throw new Error(`Provider 通道未登记：${id}`);
  return channel;
}

/** 命令是否存在（只探测，不执行其业务逻辑）。 */
async function commandPresent(command: string): Promise<boolean> {
  const which = process.platform === "win32" ? "where" : "which";
  try {
    const proc = Bun.spawn([which, command], { stdout: "pipe", stderr: "pipe" });
    const code = await proc.exited;
    return code === 0;
  } catch {
    return false;
  }
}

/** 端点是否可达（HEAD/GET 任意 2xx-4xx 都算服务在线）。 */
async function endpointReachable(endpoint: string, timeoutMs = 5000): Promise<boolean> {
  try {
    const url = endpoint.includes("11434") ? `${endpoint.replace(/\/v1\/?$/, "")}/v1/models`
      : endpoint.includes("8188") ? `${endpoint}/system_stats` : endpoint;
    const response = await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
    return response.status < 500;
  } catch {
    return false;
  }
}

/**
 * 逐通道探测并计算**有效状态**。
 * 规则：声明 state 是上限——探测不过 ⇒ 降级为 `blocked`（显式失败），
 * **绝不**因为探测不过而改用其它通道（不自动切付费）。
 */
export async function probeChannel(channel: ProviderChannel): Promise<ChannelProbe> {
  const probe: ChannelProbe = { channelId: channel.id, effectiveState: channel.state, probeNote: "" };
  if (channel.secretRef.kind === "env" && channel.secretRef.env) {
    probe.secretEnvPresent = Boolean(process.env[channel.secretRef.env]);
  }
  if (channel.type === "cli" && channel.command) {
    probe.commandPresent = await commandPresent(channel.command);
    if (!probe.commandPresent) {
      probe.effectiveState = "blocked";
      probe.probeNote = `命令 ${channel.command} 不可执行（未安装或不在 PATH）`;
      return probe;
    }
  }
  if (channel.transport === "http" && channel.endpoint && channel.type !== "api") {
    probe.endpointReachable = await endpointReachable(channel.endpoint);
    if (!probe.endpointReachable) {
      probe.effectiveState = "blocked";
      probe.probeNote = `端点 ${channel.endpoint} 不可达`;
      return probe;
    }
  }
  if (channel.secretRef.kind === "env" && probe.secretEnvPresent === false) {
    probe.effectiveState = "blocked";
    probe.probeNote = `环境变量 ${channel.secretRef.env} 未注入（只查存在性）`;
    return probe;
  }
  // 声明为 blocked/unverified 的通道不因探测通过而升级（状态上调必须靠实测证据）。
  probe.probeNote = channel.state === "verified" ? "探测通过，与已验证声明一致" : `探测通过，但声明为 ${channel.state}（升级需实测证据）`;
  return probe;
}

export async function probeAll(registry: ProviderRegistry): Promise<ChannelProbe[]> {
  return Promise.all(registry.channels.map(channel => probeChannel(channel)));
}

/**
 * 四态矩阵（按**声明态/验收态**分列，供文档与端点输出）。
 * 探测结果作为 `currentEnv` 附注——区分「验收未过」与「已验收但当前环境服务未运行」，
 * **不因服务临时停止而抹掉验收历史**（调用方仍应看 probe.effectiveState 决定可用性）。
 */
export function buildMatrix(registry: ProviderRegistry, probes: ChannelProbe[]) {
  const byState: Record<ProviderState, { id: string; name: string; capabilities: string[]; budget: string; note: string; currentEnv: string }[]> = {
    verified: [], mock: [], unverified: [], blocked: [],
  };
  const probeById = new Map(probes.map(item => [item.channelId, item]));
  for (const channel of registry.channels) {
    const probe = probeById.get(channel.id);
    const envNote = !probe ? "未探测"
      : probe.effectiveState === channel.state ? "当前环境可用"
      : `当前环境受限（${probe.probeNote}）；调用将显式失败，不切通道`;
    byState[channel.state].push({
      id: channel.id,
      name: channel.name,
      capabilities: Object.entries(channel.capabilities).filter(([, on]) => on).map(([key]) => key),
      budget: channel.budget.model,
      note: channel.stateReason,
      currentEnv: envNote,
    });
  }
  return byState;
}
