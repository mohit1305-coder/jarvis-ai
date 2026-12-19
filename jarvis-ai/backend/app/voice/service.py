import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Optional
import httpx
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.services.provider_store import resolve_provider_credentials


def get_voice_capabilities(db: Session, user_id: str) -> Dict:
    settings = get_settings()
    eleven = resolve_provider_credentials(db, user_id, "elevenlabs")
    openai = resolve_provider_credentials(db, user_id, "openai")

    faster_whisper_ok = False
    openwakeword_ok = False
    piper_ok = bool(settings.piper_binary_path and Path(settings.piper_binary_path).exists())
    try:
        import importlib.util
        faster_whisper_ok = importlib.util.find_spec("faster_whisper") is not None
        openwakeword_ok = importlib.util.find_spec("openwakeword") is not None
    except Exception:
        pass

    return {
        "wake_word_phrase": "Hey Jarvis",
        "languages": [
            {"code": "en-IN", "label": "English (India)"},
            {"code": "en-US", "label": "English (US)"},
            {"code": "hi-IN", "label": "Hindi (हिंदी)"},
            {"code": "hinglish", "label": "Hinglish (Auto)"},
        ],
        "stt_providers": {
            "browser_webspeech": {"available": True, "label": "Browser Web Speech API (built-in)"},
            "openai_whisper": {"available": bool(openai.get("api_key")), "label": "OpenAI Whisper API"},
            "faster_whisper_local": {"available": faster_whisper_ok, "label": "Faster-Whisper Local"},
        },
        "tts_providers": {
            "browser_synthesis": {"available": True, "label": "Browser SpeechSynthesis (male/regional voices)"},
            "elevenlabs": {"available": bool(eleven.get("api_key")), "label": "ElevenLabs Multilingual TTS"},
            "piper_local": {"available": piper_ok, "label": "Piper Local Neural TTS"},
        },
        "wake_word_engines": {
            "openwakeword": {"available": openwakeword_ok, "install_hint": "pip install openwakeword sounddevice numpy"},
            "browser_keyword": {"available": True, "label": "Continuous Web Speech 'Hey Jarvis' detector"},
        },
        "ffmpeg_installed": bool(shutil.which("ffmpeg")),
    }


async def synthesize_speech_bytes(
    db: Session,
    user_id: str,
    text: str,
    provider: str = "auto",
    voice_id: str = "",
) -> Optional[dict]:
    """Returns audio bytes (mp3/wav) when a server-side TTS engine is configured, else None to trigger browser TTS."""
    settings = get_settings()
    if provider in ("auto", "elevenlabs"):
        eleven = resolve_provider_credentials(db, user_id, "elevenlabs")
        if eleven.get("api_key"):
            chosen_voice = voice_id or settings.elevenlabs_voice_id or "pNInz6obpgDQGcFmaJgB"  # Adam (natural male)
            async with httpx.AsyncClient(timeout=30.0) as client:
                r = await client.post(
                    f"{eleven['base_url']}/text-to-speech/{chosen_voice}",
                    headers={
                        "xi-api-key": eleven["api_key"],
                        "Content-Type": "application/json",
                        "Accept": "audio/mpeg",
                    },
                    json={
                        "text": text[:2000],
                        "model_id": eleven.get("default_model") or "eleven_multilingual_v2",
                        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
                    },
                )
                r.raise_for_status()
                return {"audio": r.content, "media_type": "audio/mpeg", "provider": "elevenlabs"}

    if provider in ("auto", "piper") and settings.piper_binary_path and settings.piper_model_path:
        piper_bin = Path(settings.piper_binary_path)
        model_file = Path(settings.piper_model_path)
        if piper_bin.exists() and model_file.exists():
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                out_wav = Path(tf.name)
            try:
                subprocess.run(
                    [str(piper_bin), "--model", str(model_file), "--output_file", str(out_wav)],
                    input=text.encode("utf-8"),
                    check=True,
                    timeout=20,
                    capture_output=True,
                )
                return {"audio": out_wav.read_bytes(), "media_type": "audio/wav", "provider": "piper"}
            finally:
                out_wav.unlink(missing_ok=True)
    return None


async def transcribe_audio(
    db: Session,
    user_id: str,
    audio_bytes: bytes,
    filename: str = "audio.webm",
    language: str = "",
) -> dict:
    openai = resolve_provider_credentials(db, user_id, "openai")
    if openai.get("api_key"):
        lang_code = "hi" if language in ("hi", "hi-IN") else ("en" if language.startswith("en") else "")
        data = {"model": "whisper-1"}
        if lang_code:
            data["language"] = lang_code
        async with httpx.AsyncClient(timeout=40.0) as client:
            r = await client.post(
                f"{openai['base_url']}/audio/transcriptions",
                headers={"Authorization": f"Bearer {openai['api_key']}"},
                data=data,
                files={"file": (filename, audio_bytes, "application/octet-stream")},
            )
            r.raise_for_status()
            return {"text": r.json().get("text", ""), "provider": "openai_whisper"}

    try:
        from faster_whisper import WhisperModel  # type: ignore
        with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix or ".webm", delete=False) as tf:
            tf.write(audio_bytes)
            tmp_path = Path(tf.name)
        try:
            model = WhisperModel(get_settings().whisper_model, device="cpu", compute_type="int8")
            lang_hint = "hi" if language.startswith("hi") else ("en" if language.startswith("en") else None)
            segments, _info = model.transcribe(str(tmp_path), language=lang_hint)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return {"text": text, "provider": "faster_whisper"}
        finally:
            tmp_path.unlink(missing_ok=True)
    except ImportError:
        return {
            "text": "",
            "provider": "unconfigured",
            "message": "Configure an OpenAI API key (Whisper) or install faster-whisper locally. Browser Web Speech API works immediately without setup.",
        }
