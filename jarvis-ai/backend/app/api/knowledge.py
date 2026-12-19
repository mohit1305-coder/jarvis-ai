import time
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.memory.service import create_memory, list_memories
from app.models.entities import Document, KnowledgeBase, MemoryItem, User
from app.rag.service import SUPPORTED_EXTENSIONS, format_rag_citations, ingest_document, search_knowledge_base
from app.services.llm_providers import generate_complete

router = APIRouter(prefix="/api", tags=["knowledge-memory"])


class KBCreateBody(BaseModel):
    name: str
    description: str = ""
    project_id: Optional[str] = None


class RAGQueryBody(BaseModel):
    query: str
    knowledge_base_id: Optional[str] = None
    top_k: int = 5
    answer: bool = True
    provider: str = ""
    model: str = ""


class MemoryCreateBody(BaseModel):
    key: str
    value: str
    category: str = "preference"
    project_id: Optional[str] = None
    consent_confirmed: bool = True


class MemoryUpdateBody(BaseModel):
    key: Optional[str] = None
    value: Optional[str] = None
    category: Optional[str] = None


@router.get("/knowledge-bases")
def list_kbs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    kbs = db.query(KnowledgeBase).filter(KnowledgeBase.user_id == user.id).order_by(KnowledgeBase.created_at.desc()).all()
    results = []
    for kb in kbs:
        docs = db.query(Document).filter(Document.knowledge_base_id == kb.id).all()
        results.append(
            {
                "id": kb.id,
                "name": kb.name,
                "description": kb.description,
                "project_id": kb.project_id,
                "document_count": len(docs),
                "documents": [
                    {
                        "id": d.id,
                        "filename": d.filename,
                        "file_type": d.file_type,
                        "file_size": d.file_size,
                        "chunk_count": d.chunk_count,
                        "summary": d.summary,
                        "embedding_mode": d.embedding_mode,
                        "created_at": d.created_at.isoformat() if d.created_at else None,
                    }
                    for d in docs
                ],
            }
        )
    return {"knowledge_bases": results}


@router.post("/knowledge-bases", status_code=201)
def create_kb(body: KBCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    kb = KnowledgeBase(user_id=user.id, name=body.name.strip(), description=body.description.strip(), project_id=body.project_id)
    db.add(kb)
    db.commit()
    db.refresh(kb)
    return {"knowledge_base": {"id": kb.id, "name": kb.name, "description": kb.description, "project_id": kb.project_id, "document_count": 0, "documents": []}}


@router.delete("/knowledge-bases/{kb_id}")
def delete_kb(kb_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == user.id).first()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    db.delete(kb)
    db.commit()
    return {"ok": True}


@router.post("/knowledge-bases/{kb_id}/upload")
async def upload_document(
    kb_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == user.id).first()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    orig_name = Path(file.filename or "upload.txt").name
    ext = Path(orig_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")

    settings = get_settings()
    raw = await file.read()
    max_bytes = settings.jarvis_max_upload_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds max upload limit ({settings.jarvis_max_upload_mb} MB).")

    dest_dir = settings.uploads_dir / user.id / kb_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    saved_path = dest_dir / f"{int(time.time())}_{orig_name}"
    saved_path.write_bytes(raw)

    try:
        doc = await ingest_document(db, user.id, kb_id, saved_path, orig_name)
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Failed to parse document: {exc}")

    return {
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "file_type": doc.file_type,
            "file_size": doc.file_size,
            "chunk_count": doc.chunk_count,
            "summary": doc.summary,
            "embedding_mode": doc.embedding_mode,
        }
    }


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        Path(doc.storage_path).unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(doc)
    db.commit()
    return {"ok": True}


@router.post("/knowledge-bases/query")
async def query_kb(body: RAGQueryBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    hits = await search_knowledge_base(db, user.id, body.query, knowledge_base_id=body.knowledge_base_id, top_k=body.top_k)
    context_str, citations = format_rag_citations(hits)
    answer_text = ""
    provider_used = ""
    if body.answer and hits:
        resp = await generate_complete(
            db,
            user.id,
            body.provider or None,
            body.model or None,
            [
                {
                    "role": "system",
                    "content": "Answer the user's question using ONLY the provided document excerpts. Cite sources inline using [1], [2], etc. If the answer isn't in the documents, say so clearly.",
                },
                {"role": "user", "content": f"Question: {body.query}\n\nExcerpts:\n{context_str}"},
            ],
            temperature=0.2,
        )
        answer_text = resp["content"] or resp["error"]
        provider_used = resp["provider"]
    elif body.answer and not hits:
        answer_text = "No matching content found in your uploaded documents for that query."
    return {"hits": hits, "citations": citations, "answer": answer_text, "provider": provider_used}


# --- AI Memory ---
@router.get("/memory")
def get_memory_items(
    category: Optional[str] = None,
    project_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = list_memories(db, user.id, category=category, project_id=project_id)
    return {
        "memories": [
            {
                "id": m.id,
                "category": m.category,
                "key": m.key,
                "value": m.value,
                "project_id": m.project_id,
                "consent_confirmed": m.consent_confirmed,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None,
            }
            for m in items
        ]
    }


@router.post("/memory", status_code=201)
def add_memory(body: MemoryCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        item = create_memory(
            db,
            user.id,
            key=body.key,
            value=body.value,
            category=body.category,
            project_id=body.project_id,
            consent_confirmed=body.consent_confirmed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"memory": {"id": item.id, "category": item.category, "key": item.key, "value": item.value, "project_id": item.project_id}}


@router.patch("/memory/{memory_id}")
def update_memory(memory_id: str, body: MemoryUpdateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.query(MemoryItem).filter(MemoryItem.id == memory_id, MemoryItem.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    if body.key is not None:
        item.key = body.key.strip()
    if body.value is not None:
        item.value = body.value.strip()
    if body.category is not None:
        item.category = body.category
    db.commit()
    db.refresh(item)
    return {"memory": {"id": item.id, "category": item.category, "key": item.key, "value": item.value}}


@router.delete("/memory/{memory_id}")
def delete_memory(memory_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.query(MemoryItem).filter(MemoryItem.id == memory_id, MemoryItem.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    db.delete(item)
    db.commit()
    return {"ok": True}
