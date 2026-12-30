import { basename, dirname, resolve } from "node:path";
import { mkdir, readFile, unlink } from "@toonflow/file";
import { parseSessionEntries, SessionManager } from "@earendil-works/pi-coding-agent";
import type { Request } from "express";
import conf from "@/utils/conf";
import { isLocalHostRequest } from "@/utils/workspace";
import { writeWorkspaceFile, resolveWorkspacePath } from "@/utils/workspace/files";
import {
  branchAgentConversation,
  createAgentConversation,
  getActiveAgentSession,
  getAgentSession,
  listAgentSessions,
  renameAgentSession,
} from "@/agent/runtime/sessions";
import { setAgentPlan } from "@/agent/runtime/plan";
import type { FreePlanAction, FreePermissionPreset, FreeSessionKind, FreeSessionMode } from "@/agent/dsh/turnInput";

/**
 * 免项目会话（自由模式）的会话存储与隔离规则。
 *
 * - 存储根：`<数据目录>/free-sessions/standard` 与 `<数据目录>/free-sessions/repair`。
 *   **`sessionKind: "repair"` 使用独立目录**，其 JSONL 消息**绝不会**写进普通创作会话的目录与历史。
 * - 目录上下文：免项目会话的 `cwd` 是上述存储根，**不是用户项目目录**；文件与媒体工具由
 *   `createAgentToolContext(..., workspaceAvailable = false)` fail-closed。
 * - 会话标志（`zeroSkill` / `mode` / `permissionPreset` 等）持久化为 JSONL 里的
 *   `toonflowFreeSessionMeta` custom 条目：跟随会话文件走，Fork 时自然继承到该轮的值。
 */

export const freeSessionMetaType = "toonflowFreeSessionMeta";

export type FreeSessionMeta = {
  sessionKind: FreeSessionKind;
  zeroSkill: boolean;
  mode: FreeSessionMode;
  permissionPreset?: FreePermissionPreset;
  enabledSkillIds?: string[];
};

export function isFreeSessionRequest(req: Request) {
  return isLocalHostRequest(req);
}

/** 免项目会话存储根（`standard` 与 `repair` 物理隔离）。 */
export function freeSessionRoot(kind: FreeSessionKind = "standard") {
  return resolve(dirname(conf.path), "free-sessions", kind === "repair" ? "repair" : "standard");
}

export async function ensureFreeSessionRoot(kind: FreeSessionKind = "standard") {
  const root = freeSessionRoot(kind);
  await mkdir(resolve(root, ".agent", "sessions"), { recursive: true });
  return root;
}

function normalizeMeta(data?: Partial<FreeSessionMeta> | null): FreeSessionMeta {
  return {
    sessionKind: data?.sessionKind === "repair" ? "repair" : "standard",
    zeroSkill: data?.zeroSkill === true,
    mode: data?.mode === "plan" || data?.mode === "goal" ? data.mode : "standard",
    ...(data?.permissionPreset ? { permissionPreset: data.permissionPreset } : {}),
    ...(data?.enabledSkillIds ? { enabledSkillIds: data.enabledSkillIds } : {}),
  };
}

export function readFreeSessionMeta(history: SessionManager): FreeSessionMeta {
  const entry = history.getBranch().findLast(item => item.type === "custom" && item.customType === freeSessionMetaType);
  return normalizeMeta(entry?.type === "custom" ? (entry.data as Partial<FreeSessionMeta>) : undefined);
}

/** 把 `mode` 与 `planAction` 落到会话计划状态与 meta。 */
export function applyFreeSessionMode(
  history: SessionManager,
  mode: FreeSessionMode | undefined,
  planAction: FreePlanAction | undefined,
) {
  if (!mode && !planAction) return;
  if (mode === "plan") setAgentPlan(history, true);
  if (planAction === "resume") setAgentPlan(history, false);
  if (planAction === "discard") {
    setAgentPlan(history, false);
    history.appendCustomEntry("toonflowPlanDiscarded", { discardedAt: new Date().toISOString() });
  }
  if (mode) {
    const current = readFreeSessionMeta(history);
    history.appendCustomEntry(freeSessionMetaType, { ...current, mode });
  }
}

/** 把会话 meta 写入已存在的会话 JSONL（创建后或参数更新时调用）。 */
export async function writeSessionMeta(cwd: string, sessionFile: string, meta: FreeSessionMeta) {
  const { path } = await resolveWorkspacePath(cwd, `.agent/sessions/${sessionFile}`);
  const history = SessionManager.open(path, dirname(path), cwd);
  history.appendCustomEntry(freeSessionMetaType, normalizeMeta(meta));
  if (meta.mode === "plan") setAgentPlan(history, true);
  await writeWorkspaceFile(path, [history.getHeader(), ...history.getEntries()].map(entry => JSON.stringify(entry)).join("\n") + "\n");
}

/** 创建免项目会话（落在 free-sessions 目录下）。 */
export async function createFreeSession(input: {
  sessionKind: FreeSessionKind;
  zeroSkill: boolean;
  mode: FreeSessionMode;
  permissionPreset?: FreePermissionPreset;
  enabledSkillIds?: string[];
  title?: string;
}) {
  const cwd = await ensureFreeSessionRoot(input.sessionKind);
  const session = await createAgentConversation(cwd);
  const sessionFile = (session as { file: string }).file;
  const path = resolve(cwd, ".agent", "sessions", sessionFile);
  const history = SessionManager.open(path, dirname(path), cwd);
  history.appendCustomEntry(freeSessionMetaType, {
    sessionKind: input.sessionKind,
    zeroSkill: input.zeroSkill,
    mode: input.mode,
    ...(input.permissionPreset ? { permissionPreset: input.permissionPreset } : {}),
    ...(input.enabledSkillIds ? { enabledSkillIds: input.enabledSkillIds } : {}),
  });
  if (input.title?.trim()) history.appendSessionInfo(input.title.trim());
  await writeWorkspaceFile(path, [history.getHeader(), ...history.getEntries()].map(entry => JSON.stringify(entry)).join("\n") + "\n");
  return { ...(await getAgentSession(cwd, path)), cwd, sessionKind: input.sessionKind, zeroSkill: input.zeroSkill, mode: input.mode };
}

/** 读取会话文件对应的 meta（供 runTurn 取 `zeroSkill` 等持久标志）。 */
export async function readSessionMetaFromFile(cwd: string, sessionFile: string): Promise<FreeSessionMeta> {
  const path = resolve(cwd, ".agent", "sessions", sessionFile);
  try {
    const raw = await readFile(path, "utf-8");
    const entries = raw.split("\n").filter(line => line.trim()).map(line => JSON.parse(line) as { type?: string; customType?: string; data?: FreeSessionMeta });
    const meta = entries.filter(entry => entry.type === "custom" && entry.customType === freeSessionMetaType).pop();
    return normalizeMeta(meta?.data);
  } catch {
    return { sessionKind: "standard", zeroSkill: false, mode: "standard" };
  }
}

/**
 * 按消息 id（洋子 `hTi.fromMessageId`）Fork 会话。
 *
 * `fromMessageId` 既可以是 JSONL entry 的 `id`，也可以是消息 `messageId`
 * （`toonflowUserMessage` 记录里的 `messageId`）。找不到时 400，不静默 Fork 到末尾。
 */
export async function forkFreeSession(cwd: string, sessionFile: string, options: { fromMessageId?: string; entryId?: string; title?: string }) {
  const { path } = await resolveWorkspacePath(cwd, `.agent/sessions/${sessionFile}`);
  const entries = parseSessionEntries(await readFile(path, "utf-8")) as {
    id?: string; type?: string; customType?: string; message?: { role?: string };
    data?: { messageId?: string };
  }[];
  let entryId = options.entryId;
  if (!entryId && options.fromMessageId) {
    const target = entries.find(item => item.id === options.fromMessageId)
      ?? entries.find(item => item.customType === "toonflowUserMessage" && item.data?.messageId === options.fromMessageId);
    if (!target?.id) throw Object.assign(new Error(`未找到要分叉的消息：${options.fromMessageId}`), { status: 400 });
    entryId = target.id;
  }
  const branched = (await branchAgentConversation(cwd, path, { ...(entryId ? { entryId } : {}) })) as { file: string };
  const targetPath = resolve(cwd, ".agent", "sessions", branched.file);
  if (options.title?.trim()) await renameAgentSession(cwd, targetPath, options.title.trim());
  return getAgentSession(cwd, targetPath);
}

/** 删除免项目会话（仅允许删免项目根下的普通 JSONL 文件；运行中的会话拒绝删）。 */
export async function deleteFreeSession(cwd: string, sessionFile: string) {
  const { path } = await resolveWorkspacePath(cwd, `.agent/sessions/${sessionFile}`);
  if (getActiveAgentSession(path)) {
    throw Object.assign(new Error("会话正在生成回复，请先取消再删除"), { status: 409 });
  }
  await unlink(path);
  return { deleted: true, sessionFile: basename(path) };
}

export { listAgentSessions };

/** 进程内活动回合表：键为会话绝对路径，供 `cancelTurn` 按会话或按 `runId` 取消。 */
const activeTurns = new Map<string, { runId: string; cwd: string; abort: () => void; finished: Promise<void> }>();

export function registerFreeTurn(cwd: string, sessionFile: string, turn: { runId: string; abort: () => void; finished: Promise<void> }) {
  const record = { ...turn, cwd };
  activeTurns.set(resolve(cwd, ".agent", "sessions", sessionFile), record);
  return () => {
    const key = resolve(cwd, ".agent", "sessions", sessionFile);
    if (activeTurns.get(key) === record) activeTurns.delete(key);
  };
}

/**
 * 取消免项目会话的回合：立即触发 `AbortController`，并等待其收尾（最多等 5 秒）。
 * 模型流与工具执行都挂在这个 signal 上（`runtime/index.ts` 的 `AbortSignal.any`），
 * 信号触发后工具在下一步执行前即中止。
 */
export async function cancelFreeSessionTurn(cwd: string, options: { sessionFile?: string; runIds?: string[] }) {
  const targets: { runId: string; abort: () => void; finished: Promise<void> }[] = [];
  if (options.sessionFile) {
    const found = activeTurns.get(resolve(cwd, ".agent", "sessions", options.sessionFile));
    if (found) targets.push(found);
  }
  for (const [key, turn] of activeTurns) {
    if (options.runIds?.includes(turn.runId) || (key.startsWith(`${resolve(cwd)}`) && options.runIds?.length === 0)) {
      if (!targets.includes(turn)) targets.push(turn);
    }
  }
  if (!targets.length) return { cancelled: false, runIds: [], waitedMs: 0 };
  const started = Date.now();
  targets.forEach(turn => turn.abort());
  await Promise.race([
    Promise.all(targets.map(turn => turn.finished.catch(() => undefined))),
    new Promise(resolvePromise => setTimeout(resolvePromise, 5000)),
  ]);
  return { cancelled: true, runIds: targets.map(turn => turn.runId), waitedMs: Date.now() - started };
}
