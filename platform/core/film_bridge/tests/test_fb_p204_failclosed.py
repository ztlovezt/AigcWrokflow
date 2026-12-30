"""P2-04 · O0–O3 的 fail-closed 负向用例（**平台侧实现**）。

被测实现：`platform/core/film_bridge/`（集成 owner 的写范围，本套件**只读**）。

覆盖任务书要求的**三类分别被拒**：

| 类别 | 用例 | 被拒的东西 |
|---|---|---|
| **缺 input schema** | FB-P204-01 | O1 找不到 `shot-package.schema.json` → schema 层拒 |
| **缺 validator** | FB-P204-02 | O1 语义层不可用（`validate_contract.py` 缺失）→ semantic 层拒 |
| **缺 gate** | FB-P204-03 | 管线定义里节点引用了**未在顶层 gates[] 登记**的闸门 → 定义一致性检查拒 |

外加：O1/O0/O2/O3 各自的**缺必填**、以及 `validator.passed=false` 在**平台侧**
（不是契约层）的拒绝路径。

每条负向都断言两件事：
1. **被拒绝** —— 抛的是契约约定的异常类型（`ContractRejected` / `RightsRejected` /
   `MappingRejected` / `BindingRejected` / `PipelineDefinitionError`），
   不是「返回了错误码就算过」；
2. **无副作用** —— 平台侧证据态（Run / Attempt / Artifact / Decision …）逐表比对，
   行数与内容摘要都不变。

用法例编号：FB-P204-01 ~ FB-P204-11。
"""
from __future__ import annotations

import copy
import json

import pytest

from _fixtures.contracts import load_sample
from _fixtures.dbstate import snapshot_state


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------
@pytest.fixture()
def contract_module():
    from core.film_bridge import contract

    return contract


@pytest.fixture()
def package():
    return copy.deepcopy(load_sample("shot-package"))


@pytest.fixture()
def pipeline_definition():
    """平台侧管线定义加载器（`core.pipeline_definition`）。"""
    from core import pipeline_definition as pd

    return pd


# ---------------------------------------------------------------------------
# 三类 fail-closed
# ---------------------------------------------------------------------------
@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_01_missing_input_schema_is_rejected(contract_module, package):
    """FB-P204-01：**缺 input schema** → O1 在 schema 层拒绝，且无副作用。"""
    before = snapshot_state()
    saved = contract_module._CACHE.get("shot_package_schema")
    try:
        contract_module._CACHE["shot_package_schema"] = None
        with pytest.raises(contract_module.ContractRejected) as excinfo:
            contract_module.validate_shot_package(package)
    finally:
        contract_module._CACHE["shot_package_schema"] = saved

    assert excinfo.value.stage == "schema", excinfo.value.stage
    assert any("schema" in f for f in excinfo.value.failures), excinfo.value.failures
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_02_missing_validator_is_rejected(contract_module, package):
    """FB-P204-02：**缺 validator（语义层不可用）** → O1 在 semantic 层拒绝，且无副作用。

    这是「没有语义层就只做 schema」那个洞的守卫 ——
    语义层不可用时必须**拒绝**，不得降级放行。
    """
    before = snapshot_state()
    saved = contract_module._CACHE.get("p2_01_validator")
    try:
        contract_module._CACHE["p2_01_validator"] = None
        with pytest.raises(contract_module.ContractRejected) as excinfo:
            contract_module.validate_shot_package(package)
    finally:
        contract_module._CACHE["p2_01_validator"] = saved

    assert excinfo.value.stage == "semantic", excinfo.value.stage
    assert any("语义层" in f for f in excinfo.value.failures), excinfo.value.failures
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_03_unregistered_gate_is_rejected(pipeline_definition):
    """FB-P204-03：**缺 gate**（节点引用未在顶层 gates[] 登记的闸门）→ 定义一致性检查拒绝。

    闸门未登记 ⇒ 批准链上少一道闸 ⇒ 状态机可达性被破坏，必须在定义层就拒。
    """
    from pathlib import Path

    from _fixtures.contracts import REPO_ROOT

    pipeline_path = REPO_ROOT / "config" / "pipelines" / "original.h3.local_to_api.v1.json"
    if not pipeline_path.is_file():
        pytest.skip("管线定义缺失：%s" % pipeline_path)
    definition = json.loads(pipeline_path.read_text(encoding="utf-8"))
    broken = copy.deepcopy(definition)
    target = next(node for node in broken["nodes"] if node["key"] == "O1")
    target["gates"] = ["O99"]  # 未登记的闸门

    before = snapshot_state()
    with pytest.raises(pipeline_definition.PipelineDefinitionError) as excinfo:
        pipeline_definition._check_consistency(broken)
    assert excinfo.value.code, "拒绝异常必须带原因码"
    assert before.diff(snapshot_state()) == {}, "被拒绝的定义不得留下任何痕迹"


# ---------------------------------------------------------------------------
# 各节点缺必填
# ---------------------------------------------------------------------------
@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_04_o1_missing_required_field_is_rejected(contract_module, package):
    """FB-P204-04：O1 缺必填（node / version / shot_package）→ 拒绝，且无副作用。"""
    for field in ("node", "version", "shot_package"):
        before = snapshot_state()
        payload = {"node": "O1", "version": "original/o1/1", "shot_package": package}
        payload.pop(field)
        with pytest.raises(contract_module.ContractRejected) as excinfo:
            contract_module.validate_o1(payload)
        assert excinfo.value.stage == "input", (field, excinfo.value.stage)
        assert before.diff(snapshot_state()) == {}, "%s 被拒绝时留下了痕迹" % field


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_05_o0_missing_required_field_is_rejected():
    """FB-P204-05：O0 缺必填（source_ref / egress_policy 等）→ 拒绝，且无副作用。"""
    from core.film_bridge import rights

    before = snapshot_state()
    with pytest.raises(rights.RightsRejected) as excinfo:
        rights.validate_o0({"node": "O0"})
    assert excinfo.value.failures, "拒绝异常必须带失败原因"
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_06_o2_missing_required_field_is_rejected():
    """FB-P204-06：O2 缺必填（shot_package 等）→ 拒绝，且无副作用。"""
    from core.film_bridge import mapping

    before = snapshot_state()
    with pytest.raises(mapping.MappingRejected) as excinfo:
        mapping.validate_o2({"node": "O2"})
    assert excinfo.value.failures, "拒绝异常必须带失败原因"
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_07_o3_missing_required_field_is_rejected():
    """FB-P204-07：O3 缺必填（units 等）→ 拒绝，且无副作用。"""
    from core.film_bridge import binding

    before = snapshot_state()
    with pytest.raises(binding.BindingRejected) as excinfo:
        binding.validate_o3({"node": "O3"})
    assert excinfo.value.failures, "拒绝异常必须带失败原因"
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


# ---------------------------------------------------------------------------
# 平台侧复用语义层（validator.passed=false）
# ---------------------------------------------------------------------------
@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_08_validator_passed_false_is_rejected_by_platform(contract_module, package):
    """FB-P204-08：**平台侧**也必须拒绝 `validator.passed=false`（不能只契约层拒）。"""
    package["validators"][0]["passed"] = False
    before = snapshot_state()
    with pytest.raises(contract_module.ContractRejected) as excinfo:
        contract_module.validate_shot_package(package)
    assert excinfo.value.stage == "semantic", excinfo.value.stage
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_09_non_original_source_mode_is_rejected(contract_module, package):
    """FB-P204-09：`source_mode != original` → 原创链门禁拒绝，且无副作用。"""
    package["source_mode"] = "remake"
    package["shots"][0]["source_mode"] = "remake"
    before = snapshot_state()
    with pytest.raises(contract_module.ContractRejected) as excinfo:
        contract_module.validate_shot_package(package)
    assert excinfo.value.stage in ("semantic", "source_mode"), excinfo.value.stage
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_10_valid_package_passes(contract_module, package):
    """FB-P204-10：基线样例**必须通过**平台侧校验（否则上面的负向断言无意义）。"""
    result = contract_module.validate_shot_package(package)
    assert result["shot_count"] == 3
    assert result["source_mode"] == "original"


@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_p204_11_rejection_leaves_no_side_effect_in_any_order(contract_module, package):
    """FB-P204-11：连续多次拒绝后，证据态仍然**逐表一致**（拒绝路径无累积写入）。"""
    before = snapshot_state()
    for mutate in (
        lambda p: p.pop("validators"),
        lambda p: p.__setitem__("source_mode", "bootleg"),
        lambda p: p.__setitem__("validators", []),
    ):
        broken = copy.deepcopy(package)
        mutate(broken)
        with pytest.raises(contract_module.ContractRejected):
            contract_module.validate_shot_package(broken)
    assert before.diff(snapshot_state()) == {}, "多次拒绝后出现了累积副作用"
