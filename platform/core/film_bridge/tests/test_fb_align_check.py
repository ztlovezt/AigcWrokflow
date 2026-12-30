"""跨契约哈希对齐 —— `context_manifest.py align-check` 的回归接入。

为什么要有这条
--------------
`context_manifest_hash` 是**跨契约字段**：它由 P2-03 的 ContextManifest 侧计算，
由 P2-01 的 ShotPackage 侧引用。两边各自实现了哈希原语
（P2-03 用 `flat_hash`，P2-01 用 `stable_json` + `sha256_of`）——
**实现细节不同，但必须产出同一个值**，否则跨系统比对必然对不上。

P2-03 已提供 `align-check` 子命令作为**对齐证据**；
安全 owner 在 `docs/contract/CONTEXT-MANIFEST.md` 标了「供测试接入」的锚点。

本文件把它接进回归集：跑一次子命令，断言 **EXIT=0 且「两法一致 = True」**。

用法例编号：FB-ALIGN-01 ~ FB-ALIGN-04。
"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from _fixtures.contracts import REPO_ROOT, VERIFY_DIR

CONTEXT_MANIFEST = VERIFY_DIR / "context_manifest.py"
SAMPLE_MANIFEST = VERIFY_DIR / "samples" / "manifest.json"


@pytest.fixture(scope="module")
def align_check_result():
    """跑一次 `align-check`，返回 (returncode, stdout, stderr)。"""
    if not CONTEXT_MANIFEST.is_file():
        pytest.skip("context_manifest.py 缺失：%s" % CONTEXT_MANIFEST)
    if not SAMPLE_MANIFEST.is_file():
        pytest.skip("ContextManifest 样例缺失：%s" % SAMPLE_MANIFEST)
    proc = subprocess.run(
        [sys.executable, str(CONTEXT_MANIFEST), "align-check", "--manifest", str(SAMPLE_MANIFEST)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    return proc


def test_fb_align_01_align_check_passes(align_check_result):
    """FB-ALIGN-01：`align-check` 必须 EXIT=0（两侧哈希原语对齐）。"""
    proc = align_check_result
    assert proc.returncode == 0, (
        "align-check 未通过（EXIT=%s）：\n%s\n%s" % (proc.returncode, proc.stdout, proc.stderr)
    )


def test_fb_align_02_both_hash_implementations_agree(align_check_result):
    """FB-ALIGN-02：输出必须含「两法一致 = True」，且给出两个可比较的哈希。"""
    out = align_check_result.stdout
    assert "两法一致 = True" in out, out
    hashes = [line.split("=")[-1].strip() for line in out.splitlines() if "= " in line and len(line.split("=")[-1].strip()) == 64]
    assert len(hashes) >= 2, "未打印两个可比较的哈希：\n%s" % out
    assert hashes[0] == hashes[1], "两侧哈希不一致：%s" % hashes


def test_fb_align_03_context_manifest_hash_is_the_agreed_value(align_check_result):
    """FB-ALIGN-03：样例里声明的 `context_manifest_hash` 与对齐值一致。

    这是「对齐」的实际用途：ShotPackage 引用的是这个值，
    两边算出同一个数，跨契约比对才成立。
    """
    manifest = json.loads(SAMPLE_MANIFEST.read_text(encoding="utf-8"))
    declared = manifest.get("context_manifest_hash")
    if not declared:
        pytest.skip("样例未声明 context_manifest_hash")
    out = align_check_result.stdout
    assert declared in out, (
        "样例声明的 context_manifest_hash=%s 未出现在 align-check 输出里：\n%s" % (declared, out)
    )


def test_fb_align_04_flat_hash_is_not_the_recursive_variant(align_check_result):
    """FB-ALIGN-04：跨契约字段用**扁平**哈希，不是递归逐层版。

    P2-03 `align-check` 的输出里会额外打印递归版 `canonical_hash(...)` 作为对照 ——
    那两个值**不同**才是对的（同为 64 位十六进制，但算法不同）。
    本用例把「不能用递归版做跨契约字段」这条口径钉住。
    """
    out = align_check_result.stdout
    if "canonical_hash" not in out:
        pytest.skip("align-check 未打印对照值（本轮两法一致，无对照行）")
    flat = [l for l in out.splitlines() if "flat_hash" in l]
    recursive = [l for l in out.splitlines() if "canonical_hash" in l]
    assert flat and recursive, out
    flat_value = flat[0].split("=")[-1].strip()
    recursive_value = recursive[0].split("=")[-1].strip()
    assert flat_value != recursive_value, "扁平版与递归版同值，说明实现已变，跨契约口径需重新确认"
