"""P3 · agent B：N7 brief → 创作槽位转换器 / 原创风险闸 / 配方版本沉淀。

**验收口径**：
1. **转换器 + 覆盖报告**：拿**真实 Run43 brief**（8 镜全高风险、无改写证据）跑 transform，
   必须给出槽位、coverage 数值、missing 清单（真实列出 brief 给不了的东西）；
2. **高风险闸**（P3 退出条件）：真实 brief → **BLOCKED**（给 required_evidence）；
   构造有改写证据的变体 → 放行；**验证冻结链真的拦得住**（unresolved 非空 → 冻结 409）；
3. **配方版本**：新版本文件含 ≥8 条已验证参数 + 提示词骨架 + ≥6 条失败模式，**每条带 evidence**；
   旧版本文件哈希未变；
4. **配方可被新 Run 引用**：新 Run 引用新配方版本且记录版本号 + 哈希；
5. **ExecutionPlan 三个字段**：转换结果能写进 `source_brief_sha256` /
   `brief_transformer_version` / `brief_transform_report_sha256`。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from core import creative_slots, original_risk, recipe_versioning
from core.models import Artifact, Run

#: 仓库根（platform/core/ → 仓库根）
ROOT = Path(__file__).resolve().parents[2]

#: **真实** Run43 brief（N7 产出的 confirmed brief，8 镜全高风险）。
REAL_BRIEF_REL = ("output/cards/T1-20261111-马尔芙小姐/"
                  "对标卡-dy-7694187934047636736_confirmed_brief.json")

#: 配方包里的同一份夹具（内容应与真实 brief 一致）。
FIXTURE_BRIEF_REL = "_tools/remake/fixtures/run43_risk_brief.json"

#: 最小合法单元（execution_plan.schema.json 要求 units 至少 1 项）。
_UNIT = {"id": "G1", "shots": [1], "frames": 124}


def canonical_hash_of_first_plan(run) -> str:
    """本 Run 的**第一版**方案哈希（用于断言旧方案没被改写）。"""
    art = Artifact.objects.filter(run=run, type="plan").order_by("id").first()
    return ((art.meta or {}).get("plan") or {}).get("plan_sha256") or ""


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _rewritten_variant(brief: dict) -> dict:
    """构造「有改写证据」的变体（每个高风险镜都有 guard + 覆盖 + 具体 swaps）。"""
    out = copy.deepcopy(brief)
    shot_ids = [s["shot_id"] for s in out["shots"]]
    out["ai_blueprint"] = {
        "core_formula": "对峙→回应→告白：同一根魔杖，三次改换执杖者",
        "variables": {
            "swaps": [{"shot_id": sid,
                       "from": "原片人物/场景/台词",
                       "to": "换成本片自有角色、场景与台词（见逐镜 swaps）"}
                      for sid in shot_ids],
        },
        "prompt": "subject_definitions:\n<Picture 1> is the identity authority ...",
        "originality_guard": "必须改写清单：① 全部人物外观 ② 全部场景 ③ 全部台词 ④ 收尾告白",
        "rewritten_shot_ids": shot_ids,
    }
    return out


# ============================================================ 转换器 + 覆盖报告
class CreativeSlotsTransformTest(SimpleTestCase):
    """brief → 创作槽位 + 覆盖报告（有损可见）。"""

    @classmethod
    def setUpClass(cls):
        cls.brief = _load(REAL_BRIEF_REL)
        cls.result = creative_slots.transform(cls.brief)

    def test_real_brief_is_the_one_we_think_it_is(self):
        """样本前提：8 镜全高风险、无改写证据、无 production_shots。"""
        self.assertEqual(len(self.brief["shots"]), 8)
        self.assertTrue(all(s["original_risk"] == "高" for s in self.brief["shots"]))
        self.assertTrue(all(s["reuse_type"] == "必须改写" for s in self.brief["shots"]))
        self.assertEqual(self.brief["production_shots"], [])
        self.assertEqual(self.brief["ai_blueprint"]["core_formula"], "")
        self.assertEqual(self.brief["ai_blueprint"]["originality_guard"], "")

    def test_fixture_matches_real_brief(self):
        """配方包里的夹具与真实 brief 内容一致（同一份事实，不漂移）。"""
        self.assertEqual(_load(FIXTURE_BRIEF_REL), self.brief)

    def test_required_slots_present(self):
        """必须覆盖的槽位一个都不能少。"""
        slots = self.result["slots"]
        for key in ("subject", "wardrobe", "setting", "narrative_beats",
                    "cta_or_end_frame", "original_risk"):
            self.assertIn(key, slots)
            self.assertIn("value", slots[key])
            self.assertIn("evidence", slots[key])
            self.assertIn("needs_review", slots[key])

    def test_subject_slot_comes_from_brief_candidates(self):
        """主体槽位只取 brief 里写出来的候选（不臆造）。"""
        subject = self.result["slots"]["subject"]["value"]
        labels = [x["label"] for x in subject]
        self.assertIn("对峙人物", labels)
        row = next(x for x in subject if x["label"] == "对峙人物")
        self.assertEqual(row["candidates"], ["金发女法师", "银发女法师"])
        self.assertEqual(row["shot_id"], "S01")

    def test_narrative_beats_cover_all_shots(self):
        beats = self.result["slots"]["narrative_beats"]["value"]
        self.assertEqual(len(beats), 8)
        self.assertEqual(beats[0]["shot_id"], "S01")
        self.assertEqual(beats[-1]["shot_id"], "S08")
        self.assertTrue(beats[0]["narrative_function"])
        self.assertTrue(beats[0]["shot_size"])

    def test_original_risk_slot_reflects_brief(self):
        risk = self.result["slots"]["original_risk"]["value"]
        self.assertEqual(risk["level"], "高")
        self.assertEqual(risk["high_risk_shot_count"], 8)
        self.assertEqual(risk["must_rewrite_shot_count"], 8)
        self.assertEqual(risk["high_risk_shot_ids"], ["S01", "S02", "S03", "S04",
                                                      "S05", "S06", "S07", "S08"])

    def test_report_is_lossy_visible(self):
        """有损可见：`lossy: true` + coverage 数值。"""
        rep = self.result["report"]
        self.assertIs(rep["lossy"], True)
        self.assertIsInstance(rep["coverage"], float)
        self.assertGreater(rep["coverage"], 0.0)
        self.assertLess(rep["coverage"], 1.0)
        self.assertEqual(rep["coverage"],
                         round(rep["coverage_detail"]["adopted"] / rep["coverage_detail"]["total_fields"]
                               + 0.5 * rep["coverage_detail"]["partial"]
                               / rep["coverage_detail"]["total_fields"], 4))
        self.assertEqual(rep["transformer_version"], creative_slots.TRANSFORMER_VERSION)

    def test_missing_lists_what_brief_cannot_give(self):
        """missing 必须**真实**列出 brief 给不了的东西。"""
        missing = {m["field"]: m for m in self.result["report"]["missing"]}
        for want in ("form_camera_move",     # 真实运镜
                     "cut_points_exact",     # 真实切点
                     "audio_tracks",          # 声音分轨
                     "shot_boundaries_exact",  # 镜次边界
                     "slot_audio_motif",     # 音频母题
                     "delivery_spec",        # 交付规格
                     "reference_images"):     # 定妆图
            self.assertIn(want, missing)
            self.assertTrue(missing[want]["why"])
            self.assertTrue(missing[want]["impact"])
            self.assertTrue(missing[want]["how_to_get"])
        # 高风险 brief 的改写证据也必须在 missing 里（它是空串 → dropped）
        self.assertEqual(missing["ai_blueprint_originality_guard"]["status"], "dropped")

    def test_no_fabrication_for_underivable_slots(self):
        """brief 给不了的槽位一律空值（**不填占位值**）。"""
        slots = self.result["slots"]
        for key in ("audio_motif", "palette", "time_of_day"):
            self.assertEqual(slots[key]["value"], "")
            self.assertTrue(slots[key]["needs_review"])

    def test_all_variable_groups_classified(self):
        """真实 brief 的 32 个变量分组全部命中规则（没有悄悄丢掉的）。"""
        self.assertEqual(self.result["report"]["unclassified_variable_groups"], [])

    def test_transform_is_deterministic(self):
        again = creative_slots.transform(_load(REAL_BRIEF_REL))
        self.assertEqual(creative_slots.canonical_hash(again["report"]),
                         creative_slots.canonical_hash(self.result["report"]))

    def test_brief_without_shots_is_rejected(self):
        with self.assertRaises(creative_slots.BriefTransformError):
            creative_slots.transform({"source": {}, "shots": []})

    def test_brief_plan_fields_is_one_line_integration(self):
        """R2/R4 一行接入用：只返回要写进 plan 的那几个字段。"""
        fields = creative_slots.brief_plan_fields(
            self.brief, brief_path=REAL_BRIEF_REL, brief_sha256="c" * 64)
        self.assertEqual(set(fields), {"source_brief_sha256",
                                       "brief_transformer_version",
                                       "brief_transform_report_sha256",
                                       "brief_transform"})
        self.assertEqual(fields["source_brief_sha256"], "c" * 64)
        self.assertTrue(fields["brief_transform"]["lossy"])
        self.assertIsInstance(fields["brief_transform"]["coverage"], float)
        # 与 attach_to_plan 产出的同名字段一致
        full = creative_slots.attach_to_plan({}, self.result, brief_path=REAL_BRIEF_REL,
                                             brief_sha256="c" * 64)
        for k in fields:
            self.assertEqual(fields[k], full[k])

    def test_attach_to_plan_writes_three_fields(self):
        """ExecutionPlan 的三个字段能被转换结果写满。"""
        from core.schema_loader import canonical_hash, validate_schema
        plan = {
            "schema": "video/execution-plan/1", "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "test", "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64, "units": [_UNIT], "reference_bindings": [],
            "prompt_sha256_by_unit": {}, "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {}, "unresolved": [],
        }
        out = creative_slots.attach_to_plan(plan, self.result,
                                            brief_path=REAL_BRIEF_REL,
                                            brief_sha256="b" * 64)
        self.assertEqual(out["source_brief_sha256"], "b" * 64)
        self.assertEqual(out["brief_transformer_version"],
                         creative_slots.TRANSFORMER_VERSION)
        self.assertEqual(len(out["brief_transform_report_sha256"]), 64)
        # 有损可见：plan 上也带着 coverage
        self.assertTrue(out["brief_transform"]["lossy"])
        self.assertIsInstance(out["brief_transform"]["coverage"], float)
        # schema 认这三个字段
        out["plan_sha256"] = canonical_hash(out)
        validate_schema("execution_plan", out)


# ==================================================================== 原创风险闸
class OriginalRiskGateTest(SimpleTestCase):
    """高风险未改写不能生成（闸门，不是提示）。"""

    def setUp(self):
        self.brief = _load(REAL_BRIEF_REL)

    def test_real_brief_is_blocked(self):
        result = original_risk.assess(self.brief)
        self.assertTrue(result["blocking"])
        self.assertEqual(result["level"], "高")
        self.assertEqual(result["shot_stats"]["high_risk_count"], 8)
        self.assertEqual(result["shot_stats"]["must_rewrite_count"], 8)
        self.assertEqual(result["shot_stats"]["shots_requiring_rewrite"], 8)
        self.assertEqual(result["shot_stats"]["shots_with_ok_evidence"], 0)

    def test_required_evidence_tells_what_to_supply(self):
        result = original_risk.assess(self.brief)
        self.assertEqual(len(result["required_evidence"]), 8)
        first = result["required_evidence"][0]
        self.assertEqual(first["shot_id"], "S01")
        joined = " ".join(first["needed"])
        self.assertIn("originality_guard", joined)
        self.assertIn("rewritten_shot_ids", joined)
        self.assertIn("swaps", joined)
        self.assertIn("ai_blueprint.originality_guard", first["expected_shape"])
        self.assertIn("ai_blueprint.swaps", first["expected_shape"])

    def test_assert_generatable_raises(self):
        with self.assertRaises(original_risk.OriginalRiskBlocked) as ctx:
            original_risk.assert_generatable(self.brief)
        self.assertEqual(ctx.exception.code, original_risk.BLOCK_CODE)

    def test_unresolved_items_are_fail_closed(self):
        """高风险未改写 → 进 unresolved（→ 冻结必被拒）。"""
        items = original_risk.unresolved_items(self.brief)
        self.assertEqual(len(items), 8)
        for it in items:
            self.assertEqual(it["code"], original_risk.BLOCK_CODE)
            self.assertEqual(it["severity"], "error")
            self.assertTrue(it["detail"])

    def test_rewritten_variant_passes(self):
        """构造有改写证据的变体 → 放行。"""
        variant = _rewritten_variant(self.brief)
        result = original_risk.assess(variant)
        self.assertFalse(result["blocking"])
        self.assertEqual(result["required_evidence"], [])
        self.assertEqual(result["shot_stats"]["shots_with_ok_evidence"], 8)
        self.assertEqual(original_risk.unresolved_items(variant), [])
        # 放行时也要能拿到结论
        self.assertEqual(original_risk.assert_generatable(variant)["level"], "高")

    def test_guard_alone_is_not_enough(self):
        """只写 originality_guard（不覆盖镜次、不给 swaps）→ 仍 BLOCKED。"""
        variant = copy.deepcopy(self.brief)
        variant["ai_blueprint"]["originality_guard"] = "必须改写：全部人物"
        result = original_risk.assess(variant)
        self.assertTrue(result["blocking"])

    def test_ids_without_concrete_swaps_still_block(self):
        """覆盖了镜次但 swaps 不具体 → 仍 BLOCKED。"""
        variant = copy.deepcopy(self.brief)
        variant["ai_blueprint"]["originality_guard"] = "必须改写清单"
        variant["ai_blueprint"]["rewritten_shot_ids"] = [s["shot_id"] for s in self.brief["shots"]]
        variant["ai_blueprint"]["swaps"] = [{"shot_id": s["shot_id"], "to": "同上"}
                                            for s in self.brief["shots"]]
        result = original_risk.assess(variant)
        self.assertTrue(result["blocking"])

    def test_summary_is_readable(self):
        s = original_risk.summarize(original_risk.assess(self.brief))
        self.assertIn("BLOCKED", s)
        s2 = original_risk.summarize(
            original_risk.assess(_rewritten_variant(self.brief)))
        self.assertIn("通过", s2)


# ================================================== 冻结链真拦得住（unresolved）
class FreezeChainTest(TestCase):
    """unresolved 非空 → 冻结 409（这条链已存在，本测试验证它**真的拦得住**）。"""

    def setUp(self):
        self.client = APIClient()
        self.brief = _load(REAL_BRIEF_REL)

    def _plan_with_unresolved(self, items):
        from core.schema_loader import canonical_hash
        plan = {
            "schema": "video/execution-plan/1", "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "test", "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64, "units": [_UNIT], "reference_bindings": [],
            "prompt_sha256_by_unit": {}, "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {}, "unresolved": items,
        }
        plan["plan_sha256"] = canonical_hash(plan)
        return plan

    def _run_with_plan(self, plan):
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={},
                                 pipeline_key="remake.h3.local_to_api.v1")
        Artifact.objects.create(run=run, type="plan", path="out/runs/x/execution_plan.json",
                                status=Artifact.Status.DRAFT,
                                meta={"plan": plan, "state": "draft"})
        return run

    def test_freeze_rejected_when_unresolved_not_empty(self):
        items = original_risk.unresolved_items(self.brief)
        run = self._run_with_plan(self._plan_with_unresolved(items))
        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run.id, {}, format="json")
        self.assertEqual(resp.status_code, 409, resp.data)
        codes = [r["code"] for r in resp.data["reasons"]]
        self.assertIn("unresolved_not_empty", codes)
        detail = json.dumps(resp.data["reasons"], ensure_ascii=False)
        self.assertIn(original_risk.BLOCK_CODE, detail)

    def test_freeze_would_pass_when_unresolved_empty(self):
        """对照：unresolved 清空后，冻结闸**不再**因未决项拦（证明拦的是未决项本身）。"""
        run = self._run_with_plan(self._plan_with_unresolved([]))
        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run.id, {}, format="json")
        self.assertEqual(resp.status_code, 409)          # 仍因 n3_not_approved 拦
        codes = [r["code"] for r in resp.data["reasons"]]
        self.assertNotIn("unresolved_not_empty", codes)
        self.assertIn("n3_not_approved", codes)


# ==================================================================== 配方版本
class RecipeVersionTest(SimpleTestCase):
    """配方版本沉淀（≥8 参数 + 骨架 + ≥6 失败模式，每条带 evidence）。"""

    def test_version_file_exists(self):
        p = recipe_versioning.version_path(recipe_versioning.VERSION_ID)
        self.assertTrue(p.is_file(), str(p))

    def test_version_has_required_sections(self):
        data = recipe_versioning.load_version(recipe_versioning.VERSION_ID)
        self.assertGreaterEqual(len(data["verified_parameters"]), 8)
        self.assertGreaterEqual(len(data["failure_modes"]), 6)
        self.assertEqual(len(data["prompt_skeleton"]["sections"]), 6)
        self.assertEqual(data["prompt_skeleton"]["format"], "six_field")
        self.assertEqual(data["prompt_skeleton"]["language"], "en")

    def test_every_entry_has_evidence(self):
        """没有证据的不许沉淀。"""
        data = recipe_versioning.load_version(recipe_versioning.VERSION_ID)
        for p in data["verified_parameters"]:
            self.assertTrue(p.get("evidence"), p["id"])
            self.assertTrue(any(e.get("sha256") for e in p["evidence"]), p["id"])
        for m in data["failure_modes"]:
            self.assertTrue(m.get("evidence"), m["id"])
            self.assertTrue(any(e.get("sha256") for e in m["evidence"]), m["id"])
        self.assertEqual(data["entries_without_evidence"], [])

    def test_verified_parameters_cover_the_known_contract(self):
        ids = {p["id"] for p in
               recipe_versioning.load_version(recipe_versioning.VERSION_ID)["verified_parameters"]}
        for want in ("frame_grid_17k5", "trained_frame_range_124_362",
                     "local_profile_768p_24fps", "turbo_4_step",
                     "ref_image_size_match_or_max", "resolution_formula_1024",
                     "prompt_six_field_required", "prompt_english_only",
                     "prompt_no_time_range", "picture_n_order_is_slot_order"):
            self.assertIn(want, ids)

    def test_failure_modes_cover_the_known_breakages(self):
        ids = {m["id"] for m in
               recipe_versioning.load_version(recipe_versioning.VERSION_ID)["failure_modes"]}
        for want in ("hand_deformity", "triptych_seam_drift", "text_leakage",
                     "cut_point_early", "widget_literal_overrides_link",
                     "savevideo_output_in_images_bucket",
                     "ref_image_size_illegal_value", "mediapipe_non_ascii_path"):
            self.assertIn(want, ids)

    def test_production_recipe_is_untouched(self):
        """生产配方**只读**：新版本另存，旧文件哈希不变。"""
        prod = recipe_versioning.workspace_root() / recipe_versioning.PRODUCTION_RECIPE_REL
        sha = recipe_versioning.file_sha256(prod)
        data = json.loads(prod.read_text(encoding="utf-8"))
        self.assertEqual(data["recipe_version"], "p2-recipe-capability/1")
        self.assertEqual(len(data["unsupported"]), 3)
        # 再生成一次新版本（幂等，不覆盖）→ 旧文件哈希不变
        recipe_versioning.ensure_version()
        self.assertEqual(recipe_versioning.file_sha256(prod), sha)
        # 新版本记录了旧版本的哈希（可追溯）
        new = recipe_versioning.load_version(recipe_versioning.VERSION_ID)
        self.assertEqual(new["supersedes"]["sha256"], sha)

    def test_write_version_refuses_to_overwrite(self):
        with self.assertRaises(recipe_versioning.RecipeVersionError):
            recipe_versioning.write_version(
                recipe_versioning.build_payload(recipe_versioning.VERSION_ID))

    def test_versions_listed_with_hash(self):
        versions = recipe_versioning.list_versions()
        ids = [v["version_id"] for v in versions]
        self.assertIn(recipe_versioning.VERSION_ID, ids)
        row = next(v for v in versions if v["version_id"] == recipe_versioning.VERSION_ID)
        self.assertEqual(len(row["sha256"]), 64)
        self.assertTrue(row["recipe_version"])


# ========================================================== 配方可被新 Run 引用
class RecipeBindingTest(TestCase):
    """新 Run 能引用新配方版本，且记录版本号 + 哈希。"""

    def test_bind_to_plan_records_version_and_hash(self):
        plan = {
            "schema": "video/execution-plan/1", "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "p0-remake-tools/2026-11-21", "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64, "units": [], "reference_bindings": [],
            "prompt_sha256_by_unit": {}, "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {}, "unresolved": [],
        }
        out = recipe_versioning.bind_to_plan(plan, recipe_versioning.VERSION_ID)
        binding = out["recipe_binding"]
        self.assertEqual(binding["version_id"], recipe_versioning.VERSION_ID)
        self.assertEqual(binding["recipe_version"], recipe_versioning.RECIPE_VERSION)
        self.assertEqual(len(binding["sha256"]), 64)
        self.assertEqual(binding["sha256"],
                         recipe_versioning.file_sha256(
                             recipe_versioning.version_path(recipe_versioning.VERSION_ID)))
        self.assertEqual(out["recipe_version"], recipe_versioning.RECIPE_VERSION)
        # 旧 plan 的 recipe_version 不受影响（不原地改）
        self.assertEqual(plan["recipe_version"], "p0-remake-tools/2026-11-21")

    def test_resolve_for_params(self):
        self.assertEqual(recipe_versioning.resolve_for_params(
            {"recipe_version_id": recipe_versioning.VERSION_ID}),
            recipe_versioning.VERSION_ID)
        self.assertTrue(recipe_versioning.resolve_for_params({}))

    def test_new_run_can_reference_new_version(self):
        """新 Run → 引用新配方版本 → plan 里记下版本号与哈希。"""
        from core.schema_loader import canonical_hash, validate_schema
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING,
                                 params={"recipe_version_id": recipe_versioning.VERSION_ID},
                                 pipeline_key="remake.h3.local_to_api.v1")
        version_id = recipe_versioning.resolve_for_params(run.params)
        plan = {
            "schema": "video/execution-plan/1", "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "p0-remake-tools/2026-11-21", "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64, "units": [_UNIT], "reference_bindings": [],
            "prompt_sha256_by_unit": {}, "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": [], "unresolved": [],
        }
        plan["final_payload_sha256_by_unit"] = {}
        plan = recipe_versioning.bind_to_plan(plan, version_id)
        plan["plan_sha256"] = canonical_hash(plan)
        validate_schema("execution_plan", plan)
        self.assertEqual(plan["recipe_version"], recipe_versioning.RECIPE_VERSION)
        self.assertEqual(len(plan["recipe_binding"]["sha256"]), 64)
        view = recipe_versioning.plan_binding_view(plan)
        self.assertTrue(view["bound"])
        self.assertEqual(view["version_id"], recipe_versioning.VERSION_ID)

    def test_production_recipe_binding_keeps_old_version(self):
        """引用旧版本（v1）时，版本号仍是旧的——**旧 Run 仍引用旧版本**。"""
        plan = {"recipe_version": "p0-remake-tools/2026-11-21"}
        out = recipe_versioning.bind_to_plan(plan, "remake.h3.local_to_api.v1")
        self.assertEqual(out["recipe_version"], "p2-recipe-capability/1")
        self.assertEqual(len(out["recipe_binding"]["sha256"]), 64)


# ==================================================================== 端点
class BriefTransformEndpointTest(TestCase):
    """`POST /api/runs/{id}/remake/brief-transform`（端到端）。"""

    def setUp(self):
        self.client = APIClient()
        self.brief = _load(REAL_BRIEF_REL)

    def _run_with_plan(self):
        from core.schema_loader import canonical_hash
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={},
                                 pipeline_key="remake.h3.local_to_api.v1")
        plan = {
            "schema": "video/execution-plan/1", "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "p0-remake-tools/2026-11-21", "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64, "units": [_UNIT], "reference_bindings": [],
            "prompt_sha256_by_unit": {}, "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {}, "unresolved": [],
        }
        plan["plan_sha256"] = canonical_hash(plan)
        Artifact.objects.create(run=run, type="plan",
                                path="out/runs/x/execution_plan.json",
                                status=Artifact.Status.DRAFT,
                                meta={"plan": plan, "state": "draft"})
        return run

    def test_real_brief_is_blocked_and_writes_unresolved(self):
        """真实 brief → 409 + required_evidence，且未决项进了 unresolved。"""
        run = self._run_with_plan()
        resp = self.client.post("/api/runs/%d/remake/brief-transform" % run.id,
                                {"brief_path": REAL_BRIEF_REL}, format="json")
        self.assertEqual(resp.status_code, 409, resp.data)
        self.assertEqual(resp.data["reason_code"], original_risk.BLOCK_CODE)
        self.assertTrue(resp.data["lossy"])
        self.assertIsInstance(resp.data["coverage"], float)
        self.assertEqual(len(resp.data["required_evidence"]), 8)
        self.assertEqual(len(resp.data["missing"]), len(
            creative_slots.transform(self.brief)["report"]["missing"]))
        # 未决项进了方案 → 冻结必被拒
        plan = resp.data["plan"]
        self.assertTrue(plan["unresolved"])
        self.assertEqual(plan["source_brief_sha256"],
                         creative_slots.file_sha256(ROOT / REAL_BRIEF_REL))
        self.assertEqual(plan["brief_transformer_version"],
                         creative_slots.TRANSFORMER_VERSION)
        self.assertEqual(len(plan["brief_transform_report_sha256"]), 64)

        freeze = self.client.post("/api/runs/%d/remake/plan/freeze" % run.id, {},
                                  format="json")
        self.assertEqual(freeze.status_code, 409)
        codes = [x["code"] for x in freeze.data["reasons"]]
        self.assertIn("unresolved_not_empty", codes)

    def test_rewritten_variant_passes(self):
        """有改写证据的变体 → 200 放行。"""
        variant = _rewritten_variant(self.brief)
        path = ROOT / "out" / "_p3_test_rewritten_brief.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(variant, ensure_ascii=False), encoding="utf-8")
        try:
            run = self._run_with_plan()
            resp = self.client.post("/api/runs/%d/remake/brief-transform" % run.id,
                                    {"brief_path": str(path)}, format="json")
            self.assertEqual(resp.status_code, 200, resp.data)
            self.assertTrue(resp.data["ok"])
            self.assertFalse(resp.data["original_risk"]["blocking"])
            self.assertEqual(resp.data["plan"]["unresolved"], [])
        finally:
            path.unlink(missing_ok=True)

    def test_missing_brief_is_blocked(self):
        run = self._run_with_plan()
        resp = self.client.post("/api/runs/%d/remake/brief-transform" % run.id,
                                {"brief_path": "no/such/brief.json"}, format="json")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["reason_code"], "brief_missing")


class RecipeVersionEndpointTest(TestCase):
    """`GET/POST /api/runs/{id}/remake/recipe-version`。"""

    def setUp(self):
        self.client = APIClient()
        from core.schema_loader import canonical_hash
        self.run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={},
                                      pipeline_key="remake.h3.local_to_api.v1")
        plan = {
            "schema": "video/execution-plan/1", "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "p0-remake-tools/2026-11-21", "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64, "units": [_UNIT], "reference_bindings": [],
            "prompt_sha256_by_unit": {}, "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {}, "unresolved": [],
        }
        plan["plan_sha256"] = canonical_hash(plan)
        Artifact.objects.create(run=self.run, type="plan",
                                path="out/runs/x/execution_plan.json",
                                status=Artifact.Status.DRAFT,
                                meta={"plan": plan, "state": "draft"})

    def test_get_reports_binding_and_manifest(self):
        resp = self.client.get("/api/runs/%d/remake/recipe-version" % self.run.id)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("manifest", resp.data)
        ids = [v["version_id"] for v in resp.data["manifest"]["versions"]]
        self.assertIn(recipe_versioning.VERSION_ID, ids)
        self.assertFalse(resp.data["binding"]["bound"])

    def test_post_binds_new_version(self):
        """新 Run 引用新配方版本 → 记录版本号 + 哈希。"""
        resp = self.client.post("/api/runs/%d/remake/recipe-version" % self.run.id,
                                {"version_id": recipe_versioning.VERSION_ID},
                                format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertTrue(resp.data["bound"])
        self.assertEqual(resp.data["recipe_version"], recipe_versioning.RECIPE_VERSION)
        self.assertEqual(len(resp.data["sha256"]), 64)
        self.assertEqual(resp.data["plan"]["recipe_version"],
                         recipe_versioning.RECIPE_VERSION)
        # 旧方案没被改写（新 revision 另存）
        self.assertEqual(resp.data["plan"]["revision"], 2)
        self.assertEqual(resp.data["plan"]["supersedes_plan_sha256"],
                         canonical_hash_of_first_plan(self.run))
