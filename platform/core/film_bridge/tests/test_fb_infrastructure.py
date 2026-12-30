"""骨架自检 —— 证明「测试底座本身是可信的」。

为什么先写这一份
----------------
负向用例的核心断言是「被拒绝 **且** 无副作用」。如果快照机制本身是坏的
（比如只比行数、比错了表），负向用例会**假绿**。

因此先钉死三件事：

* 测试库确实不是生产库（隔离真的生效）；
* 副作用快照**能**发现新增行（探测器非空转）；
* 副作用快照**能**发现既有行被改写（这正是「当前锁没被覆盖」的探测能力）。

用法例编号：FB-INFRA-01 ~ FB-INFRA-07。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from _fixtures.contracts import ContractMissing, load_json, load_sample, load_schema, SAMPLES_DIR
from _fixtures.dbstate import snapshot_state
from _fixtures.domain import make_run


# ---------------------------------------------------------------------------
# 隔离
# ---------------------------------------------------------------------------
def test_fb_infra_01_test_database_is_not_production_db(test_database_name, production_db_path):
    """FB-INFRA-01：生效的测试库**不是** `platform/db.sqlite3`，且是显式的临时文件库。"""
    assert str(test_database_name) != str(production_db_path)
    assert "memory" not in str(test_database_name).lower()
    assert Path(str(test_database_name)).exists()


@pytest.mark.django_db
def test_fb_infra_01b_isolated_test_db_fixture_selfcheck(isolated_test_db, production_db_path):
    """FB-INFRA-01b：独立测试库夹具自证 —— 库是**临时文件**、生产库逐字节未变。"""
    isolated_test_db.assert_isolated()
    isolated_test_db.assert_production_untouched()
    assert isolated_test_db.is_production is False


def test_fb_infra_02_production_db_exists_and_is_read_only_by_suite(production_db_path):
    """FB-INFRA-02：生产库在磁盘上存在（证明隔离是「绕开」而不是「本来就没有」）。"""
    assert production_db_path.exists(), "生产库不存在，隔离断言将失去意义"


# ---------------------------------------------------------------------------
# 副作用探测器
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_infra_03_snapshot_detects_new_row():
    """FB-INFRA-03：快照能发现**新增行**（探测器非空转）。"""
    before = snapshot_state()
    make_run()
    after = snapshot_state()
    diff = before.diff(after)
    assert "Run" in diff, "新增 Run 未被快照发现，副作用探测器失效"
    assert diff["Run"]["count_after"] == diff["Run"]["count_before"] + 1


@pytest.mark.django_db
def test_fb_infra_04_snapshot_detects_mutated_existing_row():
    """FB-INFRA-04：快照能发现**既有行被改写**（行数不变但内容变了）。

    这条是「当前锁没被覆盖」能被断言的前提 —— 只比行数会漏掉它。
    """
    run = make_run()
    before = snapshot_state()
    run.status = "RUNNING"
    run.save(update_fields=["status"])
    after = snapshot_state()
    diff = before.diff(after)
    assert "Run" in diff, "既有行被改写却未被快照发现，副作用探测器失效"
    assert diff["Run"]["count_before"] == diff["Run"]["count_after"], "本例应只有内容变化"
    assert diff["Run"]["digest_before"] != diff["Run"]["digest_after"]


@pytest.mark.django_db
def test_fb_infra_05_snapshot_reports_no_change_when_idle():
    """FB-INFRA-05：不操作时快照必须报告「无差异」（避免永远报差异的假阳性）。"""
    make_run()
    before = snapshot_state()
    after = snapshot_state()
    assert before.diff(after) == {}


# ---------------------------------------------------------------------------
# 契约装载
# ---------------------------------------------------------------------------
def test_fb_infra_06_contract_loader_reports_missing_file():
    """FB-INFRA-06：契约缺失时抛 `ContractMissing`（而不是静默返回空）。"""
    with pytest.raises(ContractMissing):
        load_json(SAMPLES_DIR / "definitely-not-here.json")


def test_fb_infra_06b_contract_loader_rejects_unknown_contract_name():
    """FB-INFRA-06b：未登记的契约名抛 `KeyError`（拼错名字要立刻炸，不能静默通过）。"""
    with pytest.raises(KeyError):
        load_schema("no-such-contract")


def test_fb_infra_07_suite_does_not_import_toonflow_internals():
    """FB-INFRA-07：D2 边界 —— 本套件源码不得 import 任何 Toonflow 内部模块。"""
    tests_dir = Path(__file__).resolve().parent
    pattern = re.compile(r"^\s*(?:from|import)\s+toonflow", re.MULTILINE)
    offenders = []
    for py in tests_dir.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        if pattern.search(text):
            offenders.append(py.relative_to(tests_dir).as_posix())
    assert not offenders, "本套件出现了 Toonflow 内部 import（D2 禁止）：%s" % offenders


def test_fb_infra_08_contract_samples_load():
    """FB-INFRA-08：已落地的契约样例可装载（骨架期就该成立）。"""
    pkg = load_sample("shot-package")
    umap = load_sample("shot-unit-map")
    assert pkg["schema"] == "shot-package/1"
    assert umap["schema"] == "shot-unit-map/1"
    assert load_schema("shot-package")["title"] == "shot-package/1"
