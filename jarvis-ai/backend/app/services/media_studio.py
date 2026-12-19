import base64
import time
from pathlib import Path
from typing import Optional
import httpx
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.models.entities import MediaAsset
from app.services.provider_store import resolve_provider_credentials


async def generate_image(
    db: Session,
    user_id: str,
    prompt: str,
    provider: str = "auto",
    size: str = "1024x1024",
    n: int = 1,
) -> dict:
    openai_creds = resolve_provider_credentials(db, user_id, "openai")
    replicate_creds = resolve_provider_credentials(db, user_id, "replicate")

    if provider in ("auto", "openai") and openai_creds.get("api_key"):
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{openai_creds['base_url']}/images/generations",
                headers={"Authorization": f"Bearer {openai_creds['api_key']}", "Content-Type": "application/json"},
                json={"model": "dall-e-3", "prompt": prompt, "n": 1, "size": size, "response_format": "url"},
            )
            r.raise_for_status()
            items = r.json().get("data", [])
            assets = []
            for it in items:
                url = it.get("url", "")
                asset = MediaAsset(
                    user_id=user_id,
                    media_type="image",
                    prompt=prompt,
                    provider="openai",
                    model="dall-e-3",
                    remote_url=url,
                    meta={"size": size, "revised_prompt": it.get("revised_prompt", "")},
                )
                db.add(asset)
                db.flush()
                assets.append({"id": asset.id, "url": url, "provider": "openai", "model": "dall-e-3", "prompt": prompt})
            db.commit()
            return {"ok": True, "configured": True, "assets": assets}

    if provider in ("auto", "replicate") and replicate_creds.get("api_key"):
        async with httpx.AsyncClient(timeout=90.0) as client:
            r = await client.post(
                f"{replicate_creds['base_url']}/models/black-forest-labs/flux-schnell/predictions",
                headers={
                    "Authorization": f"Bearer {replicate_creds['api_key']}",
                    "Content-Type": "application/json",
                    "Prefer": "wait",
                },
                json={"input": {"prompt": prompt, "num_outputs": min(n, 4)}},
            )
            r.raise_for_status()
            data = r.json()
            outputs = data.get("output") or []
            if isinstance(outputs, str):
                outputs = [outputs]
            assets = []
            for url in outputs:
                asset = MediaAsset(
                    user_id=user_id,
                    media_type="image",
                    prompt=prompt,
                    provider="replicate",
                    model="flux-schnell",
                    remote_url=url,
                    meta={"size": size},
                )
                db.add(asset)
                db.flush()
                assets.append({"id": asset.id, "url": url, "provider": "replicate", "model": "flux-schnell", "prompt": prompt})
            db.commit()
            return {"ok": True, "configured": True, "assets": assets}

    return {
        "ok": False,
        "configured": False,
        "assets": [],
        "message": (
            "No image generation provider is configured. "
            "Add an OpenAI API key (DALL·E 3) or Replicate API token (FLUX Schnell) in Settings → AI Providers. "
            "JARVIS does not fabricate simulated images."
        ),
    }


async def analyze_image_with_vision(
    db: Session,
    user_id: str,
    image_bytes: bytes,
    mime_type: str,
    question: str,
) -> dict:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    gemini = resolve_provider_credentials(db, user_id, "gemini")
    if gemini.get("api_key"):
        model = gemini.get("default_model") or "gemini-2.5-flash"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": question},
                        {"inline_data": {"mime_type": mime_type, "data": b64}},
                    ]
                }
            ]
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            r = await client.post(
                f"{gemini['base_url']}/models/{model}:generateContent",
                params={"key": gemini["api_key"]},
                json=payload,
            )
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
            return {"ok": True, "provider": "gemini", "model": model, "analysis": text}

    openai = resolve_provider_credentials(db, user_id, "openai")
    if openai.get("api_key"):
        payload = {
            "model": "gpt-4o-mini",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": question},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                    ],
                }
            ],
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            r = await client.post(
                f"{openai['base_url']}/chat/completions",
                headers={"Authorization": f"Bearer {openai['api_key']}"},
                json=payload,
            )
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
            return {"ok": True, "provider": "openai", "model": "gpt-4o-mini", "analysis": text}

    # Check if Ollama supports local vision model
    return {
        "ok": False,
        "configured": False,
        "analysis": "",
        "message": (
            "No cloud vision provider is configured. Add a Google Gemini or OpenAI API key in Settings "
            "to enable screenshot & image understanding."
        ),
    }


async def generate_video(
    db: Session,
    user_id: str,
    prompt: str,
    duration_seconds: int = 5,
) -> dict:
    runway = resolve_provider_credentials(db, user_id, "runway")
    if runway.get("api_key"):
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{runway['base_url']}/image_to_video",
                headers={
                    "Authorization": f"Bearer {runway['api_key']}",
                    "X-Runway-Version": "2024-11-06",
                    "Content-Type": "application/json",
                },
                json={"promptText": prompt, "model": "gen3a_turbo", "duration": duration_seconds},
            )
            if r.status_code >= 400:
                return {"ok": False, "configured": True, "message": f"Runway HTTP {r.status_code}: {r.text[:300]}"}
            task_id = r.json().get("id", "")
            asset = MediaAsset(
                user_id=user_id,
                media_type="video",
                prompt=prompt,
                provider="runway",
                model="gen3a_turbo",
                meta={"task_id": task_id, "status": "queued"},
            )
            db.add(asset)
            db.commit()
            return {"ok": True, "configured": True, "task_id": task_id, "asset_id": asset.id, "message": "Video generation queued with Runway."}

    return {
        "ok": False,
        "configured": False,
        "message": (
            "No video generation provider is configured. Add a Runway API key in Settings → AI Providers. "
            "JARVIS never simulates video generation."
        ),
    }


def save_uploaded_media(user_id: str, filename: str, content: bytes, media_type: str = "video") -> Path:
    dest_dir = get_settings().uploads_dir / "media" / user_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{int(time.time())}_{Path(filename).name}"
    out = dest_dir / safe_name
    out.write_bytes(content)
    return out
