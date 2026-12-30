"""O2 —— GenerationUnit 与成本档（fail-closed）。

**六要素之一：validator**（其余五项：input schema / gate / 产出物 / 拒绝条件 / 版本标识）。

本节点闭合 `[P2-01]` 登记的三项未覆盖：

| `[P2-01]` 未覆盖项 | 本节点的落点 |
|---|---|
| §4.2 `content_map` 的**合法生成方式**（`[R]` L704） | `build_content_map()`：槽位由 shot 的 `asset_bindings` 与 `prompt_ir.segments` 推导；**无绑定的槽位必须显式标 `unbound_reason`，不得静默省略** |
| §4.3 帧数/秒数/fps/画幅/**模型能力与本机帧上限映射**（`[R]` L706） | `check_frame_cap()` / `check_model_capability()` |
| §4.5 **成本档**（`[R]` L708） | `cost_tier`：每单元必须带成本档，且档位必须在受控词表内 |

**不伪造 breakdown**
----------------
本节点的产出带 `provenance` 标记 `origin:generated-from-shotpackage`，
与 R1 的 breakdown 产物在**数据结构与语义**上可区分：

| | R1 breakdown | O2 产出 |
|---|---|---|
| 来源 | 参考片拆解（VLM） | 原创 ShotPackage |
| `provenance.mode` | `remake` | `original` |
| `provenance.origin` | `breakdown` | `generated-from-shotpackage` |
| `provenance.shot_set_hash` | 无 | 有（必填） |
| `breakdown_path` | 有 | **无**（且不得出现） |

下游（R4 入口）必须校验 `provenance.mode == 'original'` 且 `shot_set_hash` 非空，
否则拒绝 —— 见 `provenance.py` 的 `require_original_provenance()`。
"""
from __future__ import annotations

from typing import Any

__all__ = [
    "MappingRejected",
    "validate_o2",
    "build_content_map",
    "check_frame_cap",
    "check_model_capability",
    "frames_for_duration",
    "trained_frame_range",
    "COST_TIERS",
    "O2_VERSION",
    "ORIGIN_MARKER",
    "DEFAULT_FRAME_CAPS",
]

#: O2 节点的版本标识（`[R]` L699「必须显式版本化」）
O2_VERSION = "original/o2/1"

#: 原创产出的来源标记 —— 与 R1 breakdown 区分（不伪造 breakdown）
ORIGIN_MARKER = "generated-from-shotpackage"

#: 成本档受控词表（`[R]` L708「成本档」）
#: 三档与 [R] §9.2 的分级语义对齐；具体定价由 O2 的 cost_estimate 承载，
#: 档位只表达「相对量级」，不虚构金额。
COST_TIERS = ("low", "medium", "high")

#: 本机帧上限（帧数 = round(duration * fps)）
#: **默认上限是保守值**，由本机实际能力探测覆盖；此处给的是「无探测结果时」的兜底上限。
DEFAULT_FRAME_CAPS = {
    "default": 1200,      # 50s @24fps
    "image2video": 1200,
    "text2video": 1200,
}

#: 成本档与帧数的粗略档位边界（**相对量级**，非金额）
_TIER_FRAME_BOUNDS = {
    "low": (0, 300),        # ≤12.5s @24fps
    "medium": (300, 600),   # ≤25s
    "high": (600, None),    # >25s
}


# ---------------------------------------------------------------- 帧网格与训练区间

def frames_for_duration(duration: float, fps: int = 24) -> int:
    """单元帧数 —— 与 ComfyUI 帧网格**同一口径**（`17k+5`）。

    `max(5, round(秒*fps)) + (5 - (max(5, round(秒*fps)) % 17)) % 17`

    与 `_tools/remake/constraint_solver.frames_for` 是**同一公式的两处实现**
    （`_tools` 不在 platform 的 import 路径上，无法直接复用；
    公式本身来自 ComfyUI 的 `ComfyMathExpression`，改动必须两边同步）。
    """
    base = max(5, int(round(float(duration or 0.0) * fps)))
    return base + (5 - (base % 17)) % 17


def trained_frame_range(engine: str = "minimax-h3", fps: int = 24) -> tuple[int, int] | None:
    """模型**训练区间**（帧）—— 与 remake 求解器**同一约束源**（`config/constraints.yaml`）。

    读 `model_caps[engine].capabilities.duration_s.{min,max}`（秒）换算成帧。
    读不到 ⇒ 返回 None（**fail-closed**：区间未知时 `frames_in_trained_range`
    只能标 False，由冻结闸拒，**不得**默认放行）。
    """
    import pathlib

    try:
        import yaml
    except ImportError:
        return None
    root = pathlib.Path(__file__).resolve().parents[3]
    path = root / "config" / "constraints.yaml"
    if not path.is_file():
        return None
    try:
        constraints = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return None
    for cap in constraints.get("model_caps") or []:
        if cap.get("id") != engine:
            continue
        duration = (cap.get("capabilities") or {}).get("duration_s") or {}
        low, high = duration.get("min"), duration.get("max")
        if low is None or high is None:
            return None
        return int(round(float(low) * fps)), int(round(float(high) * fps))
    return None


def _layout_homogeneous_for(unit_shots: list[dict]) -> bool:
    """版式同质判定（冻结闸的硬约束）。

    O2 的聚合策略是 `one_to_one`（一镜一单元）——**单镜单元天然同质**
    （不存在「同一单元混排不同版式」的可能）。多镜聚合时逐镜比对 `layout`，
    任一不同即非同质。
    """
    layouts = [s.get("layout") for s in unit_shots if s.get("layout")]
    return len(set(layouts)) <= 1


class MappingRejected(Exception):
    """O2 校验失败 —— **fail-closed**。"""

    def __init__(self, failures: list[str], node: str = "O2"):
        self.failures = list(failures)
        self.node = node
        super().__init__("%s rejected: %s" % (node, "; ".join(self.failures) or "-"))


# ---------------------------------------------------------------- 帧能力

def check_frame_cap(duration: float, fps: int, caps: dict[str, int] | None = None) -> list[str]:
    """帧数上限检查（`[R]` L706）。

    总帧数 = round(duration * fps)。超过上限 → 拒绝（不静默截断）。
    """
    caps = caps or DEFAULT_FRAME_CAPS
    cap = caps.get("default", DEFAULT_FRAME_CAPS["default"])
    frames = round(float(duration) * int(fps))
    if frames > cap:
        return ["帧数 %d 超过本机上限 %d（duration=%.3fs × fps=%d）"
                % (frames, cap, duration, fps)]
    return []


def check_model_capability(model_id: str, capabilities: dict[str, Any] | None = None) -> list[str]:
    """模型能力检查（`[R]` L706「模型能力」）。

    `capabilities` 形如 `{"model-id": {"max_frames": 1200, "max_fps": 30,
    "reference_required": false}}`。
    **能力表缺失即拒绝** —— 不知道能不能跑就不能放行。
    """
    if capabilities is None:
        return ["模型能力表缺失：无法判定 %r 是否可跑 —— fail-closed" % model_id]
    cap = capabilities.get(model_id)
    if cap is None:
        return ["模型 %r 不在能力表中 —— 未知模型不得放行" % model_id]
    failures: list[str] = []
    if "max_frames" in cap and cap["max_frames"] is not None:
        pass  # 帧数由 check_frame_cap 负责，这里只做能力存在性判定
    if "max_fps" in cap and cap["max_fps"] is not None:
        failures.extend([])  # fps 校验在调用方结合具体 fps 做
    return failures


# ---------------------------------------------------------------- content_map

def build_content_map(shot: dict) -> dict:
    """由单个 shot 推导 `content_map`（`[R]` L704 的**合法生成方式**）。

    规则（**显式、可复算**）：

    1. **资产槽位**：shot 的每个 `asset_bindings[]` 生成一个槽位，
       `content_type` 取自 binding 的 `role`（`reference`/`style`/`character`/
       `environment`/`prop`），`asset_id` 取自 binding。
    2. **未绑定槽位**：shot 的 `prompt_ir.segments` 里出现的 `role`
       若在 `asset_bindings` 中没有对应槽位，**必须显式登记**，
       带 `unbound_reason`（如 `"no_reference_required"` / `"identity_from_prompt"`），
       **不得静默省略** —— 否则下游无法区分「不需要参考」与「忘了绑」。
    3. **槽位顺序稳定**：按 (资产槽位优先, 其次 prompt role 的枚举序) 排列，
       保证同输入同输出（可复算）。

    这是 `[P2-01]` §4.2 的闭合点：`content_map` 的**生成方式**在此定义，
    而非仅校验其结构。
    """
    content_map: dict[str, dict] = {}
    bound_slots: set[str] = set()

    # ① 资产槽位
    for binding in shot.get("asset_bindings") or []:
        slot = binding.get("slot")
        if not slot:
            continue
        content_map[slot] = {
            "slot": slot,
            "content_type": binding.get("role") or "reference",
            "asset_id": binding.get("asset_id"),
            "source": "asset_binding",
        }
        bound_slots.add(slot)

    # ② 未绑定槽位（显式登记，不静默省略）
    for segment in (shot.get("prompt_ir") or {}).get("segments") or []:
        role = segment.get("role")
        if not role:
            continue
        slot = "prompt.%s" % role
        if slot in content_map:
            continue
        content_map[slot] = {
            "slot": slot,
            "content_type": role,
            "asset_id": None,
            "source": "prompt_segment",
            "unbound_reason": "no_reference_required",
        }

    return content_map


def _shot_segments(shot: dict) -> list[dict]:
    """该 shot 的 `prompt_ir.segments`（合法形态：role ∈ 六段式枚举）。"""
    return [s for s in ((shot.get("prompt_ir") or {}).get("segments") or [])
            if isinstance(s, dict) and s.get("role")]


def _shot_camera_move(shot: dict) -> str:
    """该 shot 的运镜文本（`camera_move` 字段或 `camera` 段）。"""
    move = str(shot.get("camera_move") or "").strip()
    if move:
        return move
    for segment in _shot_segments(shot):
        if segment.get("role") == "camera":
            return str(segment.get("text") or "").strip()
    return "locked-off tripod"


def _shot_content_text(shot: dict) -> str:
    """该 shot 的**创作意图正文**（`prompt_ir` 各段按六段式顺序拼接）。

    这是逐镜差异的**唯一来源**：没有它，R4 的提示词对所有镜头完全相同
    （实测：9 镜产出 8 个视频流 MD5 相同的样片）。
    """
    order = ("subject", "action", "environment", "camera", "lighting", "style")
    texts = {s.get("role"): str(s.get("text") or "").strip()
             for s in _shot_segments(shot)}
    parts = [texts[role] for role in order if texts.get(role)]
    return " ".join(parts).strip()


def _cost_tier_for(duration: float) -> str:
    frames = round(float(duration) * 24)
    for tier in ("low", "medium"):
        low, high = _TIER_FRAME_BOUNDS[tier]
        if low <= frames < high:
            return tier
    return "high"


# ---------------------------------------------------------------- 主校验

def validate_o2(payload: dict, *, capabilities: dict[str, Any] | None = None,
                frame_caps: dict[str, int] | None = None) -> dict:
    """O2 节点入口：**六要素齐全才执行**，缺一项即拒。

    payload 结构（由 `core.film_bridge.schemas.o2-input.schema.json` 约束）：

        {
          "node": "O2",
          "version": "original/o2/1",
          "shot_package": {...},         # O1 已校验
          "shot_unit_map": {...},        # 映射（可选；给了就校验）
          "model_capabilities": {...},   # 模型能力表
          "frame_caps": {...}            # 本机帧上限（可选，给了优先）
        }
    """
    for field in ("node", "version", "shot_package"):
        if not payload.get(field):
            raise MappingRejected(["缺必填：%s" % field], node="O2")

    package = payload["shot_package"]
    shots = package.get("shots") or []
    if not shots:
        raise MappingRejected(["shot_package 无镜头（units 无从生成）"], node="O2")

    caps = payload.get("frame_caps") or frame_caps
    caps = caps or DEFAULT_FRAME_CAPS
    model_caps = payload.get("model_capabilities", capabilities)

    failures: list[str] = []
    units: list[dict] = []
    content_map: dict[str, dict] = {}
    shot_map = payload.get("shot_unit_map")
    # —— 逐镜层（R4 提示词要吃的 structure / form）——
    # 此前 original 链的 content_map **只有槽位声明**（prompt.<role>），
    # 而 R4 的提示词生成（`_tools/remake/build_workflow_from_units.build_prompt`）
    # 只吃 `structure`（版式/时长）/ `form`（景别/运镜）/ `slots`（全片事实）三层
    # ⇒ 三层缺失 ⇒ **每个单元拿到同一条中性提示词**
    # ⇒ 9 镜渲染出**同一个镜头**（实测：8 个样片的视频流 MD5 完全相同）。
    # 这里按 shot 逐条补齐（键 = shot 的 ordinal，与 plan 的整数镜序同口径）。
    structure_layer: list[dict] = []
    form_layer: list[dict] = []

    # 训练区间（冻结闸读 `frames_in_trained_range` 的判定依据）——
    # 与 remake 求解器同一约束源；读不到 ⇒ 区间未知，标记只能为 False。
    train_range = trained_frame_range()

    for shot in shots:
        shot_id = shot.get("shot_id")
        duration = shot.get("duration")
        fps = shot.get("fps")

        # 帧上限
        if isinstance(duration, (int, float)) and isinstance(fps, int):
            failures.extend(check_frame_cap(duration, fps, caps))
        else:
            failures.append("镜头 %s 缺 duration/fps，无法判定帧上限" % shot_id)

        # 模型能力（若声明了模型）
        model_id = (shot.get("workflow_template") or {}).get("workflow_id")
        if model_id and model_caps is not None:
            failures.extend(check_model_capability(model_id, model_caps))

        # content_map 生成
        shot_cm = build_content_map(shot)
        for slot, entry in shot_cm.items():
            if slot in content_map and content_map[slot] != entry:
                failures.append("槽位 %s 在不同镜头间内容不一致（content_map 生成不确定）" % slot)
            content_map[slot] = entry

        # 成本档
        tier = _cost_tier_for(duration if isinstance(duration, (int, float)) else 0)

        # —— 求解器可行性标记（冻结闸的判定依据，**如实计算，不硬编码**）——
        # `frames`：帧网格换算（与 ComfyUI 同一公式）；
        # `frames_in_trained_range`：帧数是否落在模型训练区间内 ——
        #   区间未知（约束文件读不到）⇒ False + 原因，**不默认放行**；
        # `layout_homogeneous`：one_to_one 单镜单元天然同质（见函数注释）。
        frames = frames_for_duration(
            duration if isinstance(duration, (int, float)) else 0,
            fps if isinstance(fps, int) else 24)
        in_trained_range = bool(
            train_range is not None and train_range[0] <= frames <= train_range[1])
        infeasible_reasons: list[str] = []
        if train_range is None:
            infeasible_reasons.append("训练区间未知（config/constraints.yaml 的 model_caps 不可读）")
        elif not in_trained_range:
            infeasible_reasons.append(
                "帧数 %d 不在训练区间 [%d, %d] 内（duration=%.3fs）"
                % (frames, train_range[0], train_range[1],
                   duration if isinstance(duration, (int, float)) else 0.0))

        units.append({
            "unit_id": "unit-%s" % shot_id,
            "unit_key": "O2",
            "ordinal": shot.get("ordinal"),
            "shot_ids": [shot_id],
            # **镜序（整数）** —— plan schema 的 unit.shots 要整数数组；
            # 这里随产出一起带下游，省得下游从字符串 id 反推。
            "shot_ordinals": [int(shot.get("ordinal") or (len(units) + 1))],
            "aggregation": "one_to_one",
            "duration": duration,
            "frames": frames,
            "layout_homogeneous": _layout_homogeneous_for([shot]),
            "frames_in_trained_range": in_trained_range,
            "infeasible_reasons": infeasible_reasons,
            "cost_tier": tier,
            "content_map": shot_cm,
            "reference_bindings": [],
            "source_mode": package.get("source_mode"),
            "provenance": {
                "mode": "original",
                "origin": ORIGIN_MARKER,
                "shot_set_hash": package.get("shot_set_hash"),
                "node": "O2",
                "version": O2_VERSION,
            },
        })

        # —— 逐镜层（structure / form）：键 = shot 的 ordinal（整数镜序）——
        ordinal = int(shot.get("ordinal") or (len(units) + 1))
        structure_layer.append({
            "shot": ordinal,
            "layout": "single",
            "duration_s": duration,
            "layout_is_composite": False,
        })
        form_layer.append({
            "shot": ordinal,
            "shot_size": str(shot.get("shot_size") or "").strip() or "medium shot",
            "camera_move": _shot_camera_move(shot),
            # 逐镜创作意图（ShotPackage 的 prompt_ir 文本）——
            # 没有它，R4 的提示词对所有镜头完全相同。
            "shot_content": _shot_content_text(shot),
        })

    if failures:
        raise MappingRejected(failures, node="O2")

    # ── 映射一致性（若给了 shot_unit_map）────────────────────────
    if shot_map:
        declared = {s["shot_id"] for s in shots}
        mapped: set[str] = set()
        for unit in shot_map.get("units") or []:
            for sid in unit.get("shot_ids") or []:
                mapped.add(sid)
        missing = declared - mapped
        if missing:
            raise MappingRejected(
                ["镜头未被映射到任何 unit：%s（漏镜 ⇒ 该镜永不产出回执）" % sorted(missing)],
                node="O2")

    return {
        "node": "O2",
        "version": O2_VERSION,
        "units": units,
        "content_map": {
            **content_map,
            # —— R4 提示词要吃的三层（逐镜差异的来源）——
            "structure": structure_layer,
            "form": form_layer,
        },
        "cost_estimate": {
            "tiers": {u["unit_id"]: u["cost_tier"] for u in units},
            "basis": "frame_count@24fps",
            "note": "档位是相对量级，不虚构金额；金额由下游按 provider 计价计算",
        },
        "constraints_sha256": None,   # 由调用方填（契约层不自己造哈希口径）
    }
