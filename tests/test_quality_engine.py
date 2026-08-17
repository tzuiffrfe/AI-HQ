from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aihq.context_engine import ContextLevel, assemble_context, retrieve_relevant_files
from aihq.memory_engine import WorkingMemory, compress_to_facts, save_working_memory
from aihq.quality_engine import (
    QualityRunResult,
    explain_quality_trace,
    run_quality_pipeline,
    save_amplification_trace,
    should_amplify,
    specialist_prompt,
)
from aihq.repair_engine import RepairLimits, build_repair_request, should_repair
from aihq.task_decomposer import TaskDifficulty, decompose_task, estimate_difficulty
from aihq.types import Complexity, OperatingMode, TaskClass
from aihq.verifier import VerificationReport, run_verification, verify_plan, verify_structured
from aihq.workflow_engine import WorkflowLevel, compare_workflows, select_workflow, score_workflow_result


class TaskDecomposerTests(unittest.TestCase):
    def test_coding_task_decomposes_to_subtasks(self) -> None:
        result = decompose_task("Fix authentication in auth/token.ts", TaskClass.DEBUGGING, Complexity.MEDIUM)
        self.assertGreaterEqual(len(result.subtasks), 2)
        self.assertIn(result.difficulty, TaskDifficulty)

    def test_difficulty_scales_with_complexity(self) -> None:
        easy = estimate_difficulty("hi", TaskClass.CASUAL, Complexity.SIMPLE)
        hard = estimate_difficulty(
            "Refactor authentication across auth/, middleware/, and tests with migration",
            TaskClass.CODING,
            Complexity.COMPLEX,
            file_count=6,
        )
        self.assertLess(list(TaskDifficulty).index(easy), list(TaskDifficulty).index(hard))


class WorkflowEngineTests(unittest.TestCase):
    def test_local_fast_prefers_muse(self) -> None:
        wf = select_workflow(TaskClass.SUMMARIZATION, Complexity.SIMPLE, TaskDifficulty.EASY, OperatingMode.LOCAL_FAST)
        self.assertLessEqual(wf.level, WorkflowLevel.ASSISTED)

    def test_local_max_hard_uses_full_quality(self) -> None:
        wf = select_workflow(TaskClass.ARCHITECTURE, Complexity.COMPLEX, TaskDifficulty.VERY_HARD, OperatingMode.LOCAL_MAX)
        self.assertEqual(wf.name, "full_quality")

    def test_effective_intelligence_scoring(self) -> None:
        score = score_workflow_result(quality=0.8, time_s=2.0, success=True)
        self.assertAlmostEqual(score, 0.4)
        self.assertEqual(score_workflow_result(quality=0.8, time_s=2.0, success=False), 0.0)

    def test_compare_workflows_picks_winner(self) -> None:
        ranked = compare_workflows(
            [
                {"workflow": "a", "quality": 0.7, "time_s": 4.0, "success": True},
                {"workflow": "b", "quality": 0.8, "time_s": 2.0, "success": True},
            ]
        )
        self.assertEqual(ranked["winner"]["workflow"], "b")


class VerifierTests(unittest.TestCase):
    def test_structured_json_failure(self) -> None:
        report = verify_structured("not json", required_fields=["ok"])
        self.assertFalse(report.ok)

    def test_plan_requires_steps(self) -> None:
        report = verify_plan("just one line")
        self.assertFalse(report.ok)

    def test_coding_syntax_check(self) -> None:
        report = run_verification("```python\ndef foo(:\n    pass\n```", "fix foo", TaskClass.CODING)
        self.assertFalse(report.ok)


class RepairEngineTests(unittest.TestCase):
    def test_should_not_repair_when_ok(self) -> None:
        report = VerificationReport(ok=True, task="test")
        self.assertFalse(should_repair(report, 1))

    def test_repair_prompt_is_targeted(self) -> None:
        report = VerificationReport(ok=False, task="coding", failures=["test_login failed"])
        req = build_repair_request("fix auth", "bad code", report, "context", relevant_files=["auth.ts"])
        self.assertIn("test_login failed", req.to_prompt())
        self.assertIn("auth.ts", req.to_prompt())


class ContextEngineTests(unittest.TestCase):
    def test_assemble_context_has_task_block(self) -> None:
        bundle = assemble_context("fix bug in pipeline", TaskClass.CODING, Complexity.MEDIUM)
        self.assertTrue(any(b.level == ContextLevel.L0_TASK for b in bundle.blocks))

    def test_retrieve_files_from_repo(self) -> None:
        root = Path(__file__).resolve().parents[1]
        files = retrieve_relevant_files("quality_engine pipeline", root, max_files=3)
        self.assertTrue(files)


class MemoryEngineTests(unittest.TestCase):
    def test_working_memory_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from aihq import memory_engine as me

            me.WORKING_MEMORY_DIR = Path(tmp)
            mem = WorkingMemory(goal="test", next_action="verify")
            save_working_memory("task-1", mem)
            loaded = me.load_working_memory("task-1")
            self.assertEqual(loaded.goal, "test")

    def test_compress_to_facts(self) -> None:
        facts = compress_to_facts("Project uses React 19\nTests run with npm test")
        self.assertTrue(facts)


class QualityEngineTests(unittest.TestCase):
    def test_should_amplify_local_modes(self) -> None:
        self.assertTrue(should_amplify(OperatingMode.LOCAL_MAX, TaskClass.CODING, Complexity.MEDIUM))
        self.assertFalse(should_amplify(OperatingMode.NAIVE, TaskClass.CASUAL, Complexity.SIMPLE))

    def test_specialist_prompt_loads(self) -> None:
        prompt = specialist_prompt("qwen_coder")
        self.assertIn("code", prompt.lower())

    def test_pipeline_with_mock_generate(self) -> None:
        calls: list[str] = []

        def fake_gen(messages, family, role, max_tokens):
            calls.append(f"{family}:{role}")
            if role == "qwen_coder":
                return {"ok": True, "text": "```python\ndef is_palindrome(s):\n    return s == s[::-1]\n```", "latency_ms": 1}
            return {"ok": True, "text": "compressed context", "latency_ms": 1}

        result = run_quality_pipeline(
            "Return is_palindrome function",
            TaskClass.CODING,
            Complexity.MEDIUM,
            OperatingMode.LOCAL_QUALITY,
            generate_fn=fake_gen,
        )
        self.assertTrue(result.used)
        self.assertTrue(result.final_text)
        self.assertGreater(result.model_calls, 0)
        self.assertEqual(result.paid_calls, 0)

    def test_explain_trace_after_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            from aihq import quality_engine as qe

            qe.TRACE_DIR = Path(tmp)
            qe.QUALITY_TRACE_PATH = Path(tmp) / "quality-latest.json"
            result = QualityRunResult(
                used=True,
                final_text="ok",
                workflow="muse_qwen_verify",
                workflow_level=3,
                decomposition={},
                steps=[],
                verification={"ok": True},
                repairs=0,
                model_calls=2,
                paid_calls=0,
                confidence=0.8,
                context_retrieved={},
                quality_gates_passed=["verify"],
            )
            save_amplification_trace(result, task="test task")
            text = explain_quality_trace()
            self.assertIn("muse_qwen_verify", text)


class OperatingModeTests(unittest.TestCase):
    def test_local_max_mode_exists(self) -> None:
        self.assertEqual(OperatingMode.LOCAL_MAX.value, "local_max")


if __name__ == "__main__":
    unittest.main()
