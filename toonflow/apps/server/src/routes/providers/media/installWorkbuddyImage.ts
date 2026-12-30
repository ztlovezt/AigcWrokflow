import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";
import { workbuddyImageProviderSource } from "@/utils/media/workbuddyImage";

export default Router().post("/", validateFields({
  replace: z.boolean().optional(),
}), async (_req, res) => {
  try {
    const fileName = "workbuddyImage.ts";
    // 幂等：已安装则按 revision 原地更新，不删文件、不新建副本。
    const existing = await u.mediaProvider.getMediaProvider("workbuddyImage").catch(() => undefined);
    const installed = existing
      ? await u.mediaProvider.saveMediaProvider(fileName, workbuddyImageProviderSource, existing.revision)
      : await u.mediaProvider.addMediaProvider(workbuddyImageProviderSource);
    res.set("Cache-Control", "no-store").json(success({
      installed: true,
      updated: Boolean(existing),
      id: installed.id,
      label: installed.label,
      revision: installed.revision,
      models: installed.models.map(model => model.id),
      note: "WorkBuddy 会员生图已就绪（与「连接配置」共享 CLI 登录态，消耗会员积分，不自动切付费）",
    }));
  } catch (err) {
    const cause = err as { status?: number; message?: string };
    const status = cause.status ?? 500;
    return res.status(status).json(error(cause.message || "安装 WorkBuddy 会员生图供应商失败", {}, status));
  }
});
