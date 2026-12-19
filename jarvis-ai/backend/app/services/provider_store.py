from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.models.entities import ProviderConfig

PROVIDER_CATALOG: List[dict] = [
    {
        "provider": "ollama",
        "display_name": "Ollama (Local)",
        "category": "llm",
        "requires_key": False,
        "default_base_url": "http://127.0.0.1:11434",
        "default_model": "qwen3.5:2b",
        "models": ["qwen3.5:2b", "llama3.2", "qwen2.5-coder:7b", "deepseek-r1:7b", "mistral"],
        "setup_hint": "Runs locally via Ollama. Detected qwen3.5:2b in your local Ollama store.",
    },
    {
        "provider": "openai",
        "display_name": "OpenAI",
        "category": "llm",
        "requires_key": True,
        "default_base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "o3-mini", "gpt-4.1-mini"],
        "setup_hint": "Create an API key at platform.openai.com and save it here (encrypted with Fernet).",
    },
    {
        "provider": "gemini",
        "display_name": "Google Gemini",
        "category": "llm",
        "requires_key": True,
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "setup_hint": "Get a Gemini API key from Google AI Studio (aistudio.google.com).",
    },
    {
        "provider": "anthropic",
        "display_name": "Anthropic Claude",
        "category": "llm",
        "requires_key": True,
        "default_base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-3-7-sonnet-latest",
        "models": ["claude-3-7-sonnet-latest", "claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
        "setup_hint": "Create an API key at console.anthropic.com.",
    },
    {
        "provider": "deepseek",
        "display_name": "DeepSeek",
        "category": "llm",
        "requires_key": True,
        "default_base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "setup_hint": "Create an API key at platform.deepseek.com.",
    },
    {
        "provider": "groq",
        "display_name": "Groq",
        "category": "llm",
        "requires_key": True,
        "default_base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "models": ["llama-3.3-70b-versatile", "deepseek-r1-distill-llama-70b", "mixtral-8x7b-32768"],
        "setup_hint": "Create a free/fast API key at console.groq.com.",
    },
    {
        "provider": "huggingface",
        "display_name": "Hugging Face",
        "category": "llm",
        "requires_key": True,
        "default_base_url": "https://router.huggingface.co/v1",
        "default_model": "meta-llama/Llama-3.3-70B-Instruct",
        "models": ["meta-llama/Llama-3.3-70B-Instruct", "Qwen/Qwen2.5-Coder-32B-Instruct"],
        "setup_hint": "Create an inference token at huggingface.co/settings/tokens.",
    },
    {
        "provider": "tavily",
        "display_name": "Tavily Search",
        "category": "search",
        "requires_key": True,
        "default_base_url": "https://api.tavily.com",
        "default_model": "",
        "models": [],
        "setup_hint": "Optional AI-native web search API (tavily.com). Falls back to DuckDuckGo HTML search if unset.",
    },
    {
        "provider": "serper",
        "display_name": "Serper (Google Search)",
        "category": "search",
        "requires_key": True,
        "default_base_url": "https://google.serper.dev",
        "default_model": "",
        "models": [],
        "setup_hint": "Optional Google SERP API key (serper.dev).",
    },
    {
        "provider": "elevenlabs",
        "display_name": "ElevenLabs Voice",
        "category": "voice",
        "requires_key": True,
        "default_base_url": "https://api.elevenlabs.io/v1",
        "default_model": "eleven_multilingual_v2",
        "models": ["eleven_multilingual_v2", "eleven_turbo_v2_5"],
        "setup_hint": "Optional realistic TTS voice API for English, Hindi & Hinglish (elevenlabs.io).",
    },
    {
        "provider": "replicate",
        "display_name": "Replicate (Image / Video)",
        "category": "media",
        "requires_key": True,
        "default_base_url": "https://api.replicate.com/v1",
        "default_model": "black-forest-labs/flux-schnell",
        "models": ["black-forest-labs/flux-schnell", "black-forest-labs/flux-dev"],
        "setup_hint": "Optional image/video generation via replicate.com.",
    },
    {
        "provider": "runway",
        "display_name": "Runway (Video Studio)",
        "category": "media",
        "requires_key": True,
        "default_base_url": "https://api.dev.runwayml.com/v1",
        "default_model": "gen3a_turbo",
        "models": ["gen3a_turbo"],
        "setup_hint": "Optional video generation API key from dev.runwayml.com.",
    },
]

CATALOG_MAP: Dict[str, dict] = {item["provider"]: item for item in PROVIDER_CATALOG}


def _env_key_for(provider: str) -> str:
    s = get_settings()
    mapping = {
        "openai": s.openai_api_key,
        "gemini": s.gemini_api_key,
        "anthropic": s.anthropic_api_key,
        "deepseek": s.deepseek_api_key,
        "groq": s.groq_api_key,
        "huggingface": s.huggingface_api_key,
        "tavily": s.tavily_api_key,
        "serper": s.serper_api_key,
        "elevenlabs": s.elevenlabs_api_key,
        "replicate": s.replicate_api_token,
        "runway": s.runway_api_key,
    }
    return mapping.get(provider, "")


def _env_base_url_for(provider: str) -> str:
    s = get_settings()
    mapping = {
        "ollama": s.ollama_base_url,
        "openai": s.openai_base_url,
        "deepseek": s.deepseek_base_url,
        "groq": s.groq_base_url,
    }
    return mapping.get(provider, CATALOG_MAP.get(provider, {}).get("default_base_url", ""))


def resolve_provider_credentials(db: Session, user_id: str, provider: str) -> dict:
    meta = CATALOG_MAP.get(provider, {
        "provider": provider,
        "display_name": provider.title(),
        "category": "llm",
        "requires_key": True,
        "default_base_url": "",
        "default_model": "",
        "models": [],
        "setup_hint": "",
    })
    row = (
        db.query(ProviderConfig)
        .filter(ProviderConfig.user_id == user_id, ProviderConfig.provider == provider)
        .first()
    )
    api_key = ""
    if row and row.encrypted_api_key:
        api_key = decrypt_secret(row.encrypted_api_key)
    if not api_key:
        api_key = _env_key_for(provider)

    base_url = (row.base_url if row and row.base_url else "") or _env_base_url_for(provider)
    default_model = (row.default_model if row and row.default_model else "") or meta.get("default_model", "")
    if provider == "ollama" and not (row and row.default_model):
        default_model = get_settings().ollama_default_model or default_model

    return {
        "provider": provider,
        "display_name": row.display_name if row else meta["display_name"],
        "category": meta["category"],
        "requires_key": meta["requires_key"],
        "api_key": api_key,
        "configured": (not meta["requires_key"]) or bool(api_key),
        "base_url": base_url.rstrip("/"),
        "default_model": default_model,
        "enabled": row.enabled if row is not None else True,
        "priority": row.priority if row is not None else (10 if provider == "ollama" else 100),
        "extra_config": row.extra_config if row else {},
        "models": meta.get("models", []),
        "setup_hint": meta.get("setup_hint", ""),
    }


def list_provider_statuses(db: Session, user_id: str, category: Optional[str] = None) -> List[dict]:
    results = []
    for meta in PROVIDER_CATALOG:
        if category and meta["category"] != category:
            continue
        creds = resolve_provider_credentials(db, user_id, meta["provider"])
        results.append(
            {
                "provider": creds["provider"],
                "display_name": creds["display_name"],
                "category": creds["category"],
                "requires_key": creds["requires_key"],
                "configured": creds["configured"],
                "key_preview": mask_secret(creds["api_key"]) if creds["api_key"] else "",
                "base_url": creds["base_url"],
                "default_model": creds["default_model"],
                "enabled": creds["enabled"],
                "priority": creds["priority"],
                "extra_config": creds["extra_config"],
                "models": creds["models"],
                "setup_hint": creds["setup_hint"],
            }
        )
    return sorted(results, key=lambda x: (x["priority"], x["provider"]))


def save_provider_config(
    db: Session,
    user_id: str,
    provider: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    default_model: Optional[str] = None,
    enabled: Optional[bool] = None,
    priority: Optional[int] = None,
    extra_config: Optional[dict] = None,
    clear_key: bool = False,
) -> dict:
    meta = CATALOG_MAP.get(provider, {"display_name": provider.title(), "default_base_url": "", "default_model": ""})
    row = (
        db.query(ProviderConfig)
        .filter(ProviderConfig.user_id == user_id, ProviderConfig.provider == provider)
        .first()
    )
    if not row:
        row = ProviderConfig(
            user_id=user_id,
            provider=provider,
            display_name=meta["display_name"],
            base_url=meta.get("default_base_url", ""),
            default_model=meta.get("default_model", ""),
        )
        db.add(row)

    if clear_key:
        row.encrypted_api_key = ""
    elif api_key is not None and api_key.strip():
        row.encrypted_api_key = encrypt_secret(api_key.strip())
    if base_url is not None:
        row.base_url = base_url.strip().rstrip("/")
    if default_model is not None:
        row.default_model = default_model.strip()
    if enabled is not None:
        row.enabled = enabled
    if priority is not None:
        row.priority = priority
    if extra_config is not None:
        row.extra_config = extra_config

    db.commit()
    db.refresh(row)
    creds = resolve_provider_credentials(db, user_id, provider)
    creds.pop("api_key", None)
    creds["key_preview"] = mask_secret(decrypt_secret(row.encrypted_api_key)) if row.encrypted_api_key else ""
    return creds
