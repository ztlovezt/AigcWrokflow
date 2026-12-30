"""P2 · 样片执行面与六类验证。

覆盖 Lead 指定的验收点：
1. Graph→API **按 `inputs[].widget.name` 精确对应**（不按位置猜）；
2. `ref_image_size` 必须是 `/object_info` 里的合法值；
3. 节点 id 必须唯一；
4. **连线优先于 widget 字面值**（长度/分辨率不被陈旧快照改写）；
5. 提交前落 `request_key` + `payload_hash`；拿不到 prompt_id → RECONCILE_REQUIRED，**绝不自动重发**；
6. **单元串行**（单 GPU 不并发）；排队事实可见；
7. 产物回收进 **Run 级受管目录**并登记全文件哈希；
8. 六类质检各自出结论，**规格比对以 ExecutionPlan 为准**（不写死 G1 数值）。

ComfyUI 侧用**本地桩服务**（真 HTTP、真 JSON），不依赖真实 ComfyUI。
"""
from __future__ import annotations

import json
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from django.test import TransactionTestCase, override_settings
from django.conf import settings

from core import comfyui_runner, sample_qa
from core.models import Artifact, ExecutionAttempt, NodeTask, Outbox, Run

PLAN_HASH = "b" * 64

# ------------------------------------------------------------------ 桩服务

OBJECT_INFO = {
    "MiniMaxH3ReferenceToVideo": {
        "input": {
            "required": {
                "clip": ["CLIP", {}],
                "prompt": ["STRING", {"multiline": True}],
                "width": ["INT", {"default": 1344, "min": 32, "max": 16384, "step": 32}],
                "height": ["INT", {"default": 768, "min": 32, "max": 16384, "step": 32}],
                "length": ["INT", {"default": 124, "min": 5, "max": 3600, "step": 17}],
                "ref_image_size": ["COMBO", {"default": "match",
                                             "options": ["match", "max"]}],
            },
            "optional": {
                "vae": ["VAE", {}],
                "audio_vae": ["VAE", {}],
                "ref_images": ["COMFY_AUTOGROW_V3", {"prefix": "ref_image_", "min": 0, "max": 9}],
            },
        },
        "output_node": False,
    },
    "UNETLoader": {"input": {"required": {"unet_name": [["m.safetensors"]],
                                         "weight_dtype": [["default", "fp8"], {}]}}},
    "LoraLoaderModelOnly": {"input": {"required": {"model": ["MODEL"],
                                                   "lora_name": [["lora.safetensors"]],
                                                   "strength_model": ["FLOAT", {"default": 1.0}]}}},
    "BasicScheduler": {"input": {"required": {"model": ["MODEL"],
                                               "scheduler": ["COMBO", {"options": ["simple"]}],
                                               "steps": ["INT", {"default": 20}],
                                               "denoise": ["FLOAT", {"default": 1.0}]}}},
    "LoadImage": {"input": {"required": {"image": [["a.png"], {"image_upload": True}]}}},
    "PrimitiveFloat": {"input": {"required": {"value": ["FLOAT", {}]}}},
    "ComfyMathExpression": {"input": {"required": {"expression": ["STRING", {}],
                                                   "values": ["COMFY_AUTOGROW_V3", {}]}}},
    "ResolutionSelector": {"input": {"required": {"aspect_ratio": ["COMBO", {"options": ["16:9 (Widescreen)"]}],
                                                  "megapixels": ["FLOAT", {}],
                                                  "multiple": ["INT", {}]}}},
    "CreateVideo": {"input": {"required": {"images": ["IMAGE", {}], "fps": ["FLOAT", {}]},
                               "optional": {"audio": ["AUDIO", {}],
                                            "bit_depth": ["COMBO", {"options": ["auto", 8, 10]}],
                                            "color_space": ["COMBO", {"options": ["sRGB"]}],
                                            "chroma_subsampling": ["COMBO", {"options": ["auto"]}]}}},
    "SaveVideo": {"input": {"required": {"video": ["VIDEO", {}],
                                         "filename_prefix": ["STRING", {}],
                                         "format": ["COMFY_DYNAMICCOMBO_V3",
                                                    {"options": [{"key": "auto"}]}]}}},
}


class _Handler(BaseHTTPRequestHandler):
    state = {"submitted": [], "history": {}}

    def log_message(self, *a):  # 静音
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/object_info":
            return self._send(OBJECT_INFO)
        if p.startswith("/object_info/"):
            cls = p.rsplit("/", 1)[-1]
            return self._send({cls: OBJECT_INFO[cls]})
        if p == "/history":
            return self._send(self.state["history"])
        if p.startswith("/history/"):
            pid = p.rsplit("/", 1)[-1]
            return self._send({pid: self.state["history"][pid]}
                              if pid in self.state["history"] else {})
        if p == "/queue":
            return self._send({"queue_running": [], "queue_pending": []})
        if p == "/internal/logs":
            return self._send(self.state.get("log", ""))
        if p == "/system_stats":
            return self._send({"system": {"comfyui_version": "0.45.0"},
                               "devices": [{"name": "cuda:0", "vram_total": 1}]})
        return self._send({}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        body = json.loads(raw.decode("utf-8") or "{}")
        if self.path == "/prompt":
            self.state["submitted"].append(body)
            pid = body.get("prompt_id") or "stub-pid"
            return self._send({"prompt_id": pid, "number": 1, "node_errors": {}})
        return self._send({})


class _Stub:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def _wf(length_snapshot=124, width_snapshot=864, height_snapshot=480):
    """最小工作流：Ref2VA + 分辨率选择器 + 帧数换算 + 保存。"""
    return {
        "last_node_id": 152, "last_link_id": 25,
        "nodes": [
            {"id": 146, "type": "UNETLoader", "inputs": [],
             "widgets_values": ["m.safetensors", "default"]},
            {"id": 189, "type": "LoraLoaderModelOnly",
             "inputs": [{"name": "model", "type": "MODEL", "link": 1}],
             "widgets_values": ["lora.safetensors", 1.0]},
            {"id": 143, "type": "BasicScheduler",
             "inputs": [{"name": "model", "type": "MODEL", "link": 2},
                        {"name": "steps", "type": "INT", "link": None},
                        {"name": "denoise", "type": "FLOAT", "link": None}],
             "widgets_values": ["simple", 4, 1.0]},
            {"id": 135, "type": "ResolutionSelector", "inputs": [],
             "widgets_values": ["16:9 (Widescreen)", 0.4, "32"]},
            {"id": 151, "type": "PrimitiveFloat", "inputs": [],
             "widgets_values": [5.067]},
            {"id": 150, "type": "ComfyMathExpression",
             "inputs": [{"name": "values.a", "type": "FLOAT", "link": 3}],
             "widgets_values": ["max(5, round(a * 24)) + 5"]},
            {"id": 200, "type": "LoadImage", "inputs": [],
             "widgets_values": ["a.png", "image"]},
            {"id": 152, "type": "MiniMaxH3ReferenceToVideo",
             "inputs": [{"name": "clip", "type": "CLIP", "link": 7},
                        {"name": "prompt", "type": "STRING", "link": None,
                         "widget": {"name": "prompt"}},
                        {"name": "width", "type": "INT", "link": 4,
                         "widget": {"name": "width"}},
                        {"name": "height", "type": "INT", "link": 5,
                         "widget": {"name": "height"}},
                        {"name": "length", "type": "INT", "link": 6,
                         "widget": {"name": "length"}},
                        {"name": "ref_image_size", "type": "COMBO", "link": None,
                         "widget": {"name": "ref_image_size"}},
                        {"name": "vae", "type": "VAE", "link": 8},
                        {"name": "ref_images.ref_image_0", "type": "IMAGE", "link": 10}],
             "widgets_values": ["PROMPT TEXT", width_snapshot, height_snapshot,
                                length_snapshot, "match"]},
            {"id": 134, "type": "SaveVideo",
             "inputs": [{"name": "video", "type": "VIDEO", "link": 22}],
             "widgets_values": ["video/x", "auto", "auto"]},
        ],
        "links": [[1, 146, 0, 189, 0, "MODEL"], [2, 189, 0, 143, 0, "MODEL"],
                  [3, 151, 0, 150, 0, "FLOAT"], [4, 135, 0, 152, 0, "FLOAT"],
                  [5, 135, 1, 152, 1, "FLOAT"], [6, 150, 1, 152, 2, "INT"],
                  [7, 146, 0, 152, 3, "CLIP"], [8, 146, 0, 152, 4, "VAE"],
                  [10, 200, 0, 152, 5, "IMAGE"], [22, 152, 0, 134, 0, "VIDEO"]],
    }


class P2GraphToApiTest(TransactionTestCase):
    """Graph→API 的三条硬纪律。"""

    def setUp(self):
        self.stub = _Stub()
        self.addCleanup(self.stub.stop)
        _Handler.state["history"] = {}
        _Handler.state["submitted"] = []
        _Handler.state["log"] = ""

    def test_widget_name_mapping_and_link_priority(self):
        api = comfyui_runner.convert_graph_to_api(_wf(), server=self.stub.url)
        ref = api["152"]["inputs"]
        # ① widget.name 精确对应：prompt / ref_image_size 落在正确的输入名上
        self.assertEqual(ref["prompt"], "PROMPT TEXT")
        self.assertEqual(ref["ref_image_size"], "match")
        # ② 连线优先：width/height/length 走连线，**不是** widget 里的陈旧快照
        self.assertEqual(ref["width"], ["135", 0])
        self.assertEqual(ref["height"], ["135", 1])
        self.assertEqual(ref["length"], ["150", 1])
        # ③ LoRA / 步数按服务端规格落位（不是按位置猜）
        self.assertEqual(api["189"]["inputs"]["lora_name"], "lora.safetensors")
        self.assertEqual(api["189"]["inputs"]["strength_model"], 1.0)
        self.assertEqual(api["143"]["inputs"]["steps"], 4)

    def test_ref_image_size_must_be_legal_combo(self):
        wf = _wf()
        for n in wf["nodes"]:
            if n["id"] == 152:
                n["widgets_values"][4] = "1344"      # 历史踩坑值
        with self.assertRaises(comfyui_runner.ComfyUIError) as ctx:
            comfyui_runner.convert_graph_to_api(wf, server=self.stub.url)
        self.assertEqual(ctx.exception.code, "combo_value_invalid")
        self.assertIn("Value not in list", ctx.exception.detail)

    def test_duplicate_node_id_is_rejected(self):
        wf = _wf()
        wf["nodes"].append(dict(wf["nodes"][0]))     # 复制一个同 id 的节点
        with self.assertRaises(comfyui_runner.ComfyUIError) as ctx:
            comfyui_runner.convert_graph_to_api(wf, server=self.stub.url)
        self.assertEqual(ctx.exception.code, "duplicate_node_id")

    def test_payload_hash_is_key_order_independent(self):
        api = comfyui_runner.convert_graph_to_api(_wf(), server=self.stub.url)
        shuffled = {k: api[k] for k in sorted(api, reverse=True)}
        self.assertEqual(comfyui_runner.payload_hash(api),
                         comfyui_runner.payload_hash(shuffled))


class P2ReconcileTest(TransactionTestCase):
    """prompt_id 对账：反查可行；查不到 → 绝不自动重发。"""

    def setUp(self):
        self.stub = _Stub()
        self.addCleanup(self.stub.stop)
        _Handler.state["history"] = {}
        _Handler.state["submitted"] = []
        _Handler.state["log"] = ""
        self.run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        self.node = NodeTask.objects.create(run=self.run, node_key="R5", adapter="x")

    def _attempt(self):
        enq = __import__("core.remake_runner", fromlist=["x"]).enqueue(
            run=self.run, node_key="R5", plan_hash=PLAN_HASH, attempt_no=1, node=self.node)
        att = __import__("core.remake_runner", fromlist=["x"]).claim_job(enq.job_key, "w1")
        return att

    def test_find_by_client_id(self):
        graph = {"1": {"class_type": "PrimitiveFloat", "inputs": {"value": 1.0}}}
        _Handler.state["history"] = {
            "pid-1": {"prompt": [1, "pid-1", graph,
                                 {"client_id": "rk-abc", "create_time": 1}, []],
                      "outputs": {}, "status": {"status_str": "success", "completed": True}}}
        self.assertEqual(comfyui_runner.find_by_client_id(self.stub.url, "rk-abc"), "pid-1")
        self.assertIsNone(comfyui_runner.find_by_client_id(self.stub.url, "rk-nope"))

    def test_find_by_payload_hash(self):
        graph = {"1": {"class_type": "PrimitiveFloat", "inputs": {"value": 1.0}}}
        want = comfyui_runner.payload_hash(graph)
        _Handler.state["history"] = {
            "pid-2": {"prompt": [1, "pid-2", graph, {"client_id": "other"}, []],
                      "outputs": {}, "status": {"status_str": "success", "completed": True}}}
        self.assertEqual(comfyui_runner.find_by_payload_hash(self.stub.url, want), "pid-2")

    def test_reconcile_not_found_marks_reconcile_required_and_never_resends(self):
        from core import remake_runner
        att = self._attempt()
        att.request_key = "rk-missing"
        att.payload_hash = "f" * 64
        att.save(update_fields=["request_key", "payload_hash"])
        res = comfyui_runner.reconcile_by_request_key(att, server=self.stub.url)
        self.assertFalse(res["reconciled"])
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.RECONCILE_REQUIRED)
        # 终态：不会再被派发
        self.assertIn(ExecutionAttempt.State.RECONCILE_REQUIRED, remake_runner.TERMINAL_STATES)
        self.assertEqual(_Handler.state["submitted"], [])

    def test_reconcile_found_records_external_id(self):
        graph = {"1": {"class_type": "PrimitiveFloat", "inputs": {"value": 1.0}}}
        _Handler.state["history"] = {
            "pid-1": {"prompt": [1, "pid-1", graph,
                                 {"client_id": "rk-abc", "create_time": 1}, []],
                      "outputs": {}, "status": {"status_str": "success", "completed": True}}}
        att = self._attempt()
        att.request_key = "rk-abc"
        att.payload_hash = ""
        att.save(update_fields=["request_key", "payload_hash"])
        res = comfyui_runner.reconcile_by_request_key(att, server=self.stub.url)
        self.assertTrue(res["reconciled"])
        self.assertEqual(res["prompt_id"], "pid-1")
        att.refresh_from_db()
        self.assertEqual(att.external_id, "pid-1")

    def test_request_key_is_stable_per_attempt(self):
        a = comfyui_runner.make_request_key(run_id=7, unit_id="G1", attempt_no=1,
                                            prompt_id="p-1")
        b = comfyui_runner.make_request_key(run_id=7, unit_id="G1", attempt_no=1,
                                            prompt_id="p-1")
        c = comfyui_runner.make_request_key(run_id=7, unit_id="G1", attempt_no=2,
                                            prompt_id="p-1")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)


class P2SerialQueueTest(TransactionTestCase):
    """单元串行：单 GPU 不允许并发占显存。"""

    def setUp(self):
        self.run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        self.node = NodeTask.objects.create(run=self.run, node_key="R5", adapter="x")

    def test_gpu_holder_reports_running_attempt(self):
        from core import remake_runner
        enq = remake_runner.enqueue(run=self.run, node_key="R5", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        remake_runner.begin_submit(att, "rk", "h" * 64)
        holder = comfyui_runner.gpu_holder()
        self.assertIsNotNone(holder)
        self.assertEqual(holder.pk, att.pk)
        snap = comfyui_runner.queue_snapshot(["G1"])
        self.assertTrue(snap["gpu_busy"])

    def test_queue_snapshot_when_idle(self):
        snap = comfyui_runner.queue_snapshot()
        self.assertFalse(snap["gpu_busy"])


class P2AsyncR5Test(TransactionTestCase):
    """R5 走**常驻 worker**：端点只入队 + 202，绝不同步出片（Lead 口径）。"""

    def setUp(self):
        self.run = Run.objects.create(stage="P2", status=Run.Status.RUNNING,
                                      params={"source_path": "x"},
                                      pipeline_key="remake.h3.local_to_api.v1")
        self.node = NodeTask.objects.create(run=self.run, node_key="R5",
                                            adapter="sample_executor_adapter")
        Artifact.objects.create(
            run=self.run, node_task=self.node, type="plan", path="out/x/plan.json",
            status=Artifact.Status.OK,
            meta={"plan": {"plan_sha256": "d" * 64,
                           "units": [{"id": "G1", "frames": 124,
                                      "actual_duration_s": 5.167, "layout": "single"},
                                     {"id": "G2", "frames": 158,
                                      "actual_duration_s": 6.583, "layout": "single"}]}})
        from django.test import Client
        self.client = Client()

    def _start(self):
        return self.client.post("/api/runs/%d/remake/nodes/R5/start" % self.run.id)

    def test_start_returns_202_and_queues_one_job_per_unit(self):
        r = self._start()
        self.assertEqual(r.status_code, 202)
        d = r.json()
        self.assertTrue(d.get("queued"))
        self.assertFalse(d.get("started"))          # 没同步出片
        self.assertEqual(len(d["jobs"]), 2)          # 一个单元 = 一个 job
        self.assertEqual([j["unit"] for j in d["jobs"]], ["G1", "G2"])
        self.assertNotEqual(d["jobs"][0]["job_key"], d["jobs"][1]["job_key"])
        # 作业进 outbox（PENDING），等 worker 领
        from core.models import Outbox
        keys = {j["job_key"] for j in d["jobs"]}
        rows = Outbox.objects.filter(job_key__in=keys)
        self.assertEqual(rows.count(), 2)
        self.assertTrue(all(x.state == Outbox.State.PENDING for x in rows))
        # 节点**没有**被同步执行（仍是 PENDING，产物 0 个）
        self.assertEqual(self.node.status, NodeTask.Status.PENDING)
        self.assertEqual(Artifact.objects.filter(run=self.run, type="sample_video").count(), 0)

    def test_start_is_idempotent(self):
        a = self._start().json()
        b = self._start().json()
        self.assertEqual([j["job_key"] for j in a["jobs"]],
                         [j["job_key"] for j in b["jobs"]])
        from core.models import Outbox
        self.assertEqual(Outbox.objects.filter(job_key__in=[j["job_key"] for j in a["jobs"]]).count(), 2)

    def test_start_without_worker_reports_worker_required(self):
        import os
        from pathlib import Path
        d = Path(settings.WORKSPACE_ROOT) / "out" / "p2" / "workers"
        saved = None
        if d.is_dir():
            saved = {p: p.read_text(encoding="utf-8") for p in d.glob("*.json")}
            for p in d.glob("*.json"):
                p.unlink()
        try:
            r = self._start()
            self.assertEqual(r.status_code, 202)
            body = r.json()
            self.assertEqual(body["reason_code"], "worker_required")
            self.assertIn("worker", body)
            self.assertFalse(body["worker"]["worker_present"])
            # 作业**仍然入队**（不会丢），只是没人领
            from core.models import Outbox
            self.assertEqual(Outbox.objects.filter(node_key="R5").count(), 2)
        finally:
            for p, txt in (saved or {}).items():
                p.write_text(txt, encoding="utf-8")

    def test_worker_presence_detects_stale_heartbeat(self):
        import time
        from core import comfyui_runner
        p = comfyui_runner.write_worker_heartbeat("t-worker", jobs_done=1)
        try:
            pres = comfyui_runner.worker_presence()
            self.assertIn("t-worker", [w["worker_id"] for w in pres["workers"]])
            import json as _json
            data = _json.loads(p.read_text(encoding="utf-8"))
            data["at"] = time.time() - 9999
            p.write_text(_json.dumps(data), encoding="utf-8")
            pres = comfyui_runner.worker_presence()
            self.assertIn("t-worker", [w["worker_id"] for w in pres["stale_workers"]])
            self.assertNotIn("t-worker", [w["worker_id"] for w in pres["workers"]])
        finally:
            comfyui_runner.clear_worker_heartbeat("t-worker")


class P2PromptIdPersistenceTest(TransactionTestCase):
    """prompt_id 必须**和 request_key 一起**在提交前落库。"""

    def setUp(self):
        self.run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        self.node = NodeTask.objects.create(run=self.run, node_key="R5", adapter="x")

    def test_prompt_id_persisted_before_submit(self):
        from core import remake_runner
        enq = remake_runner.enqueue(run=self.run, node_key="R5", plan_hash=PLAN_HASH,
                                    attempt_no=7, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        pid = comfyui_runner.new_prompt_id()
        self.assertEqual(pid, pid.lower())
        self.assertEqual(len(pid), 36)
        self.assertEqual(pid.count("-"), 4)
        ok = comfyui_runner.begin_submit_with_prompt_id(
            att, request_key="rk-1", payload_hash="e" * 64, prompt_id=pid)
        self.assertTrue(ok)
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.SUBMITTING)
        self.assertEqual(att.request_key, "rk-1")
        self.assertEqual(att.payload_hash, "e" * 64)
        # **提交前** external_id 就已经是 prompt_id → 崩了也能直接查回
        self.assertEqual(att.external_id, pid)

    def test_gpu_holder_ignores_expired_lease(self):
        """旧 attempt 停在 SUBMITTED 且租约过期 → 不得永久占住 GPU。"""
        from core import remake_runner
        from django.utils import timezone
        from datetime import timedelta
        enq = remake_runner.enqueue(run=self.run, node_key="R5", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        remake_runner.begin_submit(att, "rk", "f" * 64)
        att.refresh_from_db()
        self.assertIsNotNone(comfyui_runner.gpu_holder())
        att.lease_expires_at = timezone.now() - timedelta(seconds=10)
        att.save(update_fields=["lease_expires_at"])
        self.assertIsNone(comfyui_runner.gpu_holder())
        self.assertTrue(comfyui_runner.stale_holders())


class P2CollectTest(TransactionTestCase):
    """回收：产物必须进 Run 级受管目录并登记全文件哈希。"""

    def test_entry_files_reads_savevideo_style_output(self):
        """SaveVideo 的产物在 `images` 列表里，**没有** `files` 键（实测踩过）。"""
        entry = {"outputs": {"134": {
            "images": [{"filename": "remake_g1_00001_.mp4", "subfolder": "video",
                        "type": "output",
                        "metadata": {"kind": "video", "width": 864, "height": 480,
                                     "duration": 5.166666666666667, "fps": 24.0,
                                     "frame_count": 124}}],
            "animated": [True]}}}
        rows = comfyui_runner.entry_files(entry)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["filename"], "remake_g1_00001_.mp4")
        self.assertEqual(rows[0]["subfolder"], "video")
        self.assertEqual(rows[0]["media"].get("frame_count"), 124)

    def test_entry_files_reads_files_key_style_output(self):
        entry = {"outputs": {"2": {"text": ["x"], "files": [
            {"filename": "p2_probe_00001.txt", "subfolder": "", "type": "output"}]}}}
        rows = comfyui_runner.entry_files(entry)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["filename"], "p2_probe_00001.txt")

    def test_collect_copies_into_managed_dir(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        out_dir = tmp / "comfy_output"
        out_dir.mkdir()
        src = out_dir / "remake_g1_00001_.mp4"
        src.write_bytes(b"fake-mp4-bytes" * 100)
        entry = {"outputs": {"134": {"video": ["x"], "files": [
            {"filename": "remake_g1_00001_.mp4", "subfolder": "", "type": "output"}]}}}
        with override_settings(WORKSPACE_ROOT=str(tmp)):
            import os
            old = os.environ.get("COMFYUI_OUTPUT_DIR")
            os.environ["COMFYUI_OUTPUT_DIR"] = str(out_dir)
            try:
                dest = tmp / "out" / "runs" / "run-9" / "samples"
                rows = comfyui_runner.collect_outputs(entry, dest)
            finally:
                if old is None:
                    os.environ.pop("COMFYUI_OUTPUT_DIR", None)
                else:
                    os.environ["COMFYUI_OUTPUT_DIR"] = old
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "collected")
        self.assertTrue(Path(rows[0]["path"]).is_file())
        self.assertEqual(len(rows[0]["sha256"]), 64)
        self.assertEqual(Path(rows[0]["path"]).parent, dest)


class P2QaTest(TransactionTestCase):
    """六类验证。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    # ---------------------------------------------------------------- 切点
    def test_detect_cuts_on_synthetic_series(self):
        diffs = [0.5] * 10 + [80.0] + [0.5] * 10
        cuts = sample_qa.detect_cuts(diffs, 24.0)
        self.assertEqual(len(cuts), 1)
        self.assertEqual(cuts[0]["frame"], 11)
        self.assertAlmostEqual(cuts[0]["t"], 11 / 24.0, places=3)

    def test_prompt_time_points_only_single_points(self):
        txt = ("[Shot 1] At 00:00.000, hard cut to a close-up\n"
               "[Shot 2] At 00:03.500, hard cut to a triptych\n"
               "no range like 3-5s here")
        pts = sample_qa.prompt_time_points(txt)
        self.assertEqual(pts, [0.0, 3.5])

    def test_compare_cuts_records_deviation(self):
        block = sample_qa.compare_cuts(prompt_points=[3.5], measured_cuts=[
            {"frame": 84, "t": 3.15, "diff": 90.0}], fps=24.0)
        self.assertEqual(block["pairs"][0]["deviation_s"], -0.35)
        self.assertEqual(block["mean_deviation_s"], -0.35)

    # ---------------------------------------------------------------- 规格
    def test_expected_spec_comes_from_plan_and_workflow(self):
        wf = {"nodes": [
            {"id": 135, "type": "ResolutionSelector",
             "widgets_values": ["16:9 (Widescreen)", 0.4, "32"]},
            {"id": 149, "type": "CreateVideo", "widgets_values": [24]},
            {"id": 143, "type": "BasicScheduler", "widgets_values": ["simple", 4]}]}
        spec = sample_qa.expected_spec({"id": "X9", "frames": 124,
                                        "actual_duration_s": 5.167}, wf)
        self.assertEqual(spec["frames"], 124)
        self.assertEqual(spec["duration_s"], 5.167)
        self.assertEqual(spec["steps"], 4)
        self.assertEqual(spec["fps"], 24.0)
        self.assertEqual((spec["width"], spec["height"]), (864, 480))

    def test_resolution_matches_comfyui_formula(self):
        # ComfyUI comfy_extras/nodes_resolution.py：total_pixels 用 1024²
        self.assertEqual(sample_qa.resolution_from_selector("16:9 (Widescreen)", 0.4, 32),
                         (864, 480))
        self.assertEqual(sample_qa.resolution_from_selector("1:1 (Square)", 1.0, 8),
                         (1024, 1024))

    # ---------------------------------------------------------------- 日志
    def test_log_evidence_passes_with_lora_and_four_steps(self):
        _Handler.state["log"] = (
            "Model MiniMaxH3 prepared for dynamic VRAM loading. 21603MB Staged. "
            "208 patches attached.\n"
            "  0%|          | 0/4 [00:00<?, ?it/s, Model Initializing ... ]\n")
        stub = _Stub()
        self.addCleanup(stub.stop)
        block = sample_qa.check_log_evidence(server=stub.url, progress=None,
                                             expected_steps=4)
        by = {c["check"]: c for c in block["checks"]}
        self.assertEqual(by["log.lora_attached"]["result"], "PASS")
        self.assertEqual(by["log.steps"]["result"], "PASS")
        self.assertEqual(by["log.steps"]["marker"], "0/4")

    def test_log_evidence_fails_when_steps_mismatch(self):
        _Handler.state["log"] = "  0%|   | 0/8 [00:00<?, ?it/s]\n"
        stub = _Stub()
        self.addCleanup(stub.stop)
        block = sample_qa.check_log_evidence(server=stub.url, progress=None,
                                             expected_steps=4)
        by = {c["check"]: c for c in block["checks"]}
        self.assertEqual(by["log.steps"]["result"], "FAIL")

    # ---------------------------------------------------------------- 版式
    def test_seam_profile_finds_triptych_seams(self):
        w, h = 64, 36
        frame = bytearray(w * h)
        for y in range(h):
            for x in (21, 42):
                frame[y * w + x] = 255
        prof = sample_qa.seam_profile([bytes(frame)])
        rels = [s["rel_x"] for s in prof["seams"]]
        self.assertTrue(any(abs(r - 1 / 3.0) < 0.1 for r in rels))
        self.assertTrue(any(abs(r - 2 / 3.0) < 0.1 for r in rels))

    # ---------------------------------------------------------------- 端到端
    def test_run_qa_produces_six_sections(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg 不可用")
        video = self.tmp / "sample.mp4"
        rc = sample_qa._run([sample_qa.FFMPEG, "-v", "error", "-y",
                             "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=2",
                             "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                             "-shortest", str(video)])[0]
        if rc != 0:
            self.skipTest("ffmpeg 生成测试视频失败")
        plan = {"plan_sha256": "c" * 64, "content_map": {
            "structure": [{"shot": 1, "layout": "single", "layout_is_composite": False}],
            "form": [{"shot": 1, "shot_size": "tight close-up"}]}}
        unit = {"id": "G1", "frames": 48, "actual_duration_s": 2.0, "layout": "single",
                "shots": [1], "layout_homogeneous": True}
        wf = {"nodes": [{"id": 135, "type": "ResolutionSelector",
                         "widgets_values": ["16:9 (Widescreen)", 0.4, "32"]},
                        {"id": 149, "type": "CreateVideo", "widgets_values": [24]},
                        {"id": 143, "type": "BasicScheduler", "widgets_values": ["simple", 4]}]}
        # 离线环境：人声/OCR 后端不可用时应如实标 SKIPPED（不算 PASS）
        import core.sample_qa as qa_mod
        orig_speech, orig_ocr = qa_mod.detect_speech, qa_mod.detect_text_in_frames
        qa_mod.detect_speech = lambda *a, **k: (_ for _ in ()).throw(
            qa_mod.QAError("rea_venv_unavailable", "test"))
        qa_mod.detect_text_in_frames = lambda *a, **k: {"available": False,
                                                        "reason": "test", "hits": []}
        try:
            with override_settings(WORKSPACE_ROOT=str(self.tmp)):
                rep = sample_qa.run_qa(video, plan=plan, unit=unit, workflow=wf,
                                       out_dir=self.tmp / "qa",
                                       prompt_text="[Shot 1] At 00:00.000, hard cut to X")
        finally:
            qa_mod.detect_speech, qa_mod.detect_text_in_frames = orig_speech, orig_ocr
        self.assertEqual(len(rep["sections"]), 6)
        for key in ("machine", "log", "picture", "audio", "layout", "cut"):
            self.assertIn(key, rep["sections"])
        names = {c["check"] for c in rep["checks"]}
        for expected in ("machine.decode", "audio.asr", "layout.homogeneity", "cut.points"):
            self.assertIn(expected, names)
        skipped = [c for c in rep["checks"] if c["result"] == "SKIPPED"]
        self.assertTrue(skipped)      # ASR 不可用要如实标，不能静默算通过
        self.assertTrue(Path(rep["report_path"]).is_file() or
                        (self.tmp / "qa" / "qa_g1.json").is_file())
        # 报告必须符合 config/schemas/sample-qa.schema.json
        from core.schema_loader import validate_schema
        validate_schema("sample_qa", rep)
