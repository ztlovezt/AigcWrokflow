"""P4-01 / P4-02：本剧资产库（Y11）—— 资产身份、版本、选用 + **D10 人工锁**。

== 为什么需要新模型 ==

既有 `core.Asset` 是 **T5 生产侧**资产（Run / Decision / 回执链的一部分，
`material_class` / `moderation` / `content_sha256`），语义是「已批准的生产产物」。
P4-01 要的是**创作态**资产（三类：角色卡 / 场景 / 道具 / 分镜图）的
「身份 — 版本 — 选用」三件套 —— 与 T5 资产**不是同一件事**。
因此**新建三个模型**，**不改**既有 `core_asset`（避免动 T5 证据链）。

== D10（本项目与参考侧的有意差异，负责人 2026-12-06 已确认）==

* 参考侧：「第一张生出来的图会自动帮你锁定采用」；
* 本项目：**首图自动候选 + AssetManifest 人工锁** ——
  首张标 `SYSTEM_AUTO`，**未人工确认时 S08/S09 不得消费**。

== 语义层三条硬规则（全部 fail-closed）==

1. `AssetSelection` 是**下游唯一读入口** —— 下游读 Selection，**不读「最新图」**；
2. `AssetRevision.locked=True` ⇒ 必须 `approved_by` 非空（人工锁）；
3. 整份 `AssetManifest` 的 `locked=True` ⇒ **每一条** entry 都必须
   `approval=human_confirmed`；否则拒绝锁（语义层与 `stages.py` S07 规则一致）。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from django.db import models


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------

class AssetIdentity(models.Model):
    """**资产身份** —— 「这是哪个资产」（角色卡 / 场景 / 道具 / 分镜图）。

    * `asset_key` 唯一（项目内稳定标识，形如 `CHAR-courier`）；
    * `category` 取值受控（四类：character / scene / prop / storyboard）；
    * 一个 Identity 有**多个** `AssetRevision`（P4-02 的「候选版本」）。
    """

    CATEGORY_CHOICES = (
        ("character", "角色卡"),
        ("scene", "场景"),
        ("prop", "道具"),
        ("storyboard", "分镜图"),
    )

    project_id = models.CharField(max_length=64, db_index=True)
    asset_key = models.CharField(max_length=128)
    category = models.CharField(max_length=16, choices=CATEGORY_CHOICES)
    display_name = models.CharField(max_length=200, blank=True, default="")
    prompt_ir = models.JSONField(default=dict, blank=True)
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "core_assetidentity"
        unique_together = [("project_id", "asset_key")]
        ordering = ["-id"]

    def __str__(self) -> str:
        return "%s/%s" % (self.project_id, self.asset_key)


class AssetRevision(models.Model):
    """**资产版本** —— 一次生成/导入产出的一个候选版本。

    * `origin` 取值受控：`SYSTEM_AUTO`（系统自动候选）/ `user_import`（用户导入）
      / `generated`（人工触发生成）；
    * `approval` 取值受控：`pending` / `human_confirmed`；
    * `locked=True` ⇒ 必须有人工批准者（**不得**把自动候选伪装成已批准）。
    """

    ORIGIN_CHOICES = (
        ("SYSTEM_AUTO", "系统自动候选"),
        ("user_import", "用户导入"),
        ("generated", "人工触发生成"),
    )
    APPROVAL_CHOICES = (
        ("pending", "待确认"),
        ("human_confirmed", "人工已确认"),
    )

    identity = models.ForeignKey(AssetIdentity, on_delete=models.PROTECT,
                                 related_name="revisions")
    revision = models.IntegerField(default=1)
    origin = models.CharField(max_length=16, choices=ORIGIN_CHOICES)
    approval = models.CharField(max_length=16, choices=APPROVAL_CHOICES, default="pending")
    approved_by = models.CharField(max_length=64, blank=True, default="")
    approved_at = models.DateTimeField(null=True, blank=True)
    content_sha256 = models.CharField(max_length=64, blank=True, default="")
    path = models.CharField(max_length=500, blank=True, default="")
    width = models.IntegerField(default=0)
    height = models.IntegerField(default=0)
    provider = models.CharField(max_length=64, blank=True, default="")
    model_id = models.CharField(max_length=128, blank=True, default="")
    prompt = models.TextField(blank=True, default="")
    locked = models.BooleanField(default=False)
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "core_assetrevision"
        ordering = ["-revision", "-id"]

    def __str__(self) -> str:
        return "%s#%d" % (self.identity.asset_key, self.revision)


class AssetSelection(models.Model):
    """**资产选用** —— 下游（ShotPackage / S08 / S09）读的是**这里**，不是「最新图」。

    * 每个 (identity, revision) 唯一 ⇒ 同一版本不会被两个选用行同时指向；
    * `is_active` 标记该身份**当前生效**的版本（下游只读 active 行）。
    """

    identity = models.ForeignKey(AssetIdentity, on_delete=models.PROTECT,
                                 related_name="selections")
    revision = models.ForeignKey(AssetRevision, on_delete=models.PROTECT,
                                 related_name="selections")
    is_active = models.BooleanField(default=True)
    selected_by = models.CharField(max_length=64, blank=True, default="")
    selected_at = models.DateTimeField(auto_now_add=True)
    meta = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "core_assetselection"
        unique_together = [("identity", "revision")]
        ordering = ["-id"]

    def __str__(self) -> str:
        return "%s→rev%d" % (self.identity.asset_key, self.revision.revision)


# ---------------------------------------------------------------------------
# 业务接口
# ---------------------------------------------------------------------------

class AssetError(Exception):
    """fail-closed：资产库拒绝。"""


@dataclass
class AssetCandidate:
    """一个候选版本的登记结果。"""

    identity_id: int
    asset_key: str
    revision_id: int
    revision: int
    origin: str
    approval: str
    locked: bool
    content_sha256: str
    path: str

    def as_dict(self) -> dict:
        return {
            "identity_id": self.identity_id,
            "asset_key": self.asset_key,
            "revision_id": self.revision_id,
            "revision": self.revision,
            "origin": self.origin,
            "approval": self.approval,
            "locked": self.locked,
            "content_sha256": self.content_sha256,
            "path": self.path,
        }


def sha256_of_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def get_or_create_identity(*, project_id: str, asset_key: str, category: str,
                           display_name: str = "", prompt_ir: dict | None = None) -> AssetIdentity:
    """取或建**资产身份**（幂等）。非法 category ⇒ fail-closed。"""
    if category not in dict(AssetIdentity.CATEGORY_CHOICES):
        raise AssetError("非法资产类别：%r（只能是 character/scene/prop/storyboard）" % category)
    if not (asset_key or "").strip():
        raise AssetError("asset_key 不能为空")
    obj, _ = AssetIdentity.objects.get_or_create(
        project_id=project_id, asset_key=asset_key.strip(),
        defaults={"category": category, "display_name": display_name,
                  "prompt_ir": dict(prompt_ir or {})},
    )
    if obj.category != category:
        raise AssetError("资产 %s 的类别不可变更（既有 %s ≠ 请求 %s）"
                         % (asset_key, obj.category, category))
    return obj


def add_candidate(*, project_id: str, asset_key: str, category: str,
                  origin: str, content_sha256: str = "", path: str = "",
                  width: int = 0, height: int = 0, provider: str = "",
                  model_id: str = "", prompt: str = "",
                  display_name: str = "", prompt_ir: dict | None = None,
                  meta: dict | None = None) -> AssetCandidate:
    """登记一个**候选版本**（不自动锁、不自动选用）。

    * `origin=SYSTEM_AUTO` ⇒ `approval=pending`、`locked=False`（**D10**）；
    * 版本号按该 identity 递增；
    * **不创建** `AssetSelection`（采用是人工动作）。
    """
    if origin not in dict(AssetRevision.ORIGIN_CHOICES):
        raise AssetError("非法 origin：%r" % origin)
    identity = get_or_create_identity(project_id=project_id, asset_key=asset_key,
                                      category=category, display_name=display_name,
                                      prompt_ir=prompt_ir)
    last = AssetRevision.objects.filter(identity=identity).order_by("-revision").first()
    revision_no = (last.revision + 1) if last else 1
    obj = AssetRevision.objects.create(
        identity=identity, revision=revision_no, origin=origin,
        approval="pending", approved_by="", locked=False,
        content_sha256=content_sha256, path=path, width=width, height=height,
        provider=provider, model_id=model_id, prompt=prompt,
        meta=dict(meta or {}),
    )
    return AssetCandidate(
        identity_id=identity.id, asset_key=identity.asset_key,
        revision_id=obj.id, revision=obj.revision, origin=obj.origin,
        approval=obj.approval, locked=obj.locked,
        content_sha256=obj.content_sha256, path=obj.path,
    )


def confirm_candidate(*, revision_id: int, approved_by: str,
                      content_sha256: str = "") -> AssetRevision:
    """**人工确认**一个候选版本（D10 的人工动作）。

    * 必须有**真实**批准者（不伪造）；
    * 确认后 `approval=human_confirmed`、`locked=True`；
    * 已确认过的版本再确认 ⇒ 幂等返回。
    """
    obj = AssetRevision.objects.filter(pk=revision_id).first()
    if obj is None:
        raise AssetError("资产版本不存在：%d" % revision_id)
    if not (approved_by or "").strip():
        raise AssetError("approved_by 不能为空 —— 人工锁必须留真实批准人（D10）")
    if obj.approval == "human_confirmed":
        return obj
    from django.utils import timezone
    obj.approval = "human_confirmed"
    obj.approved_by = approved_by.strip()
    obj.approved_at = timezone.now()
    obj.locked = True
    if content_sha256:
        obj.content_sha256 = content_sha256
    obj.save(update_fields=["approval", "approved_by", "approved_at", "locked",
                            "content_sha256"])
    return obj


def select_revision(*, revision_id: int, selected_by: str,
                    expected_revision: int | None = None) -> AssetSelection:
    """**选用**某版本（下游唯一读入口）。

    * 同一 identity 的旧选用行 `is_active=False`（**不删除**，可回看）；
    * **未人工确认的版本不得被选用**（D10：未锁候选不进下游）；
    * **P5-00 补齐（负责人 2026-12-09 决策④）**：`expected_revision` 做**换回 CAS** ——
      客户端把「当前看到的选用版本号」带上，与库里 active 行的 revision 不一致
      ⇒ 抛 `AssetError("selection_conflict")`（**不静默覆盖**别人的新选用）。
      对齐参考侧换回语义（换回 = 再次 adopt + `expectedBindingVersion` CAS，
      见 BC-005「参考侧取证」）；`None` = 不要求校验（新选场景）。
    """
    obj = AssetRevision.objects.filter(pk=revision_id).first()
    if obj is None:
        raise AssetError("资产版本不存在：%d" % revision_id)
    if obj.approval != "human_confirmed":
        raise AssetError("资产版本未经人工确认，不得选用（D10）：rev %d approval=%s"
                         % (obj.revision, obj.approval))
    identity = obj.identity
    current = AssetSelection.objects.filter(identity=identity, is_active=True).first()
    if expected_revision is not None:
        current_rev = current.revision.revision if current is not None else 0
        if int(expected_revision) != int(current_rev):
            raise AssetError(
                "selection_conflict：选用基准已变化（期望 rev %d，实际 rev %d）——"
                " 请刷新页面重试，不得静默覆盖（换回 CAS）"
                % (int(expected_revision), int(current_rev)))
    AssetSelection.objects.filter(identity=identity, is_active=True).update(is_active=False)
    sel, _ = AssetSelection.objects.get_or_create(
        identity=identity, revision=obj,
        defaults={"is_active": True, "selected_by": selected_by},
    )
    if not sel.is_active:
        sel.is_active = True
        sel.selected_by = selected_by
        sel.save(update_fields=["is_active", "selected_by"])
    return sel


def active_selection(project_id: str, category: str = "") -> list[dict]:
    """下游读法：**只读 active 的 Selection**，不读「最新图」。"""
    qs = AssetSelection.objects.filter(is_active=True, identity__project_id=project_id)
    if category:
        qs = qs.filter(identity__category=category)
    out = []
    for sel in qs.select_related("identity", "revision"):
        out.append({
            "asset_key": sel.identity.asset_key,
            "category": sel.identity.category,
            "display_name": sel.identity.display_name,
            "revision": sel.revision.revision,
            "revision_id": sel.revision_id,
            "approval": sel.revision.approval,
            "locked": sel.revision.locked,
            "origin": sel.revision.origin,
            "content_sha256": sel.revision.content_sha256,
            "path": sel.revision.path,
            "width": sel.revision.width,
            "height": sel.revision.height,
        })
    return out


def manifest_for_stage(project_id: str, stage: str = "S07") -> dict:
    """产出 **AssetManifest**（与 S07 的 `asset_manifest` 同构）。

    == 条目集合的口径（P4-02 验收「锁后再生图只增候选」）==

    条目 = **已选用的版本**（下游 S08/S09 真正消费的那一份）。
    **未选用的候选不进 manifest**，只出现在 `pending_candidates` 里供页面提示。

    为什么不是「全部候选」：
    若未选用的 pending 候选也进 manifest 并参与锁定判定，则
    「锁后再出一张图」会**立刻把已锁清单变成未锁** —— 与 P4-02 验收
    「锁后再生图只增候选」直接矛盾（2026-12-08 实测踩过）。

    * `locked=True` ⇒ **每一条**都 `approval=human_confirmed`
      （选用动作本身已强制「未确认不得选用」，此处是纵深防御）；
    * `entries` 为空 ⇒ `locked=False`（还没做资产这一步 ⇒ 下游不得出稿）。
    """
    entries = []
    for sel in AssetSelection.objects.filter(
            is_active=True, identity__project_id=project_id
    ).select_related("identity", "revision"):
        entries.append({
            "asset_id": sel.identity.asset_key,
            "category": sel.identity.category,
            "origin": sel.revision.origin,
            "approval": sel.revision.approval,
            "approved_by": sel.revision.approved_by,
            "content_sha256": sel.revision.content_sha256,
            "revision": sel.revision.revision,
            "is_selected": True,
        })

    # 未选用的候选（**不阻断锁定**，只提示）
    pending_candidates = []
    for identity in AssetIdentity.objects.filter(project_id=project_id).order_by("id"):
        if AssetSelection.objects.filter(identity=identity, is_active=True).exists():
            continue
        latest = AssetRevision.objects.filter(identity=identity).order_by("-revision").first()
        if latest is None:
            continue
        pending_candidates.append({
            "asset_id": identity.asset_key,
            "category": identity.category,
            "origin": latest.origin,
            "approval": latest.approval,
            "revision": latest.revision,
        })

    all_confirmed = bool(entries) and all(e["approval"] == "human_confirmed" for e in entries)
    return {
        "entries": entries,
        "locked": all_confirmed,
        "counts_as_lock": bool(entries),
        "pending_candidates": pending_candidates,
    }


def lock_manifest(*, project_id: str, approved_by: str) -> dict:
    """**人工锁定整份 manifest**（D10）。

    * manifest 的条目 = **已选用版本**（见 `manifest_for_stage` 的口径说明）；
    * 选用动作已强制「未人工确认不得选用」⇒ 正常路径下条目必然全部已确认；
      此处再校验一次是**纵深防御**（防止绕过 API 直接写库造成的不一致）；
    * 锁定时把各选用版本的 `approved_by` 写上。
    """
    if not (approved_by or "").strip():
        raise AssetError("approved_by 不能为空 —— 人工锁必须留真实批准人（D10）")
    manifest = manifest_for_stage(project_id)
    if not manifest["entries"]:
        raise AssetError("资产清单为空，无法锁定（先出稿、确认并选用资产）")
    pending = [e["asset_id"] for e in manifest["entries"] if e["approval"] != "human_confirmed"]
    if pending:
        raise AssetError("以下资产未经人工确认，整份 manifest 不得锁定（D10）：%s"
                         % "、".join(pending))
    for sel in AssetSelection.objects.filter(
            is_active=True, identity__project_id=project_id).select_related("revision"):
        rev = sel.revision
        if not rev.approved_by:
            rev.approved_by = approved_by.strip()
            rev.approved_at = rev.approved_at or _now()
            rev.locked = True
            rev.save(update_fields=["approved_by", "approved_at", "locked"])
    return manifest_for_stage(project_id)


def _now():
    from django.utils import timezone
    return timezone.now()


def asset_overview(project_id: str) -> list[dict]:
    """资产库总览（按身份聚合：候选版本数 / 当前选用 / 是否全确认）。"""
    out = []
    for identity in AssetIdentity.objects.filter(project_id=project_id).order_by("id"):
        revs = list(AssetRevision.objects.filter(identity=identity).order_by("-revision"))
        sel = AssetSelection.objects.filter(identity=identity, is_active=True).first()
        out.append({
            "asset_key": identity.asset_key,
            "category": identity.category,
            "display_name": identity.display_name,
            "candidate_count": len(revs),
            "candidates": [{
                "revision_id": r.id,
                "revision": r.revision,
                "origin": r.origin,
                "approval": r.approval,
                "locked": r.locked,
                "content_sha256": r.content_sha256,
                "path": r.path,
                "provider": r.provider,
                "model_id": r.model_id,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            } for r in revs],
            "selected_revision": sel.revision.revision if sel else 0,
            "selected_revision_id": sel.revision_id if sel else 0,
            "all_confirmed": bool(revs) and all(r.approval == "human_confirmed" for r in revs),
        })
    return out


# ---------------------------------------------------------------------------
# P4-08 · 四分类导入（用户自有图片）
# ---------------------------------------------------------------------------

#: 导入图片的落盘目录（项目资产目录下的 imports 子目录）
def _imports_dir(project_id: str):
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[3]
    out = root / "platform" / "out" / "projects" / project_id / "assets" / "imports"
    out.mkdir(parents=True, exist_ok=True)
    return out


def import_image_asset(*, project_id: str, asset_key: str, category: str,
                       filename: str, content: bytes,
                       display_name: str = "", origin: str = "user_import") -> AssetCandidate:
    """把**用户自有图片**导入资产库（四分类之一）。

    * `origin=user_import`（与 `SYSTEM_AUTO` / `generated` **可区分** ——
      D10 差异在数据层就可辨识）；
    * `approval=pending` —— 与生成候选同一纪律：**采用须人工**，
      不因为是用户自己导入的就自动确认（导入 ≠ 采用）；
    * 内容 sha256 按字节实算（不伪造）；
    * 空内容 / 非法类别 ⇒ fail-closed。
    """
    if not content:
        raise AssetError("导入内容为空 —— 不得登记无字节的资产")
    safe_name = "".join(c if (c.isalnum() or c in "._-") else "_" for c in (filename or "image.png"))
    digest = hashlib.sha256(content).hexdigest()
    target = _imports_dir(project_id) / ("%s_%s" % (digest[:12], safe_name))
    target.write_bytes(content)
    return add_candidate(
        project_id=project_id, asset_key=asset_key, category=category,
        origin=origin, content_sha256=digest, path=str(target),
        display_name=display_name,
        meta={"import_filename": filename or "image.png", "bytes": len(content)},
    )


# ---------------------------------------------------------------------------
# P4-08 · D10 来源摘要（回执 / 页面可辨识）
# ---------------------------------------------------------------------------

def asset_provenance_summary(project_id: str) -> dict:
    """项目资产的 **D10 来源摘要**（回执与页面共用同一份事实）。

    返回：
    * `by_origin`：各来源的候选数（`SYSTEM_AUTO` / `user_import` / `generated`）；
    * `by_approval`：各确认状态的候选数（`pending` / `human_confirmed`）；
    * `manifest_locked`：当前清单是否已人工锁定；
    * `system_auto_pending`：仍待确认的**自动候选**数 ——
      这是 D10「首图只自动候选」是否仍在生效的直接证据。
    """
    by_origin: dict[str, int] = {}
    by_approval: dict[str, int] = {}
    system_auto_pending = 0
    qs = AssetRevision.objects.filter(identity__project_id=project_id)
    for row in qs.values("origin", "approval"):
        by_origin[row["origin"]] = by_origin.get(row["origin"], 0) + 1
        by_approval[row["approval"]] = by_approval.get(row["approval"], 0) + 1
        if row["origin"] == "SYSTEM_AUTO" and row["approval"] == "pending":
            system_auto_pending += 1
    manifest = manifest_for_stage(project_id)
    return {
        "project_id": project_id,
        "by_origin": by_origin,
        "by_approval": by_approval,
        "manifest_locked": bool(manifest.get("locked")),
        "system_auto_pending": system_auto_pending,
        "d10_note": "首图只自动候选（SYSTEM_AUTO/pending）；采用须人工；"
                    "清单人工锁定后 S08/S09 才可出稿",
    }
