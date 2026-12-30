/**
 * 本地 ComfyUI 媒体供应商（**P5-00 决策③ · T3**）。
 *
 * == 为什么需要它 ==
 *
 * fork 的媒体生成链路（`/api/ai/media/generate`）必须先有一个**已安装的媒体供应商源码**；
 * 本部署一个都没装（`GET /api/ai/media/models` 返回空数组）⇒ 上游生成节点路**不可达**。
 * 本适配器把**本机 ComfyUI**（`http://127.0.0.1:8188`）注册成一个媒体供应商，
 * 于是上游节点路也能走**本地算力**：
 *
 * * **不需要任何密钥**（本地回环）；
 * * **不碰付费通道**（与 Q4「本地优先、不自动切付费」一致）；
 * * 第三方付费供应商**保留为候选**（`comfyuiLocal` 不可达时由用户手动切换 ——
 *   本适配器**不做**自动切换，符合「切通道须人工批准」）。
 *
 * == 与平台侧的关系（D2 不双写）==
 *
 * 平台侧 `core/film_bridge/image_provider.py` 已有**自己的** ComfyUI 通道
 * （`qwen_image_2.1_turbo` / MiniMax H3 视频链，两者都已实测出片）。
 * 本适配器是 **fork 侧的上游节点路**，与平台侧各自独立：
 * 平台侧继续产出**证据链**（Attempt/QA/回执），fork 侧产出**交互式生成**。
 * 二者共用同一个本机 ComfyUI 服务，但**不共享状态**、**不复制工作流定义**
 * （工作流由本适配器按模型名组装，与平台侧各自的 plan 分离）。
 *
 * == 装配方式 ==
 *
 * 供应商源码是一段 **TypeScript 文本**（`export default { ... }`）——
 * fork 的供应商加载器会把它转译后在受限上下文里执行（**不允许 import**）。
 * 因此这里以**字符串**形式保存源码，由 `POST /api/providers/media/installLocalComfyui`
 * 装进 `data/providers/comfyuiLocal.ts`。
 */

/** 供应商源码文本（装进 `data/providers/comfyuiLocal.ts`）。 */
export const localComfyuiProviderSource = `export default {
  id: "comfyuiLocal",
  label: "本地 ComfyUI",
  version: "1",
  readme: "本机 ComfyUI（默认 http://127.0.0.1:8188）。只走本地算力，无需密钥；第三方付费供应商保留为候选，切换须人工批准。",
  rules: [
    { field: "endpoint", label: "ComfyUI 地址", value: "http://127.0.0.1:8188" },
    { field: "unet", label: "图像 UNET 模型", value: "qwen_image_2.1_turbo_int8_convrot.safetensors" },
    { field: "vae", label: "图像 VAE 模型", value: "qwen_image_2.1_vae_bf16.safetensors" },
    { field: "clip", label: "图像文本编码器", value: "qwen3vl_8b_int8_convrot.safetensors" },
    { field: "videoUnet", label: "视频 UNET 模型", value: "minimax_h3_ref2va_pruned_int8_convrot.safetensors" },
    { field: "videoLora", label: "视频 LoRA（4 步加速）", value: "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors" },
    { field: "videoClip", label: "视频文本编码器", value: "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors" },
    { field: "videoVae", label: "视频 VAE", value: "minimax_h3_video_vae_int8_convrot.safetensors" },
    { field: "videoAudioVae", label: "音频 VAE", value: "minimax_h3_audio_vae_fp32.safetensors" },
  ],
  models: [
    {
      id: "qwen_image_2.1_turbo",
      label: "Qwen Image 2.1 Turbo（本地）",
      type: "image",
      imageSizes: ["768x768", "1024x1024", "832x1216"],
      imageRatios: ["1:1", "9:16", "16:9"],
    },
    {
      id: "minimax_h3_ref2v",
      label: "MiniMax H3 参考生视频（本地）",
      type: "video",
      videoDurations: [4, 6, 8],
      videoRatios: ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
    },
  ],
  async uploadComfyuiImage(endpoint, input) {
    // 参考图按 base64 字节上传到 ComfyUI 的 input 目录，再由 LoadImage 引用。
    const bytes = input.type === "base64" ? Uint8Array.from(atob(input.data), (char) => char.charCodeAt(0))
      : input.type === "binary" ? input.data : null;
    if (!bytes || !bytes.length) throw new Error("ComfyUI 参考图内容为空");
    const source = String(input.name || "reference.png").split(/[\\/]/).pop();
    const name = "toonflow_" + String(this.tool.hash(bytes)) + "_" + source;
    // 手写 multipart：供应商沙箱里没有 FormData，只有 Blob。
    const boundary = "----toonflow" + Date.now().toString(16);
    const body = new Blob([
      "--" + boundary + "\\r\\nContent-Disposition: form-data; name=\\"image\\"; filename=\\"" + name + "\\"\\r\\nContent-Type: " + (input.mimeType || "image/png") + "\\r\\n\\r\\n",
      bytes,
      "\\r\\n--" + boundary + "\\r\\nContent-Disposition: form-data; name=\\"type\\"\\r\\n\\r\\ninput\\r\\n"
        + "--" + boundary + "\\r\\nContent-Disposition: form-data; name=\\"overwrite\\"\\r\\n\\r\\ntrue\\r\\n"
        + "--" + boundary + "--\\r\\n",
    ], { type: "multipart/form-data; boundary=" + boundary });
    const response = await this.tool.fetch(endpoint + "/upload/image", { method: "POST", body });
    if (!response.ok) throw new Error("ComfyUI 上传参考图失败（HTTP " + response.status + "）");
    const result = await response.json();
    const uploaded = String(result.name || name);
    return result.subfolder ? result.subfolder + "/" + uploaded : uploaded;
  },
  toPicturePrompt(prompt, order, hasFirstFrame) {
    // 宿主用 {{ref N}} 编号参考；MiniMax H3 的提示词要 <Picture K>，K 是 ref_images 的序号。
    const list = Array.isArray(order) ? order : [];
    return String(prompt || "").replace(/\\{\\{ref (\\d+)\\}\\}/g, (match, number) => {
      const entry = list[Number(number) - 1];
      if (!entry) return match;
      if (entry.type === "firstFrame") return "<Picture 1>";
      if (entry.type !== "image") return match;
      return "<Picture " + ((hasFirstFrame ? 2 : 1) + Number(entry.index || 0)) + ">";
    });
  },
  async generateImage(request) {
    const endpoint = String(this.config.endpoint || "http://127.0.0.1:8188").replace(/\\/$/, "");
    const size = String(request.size || "768x768");
    const [widthRaw, heightRaw] = size.split("x");
    const width = Math.max(16, Math.min(4096, Number(widthRaw) || 768));
    const height = Math.max(16, Math.min(4096, Number(heightRaw) || 768));
    const graph = {
      "1": { class_type: "UNETLoader", inputs: { unet_name: this.config.unet, weight_dtype: "default" } },
      "2": { class_type: "CLIPLoader", inputs: { clip_name: this.config.clip, type: "qwen_image", device: "default" } },
      "3": { class_type: "VAELoader", inputs: { vae_name: this.config.vae } },
      "4": { class_type: "CLIPTextEncode", inputs: { text: request.prompt, clip: ["2", 0] } },
      "5": { class_type: "EmptySD3LatentImage", inputs: { width, height, batch_size: 1 } },
      "6": { class_type: "ModelSamplingAuraFlow", inputs: { model: ["1", 0], shift: 3.0 } },
      "7": { class_type: "KSampler", inputs: {
        model: ["6", 0], positive: ["4", 0], negative: ["4", 0], latent_image: ["5", 0],
        seed: Math.floor(Date.now() % 2147483647), steps: 8, cfg: 1.0,
        sampler_name: "euler", scheduler: "simple", denoise: 1.0 } },
      "8": { class_type: "VAEDecode", inputs: { samples: ["7", 0], vae: ["3", 0] } },
      "9": { class_type: "SaveImage", inputs: { filename_prefix: "toonflow_local", images: ["8", 0] } },
    };
    const submitted = await this.tool.fetch(endpoint + "/prompt", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: graph }),
    });
    if (!submitted.ok) {
      const detail = await submitted.text();
      throw new Error("ComfyUI 拒绝工作流（HTTP " + submitted.status + "）：" + detail.slice(0, 400));
    }
    const body = await submitted.json();
    const promptId = body && body.prompt_id;
    if (!promptId) throw new Error("ComfyUI 未返回 prompt_id");
    const deadline = Date.now() + 600000;
    let images = [];
    while (Date.now() < deadline) {
      this.signal && this.signal.throwIfAborted();
      const history = await this.tool.fetch(endpoint + "/history/" + promptId);
      if (history.ok) {
        const data = await history.json();
        const entry = data && data[promptId];
        const outputs = (entry && entry.outputs) || {};
        for (const node of Object.values(outputs)) {
          for (const image of node.images || []) {
            images.push(image);
          }
        }
        if (images.length) break;
        if (entry && entry.status && entry.status.status_str === "error") {
          throw new Error("ComfyUI 出图失败：" + JSON.stringify(entry.status).slice(0, 400));
        }
      }
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
    if (!images.length) throw new Error("ComfyUI 等待出图超时（10 分钟）");
    const info = images[0];
    const query = "?filename=" + encodeURIComponent(info.filename)
      + "&subfolder=" + encodeURIComponent(info.subfolder || "")
      + "&type=" + encodeURIComponent(info.type || "output");
    const file = await this.tool.fetch(endpoint + "/view" + query);
    if (!file.ok) throw new Error("ComfyUI 读取出图文件失败（HTTP " + file.status + "）");
    const bytes = new Uint8Array(await file.arrayBuffer());
    const mimeType = info.filename && info.filename.endsWith(".jpg") ? "image/jpeg" : "image/png";
    return [{ type: "binary", data: bytes, mimeType, mediaType: "image", name: info.filename }];
  },
  async generateVideo(request) {
    const endpoint = String(this.config.endpoint || "http://127.0.0.1:8188").replace(/\\/$/, "");
    // 画幅：ComfyUI 的 ResolutionSelector 用带后缀的标签（与平台侧 build_workflow_from_units 同源）
    const ratioLabels = {
      "16:9": "16:9 (Widescreen)", "9:16": "9:16 (Portrait Widescreen)",
      "1:1": "1:1 (Square)", "4:3": "4:3 (Standard)", "3:4": "3:4 (Portrait Standard)",
      "21:9": "21:9 (Ultrawide)", "2:3": "2:3 (Portrait Photo)", "3:2": "3:2 (Photo)",
    };
    const ratio = String(request.ratio || "16:9");
    const aspectRatio = ratioLabels[ratio] || "16:9 (Widescreen)";
    const duration = Math.max(1, Number(request.duration) || 6);
    // 帧数：与平台侧同式（24fps，落到 17k+5 网格）
    const expression = "max(5, round(a * 24)) + (5 - (max(5, round(a * 24)) % 17)) % 17";
    // 参考图：首帧排第一，其余按序 —— MiniMax H3 的 ref_images 顺序即 <Picture N> 的编号。
    const refInputs = [];
    if (request.firstFrame) refInputs.push(request.firstFrame);
    for (const image of request.images || []) refInputs.push(image);
    const uploads = [];
    for (const input of refInputs) uploads.push(await this.uploadComfyuiImage(endpoint, input));
    // 提示词里的 {{ref N}} 按 referenceOrder 换算成模型要的 <Picture K>。
    const prompt = this.toPicturePrompt(String(request.prompt || ""), request.referenceOrder, !!request.firstFrame);
    const refImageInputs = {};
    uploads.forEach((_name, index) => { refImageInputs["ref_images.ref_image_" + index] = [String(30 + index), 0]; });
    const graph = {
      "1": { class_type: "UNETLoader", inputs: { unet_name: this.config.videoUnet, weight_dtype: "default" } },
      "2": { class_type: "LoraLoaderModelOnly", inputs: { model: ["1", 0], lora_name: this.config.videoLora, strength_model: 1.0 } },
      "3": { class_type: "BasicScheduler", inputs: { model: ["2", 0], scheduler: "simple", steps: 4, denoise: 1.0 } },
      "4": { class_type: "CLIPLoader", inputs: { clip_name: this.config.videoClip, type: "minimax", device: "default" } },
      "5": { class_type: "VAELoader", inputs: { vae_name: this.config.videoVae } },
      "6": { class_type: "VAELoader", inputs: { vae_name: this.config.videoAudioVae } },
      "7": { class_type: "ResolutionSelector", inputs: { aspect_ratio: aspectRatio, megapixels: 0.4, multiple: 32 } },
      "8": { class_type: "PrimitiveFloat", inputs: { value: duration } },
      "9": { class_type: "ComfyMathExpression", inputs: { "values.a": ["8", 0], expression } },
      "10": { class_type: "RandomNoise", inputs: { noise_seed: Math.floor(Date.now() % 2147483647) } },
      "11": { class_type: "MiniMaxH3ReferenceToVideo", inputs: {
        clip: ["4", 0], width: ["7", 0], height: ["7", 1], length: ["9", 1],
        vae: ["5", 0], audio_vae: ["6", 0], prompt, ref_image_size: "match", ...refImageInputs } },
      "12": { class_type: "BasicGuider", inputs: { model: ["2", 0], conditioning: ["11", 0] } },
      "13": { class_type: "KSamplerSelect", inputs: { sampler_name: "res_multistep" } },
      "14": { class_type: "SamplerCustomAdvanced", inputs: {
        noise: ["10", 0], guider: ["12", 0], sampler: ["13", 0], sigmas: ["3", 0], latent_image: ["11", 1] } },
      "15": { class_type: "VAEDecode", inputs: { samples: ["14", 0], vae: ["5", 0] } },
      "16": { class_type: "VAEDecodeAudio", inputs: { samples: ["14", 0], vae: ["6", 0] } },
      "17": { class_type: "CreateVideo", inputs: {
        images: ["15", 0], audio: ["16", 0], fps: 24.0, bit_depth: 8,
        color_space: "sRGB", chroma_subsampling: "auto" } },
      "18": { class_type: "SaveVideo", inputs: {
        video: ["17", 0], filename_prefix: "video/toonflow_local", format: "auto", codec: "auto" } },
    };
    // 参考图各一个 LoadImage 节点（节点号 30 起，避开工作流自带编号）。
    uploads.forEach((name, index) => {
      graph[String(30 + index)] = { class_type: "LoadImage", inputs: { image: name } };
    });
    const submitted = await this.tool.fetch(endpoint + "/prompt", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: graph }),
    });
    if (!submitted.ok) {
      const detail = await submitted.text();
      throw new Error("ComfyUI 拒绝视频工作流（HTTP " + submitted.status + "）：" + detail.slice(0, 400));
    }
    const body = await submitted.json();
    const promptId = body && body.prompt_id;
    if (!promptId) throw new Error("ComfyUI 未返回 prompt_id");
    const deadline = Date.now() + 1800000;
    let videos = [];
    while (Date.now() < deadline) {
      this.signal && this.signal.throwIfAborted();
      const history = await this.tool.fetch(endpoint + "/history/" + promptId);
      if (history.ok) {
        const data = await history.json();
        const entry = data && data[promptId];
        const outputs = (entry && entry.outputs) || {};
        for (const node of Object.values(outputs)) {
          // SaveVideo 把视频放在 images 列表里（不是 files）——只认 files 会漏掉视频
          for (const video of node.videos || node.images || node.files || []) {
            videos.push(video);
          }
        }
        if (videos.length) break;
        if (entry && entry.status && entry.status.status_str === "error") {
          throw new Error("ComfyUI 出片失败：" + JSON.stringify(entry.status).slice(0, 400));
        }
      }
      await new Promise((resolve) => setTimeout(resolve, 3000));
    }
    if (!videos.length) throw new Error("ComfyUI 等待出片超时（30 分钟）");
    const info = videos[0];
    const query = "?filename=" + encodeURIComponent(info.filename)
      + "&subfolder=" + encodeURIComponent(info.subfolder || "")
      + "&type=" + encodeURIComponent(info.type || "output");
    const file = await this.tool.fetch(endpoint + "/view" + query);
    if (!file.ok) throw new Error("ComfyUI 读取出片文件失败（HTTP " + file.status + "）");
    const bytes = new Uint8Array(await file.arrayBuffer());
    const name = info.filename || "toonflow_local.mp4";
    const mimeType = name.endsWith(".webm") ? "video/webm" : name.endsWith(".mov") ? "video/quicktime" : "video/mp4";
    return [{ type: "binary", data: bytes, mimeType, mediaType: "video", name }];
  },
};
`;
