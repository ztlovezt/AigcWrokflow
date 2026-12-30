"""P1 · 流水线定义 + 资产登记的契约测试。

覆盖：
- `PipelineDefinition`：schema 是唯一真相源、非法定义 fail-closed、
  人工闸门与 M6 预算口径（机器闸门 L0 不计入）；
- `AssetRegistry`：全文件流式哈希、来源 A/B/C 的准入、外部生图默认拒绝、
  客户素材不出网、绑定必须追得到资产（v3 §7.2 铁律 5）。
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase

from core import asset_registry, pipeline_definition
from core.models import Asset, Run

ROOT = Path(settings.WORKSPACE_ROOT)
PIPELINE_KEY = "remake.h3.local_to_api.v1"


class P1PipelineDefinitionTest(TestCase):
    """流水线定义。"""

    def test_definition_loads_and_validates(self):
        defn = pipeline_definition.load(PIPELINE_KEY)
        self.assertEqual(defn["pipeline_key"], PIPELINE_KEY)
        self.assertEqual(defn["schema"], "video/pipeline-definition/1")
        self.assertEqual(pipeline_definition.node_keys(defn),
                         ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"])
        # 定义哈希稳定（同一份定义永远同一个哈希）
        self.assertEqual(pipeline_definition.definition_sha256(defn),
                         pipeline_definition.definition_sha256(defn))

    def test_definition_matches_schema_truth(self):
        """定义文件必须能过 config/schemas/pipeline-definition.schema.json。"""
        from core.schema_loader import validate_schema
        defn = pipeline_definition.load(PIPELINE_KEY)
        validate_schema("pipeline_definition", defn)  # 不抛异常即通过

    def test_human_gates_exclude_machine_gate(self):
        defn = pipeline_definition.load(PIPELINE_KEY)
        humans = [g["gate"] for g in pipeline_definition.human_gates(defn)]
        machines = [g["gate"] for g in pipeline_definition.machine_gates(defn)]
        self.assertEqual(humans, ["N1", "N2", "N3", "N4", "N5", "N6"])
        self.assertEqual(machines, ["L0"])
        budget = pipeline_definition.decision_budget(defn)
        self.assertEqual(budget["count"], 6)
        self.assertEqual(budget["max"], 6)
        self.assertFalse(budget["exceeded"])

    def test_dependency_graph_is_resolvable(self):
        defn = pipeline_definition.load(PIPELINE_KEY)
        for key in pipeline_definition.node_keys(defn):
            for dep in pipeline_definition.depends_on(defn, key):
                self.assertIn(dep, pipeline_definition.node_keys(defn))

    def test_missing_definition_is_fail_closed(self):
        with self.assertRaises(pipeline_definition.PipelineDefinitionError) as cm:
            pipeline_definition.load("no.such.pipeline.v9")
        self.assertEqual(cm.exception.code, "definition_missing")

    def test_invalid_definition_is_fail_closed(self):
        """非法定义必须抛异常（而不是建出一堆半截节点）。"""
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            bad = {"schema": "video/pipeline-definition/1", "pipeline_key": "bad.v1",
                   "version": 1, "nodes": [{"key": "R0", "title": "x", "adapter": "y",
                                           "depends_on": ["NOPE"]}]}
            (tmpdir / "bad.v1.json").write_text(json.dumps(bad), encoding="utf-8")
            with mock.patch.object(pipeline_definition, "pipeline_dir", return_value=tmpdir):
                with self.assertRaises(pipeline_definition.PipelineDefinitionError) as cm:
                    pipeline_definition.load("bad.v1")
            self.assertEqual(cm.exception.code, "definition_unknown_dependency")

    def test_gate_budget_over_limit_is_rejected(self):
        """人工闸门超过 M6 上限（6）的定义必须被拒。

        注：schema 的 gate 枚举只有 N1–N6 + L0，所以「超预算」只能来自
        绕过 schema 的构造——这正是要守住的最后一道（一致性检查）。
        """
        gates = [{"gate": g, "kind": "human"} for g in
                 ("N1", "N2", "N3", "N4", "N5", "N6")]
        gates.append({"gate": "N7", "kind": "human"})
        bad = {"schema": "video/pipeline-definition/1", "pipeline_key": "bad.v2",
               "version": 1, "gates": gates,
               "nodes": [{"key": "R0", "title": "x", "adapter": "y"}]}
        with self.assertRaises(pipeline_definition.PipelineDefinitionError) as cm:
            pipeline_definition._check_consistency(bad)
        self.assertEqual(cm.exception.code, "definition_gate_budget_exceeded")
        self.assertEqual(pipeline_definition.MAX_HUMAN_GATES, 6)


class P1AssetRegistryTest(TestCase):
    """资产登记。"""

    def setUp(self):
        self.run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={})
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        # 红队 S4 修复后：资产要发布到 ComfyUI input/ —— 测试里指向临时目录，
        # 避免污染真实的 D 盘 ComfyUI input。
        self._old_input = os.environ.get("COMFYUI_INPUT_DIR")
        os.environ["COMFYUI_INPUT_DIR"] = str(self.dir / "comfy_input")
        (self.dir / "comfy_input").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if self._old_input is None:
            os.environ.pop("COMFYUI_INPUT_DIR", None)
        else:
            os.environ["COMFYUI_INPUT_DIR"] = self._old_input
        self.tmp.cleanup()

    def _write(self, name: str, size: int = 1024) -> Path:
        p = self.dir / name
        p.write_bytes(b"A" * size)
        return p

    # ---------------------------------------------------------------- 哈希
    def test_file_sha256_is_full_file_streaming(self):
        """哈希必须覆盖全文件：改尾部必须改哈希（不是「前 1MiB」也不是「路径+大小」）。"""
        p = self.dir / "big.bin"
        p.write_bytes(b"A" * (1 << 20) + b"B" * 4096)
        h1 = asset_registry.file_sha256(p)
        p.write_bytes(b"A" * (1 << 20) + b"C" * 4096)
        h2 = asset_registry.file_sha256(p)
        self.assertNotEqual(h1, h2)
        # 与 hashlib 的全文件结果一致
        self.assertEqual(h1, hashlib.sha256(
            (b"A" * (1 << 20) + b"B" * 4096)).hexdigest())

    def test_file_sha256_missing_file_raises(self):
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.file_sha256(self.dir / "nope.bin")
        self.assertEqual(cm.exception.code, "asset_file_missing")

    # ---------------------------------------------------------------- 来源
    def test_register_own_material(self):
        p = self._write("own.jpg")
        asset = asset_registry.register(asset_id="AST-1", asset_type="character", path=p,
                                        origin=Asset.Origin.OWN, views=["front"],
                                        slot="subject", material_class="own", run=self.run)
        self.assertTrue(asset.is_usable)
        self.assertEqual(asset_registry.slot_of(asset), "subject")
        self.assertEqual(len(asset.content_sha256), 64)

    def test_external_gen_is_rejected_by_default(self):
        p = self._write("gen.jpg")
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.register(asset_id="AST-2", asset_type="character", path=p,
                                    origin=Asset.Origin.EXTERNAL_GEN, run=self.run)
        self.assertEqual(cm.exception.code, "external_gen_not_approved")
        self.assertEqual(Asset.objects.filter(asset_id="AST-2").count(), 0)

    def test_external_gen_allowed_with_approved(self):
        p = self._write("gen2.jpg")
        asset = asset_registry.register(asset_id="AST-3", asset_type="character", path=p,
                                        origin=Asset.Origin.EXTERNAL_GEN,
                                        source={"approved": True}, run=self.run)
        self.assertTrue(asset.is_usable)

    def test_client_material_is_local_only(self):
        """客户素材可登记，但**不得**登记为可出网资产。"""
        p = self._write("client.jpg")
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.register(asset_id="AST-4", asset_type="character", path=p,
                                    origin=Asset.Origin.OWN, material_class="client",
                                    egress="external_ok", run=self.run)
        self.assertEqual(cm.exception.code, "client_asset_not_egressable")
        asset = asset_registry.register(asset_id="AST-5", asset_type="character", path=p,
                                        origin=Asset.Origin.OWN, material_class="client",
                                        run=self.run)
        self.assertEqual(asset_registry.egress_of(asset), "local_only")
        self.assertFalse(asset_registry.egress_allowed(asset))

    def test_invalid_origin_rejected(self):
        p = self._write("x.jpg")
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.register(asset_id="AST-6", asset_type="character", path=p,
                                    origin="from_the_internet", run=self.run)
        self.assertEqual(cm.exception.code, "asset_origin_invalid")

    # ---------------------------------------------------------------- 绑定
    def _plan(self, bindings):
        return {"reference_bindings": bindings}

    def test_bindings_without_asset_id_rejected(self):
        p = self._write("b.jpg")
        asset_registry.register(asset_id="AST-7", asset_type="character", path=p,
                                origin=Asset.Origin.OWN, run=self.run)
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.bindings_for(self._plan([
                {"slot": "subject", "content_sha256": asset_registry.file_sha256(p)}]))
        self.assertEqual(cm.exception.code, "binding_without_asset_id")

    def test_bindings_with_unknown_asset_rejected(self):
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.bindings_for(self._plan([
                {"slot": "subject", "asset_id": "AST-NOPE", "content_sha256": "a" * 64}]))
        self.assertEqual(cm.exception.code, "asset_not_found")

    def test_bindings_with_hash_mismatch_rejected(self):
        p = self._write("c.jpg")
        asset_registry.register(asset_id="AST-8", asset_type="character", path=p,
                                origin=Asset.Origin.OWN, run=self.run)
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.bindings_for(self._plan([
                {"slot": "subject", "asset_id": "AST-8", "content_sha256": "b" * 64}]))
        self.assertEqual(cm.exception.code, "asset_hash_mismatch")

    def test_bindings_with_unapproved_asset_rejected(self):
        p = self._write("d.jpg")
        asset_registry.register(asset_id="AST-9", asset_type="character", path=p,
                                origin=Asset.Origin.OWN, moderation={"result": "pending"},
                                run=self.run)
        with self.assertRaises(asset_registry.AssetError) as cm:
            asset_registry.bindings_for(self._plan([
                {"slot": "subject", "asset_id": "AST-9",
                 "content_sha256": asset_registry.file_sha256(p)}]))
        self.assertEqual(cm.exception.code, "asset_not_usable")

    def test_bindings_ok(self):
        p = self._write("e.jpg")
        asset_registry.register(asset_id="AST-10", asset_type="character", path=p,
                                origin=Asset.Origin.OWN, views=["front"], slot="subject",
                                run=self.run)
        sha = asset_registry.file_sha256(p)
        out = asset_registry.bindings_for(self._plan([
            {"slot": "subject", "asset_id": "AST-10", "content_sha256": sha,
             "views_used": ["front"]}]))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["slot"], "subject")
        self.assertEqual(out[0]["content_sha256"], sha)
        self.assertEqual(out[0]["views_used"], ["front"])
