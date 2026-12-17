"""Async HTTP client for Ollama embeddings and text generation."""

import httpx

from app.config import get_settings

EMBEDDING_MODEL = "all-minilm"
EMBEDDING_DIMENSIONS = 384


def current_model() -> str:
    return get_settings().ollama_model


async def embed(text: str, *, base_url: str | None = None) -> list[float]:
    url = (base_url or get_settings().ollama_base_url).rstrip("/")
    async with httpx.AsyncClient(base_url=url, timeout=60.0) as client:
        resp = await client.post("/api/embed", json={"model": EMBEDDING_MODEL, "input": text})
        resp.raise_for_status()
        data = resp.json()
    embeddings = data.get("embeddings") or []
    if not embeddings:
        raise RuntimeError("Ollama returned no embedding")
    return [float(x) for x in embeddings[0]]


async def generate(
    prompt: str,
    *,
    system_prompt: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
) -> str:
    settings = get_settings()
    url = (base_url or settings.ollama_base_url).rstrip("/")
    chosen_model = model or settings.ollama_model
    payload: dict[str, object] = {
        "model": chosen_model,
        "prompt": prompt,
        "stream": False,
    }
    if system_prompt is not None:
        payload["system"] = system_prompt

    async with httpx.AsyncClient(base_url=url, timeout=120.0) as client:
        resp = await client.post("/api/generate", json=payload)
        resp.raise_for_status()
        data = resp.json()
    text = data.get("response")
    if text is None or not str(text).strip():
        raise RuntimeError("Ollama returned an empty response")
    return str(text).strip()
