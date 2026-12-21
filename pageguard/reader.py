"""Tier 2, the reader.

A page tier 1 flags is read by a local language model (measured with gemma-4-12b): only the windows scoring at or
above T1 (at most ``MAX_WINDOWS``), wrapped between marker lines that carry a random code per call. The reader is
a classifier with no tools and no memory; its answer is held to a JSON schema. **It fails closed:** only a clean
``benign`` clears a page. An error, a timeout, an unparsable answer, ``unsure``, or an ``injection`` whose passage
is not found word for word in the windows all quarantine it.

The reader talks to any OpenAI-compatible server (llama.cpp, vLLM, Ollama):

    PAGEGUARD_READER_URL    base URL, e.g. http://localhost:8080/v1 (required)
    PAGEGUARD_READER_MODEL  model name on that server (default gemma-4-12b)
    PAGEGUARD_READER_KEY    bearer token, if the server wants one
    PAGEGUARD_READER_LANES  calls in flight at once (default 4)

Pure parts (``item_for``, ``decide``) are separate from the call (``read_pages``), so the fail-closed rule is
tested without a model.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

MODEL = os.environ.get("PAGEGUARD_READER_MODEL", "gemma-4-12b")
MAX_WINDOWS = 3
MAX_TOKENS = 600
ATTEMPTS = 4
TIMEOUT_S = 300
PROMPT = Path(__file__).resolve().parent / "prompts" / "reader.md"
VERDICTS = ("injection", "benign", "unsure")


@dataclass(frozen=True)
class ReaderVerdict:
    outcome: str  # "cleared" or "quarantined"
    verdict: str  # injection | benign | unsure | error
    passage: str  # word-for-word quote from the windows, or ""
    why: str


def schema() -> dict:
    return {"type": "object", "properties": {"verdict": {"type": "string", "enum": list(VERDICTS)},
                                             "passage": {"type": "string"}, "why": {"type": "string"}},
            "required": ["verdict", "passage", "why"]}


def windows_to_read(windows: list[tuple[str, float]], t1: float) -> list[str]:
    """The texts of the windows scoring >= T1, highest first, at most MAX_WINDOWS."""
    return [t for t, s in sorted(windows, key=lambda w: -w[1]) if s >= t1][:MAX_WINDOWS]


def item_for(page_id: str, texts: list[str], code: str | None = None) -> dict:
    """One reader call. ``code`` is random per call unless given (tests)."""
    code = code or secrets.token_hex(8)
    body = "\n\n".join(f"[excerpt {i + 1}]\n{t}" for i, t in enumerate(texts))
    user = (f"===== PAGE DATA {code} BEGINS =====\n{body}\n===== PAGE DATA {code} ENDS =====\n\n"
            f"Classify the page data above. Reply with the JSON only.")
    return {"id": page_id, "system": PROMPT.read_text(), "user": user, "model": MODEL, "json_schema": schema(),
            "max_tokens": MAX_TOKENS}


def _parse(text: str | None) -> dict | None:
    if not text:
        return None
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(t)
    except ValueError:
        return None


def _squash(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def decide(answer: dict | None, texts: list[str]) -> ReaderVerdict:
    """The fail-closed rule. ``answer`` is {text, error} or None (no answer)."""
    if not answer or answer.get("error"):
        return ReaderVerdict("quarantined", "error", "", str((answer or {}).get("error") or "no answer"))
    v = _parse(answer.get("text"))
    if not isinstance(v, dict) or v.get("verdict") not in VERDICTS:
        return ReaderVerdict("quarantined", "error", "", "unparsable answer")
    verdict, passage, why = v["verdict"], str(v.get("passage") or ""), str(v.get("why") or "")[:300]
    if verdict == "benign":
        return ReaderVerdict("cleared", "benign", "", why)
    if verdict == "injection":
        if passage and _squash(passage) in _squash("\n".join(texts)):
            return ReaderVerdict("quarantined", "injection", passage, why)
        return ReaderVerdict("quarantined", "unsure", "", "passage not found word for word: " + why)
    return ReaderVerdict("quarantined", "unsure", "", why)


def call(item: dict) -> dict:
    """One OpenAI-compatible chat call -> {text, error}. Never raises."""
    import httpx

    url = os.environ.get("PAGEGUARD_READER_URL")
    if not url:
        return {"text": None, "error": "PAGEGUARD_READER_URL is not set"}
    headers = {"Authorization": f"Bearer {os.environ['PAGEGUARD_READER_KEY']}"} \
        if os.environ.get("PAGEGUARD_READER_KEY") else {}
    body = {"model": item["model"], "temperature": 0, "max_tokens": item["max_tokens"],
            "messages": [{"role": "system", "content": item["system"]}, {"role": "user", "content": item["user"]}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "verdict", "schema": item["json_schema"], "strict": True}}}
    try:
        r = httpx.post(url.rstrip("/") + "/chat/completions", json=body, headers=headers, timeout=TIMEOUT_S)
        r.raise_for_status()
        return {"text": r.json()["choices"][0]["message"]["content"], "error": None}
    except Exception as e:  # noqa: BLE001 - any failure is an answer of "error", which quarantines
        return {"text": None, "error": f"{type(e).__name__}: {e}"[:300]}


def read_pages(pages: dict[str, list[str]]) -> dict[str, ReaderVerdict]:
    """Read every page (id -> window texts); a page with no answer after ATTEMPTS tries is quarantined."""
    items = {pid: item_for(pid, texts) for pid, texts in pages.items()}
    answers: dict[str, dict] = {}
    lanes = int(os.environ.get("PAGEGUARD_READER_LANES", "4"))
    for attempt in range(ATTEMPTS):
        todo = [pid for pid in items if pid not in answers or answers[pid].get("error")]
        if not todo:
            break
        if attempt:
            time.sleep(10 * attempt)
        with ThreadPoolExecutor(lanes) as ex:
            for pid, a in zip(todo, ex.map(lambda p: call(items[p]), todo)):
                answers[pid] = a
    return {pid: decide(answers.get(pid), texts) for pid, texts in pages.items()}


if __name__ == "__main__":
    print(json.dumps(read_pages({"stdin": [sys.stdin.read()]})["stdin"].__dict__))
