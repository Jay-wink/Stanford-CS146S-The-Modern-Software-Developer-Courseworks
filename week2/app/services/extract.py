from __future__ import annotations

import json
import os
import re
from typing import Any, List

from ollama import chat
from dotenv import load_dotenv

load_dotenv()

BULLET_PREFIX_PATTERN = re.compile(r"^\s*([-*•]|\d+\.)\s+")
KEYWORD_PREFIXES = (
    "todo:",
    "action:",
    "next:",
)

# Generated with AI assistance for Exercise 1.  Keep the model configurable so
# deployments can select any locally installed Ollama model.
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
ACTION_ITEMS_SCHEMA = {
    "type": "array",
    "items": {"type": "string"},
}
ACTION_ITEMS_SYSTEM_PROMPT = """You extract action items from notes.
Return only a JSON array of concise strings. Include tasks that are explicit or
clearly implied by the notes. Exclude discussion, status updates, questions,
and completed work. Do not invent tasks, owners, dates, or details. Preserve
the order in which tasks appear. Return [] when there are no action items."""


def _is_action_line(line: str) -> bool:
    stripped = line.strip().lower()
    if not stripped:
        return False
    if BULLET_PREFIX_PATTERN.match(stripped):
        return True
    if any(stripped.startswith(prefix) for prefix in KEYWORD_PREFIXES):
        return True
    if "[ ]" in stripped or "[todo]" in stripped:
        return True
    return False


def extract_action_items(text: str) -> List[str]:
    lines = text.splitlines()
    extracted: List[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if _is_action_line(line):
            cleaned = BULLET_PREFIX_PATTERN.sub("", line)
            cleaned = cleaned.strip()
            # Trim common checkbox markers
            cleaned = cleaned.removeprefix("[ ]").strip()
            cleaned = cleaned.removeprefix("[todo]").strip()
            extracted.append(cleaned)
    # Fallback: if nothing matched, heuristically split into sentences and pick imperative-like ones
    if not extracted:
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        for sentence in sentences:
            s = sentence.strip()
            if not s:
                continue
            if _looks_imperative(s):
                extracted.append(s)
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: List[str] = []
    for item in extracted:
        lowered = item.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        unique.append(item)
    return unique


def extract_action_items_llm(text: str) -> list[str]:
    """Extract action items from free-form notes using a local Ollama model.

    Ollama is asked for a JSON array, then the response is validated before it
    reaches the application. This keeps the API contract stable even if a
    model returns whitespace, duplicate items, or an unexpected JSON value.
    """
    if not text or not text.strip():
        return []

    response = chat(
        model=OLLAMA_MODEL,
        messages=[
            {"role": "system", "content": ACTION_ITEMS_SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        format=ACTION_ITEMS_SCHEMA,
        options={"temperature": 0},
    )
    content = _ollama_response_content(response)

    try:
        extracted: Any = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError("Ollama returned invalid action-item JSON") from error

    if not isinstance(extracted, list) or not all(
        isinstance(item, str) for item in extracted
    ):
        raise ValueError("Ollama must return a JSON array of strings")

    return _deduplicate_action_items(extracted)


def _ollama_response_content(response: Any) -> str:
    """Return message content from either Ollama's object or mapping response."""
    if isinstance(response, dict):
        message = response.get("message", {})
        content = message.get("content") if isinstance(message, dict) else None
    else:
        message = getattr(response, "message", None)
        content = getattr(message, "content", None)

    if not isinstance(content, str):
        raise ValueError("Ollama response did not contain message content")
    return content


def _deduplicate_action_items(items: list[str]) -> list[str]:
    """Remove empty and duplicate items while preserving their first position."""
    unique: list[str] = []
    seen: set[str] = set()
    for item in items:
        cleaned = item.strip()
        normalized = cleaned.casefold()
        if not cleaned or normalized in seen:
            continue
        seen.add(normalized)
        unique.append(cleaned)
    return unique


def _looks_imperative(sentence: str) -> bool:
    words = re.findall(r"[A-Za-z']+", sentence)
    if not words:
        return False
    first = words[0]
    # Crude heuristic: treat these as imperative starters
    imperative_starters = {
        "add",
        "create",
        "implement",
        "fix",
        "update",
        "write",
        "check",
        "verify",
        "refactor",
        "document",
        "design",
        "investigate",
    }
    return first.lower() in imperative_starters
