"""B1（P4-01 / P4-02 / P4-03）：资产库与图片通道的 HTTP 出口。

== 端点 ==

* `GET  /api/film-bridge/assets/overview` —— 资产库总览（身份 + 候选版本 + 当前选用）
* `POST /api/film-bridge/assets/generate` —— **本地通道真实出图** ⇒ 登记**候选**（D10）
* `POST /api/film-bridge/assets/confirm`  —— **人工确认**某候选（`human_confirmed`）
* `POST /api/film-bridge/assets/select`   —— **选用**某版本（下游唯一读入口）
* `POST /api/film-bridge/assets/lock`     —— **人工锁整份 manifest**（D10）

== D10 在本模块的三条硬纪律 ==

1. **出图只产候选**：`origin=SYSTEM_AUTO`、`approval=pending`、`locked=False`；
2. **未人工确认不得选用**（`assets.select_revision` 拒绝）；
3. **整份 manifest 锁定要求每条都 `human_confirmed`**（否则 409 拒绝）。

== Q2 决策（负责人 2026-12-08 确认）==

**S07 未人工锁定 ⇒ S08/S09 禁止出稿。** 门禁落在 `generation.py` 的
`generate_stage_for_api`（页面写面路径）；无人值守的 `generate_chain`
保留为**实验路径**，其产出显式标注「非完整人工确认链」。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import assets, image_provider


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _json_only(request) -> Response | None:
    data = request.data
    if isinstance(data, dict) and not hasattr(data, "getlist"):
        return None
    return _blocked("json_body_required",
                    "请求体必须是 application/json（嵌套字段不可用 multipart 表达）")


def _body(request) -> dict:
    data = request.data
    if isinstance(data, dict) and not hasattr(data, "getlist"):
        return data
    return {}


def _image_channel(data: dict):
    """按请求选择出图通道（默认本地 ComfyUI；`provider="workbuddy"` 走 WorkBuddy 会员生图）。

    只增不改：缺省行为与原先逐字一致；指定 WorkBuddy 时**显式使用会员积分**，失败不切通道。
    """
    provider = str(data.get("provider") or "comfyui").strip()
    if provider == "workbuddy":
        def _wb(**kw):
            kw["width"] = int(kw.get("width") or 1024)
            kw["height"] = int(kw.get("height") or 1024)
            kw.pop("steps", None)  # 会员生图由官方调度，无采样步数/种子参数
            kw.pop("seed", None)
            return image_provider.generate_workbuddy_image(**kw)
        return image_provider.workbuddy_endpoint(), _wb
    return image_provider.comfy_endpoint(), image_provider.generate_image


@api_view(["GET"])
def assets_overview(request):
    """GET /api/film-bridge/assets/overview?project_id= —— 资产库总览。"""
    project_id = (request.query_params.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    manifest = assets.manifest_for_stage(project_id)
    return Response({
        "project_id": project_id,
        "assets": assets.asset_overview(project_id),
        "manifest": manifest,
        "manifest_locked": bool(manifest.get("locked")),
        # P4-08：D10 来源摘要（UI 与回执共用同一份事实）
        "provenance": assets.asset_provenance_summary(project_id),
        "d10": {
            "first_image": "自动候选（SYSTEM_AUTO / pending / locked=false）",
            "lock_rule": "人工确认每一条后，才可锁整份 manifest",
            "downstream": "manifest 未锁定时 S08/S09 **不得出稿**（Q2 决策）",
        },
    })


@api_view(["POST"])
def generate_asset(request):
    """POST /api/film-bridge/assets/generate —— **本地通道真实出图** ⇒ 登记候选。

    入参：`{"project_id", "asset_key", "category", "prompt", "width"?, "height"?}`

    * 出图走**本机 ComfyUI**（Q4：本地优先、**不自动切付费**）；
    * 产出**只登记为候选**（`SYSTEM_AUTO` / `pending` / `locked=false`）—— **D10**；
    * **不**自动选用、**不**自动锁定。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    asset_key = str(data.get("asset_key") or "").strip()
    if not asset_key:
        return _blocked("asset_key_missing", "缺 asset_key")
    category = str(data.get("category") or "").strip()
    if not category:
        return _blocked("category_missing", "缺 category（character/scene/prop/storyboard）")
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        return _blocked("prompt_missing", "缺 prompt")

    width = int(data.get("width") or 768)
    height = int(data.get("height") or 768)
    steps = int(data.get("steps") or 8)
    seed = int(data.get("seed") or 0)

    endpoint, generate_fn = _image_channel(data)
    # ⚠️ **绝对路径** —— Django runserver 的工作目录不固定（实测可能是 platform/），
    # 相对路径会让「文件是否真的落盘」变成环境相关问题。
    from pathlib import Path
    repo_root = Path(__file__).resolve().parents[3]
    out_dir = str(repo_root / "platform" / "out" / "projects" / project_id / "assets")
    try:
        result = generate_fn(
            prompt=prompt, output_dir=out_dir, width=width, height=height,
            steps=steps, seed=seed,
            filename_prefix="asset_%s" % asset_key.replace("-", "_"))
    except image_provider.ImageProviderError as exc:
        return _blocked("image_generate_failed", str(exc), 502)

    try:
        candidate = assets.add_candidate(
            project_id=project_id, asset_key=asset_key, category=category,
            origin="SYSTEM_AUTO",
            content_sha256=result["sha256"], path=result["path"],
            width=result["width"], height=result["height"],
            provider=result["provider"], model_id=result["model_id"],
            prompt=prompt,
            display_name=str(data.get("display_name") or ""),
            meta={"endpoint": endpoint.as_dict(), "seed": result["seed"],
                  "elapsed_sec": result["elapsed_sec"]},
        )
    except assets.AssetError as exc:
        return _blocked("asset_rejected", str(exc))

    return Response({
        "project_id": project_id,
        "candidate": candidate.as_dict(),
        "endpoint": endpoint.as_dict(),
        "d10": "本图只登记为**自动候选**；需人工确认并锁整份 manifest 后，S08/S09 才可消费",
        "elapsed_sec": result["elapsed_sec"],
    })


@api_view(["POST"])
def confirm_asset(request):
    """POST /api/film-bridge/assets/confirm —— **人工确认**某候选（D10）。"""
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    revision_id = data.get("revision_id")
    if revision_id in (None, ""):
        return _blocked("revision_id_missing", "缺 revision_id（须明确确认哪一版）")
    approved_by = str(data.get("approved_by") or "").strip()
    if not approved_by:
        return _blocked("approved_by_missing", "缺 approved_by（人工确认必须留真实批准人）")
    try:
        revision_id = int(revision_id)
    except (TypeError, ValueError):
        return _blocked("revision_id_invalid", "revision_id 必须是整数")

    obj = assets.AssetRevision.objects.filter(pk=revision_id).first()
    if obj is None:
        return _blocked("revision_not_found", "资产版本不存在：%d" % revision_id, 404)
    if obj.identity.project_id != project_id:
        return _blocked("revision_project_mismatch", "该资产版本不属于本项目", 409)

    try:
        assets.confirm_candidate(revision_id=revision_id, approved_by=approved_by)
    except assets.AssetError as exc:
        return _blocked("confirm_rejected", str(exc))
    return Response({
        "project_id": project_id,
        "revision_id": revision_id,
        "approval": "human_confirmed",
        "approved_by": approved_by,
        "locked": True,
    })


@api_view(["POST"])
def select_asset(request):
    """POST /api/film-bridge/assets/select —— **选用**某版本（下游唯一读入口）。"""
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    revision_id = data.get("revision_id")
    if revision_id in (None, ""):
        return _blocked("revision_id_missing", "缺 revision_id（须明确选用哪一版）")
    try:
        revision_id = int(revision_id)
    except (TypeError, ValueError):
        return _blocked("revision_id_invalid", "revision_id 必须是整数")
    selected_by = str(data.get("selected_by") or "本人").strip() or "本人"
    expected_revision = data.get("expected_revision")
    if expected_revision not in (None, ""):
        try:
            expected_revision = int(expected_revision)
        except (TypeError, ValueError):
            return _blocked("expected_revision_invalid",
                            "expected_revision 必须是整数（换回 CAS 的版本号）")

    obj = assets.AssetRevision.objects.filter(pk=revision_id).first()
    if obj is None:
        return _blocked("revision_not_found", "资产版本不存在：%d" % revision_id, 404)
    if obj.identity.project_id != project_id:
        return _blocked("revision_project_mismatch", "该资产版本不属于本项目", 409)

    try:
        sel = assets.select_revision(revision_id=revision_id, selected_by=selected_by,
                                     expected_revision=expected_revision)
    except assets.AssetError as exc:
        return _blocked("select_rejected", str(exc), 409)
    return Response({
        "project_id": project_id,
        "selection_id": sel.id,
        "asset_key": sel.identity.asset_key,
        "revision": sel.revision.revision,
        "is_active": sel.is_active,
    })


@api_view(["POST"])
def lock_manifest(request):
    """POST /api/film-bridge/assets/lock —— **人工锁整份 manifest**（D10）。

    * 每条都 `human_confirmed` 才锁得上；否则 409 拒绝；
    * 锁定后 S08/S09 才可消费该 manifest（Q2 决策）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    approved_by = str(data.get("approved_by") or "").strip()
    if not approved_by:
        return _blocked("approved_by_missing", "缺 approved_by（人工锁必须留真实批准人）")
    try:
        manifest = assets.lock_manifest(project_id=project_id, approved_by=approved_by)
    except assets.AssetError as exc:
        return _blocked("manifest_lock_rejected", str(exc), 409)
    return Response({
        "project_id": project_id,
        "manifest": manifest,
        "locked": bool(manifest.get("locked")),
        "note": "manifest 已人工锁定；S08/S09 现在可消费",
    })


# ---------------------------------------------------------------------------
# P4-08 · 四分类导入 / 批量生成
# ---------------------------------------------------------------------------

@api_view(["GET"])
def asset_file(request):
    """GET /api/film-bridge/assets/file?revision_id= —— **读取候选图片字节**。

    用于页面的候选缩略图 / 对比视图，以及 fork「收集到工作区」取图。

    **fail-closed**：
    * 版本不存在 ⇒ 404；
    * 文件路径必须解析到**本项目资产目录内**（防路径穿越 ——
      不接受任何指向项目目录外的路径）；
    * 文件不存在 ⇒ 404（不返回空字节冒充）。
    """
    from pathlib import Path

    revision_id = (request.query_params.get("revision_id") or "").strip()
    if not revision_id:
        return _blocked("revision_id_missing", "缺 revision_id")
    try:
        revision_id = int(revision_id)
    except (TypeError, ValueError):
        return _blocked("revision_id_invalid", "revision_id 必须是整数")

    obj = assets.AssetRevision.objects.filter(pk=revision_id).first()
    if obj is None:
        return _blocked("revision_not_found", "资产版本不存在：%d" % revision_id, 404)
    project_id = obj.identity.project_id

    repo_root = Path(__file__).resolve().parents[3]
    allowed_root = (repo_root / "platform" / "out" / "projects" / project_id).resolve()
    try:
        target = Path(obj.path).resolve()
    except (TypeError, OSError):
        return _blocked("asset_path_invalid", "资产路径不可解析", 404)
    if not str(target).startswith(str(allowed_root)):
        return _blocked("asset_path_out_of_scope",
                        "资产路径不在本项目目录内 —— 拒绝读取", 403)
    if not target.is_file():
        return _blocked("asset_file_missing", "资产文件不存在：%s" % target, 404)

    from django.http import FileResponse
    return FileResponse(target.open("rb"), as_attachment=False,
                        filename=target.name)


@api_view(["POST"])
def import_asset(request):
    """POST /api/film-bridge/assets/import —— **导入用户自有图片**（四分类之一）。

    入参：`{"project_id", "asset_key", "category", "filename", "content_base64",
           "display_name"?, "origin"?}`

    * `origin=user_import`（与自动候选**可区分**）；`approval=pending` ——
      **导入 ≠ 采用**，确认与选用仍是人工动作（D10 同一纪律）；
    * `origin` 可显式给 `SYSTEM_AUTO`（宿主把**画布上已生成的图**同步进来时用，
      来源仍是「系统产出」，不是「用户自己导入」）；缺省仍是 `user_import`。
    * 空内容 / 非法 base64 / 非法类别 ⇒ fail-closed。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    asset_key = str(data.get("asset_key") or "").strip()
    if not asset_key:
        return _blocked("asset_key_missing", "缺 asset_key")
    category = str(data.get("category") or "").strip()
    if not category:
        return _blocked("category_missing", "缺 category（character/scene/prop/storyboard）")
    content_b64 = str(data.get("content_base64") or "").strip()
    if not content_b64:
        return _blocked("content_missing", "缺 content_base64（图片字节）")
    import base64
    import binascii
    try:
        content = base64.b64decode(content_b64, validate=True)
    except (binascii.Error, ValueError):
        return _blocked("content_base64_invalid", "content_base64 不是合法 base64")

    try:
        candidate = assets.import_image_asset(
            project_id=project_id, asset_key=asset_key, category=category,
            filename=str(data.get("filename") or "image.png"),
            content=content,
            display_name=str(data.get("display_name") or ""),
            origin=str(data.get("origin") or "user_import"))
    except assets.AssetError as exc:
        return _blocked("asset_rejected", str(exc))

    return Response({
        "project_id": project_id,
        "candidate": candidate.as_dict(),
        "note": "已导入为**候选**（origin=%s / pending）；确认与选用仍需人工"
                % candidate.origin,
    }, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def batch_generate_assets(request):
    """POST /api/film-bridge/assets/batch-generate —— **批量出图**。

    入参：`{"project_id", "items": [{"asset_key", "category", "prompt",
           "width"?, "height"?}, ...]}`

    * **失败立刻停**（负责人 2026-12-09 决策⑤，对齐参考侧 U11 取证原文
      「**失败停止，不自动重试**」）：任何一张失败 ⇒ **中止本批**，
      未跑的项标 `not_run`（不浪费 GPU）；已成功的候选**保留**（参考侧
      「任务已取消，**已有成果保留**」）—— 失败原因显式带 asset_key，
      **不静默**；
    * 每张都只登记为**候选**（D10 不变）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        return _blocked("items_missing", "缺 items（批量清单，至少一张）")
    if len(items) > 20:
        return _blocked("items_too_many", "单批最多 20 张（防止一次请求占满 GPU 队列）")

    from pathlib import Path
    repo_root = Path(__file__).resolve().parents[3]
    out_dir = str(repo_root / "platform" / "out" / "projects" / project_id / "assets")
    endpoint, generate_fn = _image_channel(data)

    results = []
    ok_count = 0
    aborted = False
    for index, item in enumerate(items):
        if aborted:
            results.append({"index": index,
                            "asset_key": str((item or {}).get("asset_key") or ""),
                            "ok": False,
                            "reason_code": "not_run",
                            "reason_text": "本批已因前一张失败而中止（失败停止，不自动重试）"})
            continue
        if not isinstance(item, dict):
            results.append({"index": index, "ok": False,
                            "reason_code": "item_invalid", "reason_text": "条目必须是对象"})
            aborted = True
            continue
        asset_key = str(item.get("asset_key") or "").strip()
        category = str(item.get("category") or "").strip()
        prompt = str(item.get("prompt") or "").strip()
        if not asset_key or not category or not prompt:
            results.append({"index": index, "asset_key": asset_key, "ok": False,
                            "reason_code": "item_fields_missing",
                            "reason_text": "缺 asset_key / category / prompt"})
            aborted = True
            continue
        try:
            result = generate_fn(
                prompt=prompt, output_dir=out_dir,
                width=int(item.get("width") or 768), height=int(item.get("height") or 768),
                steps=int(item.get("steps") or 8), seed=int(item.get("seed") or 0),
                filename_prefix="asset_%s" % asset_key.replace("-", "_"))
            candidate = assets.add_candidate(
                project_id=project_id, asset_key=asset_key, category=category,
                origin="SYSTEM_AUTO",
                content_sha256=result["sha256"], path=result["path"],
                width=result["width"], height=result["height"],
                provider=result["provider"], model_id=result["model_id"],
                prompt=prompt,
                display_name=str(item.get("display_name") or ""),
                meta={"endpoint": endpoint.as_dict(), "seed": result["seed"],
                      "elapsed_sec": result["elapsed_sec"], "batch_index": index},
            )
            ok_count += 1
            results.append({"index": index, "asset_key": asset_key, "ok": True,
                            "candidate": candidate.as_dict(),
                            "elapsed_sec": result["elapsed_sec"]})
        except (image_provider.ImageProviderError, assets.AssetError) as exc:
            # **失败立刻停**（参考侧口径）：本张显式报错并中止整批。
            code = ("image_generate_failed"
                    if isinstance(exc, image_provider.ImageProviderError)
                    else "asset_rejected")
            results.append({"index": index, "asset_key": asset_key, "ok": False,
                            "reason_code": code, "reason_text": str(exc)})
            aborted = True

    return Response({
        "project_id": project_id,
        "total": len(items),
        "ok": ok_count,
        "failed": sum(1 for r in results if not r["ok"] and r.get("reason_code") != "not_run"),
        "not_run": sum(1 for r in results if r.get("reason_code") == "not_run"),
        "aborted": aborted,
        "results": results,
        "note": "失败立刻停（参考侧口径）：失败张显式报错并中止本批；"
                "已成功的候选保留（已有成果保留，D10 不变）",
    })
