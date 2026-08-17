from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aihq.communicate import communicate, persona_metrics
from aihq.eval_suite import run_anti_behavior, run_personality_swap
from aihq.intent import emotion_intensity
from aihq.language import apply_communication_layer
from aihq.learning import record_feedback, summarize_outcomes
from aihq.memory import MemoryStore, decide_memory_action, score_candidate
from aihq.pipeline import Headquarters
from aihq.providers import OfflineProvider, ProviderHub, VoiceWrappedProvider
from aihq.quality import rewrite_decision
from aihq.types import (
    BudgetPolicy,
    Emotion,
    FormatMode,
    MemoryLayer,
    MemoryRecord,
    PersonalityState,
    Stance,
    TaskClass,
)


class CommunicateTests(unittest.TestCase):
    def test_live_slop_is_stripped_not_reanswered(self) -> None:
        draft = "Certainly! Great question! The core idea is good. Let me know if you want more."
        result = communicate(
            draft,
            user_text="do you think this idea is actually good",
            personality=PersonalityState(),
            task=TaskClass.CASUAL,
            emotion=Emotion.NEUTRAL,
            intensity=0,
            stance=Stance.MIXED,
            format_mode=FormatMode.CONVERSATIONAL,
            language="en",
        )
        self.assertIn("core idea", result.final_response.lower())
        self.assertNotIn("Certainly!", result.final_response)
        self.assertTrue(result.raw_draft.startswith("Certainly!"))

    def test_code_fences_are_preserved(self) -> None:
        draft = "Here you go.\n```python\nprint('x')\n```\nCertainly! That's the fix."
        result = communicate(
            draft,
            user_text="Fix this code.",
            personality=PersonalityState(),
            task=TaskClass.CODING,
            emotion=Emotion.NEUTRAL,
            intensity=0,
            stance=Stance.MOSTLY_AGREE,
            format_mode=FormatMode.TECHNICAL,
            language="en",
        )
        self.assertIn("```python\nprint('x')\n```", result.final_response)
        self.assertTrue(result.preserved_code)

    def test_json_tool_output_is_not_styled(self) -> None:
        raw = '{"ok": true, "count": 2}'
        result = communicate(
            raw,
            user_text="run tool",
            personality=PersonalityState(),
            task=TaskClass.AGENTIC_EXECUTION,
            emotion=Emotion.NEUTRAL,
            intensity=0,
            stance=Stance.MOSTLY_AGREE,
            format_mode=FormatMode.TECHNICAL,
            language="en",
        )
        self.assertEqual(result.final_response, raw)
        self.assertTrue(result.skipped_model_rewrite)

    def test_memory_directness_changes_hedging(self) -> None:
        memory = MemoryRecord(
            id="d",
            layer=MemoryLayer.CORE,
            key="prefers_directness",
            content="User prefers direct criticism",
            importance=0.9,
            stability=0.9,
            future_usefulness=0.9,
            specificity=0.7,
            confidence=0.9,
            sensitivity=0.1,
            origin="explicit",
            extra={"origin_kind": "explicit"},
        )
        result = communicate(
            "You may want to consider the cache key.",
            user_text="review this",
            personality=PersonalityState(directness=0.9),
            task=TaskClass.CODING,
            emotion=Emotion.NEUTRAL,
            intensity=0,
            stance=Stance.MIXED,
            format_mode=FormatMode.TECHNICAL,
            language="en",
            memories=[memory],
        )
        self.assertIn("The main problem is", result.final_response)

    def test_mild_frustration_is_not_therapy(self) -> None:
        self.assertEqual(emotion_intensity("my build failed lol", Emotion.PLAYFUL), 1)
        text = apply_communication_layer(
            "Read the first error.",
            "my build failed lol",
            PersonalityState(),
            Emotion.PLAYFUL,
            Stance.MOSTLY_AGREE,
            FormatMode.CONVERSATIONAL,
            "en",
        )
        self.assertNotIn("I understand how you feel", text)


class LiveProviderTests(unittest.TestCase):
    def test_wrapped_vendor_still_sounds_like_hq(self) -> None:
        hub = ProviderHub()
        hub.adapters["slop"] = VoiceWrappedProvider(
            OfflineProvider(),
            "slop",
            "Certainly! Great question! ",
            "\nLet me know if you want more.",
        )
        hq = Headquarters(store=MemoryStore(Path(tempfile.mkdtemp()) / "s.sqlite"), hub=hub)
        result = hq.run("do you think this idea is actually good", budget=BudgetPolicy.CHEAP, preferred_provider="slop")
        self.assertIn("Certainly!", result.trace.raw_draft)
        self.assertNotIn("Certainly!", result.text)
        self.assertNotIn("Let me know if you want", result.text)
        self.assertIn("core idea", result.text.lower())

    def test_personality_survives_provider_swap(self) -> None:
        result = run_personality_swap()
        self.assertTrue(result["consistent"], msg=result)

    def test_anti_behavior(self) -> None:
        hq = Headquarters(store=MemoryStore(Path(tempfile.mkdtemp()) / "a.sqlite"))
        result = run_anti_behavior(hq)
        self.assertEqual(result["failed"], 0, msg=result["errors"])


class Judge21Tests(unittest.TestCase):
    def test_already_good_skips_rewrite(self) -> None:
        from aihq.quality import judge

        scores = judge("Honestly? Yeah, I think there's something here. The core idea is good.", "do you think this idea is actually good", TaskClass.CASUAL, 0)
        decision, reasons = rewrite_decision(scores, TaskClass.CASUAL)
        self.assertIn(decision, {"already_good", "targeted"})
        if decision == "already_good":
            self.assertEqual(reasons, [])


class MemoryOriginTests(unittest.TestCase):
    def test_inferred_does_not_overwrite_explicit(self) -> None:
        existing = MemoryRecord(
            id="e",
            layer=MemoryLayer.CORE,
            key="prefers_concise",
            content="prefers concise answers",
            importance=0.8,
            stability=0.8,
            future_usefulness=0.8,
            specificity=0.7,
            confidence=0.9,
            sensitivity=0.1,
            origin="explicit",
            extra={"origin_kind": "explicit"},
        )
        scores = score_candidate("please always go deep on architecture", explicit=False)
        action = decide_memory_action(scores, existing, origin_kind="inferred")
        from aihq.types import MemoryAction

        self.assertEqual(action, MemoryAction.DONT_STORE)


class RoutingOutcomeTests(unittest.TestCase):
    def test_empty_outcomes_are_neutral(self) -> None:
        summary = summarize_outcomes(Path(tempfile.mkdtemp()) / "missing.jsonl")
        self.assertEqual(summary["samples"], 0)

    def test_feedback_roundtrip(self) -> None:
        payload = record_feedback("good", "trace-1")
        self.assertEqual(payload["signal"], "good")


class PersonaMetricsTests(unittest.TestCase):
    def test_canned_detected(self) -> None:
        self.assertGreater(persona_metrics("Certainly! Great question!")["canned"], 0)
        self.assertEqual(persona_metrics("Yeah, the core idea is good.")["canned"], 0.0)


if __name__ == "__main__":
    unittest.main()
