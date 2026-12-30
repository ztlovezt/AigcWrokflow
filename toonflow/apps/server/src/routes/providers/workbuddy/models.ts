import { Router } from "express";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", async (req, res) => {
  try {
    const account = await u.workbuddyNative.fetchWorkbuddyModels(undefined, req.query.force === "1");
    res.set("Cache-Control", "no-store").json(success(account));
  } catch (err) {
    const cause = err as { reasonCode?: string; message?: string };
    res.status(400).json(success({
      available: false, authenticated: false, accountLabel: "",
      runtimeVersion: "", runtimeSource: "", authMethods: [], models: [],
      reasonCode: cause.reasonCode ?? "cli_missing",
      message: cause.message ?? "WorkBuddy CLI 不可用",
    }));
  }
});
