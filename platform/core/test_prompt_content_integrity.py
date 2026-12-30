"""Slot fallback must never carry another video's content (2026-11-28 incident).

INCIDENT: Run#118 (Maerfu) produced a prompt describing a completely different
film: "young East Asian woman / a white lace slip dress / a dense garden of white
roses" -- those were *Zaotao* (In-the-Flourish) values hard-coded as the
SLOT_FALLBACK_EN of content_abstraction.py.  The real VLM evidence for Run#118 was
"a grey-haired boy / a dark academy-style coat / a dim ancient stone corridor".

Two distinct defects, both locked here:
  (1) the fallback table carried concrete content of another film;
  (2) the prompt skeleton hard-coded that film's wording ("the same woman",
      "Hair and petals sway slowly", "same plant species").
  A third one lived in the platform: the needs_review slot gate was bound to the
  N1 approval (breakdown) instead of N2 (plan), so approving N1 silently
  "cleared" an R2 content problem.

This file locks:
  A. no fallback value may contain film-specific content words;
  B. unknown Chinese slot values must NOT become concrete English content;
  C. the prompt skeleton must not hard-code a specific film's subject wording;
  D. generic Chinese descriptions must map (so the fallback path is rare);
  E. the needs_review slot gate must be bound to N2 (plan), not N1 (breakdown).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from django.test import TestCase

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "_tools" / "remake"


def _load_module():
    import sys
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    import content_abstraction
    import build_workflow_from_units
    return content_abstraction, build_workflow_from_units


class FallbackHasNoForeignContentTest(TestCase):
    """A. the fallback table must not contain another film's content."""

    def test_fallback_values_are_content_free(self):
        ca, _ = _load_module()
        forbidden = ["lace slip dress", "white roses", "blue daisies",
                     "East Asian woman", "flower garden", "petals"]
        for key, val in ca.SLOT_FALLBACK_EN.items():
            text = " ".join(val) if isinstance(val, list) else str(val)
            for word in forbidden:
                self.assertNotIn(
                    word.lower(), text.lower(),
                    "fallback for %s carries concrete content of another film: %r"
                    % (key, text))

    def test_fallback_points_at_reference_images(self):
        ca, _ = _load_module()
        for key in ("subject", "wardrobe", "setting"):
            self.assertIn("reference images", ca.SLOT_FALLBACK_EN[key])


class UnknownChineseMustNotBecomeContentTest(TestCase):
    """B. an unmapped Chinese slot value must not turn into concrete content."""

    def test_unmapped_chinese_falls_back_to_placeholder(self):
        ca, _ = _load_module()
        slots = {"subject": {"value": "某个完全没见过的角色描述",
                             "evidence": ["某个完全没见过的角色描述"]}}
        out = ca.normalize_slots(slots)
        subject = out["subject"]
        self.assertTrue(subject["needs_review"], "unmapped value must be flagged")
        text = str(subject["value"]).lower()
        for word in ("lace slip dress", "white roses", "east asian woman"):
            self.assertNotIn(word, text)

    def test_generic_chinese_maps_without_fallback(self):
        """D. generic descriptions must map (so the fallback path is rare)."""
        ca, _ = _load_module()
        slots = {
            "subject": {"value": "一名灰发男孩", "evidence": ["一名灰发男孩"]},
            "wardrobe": {"value": "深色学院风外套", "evidence": ["深色学院风外套"]},
            "setting": {"value": "位于昏暗的古老石质走廊或图书馆入口",
                        "evidence": ["位于昏暗的古老石质走廊或图书馆入口"]},
        }
        out = ca.normalize_slots(slots)
        self.assertIn("grey-haired", str(out["subject"]["value"]))
        self.assertIn("academy-style", str(out["wardrobe"]["value"]))
        self.assertIn("stone corridor", str(out["setting"]["value"]))
        for key in ("subject", "wardrobe", "setting"):
            self.assertFalse(out[key]["needs_review"],
                             "%s should have mapped, not fallen back" % key)


class PromptSkeletonNotFilmSpecificTest(TestCase):
    """C. the prompt skeleton must not hard-code another film's wording."""

    def test_skeleton_has_no_film_specific_wording(self):
        _, bw = _load_module()
        import inspect
        body = inspect.getsource(bw.build_prompt)
        # 只看**可执行代码**：排除注释行与 docstring
        # （注释里可以引用旧措辞来解释「为什么改」）
        code_lines = []
        in_doc = False
        for raw in body.splitlines():
            line = raw.strip()
            if line.startswith('"""') or line.startswith('r"""'):
                in_doc = not in_doc
                continue
            if in_doc or line.startswith("#"):
                continue
            code_lines.append(raw)
        code = "\n".join(code_lines)
        for phrase in ("the same woman", "Hair and petals sway", "same plant species",
                       "white lace slip dress", "white roses"):
            self.assertNotIn(phrase, code,
                             "prompt skeleton hard-codes another film's wording: %r"
                             % phrase)

    def test_skeleton_uses_slot_values(self):
        """The subject reference must come from the slot, not a constant."""
        _, bw = _load_module()
        import inspect
        body = inspect.getsource(bw.build_prompt)
        self.assertIn("subject_ref", body,
                      "prompt must derive the subject reference from the slot")


class RealFixtureMappingTest(TestCase):
    """Both real fixtures must map without falling back."""

    def test_gold_fixture_maps(self):
        ca, _ = _load_module()
        bd = json.loads((TOOLS / "fixtures" / "zaotao_gold" / "breakdown.json")
                        .read_text(encoding="utf-8"))
        cm = ca.build(bd)
        for key in ("subject", "wardrobe", "setting", "palette"):
            self.assertFalse(
                (cm["slots"].get(key) or {}).get("needs_review"),
                "gold fixture slot %s should map (evidence: %r)"
                % (key, (cm["slots"].get(key) or {}).get("evidence")))

    def test_no_slot_value_mentions_another_film(self):
        """The produced prompt must not contain Zaotao-only words for a Maerfu brief."""
        ca, _ = _load_module()
        run_bd = ROOT / "out" / "runs" / "run-118" / "decompose" / "breakdown.json"
        if not run_bd.is_file():
            self.skipTest("Run#118 breakdown not present")
        bd = json.loads(run_bd.read_text(encoding="utf-8"))
        cm = ca.build(bd)
        for key in ("subject", "wardrobe", "setting"):
            text = str((cm["slots"].get(key) or {}).get("value")).lower()
            self.assertNotIn("lace slip dress", text)
            self.assertNotIn("white roses", text)
            self.assertNotIn("east asian woman", text)


class SlotGateBoundToN2Test(TestCase):
    """E. the needs_review slot gate must be bound to N2 (plan), not N1 (breakdown)."""

    def test_gate_uses_n2_and_plan_hash(self):
        src = (ROOT / "platform" / "core" / "remake_views.py").read_text(encoding="utf-8")
        self.assertIn('_approved("N2", plan_hash)', src,
                      "slot gate must be bound to the N2 approval on the plan")
        self.assertNotIn('_approved("N1", r1.get("breakdown_sha256")', src,
                         "N1 (breakdown) approval must not clear R2 slot problems")

    def test_only_prompt_slots_block(self):
        """Slots that never reach the prompt must not block the freeze."""
        src = (ROOT / "platform" / "core" / "remake_views.py").read_text(encoding="utf-8")
        m = re.search(r'PROMPT_SLOTS\s*=\s*\(([^)]*)\)', src)
        self.assertIsNotNone(m, "PROMPT_SLOTS must be declared")
        declared = set(re.findall(r'"(\w+)"', m.group(1)))
        self.assertEqual(declared, {"subject", "wardrobe", "setting", "palette"})
        for non_prompt_slot in ("text_overlay", "audio_motif", "props"):
            self.assertNotIn(non_prompt_slot, declared,
                             "%s does not enter the prompt; it must not block"
                             % non_prompt_slot)
