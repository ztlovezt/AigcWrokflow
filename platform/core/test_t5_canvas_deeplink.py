"""T5（2026-11-30）· R4 画布的**逐单元深链**（跳 ComfyUI 里该单元的工作流）。

查证结论（Playwright 实测 ComfyUI 0.45，见前端 tests/e2e/probe_comfyui_deeplink*.py）：
  · `?workflow=<文件名>` 与 `#<uuid>` 都**不生效**（落回默认图）；
  · 唯一生效的是 **`?workflows=<文件夹名>`**（前端 `useFolderWorkflowsUrlLoader`
    会去 `workflows/<文件夹名>/` 下找 *.json 载入画布）。

所以平台在 ComfyUI 的**用户工作流目录**里给每个单元建一个专属文件夹，里面放一份
同名工作流副本，`canvas_deep_url` 就是 `?workflows=<专属文件夹>`。

纪律：ComfyUI 的工作流目录在用例里**指向临时目录**——不碰开发者机器上的真实
ComfyUI 工作流目录；不连 ComfyUI、不出片、不占 GPU。
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from core import views
from core.test_t5_storyboard_rework import T5Base


class CanvasDeepLinkBase(T5Base):
    """把 ComfyUI 用户工作流目录指到临时目录（真实目录一律不写）。"""

    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.wf_dir = Path(self._tmp.name) / "workflows"
        self.wf_dir.mkdir(parents=True, exist_ok=True)
        patcher = patch("core.comfyui_runner.comfyui_workflows_dir",
                        return_value=self.wf_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        # 画布监控不能依赖开发者机器上的 8188。
        probe = patch("core.comfyui_runner._get",
                      return_value={"system": {"comfyui_version": "test"}})
        probe.start()
        self.addCleanup(probe.stop)

    def _units(self):
        return [
            {"id": "G1", "shots": [1], "frames": 124, "layout": "single"},
            {"id": "G2", "shots": [2, 3], "frames": 158, "layout": "single"},
            {"id": "G3", "shot_range": [4, 4], "frames": 141, "layout": "single"},
        ]

    def _run(self):
        params = {}
        breakdown = self.root / "breakdown.json"
        breakdown.write_text(json.dumps({"shots": [
            {"index": 1, "vlm": {"description": "灰发少年回头。"}},
            {"index": 2, "vlm": {"description": "金发女巫举杖。"}},
            {"index": 3, "vlm": {"description": "两人对峙。"}},
            {"index": 4, "vlm": {"description": "镜头拉远。"}},
        ]}, ensure_ascii=False), encoding="utf-8")
        params["breakdown_path"] = "breakdown.json"
        run = self._make_run(params=params, units=self._units())
        # 真实链路里 R4 会把 workflow JSON 写到 run 目录（深链副本的来源），
        # 脚手架只登记 Artifact，所以这里把文件补上。
        for unit in ("G1", "G2", "G3"):
            self._write_workflow(run, unit)
        return run

    def _canvas(self, run):
        response = self.client.get("/api/runs/%d/remake/canvas" % run.id)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data


class CanvasDeepLinkTest(CanvasDeepLinkBase):
    def test_every_unit_gets_its_own_deep_url(self):
        run = self._run()
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        for unit, row in items.items():
            self.assertIn("canvas_deep_url", row)
            # ComfyUI 0.45 唯一生效的深链形态：`?workflows=<专属文件夹>`。
            self.assertTrue(row["canvas_deep_url"].startswith(
                "http://127.0.0.1:8188/?workflows="), row["canvas_deep_url"])
            self.assertIn(unit, row["canvas_deep_url"])
        # 逐单元各不相同：点谁跳谁。
        urls = [row["canvas_deep_url"] for row in items.values()]
        self.assertEqual(len(set(urls)), len(urls))
        self.assertIn("?workflows=R4_G1", items["G1"]["canvas_deep_url"])
        self.assertIn("?workflows=R4_G3", items["G3"]["canvas_deep_url"])

    def test_folder_copy_is_written_and_matches_platform_workflow(self):
        run = self._run()
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        for unit, row in items.items():
            self.assertTrue(row["canvas_deep_ready"], unit)
            copy = self.wf_dir / row["canvas_deep_folder"] / row["canvas_filename"]
            self.assertTrue(copy.is_file(), str(copy))
            # 副本内容必须与平台侧 workflow JSON 一致（不能是空壳）。
            src = (self.root / "out" / "runs" / ("run-%d" % run.id) / "workflows"
                   / ("%s.json" % unit.lower()))
            self.assertTrue(src.is_file(), str(src))
            self.assertEqual(json.loads(copy.read_text(encoding="utf-8")),
                             json.loads(src.read_text(encoding="utf-8")))

    def test_legacy_canvas_open_url_is_kept(self):
        run = self._run()
        items = {row["unit"]: row for row in self._canvas(run)["workflows"]}
        for row in items.values():
            # 兼容字段保留：老前端/外部脚本仍可能读它。
            self.assertEqual(row["canvas_open_url"], "http://127.0.0.1:8188")
            self.assertIn("canvas_api_url", row)
            self.assertIn("canvas_filename", row)

    def test_unwritable_target_reports_not_ready_without_500(self):
        run = self._run()
        # 让写入必然失败：目标路径是一个**文件**而不是目录。
        blocker = self.wf_dir / "R4_G1"
        blocker.write_text("not-a-dir", encoding="utf-8")
        response = self.client.get("/api/runs/%d/remake/canvas" % run.id)
        self.assertEqual(response.status_code, 200, response.data)
        items = {row["unit"]: row for row in response.data["workflows"]}
        self.assertFalse(items["G1"]["canvas_deep_ready"])
        # 深链字段仍然给出来（前端据此退回站点根并提示，而不是给假链接）。
        self.assertIn("?workflows=R4_G1", items["G1"]["canvas_deep_url"])

    def test_long_explanation_note_is_gone(self):
        run = self._run()
        note = self._canvas(run)["note"]
        self.assertNotIn("画布内容 = 平台生成的 workflow JSON", note)
        self.assertNotIn("不自动回流", note)
        self.assertIn("ComfyUI", note)
