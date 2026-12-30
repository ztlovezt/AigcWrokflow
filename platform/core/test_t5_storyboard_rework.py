"""T5（2026-11-29）· 复刻链的三个后端能力：分镜 / 单单元触发生成 / 退回重编。

覆盖清单（Lead 指定）：

1. **分镜端点**（`POST /api/runs/{id}/remake/canvas/storyboard`）
   - 正常保存、返回**全量**字典、unit 不在 plan → 400 `unit_not_in_plan`、
     超长 → 400 `storyboard_too_long`、空串 → 清除；
2. **画布回显**（`GET /api/runs/{id}/remake/canvas`）
   - 每个 workflow 项都带 `storyboard` 字段；没有分镜时是 `""`；
3. **单单元触发**（`POST /api/runs/{id}/remake/nodes/R5/start` + `{"units": ["G1"]}`）
   - 只入队这些单元；**`Run.params` 不被写入 units**；
   - 不带 units → 行为与从前一致（走 `params.sample_units` 过滤）；
4. **分镜注入**（`_body_R5` 构造 API 时）
   - 有分镜的单元，提交给 ComfyUI 的 api 里 prompt 含该描述；没有的不含；
   - 断言落在「提交前构造的 api dict」上（mock 拦 `comfyui_runner.run_unit`，不出片）；
   - **不得**改磁盘上的 workflow / 登记的 Artifact；R4 的
     `prompt_workflow_match` 契约校验仍然 PASS；
5. **退回重编**（`POST /api/runs/{id}/remake/nodes/R5/rework`）
   - R4/R5 从 DONE → PENDING；R5 的 progress 被清空；R6–R8 被重置；
   - **已产出的 Artifact 与 Decision 未被删**；R5 处于 AWAIT_HUMAN 时也能走通。

纪律：测试不真出片（不占 GPU）、不调付费 API、不改磁盘上的既有产物。
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from core import pipeline_definition, remake_views
from core.models import (Artifact, Decision, ExecutionAttempt, NodeTask, Outbox,
                          Run)

PIPELINE_KEY = "remake.h3.local_to_api.v1"

#: 方案里的三个单元（版式同质、帧区间合法——冻结闸门要的那些标记这里用不上，
#: 但保留形状，免得测试与真实方案长得不一样）。
UNITS = [
    {"id": "G1", "frames": 124, "actual_duration_s": 5.167, "layout": "single"},
    {"id": "G2", "frames": 158, "actual_duration_s": 6.583, "layout": "single"},
    {"id": "G3", "frames": 141, "actual_duration_s": 5.875, "layout": "single"},
]

#: `convert_graph_to_api` 只查服务端 `/object_info` 的规格；
#: 这里给出最小规格集（**不连真实 ComfyUI**，测试要能离线跑）。
OBJECT_INFO = {
    "MiniMaxH3ReferenceToVideo": {
        "input": {
            "required": {
                "clip": ["CLIP", {}],
                "prompt": ["STRING", {"multiline": True}],
                "width": ["INT", {"default": 864, "min": 32, "max": 16384, "step": 32}],
                "height": ["INT", {"default": 480, "min": 32, "max": 16384, "step": 32}],
                "length": ["INT", {"default": 124, "min": 5, "max": 3600, "step": 17}],
                "ref_image_size": ["COMBO", {"default": "match",
                                             "options": ["match", "max"]}],
            },
            "optional": {
                "vae": ["VAE", {}],
                "audio_vae": ["AUDIO", {}],
                "ref_images": ["COMFY_AUTOGROW_V3", {"prefix": "ref_image_",
                                                     "min": 0, "max": 9}],
            },
        },
        "output_node": False,
    },
    "UNETLoader": {"input": {"required": {"unet_name": [["m.safetensors"]],
                                           "weight_dtype": [["default", "fp8"], {}]}}},
}

BASE_PROMPT = "BASE PROMPT for unit"


def _workflow(prompt: str = BASE_PROMPT) -> dict:
    """最小工作流：一个 Ref2VA 节点（提示词在 widgets_values[0]）。"""
    return {
        "last_node_id": 152, "last_link_id": 3,
        "nodes": [
            {"id": 146, "type": "UNETLoader", "inputs": [],
             "widgets_values": ["m.safetensors", "default"]},
            {"id": 152, "type": "MiniMaxH3ReferenceToVideo",
             "inputs": [{"name": "clip", "type": "CLIP", "link": 1},
                        {"name": "prompt", "type": "STRING", "link": None,
                         "widget": {"name": "prompt"}},
                        {"name": "width", "type": "INT", "link": None,
                         "widget": {"name": "width"}},
                        {"name": "height", "type": "INT", "link": None,
                         "widget": {"name": "height"}},
                        {"name": "length", "type": "INT", "link": None,
                         "widget": {"name": "length"}},
                        {"name": "ref_image_size", "type": "COMBO", "link": None,
                         "widget": {"name": "ref_image_size"}}],
             "widgets_values": [prompt, 864, 480, 124, "match"]},
        ],
        "links": [[1, 146, 0, 152, 0, "CLIP"]],
    }


class T5Base(TestCase):
    """公共脚手架：临时工作区 + 一个已冻结方案的 R 链 Run。"""

    def setUp(self):
        self.client = APIClient()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # 管线定义按 WORKSPACE_ROOT 找 → 从真实工作区复制进临时根
        real_pipelines = Path(settings.WORKSPACE_ROOT) / "config" / "pipelines"
        if real_pipelines.is_dir():
            shutil.copytree(real_pipelines, self.root / "config" / "pipelines")
        self.override = override_settings(WORKSPACE_ROOT=str(self.root))
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tmp.cleanup)
        (self.root / "video.mp4").write_bytes(b"fake-mp4")

    # ---------------------------------------------------------------- 造 Run
    def _make_run(self, *, params=None, units=None, frozen=True,
                  node_status=None, with_plan=True, with_workflows=True):
        defn = pipeline_definition.load(PIPELINE_KEY)
        base_params = {"source_path": "video.mp4", "material_class": "own"}
        base_params.update(params or {})
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING,
                                 params=base_params, pipeline_key=PIPELINE_KEY,
                                 pipeline_version=int(defn.get("version") or 1),
                                 definition_snapshot=defn)
        for n in defn.get("nodes") or []:
            NodeTask.objects.create(run=run, node_key=n["key"],
                                    adapter=n.get("adapter") or "",
                                    attended=bool(n.get("gates")),
                                    status=NodeTask.Status.PENDING)
        for key, status in (node_status or {}).items():
            node = run.nodes.get(node_key=key)
            node.status = status
            node.save(update_fields=["status", "updated_at"])
        if with_plan:
            self._add_plan(run, units if units is not None else UNITS, frozen=frozen)
        if with_workflows:
            self._add_workflow_artifacts(run, [u["id"] for u in (units or UNITS)])
        return run

    def _add_plan(self, run, units, *, frozen=True):
        plan = {"schema": "video/execution-plan/1",
                "pipeline": PIPELINE_KEY, "revision": 1,
                "plan_sha256": "c" * 64,
                "units": units,
                "reference_bindings": [],
                "unresolved": []}
        return Artifact.objects.create(
            run=run, node_task=run.nodes.get(node_key="R4"), type="plan",
            path="out/runs/run-%d/execution_plan.json" % run.id,
            checksum=plan["plan_sha256"],
            status=Artifact.Status.OK if frozen else Artifact.Status.DRAFT,
            meta={"plan": plan, "state": "frozen" if frozen else "draft"})

    def _add_workflow_artifacts(self, run, unit_ids):
        for uid in unit_ids:
            Artifact.objects.create(
                run=run, node_task=run.nodes.get(node_key="R4"), type="workflow",
                path="out/runs/run-%d/workflows/%s.json" % (run.id, uid.lower()),
                checksum="w" * 64,
                meta={"unit": uid, "frames": 124, "layout": "single"})

    def _workflow_path(self, run, unit_id) -> Path:
        d = self.root / "out" / "runs" / ("run-%d" % run.id) / "workflows"
        d.mkdir(parents=True, exist_ok=True)
        return d / ("%s.json" % unit_id.lower())

    def _write_workflow(self, run, unit_id, wf=None) -> Path:
        p = self._workflow_path(run, unit_id)
        p.write_text(json.dumps(wf or _workflow(), ensure_ascii=False), encoding="utf-8")
        return p

    def _set_storyboard(self, run, board: dict):
        params = dict(run.params or {})
        params["storyboard"] = dict(board)
        run.params = params
        run.save(update_fields=["params", "updated_at"])

    def _services_ok(self):
        """服务探针打桩（R5 需要 comfyui；测试不该依赖本机 ComfyUI 在跑）。"""
        return patch("core.remake_views._check_services",
                     return_value={"ok": True, "blocked_by": []})

    # ---------------------------------------------------------------- 跑一次 R5
    def _r5_attempt(self, run, unit_id="G1", attempt_no=1):
        node = run.nodes.get(node_key="R5")
        return ExecutionAttempt.objects.create(
            run=run, node_key="R5", node=node, plan_hash="c" * 64,
            attempt_no=attempt_no, state=ExecutionAttempt.State.RUNNING,
            job_key="1|c%s|%d" % ("c" * 63, attempt_no))

    def _run_r5(self, run, unit_id="G1"):
        """跑一次 R5 节点体（run_unit 打桩 → 抓 api，**不出片**）。"""
        self._write_workflow(run, unit_id)
        attempt = self._r5_attempt(run, unit_id)
        ctx = remake_views._ctx_for(attempt)
        captured = {}

        def _fake_run_unit(*, attempt, unit, api, run_dir, heartbeat=True,
                           on_progress=None, **kw):
            captured["api"] = json.loads(json.dumps(api))
            captured["unit"] = dict(unit)
            if on_progress:
                on_progress("submitted", {"prompt_id": "p-1", "request_key": "rk-1",
                                          "queue": {}})
            # 桩：不出片。返回失败 → 节点体抛 NodeBlocked（流程已走到提交前）
            return {"ok": False, "stage": "submit", "error": "stub",
                    "detail": "测试桩：不真出片"}

        with patch("core.comfyui_runner.object_info",
                   side_effect=lambda srv=None, cls=None: {cls: OBJECT_INFO[cls]}), \
                patch("core.comfyui_runner.run_unit", side_effect=_fake_run_unit):
            with self.assertRaises(remake_views.NodeBlocked) as ctxm:
                remake_views._body_R5(ctx)
        self.assertEqual(ctxm.exception.code, "sample_failed")
        return captured, attempt


# ================================================================== ① 分镜端点
class StoryboardEndpointTest(T5Base):
    """`POST /api/runs/{id}/remake/canvas/storyboard`。"""

    def test_save_returns_full_map(self):
        run = self._make_run()
        r1 = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                               {"unit": "G1", "text": "第一镜：少年推开古堡木门"},
                               format="json")
        self.assertEqual(r1.status_code, 200, r1.data)
        self.assertTrue(r1.data["ok"])
        self.assertEqual(r1.data["unit"], "G1")
        self.assertEqual(r1.data["storyboard"], {"G1": "第一镜：少年推开古堡木门"})
        # 再存一条 → 返回的是**全量**字典
        r2 = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                               {"unit": "G2", "text": "第二镜：女法师回头"}, format="json")
        self.assertEqual(r2.status_code, 200, r2.data)
        self.assertEqual(r2.data["storyboard"],
                         {"G1": "第一镜：少年推开古堡木门", "G2": "第二镜：女法师回头"})
        self.assertEqual(r2.data["count"], 2)

    def test_text_is_stored_verbatim(self):
        """平台**不美化、不推断**：写进去什么，库里就是什么。"""
        run = self._make_run()
        raw = "  少年握杖走过石廊（保留原样）  "
        r = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                             {"unit": "G1", "text": raw}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        run.refresh_from_db()
        self.assertEqual((run.params or {})["storyboard"]["G1"], raw)

    def test_unit_not_in_plan_returns_400(self):
        run = self._make_run()
        r = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                             {"unit": "G99", "text": "不存在的单元"}, format="json")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(r.data["reason_code"], "unit_not_in_plan")

    def test_too_long_returns_400(self):
        run = self._make_run()
        long_text = "长" * (remake_views.STORYBOARD_MAX_LEN + 1)
        r = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                             {"unit": "G1", "text": long_text}, format="json")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(r.data["reason_code"], "storyboard_too_long")
        run.refresh_from_db()
        self.assertNotIn("storyboard", (run.params or {}))

    def test_empty_string_clears(self):
        run = self._make_run()
        self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                         {"unit": "G1", "text": "先写一条"}, format="json")
        r = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                             {"unit": "G1", "text": ""}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["storyboard"], {})
        self.assertTrue(r.data["cleared"])
        run.refresh_from_db()
        self.assertEqual((run.params or {})["storyboard"], {})

    def test_missing_unit_or_text_returns_400(self):
        run = self._make_run()
        r = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                             {"text": "没有单元"}, format="json")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(r.data["reason_code"], "unit_required")
        r2 = self.client.post("/api/runs/%d/remake/canvas/storyboard" % run.id,
                              {"unit": "G1"}, format="json")
        self.assertEqual(r2.status_code, 400, r2.data)
        self.assertEqual(r2.data["reason_code"], "storyboard_text_required")

    def test_get_returns_board(self):
        run = self._make_run()
        self._set_storyboard(run, {"G1": "读回"})
        r = self.client.get("/api/runs/%d/remake/canvas/storyboard" % run.id)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["storyboard"], {"G1": "读回"})


# ================================================================== ② 画布回显
class CanvasEchoTest(T5Base):
    """`GET /api/runs/{id}/remake/canvas` 每项带 `storyboard`。"""

    def test_canvas_items_carry_storyboard(self):
        run = self._make_run()
        self._set_storyboard(run, {"G1": "第一镜：少年推门"})
        r = self.client.get("/api/runs/%d/remake/canvas" % run.id)
        self.assertEqual(r.status_code, 200, r.data)
        items = {i["unit"]: i for i in r.data["workflows"]}
        self.assertEqual(items["G1"]["storyboard"], "第一镜：少年推门")
        # 没填分镜的单元 → 空串（不是 null、不是缺字段）
        self.assertEqual(items["G2"]["storyboard"], "")
        self.assertEqual(r.data["storyboard"], {"G1": "第一镜：少年推门"})

    def test_canvas_storyboard_empty_when_none(self):
        run = self._make_run()
        r = self.client.get("/api/runs/%d/remake/canvas" % run.id)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(all(i["storyboard"] == "" for i in r.data["workflows"]))
        self.assertEqual(r.data["storyboard"], {})


# ================================================================== ③ 单单元触发
class R5SingleUnitStartTest(T5Base):
    """R5 start 的可选 `units`（单单元触发）。"""

    def _ready_run(self, **kw):
        """R5 可启动的 Run：R4 DONE（前置）+ 方案已冻结。"""
        kw.setdefault("node_status", {"R4": NodeTask.Status.DONE})
        return self._make_run(**kw)

    def test_units_queues_only_those_units(self):
        run = self._ready_run()
        with self._services_ok():
            r = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                 {"units": ["G1"]}, format="json")
        self.assertEqual(r.status_code, 202, r.data)
        self.assertTrue(r.data["queued"])
        self.assertEqual([j["unit"] for j in r.data["jobs"]], ["G1"])
        self.assertEqual(r.data["units"], ["G1"])
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 1)

    def test_units_does_not_pollute_run_params(self):
        """一次性调用**不得**把 units 写进 Run.params（Run 级状态不能被单点污染）。"""
        run = self._ready_run(params={"sample_units": ["G7"]})
        with self._services_ok():
            r = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                 {"units": ["G1"]}, format="json")
        self.assertEqual(r.status_code, 202, r.data)
        run.refresh_from_db()
        params = run.params or {}
        self.assertNotIn("units", params)
        self.assertEqual(params.get("sample_units"), ["G7"])   # 原值不动
        self.assertNotIn("storyboard", params)

    def test_without_units_uses_sample_units_filter(self):
        run = self._ready_run(params={"sample_units": ["G2"]})
        with self._services_ok():
            r = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                 {}, format="json")
        self.assertEqual(r.status_code, 202, r.data)
        self.assertEqual([j["unit"] for j in r.data["jobs"]], ["G2"])

    def test_without_units_and_without_filter_queues_all(self):
        run = self._ready_run()
        with self._services_ok():
            r = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                 {}, format="json")
        self.assertEqual(r.status_code, 202, r.data)
        self.assertEqual([j["unit"] for j in r.data["jobs"]], ["G1", "G2", "G3"])

    def test_unknown_unit_returns_400(self):
        run = self._ready_run()
        with self._services_ok():
            r = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                 {"units": ["G99"]}, format="json")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(r.data["reason_code"], "unit_not_in_plan")
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 0)

    def test_two_units_get_distinct_jobs(self):
        """单单元连点两个不同单元 → 两个**不同**的作业（不能互相顶掉）。"""
        run = self._ready_run()
        with self._services_ok():
            a = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                  {"units": ["G1"]}, format="json")
            b = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                  {"units": ["G2"]}, format="json")
        self.assertEqual(a.status_code, 202, a.data)
        self.assertEqual(b.status_code, 202, b.data)
        self.assertNotEqual(a.data["job_key"], b.data["job_key"])
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 2)

    def test_repeat_same_unit_is_idempotent(self):
        """同一单元重复点「生成视频」→ 不新增重复作业（幂等）。"""
        run = self._ready_run()
        with self._services_ok():
            a = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                  {"units": ["G1"]}, format="json")
            b = self.client.post("/api/runs/%d/remake/nodes/R5/start" % run.id,
                                  {"units": ["G1"]}, format="json")
        self.assertEqual(a.data["job_key"], b.data["job_key"])
        self.assertEqual(Outbox.objects.filter(run=run, node_key="R5").count(), 1)


# ================================================================== ④ 分镜注入
class StoryboardInjectionTest(T5Base):
    """分镜在**出片时**追加到提示词末尾（只改内存里的 api）。"""

    def test_injection_appends_storyboard_to_prompt(self):
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        self._set_storyboard(run, {"G1": "少年握杖推开古堡木门"})
        captured, attempt = self._run_r5(run, "G1")
        prompt = captured["api"]["152"]["inputs"]["prompt"]
        self.assertIn("少年握杖推开古堡木门", prompt)
        # 追加在**末尾**，原提示词一字不改
        self.assertTrue(prompt.startswith(BASE_PROMPT))
        self.assertEqual(prompt,
                         BASE_PROMPT + "\n\nShot brief (creator intent): "
                                       "少年握杖推开古堡木门")

    def test_no_storyboard_means_no_injection(self):
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        captured, attempt = self._run_r5(run, "G1")
        prompt = captured["api"]["152"]["inputs"]["prompt"]
        self.assertEqual(prompt, BASE_PROMPT)
        self.assertNotIn("creator intent", prompt)

    def test_injection_does_not_touch_disk_or_artifact(self):
        """只改内存：磁盘上的 workflow 与登记的 Artifact 一律不动。"""
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        self._set_storyboard(run, {"G1": "分镜描述"})
        wf_path = self._write_workflow(run, "G1")
        before_bytes = wf_path.read_bytes()
        art = Artifact.objects.filter(run=run, type="workflow",
                                      meta__unit="G1").first()
        before_meta = json.dumps(art.meta, sort_keys=True, ensure_ascii=False)
        before_sha = art.checksum

        self._run_r5(run, "G1")

        self.assertEqual(wf_path.read_bytes(), before_bytes)
        art.refresh_from_db()
        self.assertEqual(art.checksum, before_sha)
        self.assertEqual(json.dumps(art.meta, sort_keys=True, ensure_ascii=False),
                         before_meta)

    def test_heal_records_injection(self):
        """注入事实记进 Attempt.heal（可复算：带了什么、注没注入）。"""
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        self._set_storyboard(run, {"G1": "分镜描述"})
        _captured, attempt = self._run_r5(run, "G1")
        attempt.refresh_from_db()
        heal = attempt.heal or {}
        self.assertTrue(heal.get("prompt_injected"))
        self.assertEqual(heal.get("storyboard"), "分镜描述")
        self.assertEqual(heal.get("unit"), "G1")

    def test_heal_has_no_storyboard_keys_when_not_filled(self):
        """没填分镜的单元：heal 与从前逐字一致（不注入、无新增键）。"""
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        _captured, attempt = self._run_r5(run, "G1")
        attempt.refresh_from_db()
        heal = attempt.heal or {}
        self.assertNotIn("prompt_injected", heal)
        self.assertNotIn("storyboard", heal)


# ================================================================== ⑤ 契约校验不受影响
class PromptWorkflowMatchTest(T5Base):
    """分镜注入**不影响** R4 的 `prompt_workflow_match` 契约校验。"""

    def test_prompt_workflow_match_still_passes(self):
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        self._set_storyboard(run, {"G1": "分镜描述"})
        wf_path = self._write_workflow(run, "G1")
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        # R4 登记的提示词 = 工作流内嵌的那份（契约校验的比对对象）
        registered_prompt = remake_views._prompt_of_workflow(wf)
        checks = remake_views._verify_workflows(
            [{"id": "G1"}], {"G1": wf}, {"G1": registered_prompt}, {}, {})
        by_name = {c["check"]: c for c in checks}
        self.assertEqual(by_name["prompt_workflow_match:G1"]["result"], "PASS")

        # 注入跑一轮之后，磁盘上的那份**没变** → 契约校验仍然 PASS
        self._run_r5(run, "G1")
        wf2 = json.loads(wf_path.read_text(encoding="utf-8"))
        self.assertEqual(remake_views._prompt_of_workflow(wf2), registered_prompt)
        checks2 = remake_views._verify_workflows(
            [{"id": "G1"}], {"G1": wf2}, {"G1": registered_prompt}, {}, {})
        by_name2 = {c["check"]: c for c in checks2}
        self.assertEqual(by_name2["prompt_workflow_match:G1"]["result"], "PASS")

    def test_storyboard_is_not_baked_into_the_workflow(self):
        """分镜**不进**工作流文件（它是运行时意图，不是产物）。"""
        run = self._make_run(node_status={"R4": NodeTask.Status.DONE})
        self._set_storyboard(run, {"G1": "分镜描述"})
        wf_path = self._write_workflow(run, "G1")
        self._run_r5(run, "G1")
        raw = wf_path.read_text(encoding="utf-8")
        self.assertNotIn("分镜描述", raw)
        self.assertNotIn("creator intent", raw)


# ================================================================== ⑥ 退回重编
class ReworkTest(T5Base):
    """`POST /api/runs/{id}/remake/nodes/R5/rework`（R5 → R4）。"""

    def _sample_artifact(self, run, unit="G1"):
        p = self.root / "out" / "runs" / ("run-%d" % run.id) / "samples"
        p.mkdir(parents=True, exist_ok=True)
        video = p / ("remake_%s_00001_.mp4" % unit.lower())
        video.write_bytes(b"fake-mp4-bytes" * 10)
        return Artifact.objects.create(
            run=run, node_task=run.nodes.get(node_key="R5"), type="sample_video",
            path=str(video.relative_to(self.root)).replace("\\", "/"),
            checksum="s" * 64, meta={"unit": unit, "prompt_id": "p-1"})

    def test_rework_resets_nodes_and_clears_r5_progress(self):
        run = self._make_run(node_status={
            "R4": NodeTask.Status.DONE, "R5": NodeTask.Status.DONE,
            "R6": NodeTask.Status.DONE, "R7": NodeTask.Status.DONE,
            "R8": NodeTask.Status.DONE})
        r5 = run.nodes.get(node_key="R5")
        r5.progress = {"sample_units": [{"unit": "G1"}], "queue": {"units": ["G1"]},
                       "hint": "样片已出"}
        r5.save(update_fields=["progress", "updated_at"])

        r = self.client.post("/api/runs/%d/remake/nodes/R5/rework" % run.id, {},
                             format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["ok"])
        self.assertEqual(r.data["rework_to"], "R4")
        self.assertEqual(r.data["nodes"], {"R4": "PENDING", "R5": "PENDING",
                                            "R6": "PENDING", "R7": "PENDING",
                                            "R8": "PENDING"})
        for key in ("R4", "R5", "R6", "R7", "R8"):
            node = run.nodes.get(node_key=key)
            node.refresh_from_db()
            self.assertEqual(node.status, NodeTask.Status.PENDING, key)
        # R5 的 progress 被清空（界面不再显示旧样片）
        r5.refresh_from_db()
        self.assertEqual(r5.progress, {})
        run.refresh_from_db()
        self.assertEqual(run.current_node, "R4")

    def test_rework_keeps_artifacts_and_decisions(self):
        """只回退状态，**不删事实**：样片产物与人工批准记录都保留。"""
        run = self._make_run(node_status={
            "R4": NodeTask.Status.DONE, "R5": NodeTask.Status.DONE})
        art = self._sample_artifact(run)
        dec = Decision.objects.create(
            gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
            target_hash="c" * 64, verdict=Decision.Verdict.APPROVE, operator="me",
            review_evidence={"reviewed_objects": [{"kind": "plan", "id": "c" * 8}]})
        before_arts = Artifact.objects.filter(run=run).count()
        before_decs = Decision.objects.count()

        r = self.client.post("/api/runs/%d/remake/nodes/R5/rework" % run.id, {},
                             format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Artifact.objects.filter(run=run).count(), before_arts)
        self.assertTrue(Artifact.objects.filter(pk=art.pk).exists())
        self.assertEqual(Decision.objects.count(), before_decs)
        self.assertTrue(Decision.objects.filter(pk=dec.pk).exists())
        # 样片文件本身也在
        self.assertTrue((self.root / art.path).is_file())

    def test_rework_works_when_r5_is_await_human(self):
        run = self._make_run(node_status={
            "R4": NodeTask.Status.AWAIT_HUMAN, "R5": NodeTask.Status.AWAIT_HUMAN})
        r = self.client.post("/api/runs/%d/remake/nodes/R5/rework" % run.id, {},
                             format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["nodes"]["R4"], "PENDING")
        self.assertEqual(r.data["nodes"]["R5"], "PENDING")

    def test_rework_handles_blocked_r4(self):
        """BLOCKED 没有 `rerun` 事件 → 走 `resolved`（终点同样是 PENDING）。"""
        run = self._make_run(node_status={
            "R4": NodeTask.Status.BLOCKED, "R5": NodeTask.Status.FAILED})
        r = self.client.post("/api/runs/%d/remake/nodes/R5/rework" % run.id, {},
                             format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["nodes"]["R4"], "PENDING")
        self.assertEqual(r.data["nodes"]["R5"], "PENDING")

    def test_rework_leaves_running_node_untouched(self):
        """RUNNING（有在途作业）不动它——强行重置等于伪造事实。"""
        run = self._make_run(node_status={
            "R4": NodeTask.Status.DONE, "R5": NodeTask.Status.RUNNING})
        r = self.client.post("/api/runs/%d/remake/nodes/R5/rework" % run.id, {},
                             format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["nodes"]["R5"], "RUNNING")
        node = run.nodes.get(node_key="R5")
        node.refresh_from_db()
        self.assertEqual(node.status, NodeTask.Status.RUNNING)

    def test_rework_requires_remake_run(self):
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={})
        r = self.client.post("/api/runs/%d/remake/nodes/R5/rework" % run.id, {},
                             format="json")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(r.data["reason_code"], "not_a_remake_run")
