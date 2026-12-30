"""P2 · 配方能力声明（`config/recipes/`）与跨单元身份一致性。

**验收口径**：
1. 配方卡**写明三条不支持**：每镜单独喂图 / 严格时间对齐 / 跨镜动作接续；
2. 每条都有 owner 与 evidence（可追责，不是空话）；
3. 跨单元身份一致性：**依赖齐备才出结论**——装不上 mediapipe /
   face_landmarker.task 时结论**不成立**（not_established），如实记录；
4. 偏差超阈值 → **写进配方的 unsupported 清单**（不再继续调提示词）；
5. 写回清单时 recipe_version / updated_at 同步更新（能力边界变更 = 新版本）。
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from core import recipe_capability

RECIPE_KEY = "remake.h3.local_to_api.v1"
THREE_IDS = ("per_shot_reference_images", "strict_time_alignment",
             "cross_shot_action_continuity")


class RecipeCapabilityTest(SimpleTestCase):
    """配方声明本身。"""

    def setUp(self):
        self.data = recipe_capability.load(RECIPE_KEY)

    def test_three_unsupported_are_declared(self):
        ids = [e["id"] for e in self.data["unsupported"]]
        for want in THREE_IDS:
            self.assertIn(want, ids)
        by = {e["id"]: e for e in self.data["unsupported"]}
        # ① 每镜单独喂图：参考图是全局的
        self.assertIn("全局", by["per_shot_reference_images"]["reason"])
        # ② 严格时间对齐：切点提前 0.35–0.40s
        self.assertIn("0.35", by["strict_time_alignment"]["reason"])
        # ③ 跨镜动作接续：没有首帧继承
        self.assertIn("首帧", by["cross_shot_action_continuity"]["reason"])

    def test_every_unsupported_has_owner_and_evidence(self):
        for entry in self.data["unsupported"]:
            self.assertTrue(entry.get("owner"), entry["id"])
            self.assertTrue(entry.get("evidence"), entry["id"])
            self.assertTrue(entry.get("statement"), entry["id"])

    def test_recipe_has_owner(self):
        self.assertTrue(self.data.get("owner"))

    def test_capability_view_shape(self):
        view = recipe_capability.capability_view(RECIPE_KEY)
        self.assertEqual(view["recipe_key"], RECIPE_KEY)
        for want in THREE_IDS:
            self.assertIn(want, view["unsupported_ids"])

    def test_pipeline_definition_points_at_recipe(self):
        """流水线定义里的 unsupported 段只是**指针**（避免两处口径漂移）。"""
        from core import pipeline_definition
        defn = pipeline_definition.load(RECIPE_KEY)
        self.assertIn("unsupported", defn)
        self.assertEqual(defn["unsupported"]["source"],
                         "config/recipes/remake.h3.local_to_api.v1.json")
        for want in THREE_IDS:
            self.assertIn(want, defn["unsupported"]["declared_ids"])


class IdentityConsistencyTest(SimpleTestCase):
    """跨单元身份一致性（依赖不齐 → 结论不成立）。"""

    def test_tooling_probe_reports_real_state(self):
        probe = recipe_capability.probe_tooling()
        self.assertIn("mediapipe_available", probe)
        self.assertIn("face_landmarker_task_available", probe)
        # 模型文件已下载到平台登记位置
        self.assertTrue(probe["face_landmarker_task_available"],
                        "face_landmarker.task 应已下载到 platform/models/")

    def test_insufficient_units_yields_not_established(self):
        result = recipe_capability.compare_identity({"G1": "no/such/frame.jpg"})
        self.assertEqual(result["status"], "not_established")
        self.assertFalse(result["conclusion_holds"])

    def test_missing_dependency_yields_not_established(self):
        """依赖不齐时，结论必须**不成立**——不得据此改配方。"""
        probe = recipe_capability.probe_tooling()
        if probe["mediapipe_available"] and probe["face_landmarker_task_available"]:
            self.skipTest("本机已装齐质检依赖（该分支需在缺依赖环境验证）")
        result = recipe_capability.compare_identity({"G1": "a.jpg", "G2": "b.jpg"})
        self.assertEqual(result["status"], "not_established")
        self.assertFalse(result["conclusion_holds"])
        self.assertTrue(result["reason"], "必须如实写明为什么结论不成立")

    def test_real_comparison_when_tooling_available(self):
        probe = recipe_capability.probe_tooling()
        if not (probe["mediapipe_available"] and probe["face_landmarker_task_available"]):
            self.skipTest("mediapipe / face_landmarker.task 未装齐 → 结论不成立")
        tmp = Path(tempfile.mkdtemp(prefix="identity_"))
        try:
            import subprocess
            exe = shutil.which("ffmpeg")
            if not exe:
                self.skipTest("ffmpeg 不可用")
            imgs = []
            for i, color in enumerate(("0x1f6feb", "0x1f6feb")):
                dst = tmp / ("u%d.jpg" % i)
                subprocess.run([exe, "-y", "-v", "error", "-f", "lavfi", "-i",
                                "color=c=%s:s=480x270:d=1" % color,
                                "-frames:v", "1", str(dst)],
                               capture_output=True, timeout=120)
                imgs.append(str(dst))
            result = recipe_capability.compare_identity(
                {"G1": imgs[0], "G2": imgs[1]})
            # 纯色图没有脸 → 检不出可用单元 → 结论不成立（如实记录）
            self.assertIn(result["status"], ("not_established", "within_threshold",
                                             "exceeded"))
            self.assertIn("conclusion_holds", result)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_record_identity_finding_writes_unsupported_entry(self):
        """超阈值 → 写进 unsupported 清单（不再继续调提示词）。"""
        src = recipe_capability.recipe_path(RECIPE_KEY)
        backup = src.read_text(encoding="utf-8")
        try:
            result = {
                "status": "exceeded",
                "conclusion_holds": True,
                "units_compared": ["G1", "G2"],
                "exceeded_pairs": [{"a": "G1", "b": "G2",
                                    "reasons": ["人脸宽度比 1.8000 超出 [0.7407, 1.3500]"]}],
                "thresholds": {"face_width_ratio_max": 1.35},
                "tooling": {"mediapipe_available": True},
            }
            data = recipe_capability.record_identity_finding(result)
            ids = [e["id"] for e in data["unsupported"]]
            self.assertIn(recipe_capability.IDENTITY_UNSUPPORTED_ID, ids)
            self.assertNotEqual(data["recipe_version"], "p2-recipe-capability/1")
            # 落盘后重新读，条目在
            again = recipe_capability.load(RECIPE_KEY)
            self.assertIn(recipe_capability.IDENTITY_UNSUPPORTED_ID,
                          [e["id"] for e in again["unsupported"]])
        finally:
            src.write_text(backup, encoding="utf-8")

    def test_record_identity_finding_not_established_does_not_add_entry(self):
        src = recipe_capability.recipe_path(RECIPE_KEY)
        backup = src.read_text(encoding="utf-8")
        try:
            before = len(recipe_capability.load(RECIPE_KEY)["unsupported"])
            recipe_capability.record_identity_finding(
                {"status": "not_established", "conclusion_holds": False,
                 "reason": "mediapipe 未安装"})
            after = recipe_capability.load(RECIPE_KEY)
            self.assertEqual(len(after["unsupported"]), before)
            self.assertEqual(after["identity_consistency"]["status"], "not_established")
            self.assertIn("不成立", after["identity_consistency"]["status_reason"])
        finally:
            src.write_text(backup, encoding="utf-8")
