"""
backend/core/llm.py

Shared access to hosted chat models through the Hugging Face router.

Uses the router's OpenAI-compatible endpoint, which picks a provider on the
server. Resolving the provider in the client breaks whenever a model moves to
a provider that the installed huggingface_hub version doesn't know.
"""

from __future__ import annotations

from huggingface_hub import AsyncInferenceClient

from backend.config import settings

HF_ROUTER_URL = "https://router.huggingface.co/v1"


def create_chat_client(timeout: float = 90.0) -> AsyncInferenceClient:
    return AsyncInferenceClient(
        base_url=HF_ROUTER_URL,
        api_key=settings.hf_api_token,
        timeout=timeout,
    )


async def complete_text(
    prompt: str,
    *,
    max_tokens: int,
    model: str | None = None,
    temperature: float = 0.1,
    timeout: float = 90.0,
) -> str:
    """Send one prompt and return the reply text."""
    response = await create_chat_client(timeout).chat_completion(
        model=model or settings.llm_fast_model_name,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return (response.choices[0].message.content or "").strip()
