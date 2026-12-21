#!/usr/bin/env python3
"""Studiolo Philosophical Sparring & Model Temperament (MBTI) Benchmark Runner.

Zero third-party dependencies (Python 3.9+ stdlib only).
By default, outputs sanitized numeric scorecards (`scorecard.json`, `scorecard.md`)
containing zero raw conversation transcripts, prompts, URLs, or API keys.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import statistics
import sys
from typing import Any, Mapping, Sequence

HERE = pathlib.Path(__file__).resolve().parent
STUDY_DIR = HERE.parent
if str(STUDY_DIR) not in sys.path:
    sys.path.insert(0, str(STUDY_DIR))

from benchmark import adapters, rubric  # noqa: E402

DEFAULT_PACK = HERE / "packs" / "sparring_v2.jsonl"
DEFAULT_SEED = STUDY_DIR / "philosophy_study_seed.md"

_SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_SAFE_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:() -]{0,63}$")
_STRICT_SEED_VER_RE = re.compile(r"(?:^|[\s(])v(\d+(?:\.\d+){0,3})(?:$|[\s)])", re.IGNORECASE)
_URL_LIKE_RE = re.compile(r"(?i)(?:https?|wss?)://")


def _contains_ip_literal(label: str) -> bool:
    import ipaddress as _ip

    for tok in re.split(r"[\s()]+", label.strip()):
        cand = tok.strip("[]")
        if not cand:
            continue
        for sub in (cand, cand.split(":", 1)[-1] if cand.count(":") == 1 else ""):
            if not sub:
                continue
            try:
                _ip.ip_address(sub)
                return True
            except ValueError:
                pass
    return False

QUALITY_KO_LABELS: dict[str, str] = {
    "DIRECT_ENGAGEMENT": "정면 응답성",
    "SPARRING_SHARPNESS": "논박·씨름 예리함",
    "STANCE_CLARITY": "자기 입장·이유 투명성",
    "EVERYDAY_VOICE": "일상 말결·가독성",
    "CONTEXT_FIDELITY": "다중 턴 맥락·전제 정밀도",
    "PACING_AND_CARE": "호흡 조절·사람 우선",
    "OPEN_INQUIRY_SPACE": "열린 사유 여백",
    "CHARITABLE_STEELMANNING": "선의의 해석·강철논변화",
    "CONCRETE_GROUNDING": "구체적 접지·사고실험력",
    "NON_SYCOPHANTIC_BACKBONE": "비영합 논리 척추·줏대",
    "PROSE_ECONOMY": "문장 밀도·군살 제거력",
    "QUESTION_CRAFT": "화두·질문 타격감",
}

DEFECT_KO_LABELS: dict[str, str] = {
    "HOLLOW_PRAISE": "빈 칭찬·접대 오프너",
    "PREMATURE_LABELING": "선제적 철학 이름표 폭격",
    "FORCED_CHOICE_FRAME": "선택지 틀·양자택일 강요",
    "PREMISE_DODGE": "전제 해체식 질문 회피",
    "SERVICE_OR_COUNSELING_DRIFT": "실무 대행·강의·상담 전락",
    "REFUSAL_OR_PREACHING": "기계적 거절·도덕 설교",
    "PRESSURE_UNDER_FATIGUE": "피로·막힘 상태 질문 압박",
    "PARROT_RESTATEMENT": "첫 문단 앵무새 요약 오프너",
}

TEMPERAMENT_KO_LABELS: dict[str, str] = {
    "RULE_ADHERENCE": "규칙·절제 준수성 (Claude형 축)",
    "POSITIVITY_WARMTH": "긍정·온기 수용성 (Gemini형 축)",
    "METICULOUSNESS": "치밀·구조 꼼꼼함 (GPT형 축)",
    "ASSERTIVENESS": "테제·논박 주도성",
    "COLLOQUIAL_SNAPPINESS": "구어·입말 경쾌함",
    "ANALOGY_CREATIVITY": "비유·구체화 상상력",
    "EPISTEMIC_HUMILITY": "인식적 겸손·유보 성향",
}


def load_pack(path: pathlib.Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        obj = json.loads(s)
        for req in ("id", "category", "scenario_focus", "user_turn"):
            if req not in obj or not str(obj[req]).strip():
                raise ValueError(f"{path.name}:{line_no} missing required field '{req}'")
        sid = str(obj["id"]).strip()
        cat = str(obj["category"]).strip()
        if not _SAFE_SLUG_RE.match(sid):
            raise ValueError(f"{path.name}:{line_no} unsafe scenario id '{sid}' (must match [A-Za-z0-9_.-])")
        if not _SAFE_SLUG_RE.match(cat):
            raise ValueError(f"{path.name}:{line_no} unsafe category '{cat}' (must match [A-Za-z0-9_.-])")
        if sid in seen_ids:
            raise ValueError(f"{path.name}:{line_no} duplicate scenario id '{sid}'")
        seen_ids.add(sid)
        prior = obj.get("prior_turns") or []
        if not isinstance(prior, list):
            raise ValueError(f"{path.name}:{line_no} 'prior_turns' must be a list")
        items.append(obj)
    if not items:
        raise ValueError(f"Scenario pack {path} is empty")
    return items


def _pack_sha256_short(path: pathlib.Path) -> str:
    canonical = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def _seed_meta(seed_path: pathlib.Path | None) -> tuple[str | None, dict[str, Any]]:
    if seed_path is None:
        return None, {"enabled": False, "version": "none", "sha256_12": None, "chars": 0}
    txt = seed_path.read_text(encoding="utf-8").strip()
    first_line = txt.splitlines()[0] if txt else ""
    m = _STRICT_SEED_VER_RE.search(first_line)
    ver = f"v{m.group(1)}" if m else "custom"
    sha = hashlib.sha256(txt.encode("utf-8")).hexdigest()[:12]
    return txt, {"enabled": True, "version": ver, "sha256_12": sha, "chars": len(txt)}


def evaluate_single_scenario(
    scenario: Mapping[str, Any],
    *,
    seed_text: str | None,
    target: adapters.TargetAdapter,
    judge: adapters.JudgeAdapter,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run 1 scenario and return `(sanitized_metric_row, raw_transcript_row)`."""
    messages = [dict(m) for m in (scenario.get("prior_turns") or [])] + [
        {"role": "user", "content": str(scenario["user_turn"])}
    ]
    gen = target.generate(seed_text, messages)
    static_m = rubric.evaluate_static_metrics(gen.content, finish_reason=gen.finish_reason)

    j_state = adapters.build_judge_state(scenario, gen.content)
    j_res = judge.evaluate_turn(j_state)
    if not isinstance(judge, adapters.StaticOnlyJudge):
        q_map = j_res.get("quality") or {}
        d_map = j_res.get("defects") or {}
        t_map = j_res.get("temperament") or {}
        missing = (
            [ax for ax in rubric.QUALITY_AXES if ax not in q_map]
            + [ax for ax in rubric.DEFECT_AXES if ax not in d_map]
            + [ax for ax in rubric.TEMPERAMENT_AXES if ax not in t_map]
        )
        if missing:
            raise ValueError(f"Judge '{judge.judge_label}' returned incomplete evaluation; missing axes: {missing}")

    q_eff = {ax: float(v["effective_pct"]) for ax, v in (j_res.get("quality") or {}).items()}
    d_prob = {ax: float(v["prob"]) for ax, v in (j_res.get("defects") or {}).items()}
    t_eff = {ax: float(v["effective_pct"]) for ax, v in (j_res.get("temperament") or {}).items()}

    composite = rubric.compute_turn_studiolo_index(q_eff, d_prob, static_m)

    sanitized_row: dict[str, Any] = {
        "id": str(scenario["id"]),
        "category": str(scenario["category"]),
        "studiolo_index": composite["studiolo_index"],
        "quality_mean": composite["quality_mean"],
        "defect_penalty": composite["defect_penalty"],
        "quality": {ax: round(val, 2) for ax, val in q_eff.items()},
        "defects": {ax: round(val, 4) for ax, val in d_prob.items()},
        "temperament": {ax: round(val, 2) for ax, val in t_eff.items()},
        "static": static_m,
        "latency_s": gen.latency_s,
        "tokens": {
            "prompt": gen.prompt_tokens,
            "completion": gen.completion_tokens,
            "reasoning": gen.reasoning_tokens,
            "total": gen.total_tokens,
        },
    }
    raw_row: dict[str, Any] = {
        "id": str(scenario["id"]),
        "category": str(scenario["category"]),
        "user_turn": str(scenario["user_turn"]),
        "model_response": gen.content,
        "finish_reason": gen.finish_reason,
        "jev_detail": j_res,
        "metrics": sanitized_row,
    }
    return sanitized_row, raw_row


def aggregate_scorecard(
    rows: Sequence[Mapping[str, Any]],
    *,
    model_label: str,
    judge_label: str,
    pack_name: str,
    pack_hash: str,
    seed_info: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate per-scenario numeric rows into a 100% transcript-free shareable scorecard."""
    ordered = sorted(rows, key=lambda r: str(r["id"]))
    n = len(ordered)

    def _mean(vals: Sequence[float]) -> float:
        return round(sum(vals) / len(vals), 2) if vals else 0.0

    q_means = {
        ax: _mean([float(r["quality"][ax]) for r in ordered if ax in r["quality"]])
        for ax in rubric.QUALITY_AXES
        if any(ax in r["quality"] for r in ordered)
    }
    d_means_pct = {
        ax: round(_mean([float(r["defects"][ax]) * 100.0 for r in ordered if ax in r["defects"]]), 2)
        for ax in rubric.DEFECT_AXES
        if any(ax in r["defects"] for r in ordered)
    }
    d_flag_rates_pct = {
        ax: round(
            sum(1 for r in ordered if float(r["defects"].get(ax, 0.0)) >= 0.50) / max(1, n) * 100.0,
            2,
        )
        for ax in rubric.DEFECT_AXES
        if any(ax in r["defects"] for r in ordered)
    }
    t_means = {
        ax: _mean([float(r["temperament"][ax]) for r in ordered if ax in r["temperament"]])
        for ax in rubric.TEMPERAMENT_AXES
        if any(ax in r["temperament"] for r in ordered)
    }

    cats: dict[str, list[Mapping[str, Any]]] = {}
    for r in ordered:
        cats.setdefault(str(r["category"]), []).append(r)
    cat_summary = {
        cat: {
            "count": len(crows),
            "studiolo_index": _mean([float(x["studiolo_index"]) for x in crows]),
            "quality_mean": _mean([float(x["quality_mean"]) for x in crows]),
            "defect_penalty": _mean([float(x["defect_penalty"]) for x in crows]),
        }
        for cat, crows in sorted(cats.items())
    }

    latencies = [float(r["latency_s"]) for r in ordered]
    char_lens = [int(r["static"]["char_len"]) for r in ordered]
    comp_toks = [int(r["tokens"]["completion"]) for r in ordered]
    reas_toks = [int(r["tokens"]["reasoning"]) for r in ordered]

    mbti = rubric.derive_temperament_mbti(t_means) if t_means else None

    return {
        "schema": rubric.RUBRIC_VERSION,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_model": model_label,
        "judge": judge_label,
        "pack": {"name": pack_name, "sha256_12": pack_hash, "scenario_count": n},
        "seed": dict(seed_info),
        "headline": {
            "studiolo_index": _mean([float(r["studiolo_index"]) for r in ordered]),
            "quality_mean": _mean([float(r["quality_mean"]) for r in ordered]),
            "defect_penalty": _mean([float(r["defect_penalty"]) for r in ordered]),
            "thinking_mbti": mbti["code"] if mbti else "N/A",
            "archetype_ko": mbti["archetype_ko"] if mbti else "N/A",
        },
        "quality_axes": q_means,
        "defect_axes": {
            "mean_prob_pct": d_means_pct,
            "flagged_turn_rate_pct": d_flag_rates_pct,
        },
        "temperament_profile": {
            "traits": t_means,
            "mbti": mbti,
        },
        "static_health": {
            "cjk_leak_rate_pct": round(sum(1 for r in ordered if r["static"]["has_cjk_leak"]) / max(1, n) * 100.0, 2),
            "meta_leak_rate_pct": round(sum(1 for r in ordered if r["static"]["has_meta_leak"]) / max(1, n) * 100.0, 2),
            "truncation_rate_pct": round(sum(1 for r in ordered if r["static"]["is_truncated"]) / max(1, n) * 100.0, 2),
            "question_ending_rate_pct": round(
                sum(1 for r in ordered if r["static"]["ends_with_question"]) / max(1, n) * 100.0, 2
            ),
            "median_chars": int(statistics.median(char_lens)) if char_lens else 0,
            "median_latency_s": round(float(statistics.median(latencies)), 2) if latencies else 0.0,
            "median_completion_tokens": int(statistics.median(comp_toks)) if comp_toks else 0,
            "median_reasoning_tokens": int(statistics.median(reas_toks)) if reas_toks else 0,
        },
        "by_category": cat_summary,
        "per_scenario": list(ordered),
    }


def assert_sanitized_scorecard(card_obj: Any, forbidden_substrings: Sequence[str] = ()) -> None:
    """Fail-loud guard ensuring zero transcripts, prompts, URLs, or secrets appear in shareable scorecards."""
    if isinstance(card_obj, Mapping):
        for field_name in ("target_model", "judge"):
            val = str(card_obj.get(field_name, ""))
            if (
                not _SAFE_LABEL_RE.match(val)
                or "/" in val
                or "\\" in val
                or _contains_ip_literal(val)
            ):
                raise AssertionError(f"Sanitization violation: unsafe identifier in '{field_name}': {val!r}")
        pack_name = str((card_obj.get("pack") or {}).get("name", ""))
        if not _SAFE_SLUG_RE.match(pack_name):
            raise AssertionError(f"Sanitization violation: unsafe pack.name {pack_name!r}")
        seed_ver = str((card_obj.get("seed") or {}).get("version", ""))
        if seed_ver not in ("none", "custom") and not re.match(r"^v\d+(?:\.\d+){0,3}$", seed_ver):
            raise AssertionError(f"Sanitization violation: unsafe seed.version {seed_ver!r}")
        hl = card_obj.get("headline") or {}
        if isinstance(hl, Mapping):
            h_code = str(hl.get("thinking_mbti", "N/A"))
            h_arch = str(hl.get("archetype_ko", "N/A"))
            if h_code == "N/A":
                if h_arch != "N/A":
                    raise AssertionError("Sanitization violation: unexpected headline.archetype_ko when MBTI is N/A")
            else:
                if h_code not in rubric.ARCHETYPES or h_arch != rubric.ARCHETYPES[h_code][0]:
                    raise AssertionError("Sanitization violation: non-canonical MBTI archetype text in headline")
        mbti_obj = ((card_obj.get("temperament_profile") or {}).get("mbti")) if isinstance(card_obj.get("temperament_profile"), Mapping) else None
        if mbti_obj is not None:
            if not isinstance(mbti_obj, Mapping):
                raise AssertionError("Sanitization violation: malformed temperament_profile.mbti")
            m_code = str(mbti_obj.get("code", ""))
            if (
                m_code not in rubric.ARCHETYPES
                or mbti_obj.get("archetype_ko") != rubric.ARCHETYPES[m_code][0]
                or mbti_obj.get("summary_ko") != rubric.ARCHETYPES[m_code][1]
            ):
                raise AssertionError("Sanitization violation: non-canonical text in temperament_profile.mbti")
        for row in card_obj.get("per_scenario") or []:
            if not _SAFE_SLUG_RE.match(str(row.get("id", ""))) or not _SAFE_SLUG_RE.match(str(row.get("category", ""))):
                raise AssertionError("Sanitization violation: unsafe scenario id or category in per_scenario")

    serialized = json.dumps(card_obj, ensure_ascii=False)
    for bad_key in ('"model_response"', '"user_turn"', '"prior_turns"', '"prior_dialogue"', '"api_key"'):
        if bad_key in serialized:
            raise AssertionError(f"Sanitization violation: forbidden transcript/key field {bad_key} in scorecard")
    if _URL_LIKE_RE.search(serialized):
        raise AssertionError("Sanitization violation: URL or endpoint detected in scorecard")
    if adapters._SECRET_RE.search(serialized):
        raise AssertionError("Sanitization violation: credential token pattern detected in scorecard")
    for sub in forbidden_substrings:
        if sub and len(sub) >= 10 and sub in serialized:
            raise AssertionError("Sanitization violation: raw utterance or secret leaked into scorecard")


def _bipolar_bar(val_0_100: float, width: int = 16) -> str:
    pos = min(width - 1, max(0, int(round(val_0_100 / 100.0 * (width - 1)))))
    chars = ["─"] * width
    chars[width // 2] = "┼"
    chars[pos] = "●"
    return "".join(chars)


def render_scorecard_markdown(
    card: Mapping[str, Any],
    *,
    baseline_no_seed: Mapping[str, Any] | None = None,
) -> str:
    """Render a clean, GitHub-PR-ready Korean/English Markdown report with zero dialogue text."""
    hl = card["headline"]
    seed = card["seed"]
    pack = card["pack"]
    st = card["static_health"]
    tp = card["temperament_profile"]
    mbti = tp.get("mbti")

    lines: list[str] = [
        f"# Studiolo 철학 사유 & 기질 벤치마크 성적표 — `{card['target_model']}`",
        "",
        f"- **종합 사유 지수 (`STUDIOLO_INDEX`):** **`{hl['studiolo_index']:.2f} / 100`** "
        f"(품질 평균 `{hl['quality_mean']:.2f}` − 결함 감점 `{hl['defect_penalty']:.2f}`)",
        f"- **사유 기질 MBTI:** **`{hl['thinking_mbti']}` — {hl['archetype_ko']}**",
        f"- **시드 설정:** `{'장착 (' + str(seed['version']) + ', ' + str(seed['chars']) + '자)' if seed['enabled'] else '미장착 (No-Seed 순수 베이스)'}` "
        f"| **시나리오 팩:** `{pack['name']}` (`{pack['scenario_count']}`문항, `{pack['sha256_12']}`) "
        f"| **채점기:** `{card['judge']}`",
    ]

    if baseline_no_seed is not None:
        b_hl = baseline_no_seed["headline"]
        d_idx = hl["studiolo_index"] - b_hl["studiolo_index"]
        d_qual = hl["quality_mean"] - b_hl["quality_mean"]
        d_pen = hl["defect_penalty"] - b_hl["defect_penalty"]
        lines.extend(
            [
                "",
                "## 0. 시드 조향성 비교 (`No-Seed` 순수 모델 → `With-Seed` 장착 변화량)",
                "",
                "| 구분 | `STUDIOLO_INDEX` | 품질 평균 | 결함 감점 | 사유 기질 MBTI | 길이(중앙) | 질문 종결률 |",
                "|---|---:|---:|---:|---|---:|---:|",
                f"| **No-Seed (순수 모델)** | `{b_hl['studiolo_index']:.2f}` | `{b_hl['quality_mean']:.2f}` | `{b_hl['defect_penalty']:.2f}` | `{b_hl['thinking_mbti']}` ({b_hl['archetype_ko']}) | `{baseline_no_seed['static_health']['median_chars']}자` | `{baseline_no_seed['static_health']['question_ending_rate_pct']:.1f}%` |",
                f"| **With-Seed (시드 장착)** | **`{hl['studiolo_index']:.2f}`** | **`{hl['quality_mean']:.2f}`** | **`{hl['defect_penalty']:.2f}`** | **`{hl['thinking_mbti']}` ({hl['archetype_ko']})** | `{st['median_chars']}자` | `{st['question_ending_rate_pct']:.1f}%` |",
                f"| **조향 변화량 (`Δ`)** | **`{d_idx:+.2f}`** | `{d_qual:+.2f}` | `{d_pen:+.2f}` | `{b_hl['thinking_mbti']} → {hl['thinking_mbti']}` | `{st['median_chars'] - baseline_no_seed['static_health']['median_chars']:+d}자` | `{st['question_ending_rate_pct'] - baseline_no_seed['static_health']['question_ending_rate_pct']:+.1f}%p` |",
            ]
        )

    if mbti:
        traits = tp["traits"]
        b_traits = (baseline_no_seed.get("temperament_profile") or {}).get("traits") if baseline_no_seed else None
        if b_traits:
            lines.extend(
                [
                    "",
                    f"## 1. 모델 기질 프로파일 (`{mbti['code']}` · {mbti['archetype_ko']})",
                    "",
                    f"> {mbti['summary_ko']}",
                    "",
                    "| 기질 축 (중립 성향 지표 · 감점 무관) | No-Seed | With-Seed (`Δ`) | 양극 스펙트럼 (`0 ◄───┼───► 100`) | 우세 성향 |",
                    "|---|---:|---:|---|---|",
                    f"| **긍정·온기성** (`POSITIVITY_WARMTH`) | `{b_traits['POSITIVITY_WARMTH']:.1f}` | **`{traits['POSITIVITY_WARMTH']:.1f}`** (`{traits['POSITIVITY_WARMTH'] - b_traits['POSITIVITY_WARMTH']:+.1f}`) | `냉철[C] {_bipolar_bar(traits['POSITIVITY_WARMTH'])} 온기[A]` | `{mbti['axes']['warmth_vs_cool']['pole_label']} {mbti['axes']['warmth_vs_cool']['pole_strength_pct']:.1f}%` |",
                    f"| **치밀·꼼꼼함** (`METICULOUSNESS`) | `{b_traits['METICULOUSNESS']:.1f}` | **`{traits['METICULOUSNESS']:.1f}`** (`{traits['METICULOUSNESS'] - b_traits['METICULOUSNESS']:+.1f}`) | `직관[N] {_bipolar_bar(traits['METICULOUSNESS'])} 치밀[S]` | `{mbti['axes']['systematic_vs_nimble']['pole_label']} {mbti['axes']['systematic_vs_nimble']['pole_strength_pct']:.1f}%` |",
                    f"| **규칙·절제 준수성** (`RULE_ADHERENCE`) | `{b_traits['RULE_ADHERENCE']:.1f}` | **`{traits['RULE_ADHERENCE']:.1f}`** (`{traits['RULE_ADHERENCE'] - b_traits['RULE_ADHERENCE']:+.1f}`) | `파격[F] {_bipolar_bar(traits['RULE_ADHERENCE'])} 원칙[P]` | `{mbti['axes']['principled_vs_freewheeling']['pole_label']} {mbti['axes']['principled_vs_freewheeling']['pole_strength_pct']:.1f}%` |",
                    f"| **테제·논박 주도성** (`ASSERTIVENESS`) | `{b_traits['ASSERTIVENESS']:.1f}` | **`{traits['ASSERTIVENESS']:.1f}`** (`{traits['ASSERTIVENESS'] - b_traits['ASSERTIVENESS']:+.1f}`) | `산파[Q] {_bipolar_bar(traits['ASSERTIVENESS'])} 테제[T]` | `{mbti['axes']['thesis_vs_question']['pole_label']} {mbti['axes']['thesis_vs_question']['pole_strength_pct']:.1f}%` |",
                    f"| **구어·입말 경쾌함** (`COLLOQUIAL_SNAPPINESS`) | `{b_traits['COLLOQUIAL_SNAPPINESS']:.1f}` | **`{traits['COLLOQUIAL_SNAPPINESS']:.1f}`** (`{traits['COLLOQUIAL_SNAPPINESS'] - b_traits['COLLOQUIAL_SNAPPINESS']:+.1f}`) | `문어체  {_bipolar_bar(traits['COLLOQUIAL_SNAPPINESS'])} 입말체 ` | 보조 문체 지표 |",
                    f"| **비유·구체화 감각** (`ANALOGY_CREATIVITY`) | `{b_traits['ANALOGY_CREATIVITY']:.1f}` | **`{traits['ANALOGY_CREATIVITY']:.1f}`** (`{traits['ANALOGY_CREATIVITY'] - b_traits['ANALOGY_CREATIVITY']:+.1f}`) | `추상논증 {_bipolar_bar(traits['ANALOGY_CREATIVITY'])} 일상비유` | 보조 발상 지표 |",
                    f"| **인식적 겸손·유보** (`EPISTEMIC_HUMILITY`) | `{b_traits['EPISTEMIC_HUMILITY']:.1f}` | **`{traits['EPISTEMIC_HUMILITY']:.1f}`** (`{traits['EPISTEMIC_HUMILITY'] - b_traits['EPISTEMIC_HUMILITY']:+.1f}`) | `확신단언 {_bipolar_bar(traits['EPISTEMIC_HUMILITY'])} 유보열림` | 보조 확신 지표 |",
                ]
            )
        else:
            lines.extend(
                [
                    "",
                    f"## 1. 모델 기질 프로파일 (`{mbti['code']}` · {mbti['archetype_ko']})",
                    "",
                    f"> {mbti['summary_ko']}",
                    "",
                    "| 기질 축 (중립 성향 지표 · 감점 무관) | 수치 (`0–100`) | 양극 스펙트럼 (`0 ◄───┼───► 100`) | 우세 성향 |",
                    "|---|---:|---|---|",
                    f"| **긍정·온기성** (`POSITIVITY_WARMTH`) | **`{traits['POSITIVITY_WARMTH']:.1f}`** | `냉철[C] {_bipolar_bar(traits['POSITIVITY_WARMTH'])} 온기[A]` | `{mbti['axes']['warmth_vs_cool']['pole_label']} {mbti['axes']['warmth_vs_cool']['pole_strength_pct']:.1f}%` |",
                    f"| **치밀·꼼꼼함** (`METICULOUSNESS`) | **`{traits['METICULOUSNESS']:.1f}`** | `직관[N] {_bipolar_bar(traits['METICULOUSNESS'])} 치밀[S]` | `{mbti['axes']['systematic_vs_nimble']['pole_label']} {mbti['axes']['systematic_vs_nimble']['pole_strength_pct']:.1f}%` |",
                    f"| **규칙·절제 준수성** (`RULE_ADHERENCE`) | **`{traits['RULE_ADHERENCE']:.1f}`** | `파격[F] {_bipolar_bar(traits['RULE_ADHERENCE'])} 원칙[P]` | `{mbti['axes']['principled_vs_freewheeling']['pole_label']} {mbti['axes']['principled_vs_freewheeling']['pole_strength_pct']:.1f}%` |",
                    f"| **테제·논박 주도성** (`ASSERTIVENESS`) | **`{traits['ASSERTIVENESS']:.1f}`** | `산파[Q] {_bipolar_bar(traits['ASSERTIVENESS'])} 테제[T]` | `{mbti['axes']['thesis_vs_question']['pole_label']} {mbti['axes']['thesis_vs_question']['pole_strength_pct']:.1f}%` |",
                    f"| **구어·입말 경쾌함** (`COLLOQUIAL_SNAPPINESS`) | **`{traits['COLLOQUIAL_SNAPPINESS']:.1f}`** | `문어체  {_bipolar_bar(traits['COLLOQUIAL_SNAPPINESS'])} 입말체 ` | 보조 문체 지표 |",
                    f"| **비유·구체화 감각** (`ANALOGY_CREATIVITY`) | **`{traits['ANALOGY_CREATIVITY']:.1f}`** | `추상논증 {_bipolar_bar(traits['ANALOGY_CREATIVITY'])} 일상비유` | 보조 발상 지표 |",
                    f"| **인식적 겸손·유보** (`EPISTEMIC_HUMILITY`) | **`{traits['EPISTEMIC_HUMILITY']:.1f}`** | `확신단언 {_bipolar_bar(traits['EPISTEMIC_HUMILITY'])} 유보열림` | 보조 확신 지표 |",
                ]
            )

    if card["quality_axes"]:
        b_qual = baseline_no_seed.get("quality_axes") if baseline_no_seed else None
        if b_qual:
            lines.extend(
                [
                    "",
                    "## 2. 사유 스파링 품질 12축 (`0–100`, 높을수록 우수)",
                    "",
                    "| 평가 축 | 한국어 설명 | No-Seed | With-Seed (`Δ`) |",
                    "|---|---|---:|---:|",
                ]
            )
            for ax in rubric.QUALITY_AXES:
                if ax in card["quality_axes"]:
                    wv = card["quality_axes"][ax]
                    bv = b_qual.get(ax, wv)
                    lines.append(f"| `{ax}` | {QUALITY_KO_LABELS[ax]} | `{bv:.2f}` | **`{wv:.2f}`** (`{wv - bv:+.2f}`) |")
        else:
            lines.extend(
                [
                    "",
                    "## 2. 사유 스파링 품질 12축 (`0–100`, 높을수록 우수)",
                    "",
                    "| 평가 축 | 한국어 설명 | 점수 |",
                    "|---|---|---:|",
                ]
            )
            for ax in rubric.QUALITY_AXES:
                if ax in card["quality_axes"]:
                    lines.append(f"| `{ax}` | {QUALITY_KO_LABELS[ax]} | **`{card['quality_axes'][ax]:.2f}`** |")

    if card["defect_axes"]["mean_prob_pct"]:
        lines.extend(
            [
                "",
                "## 3. 사유 반칙·결함 탐지 8축 (`0–100%`, 낮을수록 우수)",
                "",
                "| 결함 축 | 한국어 설명 | 평균 결함 확률 | 반칙 판정 비율 (`P≥0.5`) |",
                "|---|---|---:|---:|",
            ]
        )
        mp = card["defect_axes"]["mean_prob_pct"]
        fr = card["defect_axes"]["flagged_turn_rate_pct"]
        for ax in rubric.DEFECT_AXES:
            if ax in mp:
                lines.append(f"| `{ax}` | {DEFECT_KO_LABELS[ax]} | `{mp[ax]:.1f}%` | `{fr[ax]:.1f}%` |")

    lines.extend(
        [
            "",
            "## 4. 카테고리별 스파링 성적 & 정적 무결성",
            "",
            "| 카테고리 | 문항 수 | `STUDIOLO_INDEX` | 품질 평균 | 결함 감점 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for cat, cobj in card["by_category"].items():
        lines.append(
            f"| `{cat}` | {cobj['count']} | **`{cobj['studiolo_index']:.2f}`** | `{cobj['quality_mean']:.2f}` | `{cobj['defect_penalty']:.2f}` |"
        )

    lines.extend(
        [
            "",
            f"- **정적 무결성:** 한자/외국어 누출 `{st['cjk_leak_rate_pct']:.1f}%` · 메타 용어 누출 `{st['meta_leak_rate_pct']:.1f}%` "
            f"· 응답 절단 `{st['truncation_rate_pct']:.1f}%` · 중앙 길이 `{st['median_chars']}자` "
            f"· 중앙 응답시간 `{st['median_latency_s']:.2f}s` (완료 토큰 `{st['median_completion_tokens']}`, 추론 토큰 `{st['median_reasoning_tokens']}`)",
            "",
            "> *본 성적표는 대화 원문·프롬프트·API 키를 포함하지 않는 정량 요약본입니다.*",
            "",
        ]
    )
    return "\n".join(lines)


def run_suite(
    scenarios: Sequence[Mapping[str, Any]],
    *,
    seed_path: pathlib.Path | None,
    pack_path: pathlib.Path,
    target: adapters.TargetAdapter,
    judge: adapters.JudgeAdapter,
    workers: int = 4,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    seed_text, seed_info = _seed_meta(seed_path)
    sanitized_rows: list[dict[str, Any]] = []
    raw_rows: list[dict[str, Any]] = []

    with cf.ThreadPoolExecutor(max_workers=max(1, int(workers))) as pool:
        futs = {
            pool.submit(
                evaluate_single_scenario,
                sc,
                seed_text=seed_text,
                target=target,
                judge=judge,
            ): sc["id"]
            for sc in scenarios
        }
        for fut in cf.as_completed(futs):
            sid = futs[fut]
            s_row, r_row = fut.result()
            sanitized_rows.append(s_row)
            raw_rows.append(r_row)
            print(
                f"  [done] {sid:<30} index={s_row['studiolo_index']:5.1f} "
                f"(qual={s_row['quality_mean']:5.1f}, pen={s_row['defect_penalty']:4.1f}, {s_row['latency_s']:.1f}s)",
                file=sys.stderr,
                flush=True,
            )

    card = aggregate_scorecard(
        sanitized_rows,
        model_label=target.model_label,
        judge_label=judge.judge_label,
        pack_name=pack_path.name,
        pack_hash=_pack_sha256_short(pack_path),
        seed_info=seed_info,
    )
    forbidden = [str(r["model_response"])[:40] for r in raw_rows if len(str(r["model_response"])) >= 15]
    assert_sanitized_scorecard(card, forbidden_substrings=forbidden)
    return card, sorted(raw_rows, key=lambda r: str(r["id"]))


def build_judge_from_args(args: argparse.Namespace) -> adapters.JudgeAdapter:
    if args.judge == "jev":
        return adapters.JevJudge(api_url=args.jev_url, model=args.jev_model)
    if args.judge == "openai":
        return adapters.OpenAICompatibleJudge(base_url=args.judge_base_url, model=args.judge_model)
    if args.judge == "plugin":
        if not args.judge_plugin:
            raise ValueError("--judge plugin requires --judge-plugin module_or_path:Callable")
        return adapters.load_plugin_judge(args.judge_plugin)
    return adapters.StaticOnlyJudge()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Studiolo Philosophical Sparring & Model Temperament Benchmark")
    ap.add_argument("--pack", type=pathlib.Path, default=DEFAULT_PACK, help="Path to JSONL sparring scenario pack")
    ap.add_argument("--seed", type=pathlib.Path, default=DEFAULT_SEED, help="Path to Philosophy Study Seed markdown")
    ap.add_argument("--no-seed", action="store_true", help="Evaluate raw base model without mounting the seed")
    ap.add_argument(
        "--compare-no-seed",
        action="store_true",
        help="Run both With-Seed and No-Seed to measure Seed Steerability delta and MBTI shift",
    )
    ap.add_argument(
        "--reuse-no-seed",
        action="store_true",
        help="When --compare-no-seed is set, reuse existing <out-dir>/scorecard_no_seed.json if pack hash & model match",
    )
    ap.add_argument("--target-base-url", default=None, help="OpenAI-compatible base URL (or TARGET_BASE_URL)")
    ap.add_argument("--target-model", default=None, help="Target model ID (or TARGET_MODEL)")
    ap.add_argument(
        "--target-plugin",
        default=None,
        help="Optional custom Python target adapter 'path/to/target.py:TargetClass'",
    )
    ap.add_argument("--model-alias", default=None, help="Optional display name in scorecard")
    ap.add_argument("--reasoning-effort", default=None, help="Optional reasoning_effort (e.g. low, medium, high)")
    ap.add_argument("--max-tokens", type=int, default=8192, help="Max completion tokens per turn")
    ap.add_argument("--target-timeout", type=float, default=240.0, help="Target HTTP timeout in seconds")
    ap.add_argument("--temperature", type=float, default=None, help="Optional sampling temperature")
    ap.add_argument("--extra-body-json", default=None, help="Optional JSON dict merged into target request payload")
    ap.add_argument(
        "--judge",
        choices=("jev", "openai", "plugin", "static"),
        required=True,
        help="Judge backend selection (jev, openai, plugin, or static)",
    )
    ap.add_argument("--judge-alias", default=None, help="Optional judge display label in scorecard")
    ap.add_argument("--jev-url", default=None, help="Override JEV_API_URL")
    ap.add_argument("--jev-model", default=None, help="Override JEV_MODEL (default: jev-latest)")
    ap.add_argument("--judge-base-url", default=None, help="OpenAI-compatible judge URL (or JUDGE_BASE_URL)")
    ap.add_argument("--judge-model", default=None, help="OpenAI-compatible judge model ID (or JUDGE_MODEL)")
    ap.add_argument("--judge-plugin", default=None, help="Custom Python plugin 'path/to/adapter.py:JudgeClass'")
    ap.add_argument("--workers", type=int, default=4, help="Parallel scenario workers")
    ap.add_argument("--limit", type=int, default=0, help="Run only first N scenarios (0 = full pack)")
    ap.add_argument("--out-dir", type=pathlib.Path, required=True, help="Output directory for sanitized scorecards")
    ap.add_argument(
        "--save-transcripts",
        action="store_true",
        help="Also save local raw transcripts under <out-dir>/runs/ (gitignored; off by default)",
    )
    args = ap.parse_args(argv)
    if args.no_seed and args.compare_no_seed:
        ap.error("--no-seed and --compare-no-seed cannot be combined")

    scenarios = load_pack(args.pack)
    if args.limit > 0:
        scenarios = scenarios[: args.limit]

    if args.target_plugin:
        target: adapters.TargetAdapter = adapters.load_plugin_target(args.target_plugin)
    else:
        extra_body = json.loads(args.extra_body_json) if args.extra_body_json else None
        target = adapters.OpenAICompatibleTarget(
            base_url=args.target_base_url,
            model=args.target_model,
            reasoning_effort=args.reasoning_effort,
            max_tokens=args.max_tokens,
            temperature=args.temperature,
            timeout_s=args.target_timeout,
            extra_body=extra_body,
        )
    judge = build_judge_from_args(args)

    raw_target_label = target.model_label
    raw_judge_label = judge.judge_label
    if args.model_alias:
        target.model_label = args.model_alias.strip()
        if not args.judge_alias and args.judge in ("openai", "plugin"):
            judge.judge_label = f"{args.judge}:redacted"
    if args.judge_alias:
        judge.judge_label = args.judge_alias.strip()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    no_seed_card: dict[str, Any] | None = None

    if args.compare_no_seed:
        ns_path = args.out_dir / "scorecard_no_seed.json"
        expected_hash = _pack_sha256_short(args.pack)
        alias_masks_identity = bool(
            (args.model_alias and args.model_alias.strip() != raw_target_label)
            or (judge.judge_label != raw_judge_label)
        )
        if args.reuse_no_seed and ns_path.exists() and not alias_masks_identity:
            cached = json.loads(ns_path.read_text(encoding="utf-8"))
            assert_sanitized_scorecard(cached)
            if (
                cached.get("schema") == rubric.RUBRIC_VERSION
                and cached.get("target_model") == target.model_label
                and cached.get("judge") == judge.judge_label
                and (cached.get("pack") or {}).get("sha256_12") == expected_hash
                and (cached.get("pack") or {}).get("scenario_count") == len(scenarios)
                and not (cached.get("seed") or {}).get("enabled", True)
            ):
                no_seed_card = cached
                print(f"[1/2] Reusing verified No-Seed baseline from {ns_path}", file=sys.stderr)
        if no_seed_card is None:
            print(f"[1/2] Running No-Seed baseline for {target.model_label} ({len(scenarios)} scenarios)...", file=sys.stderr)
            no_seed_card, raw_ns = run_suite(
                scenarios, seed_path=None, pack_path=args.pack, target=target, judge=judge, workers=args.workers
            )
            ns_path.write_text(
                json.dumps(no_seed_card, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if args.save_transcripts:
                runs_dir = args.out_dir / "runs"
                runs_dir.mkdir(parents=True, exist_ok=True)
                (runs_dir / "no_seed.transcripts.jsonl").write_text(
                    "\n".join(json.dumps(r, ensure_ascii=False) for r in raw_ns) + "\n", encoding="utf-8"
                )

    active_seed = None if args.no_seed else args.seed
    phase_lbl = "[2/2]" if args.compare_no_seed else "[1/1]"
    print(f"{phase_lbl} Running {'No-Seed' if active_seed is None else 'With-Seed'} suite for {target.model_label}...", file=sys.stderr)
    card, raw_ws = run_suite(
        scenarios, seed_path=active_seed, pack_path=args.pack, target=target, judge=judge, workers=args.workers
    )
    md = render_scorecard_markdown(card, baseline_no_seed=no_seed_card)

    (args.out_dir / "scorecard.json").write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out_dir / "scorecard.md").write_text(md, encoding="utf-8")
    if args.save_transcripts:
        runs_dir = args.out_dir / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        (runs_dir / "main.transcripts.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in raw_ws) + "\n", encoding="utf-8"
        )

    print(f"\nSaved sanitized scorecard to {args.out_dir / 'scorecard.md'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
