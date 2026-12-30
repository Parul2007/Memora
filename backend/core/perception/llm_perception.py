"""
backend/core/perception/llm_perception.py

Entity extraction and memory classification with one chat model call.

Used with Gemini, which has no separate models for these steps. The parser asks
for entities and classification at the same time, so both share one request.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from backend.core.llm import complete_text
from backend.models.memory import MemoryType

MAX_CHARS = 4000

PROMPT = """Read the text and answer with JSON only, in this shape:
{{"entities": [{{"text": "...", "label": "..."}}], "memory_type": "..."}}

entities: up to 10 specific names worth remembering, copied exactly from the text.
Skip pronouns, greetings and ordinary words.
label: one of person, place, organization, date, event, product, technology, concept.
memory_type: one of
- semantic (a lasting fact, belief or preference)
- episodic (something that happened)
- procedural (a habit, skill or way of doing things)
- emotional (a feeling or mood)

Text:
{text}"""

_in_flight: dict[str, asyncio.Task] = {}


async def _request(text: str) -> tuple[list[dict[str, Any]], MemoryType]:
    reply = await complete_text(PROMPT.format(text=text[:MAX_CHARS]), max_tokens=600, timeout=30.0)
    data = json.loads(reply[reply.index("{"): reply.rindex("}") + 1])

    entities = []
    for item in data.get("entities", []):
        name = str(item.get("text", "")).strip()
        start = text.find(name) if name else -1
        if start == -1:
            continue
        entities.append({
            "text": name,
            "label": str(item.get("label", "concept")).lower(),
            "score": 0.9,
            "start": start,
            "end": start + len(name),
        })
    return entities, MemoryType(str(data.get("memory_type", "episodic")).lower())


async def perceive(text: str) -> tuple[list[dict[str, Any]], MemoryType]:
    task = _in_flight.get(text)
    if task is None:
        task = asyncio.create_task(_request(text))
        _in_flight[text] = task
        task.add_done_callback(lambda _: _in_flight.pop(text, None))
    # One caller being cancelled must not cancel the other's request
    return await asyncio.shield(task)
