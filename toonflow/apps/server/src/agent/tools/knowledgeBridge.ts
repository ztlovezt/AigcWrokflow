import { z } from "zod";
import type { QuestionContext } from "@toonflow/tools-scaffold/runtime";
import { filmBridgeProjectId, filmBridgeRead, filmBridgeWrite } from "@/agent/bridge/filmBridge";
import { registerToolManifest, type ManifestedTool } from "@/agent/tools/manifest";

/**
 * 知识桥工具组（P5-03 / C6）。
 *
 * 两个动作，对应洋子 `film-knowledge-bridge` 的「推荐 → 勾选 → 联合写」：
 * 1. `filmKnowledgeSearch` —— **只检索并返回候选**，不写任何状态；
 * 2. `filmKnowledgePick` —— 保存**作者勾选**的条目（写入项目 `agent_knowledge.picks`）。
 *
 * ## 为什么检索在平台侧
 *
 * 知识库的**索引、可借段落过滤、三态**都由平台实现（`core/film_bridge/knowledge.py`）——
 * 只有一份实现；而且**出稿提示词也由平台装配**，平台能按 **id** 自行解析内容。
 * ⇒ 项目里存的是 **id**，不是自由文本 ⇒ Agent 无法通过写入任意文本往 prompt 里塞指令。
 *
 * ## 三态
 *
 * * **A** 关闭 —— 不检索，知识库完全不出现；
 * * **B** 智能匹配 —— 方法书 + 参考作品（只取可借部分）；
 * * **C** 只查方法书 —— 参考作品整条排除。
 */

const searchParameters = z.strictObject({
  projectId: z.string().min(1).max(64).optional().describe("平台项目 id；省略时按当前工作区自动解析"),
  query: z.string().min(1).max(200).describe("要查什么：用作品类型、情绪、场面、技法关键词"),
  stage: z.string().regex(/^S\d{2}$/i).optional().describe("当前阶段；用于加权与适用阶段过滤"),
  mode: z.enum(["A", "B", "C"]).optional().describe("知识库三态；省略时按项目已存的设置（A=关闭）"),
  limit: z.number().int().positive().max(10).optional().describe("返回条数上限"),
});

const pickParameters = z.strictObject({
  projectId: z.string().min(1).max(64).optional().describe("平台项目 id；省略时按当前工作区自动解析"),
  mode: z.enum(["A", "B", "C"]).describe("知识库三态：A 关闭 / B 智能匹配 / C 只查方法书"),
  picks: z.array(z.string().max(200)).max(10).describe("作者勾选的条目 id；空数组表示清空勾选"),
});

type KnowledgeContext = { cwd: string; question?: QuestionContext };

function toolResult(details: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(details) }], details };
}

export function createKnowledgeBridgeTools(context: KnowledgeContext): ManifestedTool[] {
  const { cwd } = context;
  const projectId = async (explicit?: string, signal?: AbortSignal) =>
    explicit ?? (await filmBridgeProjectId(cwd, signal));
  const resolveProjectId = async () => filmBridgeProjectId(cwd);

  /** 读项目当前的知识库设置（三态 + 已勾选）。 */
  async function knowledgeState(project: string, signal?: AbortSignal) {
    const state = await filmBridgeRead<{ agent_knowledge?: { mode?: string; picks?: string[] } }>(
      "workbench/agent-state", { project_id: project }, signal);
    const saved = state?.agent_knowledge ?? {};
    return { mode: (saved.mode ?? "A") as "A" | "B" | "C", picks: saved.picks ?? [] };
  }

  return [{
    name: "filmKnowledgeSearch", label: "检索本地知识库",
    description: "在本地知识库里找可借用的拍摄方法与作品拆解。返回的只是**候选**：作者勾选之后才会进入后续出稿的依据，未勾选的不会出现在任何出稿内容里。知识库关闭时（A 态）不会检索到任何东西。",
    promptSnippet: "用 filmKnowledgeSearch 找可借方法；作者勾选后才可用。",
    parameters: z.toJSONSchema(searchParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = searchParameters.parse(params);
      const project = await projectId(args.projectId, signal);
      const state = await knowledgeState(project, signal);
      const mode = args.mode ?? state.mode;
      if (mode === "A") {
        return toolResult({ mode, candidates: [], note: "知识库处于关闭状态（A），未做任何检索。" });
      }
      const candidates = await filmBridgeRead<{ candidates: unknown[] }>(
        "workbench/knowledge-search",
        {
          project_id: project,
          query: args.query,
          mode,
          ...(args.stage ? { stage: args.stage.toUpperCase() } : {}),
          ...(args.limit ? { limit: String(args.limit) } : {}),
        },
        signal);
      return toolResult({
        mode,
        candidates: candidates?.candidates ?? [],
        hint: "候选不会自动进入出稿依据；请让作者勾选后再用 filmKnowledgePick 保存。",
      });
    },
  }, {
    name: "filmKnowledgePick", label: "保存知识库勾选",
    description: "保存作者对知识库条目的勾选，以及知识库的三态设置（A 关闭 / B 智能匹配 / C 只查方法书）。只有勾选过的条目才可能进入出稿依据；清空勾选即立刻退出上下文。",
    promptSnippet: "用 filmKnowledgePick 保存作者勾选的知识库条目与三态设置。",
    parameters: z.toJSONSchema(pickParameters, { io: "input", target: "draft-07" }),
    executionMode: "sequential",
    resolveProjectId,
    async execute(_id, params, signal) {
      signal?.throwIfAborted();
      const args = pickParameters.parse(params);
      try {
        const details = await filmBridgeWrite("workbench/agent-state", {
          project_id: await projectId(args.projectId, signal),
          agent_knowledge: { mode: args.mode, picks: args.picks },
        }, signal);
        return toolResult(details);
      } catch (error) {
        const cause = error as { reasonCode?: string; reasonText?: string };
        const message = cause?.reasonCode
          ? `平台拒绝（${cause.reasonCode}）：${cause.reasonText || "未提供原因"}`
          : (error instanceof Error ? error.message : "保存知识库勾选失败");
        throw new Error(message);
      }
    },
  }];
}

/** 知识桥工具的权限清单（与九阶段工具同一套强制层）。 */
export function registerKnowledgeBridgeManifests(): void {
  registerToolManifest("filmKnowledgeSearch", {
    scope: "project", sideEffects: "read", timeoutMs: 20000, idempotent: true, approval: "none",
  });
  registerToolManifest("filmKnowledgePick", {
    scope: "project", sideEffects: "write", timeoutMs: 30000, idempotent: true, approval: "none",
  });
}
