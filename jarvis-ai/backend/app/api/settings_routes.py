import datetime as dt
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_current_user, log_audit
from app.integrations.service import create_github_repo, send_gmail_message
from app.models.entities import ApprovalRequest, AuditLog, TokenUsage, User
from app.services.llm_providers import test_provider_connection
from app.services.provider_store import (
    list_provider_statuses,
    resolve_provider_credentials,
    save_provider_config,
)

router = APIRouter(prefix="/api", tags=["settings-security"])


class ProviderUpdateBody(BaseModel):
    api_key: str | None = None
    base_url: str | None = None
    default_model: str | None = None
    enabled: bool | None = None
    priority: int | None = None
    extra_config: dict | None = None
    clear_key: bool = False


class ApprovalResolveBody(BaseModel):
    decision: str  # "approve" | "reject"


@router.get("/providers")
def get_providers(category: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"providers": list_provider_statuses(db, user.id, category=category)}


@router.put("/providers/{provider}")
def update_provider(
    provider: str,
    body: ProviderUpdateBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updated = save_provider_config(
        db=db,
        user_id=user.id,
        provider=provider,
        api_key=body.api_key,
        base_url=body.base_url,
        default_model=body.default_model,
        enabled=body.enabled,
        priority=body.priority,
        extra_config=body.extra_config,
        clear_key=body.clear_key,
    )
    log_audit(db, "provider", f"Updated provider config: {provider} (clear={body.clear_key})", user_id=user.id)
    return {"provider": updated}


@router.post("/providers/{provider}/test")
async def test_provider(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    creds = resolve_provider_credentials(db, user.id, provider)
    result = await test_provider_connection(creds)
    log_audit(db, "provider_test", f"Tested {provider}: ok={result['ok']}", user_id=user.id, status_label="ok" if result["ok"] else "error")
    return result


@router.get("/usage")
def token_usage_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(
            TokenUsage.provider,
            TokenUsage.model,
            func.sum(TokenUsage.prompt_tokens),
            func.sum(TokenUsage.completion_tokens),
            func.sum(TokenUsage.total_tokens),
            func.count(TokenUsage.id),
        )
        .filter(TokenUsage.user_id == user.id)
        .group_by(TokenUsage.provider, TokenUsage.model)
        .all()
    )
    breakdown = [
        {
            "provider": r[0],
            "model": r[1],
            "prompt_tokens": int(r[2] or 0),
            "completion_tokens": int(r[3] or 0),
            "total_tokens": int(r[4] or 0),
            "requests": int(r[5] or 0),
        }
        for r in rows
    ]
    return {
        "total_tokens": sum(b["total_tokens"] for b in breakdown),
        "total_requests": sum(b["requests"] for b in breakdown),
        "breakdown": breakdown,
    }


@router.get("/security/audit")
def list_audit_logs(limit: int = 80, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(AuditLog)
        .filter((AuditLog.user_id == user.id) | (AuditLog.user_id.is_(None)))
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 200))
        .all()
    )
    return {
        "logs": [
            {
                "id": r.id,
                "event_type": r.event_type,
                "action": r.action,
                "status": r.status,
                "ip_address": r.ip_address,
                "meta": r.meta or {},
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/security/approvals")
def list_approvals(status_filter: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(ApprovalRequest).filter(ApprovalRequest.user_id == user.id)
    if status_filter:
        q = q.filter(ApprovalRequest.status == status_filter)
    rows = q.order_by(ApprovalRequest.created_at.desc()).limit(100).all()
    return {
        "approvals": [
            {
                "id": r.id,
                "action_type": r.action_type,
                "title": r.title,
                "details": r.details or {},
                "status": r.status,
                "result": r.result or {},
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "resolved_at": r.resolved_at.isoformat() if r.resolved_at else None,
            }
            for r in rows
        ]
    }


@router.post("/security/approvals/{approval_id}/resolve")
async def resolve_approval(
    approval_id: str,
    body: ApprovalResolveBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.id == approval_id, ApprovalRequest.user_id == user.id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if req.status != "pending":
        raise HTTPException(status_code=409, detail=f"Request already {req.status}.")

    if body.decision == "reject":
        req.status = "rejected"
        req.resolved_at = dt.datetime.now(dt.timezone.utc)
        req.result = {"message": "Rejected by user."}
        db.commit()
        log_audit(db, "approval", f"Rejected: {req.title}", user_id=user.id)
        return {"approval": {"id": req.id, "status": req.status, "result": req.result}}

    if body.decision != "approve":
        raise HTTPException(status_code=400, detail="decision must be 'approve' or 'reject'.")

    exec_result = {"ok": True, "message": "Approved by user."}
    final_status = "executed"
    try:
        details = req.details or {}
        if req.action_type == "send_email":
            exec_result = await send_gmail_message(
                db, user.id, details.get("to", ""), details.get("subject", ""), details.get("body", "")
            )
            if not exec_result.get("ok"):
                final_status = "failed"
        elif req.action_type == "github_repo":
            exec_result = await create_github_repo(
                db,
                user.id,
                details.get("name", ""),
                details.get("description", ""),
                bool(details.get("private", True)),
            )
            if not exec_result.get("ok"):
                final_status = "failed"
        else:
            exec_result = {"ok": True, "message": "Action approved. Proceed from the respective workspace."}
    except Exception as exc:
        final_status = "failed"
        exec_result = {"ok": False, "message": str(exc)}

    req.status = final_status
    req.result = exec_result
    req.resolved_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    log_audit(db, "approval", f"Approved ({final_status}): {req.title}", user_id=user.id, status_label=final_status)
    return {"approval": {"id": req.id, "status": req.status, "result": req.result}}
