"""配方版本沉淀（P3 · agent B）。

**做什么**：把**真实运行验证过**的参数、提示词骨架、失败模式沉淀成**新的配方版本**
（`config/recipes/versions/<key>.v<N>.json`），并让新 Run 能引用它。

**四条纪律**：
1. **没有证据的不许沉淀** —— 每一条参数 / 失败模式都必须带 `evidence`
   （哪次真实运行 / 哪个文件行号 / 哪个产物哈希）；
2. **不原地改旧版本** —— 新版本另存；旧 Run 仍引用旧版本（旧 plan 的
   `recipe_version` 不动）；
3. **不破坏生产配方** —— `config/recipes/remake.h3.local_to_api.v1.json` 只读；
4. **依赖缺失 → 结论不成立** —— 证据文件读不到时如实记 `sha256: null` +
   `available: false`，不得据此声称「已验证」。

**纯 Python + 可选 Django**：不配 Django 时也能用（工作区根按 `__file__` 推导）。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

#: 配方版本目录（相对工作区根）。
VERSIONS_REL = Path("config") / "recipes" / "versions"

#: 生产配方（**只读**）。
PRODUCTION_RECIPE_REL = Path("config") / "recipes" / "remake.h3.local_to_api.v1.json"

#: 新版本文件的基名（不含扩展名）。
VERSION_ID = "remake.h3.local_to_api.v2"

#: 版本内的版本号（写进 ExecutionPlan 的 `recipe_version`）。
RECIPE_VERSION = "p3-recipe-version/2"

#: 沉淀时间（真实运行验证批次）。
VERIFIED_AT = "2026-11-23"


class RecipeVersionError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 路径
def workspace_root() -> Path:
    """工作区根：Django settings 优先，否则按 `platform/core/x.py` 上溯两级。"""
    try:
        from django.conf import settings
        root = getattr(settings, "WORKSPACE_ROOT", None)
        if root:
            return Path(root)
    except Exception:  # noqa: BLE001 —— 没配 Django 时按仓库位置推导
        pass
    return Path(__file__).resolve().parents[2]


def versions_dir() -> Path:
    return workspace_root() / VERSIONS_REL


def version_path(version_id: str = VERSION_ID) -> Path:
    return versions_dir() / ("%s.json" % version_id)


def rel(path: Path) -> str:
    """转成「相对工作区根」的路径（平台约定 1）。"""
    p = Path(path)
    try:
        return p.resolve().relative_to(workspace_root().resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def file_sha256(path) -> str | None:
    """全文件 SHA256；文件不存在返回 None（**不臆造哈希**）。"""
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------- 证据助手
def _ev_file(rel_path: str, *, lines: list | None = None, detail: str = "",
             kind: str = "source_file") -> dict:
    """仓库内文件的证据（带行号与内容哈希）。"""
    p = workspace_root() / rel_path
    return {
        "kind": kind,
        "file": rel_path,
        "lines": list(lines or []),
        "sha256": file_sha256(p),
        "available": p.is_file(),
        "detail": detail,
        "verified_at": VERIFIED_AT,
    }


def _ev_external(abs_path: str, *, lines: list | None = None, detail: str = "") -> dict:
    """外部依赖（如 ComfyUI 节点源码）的证据。"""
    p = Path(abs_path)
    return {
        "kind": "external_source",
        "file": abs_path,
        "lines": list(lines or []),
        "sha256": file_sha256(p),
        "available": p.is_file(),
        "detail": detail,
        "verified_at": VERIFIED_AT,
    }


def _ev_run(run_id: str, artifact: str, *, detail: str = "") -> dict:
    """真实运行产物的证据（run 目录 + 文件哈希）。"""
    rel_path = "out/runs/%s/%s" % (run_id, artifact)
    p = workspace_root() / rel_path
    return {
        "kind": "real_run",
        "run_id": run_id,
        "file": rel_path,
        "sha256": file_sha256(p),
        "available": p.is_file(),
        "detail": detail,
        "verified_at": VERIFIED_AT,
    }


#: ComfyUI 安装根（node 源码证据的出处）。
COMFYUI_H3_NODE = ("D:/MiniMaxH3_ComfyUI/ComfyUI_windows_portable/ComfyUI/"
                   "comfy_extras/nodes_minimax_h3.py")
COMFYUI_RESOLUTION_NODE = ("D:/MiniMaxH3_ComfyUI/ComfyUI_windows_portable/ComfyUI/"
                           "comfy_extras/nodes_resolution.py")


# ------------------------------------------------------------- 已验证参数
def verified_parameters() -> list:
    """**真实运行验证过**的参数（每条带证据）。"""
    return [
        {
            "id": "frame_grid_17k5",
            "title": "帧网格 17k+5（步长 17、偏移 5）",
            "value": {"step": 17, "offset": 5, "fps": 24,
                      "formula": "max(5, round(a * 24)) + (5 - (max(5, round(a * 24)) % 17)) % 17"},
            "why": "H3 只在 17k+5 网格上取帧；不是网格值会被静默对齐到最近网格点。",
            "evidence": [
                _ev_file("_tools/remake/build_workflow_from_units.py",
                         lines=[56, 57, 58, 281, 282, 283],
                         detail="frames_for() 与工作流里的 ComfyMathExpression 表达式"),
                _ev_file("config/constraints.yaml", lines=[41, 94],
                         detail="model_caps.frame_grid: {step: 17, offset: 5, fps: 24}"),
                _ev_external(COMFYUI_H3_NODE, lines=[121, 147, 282],
                             detail="节点 length 输入：step=17，tooltip 明写「snapped up to "
                                    "the model's 17k+5 grid」"),
                _ev_run("run-81", "workflows/g1.json",
                        detail="真实工作流里帧数节点用的是同一条表达式"),
            ],
        },
        {
            "id": "trained_frame_range_124_362",
            "title": "训练区间 124–362 帧（24fps）",
            "value": {"min_frames": 124, "max_frames": 362, "fps": 24,
                      "min_seconds": 5.17, "max_seconds": 15.08},
            "why": "低于 124 帧或高于 362 帧属于「未训练区间」——节点 tooltip 直接写"
                   "「longer is untested」。单元帧数必须落在区间内，否则冻结闸拒。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[36, 37],
                         detail="duration_s {min: 5.17, max: 15.08}；duration_note "
                                "「训练区间 124–362 帧（24fps）」"),
                _ev_external(COMFYUI_H3_NODE, lines=[121],
                             detail="tooltip: 「124 = ~5s; trained range is ~124-362, "
                                    "longer is untested」"),
                _ev_run("run-81", "execution_plan.json",
                        detail="真实 plan：G1 345 帧、G2 158 帧，frames_in_trained_range=true"),
            ],
        },
        {
            "id": "local_profile_768p_24fps",
            "title": "本地样片档位 768p / 24fps",
            "value": {"local_max_resolution": "768p", "fps": 24, "aspect_ratio": "16:9"},
            "why": "本地只跑 768p（成本闸）；24fps 与帧网格绑定，不能混用。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[39, 158, 162],
                         detail="local_resolutions: [768p]；delivery.fps: 24"),
                _ev_run("run-81", "qa/qa_g2.json",
                        detail="实测样片：864x480 / 24.0 fps / 158 帧（0.4MP 16:9 档）"),
            ],
        },
        {
            "id": "turbo_4_step",
            "title": "4 步 Turbo（本地样片）",
            "value": {"steps": 4, "turbo_lora": True,
                      "lora": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors"},
            "why": "本地样片用 Turbo 4 步（成本≈0）；日志里的「0/4」进度条就是它生效的证据。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[169, 170, 171, 172, 173],
                         detail="delivery.sample_profile: steps 4 / turbo_lora true / 0.4MP"),
                _ev_file("platform/core/sample_qa.py", lines=[74, 75],
                         detail="质检按 tqdm 的「0/4」标记判「4 步 Turbo 生效」"),
                _ev_run("run-81", "qa/qa_g2.json",
                        detail="实测：log.steps PASS（marker=0/4）、log.lora_attached PASS"
                               "（208 patches attached）"),
            ],
        },
        {
            "id": "ref_image_size_match_or_max",
            "title": "ref_image_size 合法值仅 match / max",
            "value": {"allowed": ["match", "max"], "default": "match"},
            "why": "COMBO 只有这两个选项；写别的值服务端直接拒（不是回落到默认值）。"
                   "「match」按生成面积等比缩放参考图；「max」用 2048px 短边，"
                   "身份保真更好但慢数倍。",
            "evidence": [
                _ev_external(COMFYUI_H3_NODE, lines=[283, 306, 317],
                             detail="io.Combo.Input(\"ref_image_size\", options=[\"match\", \"max\"], "
                                    "default=\"match\")；execute() 里按 match / else 分支缩放"),
                _ev_file("_tools/remake/build_workflow_from_units.py", lines=[352],
                         detail="生产工作流固定写 \"match\""),
                _ev_file("out/capability_probe.json", lines=[26, 30],
                         detail="能力探测记录 ref_image_size（options 为 null → "
                                "必须以节点源码为准）"),
            ],
        },
        {
            "id": "resolution_formula_1024",
            "title": "分辨率换算 megapixels × 1024 × 1024",
            "value": {"formula": "total_pixels = megapixels * 1024 * 1024",
                      "multiple": 32,
                      "example": "0.4MP 16:9 → 864x480"},
            "why": "用 1000² 会算小（0.4MP 16:9 → 832x480 而非 864x480）。"
                   "换算必须与 ComfyUI 的 ResolutionSelector 一致，否则质检判分辨率不符。",
            "evidence": [
                _ev_external(COMFYUI_RESOLUTION_NODE, lines=[82, 83],
                             detail="total_pixels = megapixels * 1024 * 1024"),
                _ev_file("_tools/remake/build_workflow_from_units.py", lines=[61, 65, 75, 76, 77, 78],
                         detail="resolution_px() 与官方节点同口径（multiple=32）"),
                _ev_run("run-81", "qa/qa_g2.json",
                        detail="实测样片 864x480，machine.resolution PASS"),
            ],
        },
        {
            "id": "prompt_six_field_required",
            "title": "六段式提示词（必填段不得为空）",
            "value": {"sections": ["subject_definitions", "summary", "retention_analysis",
                                   "detailed_description", "overall_soundscape",
                                   "non_diegetic_music"],
                      "must_not_be_empty": ["overall_soundscape", "non_diegetic_music"]},
            "why": "H3 的提示词契约：六段齐全 + 两段必填段不得为空。缺段 → "
                   "E3 契约校验 FAIL → R4 定稿 BLOCKED。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[44, 45, 46],
                         detail="prompt_format: six_field；prompt_fields_must_not_empty"),
                _ev_file("platform/core/remake_views.py", lines=[834, 835, 836, 847, 851],
                         detail="_verify_workflows 的 prompt_six_field 检查"),
                _ev_file("_tools/remake/content_abstraction.py", lines=[328, 337, 353, 354, 355,
                                                                       356, 357, 358, 359],
                         detail="六段式骨架生成器（build_prompt_skeleton）"),
                _ev_run("run-81", "verify_report.json",
                        detail="真实定稿校验报告：六段式齐全，verdict PASS"),
            ],
        },
        {
            "id": "prompt_english_only",
            "title": "提示词必须全英文",
            "value": {"language": "en", "check": "prompt_no_cjk"},
            "why": "H3 提示词是英文契约；混入中文（含槽位值未归一化）→ 契约校验 FAIL。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[47, 50],
                         detail="prompt_language: en；prompt_forbids 含「中文内容」"),
                _ev_file("platform/core/remake_views.py", lines=[837, 852, 853, 855],
                         detail="CJK 正则检查 prompt_no_cjk"),
                _ev_file("_tools/remake/content_abstraction.py", lines=[217, 230, 231, 232],
                         detail="normalize_slots()：中文槽位值未命中映射表 → 兜底 + needs_review"),
            ],
        },
        {
            "id": "prompt_no_time_range",
            "title": "提示词不写时间段（只写单点 At 00:03.500）",
            "value": {"allowed": "single point At MM:SS.mmm",
                      "forbidden": "time range (3-5s)",
                      "check": "prompt_no_time_range"},
            "why": "时间段写法与实测切点冲突（切点本就提前 0.35–0.40s），"
                   "写区间等于给一个假的硬约束。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[48, 49],
                         detail="prompt_forbids：「时间区间写法（如 3-5s）—— 只能用单个时间点」"),
                _ev_file("platform/core/remake_views.py", lines=[836, 856, 857, 858, 859],
                         detail="时间区间正则检查 prompt_no_time_range"),
                _ev_file("platform/core/sample_qa.py", lines=[639, 640, 651],
                         detail="质检按单点解析提示词时间，并与实测切点比对"),
            ],
        },
        {
            "id": "picture_n_order_is_slot_order",
            "title": "<Picture N> 的顺序即参考图槽位顺序",
            "value": {"rule": "ref_image_0 → <Picture 1> → ref_image_1 → <Picture 2> …",
                      "max_ref_images": 9},
            "why": "提示词里的 <Picture 1> 指的就是第一张参考图。顺序错位 = 身份与"
                   "服装权威对调（画面里人脸穿错了衣服）。",
            "evidence": [
                _ev_file("_tools/remake/build_workflow_from_units.py",
                         lines=[291, 292, 293, 328, 329, 330],
                         detail="参考图按顺序占用 ref_image_N 槽；注释写明「顺序即 <Picture N> 标签」"),
                _ev_file("_tools/remake/content_abstraction.py", lines=[353],
                         detail="骨架：<Picture 1> is {subject}. <Picture 2> shows {wardrobe} …"),
                _ev_run("run-81", "execution_plan.json",
                        detail="真实 plan 的 reference_bindings 顺序：subject → setting"),
            ],
        },
        {
            "id": "sample_gate_min_score_85",
            "title": "样片质检分 ≥ 85 才进付费 API",
            "value": {"sample_gate_min_score": 85},
            "why": "成本闸：本地样片不过关就不烧付费 API 的钱。",
            "evidence": [
                _ev_file("config/constraints.yaml", lines=[167, 168],
                         detail="delivery.sample_gate_min_score: 85"),
            ],
        },
        {
            "id": "social_loudness_target_14_lufs",
            "title": "社媒响度口径 -14 LUFS ±2（非 EBU -23）",
            "value": {"target_lufs": -14, "tolerance_lu": 2, "note": "真实峰值 ≤ -3.2 dBFS"},
            "why": "-23 LUFS 是**广播**口径；抖音/B 站实际目标约 -14 LUFS。"
                   "用错口径会把合格样片判成不合格。",
            "evidence": [
                _ev_file("platform/core/sample_qa.py", lines=[54, 55, 56, 57],
                         detail="响度门限注释：社媒 -14 LUFS ±2，并同时输出实测 LUFS 与门限"),
                _ev_run("run-81", "qa/qa_g2.json",
                        detail="实测 -15.9 LUFS / LRA 1.4 / 真实峰值 -3.2 dBFS（WARN）"),
            ],
        },
    ]


# ------------------------------------------------------------- 提示词骨架
def prompt_skeleton() -> dict:
    """六段式句式模板（生产实际使用的骨架）。"""
    return {
        "format": "six_field",
        "language": "en",
        "sections": [
            {"name": "subject_definitions",
             "template": "<Picture 1> is the identity authority for her face: {subject}, with a "
                         "consistent face across every shot. <Picture 2> is the authority for "
                         "her wardrobe and the location: {wardrobe}, worn while standing in "
                         "{setting}.",
             "required": True},
            {"name": "summary",
             "template": "A {duration}s {genre} in {shots_count} hard-cut shots, all of the "
                         "same subject in {setting}. {scale} scale, no dialogue.",
             "required": True},
            {"name": "retention_analysis",
             "template": "Subject identity: attribute_transfer - the same face, hair and "
                         "jewellery in every shot, no drift. Wardrobe: attribute_transfer - "
                         "the same {wardrobe} throughout. Setting: attribute_transfer - same "
                         "plant species, same soft frontal daylight, same shallow depth of "
                         "field.{layout_note}",
             "required": True},
            {"name": "detailed_description",
             "template": "[Shot 1] At 00:00.000, hard cut to {shot1_desc}\n"
                         "[Shot N] At 00:0X.XXX, hard cut to {shotN_desc}",
             "required": True,
             "note": "每镜一个**单点**时间（At MM:SS.mmm），禁止时间区间"},
            {"name": "overall_soundscape",
             "template": "No voices and no dialogue. {ambient_bed}. No intelligible speech of "
                         "any kind.",
             "required": True,
             "must_not_be_empty": True},
            {"name": "non_diegetic_music",
             "template": "{music_bed}. Unobtrusive, no percussion, no vocal melody.",
             "required": True,
             "must_not_be_empty": True},
        ],
        "slot_bindings": {
            "subject": "{subject}", "wardrobe": "{wardrobe}", "setting": "{setting}",
            "palette": "{palette}",
        },
        "layout_note": ("Layout: fully_preserved for the {layout} arrangement — once it "
                        "appears, the same panels, the same order and the same clean seams "
                        "must persist for the rest of the shot."),
        "forbidden": ["时间区间写法（用单个时间点 At 00:03.500）", "中文内容",
                      "缺六段式中任一必填段"],
        "evidence": [
            _ev_file("_tools/remake/build_workflow_from_units.py",
                     lines=[150, 151, 152, 153, 154, 155, 156, 157, 158, 159, 160, 161,
                            162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 172],
                     detail="生产 build_prompt() 的六段式文本"),
            _ev_file("_tools/remake/content_abstraction.py",
                     lines=[328, 337, 338, 339, 340, 341, 342, 343, 348, 349, 353, 354,
                            355, 356, 357, 358, 359],
                     detail="build_prompt_skeleton() 的结构占位骨架"),
            _ev_file("config/constraints.yaml", lines=[44, 45, 46, 47],
                     detail="契约来源：prompt_format / must_not_be_empty / language"),
        ],
    }


# ------------------------------------------------------------- 失败模式
def failure_modes() -> list:
    """已知翻车点（每条带证据 + 可执行的对策）。"""
    return [
        {
            "id": "hand_deformity",
            "title": "手部畸形",
            "symptom": "手指数量/形状异常、手指粘连、握持动作不合解剖（AI 生成强证据）。",
            "trigger": "景别为特写/近景且手部入画（本地 H3 在近景手部上不稳定）。",
            "mitigation": "分镜阶段避开手部入画的近景；质检 layout.hands_risk 标 REVIEW，"
                           "人工看帧后再决定是否重跑该单元。",
            "detected_by": "platform/core/sample_qa.py 的 layout.hands_risk（机器只标风险，不下结论）",
            "evidence": [
                _ev_file("out/rea_video_zaotao/report.md", lines=[62, 296],
                         detail="原片实测：第 5 镜手部明显畸形、手指粘连"),
                _ev_file("_tools/remake/fixtures/zaotao_gold/breakdown.json", lines=[35],
                         detail="金样本 VLM 描述「手部解剖明显畸形」"),
                _ev_file("platform/core/sample_qa.py", lines=[606, 613, 614, 615, 616],
                         detail="质检把近景镜次标为手部风险（REVIEW）"),
                _ev_run("run-81", "qa/qa_g2.json", detail="真实样片：layout.hands_risk REVIEW"),
            ],
        },
        {
            "id": "triptych_seam_drift",
            "title": "三联画接缝漂移 / 版式混版",
            "symptom": "三联画被生成成三个不同的人、竖缝漂移/合并/增殖；"
                       "或单画面单元里出现三联画式竖缝（版式混了）。",
            "trigger": "同一生成单元里混了不同版式（single 与 triptych 同段）。",
            "mitigation": "版式同质硬约束：triptych 镜次必须独立成段；"
                           "提示词用 layout fully_preserved 句式；"
                           "质检按 1/3、2/3 附近的竖缝数量判定（layout.seams）。",
            "detected_by": "platform/core/sample_qa.py 的 seam_profile / layout.seams",
            "evidence": [
                _ev_file("_tools/build_zaotao_v3_workflows.py", lines=[6, 7, 8, 16],
                         detail="v2 分片把 #1 单画面与 #2#3 三联画塞进同一单元 → "
                                "「三联画没生成对」的根因之一；三联画单独 2.40s=73 帧低于训练下限"),
                _ev_file("_tools/remake/content_abstraction.py", lines=[12, 13, 14],
                         detail="版式是一等公民，误判代价极高（本项目踩过：三联画被当成侧脸特写）"),
                _ev_file("platform/core/sample_qa.py", lines=[588, 594, 595, 596, 600, 601, 602, 603, 604],
                         detail="竖缝检测与 triptych / single 两种判定"),
            ],
        },
        {
            "id": "text_leakage",
            "title": "文字 / 字幕混入画面",
            "symptom": "生成的画面里出现字幕、文字、水印（模型自带倾向，官方也承认做不到完全不出）。",
            "trigger": "提示词没有明确「不要文字」；或者叠加层文案被写进画面描述。",
            "mitigation": "提示词末尾写「保持无字幕 / 避免生成任何文字或字幕 / 不要生成 Logo / "
                           "不要生成水印」；质检用 RapidOCR 抽帧检测（layout.text）。",
            "detected_by": "platform/core/sample_qa.py 的 detect_text_in_frames（RapidOCR，离线）",
            "evidence": [
                _ev_file("out/rea_video_zaotao_vlm/video/remake.md", lines=[87],
                         detail="官方口径：做不到完全不出字幕，横屏比竖屏出得少"),
                _ev_file("out/rea_video_zaotao/video/remake.md", lines=[47, 57, 67, 77],
                         detail="生产提示词固定带「画面里不要出现字幕、文字和水印」"),
                _ev_file("platform/core/sample_qa.py", lines=[544, 545, 546, 619, 620, 621, 622, 623, 630],
                         detail="抽帧文字检测与 layout.text 判定"),
            ],
        },
        {
            "id": "cut_point_early",
            "title": "切点提前 0.35–0.40s",
            "symptom": "实测切点比提示词时间**提前** 0.35–0.40s；按提示词时间轴拼会错位。",
            "trigger": "生成端的切点落点与提示词时间轴存在稳定偏移（实测偏差）。",
            "mitigation": "质检层用实测切点反推偏差并给容差（0.35s，已扣除 0.375s 已知提前偏置）；"
                           "拼回时按**实测切点**拼，不按提示词时间拼；"
                           "提示词只写单点时间。",
            "detected_by": "platform/core/sample_qa.py 的 compare_cuts（容差 0.40s）",
            "evidence": [
                _ev_file("config/recipes/remake.h3.local_to_api.v1.json", lines=[30, 34, 35, 36],
                         detail="unsupported: strict_time_alignment（实测切点提前 0.35–0.40s）"),
                _ev_file("platform/core/sample_qa.py", lines=[651, 652, 690],
                         detail="compare_cuts 默认容差 0.40s"),
                _ev_run("run-81", "qa/qa_g2.json",
                        detail="真实样片：实测切点 0.292 / 1.5 / 3.875 对提示词 0.0 / 1.433 / 3.9，"
                               "平均偏差 0.111s、最大 0.292s，容差 0.4 → PASS"),
            ],
        },
        {
            "id": "widget_literal_overrides_link",
            "title": "widget 字面值盖掉连线",
            "symptom": "UI 工作流里一个 widget 被连上别的节点后，`widgets_values` 里那份是"
                       "**陈旧快照**；直接按 widget 值下发会静默用错参数（长度/分辨率被改写）。",
            "trigger": "把 Graph 格式工作流转成 API prompt 时，先填 widget 值再填连线。",
            "mitigation": "**连线优先于 widget 字面值**：已有连线就不写字面值。",
            "detected_by": "platform/core/comfyui_runner.py 的 API prompt 组装 + test_p2_sample.py",
            "evidence": [
                _ev_file("platform/core/comfyui_runner.py", lines=[362, 363, 426],
                         detail="「连线优先：已有连线就不写字面值」"),
                _ev_file("platform/core/test_p2_sample.py", lines=[7, 210],
                         detail="回归用例：width/height/length 走连线，不是 widget 里的陈旧快照"),
            ],
        },
        {
            "id": "savevideo_output_in_images_bucket",
            "title": "SaveVideo 的产物落在 outputs[].images（不是 outputs[].files）",
            "symptom": "只认 `files` 键 → 回收 0 个文件（实测漏过一次：执行成功但产物为 0）。",
            "trigger": "按「文件列表」的直觉去读 ComfyUI history 条目。",
            "mitigation": "两种桶都读：`node_out['files']` 与**媒体类型列表本身**"
                           "（SaveVideo 把视频放在 `images` 列表里，元素是 "
                           "{filename, subfolder, type, metadata, id}）。",
            "detected_by": "platform/core/comfyui_runner.py 的 entry_files",
            "evidence": [
                _ev_file("platform/core/comfyui_runner.py", lines=[981, 984, 985, 986, 987,
                                                                   988, 989, 999, 1001, 1002],
                         detail="实测口径（ComfyUI 0.45）与两种桶的读取逻辑"),
            ],
        },
        {
            "id": "ref_image_size_illegal_value",
            "title": "ref_image_size 写了非法值",
            "symptom": "COMBO 只接受 match / max；写别的值服务端直接拒（不是回落默认值）。",
            "trigger": "手写工作流时凭印象填了「same」「resize」之类。",
            "mitigation": "只允许 match / max；生产固定 match（身份保真优先时用 max，"
                           "但会慢数倍）。",
            "detected_by": "服务端 /prompt 校验（Required input is missing / invalid）",
            "evidence": [
                _ev_external(COMFYUI_H3_NODE, lines=[283],
                             detail="io.Combo.Input(\"ref_image_size\", options=[\"match\", \"max\"])"),
                _ev_file("_tools/remake/build_workflow_from_units.py", lines=[352],
                         detail="生产工作流固定写 \"match\""),
            ],
        },
        {
            "id": "mediapipe_non_ascii_path",
            "title": "mediapipe 不接受非 ASCII 路径",
            "symptom": "「Unable to open file」——C++ 层打不开含中文的路径；"
                       "8.3 短路径对含中文的**父目录**不生效。",
            "trigger": "仓库路径含中文（如 AI自媒体赛道），模型放在仓库内。",
            "mitigation": "模型放纯 ASCII 目录（C:\\dsmodels\\face_landmarker.task），"
                           "脚本 _ascii_model_path() 自动解析/复制。",
            "detected_by": "platform/core/recipe_capability.py 的 qa_python / face_landmarker_task",
            "evidence": [
                _ev_file("config/recipes/remake.h3.local_to_api.v1.json", lines=[80],
                         detail="「mediapipe 的 C++ 层不接受非 ASCII 路径」"),
                _ev_file("platform/core/recipe_capability.py", lines=[81, 82, 83, 84, 85, 86, 87],
                         detail="工具侧按登记位置找 face_landmarker.task"),
            ],
        },
        {
            "id": "reference_image_not_in_comfyui_input",
            "title": "工作流指向不存在的参考图文件",
            "symptom": "「参考图已绑定且哈希在案」只是账面事实，真正喂给模型的是空文件。",
            "trigger": "reference_bindings 里只填了槽位名（如 \"subject\"），"
                       "而不是 ComfyUI input 目录里的真实文件名。",
            "mitigation": "filename 取自**资产登记的真实路径**，构建工作流时校验文件确实存在，"
                           "不存在即报错（不发布）。",
            "detected_by": "_tools/remake/build_workflow_from_units.py 的 _input_file_exists",
            "evidence": [
                _ev_file("_tools/remake/build_workflow_from_units.py",
                         lines=[48, 49, 50, 262, 264, 265, 266, 267, 268, 269],
                         detail="红队 S4 修复：filename 不得回落成槽位名；文件不在 input 目录即报错"),
                _ev_file("platform/core/remake_views.py", lines=[530, 536, 540, 544, 545],
                         detail="平台侧把资产发布到 ComfyUI input 并登记内容哈希"),
            ],
        },
        {
            "id": "node_id_collision",
            "title": "工作流节点 id 冲突",
            "symptom": "早期版本里 clip 与 decode 都用了 147 → CLIPLoader 被覆盖、"
                       "连线指向错误节点，服务端报「list index out of range」。",
            "trigger": "手写工作流时凭感觉分配节点 id。",
            "mitigation": "节点 id 全局唯一（IDS 表集中分配），并在契约校验里检查重复 id。",
            "detected_by": "platform/core/remake_views.py 的 workflow_links 契约检查",
            "evidence": [
                _ev_file("_tools/remake/build_workflow_from_units.py", lines=[26, 27, 28, 36, 37],
                         detail="IDS 表 + 「id 必须唯一」的注释"),
                _ev_file("platform/core/remake_views.py", lines=[861, 862, 863, 864, 865],
                         detail="契约校验：len(set(ids)) == len(ids) 且连线两端 id 存在"),
            ],
        },
    ]


# --------------------------------------------------------------- 版本装配
def build_payload(version_id: str = VERSION_ID) -> dict:
    """装配一个新配方版本的完整内容（**不落盘**）。"""
    prod_path = workspace_root() / PRODUCTION_RECIPE_REL
    prod = {}
    if prod_path.is_file():
        try:
            prod = json.loads(prod_path.read_text(encoding="utf-8"))
        except ValueError:
            prod = {}
    params = verified_parameters()
    modes = failure_modes()
    skeleton = prompt_skeleton()
    no_evidence = [p["id"] for p in params if not any(e.get("sha256") for e in p["evidence"])]
    no_evidence += [m["id"] for m in modes if not any(e.get("sha256") for e in m["evidence"])]
    return {
        "schema": "video/recipe-version/1",
        "version_id": version_id,
        "recipe_key": "remake.h3.local_to_api.v1",
        "recipe_version": RECIPE_VERSION,
        "title": "配方版本 · 本地 H3 样片 → 2K 成片（P3 沉淀：参数 / 提示词骨架 / 失败模式）",
        "owner": "P3-B（配方版本沉淀：platform/core/recipe_versioning.py）",
        "updated_at": VERIFIED_AT,
        "supersedes": {
            "recipe_key": prod.get("recipe_key") or "remake.h3.local_to_api.v1",
            "recipe_version": prod.get("recipe_version") or "",
            "file": PRODUCTION_RECIPE_REL.as_posix(),
            "sha256": file_sha256(prod_path),
            "note": "旧版本**只读不改**；旧 Run 的 ExecutionPlan 仍引用旧版本。",
        },
        "verified_parameters": params,
        "prompt_skeleton": skeleton,
        "failure_modes": modes,
        "counts": {
            "verified_parameters": len(params),
            "failure_modes": len(modes),
            "prompt_sections": len(skeleton["sections"]),
        },
        "evidence_rule": "每条沉淀都必须带 evidence（真实运行 / 文件行号 / 产物哈希）；"
                         "读不到证据时如实记 sha256=null 且 available=false，"
                         "**不得据此声称已验证**。",
        "entries_without_evidence": no_evidence,
        "invariants": [
            "新版本另存（config/recipes/versions/），**不原地改**旧版本",
            "生产配方 config/recipes/remake.h3.local_to_api.v1.json 只读",
            "没有证据的条目不得沉淀（entries_without_evidence 必须为空）",
            "沉淀的失败模式只写**真实翻车过**的，不是理论风险",
        ],
    }


def write_version(payload: dict, version_id: str = VERSION_ID) -> Path:
    """把版本落盘。**已存在则拒绝覆盖**（版本化 = 不原地改）。"""
    p = version_path(version_id)
    if p.is_file():
        raise RecipeVersionError("recipe_version_exists",
                                 "版本文件已存在，不允许原地改：%s" % p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def ensure_version(version_id: str = VERSION_ID) -> Path:
    """幂等：不存在则生成，存在则原样返回（不覆盖）。"""
    p = version_path(version_id)
    if p.is_file():
        return p
    return write_version(build_payload(version_id), version_id)


# ------------------------------------------------------------------- 读取
def load_version(version_id: str = VERSION_ID) -> dict:
    p = version_path(version_id)
    if not p.is_file():
        raise RecipeVersionError("recipe_version_missing", str(p))
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise RecipeVersionError("recipe_version_invalid_json", "%s: %s" % (p, exc))


def list_versions() -> list:
    """列出所有已沉淀的配方版本（含内容哈希）。"""
    out = []
    d = versions_dir()
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.json")):
        version_id = p.stem
        entry = {"version_id": version_id, "path": rel(p), "sha256": file_sha256(p),
                 "recipe_version": "", "title": "", "updated_at": ""}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            entry["recipe_version"] = data.get("recipe_version") or ""
            entry["title"] = data.get("title") or ""
            entry["updated_at"] = data.get("updated_at") or ""
            entry["counts"] = data.get("counts") or {}
        except ValueError:
            entry["error"] = "invalid_json"
        out.append(entry)
    return out


def version_manifest() -> dict:
    """对外视图：版本清单 + 哈希。"""
    return {"versions_dir": rel(versions_dir()), "versions": list_versions(),
            "production_recipe": {
                "file": PRODUCTION_RECIPE_REL.as_posix(),
                "sha256": file_sha256(workspace_root() / PRODUCTION_RECIPE_REL),
                "read_only": True,
            }}


# ----------------------------------------------------------- Run / Plan 对接
def resolve_for_params(params: dict) -> str:
    """按 Run.params 选配方版本。

    - `params.recipe_version_id`（显式）优先；
    - 否则取目录里**最新**的版本（按 updated_at / 文件名）；
    - 都没有 → 返回生产配方 key（v1）。
    """
    params = params or {}
    for key in ("recipe_version_id", "recipe_version", "recipe_ref"):
        val = params.get(key)
        if isinstance(val, str) and val.strip():
            vid = val.strip()
            if vid.endswith(".json"):
                vid = vid[:-5]
            if version_path(vid).is_file():
                return vid
    versions = list_versions()
    if versions:
        return versions[-1]["version_id"]
    return "remake.h3.local_to_api.v1"


def bind_to_plan(plan: dict, version_id: str | None = None,
                 *, replace_recipe_version: bool = True) -> dict:
    """把配方版本绑定进 ExecutionPlan（记录**版本号 + 内容哈希**）。

    返回新 dict；`plan_sha256` 需由调用方重算（内容变了哈希必须变）。
    """
    vid = version_id or resolve_for_params({})
    if vid == "remake.h3.local_to_api.v1":
        p = workspace_root() / PRODUCTION_RECIPE_REL
        data = {}
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                data = {}
        sha = file_sha256(p)
        path_rel = PRODUCTION_RECIPE_REL.as_posix()
        recipe_version = data.get("recipe_version") or "p2-recipe-capability/1"
    else:
        data = load_version(vid)
        p = version_path(vid)
        sha = file_sha256(p)
        path_rel = rel(p)
        recipe_version = data.get("recipe_version") or vid

    out = dict(plan)
    if replace_recipe_version:
        out["recipe_version"] = recipe_version
    out["recipe_binding"] = {
        "version_id": vid,
        "recipe_version": recipe_version,
        "sha256": sha,
        "path": path_rel,
        "supersedes": data.get("supersedes") or {},
        "bound_by": "core.recipe_versioning.bind_to_plan",
    }
    return out


def plan_binding_view(plan: dict) -> dict:
    """从 plan 里读回配方绑定（前端 / 审计用）。"""
    b = (plan or {}).get("recipe_binding") or {}
    return {
        "recipe_version": (plan or {}).get("recipe_version"),
        "version_id": b.get("version_id"),
        "sha256": b.get("sha256"),
        "path": b.get("path"),
        "bound": bool(b),
    }
