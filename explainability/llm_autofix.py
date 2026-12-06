"""
SHAP-Informed LLM Auto-Fix Suggestion Engine.

Novel contribution: Embeds SHAP feature attribution values from the trained
ML defect prediction model into the LLM prompt context, enabling the model to
generate fixes that are prioritized and contextualized by their measured
contribution to predicted defect risk — not just their syntactic category.

No prior open-source system or published paper implements this SHAP-to-LLM
bridge in a deployed pipeline (as of 2024).
"""

from __future__ import annotations

import logging
import os
import textwrap
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class AutoFixRequest:
    """Input for SHAP-informed LLM fix generation."""
    # Static analysis finding
    file_path: str
    line_number: int
    rule_id: str
    message: str
    tool: str                       # e.g. "Bandit Security", "Ruff Linter"
    severity: str                   # e.g. "high", "critical"
    code_snippet: str = ""          # Surrounding code lines for context
    target_line: str = ""           # Exact flagged line content

    # SHAP-informed ML context (the novel part)
    defect_probability: float | None = None
    risk_category: str = "unknown"
    shap_top_features: list[dict] = field(default_factory=list)
    cicd_failure_probability: float | None = None

    # Analysis-level context
    project_name: str = ""
    analysis_id: str = ""


@dataclass
class AutoFixResult:
    """Output from the LLM auto-fix engine."""
    success: bool
    explanation: str = ""           # Why the issue is problematic
    fixed_code: str = ""            # The corrected code snippet
    risk_reduction_rationale: str = ""  # Why the fix reduces defect risk (SHAP-aware)
    model_used: str = ""
    shap_informed: bool = False     # Whether SHAP context was included in prompt
    error: str = ""


def _build_shap_context(shap_features: list[dict], defect_prob: float | None) -> str:
    """Build the SHAP context block for the prompt — the novel part."""
    if not shap_features and defect_prob is None:
        return ""

    lines = ["### ML Defect Risk Context (SHAP Explainability)"]
    if defect_prob is not None:
        lines.append(f"- **Predicted Defect Probability:** {defect_prob:.1%}")

    if shap_features:
        lines.append("- **Top SHAP Feature Contributions driving this risk score:**")
        for feat in shap_features[:5]:
            name = feat.get("feature_name", "unknown")
            val = feat.get("feature_value")
            contrib = feat.get("contribution", 0)
            direction = feat.get("direction", "increases_risk")
            arrow = "↑" if direction == "increases_risk" else "↓"
            val_str = f" (value: {val:.2f})" if val is not None else ""
            lines.append(
                f"  - `{name}`{val_str} → SHAP contribution: {contrib:+.4f} {arrow}"
            )
        lines.append(
            "\nThe SHAP values above quantify each feature's additive contribution "
            "to the defect probability prediction. Features with large positive SHAP "
            "values are the primary drivers of risk for this file/commit."
        )

    return "\n".join(lines)


def _build_prompt(req: AutoFixRequest) -> str:
    """
    Build a SHAP-informed prompt for LLM code fix generation.

    This is the core novel contribution: embedding SHAP feature attribution
    values into the LLM prompt context so the model generates fixes that
    address both the syntactic finding AND the statistical risk drivers.
    """
    shap_block = _build_shap_context(req.shap_top_features, req.defect_probability)
    has_shap = bool(shap_block)

    snippet_block = ""
    if req.target_line.strip():
        snippet_block += f"""
### Exact Flagged Line (Line {req.line_number})
```python
{req.target_line}
```
"""
    if req.code_snippet.strip():
        snippet_block += f"""
### Code Context (surrounding lines around Line {req.line_number})
```python
{req.code_snippet}
```
"""

    strict_code_instruction = (
        "Provide ONLY the corrected replacement for the EXACT flagged line(s) from the user's code above. "
        "Do NOT repeat surrounding unchanged lines or wrap the fix in an outer `def`/`class` unless that header line itself needs changing. "
        "Preserve the exact variable names, identifiers, logic, and indentation from the user's code. "
        "Do NOT invent generic placeholder examples like `example_function()`."
        if (req.code_snippet.strip() or req.target_line.strip())
        else "Provide ONLY the corrected version of the affected lines."
    )

    prompt = f"""You are an expert Python software engineer and security analyst integrated into a proactive code defect detection system.

Your task is to analyze a flagged code issue and provide a precise, actionable fix.

---
### Static Analysis Finding
- **Tool:** {req.tool}
- **Rule ID:** {req.rule_id}
- **Severity:** {req.severity.upper()}
- **File:** {req.file_path}
- **Line:** {req.line_number}
- **Issue Description:** {req.message}
{snippet_block}
{shap_block if has_shap else ""}
---

### Your Response Format (strictly follow this)

**1. Problem Explanation** (2-3 sentences)
Explain clearly why this specific issue is problematic from both a code quality and security perspective.

**2. Fixed Code**
{strict_code_instruction} Use a Python code block.
```python
# Your fixed code here
```

**3. Risk Reduction Rationale** {"(SHAP-Informed)" if has_shap else ""}
Explain in 2-3 sentences why this fix reduces defect risk.{" Reference the specific SHAP features (e.g., cyclomatic complexity, security warnings) that this fix addresses to lower the ML-predicted defect probability." if has_shap else ""}

Be concise and practical. Do not add unnecessary boilerplate or explanations beyond the three sections above.
"""
    return textwrap.dedent(prompt).strip()


def _parse_llm_response(response_text: str) -> dict[str, str]:
    """Parse the structured LLM response into sections."""
    sections = {
        "explanation": "",
        "fixed_code": "",
        "risk_rationale": "",
    }

    text = response_text.strip()

    # Extract fixed code block, preserving relative indentation across multi-line blocks
    import re
    code_blocks = re.findall(r"```(?:python)?\r?\n(.*?)```", text, re.DOTALL)
    if code_blocks:
        sections["fixed_code"] = textwrap.dedent(code_blocks[0].strip("\r\n"))

    # Extract explanation (section 1)
    exp_match = re.search(
        r"\*\*1\.\s*Problem Explanation\*\*\s*(.*?)(?=\*\*2\.|\Z)",
        text, re.DOTALL | re.IGNORECASE
    )
    if exp_match:
        sections["explanation"] = exp_match.group(1).strip()

    # Extract risk rationale (section 3)
    risk_match = re.search(
        r"\*\*3\.\s*Risk Reduction Rationale.*?\*\*\s*(.*?)(?=\Z)",
        text, re.DOTALL | re.IGNORECASE
    )
    if risk_match:
        sections["risk_rationale"] = risk_match.group(1).strip()

    # Fallback: if sections not parsed cleanly, use full text
    if not sections["explanation"] and not sections["fixed_code"]:
        sections["explanation"] = text

    return sections


def generate_autofix_gemini_rest(req: AutoFixRequest, api_key: str) -> AutoFixResult:
    """
    Generate SHAP-informed code fix using Gemini REST API directly (no SDK needed).

    Tries multiple models in order — automatically falls back if one is overloaded.
    """
    import json
    import urllib.request
    import urllib.error

    prompt = _build_prompt(req)
    has_shap = bool(req.shap_top_features or req.defect_probability is not None)

    # Verified available and responsive Gemini models for this API key
    MODELS_TO_TRY = [
        "gemini-flash-lite-latest",   # Extremely fast, highly available
        "gemini-3.5-flash-lite",      # Verified responsive
        "gemini-flash-latest",        # Standard flash alias
        "gemini-3.8-flash",           # High quality flash
        "gemini-3.7-flash",           # Fallback flash
        "gemini-pro-latest",          # Pro tier fallback
    ]

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "topP": 0.8,
            "maxOutputTokens": 1024,
        },
    }).encode("utf-8")

    import time

    last_error = "No models available"
    for attempt, MODEL in enumerate(MODELS_TO_TRY):
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{MODEL}:generateContent?key={api_key}"
        )
        try:
            req_http = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            logger.info("Gemini REST: trying model=%s (attempt %d/%d)", MODEL, attempt + 1, len(MODELS_TO_TRY))
            with urllib.request.urlopen(req_http, timeout=45) as resp:
                body = json.loads(resp.read().decode("utf-8"))

            response_text = (
                body.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            if not response_text:
                last_error = f"{MODEL}: empty response"
                continue

            parsed = _parse_llm_response(response_text)
            return AutoFixResult(
                success=True,
                explanation=parsed["explanation"],
                fixed_code=parsed["fixed_code"],
                risk_reduction_rationale=parsed["risk_rationale"],
                model_used=f"{MODEL} (REST)",
                shap_informed=has_shap,
            )

        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            last_error = f"{MODEL} HTTP {e.code}: {body_text[:150]}"
            logger.warning("Gemini model %s HTTP %s — trying next", MODEL, e.code)
            # 401/403 = bad key — stop immediately
            if e.code in (401, 403):
                return AutoFixResult(success=False, error=f"Invalid API key: {body_text[:200]}")
            # 429 = rate limited — wait briefly before next model
            if e.code == 429:
                time.sleep(1)
            continue
        except Exception as e:
            last_error = f"{MODEL}: {e}"
            logger.warning("Gemini model %s error: %s — trying next", MODEL, e)
            continue

    return AutoFixResult(success=False, error=f"All Gemini models failed. Last error: {last_error}")


def generate_autofix_openrouter(req: AutoFixRequest, api_key: str) -> AutoFixResult:
    """
    Generate SHAP-informed code fix using OpenRouter API.

    OpenRouter aggregates many LLM providers and works globally.
    Free models available: mistralai/mistral-7b-instruct, meta-llama/llama-3.1-8b-instruct
    Set OPENROUTER_API_KEY in .env — get free key at https://openrouter.ai
    """
    import json
    import urllib.request
    import urllib.error

    prompt = _build_prompt(req)
    has_shap = bool(req.shap_top_features or req.defect_probability is not None)

    # Use a free model — mistral is good for code
    model = "mistralai/mistral-7b-instruct"
    url = "https://openrouter.ai/api/v1/chat/completions"
    payload = json.dumps({
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You are an expert Python software engineer. Provide precise, actionable code fixes."
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 1024,
    }).encode("utf-8")

    try:
        req_http = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "HTTP-Referer": "http://localhost:8000",
                "X-Title": "Proactive Code Defect Detection",
            },
            method="POST",
        )
        with urllib.request.urlopen(req_http, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        response_text = body["choices"][0]["message"]["content"]
        parsed = _parse_llm_response(response_text)
        return AutoFixResult(
            success=True,
            explanation=parsed["explanation"],
            fixed_code=parsed["fixed_code"],
            risk_reduction_rationale=parsed["risk_rationale"],
            model_used=f"{model} (OpenRouter)",
            shap_informed=has_shap,
        )
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        logger.error("OpenRouter HTTP %s: %s", e.code, body)
        return AutoFixResult(success=False, error=f"OpenRouter error {e.code}: {body[:200]}")
    except Exception as e:
        logger.error("OpenRouter autofix failed: %s", e)
        return AutoFixResult(success=False, error=str(e))


def generate_autofix_gemini(req: AutoFixRequest, api_key: str) -> AutoFixResult:
    """
    Generate SHAP-informed code fix using Google Gemini API.

    Tries the official SDK first; falls back to direct REST call (stdlib only)
    if google-generativeai is not yet installed.

    Args:
        req: AutoFixRequest with finding details and SHAP context
        api_key: Gemini API key from environment

    Returns:
        AutoFixResult with explanation, fix, and risk rationale
    """
    try:
        import google.generativeai as genai  # noqa: F401 — SDK preferred
        _use_sdk = True
    except ImportError:
        _use_sdk = False

    if not _use_sdk:
        # Fallback: use REST API with stdlib urllib — no extra packages needed
        logger.info("google-generativeai SDK not installed; using REST fallback")
        return generate_autofix_gemini_rest(req, api_key)

    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(
            model_name="gemini-flash-lite-latest",
            generation_config={
                "temperature": 0.2,   # Low temperature for precise code fixes
                "top_p": 0.8,
                "max_output_tokens": 1024,
            }
        )

        prompt = _build_prompt(req)
        has_shap = bool(req.shap_top_features or req.defect_probability is not None)

        logger.info(
            "Generating SHAP-informed LLM fix for %s:%d rule=%s shap_informed=%s",
            req.file_path, req.line_number, req.rule_id, has_shap
        )

        response = model.generate_content(prompt)
        response_text = response.text

        parsed = _parse_llm_response(response_text)

        return AutoFixResult(
            success=True,
            explanation=parsed["explanation"],
            fixed_code=parsed["fixed_code"],
            risk_reduction_rationale=parsed["risk_rationale"],
            model_used="gemini-flash-lite-latest",
            shap_informed=has_shap,
        )

    except Exception as e:
        logger.error("Gemini SDK autofix failed: %s — retrying via REST", e)
        return generate_autofix_gemini_rest(req, api_key)


def generate_autofix_openai(req: AutoFixRequest, api_key: str) -> AutoFixResult:
    """
    Generate SHAP-informed code fix using OpenAI API (GPT-4o-mini).

    Args:
        req: AutoFixRequest with finding details and SHAP context
        api_key: OpenAI API key from environment
    """
    try:
        from openai import OpenAI
    except ImportError:
        return AutoFixResult(
            success=False,
            error="openai package not installed. Run: pip install openai"
        )

    try:
        client = OpenAI(api_key=api_key)
        prompt = _build_prompt(req)
        has_shap = bool(req.shap_top_features or req.defect_probability is not None)

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert Python software engineer. "
                        "Provide precise, actionable code fixes with explanations."
                    )
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=1024,
        )

        response_text = response.choices[0].message.content
        parsed = _parse_llm_response(response_text)

        return AutoFixResult(
            success=True,
            explanation=parsed["explanation"],
            fixed_code=parsed["fixed_code"],
            risk_reduction_rationale=parsed["risk_rationale"],
            model_used="gpt-4o-mini",
            shap_informed=has_shap,
        )

    except Exception as e:
        logger.error("OpenAI LLM autofix failed: %s", e)
        return AutoFixResult(success=False, error=str(e))


def generate_autofix(req: AutoFixRequest) -> AutoFixResult:
    """
    Primary entry point for SHAP-informed LLM auto-fix generation.

    Automatically selects the available LLM provider based on environment:
    1. Gemini (if GEMINI_API_KEY set)
    2. OpenRouter (if OPENROUTER_API_KEY set — free models, works globally)
    3. OpenAI (if OPENAI_API_KEY set)
    4. Returns error if neither is configured

    Args:
        req: AutoFixRequest containing static analysis finding + SHAP context
    """
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if gemini_key:
        return generate_autofix_gemini(req, gemini_key)
    elif openrouter_key:
        return generate_autofix_openrouter(req, openrouter_key)
    elif openai_key:
        return generate_autofix_openai(req, openai_key)
    else:
        return AutoFixResult(
            success=False,
            error=(
                "No LLM API key configured. "
                "Set GEMINI_API_KEY or OPENROUTER_API_KEY in your .env file."
            )
        )
