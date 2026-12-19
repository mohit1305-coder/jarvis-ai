from pathlib import Path
import secrets
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    jarvis_app_name: str = "JARVIS AI"
    jarvis_env: str = "development"
    jarvis_host: str = "127.0.0.1"
    jarvis_port: int = 8000
    jarvis_frontend_url: str = "http://localhost:3000"

    jarvis_secret_key: str = ""
    jarvis_jwt_secret: str = ""
    jarvis_jwt_expire_minutes: int = 1440

    database_url: str = f"sqlite:///{(DATA_DIR / 'jarvis.db').as_posix()}"
    redis_url: str = ""
    qdrant_url: str = ""

    jarvis_desktop_token: str = ""
    jarvis_desktop_bridge_url: str = "http://127.0.0.1:8765"
    jarvis_projects_root: str = str(ROOT_DIR / "workspace_projects")
    jarvis_default_workspace: str = str(ROOT_DIR / "workspace_projects")

    # LLM Providers
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "qwen3.5:2b"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    huggingface_api_key: str = ""

    # Search
    search_provider: str = "duckduckgo"
    tavily_api_key: str = ""
    serper_api_key: str = ""
    searxng_url: str = ""

    # Voice
    whisper_model: str = "base"
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""
    piper_binary_path: str = ""
    piper_model_path: str = ""

    # Media Studios
    image_provider: str = "openai"
    video_provider: str = ""
    runway_api_key: str = ""
    replicate_api_token: str = ""

    # Integrations
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/integrations/oauth/google/callback"
    github_token: str = ""
    notion_api_key: str = ""
    slack_bot_token: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    linkedin_access_token: str = ""

    # Security / Limits
    jarvis_rate_limit_per_minute: int = 180
    jarvis_code_timeout_seconds: int = 15
    jarvis_max_upload_mb: int = 25
    jarvis_allow_auto_execute_safe_commands: bool = True

    @property
    def uploads_dir(self) -> Path:
        return DATA_DIR / "uploads"

    @property
    def screenshots_dir(self) -> Path:
        return DATA_DIR / "screenshots"

    @property
    def reports_dir(self) -> Path:
        return DATA_DIR / "reports"

    @property
    def vector_dir(self) -> Path:
        return DATA_DIR / "vector_store"

    @property
    def projects_dir(self) -> Path:
        return Path(self.jarvis_projects_root)

    def ensure_dirs(self) -> None:
        for path in (
            DATA_DIR,
            self.uploads_dir,
            self.screenshots_dir,
            self.reports_dir,
            self.vector_dir,
            self.projects_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def _read_or_create_key(filename: str, fallback: str = "") -> str:
    if fallback:
        return fallback
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    key_path = DATA_DIR / filename
    if key_path.exists():
        content = key_path.read_text(encoding="utf-8").strip()
        if content:
            return content
    generated = secrets.token_urlsafe(48)
    key_path.write_text(generated, encoding="utf-8")
    return generated


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    if not settings.jarvis_jwt_secret:
        settings.jarvis_jwt_secret = _read_or_create_key(".jwt.key")
    if not settings.jarvis_desktop_token:
        settings.jarvis_desktop_token = _read_or_create_key(".desktop.key")
    return settings
