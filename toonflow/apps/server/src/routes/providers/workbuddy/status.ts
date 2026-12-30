import { Router } from "express";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", async (req, res) => {
  // `?cached=1`：只读进程内状态（毫秒级），供登录弹窗轮询，避免反复 spawn CLI 堆叠请求。
  if (req.query.cached === "1") {
    const login = u.workbuddyNative.getWorkbuddyLoginState();
    const models = u.workbuddyNative.getCachedWorkbuddyModels();
    let runtimeVersion = "";
    try { runtimeVersion = u.workbuddyNative.resolveWorkbuddyRuntime().version; } catch { /* 未安装 */ }
    res.set("Cache-Control", "no-store").json(success({
      available: models.length > 0, authenticated: login.status === "connected" || models.length > 0,
      accountLabel: login.accountLabel ?? "", runtimeVersion,
      authMethods: [], models, login,
      message: login.message,
    }));
    return;
  }
  try {
    const account = await u.workbuddyNative.fetchWorkbuddyModels();
    res.set("Cache-Control", "no-store").json(success({
      ...account,
      login: u.workbuddyNative.getWorkbuddyLoginState(),
    }));
  } catch (err) {
    const cause = err as { reasonCode?: string; message?: string };
    res.status(400).json(success({
      available: false, authenticated: false, accountLabel: "",
      runtimeVersion: "", runtimeSource: "", authMethods: [], models: [],
      reasonCode: cause.reasonCode ?? "cli_missing",
      message: cause.message ?? "WorkBuddy CLI 不可用",
      login: u.workbuddyNative.getWorkbuddyLoginState(),
    }));
  }
});
