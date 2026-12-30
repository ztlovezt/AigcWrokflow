"""长视频拆解 · 按源时长自适应分档（2026-11-27）。

**要锁住的四条纪律**：
1. **短片逐字不变**（标准档不追加任何新参数、超时仍是 3600s）——零回归；
2. **长片不砍产物**：`--no-packaging` / `--no-stems` **永不启用**
   （前者断「字幕时间轴」槽位来源，后者断「音频母题」槽位来源）；
3. **长片必加时**：53.6 分钟源的超时必须 > 3600s（实测固定 3600s 必然 FAILED）；
4. **量不到时长就不猜**：ffprobe 失败 → 按标准档走，绝不因探测失败而阻断拆解。
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from core import remake_decompose


class TimeoutPlanTest(SimpleTestCase):
    def test_short_video_keeps_legacy_timeout(self):
        """短片超时逐字不变（3600s）——既有行为不得被长片档污染。"""
        self.assertEqual(remake_decompose.timeout_for(83.0), 3600)
        self.assertEqual(remake_decompose.timeout_for(600.0), 3600)

    def test_long_video_gets_more_time(self):
        """53.6 分钟源：超时必须远超 3600s（实测固定值必然 decompose_timeout）。"""
        t = remake_decompose.timeout_for(3218.97)
        self.assertGreater(t, 3600)
        self.assertLessEqual(t, remake_decompose.LONG_TIMEOUT_MAX_SEC)

    def test_timeout_is_capped(self):
        """再长的片也不超过上限（不能无限占 worker）。"""
        self.assertEqual(remake_decompose.timeout_for(10 * 3600),
                         remake_decompose.LONG_TIMEOUT_MAX_SEC)


class PlanSelectionTest(SimpleTestCase):
    def test_standard_plan_appends_nothing(self):
        """标准档：**不追加任何 argv**（短片行为逐字不变）。"""
        p = remake_decompose.plan_for(83.0)
        self.assertEqual(p["mode"], "standard")
        self.assertEqual(p["argv_extra"], [])
        self.assertEqual(p["timeout_sec"], 3600)

    def test_long_plan_limits_vlm_and_raises_workers(self):
        """长片档：限流 + 提并发。"""
        p = remake_decompose.plan_for(3218.97)
        self.assertEqual(p["mode"], "long")
        self.assertEqual(p["max_vlm_shots"], remake_decompose.LONG_MAX_VLM_SHOTS)
        self.assertEqual(p["workers"], remake_decompose.VLM_WORKERS)
        self.assertGreater(p["timeout_sec"], 3600)

    def test_long_plan_never_skips_products(self):
        """**长片不砍产物**：不得出现 --no-packaging / --no-stems。

        理由（代码实证）：
        - `--no-packaging` → `packaging.text_cues` 消失 → 「字幕时间轴」
          （`creative_slots.HOW_TO_GET["subtitle_timeline"]`）与「字幕/文字叠加」
          两个槽位失去来源；
        - `--no-stems` → `refine_with_stems` 不跑 → `voice.style` 不测 →
          「音频母题」（`slot_audio_motif`）失去来源。
        两者都在「brief 给不了、只有 breakdown 有」的 13 个字段里。
        """
        p = remake_decompose.plan_for(3218.97)
        self.assertNotIn("--no-packaging", p["argv_extra"])
        self.assertNotIn("--no-stems", p["argv_extra"])
        # 常量本身也不得被打开
        self.assertFalse(remake_decompose.LONG_SKIP_PACKAGING)
        self.assertFalse(remake_decompose.LONG_SKIP_STEMS)


class DurationProbeTest(SimpleTestCase):
    def test_probe_failure_returns_zero_not_exception(self):
        """量不到时长 → 返回 0（不猜、不阻断）→ 按标准档走。"""
        with patch("core.remake_decompose.shutil.which", return_value=None):
            self.assertEqual(remake_decompose._probe_duration(Path("x.mp4")), 0.0)

    def test_zero_duration_falls_back_to_standard(self):
        """时长 0（探测失败）→ 标准档，行为与今天一致。"""
        p = remake_decompose.plan_for(remake_decompose._probe_duration(Path("x.mp4")))
        self.assertEqual(p["mode"], "standard")


class ArgvAssemblyTest(SimpleTestCase):
    def test_long_video_argv_carries_limits(self):
        """长片的**实际 argv** 必须带上限流与并发参数。"""
        captured = {}

        def _fake_run_step(py, argv, **kwargs):
            captured["argv"] = list(argv)
            captured["timeout"] = kwargs.get("timeout")
            return {"argv": argv, "returncode": 0, "stdout": "", "stderr": ""}

        with patch("core.remake_decompose._probe_duration", return_value=3218.97), \
                patch("core.remake_decompose.capability_probe", return_value={
                    "rea_python_available": True, "rea_python": "py",
                    "vlm_configured": False, "ffprobe_available": True,
                    "asr_available": True, "ocr_available": True}), \
                patch("core.remake_decompose.source_video_of",
                      return_value=Path("video.mp4")), \
                patch("core.remake_decompose._run_step", side_effect=_fake_run_step), \
                patch("core.remake_decompose.decompose_dir",
                      return_value=Path("/tmp/_longvid_test")):
            try:
                remake_decompose.run_decompose(_FakeRun(), use_vlm=False)
            except Exception:
                pass

        argv = captured.get("argv") or []
        self.assertIn("--max-vlm-shots", argv)
        self.assertIn("--workers", argv)
        self.assertEqual(argv[argv.index("--max-vlm-shots") + 1], "60")
        self.assertEqual(argv[argv.index("--workers") + 1], "6")
        self.assertGreater(captured.get("timeout") or 0, 3600)
        # 不砍产物
        self.assertNotIn("--no-packaging", argv)
        self.assertNotIn("--no-stems", argv)


class LeaseOverrideTest(SimpleTestCase):
    """按 node_key 覆盖租约（v3 §8.7 建议项 · 2026-11-27 落地）。

    长任务（拆解可达数小时）必须声明更长的租约，否则心跳一旦被饿死，
    `commit` 就会判「lease lost：拒绝写回」→ **产物产出了但 Attempt 卡住**。
    """

    def test_long_tasks_get_longer_lease(self):
        from core import remake_runner
        self.assertEqual(remake_runner.lease_seconds_for("DECOMPOSE"), 900)
        self.assertEqual(remake_runner.lease_seconds_for("R5"), 900)

    def test_undeclared_nodes_keep_default(self):
        """**未声明的任务沿用 120s**（不改既有行为，零回归）。"""
        from core import remake_runner
        self.assertEqual(remake_runner.lease_seconds_for("R1"), 120)
        self.assertEqual(remake_runner.lease_seconds_for("R0"), 120)
        self.assertEqual(remake_runner.LEASE_SECONDS, 120)


class _FakeRun:
    id = 999999
    params = {"source_path": "video.mp4"}
    orchestration = {}
