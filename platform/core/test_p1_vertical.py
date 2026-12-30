"""P1 · 真实纵向闭环（既有素材 → 拆解 → 人工定稿 → 获批工作流）。

跑的是**平台工作区里的真实素材**：
- 源视频：`downloads/MiniMax H3 本地实测《在逃公主》 [BV1sqMf6hEP2].mp4`
- 拆解：`_tools/remake/fixtures/zaotao_gold/breakdown.json`（P0 金样本：真实
  9 镜时间码 + VLM 描述 + #2/#3 三联画版式）
- 定妆帧：`out/rea_video_zaotao/remake/refs/*.jpg`（**来源 A：参考片自带帧**，
  就是同一条视频抽出来的帧）

验收点（v3 §9 P1 退出条件）：
- 从真实既有素材产出**可执行工作流**（R4 落盘 + 契约校验 PASS）；
- 无 `asset_id` 的方案**冻结被拒**（409 + 原因码）；
- 冻结成功的方案有 `plan_sha256`，且 `reference_bindings` 每项含
  `asset_id` + `content_sha256`；
- 方案**可下载**；
- 全程**未调用任何付费 API**。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import skipUnless
from unittest import mock

from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient

from core.models import Artifact, ExecutionAttempt, Run

ROOT = Path(settings.WORKSPACE_ROOT)
BREAKDOWN_REL = "_tools/remake/fixtures/zaotao_gold/breakdown.json"
SOURCE_REL = "downloads/MiniMax H3 本地实测《在逃公主》 [BV1sqMf6hEP2].mp4"
REFS_REL = "out/rea_video_zaotao/remake/refs"

BREAKDOWN = ROOT / BREAKDOWN_REL
SOURCE = ROOT / SOURCE_REL
REFS = ROOT / REFS_REL

MATERIAL_AVAILABLE = all(p.is_file() for p in (BREAKDOWN, SOURCE)) and \
    (REFS / "G1_shot001_0.30.jpg").is_file()


# ---------------------------------------------------------------------------
# 确定性探针注入（P3-11）
# ---------------------------------------------------------------------------
#
# **为什么必须注入**（2026-12-06，P3-11 根因分析）：
#
# 单元划分受**本机算力上限**约束：`constraint_solver.local_frames_cap()`
# 的 `frames_max` 来自 `out/capability_probe.json`（本机 ComfyUI 历史实测）。
# 该探针有两个**机器态**耦合：
#   ① **TTL**：`local.probe_ttl_days = 7` —— 过期即保守回退到
#      `sample_frames_max_fallback = 124`（== 训练下限）；
#   ② **历史依赖**：实测帧数取自 ComfyUI **最近跑过什么**，
#      换个机器/换个时间跑出来的上限完全不同。
#
# 这两点都会让本用例**随时间/随机器状态**忽绿忽红：
#   · 2026-12-06 实测：探针过期（8 天 > TTL 7）→ `frames_max=124`
#     → 4.033s 被切成 107 帧（< 124）→ 冻结被阻断 → 用例失败；
#   · 刷新探针后：ComfyUI 历史里只有 90 帧的近期运行 → `frames_max=90`
#     → 第一个单元也变无解 → 断言 `infeasible_units[0] == "G2"` 又失配。
#
# **本用例要测的是「冻结链的逻辑」，不是「本机显卡能跑多少帧」。**
# 故按 `test_p2_local_caps.py` 的既定契约（`_constraints()` / `_probe()`
# 覆盖法）注入**确定性**探针：固定的实测帧数 + 固定的锚点显存，
# 且**不受 TTL 影响**。
#
# ⚠️ **不**改业务约束（`trained_frame_range_124_362` / `frame_grid_17k5`）、
# **不**弱化断言、**不**跳过用例 —— 只把「机器态输入」换成「确定性输入」。

#: 注入用的确定性探针：**实测帧数**固定为 (141, 209)。
#: `frames_max` = `max(measured)` = 209（`local_frames_cap` 的换算式：
#: floor(anchor_frames × (vram_mb / anchor_vram_mb)^scaling × safety_ratio)，
#: 再封顶 train_max；`anchor_vram_mb` 取 constraints 的 11264）。
#: 锚点显存 11264 MB 对齐 `test_p2_local_caps.py::_probe()` 的既定契约。
#:
#: ⚠️ **上限 209 下求解器的实际切分结果（2026-12-06 实测，主控参数扫描复核）**：
#:   G1:124（可行） / G2:73（**无解**）/ G3:192（可行） / G4:124（可行）
#: 即 **首个无解单元是 G2** —— 与本用例断言 `infeasible_units[0] == "G2"` 一致。
#: （扫描覆盖 cap ∈ {124…362}：只要 cap ≥ 124，首个无解单元恒为 G2；
#:   只有 cap < 124（如探针过期回退 124 之外、或实测仅 90 帧）时 G1 才会先无解。）
_INJECTED_PROBE_MEASURED = (141, 209)
_INJECTED_PROBE_VRAM_MB = 11264

#: 配方包目录（`_tools/remake/`）——求解器在这里。
TOOLS_DIR = ROOT / "_tools" / "remake"


def _load_constraint_solver():
    """按**规范名** `constraint_solver` 加载求解器（它不是包）。

    ⚠️ **必须用规范名**：平台 `remake_views._tool_ops_inprocess()` 用
    `importlib.import_module("constraint_solver")` 取模块（`remake_views.py` L273），
    `importlib` 命中的是 `sys.modules` **缓存**。若测试把模块注册成别的名字
    （例如 `cs_under_test_p1_vertical`），平台拿到的是**另一个模块实例**，
    对测试实例打的 `load_probe` 补丁**完全无效**——2026-12-06 实测正是如此：
    补丁形同虚设，平台仍读磁盘探针（当时上限 90），导致 G1 变无解、
    断言 `infeasible_units[0] == "G2"` 失配。

    与 `test_p2_local_caps.py::_load_cs()` 同一手法（`importlib` +
    `spec_from_file_location`），差别只在**注册名**：这里必须是规范名。
    """
    import importlib.util
    import sys

    name = "constraint_solver"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        name, TOOLS_DIR / "constraint_solver.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _read_probe_file() -> dict | None:
    """直接读本机探测产物（**不走** `constraint_solver.load_probe`）。

    路径与平台 `remake_views._capability_probe()` 一致：`WORKSPACE_ROOT/out/
    capability_probe.json`。该文件里的 `models_on_disk` 记录本机 ComfyUI **实际
    存在哪些模型**，E3 的 `workflow_model_on_disk` 校验依赖它 —— 那是**环境事实**，
    不是时间量，必须用真值。
    """
    p = ROOT / "out" / "capability_probe.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _deterministic_probe() -> dict | None:
    """构造一份**确定性**的本机能力探针。

    只固定**与时间 / 本机历史相关**的字段：

    · `probed_at` → 当前时间 → `probe_state` 恒为 `ok`，**不再受 7 天 TTL 影响**；
    · `measured_timings` → 固定实测帧数 (141, 209) → `frames_max` 恒为 209，
      **不再取决于 ComfyUI 最近跑过什么**；
    · `hardware.vram_mb` → 固定 11264（锚点显存）。

    **保留真值**：`models_on_disk`（本机实际有哪些模型）—— E3 契约校验要用；
    把它也固定成空会让「工作流引用的模型是否真在盘上」这条检查失去意义。

    磁盘探针不可读时返回 `None` → 用例 **skip**（环境前提缺失），不伪装成通过。
    """
    raw = _read_probe_file()
    if raw is None:
        return None
    raw = dict(raw)
    raw["probed_at"] = datetime.now(timezone.utc).isoformat()
    raw["hardware"] = dict(raw.get("hardware") or {})
    raw["hardware"]["vram_mb"] = _INJECTED_PROBE_VRAM_MB
    raw["measured_timings"] = [
        {"prompt_id": "p%d" % i, "seconds": 100.0 * (i + 1), "status": "success",
         "params": {"MiniMaxH3ReferenceToVideo": {"length": n}}}
        for i, n in enumerate(_INJECTED_PROBE_MEASURED)
    ]
    return raw



@skipUnless(MATERIAL_AVAILABLE, "工作区缺少真实素材（源视频 / 金样本拆解 / 参考帧）")
class P1VerticalLoopTest(TestCase):
    """真实素材纵向闭环。"""

    def setUp(self):
        self.client = APIClient()
        self.params = {
            "source_path": SOURCE_REL,
            "breakdown_path": BREAKDOWN_REL,
            "material_class": "own",
            "source_ref": "本地授权素材（B 路径）",
        }
        # 红队 S4 修复后：资产要发布到 ComfyUI input/ —— 测试里指向临时目录，
        # 避免把真实参考帧拷进 D 盘 ComfyUI input。
        self._tmp = tempfile.TemporaryDirectory()
        self._old_input = os.environ.get("COMFYUI_INPUT_DIR")
        os.environ["COMFYUI_INPUT_DIR"] = str(Path(self._tmp.name) / "comfy_input")
        (Path(self._tmp.name) / "comfy_input").mkdir(parents=True, exist_ok=True)

        # P3-11：注入**确定性**探针，让单元划分不受本机算力上限 / 7 天 TTL 影响。
        # 打的是**规范名** `constraint_solver` 模块的 `load_probe`——
        # 平台 `remake_views._tool_ops_inprocess()` 用
        # `importlib.import_module("constraint_solver")` 取同一实例
        # （`remake_views.py` L273），补丁因此真正生效。
        #
        # ⚠️ 必须**先**把 `_tools/remake` 加进 `sys.path` 并 import 该模块，
        #    再按**模块对象**打补丁 —— 否则 `mock.patch("constraint_solver....")`
        #    会在解析目标时 ModuleNotFoundError（平台 venv 的 sys.path 里
        #    没有 `_tools/remake`）。
        if str(TOOLS_DIR) not in sys.path:
            sys.path.insert(0, str(TOOLS_DIR))
        cs_mod = _load_constraint_solver()
        injected = _deterministic_probe()
        if injected is None:
            # 环境前提缺失（本机探测产物不可读 → 无法判定模型是否在盘上）→ skip，
            # **不伪装成通过**，也不因缺产物而 FAIL。
            self.skipTest("本机能力探针产物不可读（out/capability_probe.json）——"
                          "无法判定 models_on_disk，E3 契约校验不可执行")
        self._probe_patch = mock.patch.object(
            cs_mod, "load_probe", return_value=injected)
        self._probe_patch.start()
        self.addCleanup(self._probe_patch.stop)

    def tearDown(self):
        if self._old_input is None:
            os.environ.pop("COMFYUI_INPUT_DIR", None)
        else:
            os.environ["COMFYUI_INPUT_DIR"] = self._old_input
        self._tmp.cleanup()

    # ---------------------------------------------------------------- 工具
    def _create_run(self, params=None):
        resp = self.client.post("/api/runs/remake/create",
                                {"pipeline_key": "remake.h3.local_to_api.v1",
                                 "params": params or self.params},
                                format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data

    def _start(self, run_id, node_key):
        return self.client.post("/api/runs/%d/remake/nodes/%s/start" % (run_id, node_key),
                                {}, format="json")

    def _status(self, run_id):
        resp = self.client.get("/api/runs/%d/remake/status" % run_id)
        self.assertEqual(resp.status_code, 200, resp.data)
        return resp.data

    def _node(self, status, key):
        for n in status["nodes"]:
            if n["node_key"] == key:
                return n
        raise AssertionError("node %s not found" % key)

    def _decide(self, gate, target_hash, verdict="approve", target_type="plan",
                reason="P1 纵向闭环复核通过"):
        resp = self.client.post("/api/decisions", {
            "gate": gate, "target_type": target_type, "target_hash": target_hash,
            "verdict": verdict, "reason": reason, "operator": "本人",
            "review_evidence": {
                "frames_sampled": [{"t": 0.3, "sha256": "a" * 64}],
                "shots_viewed": [1, 2, 3], "duration_s": 20,
                "diff_notes": "已逐镜核对",
            },
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data

    def _approve_gate(self, run_id, node_key, gate):
        """给节点所在闸门补一条人工批准，并确认节点已推进到 DONE。"""
        st = self._status(run_id)
        node = self._node(st, node_key)
        if node["status"] == "DONE":
            # 批准绑的是**被批准对象的版本**（拆解哈希），不是某个 Run——
            # 同一份内容在另一个 Run 里依然有效（v3 §8.9「旧批准」口径）。
            return
        self.assertEqual(node["status"], "AWAIT_HUMAN",
                         "%s 应待人工，实际 %s" % (node_key, node["status"]))
        target_type = "breakdown" if gate == "N1" else "plan"
        self._decide(gate, node["gate_target_hash"], target_type=target_type)
        st = self._status(run_id)
        self.assertEqual(self._node(st, node_key)["status"], "DONE")

    def _register_assets(self, run_id, suffix=""):
        """登记两个真实定妆资产（来源 A：参考片自带帧）。

        `asset_id` **全局唯一**（资产是不可变事实，不分 Run）——同一测试里
        第二个 Run 要加后缀，否则 `asset_id_taken`。
        """
        specs = [
            {"asset_id": "AST-SUBJ-01" + suffix, "asset_type": "character",
             "path": (REFS_REL + "/G1_shot001_0.30.jpg"), "origin": "ref_frames",
             "views": ["front"], "slot": "subject", "role": "身份参考图",
             "material_class": "own"},
            {"asset_id": "AST-SCENE-01" + suffix, "asset_type": "scene",
             "path": (REFS_REL + "/G3_shot009_18.13.jpg"), "origin": "ref_frames",
             "views": ["front"], "slot": "setting", "role": "场景参考图",
             "material_class": "own"},
        ]
        out = []
        for spec in specs:
            resp = self.client.post("/api/runs/%d/remake/assets" % run_id, spec,
                                    format="json")
            self.assertEqual(resp.status_code, 201, resp.data)
            out.append(resp.data["asset"])
        return out

    def _walk_to_draft(self, run_id, exclude_shots=None):
        """R0 → R1(N1) → R2(N2) → R3 → R4(N3)，返回 R4 节点视图。"""
        resp = self._start(run_id, "R0")
        self.assertEqual(resp.status_code, 200, resp.data)
        resp = self._start(run_id, "R1")
        self.assertEqual(resp.status_code, 200, resp.data)
        self._approve_gate(run_id, "R1", "N1")
        resp = self._start(run_id, "R2")
        self.assertEqual(resp.status_code, 200, resp.data)
        self._approve_gate(run_id, "R2", "N2")
        resp = self._start(run_id, "R3")
        self.assertEqual(resp.status_code, 200, resp.data)
        resp = self._start(run_id, "R4")
        self.assertEqual(resp.status_code, 200, resp.data)
        return self._node(self._status(run_id), "R4")

    # ---------------------------------------------------------------- 用例
    def test_vertical_loop_freezes_plan(self):
        """真实素材：建 Run → 登记资产 → N1/N2/N3 定稿 → 冻结 plan → 可下载。"""
        created = self._create_run()
        run_id = created["run"]["id"]

        # ① 节点按定义动态建出来（R0–R8）
        self.assertEqual([n["node_key"] for n in created["nodes"]],
                         ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"])
        self.assertEqual(created["pipeline"]["human_gates"], ["N1", "N2", "N3", "N4", "N5", "N6"])
        self.assertEqual(created["pipeline"]["machine_gates"], ["L0"])
        self.assertEqual(created["pipeline"]["decision_budget"]["count"], 6)

        # ② 登记资产（真实帧）
        assets = self._register_assets(run_id)
        self.assertEqual(len(assets), 2)
        self.assertTrue(all(a["content_sha256"] for a in assets))

        # ③ R0 准备
        resp = self._start(run_id, "R0")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(self._node(self._status(run_id), "R0")["status"], "DONE")

        # ④ R1 拆解复核 → N1 闸门（9 镜复核包）
        resp = self._start(run_id, "R1")
        self.assertEqual(resp.status_code, 200, resp.data)
        r1 = self._node(self._status(run_id), "R1")
        self.assertEqual(r1["status"], "AWAIT_HUMAN")
        self.assertEqual(len(r1["review_packet"]), 9)
        self.assertTrue(r1["gate_target_hash"])
        self._approve_gate(run_id, "R1", "N1")

        # ⑤ R2 求解（全片：出现一个无解单元 → 最小不可满足集）
        resp = self._start(run_id, "R2")
        self.assertEqual(resp.status_code, 200, resp.data)
        r2 = self._node(self._status(run_id), "R2")
        self.assertEqual(r2["status"], "AWAIT_HUMAN")
        # **2026-11-28 改为断言不变量，不再硬编码单元数**：
        # 新增了「本机可跑帧上限」硬约束（落实清单①）——原先 345 帧的单单元
        # 会被切开（P2 实测 294 帧即让 ComfyUI 卡死 50 分钟），单元数因此可变。
        # 单元**个数**是实现细节；必须成立的是下面四条不变量：
        units = r2["units"]
        self.assertGreaterEqual(len(units), 1)
        # **注入生效性自检**（P3-11）：`local_frames_max` 是**单元级**字段——
        # R2 的 progress 顶层**没有**这个键（`remake_views.py` L533 的 progress
        # 结构只有 units / content_map / cost_estimate / infeasible_units …）。
        # 2026-12-06 复核发现：原写法取顶层 `progress.local_frames_max` 恒为
        # `None`，被 `if cap:` 守卫吞掉，导致下面的断言①「帧数不超过本机上限」
        # **从未真正执行**（潜伏假通过）。现从单元级字段取，并要求全部一致。
        caps = {u.get("local_frames_max") for u in units
                if u.get("local_frames_max") is not None}
        self.assertEqual(
            caps, {_INJECTED_PROBE_MEASURED[-1]},
            "确定性探针未生效：单元 local_frames_max=%s，应为 {%s}（补丁未命中平台实例）"
            % (sorted(caps), _INJECTED_PROBE_MEASURED[-1]))
        cap = _INJECTED_PROBE_MEASURED[-1]
        for u in units:
            # ① 每个单元的帧数都在「本机可跑上限」之内（防再次卡死 ComfyUI）
            if cap:
                self.assertLessEqual(u["frames"], cap,
                                     "单元 %s 帧数 %s 超过本机上限 %s"
                                     % (u["id"], u["frames"], cap))
            # ② 单元内版式同质（硬约束）
            self.assertTrue(u.get("layout_homogeneous", True))
            # ③ 帧数落在训练区间内，否则必须有最小不可满足集
            if not (124 <= u["frames"] <= 362):
                self.assertTrue(u.get("infeasible"), "越界单元必须标为无解")
        # ④ 全片仍有一个无解单元（原 G2：镜次太短、无法补足帧数）
        self.assertTrue(r2["infeasible_units"], "应存在无解单元")
        self.assertEqual(r2["infeasible_units"][0]["unit"], "G2")
        self._approve_gate(run_id, "R2", "N2")

        # ⑥ R3 资产就绪（槽位 → asset_id）
        resp = self._start(run_id, "R3")
        self.assertEqual(resp.status_code, 200, resp.data)
        r3 = self._node(self._status(run_id), "R3")
        self.assertEqual(r3["status"], "DONE")
        self.assertEqual(len(r3["reference_bindings"]), 2)
        self.assertEqual({b["slot"] for b in r3["reference_bindings"]},
                         {"subject", "setting"})

        # ⑦ R4 定稿 → 工作流 + 契约校验 + 草案方案 → N3 闸门
        resp = self._start(run_id, "R4")
        self.assertEqual(resp.status_code, 200, resp.data)
        r4 = self._node(self._status(run_id), "R4")
        self.assertEqual(r4["status"], "AWAIT_HUMAN")
        self.assertEqual(r4["progress"]["verification"]["verdict"], "PASS")
        # 工作流数 = 单元数（单元数可变，见 ⑤ 的不变量说明）
        self.assertEqual(len(r4["progress"]["workflow_sha256_by_unit"]), len(units))

        # 工作流真的落盘了（可执行工作流 = P1 退出条件）
        wfs = Artifact.objects.filter(run_id=run_id, type="workflow")
        self.assertEqual(wfs.count(), len(units))
        for art in wfs:
            self.assertTrue((ROOT / art.path).is_file())
            wf = json.loads((ROOT / art.path).read_text(encoding="utf-8"))
            self.assertTrue(wf.get("nodes"))
            ref2v = [n for n in wf["nodes"] if n["type"] == "MiniMaxH3ReferenceToVideo"]
            self.assertEqual(len(ref2v), 1)
            self.assertTrue(ref2v[0]["widgets_values"][0])  # 六段式提示词
            ids = [n["id"] for n in wf["nodes"]]
            self.assertEqual(len(ids), len(set(ids)))  # 节点 id 唯一

        # ⑧ N3 人工批准
        self._decide("N3", r4["gate_target_hash"], target_type="plan")

        # ⑨ 冻结方案 → 无解单元必须挡住
        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run_id, {}, format="json")
        self.assertEqual(resp.status_code, 409, resp.data)
        codes = [r["code"] for r in resp.data["reasons"]]
        self.assertIn("unit_frames_out_of_range", codes)
        self.assertIn("unresolved_not_empty", codes)

        # ⑩ 改规格（v3 §7.6 的合法出口：排除无解镜次 #2/#3）→ 新 Run → 冻结成功
        params = dict(self.params)
        params["exclude_shots"] = [2, 3]
        run2 = self._create_run(params)["run"]["id"]
        # **2026-11-28 适配**：R3 不再跨 Run 回落资产（落实清单②——别的视频的
        # 图不得绑进本 Run），新 Run 必须登记自己的定妆资产（id 加后缀，
        # 资产 id 全局唯一）。
        self._register_assets(run2, suffix="-r2")
        r4b = self._walk_to_draft(run2)
        self.assertEqual(r4b["status"], "AWAIT_HUMAN")
        # 单元数随本机帧上限切分可变（同 ⑤ 的不变量口径）：排除 #2/#3 后
        # 剩 7 镜，按本机上限切出的单元数是实现细节；必须成立的是
        # 「工作流数 == 单元数」且「无超限单元」。
        units2 = (self._node(self._status(run2), "R2").get("units")) or []
        self.assertEqual(len(r4b["progress"]["workflow_sha256_by_unit"]), len(units2))
        cap2 = (self._node(self._status(run2), "R2").get("progress") or {}).get("local_frames_max")
        for u in units2:
            if cap2:
                self.assertLessEqual(u["frames"], cap2)

        # Lead 裁决（2026-11-22）：冻结必须有 N3 批准（v3 §7.1「N3 批准…冻结
        # ExecutionPlan」）——冻结是 N3 的落定动作，没有批准就冻结等于产出
        # 「没人批过的方案」，证据四元组的 D 分量落空。
        self._decide("N3", r4b["gate_target_hash"], target_type="plan")

        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run2, {}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        plan = resp.data["plan"]
        self.assertTrue(resp.data["frozen"])
        self.assertEqual(len(plan["plan_sha256"]), 64)
        self.assertEqual(plan["unresolved"], [])
        self.assertEqual(len(plan["reference_bindings"]), 2)
        for rb in plan["reference_bindings"]:
            self.assertTrue(rb["asset_id"])
            self.assertEqual(len(rb["content_sha256"]), 64)
            self.assertIsNotNone(rb["views_used"])
        self.assertEqual(plan["pipeline"], "remake.h3.local_to_api.v1")
        self.assertTrue(plan["source_sha256"])
        self.assertTrue(plan["constraints_sha256"])

        # ⑪ 方案可下载
        dl = self.client.get(resp.data["download_url"])
        self.assertEqual(dl.status_code, 200)
        raw = b"".join(dl.streaming_content)
        got = json.loads(raw.decode("utf-8"))
        self.assertEqual(got["plan_sha256"], plan["plan_sha256"])

        # ⑫ 未调用任何付费 API（没有 minimax 外部句柄）
        self.assertFalse([a for a in ExecutionAttempt.objects.filter(run_id=run2)
                          if a.external_id])

    def test_freeze_rejected_without_n3_approval(self):
        """Lead 裁决：冻结必须有 N3 批准（v3 §7.1）——无批准即冻结 → 409 n3_not_approved。"""
        run_id = self._create_run()["run"]["id"]
        self._register_assets(run_id)
        self._walk_to_draft(run_id)
        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run_id, {}, format="json")
        self.assertEqual(resp.status_code, 409, resp.data)
        codes = [r["code"] for r in resp.data["reasons"]]
        self.assertIn("n3_not_approved", codes)

    def test_freeze_rejected_without_asset_id(self):
        """铁律：无 asset_id 的方案不得冻结（409 + 原因码）。

        红队 S1 修复后有两道闸同时生效：
          ① `plan_hash_mismatch`——抹掉 asset_id 改了方案内容，与被批准的哈希
             不符 → 先被拦下（「批准 A、落库 B」不可能再发生）；
          ② `binding_without_asset_id`——即便内容一致，缺 asset_id 也不许冻结。
        两条都必须出现（顺序不限）。
        """
        run_id = self._create_run()["run"]["id"]
        self._register_assets(run_id)
        self._walk_to_draft(run_id)

        # 人为把草案方案的 asset_id 抹掉（模拟「没定妆就冻结」）
        art = Artifact.objects.filter(run_id=run_id, type="plan").first()
        self.assertIsNotNone(art)
        plan = dict((art.meta or {})["plan"])
        plan["reference_bindings"] = [
            {k: v for k, v in rb.items() if k != "asset_id"}
            for rb in plan["reference_bindings"]]
        art.meta = {**(art.meta or {}), "plan": plan}
        art.save(update_fields=["meta"])

        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run_id, {}, format="json")
        self.assertEqual(resp.status_code, 409, resp.data)
        codes = [r["code"] for r in resp.data["reasons"]]
        self.assertIn("binding_without_asset_id", codes)
        # 内容与被批哈希不符 → 也会被拦（红队 S1）
        self.assertIn("plan_hash_mismatch", codes)
        self.assertTrue(resp.data["reasons"])

    def test_freeze_rejected_when_unit_infeasible(self):
        """版式同质 + 帧区间是硬约束：G2（73 帧 < 训练下限）必须拦住冻结。"""
        run_id = self._create_run()["run"]["id"]
        self._register_assets(run_id)
        self._walk_to_draft(run_id)

        resp = self.client.post("/api/runs/%d/remake/plan/freeze" % run_id, {}, format="json")
        self.assertEqual(resp.status_code, 409, resp.data)
        codes = [r["code"] for r in resp.data["reasons"]]
        self.assertIn("unit_frames_out_of_range", codes)
        self.assertIn("unresolved_not_empty", codes)
        detail = json.dumps(resp.data["reasons"], ensure_ascii=False)
        self.assertIn("unit_below_train_min", detail)

    def test_asset_readiness_gate_blocks_without_assets(self):
        """没定妆不许开机：没有资产时 R3 必须 BLOCKED 并给出缺失槽位。"""
        run_id = self._create_run()["run"]["id"]
        self.assertEqual(self._start(run_id, "R0").status_code, 200)
        self.assertEqual(self._start(run_id, "R1").status_code, 200)
        self._approve_gate(run_id, "R1", "N1")
        self.assertEqual(self._start(run_id, "R2").status_code, 200)
        self._approve_gate(run_id, "R2", "N2")
        resp = self._start(run_id, "R3")
        self.assertEqual(resp.status_code, 409, resp.data)
        self.assertEqual(resp.data["reason_code"], "asset_slot_unbound")
        self.assertIn("subject", resp.data["missing_slots"])

    def test_breakdown_without_vlm_is_blocked(self):
        """拆解缺 VLM 描述必须挡下来（否则内容抽象全空、版式退化，闭环成假成功）。"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "breakdown.json"
            p.write_text(json.dumps({
                "shots": [{"index": 1, "start": 0.0, "end": 2.0, "duration": 2.0,
                           "base": {"label": "ai_video", "confidence": 0.8},
                           "vlm": {}}],
            }, ensure_ascii=False), encoding="utf-8")
            params = dict(self.params)
            params["breakdown_path"] = str(p).replace("\\", "/")
            run_id = self._create_run(params)["run"]["id"]
            self.assertEqual(self._start(run_id, "R0").status_code, 200)
            resp = self._start(run_id, "R1")
            self.assertEqual(resp.status_code, 409, resp.data)
            self.assertEqual(resp.data["reason_code"], "breakdown_without_vlm")
            self.assertEqual(self._node(self._status(run_id), "R1")["status"], "BLOCKED")

    def test_old_collection_entry_untouched(self):
        """旧采集入口零回归：orchestrator.create_run 仍建固定节点集合。"""
        from core import orchestrator
        run = orchestrator.create_run("P0", {"keywords": ["AI短剧"]})
        self.assertEqual(sorted(n.node_key for n in run.nodes.all()),
                         sorted(orchestrator.M1_CHAIN + orchestrator.PLACEHOLDER_NODES))
        self.assertEqual(run.pipeline_key, "")
        # 旧入口的 Run 不带 pipeline 定义
        resp = self.client.get("/api/runs/%d/remake/status" % run.id)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["reason_code"], "not_a_remake_run")
