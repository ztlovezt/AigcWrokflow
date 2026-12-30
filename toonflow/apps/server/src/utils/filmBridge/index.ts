/**
 * 桥接服务（platform Django）的 HTTP 出口。
 *
 * 存在原因：原创工作台的创作事实（阶段链、锁稿、stale、档位、导入锚点）归 platform
 * 的 `core/film_bridge` 管；宿主 server 在另一个进程（默认 3000），平台在 8000。
 * 前端只与宿主 server 通信，因此由这里转发一次，避免前端直连第二个端口。
 *
 * 边界：
 * - 只做**只读**桥接读取（workbench/overview、workbench/collab）。
 * - 采用/锁稿等写操作**不在这里代理**：写必须走 P2-06 的证据链与作者确认，
 *   由平台的业务端点自行承担授权与留痕。
 * - 桥接侧是 fail-closed（缺 project_id → 400）；这里保留它的状态码与 reason_code，
 *   不把失败伪装成空数据。
 */

const bridgeOrigin = `http://127.0.0.1:${process.env.FILM_BRIDGE_PORT || 8000}`;

/** 只读查询超时（毫秒）。 */
const READ_TIMEOUT_MS = 15000;

/** 写操作超时（毫秒）——「AI 出稿」要真出网跑模型，单阶段可达数十秒。 */
const WRITE_TIMEOUT_MS = 180000;

export type FilmBridgeFailure = {
  status: number;
  reasonCode: string;
  reasonText: string;
};

export async function fetchFilmBridge(path: string, params: Record<string, string>, options?: FilmBridgeRequestOptions): Promise<unknown> {
  return request("GET", path, params, READ_TIMEOUT_MS, options);
}

/** POST 到桥接服务（项目登记 / AI 出稿 / 采用锁稿）。 */
export async function postFilmBridge(path: string, body: Record<string, unknown>, options?: FilmBridgeRequestOptions): Promise<unknown> {
  return request("POST", path, body, WRITE_TIMEOUT_MS, options);
}

/** 与前端 `workspaceKeyForDirectory` 保持一致（平台据此确定性派生 project_id）。 */
const workspaceKeyPrefix = "toonflow.originalWorkbench.";

export function workspaceKeyForDirectory(directory: string) {
  return workspaceKeyPrefix + directory.trim().replace(/\\/g, "/");
}

/**
 * 取工作区对应的平台 `project_id`。
 *
 * 平台的登记端点是**幂等**的（同一 `workspace_key` 永远同一个 id），
 * 所以这里可以直接登记 —— 路由跳转过来没登记过也能拿到 id，
 * 不必要求用户先在「项目」页点一次登记。
 */
export async function resolveProjectId(directory: string): Promise<string> {
  const payload = await postFilmBridge("projects/register", {
    workspace_key: workspaceKeyForDirectory(directory),
  }) as { project_id?: string };
  const projectId = String(payload?.project_id ?? "");
  if (!projectId) throw Object.assign(new Error("平台未返回 project_id"), { status: 502 });
  return projectId;
}

/**
 * 单次请求的可选控制。
 *
 * `signal` 供 **Agent 回合**使用：用户在对话里取消时，正在跑的出稿必须**立刻停**，
 * 不能等超时（出稿可能跑数十秒）。原有调用方不传 ⇒ 行为不变。
 */
export type FilmBridgeRequestOptions = {
  signal?: AbortSignal;
  /** 覆盖默认超时（毫秒）。出网出稿可能要更久。 */
  timeoutMs?: number;
};

/**
 * 合并「超时」与「外部取消」两个中止信号。
 *
 * 不用 `AbortSignal.any`：它在本仓的 Bun 运行时上不保证可用，这里手写一份等价实现，
 * 并且**不传外部信号时保持原样**（只有超时信号），使既有调用方行为逐字不变。
 */
function bridgeSignal(timeoutMs: number, signal?: AbortSignal): AbortSignal {
  const timeout = AbortSignal.timeout(timeoutMs);
  if (!signal) return timeout;
  const controller = new AbortController();
  const abort = (reason: unknown) => controller.abort(reason);
  if (signal.aborted) abort(signal.reason);
  else signal.addEventListener("abort", () => abort(signal.reason), { once: true });
  timeout.addEventListener("abort", () => abort(timeout.reason), { once: true });
  return controller.signal;
}

async function request(
  method: "GET" | "POST",
  path: string,
  payload: Record<string, unknown>,
  timeoutMs: number,
  options?: FilmBridgeRequestOptions,
): Promise<unknown> {
  const url = new URL(`${bridgeOrigin}/api/film-bridge/${path}`);
  const isGet = method === "GET";
  for (const [key, value] of Object.entries(payload)) {
    if (isGet) url.searchParams.set(key, String(value));
  }
  const response = await fetch(url, {
    method,
    headers: { Accept: "application/json", ...(isGet ? {} : { "Content-Type": "application/json" }) },
    body: isGet ? undefined : JSON.stringify(payload),
    signal: bridgeSignal(timeoutMs, options?.signal),
  });
  const text = await response.text();
  let body: Record<string, unknown> = {};
  try {
    body = text ? (JSON.parse(text) as Record<string, unknown>) : {};
  } catch {
    throw { status: 502, reasonCode: "bridge_invalid_json", reasonText: "桥接服务返回了非 JSON 内容" } satisfies FilmBridgeFailure;
  }
  if (!response.ok) {
    throw {
      status: response.status,
      reasonCode: typeof body.reason_code === "string" ? body.reason_code : `bridge_http_${response.status}`,
      reasonText: typeof body.reason_text === "string" ? body.reason_text : `桥接服务返回 ${response.status}`,
    } satisfies FilmBridgeFailure;
  }
  return body;
}
