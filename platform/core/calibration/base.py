"""P3 · 知识校准流水线的公共底座（路径 / 错误 / 哈希）。

**为什么单独一个模块**：路径与错误码是整条流水线（声明 → 候选 → diff → 批准 →
应用）共用的**契约**，散在各处就会出现两套口径。错误码一律**可枚举**，供调用方
按码处理，而不是靠字符串匹配。

**错误码表**（fail-closed 的抓手）：
- `asr_missing` / `asr_invalid`      —— 转写产物不存在或不是合法 ASR JSON
- `ocr_missing`                       —— 没有 OCR 产物（**如实标注，不伪造**）
- `profile_missing` / `profile_invalid` —— 能力档案不存在或解析失败
- `diff_missing` / `diff_hash_mismatch` —— 没有 diff / diff 已被改动
- `approval_missing` / `approval_not_approve` / `approval_hash_mismatch`
- `change_blocked`                    —— 变更被闸门挡住（证据不足 / 与仓库矛盾）
- `production_profile_read_only`      —— 试图原地改写生产档案
- `decision_gate_unsupported`         —— Decision 表还不能容纳这条批准（等 Lead）
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from django.conf import settings

#: 教程的 B 站 BV 号（P0 阶段转写的那条）。
TUTORIAL_BVID = "BV1gjsA6xECY"

#: 流水线运行目录（候选 / diff / 批准 / 版本 / 产出物引用都在这儿）。
CALIBRATION_DIRNAME = "calibration"


def workspace_root() -> Path:
    return Path(settings.WORKSPACE_ROOT)


def calibration_dir() -> Path:
    """流水线运行目录（候选 / diff / 批准 / 版本 / 产出物引用都在这儿）。

    可被 `settings.CALIBRATION_DIR` 或环境变量 `P3_CALIBRATION_DIR` 覆盖
    （测试用临时目录，避免污染生产目录）。
    """
    override = getattr(settings, "CALIBRATION_DIR", "") or os.environ.get(
        "P3_CALIBRATION_DIR", "")
    if override:
        return Path(override)
    return workspace_root() / "config" / CALIBRATION_DIRNAME


def profile_dir() -> Path:
    """能力档案目录（**只读**）。"""
    return workspace_root() / "rea-video" / "rea_video" / "capabilities" / "models"


def profile_path(profile: str = "video") -> Path:
    """`video` → `rea-video/rea_video/capabilities/models/video.yaml`。"""
    return profile_dir() / ("%s.yaml" % profile)


def asr_path() -> Path:
    return workspace_root() / "_bili_work" / "transcript.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def canonical_json(obj) -> str:
    """**稳定**序列化：排序键、无多余空白（用于算 diff/approval 哈希）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def hash_obj(obj) -> str:
    return sha256_text(canonical_json(obj))


class CalibrationError(Exception):
    """校准流水线失败（fail-closed：不得当成功）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail

    def to_dict(self) -> dict:
        return {"reason_code": self.code, "detail": self.detail, "blocked": True}
