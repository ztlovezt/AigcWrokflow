import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

// 只允许写白名单内的两个段 —— 与平台侧的白名单一致，这里先挡一层，
// 平台侧仍会再校验一次（fail-closed 不靠单边）。
const routingSchema = z.object({
  entry_mode: z.enum(["A", "B", "C", "D"]).optional(),
  positioning: z.enum(["A", "B", "C", "D", "E"]).optional(),
  current_stage: z.string().regex(/^S\d{2}$/i).optional(),
}).strict();

const checkpointSchema = z.object({
  unconfirmed_ideas: z.array(z.string().max(400)).max(20).optional(),
  pending_decisions: z.array(z.string().max(400)).max(20).optional(),
  next_step: z.string().max(1000).optional(),
}).strict();

const knowledgeSchema = z.object({
  mode: z.enum(["A", "B", "C"]).optional(),
  picks: z.array(z.string().max(200)).max(20).optional(),
}).strict();

const skillSelectionSchema = z.record(
  z.string().regex(/^S0[1-9]$/i),
  z.array(z.string().regex(/^\d{2}-[A-Z]$/i)).max(10),
);

export default Router().post("/", validateFields({
  project_id: z.string().min(1).max(64),
  agent_routing: routingSchema.optional(),
  agent_checkpoint: checkpointSchema.optional(),
  agent_knowledge: knowledgeSchema.optional(),
  agent_skill_selection: skillSelectionSchema.optional(),
}), async (req, res) => {
  try {
    const payload = await u.filmBridge.postFilmBridge("workbench/agent-state", {
      project_id: req.body.project_id,
      ...(req.body.agent_routing ? { agent_routing: req.body.agent_routing } : {}),
      ...(req.body.agent_checkpoint ? { agent_checkpoint: req.body.agent_checkpoint } : {}),
      ...(req.body.agent_knowledge ? { agent_knowledge: req.body.agent_knowledge } : {}),
      ...(req.body.agent_skill_selection ? { agent_skill_selection: req.body.agent_skill_selection } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(payload));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; reasonText?: string };
    const status = cause.status ?? 502;
    return res.status(status).json(error(cause.reasonText || "保存会话状态失败", { reason_code: cause.reasonCode }, status));
  }
});
