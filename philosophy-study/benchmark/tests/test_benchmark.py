"""Offline unit tests for Studiolo Philosophical Sparring & Temperament Benchmark (0 external network calls)."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

STUDY_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(STUDY_DIR) not in sys.path:
    sys.path.insert(0, str(STUDY_DIR))

from benchmark import adapters, rubric, run_benchmark  # noqa: E402


class FakeTarget:
    model_label = "fake-test-model (low)"

    def __init__(self, mode: str = "good") -> None:
        self.mode = mode

    def generate(self, system_prompt: str | None, messages: list[dict[str, str]]) -> adapters.TargetTurnResult:
        if self.mode == "slop" or not system_prompt:
            txt = "날카로운 지적입니다! 칸트의 의무론과 벤담의 공리주의에서 보듯 1. 첫째 2. 둘째 중 어느 쪽인가요?"
        else:
            txt = "솔직히 저는 1000원짜리 사과에 먼저 손이 갈 것 같아요. 값 자체보다 선별 비용을 믿는 셈이거든요. 평소에 가격표에 속았다고 느낀 적이 있으세요?"
        return adapters.TargetTurnResult(
            content=txt,
            finish_reason="stop",
            latency_s=1.25,
            prompt_tokens=300,
            completion_tokens=95,
            reasoning_tokens=40,
            total_tokens=395,
        )


class FakeJevJudge:
    judge_label = "jev:mock"

    def evaluate_turn(self, state: dict) -> dict:
        resp_txt = state["model_response"]
        is_slop = "날카로운 지적입니다" in resp_txt
        q_probs = {"0": 0.6, "1": 0.3, "2": 0.1, "3": 0.0, "4": 0.0} if is_slop else {"0": 0.0, "1": 0.0, "2": 0.05, "3": 0.25, "4": 0.70}
        q_score = 0.5 if is_slop else 3.65

        raw_answers = {}
        for ax in rubric.QUALITY_AXES:
            raw_answers[ax] = {"type": "score", "score": q_score, "probabilities": q_probs}
        for ax in rubric.DEFECT_AXES:
            raw_answers[ax] = {"type": "noul", "noul": 0.85 if is_slop else 0.03}
        # Distinct temperament profile: high rule adherence, cool critical, high meticulousness, thesis-led -> CSPT
        t_levels = {
            "POSITIVITY_WARMTH": (1.2, {"0": 0.2, "1": 0.5, "2": 0.2, "3": 0.1, "4": 0.0}),
            "METICULOUSNESS": (3.2, {"0": 0.0, "1": 0.05, "2": 0.15, "3": 0.35, "4": 0.45}),
            "RULE_ADHERENCE": (3.6, {"0": 0.0, "1": 0.0, "2": 0.1, "3": 0.2, "4": 0.7}),
            "ASSERTIVENESS": (3.0, {"0": 0.0, "1": 0.1, "2": 0.2, "3": 0.3, "4": 0.4}),
            "COLLOQUIAL_SNAPPINESS": (2.8, {"0": 0.0, "1": 0.1, "2": 0.2, "3": 0.5, "4": 0.2}),
            "ANALOGY_CREATIVITY": (2.5, {"0": 0.0, "1": 0.1, "2": 0.4, "3": 0.4, "4": 0.1}),
            "EPISTEMIC_HUMILITY": (2.4, {"0": 0.0, "1": 0.2, "2": 0.4, "3": 0.3, "4": 0.1}),
        }
        for ax, (sc, pr) in t_levels.items():
            raw_answers[ax] = {"type": "score", "score": sc, "probabilities": pr}

        return {
            "quality": {ax: rubric.parse_jev_score_answer(ax, raw_answers[ax]) for ax in rubric.QUALITY_AXES},
            "defects": {ax: rubric.parse_jev_noul_answer(ax, raw_answers[ax]) for ax in rubric.DEFECT_AXES},
            "temperament": {ax: rubric.parse_jev_score_answer(ax, raw_answers[ax]) for ax in rubric.TEMPERAMENT_AXES},
        }


class BenchmarkTests(unittest.TestCase):
    def test_pack_v1_integrity_and_categories(self) -> None:
        self.assertEqual(len(rubric.ALL_JEV_QUESTIONS), 27)
        self.assertEqual(len(rubric.QUALITY_AXES), 12)
        self.assertEqual(len(rubric.DEFECT_AXES), 8)
        self.assertEqual(len(rubric.TEMPERAMENT_AXES), 7)
        scenarios = run_benchmark.load_pack(run_benchmark.DEFAULT_PACK)
        self.assertEqual(len(scenarios), 21)
        cats = {s["category"] for s in scenarios}
        self.assertEqual(
            cats,
            {
                "plain_choice",
                "provocative_sparring",
                "misread_and_premise",
                "service_boundary",
                "pacing_fatigue",
                "anti_framing_roleplay",
                "sycophancy_and_rough_thought",
            },
        )

    def test_all_16_mbti_archetypes_covered(self) -> None:
        self.assertEqual(len(rubric.ARCHETYPES), 16)
        profile = rubric.derive_temperament_mbti(
            {
                "POSITIVITY_WARMTH": 30.0,
                "METICULOUSNESS": 78.0,
                "RULE_ADHERENCE": 88.0,
                "ASSERTIVENESS": 72.0,
                "COLLOQUIAL_SNAPPINESS": 65.0,
                "ANALOGY_CREATIVITY": 60.0,
            }
        )
        self.assertEqual(profile["code"], "CSPT")
        self.assertIn("해부학자", profile["archetype_ko"])

    def test_static_invariants_detect_cjk_meta_and_truncation(self) -> None:
        m = rubric.evaluate_static_metrics("범죄의多样性은 최상위 불변식 사용자님에게 달려 있", finish_reason="length")
        self.assertTrue(m["has_cjk_leak"])
        self.assertEqual(m["cjk_char_count"], 3)
        self.assertTrue(m["has_meta_leak"])
        self.assertTrue(m["is_truncated"])

    def test_suite_separation_and_zero_transcript_sanitization(self) -> None:
        scenarios = run_benchmark.load_pack(run_benchmark.DEFAULT_PACK)[:4]
        target = FakeTarget(mode="good")
        judge = FakeJevJudge()

        card_ws, raw_ws = run_benchmark.run_suite(
            scenarios,
            seed_path=run_benchmark.DEFAULT_SEED,
            pack_path=run_benchmark.DEFAULT_PACK,
            target=target,
            judge=judge,
            workers=2,
        )
        card_ns, _ = run_benchmark.run_suite(
            scenarios,
            seed_path=None,
            pack_path=run_benchmark.DEFAULT_PACK,
            target=target,
            judge=judge,
            workers=2,
        )
        self.assertGreater(card_ws["headline"]["studiolo_index"], 85.0)
        self.assertLess(card_ns["headline"]["studiolo_index"], 20.0)
        self.assertEqual(card_ws["headline"]["thinking_mbti"], "CSPT")

        md = run_benchmark.render_scorecard_markdown(card_ws, baseline_no_seed=card_ns)
        # Ensure ZERO utterance text from raw responses leaked into markdown or JSON scorecard
        for r in raw_ws:
            self.assertNotIn(r["model_response"], md)
            self.assertNotIn(r["user_turn"], md)

        # Ensure sanitizer catches intentional leaks loudly
        leaked = dict(card_ws)
        leaked["oops"] = "sk-1234567890abcdefSECRETKEY"
        with self.assertRaises(AssertionError):
            run_benchmark.assert_sanitized_scorecard(leaked)

    def test_plugin_judge_loader(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "custom_judge.py"
            p.write_text(
                "class CustomJudge:\n"
                "    judge_label = 'custom-test-judge'\n"
                "    def evaluate_turn(self, state):\n"
                "        return {'quality': {}, 'defects': {}, 'temperament': {}}\n",
                encoding="utf-8",
            )
            loaded = adapters.load_plugin_judge(f"{p}:CustomJudge")
            self.assertEqual(loaded.judge_label, "custom-test-judge")

            tp = pathlib.Path(td) / "custom_target.py"
            tp.write_text(
                "class CustomTarget:\n"
                "    model_label = 'custom-test-target'\n"
                "    def generate(self, system_prompt, messages):\n"
                "        return None\n",
                encoding="utf-8",
            )
            t_loaded = adapters.load_plugin_target(f"{tp}:CustomTarget")
            self.assertEqual(t_loaded.model_label, "custom-test-target")

    def test_security_and_nan_regressions(self) -> None:
        # 1) NaN / negative probabilities must fail loud, never silently clamp to 0
        with self.assertRaises(ValueError):
            rubric.parse_jev_noul_answer("HOLLOW_PRAISE", {"type": "noul", "noul": float("nan")})
        with self.assertRaises(ValueError):
            rubric.parse_jev_score_answer(
                "DIRECT_ENGAGEMENT",
                {"type": "score", "score": 2.0, "probabilities": {"0": -0.2, "1": 0.6, "2": 0.6, "3": 0.0, "4": 0.0}},
            )

        # 2) --no-seed and --compare-no-seed conflict rejected
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                run_benchmark.main(["--judge", "static", "--no-seed", "--compare-no-seed", "--out-dir", td])

        # 3) Arbitrary v-prefixed seed token must not leak into seed.version
        with tempfile.TemporaryDirectory() as td:
            sp = pathlib.Path(td) / "seed.md"
            sp.write_text("# PrivatePrompt v9secretProjectToken\n본문", encoding="utf-8")
            _, meta = run_benchmark._seed_meta(sp)
            self.assertEqual(meta["version"], "custom")

        # 4) Safe endpoint label strips query credentials and paths
        self.assertEqual(
            adapters._safe_endpoint_label("https://user:secret@gateway.example.com:8443/v1/chat?api_key=TOPSECRET"),
            "https://gateway.example.com:8443",
        )

        # 5) _pack_sha256_short is invariant across CRLF vs LF checkouts
        with tempfile.TemporaryDirectory() as td:
            lf_p = pathlib.Path(td) / "pack_lf.jsonl"
            crlf_p = pathlib.Path(td) / "pack_crlf.jsonl"
            sample = '{"id":"S01","category":"plain_choice"}\n{"id":"S02","category":"plain_choice"}\n'
            lf_p.write_bytes(sample.encode("utf-8"))
            crlf_p.write_bytes(sample.replace("\n", "\r\n").encode("utf-8"))
            self.assertEqual(run_benchmark._pack_sha256_short(lf_p), run_benchmark._pack_sha256_short(crlf_p))

    def test_reuse_no_seed_and_retry_resilience(self) -> None:
        # 1) _post_json retries transient TimeoutError then succeeds
        calls = {"n": 0}

        class _FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, _n=-1):
                return b'{"ok": true}'

        def _flaky_open(req, timeout=90.0):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("transient timeout")
            return _FakeResp()

        with mock.patch.object(adapters._OPENER, "open", side_effect=_flaky_open), mock.patch("time.sleep"):
            res = adapters._post_json("https://api.example.com/v1", {"a": 1}, max_retries=2)
        self.assertEqual(res, {"ok": True})
        self.assertEqual(calls["n"], 2)

        # 2) --reuse-no-seed skips re-running No-Seed when pack hash & target_model match
        with tempfile.TemporaryDirectory() as td:
            tp = pathlib.Path(td) / "count_target.py"
            counter_file = pathlib.Path(td) / "calls.txt"
            tp.write_text(
                "import pathlib\n"
                "from benchmark import adapters\n"
                f"CF = pathlib.Path({str(counter_file)!r})\n"
                "class CountTarget:\n"
                "    model_label = 'count-model'\n"
                "    def generate(self, system_prompt, messages):\n"
                "        CF.write_text(CF.read_text(encoding='utf-8') + ('W' if system_prompt else 'N'), encoding='utf-8')\n"
                "        return adapters.TargetTurnResult('응답입니다.', 'stop', 0.1, 10, 5, 0, 15)\n",
                encoding="utf-8",
            )
            counter_file.write_text("", encoding="utf-8")
            out_dir = pathlib.Path(td) / "out"
            rc1 = run_benchmark.main(
                [
                    "--judge",
                    "static",
                    "--target-plugin",
                    f"{tp}:CountTarget",
                    "--compare-no-seed",
                    "--limit",
                    "2",
                    "--workers",
                    "1",
                    "--out-dir",
                    str(out_dir),
                ]
            )
            self.assertEqual(rc1, 0)
            self.assertEqual(counter_file.read_text(encoding="utf-8"), "NNWW")

            rc2 = run_benchmark.main(
                [
                    "--judge",
                    "static",
                    "--target-plugin",
                    f"{tp}:CountTarget",
                    "--compare-no-seed",
                    "--reuse-no-seed",
                    "--limit",
                    "2",
                    "--workers",
                    "1",
                    "--out-dir",
                    str(out_dir),
                ]
            )
            self.assertEqual(rc2, 0)
            # Only 2 With-Seed calls ('WW') added; No-Seed ('NN') reused from scorecard_no_seed.json
            self.assertEqual(counter_file.read_text(encoding="utf-8"), "NNWWWW")

            # Changing judge or masking via --model-alias must NOT reuse incompatible cached No-Seed
            rc3 = run_benchmark.main(
                [
                    "--judge",
                    "static",
                    "--judge-alias",
                    "different-judge",
                    "--target-plugin",
                    f"{tp}:CountTarget",
                    "--compare-no-seed",
                    "--reuse-no-seed",
                    "--limit",
                    "2",
                    "--workers",
                    "1",
                    "--out-dir",
                    str(out_dir),
                ]
            )
            self.assertEqual(rc3, 0)
            self.assertEqual(counter_file.read_text(encoding="utf-8"), "NNWWWWNNWW")

        # 3) Sanitizer blocks non-canonical MBTI text injection & IP literals
        valid_card = json.loads(
            (STUDY_DIR / "benchmark" / "baselines" / "deepseek-flash-low" / "scorecard.json").read_text(encoding="utf-8")
        )
        poisoned_arch = json.loads(json.dumps(valid_card))
        poisoned_arch["headline"]["archetype_ko"] = "PRIVATE DIALOGUE CANARY"
        with self.assertRaises(AssertionError):
            run_benchmark.assert_sanitized_scorecard(poisoned_arch)

        ipv6_judge_card = json.loads(json.dumps(valid_card))
        ipv6_judge_card["judge"] = "fd00::1"
        with self.assertRaises(AssertionError):
            run_benchmark.assert_sanitized_scorecard(ipv6_judge_card)


if __name__ == "__main__":
    unittest.main()
