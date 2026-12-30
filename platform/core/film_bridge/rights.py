"""O0 —— 来源与权利校验（fail-closed）。

**六要素之一：validator**（其余五项：input schema / gate / 产出物 / 拒绝条件 / 版本标识）。

O0 把**权利来源、出网许可**从创作域带来的声明，核对到两份**既有台账**：

| 台账 | 路径 | 提供什么 |
|---|---|---|
| `[BOM]` 资产授权台账 | `docs/legal/ASSET-BOM.csv` | 资产是否在册、是否 APPROVED、允许用途、许可、证据 URL |
| `[SKILL]` 来源分类台账 | `docs/legal/SKILL-SOURCE-LEDGER.md` | 技能的来源类别、许可、版本、证据 |

**纪律（`[R]` L708 / D6 / D14）**：
- **只核对，不创造许可**。台账里没有的资产/技能 → 拒绝。
- **不虚构 SPDX 标识**。`PROPRIETARY（洋子专有·负责人授权）` 是 `[BOM]` 现行口径，
  **不是** SPDX；不得把它改写成 `LicenseRef-...` 之类。
- **不伪装**。已授权复刻的不得标自撰；自撰的不得标授权复刻（`[SKILL]` §1.2 填表硬规则 2）。
- 技能的 `source_category` / `version` 为模板占位符（`待定` / `—` / `待填` / `TBD`）→ 拒绝
  （否则模板期条目会被静默当成正式版本放行）。

`[R]` §13 L708 要求交接「权利来源、出网许可…」，**本节点是该要求的落点**，
同时闭合 `[P2-01]` §4.5 登记的「权利来源 / 出网许可」未覆盖项。
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

__all__ = [
    "RightsRejected",
    "validate_o0",
    "load_asset_bom",
    "load_skill_ledger",
    "O0_VERSION",
    "BOM_PATH",
    "SKILL_LEDGER_PATH",
    "PLACEHOLDER_VALUES",
]

#: O0 节点的版本标识（`[R]` L699「必须显式版本化」）
O0_VERSION = "original/o0/1"

_REPO_ROOT = Path(__file__).resolve().parents[3]
BOM_PATH = _REPO_ROOT / "docs" / "legal" / "ASSET-BOM.csv"
SKILL_LEDGER_PATH = _REPO_ROOT / "docs" / "legal" / "SKILL-SOURCE-LEDGER.md"

#: 版本/来源的占位符 —— 出现即拒绝（`[SKILL]` §1.2 模板值 + `[P2-03]` C9 同一纪律）
PLACEHOLDER_VALUES = frozenset({"—", "-", "待定", "待填", "TBD", "tbd", "N/A", "n/a", ""})

#: `[BOM]` 的 review_status 白名单：只有 APPROVED 可进入原创链
APPROVED_STATUS = "APPROVED"

#: `[BOM]` 的 allowed_use 白名单：placeholder 类资产不得进正式生产
ALLOWED_USE_FOR_PRODUCTION = "distributable"


class RightsRejected(Exception):
    """权利校验失败 —— **fail-closed**。"""

    def __init__(self, failures: list[str], node: str = "O0"):
        self.failures = list(failures)
        self.node = node
        super().__init__("%s rejected: %s" % (node, "; ".join(self.failures) or "-"))


# ---------------------------------------------------------------- 台账装载

def load_asset_bom(path: Path | None = None) -> dict[str, dict]:
    """装载 `[BOM]` 资产台账 → `{asset_id: row}`。

    台账**不存在** → 抛异常（fail-closed：没有台账就没有权利依据，
    不能「台账缺失就当全都合法」）。
    """
    p = path or BOM_PATH
    if not p.is_file():
        raise RightsRejected(["资产台账缺失：%s（无台账即无权利依据，fail-closed）" % p])
    rows: dict[str, dict] = {}
    # **utf-8-sig**：台账带 UTF-8 BOM，否则首列列名会变成 '﻿asset_id'，
    # 导致所有 asset_id 查找返回 None（静默失效 —— 比报错更危险）。
    with p.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            asset_id = (row.get("asset_id") or "").strip()
            if asset_id:
                rows[asset_id] = row
    if not rows:
        raise RightsRejected(["资产台账为空或不可解析：%s" % p])
    return rows


def load_skill_ledger(path: Path | None = None) -> dict[str, dict]:
    """装载 `[SKILL]` 来源分类台账 → `{skill_id: row}`。

    台账是 Markdown 表。**只解析技能表**（§3 的 71 行），色卡表（§4）不参与 O0 ——
    色卡清单本身「待补」（`[SKILL]` §4.2），不得当清单用。

    解析口径：数据行以 `| ` + `NN-X` 开头（`[SKILL]` §1.1「数据行识别规则」）。
    """
    p = path or SKILL_LEDGER_PATH
    if not p.is_file():
        raise RightsRejected(["技能台账缺失：%s（无台账即无来源依据，fail-closed）" % p])
    text = p.read_text(encoding="utf-8")
    rows: dict[str, dict] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 14:
            continue
        skill_id = cells[0]
        # 数据行识别规则：`| NN-X` 开头（[SKILL] §1.1）
        if not re.fullmatch(r"\d{2}-[A-Z]", skill_id):
            continue
        rows[skill_id] = {
            "skill_id": skill_id,
            "name": cells[1],
            "purpose": cells[2],
            "stage": cells[3],
            "stage_name": cells[4],
            "version": cells[5],
            "body_ref": cells[6],
            "source_category": cells[7],
            "license": cells[8],
            "evidence": cells[9],
            "similarity_review": cells[10],
            "test": cells[11],
            "status": cells[12],
            "notes": cells[13],
        }
    if not rows:
        raise RightsRejected(["技能台账解析不到任何技能行：%s" % p])
    return rows


# ---------------------------------------------------------------- 校验

def _is_placeholder(value: str | None) -> bool:
    return (value or "").strip() in PLACEHOLDER_VALUES


def _validate_asset(asset_id: str, bom: dict[str, dict], failures: list[str]) -> None:
    """核对单个资产在 `[BOM]` 中的权利状态。"""
    row = bom.get(asset_id)
    if row is None:
        failures.append("资产 %s 不在 [BOM] 台账中（docs/legal/ASSET-BOM.csv）—— 无记录即无授权" % asset_id)
        return
    status = (row.get("review_status") or "").strip()
    if status != APPROVED_STATUS:
        failures.append("资产 %s 的 review_status=%r（非 %s）—— 不得进入原创链"
                        % (asset_id, status, APPROVED_STATUS))
    allowed_use = (row.get("allowed_use") or "").strip()
    if allowed_use != ALLOWED_USE_FOR_PRODUCTION:
        failures.append("资产 %s 的 allowed_use=%r（非 %r）—— 占位素材不得进入正式生产"
                        % (asset_id, allowed_use, ALLOWED_USE_FOR_PRODUCTION))
    license_ = (row.get("license") or "").strip()
    if not license_ or _is_placeholder(license_):
        failures.append("资产 %s 缺可引用的许可（license=%r）—— 不得虚构 SPDX" % (asset_id, license_))
    # 许可证据：license_evidence_url 或 source_url 至少有一个可引用。
    # 注意：[BOM] **没有** sha256 列，因此本节点不做内容哈希比对（O3 侧按需另行核对）。
    if not (row.get("license_evidence_url") or "").strip() \
            and not (row.get("source_url") or "").strip():
        failures.append("资产 %s 缺许可证据（license_evidence_url / source_url 均空）" % asset_id)


def _validate_skill(skill_id: str, ledger: dict[str, dict], failures: list[str]) -> None:
    """核对单个技能在 `[SKILL]` 台账中的来源分类与版本。"""
    row = ledger.get(skill_id)
    if row is None:
        failures.append("技能 %s 不在 [SKILL] 台账中（docs/legal/SKILL-SOURCE-LEDGER.md）" % skill_id)
        return
    category = (row.get("source_category") or "").strip()
    if _is_placeholder(category):
        failures.append("技能 %s 的 source_category=%r 是占位符 —— 来源未决不得进入原创链"
                        % (skill_id, category))
    if category and category not in ("自撰", "负责人授权复刻", "授权导入", "上游MIT继承"):
        failures.append("技能 %s 的 source_category=%r 不在受控词表内" % (skill_id, category))
    version = (row.get("version") or "").strip()
    if _is_placeholder(version):
        failures.append("技能 %s 的 version=%r 不可解析 —— 版本未定不得进入原创链"
                        % (skill_id, version))
    if _is_placeholder(row.get("evidence")):
        failures.append("技能 %s 缺可引用证据（evidence=%r）" % (skill_id, row.get("evidence")))
    if _is_placeholder(row.get("similarity_review")):
        failures.append("技能 %s 缺相似性复核（similarity_review=%r）" % (skill_id, row.get("similarity_review")))


def validate_o0(payload: dict, *, bom: dict[str, dict] | None = None,
                ledger: dict[str, dict] | None = None) -> dict:
    """O0 节点入口：**六要素齐全才执行**，缺一项即拒。

    payload 结构（由 `core.film_bridge.schemas.o0-input.schema.json` 约束）：

        {
          "node": "O0",
          "version": "original/o0/1",
          "source_ref": {...},            # 来源声明（创作域带来）
          "assets": ["AST-xxxx", ...],    # 涉及的资产 id
          "skills": ["09-A", ...],        # 涉及的技能 id
          "egress_policy": {              # 出网许可
            "allowed": true/false,
            "endpoints": ["..."],
            "license": "...",
            "evidence": "..."
          }
        }

    返回
    ----
    {"version": ..., "asset_count": N, "skill_count": M, "rights_ledger": {...},
     "egress_policy": {...}}
    """
    for field in ("node", "version", "source_ref", "egress_policy"):
        if payload.get(field) is None or payload.get(field) == "":
            raise RightsRejected(["缺必填：%s" % field], node="O0")

    bom_rows = bom if bom is not None else load_asset_bom()
    ledger_rows = ledger if ledger is not None else load_skill_ledger()

    failures: list[str] = []

    # ── 出网许可 ──────────────────────────────────────────────────
    egress = payload["egress_policy"]
    if not isinstance(egress, dict):
        failures.append("egress_policy 必须是对象")
    else:
        if "allowed" not in egress:
            failures.append("egress_policy 缺 allowed（无法判定是否允许出网）")
        if _is_placeholder(egress.get("license")):
            failures.append("egress_policy 缺可引用的出网许可（license=%r）"
                            % (egress.get("license"),))
        if _is_placeholder(egress.get("evidence")):
            failures.append("egress_policy 缺出网许可证据（evidence=%r）" % (egress.get("evidence"),))

    # ── 资产 ──────────────────────────────────────────────────────
    assets = payload.get("assets") or []
    if not isinstance(assets, list):
        failures.append("assets 必须是数组")
        assets = []
    for asset_id in assets:
        if not isinstance(asset_id, str) or not asset_id.strip():
            failures.append("assets 含非法条目（asset_id 必须是非空字符串）")
            continue
        _validate_asset(asset_id.strip(), bom_rows, failures)

    # ── 技能 ──────────────────────────────────────────────────────
    skills = payload.get("skills") or []
    if not isinstance(skills, list):
        failures.append("skills 必须是数组")
        skills = []
    for skill_id in skills:
        if not isinstance(skill_id, str) or not skill_id.strip():
            failures.append("skills 含非法条目（skill_id 必须是非空字符串）")
            continue
        _validate_skill(skill_id.strip(), ledger_rows, failures)

    if failures:
        raise RightsRejected(failures, node="O0")

    return {
        "node": "O0",
        "version": O0_VERSION,
        "asset_count": len(assets),
        "skill_count": len(skills),
        "rights_ledger": {
            "assets": list(assets),
            "skills": list(skills),
            "bom_source": "docs/legal/ASSET-BOM.csv",
            "skill_ledger_source": "docs/legal/SKILL-SOURCE-LEDGER.md",
        },
        "egress_policy": egress,
    }
