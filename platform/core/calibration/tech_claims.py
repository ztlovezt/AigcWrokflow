"""技术声明抽取：从 ASR/OCR 里挑出**可核查的技术声明**，并给出核验状态。

**什么算「技术声明」**：能被**别人重跑一遍**验证的、带具体技术对象（模型、参数、
路径、硬件、目录、协议）的陈述。纯寒暄、纯操作步骤（「然后右键复制链接」）不算。

**四条纪律**：
1. **原话摘录不改写**：`claim_text` 保留原话（带 ASR 错词也算），规范化陈述另存
   `statement`，两者分开，避免「摘录被悄悄改过」；
2. **核验状态只有四档**：`unverified` / `repo_confirmed` / `official_confirmed` /
   `contradicted`。`official_confirmed` **只能由人工**在官方文档上核过之后打上，
   本模块**只登记官方 URL，不自动声称已核**；
3. **矛盾优先**：只要有一条仓库事实与声明冲突，整条声明记 `contradicted`
   （哪怕同时有别的仓库事实支持它）；
4. **错词纠正留痕**：ASR 里的技术词识别错时用**仓库事实**纠正，纠正记录写在
   `corrections`（原词 → 纠正词 → 依据），原文不动。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .base import CalibrationError, profile_path
from .repo_facts import RepoCheck, RepoProbe

# --------------------------------------------------------------------- 状态
UNVERIFIED = "unverified"
REPO_CONFIRMED = "repo_confirmed"
OFFICIAL_CONFIRMED = "official_confirmed"
CONTRADICTED = "contradicted"

#: 四档状态（顺序即优先级：矛盾 > 仓库确认 > 未核实）。
VERIFICATION_STATES = (CONTRADICTED, REPO_CONFIRMED, OFFICIAL_CONFIRMED, UNVERIFIED)


# --------------------------------------------------------------------- 纠正表
#: ASR 错词 → 纠正词 → 依据。
#: `basis_kind`：`repo_fact`（仓库内可复算位置）或 `ocr_evidence`（画面文字证据）。
CORRECTIONS = [
    {"raw": "康福UI", "corrected": "ComfyUI", "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/capability_probe.py:34",
     "note": "ASR 把 ComfyUI 听成「康福UI」；仓库里的 ComfyUI 便携包根目录以此命名。"},
    {"raw": "configui", "corrected": "ComfyUI", "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/capability_probe.py:34",
     "note": "同上（大小写与音近）。"},
    {"raw": "configurate", "corrected": "ComfyUI", "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/capability_probe.py:143",
     "note": "教程说的「解压到 configure → models」即 ComfyUI/models。"},
    {"raw": "工作榴", "corrected": "工作流", "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/build_workflow_from_units.py:2",
     "note": "「工作流」被听成「工作榴」；仓库里同名工具即工作流构建器。"},
    {"raw": "TEE", "corrected": "text_encoders（文本编码器目录）",
     "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/capability_probe.py:36",
     "note": "教程的「TEE / XT」两个文件对应 ComfyUI 的 text_encoders 目录。"},
    {"raw": "XT", "corrected": "text_encoders（文本编码器目录）",
     "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/capability_probe.py:42",
     "note": "CLIPLoader 节点对应目录 text_encoders/clip。"},
    {"raw": "root.intel.gpu.bot", "corrected": "run_nvidia_gpu.bat",
     "basis_kind": "ocr_evidence",
     "basis_ref": "_bili_work/ocr_subs.txt:41",
     "note": "画面里 OCR 到的启动脚本名「runinvidiailgpulbat」。"},
    {"raw": "cpu.gpu", "corrected": "run_cpu_gpu.bat", "basis_kind": "ocr_evidence",
     "basis_ref": "_bili_work/ocr_subs.txt:41",
     "note": "三个启动档（cpu / gpu / fp16）里的第一个；OCR 只见 nvidia 那个。"},
    {"raw": "outpartman", "corrected": "output", "basis_kind": "repo_fact",
     "basis_ref": "_tools/vlm_contract_test.py:23",
     "note": "仓库里读成片用的路径就是 ComfyUI/output/video/…。"},
    {"raw": "解R", "corrected": "解压", "basis_kind": "ocr_evidence",
     "basis_ref": "_bili_work/ocr_subs.txt:12",
     "note": "画面下载的是 .7z 压缩包（ComfyUI_windows_portable_amd.7z）。"},
    {"raw": "便写版本", "corrected": "便携版", "basis_kind": "ocr_evidence",
     "basis_ref": "_bili_work/ocr_subs.txt:12",
     "note": "OCR 到的包名是 ComfyUI_windows_portable（便携包）。"},
    {"raw": "fp16（作为权重精度）", "corrected": "int8_convrot",
     "basis_kind": "repo_fact",
     "basis_ref": "_tools/remake/capability_probe.py:163",
     "note": "仓库注明官方仓库实为 ..._int8_convrot，Note 里的 _fp16 文件名是过时写法。"},
]

#: **无法用仓库事实纠正**的疑似错词：只标注，不改。
UNRESOLVED_TERMS = [
    {"raw": "训雷 / 训练（指下载器）", "suspected": "迅雷",
     "note": "仓库内检索不到「迅雷」的任何依据 → **不做纠正**，仅标为待人工确认。"},
    {"raw": "歧视的东西（seg 149）", "suspected": "提示词",
     "note": "上下文指向提示词，但仓库内无字面依据 → 只标注。"},
]


def apply_corrections(text: str) -> tuple:
    """把一段原话里的错词纠正掉。返回 `(纠正后文本, 用到的纠正记录)`。

    **原文永远保留在 `claim_text`**；纠正只影响规范化后的 `statement`。
    """
    out = text
    used = []
    for c in CORRECTIONS:
        if c["raw"] in out:
            out = out.replace(c["raw"], c["corrected"])
            used.append(dict(c))
    return out, used


# --------------------------------------------------------------------- 声明
@dataclass
class TechnicalClaim:
    """一条技术声明。"""

    claim_id: str
    claim_text: str                 # 原话摘录（ASR 错词也保留）
    statement: str                  # 规范化后的可核查陈述
    source_type: str                # asr | ocr | repo_fact
    subject: str                    # 声明的主体（模型 id / 部署维度）
    segment_indexes: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    repo_checks: list = field(default_factory=list)
    verification: str = UNVERIFIED
    official_ref: list = field(default_factory=list)
    corrections: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    corrected_quote: str = ""       # 纠正错词后的原话（原话本身仍在 claim_text）

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "claim_text": self.claim_text,
            "corrected_quote": self.corrected_quote,
            "statement": self.statement,
            "source_type": self.source_type,
            "subject": self.subject,
            "segment_indexes": list(self.segment_indexes),
            "evidence": self.evidence,
            "repo_checks": [c.to_dict() if isinstance(c, RepoCheck) else c
                            for c in self.repo_checks],
            "verification": self.verification,
            "official_ref": list(self.official_ref),
            "corrections": list(self.corrections),
            "notes": list(self.notes),
        }


def derive_verification(checks, subject: str = "") -> str:
    """由仓库核查结果推导核验状态。

    - 有 `conflicts` → **contradicted**（矛盾优先）；
    - 否则有 `corroborates` → `repo_confirmed`；
    - 否则 → `unverified`（仓库里找不到依据 ≠ 仓库说不是）。

    **主体过滤**：带 `applies_to` 的核查只在其主体与声明主体一致时参与判定
    （拿 minimax-h3-max 的档案去佐证 minimax-h3 的声明 = 不成立）。
    """
    results = set()
    for c in checks:
        if isinstance(c, RepoCheck):
            if c.applies_to and subject and c.applies_to != subject:
                continue
            results.add(c.result)
        else:
            results.add(c.get("result"))
    if "conflicts" in results:
        return CONTRADICTED
    if "corroborates" in results:
        return REPO_CONFIRMED
    return UNVERIFIED


def mark_official_confirmed(claim: TechnicalClaim, *, url: str,
                            by: str, at: str) -> TechnicalClaim:
    """**人工**在官方文档上核过之后，把状态抬到 `official_confirmed`。

    本模块**不提供**自动调用——调用方必须显式给出 `by`（核的人）与 `at`（时间）。
    """
    if not by or not at:
        raise CalibrationError("official_confirm_incomplete", "人工核查必须给出 by / at")
    claim.verification = OFFICIAL_CONFIRMED
    claim.official_ref = list(claim.official_ref) + [
        {"url": url, "status": "human_confirmed", "by": by, "at": at}]
    return claim


# --------------------------------------------------------------------- 官方 URL 登记
def official_doc_urls(model_id: str = "minimax-h3", profile: str = "video") -> list:
    """从能力档案里读出该模型**已登记**的官方来源 URL（**只登记，不自动核**）。"""
    import yaml

    p = profile_path(profile)
    if not p.is_file():
        return []
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    for m in data.get("models") or []:
        if m.get("id") == model_id:
            return [{"url": u, "status": "pending_human_check"}
                    for u in (m.get("sources") or [])]
    return []


def scan_transcript_corrections(source) -> list:
    """扫描**整份** ASR，把每一个错词纠正点都标出来。

    声明只覆盖被选中的段落；这一遍是全量扫描——错词出现在哪一段、怎么纠正、
    依据是什么，一处不漏。
    """
    out = []
    for seg in source.segments:
        for c in CORRECTIONS:
            if c["raw"] in seg.text:
                out.append({
                    "segment_index": seg.index,
                    "timecode": seg.timecode,
                    "raw": c["raw"],
                    "corrected": c["corrected"],
                    "basis_kind": c["basis_kind"],
                    "basis_ref": c["basis_ref"],
                    "note": c["note"],
                    "quote": seg.text[:120],
                })
    return out


# --------------------------------------------------------------------- 声明规格
#: 每条声明的抽取规格：`checks(probe)` 返回仓库核查结果。
CLAIM_SPECS = [
    {
        "claim_id": "CLAIM-01",
        "source_type": "asr",
        "subject": "minimax-h3",
        "segments": [140],
        "statement": "本地 ComfyUI 的 H3 参考图生视频工作流默认时长是 5 秒。",
        "checks": lambda p: [
            p.text_occurrence(
                "C1-1", "_tools/remake/build_workflow_from_units.py",
                'duration = unit.get("source_duration_s") or 5.0',
                detail="仓库工作流构建器在无 source_duration_s 时兜底 5.0 秒"),
            p.yaml_range_contains(
                "C1-2", "rea-video/rea_video/capabilities/models/video.yaml",
                "models[id=minimax-h3].limits.duration_s.min",
                "models[id=minimax-h3].limits.duration_s.max", 5,
                detail="5 秒是否落在能力档案声明的时长区间内"),
        ],
        "official_ref": ["_tools/remake/build_workflow_from_units.py:210",
                         "rea-video/rea_video/capabilities/models/video.yaml:77"],
    },
    {
        "claim_id": "CLAIM-02",
        "source_type": "asr",
        "subject": "minimax-h3",
        "segments": [149],
        "statement": "本地 H3 工作流同时支持参考视频与参考音频（参考音色）。",
        "checks": lambda p: [
            p.yaml_contains(
                "C2-1", "rea-video/rea_video/capabilities/models/video.yaml",
                "models[id=minimax-h3].primitives", "video.reference_audio",
                detail="能力档案里 minimax-h3 是否声明支持参考音频"),
            p.yaml_contains(
                "C2-2", "rea-video/rea_video/capabilities/models/video.yaml",
                "models[id=minimax-h3-max].primitives", "video.reference_audio",
                detail="对照：max 档已声明（说明这是**分档**差异，不是全局缺项）"),
        ],
        # C2-2 是**对照**（另一个型号），不参与本声明的核验判定
        "scope": {"C2-2": "minimax-h3-max"},
        "official_ref": ["rea-video/rea_video/capabilities/models/video.yaml（待人工核）"],
        "notes": ["minimax-h3 与 minimax-h3-max 的 primitives 不对称 → 需人工判定"
                  "本地开权重工作流到底对应哪一档。"],
    },
    {
        "claim_id": "CLAIM-03",
        "source_type": "asr",
        "subject": "local-h3-deployment",
        "segments": [140, 160],
        "statement": "本地样片的分辨率设置为 0.2 MP。",
        "checks": lambda p: [
            p.yaml_path(
                "C3-1", "config/constraints.yaml",
                "delivery.sample_profile.megapixels", expected=0.2,
                detail="声明说 0.2 MP，平台样片档声明的是别的值 → 不一致即矛盾"),
        ],
        "official_ref": ["config/constraints.yaml:173"],
    },
    {
        "claim_id": "CLAIM-04",
        "source_type": "asr",
        "subject": "local-h3-deployment",
        "segments": [8, 10, 11],
        "statement": "笔记本 RTX 3060，口述内存「32 几」GB、显存「6 几」GB"
                     "（约 32GB / 6GB）即可跑通本地 H3。",
        "checks": lambda p: [
            p.yaml_path(
                "C4-1", "config/constraints.yaml",
                "local.hardware.vram_mb_min", expected=6144,
                detail="口述显存约 6GB（=6144MB），生产约束门槛是 8000MB → 不一致"),
            p.yaml_path(
                "C4-2", "config/constraints.yaml",
                "local.hardware.ram_gb_min", expected=32,
                detail="口述内存「32 几」GB，与生产约束的 32GB 门槛一致"),
        ],
        "official_ref": ["config/constraints.yaml:147"],
        "notes": ["口述为「6 几 / 32 几」，属模糊量；显存一栏无论按 6.0 还是 6.9 GB "
                  "都低于生产约束的 8GB 门槛 → 矛盾成立。"],
    },
    {
        "claim_id": "CLAIM-05",
        "source_type": "repo_fact",
        "subject": "minimax-h3",
        "segments": [],
        "statement": "本地 H3 的量化权重是 int8_convrot，Turbo LoRA 是 4 步 bf16 版。",
        "checks": lambda p: [
            p.text_occurrence(
                "C5-1", "_tools/remake/build_workflow_from_units.py",
                "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
                detail="仓库固定的 int8 convrot 量化 UNET"),
            p.text_occurrence(
                "C5-2", "_tools/remake/build_workflow_from_units.py",
                "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
                detail="仓库固定的 4 步 Turbo LoRA（bf16 版）"),
            p.text_occurrence(
                "C5-3", "_tools/remake/capability_probe.py",
                "官方仓库实为 ..._int8_convrot",
                detail="仓库注明官方仓库的实际权重命名是 int8_convrot"),
        ],
        "official_ref": ["_tools/remake/build_workflow_from_units.py:202",
                         "_tools/remake/build_workflow_from_units.py:203",
                         "_tools/remake/capability_probe.py:163"],
    },
    {
        "claim_id": "CLAIM-06",
        "source_type": "asr",
        "subject": "local-h3-deployment",
        "segments": [47, 48, 49],
        "statement": "本地运行有 fp16 启动档；设备不支持 BF16 时会自动转成 FP16 计算。",
        "checks": lambda p: [
            p.text_occurrence(
                "C6-1", "_tools/remake/build_workflow_from_units.py",
                "turbo_4step_v0.1_comfyui_bf16",
                result="conflicts",
                detail="仓库固定的 Turbo LoRA 是 bf16 版，且**没有** fp16 版回退条目"),
        ],
        "official_ref": ["_tools/remake/build_workflow_from_units.py:203"],
        "notes": ["「自动转 FP16」是 ComfyUI 运行时行为，仓库里没有对应保证；"
                  "仓库现状反而固定了 bf16 权重 → 记为矛盾。"],
    },
    {
        "claim_id": "CLAIM-07",
        "source_type": "asr",
        "subject": "local-h3-deployment",
        "segments": [108, 109, 113, 115],
        "statement": "本地 H3 需要下载 5 个模型文件，放在 ComfyUI/models 下的"
                     "主模型 / VAE / 文本编码器目录。",
        "checks": lambda p: [
            p.text_occurrence(
                "C7-1", "_tools/remake/capability_probe.py",
                'models_dir = comfy_root / "ComfyUI" / "models"',
                detail="仓库探测的模型根目录"),
            p.text_occurrence(
                "C7-2", "_tools/remake/capability_probe.py",
                '"diffusion_models", "text_encoders", "vae", "loras"',
                detail="仓库枚举的 ComfyUI 模型子目录"),
        ],
        "official_ref": ["_tools/remake/capability_probe.py:143",
                         "_tools/remake/capability_probe.py:36"],
    },
    {
        "claim_id": "CLAIM-08",
        "source_type": "asr",
        "subject": "local-h3-deployment",
        "segments": [165],
        "statement": "本地 H3 的成片输出目录是 ComfyUI/output/。",
        "checks": lambda p: [
            p.text_occurrence(
                "C8-1", "_tools/vlm_contract_test.py", "ComfyUI/output/video/",
                detail="仓库读成片用的路径"),
            p.text_occurrence(
                "C8-2", "_tools/vlm_video_effort_test.py", "ComfyUI/output/video/",
                detail="第二处独立引用"),
        ],
        "official_ref": ["_tools/vlm_contract_test.py:23",
                         "_tools/vlm_video_effort_test.py:6"],
    },
    {
        "claim_id": "CLAIM-09",
        "source_type": "asr",
        "subject": "local-h3-deployment",
        "segments": [19, 20],
        "statement": "ComfyUI 官方发的是「便携版」，整个环境都打包在压缩包里，无需安装。",
        "checks": lambda p: [
            p.text_occurrence(
                "C9-1", "_tools/remake/capability_probe.py",
                'DEFAULT_ROOT = r"D:\\MiniMaxH3_ComfyUI\\ComfyUI_windows_portable"',
                detail="仓库默认的 ComfyUI 便携包根目录"),
            p.text_occurrence(
                "C9-2", "_tools/rea_env_recover.py", "python_embeded",
                detail="便携包内嵌 Python 运行时（环境打包的实证）"),
        ],
        "official_ref": ["_tools/remake/capability_probe.py:34",
                         "_tools/rea_env_recover.py:25"],
    },
]


# --------------------------------------------------------------------- 抽取
def extract_claims(source, probe: RepoProbe | None = None) -> list:
    """从知识源里抽出技术声明。

    `source` 是 `knowledge_source.KnowledgeSource`。返回的每条声明都带：
    原话摘录、ASR 段索引 + 时间码、OCR 证据（没有就标 `ocr_missing`）、
    来源 BV 号、仓库核查结果、核验状态、官方文档 URL（仅登记）。
    """
    probe = probe or RepoProbe()
    claims = []
    for spec in CLAIM_SPECS:
        segs = [source.segment(i) for i in spec.get("segments") or []]
        segs = [s for s in segs if s is not None]
        quote = " ".join(s.text for s in segs)
        if segs:
            start = min(s.start for s in segs)
            end = max(s.end for s in segs)
            evidence = source.evidence_for(start, end)
        else:
            evidence = {
                "source_bvid": source.bvid,
                "source_type": spec["source_type"],
                "asr_file": source.asr_file,
                "source_sha256": source.asr_sha256,
                "asr": [], "ocr": [], "ocr_status": source.ocr_status,
            }
        statement, used = apply_corrections(spec["statement"])
        # 纠正也作用在**原话摘录**上：错词在哪句里被纠正，就记在哪条声明上
        corrected_quote, quote_used = apply_corrections(quote) if quote else (quote, [])
        merged, seen = [], set()
        for c in quote_used + used:
            key = (c["raw"], c["corrected"])
            if key in seen:
                continue
            seen.add(key)
            merged.append(c)
        checks = spec["checks"](probe)
        scope = spec.get("scope") or {}
        for ck in checks:
            if isinstance(ck, RepoCheck):
                ck.applies_to = scope.get(ck.check_id, "")
        claim = TechnicalClaim(
            claim_id=spec["claim_id"],
            claim_text=quote or spec["statement"],
            statement=statement,
            source_type=spec["source_type"],
            subject=spec["subject"],
            segment_indexes=[s.index for s in segs],
            evidence=evidence,
            repo_checks=checks,
            verification=derive_verification(checks, spec["subject"]),
            official_ref=list(spec.get("official_ref") or []),
            corrections=merged,
            notes=list(spec.get("notes") or []),
        )
        claim.corrected_quote = corrected_quote
        # 官方文档 URL：只**登记**为待人工核查
        if claim.subject == "minimax-h3":
            claim.official_ref = claim.official_ref + official_doc_urls()
        claims.append(claim)
    return claims


def claims_view(claims: list, source=None) -> dict:
    """对外视图（只读）。"""
    view = {
        "claims": [c.to_dict() for c in claims],
        "counts": {
            "total": len(claims),
            "by_verification": {
                s: sum(1 for c in claims if c.verification == s)
                for s in VERIFICATION_STATES},
            "by_source_type": {
                s: sum(1 for c in claims if c.source_type == s)
                for s in ("asr", "ocr", "repo_fact")},
        },
        "corrections": CORRECTIONS,
        "unresolved_terms": UNRESOLVED_TERMS,
    }
    if source is not None:
        view["transcript_corrections"] = scan_transcript_corrections(source)
    return view
