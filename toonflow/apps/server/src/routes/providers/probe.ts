import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success, error } from "@/lib/responseFormat";
import { getChannel, loadProviderRegistry, probeChannel } from "@/utils/providers/registry";

/**
 * P5-05：POST `/api/providers/probe` —— 单通道存在性探测（**只探测不调用**）。
 * body：`{ channelId }` ⇒ 返回该通道的命令/端点/密钥存在性与有效状态。
 */
export default Router().post("/", validateFields({ channelId: z.string().min(1).max(64) }), async (req, res) => {
  try {
    const registry = await loadProviderRegistry();
    const channel = getChannel(registry, req.body.channelId as string);
    const probe = await probeChannel(channel);
    res.set("Cache-Control", "no-store").json(success({
      channel: { id: channel.id, name: channel.name, state: channel.state, installGuide: channel.installGuide },
      probe,
    }));
  } catch (err) {
    res.status(400).json(error(err instanceof Error ? err.message : String(err), null, 400));
  }
});
