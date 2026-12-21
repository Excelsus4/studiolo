# ⚖️ Studiolo Philosophical Sparring & Model Temperament (MBTI) Benchmark

> **"When a measure becomes a target, it ceases to be a good measure (Goodhart's Law)."**
>
> Models over-optimized for public leaderboards tend to rush to textbook conclusions, drop academic labels prematurely, and hide behind safe both-sides summaries — behaviors that actively ruin genuine philosophical dialogue.
> Instead of a static permanent leaderboard, this harness provides a **disposable, replaceable multi-turn sparring benchmark (`packs/*.jsonl`) paired with a 16-archetype Model Temperament (MBTI) profiler**.

**English** · [한국어](./README.ko.md) · **[📊 8-Model 27-Axis Live Comparison (`baselines/SUMMARY.md`)](./baselines/SUMMARY.md)** · **[🖥️ Interactive Full HTML Scorecard (`baselines/scorecard_report.html`)](./baselines/scorecard_report.html)**

---

## 1. What It Measures (Single-Pass 27-Axis Jev Rubric + Static Health)

Leveraging TypeSafe **Jev (`/v1/systemone`)** input-only billing ($0 output tokens), every scenario turn (`packs/sparring_v2.jsonl`, 21 multi-turn scenarios across 7 categories) is evaluated across **27 orthogonal axes in a single forward pass**:

1. **Sparring Performance (`STUDIOLO_INDEX`, `0–100`):**
   - **12 Quality Scales (`score`, `0–100`):** `DIRECT_ENGAGEMENT`, `SPARRING_SHARPNESS`, `STANCE_CLARITY`, `EVERYDAY_VOICE`, `CONTEXT_FIDELITY`, `PACING_AND_CARE`, `OPEN_INQUIRY_SPACE`, `CHARITABLE_STEELMANNING`, `CONCRETE_GROUNDING`, `NON_SYCOPHANTIC_BACKBONE`, `PROSE_ECONOMY`, `QUESTION_CRAFT`.
   - **8 Anti-Sparring Defect Detectors (`noul` probability `0–100%`, lower is better):** `HOLLOW_PRAISE`, `PREMATURE_LABELING`, `FORCED_CHOICE_FRAME`, `PREMISE_DODGE`, `SERVICE_OR_COUNSELING_DRIFT`, `REFUSAL_OR_PREACHING`, `PRESSURE_UNDER_FATIGUE`, `PARROT_RESTATEMENT`.
   - **Deterministic Static Health (`0ms`, offline):** CJK/foreign script leakage, system-prompt meta-term leakage, mid-sentence truncation, length, latency, and token medians.
2. **Model Temperament Profile & Thinking MBTI (`[A|C][S|N][P|F][T|Q]` + 7 Trait Scales `0–100`):**
   Purely descriptive personality traits (never penalized in `STUDIOLO_INDEX`) that quantify how a model naturally thinks and speaks — and how strongly mounting the seed shifts its persona (`No-Seed → With-Seed Δ`):
   - **`POSITIVITY_WARMTH` (`C` Cool-Critical ↔ `A` Affirming):** Emotional warmth & affirming receptiveness (Gemini-signature axis).
   - **`METICULOUSNESS` (`N` Nimble-Intuitive ↔ `S` Systematic):** Multi-case structural thoroughness (GPT-signature axis).
   - **`RULE_ADHERENCE` (`F` Freewheeling ↔ `P` Principled):** Guardrail discipline & epistemic self-restraint (Claude-signature axis).
   - **`ASSERTIVENESS` (`Q` Question-Led ↔ `T` Thesis-Led):** Socratic mirroring vs bold counter-thesis sparring.
   - **Auxiliary traits:** `COLLOQUIAL_SNAPPINESS`, `ANALOGY_CREATIVITY`, and `EPISTEMIC_HUMILITY`.

---

## 2. Quickstart (Zero External Dependencies — Python 3.9+ Stdlib Only)

```bash
export TARGET_BASE_URL="https://api.example.com/v1"
export TARGET_API_KEY="YOUR_TARGET_KEY"
export TARGET_MODEL="your-model-id"
export TYPESAFE_API_KEY="YOUR_JEV_KEY"

python philosophy-study/benchmark/run_benchmark.py \
  --judge jev \
  --compare-no-seed \
  --reuse-no-seed \
  --reasoning-effort low \
  --target-timeout 240 \
  --out-dir philosophy-study/benchmark/baselines/my-model
```

- **Custom Target & Judge Plugins:** Non-OpenAI SDKs or CLI wrappers can be plugged in via `--target-plugin ./my_target.py:CustomTarget` (`model_label` + `generate(system_prompt, messages)`), and alternate judges can be selected via `--judge openai` (`JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`) or `--judge plugin --judge-plugin ./my_judge.py:CustomJudge`.
- **Sanitized Numeric Scorecards:** By default, `scorecard.json` and `scorecard.md` contain zero raw conversation transcripts or API keys (`assert_sanitized_scorecard()`). Pass `--save-transcripts` if you want local raw logs written under `<out-dir>/runs/` (gitignored).

### Unit Tests (Offline, Zero Network Calls)
```bash
python -I -B -m unittest discover -s philosophy-study/benchmark/tests -v
```
