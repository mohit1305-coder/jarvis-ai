import datetime as dt
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_current_user, log_audit
from app.integrations.service import (
    ensure_default_integrations,
    save_integration_creds,
    serialize_integration,
    verify_integration,
)
from app.models.entities import ApprovalRequest, CalendarEvent, NoteItem, TaskItem, User

router = APIRouter(prefix="/api", tags=["productivity-integrations"])


class TaskCreateBody(BaseModel):
    title: str
    description: str = ""
    due_time: str = ""
    due_date: str = ""
    priority: str = "medium"
    focus_minutes: int = 30


class TaskUpdateBody(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    due_time: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    completed: Optional[bool] = None
    focus_minutes: Optional[int] = None


class EventCreateBody(BaseModel):
    title: str
    description: str = ""
    start_iso: str
    end_iso: str = ""
    reminder_minutes: int = 15


class NoteCreateBody(BaseModel):
    title: str
    content: str = ""
    tags: List[str] = []
    project_id: Optional[str] = None


class NoteUpdateBody(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    tags: Optional[List[str]] = None


class EmailDraftBody(BaseModel):
    to: str
    subject: str
    body: str


class IntegrationConnectBody(BaseModel):
    credentials: dict
    account_label: str = ""


class CustomIntegrationBody(BaseModel):
    slug: str
    name: str
    credentials: dict = {}


# --- Tasks ---
@router.get("/tasks")
def list_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(TaskItem).filter(TaskItem.user_id == user.id).order_by(TaskItem.completed.asc(), TaskItem.created_at.desc()).all()
    return {
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "due_time": t.due_time,
                "due_date": t.due_date,
                "priority": t.priority,
                "completed": t.completed,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "focus_minutes": t.focus_minutes,
            }
            for t in rows
        ]
    }


@router.post("/tasks", status_code=201)
def create_task(body: TaskCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = TaskItem(
        user_id=user.id,
        title=body.title.strip(),
        description=body.description.strip(),
        due_time=body.due_time.strip(),
        due_date=body.due_date or dt.date.today().isoformat(),
        priority=body.priority,
        focus_minutes=max(0, body.focus_minutes),
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"task": {"id": t.id, "title": t.title, "due_time": t.due_time, "due_date": t.due_date, "priority": t.priority, "completed": t.completed, "focus_minutes": t.focus_minutes}}


@router.patch("/tasks/{task_id}")
def update_task(task_id: str, body: TaskUpdateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    if body.title is not None:
        t.title = body.title.strip()
    if body.description is not None:
        t.description = body.description
    if body.due_time is not None:
        t.due_time = body.due_time
    if body.due_date is not None:
        t.due_date = body.due_date
    if body.priority is not None:
        t.priority = body.priority
    if body.focus_minutes is not None:
        t.focus_minutes = max(0, body.focus_minutes)
    if body.completed is not None:
        t.completed = body.completed
        t.completed_at = dt.datetime.now(dt.timezone.utc) if body.completed else None
    db.commit()
    db.refresh(t)
    return {"task": {"id": t.id, "title": t.title, "completed": t.completed, "due_time": t.due_time, "priority": t.priority, "focus_minutes": t.focus_minutes}}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    db.delete(t)
    db.commit()
    return {"ok": True}


# --- Productivity Analytics ---
@router.get("/productivity/summary")
def productivity_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id).all()
    completed = [t for t in tasks if t.completed]
    total_focus_min = sum((t.focus_minutes or 0) for t in completed)
    total_tasks = len(tasks)
    goals_pct = round((len(completed) / total_tasks) * 100) if total_tasks > 0 else 0

    today = dt.date.today()
    weekly = []
    for offset in range(6, -1, -1):
        day = today - dt.timedelta(days=offset)
        day_str = day.isoformat()
        day_done = sum(
            1
            for t in completed
            if (t.completed_at and t.completed_at.date() == day) or (not t.completed_at and t.due_date == day_str)
        )
        day_focus = sum(
            (t.focus_minutes or 0)
            for t in completed
            if (t.completed_at and t.completed_at.date() == day) or (not t.completed_at and t.due_date == day_str)
        )
        weekly.append({"day": day.strftime("%a"), "date": day_str, "tasks": day_done, "focus_hours": round(day_focus / 60, 1)})

    return {
        "tasks_completed": len(completed),
        "tasks_total": total_tasks,
        "focus_hours": round(total_focus_min / 60, 1),
        "goals_achieved_percent": goals_pct,
        "weekly": weekly,
    }


# --- Calendar ---
@router.get("/calendar")
def list_events(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(CalendarEvent).filter(CalendarEvent.user_id == user.id).order_by(CalendarEvent.start_iso.asc()).all()
    return {
        "events": [
            {
                "id": e.id,
                "title": e.title,
                "description": e.description,
                "start_iso": e.start_iso,
                "end_iso": e.end_iso,
                "reminder_minutes": e.reminder_minutes,
                "source": e.source,
            }
            for e in rows
        ]
    }


@router.post("/calendar", status_code=201)
def create_event(body: EventCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = CalendarEvent(
        user_id=user.id,
        title=body.title.strip(),
        description=body.description,
        start_iso=body.start_iso,
        end_iso=body.end_iso,
        reminder_minutes=body.reminder_minutes,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {"event": {"id": ev.id, "title": ev.title, "start_iso": ev.start_iso, "end_iso": ev.end_iso, "description": ev.description, "reminder_minutes": ev.reminder_minutes}}


@router.delete("/calendar/{event_id}")
def delete_event(event_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = db.query(CalendarEvent).filter(CalendarEvent.id == event_id, CalendarEvent.user_id == user.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    db.delete(ev)
    db.commit()
    return {"ok": True}


# --- Notes ---
@router.get("/notes")
def list_notes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(NoteItem).filter(NoteItem.user_id == user.id).order_by(NoteItem.updated_at.desc()).all()
    return {
        "notes": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "tags": n.tags or [],
                "project_id": n.project_id,
                "updated_at": n.updated_at.isoformat() if n.updated_at else None,
            }
            for n in rows
        ]
    }


@router.post("/notes", status_code=201)
def create_note(body: NoteCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = NoteItem(user_id=user.id, title=body.title.strip(), content=body.content, tags=body.tags, project_id=body.project_id)
    db.add(n)
    db.commit()
    db.refresh(n)
    return {"note": {"id": n.id, "title": n.title, "content": n.content, "tags": n.tags or [], "updated_at": n.updated_at.isoformat() if n.updated_at else None}}


@router.patch("/notes/{note_id}")
def update_note(note_id: str, body: NoteUpdateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(NoteItem).filter(NoteItem.id == note_id, NoteItem.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Note not found.")
    if body.title is not None:
        n.title = body.title.strip()
    if body.content is not None:
        n.content = body.content
    if body.tags is not None:
        n.tags = body.tags
    db.commit()
    db.refresh(n)
    return {"note": {"id": n.id, "title": n.title, "content": n.content, "tags": n.tags or []}}


@router.delete("/notes/{note_id}")
def delete_note(note_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(NoteItem).filter(NoteItem.id == note_id, NoteItem.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Note not found.")
    db.delete(n)
    db.commit()
    return {"ok": True}


# --- Email Draft Approval Workflow ---
@router.post("/email/draft-approval", status_code=201)
def queue_email_approval(body: EmailDraftBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = ApprovalRequest(
        user_id=user.id,
        action_type="send_email",
        title=f"Send email to {body.to}: {body.subject}",
        details={"to": body.to, "subject": body.subject, "body": body.body},
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    log_audit(db, "email", f"Queued email approval to {body.to}", user_id=user.id)
    return {"approval_id": req.id, "status": "pending", "message": "Email queued for explicit approval before sending."}


# --- Integrations ---
@router.get("/integrations")
def list_integrations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = ensure_default_integrations(db, user.id)
    return {"integrations": [serialize_integration(r) for r in rows]}


@router.post("/integrations/{slug}/connect")
async def connect_integration(slug: str, body: IntegrationConnectBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = save_integration_creds(db, user.id, slug, body.credentials, account_label=body.account_label)
    check = await verify_integration(db, user.id, slug)
    if check.get("ok") and check.get("account_label"):
        row.account_label = check["account_label"]
        row.connected = True
    elif not check.get("ok"):
        row.connected = False
    db.commit()
    db.refresh(row)
    log_audit(db, "integration", f"Configured {slug}: ok={check.get('ok')}", user_id=user.id)
    return {"integration": serialize_integration(row), "verification": check}


@router.post("/integrations/{slug}/verify")
async def check_integration(slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return await verify_integration(db, user.id, slug)


@router.delete("/integrations/{slug}")
def disconnect_integration(slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = save_integration_creds(db, user.id, slug, {}, account_label="")
    row.connected = False
    db.commit()
    return {"integration": serialize_integration(row)}


@router.post("/integrations/custom", status_code=201)
def add_custom_integration(body: CustomIntegrationBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    slug = body.slug.strip().lower().replace(" ", "_")
    row = save_integration_creds(db, user.id, slug, body.credentials, account_label=body.name)
    row.name = body.name.strip()
    db.commit()
    db.refresh(row)
    return {"integration": serialize_integration(row)}
