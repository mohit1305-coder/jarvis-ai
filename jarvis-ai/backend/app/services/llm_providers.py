import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import AsyncGenerator, Dict, List, Optional
import httpx
from sqlalchemy.orm import Session
from app.models.entities import TokenUsage
from app.services.provider_store import resolve_provider_credentials, list_provider_statuses


@dataclass
class StreamChunk:
    type: str  # "token" | "reasoning" | "meta" | "error" | "done"
    text: str = ""
    provider: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    extra: Dict = field(default_factory=dict)


class ProviderNotConfiguredError(Exception):
    pass


LANGUAGE_SYSTEM_PROMPTS = {
    "en": "Respond in clear, natural English.",
    "hi": "Respond naturally in Hindi (Devanagari script when appropriate, keeping code/commands in English).",
    "hinglish": "Respond naturally in Hinglish (friendly mix of Hindi and English in Latin script, keeping code/technical terms in English).",
}


def build_system_prompt(language: str = "en", mode: str = "chat", memory_context: str = "", rag_context: str = "") -> str:
    lang_note = LANGUAGE_SYSTEM_PROMPTS.get(language, LANGUAGE_SYSTEM_PROMPTS["en"])
    role_map = {
        "chat": "You are JARVIS AI, a highly capable, calm, articulate, and practical personal AI assistant inspired by Tony Stark's JARVIS.",
        "jarvis": "You are JARVIS, the user's personal Windows voice-controlled AI assistant. Keep spoken-friendly replies concise, accurate, and polite.",
        "coding": "You are JARVIS AI Software Engineer. Provide clean, production-grade code, explain architecture clearly, inspect existing code before editing, and never pretend tests ran if they did not.",
        "research": "You are JARVIS Deep Research Analyst. Synthesize evidence from provided sources, cite source numbers like [1], [2], compare viewpoints, and clearly mark uncertainty.",
    }
    parts = [
        role_map.get(mode, role_map["chat"]),
        lang_note,
        "Never fabricate tool outputs, API results, URLs, or credentials.",
    ]
    if memory_context:
        parts.append(f"\n[USER MEMORY]\n{memory_context}\n[/USER MEMORY]")
    if rag_context:
        parts.append(f"\n[RETRIEVED CONTEXT & SOURCES]\n{rag_context}\nCite sources using [1], [2], etc.\n[/RETRIEVED CONTEXT & SOURCES]")
    return "\n\n".join(parts)


async def test_provider_connection(creds: dict) -> dict:
    provider = creds["provider"]
    api_key = creds.get("api_key", "")
    base_url = creds.get("base_url", "").rstrip("/")
    start = time.time()

    if creds.get("requires_key") and not api_key:
        return {"ok": False, "provider": provider, "message": "API key not configured.", "models": []}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            if provider == "ollama":
                r = await client.get(f"{base_url}/api/tags")
                r.raise_for_status()
                models = [m["name"] for m in r.json().get("models", [])]
                return {
                    "ok": True,
                    "provider": provider,
                    "message": f"Connected to Ollama ({len(models)} local models).",
                    "models": models,
                    "latency_ms": int((time.time() - start) * 1000),
                }
            elif provider in ("openai", "deepseek", "groq", "huggingface"):
                r = await client.get(f"{base_url}/models", headers={"Authorization": f"Bearer {api_key}"})
                r.raise_for_status()
                data = r.json().get("data", [])
                models = [m.get("id", "") for m in data if m.get("id")][:30]
                return {
                    "ok": True,
                    "provider": provider,
                    "message": f"Connected to {creds['display_name']}.",
                    "models": models,
                    "latency_ms": int((time.time() - start) * 1000),
                }
            elif provider == "gemini":
                r = await client.get(f"{base_url}/models", params={"key": api_key})
                r.raise_for_status()
                models = [m["name"].replace("models/", "") for m in r.json().get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])][:25]
                return {
                    "ok": True,
                    "provider": provider,
                    "message": f"Connected to Google Gemini ({len(models)} models).",
                    "models": models,
                    "latency_ms": int((time.time() - start) * 1000),
                }
            elif provider == "anthropic":
                r = await client.get(
                    f"{base_url}/models",
                    headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                )
                if r.status_code == 200:
                    models = [m.get("id", "") for m in r.json().get("data", [])][:20]
                    return {
                        "ok": True,
                        "provider": provider,
                        "message": "Connected to Anthropic Claude.",
                        "models": models,
                        "latency_ms": int((time.time() - start) * 1000),
                    }
                r.raise_for_status()
            elif provider == "tavily":
                return {"ok": True, "provider": provider, "message": "Tavily API key stored (verified on search).", "models": []}
            elif provider == "serper":
                return {"ok": True, "provider": provider, "message": "Serper API key stored (verified on search).", "models": []}
            elif provider == "elevenlabs":
                r = await client.get(f"{base_url}/voices", headers={"xi-api-key": api_key})
                r.raise_for_status()
                voices = [v.get("name", "") for v in r.json().get("voices", [])][:15]
                return {"ok": True, "provider": provider, "message": f"Connected to ElevenLabs ({len(voices)} voices).", "models": voices}
            elif provider in ("replicate", "runway"):
                return {"ok": True, "provider": provider, "message": f"{creds['display_name']} API key stored.", "models": creds.get("models", [])}
    except Exception as exc:
        return {
            "ok": False,
            "provider": provider,
            "message": f"Connection failed: {exc}",
            "models": [],
            "latency_ms": int((time.time() - start) * 1000),
        }
    return {"ok": False, "provider": provider, "message": "Unsupported provider test.", "models": []}


async def _stream_ollama(
    creds: dict,
    model: str,
    messages: List[dict],
    temperature: float,
    cancel_event: Optional[asyncio.Event],
) -> AsyncGenerator[StreamChunk, None]:
    url = f"{creds['base_url']}/api/chat"
    payload = {
        "model": model or creds["default_model"],
        "messages": messages,
        "stream": True,
        "options": {"temperature": temperature},
    }
    prompt_tokens = 0
    completion_tokens = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        async with client.stream("POST", url, json=payload) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise RuntimeError(f"Ollama HTTP {resp.status_code}: {body[:300]}")
            async for line in resp.aiter_lines():
                if cancel_event and cancel_event.is_set():
                    break
                if not line.strip():
                    continue
                data = json.loads(line)
                msg = data.get("message") or {}
                thinking = msg.get("thinking") or ""
                if thinking:
                    yield StreamChunk(type="reasoning", text=thinking, provider="ollama", model=payload["model"])
                content = msg.get("content") or ""
                if content:
                    yield StreamChunk(type="token", text=content, provider="ollama", model=payload["model"])
                if data.get("done"):
                    prompt_tokens = int(data.get("prompt_eval_count") or 0)
                    completion_tokens = int(data.get("eval_count") or 0)
    yield StreamChunk(
        type="done",
        provider="ollama",
        model=payload["model"],
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


async def _stream_openai_compat(
    creds: dict,
    model: str,
    messages: List[dict],
    temperature: float,
    cancel_event: Optional[asyncio.Event],
) -> AsyncGenerator[StreamChunk, None]:
    provider = creds["provider"]
    api_key = creds.get("api_key", "")
    if not api_key:
        raise ProviderNotConfiguredError(f"{creds['display_name']} API key is not configured.")
    chosen_model = model or creds["default_model"]
    url = f"{creds['base_url']}/chat/completions"
    payload = {
        "model": chosen_model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    if provider == "openai":
        payload["stream_options"] = {"include_usage": True}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    prompt_tokens = 0
    completion_tokens = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise RuntimeError(f"{creds['display_name']} HTTP {resp.status_code}: {body[:300]}")
            async for line in resp.aiter_lines():
                if cancel_event and cancel_event.is_set():
                    break
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if raw == "[DONE]":
                    break
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                usage = data.get("usage")
                if usage:
                    prompt_tokens = int(usage.get("prompt_tokens") or 0)
                    completion_tokens = int(usage.get("completion_tokens") or 0)
                choices = data.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                reasoning = delta.get("reasoning_content") or ""
                if reasoning:
                    yield StreamChunk(type="reasoning", text=reasoning, provider=provider, model=chosen_model)
                content = delta.get("content") or ""
                if content:
                    yield StreamChunk(type="token", text=content, provider=provider, model=chosen_model)
    yield StreamChunk(
        type="done",
        provider=provider,
        model=chosen_model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


async def _stream_gemini(
    creds: dict,
    model: str,
    messages: List[dict],
    temperature: float,
    cancel_event: Optional[asyncio.Event],
) -> AsyncGenerator[StreamChunk, None]:
    api_key = creds.get("api_key", "")
    if not api_key:
        raise ProviderNotConfiguredError("Google Gemini API key is not configured.")
    chosen_model = model or creds["default_model"] or "gemini-2.5-flash"
    system_parts = []
    contents = []
    for m in messages:
        role = m.get("role")
        text = m.get("content", "")
        if role == "system":
            system_parts.append({"text": text})
            continue
        gem_role = "model" if role == "assistant" else "user"
        parts = [{"text": text}]
        for img in m.get("images_b64", []) or []:
            parts.append({"inline_data": {"mime_type": img.get("mime_type", "image/png"), "data": img["data"]}})
        contents.append({"role": gem_role, "parts": parts})

    payload: dict = {
        "contents": contents,
        "generationConfig": {"temperature": temperature},
    }
    if system_parts:
        payload["systemInstruction"] = {"parts": system_parts}

    url = f"{creds['base_url']}/models/{chosen_model}:streamGenerateContent"
    prompt_tokens = 0
    completion_tokens = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        async with client.stream("POST", url, params={"alt": "sse", "key": api_key}, json=payload) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise RuntimeError(f"Gemini HTTP {resp.status_code}: {body[:300]}")
            async for line in resp.aiter_lines():
                if cancel_event and cancel_event.is_set():
                    break
                if not line.startswith("data:"):
                    continue
                try:
                    data = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                usage = data.get("usageMetadata") or {}
                if usage:
                    prompt_tokens = int(usage.get("promptTokenCount") or prompt_tokens)
                    completion_tokens = int(usage.get("candidatesTokenCount") or completion_tokens)
                for cand in data.get("candidates") or []:
                    for part in (cand.get("content") or {}).get("parts") or []:
                        if part.get("thought") and part.get("text"):
                            yield StreamChunk(type="reasoning", text=part["text"], provider="gemini", model=chosen_model)
                        elif part.get("text"):
                            yield StreamChunk(type="token", text=part["text"], provider="gemini", model=chosen_model)
    yield StreamChunk(
        type="done",
        provider="gemini",
        model=chosen_model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


async def _stream_anthropic(
    creds: dict,
    model: str,
    messages: List[dict],
    temperature: float,
    cancel_event: Optional[asyncio.Event],
) -> AsyncGenerator[StreamChunk, None]:
    api_key = creds.get("api_key", "")
    if not api_key:
        raise ProviderNotConfiguredError("Anthropic Claude API key is not configured.")
    chosen_model = model or creds["default_model"] or "claude-3-7-sonnet-latest"
    system_text = "\n\n".join(m.get("content", "") for m in messages if m.get("role") == "system")
    anth_msgs = [
        {"role": "assistant" if m["role"] == "assistant" else "user", "content": m.get("content", "")}
        for m in messages
        if m.get("role") != "system"
    ]
    payload: dict = {
        "model": chosen_model,
        "max_tokens": 4096,
        "temperature": temperature,
        "stream": True,
        "messages": anth_msgs,
    }
    if system_text:
        payload["system"] = system_text
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    prompt_tokens = 0
    completion_tokens = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        async with client.stream("POST", f"{creds['base_url']}/messages", headers=headers, json=payload) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise RuntimeError(f"Anthropic HTTP {resp.status_code}: {body[:300]}")
            async for line in resp.aiter_lines():
                if cancel_event and cancel_event.is_set():
                    break
                if not line.startswith("data:"):
                    continue
                try:
                    data = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                dtype = data.get("type")
                if dtype == "message_start":
                    usage = (data.get("message") or {}).get("usage") or {}
                    prompt_tokens = int(usage.get("input_tokens") or 0)
                elif dtype == "message_delta":
                    usage = data.get("usage") or {}
                    completion_tokens = int(usage.get("output_tokens") or completion_tokens)
                elif dtype == "content_block_delta":
                    delta = data.get("delta") or {}
                    if delta.get("type") == "thinking_delta" and delta.get("thinking"):
                        yield StreamChunk(type="reasoning", text=delta["thinking"], provider="anthropic", model=chosen_model)
                    elif delta.get("text"):
                        yield StreamChunk(type="token", text=delta["text"], provider="anthropic", model=chosen_model)
    yield StreamChunk(
        type="done",
        provider="anthropic",
        model=chosen_model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _record_usage(db: Session, user_id: str, chunk: StreamChunk, latency_ms: int) -> None:
    try:
        total = chunk.prompt_tokens + chunk.completion_tokens
        db.add(
            TokenUsage(
                user_id=user_id,
                provider=chunk.provider,
                model=chunk.model,
                prompt_tokens=chunk.prompt_tokens,
                completion_tokens=chunk.completion_tokens,
                total_tokens=total,
                latency_ms=latency_ms,
            )
        )
        db.commit()
    except Exception:
        db.rollback()


async def stream_with_fallback(
    db: Session,
    user_id: str,
    provider: Optional[str],
    model: Optional[str],
    messages: List[dict],
    temperature: float = 0.5,
    enable_fallback: bool = True,
    cancel_event: Optional[asyncio.Event] = None,
) -> AsyncGenerator[StreamChunk, None]:
    candidates: List[str] = []
    if provider:
        candidates.append(provider)
    if enable_fallback:
        for st in list_provider_statuses(db, user_id, category="llm"):
            if st["configured"] and st["enabled"] and st["provider"] not in candidates:
                candidates.append(st["provider"])
    if not candidates:
        candidates = ["ollama"]

    errors: List[str] = []
    for idx, cand in enumerate(candidates):
        if cancel_event and cancel_event.is_set():
            yield StreamChunk(type="done", provider=cand, model=model or "")
            return
        creds = resolve_provider_credentials(db, user_id, cand)
        if not creds["configured"]:
            errors.append(f"{creds['display_name']}: API key not configured")
            continue
        chosen_model = (model if idx == 0 and model else creds["default_model"])
        started = time.time()
        emitted_any = False
        try:
            if idx > 0:
                yield StreamChunk(
                    type="meta",
                    text=f"Switched to fallback provider: {creds['display_name']} ({chosen_model})",
                    provider=cand,
                    model=chosen_model,
                )
            if cand == "ollama":
                gen = _stream_ollama(creds, chosen_model, messages, temperature, cancel_event)
            elif cand == "gemini":
                gen = _stream_gemini(creds, chosen_model, messages, temperature, cancel_event)
            elif cand == "anthropic":
                gen = _stream_anthropic(creds, chosen_model, messages, temperature, cancel_event)
            else:
                gen = _stream_openai_compat(creds, chosen_model, messages, temperature, cancel_event)

            async for chunk in gen:
                if chunk.type in ("token", "reasoning"):
                    emitted_any = True
                if chunk.type == "done":
                    latency = int((time.time() - started) * 1000)
                    chunk.latency_ms = latency
                    _record_usage(db, user_id, chunk, latency)
                yield chunk
            return
        except Exception as exc:
            errors.append(f"{creds['display_name']}: {exc}")
            if emitted_any or not enable_fallback:
                yield StreamChunk(
                    type="error",
                    text=f"{creds['display_name']} error: {exc}",
                    provider=cand,
                    model=chosen_model,
                )
                return

    yield StreamChunk(
        type="error",
        text=(
            "No AI provider could complete this request. "
            + " | ".join(errors)
            + " — Open Settings → AI Providers to add an API key or ensure Ollama is running locally (ollama serve)."
        ),
        provider=candidates[0] if candidates else "",
        model=model or "",
    )


async def generate_complete(
    db: Session,
    user_id: str,
    provider: Optional[str],
    model: Optional[str],
    messages: List[dict],
    temperature: float = 0.4,
    enable_fallback: bool = True,
) -> dict:
    parts: List[str] = []
    reasoning_parts: List[str] = []
    used_provider = provider or ""
    used_model = model or ""
    error_text = ""
    prompt_tokens = 0
    completion_tokens = 0

    async for chunk in stream_with_fallback(
        db=db,
        user_id=user_id,
        provider=provider,
        model=model,
        messages=messages,
        temperature=temperature,
        enable_fallback=enable_fallback,
    ):
        if chunk.type == "token":
            parts.append(chunk.text)
            used_provider = chunk.provider
            used_model = chunk.model
        elif chunk.type == "reasoning":
            reasoning_parts.append(chunk.text)
        elif chunk.type == "error":
            error_text = chunk.text
            used_provider = chunk.provider
            used_model = chunk.model
        elif chunk.type == "done":
            prompt_tokens = chunk.prompt_tokens
            completion_tokens = chunk.completion_tokens
            used_provider = chunk.provider or used_provider
            used_model = chunk.model or used_model

    return {
        "content": "".join(parts).strip(),
        "reasoning": "".join(reasoning_parts).strip(),
        "provider": used_provider,
        "model": used_model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "error": error_text,
    }
