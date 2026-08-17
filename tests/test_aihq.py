from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aihq.intent import analyze_intent, classify_task, detect_emotion, disagreement_stance
from aihq.language import apply_communication_layer, naturalness_flags
from aihq.memory import MemoryStore, decide_memory_action, score_candidate
from aihq.personality import adapt_personality, baseline_state
from aihq.pipeline import Headquarters
from aihq.providers import OfflineProvider, ProviderHub
from aihq.quality import judge
from aihq.types import (
    BudgetPolicy,
    Emotion,
    FormatMode,
    MemoryAction,
    MemoryLayer,
    MemoryRecord,
    NormalizedRequest,
    PersonalityState,
    Stance,
    TaskClass,
)


class PersonalityTests(unittest.TestCase):
    def test_debug_is_more_direct_than_baseline(self) -> None:
        base = baseline_state()
        debug = adapt_personality(TaskClass.DEBUGGING, Emotion.NEUTRAL, 0.4, 0.3)
        self.assertGreater(debug.directness, base.directness)
        self.assertGreater(debug.technical_density, base.warmth - 0.5)

    def test_emotional_mode_raises_sensitivity(self) -> None:
        state = adapt_personality(TaskClass.CONVERSATION, Emotion.SAD, 0.5, 0.2)
        self.assertGreaterEqual(state.emotional_sensitivity, 0.8)
        self.assertLess(state.humor, 0.35)


class LanguageTests(unittest.TestCase):
    def test_strips_canned_openers(self) -> None:
        state = PersonalityState()
        text = apply_communication_layer(
            "Certainly! It's important to note that the cheap solution might be better. Let me know if you want more.",
            "is this overkill",
            state,
            Emotion.NEUTRAL,
            Stance.MIXED,
            FormatMode.CONVERSATIONAL,
            "en",
        )
        self.assertNotIn("Certainly!", text)
        self.assertFalse(naturalness_flags(text))

    def test_frustrated_gets_specific_ack(self) -> None:
        text = apply_communication_layer(
            "The problem looks fixable.",
            "I'm stuck after a config bug and annoyed",
            PersonalityState(emotional_sensitivity=0.9, directness=0.7),
            Emotion.FRUSTRATED,
            Stance.MOSTLY_AGREE,
            FormatMode.CONVERSATIONAL,
            "en",
        )
        self.assertIn("config", text.lower())


class MemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = MemoryStore(Path(self.tmpdir.name) / "mem.sqlite")

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_retrieve_filters_noise(self) -> None:
        self.store.upsert(
            MemoryRecord(
                id="1",
                layer=MemoryLayer.CORE,
                key="prefers-direct",
                content="User prefers direct criticism",
                importance=0.9,
                stability=0.9,
                future_usefulness=0.9,
                specificity=0.7,
                confidence=0.8,
                sensitivity=0.1,
                origin="test",
            )
        )
        self.store.upsert(
            MemoryRecord(
                id="2",
                layer=MemoryLayer.TEMPORARY,
                key="snack",
                content="ate a sandwich",
                importance=0.1,
                stability=0.1,
                future_usefulness=0.1,
                specificity=0.2,
                confidence=0.2,
                sensitivity=0.0,
                origin="test",
            )
        )
        hits = self.store.retrieve("how direct should I be", budget=3)
        self.assertTrue(any(row.id == "1" for row in hits))

    def test_conflict_newer_wins(self) -> None:
        old = MemoryRecord(
            id="old",
            layer=MemoryLayer.CORE,
            key="editor",
            content="likes vim",
            importance=0.6,
            stability=0.7,
            future_usefulness=0.6,
            specificity=0.7,
            confidence=0.4,
            sensitivity=0.0,
            origin="old",
        )
        scores = score_candidate("I prefer VS Code now", explicit=True)
        action = decide_memory_action(scores, old)
        self.assertIn(action, {MemoryAction.UPDATE_EXISTING, MemoryAction.MERGE_EXISTING})

    def test_locked_cannot_delete(self) -> None:
        self.store.upsert(
            MemoryRecord(
                id="lock",
                layer=MemoryLayer.CORE,
                key="name",
                content="Jack",
                importance=1,
                stability=1,
                future_usefulness=1,
                specificity=1,
                confidence=1,
                sensitivity=0,
                origin="test",
                locked=True,
            )
        )
        self.assertFalse(self.store.delete("lock"))


class RoutingTests(unittest.TestCase):
    def test_code_is_coding(self) -> None:
        self.assertEqual(classify_task("Fix this code."), TaskClass.CODING)

    def test_research_depth_phrase(self) -> None:
        self.assertEqual(classify_task("Research this properly."), TaskClass.DEEP_RESEARCH)

    def test_legacy_router_still_imports(self) -> None:
        from aihq.routing import legacy_route

        route = legacy_route("Find where promotion logic lives.", TaskClass.CLASSIFICATION, BudgetPolicy.BALANCED)
        self.assertIn("route", route)


class ProviderTests(unittest.TestCase):
    def test_offline_always_healthy(self) -> None:
        self.assertTrue(OfflineProvider().health().available)

    def test_fallback_to_offline(self) -> None:
        hub = ProviderHub()
        response = hub.generate_with_fallback("missing-provider", NormalizedRequest(messages=[{"role": "user", "content": "ping"}]))
        self.assertEqual(response.provider, "offline")

    def test_codex_is_pluggable(self) -> None:
        hub = ProviderHub()
        self.assertIn("codex", hub.adapters)


class QualityTests(unittest.TestCase):
    def test_canned_text_scores_low_naturalness(self) -> None:
        scores = judge("Certainly! Great question! In conclusion, feel free to ask.", "hi", TaskClass.CASUAL, 0)
        self.assertLess(scores.naturalness, 0.7)


class PipelineTests(unittest.TestCase):
    def test_simple_chat_does_not_sound_like_a_bot(self) -> None:
        hq = Headquarters(store=MemoryStore(Path(tempfile.mkdtemp()) / "m.sqlite"))
        result = hq.run("do you think this idea is actually good", budget=BudgetPolicy.CHEAP)
        self.assertNotIn("Certainly!", result.text)
        self.assertEqual(result.trace.provider, "offline")
        self.assertTrue(result.trace.confidence)

    def test_disagrees_with_hype(self) -> None:
        self.assertEqual(disagreement_stance("This is guaranteed with no downside and everyone will love it"), Stance.STRONGLY_DISAGREE)

    def test_german_detection(self) -> None:
        intent = analyze_intent("Ich bin nicht sicher, ob das eine gute Idee ist.")
        self.assertEqual(intent.language.value, "de")

    def test_emotion_frustrated(self) -> None:
        self.assertEqual(detect_emotion("I'm stuck and getting really annoyed."), Emotion.FRUSTRATED)


if __name__ == "__main__":
    unittest.main()
