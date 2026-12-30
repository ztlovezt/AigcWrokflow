"""Local frames cap + N6 ref-frame assets (2026-11-28, 落实清单 ①②).

INCIDENT: R2 segmented units purely by the model's *training* range
(124–362 frames) and never looked at VRAM.  On this machine (RTX 2080 Ti
11GB) a 294-frame unit made ComfyUI hang for 50 minutes (zero CPU delta,
/interrupt returned 200 but did nothing) and had to be restarted.  The two
limits are NOT the same: training max = what the model can learn; local max
= what this GPU can actually run.

② INCIDENT: Run#118's reference images were zaotao_ref_face/body.png (a
different film) because the asset table only had P2 leftovers and R3 fell
back to "any asset with the same slot".  Prompt said "grey-haired boy /
stone corridor", the images were "blonde woman / white roses".

This file locks:
  A. local_frames_cap: probe-measured anchor → cap; expired probe →
     conservative fallback (never stale VRAM); no measured run → fallback;
     manual override wins; cap never exceeds the training max.
  B. segment_units: units above the local cap are split further or become
     infeasible with code `unit_above_local_frames_max`; layout homogeneity
     is never violated; every unit carries `frames` + `local_frames_max`.
  C. ref_frame_assets: aweme_id parsed from source_path; deterministic frame
     pick; idempotent registration; never registers another video's frames.
  D. R3: auto-registers N6 frames when the slot has no asset; blocks with
     `asset_slot_unbound` (outer code) when nothing is available; never
     falls back to another Run's / another video's asset.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

from django.test import TestCase

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "_tools" / "remake"


def _load_cs():
    """Load constraint_solver.py by file path (not a package)."""
    if "cs_under_test" in sys.modules:
        return sys.modules["cs_under_test"]
    spec = importlib.util.spec_from_file_location("cs_under_test",
                                                  TOOLS / "constraint_solver.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cs_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


def _constraints(**local_over):
    local = {
        "probe_source": "out/capability_probe.json",
        "probe_ttl_days": 7,
        "hardware": {"vram_mb_min": 8000, "ram_gb_min": 32},
        "sample_frames_max": None,
        "sample_frames_max_fallback": 124,
        "sample_frames_max_basis": {
            "anchor_frames": 158, "anchor_vram_mb": 11264,
            "scaling": "sqrt", "safety_ratio": 1.0,
        },
    }
    local.update(local_over)
    return {
        "model_caps": [{
            "id": "minimax-h3",
            "capabilities": {
                "frame_grid": {"step": 17, "offset": 5, "fps": 24},
                "duration_s": {"min": 5.17, "max": 15.08},
            },
        }],
        "delivery": {"engine": "minimax-h3", "fps": 24},
        "local": local,
    }


def _probe(vram=11264, measured=(141, 209), age_days=0):
    from datetime import datetime, timedelta, timezone
    probed = (datetime.now(timezone.utc) - timedelta(days=age_days)).isoformat()
    return {
        "probed_at": probed,
        "hardware": {"gpu": "RTX 2080 Ti", "vram_mb": vram, "compute_cap": "7.5"},
        "measured_timings": [
            {"prompt_id": "p%d" % i, "seconds": 100.0 * (i + 1),
             "status": "success",
             "params": {"MiniMaxH3ReferenceToVideo": {"length": n}}}
            for i, n in enumerate(measured)
        ],
    }


class LocalFramesCapTest(TestCase):
    """A. 显存 → 帧上限换算（fail-closed，可复算）。"""

    def test_fresh_probe_uses_measured_anchor(self):
        cs = _load_cs()
        cap = cs.local_frames_cap(_constraints(), _probe(measured=(141, 209)))
        self.assertEqual(cap["source"], "probe_measured")
        self.assertEqual(cap["frames_max"], 209)          # max(measured)
        self.assertEqual(cap["probe_state"], "ok")
        self.assertEqual(cap["vram_mb"], 11264)

    def test_cap_never_exceeds_training_max(self):
        cs = _load_cs()
        cap = cs.local_frames_cap(_constraints(), _probe(measured=(500, 900)))
        self.assertEqual(cap["frames_max"], 362)          # train_max

    def test_expired_probe_falls_back_conservatively(self):
        cs = _load_cs()
        cap = cs.local_frames_cap(_constraints(), _probe(age_days=9))
        self.assertEqual(cap["source"], "fallback_conservative")
        self.assertEqual(cap["frames_max"], 124)          # fallback
        self.assertEqual(cap["reason_code"], "local_probe_expired")
        # 不得用陈旧显存放宽上限
        self.assertNotEqual(cap["frames_max"], 209)

    def test_missing_probe_falls_back(self):
        cs = _load_cs()
        # probe=None 的语义是「从磁盘加载」——测试要传**过期**的 probe
        cap = cs.local_frames_cap(_constraints(), _probe(age_days=30))
        self.assertEqual(cap["source"], "fallback_conservative")
        self.assertLessEqual(cap["frames_max"], 124)

    def test_no_measured_run_falls_back(self):
        cs = _load_cs()
        # basis 里**没有**声明锚点、probe 又无实测 → 才回落
        c = _constraints()
        c["local"]["sample_frames_max_basis"] = {"scaling": "sqrt",
                                                 "safety_ratio": 1.0}
        cap = cs.local_frames_cap(c, _probe(measured=()))
        self.assertEqual(cap["source"], "fallback_conservative")
        self.assertEqual(cap["reason_code"], "local_probe_no_measured_run")

    def test_manual_override_wins_and_is_capped(self):
        cs = _load_cs()
        cap = cs.local_frames_cap(_constraints(sample_frames_max=180),
                                  _probe(measured=(209,)))
        self.assertEqual(cap["source"], "constraints_override")
        self.assertEqual(cap["frames_max"], 180)
        cap2 = cs.local_frames_cap(_constraints(sample_frames_max=999),
                                   _probe(measured=(209,)))
        self.assertEqual(cap2["frames_max"], 362)         # 封顶训练上限

    def test_smaller_vram_scales_down(self):
        cs = _load_cs()
        cap = cs.local_frames_cap(
            _constraints(),
            _probe(vram=5632, measured=(209,)))            # 半显存
        # sqrt scaling: 209 × sqrt(0.5) ≈ 147
        self.assertEqual(cap["frames_max"], int(209 * (5632 / 11264) ** 0.5))


class SegmentUnitsRespectsLocalCapTest(TestCase):
    """B. 单元划分必须服从本机帧上限。"""

    def _breakdown(self, shots):
        """构造最小 breakdown：每镜 duration 秒、版式 single。"""
        out = []
        t = 0.0
        for i, dur in enumerate(shots, 1):
            out.append({
                "id": "shot_%03d" % i, "index": i,
                "start": t, "end": t + dur, "duration": dur,
                "vlm": {"description": "a single view of a person"},
            })
            t += dur
        return {"shots": out}

    def test_over_cap_block_is_split(self):
        cs = _load_cs()
        # 3 镜 × 6s ≈ 144 帧/镜 → 单块 3 镜 = 432 帧 > 209 → 必须切开
        bd = self._breakdown([6.0, 6.0, 6.0])
        units = cs.segment_units(bd, _constraints())
        self.assertGreater(len(units), 1, "超限块必须被切开")
        cap = cs.local_frames_cap(_constraints(), _probe(measured=(209,)))
        for u in units:
            self.assertLessEqual(u["frames"], cap["frames_max"],
                                 "单元 %s 帧数 %s 超上限" % (u["id"], u["frames"]))

    def test_single_shot_over_cap_is_infeasible(self):
        cs = _load_cs()
        # 单镜 20s = 480 帧 > 209，且无法再切 → 无解单元
        bd = self._breakdown([20.0])
        units = cs.segment_units(bd, _constraints())
        self.assertEqual(len(units), 1)
        u = units[0]
        self.assertTrue(u.get("infeasible"), "单镜超限必须标无解")
        codes = [r.get("code") for r in (u.get("infeasible_reasons") or [])]
        self.assertIn("unit_above_local_frames_max", codes)

    def test_units_carry_cap_for_recompute(self):
        cs = _load_cs()
        bd = self._breakdown([6.0, 6.0])
        units = cs.segment_units(bd, _constraints())
        for u in units:
            self.assertIn("frames", u)
            self.assertIn("local_frames_max", u)

    def test_layout_homogeneity_still_enforced(self):
        cs = _load_cs()
        # 两镜版式不同（single vs triptych）→ 不得合并
        bd = {"shots": [
            {"id": "shot_001", "index": 1, "start": 0.0, "end": 6.0,
             "duration": 6.0, "vlm": {"description": "a single view"}},
            {"id": "shot_002", "index": 2, "start": 6.0, "end": 12.0,
             "duration": 6.0,
             "vlm": {"description": "a three-panel triptych layout"}},
        ]}
        units = cs.segment_units(bd, _constraints())
        for u in units:
            self.assertTrue(u.get("layout_homogeneous", True),
                            "版式同质是硬约束，不得跨版式合并")


class RefFrameAssetsTest(TestCase):
    """C. N6 抽帧 → 资产登记（来源 A）。"""

    def setUp(self):
        from core.models import Run
        self.run = Run.objects.create(
            pipeline_key="remake.h3.local_to_api.v1",
            params={"source_path": "output/media/dy/7694187934047636736/video.mp4",
                    "material_class": "public"})

    def test_aweme_id_from_source_path(self):
        from core import ref_frame_assets
        self.assertEqual(ref_frame_assets.aweme_id_of(self.run),
                         "7694187934047636736")

    def test_aweme_id_unknown_does_not_guess(self):
        from core import ref_frame_assets
        from core.models import Run
        r2 = Run.objects.create(pipeline_key="remake.h3.local_to_api.v1",
                                params={"source_path": "downloads/xxx.mp4"})
        with self.assertRaises(ref_frame_assets.RefFrameError) as cm:
            ref_frame_assets.ensure_asset(r2, slot="subject",
                                          asset_type="character")
        self.assertEqual(cm.exception.code, "ref_frame_aweme_unknown")

    def test_deterministic_pick(self):
        from core import ref_frame_assets
        # 帧时间码必须与 breakdown 的镜次对齐（_shot_at 按 start/end 匹配）
        frames = [{"path": "a.jpg", "name": "a.jpg", "sec": 1.0},
                  {"path": "b.jpg", "name": "b.jpg", "sec": 3.0},
                  {"path": "c.jpg", "name": "c.jpg", "sec": 4.0}]
        bd = {"shots": [{"index": 1, "start": 0.0, "end": 5.0,
                         "faces": 0.8,
                         "aspects": {"framing": {"measured": {
                             "subject": "face", "shot_size": "close-up",
                             "area": 0.4}}},
                         "features": {"edge_density": 0.1}}]}
        p1 = ref_frame_assets.pick_frame("subject", frames, bd)
        p2 = ref_frame_assets.pick_frame("subject", frames, bd)
        self.assertEqual(p1["path"], p2["path"], "选帧必须确定性（不随机）")
        self.assertTrue(p1.get("reason"), "必须给出取帧依据")

    def test_idempotent_registration(self):
        from core import ref_frame_assets
        from core.models import Asset
        bd = {"shots": [{"index": 1, "start": 0.0, "end": 5.0,
                         "vlm": {"description": "a person"}}]}
        try:
            r1 = ref_frame_assets.ensure_asset(
                self.run, slot="subject", asset_type="character", breakdown=bd)
        except ref_frame_assets.RefFrameError:
            self.skipTest("工作区无该 aweme_id 的 N6 抽帧")
        n1 = Asset.objects.filter(run=self.run).count()
        r2 = ref_frame_assets.ensure_asset(
            self.run, slot="subject", asset_type="character", breakdown=bd)
        n2 = Asset.objects.filter(run=self.run).count()
        self.assertEqual(n1, n2, "重复调用不得重复登记")
        self.assertEqual(r1["asset"].asset_id, r2["asset"].asset_id)

    def test_never_registers_another_videos_frames(self):
        from core import ref_frame_assets
        from core.models import Run
        # 另一个 aweme_id 的 Run：不得拿到 7694187934047636736 的帧
        r2 = Run.objects.create(
            pipeline_key="remake.h3.local_to_api.v1",
            params={"source_path": "output/media/dy/9999999999999999999/video.mp4"})
        with self.assertRaises(ref_frame_assets.RefFrameError):
            ref_frame_assets.ensure_asset(r2, slot="subject",
                                          asset_type="character")


class R3AutoFrameBindingTest(TestCase):
    """D. R3：无资产时自动取 N6 帧；取不到就阻断；不跨 Run 回落。"""

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.params = {
            "source_path": "output/media/dy/7694187934047636736/video.mp4",
            "breakdown_path": "out/runs/run-118/decompose/breakdown.json",
            "material_class": "public",
        }

    def _create(self):
        resp = self.client.post("/api/runs/remake/create",
                                {"pipeline_key": "remake.h3.local_to_api.v1",
                                 "params": self.params}, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data["run"]["id"]

    def _walk_to_r2(self, run_id):
        for node in ("R0", "R1"):
            resp = self.client.post(
                "/api/runs/%d/remake/nodes/%s/start" % (run_id, node),
                {}, format="json")
            self.assertEqual(resp.status_code, 200, resp.data)
        st = self.client.get("/api/runs/%d/remake/status" % run_id).data
        n1 = [n for n in st["nodes"] if n["node_key"] == "R1"][0]
        if n1["status"] == "AWAIT_HUMAN":
            d = self.client.post("/api/decisions", {
                "gate": "N1", "target_type": "breakdown",
                "target_hash": n1["gate_target_hash"], "verdict": "approve",
                "reason": "x", "operator": "t",
                "review_evidence": {"frames_sampled": [{"t": 0.3, "sha256": "a" * 64}],
                                    "shots_viewed": [1], "duration_s": 5,
                                    "diff_notes": "x"}}, format="json")
            self.assertEqual(d.status_code, 201, d.data)
        resp = self.client.post(
            "/api/runs/%d/remake/nodes/R2/start" % run_id, {}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        # R2 停在 N2 闸门 → 批准后才能到 R3
        st = self.client.get("/api/runs/%d/remake/status" % run_id).data
        n2 = [n for n in st["nodes"] if n["node_key"] == "R2"][0]
        if n2["status"] == "AWAIT_HUMAN":
            d = self.client.post("/api/decisions", {
                "gate": "N2", "target_type": "plan",
                "target_hash": n2["gate_target_hash"], "verdict": "approve",
                "reason": "x", "operator": "t",
                "review_evidence": {"reviewed_objects": [{"kind": "unit", "id": "G1"}],
                                    "diff_notes": "x"}}, format="json")
            self.assertEqual(d.status_code, 201, d.data)

    def test_r3_auto_registers_n6_frames(self):
        from core.models import Asset
        run_id = self._create()
        self._walk_to_r2(run_id)
        resp = self.client.post(
            "/api/runs/%d/remake/nodes/R3/start" % run_id, {}, format="json")
        if resp.status_code == 409 and resp.data.get("reason_code") == "asset_slot_unbound":
            self.skipTest("工作区无该 aweme_id 的 N6 抽帧（环境缺素材）")
        self.assertEqual(resp.status_code, 200, resp.data)
        st = self.client.get("/api/runs/%d/remake/status" % run_id).data
        r3 = [n for n in st["nodes"] if n["node_key"] == "R3"][0]
        self.assertEqual(r3["status"], "DONE")
        bindings = r3["reference_bindings"]
        self.assertTrue(bindings)
        for b in bindings:
            # 绑定必须是本 Run 的 ref_frames 资产，路径含本 aweme_id
            asset = Asset.objects.get(asset_id=b["asset_id"])
            self.assertEqual(asset.origin, "ref_frames")
            self.assertEqual(asset.run_id, run_id)
            self.assertIn("dy-7694187934047636736", asset.path)
            self.assertNotIn("zaotao", asset.path.lower())

    def test_r3_never_binds_other_runs_asset(self):
        from core.models import Asset, Run
        # 另一个 Run 登记了同槽位资产 → 本 Run 不得绑它
        other = Run.objects.create(
            pipeline_key="remake.h3.local_to_api.v1",
            params={"source_path": "output/media/dy/1111111111111111111/v.mp4"})
        # Asset.origin 是 property（读 source["origin"]）——创建时写进 source
        Asset.objects.create(
            asset_id="OTHER-SUBJ", asset_type="character",
            path="out/rea_video_zaotao/remake/refs/G1_shot001_0.30.jpg",
            run=other,
            source={"origin": "ref_frames", "slot": "subject"},
            moderation={"result": "pass"},
            content_sha256="a" * 64)
        run_id = self._create()
        self._walk_to_r2(run_id)
        resp = self.client.post(
            "/api/runs/%d/remake/nodes/R3/start" % run_id, {}, format="json")
        if resp.status_code == 200:
            st = self.client.get("/api/runs/%d/remake/status" % run_id).data
            r3 = [n for n in st["nodes"] if n["node_key"] == "R3"][0]
            for b in r3["reference_bindings"]:
                self.assertNotEqual(b["asset_id"], "OTHER-SUBJ",
                                    "不得绑别的 Run 的资产")
        else:
            # 阻断也合法（本 Run 无帧可取）——但绝不能绑 OTHER-SUBJ
            self.assertEqual(resp.data.get("reason_code"), "asset_slot_unbound")
