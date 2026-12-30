"""资产登记（Asset Registry）· P1 修订包 R1。

资产 = 复刻链里「视觉锚点」的中间表示：角色 / 产品 / 场景 / 道具的定妆图。
本地 H3 无 per-shot 参考图绑定（全局参考 ≤9 张），所以资产必须被显式登记、
审核、绑定内容哈希——否则「换内容重演」时无人负责找图、审图、登记。

**契约（Lead 已定，agent 按此实现）**：
- 来源优先级：A 参考片自带帧（成本 0）→ B 自有素材（成本 0）→ C 外部生图（**默认禁用**）；
- `register(...)` 计算**全文件流式 SHA256**（不用前 1MiB、不用路径+大小）；
- 外部生图（origin=external_gen）必须带 `source.approved=true` 才可用，
  且默认拒绝（P0 §10 第 8 条：不得以「图更便宜」为由外接生图）；
- `bindings_for(plan)` 从 ExecutionPlan.reference_bindings 取每项的
  asset_id + content_sha256 + views_used，**缺 asset_id 一律拒绝**（v3 §7.2 铁律 5）；
- 客户素材（material_class=client）默认**不出网**，不得用于外部服务。

**来源 A/B/C 的落地口径**：
| origin | 含义 | 成本 | 默认是否可登记 |
|---|---|---|---|
| `ref_frames` | 参考片自带帧（rea-video 已抽好） | 0 | ✅ 默认优先 |
| `own` | 自有素材（换内容主路径） | 0 | ✅ |
| `external_gen` | 外部生图 | 付费 + 出网 + 肖像风险 | ❌ 默认拒绝，须 `source.approved=true` |

**出网纪律**：客户素材（`material_class=client`）**可以登记**（它是合法的素材
类别），但只能标为 `local_only`；任何试图把它登记成可出网资产的调用一律拒绝
（公理 A4）。出网与否由 `source.egress` 字段承载，供下游守卫链判断。
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from django.conf import settings

from .models import Asset

#: 出网标记取值
EGRESS_LOCAL_ONLY = "local_only"
EGRESS_EXTERNAL_OK = "external_ok"

#: 合法来源（与 Asset.Origin 对齐）
ORIGINS = (Asset.Origin.REF_FRAMES, Asset.Origin.OWN, Asset.Origin.EXTERNAL_GEN)

#: 合法素材级别
MATERIAL_CLASSES = ("public", "own", "client")


class AssetError(Exception):
    """资产不可用 —— fail-closed。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


def resolve_path(path) -> Path:
    """相对路径按工作区根解析（平台约定：产物路径以工作区根为基准）。"""
    p = Path(path)
    if not p.is_absolute():
        p = Path(settings.WORKSPACE_ROOT) / p
    return p


def file_sha256(path) -> str:
    """全文件流式 SHA256。

    **不用「前 1MiB」也不用「路径 + 大小」**——那两种摘要都拦不住「同一路径
    内容被换掉」，而资产的不可变特征正是靠内容哈希钉住的。
    """
    p = resolve_path(path)
    if not p.exists():
        raise AssetError("asset_file_missing", str(p))
    if p.is_dir():
        h = hashlib.sha256()
        for f in sorted(x for x in p.rglob("*") if x.is_file()):
            h.update(f.relative_to(p).as_posix().encode("utf-8"))
            h.update(b"\0")
            h.update(file_sha256(f).encode("ascii"))
            h.update(b"\n")
        return h.hexdigest()
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def register(*, asset_id: str, asset_type: str, path, origin: str,
             views=None, rendering: str = "photoreal", immutable=None, mutable=None,
             source=None, material_class: str = "public", run=None,
             moderation: dict | None = None, slot: str = "", role: str = "",
             egress: str = "auto") -> Asset:
    """登记一个资产。外部生图默认禁用（除非显式 approved）。

    - `slot`：本资产服务的 content_map 槽位（subject / setting / props …），
      资产就绪闸门（R3）按槽位找资产；
    - `egress`：出网标记。`auto` → client 素材记 `local_only`，其余记
      `external_ok`；显式把 client 素材标成可出网 → 拒绝。
    """
    if not asset_id:
        raise AssetError("asset_id_missing", "asset_id 不能为空")
    if origin not in ORIGINS:
        raise AssetError("asset_origin_invalid", "origin=%s 不在 %s 内" % (origin, list(ORIGINS)))
    if material_class not in MATERIAL_CLASSES:
        raise AssetError("asset_material_class_invalid", "material_class=%s 非法" % material_class)
    if origin == Asset.Origin.EXTERNAL_GEN and not (source or {}).get("approved"):
        raise AssetError("external_gen_not_approved",
                         "外部生图默认禁用，须先通过出网/计费/肖像三项评估并显式 approved")

    if material_class == "client":
        if egress not in ("auto", EGRESS_LOCAL_ONLY):
            raise AssetError("client_asset_not_egressable",
                             "客户素材默认仅本地，不得登记为可出网资产")
        egress_value = EGRESS_LOCAL_ONLY
    else:
        egress_value = EGRESS_EXTERNAL_OK if egress in ("auto", EGRESS_EXTERNAL_OK) \
            else EGRESS_LOCAL_ONLY

    src = dict(source or {})
    src.setdefault("origin", origin)
    src["egress"] = egress_value
    if slot:
        src["slot"] = slot
    if role:
        src["role"] = role

    sha = file_sha256(path)
    mod = dict(moderation or {"result": Asset.Moderation.PASS})
    existing = Asset.objects.filter(asset_id=asset_id).first()
    if existing is not None:
        raise AssetError("asset_id_taken", "资产 %s 已登记（不覆盖：资产是不可变事实）" % asset_id)
    # 红队 S4：资产必须落「相对工作区根的 path」——否则哈希钉住了「是什么」，
    # 执行链却找不到「在哪里」，H 分量与真正喂模型的字节完全脱钩。
    rel = _relative_to_workspace(path)
    if Path(rel).is_absolute():
        src["outside_workspace"] = True
    return Asset.objects.create(
        asset_id=asset_id,
        asset_type=asset_type,
        path=rel,
        views=list(views or []),
        rendering=rendering,
        immutable=list(immutable or []),
        mutable=list(mutable or []),
        source=src,
        moderation=mod,
        content_sha256=sha,
        material_class=material_class,
        run=run,
    )


def repo_root() -> Path:
    """仓库根（`config/schemas` 所在目录）。

    **不能**用 `WORKSPACE_ROOT.parent` 推——生产上 WORKSPACE_ROOT 就是仓库根，
    其 parent 是上一级目录（实测会指到 `AI_Ai_Agent`，解析出错误路径）。
    正确口径：向上找第一个**自身含** `config/schemas` 的目录。
    """
    from django.conf import settings
    here = Path(__file__).resolve()
    for base in list(here.parents) + [Path(settings.WORKSPACE_ROOT).resolve()]:
        if (base / "config" / "schemas").is_dir():
            return base
    return Path(settings.WORKSPACE_ROOT).resolve()


def _relative_to_workspace(path) -> str:
    """把路径转成「相对仓库根」的 POSIX 形式（资产路径的口径）。

    - **相对路径**按**仓库根**解析（`out/...` 指仓库根下的 out/）——
      不能用 CWD 解析，测试时 CWD 是 platform/，会得到不存在的 `platform/out/...`；
    - 绝对路径落在仓库根之内 → 转成相对；
    - 落在仓库根之外 → 原样记录并标注 `outside_workspace=true`。
    """
    from django.conf import settings
    p = Path(path)
    root = repo_root()
    if not p.is_absolute():
        p = root / p
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        try:
            return p.resolve().relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
        except ValueError:
            return p.resolve().as_posix()


def egress_of(asset: Asset) -> str:
    """资产的出网标记（缺省按 material_class 推断）。"""
    val = (asset.source or {}).get("egress")
    if val in (EGRESS_LOCAL_ONLY, EGRESS_EXTERNAL_OK):
        return val
    return EGRESS_LOCAL_ONLY if asset.material_class == "client" else EGRESS_EXTERNAL_OK


def egress_allowed(asset: Asset) -> bool:
    """该资产是否允许出网（客户素材恒为否）。"""
    return egress_of(asset) == EGRESS_EXTERNAL_OK


class EgressBlocked(Exception):
    """出网被阻断（客户素材默认仅本地）。"""


def require_egress(assets: list, action: str = "") -> None:
    """出网守卫点（红队 M8）。

    `egress_allowed` 此前**全仓没有消费者**——「客户素材默认不出网」只是一张
    标签，没有任何执行点；P2/P4 接外部调用时会默认放行。

    现在所有「要把素材送到外部服务」的动作都必须先过这道闸：
    出现 client 素材（local_only）即阻断并给出原因码。
    """
    blocked = [a for a in (assets or []) if not egress_allowed(a)]
    if not blocked:
        return
    raise EgressBlocked(
        "egress_blocked: %d 个资产仅限本地（material_class=client），"
        "不得送到外部服务%s"
        % (len(blocked), ("（动作：%s）" % action) if action else "")
        + "：" + "、".join(getattr(a, "asset_id", "?") for a in blocked))


def slot_of(asset: Asset) -> str:
    """本资产服务的 content_map 槽位。"""
    return (asset.source or {}).get("slot") or ""


def view(asset: Asset) -> dict:
    """对外视图（前端只呈现事实，不做判定）。"""
    return {
        "asset_id": asset.asset_id,
        "asset_type": asset.asset_type,
        "views": list(asset.views or []),
        "rendering": asset.rendering,
        "immutable": list(asset.immutable or []),
        "mutable": list(asset.mutable or []),
        "origin": asset.origin,
        "source": dict(asset.source or {}),
        "moderation": dict(asset.moderation or {}),
        "content_sha256": asset.content_sha256,
        "material_class": asset.material_class,
        "slot": slot_of(asset),
        "role": (asset.source or {}).get("role") or "",
        "egress": egress_of(asset),
        "egress_allowed": egress_allowed(asset),
        "usable": asset.is_usable,
        "run_id": asset.run_id,
        "created_at": asset.created_at.isoformat() if asset.created_at else None,
    }


def bindings_for(plan: dict) -> list:
    """从 ExecutionPlan 解析参考图绑定；缺 asset_id / 资产不可用即拒绝。

    v3 §7.2 铁律 5：**无 `asset_id` 的方案不得冻结**。本函数是那条铁律在
    代码里的落点——它只做「追得到、审过、哈希对得上」三件事，任一不成立即抛错。
    """
    out = []
    for rb in (plan.get("reference_bindings") or []):
        slot = rb.get("slot") or ""
        if not slot:
            raise AssetError("binding_without_slot", str(rb))
        aid = rb.get("asset_id")
        if not aid:
            raise AssetError("binding_without_asset_id", "槽位 %s 缺 asset_id" % slot)
        want = rb.get("content_sha256") or ""
        if not want:
            raise AssetError("binding_without_content_sha256", "槽位 %s 缺 content_sha256" % slot)
        asset = Asset.objects.filter(asset_id=aid).first()
        if asset is None:
            raise AssetError("asset_not_found", aid)
        if not asset.is_usable:
            raise AssetError("asset_not_usable", aid)
        if asset.content_sha256 != want:
            raise AssetError("asset_hash_mismatch",
                             "%s：方案记 %s，资产实际 %s" % (aid, want, asset.content_sha256))
        # 红队 H1：**与磁盘上的实际文件比对**。DB 里的哈希只是登记那一刻的快照——
        # 登记后替换文件，冻结照样放行，而执行时用的是被换掉的字节。
        # 哈希必须是「绑定」，不是「快照」。
        actual = _current_file_hash(asset)
        if actual and actual != want:
            raise AssetError("asset_file_changed",
                             "%s：磁盘文件已变（方案记 %s，当前 %s）——哈希必须绑定到字节，"
                             "不能只是登记时的快照" % (aid, want[:12], actual[:12]))
        out.append({
            "slot": slot,
            "asset_id": aid,
            "asset": asset,
            "views_used": list(rb.get("views_used") or []),
            "role": rb.get("role") or "",
            "filename": rb.get("filename") or asset_filename(asset),
            "content_sha256": asset.content_sha256,
            "egress": egress_of(asset),
            "egress_allowed": egress_allowed(asset),
        })
    return out


def _abs_asset_path(asset: Asset) -> Path:
    """资产的绝对路径：相对路径按**仓库根**解析，绝对路径直接用。"""
    from django.conf import settings
    if not asset.path:
        return Path("")
    p = Path(asset.path)
    if p.is_absolute():
        return p
    cand = repo_root() / asset.path
    if cand.exists():
        return cand
    from django.conf import settings
    return Path(settings.WORKSPACE_ROOT) / asset.path


def _current_file_hash(asset: Asset) -> str | None:
    """资产当前磁盘文件的哈希（文件缺失 → None，交给调用方判定）。"""
    if not asset.path:
        return None
    p = _abs_asset_path(asset)
    if not p.is_file():
        return None
    return file_sha256(p)


def asset_filename(asset: Asset) -> str:
    """ComfyUI input 目录里的文件名（工作流 LoadImage 用）。

    红队 S4：文件名必须来自**资产登记的真实路径**，不能回落成槽位名——
    槽位名（"subject"）在 ComfyUI/input 里根本不存在，工作流会指向空文件。
    """
    if not asset.path:
        return ""
    return Path(asset.path).name


def comfyui_input_dir() -> Path:
    """ComfyUI 的 input 目录（便携版默认位置；可用环境变量覆盖）。

    测试环境用 `COMFYUI_INPUT_DIR` 指向临时目录——否则测试资产无法发布。
    """
    env = os.environ.get("COMFYUI_INPUT_DIR")
    if env:
        return Path(env)
    return Path(r"D:\MiniMaxH3_ComfyUI\ComfyUI_windows_portable\ComfyUI\input")


def comfyui_input_path(filename: str) -> Path:
    return comfyui_input_dir() / filename


def publish_to_comfyui_input(asset: Asset) -> str:
    """把资产文件复制到 ComfyUI input/，返回文件名。

    红队 S4：工作流的 LoadImage 指向 ComfyUI input 里的文件——文件必须**真的在那儿**。
    复制后返回的文件名与哈希以**拷贝结果**为准（登记时的 path 可能已被替换）。
    """
    import shutil
    if not asset.path:
        return ""
    src = _abs_asset_path(asset)
    if not src.is_file():
        return ""
    fname = src.name
    dst = comfyui_input_path(fname)
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not (dst.is_file() and file_sha256(dst) == file_sha256(src)):
            shutil.copy2(src, dst)
    except OSError:
        return ""
    return fname


def by_slot(run, slots: list) -> dict:
    """按槽位找可用的已登记资产（资产就绪闸门用）。

    口径（v3 §8.4「共享本体」）：先看**本 Run 登记的**资产；本 Run 没有时回落到
    **全局同槽位的可用资产**——同一张定妆图可以被多个 Run 复用（引用计数，不复制
    物理文件）。

    只认**已审通过 + 有内容哈希**的资产；外部生图未放行的一律不算。
    """
    out = {}
    for asset in Asset.objects.filter(run=run):
        if not asset.is_usable:
            continue
        s = slot_of(asset)
        if s and s in slots and s not in out:
            out[s] = asset
    missing = [s for s in slots if s not in out]
    if missing:
        for asset in Asset.objects.all():
            if not asset.is_usable:
                continue
            s = slot_of(asset)
            if s and s in missing and s not in out:
                out[s] = asset
    return out


def by_run_slot(run, slots: list) -> dict:
    """按槽位找**本 Run 登记的**可用资产（**不做跨 Run 回落**）。

    **为什么需要这个函数**（2026-11-28 实测事故）：
    `by_slot()` 在「本 Run 没有资产」时会回落到**全局同槽位**的资产。库里恰好
    只剩 P2 测试遗留的《在逃公主》资产（`out/p2/assets/zaotao_ref_*.png`），
    于是 Run#118（抖音 dy-7694187934047636736）的 subject / setting 被绑成了
    **别的视频**的图——提示词写「灰发男孩 / 昏暗古老石质走廊」，喂进去的却是
    「金发女性 + 白玫瑰」，文字与图像直接矛盾。

    跨 Run 复用「**同一个源视频**」的资产仍然允许（v3 §8.4 共享本体），
    但那必须由调用方显式按来源视频匹配（见 `core.ref_frame_assets.shared_for`），
    不能靠「同槽位」这种弱条件兜底。
    """
    out = {}
    for asset in Asset.objects.filter(run=run):
        if not asset.is_usable:
            continue
        s = slot_of(asset)
        if s and s in slots and s not in out:
            out[s] = asset
    return out


# ------------------------------------------------------------------ 单元级
def unit_ref_asset_id(run, unit_id: str, slot: str) -> str:
    """单元级参考图的资产 id（**全局唯一** → 必须带单元标识）。

    例：`run118-G3-subject-ref`。

    **为什么不能沿用 Run 级 id**（`run118-subject-ref`）：`asset_id` 全局唯一，
    单元级资产与 Run 级资产若共用 id，要么互相覆盖，要么第二个登记直接
    `asset_id_taken` 报错。
    """
    uid = re.sub(r"[^A-Za-z0-9]+", "-", str(unit_id or "X")).strip("-").upper() or "X"
    return "run%s-%s-%s-ref" % (int(getattr(run, "id", 0) or 0), uid, slot)


def unit_slot_of(asset: Asset) -> str:
    """单元级资产的槽位（subject / setting）。

    单元级资产的 `source["slot"]` **故意留空**（否则 Run 级槽位检索会捡走
    某个单元的帧当作「整个 Run 的身份图」——那正是 2026-11-30 要根治的缺陷），
    槽位记在 `source["unit_slot"]`。
    """
    return (asset.source or {}).get("unit_slot") or ""


def unit_of(asset: Asset) -> str:
    """单元级资产所属的单元 id（Run 级资产返回空串）。"""
    return (asset.source or {}).get("unit_id") or ""


def by_unit_slot(run, unit_id: str, slots: list) -> dict:
    """按 **(Run, 单元, 槽位)** 找可用的单元级资产。

    与 `by_run_slot()` 的区别：**按单元隔离**——Run#118 的每个单元各有自己的
    参考图，不得互相借用（借用 = 全 Run 共用同一张图 = 复刻失去意义）。
    """
    out = {}
    for asset in Asset.objects.filter(run=run):
        if not asset.is_usable:
            continue
        if unit_of(asset) != str(unit_id):
            continue
        s = unit_slot_of(asset)
        if s and s in slots and s not in out:
            out[s] = asset
    return out


def unit_bindings_for(plan: dict) -> list:
    """校验 plan 里**每个单元**的参考图绑定（与 `bindings_for()` 同口径）。

    v3 §7.2 铁律 5（「无 asset_id 的方案不得冻结」）同样适用于**单元级**绑定：
    单元的参考图必须追得到资产、审过、哈希对得上，且**磁盘上的字节没被换过**。
    """
    out = []
    for u in (plan.get("units") or []):
        uid = u.get("id")
        for rb in (u.get("reference_bindings") or []):
            slot = rb.get("slot") or ""
            if not slot:
                raise AssetError("binding_without_slot", str(rb))
            aid = rb.get("asset_id")
            if not aid:
                raise AssetError("binding_without_asset_id",
                                 "单元 %s 的槽位 %s 缺 asset_id" % (uid, slot))
            want = rb.get("content_sha256") or ""
            if not want:
                raise AssetError("binding_without_content_sha256",
                                 "单元 %s 的槽位 %s 缺 content_sha256" % (uid, slot))
            asset = Asset.objects.filter(asset_id=aid).first()
            if asset is None:
                raise AssetError("asset_not_found", aid)
            if not asset.is_usable:
                raise AssetError("asset_not_usable", aid)
            if asset.content_sha256 != want:
                raise AssetError("asset_hash_mismatch",
                                 "单元 %s：方案记 %s，资产实际 %s"
                                 % (uid, want, asset.content_sha256))
            actual = _current_file_hash(asset)
            if actual and actual != want:
                raise AssetError("asset_file_changed",
                                 "单元 %s：磁盘文件已变（方案记 %s，当前 %s）"
                                 % (uid, want[:12], actual[:12]))
            out.append({"unit": uid, "slot": slot, "asset_id": aid,
                        "asset": asset, "filename": rb.get("filename")
                        or asset_filename(asset)})
    return out
