import base64
import re
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.coding.service import create_project_scaffold, open_in_vscode
from app.core.database import get_db
from app.core.emergency import emergency_coordinator
from app.core.security import get_current_user, log_audit
from app.models.entities import ApprovalRequest, User
from app.services.desktop_bridge import check_external_desktop_bridge, execute_local_desktop_action
from app.services.llm_providers import generate_complete
from app.services.media_studio import analyze_image_with_vision
from app.voice.service import get_voice_capabilities, synthesize_speech_bytes, transcribe_audio

router = APIRouter(prefix="/api/jarvis", tags=["jarvis"])


class JarvisCommandBody(BaseModel):
    command: str
    provider: str = ""
    model: str = ""
    language: str = ""


class DesktopActionBody(BaseModel):
    action: str
    params: dict = {}


class MicStateBody(BaseModel):
    mic_muted: bool | None = None
    listening: bool | None = None
    wake_word_enabled: bool | None = None


class TTSBody(BaseModel):
    text: str
    provider: str = "auto"
    voice_id: str = ""


@router.get("/status")
async def jarvis_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    bridge = await check_external_desktop_bridge()
    return {
        "emergency": emergency_coordinator.status(),
        "desktop_bridge": bridge,
        "voice": get_voice_capabilities(db, user.id),
    }


@router.post("/stop")
def emergency_stop(reason: str = "Stop Jarvis triggered", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    res = emergency_coordinator.trigger_emergency_stop(reason=reason)
    log_audit(db, "emergency_stop", reason, user_id=user.id, meta=res)
    return res


@router.post("/reset")
def reset_emergency(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    st = emergency_coordinator.reset_emergency()
    log_audit(db, "emergency_reset", "Emergency stop cleared by user", user_id=user.id)
    return st


@router.post("/mic")
def update_mic_state(body: MicStateBody, _user: User = Depends(get_current_user)):
    if body.mic_muted is not None:
        emergency_coordinator.mic_muted = body.mic_muted
        if body.mic_muted:
            emergency_coordinator.listening = False
    if body.listening is not None and not emergency_coordinator.mic_muted:
        emergency_coordinator.listening = body.listening
    if body.wake_word_enabled is not None and not emergency_coordinator.mic_muted:
        emergency_coordinator.wake_word_enabled = body.wake_word_enabled
    return emergency_coordinator.status()


@router.post("/action")
def run_desktop_action(body: DesktopActionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = execute_local_desktop_action(body.action, body.params)
    log_audit(db, "desktop_action", f"{body.action}: ok={result.get('ok')}", user_id=user.id, meta={"params": body.params})
    return result


@router.post("/command")
async def handle_jarvis_command(body: JarvisCommandBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Routes natural-language English/Hindi/Hinglish voice/text commands safely."""
    raw = body.command.strip()
    low = re.sub(r"^(hey\s+jarvis|ok\s+jarvis|jarvis)[,\s]*", "", raw, flags=re.IGNORECASE).strip().lower()
    if not low:
        return {"ok": True, "intent": "wake", "speech": "Yes, I am listening. How can I help you?"}

    # Emergency stop intent
    if any(p in low for p in ("stop jarvis", "emergency stop", "ruk jao", "band karo sab")):
        res = emergency_coordinator.trigger_emergency_stop("Voice command: Stop Jarvis")
        log_audit(db, "emergency_stop", f"Voice stop: {raw}", user_id=user.id)
        return {"ok": True, "intent": "emergency_stop", "result": res, "speech": "All active JARVIS tasks and automations have been stopped safely."}

    # Coding environment intent
    if any(p in low for p in ("open my coding environment", "open coding environment", "coding environment kholo", "start coding")):
        res = execute_local_desktop_action("open_coding_environment", {})
        log_audit(db, "jarvis_cmd", f"open_coding_environment: {res.get('ok')}", user_id=user.id)
        return {"ok": res["ok"], "intent": "open_coding_environment", "result": res, "speech": res["message"]}

    # Open VS Code / Chrome / Edge / Calculator / Notepad / Terminal
    if re.search(r"\b(open|launch|kholo|start)\b", low):
        if "vs code" in low or "vscode" in low or "visual studio code" in low:
            res = execute_local_desktop_action("open_app", {"app": "vscode"})
            return {"ok": res["ok"], "intent": "open_app", "result": res, "speech": res["message"]}
        if "chrome" in low or "browser" in low:
            res = execute_local_desktop_action("open_app", {"app": "chrome"})
            return {"ok": res["ok"], "intent": "open_app", "result": res, "speech": res["message"]}
        if "downloads" in low or "download folder" in low:
            res = execute_local_desktop_action("open_folder", {"folder": "downloads"})
            return {"ok": res["ok"], "intent": "open_folder", "result": res, "speech": res["message"]}
        if "documents" in low:
            res = execute_local_desktop_action("open_folder", {"folder": "documents"})
            return {"ok": res["ok"], "intent": "open_folder", "result": res, "speech": res["message"]}
        if "desktop folder" in low:
            res = execute_local_desktop_action("open_folder", {"folder": "desktop"})
            return {"ok": res["ok"], "intent": "open_folder", "result": res, "speech": res["message"]}
        if "notepad" in low:
            res = execute_local_desktop_action("open_app", {"app": "notepad"})
            return {"ok": res["ok"], "intent": "open_app", "result": res, "speech": res["message"]}
        if "calculator" in low or "calc" in low:
            res = execute_local_desktop_action("open_app", {"app": "calculator"})
            return {"ok": res["ok"], "intent": "open_app", "result": res, "speech": res["message"]}
        if "terminal" in low or "powershell" in low:
            res = execute_local_desktop_action("open_app", {"app": "terminal"})
            return {"ok": res["ok"], "intent": "open_app", "result": res, "speech": res["message"]}
        if "github" in low and "create" not in low:
            res = execute_local_desktop_action("open_url", {"url": "https://github.com"})
            return {"ok": res["ok"], "intent": "open_url", "result": res, "speech": "Opened GitHub in your browser."}

    # Create folder on desktop
    folder_match = re.search(r"create\s+(?:a\s+)?(?:new\s+)?folder\s+(?:named\s+|called\s+)?([a-zA-Z0-9_\- ]+?)(?:\s+on\s+(?:my\s+)?(desktop|documents|downloads))?$", low)
    if folder_match:
        name = folder_match.group(1).strip()
        if name.lower() in ("on my desktop", "on desktop"):
            name = "JARVIS_Folder"
            loc = "desktop"
        else:
            loc = folder_match.group(2) or "desktop"
        res = execute_local_desktop_action("create_folder", {"name": name, "location": loc})
        return {"ok": res["ok"], "intent": "create_folder", "result": res, "speech": res["message"]}

    # Email approval workflow
    if "send an email" in low or "send email" in low or "email bhejo" in low:
        approval = ApprovalRequest(
            user_id=user.id,
            action_type="send_email",
            title=f"Send email draft: {raw[:80]}",
            details={"to": "", "subject": "Draft from JARVIS", "body": raw, "note": "Fill recipient & edit body in Security/Productivity before approving."},
            status="pending",
        )
        db.add(approval)
        db.commit()
        return {
            "ok": True,
            "intent": "email_approval_required",
            "approval_id": approval.id,
            "speech": "I have drafted the email request and paused for your confirmation. Please review the recipient and content in Pending Approvals before sending.",
        }

    # Explain screen intent
    if "explain the code on my screen" in low or "explain my screen" in low or "what is on my screen" in low:
        snap = execute_local_desktop_action("screenshot", {})
        if not snap.get("ok"):
            return {"ok": False, "intent": "screen_explain", "result": snap, "speech": snap["message"]}
        img_bytes = base64.b64decode(snap["image_base64"])
        vis = await analyze_image_with_vision(db, user.id, img_bytes, "image/png", "Explain the code or content visible on this screen concisely and clearly.")
        return {
            "ok": vis.get("ok", False),
            "intent": "screen_explain",
            "screenshot_preview": f"data:image/png;base64,{snap['image_base64']}",
            "result": vis,
            "speech": vis.get("analysis") or vis.get("message", "Vision analysis requires Gemini or OpenAI API key."),
        }

    # Create website / React project scaffold intent
    if any(p in low for p in ("create a react", "create portfolio", "create a website", "create an e-commerce", "build a website")):
        template = "html-css-js" if "html" in low and "react" not in low else "react-tailwind"
        if "fastapi" in low:
            template = "python-fastapi"
        elif "machine learning" in low or "ml project" in low:
            template = "python-ml"
        slug = "jarvis-portfolio" if "portfolio" in low else ("jarvis-ecommerce" if "e-commerce" in low or "ecommerce" in low else "jarvis-web-app")
        try:
            proj = create_project_scaffold(db, user.id, slug, template=template, description=raw)
            vsc = open_in_vscode(proj.path)
            return {
                "ok": True,
                "intent": "create_project",
                "project_id": proj.id,
                "path": proj.path,
                "vscode": vsc,
                "speech": (
                    f"I created the {template} project '{proj.name}' at {proj.path} "
                    "and opened it in VS Code. Open AI Coding Assistant to install dependencies, edit files with AI, and launch the live preview."
                ),
            }
        except FileExistsError as exc:
            return {"ok": False, "intent": "create_project_exists", "speech": str(exc)}

    # System status telemetry
    if any(p in low for p in ("system status", "cpu usage", "battery", "ram usage", "memory usage")):
        info = execute_local_desktop_action("list_system_info", {})
        speech = f"CPU is at {info.get('cpu_percent')} percent, RAM usage is {info.get('memory_percent')} percent, and {info.get('disk_free_gb')} GB disk space is free."
        return {"ok": True, "intent": "system_info", "result": info, "speech": speech}

    # Default: Conversational LLM brain
    resp = await generate_complete(
        db,
        user.id,
        body.provider or None,
        body.model or None,
        [
            {"role": "system", "content": "You are JARVIS, a concise, helpful personal Windows AI assistant. Reply in a natural spoken style matching the user's language (English, Hindi, or Hinglish)."},
            {"role": "user", "content": raw},
        ],
    )
    return {
        "ok": bool(resp["content"]),
        "intent": "chat",
        "provider": resp["provider"],
        "model": resp["model"],
        "speech": resp["content"] or resp["error"],
    }


@router.post("/screen/explain")
async def explain_screen(question: str = Form("Explain the code or UI visible on this screen."), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    snap = execute_local_desktop_action("screenshot", {})
    if not snap.get("ok"):
        raise HTTPException(status_code=500, detail=snap.get("message", "Could not capture screen."))
    img_bytes = base64.b64decode(snap["image_base64"])
    vis = await analyze_image_with_vision(db, user.id, img_bytes, "image/png", question)
    return {"screenshot_preview": f"data:image/png;base64,{snap['image_base64']}", "analysis": vis}


@router.get("/voice/capabilities")
def voice_caps(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_voice_capabilities(db, user.id)


@router.post("/voice/tts")
async def voice_tts(body: TTSBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    res = await synthesize_speech_bytes(db, user.id, body.text, provider=body.provider, voice_id=body.voice_id)
    if not res:
        return {"fallback": "browser_synthesis", "message": "No server-side TTS configured; using browser SpeechSynthesis."}
    return Response(content=res["audio"], media_type=res["media_type"], headers={"X-TTS-Provider": res["provider"]})


@router.post("/voice/stt")
async def voice_stt(
    file: UploadFile = File(...),
    language: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    return await transcribe_audio(db, user.id, content, filename=file.filename or "audio.webm", language=language)
