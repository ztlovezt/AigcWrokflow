from django.urls import path

from . import remake_views, review_decision as review_decision_mod, views


def _film_bridge_workbench_overview(request):
    from .film_bridge import workbench_api
    return workbench_api.original_workbench_overview(request)


def _film_bridge_workbench_collab(request):
    from .film_bridge import workbench_api
    return workbench_api.original_workbench_collab(request)


def _film_bridge_stage_artifact(request):
    from .film_bridge import workbench_api
    return workbench_api.stage_artifact(request)


def _film_bridge_agent_state(request):
    """Agent 会话状态（P2-08）：GET 读 / POST 写，路由同名按方法区分。"""
    from .film_bridge import agent_state_api
    if request.method == "POST":
        return agent_state_api.save_agent_state(request)
    return agent_state_api.agent_state(request)


def _film_bridge_knowledge_search(request):
    """知识库检索（P5-03 / C6）：GET 候选，**只读不写**。"""
    from .film_bridge import agent_state_api
    return agent_state_api.knowledge_search(request)


def _film_bridge_master_state(request):
    """总导演模式状态（P8-01c）：**只读**。"""
    from .film_bridge import director_master_api
    return director_master_api.master_state(request)


def _film_bridge_master_mode(request):
    """总导演模式切换（P8-01c）：classic ⇄ director_master。"""
    from .film_bridge import director_master_api
    return director_master_api.master_mode(request)


def _film_bridge_master_turn(request):
    """总导演编排回执（P8-01c）：白名单 + 付费剥离 + 未落地视图降级。"""
    from .film_bridge import director_master_api
    return director_master_api.master_turn(request)


def _film_bridge_master_command(request):
    """确定性中文指令解析（P8-01c）：不经过模型。"""
    from .film_bridge import director_master_api
    return director_master_api.master_command(request)


def _film_bridge_master_tool(request):
    """总导演 4 大内部写工具入口（P8-01c）。"""
    from .film_bridge import director_master_api
    return director_master_api.master_tool(request)


def _film_bridge_session_create(request):
    from .film_bridge import agent_session_api
    return agent_session_api.session_create(request)


def _film_bridge_session_turn(request):
    from .film_bridge import agent_session_api
    return agent_session_api.session_turn(request)


def _film_bridge_session_cancel(request):
    from .film_bridge import agent_session_api
    return agent_session_api.session_cancel(request)


def _film_bridge_session_fork(request):
    from .film_bridge import agent_session_api
    return agent_session_api.session_fork(request)


def _film_bridge_session_delete(request):
    from .film_bridge import agent_session_api
    return agent_session_api.session_delete(request)


def _film_bridge_skip_stage(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.skip_stage(request)


def _film_bridge_workbench_handoff_original(request):
    """工作台侧的交接入口（**不同于** P4-09 的 `handoff/original`：那个收 ShotPackage）。"""
    from .film_bridge import workbench_write_api
    return workbench_write_api.handoff_original(request)


def _film_bridge_register_project(request):
    from .film_bridge import projects_api
    return projects_api.register_project(request)


def _film_bridge_lookup_project(request):
    from .film_bridge import projects_api
    return projects_api.lookup_project(request)


def _film_bridge_list_projects(request):
    from .film_bridge import projects_api
    return projects_api.list_projects(request)


def _film_bridge_generate_stage(request):
    from .film_bridge import generation_api
    return generation_api.generate_stage(request)


def _film_bridge_start_generation_job(request):
    """U16 可取消作业：建作业（立即返回 job_id，不等待）。"""
    from .film_bridge import generation_api
    return generation_api.start_generation_job(request)


def _film_bridge_generation_job_status(request):
    from .film_bridge import generation_api
    return generation_api.generation_job_status(request)


def _film_bridge_cancel_generation_job(request):
    from .film_bridge import generation_api
    return generation_api.cancel_generation_job(request)


def _film_bridge_compile_s09_prompts(request):
    """S09 第 3 轮：按模型规则编译正式视频提示词（独立动作）。"""
    from .film_bridge import cinedance_api
    return cinedance_api.compile_s09_prompts(request)


def _film_bridge_confirm_s09_units(request):
    """S09 第 2 轮：人工确认生成单元（洋子门禁：确认后才允许编译）。"""
    from .film_bridge import cinedance_api
    return cinedance_api.confirm_s09_units(request)


def _film_bridge_adopt_stage(request):
    from .film_bridge import generation_api
    return generation_api.adopt_stage(request)


def _film_bridge_revise_stage_document(request):
    from .film_bridge import manual_revision_api
    return manual_revision_api.revise_stage_document(request)


def _film_bridge_stage_versions(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.stage_versions(request)


def _film_bridge_restore_version(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.restore_version(request)


def _film_bridge_switch_mode(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.switch_mode(request)


def _film_bridge_switch_workflow(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.switch_workflow(request)


def _film_bridge_save_constraints(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.save_constraints(request)


def _film_bridge_switch_route(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.switch_route(request)


def _film_bridge_import_input(request):
    from .film_bridge import workbench_write_api
    return workbench_write_api.import_input(request)


def _film_bridge_handoff_entries(request):
    from .film_bridge import handoff_api
    return handoff_api.handoff_entries(request)


def _film_bridge_handoff_original(request):
    from .film_bridge import handoff_api
    return handoff_api.handoff_original(request)


def _film_bridge_shotwall(request):
    from .film_bridge import shotwall_api
    return shotwall_api.shotwall_overview(request)


def _film_bridge_shotwall_retake(request):
    from .film_bridge import shotwall_api
    return shotwall_api.shotwall_retake(request)


def _film_bridge_shotwall_skip(request):
    from .film_bridge import shotwall_api
    return shotwall_api.shotwall_skip(request)


def _film_bridge_timeline_export(request):
    from .film_bridge import timeline_export_api
    return timeline_export_api.timeline_export_view(request)


def _film_bridge_timeline_adopt(request):
    from .film_bridge import timeline_export_api
    return timeline_export_api.timeline_adopt_view(request)


def _film_bridge_previz_build(request):
    from .film_bridge import previz_api
    return previz_api.previz_build(request)


def _film_bridge_previz_export(request):
    from .film_bridge import previz_api
    return previz_api.previz_export(request)


def _film_bridge_assembly_assemble(request):
    from .film_bridge import assembly_api
    return assembly_api.assemble(request)


def _film_bridge_assembly_r8(request):
    from .film_bridge import r8_api
    return r8_api.assemble_r8(request)


def _film_bridge_workspace_map(request):
    from .film_bridge import workspace_api
    return workspace_api.workspace_map(request)


def _film_bridge_workspace_resolve(request):
    from .film_bridge import workspace_api
    return workspace_api.workspace_resolve(request)


def _film_bridge_assembly_export_davinci(request):
    from .film_bridge import assembly_api
    return assembly_api.export_davinci(request)


def _film_bridge_assembly_davinci_files(request):
    from .film_bridge import assembly_api
    return assembly_api.davinci_project_files(request)


def _film_bridge_assembly_open_folder(request):
    from .film_bridge import assembly_api
    return assembly_api.open_davinci_folder(request)


def _film_bridge_progress(request):
    from .film_bridge import progress_api
    return progress_api.progress(request)


def _film_bridge_assets_overview(request):
    from .film_bridge import assets_api
    return assets_api.assets_overview(request)


def _film_bridge_assets_generate(request):
    from .film_bridge import assets_api
    return assets_api.generate_asset(request)


def _film_bridge_assets_confirm(request):
    from .film_bridge import assets_api
    return assets_api.confirm_asset(request)


def _film_bridge_assets_select(request):
    from .film_bridge import assets_api
    return assets_api.select_asset(request)


def _film_bridge_assets_lock(request):
    from .film_bridge import assets_api
    return assets_api.lock_manifest(request)


def _film_bridge_assets_import(request):
    from .film_bridge import assets_api
    return assets_api.import_asset(request)


def _film_bridge_assets_file(request):
    from .film_bridge import assets_api
    return assets_api.asset_file(request)


def _film_bridge_assets_batch_generate(request):
    from .film_bridge import assets_api
    return assets_api.batch_generate_assets(request)


def _film_bridge_palettes_list(request):
    from .film_bridge import palettes_api
    return palettes_api.palettes_list(request)


def _film_bridge_palettes_select(request):
    from .film_bridge import palettes_api
    return palettes_api.palettes_select(request)


def _film_bridge_palettes_import(request):
    from .film_bridge import palettes_api
    return palettes_api.palettes_import(request)


def _film_bridge_director_palettes_scan(request):
    from .film_bridge import director_palettes_api
    return director_palettes_api.director_palettes_scan(request)


def _film_bridge_director_palettes_card(request):
    from .film_bridge import director_palettes_api
    return director_palettes_api.director_palettes_card(request)


def _film_bridge_director_palettes_image(request):
    from .film_bridge import director_palettes_api
    return director_palettes_api.director_palettes_image(request)


def _film_bridge_skills_catalog(request):
    from .film_bridge import skills_api
    return skills_api.skills_catalog(request)


def _film_bridge_skills_selection(request):
    from .film_bridge import skills_api
    return skills_api.skills_selection(request)


def _film_bridge_skills_inject_preview(request):
    from .film_bridge import skills_api
    return skills_api.skills_inject_preview(request)


def review_decision_view(request, batch):
    """M2 B-3：N4.5 三档决议写回 / 读取（GET 读回、POST 写回）。"""
    from . import review_decision_api
    return review_decision_api.dispatch(request, batch)


def review_groups_confirm(request, batch):
    """M2 B-3：确认分组（徽标翻转为「已锁定」）。"""
    from . import review_decision_api
    return review_decision_api.confirm_groups(request, batch)

urlpatterns = [
    path("runs", views.run_list, name="run_list"),                      # GET 列表
    path("runs/create", views.create_run, name="create_run"),           # POST 创建
    path("runs/<int:run_id>", views.run_detail, name="run_detail"),
    path("runs/<int:run_id>/nodes/<str:node_key>/start", views.start_node),
    path("runs/<int:run_id>/nodes/<str:node_key>/collect", views.collect_node),
    path("runs/<int:run_id>/collect-status", views.collect_status),  # R22：采集进度轮询
    path("runs/<int:run_id>/collect-stop", views.collect_stop),      # R22：中止采集
    # 只读预览：收产物**之前**统计本次采集落盘数据（不注册、不改状态、不推进流程）
    path("runs/<int:run_id>/collect-preview", views.collect_preview),
    # 只读媒体下载代理：补 Referer 绕过抖音 play URL 的 403（不注册产物、不改状态）
    path("runs/<int:run_id>/collect-media", views.collect_media_download),
    path("runs/<int:run_id>/resume", views.resume_run),
    path("inbox", views.inbox),
    path("artifacts", views.artifact_list),
    # R24：附件链接（Run 列表主入口）——按 artifact id 下载，附 Run 维度产物清单
    path("artifacts/<int:artifact_id>/download", views.artifact_download),
    # 产物行级预览（分页 + 关键字筛选），严格只读
    path("artifacts/<int:artifact_id>/rows", views.artifact_rows),
    # 媒体产物在线预览（Range 分片流）与目录产物缩略图（R50，2026-11-24）
    path("artifacts/<int:artifact_id>/stream", views.artifact_stream),
    path("artifacts/<int:artifact_id>/thumb", views.artifact_thumb),
    path("runs/<int:run_id>/artifacts", views.run_artifacts),
    # R26：N5「派生指标与候选清单」交付物（Run 列表 N5 节点入口，严格只读）
    path("runs/<int:run_id>/n5/derive", views.run_n5_derive),
    path("runs/<int:run_id>/n5/derive-download", views.run_n5_derive_download),
    path("runs/<int:run_id>/n5/derive-rows", views.run_n5_derive_rows),
    # R49：N5 派生执行（发起 / 状态 / 取消）——原先只能脚本侧手动跑
    path("runs/<int:run_id>/n5/derive/start", views.run_n5_derive_start),
    path("runs/<int:run_id>/n5/derive/status", views.run_n5_derive_status),
    path("runs/<int:run_id>/n5/derive/cancel", views.run_n5_derive_cancel),
    # N6 单条深挖（联调阶段 2）：人工选片闸门 + 交付物只读出口
    path("runs/<int:run_id>/n6/status", views.run_n6_status),
    path("runs/<int:run_id>/n6/select", views.run_n6_select),
    path("runs/<int:run_id>/n6/frame", views.run_n6_frame),
    path("runs/<int:run_id>/n6/download", views.run_n6_download),
    # 2026-11-14：N6 接入平台调度（MediaAdapter 驱动）——发起 / 执行态 / 取消
    path("runs/<int:run_id>/n6/start", views.run_n6_start),
    path("runs/<int:run_id>/n6/exec-status", views.run_n6_exec_status),
    path("runs/<int:run_id>/n6/cancel", views.run_n6_cancel),
    path("runs/<int:run_id>/n7/status", views.run_n7_status),
    path("runs/<int:run_id>/n7/exec-status", views.run_n7_exec_status),
    path("runs/<int:run_id>/n7/start", views.run_n7_start),
    path("runs/<int:run_id>/n7/cancel", views.run_n7_cancel),
    path("runs/<int:run_id>/n7/draft", views.run_n7_draft),
    path("runs/<int:run_id>/n7/card", views.run_n7_card),
    path("runs/<int:run_id>/n7/promote", views.run_n7_promote),
    path("runs/<int:run_id>/n7/download", views.run_n7_download),
    path("browser/state", views.browser_state),
    path("ledger/intent", views.ledger_intent),
    path("ledger/receipt", views.ledger_receipt),
    path("ledger/void", views.ledger_void),          # R56：作废闭环（未执行采集）
    path("ledger", views.ledger_list),
    # R55（2026-11-25）：N8 台账回填入口（预填 14 列 → POST receipt → N8 DONE）
    path("runs/<int:run_id>/ledger/prefill", views.run_ledger_prefill),
    path("compliance/quota", views.compliance_quota),
    path("compliance/breakers", views.compliance_breakers),
    path("compliance/breakers/thaw", views.compliance_thaw),
    path("tasks/<int:task_id>", views.node_detail),
    # N-05a：业务节点命名 / 任务卡 / 浏览器预检（用户视角前端的数据支撑）
    path("node-labels", views.node_labels_view),
    path("task-templates", views.task_templates),
    path("browser/preflight", views.browser_preflight),
    # R21：调试浏览器自动拉起 + 登录态自愈
    path("browser/ensure", views.browser_ensure),            # POST 确保可用（拉起+等就绪）
    path("browser/login-check", views.browser_login_check),  # GET 轻量轮询登录态（扫码等待用）
    # P0：服务四探针（外部依赖三态）+ 人工批准记录
    path("services", views.services, name="services"),
    path("services/check", views.service_check, name="service_check"),
    path("decisions", views.decisions, name="decisions"),
    path("decisions/baseline", views.decision_baseline, name="decision_baseline"),
    # M2 B-2′/B-3：N4.5 三档决议写回（复用 core_decision，不新建 review_decision 表）
    path("reviews/<str:batch>/decision", review_decision_view, name="review_decision"),
    path("reviews/<str:batch>/groups/confirm", review_groups_confirm, name="review_groups_confirm"),
    # P1：再生产轨道（R 链）——按 pipeline 定义动态建节点
    path("runs/remake/create", remake_views.remake_create, name="remake_create"),
    path("runs/<int:run_id>/remake/status", remake_views.remake_status, name="remake_status"),
    # 方案 A（2026-11-26）：后端自动编排 start/status（R0 → 拆解 → R1 → 停 N1）
    path("runs/<int:run_id>/remake/orchestrate/start",
         remake_views.remake_orchestrate_start, name="remake_orchestrate_start"),
    path("runs/<int:run_id>/remake/orchestrate/status",
         remake_views.remake_orchestrate_status, name="remake_orchestrate_status"),
    path("runs/<int:run_id>/remake/nodes/<str:node_key>/start",
         remake_views.remake_start_node, name="remake_start_node"),
    path("runs/<int:run_id>/remake/plan", remake_views.remake_plan, name="remake_plan"),
    path("runs/<int:run_id>/remake/plan/freeze", remake_views.remake_freeze_plan,
         name="remake_freeze_plan"),
    path("runs/<int:run_id>/remake/assets", remake_views.remake_assets, name="remake_assets"),
    # P2：样片（R5）——样片清单（含排队事实）/ 重跑六类质检（不重新出片）
    path("runs/<int:run_id>/remake/samples", remake_views.remake_samples, name="remake_samples"),
    path("runs/<int:run_id>/remake/samples/qa", remake_views.remake_sample_qa,
         name="remake_sample_qa"),
    # P3 · agent B：N7 brief → 创作槽位转换 / 原创风险闸 / 配方版本绑定
    path("runs/<int:run_id>/remake/brief-transform", views.remake_brief_transform,
         name="remake_brief_transform"),
    path("runs/<int:run_id>/remake/recipe-version", views.remake_recipe_version,
         name="remake_recipe_version"),
    # P2：配方能力声明 / 自愈白名单 / 自愈审计（只读）
    path("remake/recipe-capability", views.remake_recipe_capability,
         name="remake_recipe_capability"),
    path("remake/heal-whitelist", views.remake_heal_whitelist, name="remake_heal_whitelist"),
    path("runs/<int:run_id>/remake/heal-log", views.remake_heal_log,
         name="remake_heal_log"),
    # R17：三欠缺点代码侧优化（图 B 对照表「处置」列的落地）
    path("stage-progress", views.stage_progress),   # B11：真聚合，替代 STAGE_FACTS 硬编码
    path("review/reports", views.review_reports),   # B13：N4.5 批次报告只读回看
    # R25：产物分析（服务端执行 N4.5 六段链路）+ 报告下载
    path("runs/<int:run_id>/analyze", views.run_analyze),
    path("runs/<int:run_id>/analyze-status", views.run_analyze_status),
    # 阶段 2（L-5）：取消正在进行的分析
    path("runs/<int:run_id>/analyze-cancel", views.run_analyze_cancel),
    path("review/reports/<str:batch>/download", views.review_report_download),
    # 最终方案 v1.0 §一③：排除词登记表（T1 触发流采集源头防再进）
    path("analysis/exclusions", views.analysis_exclusions),
    # 最终方案 v1.0 §2.4：分组锁定（人工确认闸门，非 M2 三档决议）
    path("review/reports/<str:batch>/groups/lock", views.review_groups_lock),
    path("review/reports/<str:batch>/groups/relock", views.review_groups_relock),
    # 阶段 2：N4.5 批次报告只读详情（页内预览数据源，方案 §3.5）
    # 放在 download 之后声明：`<str:batch>` 不含斜杠，两条路径本身不会互相吞并，
    # 但显式顺序让「带 /download 的先匹配」这件事在代码里一眼可见。
    path("review/reports/<str:batch>", views.review_report_detail),
    # P3 · agent A：知识校准流水线（教程 → 技术声明 → 能力档案版本化）
    # 能力档案是生产真相源：变更一律走「提案 → diff → 批准 → 新版本」，
    # 生产档案原件**永不**被原地改写。
    path("calibration/claims", views.calibration_claims, name="calibration_claims"),
    path("calibration/diff", views.calibration_diff, name="calibration_diff"),
    path("calibration/versions", views.calibration_versions,
         name="calibration_versions"),
    path("calibration/overview", views.calibration_overview,
         name="calibration_overview"),
    path("calibration/propose", views.calibration_propose, name="calibration_propose"),
    path("calibration/approve", views.calibration_approve, name="calibration_approve"),
    path("calibration/apply", views.calibration_apply, name="calibration_apply"),
    # T5 准备入口 · L1 来源选择器（P-① + P-④）：枚举已登记的来源候选 + 三件套齐备度
    # （只返回已登记 Artifact，不扫描工作区任意目录；齐备度/缺口/下一步全由后端判定）
    path("remake/sources/candidates", views.remake_source_candidates,
         name="remake_source_candidates"),
    # 建 Run 前的齐备度判定（态②/态③ 也走后端，不在前端本地推断）
    path("remake/sources/readiness", views.remake_source_readiness,
         name="remake_source_readiness"),
    # T5 准备入口 · P-③：L1 态③ B 站下载（接 core.sources.bili_source 既有实现）
    # 幂等：同 BV + 分 P + 画质命中幂等键 → 不产生第二份文件
    path("remake/sources/bili/download", views.remake_bili_download,
         name="remake_bili_download"),
    # 画布入口（2026-11-28）：workflow JSON 发布到 ComfyUI 用户工作流目录，
    # 前端据此「打开画布」并可在 ComfyUI 中编辑（平台产物仍是唯一真相源）
    path("runs/<int:run_id>/remake/canvas", views.remake_canvas,
         name="remake_canvas"),
    # T5 · 分镜（2026-11-29）：每单元一条创作意图（存 Run.params["storyboard"]；
    # 出片时追加到提示词末尾，不改磁盘上的 workflow）
    path("runs/<int:run_id>/remake/canvas/storyboard",
         views.remake_canvas_storyboard, name="remake_canvas_storyboard"),
    # T5 · 分镜缓存手动失效（2026-11-30）：清掉**失败结果**缓存（配额恢复后重试），
    # 成功结果一律保留（省调用）；人工分镜（Run.params["storyboard"]）不受影响。
    path("runs/<int:run_id>/remake/canvas/storyboard/invalidate",
         views.remake_canvas_storyboard_invalidate,
         name="remake_canvas_storyboard_invalidate"),
    # T5 · 退回重编（2026-11-29）：样片不满意 → R5/R4 回退到 PENDING 重跑
    # （只回退状态，不删样片产物与人工批准记录）
    path("runs/<int:run_id>/remake/nodes/R5/rework", remake_views.remake_rework,
         name="remake_r5_rework"),
    # 原创风险改写证据（2026-11-28）：GET 候选草稿（to 留空待人填）/ POST 写回 brief + 重置 R4
    path("runs/<int:run_id>/remake/risk-evidence", views.remake_risk_evidence,
         name="remake_risk_evidence"),
    # T5 准备入口 · P-②：L3 事实基准一键拆解（decompose → review → apply-review
    # → VLM 描述校验 → 回填 params.breakdown_path → R1 解锁）
    # 形态仿 n5/derive：端点只入队并返回 job_key，前端轮询 status（不在请求里同步跑几十分钟）
    path("runs/<int:run_id>/remake/decompose/start", views.remake_decompose_start,
         name="remake_decompose_start"),
    path("runs/<int:run_id>/remake/decompose/status", views.remake_decompose_status,
         name="remake_decompose_status"),
    path("runs/<int:run_id>/remake/decompose/cancel", views.remake_decompose_cancel,
         name="remake_decompose_cancel"),
    # P3-09 原创工作台只读 bridge API（页面只读投影，不含写端点）
    path("film-bridge/workbench/overview", _film_bridge_workbench_overview,
         name="fb_workbench_overview"),
    path("film-bridge/workbench/collab", _film_bridge_workbench_collab,
         name="fb_workbench_collab"),
    # G-03：某阶段的当前采用稿 + 最新草稿（含正文）—— 只读
    path("film-bridge/workbench/stage-artifact", _film_bridge_stage_artifact,
         name="fb_workbench_stage_artifact"),
    # P2-08：Agent 会话状态（routing + checkpoint）—— GET 读 / POST 写
    path("film-bridge/workbench/agent-state", _film_bridge_agent_state,
         name="fb_workbench_agent_state"),
    path("film-bridge/workbench/knowledge-search", _film_bridge_knowledge_search,
         name="fb_workbench_knowledge_search"),
    # 项目登记：宿主工作区标识 → 平台登记后回传 project_id
    path("film-bridge/projects/register", _film_bridge_register_project,
         name="fb_projects_register"),
    path("film-bridge/projects/lookup", _film_bridge_lookup_project,
         name="fb_projects_lookup"),
    # 最近项目列表（Phase 1 · 1.5）：**强制租户前缀**过滤，不提供全量
    path("film-bridge/projects/list", _film_bridge_list_projects,
         name="fb_projects_list"),
    # G-04：跳过可选步骤（S03 / S06）—— 落 SKIPPED 记录，不建锁
    path("film-bridge/workbench/skip", _film_bridge_skip_stage,
         name="fb_workbench_skip"),
    # 镜头墙前置：S09 镜头清单 → ShotPackage → original 链（O0–O3）
    path("film-bridge/workbench/handoff-original", _film_bridge_workbench_handoff_original,
         name="fb_workbench_handoff_original"),
    # P3-09 写交互：AI 出稿（真实出网）/ 人工采用锁稿（走 P2-06 唯一当前锁）
    path("film-bridge/workbench/generate", _film_bridge_generate_stage,
         name="fb_workbench_generate"),
    # U16 可取消作业（负责人裁决 ①）：与同步 `generate` **并存**，只增不改
    path("film-bridge/workbench/generate-jobs", _film_bridge_start_generation_job,
         name="fb_workbench_start_generation_job"),
    path("film-bridge/workbench/generate-jobs/status", _film_bridge_generation_job_status,
         name="fb_workbench_generation_job_status"),
    path("film-bridge/workbench/generate-jobs/cancel", _film_bridge_cancel_generation_job,
         name="fb_workbench_cancel_generation_job"),
    # S09 第 3 轮：按模型规则编译正式视频提示词（洋子口径的独立动作）
    path("film-bridge/workbench/compile-s09-prompts", _film_bridge_compile_s09_prompts,
         name="fb_workbench_compile_s09_prompts"),
    # S09 第 2 轮：人工确认生成单元（确认后才允许编译正式提示词）
    path("film-bridge/workbench/confirm-s09-units", _film_bridge_confirm_s09_units,
         name="fb_workbench_confirm_s09_units"),
    path("film-bridge/workbench/adopt", _film_bridge_adopt_stage,
         name="fb_workbench_adopt"),
    # 人工修订完整交付稿：新建草稿 + 采用（原稿留历史版本可切回）
    path("film-bridge/workbench/revise", _film_bridge_revise_stage_document,
         name="fb_workbench_revise"),
    # B0（P3-09b）：P3-02/03/04/05 已实现能力的**页面写入口**
    path("film-bridge/workbench/versions", _film_bridge_stage_versions,
         name="fb_workbench_versions"),
    path("film-bridge/workbench/restore", _film_bridge_restore_version,
         name="fb_workbench_restore"),
    path("film-bridge/workbench/mode", _film_bridge_switch_mode,
         name="fb_workbench_mode"),
    path("film-bridge/workbench/workflow", _film_bridge_switch_workflow,
         name="fb_workbench_workflow"),
    path("film-bridge/workbench/constraints", _film_bridge_save_constraints,
         name="fb_workbench_constraints"),
    path("film-bridge/workbench/route", _film_bridge_switch_route,
         name="fb_workbench_route"),
    path("film-bridge/workbench/import", _film_bridge_import_input,
         name="fb_workbench_import"),
    # B1（P4-01/02/03）：资产库 + 本地图片通道 + D10 人工锁
    path("film-bridge/handoff/entries", _film_bridge_handoff_entries,
         name="fb_handoff_entries"),
    path("film-bridge/handoff/original", _film_bridge_handoff_original,
         name="fb_handoff_original"),
    path("film-bridge/shotwall", _film_bridge_shotwall,
         name="fb_shotwall"),
    path("film-bridge/shotwall/retake", _film_bridge_shotwall_retake,
         name="fb_shotwall_retake"),
    path("film-bridge/shotwall/skip", _film_bridge_shotwall_skip,
         name="fb_shotwall_skip"),
    path("film-bridge/timeline/export", _film_bridge_timeline_export,
         name="fb_timeline_export"),
    path("film-bridge/timeline/adopt", _film_bridge_timeline_adopt,
         name="fb_timeline_adopt"),
    path("film-bridge/previz/build", _film_bridge_previz_build,
         name="fb_previz_build"),
    path("film-bridge/previz/export", _film_bridge_previz_export,
         name="fb_previz_export"),
    path("film-bridge/assembly/assemble", _film_bridge_assembly_assemble,
         name="fb_assembly_assemble"),
    path("film-bridge/assembly/r8", _film_bridge_assembly_r8,
         name="fb_assembly_r8"),
    path("film-bridge/workspace/map", _film_bridge_workspace_map,
         name="fb_workspace_map"),
    path("film-bridge/workspace/resolve", _film_bridge_workspace_resolve,
         name="fb_workspace_resolve"),
    path("film-bridge/assembly/export-davinci", _film_bridge_assembly_export_davinci,
         name="fb_assembly_export_davinci"),
    path("film-bridge/assembly/davinci-files", _film_bridge_assembly_davinci_files,
         name="fb_assembly_davinci_files"),
    path("film-bridge/assembly/open-folder", _film_bridge_assembly_open_folder,
         name="fb_assembly_open_folder"),
    path("film-bridge/progress", _film_bridge_progress,
         name="fb_progress"),
    path("film-bridge/assets/overview", _film_bridge_assets_overview,
         name="fb_assets_overview"),
    path("film-bridge/assets/generate", _film_bridge_assets_generate,
         name="fb_assets_generate"),
    path("film-bridge/assets/confirm", _film_bridge_assets_confirm,
         name="fb_assets_confirm"),
    path("film-bridge/assets/select", _film_bridge_assets_select,
         name="fb_assets_select"),
    path("film-bridge/assets/lock", _film_bridge_assets_lock,
         name="fb_assets_lock"),
    path("film-bridge/assets/import", _film_bridge_assets_import,
         name="fb_assets_import"),
    path("film-bridge/assets/file", _film_bridge_assets_file,
         name="fb_assets_file"),
    path("film-bridge/assets/batch-generate", _film_bridge_assets_batch_generate,
         name="fb_assets_batch_generate"),
    path("film-bridge/palettes", _film_bridge_palettes_list,
         name="fb_palettes_list"),
    path("film-bridge/palettes/select", _film_bridge_palettes_select,
         name="fb_palettes_select"),
    path("film-bridge/palettes/import", _film_bridge_palettes_import,
         name="fb_palettes_import"),
    path("film-bridge/director-palettes/scan", _film_bridge_director_palettes_scan,
         name="fb_director_palettes_scan"),
    path("film-bridge/director-palettes/card", _film_bridge_director_palettes_card,
         name="fb_director_palettes_card"),
    path("film-bridge/director-palettes/image", _film_bridge_director_palettes_image,
         name="fb_director_palettes_image"),
    path("film-bridge/skills/catalog", _film_bridge_skills_catalog,
         name="fb_skills_catalog"),
    path("film-bridge/skills/selection", _film_bridge_skills_selection,
         name="fb_skills_selection"),
    path("film-bridge/skills/inject-preview", _film_bridge_skills_inject_preview,
         name="fb_skills_inject_preview"),
    path("film-bridge/master/state", _film_bridge_master_state,
         name="fb_master_state"),
    path("film-bridge/master/mode", _film_bridge_master_mode,
         name="fb_master_mode"),
    path("film-bridge/master/turn", _film_bridge_master_turn,
         name="fb_master_turn"),
    path("film-bridge/master/command", _film_bridge_master_command,
         name="fb_master_command"),
    path("film-bridge/master/tool", _film_bridge_master_tool,
         name="fb_master_tool"),
    path("film-bridge/agent-session/create", _film_bridge_session_create,
         name="fb_agent_session_create"),
    path("film-bridge/agent-session/turn", _film_bridge_session_turn,
         name="fb_agent_session_turn"),
    path("film-bridge/agent-session/cancel", _film_bridge_session_cancel,
         name="fb_agent_session_cancel"),
    path("film-bridge/agent-session/fork", _film_bridge_session_fork,
         name="fb_agent_session_fork"),
    path("film-bridge/agent-session/delete", _film_bridge_session_delete,
         name="fb_agent_session_delete"),
]
