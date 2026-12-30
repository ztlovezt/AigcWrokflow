"""Run 展示编号与候选作品名（2026-11-26 用户反馈的三项修复之①②）。

用户诉求：
  ① 候选下拉不显示 `Run#91` 这种工程编号，要显示**作品名**；
  ② 复刻任务编号统一为「复刻 + 作品名简称 + 编号」，
     扫榜任务编号统一为「扫榜 + 作品名简称 + 编号」。

锁住：
  ① 两轨前缀不同（复刻 / 扫榜），都含作品名 + 编号；
  ② 作品名简称的清洗：去批次前缀、去日期、去副标题、去书名号、去话题标签、限长；
  ③ 取不到作品名时**不用阶段代号冒充**（不出现「扫榜P0#112」）；
  ④ 候选的 `work_title` 与 `run_labels` 口径一致（同一份真相源）。
"""
from __future__ import annotations

from django.test import TestCase

from core import run_labels
from core.models import Run


class RunLabelsTest(TestCase):
    """展示编号：复刻·作品名#id / 扫榜·作品名#id。"""

    def _collect_run(self, **params):
        return Run.objects.create(stage="P1", status=Run.Status.RUNNING, params=params)

    def _remake_run(self, **params):
        base = {"source_path": "output/media/dy/7696912553154235682/video.mp4",
                "brief_path": "output/cards/T1-20261123-持械入宋/对标卡-dy-7696912553154235682_confirmed_brief.json"}
        base.update(params)
        return Run.objects.create(stage="P1", status=Run.Status.RUNNING, params=base,
                                  pipeline_key="remake.h3.local_to_api.v1",
                                  pipeline_version=1)

    def test_1_两轨前缀不同且都含作品名与编号(self):
        remake = self._remake_run()
        collect = self._collect_run(task_id="T1-20261123-持械入宋")
        self.assertEqual(run_labels.track_of(remake), "remake")
        self.assertEqual(run_labels.track_of(collect), "collect")
        d_remake = run_labels.display_name(remake)
        d_collect = run_labels.display_name(collect)
        self.assertTrue(d_remake.startswith("复刻·"), d_remake)
        self.assertTrue(d_collect.startswith("扫榜·"), d_collect)
        self.assertIn("持械入宋", d_remake)
        self.assertIn("持械入宋", d_collect)
        # 编号 = Run 自己的 id（唯一 + 可回查）
        self.assertTrue(d_remake.endswith("#%d" % remake.id))
        self.assertTrue(d_collect.endswith("#%d" % collect.id))
        # 两轨一眼可区分
        self.assertNotEqual(d_remake.split("·")[0], d_collect.split("·")[0])

    def test_2_作品名清洗_去批次前缀日期副标题书名号话题标签(self):
        self.assertEqual(run_labels._clean_title("T1-20261123-持械入宋"), "持械入宋")
        # 《持械入宋：第一季》 → 去书名号 + 去冒号后副标题 = 持械入宋
        self.assertEqual(run_labels._clean_title("《持械入宋：第一季》100集完整版"), "持械入宋")
        self.assertEqual(run_labels._clean_title("傲娇马尔福大小姐想让我告白？"), "傲娇马尔福大小姐想让我告…")
        self.assertEqual(run_labels._clean_title("20261123-某作品"), "某作品")
        # 话题标签不进入简称
        self.assertNotIn("#", run_labels._clean_title("某作品 #标签 #另一个"))
        # 限长
        long = "一" * 40
        self.assertLessEqual(len(run_labels._clean_title(long)), run_labels.MAX_TITLE_CHARS + 1)

    def test_3_取不到作品名不用阶段代号冒充(self):
        r = self._collect_run(stage="P0")
        name = run_labels.display_name(r)
        self.assertTrue(name.startswith("扫榜·"), name)
        self.assertNotIn("P0", name, "阶段代号（P0）不该冒充作品名")

    def test_4_复刻轨作品名来自brief目录名(self):
        r = self._remake_run()
        self.assertEqual(run_labels.work_title(r), "持械入宋")

    def test_5_复刻轨无brief时退回源文件名(self):
        r = Run.objects.create(
            stage="P1", status=Run.Status.RUNNING,
            params={"source_path": "downloads/某条参考片.mp4"},
            pipeline_key="remake.h3.local_to_api.v1")
        self.assertEqual(run_labels.work_title(r), "某条参考片")


class CandidateWorkTitleTest(TestCase):
    """候选的 `work_title`（下拉框显示用）——与 run_labels 同口径。"""

    def test_候选带作品名(self):
        from core import remake_sources
        from core.models import Artifact

        run = Run.objects.create(
            stage="P1", status=Run.Status.RUNNING,
            params={"task_id": "T1-20261123-持械入宋",
                    "source_path": "output/media/dy/7696912553154235682/video.mp4"},
            pipeline_key="", pipeline_version=None)
        art = Artifact.objects.create(
            run=run, type="video",
            path="output/media/dy/7696912553154235682/video.mp4",
            material_class="public")
        cand = remake_sources._candidate_of(art, run)
        self.assertTrue(cand.get("work_title"), "候选必须带作品名（下拉框显示用）")
        self.assertIn("持械入宋", cand["work_title"])
