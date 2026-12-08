"""Optional generative tutor: prompt, privacy filter, citation check and model providers.

Providers (config.json -> llm.provider):
  mock       offline and deterministic: builds an answer from the retrieved sections. Used by the demo
             and the tests. It is labelled as a mock everywhere it is shown.
  anthropic  Claude through the Anthropic Messages API. Needs the API key in the environment variable
             named by llm.api_key_env (ANTHROPIC_API_KEY by default). Never put a key in the code.
  ollama     a local open model served by Ollama (https://ollama.com), for a fully local setup.

Rules enforced by the Ethics agent: only the question and the public course text are sent; personal
details in the question are masked; any cited section that was not retrieved is flagged.
"""
import hashlib
import os
import re
from typing import List, Sequence, Tuple

from .config import CONFIG

CITE = re.compile(r"\[([A-Z]+-L\d-S\d\d)\]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?\d[\d .-]{7,}\d")


def sanitize(text: str) -> str:
    """Mask e-mail addresses and phone numbers a learner may have typed into a question."""
    return PHONE.sub("[phone]", EMAIL.sub("[email]", text or ""))


def build_prompt(question: str, sections: Sequence) -> str:
    body = "\n\n".join(f"[{s.id}] (level L{s.level}) {s.title}\n{s.body}\nExample: {s.example}" for s in sections)
    return ("You are a data science tutor inside a learning app. Answer the student's question using ONLY the "
            "course sections below.\n"
            "Rules: cite every section you use by its id in square brackets, e.g. [WRG-L2-S03]. If the sections do "
            "not cover the question (or there are no sections), reply starting with \"NOT COVERED\" and one sentence "
            "suggesting what to ask instead. Use at most 120 words. End with one short check question starting "
            "with \"Check:\".\n\n"
            f"COURSE SECTIONS:\n{body or '(none retrieved)'}\n\nSTUDENT QUESTION: {question}")


def validate_citations(answer: str, retrieved_ids: List[str]) -> dict:
    cited = list(dict.fromkeys(CITE.findall(answer or "")))
    return {"cited": cited, "outside": [c for c in cited if c not in retrieved_ids],
            "abstained": (answer or "").strip().upper().startswith("NOT COVERED")}


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- providers
def _mock(prompt: str, sections: Sequence) -> str:
    if not sections:
        return "NOT COVERED: the course library has no section on this. Try asking about pandas, charts or model evaluation."
    s = sections[0]
    first = " ".join(re.split(r"(?<=\.)\s+", s.body)[:2])
    also = f" See also [{sections[1].id}]." if len(sections) > 1 else ""
    return f"{first} [{s.id}] For example: {s.example}{also}\nCheck: can you explain this idea with your own dataset?"


def _anthropic(prompt: str) -> str:
    import httpx
    cfg = CONFIG["llm"]
    key = os.environ.get(cfg["api_key_env"])
    if not key:
        raise RuntimeError(f"set the {cfg['api_key_env']} environment variable to use the anthropic provider")
    r = httpx.post("https://api.anthropic.com/v1/messages", timeout=60,
                   headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                   json={"model": cfg["model"], "max_tokens": cfg["max_tokens"], "temperature": cfg["temperature"],
                         "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")


def _ollama(prompt: str) -> str:
    import httpx
    cfg = CONFIG["llm"]
    r = httpx.post(cfg["ollama_url"], timeout=120,
                   json={"model": cfg["ollama_model"], "stream": False, "options": {"temperature": cfg["temperature"]},
                         "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["message"]["content"]


def generate(prompt: str, sections: Sequence) -> Tuple[str, dict]:
    """Return (answer text, info about the call) from the configured provider."""
    cfg = CONFIG["llm"]
    provider = os.environ.get("DATAPASS_LLM", cfg["provider"])
    if provider == "mock":
        text, model = _mock(prompt, sections), "mock"
    elif provider == "anthropic":
        text, model = _anthropic(prompt), cfg["model"]
    elif provider == "ollama":
        text, model = _ollama(prompt), cfg["ollama_model"]
    else:
        raise RuntimeError(f"unknown LLM provider '{provider}'")
    return text, {"provider": provider, "model": model, "prompt_hash": prompt_hash(prompt)}
