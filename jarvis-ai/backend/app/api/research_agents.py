from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.agents.orchestrator import SPECIALIZED_AGENTS, run_orchestrator
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import AgentRun, MediaAsset, ResearchReport, User
from app.research.service import export_report_to_pdf, fetch_webpage_text, run_deep_research, web_search
from app.security.sandbox import run_sandboxed_python
from app.services.media_studio import analyze_image_with_vision, generate_image, generate_video, save_uploaded_media

router = APIRouter(prefix="/api", tags=["research-agents-studio"])


class SearchBody(BaseModel):
    query: str
    max_results: int = 6


class ResearchBody(BaseModel):
    query: str
    mode: str = "deep"
    provider: str = ""
    model: str = ""


class AgentRunBody(BaseModel):
    objective: str
    agent: str = "auto"
    provider: str = ""
    model: str = ""


class CodeRunBody(BaseModel):
    code: str
    timeout_seconds: int = 15


class ImageGenBody(BaseModel):
    prompt: str
    provider: str = "auto"
    size: str = "1024x1024"
    n: int = 1


class VideoGenBody(BaseModel):
    prompt: str
    duration_seconds: int = 5


# --- Web Search & Deep Research ---
@router.post("/research/search")
async def api_web_search(body: SearchBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        results, engine = await web_search(db, user.id, body.query, max_results=body.max_results)
        return {"engine": engine, "results": results}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/research/fetch")
async def api_fetch_page(url: str, _user: User = Depends(get_current_user)):
    try:
        return await fetch_webpage_text(url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/research/deep")
async def api_deep_research(body: ResearchBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        res = await run_deep_research(db, user.id, body.query, mode=body.mode, provider=body.provider, model=body.model)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    report = ResearchReport(
        user_id=user.id,
        query=body.query,
        mode=body.mode,
        subtasks=res["subtasks"],
        sources=res["sources"],
        report_markdown=res["report_markdown"],
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {
        "report": {
            "id": report.id,
            "query": report.query,
            "mode": report.mode,
            "search_engine": res["search_engine"],
            "subtasks": report.subtasks,
            "sources": report.sources,
            "report_markdown": report.report_markdown,
            "provider": res["provider"],
            "model": res["model"],
            "created_at": report.created_at.isoformat() if report.created_at else None,
        }
    }


@router.get("/research/reports")
def list_research_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ResearchReport).filter(ResearchReport.user_id == user.id).order_by(ResearchReport.created_at.desc()).limit(30).all()
    return {
        "reports": [
            {
                "id": r.id,
                "query": r.query,
                "mode": r.mode,
                "subtasks": r.subtasks or [],
                "sources": r.sources or [],
                "report_markdown": r.report_markdown,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/research/reports/{report_id}/pdf")
def download_report_pdf(report_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(ResearchReport).filter(ResearchReport.id == report_id, ResearchReport.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found.")
    pdf_path = export_report_to_pdf(r.query, r.report_markdown, r.sources or [], r.id)
    r.pdf_path = str(pdf_path)
    db.commit()
    return FileResponse(str(pdf_path), media_type="application/pdf", filename=f"jarvis_research_{r.id[:8]}.pdf")


# --- AI Agents ---
@router.get("/agents")
def list_agents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    runs = db.query(AgentRun).filter(AgentRun.user_id == user.id).order_by(AgentRun.created_at.desc()).limit(30).all()
    return {
        "agents": SPECIALIZED_AGENTS,
        "runs": [
            {
                "id": r.id,
                "agent_type": r.agent_type,
                "objective": r.objective,
                "status": r.status,
                "steps": r.steps or [],
                "result": r.result,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in runs
        ],
    }


@router.post("/agents/run")
async def run_agent(body: AgentRunBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = await run_orchestrator(db, user.id, body.objective, requested_agent=body.agent, provider=body.provider, model=body.model)
    return {
        "run": {
            "id": run.id,
            "agent_type": run.agent_type,
            "objective": run.objective,
            "status": run.status,
            "steps": run.steps or [],
            "result": run.result,
            "created_at": run.created_at.isoformat() if run.created_at else None,
        }
    }


# --- Code Interpreter (Sandboxed Python) ---
@router.post("/interpreter/run")
async def run_interpreter(
    code: str = Form(...),
    timeout_seconds: int = Form(15),
    dataset: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
):
    ds_path: Optional[Path] = None
    if dataset and dataset.filename:
        raw = await dataset.read()
        ds_path = save_uploaded_media(user.id, dataset.filename, raw, "dataset")
    try:
        return run_sandboxed_python(code, dataset_path=ds_path, timeout_seconds=timeout_seconds)
    finally:
        if ds_path:
            ds_path.unlink(missing_ok=True)


# --- Image & Video Studios ---
@router.get("/studio/assets")
def list_media_assets(media_type: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(MediaAsset).filter(MediaAsset.user_id == user.id)
    if media_type:
        q = q.filter(MediaAsset.media_type == media_type)
    rows = q.order_by(MediaAsset.created_at.desc()).limit(50).all()
    return {
        "assets": [
            {
                "id": a.id,
                "media_type": a.media_type,
                "prompt": a.prompt,
                "provider": a.provider,
                "model": a.model,
                "remote_url": a.remote_url,
                "analysis": a.analysis,
                "meta": a.meta or {},
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ]
    }


@router.post("/studio/image/generate")
async def api_generate_image(body: ImageGenBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return await generate_image(db, user.id, body.prompt, provider=body.provider, size=body.size, n=body.n)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/studio/image/analyze")
async def api_analyze_image(
    file: UploadFile = File(...),
    question: str = Form("Describe this image in detail."),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    mime = file.content_type or "image/png"
    return await analyze_image_with_vision(db, user.id, raw, mime, question)


@router.post("/studio/video/generate")
async def api_generate_video(body: VideoGenBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return await generate_video(db, user.id, body.prompt, duration_seconds=body.duration_seconds)


@router.post("/studio/video/upload")
async def api_upload_video(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    saved = save_uploaded_media(user.id, file.filename or "video.mp4", raw, "video")
    size_mb = round(len(raw) / (1024 * 1024), 2)
    note = (
        f"Uploaded {saved.name} ({size_mb} MB). "
        "For full speech transcription and scene Q&A, configure an OpenAI Whisper/Gemini Vision key in Settings (and install FFmpeg for frame extraction)."
    )
    asset = MediaAsset(
        user_id=user.id,
        media_type="video",
        prompt=saved.name,
        provider="local_upload",
        storage_path=str(saved),
        analysis=note,
        meta={"size_mb": size_mb, "content_type": file.content_type or ""},
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {"asset": {"id": asset.id, "filename": saved.name, "size_mb": size_mb, "analysis": note}}
