import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";

const bridgeOrigin = `http://127.0.0.1:${process.env.FILM_BRIDGE_PORT || 8000}`;

export default Router().get("/", validateFields({ revision_id: z.string().min(1) }, "query"), async (req, res) => {
  try {
    const upstream = await fetch(`${bridgeOrigin}/api/film-bridge/assets/file?revision_id=${encodeURIComponent(String(req.query.revision_id))}`, {
      signal: AbortSignal.timeout(30000),
    });
    if (!upstream.ok || !upstream.body) {
      const text = await upstream.text().catch(() => "");
      return res.status(upstream.status || 502).json({ code: upstream.status || 502, data: null, message: text || "读取资产图片失败" });
    }
    res.set("Cache-Control", "no-store");
    res.set("Content-Type", upstream.headers.get("content-type") || "image/png");
    const { Readable } = await import("node:stream");
    Readable.fromWeb(upstream.body as import("node:stream/web").ReadableStream).pipe(res);
  } catch (err) {
    const cause = err as { message?: string };
    return res.status(502).json({ code: 502, data: null, message: cause.message || "读取资产图片失败" });
  }
});
