"""总导演「画布导演指令」JSON 契约（P8-01c）。

== 契约来源 ==

1. 洋子 v0.1.56 安装版 `bun/index.js` 实测（2026-12-28 只读取证）：
   - `Byt`（服务端二次过滤）与 `o0e`（待付费项归一化）：
     * 付费判定：type 命中付费集合 **或** `paid===True` / `requiresPaidConfirmation===True`
       ⇒ 移入 `pendingPaidActions`（`selected:False, requiresConfirmation:True`）；
     * 7 类动作各自附加 `canvasOperation`（`addNode` / `nodeTools` / `connectNodes` /
       `arrangeCanvas`）；`open_timeline` 的 `assembleCanvas` 默认 `True`；
   - `EUi`（确定性中文解析器，见 `director_master.py`）。
2. 负责人 2c 裁决（方案 v2 §3.3）：
   - 允许 6 个核心视图 + 扩展未落地视图；未落地视图返回 `deferred_unimplemented`
     **不丢整条指令**；白名单外 `type` 进 `rejectedActions` 说明原因、**部分成功**。

未确认前**零出网**：`pendingPaidActions` 只是识别与展示；
真正的确认卡执行与 `job_key` 幂等属 P8-01d（`paid_gate.py`），本模块不越界做支付。
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from typing import Any

__all__ = [
    "DirectorActionError",
    "VIEW_REGISTRY",
    "viewRegistry",
    "actionTypes",
    "paidActionTypes",
    "assetNodeKinds",
    "promptTargetTypes",
    "canvasSyncScopes",
    "autoLayoutModes",
    "normalize_director_actions",
    "strip_paid_actions",
    "extract_json_block",
]


class DirectorActionError(Exception):
    """契约整体不可解析（fail-closed，带原因码）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


@dataclass(frozen=True)
class ViewSpec:
    id: str
    label: str
    implemented: bool
    route: str
    plannedTask: str = ""


_VIEW_LIST: tuple[ViewSpec, ...] = (
    ViewSpec("storyboard", "故事板", True, "originalWorkbench/storyboard"),
    ViewSpec("canvas", "画布", True, "originalWorkbench/canvas"),
    ViewSpec("timeline", "剪辑台", True, "originalWorkbench/timeline"),
    ViewSpec("assets", "资产库", True, "originalWorkbench/assets"),
    ViewSpec("chat", "对话", True, "originalWorkbench/chat"),
    ViewSpec("stage", "九阶段", True, "originalWorkbench/stage"),
    ViewSpec("director3d", "3D 导演预演台", False, "originalWorkbench/director3d", "P8-04"),
    ViewSpec("shortFilm", "短片直出", False, "originalWorkbench/shortFilm", "P8-03"),
    ViewSpec("batchReview", "总导演审片台", False, "originalWorkbench/batchReview", "P8-07"),
    ViewSpec("localVoice", "本机语音设置", False, "originalWorkbench/localVoice", "P8-06"),
    ViewSpec("settings", "模型与设置", False, "originalWorkbench/settings", "P8-05"),
    ViewSpec("knowledge", "剧本知识库", False, "originalWorkbench/knowledge", "P8-03"),
)

VIEW_REGISTRY: dict[str, ViewSpec] = {view.id: view for view in _VIEW_LIST}
#: 兼容别名。
viewRegistry = VIEW_REGISTRY

_VIEW_ALIASES = {
    "故事板": "storyboard",
    "视觉故事板": "storyboard",
    "节点画布": "canvas",
    "画布": "canvas",
    "剪辑台": "timeline",
    "3d导演台": "director3d",
    "3d 导演台": "director3d",
    "3d导演预演台": "director3d",
    "资产库": "assets",
    "项目资产库": "assets",
    "资产中心": "assets",
    "创作对话": "chat",
    "对话": "chat",
    "九阶段": "stage",
}

assetNodeKinds = ("character", "scene", "prop", "shotFrame", "voice", "previs3d")
promptTargetTypes = ("asset", "shot", "node")
canvasSyncScopes = ("all", "assets", "shots", "selected")
autoLayoutModes = ("flow", "grid", "storyboard")

actionTypes = (
    "switch_view",
    "add_asset_node",
    "update_prompt",
    "connect_nodes",
    "sync_to_canvas",
    "auto_layout",
    "open_timeline",
)

paidActionTypes = ("generate_image", "generate_video", "generate_audio")
_paid_type_pattern = re.compile(r"generate[-_ ]?(image|video|audio)|生成视频|生成图|配音", re.IGNORECASE)
_paid_kinds = ("character", "scene", "prop", "shotFrame", "shot", "voice")


def _unimplemented_message(view: ViewSpec) -> str:
    return "该视图（如「%s」）已列入迭代排期（任务 %s），当前版本暂未上线" % (
        view.label,
        view.plannedTask or "待定",
    )


def _resolve_view(raw_target: Any) -> str | None:
    if not isinstance(raw_target, str) or not raw_target.strip():
        return None
    value = raw_target.strip()
    if value in VIEW_REGISTRY:
        return value
    lowered = value.lower().replace(" ", "")
    if lowered in _VIEW_ALIASES:
        return _VIEW_ALIASES[lowered]
    for key, view_id in _VIEW_ALIASES.items():
        if key.replace(" ", "") == lowered:
            return view_id
    return None


def _str_or_none(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _pos_int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _normalize_paid_item(raw: dict, default_ratio: str | None = None) -> dict:
    """对齐洋子 `o0e`：补 `id` / `kind` / `targetLabel` / `ratio` / `estimatedCostNote` 与确认标记。"""
    action_raw = str(raw.get("action") or raw.get("type") or "generate_image").lower()
    if re.search(r"video|视频|分镜生成", action_raw):
        action = "generate_video"
    elif re.search(r"audio|voice|语音|配音|音效", action_raw):
        action = "generate_audio"
    else:
        action = "generate_image"
    target_label = _str_or_none(raw.get("targetLabel")) or _str_or_none(raw.get("label")) or _str_or_none(raw.get("name")) or _str_or_none(raw.get("targetId"))
    if not target_label:
        target_label = {"generate_video": "待生成视频镜头", "generate_audio": "待生成语音素材", "generate_image": "待生成图像资产"}[action]
    kind = raw.get("kind") if isinstance(raw.get("kind"), str) and raw["kind"] in _paid_kinds else None
    if not kind:
        kind = "shot" if action == "generate_video" else "voice" if action == "generate_audio" else "character"
    ratio = _str_or_none(raw.get("ratio")) or default_ratio
    item: dict[str, Any] = {
        "id": _str_or_none(raw.get("id")) or uuid.uuid4().hex[:16],
        "action": action,
        "targetLabel": target_label,
        "kind": kind,
        "estimatedCostNote": _str_or_none(raw.get("estimatedCostNote")) or {
            "generate_video": "涉及付费视频生成，勾选确认后才会调用视频模型",
            "generate_audio": "涉及语音/音频生成，勾选确认后才会执行",
            "generate_image": "涉及付费图像生成，勾选确认后才会调用生图模型",
        }[action],
        "selected": False,
        "requiresConfirmation": True,
    }
    target_id = _str_or_none(raw.get("targetId"))
    if target_id:
        item["targetId"] = target_id
    shot_index = _pos_int_or_none(raw.get("shotIndex"))
    if shot_index:
        item["shotIndex"] = shot_index
    prompt = _str_or_none(raw.get("prompt"))
    if prompt:
        item["prompt"] = prompt
    if ratio:
        item["ratio"] = ratio
    return item


def strip_paid_actions(raw_pending: Any) -> list[dict]:
    """归一化 `pendingPaidActions`（每条强制 `selected=False` / `requiresConfirmation=True`）。"""
    if raw_pending is None:
        return []
    if not isinstance(raw_pending, list):
        raise DirectorActionError("invalid_pending_actions", "pendingPaidActions 必须是数组")
    if len(raw_pending) > 50:
        raise DirectorActionError("too_many_pending_actions", "pendingPaidActions 最多 50 条")
    result = []
    for index, raw in enumerate(raw_pending):
        if not isinstance(raw, dict):
            raise DirectorActionError("invalid_pending_action", "第 %d 条待付费动作必须是对象" % (index + 1))
        result.append(_normalize_paid_item(raw))
    return result


def _normalize_free_action(action_type: str, raw: dict, default_ratio: str | None) -> dict:
    """归一化 7 类免费白名单动作（对齐 `Byt` 字段与 `canvasOperation`）。"""
    if action_type == "switch_view":
        target = _resolve_view(raw.get("target") if raw.get("target") is not None else raw.get("view"))
        if not target:
            raise DirectorActionError("unknown_view", "目标视图 %s 不在白名单内" % raw.get("target"))
        view = VIEW_REGISTRY[target]
        result: dict[str, Any] = {"type": "switch_view", "target": target}
        label = _str_or_none(raw.get("label")) or view.label
        result["label"] = label
        if not view.implemented:
            result["status"] = "deferred_unimplemented"
            result["message"] = _unimplemented_message(view)
            result["route"] = view.route
        return result

    if action_type == "add_asset_node":
        label = _str_or_none(raw.get("label")) or _str_or_none(raw.get("name")) or _str_or_none(raw.get("title"))
        if not label:
            raise DirectorActionError("missing_action_param", "add_asset_node 缺少 label")
        kind = raw.get("kind") if raw.get("kind") in assetNodeKinds else "character"
        result = {"type": "add_asset_node", "kind": kind, "label": label[:120], "canvasOperation": "addNode"}
        prompt = _str_or_none(raw.get("prompt"))
        if prompt:
            result["prompt"] = prompt
        ratio = _str_or_none(raw.get("ratio")) or default_ratio
        if ratio:
            # 继承项目画幅；不强行改成 9:16 / 3:2。
            result["ratio"] = ratio
        return result

    if action_type == "update_prompt":
        prompt = _str_or_none(raw.get("prompt"))
        if not prompt:
            raise DirectorActionError("missing_action_param", "update_prompt 缺少 prompt")
        target_type_raw = str(raw.get("targetType") or "asset").strip().lower()
        target_type = target_type_raw if target_type_raw in promptTargetTypes else "asset"
        result = {"type": "update_prompt", "targetType": target_type, "prompt": prompt, "canvasOperation": "nodeTools"}
        target_id = _str_or_none(raw.get("targetId"))
        target_label = _str_or_none(raw.get("targetLabel"))
        shot_index = _pos_int_or_none(raw.get("shotIndex"))
        if target_id:
            result["targetId"] = target_id
        if target_label:
            result["targetLabel"] = target_label
        if shot_index:
            result["shotIndex"] = shot_index
        return result

    if action_type == "connect_nodes":
        source_labels = [item.strip() for item in (raw.get("sourceLabels") or []) if isinstance(item, str) and item.strip()]
        source_ids = [item.strip() for item in (raw.get("sourceNodeIds") or []) if isinstance(item, str) and item.strip()]
        if not source_labels and not source_ids:
            raise DirectorActionError("missing_action_param", "connect_nodes 缺少源节点")
        result = {"type": "connect_nodes", "sourceNodeIds": source_ids, "sourceLabels": source_labels, "canvasOperation": "connectNodes"}
        target_id = _str_or_none(raw.get("targetNodeId"))
        target_label = _str_or_none(raw.get("targetLabel"))
        shot_index = _pos_int_or_none(raw.get("shotIndex"))
        if target_id:
            result["targetNodeId"] = target_id
        if target_label:
            result["targetLabel"] = target_label
        if shot_index:
            result["shotIndex"] = shot_index
        return result

    if action_type == "sync_to_canvas":
        scope = str(raw.get("scope") or "all").strip().lower()
        result = {"type": "sync_to_canvas", "scope": scope if scope in canvasSyncScopes else "all"}
        ids = [item for item in (raw.get("ids") or []) if isinstance(item, str) and item.strip()]
        if ids:
            result["ids"] = ids
        return result

    if action_type == "auto_layout":
        mode = str(raw.get("mode") or "flow").strip().lower()
        return {"type": "auto_layout", "mode": mode if mode in autoLayoutModes else "flow", "canvasOperation": "arrangeCanvas"}

    # open_timeline：`assembleCanvas` 默认 True（洋子 `!== false`）。
    scope = str(raw.get("scope") or "all").strip().lower()
    return {
        "type": "open_timeline",
        "assembleCanvas": raw.get("assembleCanvas") is not False,
        "scope": "selected" if scope == "selected" else "all",
    }


def normalize_director_actions(raw_actions: Any, project_ratio: str | None = None) -> dict:
    """校验并归一化 `directorActions`（含付费动作强制剥离）。

    返回::

        {
          "directorActions": [...],     # 归一化后的免费白名单动作（含未落地视图降级项）
          "movedPaidActions": [...],    # 从 directorActions 里剥离出来的付费动作（待并入 pendingPaidActions）
          "rejectedActions": [...],     # 白名单外 type / 非法参数 / 未知视图（不阻断合法项）
        }
    """
    if raw_actions is None:
        return {"directorActions": [], "movedPaidActions": [], "rejectedActions": []}
    if not isinstance(raw_actions, list):
        raise DirectorActionError("invalid_actions", "directorActions 必须是数组")
    if len(raw_actions) > 50:
        raise DirectorActionError("too_many_actions", "directorActions 最多 50 条")
    accepted: list[dict] = []
    moved_paid: list[dict] = []
    rejected: list[dict] = []
    for index, raw in enumerate(raw_actions):
        if not isinstance(raw, dict):
            rejected.append({"index": index, "reason_code": "invalid_action", "reason_text": "动作必须是对象"})
            continue
        action_type = str(raw.get("type") or raw.get("action") or "").strip()
        # 洋子 Byt：付费 type 或显式 paid / requiresPaidConfirmation 标记 ⇒ 结构级剥离进待确认序列。
        if action_type in paidActionTypes or _paid_type_pattern.search(action_type) or raw.get("paid") is True or raw.get("requiresPaidConfirmation") is True:
            moved_paid.append(_normalize_paid_item(raw, project_ratio))
            continue
        if action_type not in actionTypes:
            rejected.append({
                "index": index,
                "type": action_type,
                "reason_code": "action_not_allowed",
                "reason_text": "动作 %s 不在白名单内，已拒绝" % (action_type or "(空)"),
            })
            continue
        try:
            accepted.append(_normalize_free_action(action_type, raw, project_ratio))
        except DirectorActionError as exc:
            rejected.append({"index": index, "type": action_type, "reason_code": exc.reason_code, "reason_text": exc.reason_text})
    return {"directorActions": accepted, "movedPaidActions": moved_paid, "rejectedActions": rejected}


def extract_json_block(text: str) -> dict | None:
    """洋子 `ajs` 的等价兜底：```` ```json ```` 围栏块 → 首尾 ``{}`` 片段 → 整体 JSON。"""
    if not isinstance(text, str) or not text.strip():
        return None
    stripped = text.strip()
    candidates: list[str] = []
    fence = re.search(r"```(?:json)?[ \t]*\r?\n([\s\S]*?)```", stripped, re.IGNORECASE)
    candidates.append(fence.group(1).strip() if fence else stripped)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        candidates.append(stripped[start : end + 1])
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (ValueError, TypeError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None
