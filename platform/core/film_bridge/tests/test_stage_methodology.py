"""九阶段**方法论装配**的回归（`core/film_bridge/methodology.py`）。

对应实现：
* `core/film_bridge/methodology.py` —— 受控读取、哈希校验、阶段装配；
* `config/film/stage-methodology.json` —— 阶段映射与装配预算；
* `config/film/yoko-skills/` —— 移植资源（含 `manifest.json` / `PROVENANCE.md`）。

验收口径（优化计划 §6 批次 A）：
**九阶段均可装配；同一阶段两次装配逐字一致（确定性）；路径逃逸与清单外文件被拒；
被改动的资源被拒；超限 fail-closed；提示词不含密钥。**

用例编号：FB-STAGE-METHOD-01 ~ FB-STAGE-METHOD-10。
"""
from __future__ import annotations

import json
import re

import pytest

from core.film_bridge import methodology as method_mod

#: 疑似密钥形态（用于「装配结果不得含密钥」的断言）。
_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


# ---------------------------------------------------------------------------
# 资源完整性
# ---------------------------------------------------------------------------

def test_mapping_covers_all_nine_stages():
    """FB-STAGE-METHOD-01：九个阶段**都有**方法论映射。"""
    stages = method_mod.available_stages()
    assert stages == ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09")


def test_manifest_matches_copied_files():
    """FB-STAGE-METHOD-02：`manifest.json` 与实际文件**逐字一致**（资源未被改动）。"""
    index = method_mod._manifest_index()
    assert index, "资源清单为空"
    for rel, digest in index.items():
        text, actual = method_mod.read_verified(rel)
        assert actual == digest, "资源哈希不一致：%s" % rel
        assert text.strip(), "资源文件为空：%s" % rel


def test_manifest_has_no_executable_files():
    """FB-STAGE-METHOD-03：清单里**不含**可执行脚本（移植口径只含文档资料）。"""
    for rel in method_mod._manifest_index():
        assert not rel.lower().endswith((".py", ".ps1", ".command", ".sh", ".exe")), rel
        assert "/scripts/" not in rel and not rel.startswith("scripts/"), rel


def test_provenance_records_source_and_authorization():
    """FB-STAGE-METHOD-04：溯源文件记录来源版本与授权。"""
    text = (method_mod.SKILLS_DIR / "PROVENANCE.md").read_text(encoding="utf-8-sig")
    assert "0.1.48" in text
    assert "local.aiStudio.yoko" in text
    assert "授权" in text
    assert "scripts" in text  # 排除口径也写在里面


# ---------------------------------------------------------------------------
# 装配
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("stage_id", [
    "S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09",
])
def test_every_stage_assembles(stage_id):
    """FB-STAGE-METHOD-05：九阶段均能装配出非空正文与哈希。"""
    bundle = method_mod.assemble(stage_id)
    assert bundle.stage_id == stage_id
    assert bundle.text.strip(), "装配正文为空"
    assert bundle.bundle_sha256 and len(bundle.bundle_sha256) == 64
    assert bundle.files, "装配文件清单为空"
    # 本阶段的 SKILL.md 必须在其中。
    assert any(path.endswith("/SKILL.md") for path in bundle.files)


def test_assembly_is_deterministic():
    """FB-STAGE-METHOD-06：同一阶段两次装配**逐字一致**（确定性哈希）。"""
    first = method_mod.assemble("S01")
    second = method_mod.assemble("S01")
    assert first.text == second.text
    assert first.bundle_sha256 == second.bundle_sha256
    assert first.files == second.files


def test_optional_references_are_not_loaded_by_default():
    """FB-STAGE-METHOD-07：可选参考**默认不进**装配（与洋子「未选不读」同纪律）。"""
    default_bundle = method_mod.assemble("S05")
    assert not any("novel-adaptation" in path for path in default_bundle.files)
    opted = method_mod.assemble("S05", include_optional=(
        "film-screenplay/references/novel-adaptation.md",))
    assert any("novel-adaptation" in path for path in opted.files)
    assert opted.bundle_sha256 != default_bundle.bundle_sha256


def test_shared_references_are_included():
    """FB-STAGE-METHOD-08：共享参考（入口 / 合作方式 / 改稿联动 / 质量接力）进装配。"""
    bundle = method_mod.assemble("S01")
    joined = " ".join(bundle.files)
    assert "stage-entry-and-paths.md" in joined
    assert "cooperationModes.md" in joined
    assert "revision-impact.md" in joined
    assert "story-development-quality.md" in joined


def test_bundle_contains_no_secret_like_material():
    """FB-STAGE-METHOD-09：装配结果不含密钥形态。"""
    for stage_id in method_mod.available_stages():
        bundle = method_mod.assemble(stage_id)
        for pattern in _SECRET_PATTERNS:
            assert not pattern.search(bundle.text), "%s 命中疑似密钥" % stage_id


# ---------------------------------------------------------------------------
# fail-closed
# ---------------------------------------------------------------------------

def test_path_escape_is_rejected():
    """FB-STAGE-METHOD-10：路径逃逸 / 绝对路径 / 清单外文件一律拒绝。"""
    for bad in (
        "../../etc/passwd",
        "film-synopsis/../../secrets.md",
        "C:/Windows/system.ini",
        "film-synopsis\\SKILL.md",
        "/etc/hosts",
    ):
        with pytest.raises(method_mod.MethodologyError) as exc:
            method_mod.safe_path(bad)
        assert exc.value.reason_code in (
            "methodology_path_escape", "methodology_path_invalid"), bad


def test_file_outside_manifest_is_rejected():
    """清单外文件即使存在也不许进装配（防止绕过清单）。"""
    with pytest.raises(method_mod.MethodologyError) as exc:
        method_mod.read_verified("PROVENANCE.md")
    assert exc.value.reason_code in (
        "methodology_not_in_manifest", "methodology_path_escape")


def test_unknown_stage_is_rejected():
    """未知阶段 fail-closed（不「就近匹配」）。"""
    with pytest.raises(method_mod.MethodologyError) as exc:
        method_mod.assemble("S99")
    assert exc.value.reason_code == "methodology_stage_unknown"


def test_limits_are_enforced(monkeypatch):
    """装配预算（字符数上限）超限 ⇒ 失败，**不截断**。"""
    max_chars, max_files = method_mod.load_limits()
    assert max_chars > 0 and max_files > 0

    original = method_mod.load_limits

    def tiny():
        return (10, max_files)

    monkeypatch.setattr(method_mod, "load_limits", tiny)
    with pytest.raises(method_mod.MethodologyError) as exc:
        method_mod.assemble("S01")
    assert exc.value.reason_code == "methodology_too_large"


def test_positioning_values_are_controlled():
    """作品定位取值受控（A–E），与 `route_id` 分离。"""
    values = method_mod.positioning_values()
    assert values == ("A", "B", "C", "D", "E")
    labels = method_mod.positioning_labels()
    assert set(labels) == set(values)
