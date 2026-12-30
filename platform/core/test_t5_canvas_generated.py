"""T5（2026-11-30）· R4 画布的真实出片状态、自动分镜与 R5 单点重跑。

纪律：全部使用临时工作区与 HTTP 探针桩；R5 只走到事务入队，绝不启动 worker、
不调用 ComfyUI 出片，也不修改真实 Run#118。
"""
from __future__ import annotations

import json
from unittest.mock import patch

from core import views
from core.models import Artifact, ExecutionAttempt, NodeTask, Outbox
from core.test_t5_storyboard_rework import T5Base


class CanvasGeneratedBase(T5Base):
    """复用既有 R 链脚手架，再补 plan.shots 与 breakdown 的真实关联形状。"""

    def setUp(self):
        super().setUp()
        # 画布监控不能依赖开发者机器上的 8188；每个用例自行切换可用 / 不可用。
        probe_patcher = patch(
            "core.comfyui_runner._get", return_value={"system": {"comfyui_version": "test"}}
        )
        self.comfy_probe = probe_patcher.start()
        self.addCleanup(probe_patcher.stop)

    def _units(self):
        return [
            {"id": "G1", "shots": [1], "frames": 124, "layout": "single"},
            {"id": "G2", "shots": [2, 3], "frames": 158, "layout": "single"},
            # 旧方案可能只有 shot_range；自动分镜应能按同一真实镜次来源兼容。
            {"id": "G3", "shot_range": [4, 4], "frames": 141, "layout": "single"},
        ]

    def _write_breakdown(self, descriptions, rel="breakdown.json"):
        rows = []
        for index, desc in descriptions.items():
            rows.append({"index": index, "vlm": {"description": desc}})
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"shots": rows}, ensure_ascii=False), encoding="utf-8")
        return rel

    def _canvas_run(self, *, descriptions=None, storyboard=None, frozen=True,
                    breakdown_rel="breakdown.json", units=None, node_status=None):
        params = {}
        if descriptions is not None:
            params["breakdown_path"] = self._write_breakdown(
                descriptions, rel=breakdown_rel)
        if storyboard is not None:
            params["storyboard"] = storyboard
        return self._make_run(params=params, units=units or self._units(),
                              frozen=frozen, node_status=node_status)

    def _canvas(self, run):
        response = self.client.get("/api/runs/%d/remake/canvas" % run.id)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def _add_sample(self, run, unit="G1", filename=None):
        filename = filename or ("remake_%s_00001_.mp4" % unit.lower())
        video = self.root / "out" / "runs" / ("run-%d" % run.id) / "samples" / filename
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(b"test-only-no-gpu")
        return Artifact.objects.create(
            run=run, node_task=run.nodes.get(node_key="R5"), type="sample_video",
            path=video.relative_to(self.root).as_posix(), checksum="s" * 64,
            meta={"unit": unit, "prompt_id": "test-prompt"})

    def _done_r5(self, *, frozen=True):
        run = self._canvas_run(
            descriptions={1: "灰发少年回头。", 2: "金发女巫举杖。", 3: "两人对峙。", 4: "镜头拉远。"},
            frozen=frozen,
            node_status={"R4": NodeTask.Status.DONE, "R5": NodeTask.Status.DONE},
        )
        node = run.nodes.get(node_key="R5")
        node.progress = {
            "sample_units": [{"unit": "G1", "path": "out/old/g1.mp4"}],
            "queue": {"units": ["G1"], "units_by_job": {"old-job": "G1"},
                      "jobs": [{"job_key": "old-job", "unit": "G1"}]},
            "hint": "旧样片仍在",
        }
        node.save(update_fields=["progress", "updated_at"])
        ExecutionAttempt.objects.create(
            run=run, node=node, node_key="R5", plan_hash="c" * 64,
            attempt_no=1, state=ExecutionAttempt.State.SUCCEEDED,
            job_key="old-job", heal={"unit": "G1"})
        return run


class CanvasAutoStoryboardTest(CanvasGeneratedBase):
    def test_every_item_has_auto_storyboard_and_manual_text_stays_verbatim(self):
        run = self._canvas_run(
            descriptions={1: "灰发少年在古堡走廊回头。", 2: "金发女巫举起魔杖。", 3: "两人隔空对峙。"},
            storyboard={"G1": "Shot 1: an English creator brief stays untouched."},
        )
        data = self._canvas(run)
        items = {row["unit"]: row for row in data["workflows"]}
        self.assertEqual(items["G1"]["storyboard"],
                         "Shot 1: an English creator brief stays untouched.")
        self.assertEqual(items["G1"]["storyboard_auto"], "镜#1：灰发少年在古堡走廊回头。")
        for row in items.values():
            self.assertIn("storyboard_auto", row)
        run.refresh_from_db()
        self.assertNotIn("storyboard_auto", run.params or {})

    def test_multiple_shots_join_in_plan_order_and_missing_description_is_explicit(self):
        run = self._canvas_run(descriptions={1: "首镜。", 2: "金发女巫举起魔杖。", 3: ""})
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        self.assertEqual(items["G2"]["storyboard_auto"],
                         "镜#2：金发女巫举起魔杖。；镜#3（无描述）")

    def test_auto_storyboard_is_truncated_to_200_chars_with_ellipsis(self):
        run = self._canvas_run(descriptions={1: "长" * 260})
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        text = items["G1"]["storyboard_auto"]
        self.assertEqual(len(text), views.CANVAS_STORYBOARD_AUTO_MAX_LEN)
        self.assertTrue(text.startswith("镜#1："))
        self.assertTrue(text.endswith("…"))

    def test_legacy_shot_range_uses_the_same_breakdown_description(self):
        run = self._canvas_run(descriptions={4: "第四镜真实描述。"})
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        self.assertEqual(items["G3"]["storyboard_auto"], "镜#4：第四镜真实描述。")
        # 已不在当前 plan 的旧 workflow 没有镜号：明确占位，不能编一个「镜#N」。
        self.assertEqual(views._canvas_storyboard_auto({}, {}), "（当前方案未列镜次）")

    def test_missing_breakdown_degrades_to_no_description_without_endpoint_error(self):
        run = self._make_run(params={"breakdown_path": "not-found.json"}, units=self._units())
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        self.assertEqual(items["G1"]["storyboard_auto"], "镜#1（无描述）")
        self.assertEqual(items["G2"]["storyboard_auto"], "镜#2（无描述）；镜#3（无描述）")


class CanvasGeneratedFactTest(CanvasGeneratedBase):
    def test_generated_and_sample_path_come_from_current_run_artifacts(self):
        run = self._canvas_run(descriptions={1: "首镜。", 2: "次镜。", 3: "第三镜。", 4: "第四镜。"})
        sample = self._add_sample(run, "G1")
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        self.assertTrue(items["G1"]["generated"])
        self.assertEqual(items["G1"]["sample_path"], sample.path)
        self.assertTrue((self.root / sample.path).is_file())
        self.assertFalse(items["G2"]["generated"])
        self.assertEqual(items["G2"]["sample_path"], "")

    def test_latest_sample_artifact_is_the_exposed_path(self):
        run = self._canvas_run(descriptions={1: "首镜。"})
        self._add_sample(run, "G1", filename="round-1.mp4")
        latest = self._add_sample(run, "G1", filename="round-2.mp4")
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        self.assertEqual(items["G1"]["sample_path"], latest.path)

    def test_other_runs_sample_does_not_mark_this_unit_generated(self):
        other = self._canvas_run(descriptions={1: "别的 Run。"})
        self._add_sample(other, "G1")
        run = self._canvas_run(descriptions={1: "当前 Run。"})
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        self.assertFalse(items["G1"]["generated"])
        self.assertEqual(items["G1"]["sample_path"], "")


class CanvasComfyUIProbeTest(CanvasGeneratedBase):
    def test_available_probe_returns_true_and_uses_short_system_stats_probe(self):
        run = self._canvas_run(descriptions={1: "首镜。"})
        data = self._canvas(run)
        self.assertTrue(data["comfyui_available"])
        self.comfy_probe.assert_called_once_with(
            views.CANVAS_COMFYUI_URL, "/system_stats", timeout=1.0)

    def test_probe_failure_returns_false_not_http_error(self):
        self.comfy_probe.side_effect = TimeoutError("test timeout")
        run = self._canvas_run(descriptions={1: "首镜。"})
        data = self._canvas(run)
        self.assertFalse(data["comfyui_available"])
        self.assertEqual(data["count"], 3)


class R5DoneSingleUnitRerunTest(CanvasGeneratedBase):
    def _start(self, run, body):
        with self._services_ok():
            return self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                    body, format="json")

    def test_done_with_units_enqueues_new_round_and_preserves_old_progress(self):
        run = self._done_r5()
        response = self._start(run, {"units": ["G1"]})
        self.assertEqual(response.status_code, 202, response.data)
        self.assertTrue(response.data["queued"])
        self.assertEqual(response.data["jobs"][0]["attempt_no"], 101)
        self.assertNotEqual(response.data["job_key"], "old-job")
        node = run.nodes.get(node_key="R5")
        node.refresh_from_db()
        self.assertEqual(node.status, NodeTask.Status.PENDING)
        self.assertEqual(node.progress["sample_units"],
                         [{"unit": "G1", "path": "out/old/g1.mp4"}])
        self.assertEqual(node.progress["queue"]["units_by_job"]["old-job"], "G1")
        self.assertIn(response.data["job_key"], node.progress["queue"]["units_by_job"])
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 1)

    def test_done_without_units_keeps_legacy_node_not_ready_behavior(self):
        run = self._done_r5()
        response = self._start(run, {})
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data["reason_code"], "node_not_ready")
        self.assertEqual(run.nodes.get(node_key="R5").status, NodeTask.Status.DONE)
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 0)

    def test_done_rerun_still_requires_frozen_plan_and_does_not_mutate_state(self):
        run = self._done_r5(frozen=False)
        response = self._start(run, {"units": ["G1"]})
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data["reason_code"], "plan_not_frozen")
        self.assertEqual(run.nodes.get(node_key="R5").status, NodeTask.Status.DONE)
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 0)

    def test_done_rerun_rejects_unknown_unit_before_state_transition(self):
        run = self._done_r5()
        response = self._start(run, {"units": ["G99"]})
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data["reason_code"], "unit_not_in_plan")
        self.assertEqual(run.nodes.get(node_key="R5").status, NodeTask.Status.DONE)

    def test_done_rerun_rejects_empty_units_without_state_transition(self):
        run = self._done_r5()
        response = self._start(run, {"units": []})
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data["reason_code"], "units_empty")
        self.assertEqual(run.nodes.get(node_key="R5").status, NodeTask.Status.DONE)

    def test_units_body_does_not_unlock_done_state_for_other_nodes(self):
        run = self._canvas_run(descriptions={1: "首镜。"},
                               node_status={"R4": NodeTask.Status.DONE})
        response = self.client.post("/api/runs/%d/remake/nodes/R4/start" % run.id,
                                    {"units": ["G1"]}, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data["reason_code"], "node_not_ready")
        self.assertEqual(run.nodes.get(node_key="R4").status, NodeTask.Status.DONE)
