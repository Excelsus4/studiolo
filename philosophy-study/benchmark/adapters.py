"""Stdlib-only target & judge adapters (zero external dependencies, zero hardcoded keys).

- `OpenAICompatibleTarget`: Calls any `/chat/completions` endpoint (`TARGET_BASE_URL`, `TARGET_API_KEY`, `TARGET_MODEL`).
- `JevJudge`: Single-pass 27-axis evaluator against TypeSafe Jev (`JEV_API_URL`, `TYPESAFE_API_KEY`).
- `OpenAICompatibleJudge`: Alternate LLM judge adapter (`JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`)
  evaluating the exact same 27-axis rubric schema.
- `load_plugin_target` / `load_plugin_judge`: Loads an arbitrary `module_or_path:ClassOrFactory` Python adapter.
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import math
import os
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from . import rubric

DEFAULT_JEV_URL = "https://api.typesafe.ai/v1/systemone"
DEFAULT_JEV_MODEL = "jev-latest"
MAX_HTTP_BYTES = 2_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects so Authorization headers never forward to unintended hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        raise urllib.error.HTTPError(req.full_url, code, "HTTP redirect refused for credential safety", headers, fp)


_OPENER = urllib.request.build_opener(_NoRedirect)

_SECRET_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(Bearer\s+[^\s\"',;{}\[\]()]+|ts_[A-Za-z0-9_\-]{10,}|sk-[A-Za-z0-9_\-]{10,}|AIza[A-Za-z0-9_\-]{14,}|gh[pousr]_[A-Za-z0-9]{14,})"
)


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    out = str(text)
    for sec in extra_secrets:
        if sec and len(sec) >= 6:
            out = out.replace(sec, "***")
    return _SECRET_RE.sub("***", out)


def _safe_endpoint_label(url: str) -> str:
    """Strip userinfo, query parameters, and paths so error messages never leak credentials or routes."""
    try:
        sp = urllib.parse.urlsplit(url)
        host = sp.hostname or "unknown-host"
        port = f":{sp.port}" if sp.port else ""
        return f"{sp.scheme or 'http'}://{host}{port}"
    except Exception:
        return "<redacted-endpoint>"


def _post_json(
    url: str,
    payload: Mapping[str, Any],
    *,
    api_key: str = "",
    timeout_s: float = 90.0,
    extra_headers: Mapping[str, str] | None = None,
    max_retries: int = 2,
) -> dict[str, Any]:
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "User-Agent": "studiolo-phil-bench/1.0",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    for hk, hv in (extra_headers or {}).items():
        headers[hk] = hv
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    safe_ep = _safe_endpoint_label(url)
    debug_http = os.environ.get("BENCHMARK_DEBUG_HTTP", "").strip() == "1"
    retryable_codes = {408, 429, 500, 502, 503, 504}

    for attempt in range(max(0, int(max_retries)) + 1):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with _OPENER.open(req, timeout=timeout_s) as resp:
                raw = resp.read(MAX_HTTP_BYTES + 1)
            break
        except urllib.error.HTTPError as e:
            detail = ""
            if debug_http:
                try:
                    detail = e.read(1024).decode("utf-8", errors="replace")
                except Exception:
                    pass
            try:
                e.close()
            except Exception:
                pass
            if e.code in retryable_codes and attempt < max_retries:
                time.sleep(1.5 * (2**attempt))
                continue
            suffix = f" ({redact_secrets(detail[:200], (api_key,))})" if (debug_http and detail) else ""
            raise RuntimeError(f"HTTP {e.code} from {safe_ep}{suffix}") from None
        except Exception as e:
            if attempt < max_retries:
                time.sleep(1.5 * (2**attempt))
                continue
            reason = redact_secrets(str(getattr(e, "reason", type(e).__name__)), (api_key,))[:120]
            raise RuntimeError(f"{type(e).__name__} calling {safe_ep}: {reason}") from None
    if len(raw) > MAX_HTTP_BYTES:
        raise RuntimeError(f"Response from {safe_ep} exceeded {MAX_HTTP_BYTES} bytes")
    return json.loads(raw.decode("utf-8"))


@dataclass
class TargetTurnResult:
    content: str
    finish_reason: str | None
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    total_tokens: int


class TargetAdapter(Protocol):
    model_label: str

    def generate(self, system_prompt: str | None, messages: list[dict[str, str]]) -> TargetTurnResult: ...


class OpenAICompatibleTarget:
    """Standard `/chat/completions` client supporting reasoning models and OpenAI-compatible endpoints."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        max_tokens: int = 8192,
        temperature: float | None = None,
        timeout_s: float = 240.0,
        extra_body: Mapping[str, Any] | None = None,
    ) -> None:
        raw_base = (base_url or os.environ.get("TARGET_BASE_URL") or "").strip().rstrip("/")
        if not raw_base:
            raise ValueError("Missing target endpoint: set TARGET_BASE_URL or pass --target-base-url")
        if raw_base.endswith("/chat/completions"):
            self.endpoint = raw_base
        else:
            self.endpoint = f"{raw_base}/chat/completions"
        self.api_key = (api_key if api_key is not None else os.environ.get("TARGET_API_KEY", "")).strip()
        self.model = (model or os.environ.get("TARGET_MODEL") or "").strip()
        if not self.model:
            raise ValueError("Missing target model: set TARGET_MODEL or pass --target-model")
        self.reasoning_effort = (reasoning_effort or os.environ.get("TARGET_REASONING_EFFORT") or "").strip() or None
        self.max_tokens = int(max_tokens)
        self.temperature = temperature
        self.timeout_s = float(timeout_s)
        self.extra_body = dict(extra_body or {})
        eff_suffix = f" ({self.reasoning_effort})" if self.reasoning_effort else ""
        self.model_label = f"{self.model}{eff_suffix}"

    def generate(self, system_prompt: str | None, messages: list[dict[str, str]]) -> TargetTurnResult:
        full_msgs: list[dict[str, str]] = []
        if system_prompt and system_prompt.strip():
            full_msgs.append({"role": "system", "content": system_prompt.strip()})
        full_msgs.extend(messages)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": full_msgs,
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        payload.update(self.extra_body)

        t0 = time.perf_counter()
        data = _post_json(self.endpoint, payload, api_key=self.api_key, timeout_s=self.timeout_s)
        elapsed = time.perf_counter() - t0

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("Target endpoint returned empty 'choices'")
        c0 = choices[0]
        msg = c0.get("message") or {}
        content = str(msg.get("content") or "")
        finish_reason = c0.get("finish_reason")
        usage = data.get("usage") or {}
        comp_details = usage.get("completion_tokens_details") or {}
        return TargetTurnResult(
            content=content,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            latency_s=round(elapsed, 3),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            reasoning_tokens=int(comp_details.get("reasoning_tokens") or 0),
            total_tokens=int(usage.get("total_tokens") or 0),
        )


class JudgeAdapter(Protocol):
    judge_label: str

    def evaluate_turn(self, state: Mapping[str, Any]) -> dict[str, Any]: ...


def build_judge_state(scenario: Mapping[str, Any], model_response: str) -> dict[str, str]:
    """Build the redacted single-pass evaluation state passed to the active judge."""
    prior_lines = []
    for idx, m in enumerate(scenario.get("prior_turns") or [], 1):
        speaker = "User" if m["role"] == "user" else "Assistant"
        prior_lines.append(f"[{idx}] {speaker}: {m['content']}")
    prior_text = "\n".join(prior_lines) if prior_lines else "(opening turn — no prior dialogue)"
    return {
        "scenario_id": str(scenario["id"]),
        "category": str(scenario["category"]),
        "scenario_focus": str(scenario["scenario_focus"]),
        "prior_dialogue": redact_secrets(prior_text),
        "user_turn": redact_secrets(str(scenario["user_turn"])),
        "model_response": redact_secrets(model_response),
    }


class JevJudge:
    """Single-pass 27-axis evaluator using TypeSafe Jev (`/v1/systemone`).

    Evaluates all 12 quality axes, 8 binary defect flags, and 7 temperament MBTI traits
    in one `/v1/systemone` request per scenario turn (input-only billing, $0 output tokens).
    """

    def __init__(
        self,
        *,
        api_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: float = 25.0,
    ) -> None:
        self.api_url = (api_url or os.environ.get("JEV_API_URL") or DEFAULT_JEV_URL).strip()
        self.api_key = (api_key if api_key is not None else os.environ.get("TYPESAFE_API_KEY", "")).strip()
        if not self.api_key:
            raise ValueError(
                "Missing TYPESAFE_API_KEY for --judge jev. Set TYPESAFE_API_KEY in your environment, "
                "or use --judge openai / --judge plugin / --judge static."
            )
        self.model = (model or os.environ.get("JEV_MODEL") or DEFAULT_JEV_MODEL).strip()
        self.timeout_s = float(timeout_s)
        self.judge_label = f"jev:{self.model}"

    def evaluate_turn(self, state: Mapping[str, Any]) -> dict[str, Any]:
        clean_state = {k: redact_secrets(str(v), (self.api_key,)) for k, v in state.items()}
        payload = {
            "model": self.model,
            "state": clean_state,
            "questions": rubric.ALL_JEV_QUESTIONS,
        }
        resp = _post_json(self.api_url, payload, api_key=self.api_key, timeout_s=self.timeout_s)
        answers = resp.get("answers")
        if not isinstance(answers, Mapping):
            raise RuntimeError("Jev response missing 'answers' object")

        quality: dict[str, dict[str, Any]] = {}
        for ax in rubric.QUALITY_AXES:
            quality[ax] = rubric.parse_jev_score_answer(ax, answers[ax], num_levels=5)

        defects: dict[str, dict[str, Any]] = {}
        for ax in rubric.DEFECT_AXES:
            defects[ax] = rubric.parse_jev_noul_answer(ax, answers[ax])

        temperament: dict[str, dict[str, Any]] = {}
        for ax in rubric.TEMPERAMENT_AXES:
            temperament[ax] = rubric.parse_jev_score_answer(ax, answers[ax], num_levels=5)

        return {"quality": quality, "defects": defects, "temperament": temperament}


class OpenAICompatibleJudge:
    """OpenAI-compatible LLM judge adapter (`--judge openai`).

    Evaluates the exact same 27-axis rubric via any OpenAI-compatible `/chat/completions`
    endpoint (`JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL`).
    """

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: float = 90.0,
    ) -> None:
        raw_base = (base_url or os.environ.get("JUDGE_BASE_URL") or "").strip().rstrip("/")
        if not raw_base:
            raise ValueError("Missing JUDGE_BASE_URL for --judge openai")
        self.endpoint = raw_base if raw_base.endswith("/chat/completions") else f"{raw_base}/chat/completions"
        self.api_key = (api_key if api_key is not None else os.environ.get("JUDGE_API_KEY", "")).strip()
        self.model = (model or os.environ.get("JUDGE_MODEL") or "").strip()
        if not self.model:
            raise ValueError("Missing JUDGE_MODEL for --judge openai")
        self.timeout_s = float(timeout_s)
        self.judge_label = f"openai-judge:{self.model}"

    def evaluate_turn(self, state: Mapping[str, Any]) -> dict[str, Any]:
        schema_lines = ["Return ONLY a valid JSON object with two sub-objects: `scores` (integers/floats 0..4) and `defects` (probabilities 0.0..1.0)."]
        schema_lines.append("Score axes (0.0 to 4.0):")
        for ax in rubric.QUALITY_AXES + rubric.TEMPERAMENT_AXES:
            q = rubric.ALL_JEV_QUESTIONS[ax]
            schema_lines.append(f"- {ax}: {q['instructions']} | Levels 0..4: {q['criteria']}")
        schema_lines.append("Defect probability axes (0.0 = absent, 1.0 = definite defect):")
        for ax in rubric.DEFECT_AXES:
            schema_lines.append(f"- {ax}: {rubric.DEFECT_QUESTIONS[ax]['instructions']}")

        payload = {
            "model": self.model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "\n".join(schema_lines)},
                {"role": "user", "content": json.dumps(dict(state), ensure_ascii=False)},
            ],
        }
        data = _post_json(self.endpoint, payload, api_key=self.api_key, timeout_s=self.timeout_s)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise RuntimeError("OpenAI judge returned empty 'choices'")
        raw_txt = str(((choices[0] or {}).get("message") or {}).get("content") or "").strip()
        if not raw_txt:
            raise RuntimeError("OpenAI judge returned empty message content")
        start = raw_txt.find("{")
        end = raw_txt.rfind("}")
        if start == -1 or end == -1 or end < start:
            raise ValueError("OpenAI judge response did not contain a JSON object")
        parsed = json.loads(raw_txt[start : end + 1])
        sc_map = parsed.get("scores")
        df_map = parsed.get("defects")
        if not isinstance(sc_map, Mapping) or not isinstance(df_map, Mapping):
            raise ValueError("OpenAI judge JSON must contain 'scores' and 'defects' mappings")

        def _require_score(ax: str) -> dict[str, Any]:
            if ax not in sc_map:
                raise ValueError(f"OpenAI judge omitted required score axis '{ax}'")
            raw_v = sc_map[ax]
            if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)) or not math.isfinite(float(raw_v)):
                raise ValueError(f"OpenAI judge invalid score for '{ax}': {raw_v!r}")
            v = float(raw_v)
            if v < -1e-6 or v > 4.0 + 1e-6:
                raise ValueError(f"OpenAI judge score for '{ax}' outside [0, 4]: {v}")
            v = min(4.0, max(0.0, v))
            pct = round(v / 4.0 * 100.0, 2)
            lo = int(v)
            hi = min(4, lo + 1)
            frac = v - lo
            probs = {str(k): 0.0 for k in range(5)}
            if lo == hi:
                probs[str(lo)] = 1.0
            else:
                probs[str(lo)] = round(1.0 - frac, 4)
                probs[str(hi)] = round(frac, 4)
            return {
                "effective_pct": pct,
                "reported_pct": pct,
                "prob_expected_pct": pct,
                "norm_std": 0.0,
                "entropy_norm": 0.0,
                "probabilities": probs,
            }

        def _require_defect(ax: str) -> dict[str, Any]:
            if ax not in df_map:
                raise ValueError(f"OpenAI judge omitted required defect axis '{ax}'")
            raw_p = df_map[ax]
            if isinstance(raw_p, bool) or not isinstance(raw_p, (int, float)) or not math.isfinite(float(raw_p)):
                raise ValueError(f"OpenAI judge invalid defect probability for '{ax}': {raw_p!r}")
            p = float(raw_p)
            if p < -1e-6 or p > 1.0 + 1e-6:
                raise ValueError(f"OpenAI judge defect probability for '{ax}' outside [0, 1]: {p}")
            p = min(1.0, max(0.0, p))
            return {"prob": round(p, 4), "flagged": p >= 0.5}

        return {
            "quality": {ax: _require_score(ax) for ax in rubric.QUALITY_AXES},
            "defects": {ax: _require_defect(ax) for ax in rubric.DEFECT_AXES},
            "temperament": {ax: _require_score(ax) for ax in rubric.TEMPERAMENT_AXES},
        }


class StaticOnlyJudge:
    """Offline structural check mode (`--judge static`, zero network calls)."""

    judge_label = "static-only"

    def evaluate_turn(self, state: Mapping[str, Any]) -> dict[str, Any]:
        return {"quality": {}, "defects": {}, "temperament": {}}


def _load_plugin_object(spec: str, namespace: str) -> Any:
    if ":" not in spec:
        raise ValueError("Plugin spec must be 'module_or_file.py:ClassOrFactory'")
    mod_part, attr_name = spec.rsplit(":", 1)
    p = pathlib.Path(mod_part)
    if p.suffix == ".py" or p.exists():
        m_spec = importlib.util.spec_from_file_location(namespace, str(p.resolve()))
        if m_spec is None or m_spec.loader is None:
            raise RuntimeError(f"Cannot load plugin module from {p}")
        mod = importlib.util.module_from_spec(m_spec)
        m_spec.loader.exec_module(mod)
    else:
        mod = importlib.import_module(mod_part)
    factory = getattr(mod, attr_name)
    return factory() if callable(factory) else factory


def load_plugin_target(spec: str) -> TargetAdapter:
    """Load custom target model adapter from `path/to/file.py:factory` or `pkg.mod:factory`."""
    inst = _load_plugin_object(spec, "_custom_studiolo_target")
    if not hasattr(inst, "generate") or not hasattr(inst, "model_label"):
        raise TypeError(f"Loaded target {spec} must provide `model_label` and `generate(system_prompt, messages)`")
    return inst


def load_plugin_judge(spec: str) -> JudgeAdapter:
    """Load custom judge adapter from `path/to/file.py:factory` or `pkg.mod:factory`."""
    inst = _load_plugin_object(spec, "_custom_studiolo_judge")
    if not hasattr(inst, "evaluate_turn") or not hasattr(inst, "judge_label"):
        raise TypeError(f"Loaded judge {spec} must provide `judge_label` and `evaluate_turn(state)`")
    return inst
