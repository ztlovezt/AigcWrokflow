"""业务节点命名映射：把工程视角的 N0–N9 翻译成用户视角的业务步骤名。

依据：Q1-A《冷启动执行方案》§5.2.2「图 B｜用户视角：操作步骤与平台交互点」
（P0 版 11 节点 / P1 版 13 节点）。

设计原则（方案 §9.4.1「节点是工程视角，任务是用户视角」）：
- 前端**默认不显示** N0/N3 这类工程编号，改显示业务步骤名；
- 每个业务节点保留**阶段归属标识**（P0/P1），便于用户理解「这一步属于哪个阶段」；
- 编号仍保留在 `node_key` 字段与 `biz.technical_id` 里，供工程侧与文档对照使用，
  **不删除**——只是从「主展示位」挪到「次要信息位」。
"""

# node_key -> {name, stage, desc, step}
# name   : 用户视角的业务步骤名（前端主展示）
# stage  : 阶段归属（P0–P6）
# desc   : 一句话说明这一步在做什么
# step   : 图 B 中的步骤序号（便于与文档逐条对照）
NODE_LABELS = {
    "N0": {
        "name": "台账预填登记",
        "stage": "P0",
        "desc": "跑之前先登记这次采集，用于频次自查与合规留痕",
        "step": "③",
        "adapter": "LedgerAdapter",
    },
    "N1": {
        "name": "环境与依赖准备",
        "stage": "P0",
        "desc": "装好采集工具与运行环境",
        "step": "①",
        "adapter": "人工执行",
    },
    "N2": {
        "name": "账号基建",
        "stage": "P0",
        "desc": "搭好自有账号的基本设置",
        "step": "②",
        "adapter": "人工执行",
    },
    "N3": {
        "name": "关键词扫榜采集",
        "stage": "P0",
        "desc": "按关键词批量捞内容与评论",
        "step": "④",
        "adapter": "MediaCrawlerAdapter",
    },
    "N4": {
        "name": "产物登记入库",
        "stage": "P0",
        "desc": "把采集到的文件登记为可追溯的产物",
        "step": "⑪",
        "adapter": "ArtifactStore",
    },
    "N4.5": {
        "name": "数据确认报告与决议",
        "stage": "P0",
        "desc": "平台出确认报告，你做通过 / 修改 / 驳回的三档决议",
        "step": "⑤⑥",
        "adapter": "Analyzer",
    },
    "N5": {
        "name": "派生指标与候选清单",
        "stage": "P1",
        "desc": "算出爆款倍数、收藏比等派生指标并排出候选",
        "step": "⑦",
        "adapter": "DeriveAdapter",
    },
    "N6": {
        "name": "单条深挖（下载抽帧）",
        "stage": "P1",
        "desc": "从候选里挑一条下载并抽帧，做单独诊断",
        "step": "⑧⑨",
        "adapter": "MediaAdapter",
    },
    "N7": {
        "name": "拉片表与生产 brief",
        "stage": "P1",
        "desc": "逐帧填语义列，产出可直接驱动生产的 brief",
        "step": "⑩",
        "adapter": "VVDAdapter",
    },
    "N8": {
        "name": "台账回填闭环",
        "stage": "P1",
        "desc": "回填脱敏、异常、备注，让这次采集可复算",
        "step": "⑪",
        "adapter": "LedgerAdapter",
    },
    "N9": {
        "name": "视频号人工抽样",
        "stage": "P2",
        "desc": "视频号无采集通道，走人工抽样",
        "step": "—",
        "adapter": "ManualEntryAdapter",
    },
}

# 适配器职责说明（方案 §5 能力层适配器协议 + Q1-A 图 A 能力层）
# 前端在节点框与详情弹层里用这段文字向用户解释「这个节点由谁干活」。
ADAPTER_ROLES = {
    "MediaCrawlerAdapter": {
        "role": "采集执行",
        "desc": "把采集意图翻译成 MediaCrawler 命令计划（拆批 + 抖动），半托管下发；"
                "执行后扫描新增 jsonl 收产物。是数据进入平台的唯一入口。",
        "nodes": ["N3"],
    },
    "LedgerAdapter": {
        "role": "合规留痕",
        "desc": "N0 事前登记（intent）与 N8 事后回填（receipt）双段台账；"
                "缺 intent 的 receipt 会被判 violation。是频次自查与 Q2 审计的凭据。",
        "nodes": ["N0", "N8"],
    },
    "ArtifactStore": {
        "role": "产物注册",
        "desc": "把落盘文件注册为可追溯产物：幂等去重、schema 校验、"
                "坏 jsonl 拒绝、partial 标灰、material_class 分级。",
        "nodes": ["N4"],
    },
    "Analyzer": {
        "role": "数据分析",
        "desc": "对落盘数据做统计 + LLM 两段式分析，出「有什么 / 交叉结论 / 风险」"
                "确认报告；论点强制带证据回查（规划中，M2 落地）。",
        "nodes": ["N4.5"],
    },
    "DeriveAdapter": {
        "role": "指标计算",
        "desc": "由与 N4.5 同源的样本算派生指标与候选清单：爆款倍数、互动构成比、"
                "状态标记、入选依据。脚本侧已交付派生表 / 候选表 / 汇总 JSON，"
                "可在 N5 节点只读回看；平台适配器（注册 Artifact）仍待联调。",
        "nodes": ["N5"],
    },
    "MediaAdapter": {
        "role": "媒体处理",
        "desc": "对选中内容下载视频并按比例抽帧（头部密、其余等距），"
                "产出 manifest 供拉片使用。平台侧已接入调度（2026-11-14）："
                "N6 节点可由平台发起，执行 scripts/07_media/fetch_video.py，"
                "成功后把视频 / 帧目录 / 抽帧清单登记进产物表。",
        "nodes": ["N6"],
    },
    "VVDAdapter": {
        "role": "结构建模",
        "desc": "拉片表骨架生成 + 13 列语义校验 + brief 输出；"
                "把「一条爆款」翻译成「可复用的生产结构」。平台侧已接入调度（2026-11-14）："
                "N7 节点可由平台发起（init → draft 逐帧多模态识别 → 人工修订 → promote），"
                "正式卡与 brief 登记进产物表。",
        "nodes": ["N7"],
    },
    "ManualEntryAdapter": {
        "role": "人工补录",
        "desc": "无采集通道的平台（视频号）走人工抽样录入，"
                "与自动采集同台账、同校验。",
        "nodes": ["N9"],
    },
    "人工执行": {
        "role": "人工操作",
        "desc": "该节点必须由本人完成（装环境、搭账号），平台不代劳；"
                "完成后手动标记或随流程推进。",
        "nodes": ["N1", "N2"],
    },
}


def adapter_of(node_key: str) -> str:
    """节点归属的适配器名。"""
    return NODE_LABELS.get(node_key, {}).get("adapter", "")


def adapter_role(adapter_name: str) -> dict:
    """适配器职责说明；未知回落到名字本身。"""
    if adapter_name in ADAPTER_ROLES:
        return dict(ADAPTER_ROLES[adapter_name], name=adapter_name)
    return {"name": adapter_name or "未绑定", "role": "—", "desc": "", "nodes": []}

# 平台任务卡（T1–T4）：方案 §9.4「采集任务模板」——用户视角的任务语言
TASK_TEMPLATES = [
    {
        "key": "T1",
        "name": "关键词扫榜",
        "desc": "按关键词批量找内容——摸清赛道里谁在做、什么题材跑得好",
        "platform": "douyin",
        "mode": "search",
        "status": "ready",
        "status_text": "已实测可用",
        "stage": "P0",
        "nodes": ["N0", "N3", "N4"],
        "params_hint": {"keywords": "3 组关键词（逗号分隔）", "planned_count": 20,
                        "planned_minutes": 10},
    },
    {
        "key": "T2",
        "name": "对标账号全量",
        "desc": "把对标账号近 90 天作品全量拉下来——补粉丝数与更新频次",
        "platform": "douyin",
        "mode": "creator",
        "status": "pending",
        "status_text": "待 P1 实测",
        "stage": "P1",
        "nodes": ["N0", "N3", "N4"],
        "params_hint": {"accounts": "对标账号列表（每批 ≤2 个）", "planned_count": 60,
                        "planned_minutes": 15},
    },
    {
        "key": "T3",
        "name": "爆款评论深挖",
        "desc": "对单条爆款拉全部评论——挖痛点原声与付费意向",
        "platform": "douyin",
        "mode": "detail",
        "status": "ready",
        "status_text": "已实测可用",
        "stage": "P1",
        "nodes": ["N0", "N3", "N4"],
        "params_hint": {"specified_ids": "内容 ID（逗号分隔）", "planned_count": 1,
                        "planned_minutes": 10},
    },
    {
        "key": "T4",
        "name": "图文长尾试探",
        "desc": "小红书图文赛道试探——3 词起步，风控不过则降级人工抽样",
        "platform": "xhs",
        "mode": "search",
        "status": "pending",
        "status_text": "待 P1 实测",
        "stage": "P1",
        "nodes": ["N0", "N3", "N4"],
        "params_hint": {"keywords": "3 组关键词（逗号分隔）", "planned_count": 20,
                        "planned_minutes": 10},
    },
]


def label_of(node_key: str) -> dict:
    """返回业务标签；未知节点回落到工程编号，保证前端不空。"""
    if node_key in NODE_LABELS:
        return dict(NODE_LABELS[node_key], technical_id=node_key)
    return {"name": node_key, "stage": "—", "desc": "", "step": "—",
            "technical_id": node_key}


def labels_bundle() -> dict:
    """给前端一次取全量映射（避免逐节点请求）。"""
    return {"nodes": {k: dict(v, technical_id=k) for k, v in NODE_LABELS.items()},
            "tasks": TASK_TEMPLATES,
            "artifact_types": {k: dict(v, technical_id=k)
                               for k, v in ARTIFACT_TYPES.items()}}


# ---------------------------------------------------------------------------
# 产物附件的用户视角命名（R25）
#
# 「产物登记入库」节点产出的是两份 jsonl：contents / comments。
# 工程名（contents/comments）对 T1 用户没有意义，产物附件一律显示中文名，
# 并配一句「这份文件是干什么的」——N4.5 分析正是吃这两份文件，说明要能对上。
# ---------------------------------------------------------------------------
ARTIFACT_TYPES = {
    "contents": {
        "name": "视频内容表",
        "desc": "每条视频一行：标题、作者、点赞/收藏/评论数、发布时间、来源关键词。"
                "N4.5 分析的「有什么视频、哪些是爆款」全靠它。",
    },
    "comments": {
        "name": "评论数据表",
        "desc": "每条评论一行：评论原文、点赞数、所属视频 ID、子评论数。"
                "N4.5 分析的「观众在说什么、有没有明确需求」全靠它。",
    },
    "derived": {
        "name": "派生指标表",
        "desc": "逐条作品的 21 列派生指标：爆款倍数、互动构成比（收藏/评论/分享 ÷ 点赞）、"
                "状态标记与分组归属。与 N4.5 报告同源样本（N5 产出）。",
    },
    "candidates": {
        "name": "候选清单",
        "desc": "按派生指标排序的可深挖条目，每条带状态标记、入选依据与分组归属，"
                "供 N6 人工选片使用（N5 产出）。",
    },
    "derived_summary": {
        "name": "派生汇总口径",
        "desc": "口径说明、审计三段式、集合级指标、时间窗、候选状态分布与校验。"
                "是 N5 全部数值的唯一真相源（N5 产出）。",
    },
    "brief": {
        "name": "生成输入契约",
        "desc": "把选题与镜头语言结构化，作为视频生成的输入（N7 产出）。",
    },
    # ---- R 链（再生产轨道）产物：2026-11-22 P1 补 ----
    "plan": {
        "name": "执行方案",
        "desc": "不可变的执行事实：输入哈希、生成单元、提示词与工作流哈希、资产绑定、"
                "成本与校验快照。冻结后带 plan_sha256，是「批的是哪一版」的凭证。",
    },
    "workflow": {
        "name": "ComfyUI 工作流",
        "desc": "按单元生成的 ComfyUI 图（节点与连线），可直接在 ComfyUI 加载执行；"
                "参考图来自资产库绑定，不含硬编码样例资产。",
    },
    "verify_report": {
        "name": "方案校验报告",
        "desc": "对方案的静态与契约校验结果（提示词 lint、连线完整性、参考图来源、"
                "镜次覆盖）。校验不过即阻断冻结。",
    },
    "card": {
        "name": "拉片表·正式卡",
        "desc": "13 列正式拉片表：时间码、画面、动作、叙事/情绪功能、变量槽、"
                "复用类型与原创风险（N7 promote 产出，N8 二创的直接输入）。",
    },
    "draft_card": {
        "name": "拉片草稿",
        "desc": "17 列拉片草稿：端点逐帧识别 + 待核验分级 + 证据来源，"
                "供人工修订后提升为正式卡（N7 draft 产出）。",
    },
    "draft_sidecar": {
        "name": "拉片证据",
        "desc": "draft 的 sidecar：端点原始输出、二次校验结果与语义三列，"
                "是草稿每一格的证据链（N7 draft 产出）。",
    },
    "raw": {
        "name": "原始文件",
        "desc": "未经结构化的原始落盘文件。",
    },
    "asset": {
        "name": "素材资产",
        "desc": "可供后续剪辑使用的素材文件。",
    },
    "video": {
        "name": "深挖视频",
        "desc": "单条深挖下载到本机的原始视频文件（N6 产出，供 N7 逐帧拉片）。",
    },
    "frames": {
        "name": "抽帧目录",
        "desc": "按时长比例抽取的帧图片目录（N6 产出），N7 拉片表逐帧填写语义列的输入。",
    },
    "manifest": {
        "name": "抽帧清单",
        "desc": "帧清单：每帧秒点、落盘路径与大小（N6 产出）——抽帧结果的唯一真相源，"
                "必须与磁盘帧目录逐文件一致。",
    },
}


def artifact_type_of(type_key: str) -> dict:
    """产物类型 → 用户视角名称与功能说明（未知类型回落工程名，保证前端不空）。"""
    if type_key in ARTIFACT_TYPES:
        return dict(ARTIFACT_TYPES[type_key], technical_id=type_key)
    return {"name": type_key, "desc": "", "technical_id": type_key}

