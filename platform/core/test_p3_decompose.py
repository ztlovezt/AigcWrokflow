"""T5 准备入口 · P-② / P-③ 验收测试（L3 一键拆解 + B 站下载 + SourceRef 契约）。

对应方案《T5 准备入口最优方案_v1.0》§八 关键验收标准：
  · **A4** 一键拆解可用：拆解产出带 VLM 逐镜描述 → 回填后 **R1 通过**；
    无 VLM 描述 → `breakdown_without_vlm` 阻断。
  · **A6** 下载不重复：同 BV + 画质重复下载 → 命中幂等键，**不产生第二份文件**。
  · **A7** 护栏不丢：高风险 brief 进入 T5 时 `original_risk` 随 brief 进入，
    **在计划期即可判定**（只读复用 `core.original_risk`）。
  · **A5** 溯源可回查：`SourceRef.origin` 记录 `t1_run_id / n7_artifact_id /
    aweme_id`，能回答「这条复刻出自哪条采集的哪一镜」。

## 测试纪律

- **A6 用本地 HTTP 桩**（`http.server` 起在 127.0.0.1 随机端口），
  **绝不真连 B 站**——测试不许出网。
- **A4 用可控夹具**（构造带 / 不带 VLM 描述的 breakdown.json），
  但**真实跑一次拆解入口**的实况见交付报告（那是几分钟级的活，不进单测）。
- 既有模块**只读复用**：`remake_views._assert_breakdown_has_vlm`、
  `core.original_risk`、`core.sources.bili_source` —— 本文件不改它们。
"""
from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from django.test import TestCase, override_settings

from core.models import Artifact, Run


# --------------------------------------------------------------------- 夹具
def make_breakdown(*, with_vlm: bool = True, shots: int = 3) -> dict:
    """造一份可控的 breakdown 夹具（结构与 rea-video 产出同形）。"""
    rows = []
    for i in range(1, shots + 1):
        rows.append({
            "index": i,
            "id": "shot_%03d" % i,
            "start": round((i - 1) * 2.0, 3),
            "end": round(i * 2.0, 3),
            "duration": 2.0,
            "base": {"label": "live_action", "confidence": 0.9},
            "vlm": {"description": ("镜头 %d：一名红衣女子站在雪地中" % i) if with_vlm else ""},
        })
    return {
        "schema": "rea-video/breakdown/1",
        "source": {"path": "fixture.mp4", "width": 1080, "height": 1920,
                   "fps": 30, "duration": shots * 2.0},
        "summary": {"shots": shots, "verdict": "ok", "confidence": 0.9,
                    "vlm": "on" if with_vlm else "off"},
        "shots": rows,
    }


# ------------------------------------------------------------- A6 · HTTP 桩
class _StubHandler(BaseHTTPRequestHandler):
    """本地 HTTP 桩：模拟 B 站 view / playurl / 文件下载三个接口。"""

    payload = b""

    def log_message(self, *args):  # 静音（测试输出要干净）
        pass

    def _json(self, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 —— BaseHTTPRequestHandler 的约定名
        if self.path.startswith("/view"):
            self._json({"code": 0, "data": {
                "bvid": "BV1TESTTEST1", "aid": 999, "title": "桩视频",
                "duration": 4.0, "owner": {"name": "桩UP", "mid": 1},
                "desc": "", "copyright": 2,
                "pages": [{"cid": 4242, "page": 1, "part": "P1", "duration": 4.0}],
            }})
        elif self.path.startswith("/playurl"):
            self._json({"code": 0, "data": {
                "quality": 64, "timelength": 4000, "format": "mp4",
                "durl": [{"url": "%s/media.mp4" % self.server.base_url,
                          "backup_url": [], "size": len(self.payload)}],
            }})
        elif self.path.startswith("/media.mp4"):
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(len(self.payload)))
            self.end_headers()
            self.wfile.write(self.payload)
        else:
            self.send_response(404)
            self.end_headers()


class _StubServer:
    """起一个本地 HTTP 桩（随机端口）。"""

    def __init__(self, payload: bytes):
        handler = type("H", (_StubHandler,), {"payload": payload})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.base_url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


def _make_mp4_bytes() -> bytes:
    """造一段真的可解码的 mp4（**用 ffmpeg 本地生成**，不依赖网络）。"""
    import subprocess
    tmp = Path(tempfile.mkdtemp())
    try:
        out = tmp / "s.mp4"
        proc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", "color=c=red:s=320x240:d=2:r=10", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", str(out)],
            capture_output=True, timeout=120)
        if proc.returncode != 0 or not out.is_file():
            raise unittest.SkipTest("ffmpeg 不可用，无法造测试用 mp4")
        return out.read_bytes()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ============================================================ SourceRef（L2）
class SourceRefContractTest(TestCase):
    """L2 · 统一 SourceRef 契约（方案 §2.3）。"""

    def test_schema_is_registered(self):
        """schema 必须登记在 `config/schemas/index.json`（单一真相源）。"""
        from core import schema_loader
        self.assertIn("source_ref", schema_loader.schema_names())

    def test_build_source_ref_has_all_contract_fields(self):
        """结构严格按方案 §2.3：九个字段一个不少。"""
        from core import source_ref
        ref = source_ref.build_source_ref(
            kind="existing_artifact", uri="output/media/dy/1/video.mp4",
            material_class="public", artifact_id=77,
            rights_evidence="T1 采集链产出（自采公开内容）",
            content_sha256="a" * 64, media={"width": 1080, "height": 1920},
            origin=source_ref.build_origin(t1_run_id=91, t1_task_id="T1-x",
                                           n7_artifact_id=77, aweme_id="1",
                                           brief_path="out/cards/x/_confirmed_brief.json"))
        for key in ("schema", "kind", "artifact_id", "uri", "material_class",
                    "rights_evidence", "content_sha256", "media", "origin"):
            self.assertIn(key, ref)
        self.assertEqual(ref["schema"], "video/source-ref/1")
        self.assertEqual(ref["kind"], "existing_artifact")

    def test_origin_fields_complete(self):
        """A5：origin 五个溯源字段齐全 → 能回答「出自哪条采集的哪一镜」。"""
        from core import source_ref
        origin = source_ref.build_origin(t1_run_id=91, t1_task_id="T1-20261123-持械入宋",
                                         n7_artifact_id=77, aweme_id="7696912",
                                         brief_path="out/cards/x/_confirmed_brief.json")
        for key in ("t1_run_id", "t1_task_id", "n7_artifact_id", "aweme_id",
                    "brief_path"):
            self.assertIn(key, origin)
        self.assertTrue(source_ref.origin_has_trace(origin))
        self.assertEqual(source_ref.origin_missing_fields(origin), [])

    def test_invalid_kind_is_rejected(self):
        """非法 kind → fail-closed（SourceRefError），不返回半成品。"""
        from core import source_ref
        with self.assertRaises(source_ref.SourceRefError) as ctx:
            source_ref.build_source_ref(kind="not_a_kind", uri="x.mp4")
        self.assertEqual(ctx.exception.code, "source_ref_kind_invalid")

    def test_schema_validation_rejects_missing_origin(self):
        """schema 校验：origin 缺字段 → 不过（fail-closed）。"""
        from core import source_ref
        with self.assertRaises(source_ref.SourceRefError) as ctx:
            source_ref.build_source_ref(kind="local_file", uri="x.mp4",
                                        origin={"t1_run_id": 1})
        self.assertEqual(ctx.exception.code, "source_ref_schema_invalid")

    def test_media_does_not_fabricate_zero(self):
        """没量过的字段不出现（0 与「没量过」不是一回事）。"""
        from core import source_ref
        media = source_ref.media_from_probe({"width": 1080, "height": 1920,
                                              "duration": 12.5})
        self.assertEqual(media["width"], 1080)
        self.assertNotIn("fps", media)

    def test_bili_source_ref_carries_rights_evidence(self):
        """B 站来源：版权提示必须进 rights_evidence（随产物走）。"""
        from core import source_ref
        ref = source_ref.bilibili_source_ref(
            relative_path="downloads/bili/BV1_x_64_y.mp4",
            content_sha256="b" * 64, material_class="public",
            rights_evidence="B 站公开页面取得：《桩视频》｜著作权归原作者",
            media={"width": 320, "height": 240, "duration_s": 2.0})
        self.assertEqual(ref["kind"], "bilibili_url")
        self.assertIn("著作权", ref["rights_evidence"])


# ======================================================= A6 · 下载不重复
class BiliDownloadIdempotencyTest(TestCase):
    """A6：同 BV + 分 P + 画质重复下载 → 命中幂等键，**不产生第二份文件**。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.payload = _make_mp4_bytes()
        self.stub = _StubServer(self.payload)
        self.stub.__enter__()
        self.addCleanup(self.stub.__exit__, None, None, None)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # **工作区指向临时目录**（out_dir 必须在工作区内——受管路径的唯一口径）
        self.ws = override_settings(WORKSPACE_ROOT=Path(self.tmp))
        self.ws.enable()
        self.addCleanup(self.ws.disable)
        # 把适配器的两个官方接口指向本地桩（**测试不出网**）
        from core.sources import bili_source
        self._orig = (bili_source.API_VIEW, bili_source.API_PLAYURL)
        bili_source.API_VIEW = self.stub.httpd.base_url + "/view"
        bili_source.API_PLAYURL = self.stub.httpd.base_url + "/playurl"
        self.addCleanup(self._restore)

    def _restore(self):
        from core.sources import bili_source
        bili_source.API_VIEW, bili_source.API_PLAYURL = self._orig

    def test_repeat_download_creates_no_second_file(self):
        """重复下载 → 幂等命中，目录里文件数不变。"""
        from core import remake_download

        data = {"url": "BV1TESTTEST1", "quality": 64, "page": 1,
                "material_class": "public", "out_dir": "downloads/bili"}
        out_dir = Path(self.tmp) / "downloads" / "bili"

        first = remake_download.download(data)
        self.assertTrue(first["downloaded"])
        self.assertFalse(first["idempotent_hit"])
        files_after_first = sorted(p.name for p in out_dir.iterdir()
                                   if p.is_file())
        self.assertEqual(len(files_after_first), 1)

        second = remake_download.download(data)
        self.assertTrue(second["downloaded"])
        self.assertTrue(second["idempotent_hit"], "第二次下载必须命中幂等键")
        files_after_second = sorted(p.name for p in out_dir.iterdir()
                                    if p.is_file())
        self.assertEqual(files_after_first, files_after_second,
                         "重复下载不得产生第二份文件")
        self.assertEqual(len(files_after_second), 1)
        self.assertEqual(first["idempotency_key"], second["idempotency_key"])

    def test_download_returns_ffprobe_media_and_license(self):
        """ffprobe 双验 → media；版权提示随产物走。"""
        from core import remake_download
        data = {"url": "BV1TESTTEST1", "quality": 64, "out_dir": "downloads/bili"}
        result = remake_download.download(data)
        self.assertTrue(result["probe"]["ok"])
        self.assertEqual(result["media"]["width"], 320)
        self.assertEqual(result["media"]["height"], 240)
        self.assertTrue(result["license_notice"]["text"])
        self.assertIn("著作权", result["rights_evidence"])
        self.assertEqual(result["source_ref"]["kind"], "bilibili_url")
        self.assertTrue(result["source_path"])
        # 回填用的 source_path 必须是**受管相对路径**
        self.assertFalse(result["source_path"].startswith("/"))
        self.assertTrue(result["source_path"].startswith("downloads/bili/"))

    def test_out_dir_outside_workspace_rejected(self):
        """out_dir 在工作区外 → 明确拒绝（受管路径的唯一口径）。"""
        from core import remake_download
        with self.assertRaises(remake_download.DownloadError) as ctx:
            remake_download.normalize_input({"url": "BV1TESTTEST1",
                                             "out_dir": r"C:\Windows\Temp\x"})
        self.assertEqual(ctx.exception.code, "out_dir_outside_workspace")

    def test_invalid_bvid_gives_reason_code(self):
        """非法 BV 号 → 明确原因码（fail-closed，不假装成功）。"""
        from core import remake_download
        with self.assertRaises(remake_download.DownloadError) as ctx:
            remake_download.download({"url": "not-a-bvid"})
        self.assertEqual(ctx.exception.code, "bvid_invalid")

    def test_invalid_material_class_rejected(self):
        """非法 material_class → 明确原因码。"""
        from core import remake_download
        with self.assertRaises(remake_download.DownloadError) as ctx:
            remake_download.normalize_input({"url": "BV1TESTTEST1",
                                             "material_class": "bogus"})
        self.assertEqual(ctx.exception.code, "material_class_invalid")


# ==================================================== A4 · 一键拆解（夹具）
class DecomposeBackfillTest(TestCase):
    """A4：拆解产物带 VLM 描述 → 回填 → **R1 通过**；不带 → 明确阻断。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _mk_run(self, source_rel: str = "") -> Run:
        from core import pipeline_definition
        defn = pipeline_definition.load("remake.h3.local_to_api.v1")
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING,
                                 params={"source_path": source_rel},
                                 pipeline_key="remake.h3.local_to_api.v1",
                                 pipeline_version=1, definition_snapshot=defn)
        from core.models import NodeTask
        for n in defn.get("nodes") or []:
            NodeTask.objects.create(run=run, node_key=n["key"],
                                    adapter=n.get("adapter") or "",
                                    attended=bool(n.get("gates")),
                                    status=NodeTask.Status.PENDING)
        return run

    def _write_breakdown(self, name: str, *, with_vlm: bool) -> str:
        p = self.tmp / name
        p.write_text(json.dumps(make_breakdown(with_vlm=with_vlm),
                                 ensure_ascii=False), encoding="utf-8")
        return str(p)

    def test_backfill_with_vlm_unlocks_r1(self):
        """带 VLM 逐镜描述 → 回填 → R1 的 `_precheck` 通过。"""
        from core import remake_decompose, remake_views

        run = self._mk_run()
        rel = self._write_breakdown("with_vlm.json", with_vlm=True)
        result = remake_decompose.backfill_breakdown(run, rel)
        self.assertTrue(result["breakdown_path"])
        run.refresh_from_db()
        self.assertEqual((run.params or {}).get("breakdown_path"), rel)

        # R1 的既有前置校验（只读复用 remake_views）必须通过
        ctx = remake_views._node_ctx(run)
        remake_views._precheck("R1", ctx)   # 不抛异常即通过

    def test_backfill_without_vlm_is_blocked(self):
        """无 VLM 描述 → 明确阻断 `breakdown_without_vlm`（不是静默放行）。"""
        from core import remake_decompose

        run = self._mk_run()
        rel = self._write_breakdown("no_vlm.json", with_vlm=False)
        with self.assertRaises(remake_decompose.DecomposeError) as ctx:
            remake_decompose.backfill_breakdown(run, rel)
        self.assertEqual(ctx.exception.code, "breakdown_without_vlm")
        run.refresh_from_db()
        self.assertNotIn("breakdown_path", (run.params or {}))

    def test_r1_precheck_blocks_breakdown_without_vlm(self):
        """既有 R1 判据本身就挡得住（口径与新端点一致）。"""
        from core import remake_views
        run = self._mk_run()
        rel = self._write_breakdown("no_vlm2.json", with_vlm=False)
        run.params = {"breakdown_path": rel}
        run.save(update_fields=["params"])
        ctx = remake_views._node_ctx(run)
        with self.assertRaises(remake_views.NodeBlocked) as ctx2:
            remake_views._precheck("R1", ctx)
        self.assertEqual(ctx2.exception.code, "breakdown_without_vlm")

    def test_r1_precheck_blocks_missing_breakdown(self):
        """缺 breakdown_path → `breakdown_not_ready`（A3）。"""
        from core import remake_views
        run = self._mk_run()
        ctx = remake_views._node_ctx(run)
        with self.assertRaises(remake_views.NodeBlocked) as ctx2:
            remake_views._precheck("R1", ctx)
        self.assertEqual(ctx2.exception.code, "breakdown_not_ready")

    def test_decompose_start_requires_source(self):
        """没源视频 → 明确原因码 `source_missing`（不假装能拆）。"""
        from core import remake_decompose
        run = self._mk_run(source_rel="")
        with unittest.mock.patch.object(remake_decompose, "capability_probe",
                                       return_value={"rea_python_available": True,
                                                     "rea_python": "stub-python.exe",
                                                     "vlm_configured": False,
                                                     "ffprobe_available": True,
                                                     "asr_available": True,
                                                     "ocr_available": True}):
            result = remake_decompose.start(run, {})
        self.assertFalse(result["started"])
        self.assertEqual(result["reason_code"], "source_missing")

    def test_decompose_start_reports_missing_venv(self):
        """缺 rea-video venv → `recipe_pack_unavailable`（**不静默降级**）。"""
        from core import remake_decompose
        run = self._mk_run(source_rel="x.mp4")
        with unittest.mock.patch.object(remake_decompose, "rea_python",
                                       return_value=None):
            result = remake_decompose.start(run, {})
        self.assertFalse(result["started"])
        self.assertEqual(result["reason_code"], "recipe_pack_unavailable")

    def test_capability_probe_reports_real_facts(self):
        """依赖探测是**实测**，不是假设。"""
        from core import remake_decompose
        probe = remake_decompose.capability_probe()
        for key in ("rea_python_available", "vlm_configured", "ffprobe_available",
                    "asr_available", "ocr_available"):
            self.assertIn(key, probe)

    def test_decompose_status_idle(self):
        """没发起过 → phase=idle（前端轮询的初始态）。"""
        from core import remake_decompose
        run = self._mk_run()
        st = remake_decompose.status(run)
        self.assertFalse(st["running"])
        self.assertEqual(st["phase"], "idle")

    def test_run_decompose_blocks_breakdown_without_vlm(self):
        """A4 负例：拆解产物无 VLM 描述 → 明确阻断 `breakdown_without_vlm`。

        **用桩替掉 rea-video CLI**（可控夹具），产出**真的没有 VLM 描述**的
        breakdown.json → 校验必须挡住，且**不回填** `params.breakdown_path`。
        """
        import types
        from core import remake_decompose

        run = self._mk_run(source_rel="fixture.mp4")
        # 造一个「存在」的源文件（decompose 前置要它）
        src = self.tmp / "fixture.mp4"
        src.write_bytes(b"\x00" * 16)
        run.params = {"source_path": str(src)}
        run.save(update_fields=["params"])

        # 桩：把 decompose 步骤换成「写一份没有 VLM 描述的 breakdown」
        def _fake_step(py, argv, *, cwd, env_file, timeout=3600, run_id=None):
            # `decompose` 的产物目录是 `-o <dir>`；`review` / `apply-review`
            # 的产物目录是**位置参数**（argv[1]）
            if "-o" in argv:
                out = Path(argv[argv.index("-o") + 1])
            else:
                out = Path(argv[1])
            out.mkdir(parents=True, exist_ok=True)
            if argv[0] == "decompose":
                (out / "breakdown.json").write_text(
                    json.dumps(make_breakdown(with_vlm=False), ensure_ascii=False),
                    encoding="utf-8")
            return {"argv": argv, "returncode": 0, "stdout": "", "stderr": ""}

        with unittest.mock.patch.object(remake_decompose, "capability_probe",
                                       return_value={"rea_python_available": True,
                                                     "rea_python": "stub-python.exe",
                                                     "vlm_configured": False,
                                                     "ffprobe_available": True,
                                                     "asr_available": True,
                                                     "ocr_available": True}), \
             unittest.mock.patch.object(remake_decompose, "_run_step", _fake_step):
            with self.assertRaises(remake_decompose.DecomposeError) as ctx:
                remake_decompose.run_decompose(run, use_vlm=False)
        self.assertEqual(ctx.exception.code, "breakdown_without_vlm")
        # **产物留在受管目录**（供人看图复核），但**不回填**
        extra = ctx.exception.extra or {}
        self.assertTrue(extra.get("breakdown_path"))
        run.refresh_from_db()
        self.assertNotIn("breakdown_path", (run.params or {}))

    def test_run_decompose_succeeds_with_vlm_and_backfills(self):
        """A4 正例：拆解产物带 VLM 描述 → 回填 → R1 前置校验通过。"""
        from core import remake_decompose, remake_views

        run = self._mk_run(source_rel="fixture.mp4")
        src = self.tmp / "fixture2.mp4"
        src.write_bytes(b"\x00" * 16)
        run.params = {"source_path": str(src)}
        run.save(update_fields=["params"])

        def _fake_step(py, argv, *, cwd, env_file, timeout=3600, run_id=None):
            # `decompose` 的产物目录是 `-o <dir>`；`review` / `apply-review`
            # 的产物目录是**位置参数**（argv[1]）
            if "-o" in argv:
                out = Path(argv[argv.index("-o") + 1])
            else:
                out = Path(argv[1])
            out.mkdir(parents=True, exist_ok=True)
            if argv[0] == "decompose":
                (out / "breakdown.json").write_text(
                    json.dumps(make_breakdown(with_vlm=True), ensure_ascii=False),
                    encoding="utf-8")
            elif argv[0] == "review":
                (out / "review_tasks.json").write_text(
                    json.dumps({"shots": []}, ensure_ascii=False), encoding="utf-8")
            return {"argv": argv, "returncode": 0, "stdout": "", "stderr": ""}

        with unittest.mock.patch.object(remake_decompose, "capability_probe",
                                       return_value={"rea_python_available": True,
                                                     "rea_python": "stub-python.exe",
                                                     "vlm_configured": True,
                                                     "ffprobe_available": True,
                                                     "asr_available": True,
                                                     "ocr_available": True}), \
             unittest.mock.patch.object(remake_decompose, "_run_step", _fake_step):
            result = remake_decompose.run_decompose(run, use_vlm=True)

        self.assertEqual(result["shots"], 3)
        self.assertEqual(result["vlm_descriptions"], 3)
        self.assertTrue(result["breakdown_path"].startswith("out/runs/"))
        run.refresh_from_db()
        self.assertEqual((run.params or {}).get("breakdown_path"),
                         result["breakdown_path"])
        # R1 的既有前置校验必须通过
        remake_views._precheck("R1", remake_views._node_ctx(run))

    def test_cancel_without_job_is_graceful(self):
        """没有在跑的拆解 → cancel 不炸（返回 cancelled=False + 原因）。"""
        from core import remake_decompose
        run = self._mk_run()
        result = remake_decompose.cancel(run)
        self.assertFalse(result["cancelled"])
        self.assertTrue(result["reason"])


# ============================================================ A7 · 护栏不丢
class GuardrailNotLostTest(TestCase):
    """A7：高风险 brief 进入 T5 → `original_risk` 随 brief 进入，**计划期即可判定**。"""

    def test_high_risk_brief_is_judged_at_plan_time(self):
        """高风险 brief 的未决项在**计划期**就出现（不是冻结期才被拒）。"""
        from core import original_risk

        # 高风险镜次：original_risk=高 / reuse_type=必须改写，
        # 且**没有任何改写证据**（无 ai_blueprint.originality_guard、
        # 不在 rewritten_shot_ids 里、没有具体 swaps）→ 闸门 BLOCKED。
        brief = {
            "ai_blueprint": {},
            "shots": [{
                "shot_id": "S01",
                "original_risk": "高",
                "reuse_type": "必须改写",
                "shot_type": "live_action",
                "description": "高风险镜次",
            }],
        }
        unresolved = original_risk.unresolved_items(brief)
        self.assertTrue(unresolved, "高风险 brief 必须在计划期就产出未决项")
        codes = {u.get("code") for u in unresolved}
        self.assertIn(original_risk.BLOCK_CODE, codes)

    def test_high_risk_brief_with_evidence_passes(self):
        """改写证据齐备 → 闸门通过（对照组：不是无脑挡）。"""
        from core import original_risk

        brief = {
            "ai_blueprint": {
                "originality_guard": "换掉原片的红色披风与人物身份",
                "rewritten_shot_ids": ["S01"],
                "swaps": [{"shot_id": "S01", "from": "红色披风女子",
                           "to": "蓝色工装技术员"}],
            },
            "shots": [{"shot_id": "S01", "original_risk": "高",
                       "reuse_type": "必须改写"}],
        }
        self.assertEqual(original_risk.unresolved_items(brief), [])
        self.assertFalse(original_risk.gate_view(brief)["blocking"])

    def test_original_risk_gate_view_is_readonly_and_available(self):
        """护栏判定走既有 `original_risk`（**只读复用**）。"""
        from core import original_risk
        brief = {"ai_blueprint": {},
                 "shots": [{"shot_id": "S01", "original_risk": "高"}]}
        view = original_risk.gate_view(brief)
        self.assertIn("blocking", view)
        self.assertIn("level", view)

    def test_source_ref_carries_origin_for_traceability(self):
        """A5 + A7：来源选择器给出的 origin 能回查到采集链。"""
        from core import source_ref
        origin = source_ref.build_origin(t1_run_id=91, t1_task_id="T1-20261123-持械入宋",
                                         n7_artifact_id=77, aweme_id="7696912553154235682",
                                         brief_path="output/cards/x/_confirmed_brief.json")
        ref = source_ref.artifact_source_ref(
            artifact_id=73, relative_path="output/media/dy/7696912/video.mp4",
            material_class="public", rights_evidence="T1 采集链产出（自采公开内容）",
            content_sha256="c" * 64, origin=origin)
        view = source_ref.source_ref_view(ref)
        self.assertTrue(view["origin_traceable"])
        self.assertEqual(view["origin"]["t1_run_id"], 91)
        self.assertEqual(view["origin"]["n7_artifact_id"], 77)
        self.assertEqual(view["origin"]["aweme_id"], "7696912553154235682")


# ======================================================= 端点契约（形态）
class EndpointContractTest(TestCase):
    """三个新端点必须存在且方法正确（前端只呈现，不判定）。"""

    def test_urls_registered(self):
        from django.urls import reverse
        self.assertTrue(reverse("remake_bili_download"))
        self.assertTrue(reverse("remake_decompose_start", args=[1]))
        self.assertTrue(reverse("remake_decompose_status", args=[1]))
        self.assertTrue(reverse("remake_decompose_cancel", args=[1]))

    def test_decompose_start_endpoint_returns_409_when_source_missing(self):
        """端点：缺源视频 → 409 + 原因码（不 500）。"""
        from django.test import Client
        from core import pipeline_definition
        defn = pipeline_definition.load("remake.h3.local_to_api.v1")
        run = Run.objects.create(stage="P1", params={},
                                 pipeline_key="remake.h3.local_to_api.v1",
                                 pipeline_version=1, definition_snapshot=defn)
        c = Client()
        resp = c.post("/api/runs/%d/remake/decompose/start" % run.id, data={})
        self.assertEqual(resp.status_code, 409)
        code = resp.json()["reason_code"]
        # 依赖齐备时是「缺源视频」；依赖不齐时先报依赖——**两者都必须 409**
        self.assertIn(code, ("source_missing", "recipe_pack_unavailable",
                             "ffprobe_missing"))

    def test_decompose_status_endpoint_on_non_remake_run(self):
        """非 R 链 Run → 400 + `not_a_remake_run`。"""
        from django.test import Client
        run = Run.objects.create(stage="P1", params={})
        c = Client()
        resp = c.get("/api/runs/%d/remake/decompose/status" % run.id)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "not_a_remake_run")
