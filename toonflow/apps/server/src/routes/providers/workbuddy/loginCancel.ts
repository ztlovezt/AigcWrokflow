import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";

export default Router().post("/", validateFields({
  loginId: z.string().max(64).optional(),
}), async (req, res) => {
  res.json(success(u.workbuddyNative.cancelWorkbuddyLogin(req.body.loginId ? String(req.body.loginId) : undefined)));
});
