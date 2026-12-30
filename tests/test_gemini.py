from unittest.mock import AsyncMock

import pytest

from backend.core import llm
from backend.core.perception import entity_extractor, llm_perception, semantic_tagger
from backend.models.memory import MemoryType


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setattr(llm.settings, "gemini_api_key", "test-key")


def test_gemini_is_used_when_the_key_is_set(gemini):
    options = llm.chat_options(20)
    assert options["model"] == "gemini-3.5-flash-lite"
    assert options["max_tokens"] > 1000  # room for hidden reasoning
    assert llm.chat_options(20, reply=True, fallback=True)["model"] == "gemini-3.8-flash"


def test_hugging_face_stays_the_default():
    assert llm.chat_options(20) == {"model": "meta-llama/Llama-3.1-8B-Instruct", "max_tokens": 20}


@pytest.mark.asyncio
async def test_entities_and_type_share_one_request(gemini, monkeypatch):
    import asyncio

    call = AsyncMock(return_value='```json\n{"entities": [{"text": "Gorakhpur", "label": "place"}, '
                                  '{"text": "Mars", "label": "place"}], "memory_type": "semantic"}\n```')
    monkeypatch.setattr(llm_perception, "complete_text", call)

    text = "I live in Gorakhpur"
    entities, (memory_type, _) = await asyncio.gather(
        entity_extractor.extract_entities(text), semantic_tagger.classify_memory_type(text)
    )

    assert [e["text"] for e in entities] == ["Gorakhpur"]  # names not in the text are dropped
    assert memory_type is MemoryType.SEMANTIC
    call.assert_awaited_once()


def test_errors_are_readable():
    class PaymentRequired(Exception):
        status = 402

    assert "credits" in llm.describe_error(PaymentRequired())
