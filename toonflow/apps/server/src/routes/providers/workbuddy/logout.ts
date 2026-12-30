import { Router } from "express";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", async (_req, res) => {
  try {
    res.json(success(await u.workbuddyNative.logoutWorkbuddy()));
  } catch (err) {
    const cause = err as { reasonCode?: string; message?: string };
    res.status(400).json(error(cause.message ?? "退出 WorkBuddy 登录失败", { reason_code: cause.reasonCode }, 400));
  }
});
