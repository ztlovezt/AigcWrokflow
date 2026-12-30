"""同源视频拆解复用（2026-12-01）。

**背景（真实事故）**：建 Run 时 `params.breakdown_path` 为空 → 编排无条件触发
一次全量拆解；同一个 32 分钟视频被反复发起 18 次 → 18 次并发拆解 → CPU 100%、
内存 +10GB、机器持续升温。

本文件锁住：
  ① 同一源视频（**内容 sha256** 相同，路径可以不同）已有成功拆解 → 复用；
  ② 没有可复用产物 → 不复用（照常拆解）；
  ③ 复用**不改**原 Run 的任何东西（产物不可变，只读引用）；
  ④ 复用判据严格：拆解文件不存在 / 不是 JSON / 没有镜次 → **一律不复用**；
  ⑤ 复用后 `remake_create` 的 params 里带上 `breakdown_path` → 编排会跳过拆解。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from django.test import TestCase

from core import remake_views
from core.models import Run


class BreakdownReuseTest(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t5_reuse_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "video.mp4"
        self.src.write_bytes(b"fake-mp4-bytes-for-sha")
        self.sha = hashlib.sha256(self.src.read_bytes()).hexdigest()
        # 同内容、**不同路径**的另一个文件（复用应按内容而不是路径）
        self.src2 = self.tmp / "copy-of-video.mp4"
        self.src2.write_bytes(self.src.read_bytes())

    def _make_run(self, *, source, breakdown=None, shots=True, write_file=True):
        params = {"source_path": source, "material_class": "public"}
        if breakdown:
            params["breakdown_path"] = breakdown
        r = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params=params,
                              pipeline_key=remake_views.R_CHAIN_KEY,
                              pipeline_version=1, definition_snapshot={})
        if breakdown and write_file:
            bp = Path(breakdown)
            bp.parent.mkdir(parents=True, exist_ok=True)
            bp.write_text(json.dumps(
                {"shots": ([{"index": 1, "start": 0, "end": 1}] if shots else [])},
                ensure_ascii=False), encoding="utf-8")
        return r

    def test_reuses_same_content_existing_breakdown(self):
        """① 同内容（不同路径）已有成功拆解 → 复用。"""
        bd = self.tmp / "bd.json"
        r = self._make_run(source=str(self.src), breakdown=str(bd))
        res = remake_views._reuse_existing_breakdown({"source_path": str(self.src2)})
        self.assertIsNotNone(res, "同内容不同路径也应复用")
        self.assertEqual(res["run_id"], r.id)

    def test_no_reuse_when_nothing_exists(self):
        """② 没有可复用产物 → 不复用。"""
        self.assertIsNone(remake_views._reuse_existing_breakdown(
            {"source_path": str(self.src)}))

    def test_reuse_does_not_mutate_source_run(self):
        """③ 复用不改原 Run（产物不可变，只读引用）。"""
        bd = self.tmp / "bd.json"
        r = self._make_run(source=str(self.src), breakdown=str(bd))
        before = dict(r.params)
        remake_views._reuse_existing_breakdown({"source_path": str(self.src)})
        r.refresh_from_db()
        self.assertEqual(r.params, before, "复用不得改动来源 Run 的 params")

    def test_broken_breakdown_is_not_reused(self):
        """④ 拆解文件缺失 / 不是 JSON / 没有镜次 → 一律不复用。"""
        # (a) 文件根本不存在（不写盘）
        self._make_run(source=str(self.src),
                      breakdown=str(self.tmp / "missing.json"), write_file=False)
        self.assertIsNone(remake_views._reuse_existing_breakdown(
            {"source_path": str(self.src)}))

        # (b) 不是 JSON
        bad = self.tmp / "bad.json"
        bad.write_text("not-json", encoding="utf-8")
        self._make_run(source=str(self.src), breakdown=str(bad), write_file=False)
        self.assertIsNone(remake_views._reuse_existing_breakdown(
            {"source_path": str(self.src)}))

        # (c) 没有镜次
        empty = self.tmp / "empty.json"
        empty.write_text(json.dumps({"shots": []}), encoding="utf-8")
        self._make_run(source=str(self.src), breakdown=str(empty), write_file=False)
        self.assertIsNone(remake_views._reuse_existing_breakdown(
            {"source_path": str(self.src)}))

    def test_create_fills_breakdown_path_when_reusable(self):
        """⑤ 建 Run 时复用 → params.breakdown_path 被回填（编排据此跳过拆解）。"""
        from rest_framework.test import APIClient
        bd = self.tmp / "bd.json"
        src_run = self._make_run(source=str(self.src), breakdown=str(bd))
        client = APIClient()
        resp = client.post("/api/runs/remake/create",
                           {"pipeline_key": remake_views.R_CHAIN_KEY,
                            "params": {"source_path": str(self.src),
                                       "material_class": "public"}},
                           format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        run_id = resp.data["run"]["id"]
        run = Run.objects.get(pk=run_id)
        self.assertEqual(run.params.get("breakdown_path"), str(bd))
        self.assertEqual(run.params.get("breakdown_reused_from_run"), src_run.id)

    def test_create_without_reuse_keeps_breakdown_empty(self):
        """没有可复用 → params.breakdown_path 仍为空（照常触发拆解）。"""
        from rest_framework.test import APIClient
        client = APIClient()
        resp = client.post("/api/runs/remake/create",
                           {"pipeline_key": remake_views.R_CHAIN_KEY,
                            "params": {"source_path": str(self.src),
                                       "material_class": "public"}},
                           format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        run = Run.objects.get(pk=resp.data["run"]["id"])
        self.assertFalse(run.params.get("breakdown_path"))
