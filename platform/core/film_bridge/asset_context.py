"""P5-00-A：ContextManifest 的**资产来源接线**（关闭 R-2 / P4-09「来源条目」缺口）。

== 缺口是什么 ==

P2-03 的 C1「六类齐备」此前靠 `status="not_used"` 的**事实声明条目**占位
（见 `manifest.ensure_entry_types`）。P4-01/02 落地后，资产库已有真实的
「身份 — 版本 — 选用」三件套（`AssetIdentity` / `AssetRevision` /
`AssetSelection`），但**已选用资产没有进入 ContextManifest** ——
manifest 的 `asset` 类仍是占位条���。这就是 R-2（未闭合）。

== 本模块做什么 ==

1. `collect_asset_context(project_id)` —— 从资产库读**已选用**版本
   （`AssetSelection.is_active=True` 且该版本 `approval=human_confirmed`
   且 `locked=True`）⇒ **included**；
   **未选用的 pending 候选**、**被替代的旧版本**、**其他项目的版本**
   ⇒ **excluded**（逐条带可审计的排除原因）。
2. `binding_asset_entries(bindings)` —— 从 O3 的 BOM 绑定声明生成 asset 条目
   （原创链的资产来源）。
3. `build_source_manifest(...)` —— 组装**完整**的 ContextManifest：
   六类齐备 + 来源条目 + 可重放哈希 + 契约校验（fail-closed）。

== 纪律（与 D10 / P2-03 一致）==

* **未选用候选绝不进消费集**（D10）：pending 一律 excluded，且排除原因
  `draft_unlocked`（未人工确认 ⇒ 未锁）；
* **不放正文**：资产条目只带 identity / revision / hash / 路径元数据，
  **不带 prompt 全文、不带图片字节** ⇒ canary 不会经由 manifest 泄漏；
* **哈希由 P2-03 的验证器算**（`manifest.load_validator()`）——
  本模块**不自己实现**哈希算法（D2 不双写）；
* **不静默降级**：校验不通过 ⇒ 抛 `AssetContextError`，由调用方 fail-closed。
"""
from __future__ import annotations

from typing import Any

__all__ = [
    "AssetContextError",
    "collect_asset_context",
    "binding_asset_entries",
    "build_source_manifest",
    "asset_bindings_for_payload",
]


class AssetContextError(Exception):
    """资产上下文构建失败 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


#: 消费资产的阶段 —— 只有它们才把资产库接进上下文。
#: 依据：Q2 决策（S07 资产清单是 S08/S09 的输入）+ Q2 门禁
#: （S07 未锁 ⇒ S08/S09 不得出稿）。
ASSET_CONSUMING_STAGES = ("S08", "S09")


# ---------------------------------------------------------------------------
# 条目构造
# ---------------------------------------------------------------------------

def _included_entry(*, identity, revision, project_id: str,
                    selected_by: str = "", selected_at: str = "") -> dict:
    """构造一条**真实** asset 条目（included）。

    * `entry_id` 含 identity 的稳定标识与版本号 ⇒ 同一版本不会重复入清单；
    * `version` = 版本号（P2-03 的 C9 要求可解析，非占位符）；
    * `body_hash` = 图片文件的真实 sha256（**内容寻址**，与 `content_hash`
      两个口径分开 —— 后者由 P2-03 的验证器按条目字段算，见 `manifest.py`）。
    """
    return {
        "entry_id": "asset:%s@rev%d" % (identity.asset_key, revision.revision),
        "entry_type": "asset",
        "version": str(revision.revision),
        "body_hash": revision.content_sha256 or "",
        "source_ref": {
            "project_id": project_id,
            "asset_key": identity.asset_key,
            "category": identity.category,
            "identity_id": identity.id,
            "revision_id": revision.id,
            "origin": revision.origin,
            "approval": revision.approval,
            "locked": bool(revision.locked),
            "content_sha256": revision.content_sha256 or "",
            "selected_by": selected_by,
            "selected_at": selected_at,
        },
    }


def _excluded_entry(*, revision, reason: str, project_id: str,
                    identity_project_id: str = "") -> dict:
    """构造一条**排除**条目（excluded）—— 只带元数据，不带正文。"""
    return {
        "entry_id": "asset-rev:%d" % revision.id,
        "entry_type": "asset",
        "exclusion_reason": reason,
        "source_ref": {
            "project_id": identity_project_id or project_id,
            "asset_key": revision.identity.asset_key,
            "category": revision.identity.category,
            "identity_id": revision.identity_id,
            "revision_id": revision.id,
            "origin": revision.origin,
            "approval": revision.approval,
            "locked": bool(revision.locked),
            "content_sha256": revision.content_sha256 or "",
        },
    }


# ---------------------------------------------------------------------------
# ① 资产库 → 上下文条目
# ---------------------------------------------------------------------------

def collect_asset_context(project_id: str) -> tuple[list[dict], list[dict]]:
    """从**资产库**收集 asset 类上下文条目。

    返回 ``(included, excluded)``：

    * `included`：**已选用**的版本（active + 人工确认 + 已锁）。
      ⇒ 未选用候选**不在**这里（不进消费集，D10）；
    * `excluded`：
      - `draft_unlocked` —— 未人工确认 / 未锁的候选（含 pending）；
      - `stale_revision` —— 已被替代的旧版本；
      - `other_project` —— **其他项目**的资产（P3-07 的隔离源③，可审计）。

    ⚠️ 条目**不带正文**（无 prompt 全文、无图片字节）⇒ canary 不会泄漏。
    """
    from . import assets as assets_mod

    included: list[dict] = []
    excluded: list[dict] = []

    active_ids: set[int] = set()
    identity_has_active: set[int] = set()  # 保留：审计「哪些身份有生效选用」

    for sel in (assets_mod.AssetSelection.objects
                .filter(is_active=True, identity__project_id=project_id)
                .select_related("identity", "revision")):
        rev = sel.revision
        active_ids.add(rev.id)
        identity_has_active.add(sel.identity_id)
        if rev.approval != "human_confirmed" or not rev.locked:
            # 纵深防御：未经人工确认 / 未锁的版本**不得**进消费集（D10）。
            excluded.append(_excluded_entry(
                revision=rev, reason="draft_unlocked", project_id=project_id))
            continue
        included.append(_included_entry(
            identity=sel.identity, revision=rev, project_id=project_id,
            selected_by=sel.selected_by or "",
            selected_at=str(sel.selected_at or ""),
        ))

    # 同项目内其余版本：
    #   · **人工确认过但已被替代** ⇒ `stale_revision`（旧版本）；
    #   · **从未人工确认**（pending）⇒ `draft_unlocked`（未锁草稿）。
    # ⚠️ 判据是**该版本自身的确认状态**，不是「这个身份有没有活跃选用」——
    #    否则一个身份下的 pending 候选会被误标成「旧版本」。
    for rev in (assets_mod.AssetRevision.objects
                .filter(identity__project_id=project_id)
                .select_related("identity")
                .order_by("id")):
        if rev.id in active_ids:
            continue
        reason = ("stale_revision" if rev.approval == "human_confirmed"
                  else "draft_unlocked")
        excluded.append(_excluded_entry(
            revision=rev, reason=reason, project_id=project_id))

    # 其他项目的版本：登记为隔离源（可审计；不含正文）
    for rev in (assets_mod.AssetRevision.objects
                .exclude(identity__project_id=project_id)
                .select_related("identity")
                .order_by("id")):
        excluded.append(_excluded_entry(
            revision=rev, reason="other_project", project_id=project_id,
            identity_project_id=rev.identity.project_id))

    return included, excluded


# ---------------------------------------------------------------------------
# ② O3 的 BOM 绑定 → 上下文条目
# ---------------------------------------------------------------------------

def binding_asset_entries(bindings: list[dict]) -> tuple[list[dict], list[dict]]:
    """从 O3 的**绑定声明**生成 asset 条目（原创链的资产来源）。

    * 有 `asset_id` 且在 `[BOM]` 在册 ⇒ **included**（`asset_sha256` 作内容哈希）；
    * `asset_id` 为空（**显式未绑定声明**）⇒ **excluded**
      （`out_of_scope` —— 本次不作为参考图消费，不是漏绑）。

    ⚠️ `[BOM]` 在册性由 O3（`binding.validate_o3`）负责 —— 本函数**不重复校验**，
    只负责把**已通过 O3 校验**的声明落成清单条目。
    """
    included: list[dict] = []
    excluded: list[dict] = []
    for index, row in enumerate(bindings or []):
        if not isinstance(row, dict):
            continue
        asset_id = str(row.get("asset_id") or "").strip()
        slot = str(row.get("slot") or "")
        if not asset_id:
            excluded.append({
                # ⚠️ entry_id 必须唯一（P2-03 的 C6）⇒ 带序号，不只用 slot。
                "entry_id": "asset-binding:%d:%s" % (index, slot or "unnamed"),
                "entry_type": "asset",
                "exclusion_reason": "out_of_scope",
                "source_ref": {
                    "scope": row.get("scope") or "unit",
                    "slot": slot,
                    "unbound_reason": row.get("unbound_reason")
                    or row.get("role") or "no_reference_required",
                    "declaration": row.get("declaration") or "explicit_unbound",
                },
            })
            continue
        sha = str(row.get("asset_sha256") or "")
        included.append({
            "entry_id": "asset-bom:%s@%s" % (asset_id, sha[:12] or "nosha"),
            "entry_type": "asset",
            "version": str(row.get("version") or "1"),
            "body_hash": sha,
            "source_ref": {
                "asset_id": asset_id,
                "scope": row.get("scope") or "unit",
                "slot": slot,
                "asset_sha256": sha,
            },
        })
    return included, excluded


# ---------------------------------------------------------------------------
# ③ 来源清单（原创链）
# ---------------------------------------------------------------------------

def build_source_manifest(*, project_id: str, shot_set_hash: str,
                           source_document: dict | None = None,
                           bindings: list[dict] | None = None,
                           provider_request: dict | None = None,
                           scope: str = "film.original_chain") -> dict:
    """组装**完整的 ContextManifest**（原创链的来源条目）。

    * `source_document`：`{"sha256", "version"?, "source_ref"?}` ——
      来源稿（brief / 剧本 / 已有拆解）的锚点；给了就作为 `document` 条目；
    * `bindings`：O3 的绑定声明 ⇒ `asset` 条目；
    * `project_id` 的**资产库**已选用版本 ⇒ `asset` 条目；
    * 六类齐备由 `manifest.ensure_entry_types` 补事实声明条目。

    返回**已通过 P2-03 契约校验**的 manifest（含 `context_manifest_hash`）。
    校验不通过 ⇒ 抛 `AssetContextError`（fail-closed）。
    """
    from . import manifest as manifest_mod

    validator = manifest_mod.load_validator()

    included: list[dict] = []
    excluded: list[dict] = []

    # ① 来源文档
    if source_document:
        sha = str(source_document.get("sha256") or "")
        if not sha:
            raise AssetContextError(
                "source_document_hash_missing",
                "来源文档必须带 sha256 —— 没有内容锚点就不进依赖清单")
        included.append({
            "entry_id": "doc:source@%s" % (sha[:12]),
            "entry_type": "document",
            "version": str(source_document.get("version") or "1"),
            "body_hash": sha,
            "source_ref": source_document.get("source_ref") or {
                "scope": scope, "sha256": sha,
            },
        })

    # ② 资产库已选用版本
    lib_inc, lib_exc = collect_asset_context(project_id)
    included.extend(lib_inc)
    excluded.extend(lib_exc)

    # ③ O3 绑定声明
    bom_inc, bom_exc = binding_asset_entries(bindings or [])
    included.extend(bom_inc)
    excluded.extend(bom_exc)

    # ④ 六类齐备（事实声明条目；唯一实现）
    included = manifest_mod.ensure_entry_types(included, scope=scope)

    manifest = validator.build_manifest(
        manifest_version="1",
        project_id=project_id,
        shot_set_hash=shot_set_hash,
        included=included,
        excluded=excluded,
        provider_request=dict(provider_request or {}),
    )
    problems = validator.verify_manifest(manifest, strict=True)
    if problems:
        raise AssetContextError(
            "source_manifest_invalid", "；".join(problems))
    return manifest


# ---------------------------------------------------------------------------
# ④ 真实 payload 的资产绑定
# ---------------------------------------------------------------------------

def asset_bindings_for_payload(project_id: str) -> list[dict]:
    """产出**进真实 payload** 的资产绑定列表（只含已选用版本）。

    * 只有 `is_active` + `human_confirmed` + `locked` 的版本进这里；
    * 每条带 `asset_key` / `category` / `revision` / `content_sha256`；
    * **不带 prompt 全文、不带图片字节** ⇒ payload 里没有正文可泄漏。

    这是「manifest 条目 → 真实 payload」的那一段接线：清单负责**可审计**，
    payload 负责**生效**。
    """
    from . import assets as assets_mod

    out: list[dict] = []
    for sel in (assets_mod.AssetSelection.objects
                .filter(is_active=True, identity__project_id=project_id)
                .select_related("identity", "revision")
                .order_by("identity__asset_key")):
        rev = sel.revision
        if rev.approval != "human_confirmed" or not rev.locked:
            continue
        out.append({
            "asset_key": sel.identity.asset_key,
            "category": sel.identity.category,
            "revision": rev.revision,
            "revision_id": rev.id,
            "content_sha256": rev.content_sha256 or "",
            "origin": rev.origin,
        })
    return out
