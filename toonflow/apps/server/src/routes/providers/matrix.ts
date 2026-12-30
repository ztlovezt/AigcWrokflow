import { Router } from "express";
import { success, error } from "@/lib/responseFormat";
import { buildMatrix, loadProviderRegistry, probeAll } from "@/utils/providers/registry";

/**
 * P5-05：GET `/api/providers/matrix` —— Provider/CLI 四态矩阵。
 * 只读：返回注册表声明 + 实时探测后的**有效四态分列**。
 */
export default Router().get("/", async (_req, res) => {
  try {
    const registry = await loadProviderRegistry();
    const probes = await probeAll(registry);
    res.set("Cache-Control", "no-store").json(success({
      registry_version: registry.registry_version,
      probed_at: new Date().toISOString(),
      channels: registry.channels.map(channel => ({
        ...channel,
        probe: probes.find(item => item.channelId === channel.id) ?? null,
      })),
      matrix: buildMatrix(registry, probes),
    }));
  } catch (err) {
    res.status(500).json(error(`注册表读取失败：${err instanceof Error ? err.message : String(err)}`, null, 500));
  }
});
