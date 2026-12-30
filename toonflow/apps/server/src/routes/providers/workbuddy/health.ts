import { Router } from "express";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().get("/", async (req, res) => {
  const probe = req.query.probe === "1";
  const health = probe || !u.workbuddyNative.getWorkbuddyHealth()
    ? await u.workbuddyNative.checkWorkbuddyHealth(probe)
    : u.workbuddyNative.getWorkbuddyHealth()!;
  res.set("Cache-Control", "no-store").json(success(health));
});
