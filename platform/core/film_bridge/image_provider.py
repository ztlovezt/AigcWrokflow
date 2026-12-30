"""P4-03：本地图片通道（ComfyUI 优先）—— 真实出图与通道登记。

== 决策口径（负责人 2026-12-08 确认 Q4）==

* **ComfyUI 本地优先**；
* **不自动切付费** —— 本模块**只**认本机 ComfyUI；它不可用时**显式失败**，
  **不**自动改走任何付费通道（那需要人工批准）。

== 通道登记（P4-03 验收要求）==

每条通道登记：**能力声明 / 价格 / secret_ref**。
本地 ComfyUI 的口径：
* 能力：`image.generate`（文生图）；
* 价格：**0（本地算力）** —— 但**电费/硬件是隐含成本**，如实写「本地算力，无按次计费」；
* `secret_ref`：**无**（本地通道不需要密钥）⇒ 写空串并注明「本地通道无密钥」。

== 实测基线（2026-12-08）==

`qwen_image_2.1_turbo_int8_convrot.safetensors` + `qwen3vl_8b_int8_convrot.safetensors`
+ `qwen_image_2.1_vae_bf16.safetensors` ⇒ **真实出图成功**（768×768，约 155 s）。
证据：`output/verification/2026-12-08_p4_03_comfy_probe.json`。
"""
from __future__ import annotations

import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_COMFY_ORIGIN = "http://127.0.0.1:8188"

#: 实测可用的模型组合（2026-12-08 真机出图验证过，不是猜的）。
DEFAULT_UNET = "qwen_image_2.1_turbo_int8_convrot.safetensors"
DEFAULT_TEXT_ENCODER = "qwen3vl_8b_int8_convrot.safetensors"
DEFAULT_VAE = "qwen_image_2.1_vae_bf16.safetensors"

#: 出图超时（秒）—— 实测单张 768×768 约 155 s，故留足余量。
DEFAULT_TIMEOUT_SEC = 600


class ImageProviderError(Exception):
    """fail-closed：图片通道失败（**不静默降级**、**不自动切付费**）。"""


@dataclass
class ProviderEndpoint:
    """**通道登记**（P4-03 验收：能力 / 价格 / secret_ref 齐备）。"""

    endpoint_id: str
    kind: str
    origin: str
    capabilities: list[str]
    price_note: str
    secret_ref: str
    verified: bool
    models: list[str]
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "endpoint_id": self.endpoint_id,
            "kind": self.kind,
            "origin": self.origin,
            "capabilities": list(self.capabilities),
            "price_note": self.price_note,
            "secret_ref": self.secret_ref,
            "verified": self.verified,
            "models": list(self.models),
            "note": self.note,
        }


def comfy_endpoint(origin: str = DEFAULT_COMFY_ORIGIN) -> ProviderEndpoint:
    """本机 ComfyUI 的**通道登记**（本地、无密钥、零按次计费）。"""
    return ProviderEndpoint(
        endpoint_id="comfyui.local",
        kind="local",
        origin=origin,
        capabilities=["image.generate"],
        price_note="本地算力，无按次计费（电费与硬件折旧为隐含成本）",
        secret_ref="",  # 本地通道**不需要密钥**
        verified=True,
        models=[DEFAULT_UNET, DEFAULT_TEXT_ENCODER, DEFAULT_VAE],
        note="Q4 决策：ComfyUI 本地优先；不可用时显式失败，**不自动切付费**",
    )


def workbuddy_endpoint() -> ProviderEndpoint:
    """WorkBuddy 会员生图通道登记（消耗会员积分，走本机 fork 回环桥，不存密钥）。"""
    port = os.environ.get("TOONFLOW_SERVER_PORT", "3000")
    return ProviderEndpoint(
        endpoint_id="workbuddy.cli",
        kind="subscription",
        origin="http://127.0.0.1:%s/api/providers/workbuddy/v1" % port,
        capabilities=["image.generate"],
        price_note="WorkBuddy 会员订阅（消耗会员积分，以官方实际结算为准）",
        secret_ref="cli-session:<toonflowData>/nativeAccounts/workbuddy",
        verified=True,
        models=["workbuddy-image-generator"],
        note="须先在「连接配置」完成 WorkBuddy 登录；未登录/失败显式报错，**不自动切付费**",
    )


def _image_size(data: bytes) -> tuple[int, int]:
    """从 PNG / JPEG 文件头读取真实像素尺寸（无第三方依赖）。"""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        idx = 2
        while idx + 9 < len(data):
            if data[idx] != 0xFF:
                idx += 1
                continue
            marker = data[idx + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[idx + 5:idx + 9])
                return w, h
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                idx += 2
                continue
            seg_len = struct.unpack(">H", data[idx + 2:idx + 4])[0]
            idx += 2 + seg_len
    return 0, 0


def generate_workbuddy_image(*, prompt: str, output_dir: str,
                             width: int = 1024, height: int = 1024,
                             ratio: str = "", timeout_sec: int = 240,
                             filename_prefix: str = "workbuddy") -> dict:
    """经本机 fork 回环桥调用 WorkBuddy 官方 ImageGen 真实出图（消耗会员积分）。

    **fail-closed**：未登录 / 超时 / 官方工具失败 ⇒ 抛 `ImageProviderError`，不返回占位图、不切付费。
    """
    if not (prompt or "").strip():
        raise ImageProviderError("prompt 不能为空")
    endpoint = workbuddy_endpoint()
    size = "%dx%d" % (width, height) if width > 0 and height > 0 else "auto"
    started = time.time()
    req = urllib.request.Request(
        endpoint.origin + "/images/generations",
        data=json.dumps({
            "prompt": prompt, "size": size,
            **({"ratio": ratio} if ratio else {}),
        }, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")[:600]
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:  # noqa: BLE001
            detail = raw
        raise ImageProviderError("WorkBuddy 会员生图失败（HTTP %s）：%s" % (exc.code, detail)) from exc
    except Exception as exc:  # noqa: BLE001
        raise ImageProviderError("WorkBuddy 会员生图连接失败：%s: %s" % (type(exc).__name__, exc)) from exc

    items = body.get("data") or []
    if not items or not items[0].get("b64_json"):
        raise ImageProviderError("WorkBuddy 未返回有效图片：%s" % json.dumps(body, ensure_ascii=False)[:300])
    raw_bytes = base64.b64decode(items[0]["b64_json"])
    ext = "png" if raw_bytes[:8] == b"\x89PNG\r\n\x1a\n" else "jpg"
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / ("%s_%d.%s" % (filename_prefix, int(time.time() * 1000), ext))
    dest.write_bytes(raw_bytes)
    real_w, real_h = _image_size(raw_bytes)

    from .assets import sha256_of_file
    return {
        "path": str(dest),
        "sha256": sha256_of_file(dest),
        "width": real_w or width,
        "height": real_h or height,
        "provider": endpoint.endpoint_id,
        "model_id": str(body.get("model") or "workbuddy-image-generator"),
        "prompt": prompt,
        "seed": 0,
        "elapsed_sec": round(time.time() - started, 1),
    }


def _post_json(url: str, payload: dict, timeout: int) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _get_json(url: str, timeout: int) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def comfy_available(origin: str = DEFAULT_COMFY_ORIGIN, timeout: int = 5) -> bool:
    """ComfyUI 是否在监听（**只探活**，不做任何生成）。"""
    try:
        _get_json(f"{origin}/system_stats", timeout=timeout)
        return True
    except Exception:
        return False


def build_graph(prompt: str, *, unet: str = DEFAULT_UNET,
                text_encoder: str = DEFAULT_TEXT_ENCODER,
                vae: str = DEFAULT_VAE,
                width: int = 768, height: int = 768,
                steps: int = 8, seed: int = 0,
                filename_prefix: str = "film_bridge") -> dict:
    """组装 qwen_image 的工作流（节点图即实测通过的形状）。"""
    use_seed = seed if seed > 0 else int(time.time() * 1000) % (2 ** 31)
    return {
        "1": {"class_type": "UNETLoader",
              "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": text_encoder, "type": "qwen_image",
                         "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode",
              "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "EmptySD3LatentImage",
              "inputs": {"width": width, "height": height, "batch_size": 1}},
        "6": {"class_type": "ModelSamplingAuraFlow",
              "inputs": {"model": ["1", 0], "shift": 3.0}},
        "7": {"class_type": "KSampler",
              "inputs": {"model": ["6", 0], "positive": ["4", 0],
                         "negative": ["4", 0], "latent_image": ["5", 0],
                         "seed": use_seed, "steps": steps, "cfg": 1.0,
                         "sampler_name": "euler", "scheduler": "simple",
                         "denoise": 1.0}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": filename_prefix, "images": ["8", 0]}},
    }


def generate_image(*, prompt: str, output_dir: str, origin: str = DEFAULT_COMFY_ORIGIN,
                   width: int = 768, height: int = 768, steps: int = 8,
                   seed: int = 0, timeout_sec: int = DEFAULT_TIMEOUT_SEC,
                   filename_prefix: str = "film_bridge") -> dict:
    """**真实出图**（本机 ComfyUI）。

    返回：`{"path", "sha256", "width", "height", "provider", "model_id",
    "prompt", "seed", "elapsed_sec"}`。

    **fail-closed**：
    * ComfyUI 不可用 ⇒ 抛 `ImageProviderError`（**不自动切付费**）；
    * 出图超时 / 报错 ⇒ 抛 `ImageProviderError`；
    * **不**返回占位图、**不**返回空结果。
    """
    if not (prompt or "").strip():
        raise ImageProviderError("prompt 不能为空")
    if not comfy_available(origin):
        raise ImageProviderError(
            "本地 ComfyUI 不可用（%s）—— 显式失败，**不自动切付费**"
            "（Q4 决策：切通道须人工批准）" % origin)

    graph = build_graph(prompt, width=width, height=height, steps=steps,
                        seed=seed, filename_prefix=filename_prefix)
    started = time.time()
    try:
        submitted = _post_json(f"{origin}/prompt", {"prompt": graph}, timeout=30)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:800]
        raise ImageProviderError("ComfyUI 拒绝工作流（HTTP %s）：%s" % (exc.code, detail)) from exc
    except Exception as exc:  # noqa: BLE001
        raise ImageProviderError("ComfyUI 提交失败：%s: %s" % (type(exc).__name__, exc)) from exc

    prompt_id = submitted.get("prompt_id")
    if not prompt_id:
        raise ImageProviderError("ComfyUI 未返回 prompt_id：%s" % json.dumps(submitted)[:300])

    entry = _wait_for(origin, prompt_id, timeout_sec)
    status = entry.get("status", {}) if entry else {}
    images = []
    for node_out in (entry or {}).get("outputs", {}).values():
        images.extend(node_out.get("images") or [])
    if not images:
        raise ImageProviderError(
            "ComfyUI 未产出图片（status=%s）：%s"
            % (status.get("status_str"), json.dumps(status, ensure_ascii=False)[:400]))

    info = images[0]
    src = Path(_comfy_output_dir(origin)) / info.get("subfolder", "") / info["filename"]
    if not src.exists():
        raise ImageProviderError("ComfyUI 报告出图但文件不存在：%s" % src)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / info["filename"]
    dest.write_bytes(src.read_bytes())

    from .assets import sha256_of_file
    return {
        "path": str(dest),
        "sha256": sha256_of_file(dest),
        "width": int(info.get("metadata", {}).get("width") or width),
        "height": int(info.get("metadata", {}).get("height") or height),
        "provider": "comfyui.local",
        "model_id": DEFAULT_UNET,
        "prompt": prompt,
        "seed": graph["7"]["inputs"]["seed"],
        "elapsed_sec": round(time.time() - started, 1),
    }


def _wait_for(origin: str, prompt_id: str, timeout_sec: int) -> dict | None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            h = _get_json(f"{origin}/history/{prompt_id}", timeout=30)
        except Exception:
            time.sleep(2)
            continue
        if prompt_id in h:
            entry = h[prompt_id]
            st = entry.get("status", {})
            if st.get("completed") or st.get("status_str") in ("success", "error"):
                return entry
        time.sleep(2)
    return None


def _comfy_output_dir(origin: str) -> str:
    """ComfyUI 的 output 目录（默认走 portable 安装的默认布局）。"""
    import os
    override = os.environ.get("COMFYUI_OUTPUT_DIR")
    if override:
        return override
    return r"D:\MiniMaxH3_ComfyUI\ComfyUI_windows_portable\ComfyUI\output"
