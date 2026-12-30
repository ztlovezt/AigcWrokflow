/**
 * WorkBuddy 会员生图 · 媒体供应商（供媒体节点 / 画布图片节点使用）。
 *
 * 与 `localComfyui.ts` 同一装配方式：供应商源码为 TypeScript 文本，由
 * `POST /api/providers/media/installWorkbuddyImage` 幂等安装到 `data/providers/workbuddyImage.ts`。
 * 沙箱内不 import，统一通过 `this.tool.fetch` 调本机回环生图桥（`v1/images/generations`），
 * 由宿主 `workbuddyNative.generateWorkbuddyImage` 走官方 CLI 的 ImageGen 工具。
 *
 * 口径：使用用户本人 WorkBuddy 会员登录态（消耗会员积分）；未登录 / 失败显式报错，**不自动切付费**。
 */
export const workbuddyImageProviderSource = `export default {
  id: "workbuddyImage",
  label: "WorkBuddy · 会员生图",
  version: "1.0.0",
  readme: "与「连接配置」中的 WorkBuddy 官方 CLI 共享会员登录态，无需 API Key。使用官方 ImageGen 工具，支持文字与最多 3 张参考图；输出尺寸与会员积分消耗以官方实际返回为准。",
  rules: [
    { field: "bridge", label: "本机回环桥", value: "http://127.0.0.1:3000/api/providers/workbuddy/v1" },
  ],
  models: [
    {
      id: "workbuddy-image-generator",
      label: "官方图片工具 · WorkBuddy会员",
      type: "image",
      imageSizes: ["auto", "1024x1024", "1024x1536", "1536x1024"],
      imageRatios: ["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3"],
    },
  ],
  async generateImage(request) {
    if (request.model !== "workbuddy-image-generator") throw new Error("请选择 WorkBuddy 官方图片工具");
    if (request.mask) throw new Error("WorkBuddy 会员图片工具暂不支持蒙版");
    if ((request.images || []).length > 3) throw new Error("WorkBuddy 会员生图每次最多 3 张参考图");
    const bridge = String(this.config.bridge || "http://127.0.0.1:3000/api/providers/workbuddy/v1").replace(/\\/+$/, "");
    const resp = await this.tool.fetch(bridge + "/images/generations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt: request.prompt,
        ...(request.size ? { size: request.size } : {}),
        ...(request.ratio ? { ratio: request.ratio } : {}),
        ...(request.images && request.images.length ? {
          images: request.images.map((img, index) => ({
            name: img.name || ("reference-" + (index + 1)),
            mimeType: img.mimeType,
            data: img.type === "base64" ? img.data : Buffer.from(img.data).toString("base64"),
          })),
        } : {}),
      }),
    });
    const text = await resp.text();
    if (!resp.ok) {
      let detail = text.slice(0, 300);
      try { detail = JSON.parse(text).error?.message || detail; } catch {}
      throw new Error("WorkBuddy 会员生图失败（HTTP " + resp.status + "）：" + detail);
    }
    const body = JSON.parse(text);
    const item = body.data && body.data[0];
    if (!item || !item.b64_json) throw new Error("WorkBuddy 未返回有效图片数据");
    const bytes = new Uint8Array(Buffer.from(item.b64_json, "base64"));
    const ext = item.mimeType === "image/png" ? "png" : item.mimeType === "image/webp" ? "webp" : "jpg";
    return [{ type: "binary", data: bytes, mimeType: item.mimeType || "image/jpeg", mediaType: "image", name: "workbuddy-image." + ext }];
  },
};
`;
