"""T5 · 单元级参考图：每个单元用**自己镜次范围内**的画面（2026-11-30）。

被测缺陷（Run#118「复刻·马尔芙小姐」实测取证）：
**全部单元的 workflow 里 LoadImage 引用完全相同**——

    G1  [(200,'dy-7694187934047636736-t70.jpg'), (201,'dy-7694187934047636736-t10.jpg')]
    G2  [(200,'dy-7694187934047636736-t70.jpg'), (201,'dy-7694187934047636736-t10.jpg')]
    …   G3…G11 一模一样

于是每个单元生成的视频，其「身份参考图」和「场景参考图」**都不是该单元画面的
截图** → 与实际拉片不符 → **视频复刻失去价值**。

根因三处（缺一不可）：
  ① `core/ref_frame_assets.py` 的 `pick_frame()` 是**全 Run 级**选帧，不看单元；
  ② `_tools/remake/build_workflow_from_units.py` 把全 Run 的两条绑定**灌给每个单元**；
  ③ N6 抽帧太稀（8 帧 / 22 镜）→ 多数单元范围内根本没有帧。

本文件锁住 8 件事：
  ① 每单元抽到**自己的**帧（时间点落在各自范围内、彼此不同）；
  ② 抽帧**幂等**（已存在即复用，不重复抽）；
  ③ 主体帧 / 场景帧**分别**选择；
  ④ 只有一帧可用时两槽同用一张且**有标注**；
  ⑤ 抽帧失败 → 留痕原因码、**不崩**；
  ⑥ `build_workflow` **不再**把全 Run 绑定灌给单元；
  ⑦ 「不同单元的参考图不得相同」强约束（违例 → BLOCKED `unit_ref_frames_duplicated`）；
  ⑧ R3 产出的 `units[i].reference_bindings` 彼此不同。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.test import TestCase

#: 仓库根（CLI 的 --constraints 默认是**相对路径**，测试必须给绝对路径，
#: 否则单测的 cwd 是 platform/ → 找不到 config/constraints.yaml）
ROOT = Path(__file__).resolve().parents[2]


#: 5 个镜次的拆解产物样本（带**机器测量**元数据：subject / shot_size / area + faces）
BREAKDOWN = {
    "shots": [
        {"index": 1, "start": 0.0, "end": 4.0, "faces": 1.0,
         "aspects": {"framing": {"measured": {"subject": "face", "shot_size": "close-up",
                                             "area": 0.05}}},
         "features": {"edge_density": 0.20}},
        {"index": 2, "start": 4.0, "end": 8.0, "faces": 0.0,
         "aspects": {"framing": {"measured": {"subject": "focus", "shot_size": "wide shot",
                                             "area": 0.02}}},
         "features": {"edge_density": 0.50}},
        {"index": 3, "start": 8.0, "end": 12.0, "faces": 0.9,
         "aspects": {"framing": {"measured": {"subject": "face", "shot_size": "medium shot",
                                             "area": 0.30}}},
         "features": {"edge_density": 0.30}},
        {"index": 4, "start": 12.0, "end": 16.0, "faces": 0.0,
         "aspects": {"framing": {"measured": {"subject": "focus", "shot_size": "medium shot",
                                             "area": 0.10}}},
         "features": {"edge_density": 0.40}},
        {"index": 5, "start": 16.0, "end": 20.0, "faces": 1.0,
         "aspects": {"framing": {"measured": {"subject": "face", "shot_size": "close-up",
                                             "area": 0.08}}},
         "features": {"edge_density": 0.25}},
    ]
}

#: 三个单元：各自覆盖不同镜次 → 时间范围互不重叠
UNITS = [
    {"id": "G1", "shots": [1], "start": 0.0, "end": 4.0,
     "frames": 97, "layout": "single", "layout_homogeneous": True,
     "frames_in_trained_range": True},
    {"id": "G2", "shots": [2, 3], "start": 4.0, "end": 12.0,
     "frames": 193, "layout": "single", "layout_homogeneous": True,
     "frames_in_trained_range": True},
    {"id": "G3", "shots": [4, 5], "start": 12.0, "end": 20.0,
     "frames": 193, "layout": "single", "layout_homogeneous": True,
     "frames_in_trained_range": True},
]


class UnitFrameTestBase(TestCase):
    """公共装置：临时目录 + 假抽帧（内容随 单元/时间点 变化）。"""

    def setUp(self):
        from core.models import Run
        self.tmp = Path(tempfile.mkdtemp(prefix="t5_unit_ref_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.old_input = os.environ.get("COMFYUI_INPUT_DIR")
        os.environ["COMFYUI_INPUT_DIR"] = str(self.tmp / "comfy_input")
        self.addCleanup(self._restore_input)
        self.run = Run.objects.create(
            pipeline_key="remake.h3.local_to_api.v1",
            params={"source_path": "output/media/dy/7694187934047636736/video.mp4",
                    "material_class": "public"})
        # R3 用 params.breakdown_path 读拆解产物（机器测量的来源）
        self.bd_path = self.tmp / "breakdown.json"
        self.bd_path.write_text(json.dumps(BREAKDOWN), encoding="utf-8")
        self.run.params = dict(self.run.params)
        self.run.params["breakdown_path"] = str(self.bd_path)
        self.run.save(update_fields=["params"])
        from core import unit_frame_assets
        # 抽帧目录重定向到临时目录（不污染工作区）
        self._orig_dir = unit_frame_assets.run_frames_dir
        unit_frame_assets.run_frames_dir = lambda run: self.tmp / "ref_frames"
        self.addCleanup(self._restore_dir)
        # 源视频：只需「存在」（抽帧本身被替换成假实现）
        self.video = self.tmp / "video.mp4"
        self.video.write_bytes(b"FAKE-VIDEO")
        self._orig_source = unit_frame_assets.source_video_of
        unit_frame_assets.source_video_of = lambda run: self.video
        self.addCleanup(self._restore_source)
        self.extract_calls = []

    def _restore_input(self):
        if self.old_input is None:
            os.environ.pop("COMFYUI_INPUT_DIR", None)
        else:
            os.environ["COMFYUI_INPUT_DIR"] = self.old_input

    def _restore_dir(self):
        from core import unit_frame_assets
        unit_frame_assets.run_frames_dir = self._orig_dir

    def _restore_source(self):
        from core import unit_frame_assets
        unit_frame_assets.source_video_of = self._orig_source

    def fake_extract(self, video, sec, dst):
        """假抽帧：**内容随 单元+时间点 变化**（模拟不同的画面），并记账。

        与真实现一样：**文件已存在 → 复用**（幂等由调用方保证）。
        """
        dst = Path(dst)
        if dst.is_file() and dst.stat().st_size > 0:
            return {"ok": True, "code": "", "detail": "", "path": dst, "sec": sec,
                    "reused": True, "bytes": dst.stat().st_size}
        dst.parent.mkdir(parents=True, exist_ok=True)
        payload = ("FRAME|%s|%.3f" % (dst.parent.name, float(sec))).encode("utf-8")
        dst.write_bytes(payload)
        self.extract_calls.append((str(dst), float(sec)))
        return {"ok": True, "code": "", "detail": "", "path": dst, "sec": sec,
                "reused": False, "bytes": len(payload)}

    def patch_extract(self, fn=None):
        from core import unit_frame_assets
        self._orig_extract = unit_frame_assets.extract_frame
        unit_frame_assets.extract_frame = fn or self.fake_extract
        self.addCleanup(self._restore_extract)

    def _restore_extract(self):
        from core import unit_frame_assets
        unit_frame_assets.extract_frame = self._orig_extract

    def _register_run_level(self):
        """登记 Run 级 subject/setting 资产（R3 的槽位闸要过）。"""
        from core import asset_registry
        from core.models import Asset
        out = {}
        for slot, atype in (("subject", "character"), ("setting", "scene")):
            p = self.tmp / ("runlevel-%s.jpg" % slot)
            p.write_bytes(b"\xff\xd8\xff\xe0RUNLEVEL" + slot.encode())
            a = asset_registry.register(
                asset_id="run%d-%s-ref" % (self.run.id, slot),
                asset_type=atype, path=p, origin=Asset.Origin.REF_FRAMES,
                views=["front"], source={"origin": "ref_frames", "slot": slot},
                material_class="public", run=self.run,
                moderation={"result": "pass"}, slot=slot, role="run level",
                egress="auto")
            out[slot] = a
        return out

    def _r3_ctx(self):
        """R3 的最小执行上下文（R2 进度里带单元与 content_map）。"""
        return {
            "run": self.run,
            "params": dict(self.run.params),
            "progress": {
                "R2": {"units": [dict(u) for u in UNITS],
                       "content_map": {"slots": {
                           "subject": {"value": "grey-haired boy"},
                           "setting": {"value": "ancient stone corridor"}}}},
            },
        }


class PickUnitFramesTest(UnitFrameTestBase):
    """① / ③ / ④：每单元抽自己的帧；主体/场景分选；只有一帧时同用且有标注。"""

    def test_1_each_unit_gets_its_own_frame_in_its_own_range(self):
        """① 不同单元 → 不同帧，且时间点落在**各自**的镜次范围内。"""
        from core import unit_frame_assets
        self.patch_extract()
        got = {}
        for u in UNITS:
            picks = unit_frame_assets.pick_unit_frames(self.run, u, BREAKDOWN)
            self.assertTrue(picks["ok"], "单元 %s 应当抽到帧：%s"
                            % (u["id"], picks["failures"]))
            rng = picks["range"]
            self.assertAlmostEqual(rng["start"], u["start"], places=3)
            self.assertAlmostEqual(rng["end"], u["end"], places=3)
            for slot in ("subject", "setting"):
                f = picks[slot]
                self.assertIsNotNone(f, "单元 %s 缺 %s 帧" % (u["id"], slot))
                self.assertGreaterEqual(f["timestamp_s"], rng["start"])
                self.assertLessEqual(f["timestamp_s"], rng["end"])
                self.assertIn(u["id"], f["path"])
            got[u["id"]] = picks["subject"]["path"]
        # 三个单元 → 三组**互不相同**的参考图（这正是本次要根治的缺陷）
        self.assertEqual(len(set(got.values())), 3, "不同单元不得共用同一张图：%s" % got)

    def test_2_extraction_is_idempotent(self):
        """② 抽帧幂等：同一单元重复抽 → 文件复用，不重复抽。"""
        from core import unit_frame_assets
        self.patch_extract()
        u = UNITS[1]
        p1 = unit_frame_assets.pick_unit_frames(self.run, u, BREAKDOWN)
        n1 = len(self.extract_calls)
        p2 = unit_frame_assets.pick_unit_frames(self.run, u, BREAKDOWN)
        self.assertEqual(len(self.extract_calls), n1, "已存在的帧不得重复抽")
        self.assertEqual(p1["subject"]["path"], p2["subject"]["path"])
        self.assertTrue(all(c["reused"] for c in p2["candidates"]),
                        "第二次应当全部复用")

    def test_3_subject_and_setting_pick_different_frames(self):
        """③ 主体帧 = 人脸占比最大；场景帧 = 环境占比最大 → 两者不同。"""
        from core import unit_frame_assets
        self.patch_extract()
        # G2 = 镜 2（环境广角，area 0.02）+ 镜 3（人脸，area 0.30）
        picks = unit_frame_assets.pick_unit_frames(self.run, UNITS[1], BREAKDOWN)
        self.assertFalse(picks["same_frame"], "两镜的单元必须分出两张不同的图")
        self.assertEqual(picks["subject"]["shot"], 3, "主体帧应取人脸占比最大的镜")
        self.assertEqual(picks["setting"]["shot"], 2, "场景帧应取环境占比最大的镜")
        self.assertTrue(picks["subject"]["reason"])
        self.assertTrue(picks["setting"]["reason"])

    def test_4_single_shot_unit_uses_one_frame_and_says_so(self):
        """④ 单元只有一镜 → 两槽同用一张，但**必须如实标注**。"""
        from core import unit_frame_assets
        self.patch_extract()
        picks = unit_frame_assets.pick_unit_frames(self.run, UNITS[0], BREAKDOWN)
        self.assertTrue(picks["same_frame"], "单镜单元两槽同帧，必须标注")
        self.assertEqual(picks["subject"]["path"], picks["setting"]["path"])

    def test_5_candidate_points_always_inside_unit_range(self):
        """候选时间点必须落在单元范围内（抽帧点不能跑到别人的段落去）。"""
        from core import unit_frame_assets
        for u in UNITS:
            pts = unit_frame_assets.candidate_points(u, BREAKDOWN)
            self.assertTrue(pts)
            for p in pts:
                self.assertGreaterEqual(p["sec"], u["start"])
                self.assertLessEqual(p["sec"], u["end"])


class UnitFrameFailureTest(UnitFrameTestBase):
    """⑤ 抽帧失败 → 留痕原因码、**不崩**。"""

    def test_6_missing_video_leaves_reason_code(self):
        from core import unit_frame_assets
        from core import unit_frame_assets as ufa
        orig = ufa.source_video_of
        ufa.source_video_of = lambda run: None
        self.addCleanup(lambda: setattr(ufa, "source_video_of", orig))
        picks = ufa.pick_unit_frames(self.run, UNITS[0], BREAKDOWN)
        self.assertFalse(picks["ok"])
        self.assertTrue(picks["failures"])
        self.assertEqual(picks["failures"][0]["code"], ufa.ERR_NO_VIDEO)

    def test_7_extract_failure_leaves_reason_code_and_no_crash(self):
        from core import unit_frame_assets as ufa

        def boom(video, sec, dst):
            return {"ok": False, "code": ufa.ERR_EXTRACT, "detail": "ffmpeg 炸了",
                    "path": Path(dst), "sec": sec, "reused": False, "bytes": 0}

        self.patch_extract(boom)
        picks = ufa.pick_unit_frames(self.run, UNITS[0], BREAKDOWN)
        self.assertFalse(picks["ok"])
        self.assertEqual(picks["failures"][0]["code"], ufa.ERR_EXTRACT)
        self.assertIsNone(picks["subject"])
        # 失败**不抛异常** → R3 不会被抽帧失败带崩
        res = ufa.ensure_unit_assets(self.run, UNITS[0], BREAKDOWN)
        self.assertEqual(res["bindings"], [])
        self.assertTrue(res["report"]["failures"])


class BuildWorkflowNoFallbackTest(UnitFrameTestBase):
    """⑥ build_workflow **不再**把全 Run 的绑定灌给每个单元。"""

    def test_8_unit_without_bindings_gets_no_loadimage(self):
        import json
        import sys
        from pathlib import Path as _P
        root = _P(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "_tools" / "remake"))
        import build_workflow_from_units as bwf

        unit = {"id": "G7", "shots": [1], "start": 0.0, "end": 4.0, "frames": 97,
                "source_duration_s": 4.0, "layout": "single"}
        wf = bwf.build_workflow(unit, {}, {"delivery": {}}, {})
        loaders = [n for n in wf["nodes"] if n.get("type") == "LoadImage"]
        self.assertEqual(loaders, [], "单元没有自己的绑定 → 不得生成 LoadImage")

    def test_9_unit_with_own_bindings_gets_exactly_those(self):
        import sys
        from pathlib import Path as _P
        root = _P(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "_tools" / "remake"))
        import build_workflow_from_units as bwf

        # 造一张在 ComfyUI input 里的真文件（工作流要求文件真实存在）
        fname = "unit-G7-own.jpg"
        dst = Path(os.environ["COMFYUI_INPUT_DIR"]) / fname
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(b"\xff\xd8\xff\xe0FAKE")
        unit = {"id": "G7", "shots": [1], "start": 0.0, "end": 4.0, "frames": 97,
                "source_duration_s": 4.0, "layout": "single",
                "reference_bindings": [{"slot": "subject", "filename": fname,
                                        "role": "G7 身份参考图"}]}
        wf = bwf.build_workflow(unit, {}, {"delivery": {}}, {})
        loaders = [n for n in wf["nodes"] if n.get("type") == "LoadImage"]
        self.assertEqual(len(loaders), 1)
        self.assertEqual(loaders[0]["widgets_values"][0], fname)

    def test_10_cli_refuses_one_binding_for_many_units(self):
        """CLI 也不许把「一份绑定」灌给多个单元（fail-closed）。"""
        import json
        import sys
        from pathlib import Path as _P
        root = _P(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "_tools" / "remake"))
        import build_workflow_from_units as bwf

        units_file = self.tmp / "units.json"
        units_file.write_text(json.dumps({"units": [
            {"id": "G1", "shots": [1], "start": 0.0, "end": 4.0, "frames": 97},
            {"id": "G2", "shots": [2], "start": 4.0, "end": 8.0, "frames": 97},
        ]}), encoding="utf-8")
        refs_file = self.tmp / "refs.json"
        refs_file.write_text(json.dumps([{"slot": "subject", "filename": "x.jpg"}]),
                             encoding="utf-8")
        old = sys.argv
        sys.argv = ["build_workflow_from_units", "--units", str(units_file),
                    "--refs", str(refs_file),
                    "--constraints", str(ROOT / "config" / "constraints.yaml"),
                    "-o", str(self.tmp / "wf")]
        self.addCleanup(lambda: setattr(sys, "argv", old))
        rc = bwf.main()
        self.assertEqual(rc, 2, "多单元 + 一份全 Run 绑定 → 必须拒绝")


class DuplicateGuardTest(UnitFrameTestBase):
    """⑦ 强约束：不同单元的参考图不得相同。"""

    def _binding(self, unit, slot, sha, shot=None, path=None):
        return {"unit_id": unit, "slot": slot, "content_sha256": sha,
                "asset_id": "run1-%s-%s-ref" % (unit, slot),
                "asset_path": path or "",
                "ref_frame": {"shot": shot} if shot is not None else {}}

    def test_11_duplicate_across_units_is_violation(self):
        from core import unit_frame_assets as ufa
        binds = {
            "G1": [self._binding("G1", "subject", "a" * 64, shot=1,
                                 path=str(self.tmp / "a.jpg"))],
            "G2": [self._binding("G2", "subject", "a" * 64, shot=2,
                                 path=str(self.tmp / "b.jpg"))],
        }
        (self.tmp / "a.jpg").write_bytes(b"x" * 9000)
        (self.tmp / "b.jpg").write_bytes(b"x" * 9000)
        res = ufa.check_duplicate_unit_refs(binds)
        self.assertEqual(len(res["violations"]), 1, "必须判为重图")
        self.assertEqual(res["violations"][0]["units"], ["G1", "G2"])

    def test_12_same_shot_shared_is_allowed(self):
        """确实同一镜次 → 允许共用（不算违规）。"""
        from core import unit_frame_assets as ufa
        binds = {
            "G1": [self._binding("G1", "subject", "b" * 64, shot=7,
                                 path=str(self.tmp / "a.jpg"))],
            "G2": [self._binding("G2", "subject", "b" * 64, shot=7,
                                 path=str(self.tmp / "b.jpg"))],
        }
        (self.tmp / "a.jpg").write_bytes(b"x" * 9000)
        (self.tmp / "b.jpg").write_bytes(b"x" * 9000)
        res = ufa.check_duplicate_unit_refs(binds)
        self.assertEqual(res["violations"], [])
        self.assertEqual(len(res["shared_same_shot"]), 1)

    def test_13_distinct_frames_pass(self):
        from core import unit_frame_assets as ufa
        binds = {
            "G1": [self._binding("G1", "subject", "c" * 64, shot=1,
                                 path=str(self.tmp / "a.jpg"))],
            "G2": [self._binding("G2", "subject", "d" * 64, shot=2,
                                 path=str(self.tmp / "b.jpg"))],
        }
        (self.tmp / "a.jpg").write_bytes(b"x" * 9000)
        (self.tmp / "b.jpg").write_bytes(b"y" * 9000)
        res = ufa.check_duplicate_unit_refs(binds)
        self.assertEqual(res["violations"], [])

    def test_14_r3_blocks_on_duplicated_unit_refs(self):
        """R3 遇到重图 → BLOCKED（原因码 `unit_ref_frames_duplicated`）。"""
        from core import remake_views
        from core import unit_frame_assets as ufa

        def boom(binds):
            return {"violations": [{"content_sha256": "e" * 64,
                                    "units": ["G1", "G2"], "shots": [1, 2],
                                    "assets": ["x", "y"]}],
                    "shared_same_shot": [], "checked_units": ["G1", "G2"]}

        orig = ufa.check_duplicate_unit_refs
        ufa.check_duplicate_unit_refs = boom
        self.addCleanup(lambda: setattr(ufa, "check_duplicate_unit_refs", orig))
        self.patch_extract()
        with self.assertRaises(remake_views.NodeBlocked) as cm:
            remake_views._body_R3(self._r3_ctx())
        self.assertEqual(cm.exception.code, "unit_ref_frames_duplicated")


class R3UnitBindingsTest(UnitFrameTestBase):
    """⑧ R3 产出的单元绑定彼此不同；单元资产不占 Run 级槽位。"""

    def test_15_r3_produces_distinct_bindings_per_unit(self):
        from core import remake_views
        self._register_run_level()
        self.patch_extract()
        body = remake_views._body_R3(self._r3_ctx())
        ub = body["progress"]["unit_reference_bindings"]
        self.assertEqual(sorted(ub.keys()), ["G1", "G2", "G3"])
        per_unit = {}
        for uid, binds in ub.items():
            self.assertTrue(binds, "单元 %s 应当有自己的绑定" % uid)
            for b in binds:
                self.assertTrue(b["asset_id"].startswith("run%d-%s-" % (self.run.id, uid)),
                                "资产 id 必须带单元标识：%s" % b["asset_id"])
            per_unit[uid] = {b["asset_path"] for b in binds}
        # **不同单元之间**不得共用同一张图（单元内部同帧是允许的，见 test_4）
        uids = sorted(per_unit)
        for i in range(len(uids)):
            for j in range(i + 1, len(uids)):
                self.assertFalse(per_unit[uids[i]] & per_unit[uids[j]],
                                 "单元 %s 与 %s 共用了同一张参考图" % (uids[i], uids[j]))

    def test_16_unit_assets_do_not_occupy_run_level_slot(self):
        """单元级资产**不得**被 Run 级槽位检索捡走（否则又会变成全 Run 共用）。"""
        from core import asset_registry
        from core import remake_views
        self._register_run_level()
        self.patch_extract()
        remake_views._body_R3(self._r3_ctx())
        run_level = asset_registry.by_run_slot(self.run, ["subject", "setting"])
        for slot, a in run_level.items():
            self.assertFalse(asset_registry.unit_of(a),
                             "Run 级槽位不该拿到单元级资产：%s" % a.asset_id)
        unit_assets = asset_registry.by_unit_slot(self.run, "G1", ["subject", "setting"])
        self.assertTrue(unit_assets, "单元级资产应能按 (Run, 单元, 槽位) 查到")
        for a in unit_assets.values():
            self.assertEqual(asset_registry.unit_of(a), "G1")
            self.assertEqual(asset_registry.slot_of(a), "",
                             "单元级资产不占 Run 级 slot")

    def test_17_r3_progress_shows_which_frame_each_unit_used(self):
        """可观测：R3 的 progress 里能看出每个单元用了哪张帧 / 什么时间点 / 依据。"""
        from core import remake_views
        self._register_run_level()
        self.patch_extract()
        body = remake_views._body_R3(self._r3_ctx())
        report = {r["unit"]: r for r in body["progress"]["unit_ref_frames"]}
        self.assertEqual(sorted(report.keys()), ["G1", "G2", "G3"])
        r = report["G1"]
        self.assertTrue(r["candidates"])
        self.assertTrue(r["subject"]["reason"])
        self.assertIn("timestamp_s", r["subject"])
        self.assertTrue(r["subject"]["path"])

    def test_18_unit_asset_registration_is_idempotent(self):
        from core import asset_registry
        from core import remake_views
        self._register_run_level()
        self.patch_extract()
        remake_views._body_R3(self._r3_ctx())
        n1 = asset_registry.by_unit_slot(self.run, "G1", ["subject", "setting"])
        n2 = asset_registry.by_unit_slot(self.run, "G1", ["subject", "setting"])
        self.assertEqual(sorted(n1.keys()), sorted(n2.keys()))
        for slot in n1:
            self.assertEqual(n1[slot].asset_id, n2[slot].asset_id)
            self.assertEqual(n1[slot].content_sha256, n2[slot].content_sha256)


class PlanCarriesUnitBindingsTest(UnitFrameTestBase):
    """plan 的 units[i] 必须带上**自己的**参考图绑定（可复算、可追责）。"""

    def test_20_plan_units_carry_own_reference_bindings(self):
        from core import remake_views
        self._register_run_level()
        self.patch_extract()
        body = remake_views._body_R3(self._r3_ctx())
        ub = body["progress"]["unit_reference_bindings"]
        ctx = self._r3_ctx()
        ctx["defn"] = {}
        ctx["progress"]["R0"] = {"source_sha256": "a" * 64}
        ctx["progress"]["R1"] = {"breakdown_sha256": "b" * 64}
        ctx["progress"]["R2"].update({"constraints_sha256": "c" * 64,
                                      "cost_estimate": {}, "excluded_shots": [],
                                      "infeasible_units": []})
        # plan 的输出目录重定向到临时目录（不污染工作区）
        orig_dir = remake_views._run_dir
        remake_views._run_dir = lambda run: self.tmp / "run"
        self.addCleanup(lambda: setattr(remake_views, "_run_dir", orig_dir))
        units_plan = []
        for u in UNITS:
            u2 = dict(u)
            u2["reference_bindings"] = list(ub.get(u["id"]) or [])
            units_plan.append(u2)
        plan, _path = remake_views._build_plan(
            ctx, units_plan, body["progress"]["reference_bindings"],
            {}, {}, [], {"delivery": {}})
        for u in plan["units"]:
            self.assertTrue(u.get("reference_bindings"),
                            "plan 的单元 %s 必须带自己的参考图绑定" % u.get("id"))
        self.assertEqual(len(plan.get("unit_assets") or []), 6,
                         "plan 必须逐单元登记参考图资产")
        # 不同单元的绑定**不得**指向同一张图
        per_unit = {u["id"]: {b["asset_path"] for b in u["reference_bindings"]}
                    for u in plan["units"]}
        uids = sorted(per_unit)
        for i in range(len(uids)):
            for j in range(i + 1, len(uids)):
                self.assertFalse(per_unit[uids[i]] & per_unit[uids[j]])

    def test_21_cli_builds_per_unit_workflows_from_plan(self):
        """CLI：--plan 里每个单元的绑定 → 每个单元只用自己的图。"""
        import sys
        from pathlib import Path as _P
        root = _P(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "_tools" / "remake"))
        import build_workflow_from_units as bwf

        input_dir = Path(os.environ["COMFYUI_INPUT_DIR"])
        input_dir.mkdir(parents=True, exist_ok=True)
        units = []
        for i, u in enumerate(UNITS):
            fname = "cli-%s.jpg" % u["id"]
            (input_dir / fname).write_bytes(b"\xff\xd8\xff\xe0CLI")
            units.append({**u, "reference_bindings": [
                {"slot": "subject", "filename": fname, "role": "%s 身份" % u["id"]}]})
        plan = {"units": units}
        plan_file = self.tmp / "plan.json"
        plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        units_file = self.tmp / "units.json"
        units_file.write_text(json.dumps({"units": units}, ensure_ascii=False),
                              encoding="utf-8")
        outdir = self.tmp / "wf"
        old = sys.argv
        sys.argv = ["build_workflow_from_units", "--plan", str(plan_file),
                    "--units", str(units_file),
                    "--constraints", str(ROOT / "config" / "constraints.yaml"),
                    "-o", str(outdir)]
        self.addCleanup(lambda: setattr(sys, "argv", old))
        rc = bwf.main()
        self.assertEqual(rc, 0)
        for u in UNITS:
            wf = json.loads((outdir / ("%s.json" % u["id"].lower())).read_text(encoding="utf-8"))
            loaders = [n for n in wf["nodes"] if n.get("type") == "LoadImage"]
            self.assertEqual(len(loaders), 1)
            self.assertEqual(loaders[0]["widgets_values"][0], "cli-%s.jpg" % u["id"])


class RealFfmpegExtractionTest(UnitFrameTestBase):
    """真跑一次 ffmpeg（证明抽帧链路本身可用；缺 ffmpeg 则跳过）。"""

    def test_19_real_ffmpeg_extracts_a_frame(self):
        exe = shutil.which("ffmpeg")
        if not exe:
            self.skipTest("本机无 ffmpeg")
        vid = self.tmp / "real.mp4"
        rc = subprocess.run([exe, "-v", "error", "-y", "-f", "lavfi",
                             "-i", "testsrc=duration=2:size=64x48:rate=10",
                             "-pix_fmt", "yuv420p", str(vid)],
                            capture_output=True, timeout=120)
        if rc.returncode != 0 or not vid.is_file():
            self.skipTest("ffmpeg 无法造测试视频")
        from core import unit_frame_assets as ufa
        dst = self.tmp / "out" / "f.jpg"
        res = ufa.extract_frame(vid, 1.0, dst)
        self.assertTrue(res["ok"], res.get("detail"))
        self.assertTrue(dst.is_file())
        self.assertGreater(dst.stat().st_size, 0)
        # 幂等：再抽一次 → 复用
        res2 = ufa.extract_frame(vid, 1.0, dst)
        self.assertTrue(res2["reused"])
