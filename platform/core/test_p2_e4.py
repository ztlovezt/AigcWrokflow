"""P2 · E4 质检执行器（`core.e4_scorer`）。

**验收口径**：
1. rubric = **100 分制 · 30 项检查**（权重合计 100）；
2. **路线适用项与豁免显式化**：纯视觉路线下口播专属两项（5+3=8 分）
   被豁免，且**必须在输出里逐条列出**（「本项因路线不适用被豁免」）——
   不允许静默跳过；
3. **人工必查项**：机器判不了的项目一律进 `human_required[]`；
4. **人工必查项未完成 → 结论不得为 pass**（哪怕机器分满分）；
5. 三档结论：pass ≥85 / review 70–84 / fail <70；
6. 关键项失败或无法评估 → 不得为 pass；
7. **真实跑一遍**：用 ffmpeg 合成一段样片，跑出真实分数与档位。
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from core import e4_scorer


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SkipTest("ffmpeg 不在 PATH")
    return exe


def _make_sample(path: Path, *, cut: float, total: float = 5.0) -> None:
    """合成一段两镜样片：第一镜 cut 秒，第二镜到结尾（24fps / 1280x720 / 44.1k 立体声）。"""
    exe = _ffmpeg()
    second = max(0.2, total - cut)
    cmd = [exe, "-y", "-v", "error",
           "-f", "lavfi", "-i", "color=c=0x1f6feb:s=1280x720:r=24:d=%.3f" % cut,
           "-f", "lavfi", "-i", "color=c=0xeb5a1a:s=1280x720:r=24:d=%.3f" % second,
           "-f", "lavfi", "-i", "sine=frequency=440:duration=%.3f" % total,
           "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
           "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-ar", "44100", "-ac", "2", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise AssertionError("ffmpeg 合成失败：%s" % (proc.stderr or "")[-300:])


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


class E4RubricTest(SimpleTestCase):
    """rubric 本身的口径。"""

    def test_rubric_is_30_checks_100_points(self):
        self.assertEqual(len(e4_scorer.RUBRIC), 30)
        self.assertAlmostEqual(sum(c.weight for c in e4_scorer.RUBRIC), 100.0, places=6)

    def test_layers_cover_four_stacks(self):
        layers = {c.layer for c in e4_scorer.RUBRIC}
        self.assertEqual(layers, {"technical", "audio", "layout", "structure"})

    def test_thresholds_are_pass85_review70(self):
        self.assertEqual(e4_scorer.PASS_THRESHOLD, 85.0)
        self.assertEqual(e4_scorer.REVIEW_THRESHOLD, 70.0)

    def test_narrated_only_items_are_marked(self):
        """口播专属两项：5 分 + 3 分 = 8 分（历史口径：纯视觉路线不加豁免会白丢 8 分）。"""
        speech = e4_scorer.RUBRIC_BY_ID["speech_visual_sync_reviewed"]
        voice = e4_scorer.RUBRIC_BY_ID["voice_character_match"]
        self.assertEqual(speech.weight, 5)
        self.assertEqual(voice.weight, 3)
        self.assertEqual(speech.routes, (e4_scorer.ROUTE_NARRATED,))
        self.assertEqual(voice.routes, (e4_scorer.ROUTE_NARRATED,))

    def test_human_required_items_present(self):
        ids = {h["id"] for h in e4_scorer.HUMAN_REQUIRED}
        self.assertIn("hand_anatomy", ids)
        self.assertIn("text_rendering", ids)
        self.assertIn("triptych_seam", ids)
        self.assertIn("character_consistency", ids)


class E4VerdictTest(SimpleTestCase):
    """三档结论的判定规则（纯函数，不依赖媒体）。"""

    def _result(self, cid, status, critical=False):
        return e4_scorer.CheckResult(cid, "technical", cid, 5, status, "", 0.0, critical)

    def test_score_above_85_is_pass(self):
        verdict, reasons = e4_scorer._verdict(90.0, [], [])
        self.assertEqual(verdict, "pass")
        self.assertTrue(any(r["code"] == "score_at_or_above_pass" for r in reasons))

    def test_score_70_to_84_is_review(self):
        verdict, _ = e4_scorer._verdict(75.0, [], [])
        self.assertEqual(verdict, "review")

    def test_score_below_70_is_fail(self):
        verdict, _ = e4_scorer._verdict(60.0, [], [])
        self.assertEqual(verdict, "fail")

    def test_human_pending_blocks_pass(self):
        """机器分满分 + 人工必查项没做完 → 不得为 pass。"""
        verdict, reasons = e4_scorer._verdict(100.0, [], ["hand_anatomy"])
        self.assertEqual(verdict, "review")
        self.assertTrue(any(r["code"] == "human_review_required" for r in reasons))

    def test_critical_failure_blocks_pass(self):
        verdict, reasons = e4_scorer._verdict(100.0, [self._result("x", "fail", True)], [])
        self.assertNotEqual(verdict, "pass")
        self.assertTrue(any(r["code"] == "critical_check_failed" for r in reasons))

    def test_critical_unevaluated_blocks_pass(self):
        verdict, reasons = e4_scorer._verdict(100.0, [self._result("x", "unevaluated", True)], [])
        self.assertNotEqual(verdict, "pass")
        self.assertTrue(any(r["code"] == "critical_check_unevaluated" for r in reasons))


class E4RealRunTest(SimpleTestCase):
    """**真跑一遍**：ffmpeg 合成样片 → E4 实测打分。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmp = Path(tempfile.mkdtemp(prefix="e4_test_"))
        cls.good = cls.tmp / "sample_2shot.mp4"
        cls.bad = cls.tmp / "sample_bad.mp4"
        _make_sample(cls.good, cut=2.125)
        # 反例：640x360 / 12fps / 单声道 / 22.05k
        exe = _ffmpeg()
        subprocess.run([exe, "-y", "-v", "error",
                        "-f", "lavfi", "-i", "color=c=0x333333:s=640x360:r=12:d=4",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=4",
                        "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "22050",
                        "-ac", "1", str(cls.bad)],
                       capture_output=True, text=True, timeout=600)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        super().tearDownClass()

    def _ctx(self, path, **kw):
        params = dict(
            video_path=str(path), route=e4_scorer.ROUTE_VISUAL, unit_id="G1",
            planned_cuts=[2.5], planned_duration=5.0,
            planned_aspect=round(1280 / 720, 4), unit_meta=dict(GOOD_META),
            voice_segments=0,
        )
        params.update(kw)
        return e4_scorer.E4Context(**params)

    def test_real_sample_scores_and_verdict(self):
        report = e4_scorer.score_sample(self._ctx(self.good))
        self.assertEqual(report["schema"], "video/e4-qa/1")
        self.assertEqual(report["route"], "visual")
        # 机器分：满分（合成样片各项都合规）
        self.assertEqual(report["score"], 100.0)
        # 但人工必查项没做 → **不得为 pass**
        self.assertEqual(report["verdict"], "review")
        self.assertTrue(report["human_review"]["pending_items"])
        # 豁免必须显式列出（含口播两项 + 无字幕的字幕安全区）
        exempt_ids = {e["id"] for e in report["exempted"]}
        self.assertIn("speech_visual_sync_reviewed", exempt_ids)
        self.assertIn("voice_character_match", exempt_ids)
        self.assertIn("subtitle_safe_area", exempt_ids)
        for e in report["exempted"]:
            self.assertTrue(e["reason"], "豁免必须带原因，不允许静默跳过")
        route_exempt = [e for e in report["exempted"]
                        if e["id"] in ("speech_visual_sync_reviewed", "voice_character_match")]
        self.assertTrue(all("路线不适用" in e["reason"] for e in route_exempt))
        # 豁免项的权重从分母里扣掉（不再白丢 8 分）
        self.assertEqual(report["effective_max_points"], 89.0)
        self.assertEqual(report["rubric_max_points"], 100.0)

    def test_real_sample_pass_after_human_review(self):
        report = e4_scorer.score_sample(self._ctx(
            self.good, human_review={"reviewed": True,
                                     "evidence": {"frames_sampled": ["f1.jpg"]}}))
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["human_review"]["pending_items"], [])

    def test_narrated_route_does_not_exempt_speech_items(self):
        report = e4_scorer.score_sample(self._ctx(
            self.good, route=e4_scorer.ROUTE_NARRATED,
            unit_meta=dict(GOOD_META, speech_visual_sync=True, voice_character_match=True),
            voice_segments=3))
        exempt_ids = {e["id"] for e in report["exempted"]}
        self.assertNotIn("speech_visual_sync_reviewed", exempt_ids)
        self.assertNotIn("voice_character_match", exempt_ids)
        # 字幕安全区仍然豁免（没有字幕）
        self.assertIn("subtitle_safe_area", exempt_ids)

    def test_bad_sample_is_not_pass(self):
        report = e4_scorer.score_sample(self._ctx(
            self.bad, planned_cuts=[2.0], planned_duration=4.0,
            unit_meta=dict(GOOD_META, shot_count=2)))
        self.assertNotEqual(report["verdict"], "pass")
        failed = {c["id"] for c in report["checks"] if c["status"] == "fail"}
        self.assertIn("resolution_min_720p", failed)
        self.assertIn("fps_consistent", failed)
        self.assertIn("audio_channels_spec", failed)

    def test_engine_reports_capsule_cinema_availability(self):
        """capsule-cinema 装不上时必须**如实写明**，不能装作有。"""
        report = e4_scorer.score_sample(self._ctx(self.good))
        engine = report["engine"]
        self.assertIn("capsule_cinema", engine)
        self.assertIn("available", engine["capsule_cinema"])
        self.assertEqual(engine["fallback_used"], not engine["capsule_cinema"]["available"])

    def test_batch_takes_worst_verdict(self):
        batch = e4_scorer.score_batch([
            self._ctx(self.good, human_review={"reviewed": True}),
            self._ctx(self.bad, planned_cuts=[2.0], planned_duration=4.0,
                      unit_meta=dict(GOOD_META, shot_count=2)),
        ])
        self.assertEqual(batch["unit_count"], 2)
        self.assertNotEqual(batch["verdict"], "pass")

    def test_missing_sample_raises_not_zero_score(self):
        """样片缺失 → 抛 E4Error，**不得**当成 0 分（fail-closed）。"""
        with self.assertRaises(e4_scorer.E4Error) as ctx:
            e4_scorer.score_sample(self._ctx(Path(settings.WORKSPACE_ROOT) / "no_such.mp4"))
        self.assertEqual(ctx.exception.code, "sample_missing")
