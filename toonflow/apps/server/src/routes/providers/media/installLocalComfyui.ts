import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import u from "@/utils";
import { localComfyuiProviderSource } from "@/utils/media/localComfyui";

export default Router().post("/", validateFields({
  replace: z.boolean().optional(),
}), async (req, res) => {
  try {
    const fileName = "comfyuiLocal.ts";
    // 已安装 ⇒ 按当前 revision **原地更新**（不删文件、不新建副本）。
    const existing = await u.mediaProvider.getMediaProvider("comfyuiLocal").catch(() => undefined);
    const installed = existing
      ? await u.mediaProvider.saveMediaProvider(fileName, localComfyuiProviderSource, existing.revision)
      : await u.mediaProvider.addMediaProvider(localComfyuiProviderSource);
    res.set("Cache-Control", "no-store").json(success({
      installed: true,
      updated: Boolean(existing),
      id: installed.id,
      label: installed.label,
      revision: installed.revision,
      models: installed.models.map((model) => model.id),
      note: "本地 ComfyUI 供应商已就绪（无需密钥）；第三方付费供应商保留为候选，切换须人工批准",
    }));
  } catch (err) {
    const cause = err as { status?: number; message?: string };
    const status = cause.status ?? 500;
    return res.status(status).json(error(cause.message || "安装本地 ComfyUI 供应商失败", {}, status));
  }
});
