"""素材来源适配器（R 链 R0「源选择」的入口）。

**为什么单独一个包**：平台已有 `core/adapters.py`（MediaCrawler 采集适配器），
Python 的包优先于同名模块——若在这里建 `core/adapters/` 目录，
`core.adapters` 会被**整个遮蔽**，采集链（`collector` / `orchestrator` / `views`）
全部 import 失败。故本包取名 `sources`，与既有 `adapters` 模块**零冲突**。

当前实现：
- `bili_source`：B 站公开视频下载（官方接口 + 幂等 + ffprobe 校验 + 版权提示）。
"""
from __future__ import annotations

from . import bili_source  # noqa: F401

__all__ = ["bili_source"]
