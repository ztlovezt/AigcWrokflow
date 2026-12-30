import { fetchFilmBridge, postFilmBridge } from "@/utils/filmBridge";

/**
 * 九阶段工作台 ↔ Agent 的桥。
 *
 * 与 `bridge/canvas.ts` 的差别：**画布在浏览器里**（必须经前端往返），
 * 而九阶段创作事实在**平台侧 Django**（`core/film_bridge`）⇒ 直接 HTTP 即可，
 * 不必绕前端。桥只做三件事：**解析项目 id**、**转发**、**保留平台的失败原因码**。
 *
 * 边界（与方案 §3.1「关键设计决策」一致）：
 * - 桥**不复制平台逻辑**：门禁、stale、锁稿、schema 与语义层守卫全在平台侧；
 * - 平台 fail-closed，失败时抛出的 `{ status, reasonCode, reasonText }` **原样透出**，
 *   不把失败伪装成空结果。
 */

/** 工作区标识前缀，与前端 `workspaceKeyForDirectory` 保持一致。 */
const workspaceKeyPrefix = "toonflow.originalWorkbench.";

/** 同一工作区只登记一次：平台登记幂等，但也不必每回合一查。 */
const projectIdCache = new Map<string, string>();

/** 工作区目录 → 平台侧的工作区标识。 */
export function filmBridgeWorkspaceKey(cwd: string): string {
  return workspaceKeyPrefix + cwd.trim().replace(/\\/g, "/");
}

/**
 * 由工作区目录反查平台的项目 id。
 *
 * 平台按 `workspace_key` **确定性派生** project_id（sha256 前 12 位），
 * 且登记**幂等**（同一 key 永远同一 id，不产生第二行）⇒ 同一个工作区
 * 无论从页面还是从 Agent 进入，指的都是同一个项目。
 */
export async function filmBridgeProjectId(cwd: string, signal?: AbortSignal): Promise<string> {
  const cached = projectIdCache.get(cwd);
  if (cached) return cached;
  const payload = (await postFilmBridge("projects/register", { workspace_key: filmBridgeWorkspaceKey(cwd) }, { signal })) as {
    project_id?: unknown;
  } | null;
  const projectId = payload?.project_id;
  if (typeof projectId !== "string" || !projectId) throw new Error("平台登记项目后未返回 project_id");
  projectIdCache.set(cwd, projectId);
  return projectId;
}

/** 平台只读查询（薄封装）。 */
export async function filmBridgeRead<T = unknown>(path: string, params: Record<string, string>, signal?: AbortSignal): Promise<T> {
  return (await fetchFilmBridge(path, params, { signal })) as T;
}

/** 平台写入（薄封装）。 */
export async function filmBridgeWrite<T = unknown>(path: string, body: Record<string, unknown>, signal?: AbortSignal): Promise<T> {
  return (await postFilmBridge(path, body, { signal })) as T;
}
