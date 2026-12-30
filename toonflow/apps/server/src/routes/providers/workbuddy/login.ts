import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  methodId: z.string().min(1).max(64).optional(),
  switchAccount: z.boolean().optional(),
}), async (req, res) => {
  try {
    const state = await u.workbuddyNative.startWorkbuddyLogin({
      ...(req.body.methodId ? { methodId: String(req.body.methodId) } : {}),
      ...(req.body.switchAccount ? { switchAccount: true } : {}),
    });
    res.set("Cache-Control", "no-store").json(success(state));
  } catch (err) {
    const cause = err as { status?: number; reasonCode?: string; message?: string };
    const status = cause.status ?? 400;
    res.status(status).json(error(cause.message ?? "发起 WorkBuddy 登录失败", { reason_code: cause.reasonCode }, status));
  }
});
