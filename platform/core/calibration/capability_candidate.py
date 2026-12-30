"""能力档案候选变更：从**技术声明**推出「哪个字段、旧值、新值、依据哪条声明」。

**只写候选，不碰生产档案**：本模块产出的每一条 `CandidateChange` 都只是
**提案**——生产档案（`rea-video/rea_video/capabilities/models/*.yaml`）在候选阶段
**一个字节都不会变**。

**闸门（gate）**：
- `repo_confirmed` 且目标是能力档案 → **可应用**（仍需人工批准）；
- `unverified` → 闸门关（`unverified_evidence`）：教程说了，但仓库没依据，
  需人工在官方文档上核过才能放行；
- `contradicted` → 闸门关（`contradicted_evidence`）：仓库事实与声明冲突，
  **不得**据此改档案；
- 目标不是能力档案（如 `config/constraints.yaml`）→ `production_read_only`：
  记录在案、留给人裁定，流水线**不碰**生产约束。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .base import CalibrationError, workspace_root
from .repo_facts import is_missing, resolve_path
from .tech_claims import CONTRADICTED, REPO_CONFIRMED, UNVERIFIED

#: 生产约束文件（**只读**）：流水线只对其提候选，不改。
CONSTRAINTS_FILE = "config/constraints.yaml"

#: 能力档案目录（相对工作区）。
CAPABILITY_PROFILE_DIR = "rea-video/rea_video/capabilities/models"

#: 闸门状态。
GATE_OPEN = "open"                 # 可应用（仍需人工批准）
GATE_UNVERIFIED = "unverified_evidence"
GATE_CONTRADICTED = "contradicted_evidence"
GATE_READ_ONLY = "production_read_only"


@dataclass
class CandidateChange:
    """一条候选变更（字段级）。"""

    change_id: str
    file: str                       # 相对工作区的目标文件
    model_id: str                   # 能力档案里的型号（约束文件为空）
    field_path: str                 # 相对型号条目（或约束文件根）的字段路径
    op: str                         # add | replace | append
    old_value: object = None
    new_value: object = None
    basis_claims: list = field(default_factory=list)
    verification: str = UNVERIFIED
    gate: str = GATE_UNVERIFIED
    blocked_reason: str = ""
    blocked_reasons: list = field(default_factory=list)
    rationale: str = ""
    in_scope: bool = True           # 目标是不是能力档案（能版本化的那种）

    @property
    def display_path(self) -> str:
        if self.model_id:
            return "models[id=%s].%s" % (self.model_id, self.field_path)
        return self.field_path

    def to_dict(self) -> dict:
        return {
            "change_id": self.change_id,
            "file": self.file,
            "model_id": self.model_id,
            "field_path": self.field_path,
            "display_path": self.display_path,
            "op": self.op,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "basis_claims": list(self.basis_claims),
            "verification": self.verification,
            "gate": self.gate,
            "blocked_reason": self.blocked_reason,
            "blocked_reasons": list(self.blocked_reasons),
            "rationale": self.rationale,
            "in_scope": self.in_scope,
        }


# --------------------------------------------------------------------- 候选规格
CANDIDATE_SPECS = [
    {"change_id": "CHG-01", "basis": ["CLAIM-01"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "limits.duration_s.default",
     "op": "add", "new_value": 5,
     "rationale": "教程实测工作流默认 5 秒；仓库工作流构建器兜底同样是 5.0 秒，"
                  "且 5 落在档案声明的 [4,15] 区间内 → 补进能力档案。"},
    {"change_id": "CHG-02", "basis": ["CLAIM-02"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "primitives",
     "op": "append", "new_value": "video.reference_audio",
     "rationale": "教程称本地工作流支持参考音频；但 minimax-h3 档案未声明该原语，"
                  "且与 minimax-h3-max 不对称 → **证据不足**，需官方核验后才能提。"},

    {"change_id": "CHG-03", "basis": ["CLAIM-03"], "file": CONSTRAINTS_FILE,
     "model_id": "", "field_path": "delivery.sample_profile.megapixels",
     "op": "replace", "new_value": 0.2,
     "rationale": "教程实测样片用 0.2 MP，平台样片档声明 0.4 MP → 二者不一致。"
                  "单条教程不足以改生产约束 → 记录在案，等人工裁定。"},
    {"change_id": "CHG-04", "basis": ["CLAIM-04"], "file": CONSTRAINTS_FILE,
     "model_id": "", "field_path": "local.hardware.vram_mb_min",
     "op": "replace", "new_value": 6144,
     "rationale": "教程在约 6GB 显存的 3060 上跑通，与生产约束的 8GB 门槛冲突。"
                  "单次实测不足以放宽门槛 → 记录在案，等人工裁定。"},

    {"change_id": "CHG-05a", "basis": ["CLAIM-05"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.quantization",
     "op": "add", "new_value": "int8_convrot",
     "rationale": "仓库固定的开权重 UNET 文件名是 ..._int8_convrot，"
                  "且仓库注明官方仓库实为 int8_convrot（Note 里的 _fp16 是过时写法）。"},
    {"change_id": "CHG-05b", "basis": ["CLAIM-05"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.turbo_steps",
     "op": "add", "new_value": 4,
     "rationale": "仓库固定的是 4 步 Turbo LoRA（minimax_h3_ref2v_turbo_4step_*）。"},
    {"change_id": "CHG-05c", "basis": ["CLAIM-05"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.turbo_lora",
     "op": "add",
     "new_value": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
     "rationale": "把仓库实际固定的那个 Turbo LoRA 文件名写进档案，避免再被"
                  "过时文件名（_fp16）误导。"},
    {"change_id": "CHG-05d", "basis": ["CLAIM-05"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.lora_dtype",
     "op": "add", "new_value": "bf16",
     "rationale": "同一条仓库事实的另一半：Turbo LoRA 权重精度是 bf16。"},

    {"change_id": "CHG-06", "basis": ["CLAIM-06"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.bf16_fallback",
     "op": "add", "new_value": "fp16",
     "rationale": "教程称不支持 BF16 会自动转 FP16；但仓库固定的 Turbo LoRA 就是 "
                  "bf16 版且没有 fp16 回退 → **与仓库事实矛盾**，不得据此写档案。"},

    {"change_id": "CHG-07", "basis": ["CLAIM-07"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.model_dirs",
     "op": "add",
     "new_value": ["diffusion_models", "text_encoders", "vae", "loras"],
     "rationale": "教程说模型文件放在 ComfyUI/models 下的对应文件夹；"
                  "仓库探测的 MODEL_DIRS 与之一致。"},
    {"change_id": "CHG-08", "basis": ["CLAIM-08"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.output_dir",
     "op": "add", "new_value": "ComfyUI/output",
     "rationale": "教程说成片在 output 目录；仓库两处独立引用 ComfyUI/output/video/…"},

    {"change_id": "CHG-09a", "basis": ["CLAIM-09"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.packaging",
     "op": "add", "new_value": "portable",
     "rationale": "教程称 ComfyUI 官方发的是便携版；仓库默认根目录即 "
                  "ComfyUI_windows_portable。"},
    {"change_id": "CHG-09b", "basis": ["CLAIM-09"], "profile": "video",
     "model_id": "minimax-h3", "field_path": "local.embedded_python",
     "op": "add", "new_value": True,
     "rationale": "便携包内嵌 python_embeded 运行时（仓库实证）→ 环境打包在一起。"},
]


# --------------------------------------------------------------------- 读档案
def _load_yaml(rel: str) -> dict:
    import yaml

    path = workspace_root() / rel
    if not path.is_file():
        raise CalibrationError("profile_missing", str(path))
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        raise CalibrationError("profile_invalid", "%s: %s" % (path, exc))


def _find_model(data: dict, model_id: str) -> dict:
    for m in data.get("models") or []:
        if isinstance(m, dict) and m.get("id") == model_id:
            return m
    raise CalibrationError("model_not_in_profile", model_id)


def read_current_value(change: dict) -> object:
    """读目标文件里该字段的**当前值**（原样，不改）。"""
    rel = change.get("file") or ("%s/%s.yaml" % (CAPABILITY_PROFILE_DIR,
                                                 change.get("profile", "video")))
    data = _load_yaml(rel)
    if change.get("model_id"):
        try:
            model = _find_model(data, change["model_id"])
        except CalibrationError:
            return None
        value = resolve_path(model, change["field_path"])
    else:
        value = resolve_path(data, change["field_path"])
    # 路径不存在 → None（**不是** "<missing>" 这种内部哨兵）
    return None if is_missing(value) else value


def set_value(data: dict, change: "CandidateChange") -> None:
    """把一条变更写进**内存里的**档案数据（不落盘到生产档案）。"""
    tokens = change.field_path.split(".")
    if change.model_id:
        model = _find_model(data, change.model_id)
        cur = model
        for tok in tokens[:-1]:
            nxt = cur.get(tok)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[tok] = nxt
            cur = nxt
        leaf = tokens[-1]
        if change.op == "append":
            lst = cur.get(leaf)
            if not isinstance(lst, list):
                lst = []
                cur[leaf] = lst
            if change.new_value not in lst:
                lst.append(change.new_value)
        else:
            cur[leaf] = change.new_value
        return
    cur = data
    for tok in tokens[:-1]:
        nxt = cur.get(tok)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[tok] = nxt
        cur = nxt
    leaf = tokens[-1]
    if change.op == "append":
        lst = cur.get(leaf)
        if not isinstance(lst, list):
            lst = []
            cur[leaf] = lst
        if change.new_value not in lst:
            lst.append(change.new_value)
    else:
        cur[leaf] = change.new_value


# --------------------------------------------------------------------- 提案
def propose(claims: list, *, profile: str = "video") -> list:
    """从技术声明产出候选变更（**只写候选，不碰生产档案**）。"""
    by_id = {c.claim_id: c for c in claims}
    out = []
    for spec in CANDIDATE_SPECS:
        basis = list(spec.get("basis") or [])
        claim = by_id.get(basis[0]) if basis else None
        verification = claim.verification if claim else UNVERIFIED
        rel = spec.get("file") or ("%s/%s.yaml" % (CAPABILITY_PROFILE_DIR,
                                                   spec.get("profile", profile)))
        in_scope = rel.startswith(CAPABILITY_PROFILE_DIR + "/")
        change = CandidateChange(
            change_id=spec["change_id"],
            file=rel,
            model_id=spec.get("model_id", ""),
            field_path=spec["field_path"],
            op=spec["op"],
            old_value=read_current_value({
                "file": rel, "model_id": spec.get("model_id", ""),
                "field_path": spec["field_path"], "profile": spec.get("profile", profile)}),
            new_value=spec["new_value"],
            basis_claims=basis,
            verification=verification,
            rationale=spec["rationale"],
            in_scope=in_scope,
        )
        # 闸门：**所有**挡住它的理由都记下来（可能不止一条）。
        reasons = []
        if not in_scope:
            reasons.append(GATE_READ_ONLY)
        if verification == CONTRADICTED:
            reasons.append(GATE_CONTRADICTED)
        elif verification != REPO_CONFIRMED:
            reasons.append(GATE_UNVERIFIED)
        change.blocked_reasons = reasons
        if reasons:
            change.gate = reasons[0]
            change.blocked_reason = reasons[0]
        else:
            change.gate = GATE_OPEN
        out.append(change)
    return out


def candidates_view(changes: list) -> dict:
    """对外视图（只读）。"""
    return {
        "candidates": [c.to_dict() for c in changes],
        "counts": {
            "total": len(changes),
            "open": sum(1 for c in changes if c.gate == GATE_OPEN),
            "blocked": sum(1 for c in changes if c.gate != GATE_OPEN),
            "by_blocked_reason": {
                r: sum(1 for c in changes if c.blocked_reason == r)
                for r in (GATE_UNVERIFIED, GATE_CONTRADICTED, GATE_READ_ONLY)},
        },
    }
