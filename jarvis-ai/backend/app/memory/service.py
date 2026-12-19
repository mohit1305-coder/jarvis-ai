import re
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.entities import MemoryItem

SENSITIVE_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\b(?:\d[ -]*?){13,16}\b"),  # credit card-like digit runs
    re.compile(r"(?i)(password|passwd|secret_key|private_key)\s*[:=]\s*\S+"),
]


def looks_sensitive(text: str) -> bool:
    return any(p.search(text or "") for p in SENSITIVE_PATTERNS)


def list_memories(
    db: Session,
    user_id: str,
    category: Optional[str] = None,
    project_id: Optional[str] = None,
) -> List[MemoryItem]:
    q = db.query(MemoryItem).filter(MemoryItem.user_id == user_id)
    if category:
        q = q.filter(MemoryItem.category == category)
    if project_id:
        q = q.filter(MemoryItem.project_id == project_id)
    return q.order_by(MemoryItem.updated_at.desc()).all()


def create_memory(
    db: Session,
    user_id: str,
    key: str,
    value: str,
    category: str = "preference",
    project_id: Optional[str] = None,
    consent_confirmed: bool = True,
) -> MemoryItem:
    if looks_sensitive(value) and not consent_confirmed:
        raise ValueError("Memory appears to contain sensitive data. Explicit user consent is required.")
    item = MemoryItem(
        user_id=user_id,
        category=category,
        key=key.strip(),
        value=value.strip(),
        project_id=project_id,
        consent_confirmed=consent_confirmed,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def retrieve_relevant_memory(
    db: Session,
    user_id: str,
    query: str,
    project_id: Optional[str] = None,
    limit: int = 8,
) -> List[MemoryItem]:
    items = db.query(MemoryItem).filter(MemoryItem.user_id == user_id).all()
    if not items:
        return []
    tokens = {t for t in re.findall(r"[a-zA-Z0-9\u0900-\u097F]+", query.lower()) if len(t) > 2}
    scored = []
    for item in items:
        score = 1.0 if item.category in ("instruction", "preference") else 0.0
        if project_id and item.project_id == project_id:
            score += 3.0
        hay = f"{item.key} {item.value} {item.category}".lower()
        for t in tokens:
            if t in hay:
                score += 1.5
        scored.append((score, item))
    scored.sort(key=lambda pair: (pair[0], pair[1].updated_at.timestamp() if pair[1].updated_at else 0), reverse=True)
    return [pair[1] for pair in scored[:limit]]


def format_memory_context(items: List[MemoryItem]) -> str:
    if not items:
        return ""
    lines = [f"- [{m.category}] {m.key}: {m.value}" for m in items]
    return "\n".join(lines)
