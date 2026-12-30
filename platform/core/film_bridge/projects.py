"""项目登记：宿主工作区标识 → 平台 `project_id`（登记后回传）。

**为什么**：原创工作台按 `project_id` 投影阶段事实。若 `project_id` 由前端自己编，
同一工作区在不同入口会拿到不同 id，阶段链与锁稿就对不上。所以 id 的来源必须是
**平台侧登记后回传**。

**口径**：
* `workspace_key` 由调用方给出，**必须已含账号/容器前缀**（隔离在 key 里；
  平台**不**另建一套租户模型，也**不**替调用方拼前缀——拼错等于静默越权）。
* `project_id` 由 `workspace_key` **确定性派生**（sha256 前 12 位十六进制），
  同一 key 永远得到同一 id ⇒ 重复登记**幂等**，不产生第二行。
* 登记只写映射，**不碰** Artifact / CreativeLock 等创作事实（D2 不双写）。

**fail-closed**：缺 `workspace_key` / 规范化后为空 ⇒ 抛 `ProjectKeyError`，
由端点转成 400 `workspace_key_missing`，**不**兜底生成随机 id。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from django.db import IntegrityError, transaction

from core.models import ProjectRegistry

# project_id 的前缀：一眼可辨「这是平台登记的项目 id」，与 run/artifact id 不混淆
PROJECT_ID_PREFIX = "proj-"

# 规范化后允许的最大长度（与模型字段一致）
WORKSPACE_KEY_MAX = 256


class ProjectKeyError(ValueError):
    """workspace_key 缺失或非法（fail-closed）。"""


def normalize_workspace_key(raw: str) -> str:
    """把宿主给的工作区标识规范化成**稳定可比**的字符串。

    规范化动作（只做这一套，规则写死在此处以便复核）：
    1. 去首尾空白；
    2. 分隔符统一成 `/`（Windows 的 `\\` 与 POSIX 的 `/` 视为同一个工作区）；
    3. 折叠连续 `/`；
    4. 去尾部分隔符（根目录除外）；
    5. **折叠大小写**（Windows 文件系统不区分大小写 ⇒ 同一目录的大小写写法
       必须映射到同一 project_id；Linux 上若需区分大小写，调用方可在 key 里
       自行加前缀区分）。

    规范化后为空 ⇒ 抛 `ProjectKeyError`。
    """
    text = (raw or "").strip()
    if not text:
        raise ProjectKeyError("workspace_key 不能为空")
    text = text.replace("\\", "/")
    text = re.sub(r"/{2,}", "/", text)
    if len(text) > 1:
        text = text.rstrip("/")
    text = text.casefold()
    if not text:
        raise ProjectKeyError("workspace_key 规范化后为空")
    if len(text) > WORKSPACE_KEY_MAX:
        raise ProjectKeyError(
            "workspace_key 规范化后长度 %d 超过上限 %d" % (len(text), WORKSPACE_KEY_MAX))
    return text


def derive_project_id(workspace_key: str) -> str:
    """由规范化后的 `workspace_key` 确定性派生 `project_id`。

    `sha256(workspace_key)` 前 12 位十六进制 ⇒ 48 bit 碰撞空间，
    在本项目规模（本地单人 / 单账号）下足够；`project_id` 上有 unique 约束，
    真撞上时登记会失败而不是静默合并。
    """
    digest = hashlib.sha256(workspace_key.encode("utf-8")).hexdigest()
    return PROJECT_ID_PREFIX + digest[:12]


def validate_project_id(project_id: str) -> str:
    """校验 `project_id` 形态（读侧入口用，防止把任意字符串当项目 id 用）。"""
    text = (project_id or "").strip()
    if not text:
        raise ProjectKeyError("project_id 不能为空")
    if not re.fullmatch(r"proj-[0-9a-f]{12}", text):
        raise ProjectKeyError("project_id 形态非法：%r" % text)
    return text


@dataclass(frozen=True)
class ProjectRegistration:
    project_id: str
    workspace_key: str
    display_name: str
    created: bool
    created_at: object

    def as_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "workspace_key": self.workspace_key,
            "display_name": self.display_name,
            "created": self.created,
            "created_at": self.created_at.isoformat() if self.created_at else "",
        }


def register_project(workspace_key: str, display_name: str = "", meta: dict | None = None) -> ProjectRegistration:
    """登记（或复用）一个项目，返回 `project_id`。

    **幂等**：同一 `workspace_key` 重复调用不会产生第二行，也**不会**改 id。
    并发下靠 `unique` 约束 + 捕获 IntegrityError 收敛到同一行。
    """
    key = normalize_workspace_key(workspace_key)
    project_id = derive_project_id(key)
    name = (display_name or "").strip()[:160]

    existing = ProjectRegistry.objects.filter(workspace_key=key).first()
    if existing is not None:
        return ProjectRegistration(
            project_id=existing.project_id, workspace_key=existing.workspace_key,
            display_name=existing.display_name, created=False, created_at=existing.created_at,
        )

    try:
        with transaction.atomic():
            row = ProjectRegistry.objects.create(
                workspace_key=key, project_id=project_id,
                display_name=name, meta=dict(meta or {}),
            )
    except IntegrityError:
        # 并发登记同一 key ⇒ 另一条已写入；取既有行（不覆盖、不改 id）
        row = ProjectRegistry.objects.filter(workspace_key=key).first()
        if row is None:
            raise
        return ProjectRegistration(
            project_id=row.project_id, workspace_key=row.workspace_key,
            display_name=row.display_name, created=False, created_at=row.created_at,
        )

    return ProjectRegistration(
        project_id=row.project_id, workspace_key=row.workspace_key,
        display_name=row.display_name, created=True, created_at=row.created_at,
    )


def lookup_project(project_id: str) -> ProjectRegistry | None:
    """按 `project_id` 查登记行（读侧；查不到返回 None，不兜底）。"""
    return ProjectRegistry.objects.filter(project_id=project_id).first()


#: 列表端点的默认条数与上限（避免一次拉全量）。
PROJECT_LIST_DEFAULT_LIMIT = 20
PROJECT_LIST_MAX_LIMIT = 50


def list_projects(workspace_key_prefix: str, limit: int = PROJECT_LIST_DEFAULT_LIMIT) -> list[ProjectRegistry]:
    """列出**同一租户前缀**下的登记项目（读侧）。

    == 为什么必须带前缀 ==
    `workspace_key` 按既有口径**必须已含账号/容器前缀**（隔离在 key 里，
    平台不另建租户模型）。若无条件返回全量登记行，就等于**跨账号泄漏**
    —— 所以前缀是**必填**入参，且服务端按前缀过滤。

    == 排序 ==
    `updated_at` 倒序（最近动过的排前面）；同刻则按 `-id`（登记顺序倒序），
    保证分页稳定。
    """
    prefix = (workspace_key_prefix or "").strip()
    if not prefix:
        raise ProjectKeyError("workspace_key_prefix 不能为空")
    capped = max(1, min(int(limit or PROJECT_LIST_DEFAULT_LIMIT), PROJECT_LIST_MAX_LIMIT))
    return list(
        ProjectRegistry.objects
        .filter(workspace_key__startswith=prefix)
        .order_by("-updated_at", "-id")[:capped]
    )
