import { computed, ref } from "vue";
import { defineStore } from "pinia";
import axios from "axios";

/**
 * 原创工作台的**唯一数据源**（Phase 1 · 步骤 1.1）。
 *
 * == 口径 ==
 * * **只搬状态，不改语义**：既有写交互（出稿 / 采用 / 跳过 / 切路线 / 约束 / 导入）一条都不改，
 *   只是把「取数」与「改状态」从组件里搬到这里。
 * * **服务端返回什么就存什么**：`overview` 是九阶段完成态的唯一真相源
 *   （平台 `workbench_api` 明确「页面据此渲染，**不推算**完成态」）⇒
 *   派生量一律走 `getters`（computed），**不**落成独立 `ref`，避免双真相。
 * * **错误同时显示**人类可读 message 与 `reason_code`（N4）。
 * * **对话消息不落库**（手册只要求「稿」的历史版本不丢，由 `versions`/`restore` 承担）。
 */

export type ApiEnvelope<T> = { code: number; data: T; message: string };

export type DraftInfo = {
  artifact_id: number;
  revision: number;
  checksum: string;
  created_at: string;
};

export type StageRow = {
  stage: string;
  name: string;
  required: boolean;
  skippable: boolean;
  counts_as_lock: boolean;
  has_current_artifact: boolean;
  /** 当前锁指向的那一版 artifact id（0 = 还没采用）。 */
  current_artifact_id: number;
  artifact_revision: number | null;
  artifact_checksum: string;
  stale: boolean;
  stale_reason: string;
  stale_blocking: boolean;
  /**
   * 最新草稿（已出稿但未被当前锁指向）。
   *
   * ⚠️ 平台把「没有草稿」投影成 **空字典 `{}`（不是 `null`）**
   * （`workbench_api._latest_draft` 注释：空字典避免前端判空分支）⇒
   * **不能用真值判断**「有没有稿」，一律看 `artifact_id`。
   */
  latest_draft: DraftInfo | Record<string, never>;
  skipped: boolean;
  skip_reason: string;
  skip_approved_by: string;
};

export type RouteOption = {
  id: string;
  label: string;
  aspect_ratio: string;
  target_duration_sec: number;
  description: string;
};

export type RouteCatalog = {
  version: string;
  default_route_id: string;
  routes: RouteOption[];
};

export type StageArtifact = {
  // 平台在「没有稿」时返回**空对象 `{}`**（不是 null）⇒ 字段一律可选，
  // 判定「有一份稿」必须看 `artifact_id`。
  artifact_id?: number;
  revision?: number;
  checksum?: string;
  created_at?: string;
  content?: Record<string, unknown>;
};

export type Registration = {
  project_id: string;
  workspace_key: string;
  display_name: string;
  created: boolean;
  created_at: string;
};

export type LookupResult = {
  project_id: string;
  workspace_key: string;
  display_name: string;
  created_at: string;
};

export type GenerateResult = {
  stage: string;
  status: string;
  artifact_id: number;
  artifact_revision: number;
  content_hash: string;
  lock_id: number;
  lock_revision: number;
  payload_hash: string;
  manifest_hash: string;
  llm_calls: number;
  elapsed_ms: number;
  excluded: string[];
};

export type AdoptResult = {
  project_id: string;
  stage: string;
  artifact_id: number;
  lock_id: number;
  lock_revision: number;
  created: boolean;
  superseded_lock_id: number;
  counts_as_lock: boolean;
  approved_by: string;
  skip_invalidated?: boolean;
};

export type VersionRow = {
  lock_id: number;
  artifact_id: number;
  revision: number;
  stage: string;
  operator: string;
  reason: string;
  created_at: string;
  checksum: string;
  content_hash: string;
  /** 平台标注该锁是否为**当前锁**（左栏「可返回修改」据此定位切回目标）。 */
  is_current?: boolean;
  supersedes_lock_id?: number;
  content: Record<string, unknown> | null;
};

export type CompareRow = {
  path: string;
  left: string;
  right: string;
  changed: boolean;
};

export type Overview = {
  project_id: string;
  stages: StageRow[];
  stale_overview: { stage?: string; reason?: string; from_revision?: number | null; blocking?: boolean }[];
  // 字段名与平台 `workbench_api` 的 overview 响应**逐字对齐**
  // （cooperation_* 是档位，workflow_* 是工作模式）。
  collab: {
    cooperation_mode: string;
    cooperation_label: string;
    cooperation_description: string;
    workflow_mode: string;
    workflow_label: string;
  };
  current_mode: string;
  current_workflow: string;
  routes: RouteCatalog;
  current_route_id: string;
  /** 原路线（首次切路线之前的那条）—— 有值且 ≠ current_route_id ⇒ 可「切回原路线」
   *  （2026-12-12 E2E 修 BUG-05：切路线**可逆**）。 */
  route_origin_id?: string;
  /** 项目的一句话创意（平台 `ProjectRegistry.meta["brief"]`；没存过 ⇒ 空串）。 */
  brief?: string;
  import_contract: { input_kinds: string[]; creates_lock: boolean; anchor_key?: string };
  readonly?: boolean;
};

export type ProjectListRow = {
  project_id: string;
  workspace_key: string;
  display_name: string;
  updated_at: string;
  stage_progress: { locked: number; skipped: number; total: number };
};

export type ChatMessage = {
  role: "user" | "ai" | "system";
  text: string;
  stage: string;
  artifact_id?: number;
  /**
   * 出稿消息的**完整主标题**（如「角色圣经 · 完整稿审阅出稿（artifact 444）」）。
   *
   * 为什么单独存一份而不是展示时现拼：回填的历史消息只有 `stage` 代号，
   * 阶段中文名要从 overview 查；把标题在**写入时**固化，消息流就与
   * overview 的加载时序解耦，也不会出现「同一 artifact 两处文案不一致」。
   * 只增字段、`text` 原文保持不动（审计与回溯仍看得到原始摘要）。
   */
  artifactTitle?: string;
  at: string;
};

/**
 * 出稿消息的统一主标题（固定机制：两种写入来源共用同一函数）。
 * 九阶段任何一阶段出稿都按这一格式生成，保证标题与「打开完整稿」按钮同源。
 */
export function draftArtifactTitle(stageName: string, artifactId: number): string {
  return `${stageName || "稿件"} · 完整稿审阅出稿（artifact ${artifactId}）`;
}

/**
 * **对齐轮**的结果（自由文本；没有任何创作事实落库）。
 *
 * 平台用 `kind` 区分两种结果：缺省是 `draft`（出稿轮），
 * `clarification` 是对齐轮 —— 前端据此**不刷新正文稿、不提示「已出稿」**。
 */
export type ClarifyResult = {
  kind: "clarification";
  stage: string;
  status: string;
  reply: string;
  session_id: string;
  positioning: string;
  llm_calls: number;
  elapsed_ms: number;
  excluded: string[];
  methodology_version: string;
  bundle_sha256: string;
};

/** 出稿轮结果（平台 `StageOutcome` 的对外投影；**只增不改**）。 */
export type DraftResult = {
  kind?: string;
  stage: string;
  status: string;
  artifact_id: number;
  artifact_revision: number;
  content_hash: string;
  lock_id: number;
  lock_revision: number;
  payload_hash: string;
  manifest_hash: string;
  llm_calls: number;
  elapsed_ms: number;
  excluded: string[];
};

/** 一条对齐会话消息（平台 `stage_sessions` 的历史项）。 */
export type StageSessionMessage = {
  role: "user" | "ai" | "system";
  text: string;
  at: string;
  /** 出稿记录对应的平台产物 id（正文由前端按 id 取回并渲染）。 */
  artifact_id?: number;
};

/** 某阶段的**对齐会话**（平台只读投影；刷新后可恢复讨论）。 */
export type StageSession = {
  session_id?: string;
  status?: string;
  positioning?: string;
  history?: StageSessionMessage[];
  history_truncated?: boolean;
  decision_summary?: string;
  methodology_version?: string;
  updated_at?: string;
};

/** 平台会话状态（`GET /film-bridge/workbench/agent-state` 的响应）。 */
export type AgentState = {
  project_id: string;
  routing: { entry_mode?: string; positioning?: string; current_stage?: string };
  checkpoint: { unconfirmed_ideas?: string[]; pending_decisions?: string[]; next_step?: string };
  agent_knowledge?: Record<string, unknown>;
  agent_skill_selection?: Record<string, string[]>;
  stage_sessions?: Record<string, StageSession>;
};

/** 作品定位的受控取值（**与作品路线 route_id 严格区分**）。 */
export const positioningOptions = [
  { value: "", label: "未设置（由出稿助手按材料判断）" },
  { value: "A", label: "A · 院线长片 / 经典剧集" },
  { value: "B", label: "B · 电影节 / 艺术短片" },
  { value: "C", label: "C · 流媒体 / 爆款网剧" },
  { value: "D", label: "D · 高阶自定义" },
  { value: "E", label: "E · 快速出片（商业短剧快写）" },
] as const;

/**
 * 阶段正文的**中文字段名**。
 *
 * 覆盖九阶段 `output_schema` 的全部键（`config/film/stages/S0*.json` 是权威）；
 * 未收录的键**原样显示**——不臆造含义，也不猜阶段专属语义。
 */
const stageFieldLabels: Record<string, string> = {
  protagonist: "主角",
  core_conflict: "核心冲突",
  hook: "钩子",
  duration_sec: "时长（秒）",
  visual_style: "画风",
  ending: "结局",
  ending_beat: "结局落点",
  characters: "角色",
  name: "姓名",
  age: "年龄",
  facial_features: "长相特征",
  hairstyle: "发型",
  hair_color: "发色",
  clothing: "服装",
  speech_tic: "口癖",
  personality: "性格",
  space_rules: "空间规则",
  power_levels: "力量等级",
  era_style: "时代风貌",
  scenes: "场次",
  scene_id: "场次号",
  time_space: "时空",
  duration_budget_sec: "时长预算（秒）",
  blocking: "人物走位",
  emotional_turn: "情绪转折",
  action: "动作",
  dialogue: "台词",
  report: "体检报告",
  asset_manifest: "资产清单",
  shots: "镜头",
  shot_id: "镜号",
  ordinal: "序号",
  shot_size: "景别",
  camera_move: "运镜",
  reference_asset_ids: "参考资产",
  video_prompt: "视频提示词",
  continuity: "连续性",
  micro_expression: "微表情",
  reaction: "肢体反应",
  voice_tone: "语气",
  ambience: "环境音",
  lines: "台词",
};

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function renderScalar(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (Array.isArray(value)) return value.map(renderScalar).filter(Boolean).join("、");
  return String(value);
}

/** 一个值渲染成若干行（缩进随层级加深）。 */
function contentLines(value: unknown, depth: number): string[] {
  const indent = "  ".repeat(depth);
  if (Array.isArray(value)) {
    const out: string[] = [];
    value.forEach((item, index) => {
      if (isPlainObject(item)) {
        const lines = contentLines(item, depth + 1);
        if (!lines.length) return;
        out.push(`${indent}${index + 1}. ${lines[0]!.trimStart()}`);
        // 后续行对齐到「序号. 」之后，缩进才不会错位。
        out.push(...lines.slice(1).map(line => `${indent}   ${line.trimStart()}`));
        return;
      }
      out.push(`${indent}- ${renderScalar(item)}`);
    });
    return out;
  }
  if (isPlainObject(value)) {
    const out: string[] = [];
    for (const [key, item] of Object.entries(value)) {
      const label = stageFieldLabels[key] ?? key;
      if (Array.isArray(item) || isPlainObject(item)) {
        const lines = contentLines(item, depth + 1);
        if (!lines.length) continue;
        out.push(`${indent}${label}：`);
        out.push(...lines);
        continue;
      }
      out.push(`${indent}${label}：${renderScalar(item)}`);
    }
    return out;
  }
  return [`${indent}${renderScalar(value)}`];
}

/**
 * 阶段正文 → **可读文本**（对话区与成果文档共用同一份渲染，避免两处口径不一）。
 *
 * 平台正文是结构化 payload（`protagonist` / `core_conflict` / …），
 * 直接 `JSON.stringify` 给用户看是技术噪音，不是可审阅的稿子。
 */
export function stageContentText(content: unknown): string {
  if (content === null || content === undefined) return "";
  return contentLines(content, 0).join("\n");
}

/**
 * 一份阶段产物里「该显示哪份正文」。
 *
 * == 口径（与 `visibleArtifact` 一致）==
 * 已采用的 `current` 优先；没有采用则显示最新草稿 `latest_draft`。
 * ⚠️ 平台把「没有稿」序列化成 **`{}`（空对象）而不是 `null`** ⇒ 必须看 `artifact_id`。
 */
export function stageArtifactContent(artifact: {
  current?: StageArtifact | null;
  latest_draft?: StageArtifact | null;
} | null): string {
  const content = artifact?.current?.content ?? artifact?.latest_draft?.content;
  return stageContentText(content);
}

/* ── 资产库 / 镜头墙（Phase 1 · 1.1 步骤 3：由 store 统一取数）────────── */
export type AssetCandidate = {
  revision_id: number;
  revision: number;
  origin: string;
  approval: string;
  locked: boolean;
  content_sha256: string;
  path: string;
};

export type AssetRow = {
  asset_key: string;
  category: string;
  display_name: string;
  candidate_count: number;
  candidates: AssetCandidate[];
  selected_revision: number;
  selected_revision_id: number;
  all_confirmed: boolean;
};

export type AssetOverview = {
  project_id: string;
  assets: AssetRow[];
  manifest: { entries: { asset_id: string; approval: string; revision: number }[]; locked: boolean; pending_candidates?: { asset_id: string; approval: string; revision: number }[] };
  manifest_locked: boolean;
  provenance?: { by_origin: Record<string, number>; by_approval: Record<string, number>; manifest_locked: boolean; system_auto_pending: number };
};

export type WallVersion = { attempt_id: number; video_sha256: string; qa_verdict: string };
export type WallEntry = {
  shot_id: string; ordinal: number; unit_id: string;
  status: "generated" | "missing" | "skipped";
  frames: number; duration: number;
  versions: WallVersion[];
  latest: { video_path: string; qa_verdict: string } | null;
};
export type ShotWallView = {
  run_id: number; shot_count: number;
  summary: { generated: number; missing: number; skipped: number };
  entries: WallEntry[];
};

export const workspaceKeyPrefix = "toonflow.originalWorkbench.";
export const storedProjectIdKey = "toonflow.originalWorkbench.projectId";

/** 九阶段入口：目录 → 工作区标识。平台会规范化后确定性派生 project_id。 */
export function workspaceKeyForDirectory(directory: string): string {
  return workspaceKeyPrefix + directory.trim().replace(/\\/g, "/");
}

/** 从工作区标识反推账号/容器前缀（列表端点的租户隔离入参）。 */
export function workspaceKeyPrefixOf(workspaceKey: string): string {
  const slash = workspaceKey.indexOf("/");
  return slash > 0 ? workspaceKey.slice(0, slash) : workspaceKey;
}

/**
 * 错误提示：**人类可读 message + 机器可读 reason_code** 同显（H5）。
 *
 * == 三种响应形态都要兜住 ==
 * ① 平台 fail-closed：`{message, data:{reason_code}}` ⇒ 显示 `（reason_code）`；
 * ② **代理层 zod 校验失败**：`{message:"参数错误", data:["字段 workflow 无效输入：…"]}`
 *    —— `data` 是**字符串数组**，**没有** `reason_code`（BUG-04）；
 *    ⇒ 取首条校验信息作为机器码展示，不能让用户只看到一个「参数错误」；
 * ③ 其它：只显示 message。
 */
export function describeApiError(err: unknown): string {
  if (axios.isAxiosError<ApiEnvelope<unknown> | { message?: string }>(err)) {
    const body = err.response?.data as
      | { message?: string; data?: { reason_code?: string } | string[] | string }
      | undefined;
    const message = body?.message || "请求失败";
    const payload = body?.data;
    let reason = "";
    if (Array.isArray(payload)) {
      // 代理层校验错误：首条即最具体的机器可读信息。
      reason = payload.find(item => typeof item === "string" && item.trim()) ?? "";
    } else if (typeof payload === "string") {
      reason = payload;
    } else if (payload?.reason_code) {
      reason = payload.reason_code;
    }
    return [message, reason ? `（${reason}）` : ""].join("");
  }
  return "请求失败";
}

export const useOriginalWorkbenchStore = defineStore("originalWorkbench", () => {
  // ── 状态 ────────────────────────────────────────────────────────────────
  const workspaceKey = ref("");
  const projectId = ref("");
  const justRegistered = ref(false);
  const brief = ref("");
  const overview = ref<Overview | null>(null);
  const loading = ref(false);
  const error = ref("");
  const busyStage = ref("");
  const stageFeedback = ref<Record<string, string>>({});
  const currentStageId = ref("");
  const stageArtifact = ref<{ current: StageArtifact | null; latest_draft: StageArtifact | null } | null>(null);
  const stageContentLoading = ref(false);
  const stageContentError = ref("");
  const collabMode = ref("beginner");
  const workflowMode = ref("guided");
  const routeId = ref("");
  const routeCatalog = ref<RouteCatalog | null>(null);
  /** 原路线（首次切路线之前的那条）—— 有值且 ≠ 当前路线 ⇒ 可「切回原路线」。 */
  const routeOriginId = ref("");
  const constraintStage = ref("");
  const constraintText = ref("");
  const importKind = ref("existing_script");
  const importContent = ref("");
  const importVersion = ref("");
  const busyControl = ref("");
  const controlNote = ref("");
  const versionsFor = ref("");
  const versions = ref<VersionRow[]>([]);
  const versionsNote = ref("");
  const compareIds = ref<number[]>([]);
  const compareOpen = ref(false);

  /** 最近项目列表（步骤 1.5）。 */
  const projectList = ref<ProjectListRow[]>([]);
  const projectListLoading = ref(false);
  const projectListError = ref("");

  /** 对话消息流（**内存态**，刷新即失；稿的历史版本由 versions/restore 承担）。 */
  const chatMessages = ref<ChatMessage[]>([]);
  /** 已把平台 brief 读进过「一句话创意」框的项目 id（防止覆盖用户正在输入的内容）。 */
  const briefLoadedFor = ref("");

  /**
   * 平台会话状态（**只读投影**）：含作品定位与九阶段的**对齐会话**。
   *
   * ⚠️ 对话消息本身仍在前端内存里；这里的会话是平台的**讨论记录**，
   * 用来在刷新后恢复「讨论到哪了」，不是前端消息的真相源。
   */
  const agentState = ref<AgentState | null>(null);
  const agentStateLoading = ref(false);
  const agentStateError = ref("");
  /** 作品定位（A–E；空串 = 未设置）。**不是**作品路线 route_id。 */
  const positioning = ref("");
  /** 作者已拍板的关键决定（来自当前阶段会话）。 */
  const decisionSummary = ref("");

  /** 资产库 / 镜头墙（步骤 1.1 · ③：子组件不再各自取数）。 */
  const assetsOverview = ref<AssetOverview | null>(null);
  const assetsLoading = ref(false);
  const assetsError = ref("");
  const assetsNote = ref("");
  const wall = ref<ShotWallView | null>(null);
  const wallLoading = ref(false);
  const wallError = ref("");
  const wallNote = ref("");

  // ── 派生量（getters）───────────────────────────────────────────────────
  const currentStage = computed<StageRow | null>(() => {
    if (!overview.value) return null;
    return overview.value.stages.find((stage) => stage.stage === currentStageId.value) ?? null;
  });

  const currentStageIndex = computed(() => {
    if (!overview.value) return -1;
    return overview.value.stages.findIndex((stage) => stage.stage === currentStageId.value);
  });

  const prevStage = computed<StageRow | null>(() => {
    if (!overview.value || currentStageIndex.value <= 0) return null;
    return overview.value.stages[currentStageIndex.value - 1] ?? null;
  });

  const nextStage = computed<StageRow | null>(() => {
    if (!overview.value) return null;
    return overview.value.stages[currentStageIndex.value + 1] ?? null;
  });

  /** 「确有一份稿」—— 平台无稿时返回 `{}` ⇒ 必须看 `artifact_id`。 */
  const visibleArtifact = computed<StageArtifact | null>(() => {
    const art = stageArtifact.value;
    if (!art) return null;
    const current = art.current;
    if (current && current.artifact_id) return current;
    const draft = art.latest_draft;
    if (draft && draft.artifact_id) return draft;
    return null;
  });

  /** 盲点采用防线：正文未就绪 ⇒ 不许采用（M2）。 */
  const contentReady = computed(() => !!visibleArtifact.value);

  /** 当前阶段正文（可读文本）—— 已采用的 current 优先，否则最新草稿。 */
  const contentText = computed(() => stageArtifactContent(stageArtifact.value));

  /**
   * 当前阶段的**交付稿全文（Markdown）** —— 平台产物里的 `document` 字段。
   *
   * == 为什么单独一个出口 ==
   * `contentText` 是结构化 payload 的**摘要**（逐字段摊平）；
   * `document` 才是该阶段的**完整交付稿**（洋子口径：一份带版本卡的完整文档）。
   * 审阅弹窗优先渲染它 —— 没有才退回摘要文本。
   */
  const contentDocument = computed(() => {
    const content = visibleArtifact.value?.content;
    if (!content || typeof content !== "object") return "";
    const doc = (content as Record<string, unknown>).document;
    return typeof doc === "string" ? doc : "";
  });

  /**
   * 当前阶段的**结构化产物正文** —— 三轮复核面板（S09）的数据源。
   *
   * `content` 就是平台产物的 payload（含 `shots[]` / `generation_units[]` /
   * `compiled_prompts` 等结构化字段），与 `document`（可读全文）互补。
   */
  const contentPayload = computed<Record<string, unknown> | null>(() => {
    const content = visibleArtifact.value?.content;
    if (!content || typeof content !== "object") return null;
    return content as Record<string, unknown>;
  });

  // ── 动作 ────────────────────────────────────────────────────────────────
  function rememberProjectId(value: string) {
    try {
      if (value) localStorage.setItem(storedProjectIdKey, value);
      else localStorage.removeItem(storedProjectIdKey);
    } catch {
      // 浏览器禁用本地存储时忽略：不阻断工作台主流程。
    }
  }

  /**
   * 当前阶段 = 第一个「既没采用、也没跳过」的阶段；全都做完了就停在最后一个。
   * （**原样搬自组件**，语义不变。）
   */
  function syncCurrentStage() {
    const stageList = overview.value?.stages ?? [];
    if (!stageList.length) {
      currentStageId.value = "";
      return;
    }
    if (currentStageId.value && stageList.some((s) => s.stage === currentStageId.value)) return;
    const pending = stageList.find((s) => !s.has_current_artifact && !s.skipped);
    currentStageId.value = pending ? pending.stage : stageList[stageList.length - 1]!.stage;
  }

  async function loadOverview() {
    if (!projectId.value) return;
    loading.value = true;
    error.value = "";
    try {
      const { data } = await axios.get<ApiEnvelope<Overview>>("/api/filmBridge/workbench/overview", {
        params: { project_id: projectId.value },
      });
      overview.value = data.data;
      // 下拉跟随服务端记录的当前档位/模式（不凭空假设 beginner/guided）
      if (data.data.current_mode) collabMode.value = data.data.current_mode;
      if (data.data.current_workflow) workflowMode.value = data.data.current_workflow;
      // 作品路线：词表与当前生效值都由**平台**给（单一受控词表，页面不再各写一套）。
      if (data.data.routes) {
        routeCatalog.value = data.data.routes;
        routeId.value = data.data.current_route_id || data.data.routes.default_route_id || "";
      }
      // 项目级 brief：只在**当前项目首次读取**时回填，避免覆盖用户正在编辑的内容。
      if (briefLoadedFor.value !== projectId.value) {
        if (typeof data.data.brief === "string" && data.data.brief) {
          brief.value = data.data.brief;
        }
        briefLoadedFor.value = projectId.value;
      }
      routeOriginId.value = data.data.route_origin_id || "";
      syncCurrentStage();
      await loadStageContent();
    } catch (err) {
      error.value = describeApiError(err);
    } finally {
      loading.value = false;
    }
  }

  async function loadStageContent() {
    if (!projectId.value || !currentStageId.value) return;
    stageContentLoading.value = true;
    stageContentError.value = "";
    stageArtifact.value = null;
    try {
      const { data } = await axios.get<ApiEnvelope<{ current: StageArtifact | null; latest_draft: StageArtifact | null }>>(
        "/api/filmBridge/workbench/stageArtifact",
        { params: { project_id: projectId.value, stage: currentStageId.value } },
      );
      stageArtifact.value = data.data;
    } catch (err) {
      stageContentError.value = describeApiError(err);
    } finally {
      stageContentLoading.value = false;
    }
  }

  /**
   * 读取平台会话状态（作品定位 + 九阶段对齐会话）。
   *
   * ⚠️ 读不到**不阻断**主流程（桥接抖动不该让工作台打不开）——
   * 失败时保持上一次的值，只是 `agentStateError` 有话可说。
   */
  async function loadAgentState() {
    if (!projectId.value) return;
    agentStateLoading.value = true;
    try {
      const { data } = await axios.get<ApiEnvelope<AgentState>>("/api/filmBridge/workbench/agentState", {
        params: { project_id: projectId.value },
      });
      agentState.value = data.data;
      const value = data.data?.routing?.positioning ?? "";
      positioning.value = value;
      const session = data.data?.stage_sessions?.[currentStageId.value];
      decisionSummary.value = session?.decision_summary ?? "";
      restoreSessionMessages(currentStageId.value, session);
    } catch (err) {
      agentStateError.value = describeApiError(err);
    } finally {
      agentStateLoading.value = false;
    }
  }

  /**
   * 用平台会话**回填对话栏**（刷新/重进后恢复讨论）。
   *
   * == 为什么要回填 ==
   * 对话消息原先是**纯内存态**（刷新即丢）；平台侧的 `stage_sessions`
   * 才是讨论记录的真身。这里把**当前阶段**的会话历史写回消息流，
   * 让「刷新后接着讨论」成立。
   *
   * ⚠️ **只回填当前阶段**，且**该阶段已有本地消息时不动**（不覆盖、不重复）。
   *
   * == 出稿记录**不内联正文** ==
   * 出稿记录带 `artifact_id`；正文**不进对话消息** ——
   * 整份稿子塞进气泡会和上下文挤在同一块滚动区（用户报「重叠、看不清」）。
   * 正文改由「打开完整稿」进**审阅窗口**看（洋子范式）。
   */
  function restoreSessionMessages(stageId: string, session?: StageSession) {
    const sid = (stageId || "").trim().toUpperCase();
    if (!sid || !session) return;
    const history = session.history ?? [];
    if (!history.length) return;
    const already = chatMessages.value.some((m) => m.stage === sid);
    if (already) return;
    // 阶段代号 → 中文名（来自平台 overview 的受控阶段名，前端零硬编码）。
    // 回填只依赖已加载的 overview；未加载时退回代号，标题仍可读。
    const stageNames = new Map((overview.value?.stages ?? []).map((s) => [s.stage, s.name]));
    const restored = history
      .filter((item) => item.role === "user" || item.role === "ai")
      .map((item): ChatMessage => ({
        role: item.role,
        text: item.text,
        stage: sid,
        artifact_id: item.artifact_id,
        // 出稿记录统一补齐主标题 ⇒ 与本次会话新出的稿长得一样。
        ...(item.artifact_id ? {
          artifactTitle: draftArtifactTitle(stageNames.get(sid) || sid, item.artifact_id),
        } : {}),
        at: item.at || new Date().toISOString(),
      }));
    if (!restored.length) return;
    chatMessages.value = [...restored, ...chatMessages.value];
  }

  /** 保存**作品定位**（A–E）—— 走平台既有的 `agent_routing.positioning`。 */
  async function savePositioning(value: string) {
    if (!projectId.value) return;
    const next = value.trim().toUpperCase();
    if (next && !positioningOptions.some((o) => o.value === next)) {
      error.value = `未知的作品定位：${value}`;
      return;
    }
    try {
      await axios.post("/api/filmBridge/workbench/agentStateSave", {
        project_id: projectId.value,
        agent_routing: { positioning: next },
      });
      positioning.value = next;
    } catch (err) {
      error.value = describeApiError(err);
    }
  }

  /**
   * 记录作者已拍板的**关键决定**（对齐轮 → 出稿轮的交接）。
   *
   * ⚠️ 平台侧会话由出稿路径写入；这里保存的是**作者的决定文本**，
   * 随下一次出稿请求一起送上去（`instruction` 通道），不额外开接口。
   */
  function setDecisionSummary(text: string) {
    decisionSummary.value = text.trim();
  }

  async function selectStage(stage: string) {
    currentStageId.value = stage;
    await loadStageContent();
    // 切阶段 ⇒ 换一份会话（回填该阶段的讨论与已拍板决定）。
    await loadAgentState();
  }

  async function registerAndLoad() {
    const key = workspaceKey.value.trim();
    if (!key) {
      error.value = "请输入工作区标识";
      return;
    }
    loading.value = true;
    error.value = "";
    try {
      // ① 平台侧登记 → 回传 project_id（前端不自行编 id）
      const { data } = await axios.post<ApiEnvelope<Registration>>(
        "/api/filmBridge/projects/register",
        { workspace_key: key },
      );
      projectId.value = data.data.project_id;
      // 回填平台规范化后的 key，保证界面上显示的就是真正生效的标识。
      workspaceKey.value = data.data.workspace_key || key;
      justRegistered.value = data.data.created;
      rememberProjectId(data.data.project_id);
    } catch (err) {
      overview.value = null;
      error.value = describeApiError(err);
      loading.value = false;
      return;
    }
    loading.value = false;
    await loadOverview();
  }

  async function restoreLastProject() {
    let stored = "";
    try {
      stored = localStorage.getItem(storedProjectIdKey) ?? "";
    } catch {
      return;
    }
    if (!stored) return;
    try {
      const { data } = await axios.get<ApiEnvelope<LookupResult>>("/api/filmBridge/projects/lookup", {
        params: { project_id: stored },
      });
      projectId.value = data.data.project_id;
      workspaceKey.value = data.data.workspace_key;
    } catch (err) {
      const status = axios.isAxiosError(err) ? err.response?.status : 0;
      if (status === 404) {
        // 登记已失效：清掉缓存回落空态，不让页面停在一个查不到的项目上。
        rememberProjectId("");
        projectId.value = "";
        overview.value = null;
        error.value = `上次的工作区已失效，请重新登记。${describeApiError(err)}`;
      } else {
        // 桥接不可用等临时故障：保留缓存，不让一次抖动丢掉用户已登记的项目。
        error.value = describeApiError(err);
      }
      return;
    }
    await loadOverview();
  }

  /** 切换到另一个项目（步骤 1.5）：先清空项目态，避免串项目。 */
  async function switchProject(nextProjectId: string, nextWorkspaceKey: string) {
    projectId.value = nextProjectId;
    workspaceKey.value = nextWorkspaceKey;
    overview.value = null;
    stageArtifact.value = null;
    currentStageId.value = "";
    versions.value = [];
    versionsFor.value = "";
    chatMessages.value = [];
    // **跨项目清理**：brief、会话状态、定位与决定摘要都不能带到下一个项目。
    brief.value = "";
    briefLoadedFor.value = "";
    agentState.value = null;
    positioning.value = "";
    decisionSummary.value = "";
    rememberProjectId(nextProjectId);
    await loadOverview();
    await loadStageContent();
    await loadAgentState();
  }

  async function loadProjectList() {
    if (!workspaceKey.value) return;
    projectListLoading.value = true;
    projectListError.value = "";
    try {
      const { data } = await axios.get<ApiEnvelope<ProjectListRow[]>>("/api/filmBridge/projects/list", {
        params: {
          workspace_key_prefix: workspaceKeyPrefixOf(workspaceKey.value),
          limit: 20,
        },
      });
      projectList.value = data.data;
    } catch (err) {
      projectListError.value = describeApiError(err);
    } finally {
      projectListLoading.value = false;
    }
  }

  /** 追加一条对话消息（**内存态**，不落库）。 */
  function pushMessage(message: Omit<ChatMessage, "at"> & { at?: string }) {
    chatMessages.value = [
      ...chatMessages.value,
      { ...message, at: message.at ?? new Date().toISOString() },
    ];
  }

  function clearMessages() {
    chatMessages.value = [];
  }

  /* ── 资产库（统一取数；组件只保留表单本地态）───────────────────────── */
  async function loadAssets(projectIdValue: string) {
    if (!projectIdValue) return;
    assetsLoading.value = true;
    assetsError.value = "";
    try {
      const { data } = await axios.get<ApiEnvelope<AssetOverview>>("/api/filmBridge/assets/overview", {
        params: { project_id: projectIdValue },
      });
      assetsOverview.value = data.data;
    } catch (err) {
      assetsError.value = describeApiError(err);
      throw err;
    } finally {
      assetsLoading.value = false;
    }
  }

  async function assetAction(path: string, body: Record<string, unknown>) {
    const { data } = await axios.post<ApiEnvelope<Record<string, unknown>>>(`/api/filmBridge/${path}`, body);
    return data.data;
  }

  async function assetGet(path: string, query: Record<string, string>) {
    const { data } = await axios.get<ApiEnvelope<Record<string, unknown>>>(`/api/filmBridge/${path}`, { params: query });
    return data.data;
  }

  function setAssetError(text: string) { assetsError.value = text; }
  function setWallError(text: string) { wallError.value = text; }

  /** 镜头墙：加载（原样平台投影，前端不推算状态）。 */
  async function loadWall(runId: string) {
    const value = runId.trim();
    if (!value) {
      wallError.value = "请先填 Run ID";
      return;
    }
    wallLoading.value = true;
    wallError.value = "";
    try {
      const { data } = await axios.get<{ data: ShotWallView }>("/api/filmBridge/shotwall", {
        params: { run_id: value },
      });
      wall.value = data.data;
    } catch (err) {
      wall.value = null;
      wallError.value = describeApiError(err);
      throw err;
    } finally {
      wallLoading.value = false;
    }
  }

  function setWallNote(text: string) { wallNote.value = text; }
  function setAssetNote(text: string) { assetsNote.value = text; }
  function clearAssetState() {
    assetsOverview.value = null;
    assetsError.value = "";
    assetsNote.value = "";
  }
  function clearWallState() {
    wall.value = null;
    wallError.value = "";
    wallNote.value = "";
  }

  return {
    // 状态
    workspaceKey,
    projectId,
    justRegistered,
    brief,
    overview,
    loading,
    error,
    busyStage,
    stageFeedback,
    currentStageId,
    stageArtifact,
    stageContentLoading,
    stageContentError,
    collabMode,
    workflowMode,
    routeId,
    routeCatalog,
    routeOriginId,
    constraintStage,
    constraintText,
    importKind,
    importContent,
    importVersion,
    busyControl,
    controlNote,
    versionsFor,
    versions,
    versionsNote,
    compareIds,
    compareOpen,
    projectList,
    projectListLoading,
    projectListError,
    chatMessages,
    agentState,
    agentStateLoading,
    agentStateError,
    positioning,
    decisionSummary,
    assetsOverview,
    assetsLoading,
    assetsError,
    assetsNote,
    wall,
    wallLoading,
    wallError,
    wallNote,
    // 派生量
    currentStage,
    currentStageIndex,
    prevStage,
    nextStage,
    visibleArtifact,
    contentReady,
    contentText,
    contentDocument,
    contentPayload,
    // 动作
    rememberProjectId,
    syncCurrentStage,
    loadOverview,
    loadStageContent,
    loadAgentState,
    savePositioning,
    setDecisionSummary,
    selectStage,
    registerAndLoad,
    restoreLastProject,
    switchProject,
    loadProjectList,
    pushMessage,
    clearMessages,
    loadAssets,
    assetAction,
    assetGet,
    loadWall,
    setWallNote,
    setAssetNote,
    setAssetError,
    setWallError,
    clearAssetState,
    clearWallState,
  };
});
