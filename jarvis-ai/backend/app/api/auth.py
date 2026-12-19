from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    log_audit,
    verify_password,
)
from app.integrations.service import ensure_default_integrations
from app.models.entities import KnowledgeBase, User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=200)
    preferred_language: str = "en"


class LoginBody(BaseModel):
    email: str
    password: str


class ProfileUpdateBody(BaseModel):
    name: str | None = None
    preferred_language: str | None = None
    theme: str | None = None
    voice_speed: float | None = None
    voice_volume: float | None = None
    voice_name: str | None = None


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "plan": user.plan,
        "preferred_language": user.preferred_language,
        "theme": user.theme,
        "voice_speed": user.voice_speed,
        "voice_volume": user.voice_volume,
        "voice_name": user.voice_name,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/setup-status")
def setup_status(db: Session = Depends(get_db)):
    count = db.query(User).count()
    return {"has_users": count > 0, "user_count": count}


@router.post("/register", status_code=201)
def register(body: RegisterBody, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        preferred_language=body.preferred_language if body.preferred_language in ("en", "hi", "hinglish") else "en",
    )
    db.add(user)
    db.flush()
    db.add(KnowledgeBase(user_id=user.id, name="General Knowledge Base", description="Default RAG knowledge base for uploaded documents."))
    db.commit()
    db.refresh(user)
    ensure_default_integrations(db, user.id)

    token = create_access_token(user.id, user.email)
    response.set_cookie("jarvis_token", token, httponly=True, samesite="lax", max_age=86400)
    log_audit(db, "auth", f"Registered user {email}", user_id=user.id, ip_address=request.client.host if request.client else "")
    return {"token": token, "user": _serialize_user(user)}


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(body.password, user.password_hash):
        log_audit(db, "auth", f"Failed login attempt for {email}", status_label="denied", ip_address=request.client.host if request.client else "")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    ensure_default_integrations(db, user.id)
    token = create_access_token(user.id, user.email)
    response.set_cookie("jarvis_token", token, httponly=True, samesite="lax", max_age=86400)
    log_audit(db, "auth", f"User logged in: {email}", user_id=user.id, ip_address=request.client.host if request.client else "")
    return {"token": token, "user": _serialize_user(user)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("jarvis_token")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": _serialize_user(user)}


@router.patch("/profile")
def update_profile(body: ProfileUpdateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.name is not None and body.name.strip():
        user.name = body.name.strip()
    if body.preferred_language in ("en", "hi", "hinglish"):
        user.preferred_language = body.preferred_language
    if body.theme in ("dark", "light"):
        user.theme = body.theme
    if body.voice_speed is not None:
        user.voice_speed = max(0.5, min(2.0, body.voice_speed))
    if body.voice_volume is not None:
        user.voice_volume = max(0.0, min(1.0, body.voice_volume))
    if body.voice_name is not None:
        user.voice_name = body.voice_name[:120]
    db.commit()
    db.refresh(user)
    return {"user": _serialize_user(user)}
