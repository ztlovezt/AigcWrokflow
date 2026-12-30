"""P3-02/03/04/05 的**机器可读**结果生成器。

跑法（项目侧，**只写 evidence 文件，不碰生产库**）：
    platform\\.venv\\Scripts\\python.exe platform\\core\\film_bridge\\tests\\make_p3chain_results.py

输出：`output/verification/2026-12-07_p3chain_results.json`
含**逐条用例编号 + 结论 + 实际输出**，供「四件套」的第 3 项（机器结果）。
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TEST_FILE = HERE / "test_fb_p3_chain.py"
OUT = ROOT / "output" / "verification" / "2026-12-07_p3chain_results.json"

#: 用例 → 冻结契约条目（保证机器结果与冻结口径对得上）
MAPPING = {
    "test_p302_s05_revise_marks_downstream_stale": ("P3-02", "F2-1/F2-3"),
    "test_p302_stale_only_propagates_downstream": ("P3-02", "F2-2"),
    "test_p302_old_artifact_not_overwritten": ("P3-02", "F2-5"),
    "test_p302_restore_creates_new_head_keeps_history": ("P3-02", "F2-4"),
    "test_p302_s06_does_not_count_as_lock": ("P3-02", "F2-7"),
    "test_p302_cas_conflict_does_not_overwrite": ("P3-02", "F2-5/负向"),
    "test_p302_consume_blocked_when_stale": ("P3-02", "fail-closed/负向"),
    "test_p302_no_stale_without_revision_bump": ("P3-02", "F2-1"),
    "test_p303_profiles_from_installed_evidence": ("P3-03", "D-03-1/02/03"),
    "test_p303_unknown_mode_fails_closed": ("P3-03", "负向"),
    "test_p303_ask_policy_only_one_blocking_question": ("P3-03", "D-03-1/02"),
    "test_p303_question_slot_unresolved_is_marked": ("P3-03", "D-03-9"),
    "test_p303_switch_preserves_locked_artifacts": ("P3-03", "D-03-4/F3-4"),
    "test_p303_switch_to_same_mode_rejected": ("P3-03", "负向"),
    "test_p303_pending_owner_signoff_not_implemented": ("P3-03", "D-03-5b"),
    "test_p303_free_mode_policy": ("P3-03", "D-03-6/07"),
    "test_p304_unsaved_constraints_not_effective": ("P3-04", "F4-1"),
    "test_p304_payload_hash_and_replay_consistency": ("P3-04", "F4-2/F4-3"),
    "test_p304_constraints_attached_to_manifest": ("P3-04", "F4-1"),
    "test_p304_canary_scanned_on_real_serialized_payload": ("P3-04", "F4-10"),
    "test_p304_switch_route_reuses_p302_interface": ("P3-04", "F4-6"),
    "test_p304_route_switch_requires_ids": ("P3-04", "负向"),
    "test_p305_existing_script_anchor_keeps_bytes": ("P3-05", "F5-1/F5-13"),
    "test_p305_bypassed_import_stages_and_never_bypass": ("P3-05", "F5-8/09/10"),
    "test_p305_bypass_records_are_traceable": ("P3-05", "F5-14"),
    "test_p305_t1_brief_requires_version": ("P3-05", "F5-3"),
    "test_p305_import_does_not_create_lock": ("P3-05", "F5-12"),
    "test_p305_negative_missing_fields": ("P3-05", "负向"),
    "test_p305_entry_contract_for_p309": ("P3-05", "F5-2"),
    "test_p305_asset_anchor_does_not_implement_asset_library": ("P3-05", "F5-4..07"),
}


def main() -> int:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [str(ROOT / "platform" / ".venv" / "Scripts" / "python.exe"),
         "-m", "pytest", str(TEST_FILE), "-v", "--tb=line"],
        cwd=str(ROOT / "platform"), capture_output=True, text=True, env=env,
        encoding="utf-8", errors="replace",
    )
    lines = proc.stdout.splitlines()
    cases = []
    for line in lines:
        if "::" not in line:
            continue
        parts = line.split("::")
        if len(parts) < 2:
            continue
        node = parts[-1].strip()
        tokens = node.split()
        if not tokens:
            continue
        name = tokens[0]
        status = tokens[1] if len(tokens) > 1 else ""
        if status not in ("PASSED", "FAILED", "ERROR", "SKIPPED"):
            continue
        task, contract = MAPPING.get(name, ("?", "?"))
        cases.append({
            "case": name,
            "task": task,
            "frozen_ref": contract,
            "result": status,
        })
    passed = sum(1 for c in cases if c["result"] == "PASSED")
    failed = sum(1 for c in cases if c["result"] != "PASSED")
    summary_line = next(
        (l for l in reversed(lines) if ("passed" in l or "failed" in l)
         and "::" not in l and ("error" in l or "passed" in l)), "")

    payload = {
        "artifact": "P3-02/03/04/05 可执行用例机器结果",
        "generated_at": "2026-12-07",
        "command": (
            "cd platform && .venv\\Scripts\\python.exe -m pytest "
            "core/film_bridge/tests/test_fb_p3_chain.py -v --tb=line"
        ),
        "exit_code": proc.returncode,
        "summary_line": summary_line.strip(),
        "total": len(cases),
        "passed": passed,
        "failed": failed,
        "scope_note": (
            "覆盖 P3-02/03/04/05 的平台侧可执行口径；"
            "**不含**真实 provider 出网（F4-8，Provider owner 对齐项）与运行时文案取证（D-03-9/D-03-10）"
        ),
        "not_covered": [
            {"item": "真实 provider 序列化出网（F4-8）", "status": "未验证",
             "reason": "创作链 provider 适配在 Toonflow fork 侧，平台侧无已注册适配器；不用 mock 冒充"},
            {"item": "提问/选项与上传失败的运行时文案（D-03-9/D-03-10）",
             "status": "未验证", "reason": "未取得运行时证据；实现为可替换槽位（question_slot=None / failure_slot=None）"},
            {"item": "P3-09 页面端到端", "status": "未验证", "reason": "依赖 P3-02/03/04/05 接口落地后由 P3-09 验收"},
        ],
        "cases": cases,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("机器结果已写：%s" % OUT)
    print("  用例 %d 条 / 通过 %d / 失败 %d / EXIT=%d" % (len(cases), passed, failed, proc.returncode))
    print("  摘要：%s" % summary_line.strip())
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
