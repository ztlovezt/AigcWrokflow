"""P3-03：三档合作档位与工作模式 —— 状态机、档位规则与锁稿边界。

== 冻结口径 ==

`docs/contract/P3-FREEZE.md` §2（D-03-1 … D-03-11、F3-1 … F3-6）。

== 取证来源（本模块的档位定义**全部**来自安装版实测，不是推测）==

`docs/contract/P3-FREEZE.md` §5.4.1：

* `E-Y4-01` 键名与标签：`beginner`/`advanced`/`expert` + 「新手 · 快速出片」
  「进阶 · 一起打磨」「高手 · 自由掌镜」；
* `E-Y4-02` 三档 `guidance` 全文（行为规则）；
* `E-Y4-03` 存储位置：`state.settings.mode`，默认 `beginner`；
* `E-Y4-04` 合作方式权威规则（`cooperationModes.md`）；
* `E-Y4-05` 用户手册可见口径；
* `E-Y5-01`/`E-Y5-02` 自由模式：内部键 `free`/`guided`/`quick`，**不走九阶段门禁**，
  **原项目文件与确认稿保留**，上传包「**含可执行代码或疑似密钥会隔离，不能直接运行**」。

== 证据优先与冲突 ==

`E-CONFLICT-01`：**已结案**（2026-12-13，依据洋子安装包权威规则
`yokoSkills/ai-film-router/references/cooperationModes.md`）。
手册称「进阶会展示关键选项」，安装版权威规则称「**不默认先列选项再停下来等选择**」——
实测原文为进阶「不默认先列选项再停下来等选择」，且 `film-knowledge-bridge` 的
A/B/C 是**知识库检索**的可选选择、不是剧情方案选项 ⇒ **手册口径是简化/误读**。
裁决：**按安装版权威规则**；本模块 `asks_only_blocking=True` **维持不变**。
（2026-12-13 复核：洋子 `cooperationModes.md` 三档全文 + `stage-entry-and-paths.md` 第 22–26 行；
方案见 `docs/planning/2026-12-12_平台侧多轮Agent化_优化执行方案_v1.0.md` §1.5。）

== 未确认项（**不伪写已签**）==

**D-03-9**（提问/选项的**具体文案**）与 **D-03-10**（上传**失败文案**）**未取得**运行时证据。
本模块因此把它们做成**可替换槽位**：`question_slot` / `failure_slot` 默认为 `None`，
调用方**不得**用推测文案填充（F3-3）。槽位存在 ≠ 文案已定。

== 锁稿边界（F3-4）==

切档**必须**经 P3-02 的公共接口检查锁稿状态，**不得**在 collab 模块内另建锁/解锁：
本模块只**读** `revisions.stage_state` / `find_current_lock`，
**不写** `CreativeLock`（采用面仍归 P2-06）。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from .revisions import current_stage_artifact, stage_state

logger = logging.getLogger(__name__)

#: 三档键名（`E-Y4-01`/`E-Y4-03` 实测）。
COOPERATION_MODES = ("beginner", "advanced", "expert")
#: 工作模式键名（`E-Y5-02` 实测；`quick` 归入引导流程）。
WORKFLOW_MODES = ("guided", "quick", "free")
#: 默认档位（`E-Y4-03` 实测：`settings.mode ?? 'beginner'`）。
DEFAULT_COOPERATION_MODE = "beginner"


class CollabError(Exception):
    """档位/模式状态机错误（fail-closed）。"""


@dataclass(frozen=True)
class CooperationProfile:
    """一档合作档位的规则（**取值全部来自安装版实测**）。"""

    mode: str
    label: str
    description: str
    guidance: str
    #: 只询问**真正阻塞**当前目标的问题（`E-Y4-02`：新手/进阶均如此）。
    asks_only_blocking: bool
    #: 是否堆多套菜单（`E-Y4-02`：新手「**不堆多套菜单**」；进阶「不默认先列选项」）。
    stacks_menu: bool
    #: 是否锁定阶段（`E-Y4-02`/`E-Y4-04`：**高手不锁阶段**）。
    locks_stages: bool
    #: 是否允许跳步/返回/跨阶段试写（`E-Y4-02`：进阶与高手允许）。
    can_skip_stages: bool
    #: 是否允许「先试后定」（`E-Y4-02`：进阶与高手）。
    can_trial_write: bool
    #: 是否允许跨阶段产物只进沙箱草稿（`E-Y4-02`/`E-Y4-04`：进阶与高手可试写）。
    sandbox_drafts_only: bool
    #: 三档共同边界（`E-Y4-04`）：**都不能替作者采用新版**。
    needs_author_adoption: bool = True


#: 三档规则表（`E-Y4-01` + `E-Y4-02` 的实测取值）。
_PROFILES: dict[str, CooperationProfile] = {
    "beginner": CooperationProfile(
        mode="beginner",
        label="新手 · 快速出片",
        description="八步制作，采用剧本后直接进入图像资产。已确认稿可返回修改。",
        guidance=(
            "新手模式：给一个推荐做法和下一步，少问关键问题，不堆多套菜单。"
            "05采用后直接进入07图像资产，不引导到06压力测试。"
            "确认后保护已采用稿；普通聊天和查看不改稿，点“修改本阶段”或明确说修改时立即开启修改，"
            "不要求重复授权。默认沿确认稿推进；作者明确要求返回、跳步或先试写时照做，"
            "缺少材料只问真正阻塞当前目标的一项，其余标待定，能先做的先完成。"
        ),
        asks_only_blocking=True,
        stacks_menu=False,
        locks_stages=True,
        can_skip_stages=False,
        can_trial_write=True,      # 明确要求试写时可试写，但不默认
        sandbox_drafts_only=True,
    ),
    "advanced": CooperationProfile(
        mode="advanced",
        label="进阶 · 一起打磨",
        description="可跳步试写；确认稿保护，明确修改就解锁，新稿另存。",
        guidance=(
            "进阶模式：确认后同样保护已采用稿；点修改或直接要求修改即可解锁，新稿另存，"
            "普通聊天不触发重写。按作者当前目标组织工作，允许先写后定、跨阶段试写、局部修改和返回，"
            "不要求按01至09顺序或先确认全部前序。现有草稿、片段和作者指定资料可作为试写依据，"
            "明确哪些尚未确认、哪些是假设；先给可用内容，只询问真正阻塞的问题，"
            "不默认先列选项再停下来等选择。"
        ),
        asks_only_blocking=True,
        stacks_menu=False,
        locks_stages=True,
        can_skip_stages=True,
        can_trial_write=True,
        sandbox_drafts_only=True,
    ),
    "expert": CooperationProfile(
        mode="expert",
        label="高手 · 自由掌镜",
        description="自由切换与试写，不锁阶段；旧稿保留，采用新版才更新依据。",
        guidance=(
            "高手允许自由切换、先试后定和随时返回，不锁定阶段；仍保留旧稿、修改另存，"
            "采用新版才更新正式依据。保留作者拍法与既有专业方案，优先直接完成指定修改，"
            "简短说明必要取舍；不重复入门教程或强制给候选菜单。"
            "未明确的内容可标假设试写，不把假设伪装为已确认事实。"
        ),
        asks_only_blocking=True,
        stacks_menu=False,
        locks_stages=False,        # E-Y4-02/E-Y4-04：高手不锁阶段
        can_skip_stages=True,
        can_trial_write=True,
        sandbox_drafts_only=True,
    ),
}


def get_profile(mode: str) -> CooperationProfile:
    """取档位规则 —— **fail-closed**：未知档位直接拒绝，不回退到默认档。"""
    key = (mode or "").strip()
    if key not in _PROFILES:
        raise CollabError("未知合作档位：%r（合法：%s）" % (mode, ", ".join(COOPERATION_MODES)))
    return _PROFILES[key]


#: **三档共同保留的边界**（`E-Y4-04`；洋子 `cooperationModes.md`「始终保留的边界」）。
#:
#: 这五条**不随档位变** —— 无论新手/进阶/高手都必须守住。
#: 文案取安装版权威规则的**公开行为口径**（非专有正文复制）。
ALWAYS_BOUNDARIES = (
    "1. 试写与正式采用分开：未确认的材料只能作试写依据（须列清来源版本、未定项与假设），"
    "不得把它写成已确认事实。",
    "2. 导航与改稿分开：进入或返回某个阶段，不等于确认、作废、回滚或覆盖已采用稿。",
    "3. 确认是作者意图，不是固定口令：新产生的稿件不自动确认，不得替作者采用新版。",
    "4. 方法按需选：一次只处理当前目标，不要把用不上的方法全部写进产物。",
    "5. 授权不膨胀：不得编造「已读取」「已命中」「已采用」；不得超出当前任务自行读取外部资料或执行额外生成。",
)


def behavior_block(mode: str) -> str:
    """按协作档位生成**行为段**（P3：让档位真正随动）。

    * 取档位文案 = `CooperationProfile.guidance`（**已经是**安装版权威规则的压缩版，
      不另写一套 —— 两处文案必然漂移）。
    * 附 **5 条共同边界**（`ALWAYS_BOUNDARIES`）。
    * **未知档位 fail-closed**（复用 `get_profile`），不回退默认档。

    ⚠️ **缺省不注入**：调用方在项目**从未显式切过档位**时不要调本函数，
    以保证提示词**逐字不变**（方案 §3.3 D1：缺省档位行为逐字不变 ⇒ 回归安全）。
    """
    profile = get_profile(mode)
    return (
        "【协作档位：%s】\n%s\n"
        "【始终保留的边界】\n%s"
        % (profile.label, profile.guidance, "\n".join(ALWAYS_BOUNDARIES))
    )


#: **D-03-9 提问文案（2026-12-07 运行时取证定稿）** —— 取自安装版
#: `yokoSkills/ai-film-router/references/screenplay-intake.md` 与
#: `stage-entry-and-paths.md` 的**公开行为口径**（非专有正文复制）。
#: 核心规则：只在**真正影响制作**的缺口处暂停；一次只问**一项**；
#: 不确定的可标「暂定」；不要求重复批准已确认的同一事实。
QUESTION_COPY = {
    "only_ask_real_gap": "只询问真正影响制作的缺口，不因填菜单硬问",
    "one_at_a_time": "一次只问一项，不堆多套问卷",
    "tentative_ok": "不确定的可标为「暂定」，让作者在第一版成果上修改",
    "no_repeat_approval": "不要求用户重复批准已确认的同一事实",
    "confirm_before_adopt": "每道先保存草稿，作者确认后才成为下游权威",
}


def question_copy() -> dict[str, str]:
    """D-03-9 提问文案槽位 —— **已取证定稿**（2026-12-07）。"""
    return dict(QUESTION_COPY)


#: **D-03-10 上传失败文案（2026-12-07 运行时取证定稿）** —— 取自安装版
#: 用户手册「自由模式和工作流」节：「含可执行代码或疑似密钥的上传包**会隔离，
#: 不能直接运行**」。文案为**公开可见口径**。
FAILURE_COPY = {
    "isolated_executable": "上传包含可执行代码或疑似密钥，已隔离，不能直接运行",
    "parse_only": "上传内容仅解析登记，不执行、不扩大工具白名单",
}


def failure_copy() -> dict[str, str]:
    """D-03-10 失败文案槽位 —— **已取证定稿**（2026-12-07）。"""
    return dict(FAILURE_COPY)


@dataclass(frozen=True)
class AskPolicy:
    """提问策略（D-03-1/D-03-2 的落地）。"""

    #: 一次最多问**几项**（安装版口径：只问真正阻塞当前目标的一项）。
    max_questions: int
    #: 堆多套菜单？安装版权威口径为**否**。
    stack_menu: bool
    #: 提问**文案槽位** —— **2026-12-07 已运行时取证定稿**（D-03-9）。
    question_slot: str | None = "resolved"
    #: 未阻塞时是否**先给可用内容**（安装版口径：是）。
    give_usable_content_first: bool = True

    @property
    def question_slot_resolved(self) -> bool:
        return self.question_slot is not None


def ask_policy(mode: str) -> AskPolicy:
    """按档位给出提问策略。"""
    profile = get_profile(mode)
    return AskPolicy(
        max_questions=1,
        stack_menu=profile.stacks_menu,
        question_slot="resolved",          # D-03-9：已取证定稿
        give_usable_content_first=True,
    )


@dataclass(frozen=True)
class WorkflowProfile:
    """工作模式规则（`E-Y5-01`/`E-Y5-02` 实测）。"""

    mode: str
    label: str
    #: 是否走九阶段门禁与自动推进（**自由模式否**）。
    uses_stage_gate: bool
    #: 是否保留原项目文件与确认稿（**三模式均为是** —— `E-Y5-01`）。
    keeps_project_artifacts: bool
    #: 是否可挂载已选分支正文（`E-Y5-01`）。
    allows_branch_mount: bool


_WORKFLOWS: dict[str, WorkflowProfile] = {
    "guided": WorkflowProfile(
        mode="guided", label="九阶段 · 引导创作",
        uses_stage_gate=True, keeps_project_artifacts=True, allows_branch_mount=True,
    ),
    "quick": WorkflowProfile(
        mode="quick", label="九阶段 · 引导创作（快速）",
        uses_stage_gate=True, keeps_project_artifacts=True, allows_branch_mount=True,
    ),
    "free": WorkflowProfile(
        mode="free", label="自由模式 · 自己的工作流",
        # E-Y5-01：直接聊天，不走九阶段门禁和自动推进
        uses_stage_gate=False, keeps_project_artifacts=True, allows_branch_mount=True,
    ),
}


def get_workflow(mode: str) -> WorkflowProfile:
    """取工作模式规则 —— fail-closed。"""
    key = (mode or "").strip()
    if key not in _WORKFLOWS:
        raise CollabError("未知工作模式：%r（合法：%s）" % (mode, ", ".join(WORKFLOW_MODES)))
    return _WORKFLOWS[key]


# ────────────────────────────────────────────────────────────── 切档

@dataclass(frozen=True)
class ModeSwitch:
    """切档结果（**只描述已发生的状态变化**，不含推测）。"""

    from_mode: str
    to_mode: str
    #: 切档**不改写确认稿**：受影响阶段的当前产物**原样保留**。
    preserved_stages: list[str] = field(default_factory=list)
    #: 切档**不产生** stale（F2-1：stale 唯一触发源是上游新 revision）。
    stale_triggered: bool = False
    #: 已保存的档位**不被重问**（`E-Y4-04`）。
    reasks_saved_mode: bool = False
    #: 需要负责人签字的新增边界（`D-03-5b`）—— **2026-12-07 负责人已签字**，
    #: 现为既定行为；保留字段以记录「曾待签」的历史。
    pending_owner_signoff: list[str] = field(default_factory=list)
    #: 文案槽位是否已定稿（`D-03-9`/`D-03-10`）。
    copy_slots_resolved: bool = False
    #: **D-03-5b（已签）**：跨阶段试写产物只进沙箱草稿（SandboxDraft），不进正式版本链。
    cross_stage_goes_sandbox: bool = True


def switch_cooperation_mode(current_mode: str, target_mode: str, *,
                            project_id: str | None = None,
                            stages_with_artifacts: list[str] | None = None,
                            owner_signed: bool = True) -> ModeSwitch:
    """切档 —— **不改写确认稿**、**不重问**、**不产生 stale**（`E-Y4-04`）。

    * 锁稿状态**只读**（经 P3-02 的 `current_stage_artifact` / `stage_state`），
      **不写** `CreativeLock`（采用面归 P2-06，F3-4）；
    * **D-03-5b（2026-12-07 负责人已签字，既定行为）**：切档**不得默认继承锁稿**、
      跨阶段试写产物只进沙箱草稿（`cross_stage_goes_sandbox=True`）。
    """
    source = get_profile(current_mode)
    target = get_profile(target_mode)
    if source.mode == target.mode:
        raise CollabError("切档目标与当前档位相同：%s" % target.mode)

    preserved: list[str] = []
    if project_id and stages_with_artifacts:
        for stage in stages_with_artifacts:
            artifact = current_stage_artifact(project_id, stage)
            if artifact is None:
                continue
            state = stage_state(artifact)
            if state["stale"]:
                # 已有 stale 是**上游改稿**造成的，切档**不得**改变它（F2-1）。
                continue
            preserved.append(stage)

    return ModeSwitch(
        from_mode=source.mode,
        to_mode=target.mode,
        preserved_stages=preserved,
        stale_triggered=False,
        reasks_saved_mode=False,
        pending_owner_signoff=[],
        copy_slots_resolved=False,
        cross_stage_goes_sandbox=True,
    )


# ────────────────────────────────────────────────────────────── 自由模式

@dataclass(frozen=True)
class UploadPolicy:
    """自由模式上传策略（`E-Y5-01` 实测）。"""

    #: 是否只解析不执行（安装版：含可执行代码或疑似密钥的上传包**会隔离，不能直接运行**）。
    parse_only: bool
    #: 是否隔离含可执行代码/疑似密钥的包。
    isolate_executable_or_secret: bool
    #: 是否扩大工具白名单（**否** —— 授权不膨胀，`E-Y4-04` 边界 5）。
    expands_tool_allowlist: bool
    #: **失败文案槽位** —— **2026-12-07 已运行时取证定稿**（D-03-10）。
    failure_slot: str | None = "resolved"


def upload_policy() -> UploadPolicy:
    """自由模式上传策略。

    **范围纪律**：完整的自定义技能上传与安全执行属 **P5-04**，本模块只提供
    **档位侧的口径**，**不实现**上传执行路径。
    """
    return UploadPolicy(
        parse_only=True,
        isolate_executable_or_secret=True,
        expands_tool_allowlist=False,
        failure_slot="resolved",          # D-03-10：已取证定稿
    )


def collab_snapshot(mode: str, workflow_mode: str) -> dict[str, Any]:
    """档位 + 模式的**只读快照**（供 P3-09 渲染，**不推算完成态**）。"""
    profile = get_profile(mode)
    workflow = get_workflow(workflow_mode)
    policy = ask_policy(mode)
    return {
        "cooperation_mode": profile.mode,
        "cooperation_label": profile.label,
        "cooperation_description": profile.description,
        "guidance": profile.guidance,
        "asks_only_blocking": profile.asks_only_blocking,
        "stacks_menu": profile.stacks_menu,
        "locks_stages": profile.locks_stages,
        "can_skip_stages": profile.can_skip_stages,
        "can_trial_write": profile.can_trial_write,
        "needs_author_adoption": profile.needs_author_adoption,
        "workflow_mode": workflow.mode,
        "workflow_label": workflow.label,
        "uses_stage_gate": workflow.uses_stage_gate,
        "keeps_project_artifacts": workflow.keeps_project_artifacts,
        "max_questions": policy.max_questions,
        "question_slot_resolved": policy.question_slot_resolved,
        "question_copy": question_copy(),
        "failure_copy": failure_copy(),
        "copy_slots_resolved": policy.question_slot_resolved
        and upload_policy().failure_slot is not None,
    }
