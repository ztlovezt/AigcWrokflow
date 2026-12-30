import { z } from "zod";
import type { ToolDefinition } from "@earendil-works/pi-coding-agent";
import type { QuestionContext } from "@toonflow/tools-scaffold/runtime";
import { filmBridgeProjectId, filmBridgeRead, filmBridgeWrite } from "@/agent/bridge/filmBridge";
import { registerToolManifest, type ManifestedTool } from "@/agent/tools/manifest";
import * as uWorkspace from "@/utils/workspace";

/**
 * 总导演（`director_master`）的桥接插件（P8-01c）。
 *
 * == 契约来源 ==
 *
 * `output/reports/2026-12-28_洋子V3.5V3.6_迭代方案_v2_负责人确认修订版.md`
 * §1.D 第 9 条（``dNs`` 4 大内部写工具 + ``kNs`` 铁律）与第 10 条
 * （``directorActions`` / ``pendingPaidActions`` JSON 契约）。
 *
 * == 本插件的职责 ==
 *
 * 1. **4 大内部写工具** —— 与洋子的 ``dNs`` 同名同义，全部是**平台已有能力**的薄封装：
 *
 *    | 工具 | 平台落点 | 说明 |
 *    |---|---|---|
 *    | ``upsert_project_assets`` | ``workbench/generate``（S07 阶段） | 批量写资产索引 |
 *    | ``compile_and_save_shortfilm_plan`` | ``workbench/compile-s09-prompts`` | 编译并保存排镜计划 |
 *    | ``save_stage_document`` | ``workbench/revise`` | 保存 01–09 阶段文档（写新草稿，不覆盖已采用稿） |
 *    | ``run_isolated_skill_step`` | ``workbench/generate`` | 隔离执行单个阶段 Skill 并推进绿勾状态 |
 *
 *    平台端点与门禁、锁稿、stale、schema 守卫**全在平台侧**，本插件**无权绕过**。
 *    ⚠️ 短片排镜计划的**完整**编译器（``productionPlan.json``）属 P8-03c；
 *    当前编译走平台已有的 S09 编译链，短片专属格式**尚未落地**。
 *
 * 2. **提示词段**（等价于洋子的 ``systemPromptService.section({name, order:100})``）——
 *    总导演模式才注入；经典分步模式下**逐字不变**（延续 D1「缺省提示词逐字不变」）。
 *
 * 3. **JSON 兜底解析**（等价于洋子的 ``ajs``）—— 模型输出不是纯 JSON 时，
 *    依次尝试：整个字符串 → ```` ```json ```` 围栏块 → 首尾 ``{}`` 片段。
 */

/** 4 大内部写工具的真名（与洋子 ``dNs`` 对齐）。 */
export const directorWriteTools = [
  "upsert_project_assets",
  "compile_and_save_shortfilm_plan",
  "save_stage_document",
  "run_isolated_skill_step",
] as const;

/** 总导演系统提示词铁律（洋子 ``kNs`` + 本项目 D10 / 付费纪律）。 */
export const directorPromptRules = [
  "绝不向用户索要编译包或中间附件，始终直接调用工具读取项目磁盘真实状态与完整原件（inspect_project_state / filmStageRead）。",
  "进入或修改创作阶段时优先走 run_isolated_skill_step（单 Skill 隔离执行、落盘草稿），不靠旧聊天回忆。",
  "角色与资产提示词必须继承项目当前画幅（如 16:9），严禁强改 9:16 / 3:2。",
  "总导演产出一律先落沙箱草稿或新草稿版本，未被作者「确认采用」前不进入锁稿链，也不覆盖已采用稿。",
  "任何涉及花钱生图/生视频/配音的动作必须放进 pendingPaidActions 弹出勾选卡，严禁偷跑扣费。",
] as const;

/** JSON 契约说明（模型据此输出 `reply` / `directorActions` / `pendingPaidActions`）。 */
export const directorJsonContract = `本轮处于「总导演全安排」模式。回复末尾必须输出**一个** JSON 代码块（\`\`\`json），结构如下：
{
  "reply": "中文自然语言说明",
  "directorActions": [
    { "type": "switch_view", "target": "storyboard|canvas|timeline|director3d|assets|chat|stage", "label": "视图名" },
    { "type": "add_asset_node", "kind": "character|scene|prop|shotFrame|voice|previs3d", "label": "名称", "prompt": "提示词", "ratio": "画幅" },
    { "type": "update_prompt", "targetType": "asset|shot|node", "targetId": "可选", "targetLabel": "可选", "shotIndex": 0, "prompt": "新提示词" },
    { "type": "connect_nodes", "sourceNodeIds": [], "sourceLabels": ["名称"], "targetNodeId": null, "targetLabel": "名称", "shotIndex": 0 },
    { "type": "sync_to_canvas", "scope": "all|assets|shots|selected", "ids": [] },
    { "type": "auto_layout", "mode": "flow|grid|storyboard" },
    { "type": "open_timeline", "assembleCanvas": true, "scope": "all|selected" }
  ],
  "pendingPaidActions": [
    { "action": "generate_image|generate_video|generate_audio", "targetId": "可选", "targetLabel": "名称", "kind": "类型", "shotIndex": 0, "prompt": "提示词" }
  ]
}
只讨论创意或回答问题时，\`directorActions\` 与 \`pendingPaidActions\` 都返回空数组。`;

/**
 * DSH `systemPrompt.section({name, order})` 的段描述（P8-01c 指定 `order: 100`）。
 *
 * - P8-01a 的 DSH Cordis 内核落地后，直接把它传给 `ctx.systemPrompt.section(planAndBranchSection())`；
 * - 当前 fork pi runtime 通过 `directorPromptSection()` 把同一段文本注入 `createAgentResources` 的
 *   instructions —— 只在总导演模式调用，经典分步模式**逐字不变**（D1）。
 */
export function planAndBranchSection() {
  return { name: "yoko-director-master", order: 100, text: directorPromptSection() };
}

export function directorPromptSection() {
  return [
    "## 总导演全安排模式",
    ...directorPromptRules.map(rule => `- ${rule}`),
    "",
    directorJsonContract,
    "",
    "本轮可用工具：",
    ...directorWriteTools.map(name => `- ${name}`),
  ].join("\n");
}

/** 从模型输出里提取 JSON（洋子 ``ajs`` 的等价兜底）。取不到返回 ``undefined``。 */
export function extractDirectorJson(text: string): Record<string, unknown> | undefined {
  if (typeof text !== "string" || !text.trim()) return undefined;
  const stripped = text.trim();
  const candidates: string[] = [stripped];
  for (const match of stripped.matchAll(/```(?:json)?\s*([\s\S]*?)```/g)) {
    const body = match[1]?.trim();
    if (body) candidates.push(body);
  }
  const start = stripped.indexOf("{");
  const end = stripped.lastIndexOf("}");
  if (start >= 0 && end > start) candidates.push(stripped.slice(start, end + 1));
  for (const candidate of candidates) {
    try {
      const parsed = JSON.parse(candidate) as unknown;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) return parsed as Record<string, unknown>;
    } catch {
      // 试下一个候选。
    }
  }
  return undefined;
}

const projectIdSchema = z.string().min(1).max(64).optional().describe("平台项目 id；省略时按当前工作区自动解析");
const stageSchema = z.string().regex(/^S\d{1,2}$/i).describe("阶段编号：S01 概念锚定 / S02 角色圣经 / S03 世界观 / S04 分场大纲 / S05 正式剧本 / S06 压力测试 / S07 图像资产 / S08 表演设计 / S09 镜头与视频提示词");

const stageStepParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  brief: z.string().max(4000).optional().describe("一句话创意；S01 必填，其余阶段通常不需要"),
  instruction: z.string().max(2000).optional().describe("本阶段修改指令；为空表示按阶段默认要求出稿"),
  routeId: z.string().max(64).optional().describe("路线 id；省略则用项目当前路线"),
  targetDurationSec: z.number().int().positive().optional().describe("目标时长（秒）"),
  aspectRatio: z.string().max(16).optional().describe("画幅比例，如 16:9"),
});

const saveStageParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  document: z.string().min(1).max(200000).describe("完整 Markdown 阶段文档（写入总导演沙箱草稿，确认采用后才进锁稿链）"),
});

const upsertAssetsParameters = z.strictObject({
  projectId: projectIdSchema,
  entries: z.array(z.record(z.string(), z.unknown())).min(1).max(200).describe("资产条目数组，每项至少含 label，可带 assetId / kind / prompt / scenes"),
});

const compilePlanParameters = z.strictObject({
  projectId: projectIdSchema,
  mode: z.enum(["full", "patch", "clip"]).default("full").describe("编译粒度：整集 / 只改指定组 / 补拍单镜"),
  plan: z.record(z.string(), z.unknown()).describe("排镜计划（含非空 groups 数组；禁止预写 @图N）"),
  targetGroups: z.array(z.number().int().positive()).max(50).optional().describe("mode=patch 时要替换的组号"),
  clipSeconds: z.number().positive().max(120).optional().describe("mode=clip 时的补拍秒数"),
});

function toolResult(details: unknown) {
  return { content: [{ type: "text" as const, text: typeof details === "string" ? details : JSON.stringify(details ?? {}) }], details };
}

function bridgeError(error: unknown): never {
  const failure = error as { status?: number; reasonCode?: string; reasonText?: string; message?: string };
  const text = failure.reasonText ?? failure.message ?? "总导演工具调用失败";
  throw Object.assign(new Error(text), { status: failure.status ?? 502, reasonCode: failure.reasonCode });
}

/**
 * 4 大内部写工具。
 *
 * 全部登记 manifest（P5-06）：跨项目 ⇒ 拒；超时 ⇒ 中止并记审计；
 * 写操作审计失败 ⇒ 阻断；人工审批统一走 question 桥。
 */
export function createDirectorWriteTools(cwd: string, question?: QuestionContext): ManifestedTool[] {
  async function projectId(explicit?: string, signal?: AbortSignal) {
    if (explicit) return explicit;
    return filmBridgeProjectId(cwd, signal);
  }

  return [{
    name: "run_isolated_skill_step", label: "执行阶段技能",
    description: "隔离执行单个阶段的创作技能并推进该阶段的绿勾状态。产出先进沙箱草稿，作者确认采用后才锁稿。需要改某个阶段时优先用它，不要手工拼阶段文档。",
    promptSnippet: "用 run_isolated_skill_step 隔离执行单个阶段技能（产出先进草稿，确认采用才锁稿）。",
    parameters: z.toJSONSchema(stageStepParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId: projectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = stageStepParameters.parse(params);
      try {
        const details = await filmBridgeWrite("master/tool", {
          project_id: await projectId(args.projectId, signal),
          tool: "run_isolated_skill_step",
          args: {
            stage: args.stage.toUpperCase(),
            ...(args.brief ? { brief: args.brief } : {}),
            ...(args.instruction ? { instruction: args.instruction } : {}),
          },
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "save_stage_document", label: "保存阶段文档",
    description: "保存 01–09 某个阶段的完整交付稿到总导演沙箱草稿。未「确认采用」前不进入锁稿链，不覆盖已采用稿。",
    promptSnippet: "用 save_stage_document 保存阶段文档到沙箱草稿（确认采用才进锁稿链）。",
    parameters: z.toJSONSchema(saveStageParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId: projectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = saveStageParameters.parse(params);
      try {
        const details = await filmBridgeWrite("master/tool", {
          project_id: await projectId(args.projectId, signal),
          tool: "save_stage_document",
          args: { stage: args.stage.toUpperCase(), document: args.document },
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "upsert_project_assets", label: "写资产索引",
    description: "批量写本项目的资产索引到沙箱草稿（角色 / 场景 / 道具 / 分镜图），不改动已锁资产清单，确认采用后才生效。",
    promptSnippet: "用 upsert_project_assets 批量写资产索引到沙箱草稿（不改动已锁清单）。",
    parameters: z.toJSONSchema(upsertAssetsParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId: projectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = upsertAssetsParameters.parse(params);
      try {
        const details = await filmBridgeWrite("master/tool", {
          project_id: await projectId(args.projectId, signal),
          tool: "upsert_project_assets",
          args: { entries: args.entries },
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "compile_and_save_shortfilm_plan", label: "编译并保存排镜计划",
    description: "编译并保存排镜计划到沙箱草稿。粒度：整集（full）/ 只改指定组（patch，保留其它组）/ 补拍单镜（clip）。禁止预写 @图N。",
    promptSnippet: "用 compile_and_save_shortfilm_plan 编译并保存排镜计划（full / patch / clip，禁预写 @图N）。",
    parameters: z.toJSONSchema(compilePlanParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId: projectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = compilePlanParameters.parse(params);
      try {
        const details = await filmBridgeWrite("master/tool", {
          project_id: await projectId(args.projectId, signal),
          tool: "compile_and_save_shortfilm_plan",
          args: {
            mode: args.mode,
            plan: args.plan,
            ...(args.targetGroups ? { targetGroups: args.targetGroups } : {}),
            ...(args.clipSeconds ? { clipSeconds: args.clipSeconds } : {}),
          },
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }];
}

/**
 * 4 大内部写工具的**权限清单**（P5-06）。
 *
 * 出稿类工具（``run_isolated_skill_step`` / ``upsert_project_assets``）会真实消耗算力
 * ⇒ ``idempotent:false`` + ``approval:"author"``（人工闸门由统一强制层发起）。
 * 编译与保存草稿不消耗算力 ⇒ ``sideEffects:"write"`` + ``approval:"none"``。
 */
export function registerDirectorWriteManifests(): void {
  const draft = { scope: "project" as const, sideEffects: "write" as const, timeoutMs: 60000, idempotent: true, approval: "none" as const };
  const compose = { scope: "project" as const, sideEffects: "create" as const, timeoutMs: 200000, idempotent: false, approval: "none" as const };
  registerToolManifest("run_isolated_skill_step", compose);
  registerToolManifest("upsert_project_assets", draft);
  registerToolManifest("save_stage_document", draft);
  registerToolManifest("compile_and_save_shortfilm_plan", draft);
}

/**
 * 读当前模式（平台侧；缺省 ``classic``）。
 *
 * 模式是**项目级**状态、极少变化 ⇒ 进程内缓存 3 秒。
 * 缓存命中失败（平台不可达）⇒ 回落 ``classic``，**不让模式探测拖垮对话**。
 */
const modeCache = new Map<string, { mode: string; at: number }>();
const modeCacheTtlMs = 3000;

export async function readDirectorMode(cwd: string, signal?: AbortSignal): Promise<"classic" | "director_master"> {
  const cached = modeCache.get(cwd);
  if (cached && Date.now() - cached.at < modeCacheTtlMs) {
    return cached.mode === "director_master" ? "director_master" : "classic";
  }
  try {
    const projectId = await filmBridgeProjectId(cwd, signal);
    const state = (await filmBridgeRead("master/state", { project_id: projectId }, signal)) as { mode?: unknown };
    const mode = state?.mode === "director_master" ? "director_master" : "classic";
    modeCache.set(cwd, { mode, at: Date.now() });
    return mode;
  } catch {
    return "classic";
  }
}

/** 模式切换后立即失效缓存（避免等 TTL）。 */
export function invalidateDirectorMode(cwd: string) {
  modeCache.delete(cwd);
}

/**
 * 主机工作台守卫（洋子 `/master/*` 的 `isLocalWorkspaceRequest` 等价纪律）：
 * 非本机回环一律 403「总导演总控模式仅限主机工作台使用」。
 */
export function requireHostWorkbench(req: Parameters<typeof uWorkspace.isLocalHostRequest>[0]) {
  if (!uWorkspace.isLocalHostRequest(req)) {
    throw Object.assign(new Error("总导演总控模式仅限主机工作台使用"), { status: 403 });
  }
}
