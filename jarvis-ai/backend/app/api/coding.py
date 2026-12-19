from pathlib import Path
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.coding.service import (
    ai_generate_or_edit_files,
    append_execution_log,
    create_project_scaffold,
    list_project_tree,
    open_in_vscode,
    resolve_project_path,
    run_project_command,
    start_dev_server,
)
from app.core.database import get_db
from app.core.emergency import emergency_coordinator
from app.core.security import get_current_user, log_audit
from app.models.entities import Project, User

router = APIRouter(prefix="/api/projects", tags=["coding-projects"])


class ProjectCreateBody(BaseModel):
    name: str
    template: str = "react-tailwind"
    description: str = ""
    overwrite: bool = False


class FileWriteBody(BaseModel):
    path: str
    content: str


class AICodeBody(BaseModel):
    instruction: str
    provider: str = ""
    model: str = ""


class ApplyFilesBody(BaseModel):
    files: List[dict]
    summary: str = "Applied AI-generated changes"


class CommandBody(BaseModel):
    argv: List[str]


class DevServerBody(BaseModel):
    port: int = 5173


def _serialize_proj(p: Project) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "path": p.path,
        "tech_stack": p.tech_stack,
        "status": p.status,
        "dev_server_url": p.dev_server_url,
        "execution_log": p.execution_log or [],
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _get_proj(db: Session, user: User, project_id: str) -> Project:
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return proj


@router.get("")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Project).filter(Project.user_id == user.id).order_by(Project.updated_at.desc()).all()
    return {"projects": [_serialize_proj(p) for p in rows], "running_servers": emergency_coordinator.list_processes()}


@router.post("", status_code=201)
def create_project(body: ProjectCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        proj = create_project_scaffold(
            db, user.id, name=body.name, template=body.template, description=body.description, overwrite=body.overwrite
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    log_audit(db, "coding", f"Created project '{proj.name}' ({proj.tech_stack})", user_id=user.id)
    return {"project": _serialize_proj(proj)}


@router.get("/{project_id}")
def get_project(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    return {"project": _serialize_proj(proj), "files": list_project_tree(proj)}


@router.get("/{project_id}/file")
def read_file_content(project_id: str, path: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    try:
        target = resolve_project_path(proj, path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    return {"path": path, "content": target.read_text(encoding="utf-8", errors="ignore")}


@router.put("/{project_id}/file")
def write_file_content(project_id: str, body: FileWriteBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    try:
        target = resolve_project_path(proj, body.path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body.content, encoding="utf-8")
    append_execution_log(db, proj, "file_saved", body.path, "ok")
    return {"ok": True, "path": body.path, "bytes": len(body.content.encode("utf-8"))}


@router.post("/{project_id}/vscode")
def open_project_vscode(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    res = open_in_vscode(proj.path)
    append_execution_log(db, proj, "open_vscode", res.get("message", ""), "ok" if res.get("ok") else "error")
    return res


@router.post("/{project_id}/ai-edit")
async def propose_ai_edits(project_id: str, body: AICodeBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    return await ai_generate_or_edit_files(db, user.id, proj, body.instruction, provider=body.provider, model=body.model)


@router.post("/{project_id}/apply-files")
def apply_ai_edits(project_id: str, body: ApplyFilesBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    changed = []
    for f in body.files:
        rel = str(f.get("path", "")).strip()
        content = str(f.get("content", ""))
        if not rel:
            continue
        target = resolve_project_path(proj, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        changed.append(rel)
    append_execution_log(db, proj, "ai_apply", f"{body.summary} ({len(changed)} files: {', '.join(changed[:8])})", "ok")
    return {"ok": True, "changed_files": changed}


@router.post("/{project_id}/run")
def run_command(project_id: str, body: CommandBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    return run_project_command(db, proj, body.argv)


@router.post("/{project_id}/dev-server/start")
def start_server(project_id: str, body: DevServerBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_proj(db, user, project_id)
    return start_dev_server(db, proj, port=body.port)


@router.post("/processes/{process_id}/stop")
def stop_server(process_id: str, _user: User = Depends(get_current_user)):
    ok = emergency_coordinator.stop_process(process_id)
    return {"stopped": ok}
