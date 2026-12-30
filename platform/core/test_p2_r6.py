"""P2 · R6 质检节点接线（`core.remake_r6`）+ B 站 source adapter。

**验收口径**：
1. R6 从 R5 的样片进度里**容错抽取**样片单元，跑 E4，产出
   `qa_report` / `cut_map` 两个产物，并给出 N4 闸门与人工必查项；
2. R6 不在 `OUT_OF_SCOPE` 里了（不再 `stage_out_of_scope`）；
3. 完成度快照：`replaced_share=0.0` → **不得** completed；
4. B 站适配器：BV 号解析、幂等键、ffprobe 校验、版权提示、只用官方接口。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TransactionTestCase

from core import e4_scorer, remake_r6, remake_views
from core.models import Artifact, NodeTask, Run
from core.sources import bili_source

GOOD_META = {
    "layout_homogeneous": True,
    "frames_in_trained_range": True,
    "cross_unit_layout_leak": [],
    "has_subtitles": False,
    "shot_aspects": [round(1280 / 720, 4), round(1280 / 720, 4)],
    "shot_count": 2,
    "av_alignment": 0.05,
    "shot_durations": [2.5, 2.5],
    "duplicate_shot_count": 0,
    "ending_card": True,
}


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise unittest_skip("ffmpeg 不在 PATH")
    return exe


def unittest_skip(reason):
    from unittest import SkipTest
    raise SkipTest(reason)


def _make_sample(path: Path, *, cut: float = 2.125, total: float = 5.0) -> None:
    exe = _ffmpeg()
    second = max(0.2, total - cut)
    subprocess.run([exe, "-y", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=0x1f6feb:s=1280x720:r=24:d=%.3f" % cut,
                    "-f", "lavfi", "-i", "color=c=0xeb5a1a:s=1280x720:r=24:d=%.3f" % second,
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=%.3f" % total,
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", "44100", "-ac", "2", str(path)],
                   capture_output=True, text=True, timeout=600)


class R6NodeTest(TransactionTestCase):
    """R6 节点体（用真样片跑）。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmp = Path(tempfile.mkdtemp(prefix="r6_test_"))
        cls.sample = cls.tmp / "g1.mp4"
        _make_sample(cls.sample)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        super().tearDownClass()

    def _ctx(self, run, r5_progress):
        return {"run": run, "params": {"route": "visual"}, "progress": {"R5": r5_progress},
                "defn": {}, "node": None}

    def test_r6_is_no_longer_out_of_scope(self):
        """R6 已接入 → 不能再是 `stage_out_of_scope`。"""
        self.assertNotIn("R6", remake_views.OUT_OF_SCOPE)
        run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        with self.assertRaises(remake_views.NodeBlocked) as ctxerr:
            remake_views._execute("R6", {"run": run, "params": {}, "progress": {}, "defn": {}})
        self.assertNotEqual(ctxerr.exception.code, "stage_out_of_scope")

    def test_sample_unit_extraction_is_tolerant(self):
        units = remake_r6.collect_sample_units({
            "sample_units": [
                {"unit_id": "G1", "files": [{"type": "output", "status": "collected",
                                            "path": "out/x/g1.mp4"}], "cuts": [2.5]},
                {"id": "G2", "video_path": "out/x/g2.mp4"},
            ]})
        self.assertEqual(len(units), 2)
        self.assertEqual(units[0]["unit_id"], "G1")
        self.assertEqual(units[0]["video_path"], "out/x/g1.mp4")
        self.assertEqual(units[1]["unit_id"], "G2")

    def test_r6_produces_qa_report_and_cut_map(self):
        run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        NodeTask.objects.create(run=run, node_key="R6", adapter="qa_adapter")
        ctx = self._ctx(run, {"sample_units": [{
            "unit_id": "G1",
            "files": [{"type": "output", "status": "collected", "path": str(self.sample)}],
            "cuts": [2.5], "duration": 5.0,
        }]})
        result = remake_r6.body_R6(ctx)
        self.assertEqual(result["state"], "AWAIT_HUMAN")
        self.assertEqual(result["gate"], "N4")
        self.assertTrue(result["gate_target_hash"])
        prog = result["progress"]
        self.assertIn("qa_report", prog)
        self.assertIn("cut_map", prog)
        # 人工必查项必须列出来（机器判不了）
        self.assertTrue(prog["e4_checks"]["human_required"])
        # 产物落库
        self.assertTrue(Artifact.objects.filter(run=run, type="qa_report").exists())
        self.assertTrue(Artifact.objects.filter(run=run, type="cut_map").exists())
        # 切点图带实测偏差
        self.assertTrue(prog["cut_map"]["units"])

    def test_r6_without_samples_is_blocked(self):
        run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        ctx = self._ctx(run, {})
        with self.assertRaises(remake_views.NodeBlocked) as ctxerr:
            remake_r6.body_R6(ctx)
        self.assertEqual(ctxerr.exception.code, "samples_not_ready")

    def test_completion_snapshot_zero_share_is_not_completed(self):
        snap = remake_r6.completion_snapshot(
            None, {"units": [{"id": "G1"}, {"id": "G2"}]}, [])
        self.assertFalse(snap["completed"])
        self.assertEqual(snap["replaced_share"], 0.0)
        self.assertEqual(snap["reason_code"], "no_shot_replaced")
        self.assertIn("未完成", snap["label"])

    def test_completion_snapshot_all_replaced_is_completed(self):
        snap = remake_r6.completion_snapshot(
            None, {"units": [{"id": "G1"}]},
            [{"unit_id": "G1", "video_path": "x.mp4"}])
        self.assertTrue(snap["completed"])
        self.assertEqual(snap["replaced_share"], 1.0)

    def test_maps_a_sample_qa_report_into_precomputed(self):
        """接 A 的机器层验证（六类质检）→ E4 直接采用，不重复测量。"""
        qa = {
            "schema": "video/sample-qa/1",
            "unit": "G1",
            "checks": [
                {"check": "machine.resolution", "result": "PASS", "detail": "1280x720"},
                {"check": "machine.decode", "result": "FAIL", "detail": "解码错误 2 条"},
                {"check": "machine.audio_stream", "result": "PASS", "detail": "有音轨"},
                {"check": "audio.voice", "result": "FAIL", "detail": "人声段 1 个",
                 "segments": [{"start": 0.1, "end": 0.9}]},
                {"check": "layout.unit_flag", "result": "PASS", "detail": "版式同质"},
                {"check": "cut.points", "result": "PASS", "detail": "切点偏差 -0.37s"},
            ],
            "sections": {
                "picture": {"cut_points": [{"t": 2.125}]},
                "cut": {"prompt_points": [2.5], "mean_deviation_s": -0.375},
            },
        }
        pre = remake_r6.precomputed_from_qa(qa)
        self.assertEqual(pre["resolution_min_720p"]["status"], "pass")
        self.assertEqual(pre["decode_zero_errors"]["status"], "fail")
        self.assertEqual(pre["audio_track_present"]["status"], "pass")
        self.assertEqual(pre["unit_layout_homogeneous"]["status"], "pass")
        # 人声段数与切点（测量值，不是结论）
        self.assertEqual(remake_r6.voice_segments_from_qa(qa), 1)
        self.assertEqual(remake_r6.measured_cuts_from_qa(qa), [2.125])
        self.assertEqual(remake_r6.planned_cuts_from_qa(qa), [2.5])

    def test_precomputed_is_used_instead_of_remeasuring(self):
        """给了上游结论就直接用（同一件事只有一个真相源）。"""
        ctx = e4_scorer.E4Context(
            video_path=str(self.sample), route=e4_scorer.ROUTE_VISUAL, unit_id="G1",
            planned_cuts=[2.5], planned_duration=5.0,
            planned_aspect=round(1280 / 720, 4), unit_meta=dict(GOOD_META),
            voice_segments=0,
            precomputed={"resolution_min_720p": {"status": "fail", "detail": "上游判定不足"}},
            measured_cuts=[2.125],
        )
        report = e4_scorer.score_sample(ctx)
        row = next(c for c in report["checks"] if c["id"] == "resolution_min_720p")
        self.assertEqual(row["status"], "fail")
        self.assertEqual(row["detail"], "上游判定不足")
        self.assertEqual(row["score"], 0.0)


class BiliSourceTest(SimpleTestCase):
    """B 站 source adapter（HTTP 用桩，不依赖网络）。"""

    def test_parse_bvid(self):
        self.assertEqual(bili_source.parse_bvid("BV1Fb8E6wEDj"), "BV1Fb8E6wEDj")
        self.assertEqual(
            bili_source.parse_bvid("https://www.bilibili.com/video/BV1Fb8E6wEDj/?t=3"),
            "BV1Fb8E6wEDj")
        with self.assertRaises(bili_source.BiliError) as ctx:
            bili_source.parse_bvid("not-a-bvid")
        self.assertEqual(ctx.exception.code, "bvid_invalid")

    def test_idempotency_key_is_stable_and_distinct(self):
        a = bili_source.idempotency_key("BV1Fb8E6wEDj", 41153465243, 64)
        b = bili_source.idempotency_key("BV1Fb8E6wEDj", 41153465243, 64)
        c = bili_source.idempotency_key("BV1Fb8E6wEDj", 41153465243, 32)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(a), 64)

    def test_license_notice_is_attached(self):
        notice = bili_source.license_notice({"title": "T", "owner": "UP", "copyright": 1})
        self.assertIn("著作权", notice["text"])
        self.assertEqual(notice["license_decided_by"], "human")
        self.assertEqual(notice["copyright_kind"], "原创")

    def test_capability_view_declares_official_api_only(self):
        view = bili_source.capability_view()
        self.assertTrue(view["official_api_only"])
        self.assertTrue(view["no_risk_bypass"])
        self.assertIn("idempotency_key", view["features"])
        self.assertEqual(view["platform"], "bili")

    def test_fetch_metadata_uses_official_view_api(self):
        data = {"bvid": "BV1Fb8E6wEDj", "title": "标题",
                "duration": 526, "owner": {"name": "UP", "mid": 1},
                "copyright": 1, "pages": [{"cid": 411, "page": 1,
                                           "part": "P1", "duration": 526}]}
        with mock.patch.object(bili_source, "_http_json", return_value=data) as http:
            meta = bili_source.fetch_metadata("BV1Fb8E6wEDj")
        self.assertEqual(meta["title"], "标题")
        self.assertEqual(meta["owner"], "UP")
        self.assertTrue(http.call_args[0][0].startswith(bili_source.API_VIEW))

    def test_resolve_stream_uses_official_playurl_api(self):
        data = {"quality": 64, "format": "mp4", "timelength": 526000,
                "durl": [{"url": "https://x/y.mp4", "size": 42}]}
        with mock.patch.object(bili_source, "_http_json", return_value=data) as http:
            stream = bili_source.resolve_stream("BV1Fb8E6wEDj", 411, quality=64)
        self.assertEqual(stream["url"], "https://x/y.mp4")
        self.assertEqual(stream["quality_label"], "720P")
        self.assertTrue(http.call_args[0][0].startswith(bili_source.API_PLAYURL))

    def test_ffprobe_validate_detects_missing_file(self):
        res = bili_source.ffprobe_validate("no/such/file.mp4")
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "file_missing")

    def test_ffprobe_validate_accepts_real_video(self):
        tmp = Path(tempfile.mkdtemp(prefix="bili_"))
        try:
            sample = tmp / "s.mp4"
            _make_sample(sample, cut=2.0, total=4.0)
            res = bili_source.ffprobe_validate(sample, expected_duration=4.0)
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["has_video"])
            self.assertTrue(res["has_audio"])
            self.assertTrue(res["duration_matches"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
