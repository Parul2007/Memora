"""
backend/core/llm.py

Shared access to hosted chat models.

Uses Google Gemini when GEMINI_API_KEY is set, otherwise the Hugging Face
router. Both offer an OpenAI-compatible endpoint, so callers don't need to know
which one is active.
"""

from __future__ import annotations

from typing import Any

from huggingface_hub import AsyncInferenceClient

from backend.config import settings

HF_CHAT_URL = "https://router.huggingface.co/v1/chat/completions"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

# Gemini counts its hidden reasoning against max_tokens. Without this allowance
# a short limit is spent before any visible text is written.
GEMINI_REASONING_TOKENS = 1024


def create_chat_client(timeout: float = 90.0) -> AsyncInferenceClient:
    if settings.gemini_api_key:
        return AsyncInferenceClient(
            base_url=f"{GEMINI_BASE_URL}/openai/chat/completions",
            api_key=settings.gemini_api_key,
            timeout=timeout,
        )
    return AsyncInferenceClient(
        base_url=HF_CHAT_URL,
        api_key=settings.hf_api_token,
        timeout=timeout,
    )


def chat_options(
    max_tokens: int, *, reply: bool = False, fallback: bool = False
) -> dict[str, Any]:
    """
    Model and limits for chat_completion().

    reply: the answer the user reads, rather than a background step.
    fallback: the first choice of model has just failed.
    """
    if settings.gemini_api_key:
        return {
            "model": settings.gemini_fallback_model_name if fallback else settings.gemini_model_name,
            "max_tokens": max_tokens + GEMINI_REASONING_TOKENS,
            "extra_body": {"reasoning_effort": "low"},
        }
    return {
        "model": settings.llm_model_name if reply and not fallback else settings.llm_fast_model_name,
        "max_tokens": max_tokens,
    }


def describe_error(exc: BaseException) -> str:
    """Explain a provider failure in words a user can act on."""
    status = getattr(exc, "status", None) or getattr(exc, "status_code", None)
    if status == 402:
        return "The AI provider account has run out of credits."
    if status == 429:
        return "The AI model has reached its usage limit. Please try again in a minute."
    if status in (400, 401, 403):
        return "The AI provider rejected the request. Check the API key and model name."
    return "The AI model isn't responding right now. Please try again."


async def complete_text(
    prompt: str,
    *,
    max_tokens: int,
    temperature: float = 0.1,
    timeout: float = 60.0,
) -> str:
    """Send one prompt to the fast model and return the reply text."""
    response = await create_chat_client(timeout).chat_completion(
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        **chat_options(max_tokens),
    )
    return (response.choices[0].message.content or "").strip()
