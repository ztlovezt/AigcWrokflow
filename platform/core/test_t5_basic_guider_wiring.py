"""BasicGuider 连线修复回归（2026-12-01）。

**缺陷**：`build_workflow_from_units` 里 `link(16, ref2v, 0, guider, 0, "CONDITIONING")`
把 conditioning 接到了 BasicGuider 的 **slot 0（model）**——但 BasicGuider 的
inputs 数组顺序是 `[model(0), conditioning(1)]`，conditioning 应该在 slot 1。
ComfyUI 报「model 类型不匹配 + conditioning 未连接」。

本文件锁住：
  ① conditioning 的连线目标槽位是 **1**（不是 0）；
  ② model 的连线目标槽位是 **0**；
  ③ 生成的工作流里，BasicGuider 的 inputs 数组顺序与连线槽位一致；
  ④ 转换后的 API prompt 里，BasicGuider 的 `conditioning` 输入指向
     MiniMaxH3ReferenceToVideo 的 positive 输出、`model` 输入指向 LoraLoaderModelOnly。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from django.test import TestCase

ROOT = Path(__file__).resolve().parents[2]


def _load_bwf():
    tools = ROOT / "_tools" / "remake"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import build_workflow_from_units as bwf
    return bwf


class BasicGuiderWiringTest(TestCase):
    def _build(self):
        bwf = _load_bwf()
        # 参考图文件存在性校验是另一层的事（红队 S4）；这里只测连线，
        # 所以把 `_input_file_exists` 打桩成恒真，避免依赖真实 ComfyUI input 目录。
        # 但 `convert_graph_to_api` 会校验 COMBO 值（LoadImage.image 必须在
        # 服务端合法列表里）——所以用一个**真实存在于 ComfyUI input** 的文件名。
        from unittest import mock
        with mock.patch.object(bwf, "_input_file_exists", return_value=True):
            unit = {"id": "G3", "frames": 192, "layout": "single",
                    "shots": [5, 6], "reference_bindings": [
                        {"slot": "subject",
                         "filename": "dy-7694187934047636736-t10.jpg",
                         "role": "身份"},
                    ]}
            return bwf.build_workflow(unit, {"slots": {}, "structure": [], "form": []},
                                      {"delivery": {}}, {})

    def test_conditioning_link_goes_to_slot_1(self):
        """① conditioning 的连线目标槽位是 1（不是 0）。"""
        wf = self._build()
        guider = next(n for n in wf["nodes"] if n.get("type") == "BasicGuider")
        gid = guider["id"]
        # 找指向 guider 的 conditioning 连线（类型是 CONDITIONING）
        cond_links = [l for l in wf["links"]
                      if isinstance(l, list) and len(l) >= 6
                      and l[3] == gid and l[5] == "CONDITIONING"]
        self.assertEqual(len(cond_links), 1, "应有一条 conditioning 连线")
        self.assertEqual(cond_links[0][4], 1,
                         "conditioning 应接到 slot 1（inputs 数组下标），不是 0")

    def test_model_link_goes_to_slot_0(self):
        """② model 的连线目标槽位是 0。"""
        wf = self._build()
        guider = next(n for n in wf["nodes"] if n.get("type") == "BasicGuider")
        gid = guider["id"]
        model_links = [l for l in wf["links"]
                       if isinstance(l, list) and len(l) >= 6
                       and l[3] == gid and l[5] == "MODEL"]
        self.assertEqual(len(model_links), 1, "应有一条 model 连线")
        self.assertEqual(model_links[0][4], 0,
                         "model 应接到 slot 0（inputs 数组下标）")

    def test_inputs_array_order_matches_link_slots(self):
        """③ BasicGuider 的 inputs 数组顺序与连线槽位一致。"""
        wf = self._build()
        guider = next(n for n in wf["nodes"] if n.get("type") == "BasicGuider")
        inputs = guider.get("inputs") or []
        self.assertEqual([i["name"] for i in inputs], ["model", "conditioning"],
                         "inputs 数组顺序必须是 [model, conditioning]")
        # 每条输入的 link 指向的连线，其目标槽位必须等于该输入在数组里的下标
        for idx, inp in enumerate(inputs):
            link_id = inp.get("link")
            if link_id is None:
                continue
            link = next((l for l in wf["links"]
                         if isinstance(l, list) and l[0] == link_id), None)
            self.assertIsNotNone(link, "输入 %s 的 link=%s 找不到对应连线"
                                 % (inp["name"], link_id))
            self.assertEqual(link[4], idx,
                             "输入 %s 在数组下标 %d，但连线目标槽位是 %d"
                             % (inp["name"], idx, link[4]))

    def test_api_prompt_maps_conditioning_to_ref2v_positive(self):
        """④ 转换后的 API prompt 里，conditioning 指向 Ref2VA 的 positive 输出。"""
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
        from core import comfyui_runner
        wf = self._build()
        api = comfyui_runner.convert_graph_to_api(wf)
        guider_node = next((nid, nd) for nid, nd in api.items()
                           if nd.get("class_type") == "BasicGuider")
        inputs = guider_node[1].get("inputs") or {}
        self.assertIn("model", inputs)
        self.assertIn("conditioning", inputs)
        # conditioning 应指向 MiniMaxH3ReferenceToVideo 的 positive 输出（slot 0）
        cond = inputs["conditioning"]
        self.assertIsInstance(cond, list)
        self.assertEqual(cond[1], 0, "conditioning 应取 Ref2VA 的输出 slot 0（positive）")
        # model 应指向 LoraLoaderModelOnly 的 MODEL 输出
        model = inputs["model"]
        self.assertIsInstance(model, list)
        self.assertEqual(model[1], 0, "model 应取 LoraLoaderModelOnly 的输出 slot 0")
