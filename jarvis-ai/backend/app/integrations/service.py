import datetime as dt
from typing import Dict, List, Optional
import httpx
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.entities import IntegrationConfig

INTEGRATION_CATALOG: List[Dict] = [
    {
        "slug": "gmail",
        "name": "Gmail",
        "category": "Communication",
        "auth_type": "OAuth2 / Google API",
        "fields": ["access_token", "email_address"],
        "setup_hint": "Configure Google OAuth credentials (GOOGLE_CLIENT_ID/SECRET) or provide a scoped Gmail API OAuth access token.",
        "docs_url": "https://developers.google.com/gmail/api/guides",
    },
    {
        "slug": "whatsapp",
        "name": "WhatsApp",
        "category": "Communication",
        "auth_type": "Meta Cloud API",
        "fields": ["access_token", "phone_number_id"],
        "setup_hint": "Uses the official WhatsApp Business Cloud API (Meta for Developers). Never uses unofficial scraping.",
        "docs_url": "https://developers.facebook.com/docs/whatsapp/cloud-api",
    },
    {
        "slug": "slack",
        "name": "Slack",
        "category": "Collaboration",
        "auth_type": "Bot OAuth Token",
        "fields": ["bot_token", "default_channel"],
        "setup_hint": "Create a Slack App and supply its Bot User OAuth Token (xoxb-...).",
        "docs_url": "https://api.slack.com/authentication/basics",
    },
    {
        "slug": "notion",
        "name": "Notion",
        "category": "Knowledge",
        "auth_type": "Internal Integration Token",
        "fields": ["api_key"],
        "setup_hint": "Create an integration at notion.so/my-integrations and paste the secret token.",
        "docs_url": "https://developers.notion.com/docs/getting-started",
    },
    {
        "slug": "gcalendar",
        "name": "Google Calendar",
        "category": "Productivity",
        "auth_type": "OAuth2 / Google API",
        "fields": ["access_token", "calendar_id"],
        "setup_hint": "Supply a Google Calendar API OAuth access token or configure Google OAuth in .env.",
        "docs_url": "https://developers.google.com/calendar/api",
    },
    {
        "slug": "github",
        "name": "GitHub",
        "category": "Developer",
        "auth_type": "Personal Access Token",
        "fields": ["token"],
        "setup_hint": "Create a fine-grained GitHub Personal Access Token (repo scope for creating repositories).",
        "docs_url": "https://docs.github.com/en/authentication",
    },
    {
        "slug": "linkedin",
        "name": "LinkedIn",
        "category": "Social",
        "auth_type": "OAuth2 Access Token",
        "fields": ["access_token"],
        "setup_hint": "Uses the official LinkedIn REST API OAuth token.",
        "docs_url": "https://learn.microsoft.com/en-us/linkedin/",
    },
]

INTEGRATION_MAP = {i["slug"]: i for i in INTEGRATION_CATALOG}


def ensure_default_integrations(db: Session, user_id: str) -> List[IntegrationConfig]:
    existing = {
        row.slug: row
        for row in db.query(IntegrationConfig).filter(IntegrationConfig.user_id == user_id).all()
    }
    created = False
    for meta in INTEGRATION_CATALOG:
        if meta["slug"] not in existing:
            row = IntegrationConfig(
                user_id=user_id,
                slug=meta["slug"],
                name=meta["name"],
                connected=False,
                config={},
            )
            db.add(row)
            created = True
    if created:
        db.commit()
    return db.query(IntegrationConfig).filter(IntegrationConfig.user_id == user_id).order_by(IntegrationConfig.name).all()


def serialize_integration(row: IntegrationConfig) -> dict:
    meta = INTEGRATION_MAP.get(row.slug, {})
    return {
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "category": meta.get("category", "Custom"),
        "auth_type": meta.get("auth_type", "API Key"),
        "fields": meta.get("fields", ["token"]),
        "setup_hint": meta.get("setup_hint", "Custom API integration."),
        "docs_url": meta.get("docs_url", ""),
        "connected": row.connected,
        "account_label": row.account_label,
        "has_credentials": bool(row.encrypted_credentials),
        "config": row.config or {},
        "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
    }


def _env_token_for(slug: str) -> Dict[str, str]:
    s = get_settings()
    if slug == "github" and s.github_token:
        return {"token": s.github_token}
    if slug == "notion" and s.notion_api_key:
        return {"api_key": s.notion_api_key}
    if slug == "slack" and s.slack_bot_token:
        return {"bot_token": s.slack_bot_token}
    if slug == "whatsapp" and s.whatsapp_access_token:
        return {"access_token": s.whatsapp_access_token, "phone_number_id": s.whatsapp_phone_number_id}
    if slug == "linkedin" and s.linkedin_access_token:
        return {"access_token": s.linkedin_access_token}
    return {}


def get_integration_creds(db: Session, user_id: str, slug: str) -> dict:
    import json
    row = db.query(IntegrationConfig).filter(IntegrationConfig.user_id == user_id, IntegrationConfig.slug == slug).first()
    creds = {}
    if row and row.encrypted_credentials:
        raw = decrypt_secret(row.encrypted_credentials)
        if raw:
            try:
                creds = json.loads(raw)
            except json.JSONDecodeError:
                creds = {}
    if not creds:
        creds = _env_token_for(slug)
    return creds


def save_integration_creds(db: Session, user_id: str, slug: str, credentials: dict, account_label: str = "") -> IntegrationConfig:
    import json
    ensure_default_integrations(db, user_id)
    row = db.query(IntegrationConfig).filter(IntegrationConfig.user_id == user_id, IntegrationConfig.slug == slug).first()
    if not row:
        row = IntegrationConfig(user_id=user_id, slug=slug, name=slug.title())
        db.add(row)
    row.encrypted_credentials = encrypt_secret(json.dumps(credentials)) if credentials else ""
    row.account_label = account_label
    row.connected = bool(credentials)
    row.last_checked_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    db.refresh(row)
    return row


async def verify_integration(db: Session, user_id: str, slug: str) -> dict:
    creds = get_integration_creds(db, user_id, slug)
    if not creds:
        return {"ok": False, "slug": slug, "message": f"No credentials configured for {slug}."}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            if slug == "github":
                token = creds.get("token", "")
                r = await client.get("https://api.github.com/user", headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
                r.raise_for_status()
                login = r.json().get("login", "")
                return {"ok": True, "slug": slug, "account_label": f"@{login}", "message": f"Connected as @{login}"}
            elif slug == "notion":
                token = creds.get("api_key", "")
                r = await client.get("https://api.notion.com/v1/users/me", headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28"})
                r.raise_for_status()
                return {"ok": True, "slug": slug, "account_label": r.json().get("name", "Notion Bot"), "message": "Connected to Notion API."}
            elif slug == "slack":
                token = creds.get("bot_token", "")
                r = await client.post("https://slack.com/api/auth.test", headers={"Authorization": f"Bearer {token}"})
                data = r.json()
                if not data.get("ok"):
                    return {"ok": False, "slug": slug, "message": f"Slack error: {data.get('error', 'unknown')}"}
                return {"ok": True, "slug": slug, "account_label": f"{data.get('team')} / @{data.get('user')}", "message": "Connected to Slack."}
            elif slug == "gmail":
                token = creds.get("access_token", "")
                r = await client.get("https://gmail.googleapis.com/gmail/v1/users/me/profile", headers={"Authorization": f"Bearer {token}"})
                r.raise_for_status()
                email = r.json().get("emailAddress", "")
                return {"ok": True, "slug": slug, "account_label": email, "message": f"Connected Gmail ({email})."}
            elif slug == "gcalendar":
                token = creds.get("access_token", "")
                r = await client.get("https://www.googleapis.com/calendar/v3/users/me/calendarList", headers={"Authorization": f"Bearer {token}"})
                r.raise_for_status()
                return {"ok": True, "slug": slug, "account_label": f"{len(r.json().get('items', []))} calendars", "message": "Connected to Google Calendar."}
            elif slug == "whatsapp":
                token = creds.get("access_token", "")
                phone_id = creds.get("phone_number_id", "")
                if not phone_id:
                    return {"ok": False, "slug": slug, "message": "Missing WhatsApp Phone Number ID."}
                r = await client.get(f"https://graph.facebook.com/v20.0/{phone_id}", headers={"Authorization": f"Bearer {token}"})
                r.raise_for_status()
                return {"ok": True, "slug": slug, "account_label": r.json().get("display_phone_number", phone_id), "message": "Connected to WhatsApp Cloud API."}
            elif slug == "linkedin":
                token = creds.get("access_token", "")
                r = await client.get("https://api.linkedin.com/v2/userinfo", headers={"Authorization": f"Bearer {token}"})
                r.raise_for_status()
                return {"ok": True, "slug": slug, "account_label": r.json().get("name", "LinkedIn User"), "message": "Connected to LinkedIn."}
            return {"ok": True, "slug": slug, "account_label": "Custom", "message": "Credentials saved."}
    except Exception as exc:
        return {"ok": False, "slug": slug, "message": f"Verification failed: {exc}"}


async def send_gmail_message(db: Session, user_id: str, to: str, subject: str, body: str) -> dict:
    import base64
    from email.message import EmailMessage
    creds = get_integration_creds(db, user_id, "gmail")
    token = creds.get("access_token", "")
    if not token:
        return {"ok": False, "message": "Gmail integration is not configured. Connect Gmail in Integrations first."}
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"raw": encoded},
        )
        r.raise_for_status()
        return {"ok": True, "message_id": r.json().get("id", ""), "message": f"Email sent to {to}."}


async def create_github_repo(db: Session, user_id: str, name: str, description: str = "", private: bool = True) -> dict:
    creds = get_integration_creds(db, user_id, "github")
    token = creds.get("token", "")
    if not token:
        return {"ok": False, "message": "GitHub integration is not configured. Add a Personal Access Token in Integrations."}
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(
            "https://api.github.com/user/repos",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            json={"name": name, "description": description, "private": private, "auto_init": True},
        )
        r.raise_for_status()
        data = r.json()
        return {"ok": True, "url": data.get("html_url", ""), "full_name": data.get("full_name", "")}
