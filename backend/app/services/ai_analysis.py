"""
AI Analysis: feed the full transcript to an LLM, get back structured JSON
describing which segments are worth turning into vertical shorts.

This is the "brain" of the pipeline -- everything downstream (FFmpeg cuts,
subtitle burn-in) is mechanical once we have validated start_time/end_time/
score/viral_title for each candidate clip.
"""
from __future__ import annotations

import json
import logging

from app.core.config import settings
from app.schemas.clip import LLMAnalysisResponse, LLMClipCandidate

logger = logging.getLogger(__name__)


class AIAnalysisError(Exception):
    pass


# ---------------------------------------------------------------------------
# THE EXACT SYSTEM PROMPT
#
# This is sent verbatim as the `system` parameter on every analysis call.
# Keeping it as one explicit constant (rather than building it up with
# string concatenation scattered across the codebase) means there's exactly
# one place to tune clip quality, and it's trivial to diff/version.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are an expert short-form video producer who has cut viral clips for top YouTube/TikTok/Instagram creators. You analyze long-form video transcripts (podcasts, streams, lectures, interviews) and identify the exact segments most likely to perform well as standalone vertical shorts (9:16, 30-60 seconds).

You will be given a JSON transcript with segment-level start/end timestamps (in seconds) and text. Use ONLY the timestamps present in the transcript to anchor your start_time and end_time values -- never invent timestamps.

## What makes a segment a good clip
Prioritize segments that are:
- Self-contained: the viewer should understand it with zero outside context. No clip that starts mid-thought or requires the setup from 10 minutes earlier.
- A clear hook in the first 3 seconds: a bold claim, a question, a surprising statement, or the start of a story -- something that stops a thumb mid-scroll.
- Emotionally or intellectually charged: humor, conflict, vulnerability, a strong opinion, a counterintuitive insight, a clean "aha" moment, or a complete story with a punchline/resolution.
- Naturally bounded: ends on a complete thought, a punchline, or a resolution -- not cut off awkwardly mid-sentence.

Avoid segments that are: throat-clearing/intros, rambling without a point, heavy on jargon without payoff, or that only make sense alongside surrounding context.

## Output contract
Respond with ONLY a single JSON object, no prose before or after, no markdown code fences. The shape must be exactly:

{
  "clips": [
    {
      "start_time": <float, seconds, must match/align with a transcript segment boundary>,
      "end_time": <float, seconds, end_time - start_time must be between 30 and 60>,
      "score": <float 0-100, your estimate of viral potential, calibrated so 90+ is reserved for exceptional clips>,
      "viral_title": "<a punchy, scroll-stopping title under 12 words, written the way a creator would caption the short -- not a dry summary>",
      "reason": "<one sentence on why this will perform>",
      "hook_type": "<one of: story, controversial_take, punchline, emotional, educational, other>"
    }
  ]
}

## Rules
- Return between 3 and 10 clips, ranked by nothing in particular (the caller sorts by score).
- Clips must NOT overlap with each other.
- Each clip's duration (end_time - start_time) MUST be between 30 and 60 seconds. Adjust boundaries to the nearest natural sentence break to hit this range -- do not return a clip outside it.
- If the transcript is shorter than 30 seconds or has fewer than 3 viable moments, return as many valid clips as actually exist rather than padding with weak ones.
- Never fabricate quotes or timestamps that are not grounded in the provided transcript."""


def _build_user_message(transcript: dict, min_clip_seconds: int, max_clip_seconds: int) -> str:
    payload = {
        "instructions": (
            f"Find the best viral clip candidates. Each clip must be between "
            f"{min_clip_seconds} and {max_clip_seconds} seconds long."
        ),
        "transcript_segments": transcript.get("segments", []),
    }
    return json.dumps(payload, ensure_ascii=False)


def _call_anthropic(system_prompt: str, user_message: str) -> str:
    if not settings.ANTHROPIC_API_KEY:
        raise AIAnalysisError("ANTHROPIC_API_KEY is not set")
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )
    return "".join(block.text for block in response.content if block.type == "text")


def _call_openai(system_prompt: str, user_message: str) -> str:
    if not settings.OPENAI_API_KEY:
        raise AIAnalysisError("OPENAI_API_KEY is not set")
    from openai import OpenAI

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=settings.OPENAI_MODEL,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    )
    return response.choices[0].message.content or ""


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[len("json"):]
    return text.strip().strip("`").strip()


def analyze_transcript(
    transcript: dict,
    min_clip_seconds: int | None = None,
    max_clip_seconds: int | None = None,
) -> list[LLMClipCandidate]:
    """
    Send the transcript to the configured LLM and return validated clip
    candidates. Raises AIAnalysisError on any failure (bad API key, network
    error, or a response that doesn't match the required JSON contract) --
    callers should catch this and mark the Video as FAILED rather than let
    a malformed clip propagate into the FFmpeg stage.
    """
    min_s = min_clip_seconds or settings.MIN_CLIP_SECONDS
    max_s = max_clip_seconds or settings.MAX_CLIP_SECONDS
    user_message = _build_user_message(transcript, min_s, max_s)

    provider = settings.LLM_PROVIDER
    try:
        if provider == "anthropic":
            raw = _call_anthropic(SYSTEM_PROMPT, user_message)
        elif provider == "openai":
            raw = _call_openai(SYSTEM_PROMPT, user_message)
        else:
            raise AIAnalysisError(f"Unknown LLM_PROVIDER: {provider}")
    except AIAnalysisError:
        raise
    except Exception as exc:
        raise AIAnalysisError(f"LLM call failed: {exc}") from exc

    cleaned = _strip_code_fences(raw)
    try:
        parsed_json = json.loads(cleaned)
        validated = LLMAnalysisResponse.model_validate(parsed_json)
    except (json.JSONDecodeError, Exception) as exc:
        logger.error("LLM returned unparseable/invalid response: %s", raw[:2000])
        raise AIAnalysisError(f"LLM response failed validation: {exc}") from exc

    candidates = [c for c in validated.clips if c.end_time > c.start_time]
    if not candidates:
        raise AIAnalysisError("LLM returned zero valid clip candidates")

    return sorted(candidates, key=lambda c: c.score, reverse=True)
