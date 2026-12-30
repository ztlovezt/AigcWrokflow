/**
 * T-07：跨窗口冲突检测（**只读提示**，不做自动合并）。
 *
 * 口径：每个打开的窗口用心跳登记自己正在看的工作区目录与面板；
 * 同一目录出现 **>1 个活跃窗口** ⇒ 各窗口收到提示「另一个窗口正在操作
 * 同一项目」。心跳 30 秒未续 ⇒ 视为已关闭（崩溃/断网也会自然过期）。
 *
 * 为什么独立做而不是复用 MCP 控制连接：控制连接只在「启用 MCP + token」
 * 时存在，窗口冲突提示**不能依赖可选开关**。
 */

export type PresenceInfo = {
  windowId: string;
  directory: string;
  panel: string;
  at: number;
};

const HEARTBEAT_TTL_MS = 30_000;
const windows = new Map<string, PresenceInfo>();

function prune(now = Date.now()) {
  for (const [id, info] of windows) if (now - info.at > HEARTBEAT_TTL_MS) windows.delete(id);
}

/** 登记/续跳一个窗口；返回**同目录的其他活跃窗口**（冲突提示用）。 */
export function presenceHeartbeat(windowId: string, directory: string, panel: string): PresenceInfo[] {
  const now = Date.now();
  prune(now);
  windows.set(windowId, { windowId, directory, panel, at: now });
  return [...windows.values()].filter(item => item.directory === directory && item.windowId !== windowId);
}

/** 窗口关闭时主动注销（尽力而为；不调用也会按 TTL 过期）。 */
export function presenceLeave(windowId: string): void {
  windows.delete(windowId);
}

/** 测试/自检用：当前活跃窗口数。 */
export function presenceCount(): number {
  prune();
  return windows.size;
}
