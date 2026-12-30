"""总导演双模式热切、4 大内部写工具与确定性中文指令解析器（P8-01c）。

== 契约来源 ==

`output/reports/2026-12-28_洋子V3.5V3.6_迭代方案_v2_负责人确认修订版.md` §1.D / §3.3，
并对照洋子 v0.1.56 安装版 `bun/index.js` 实测原文（2026-12-28 只读取证）：

* `xRi`：`{ directory, mode: "classic" | "director_master" }`；
* `ERi` 热切返回：`{ mode, projectSummary, handoffNote }`，
  `handoffNote` 两段文案与安装版一致；
* `dNs` 四个写工具：`upsert_project_assets` / `compile_and_save_shortfilm_plan` /
  `save_stage_document` / `run_isolated_skill_step`；
* `kNs` 提示词铁律：①不索要编译包/附件，直接调工具读原件；②优先 `run_isolated_skill_step`
  隔离执行阶段 Skill；
* `EUi` 确定性中文指令解析：不经 LLM 识别切视图、改第 N 镜提示词、连线、整理排版、
  同步画布、送剪辑台，以及付费生图/生视频/配音意图（后者只进 `pendingPaidActions`）。

== 与本项目门禁纪律的结合 ==

* 模式状态存 `ProjectRegistry.meta["director_master_mode"]` —— **零迁移**，与 `agent_state` 同性质。
* **热切不动创作事实**：不写 `Artifact`、不写 `CreativeLock`、不 bump revision、不标 stale。
* 总导演 3 个落稿写工具**先写沙箱草稿**（`meta["director_sandbox"]`），
  未「确认采用」前**不碰锁稿链**；`run_isolated_skill_step` 走平台既有
  `generation.generate_stage_for_api`（出稿落新 Artifact 但**不自动采用锁稿**，P3-09 口径）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from . import director_actions

__all__ = [
    "DirectorMasterError",
    "MODES",
    "MODE_KEY",
    "SANDBOX_KEY",
    "DIRECTOR_WRITE_TOOLS",
    "DIRECTOR_PROMPT_RULES",
    "systemPromptSection",
    "CommandMatch",
    "parse_command",
    "read_mode",
    "switch_mode",
    "mode_state",
    "execute_write_tool",
    "read_sandbox",
]


MODES = ("classic", "director_master")
MODE_KEY = "director_master_mode"
SANDBOX_KEY = "director_sandbox"

#: 总导演 4 大内部写工具（洋子 `dNs` 实测一致）。
DIRECTOR_WRITE_TOOLS = (
    "upsert_project_assets",
    "compile_and_save_shortfilm_plan",
    "save_stage_document",
    "run_isolated_skill_step",
)

#: 总导演提示词铁律（洋子 `kNs` 核心铁律 + 本项目 D10 / 付费纪律）。
DIRECTOR_PROMPT_RULES = (
    "绝不向用户索要编译包或中间附件，始终直接调用工具读取项目磁盘真实状态与完整原件（inspect_project_state / filmStageRead）。",
    "进入或修改创作阶段时优先走 run_isolated_skill_step（单 Skill 隔离执行、落盘草稿），不靠旧聊天回忆。",
    "角色与资产提示词必须继承项目当前画幅（如 16:9），严禁强改 9:16 / 3:2。",
    "总导演产出一律先落沙箱草稿或新草稿版本，未被作者「确认采用」前不进入锁稿链，也不覆盖已采用稿。",
    "任何涉及花钱生图/生视频/配音的动作必须放进 pendingPaidActions 弹出勾选卡，严禁偷跑扣费。",
)


def systemPromptSection() -> dict:
    """供 DSH `systemPrompt.section({name, order:100})` 使用的提示词段描述（order 固定 100）。"""
    return {
        "name": "yoko-director-master",
        "order": 100,
        "text": director_prompt_text(),
    }


def director_prompt_text() -> str:
    return "\n".join(["## 总导演全安排模式", *[f"- {rule}" for rule in DIRECTOR_PROMPT_RULES]])


class DirectorMasterError(Exception):
    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


# ───────────────────────────────────────────────── 中文数字（洋子 `ISn`）

_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def parse_chinese_number(text: str | None) -> int | None:
    if not text:
        return None
    raw = text.strip()
    if re.fullmatch(r"\d+", raw):
        return int(raw)
    if not raw or any(ch not in _DIGITS and ch not in ("十", "百") for ch in raw):
        return None
    total = 0
    section = 0
    for ch in raw:
        if ch == "十":
            section = max(section, 1) * 10
            total += section
            section = 0
        elif ch == "百":
            section = max(section, 1) * 100
            total += section
            section = 0
        else:
            section = section * 10 + _DIGITS[ch] if section else _DIGITS[ch]
    return total + section


def _normalize(text: str) -> str:
    return re.sub(r"[^\w一-鿿]", "", text or "").lower()


# ───────────────────────────────────────────────── 确定性指令解析（`EUi` 等价物）

@dataclass(frozen=True)
class CommandMatch:
    action: str
    """``switch_mode`` / ``director_actions`` / ``paid`` / ``none``。"""
    mode: str | None = None
    matched: str = ""
    reply: str = ""
    director_actions: tuple[dict, ...] = field(default_factory=tuple)
    pending_paid_actions: tuple[dict, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "matched": self.action != "none",
            "action": self.action,
            "mode": self.mode,
            "matchedText": self.matched,
            "reply": self.reply,
            "directorActions": list(self.director_actions),
            "pendingPaidActions": list(self.pending_paid_actions),
        }


#: 视图切换短语（顺序即优先级）。
_VIEW_RULES: tuple[tuple[str, str, str], ...] = (
    (r"(?:切到|切换到|打开|去|进入|看|查看)(?:视觉)?故事板", "storyboard", "故事板"),
    (r"(?:切到|切换到|回到|返回|打开|去|进入)(?:节点)?画布", "canvas", "节点画布"),
    (r"(?:切到|切换到|打开|去|进入)3d(?:导演台|预演台|导演预演台|摆景)?", "director3d", "3D 导演台"),
    (r"(?:切到|切换到|打开|去|进入)(?:项目)?资产(?:库|中心)", "assets", "项目资产库"),
    (r"(?:切到|切换到|切回|回到|返回)(?:创作)?对话", "chat", "创作对话"),
    (r"(?:切到|切换到|打开|去|进入)九阶段", "stage", "九阶段"),
)

_LAYOUT_RE = re.compile(r"(?:整理|自动|一键|重新)(?:一下)?(?:画布)?排版|(?:整理|排齐|对齐)画布|排列成网格|整理成网格|整理成故事板|排成故事板")
_SYNC_RE = re.compile(r"(?:全部|把.*)?同步(?:到|上)?画布|推上画布")
_TIMELINE_RE = re.compile(r"(?:全部|把.*)?(?:送去|送入|推入|推到|发到|导入|进入|打开|切到)剪辑台|一键上轨|送去剪辑台|送剪辑台")

#: 改提示词：`把第 N 镜的提示词改为 X` 或 `把「角色名」的提示词改为 X`（支持中文镜号）。
_PROMPT_RE = re.compile(
    r"把\s*(?:第\s*([0-9一二三四五六七八九十百]+)\s*镜|([^\n，,。！？]{1,36}?))\s*(?:的)?(?:视频|生图|画面)?提示词\s*(?:改为|改成|修改为|更新为|换成)\s*[：:\s]*(.+)$"
)
_CONNECT_RE = re.compile(r"把\s*(.+?)\s*(?:连到|连接到|关联到|绑定到|挂到)\s*(?:第\s*([0-9一二三四五六七八九十百]+)\s*镜|([^\n，,。！？]+))")

#: 付费生视频 / 生图 / 配音意图（参照 `EUi` 的意图形状，确定性地只进 `pendingPaidActions`）。
_PAID_VIDEO_RE = re.compile(
    r"(?:生成|渲染|制作|出|跑)(?:一下)?(?:第\s*([0-9一二三四五六七八九十百]+)\s*镜)?[^\n，,。]{0,16}(?:视频|成片镜头)(?!提示词)"
    r"|(?:把|给|为)\s*第\s*([0-9一二三四五六七八九十百]+)\s*镜[^\n，,。]{0,12}(?:生成|渲染|出)视频"
)
_PAID_IMAGE_RE = re.compile(r"(?:生成|画|出)(?:一下)?(?:一张|一套)?([^\n，,。]{0,20}?)(?:三视图|角色图|场景图|道具图|定妆图|资产图)")
_PAID_AUDIO_RE = re.compile(r"(?:生成|合成|配)(?:一下)?([^\n，,。]{0,20}?)(?:配音|语音|旁白)")


def _switch_view_dict(view_id: str, label: str) -> dict:
    view = director_actions.VIEW_REGISTRY[view_id]
    result: dict[str, Any] = {"type": "switch_view", "target": view_id, "label": label}
    if not view.implemented:
        result["status"] = "deferred_unimplemented"
        result["message"] = "该视图（如「%s」）已列入迭代排期（任务 %s），当前版本暂未上线" % (view.label, view.plannedTask or "待定")
        result["route"] = view.route
    return result


def parse_command(text: str) -> CommandMatch:
    """确定性中文指令解析（**不调用 LLM**，命中不了返回 `none` 不猜）。"""
    if not isinstance(text, str) or not text.strip():
        return CommandMatch(action="none")
    stripped = text.strip()
    normalized = _normalize(stripped)

    # ⓪ 模式切换（最高优先级，避免被「切到」类视图短语抢走）。
    if any(word in normalized for word in ("切到总导演", "切换到总导演", "进入总导演模式", "开启总导演")):
        return CommandMatch(action="switch_mode", mode="director_master", matched="切到总导演", reply="正在切到总导演全安排模式。")
    if any(word in normalized for word in ("切回经典分步", "切回经典模式", "退出总导演", "回到经典分步")):
        return CommandMatch(action="switch_mode", mode="classic", matched="切回经典分步", reply="正在切回经典分步流程。")

    # ① 付费生成意图：**绝不**进入 directorActions，只产出待确认清单。
    pending: list[dict] = []
    video_match = _PAID_VIDEO_RE.search(stripped)
    if video_match:
        num_text = video_match.group(1) or video_match.group(2)
        shot_index = parse_chinese_number(num_text)
        pending.append(director_actions._normalize_paid_item({
            "action": "generate_video",
            "shotIndex": shot_index,
            "targetLabel": f"第 {shot_index} 镜视频" if shot_index else "全部待生成分镜视频",
            "kind": "shot",
        }))
    image_match = _PAID_IMAGE_RE.search(stripped)
    if image_match and not pending:
        label = re.sub(r"^(?:把|给|为)", "", image_match.group(1) or "").strip() or "待生成图像资产"
        pending.append(director_actions._normalize_paid_item({"action": "generate_image", "targetLabel": label}))
    audio_match = _PAID_AUDIO_RE.search(stripped)
    if audio_match and not pending:
        label = re.sub(r"^(?:给|为|把)", "", audio_match.group(1) or "").strip() or "待生成配音素材"
        pending.append(director_actions._normalize_paid_item({"action": "generate_audio", "targetLabel": label, "kind": "voice"}))
    if pending:
        reply = (
            f"已为你整理 {len(pending)} 项待确认生成任务（涉及模型额度/费用，未自动扣费执行）。"
            "请在下方待确认清单中勾选需要生成的项目后再确认执行。"
        )
        return CommandMatch(action="paid", matched=stripped[:40], reply=reply, pending_paid_actions=tuple(pending))

    # ② 免费画布/视图控制指令（可叠加）。
    actions: list[dict] = []
    notes: list[str] = []
    matched_phrase = ""

    prompt_match = _PROMPT_RE.search(stripped)
    if prompt_match:
        shot_index = parse_chinese_number(prompt_match.group(1))
        target_label = (prompt_match.group(2) or "").strip() or (f"第 {shot_index} 镜" if shot_index else "")
        prompt = prompt_match.group(3).strip()
        action: dict[str, Any] = {"type": "update_prompt", "targetType": "shot" if shot_index else "asset", "prompt": prompt}
        if shot_index:
            action["shotIndex"] = shot_index
        if target_label:
            action["targetLabel"] = target_label
        normalized_list = director_actions.normalize_director_actions([action])["directorActions"]
        actions.extend(normalized_list)
        notes.append(f"已更新{('第 ' + str(shot_index) + ' 镜') if shot_index else '「' + target_label + '」'}的提示词")
        matched_phrase = matched_phrase or "改提示词"

    connect_match = _CONNECT_RE.search(stripped)
    if connect_match:
        labels = [part for part in re.split(r"[、,，和与及+&＋]+", connect_match.group(1)) if part.strip()]
        labels = [re.sub(r"(?:节点|资产|角色|场景)$", "", part).strip() for part in labels]
        labels = [part for part in labels if part]
        shot_index = parse_chinese_number(connect_match.group(2))
        target_label = (connect_match.group(3) or "").strip() or (f"第 {shot_index} 镜" if shot_index else "")
        raw_connect: dict[str, Any] = {"type": "connect_nodes", "sourceLabels": labels}
        if shot_index:
            raw_connect["shotIndex"] = shot_index
        if target_label:
            raw_connect["targetLabel"] = target_label
        actions.extend(director_actions.normalize_director_actions([raw_connect])["directorActions"])
        notes.append(f"已建立连线：{'、'.join(labels)} → {target_label}")
        matched_phrase = matched_phrase or "连线"

    if _TIMELINE_RE.search(stripped):
        assemble = bool(re.search(r"全部|送去|送入|推入|一键上轨|上轨", stripped))
        scope = "selected" if "选中" in stripped else "all"
        actions.append({"type": "open_timeline", "assembleCanvas": assemble, "scope": scope})
        actions.append(_switch_view_dict("timeline", "剪辑台"))
        notes.append("已为你打包当前镜片送入剪辑台并切换到剪辑台视图" if assemble else "已为你切换到剪辑台")
        matched_phrase = matched_phrase or "剪辑台"

    if _LAYOUT_RE.search(stripped):
        mode = "grid" if "网格" in stripped else "storyboard" if "故事板" in stripped else "flow"
        actions.append({"type": "auto_layout", "mode": mode, "canvasOperation": "arrangeCanvas"})
        notes.append("已触发画布自动排版")
        matched_phrase = matched_phrase or "排版"

    if _SYNC_RE.search(stripped):
        scope = "assets" if re.search(r"仅资产|只同步资产", stripped) else "shots" if re.search(r"仅分镜|只同步镜头", stripped) else "all"
        actions.append({"type": "sync_to_canvas", "scope": scope})
        notes.append("已触发同步到画布")
        matched_phrase = matched_phrase or "同步画布"

    # 视图切换：仅在未命中剪辑台时判断（与 EUi 的 if/else 分支一致，避免「切到剪辑台」重复推 switch_view）。
    if not any(a["type"] == "open_timeline" for a in actions):
        for pattern, view_id, label in _VIEW_RULES:
            if re.search(pattern, stripped, re.IGNORECASE):
                actions.append(_switch_view_dict(view_id, label))
                view_spec = director_actions.VIEW_REGISTRY[view_id]
                notes.append(f"已打开{view_spec.label}" if view_spec.implemented else view_spec.label + "暂未上线，已列入排期")
                matched_phrase = matched_phrase or label
                break

    if not actions:
        return CommandMatch(action="none")
    return CommandMatch(
        action="director_actions",
        matched=matched_phrase,
        reply="；".join(notes) + "。",
        director_actions=tuple(actions),
    )


# ───────────────────────────────────────────────── 模式读写与热切

def _registry(project_id: str):
    from core.models import ProjectRegistry

    return ProjectRegistry.objects.filter(project_id=project_id).first()


def _meta_of(reg) -> dict:
    return reg.meta if reg is not None and isinstance(reg.meta, dict) else {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_mode(project_id: str) -> str:
    reg = _registry(project_id)
    mode = _meta_of(reg).get(MODE_KEY)
    return mode if mode in MODES else "classic"


def _mode_label(mode: str) -> str:
    return {"classic": "经典分步", "director_master": "总导演全安排"}.get(mode, mode)


def _project_summary(project_id: str) -> dict:
    """只读项目摘要（用于 `handoffNote` 括号内的现状说明与 `projectSummary` 字段）。"""
    preserved = _preserved_stages(project_id)
    routing = _meta_of(_registry(project_id)).get("agent_routing") or {}
    current_stage = routing.get("current_stage") if isinstance(routing, dict) else None
    if preserved:
        summary_text = f"已有有效产物 {len(preserved)} 个阶段（{'、'.join(preserved[:5])}）"
    else:
        summary_text = "项目尚未有阶段产物"
    if current_stage:
        summary_text += f"，当前阶段 {current_stage}"
    return {"summaryText": summary_text, "preservedStages": preserved, "currentStage": current_stage or None}


def handoff_note(target: str, summary_text: str) -> str:
    """`handoffNote` 文案（对齐洋子 `ERi` 原文结构）。"""
    if target == "director_master":
        return (
            f"已接管当前工程（{summary_text}）：与经典分步 100% 共享同一份底层稿件、资产、分镜与画布，零数据丢失。"
            "随时告诉我下一步想推进什么，或随时在顶栏切回经典分步。"
        )
    return f"已切回经典分步流程（{summary_text}）：总导演产出的全部稿件、资产、分镜与画布已完整保存在项目目录中。"


def switch_mode(project_id: str, target: str, note: str | None = None) -> dict:
    """切换 `classic` ⇄ `director_master`。

    **只改模式标记** —— 不写 `Artifact`、不动 `CreativeLock`、不 bump revision、不标 stale。
    """
    if target not in MODES:
        raise DirectorMasterError("invalid_mode", "模式只能是 %s" % " / ".join(MODES))
    reg = _registry(project_id)
    if reg is None:
        raise DirectorMasterError("project_not_registered", "项目未登记，无法切换模式")
    meta = dict(_meta_of(reg))
    previous = meta.get(MODE_KEY) if meta.get(MODE_KEY) in MODES else "classic"
    meta[MODE_KEY] = target
    reg.meta = meta
    reg.save(update_fields=["meta"])
    summary = _project_summary(project_id)
    return {
        "project_id": project_id,
        "mode": target,
        "previousMode": previous,
        "modeLabel": _mode_label(target),
        "projectSummary": summary,
        "handoffNote": note or handoff_note(target, summary["summaryText"]),
        "sharedState": True,
        "stale": False,
        "preservedStages": summary["preservedStages"],
    }


def _preserved_stages(project_id: str) -> list[str]:
    from .revisions import current_stage_artifact, stage_state

    preserved: list[str] = []
    for index in range(1, 10):
        stage = "S%02d" % index
        try:
            artifact = current_stage_artifact(project_id, stage)
            if artifact is None or stage_state(artifact)["stale"]:
                continue
        except Exception:
            continue
        preserved.append(stage)
    return preserved


def read_sandbox(project_id: str) -> dict:
    value = _meta_of(_registry(project_id)).get(SANDBOX_KEY)
    return value if isinstance(value, dict) else {}


def _save_sandbox(project_id: str, sandbox: dict) -> None:
    reg = _registry(project_id)
    if reg is None:
        raise DirectorMasterError("project_not_registered", "项目未登记，无法写入沙箱草稿")
    meta = dict(_meta_of(reg))
    meta[SANDBOX_KEY] = sandbox
    reg.meta = meta
    reg.save(update_fields=["meta"])


def mode_state(project_id: str) -> dict:
    mode = read_mode(project_id)
    return {
        "project_id": project_id,
        "mode": mode,
        "modeLabel": _mode_label(mode),
        "modes": [{"id": item, "label": _mode_label(item)} for item in MODES],
        "views": [
            {
                "id": view.id,
                "label": view.label,
                "implemented": view.implemented,
                "route": view.route,
                "plannedTask": view.plannedTask,
            }
            for view in director_actions.VIEW_REGISTRY.values()
        ],
        "writeTools": list(DIRECTOR_WRITE_TOOLS),
        "sandbox": read_sandbox(project_id),
    }


# ───────────────────────────────────────────────── 4 大内部写工具后端实现

def _validate_stage(value: Any) -> str:
    stage = str(value or "").strip().upper()
    if not re.fullmatch(r"S0[1-9]", stage):
        raise DirectorMasterError("stage_invalid", "stage 必须是 S01–S09 之一")
    return stage


def execute_write_tool(project_id: str, name: str, args: dict) -> dict:
    """执行总导演 4 大内部写工具（`master/tool` 端点的后端）。

    * `save_stage_document` / `upsert_project_assets` / `compile_and_save_shortfilm_plan`
      **只写 `meta["director_sandbox"]` 沙箱草稿**，不碰 `Artifact` / `CreativeLock`；
    * `run_isolated_skill_step` 调用平台既有 `generate_stage_for_api`（真实出稿落新草稿 Artifact，
      出稿不自动锁稿）。
    """
    if name not in DIRECTOR_WRITE_TOOLS:
        raise DirectorMasterError("unknown_write_tool", "工具 %s 不在 4 大写工具内" % name)
    if not isinstance(args, dict):
        raise DirectorMasterError("invalid_tool_args", "args 必须是对象")

    if name == "save_stage_document":
        stage = _validate_stage(args.get("stage"))
        document = args.get("document")
        if not isinstance(document, str) or not document.strip():
            raise DirectorMasterError("document_missing", "document 必须是非空 Markdown 字符串")
        sandbox = dict(read_sandbox(project_id))
        drafts = dict(sandbox.get("stageDrafts") or {})
        drafts[stage] = {"stage": stage, "document": document.strip(), "draft": True, "updatedAt": _now()}
        sandbox["stageDrafts"] = drafts
        sandbox["updatedAt"] = _now()
        _save_sandbox(project_id, sandbox)
        return {"saved": True, "draft": True, "stage": stage, "requiresConfirmation": True, "message": "已保存到总导演沙箱草稿，确认采用后才进入锁稿链。"}

    if name == "upsert_project_assets":
        entries = args.get("entries")
        if not isinstance(entries, list) or not entries:
            raise DirectorMasterError("entries_missing", "entries 必须是非空数组")
        sandbox = dict(read_sandbox(project_id))
        current = [dict(item) for item in (sandbox.get("assetDrafts") or []) if isinstance(item, dict)]
        upserted = 0
        for raw in entries:
            if not isinstance(raw, dict):
                raise DirectorMasterError("entry_invalid", "每条资产必须是对象")
            label = str(raw.get("label") or raw.get("name") or "").strip()
            if not label:
                raise DirectorMasterError("asset_label_missing", "每条资产必须提供 label")
            key_id = str(raw.get("assetId") or raw.get("id") or "").strip()
            target = next(
                (item for item in current if (key_id and item.get("assetId") == key_id) or (not key_id and item.get("label") == label)),
                None,
            )
            cleaned = {key: value for key, value in raw.items() if key != "locked"}
            cleaned["label"] = label
            if key_id:
                cleaned["assetId"] = key_id
            cleaned["draft"] = True
            if target is not None:
                target.update(cleaned)
            else:
                current.append(cleaned)
            upserted += 1
        sandbox["assetDrafts"] = current
        sandbox["updatedAt"] = _now()
        _save_sandbox(project_id, sandbox)
        return {
            "saved": True, "draft": True, "upserted": upserted, "total": len(current),
            "requiresConfirmation": True, "message": "资产索引已写入沙箱草稿，未改动已锁资产清单。",
        }

    if name == "compile_and_save_shortfilm_plan":
        mode = str(args.get("mode") or "full")
        if mode not in ("full", "patch", "clip"):
            raise DirectorMasterError("plan_mode_invalid", "mode 只能是 full / patch / clip")
        plan = args.get("plan")
        if not isinstance(plan, dict):
            raise DirectorMasterError("plan_missing", "plan 必须是对象")
        if re.search(r"@图\s*\d+", json_dumps(plan)):
            raise DirectorMasterError("prewritten_image_ref", "禁止在排镜提示词中预写 @图N，参考图槽位由系统按真实资产分配")
        groups = plan.get("groups")
        if not isinstance(groups, list) or not groups:
            raise DirectorMasterError("plan_groups_missing", "plan.groups 必须是非空数组")

        sandbox = dict(read_sandbox(project_id))
        previous = sandbox.get("productionPlan") if isinstance(sandbox.get("productionPlan"), dict) else None
        if mode == "full":
            saved_plan = {**plan, "draft": True, "mode": "full", "updatedAt": _now()}
        elif mode == "patch":
            target_groups = args.get("targetGroups")
            if not isinstance(target_groups, list) or not target_groups or previous is None:
                raise DirectorMasterError("patch_target_required", "mode=patch 需要已有草稿与非空 targetGroups")
            merged_groups = [dict(item) for item in previous.get("groups", [])]
            if len(groups) != len(target_groups):
                raise DirectorMasterError("patch_count_mismatch", "groups 条数必须与 targetGroups 一致")
            for group_no, new_group in zip(target_groups, groups):
                if not isinstance(group_no, int) or group_no < 1 or group_no > len(merged_groups):
                    raise DirectorMasterError("patch_group_unknown", "组号 %s 超出范围" % group_no)
                merged_groups[group_no - 1] = new_group
            saved_plan = {**previous, "groups": merged_groups, "draft": True, "mode": "patch", "updatedAt": _now()}
        else:
            clip_seconds = args.get("clipSeconds")
            if not isinstance(clip_seconds, (int, float)) or clip_seconds <= 0 or clip_seconds > 120:
                raise DirectorMasterError("clip_seconds_invalid", "mode=clip 需要 1–120 秒的 clipSeconds")
            base = dict(previous or {"groups": groups})
            clips = [item for item in (base.get("clips") or [])]
            clips.append({"clipSeconds": clip_seconds, "groups": groups})
            base["clips"] = clips
            base["draft"] = True
            base["mode"] = "clip"
            base["updatedAt"] = _now()
            saved_plan = base

        sandbox["productionPlan"] = saved_plan
        sandbox["updatedAt"] = _now()
        _save_sandbox(project_id, sandbox)
        return {
            "saved": True, "draft": True, "mode": mode,
            "groups": len(saved_plan.get("groups", [])),
            "requiresConfirmation": True,
        }

    # run_isolated_skill_step：走平台既有出稿链（产出为新草稿 Artifact，不自动锁稿）。
    stage = _validate_stage(args.get("stage"))
    from . import generation

    brief = str(args.get("brief") or "").strip()
    instruction = str(args.get("instruction") or "").strip()
    if not brief and not instruction:
        raise DirectorMasterError("brief_or_instruction_required", "run_isolated_skill_step 需要 brief 或 instruction")
    outcome = generation.generate_stage_for_api(
        project_id=project_id,
        stage_id=stage,
        brief=brief or instruction[:200],
        instruction=instruction,
    )
    details = outcome.as_dict() if hasattr(outcome, "as_dict") else dict(outcome)
    return {"saved": True, "draft": True, "requiresConfirmation": True, "result": details}


def json_dumps(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)
