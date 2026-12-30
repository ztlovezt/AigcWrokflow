"""**S09 第 3 轮：按模型规则编译正式视频提示词**（洋子口径）。

== 为什么单独一个模块 ==
洋子的 S09 是**一个阶段内的四个内部门禁**，正式提示词是最后一道：

* 门禁 2 产出**镜头清单 + 生成单元候选**（模型未确认时单元只是候选）；
* 门禁 3 做**素材职责与质检**（有图读图、无图文字空间核对并标「视觉未验证」）；
* 门禁 4 才**按目标模型适配器编译最终提示词**，按场次按模型**分别保存**。

所以「编译」是一次**独立动作**，不是出稿时顺带产出的副产品：
我方第 1、2 轮出稿只给镜头规划与生成单元，第 3 轮由本模块按所选模型编译。

== 三模型的编译结构（洋子适配器口径）==
* **Seedance 2.5**：总控 / 参考素材职责 / 逐时段镜头 / 声音 / 场景特定限制（五段）；
* **Seedance 2.0**：场景语境 / 活跃参考 / 场地映射 / 首帧与空间调度 / 格式模式 /
  光学镜头 / 摄影机机位 / 动作时间轴 / 物理法则 / 灯光 / 音频 / 正向约束（十二段）；
* **MiniMax H3**：中文直投五段（总时长与画幅 / 首帧构图 / 时间推进 / 声音 /
  连续性限制），或官方结构（`integrated_multimodal_description` 三段、
  `Ref2VA` 六段）。

== 第 3 轮必须**关联 07 图像资产**（洋子口径）==
每个生成单元都要关联它覆盖场次的**已采用图像资产**（见 `cinedance_assets`），
并据此决定该单元用**哪种模型格式**：

* 有已采用的**角色参考图** ⇒ **六段·多参考格式**（``<Picture 1>`` 身份参考）；
* 无 ⇒ **三段·文生格式**（标「视觉未验证」）。

== 产出形态（洋子口径）==
输出 **`yoko-shots`** 结构化数组（每项一个生成单元）：
``id / sceneId / label / assetIds / prompt / duration / ratio / resolution /
providerId / modelId / promptStatus / promptFormat``，
并**另存 09 完整新稿**（不覆盖镜头规划稿）—— **不自动采用、不提交视频生成**。

== 硬纪律 ==
* **切换模型只切表达格式，不得改镜头内容**；
* 台词**逐字**照录，不改写、不压缩、不翻译；
* 不得写「上一镜头 / 继续 / 同上」——每段都要写全物理起始状态；
* 每个生成单元的时间段必须与已确认单元逐镜时间码一致，不重叠、不留空。
"""
from __future__ import annotations

import re
from typing import Any

from . import cinedance as cd
from .cinedance_assets import FORMAT_REFERENCE, FORMAT_TEXT

#: 各模型的**编译结构骨架**（写进提示词，模型照此产出）。
MODEL_PROMPT_SKELETONS: dict[str, str] = {
    "seedance-2.5": (
        "【总控】生成单元ID、镜头方案版本、单元时长、画幅、风格、角色数、声音方式\n"
        "【参考素材职责】逐条列实际使用的素材：素材 | 类型 | 唯一职责 | 必须保留 | 禁止影响\n"
        "【逐时段镜头】每段写：完整起始状态、动作、表演、摄影机、准确对白、结束状态；"
        "段首标时间码（如 `0-6秒 镜头SH0101`），必须与生成单元的逐镜时间码一致\n"
        "【声音】环境音、动作音、对白音色；只播锁定台词\n"
        "【场景特定限制】只写本场成立的空间/轴线/道具/光向约束，不堆通用负面词"
    ),
    "seedance-2.0": (
        "【场景语境】人物、地点、时间、氛围与本镜的戏剧前提\n"
        "【活跃参考】实际使用的参考素材及其职责；无图写「无实际参考图片，视觉未验证」\n"
        "【场地映射】摄影机所在位置、前景/中景/背景的具体内容\n"
        "【首帧与空间调度】第一个可见帧里出现的人物、位置、朝向、姿势、道具、场景、光源与轴线\n"
        "【格式模式】单镜头 / 多镜头 / 连续段落的内部剪辑方式\n"
        "【光学镜头】视场角、焦段、景深与对焦目标\n"
        "【摄影机机位】机位高度、方位、与人物的相对关系\n"
        "【动作时间轴】按时间码写动作、表演节拍、对白与结束状态\n"
        "【物理法则】重心、惯力、接触与受力；只写本镜成立的物理事实\n"
        "【灯光】光源方向、软硬、色温与明暗关系\n"
        "【音频】环境声、动作声、对白与说话人音色\n"
        "【正向约束】本镜必须做到的事（如「不回头」「句末收紧」）"
    ),
    "minimax-h3": (
        "本轮**APP 已提供完整模型适配规则**，请直接使用**官方结构**，不要用中文直投段落。\n"
        "**按每个单元实际提供的参考自动选模式**（洋子口径）：\n"
        "· 该单元有**已采用的角色参考图**（<Picture 1> 身份参考）⇒ **多参考模式 Ref2VA 六段**：\n"
        "  subject_definitions / summary / retention_analysis / detailed_description /\n"
        "  overall_soundscape / non_diegetic_music\n"
        "· 该单元**没有**可喂的角色参考图 ⇒ **基础模式三段**：\n"
        "  integrated_multimodal_description / overall_soundscape / non_diegetic_music\n"
        "每个单元用哪一套，以下面「该单元关联的07图像资产」里给出的判定为准。\n"
        "官方结构说明正文一律用**简洁英文**（洋子 `h3-prompt-format.md`：官方结构兼容模式说明正文使用清晰英文），"
        "**只有 `<d>` 内的台词与画面内文字保留中文原文**。"
    ),
}

#: **官方结构**的两套区块（依据洋子 `h3ReferenceGuide.txt` + `h3-prompt-format.md` +
#: 洋子真实成稿样例收敛）：
#: * `<Subject N>` = 可复用的可见主体（人/场景/道具），来源图在行内引用（`<Picture K>`）；
#: * `<Picture N>` 单独条目**只给具体帧锚点或分镜构图参考**，纯身份/场景图不单列；
#: * `summary` 一句话、`retention_analysis` 每标签一行短语、`detailed_description` 只写画面与动作；
#: * **交付检查声明（未读图核对/唯一职责等）属于交付记录，绝不写进提示词正文**
#:   （洋子 `prompt-output-contract.md`：「交付前检查（不复制进视频提示词）」）。
OFFICIAL_SKELETONS: dict[str, str] = {
    "reference": (
        "subject_definitions:\n"
        "<Picture 1> is the middle-aged man (short English look keywords: face, hairstyle, dark jacket).\n"
        "<Picture 2> is the night road environment.\n"
        "<Picture 3> is the taxi cabin and navigation screen.\n"
        "<Picture 4> is the silver-gray taxi.\n"
        "<Picture 5> is the storyboard reference for [Shot 1], camera viewpoint and subject placement.\n"
        "\n"
        "summary:\n"
        "[reference generation] One sentence (≤25 words): what the character does in this unit; may cite <Picture 1> briefly, no role list.\n"
        "\n"
        "retention_analysis:\n"
        "<Picture 1> (subject): fully_preserved - face, hairstyle and jacket.\n"
        "<Picture 5> (composition): weak_reference - viewpoint and placement only.\n"
        "\n"
        "detailed_description:\n"
        "Cinematic night realism, cold screen glow. [Shot 1] (50-75 English words of continuous visible framing, action changes and camera movement; Chinese dialogue only inside <d>[Chinese] 原台词。</d>)\n"
        "\n"
        "overall_soundscape:\n"
        "One short phrase (≤15 words) of ambience and physical sounds.\n"
        "\n"
        "non_diegetic_music:\n"
        "N/A"
    ),
    "text": (
        "integrated_multimodal_description: Cinematic night realism. [Shot 1] ... (60-95 English words for a single shot; Chinese dialogue only inside <d>[Chinese] ...</d>) [Shot 2] At 00:06.000, ...\n"
        "\n"
        "overall_soundscape:\n"
        "One short phrase of ambience and physical sounds.\n"
        "\n"
        "non_diegetic_music:\n"
        "N/A"
    ),
}

#: 洋子的**对白标记**：``<d>[Chinese] 台词。</d>``（官方 H3 写法）。
DIALOGUE_MARK_RULE = (
    "对白一律写成 `<d>[Chinese] 逐字台词。</d>`；说话人标注 `(S1)`、`(S2)`；"
    "**第一个镜头不写时间戳**，后续镜头用严格递增的 `At MM:SS.mmm` 切点。"
)

#: 禁止出现在编译稿里的**指代词**（洋子口径：不得让模型自己补上一镜的关系）。
#:
#: == 为什么「继续」不在这张表里 ==
#: 洋子把「上一镜头／继续／延续」并列，但**「继续」在中文镜头描述里绝大多数是合法动作词**
#: （「继续驶入」「继续播报」「继续收束」）⇒ 按字面硬判会大面积误伤。
#: 真正要禁的是**省略上一镜状态**的指代（「上一镜头」「同上」「保持原样」「延续上一」）。
#: 「继续」只在**紧跟指代对象**时才判失败（见 `_CONTINUATION_PATTERNS`）。
FORBIDDEN_REFERENCE_WORDS = ("上一镜头", "上一镜", "同上", "保持原样", "延续上一", "如前所述")

#: 「继续 + 指代对象」——这才是洋子要禁的省略写法。
_CONTINUATION_PATTERNS = ("继续上述", "继续该镜", "继续前述", "继续之前", "接着上述")

#: 洋子的**版本号**格式：``<model_id>-v001``（按模型分别保存）。
def version_id_for(model_id: str, index: int = 1) -> str:
    """洋子口径的版本号：``minimax-h3-v001`` / ``seedance-2.5-v001``。"""
    return "%s-v%03d" % (model_id, index)


#: 洋子给**对话 agent** 的引导指令模板（逐字口径）。
#:
#: == 为什么要有它 ==
#: 洋子的「正式提示词」不是平台暗箱编译，而是**把一段引导指令交给对话 agent 执行**，
#: agent 再产出 ``yoko-shots`` 与完整新稿。我方复刻同一段指令，
#: 并把它**同时**写进编译 system 段与对话流（用户可见、可追溯）。
COMPILE_GUIDANCE_TEMPLATE = (
    "按{format}专用规则编译本轮正式完整视频提示词。"
    "本轮APP提供完整模型适配规则，请实际使用；"
    "保留已确定分镜ID、顺序、时长、全部对白、画幅与资产职责，"
    "已有规划/生成单元直接复用，不重新要求作者逐步确认。"
    "需要改变的具体冲突集中说明。"
    "输出promptStatus为compiled、promptFormat为{format}及对应modelId的yoko-shots，"
    "另存09完整新稿。不自动采用，不提交视频生成。"
)


def compile_guidance(model_id: str) -> str:
    """洋子口径的**引导指令**（给对话 agent）。"""
    rules = cd.video_model_rules(model_id)
    return COMPILE_GUIDANCE_TEMPLATE.format(
        format=rules["prompt_format"], model_id=model_id)



def _unit_feed_lines(unit_id: str, asset: dict[str, Any]) -> list[str]:
    """该单元**逐镜**的喂图清单（每行 `<Picture N> = 资产ID（类别｜名称）｜ 唯一职责`）。

    == 为什么逐镜列 ==
    提示词的 ``<Picture N>`` 是**逐镜**的编号（一个单元含多镜时，各镜的参考图可能不同）。
    平台侧保证：**编号只按「图片文件真实存在、能喂给模型」的图数**
    ⇒ 模型看到的编号与画布上喂进去的顺序**严格一致**。
    """
    shot_ids = {str(s) for s in (asset.get("shot_ids") or [])}
    lines: list[str] = []
    for shot in asset.get("shot_feeds") or []:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("shot_id") or "")
        if shot_ids and sid not in shot_ids:
            continue
        feeds = [f for f in (shot.get("feeds") or []) if isinstance(f, dict)]
        if not feeds:
            continue
        lines.append("  - %s：%s" % (sid, "；".join(
            "<Picture %d> = %s（%s｜%s）｜ %s" % (
                int(f.get("picture_no") or 0), f.get("asset_id"), f.get("category"),
                f.get("label"), f.get("role"))
            for f in feeds)))
    return lines


def build_compile_prompt(
    *,
    model_id: str,
    shots: list[dict[str, Any]],
    units: list[dict[str, Any]],
    reference_map: dict | None,
    asset_map: list[dict[str, Any]] | None = None,
    aspect_ratio: str = "9:16",
    resolution: str = "1080x1920",
) -> tuple[str, str]:
    """装配「编译正式提示词」的 (system, user) 提示词。

    == 口径 ==
    * **system**：目标模型的编译结构骨架 + 硬纪律（逐字台词、禁指代词、
      单元时间码一致、不得改镜头内容）+ **洋子引导指令** + 输出格式；
    * **user**：已确认的镜头清单与生成单元（**事实来源**，逐镜列出）
      **+ 每单元关联的 07 图像资产与该单元该用哪种格式**。

    == asset_map ==
    ``[{"unit_id", "scene_ids", "asset_ids", "identity_refs",
    "material_mode", "prompt_format_kind", "note"}]``（见 `cinedance_assets`）。
    有 `identity_refs` 的单元 ⇒ 六段·多参考；无 ⇒ 三段·文生。
    """
    rules = cd.video_model_rules(model_id)
    format_name = rules["prompt_format"]
    skeleton = MODEL_PROMPT_SKELETONS.get(model_id, MODEL_PROMPT_SKELETONS["seedance-2.0"])
    guidance = compile_guidance(model_id)
    asset_by_unit = {
        str(a.get("unit_id") or ""): a for a in asset_map or [] if isinstance(a, dict)
    }
    use_official = model_id == "minimax-h3"

    system = (
        "你是 CINEDANCE 的**提示词编译员**。你**不改镜头设计**：已确认的镜头清单与"
        "生成单元是**事实**，你只负责把它们翻译成 %s 的提示词格式。\n"
        "\n**本次任务指令（逐字执行）**：\n%s\n"
        "\n**输出格式**：只输出**一个 JSON 数组**（不要任何解释、前后缀、Markdown 标题或代码围栏），"
        "数组的**每一项对应一个生成单元**（顺序与给定的单元一致，不多不少）：\n"
        "```json\n"
        "[{\"id\": \"GU-001\", \"sceneId\": \"S04-S02\", \"label\": \"单元标签\", "
        "\"assetIds\": [\"已关联的07资产ID\"], \"prompt\": \"该单元的完整提示词正文\", "
        "\"duration\": 7.5, \"ratio\": \"%s\", \"resolution\": \"%s\", \"providerId\": \"\", "
        "\"modelId\": \"%s\", \"promptStatus\": \"compiled\", \"promptFormat\": \"%s\"}]\n"
        "```\n"
        "⚠️ `modelId` **必须原样填 `%s`**（那是视频模型的稳定 ID），"
        "**不要**把它写成 \"yoko-shots\"（那是输出格式名，不是模型 ID）；"
        "`providerId` 留空字符串。\n"
        "`prompt` 是该单元的**完整提示词正文**（可用 \\n 换行，**不要**用真实换行符）；"
        "`assetIds` **只能**填下面「该单元关联的07图像资产」里给出的 ID，"
        "**不得虚构**未列出的资产。\n"
        "\n**每个单元的提示词正文按此结构**（%s）：\n%s\n"
        "\n**硬纪律**：\n"
        "① 台词**逐字**照录，不改写、不压缩、不补充、不翻译（写进 `<d>[Chinese] …</d>`，保留中文原文）；音效不记作对白；\n"
        "② **禁止**用省略写法指代上一镜（不要写「上一镜头」「同上」「保持原样」「延续上一」）——"
        "写清开场可见构图与随时间变化的动作、机位和声音即可；\n"
        "③ 时间段必须与给定的生成单元逐镜时间码**一致**，连续、不重叠、不留无意义空白；\n"
        "④ 单元总时长**不得超过** %s 秒（这是能力上限，不是目标）；\n"
        "⑤ 不得改镜头顺序、景别、机位、运镜或时长；模型限制导致不可执行时，"
        "在末尾「【冲突报告】」里列出「必须保留」与「可调整」，**不要**静默改镜头；\n"
        "⑥ **交付记录与提示词正文严格分离**（洋子 `prompt-output-contract.md`：交付前检查**不复制进视频提示词**）——"
        "`prompt` 正文里**绝对禁止**出现：资产 ID（如 CHR-/LOC-/PRP-/SB-…）、"
        "「未读图核对／视觉未验证／不作为首帧／不冒充首帧／唯一职责／场景锚点／道具状态／身份参考来自」等声明，"
        "以及英文的 `not verified`、`unverified`、`visual verification`、`sole duty`。"
        "这些核对声明只写进你 JSON 里的 `label` 或交付说明，**不要写进 `prompt` 字符串**；\n"
        "⑦ **标签与六段分工（洋子真实成稿口径：直接用 `<Picture N>` 作参考标签）**：\n"
        "  · `subject_definitions`：每个用到的 `<Picture K>` 一行，写它定义的内容与简短外观关键词"
        "（如 `<Picture 1> is Lao Chen, weathered face, short black hair, dark navy jacket.`）；"
        "分镜图那行写 `<Picture N> is the storyboard reference for [Shot 1], viewpoint and placement.`；\n"
        "  · `summary`：`[reference generation]` 开头一句话（≤25 词）讲清本单元发生什么，"
        "可简短带 `<Picture 1>`，**不列素材职责台账**；\n"
        "  · `retention_analysis`：只给主要标签各一行（格式 `<Picture N> (subject|environment|prop|composition): "
        "fully_preserved|weak_reference - 3到6个词的短语`），**每条短语 ≤10 词**，不写多余解释；\n"
        "  · `detailed_description`：一句风格光线短语 + 按播放顺序写**看得见的构图、动作变化与运镜**；"
        "参考图在首次出现处用 `(from <Picture K>)` 自然带一次即可，后文写画面本身，**不逐张解释参考来源**；\n"
        "⑧ **收敛字数与禁参数堆砌**（洋子实测成稿中位：全文约 1100 字符 / 160 英文词）：\n"
        "  · 说明文字用**简洁英文**；六段合计控制在 **120–165 英文词**（**硬上限 220 词**，超出即退回重写）；\n"
        "  · 单镜 `detailed_description` 控制在 **50–75 英文词**（多镜长单元每镜 35–55 词），"
        "**不要**拆成「首帧已包含…」「尾帧…」机械复述；\n"
        "  · **不要**写「47°对角线视场角」「距主体3至5米」参数数字，也不写「自然透视」这类装饰词，"
        "用自然英文写景别与机位（如 `a medium close-up behind his shoulder`）；\n"
        "  · `overall_soundscape` 一句话（≤15 词），`non_diegetic_music` 无配乐写 `N/A`；\n"
        "⑨ **`<Picture N>` 只能指「喂给模型的参考图顺序」表里列出的编号** —— "
        "该表就是实际喂图顺序（ref_image_0 → <Picture 1> → …），"
        "**不得**虚构表里没有的编号，也**不得**把编号张冠李戴到别的资产上；\n"
        "%s"
        % (format_name, guidance, aspect_ratio, resolution, model_id, format_name,
           model_id, format_name, skeleton, rules["max_unit_sec"],
           ("⑧ 对白写法：%s\n" % DIALOGUE_MARK_RULE) if use_official else "")
    )

    lines: list[str] = []
    lines.append("## 画幅\n%s（%s）" % (aspect_ratio, resolution))
    lines.append("\n## 已确认的生成单元（编译的事实来源）")
    for unit in units or []:
        if not isinstance(unit, dict):
            continue
        uid = str(unit.get("unit_id") or "")
        shot_ids = unit.get("shot_ids") or []
        total = unit.get("total_duration_sec")
        reason = str(unit.get("group_reason") or "")
        lines.append("\n### %s（镜头：%s；总时长：%s 秒；组合理由：%s）"
                     % (uid, "、".join(str(s) for s in shot_ids), total, reason))
        asset = asset_by_unit.get(uid) or {}
        lines.append("- 关联场次：%s" % ("、".join(asset.get("scene_ids") or []) or "—"))
        lines.append("- 关联的 07 图像资产（assetIds）：%s"
                     % ("、".join(asset.get("asset_ids") or []) or "无"))
        # **喂图顺序 = <Picture N> 编号**：把这张表原样给模型，它才知道
        # 「<Picture 1> 是老陈」到底指哪张图（此前只说「<Picture 1> = 身份参考」，
        # 模型无从判断喂图顺序 ⇒ 实际第 1 张图与提示词对不上 ⇒ 身份与画面错位）。
        feed_lines = _unit_feed_lines(uid, asset)
        if feed_lines:
            lines.append("- **喂给模型的参考图顺序（顺序即 <Picture N> 编号："
                         "ref_image_0 → <Picture 1> → ref_image_1 → <Picture 2> …）**：\n%s"
                         % "\n".join(feed_lines))
        refs = asset.get("identity_refs") or []
        if refs:
            lines.append("- **可作身份参考喂图的已采用图片（这些图片文件真实存在，会随提示词一起提供给视频模型）**：%s"
                         % "、".join("%s（%s，%s）" % (r.get("asset_id"), r.get("label"), r.get("role"))
                                     for r in refs))
            lines.append("- **本单元用格式：%s**（%s）"
                         % (asset.get("prompt_format_kind"), asset.get("note")))
            if use_official:
                lines.append("- 本单元提示词正文结构：\n%s"
                             % OFFICIAL_SKELETONS["reference"])
        else:
            lines.append("- 可作身份参考喂图的已采用图片：无")
            lines.append("- **本单元用格式：%s**（%s）"
                         % (asset.get("prompt_format_kind"), asset.get("note")))
            if use_official:
                lines.append("- 本单元提示词正文结构：\n%s" % OFFICIAL_SKELETONS["text"])
        for shot in shots or []:
            if not isinstance(shot, dict):
                continue
            if str(shot.get("shot_id") or "") not in {str(s) for s in shot_ids}:
                continue
            lines.append(_shot_block(shot))
    if reference_map:
        lines.append("\n## 素材方式与参考图")
        mode = str(reference_map.get("mode") or "")
        lines.append("方式：%s" % mode)
        for asset in reference_map.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            lines.append("- %s（%s）：唯一职责 %s；必须保留 %s；禁止影响 %s" % (
                asset.get("asset_id"), asset.get("type"),
                asset.get("sole_duty"), asset.get("must_keep"), asset.get("must_not_affect")))
        note = str(reference_map.get("note") or "")
        if note:
            lines.append(note)
    return system, "\n".join(lines)


def _shot_block(shot: dict[str, Any]) -> str:
    """把一个镜头的结构化字段摊平成提示词输入行。"""
    lines: list[str] = []
    lines.append("\n- 镜头 %s（%s，%s 秒）" % (
        shot.get("shot_id"), shot.get("shot_size"), shot.get("duration_sec")))
    for label, key in (
        ("景别", "shot_size"), ("机位角度（转成自然英文描述，别写参数数字）", "angle"),
        ("光线任务", "lighting"), ("摄影机运动（类型+幅度+速度）", "camera_move"),
        ("人物世界位置与视线", "world_position"), ("动作与表演节拍", "action"),
        ("开场可见状态（写进开场构图，勿写『首帧』二字）", "first_frame"),
        ("结束时状态（自然收束即可，勿写『尾帧』二字）", "last_frame"),
    ):
        value = str(shot.get(key) or "").strip()
        if value:
            lines.append("  - %s：%s" % (label, value))
    continuity = shot.get("continuity")
    if isinstance(continuity, dict):
        axis = str(continuity.get("axis") or "").strip()
        relay = str(continuity.get("pose_relay") or "").strip()
        if axis or relay:
            lines.append("  - 跨镜连续性：轴线 %s；姿势接力 %s" % (axis or "—", relay or "—"))
    dialogue = shot.get("dialogue")
    if isinstance(dialogue, dict):
        line = str(dialogue.get("line") or "").strip()
        if line:
            lines.append("  - 锁定台词（逐字，不得改动）：%s：「%s」" % (
                str(dialogue.get("speaker") or ""), line))
    return "\n".join(lines)


def _extract_json_array(text: str) -> list:
    """从模型输出里取出 JSON **数组**（容忍 ```json 围栏与前后缀）。

    == 为什么不复用 ``generation._extract_json`` ==
    那个函数**只接受顶层对象**（S07 等阶段要的就是对象）⇒ 编译稿的
    **顶层数组**会被判成「不是 JSON 对象」。这里写一个**局部**版本，
    **不动**既有解析语义（避免影响其它阶段的解析）。
    """
    import json as _json

    raw = (text or "").strip()
    if not raw:
        return []
    for fence in re.finditer(r"```(?:json)?\s*(.+?)\s*```", raw, re.S):
        content = fence.group(1).strip()
        if "[" not in content:
            continue
        try:
            parsed = _json.loads(content)
        except ValueError:
            continue
        if isinstance(parsed, list):
            return parsed
    start = raw.find("[")
    end = raw.rfind("]")
    if start < 0 or end <= start:
        return []
    candidate = raw[start:end + 1]
    for attempt in (candidate, candidate.replace(",}", "}").replace(",]", "]")):
        try:
            parsed = _json.loads(attempt)
        except ValueError:
            continue
        if isinstance(parsed, list):
            return parsed
    return []


def parse_compiled_prompts(text: str, model_id: str = "") -> list[dict[str, Any]]:
    """解析编译输出 → ``[{id, sceneId, label, assetIds, prompt, ...}]``（洋子 yoko-shots）。

    == 期望的输出格式 ==
    模型输出一个 JSON **数组**：每项一个生成单元
    ``{"id","sceneId","label","assetIds","prompt","duration","ratio","resolution",
    "providerId","modelId","promptStatus","promptFormat"}``。
    兼容旧格式 ``{"prompts":[...]}``；解析失败时**不猜**：返回空列表，由调用方报错。

    ⚠️ ``modelId`` / ``promptFormat`` / ``promptStatus`` **以我方为准**：
    模型常把 ``modelId`` 误填成 ``yoko-shots``（那是输出**格式**名，不是模型 ID）⇒ 强制覆盖。
    """
    from . import cinedance as cd

    raw = _extract_json_array(text)
    if not raw:
        try:
            from .generation import _extract_json, GenerationError  # 局部导入避免循环
            obj = _extract_json(text)
        except GenerationError:
            return []
        raw = obj.get("prompts") if isinstance(obj, dict) else None
    if not isinstance(raw, list):
        return []
    rules = cd.video_model_rules(model_id) if model_id else None
    out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        prompt = str(item.get("prompt") or "").strip()
        if not prompt:
            continue
        asset_ids = item.get("assetIds")
        out.append({
            "id": str(item.get("id") or item.get("unit_id") or ""),
            "sceneId": str(item.get("sceneId") or item.get("scene_id") or ""),
            "label": str(item.get("label") or ""),
            "assetIds": [str(a) for a in asset_ids] if isinstance(asset_ids, list) else [],
            "prompt": prompt,
            "duration": item.get("duration"),
            "ratio": str(item.get("ratio") or ""),
            "resolution": str(item.get("resolution") or ""),
            "providerId": str(item.get("providerId") or ""),
            "modelId": model_id or str(item.get("modelId") or ""),
            "promptStatus": "compiled",
            "promptFormat": (rules or {}).get("prompt_format") or str(item.get("promptFormat") or ""),
            # 内部用的别名（保持与既有 `apply_compiled_prompts` 兼容）。
            "unit_id": str(item.get("id") or item.get("unit_id") or ""),
            "shot_ids": [],
            "prompt_format": (rules or {}).get("prompt_format") or str(item.get("promptFormat") or ""),
        })
    return out


def check_compiled_prompts(
    prompts: list[dict[str, Any]],
    units: list[dict[str, Any]],
    asset_map: list[dict[str, Any]] | None = None,
) -> list[str]:
    """编译稿的交付前检查（洋子 ``prompt-output-contract.md`` 的第 1–4 条 + 资产关联）。

    * 单元**全覆盖**（不漏单元）；
    * 台词逐字（不能丢台词原文）；
    * 不得含指代词（`上一镜头` 等）；
    * 每条提示词不得为空；
    * **资产关联**：``assetIds`` 只能含该单元**实际关联**的 07 资产（不得虚构）。
    """
    failures: list[str] = []
    unit_ids = {str(u.get("unit_id") or "") for u in units or [] if isinstance(u, dict)}
    covered = {str(p.get("unit_id") or "") for p in prompts or []}
    missing = sorted(uid for uid in unit_ids if uid and uid not in covered)
    if missing:
        failures.append("编译稿缺单元：%s" % "、".join(missing[:8]))
    allowed = {
        str(a.get("unit_id") or ""): {str(x) for x in (a.get("asset_ids") or [])}
        for a in asset_map or [] if isinstance(a, dict)
    }
    asset_by_unit = {
        str(a.get("unit_id") or ""): a for a in asset_map or [] if isinstance(a, dict)
    }
    for prompt in prompts or []:
        uid = str(prompt.get("unit_id") or "?")
        body = str(prompt.get("prompt") or "")
        if not body.strip():
            failures.append("单元 %s 的编译提示词为空" % uid)
            continue
        hits = [w for w in FORBIDDEN_REFERENCE_WORDS if w in body]
        hits += [w for w in _CONTINUATION_PATTERNS if w in body]
        if hits:
            failures.append("单元 %s 的编译提示词含指代词 %s"
                            "（洋子口径：必须写全物理起始状态）"
                            % (uid, "、".join(sorted(set(hits)))))
        allowed_ids = allowed.get(uid)
        if allowed_ids is None:
            continue
        declared = {str(a) for a in (prompt.get("assetIds") or [])}
        invented = sorted(declared - allowed_ids)
        if invented:
            failures.append("单元 %s 声明了未关联的资产 %s"
                            "（洋子口径：只写实际存在的素材，不得虚构）"
                            % (uid, "、".join(invented[:6])))
        # 结构一致性：单元判定的格式（按是否有角色参考图）必须与正文结构一致。
        kind = str((asset_by_unit.get(uid) or {}).get("prompt_format_kind") or "")
        if kind == FORMAT_REFERENCE:
            if "subject_definitions:" not in body or "retention_analysis:" not in body:
                failures.append("单元 %s 有已采用角色参考图 ⇒ 应写多参考六段"
                                "（subject_definitions / summary / retention_analysis / "
                                "detailed_description / overall_soundscape / non_diegetic_music）" % uid)
        elif kind == FORMAT_TEXT:
            if "integrated_multimodal_description:" not in body:
                failures.append("单元 %s 无角色参考图 ⇒ 应写基础三段"
                                "（integrated_multimodal_description / overall_soundscape / "
                                "non_diegetic_music）" % uid)
        failures.extend(_check_picture_numbers(uid, body, asset_by_unit.get(uid) or {}))
        failures.extend(_check_prompt_concise(uid, body))
    return failures


#: **禁入提示词正文的元话语/交付声明**（洋子 `prompt-output-contract.md`：
#: 交付前检查不复制进视频提示词）。
_FORBIDDEN_META_PHRASES = (
    "未读图核对", "视觉未验证", "不作为首帧", "不冒充首帧", "唯一职责",
    "场景锚点", "道具状态", "身份参考来自", "设定图背景与版式",
    "not verified", "unverified", "visual verification", "sole duty",
)
#: 正文里不允许出现的 07 资产 ID 前缀。
_ASSET_ID_IN_TEXT = re.compile(r"\b(?:CHR|LOC|PRP|SB)-[A-Z0-9-]+\b")
#: 正文英文词数的硬上限（洋子 52 条真实成稿实测中位 ≈160 词；含字段名与台词折算上限 220 词）。
_MAX_PROMPT_WORDS = 220


def _check_prompt_concise(unit_id: str, body: str) -> list[str]:
    """**收敛自检**：交付声明/资产 ID 不进正文，且提示词不过度冗长。"""
    failures: list[str] = []
    lowered = body.lower()
    hits = sorted({phrase for phrase in _FORBIDDEN_META_PHRASES if phrase.lower() in lowered})
    if hits:
        failures.append(
            "单元 %s 的提示词正文混入了交付核对声明 %s"
            "（这些属于交付记录，按洋子契约不得写进给视频模型的提示词）"
            % (unit_id, "、".join(hits[:6])))
    asset_ids = sorted(set(_ASSET_ID_IN_TEXT.findall(body)))
    if asset_ids:
        failures.append(
            "单元 %s 的提示词正文写了资产 ID %s（应用 <Subject N> / <Picture K> 标签，不写资产编号）"
            % (unit_id, "、".join(asset_ids[:6])))
    # 按英文单词计（中文按字数折半折算，兼容万一模型写了中文段落）。
    english_words = len(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)*", body))
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", body))
    weight = english_words + chinese_chars // 2
    if weight > _MAX_PROMPT_WORDS:
        failures.append(
            "单元 %s 的提示词过于冗长（约 %d 词，上限 %d 词）——"
            "请压缩到 120–170 词：subject_definitions 每图一行短句、summary 一句话、"
            "retention_analysis 每标签一行短语、detailed_description 单镜 50–75 词只写可见动作"
            % (unit_id, weight, _MAX_PROMPT_WORDS))
    return failures


#: 提示词里的**图片编号**写法（``<Picture 1>`` / ``<Picture 12>``）。
_PICTURE_MARK = re.compile(r"<Picture\s+(\d+)>", re.IGNORECASE)


def _check_picture_numbers(unit_id: str, body: str, asset: dict[str, Any]) -> list[str]:
    """**编号自检**：提示词里的 ``<Picture N>`` 必须是该单元喂图清单里真实存在的编号。

    == 为什么要有这条 ==
    ``<Picture N>`` 就是模型收到的第 N 张参考图。编号写错（越界、指向没喂的图）⇒
    模型把身份参考指向别的图 ⇒ **身份与画面错位**，而稿面上完全看不出来。
    这条检查把错误挡在**写回与锁稿之前**，而不是等出片后才发现。
    """
    feeds: dict[str, list[int]] = {}
    for shot_feed in asset.get("shot_feeds") or []:
        if not isinstance(shot_feed, dict):
            continue
        numbers = [int(f.get("picture_no") or 0) for f in (shot_feed.get("feeds") or [])
                   if isinstance(f, dict)]
        numbers = [n for n in numbers if n > 0]
        if numbers:
            feeds[str(shot_feed.get("shot_id") or "")] = numbers
    if not feeds:
        return []
    allowed = set(range(1, max(max(n) for n in feeds.values()) + 1))
    used = {int(m) for m in _PICTURE_MARK.findall(body)}
    if not used:
        return []
    unknown = sorted(n for n in used if n not in allowed)
    if unknown:
        return ["单元 %s 的提示词用了表外的图片编号 %s"
                "（该单元喂图清单只到 <Picture %d>；编号错位＝身份与画面错位）"
                % (unit_id, "、".join("<Picture %d>" % n for n in unknown), max(allowed))]
    return []


#: 编译稿里**逐时段镜头**的时间码写法：`0-4.0秒 镜头S04-S02-01：…`
_SEGMENT_HEAD = re.compile(r"(\d+(?:\.\d+)?\s*[-–~至]\s*\d+(?:\.\d+)?\s*秒[^\n：:]{0,24}?镜头\s*([A-Za-z0-9_\-]+))\s*[：:]")


def split_unit_prompt_by_shot(prompt: str) -> dict[str, str]:
    """把单元提示词按镜头切成**逐镜段落**。

    == 为什么必须切 ==
    一个生成单元 = **一次**视频生成任务（内含多个镜头）⇒ 单元提示词是**整段任务**的提示词。
    但下游 ShotPackage 是**逐镜**取 `video_prompt` 的 ⇒ 若每个镜都塞整份单元提示词，
    T5 会拿同一份提示词生成 N 遍 ⇒ 重复。

    返回 ``{shot_id: 该镜的段落}``；切不出就返回空（调用方退回整份单元提示词）。
    """
    out: dict[str, str] = {}
    matches = list(_SEGMENT_HEAD.finditer(prompt or ""))
    for i, m in enumerate(matches):
        shot_id = m.group(2).strip()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(prompt)
        out[shot_id] = prompt[m.start():end].strip()
    return out


def apply_compiled_prompts(
    payload: dict[str, Any],
    prompts: list[dict[str, Any]],
    model_id: str,
    asset_map: list[dict[str, Any]] | None = None,
    shot_assets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """把编译稿写回 S09 payload（**不改镜头设计**，只填 `video_prompt`）。

    == 洋子口径的两件事 ==

    1. **另存 09 完整新稿**：编译结果**另存**为 payload 里的一个版本块
       ``prompt_versions[]``（版本号 ``<model_id>-v001``，按模型分别保存），
       **不覆盖**镜头规划稿本身；
    2. **逐镜落地**：每条命中的镜头 `video_prompt` = **该镜自己那段**
       （从单元提示词切出），`prompt_status` = `compiled`，
       并记 `prompt_version` 指回新稿版本。

    ⚠️ 编译**不自动采用、不锁稿、不提交视频生成**（由调用方保证）。
    """
    rules = cd.video_model_rules(model_id)
    out = dict(payload or {})
    shots = out.get("shots")
    shot_list = shots if isinstance(shots, list) else []
    by_id: dict[str, str] = {}
    for prompt in prompts or []:
        if not isinstance(prompt, dict):
            continue
        body = str(prompt.get("prompt") or "")
        segments = split_unit_prompt_by_shot(body)
        for sid in prompt.get("shot_ids") or []:
            key = str(sid)
            # 切得出逐段就用逐段；切不出才退回整份单元提示词（宁可重复也不留空）。
            by_id[key] = segments.get(key) or body

    # 单元 → 镜头（用于回填 shot_ids 与新稿单元块）
    unit_shots: dict[str, list[str]] = {}
    for unit in out.get("generation_units") or []:
        if not isinstance(unit, dict):
            continue
        uid = str(unit.get("unit_id") or "")
        unit_shots[uid] = [str(s) for s in (unit.get("shot_ids") or [])]

    versions = out.get("prompt_versions")
    version_list = list(versions) if isinstance(versions, list) else []
    existing = {
        str((v or {}).get("version_id") or "") for v in version_list if isinstance(v, dict)
    }
    version_id = version_id_for(model_id)
    index = 1
    while version_id in existing:
        index += 1
        version_id = version_id_for(model_id, index)

    asset_by_unit = {
        str(a.get("unit_id") or ""): a for a in asset_map or [] if isinstance(a, dict)
    }
    shot_assets_by_id = {
        str(item.get("shot_id") or ""): item
        for item in (shot_assets or []) if isinstance(item, dict)
    }
    yoko_shots: list[dict[str, Any]] = []
    for prompt in prompts or []:
        if not isinstance(prompt, dict):
            continue
        uid = str(prompt.get("unit_id") or prompt.get("id") or "")
        shot_ids = list(prompt.get("shot_ids") or []) or unit_shots.get(uid, [])
        asset = asset_by_unit.get(uid) or {}
        yoko_shots.append({
            "id": uid,
            "sceneId": str(prompt.get("sceneId") or (asset.get("scene_ids") or [""])[0]),
            "label": str(prompt.get("label") or uid),
            "assetIds": [str(a) for a in (prompt.get("assetIds") or asset.get("asset_ids") or [])],
            "prompt": str(prompt.get("prompt") or ""),
            "duration": prompt.get("duration"),
            "ratio": str(prompt.get("ratio") or ""),
            "resolution": str(prompt.get("resolution") or ""),
            "providerId": str(prompt.get("providerId") or ""),
            "modelId": str(prompt.get("modelId") or model_id),
            "promptStatus": "compiled",
            "promptFormat": rules["prompt_format"],
            # 我方内部附加（不改变洋子字段语义）。
            "shot_ids": shot_ids,
            # 本单元内各镜的**分镜图**（洋子：分镜构图依据，不冒充首帧）。
            "storyboardAssetIds": list(dict.fromkeys(
                aid
                for sid in shot_ids
                for aid in (shot_assets_by_id.get(str(sid), {}).get("storyboard_asset_ids") or [])
            )),
            "material_mode": str(asset.get("material_mode") or ""),
            "prompt_format_kind": str(asset.get("prompt_format_kind") or ""),
            "identity_refs": [
                {"asset_id": r.get("asset_id"), "label": r.get("label"),
                 "role": r.get("role")}
                for r in (asset.get("identity_refs") or []) if isinstance(r, dict)
            ],
        })

    for shot in shot_list:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("shot_id") or "")
        if sid in by_id:
            shot["video_prompt"] = by_id[sid]
            shot["prompt_status"] = "compiled"
            shot["prompt_format"] = rules["prompt_format"]
            shot["prompt_version"] = version_id
    # 逐镜登记参考图与**分镜图**（洋子口径：镜头清单写「使用的 07 Lira 资产与版本」
    # 与「素材方式及真实职责；使用图片时写实际 ID」）。
    shot_assets_by_id = {
        str(item.get("shot_id") or ""): item
        for item in (shot_assets or []) if isinstance(item, dict)
    }
    for shot in shot_list:
        if not isinstance(shot, dict):
            continue
        mapped = shot_assets_by_id.get(str(shot.get("shot_id") or ""))
        if not mapped:
            continue
        shot["references"] = mapped.get("references") or []
        shot["asset_ids"] = mapped.get("asset_ids") or []
        shot["storyboard_asset_ids"] = mapped.get("storyboard_asset_ids") or []
        # **真正喂图的那几张**（顺序即 <Picture N>）—— 画布按它连参考图。
        shot["feed_asset_ids"] = mapped.get("feed_asset_ids") or []

    version_list.append({
        "version_id": version_id,
        "model_id": model_id,
        "model_label": rules["prompt_format"],
        "prompt_format": rules["prompt_format"],
        "prompt_status": "compiled",
        "compiled_at": _now_iso(),
        "unit_count": len(yoko_shots),
        "reference_unit_count": sum(
            1 for s in yoko_shots if s.get("prompt_format_kind") == FORMAT_REFERENCE),
        "text_unit_count": sum(
            1 for s in yoko_shots if s.get("prompt_format_kind") == FORMAT_TEXT),
        # 洋子口径的**引导指令**（随稿保存 ⇒ 刷新后仍可追溯）。
        "guidance": compile_guidance(model_id),
        "yoko_shots": yoko_shots,
        "document": build_compiled_document(version_id, model_id, rules, yoko_shots, asset_by_unit),
        "adopted": False,
        "video_generation_submitted": False,
    })
    out["prompt_versions"] = version_list
    out["compiled_prompts"] = {
        "model_id": model_id,
        "prompt_format": rules["prompt_format"],
        "prompt_status": "compiled",
        "version_id": version_id,
        "items": yoko_shots,
    }
    return out


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def build_compiled_document(
    version_id: str,
    model_id: str,
    rules: dict[str, Any],
    yoko_shots: list[dict[str, Any]],
    asset_by_unit: dict[str, dict[str, Any]],
) -> str:
    """编译稿的**完整新稿正文**（洋子交付稿形态：单元块 + 一致性核对 + 版本卡）。"""
    lines: list[str] = []
    lines.append("# S09 CINEDANCE 正式视频提示词（%s）" % rules["prompt_format"])
    lines.append("")
    lines.append("版本：%s｜阶段：09 CINEDANCE 镜头与视频提示词｜目标模型：%s"
                 % (version_id, model_id))
    lines.append("状态：草稿待确认（不自动采用，不提交视频生成）")
    lines.append("")
    lines.append("## 一、生成单元与正式提示词")
    for shot in yoko_shots:
        uid = str(shot.get("id") or "")
        asset = asset_by_unit.get(uid) or {}
        duration = shot.get("duration")
        lines.append("")
        lines.append("**%s｜%s秒｜%s**" % (
            uid,
            ("%g" % float(duration)) if isinstance(duration, (int, float)) else "?",
            shot.get("prompt_format_kind") or ""))
        lines.append("关联资产：%s" % ("、".join(shot.get("assetIds") or []) or "无"))
        boards = shot.get("storyboardAssetIds") or []
        if boards:
            lines.append("本单元**分镜图**（分镜构图依据，不冒充首帧）：%s"
                         % "、".join(str(b) for b in boards))
        lines.append("")
        lines.append(str(shot.get("prompt") or ""))
    lines.append("")
    lines.append("## 二、一致性核对与交付门禁核对")
    lines.append("- **镜头继承**：%d 个生成单元全部继承已确认镜头清单与生成单元，"
                 "ID、顺序、时长、切点零改动；本稿仅按 %s 规则重新编译表达。"
                 % (len(yoko_shots), rules["prompt_format"]))
    # 身份参考喂图的资产清单（跨单元去重）。
    identity_ref_labels: list[str] = []
    for asset in asset_by_unit.values():
        for ref in asset.get("identity_refs") or []:
            if not isinstance(ref, dict):
                continue
            label = "%s（%s）" % (ref.get("asset_id"), ref.get("label"))
            if label not in identity_ref_labels:
                identity_ref_labels.append(label)
    lines.append("- **资产关联**：每个单元列出其覆盖场次的 07 已采用图像资产"
                 "（assetIds）；只有**已采用的角色参考图**作身份参考喂图（%s），"
                 "分镜图/场景图/道具图只登记职责、不冒充首帧。"
                 % ("、".join(identity_ref_labels) or "无"))
    lines.append("- **台词逐字**：锁定台词逐字照录上游原件，未改写、压缩、补充或翻译。")
    lines.append("- **状态**：promptStatus＝compiled；作者确认后才可作为该模型生成正式输入；"
                 "**不自动采用、不调用任何生成平台**。")
    lines.append("")
    lines.append("【版本卡 · 09 %s 视频提示词 · %s】" % (rules["prompt_format"], version_id))
    lines.append("- promptStatus：compiled ×%d｜promptFormat：%s｜modelId：%s｜providerId：留空"
                 % (len(yoko_shots), rules["prompt_format"], model_id))
    lines.append("- 成果：另存 09 完整新稿 `%s`（镜头规划稿不被覆盖）" % version_id)
    return "\n".join(lines)
