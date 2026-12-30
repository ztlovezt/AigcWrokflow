import { z } from "zod";
import type { ToolDefinition } from "@earendil-works/pi-coding-agent";
import type { QuestionContext, QuestionRequest } from "@toonflow/tools-scaffold/runtime";
import { translateMessage } from "@/lib/i18n";
import { filmBridgeProjectId, filmBridgeRead, filmBridgeWrite } from "@/agent/bridge/filmBridge";
import { registerToolManifest, type ManifestedTool } from "@/agent/tools/manifest";

/**
 * 九阶段工作流的 Agent 工具组。
 *
 * 设计纪律（方案 §3.1「关键设计决策」）：
 * 1. **不复制平台逻辑** —— 每个工具只是平台端点的薄封装；门禁、stale、锁稿、
 *    schema 与语义层守卫全在平台侧，工具**无权绕过**。
 * 2. **产物仍走守卫** —— `filmStageGenerate` 返回的是平台**已通过** schema 与
 *    语义层的产物；Agent 只能讨论与引用，不能改写事实。
 * 3. **人工闸门不越权** —— 采用（锁稿）前必须由作者在弹窗里确认批准人（D3）。
 *    审批**统一由 manifest 强制层发起**（`agent/tools/manifest.ts`），
 *    工具只提供「怎么问」，不自己各写一遍。
 * 4. **一次只动一个阶段** —— 工具层不做跨阶段批量（对齐洋子「一次只调一个专业 Skill」）。
 */

const projectIdSchema = z.string().min(1).max(64).optional().describe("平台项目 id；省略时按当前工作区自动解析");
const stageSchema = z.string().regex(/^S\d{1,2}$/i).describe("阶段编号：S01 概念锚定 / S02 角色圣经 / S03 世界观 / S04 分场大纲 / S05 正式剧本 / S06 压力测试 / S07 图像资产 / S08 表演设计 / S09 镜头与视频提示词");

const statusParameters = z.strictObject({ projectId: projectIdSchema });

const stageParameters = z.strictObject({ projectId: projectIdSchema, stage: stageSchema });

const generateParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  brief: z.string().max(4000).optional().describe("一句话创意；S01 必填，其余阶段通常不需要"),
  instruction: z.string().max(2000).optional().describe("本阶段修改指令；为空表示按阶段默认要求出稿"),
  routeId: z.string().max(64).optional().describe("路线 id；省略时用项目当前路线"),
  targetDurationSec: z.number().int().positive().optional().describe("目标时长（秒）"),
  aspectRatio: z.string().max(16).optional().describe("画幅比例，如 16:9"),
});

const adoptParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  artifactId: z.number().int().positive().describe("要采用的产物 id；必须明确是哪一版，不得省略"),
  approvedBy: z.string().max(64).optional().describe("批准人；省略则由作者在确认弹窗里填写"),
});

const reviseParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  instruction: z.string().min(1).max(2000).describe("修改指令；要说清改哪里、怎么改"),
});

const skipParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  reason: z.string().min(1).max(500).describe("跳过理由；平台要求必填"),
  approvedBy: z.string().max(64).optional().describe("批准人；省略则由作者在确认弹窗里填写"),
});

const constraintsParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  items: z.record(z.string(), z.unknown()).describe("本步需求条目，如 {\"must_include\":[\"...\"],\"must_avoid\":[\"...\"]}"),
});

const importParameters = z.strictObject({
  projectId: projectIdSchema,
  inputKind: z.enum(["existing_script", "existing_asset", "t1_brief"]).describe("起步材料类型：已有剧本 / 已有资产 / 一句话创意"),
  content: z.string().min(1).max(60000).describe("材料正文"),
  approvedBy: z.string().max(64).optional().describe("批准人；省略则由作者在确认弹窗里填写"),
  sourceVersion: z.string().max(64).optional().describe("材料来源版本"),
});

const collabParameters = z.strictObject({
  projectId: projectIdSchema,
  target: z.enum(["mode", "workflow", "route"]).describe("切换对象：档位 / 工作模式 / 路线"),
  mode: z.enum(["beginner", "advanced", "expert"]).optional().describe("target=mode 时的档位"),
  workflow: z.enum(["guided", "free"]).optional().describe("target=workflow 时的模式"),
  routeId: z.string().max(64).optional().describe("target=route 时的路线 id"),
  currentMode: z.enum(["beginner", "advanced", "expert"]).optional().describe("当前档位（target=mode 时必填，用于变更校验）"),
});

const agentStateParameters = z.strictObject({ projectId: projectIdSchema });

// U16 可取消作业（作业制三件套）。
const jobStartParameters = z.strictObject({
  projectId: projectIdSchema,
  stage: stageSchema,
  brief: z.string().max(4000).optional().describe("一句话创意；S01 必填，其余阶段通常不需要"),
  instruction: z.string().max(2000).optional().describe("本阶段修改指令"),
  routeId: z.string().max(64).optional().describe("路线 id；省略时用项目当前路线"),
  targetDurationSec: z.number().int().positive().optional().describe("目标时长（秒）"),
  aspectRatio: z.string().max(16).optional().describe("画幅比例，如 16:9"),
});

const jobStatusParameters = z.strictObject({
  projectId: projectIdSchema,
  jobId: z.string().min(1).max(64).describe("作业 id；来自 filmStageGenerateJob"),
});

const jobCancelParameters = z.strictObject({
  projectId: projectIdSchema,
  jobId: z.string().min(1).max(64).describe("作业 id；来自 filmStageGenerateJob"),
});

const agentCheckpointParameters = z.strictObject({
  projectId: projectIdSchema,
  currentStage: z.string().regex(/^S\d{2}$/i).optional().describe("当前推进到的阶段"),
  entryMode: z.enum(["A", "B", "C", "D"]).optional().describe("入口：从零创作 / 已有完整剧本 / 已有部分资料 / 高手镜头优化"),
  positioning: z.enum(["A", "B", "C", "D", "E"]).optional().describe("作品定位"),
  unconfirmedIdeas: z.array(z.string().max(400)).max(20).optional().describe("尚未确认的想法（不得当正式事实使用）"),
  pendingDecisions: z.array(z.string().max(400)).max(20).optional().describe("待作者决定的事项"),
  nextStep: z.string().max(1000).optional().describe("下一步打算做什么"),
});

type FilmBridgeContext = { cwd: string; question?: QuestionContext };

function toolResult(details: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(details) }], details };
}

/** 平台失败时把原因码原样抛给 Agent —— fail-closed，不伪装成空数据。 */
function bridgeError(error: unknown): never {
  const cause = error as { status?: number; reasonCode?: string; reasonText?: string };
  if (cause?.reasonCode) {
    throw new Error(`平台拒绝（${cause.reasonCode}）：${cause.reasonText || "未提供原因"}`);
  }
  throw error instanceof Error ? error : new Error("平台调用失败");
}

/** 人工审批的通用表单：批准人 + 确认开关。 */
function approvalFields(placeholder?: string) {
  return [
    { field: "approvedBy", title: translateMessage("批准人"), type: "input" as const, required: true, placeholder: placeholder || translateMessage("本人") },
    { field: "approved", title: translateMessage("确认"), type: "switch" as const, required: true },
  ];
}

export function createFilmBridgeTools(context: FilmBridgeContext): ManifestedTool[] {
  const { cwd } = context;
  const projectId = async (explicit?: string, signal?: AbortSignal) =>
    explicit ?? (await filmBridgeProjectId(cwd, signal));
  // manifest 强制层用它校验「参数里的项目 == 当前工作区的项目」（防跨项目）。
  const resolveProjectId = async () => filmBridgeProjectId(cwd);

  return [{
    name: "filmStageStatus", label: "查询九阶段进度",
    description: "查询九阶段工作流的当前状态：各阶段是否已出稿、已采用、已跳过或已失效，当前应推进到哪一步，以及上游锁稿与本步需求。开始任何创作前先查一次，不要凭记忆假设进度。",
    promptSnippet: "用 filmStageStatus 查九阶段进度，再用 filmStageRead 读正文。",
    parameters: z.toJSONSchema(statusParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = statusParameters.parse(params);
      try {
        const details = await filmBridgeRead("workbench/overview", { project_id: await projectId(args.projectId, signal) }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageRead", label: "读取阶段正文",
    description: "读取某个阶段当前采用稿与最新草稿的正文内容。讨论剧情、核对事实、引用细节前用它取原文，不要凭概括转述正文。",
    promptSnippet: "用 filmStageRead 读取阶段正文原文。",
    parameters: z.toJSONSchema(stageParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = stageParameters.parse(params);
      try {
        const details = await filmBridgeRead("workbench/stage-artifact", {
          project_id: await projectId(args.projectId, signal),
          stage: args.stage.toUpperCase(),
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageGenerate", label: "出稿",
    description: "按阶段要求生成一稿。真实调用模型并消耗额度，只在用户明确要求出稿或修改时调用；产物会经过平台的 schema 与语义层守卫，不合规会被拒绝。返回平台已守过守卫的产物，不要自行改写其中事实。⚠️ 这个调用**不能真正取消** —— 中途放弃只是不再等待，平台仍会把稿子出完并落库；要真正停下来请用 filmStageGenerateJob + filmStageJobCancel。",
    promptSnippet: "用 filmStageGenerate 出稿，用 filmStageRevise 改稿。",
    parameters: z.toJSONSchema(generateParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = generateParameters.parse(params);
      const body: Record<string, unknown> = {
        project_id: await projectId(args.projectId, signal),
        stage: args.stage.toUpperCase(),
      };
      if (args.brief) body.brief = args.brief;
      if (args.instruction) body.instruction = args.instruction;
      if (args.routeId) body.route_id = args.routeId;
      if (args.targetDurationSec) body.target_duration_sec = args.targetDurationSec;
      if (args.aspectRatio) body.aspect_ratio = args.aspectRatio;
      try {
        const details = await filmBridgeWrite("workbench/generate", body, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageRevise", label: "改稿",
    description: "按作者给的修改指令重出同一阶段的一稿。原稿不会被覆盖：新稿是草稿，采用与否仍由作者决定。指令要说清改哪里、怎么改。",
    promptSnippet: "用 filmStageRevise 按作者指令改稿。",
    parameters: z.toJSONSchema(reviseParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = reviseParameters.parse(params);
      try {
        const details = await filmBridgeWrite("workbench/generate", {
          project_id: await projectId(args.projectId, signal),
          stage: args.stage.toUpperCase(),
          instruction: args.instruction,
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageAdopt", label: "采用并锁稿",
    description: "请求采用某个产物并锁定为该阶段的当前稿。必须先由作者在弹窗里确认批准人，工具不会自动采用。只能采用明确指出的那一版。",
    promptSnippet: "用 filmStageAdopt 请求采用；作者确认后才真正锁稿。",
    parameters: z.toJSONSchema(adoptParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    approvalRequest: (args): QuestionRequest => ({
      title: translateMessage("确认采用"),
      question: [
        translateMessage("阶段"),
        String(args.stage ?? "").toUpperCase(),
        translateMessage("产物"),
        String(args.artifactId ?? ""),
        translateMessage("采用后该阶段将锁定为当前稿，下游会据此继续。"),
      ].join(" "),
      fields: approvalFields(args.approvedBy as string | undefined),
    }),
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = adoptParameters.parse(params);
      const approvedBy = String(args.approvedBy ?? "").trim();
      if (!approvedBy) return toolResult({ adopted: false, reason: "approverMissing" });
      try {
        const details = await filmBridgeWrite("workbench/adopt", {
          project_id: await projectId(args.projectId, signal),
          stage: args.stage.toUpperCase(),
          artifact_id: args.artifactId,
          operator: approvedBy,
          approved_by: approvedBy,
        }, signal);
        return toolResult({ adopted: true, ...(details as Record<string, unknown>) });
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageSkip", label: "跳过可选阶段",
    description: "跳过某个可选阶段（当前只有 S03 世界观与 S06 压力测试可跳）。跳过需要作者确认批准人。跳过不锁稿、不改正文，也不会让下游失效。",
    promptSnippet: "用 filmStageSkip 跳过可选阶段；作者确认后才生效。",
    parameters: z.toJSONSchema(skipParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    approvalRequest: (args): QuestionRequest => ({
      title: translateMessage("确认跳过"),
      question: [
        translateMessage("阶段"),
        String(args.stage ?? "").toUpperCase(),
        translateMessage("理由"),
        String(args.reason ?? ""),
        translateMessage("跳过不锁稿，也不让下游失效。"),
      ].join(" "),
      fields: approvalFields(args.approvedBy as string | undefined),
    }),
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = skipParameters.parse(params);
      const approvedBy = String(args.approvedBy ?? "").trim();
      if (!approvedBy) return toolResult({ skipped: false, reason: "approverMissing" });
      try {
        const details = await filmBridgeWrite("workbench/skip", {
          project_id: await projectId(args.projectId, signal),
          stage: args.stage.toUpperCase(),
          reason: args.reason,
          approved_by: approvedBy,
        }, signal);
        return toolResult({ skipped: true, ...(details as Record<string, unknown>) });
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageConstraints", label: "保存本步需求",
    description: "保存某个阶段的本步需求（必须包含什么、必须避免什么）。保存后才会生效，并随下一次出稿进入产物。平台只支持保存，不支持回读；要确认现状请用 filmStageRead。",
    promptSnippet: "用 filmStageConstraints 保存本步需求；保存后才生效。",
    parameters: z.toJSONSchema(constraintsParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = constraintsParameters.parse(params);
      try {
        const details = await filmBridgeWrite("workbench/constraints", {
          project_id: await projectId(args.projectId, signal),
          stage: args.stage.toUpperCase(),
          items: args.items,
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageImport", label: "导入起步材料",
    description: "导入起步材料：已有剧本、已有资产或一句话创意。导入会成为该阶段的起点锚点，需要作者确认批准人。",
    promptSnippet: "用 filmStageImport 导入起步材料。",
    parameters: z.toJSONSchema(importParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    approvalRequest: (args): QuestionRequest => ({
      title: translateMessage("确认导入"),
      question: [
        translateMessage("类型"),
        String(args.inputKind ?? ""),
        translateMessage("长度"),
        `${String(args.content ?? "").length} 字符`,
        translateMessage("导入会成为起点锚点，之后的出稿以它为准。"),
      ].join(" "),
      fields: approvalFields(args.approvedBy as string | undefined),
    }),
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = importParameters.parse(params);
      const approvedBy = String(args.approvedBy ?? "").trim();
      if (!approvedBy) return toolResult({ imported: false, reason: "approverMissing" });
      const body: Record<string, unknown> = {
        project_id: await projectId(args.projectId, signal),
        input_kind: args.inputKind,
        content: args.content,
        approved_by: approvedBy,
      };
      if (args.sourceVersion) body.source_version = args.sourceVersion;
      try {
        const details = await filmBridgeWrite("workbench/import", body, signal);
        return toolResult({ imported: true, ...(details as Record<string, unknown>) });
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmCollabControl", label: "切换档位模式与路线",
    description: "切换项目的协作档位（新手/进阶/高手）、工作模式（引导/自由）或路线。档位决定 AI 的行为风格：新手直接给完整首版方案，进阶不堆选项，高手只简述冲突与取舍。切路线会让下游阶段标记为失效。",
    promptSnippet: "用 filmCollabControl 调整档位、模式或路线。",
    parameters: z.toJSONSchema(collabParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = collabParameters.parse(params);
      const project = await projectId(args.projectId, signal);
      try {
        if (args.target === "mode") {
          if (!args.mode) throw new Error("切换档位必须给出 mode");
          const details = await filmBridgeWrite("workbench/mode", {
            project_id: project,
            mode: args.mode,
            current_mode: args.currentMode || "",
          }, signal);
          return toolResult(details);
        }
        if (args.target === "workflow") {
          if (!args.workflow) throw new Error("切换工作模式必须给出 workflow");
          const details = await filmBridgeWrite("workbench/workflow", { project_id: project, workflow: args.workflow }, signal);
          return toolResult(details);
        }
        if (!args.routeId) throw new Error("切换路线必须给出 routeId");
        const details = await filmBridgeWrite("workbench/route", { project_id: project, route_id: args.routeId }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageGenerateJob", label: "起一个可取消的出稿作业",
    description: "起一个**可取消**的出稿作业并立即返回 job_id，不等待结果。出稿在平台后台跑：你可以继续做别的事，之后用 filmStageJobStatus 查进度。⚠️ 作业**真实消耗额度**；不想等就明确告诉用户「已发起，稍后看结果」，不要假装已经出稿。",
    promptSnippet: "用 filmStageGenerateJob 起出稿作业（可取消），再用 filmStageJobStatus 查进度。",
    parameters: z.toJSONSchema(jobStartParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = jobStartParameters.parse(params);
      try {
        const details = await filmBridgeWrite("workbench/generate-jobs", {
          project_id: await projectId(args.projectId, signal),
          stage: args.stage.toUpperCase(),
          brief: args.brief ?? "",
          ...(args.instruction ? { instruction: args.instruction } : {}),
          ...(args.routeId ? { route_id: args.routeId } : {}),
          ...(args.targetDurationSec ? { target_duration_sec: args.targetDurationSec } : {}),
          ...(args.aspectRatio ? { aspect_ratio: args.aspectRatio } : {}),
        });
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageJobStatus", label: "查出稿作业状态",
    description: "查一个出稿作业的状态：running（还在跑）/ succeeded（已完成，产物已落库）/ failed（失败）/ cancelled（已取消，未落库）。用 job_id 查，job_id 来自 filmStageGenerateJob。",
    promptSnippet: "用 filmStageJobStatus 查出稿作业状态。",
    parameters: z.toJSONSchema(jobStatusParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = jobStatusParameters.parse(params);
      try {
        const details = await filmBridgeRead("workbench/generate-jobs/status", {
          project_id: await projectId(args.projectId, signal),
          job_id: args.jobId,
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmStageJobCancel", label: "取消出稿作业",
    description: "**真正取消**一个正在跑的出稿作业：出网前取消则一次都不出网（零成本），出网途中取消则断开连接立刻停，出网后取消则结果丢弃、不落库也不锁稿。取消后要如实告诉用户「已取消，不会产生产物」。",
    promptSnippet: "用 filmStageJobCancel 真取消出稿作业。",
    parameters: z.toJSONSchema(jobCancelParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = jobCancelParameters.parse(params);
      try {
        const details = await filmBridgeWrite("workbench/generate-jobs/cancel", {
          project_id: await projectId(args.projectId, signal),
          job_id: args.jobId,
        }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmAgentState", label: "读取会话状态",
    description: "读取本项目的会话状态：当前推进到哪个阶段、属于哪种入口与作品定位，以及还有哪些未确认的想法与待作者决定的事项。每轮开始前先读一次，不要凭对话记忆假设进度。",
    promptSnippet: "用 filmAgentState 读会话状态（当前阶段与待决事项）。",
    parameters: z.toJSONSchema(agentStateParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = agentStateParameters.parse(params);
      try {
        const details = await filmBridgeRead("workbench/agent-state", { project_id: await projectId(args.projectId, signal) }, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }, {
    name: "filmAgentCheckpoint", label: "保存会话状态",
    description: "保存本项目的会话状态：当前阶段、入口与定位、未确认的想法、待作者决定的事项、下一步。只写这些，不影响已有稿件与锁稿。作者确认或否定重要事实、生成较长草稿、准备换阶段时保存一次，跨轮次才不会丢。",
    promptSnippet: "用 filmAgentCheckpoint 保存会话状态（未确认想法 / 待决事项 / 下一步）。",
    parameters: z.toJSONSchema(agentCheckpointParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = agentCheckpointParameters.parse(params);
      const routing: Record<string, unknown> = {};
      if (args.currentStage) routing.current_stage = args.currentStage.toUpperCase();
      if (args.entryMode) routing.entry_mode = args.entryMode;
      if (args.positioning) routing.positioning = args.positioning;
      const checkpoint: Record<string, unknown> = {};
      if (args.unconfirmedIdeas) checkpoint.unconfirmed_ideas = args.unconfirmedIdeas;
      if (args.pendingDecisions) checkpoint.pending_decisions = args.pendingDecisions;
      if (args.nextStep !== undefined) checkpoint.next_step = args.nextStep;
      const body: Record<string, unknown> = { project_id: await projectId(args.projectId, signal) };
      if (Object.keys(routing).length) body.agent_routing = routing;
      if (Object.keys(checkpoint).length) body.agent_checkpoint = checkpoint;
      if (!Object.keys(routing).length && !Object.keys(checkpoint).length) {
        return toolResult({ saved: false, reason: "nothingToSave" });
      }
      try {
        const details = await filmBridgeWrite("workbench/agent-state", body, signal);
        return toolResult(details);
      } catch (error) { return bridgeError(error); }
    },
  }];
}

/**
 * 九阶段工具组的**权限清单**（P5-06）。
 *
 * 超时取值口径：manifest 的超时是**外层兜底**，略高于 `utils/filmBridge` 的
 * HTTP 层超时（读 15s / 写 180s）—— 这样**网络卡死**先由 HTTP 层给出更精确的
 * 错误，manifest 只兜「HTTP 层没兜住」的长尾。
 */
export function registerFilmBridgeManifests(): void {
  const read = { scope: "project" as const, sideEffects: "read" as const, timeoutMs: 20000, idempotent: true, approval: "none" as const };
  const write = { scope: "project" as const, sideEffects: "write" as const, timeoutMs: 30000, idempotent: true, approval: "none" as const };
  registerToolManifest("filmStageStatus", read);
  registerToolManifest("filmStageRead", read);
  registerToolManifest("filmAgentState", read);
  registerToolManifest("filmStageGenerate", { scope: "project", sideEffects: "create", timeoutMs: 200000, idempotent: false, approval: "none" });
  registerToolManifest("filmStageRevise", { scope: "project", sideEffects: "create", timeoutMs: 200000, idempotent: false, approval: "none" });
  registerToolManifest("filmStageAdopt", { scope: "project", sideEffects: "write", timeoutMs: 30000, idempotent: true, approval: "author" });
  registerToolManifest("filmStageSkip", { scope: "project", sideEffects: "write", timeoutMs: 30000, idempotent: true, approval: "author" });
  registerToolManifest("filmStageImport", { scope: "project", sideEffects: "create", timeoutMs: 90000, idempotent: false, approval: "author" });
  registerToolManifest("filmStageConstraints", write);
  registerToolManifest("filmCollabControl", write);
  registerToolManifest("filmAgentCheckpoint", write);
  // U16 可取消作业：起作业 = 创建（消耗额度，但**不阻塞**等待）⇒ sideEffects=create。
  registerToolManifest("filmStageGenerateJob", {
    scope: "project", sideEffects: "create", timeoutMs: 30000, idempotent: false, approval: "none",
  });
  registerToolManifest("filmStageJobStatus", {
    scope: "project", sideEffects: "read", timeoutMs: 20000, idempotent: true, approval: "none",
  });
  registerToolManifest("filmStageJobCancel", {
    scope: "project", sideEffects: "write", timeoutMs: 30000, idempotent: true, approval: "none",
  });
}
