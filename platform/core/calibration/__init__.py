"""P3 · 知识校准流水线：B 站教程 → 技术声明 → 能力档案版本化。

**模块分工**：
- `knowledge_source`   —— 接入 ASR 转写 + OCR 画面文字（缺 OCR 就标 `ocr_missing`）；
- `repo_facts`         —— **可复算**的仓库事实核查（文件:行号）；
- `tech_claims`        —— 抽出技术声明、消歧错词、给出核验状态；
- `capability_candidate` —— 声明 → 字段级候选变更（只写候选，不碰生产档案）；
- `capability_review`  —— **提案 → diff → 批准 → 新版本** 四段式（fail-closed）。

**三条硬纪律**：
1. **教程只是证据**：ASR/OCR 抽出的声明一律带段索引 + 时间码 + 来源 BV 号；
   核验状态四档（unverified / repo_confirmed / official_confirmed / contradicted），
   `contradicted` 与 `unverified` 的声明**不得**改能力档案；
2. **生产档案只读**：变更走四段式，`apply` 只在 `config/calibration/versions/`
   下**新建版本文件**，原档案不被原地改写；
3. **fail-closed**：没有人工批准记录 / diff 未生成 / 证据缺失 → 一律拒绝应用。
"""
from __future__ import annotations

from .base import CalibrationError, TUTORIAL_BVID
from .capability_candidate import CandidateChange, candidates_view
from .capability_candidate import propose as propose_candidates
from .capability_review import (apply as apply_approval, approve, build_diff,
                                calibration_view, decision_compatibility,
                                decision_payload, diff, get_run_capability_version,
                                list_approvals, list_versions, propose,
                                record_run_capability_version, version_ref)
from .knowledge_source import KnowledgeSource
from .repo_facts import RepoCheck, RepoProbe
from .tech_claims import TechnicalClaim, claims_view, extract_claims

__all__ = [
    "CalibrationError", "TUTORIAL_BVID",
    "KnowledgeSource", "RepoCheck", "RepoProbe",
    "TechnicalClaim", "extract_claims", "claims_view",
    "CandidateChange", "propose_candidates", "candidates_view",
    "propose", "build_diff", "diff", "approve", "apply_approval",
    "list_approvals", "list_versions", "version_ref",
    "record_run_capability_version", "get_run_capability_version",
    "decision_payload", "decision_compatibility", "calibration_view",
]
