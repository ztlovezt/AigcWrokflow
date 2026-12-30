import { Router } from "express";
import { error } from "@/lib/responseFormat";

const bridgeOrigin = `http://127.0.0.1:${process.env.FILM_BRIDGE_PORT || 8000}`;

/** `GET /api/filmBridge/directorPalettes/image` —— 取资料包里的图片（色板图 / 影视截图）。 */
export default Router().get("/", async (req, res) => {
  const root = String(req.query.root ?? "");
  const path = String(req.query.path ?? "");
  if (!root || !path) {
    return res.status(400).json(error("资料包目录与图片路径都不能为空", { reason_code: "image_params_invalid" }, 400));
  }
  try {
    const upstream = await fetch(
      `${bridgeOrigin}/api/film-bridge/director-palettes/image?root=${encodeURIComponent(root)}&path=${encodeURIComponent(path)}`,
      { signal: AbortSignal.timeout(30000) },
    );
    if (!upstream.ok || !upstream.body) {
      const text = await upstream.text().catch(() => "");
      return res.status(upstream.status || 502).json(error(text || "读取资料包图片失败", { reason_code: "bridge_http_" + (upstream.status || 502) }, upstream.status || 502));
    }
    res.set("Cache-Control", "no-store");
    res.set("Content-Type", upstream.headers.get("content-type") || "image/png");
    const { Readable } = await import("node:stream");
    Readable.fromWeb(upstream.body as import("node:stream/web").ReadableStream).pipe(res);
  } catch (err) {
    const cause = err as { message?: string };
    return res.status(502).json(error(cause.message || "读取资料包图片失败", { reason_code: "bridge_unreachable" }, 502));
  }
});
