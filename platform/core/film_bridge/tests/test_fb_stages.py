"""P3-01 · 九阶段 schema / validator / skip / 失效传播（fail-closed）。

覆盖验收标准（主计划 §4.4 P3-01）：
1. **S04 / S08 为必做**；**S03 / S06 可跳**且跳过留 `SKIPPED` 记录；
2. **缺任一 required input 必须被拒**（fail-closed），错误信息可定位到缺失项；
3. `S05` 改稿 → 旧 `S06` 标 `stale`；旧产物不覆盖；切回不改历史；
4. `S06` **不修改**已锁定的 S05（前后 hash 不变）；
5. validator 的**语义层判定**与 schema 层判定分开且都被覆盖；
6. 每阶段证据来源与适配差异**非空**；总账 `YOKO-FEATURE-MAP.md` 已存在。

本文件**只读** `config/film/stages/**` 与 `docs/reference/**`，不写任何数据。
"""
from __future__ import annotations

import unittest

from core.film_bridge import stages


# ────────────────────────────────────────────── 最小合法产物

def _document(stage_label: str) -> str:
    """最小可用的**完整交付稿**（2026-12-16 起九个阶段都要求 `document`）。"""
    return "# %s\n\n状态：待人工确认\n\n【版本卡 · %s · v001】\n" % (stage_label, stage_label)


def _s01_payload(duration=120):
    return {
        "document": _document("01 概念锚定"),
        "protagonist": "沈砚，青瓷厂钳工，左耳有旧烫伤",
        "core_conflict": "沈砚发现窑炉里烧出的不是自家批次的釉料",
        "hook": "一批错釉把整厂账目串到了他手里",
        "duration_sec": duration,
        "visual_style": "低饱和青灰，晨雾侧光，35mm",
        "ending": "沈砚在窑口当众敲碎那批错釉并自请离厂",
    }


def _s02_payload():
    return {
        "document": (
            "# 02 角色圣经 / Character Bible · characters-v001\n\n"
            "待人工确认（本稿为草稿，供作者审阅采用）\n\n"
            "## 一、人物名册（总览）\n\n"
            "| 姓名 | 身份 | 一句话人设 | 外在目标 | 人物弧 |\n"
            "|---|---|---|---|---|\n"
            "| 沈砚 | 掌窑 | 认死理，不肯替人担责 | 守住窑场的规矩 | 守规矩 → 认破规矩 |\n\n"
            "## 二、主角档案 · 沈砚（★说话特征锁死，供 05 道使用）\n\n"
            "基本档案：34 岁，掌窑。长相：方下颌，右眉尾一道旧疤。\n\n"
            "说话特征（★锁定，05 必须遵守）：句尾常带一句「我再想想」。\n\n"
            "## 三、知情状态与连续性表\n\n"
            "接单时知道错釉已出窑；出稿前不知道是谁下的手。\n\n"
            "【版本卡 · 02 角色圣经】\n\n"
            "成果：characters-v001.md\n版本：v001\n状态：草稿待确认\n"
        ),
        "characters": [{
            "name": "沈砚",
            "age": "34",
            "facial_features": "方下颌，右眉尾一道旧疤",
            "hairstyle": "短寸，鬓角推平",
            "hair_color": "黑",
            "clothing": "靛蓝工装，袖口沾白釉",
            "speech_tic": "句尾常带一句‘我再想想’",
            "personality": "认死理，不肯替人担责",
        }]
    }


def _s03_payload():
    return {
        "document": _document("03 世界观"),
        "space_rules": ["窑场以火口为界，越线者自弃器物"],
        "power_levels": ["掌窑 > 窑工 > 搬坯"],
        "era_style": "民国末年，江南瓷业",
    }


def _s04_payload(total=120):
    return {
        "document": _document("04 分场大纲"),
        "scenes": [{
            "scene_id": "SC01",
            "time_space": "日·窑场火口",
            "characters": ["沈砚"],
            "duration_budget_sec": total,
            "blocking": "沈砚自左入画，停在火口三步外",
            "emotional_turn": "由例行巡视转为发现异样",
        }]
    }


def _s05_payload():
    return {
        "document": _document("05 正式剧本"),
        "scenes": [{
            "scene_id": "SC01",
            "action": "沈砚蹲下，用铁钎挑开灰层，釉面浮出陌生的缠枝纹",
            "dialogue": [
                {"line_id": "SC01-01", "character": "沈砚", "line": "这纹路不是我们窑上的。", "estimated_duration_sec": 2.4}
            ],
        }]
    }


def _s06_payload():
    return {
        "document": _document("06 剧本压力测试"),
        "report": {
            "findings": [{"severity": "low", "issue": "第二场缺少环境声提示"}],
            "suggestions": ["在第二场补一段窑口风声"],
            "s05_hash_before": "a" * 64,
            "s05_hash_after": "a" * 64,
        }
    }


def _s07_payload(locked=True, approval="human_confirmed", origin="SYSTEM_AUTO",
                 approved_by="负责人"):
    # 2026-12-17：S07 完整稿必须带**机器可读资产块**（`yoko-assets`），
    # 且 entries 要带齐 label/state_id/scenes/prompt —— 见 S07-ASSET-BLOCK-PRESENT。
    block = ("```yoko-assets\n"
             '[{"id":"AST-SUBJ-01","label":"主体甲","kind":"character",'
             '"stateId":"default","scenes":["S01"],'
             '"descriptor":"主体甲的固定外貌描述",'
             '"prompt":"主体甲的完整独立图片生成提示词"}]\n'
             "```")
    return {
        "document": _document("07 图像资产") + "\n\n" + block,
        "asset_manifest": {
            "locked": locked,
            "entries": [{
                "asset_id": "AST-SUBJ-01",
                "label": "主体甲",
                "category": "character",
                "state_id": "default",
                "scenes": ["S01"],
                "descriptor": "主体甲的固定外貌描述",
                "prompt": "主体甲的完整独立图片生成提示词",
                "revision": 1,
                "origin": origin,
                "approval": approval,
                "approved_by": approved_by,
                "content_sha256": "b" * 64,
            }],
        }
    }


def _s08_payload(line_dur=3.0, err=0.4, split_hint=None):
    ln = {"line_id": "L01", "natural_duration_sec": line_dur, "duration_error_sec": err}
    if split_hint is not None:
        ln["split_hint"] = split_hint
    return {
        "document": _document("08 表演设计"),
        "scenes": [{
            "scene_id": "SC01",
            "micro_expression": "眉峰先松后紧",
            "reaction": "手停在铁钎上",
            "voice_tone": "压低，不看人",
            "ambience": "窑口风声由远及近",
            "lines": [ln],
        }]
    }


def _s09_payload(n=2):
    shots = []
    for i in range(n):
        sh = {
            "shot_id": "SH%02d" % (i + 1),
            "ordinal": i + 1,
            "shot_size": "中景" if i == 0 else "特写",
            "camera_move": "缓推" if i == 0 else "固定",
            "duration_sec": 4.0,
            "video_prompt": "a worker crouches and pries ash from a kiln mouth, cold grey dawn light",
        }
        if i > 0:
            sh["continuity"] = {"axis": "left", "pose_relay": "承接上一镜蹲姿"}
        shots.append(sh)
    return {"document": _document("09 镜头与视频提示词"), "shots": shots}


# ────────────────────────────────────────────── 用例

class StageDefinitionTest(unittest.TestCase):
    """定义层：九阶段齐全、必做/可跳符合权威表、规则声明与实现同源。"""

    def test_nine_stages_load(self):
        st = stages.load_all()
        self.assertEqual(tuple(st.keys()), stages.STAGE_ORDER)
        self.assertEqual(len(st), 9)

    def test_required_and_skippable_match_authority(self):
        """[R] §9.1.1：S04 与 S08 必做；S03 与 S06 可跳。"""
        st = stages.load_all()
        for sid in stages.REQUIRED_STAGES:
            self.assertTrue(st[sid].required, sid)
            self.assertFalse(st[sid].skippable, sid)
        for sid in stages.SKIPPABLE_STAGES:
            self.assertFalse(st[sid].required, sid)
            self.assertTrue(st[sid].skippable, sid)
        # S04 / S08 必须在必做集合里，且**不可跳**
        self.assertIn("S04", stages.REQUIRED_STAGES)
        self.assertIn("S08", stages.REQUIRED_STAGES)
        self.assertNotIn("S04", stages.SKIPPABLE_STAGES)
        self.assertNotIn("S08", stages.SKIPPABLE_STAGES)

    def test_s06_does_not_count_as_lock(self):
        """S06 不是剧本定稿，**不参与锁稿计数**（[R] §9.1.1 表下硬规则）。"""
        self.assertFalse(stages.load_stage("S06").counts_as_lock)
        self.assertTrue(stages.load_stage("S05").counts_as_lock)

    def test_rule_coverage_both_ways(self):
        """声明的规则都有实现；实现的规则都被声明（防「文档写了但不执行」）。"""
        cov = stages.rule_coverage()
        self.assertEqual(cov["declared_without_impl"], [])
        self.assertEqual(cov["impl_without_declared"], [])

    def test_every_stage_has_evidence_and_adaptation(self):
        """每阶段的证据来源与适配差异**非空**（定稿要求）。"""
        for sid, st in stages.load_all().items():
            self.assertTrue(st.evidence_sources, sid)
            self.assertTrue(st.adaptation_diff.strip(), sid)
            self.assertTrue(st.semantic_rules, sid)

    def test_feature_map_exists(self):
        """P3-01 第二段的前置：总账必须已落地，否则不得定稿。"""
        from core.film_bridge.stages import _REPO_ROOT
        p = _REPO_ROOT / "docs" / "reference" / "YOKO-FEATURE-MAP.md"
        self.assertTrue(p.is_file(), "总账未落地：%s" % p)
        text = p.read_text(encoding="utf-8")
        for y in ("Y1", "Y11", "Y18"):
            self.assertIn(y, text)

    def test_upstream_chain_is_ordered(self):
        """阶段链顺序与上游声明自洽。"""
        st = stages.load_all()
        for sid, s in st.items():
            for up in s.upstream_stages:
                self.assertIn(up, st)
                self.assertLess(stages.STAGE_ORDER.index(up),
                                stages.STAGE_ORDER.index(sid))


class RequiredInputsTest(unittest.TestCase):
    """第 1 层：required inputs —— **缺一项即拒**，不填默认值兜底。"""

    def _inputs(self, sid):
        base = {
            "S01": {"theme": "窑变", "route": "竖屏短剧", "aspect_ratio": "9:16",
                    "target_duration_sec": 120},
            "S02": {"s01_lock_hash": "a" * 64, "protagonist_ref": "沈砚"},
            "S03": {"s02_lock_hash": "a" * 64, "needs_fictional_rules": True},
            "S04": {"s03_state": "LOCKED", "character_list": ["沈砚"], "route": "竖屏短剧",
                    "target_duration_sec": 120},
            "S05": {"s04_lock_hash": "a" * 64, "scene_outline": {"scenes": []}},
            "S06": {"s05_lock_hash": "a" * 64, "script_ref": "S05#1"},
            "S07": {"s06_state": "LOCKED", "character_list": ["沈砚"],
                    "scene_outline": {"scenes": []}},
            "S08": {"s05_lock_hash": "a" * 64,
                    "asset_manifest_locked": {"locked": True, "entries": []}},
            "S09": {"s08_lock_hash": "a" * 64, "asset_manifest_locked": {"locked": True, "entries": []},
                    "performance_design": {"scenes": []}},
        }
        return base[sid]

    def test_all_inputs_present_passes(self):
        for sid in stages.STAGE_ORDER:
            failures = stages.check_required_inputs(sid, self._inputs(sid))
            self.assertEqual(failures, [], "%s 合法输入不应失败" % sid)

    def test_missing_input_rejected(self):
        """逐个删除每个必填输入 → 必须被拒，且错误信息指到缺失项。"""
        for sid in stages.STAGE_ORDER:
            full = self._inputs(sid)
            for key in stages.load_stage(sid).required_input_keys:
                partial = dict(full)
                partial.pop(key)
                failures = stages.check_required_inputs(sid, partial)
                self.assertTrue(failures, "%s 缺 %s 却未被拒" % (sid, key))
                self.assertTrue(any(key in f for f in failures),
                                "%s 缺 %s 的错误信息未指到该键：%s" % (sid, key, failures))

    def test_empty_input_rejected(self):
        """空值不算「已提供」。"""
        full = self._inputs("S01")
        full["theme"] = "   "
        failures = stages.check_required_inputs("S01", full)
        self.assertTrue(failures)
        self.assertTrue(any("theme" in f for f in failures))

    def test_type_mismatch_rejected(self):
        full = self._inputs("S01")
        full["target_duration_sec"] = "120"
        failures = stages.check_required_inputs("S01", full)
        self.assertTrue(failures)
        self.assertTrue(any("target_duration_sec" in f for f in failures))

    def test_optional_input_may_be_absent(self):
        full = self._inputs("S05")
        self.assertNotIn("knowledge_selection", full)
        self.assertEqual(stages.check_required_inputs("S05", full), [])


class SchemaLayerTest(unittest.TestCase):
    """第 2 层：schema 层（draft-07）。"""

    def test_missing_required_field_rejected(self):
        payload = _s01_payload()
        del payload["hook"]
        with self.assertRaises(stages.StageRejected) as ctx:
            stages.validate_stage("S01", payload)
        self.assertEqual(ctx.exception.layer, "schema")

    def test_wrong_type_rejected(self):
        payload = _s01_payload()
        payload["duration_sec"] = "120"
        with self.assertRaises(stages.StageRejected) as ctx:
            stages.validate_stage("S01", payload)
        self.assertEqual(ctx.exception.layer, "schema")


class SemanticLayerTest(unittest.TestCase):
    """第 3 层：语义层 —— draft-07 表达不了的那部分。"""

    def _ctx(self, **kw):
        base = {"route_target_duration_sec": 120, "max_line_duration_sec": 6.0}
        base.update(kw)
        return base

    def test_s01_vague_setting_rejected(self):
        """禁空泛形容词。"""
        payload = _s01_payload()
        payload["visual_style"] = "很美"
        failures = stages.semantic_failures("S01", payload, self._ctx())
        self.assertTrue(any("S01-CONCRETE_SETTING" in f or "visual_style" in f for f in failures))

    def test_s01_duration_route_mismatch_rejected(self):
        payload = _s01_payload(duration=90)
        failures = stages.semantic_failures("S01", payload, self._ctx())
        self.assertTrue(any("duration_sec" in f for f in failures))

    def test_s01_missing_route_constraint_is_fail_closed(self):
        """缺路线约束 → 拒绝，**不做默认值兜底**。"""
        failures = stages.semantic_failures("S01", _s01_payload(), {})
        self.assertTrue(any("route_target_duration_sec" in f for f in failures))

    def test_s02_vague_appearance_rejected(self):
        payload = _s02_payload()
        payload["characters"][0]["facial_features"] = "很帅"
        failures = stages.semantic_failures("S02", payload, self._ctx())
        self.assertTrue(any("facial_features" in f for f in failures))

    def test_s03_skipped_must_not_carry_fake_content(self):
        failures = stages.semantic_failures("S03", _s03_payload(), self._ctx(skipped=True))
        self.assertTrue(failures)
        failures = stages.semantic_failures("S03", {}, self._ctx(skipped=True))
        self.assertEqual(failures, [])

    def test_s04_scene_budget_required(self):
        payload = _s04_payload()
        payload["scenes"][0]["duration_budget_sec"] = 0
        failures = stages.semantic_failures("S04", payload, self._ctx())
        self.assertTrue(any("duration_budget_sec" in f for f in failures))

    def test_s04_total_duration_must_match_route(self):
        failures = stages.semantic_failures("S04", _s04_payload(total=90), self._ctx())
        self.assertTrue(any("合计" in f for f in failures))

    def test_s05_abstract_action_rejected(self):
        payload = _s05_payload()
        payload["scenes"][0]["action"] = ""
        failures = stages.semantic_failures("S05", payload, self._ctx())
        self.assertTrue(any("action" in f for f in failures))

    # —— Phase 2 · 2.3 · S05 结构化台词行（E9）——
    def test_s05_dialogue_without_line_id_rejected(self):
        """台词行缺 `line_id` ⇒ 判失败（S08 靠它逐字引用同一句台词）。"""
        payload = _s05_payload()
        payload["scenes"][0]["dialogue"][0].pop("line_id")
        failures = stages.semantic_failures("S05", payload, self._ctx())
        self.assertTrue(any("line_id" in f for f in failures), failures)

    def test_s05_dialogue_duplicate_line_id_rejected(self):
        """同一场次内 `line_id` 重复 ⇒ 判失败（S08 无法对回唯一一句台词）。"""
        payload = _s05_payload()
        payload["scenes"][0]["dialogue"].append(
            {"line_id": "SC01-01", "character": "沈砚", "line": "再问一遍。"})
        failures = stages.semantic_failures("S05", payload, self._ctx())
        self.assertTrue(any("line_id 重复" in f for f in failures), failures)

    def test_s05_without_dialogue_is_allowed(self):
        """`dialogue` 是**可选**字段：存量剧本没有台词行也**不得**判失败。"""
        payload = _s05_payload()
        payload["scenes"][0].pop("dialogue")
        failures = stages.semantic_failures("S05", payload, self._ctx())
        self.assertEqual([], failures)

    def test_s05_empty_dialogue_is_allowed(self):
        """纯动作场次给 `dialogue: []` ⇒ 合法。"""
        payload = _s05_payload()
        payload["scenes"][0]["dialogue"] = []
        failures = stages.semantic_failures("S05", payload, self._ctx())
        self.assertEqual([], failures)

    def test_s05_dialogue_line_text_not_empty(self):
        """台词正文为空 ⇒ 判失败（fail-closed，与 E2 同体例）。"""
        payload = _s05_payload()
        payload["scenes"][0]["dialogue"][0]["line"] = ""
        failures = stages.semantic_failures("S05", payload, self._ctx())
        self.assertTrue(any("台词正文" in f for f in failures), failures)

    def test_s05_normalization_synthesizes_line_id(self):
        """模型没给 `line_id` ⇒ 归一化**确定性合成**一个（场次号-行号）。"""
        from core.film_bridge import generation
        payload = {
            "scenes": [{
                "scene_id": "SC02",
                "action": "沈砚把铁钎插进砖缝，撬开一块松动的窑砖。",
                "dialogue": [
                    {"character": "沈砚", "line": "底下是空的。"},
                    {"character": "阿沅", "line": "退后。"},
                ],
            }],
        }
        out = generation._normalize("S05", payload, {})
        lines = out["scenes"][0]["dialogue"]
        self.assertEqual(["SC02-01", "SC02-02"], [ln["line_id"] for ln in lines])

    def test_s05_normalization_keeps_model_line_id(self):
        """模型给了 `line_id` ⇒ 原样保留（不覆盖）。"""
        from core.film_bridge import generation
        payload = {
            "scenes": [{
                "scene_id": "SC02",
                "action": "沈砚把铁钎插进砖缝，撬开一块松动的窑砖。",
                "dialogue": [{"line_id": "L-77", "character": "沈砚", "line": "底下是空的。"}],
            }],
        }
        out = generation._normalize("S05", payload, {})
        self.assertEqual("L-77", out["scenes"][0]["dialogue"][0]["line_id"])

    def test_s06_must_not_write_back_s05(self):
        """S06 只出报告，**绝不修改 S05**。"""
        failures = stages.semantic_failures(
            "S06", _s06_payload(), self._ctx(s05_hash_before="a" * 64, s05_hash_after="b" * 64))
        self.assertTrue(any("S05 hash 变了" in f for f in failures))
        payload = _s06_payload()
        payload["script"] = {"scenes": []}
        failures = stages.semantic_failures(
            "S06", payload, self._ctx(s05_hash_before="a" * 64, s05_hash_after="a" * 64))
        self.assertTrue(any("script" in f for f in failures))

    def test_s06_missing_hash_proof_is_fail_closed(self):
        """两处都没有 hash 证据 → 拒绝（fail-closed）。"""
        payload = {"report": {"findings": [], "suggestions": []}}
        failures = stages.semantic_failures("S06", payload, self._ctx())
        self.assertTrue(any("s05_hash_before" in f for f in failures))

    def test_s07_first_candidate_is_system_auto_not_approved(self):
        """D10：首张自动候选，**不得伪装用户批准**。"""
        failures = stages.semantic_failures(
            "S07", _s07_payload(locked=True, approval="human_confirmed", approved_by=""),
            self._ctx())
        self.assertTrue(any("approved_by" in f for f in failures))

    def test_s07_locked_manifest_requires_human_confirmation(self):
        failures = stages.semantic_failures(
            "S07", _s07_payload(locked=True, approval="pending"), self._ctx())
        self.assertTrue(any("locked" in f for f in failures))

    def test_s07_unlocked_candidate_is_normal_state(self):
        """候选未锁是**常规状态**，不是失败。"""
        failures = stages.semantic_failures(
            "S07", _s07_payload(locked=False, approval="pending"), self._ctx())
        self.assertEqual(failures, [])

    def test_s08_line_duration_required(self):
        payload = _s08_payload()
        del payload["scenes"][0]["lines"][0]["natural_duration_sec"]
        failures = stages.semantic_failures("S08", payload, self._ctx())
        self.assertTrue(any("natural_duration_sec" in f for f in failures))

    def test_s08_missing_lines_is_rejected(self):
        """S08 缺 `lines` ⇒ **拒绝**（曾 fail-open 放行：模型改用别的字段名即可绕过）。"""
        payload = _s08_payload()
        del payload["scenes"][0]["lines"]
        failures = stages.semantic_failures("S08", payload, self._ctx())
        self.assertTrue(any("缺台词 lines" in f for f in failures), failures)

    def test_s08_empty_lines_is_rejected(self):
        """S08 `lines` 为空数组 ⇒ **拒绝**（台词时长不得整体缺失）。"""
        payload = _s08_payload()
        payload["scenes"][0]["lines"] = []
        failures = stages.semantic_failures("S08", payload, self._ctx())
        self.assertTrue(any("lines 为空" in f for f in failures), failures)

    def test_s08_schema_requires_non_empty_lines(self):
        """S08 的 `output_schema` 把 `lines` 列为必填且 `minItems>=1`。

        这条同时保证：**提示词里会出现 `lines`**（`_schema_hint` 只展开
        `required` 里的字段）⇒ 模型知道要输出什么字段名。
        """
        schema = stages.load_stage("S08").output_schema
        item = schema["properties"]["scenes"]["items"]
        self.assertIn("lines", item["required"])
        self.assertGreaterEqual(item["properties"]["lines"]["minItems"], 1)

    def test_s08_overlong_line_needs_split_hint(self):
        failures = stages.semantic_failures("S08", _s08_payload(line_dur=12.0), self._ctx())
        self.assertTrue(any("split_hint" in f for f in failures))
        failures = stages.semantic_failures(
            "S08", _s08_payload(line_dur=12.0, split_hint="拆成两句"), self._ctx())
        self.assertEqual(failures, [])

    def test_s08_missing_limit_is_fail_closed(self):
        failures = stages.semantic_failures("S08", _s08_payload(), {"route_target_duration_sec": 120})
        self.assertTrue(any("max_line_duration_sec" in f for f in failures))

    def test_s09_shot_order_must_be_contiguous(self):
        payload = _s09_payload()
        payload["shots"][1]["ordinal"] = 5
        failures = stages.semantic_failures("S09", payload, self._ctx())
        self.assertTrue(any("ordinal" in f for f in failures))

    def test_s09_continuity_must_be_declared(self):
        payload = _s09_payload()
        del payload["shots"][1]["continuity"]
        failures = stages.semantic_failures("S09", payload, self._ctx())
        self.assertTrue(any("continuity" in f for f in failures))


class SkipSemanticsTest(unittest.TestCase):
    """skip 语义：可跳阶段留 `SKIPPED` 记录；不可跳阶段拒绝跳过。"""

    def test_skippable_stages_build_record(self):
        for sid in stages.SKIPPABLE_STAGES:
            rec = stages.build_skip_record(sid, "题材不需架空规则", "负责人")
            self.assertEqual(rec["status"], "SKIPPED")
            self.assertEqual(rec["stage_id"], sid)
            self.assertEqual(rec["approved_by"], "负责人")
            self.assertFalse(rec["counts_as_lock"])

    def test_non_skippable_stage_rejects_skip(self):
        for sid in ("S01", "S02", "S04", "S05", "S07", "S08", "S09"):
            with self.assertRaises(stages.StageRejected) as ctx:
                stages.build_skip_record(sid, "想跳", "负责人")
            self.assertEqual(ctx.exception.layer, "skip")

    def test_skip_requires_reason_and_approver(self):
        with self.assertRaises(stages.StageRejected):
            stages.build_skip_record("S03", "", "负责人")
        with self.assertRaises(stages.StageRejected):
            stages.build_skip_record("S03", "题材不需架空", "")


class InvalidationTest(unittest.TestCase):
    """失效传播：S05 改稿 → 旧 S06 stale；切回不改历史。"""

    def test_s05_change_marks_s06_stale(self):
        """[R] L714：S05 改稿时旧 S06 报告也必须 stale。"""
        plan = stages.invalidation_plan("S05")
        self.assertIn("S06", plan["stale"])
        self.assertIn("S06", plan["downstream"])
        self.assertIn("S07", plan["stale"])
        self.assertIn("S08", plan["stale"])
        self.assertIn("S09", plan["stale"])

    def test_downstream_order(self):
        self.assertEqual(stages.downstream_stages("S01"),
                         ["S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09"])
        self.assertEqual(stages.downstream_stages("S09"), [])

    def test_restore_does_not_modify_history(self):
        plan = stages.invalidation_plan("S05")
        self.assertIn("新头版本", plan["restore"])
        self.assertIn("旧 Artifact 不被覆盖", plan["history_policy"])

    def test_unknown_stage_rejected(self):
        with self.assertRaises(stages.StageRejected):
            stages.downstream_stages("S99")
        with self.assertRaises(stages.StageRejected):
            stages.load_stage("S99")


class EndToEndStageChainTest(unittest.TestCase):
    """链路级：九个阶段按序各校验一次，确认整链可过。"""

    def test_full_chain_validates(self):
        ctx = {"route_target_duration_sec": 120, "max_line_duration_sec": 6.0}
        cases = [
            ("S01", _s01_payload(), ctx),
            ("S02", _s02_payload(), ctx),
            ("S03", _s03_payload(), ctx),
            ("S04", _s04_payload(), ctx),
            ("S05", _s05_payload(), ctx),
            ("S06", _s06_payload(), ctx),
            ("S07", _s07_payload(), ctx),
            ("S08", _s08_payload(), ctx),
            ("S09", _s09_payload(), ctx),
        ]
        for sid, payload, c in cases:
            res = stages.validate_stage(sid, payload, c)
            self.assertTrue(res["passed"], sid)
            self.assertEqual(res["stage_id"], sid)


if __name__ == "__main__":
    unittest.main()
