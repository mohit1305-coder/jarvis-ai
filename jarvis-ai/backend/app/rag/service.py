import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session
from app.models.entities import Document, DocumentChunk
from app.services.provider_store import resolve_provider_credentials

WORD_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097F_]+")
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".pptx", ".json", ".png", ".jpg", ".jpeg", ".webp"}


def parse_document_sections(file_path: Path) -> List[Tuple[str, str]]:
    """Returns list of (section_label, text) pairs."""
    ext = file_path.suffix.lower()
    sections: List[Tuple[str, str]] = []

    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(file_path))
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                sections.append((f"Page {idx}", text))
    elif ext == ".docx":
        import docx
        d = docx.Document(str(file_path))
        paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
        if paras:
            sections.append(("Document", "\n".join(paras)))
    elif ext in (".txt", ".md"):
        sections.append(("Text", file_path.read_text(encoding="utf-8", errors="ignore")))
    elif ext == ".json":
        raw = json.loads(file_path.read_text(encoding="utf-8", errors="ignore"))
        sections.append(("JSON", json.dumps(raw, indent=2, ensure_ascii=False)[:150000]))
    elif ext == ".csv":
        import csv
        rows = []
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                rows.append(" | ".join(row))
                if i >= 2000:
                    break
        sections.append(("CSV Table", "\n".join(rows)))
    elif ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            lines = []
            for r_idx, row in enumerate(ws.iter_rows(values_only=True)):
                vals = [str(v) if v is not None else "" for v in row]
                if any(vals):
                    lines.append(" | ".join(vals))
                if r_idx >= 1500:
                    break
            if lines:
                sections.append((f"Sheet: {sheet_name}", "\n".join(lines)))
        wb.close()
    elif ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(str(file_path))
        for i, slide in enumerate(prs.slides, start=1):
            texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    texts.append(shape.text.strip())
            if texts:
                sections.append((f"Slide {i}", "\n".join(texts)))
    elif ext in (".png", ".jpg", ".jpeg", ".webp"):
        from PIL import Image
        with Image.open(file_path) as im:
            sections.append(("Image Metadata", f"Image file {file_path.name}: format={im.format}, size={im.size[0]}x{im.size[1]}, mode={im.mode}. Use vision analysis for visual content."))
    else:
        raise ValueError(f"Unsupported file type: {ext}")

    return sections


def chunk_sections(sections: List[Tuple[str, str]], chunk_size: int = 900, overlap: int = 160) -> List[Tuple[str, str]]:
    chunks: List[Tuple[str, str]] = []
    for label, text in sections:
        cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
        if not cleaned:
            continue
        if len(cleaned) <= chunk_size:
            chunks.append((label, cleaned))
            continue
        start = 0
        while start < len(cleaned):
            end = min(len(cleaned), start + chunk_size)
            slice_text = cleaned[start:end].strip()
            if slice_text:
                chunks.append((label, slice_text))
            if end >= len(cleaned):
                break
            start = max(end - overlap, start + 1)
    return chunks


def _tokenize(text: str) -> List[str]:
    return [w.lower() for w in WORD_RE.findall(text) if len(w) > 1]


def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


async def _try_embed_texts(db: Session, user_id: str, texts: List[str]) -> Tuple[List[List[float]], str]:
    """Tries OpenAI embeddings if configured, else returns empty vectors for lexical TF-IDF fallback."""
    if not texts:
        return [], "lexical_tfidf"
    openai_creds = resolve_provider_credentials(db, user_id, "openai")
    if openai_creds.get("api_key"):
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post(
                    f"{openai_creds['base_url']}/embeddings",
                    headers={"Authorization": f"Bearer {openai_creds['api_key']}"},
                    json={"model": "text-embedding-3-small", "input": texts[:64]},
                )
                if r.status_code == 200:
                    data = r.json().get("data", [])
                    vectors = [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
                    if len(vectors) == len(texts[:64]):
                        while len(vectors) < len(texts):
                            vectors.append([])
                        return vectors, "openai_embeddings"
        except Exception:
            pass
    return [[] for _ in texts], "lexical_tfidf"


async def ingest_document(
    db: Session,
    user_id: str,
    knowledge_base_id: str,
    file_path: Path,
    original_filename: str,
) -> Document:
    sections = parse_document_sections(file_path)
    chunk_pairs = chunk_sections(sections)
    if not chunk_pairs:
        chunk_pairs = [("Empty", f"No extractable text found in {original_filename}.")]

    texts = [c[1] for c in chunk_pairs]
    vectors, emb_mode = await _try_embed_texts(db, user_id, texts)
    summary_preview = texts[0][:380] + ("..." if len(texts[0]) > 380 else "")

    doc = Document(
        user_id=user_id,
        knowledge_base_id=knowledge_base_id,
        filename=original_filename,
        file_type=file_path.suffix.lower().lstrip("."),
        file_size=file_path.stat().st_size,
        storage_path=str(file_path),
        chunk_count=len(chunk_pairs),
        summary=summary_preview,
        embedding_mode=emb_mode,
    )
    db.add(doc)
    db.flush()

    for idx, (label, content) in enumerate(chunk_pairs):
        vec = vectors[idx] if idx < len(vectors) else []
        db.add(
            DocumentChunk(
                document_id=doc.id,
                knowledge_base_id=knowledge_base_id,
                chunk_index=idx,
                page_or_section=label,
                content=content,
                embedding=vec,
            )
        )
    db.commit()
    db.refresh(doc)
    return doc


async def search_knowledge_base(
    db: Session,
    user_id: str,
    query: str,
    knowledge_base_id: Optional[str] = None,
    top_k: int = 5,
) -> List[dict]:
    q = db.query(DocumentChunk, Document).join(Document, DocumentChunk.document_id == Document.id).filter(Document.user_id == user_id)
    if knowledge_base_id:
        q = q.filter(DocumentChunk.knowledge_base_id == knowledge_base_id)
    rows = q.all()
    if not rows:
        return []

    has_embeddings = any(bool(chunk.embedding) for chunk, _ in rows)
    query_vec: List[float] = []
    if has_embeddings:
        vecs, mode = await _try_embed_texts(db, user_id, [query])
        if mode == "openai_embeddings" and vecs and vecs[0]:
            query_vec = vecs[0]

    q_tokens = _tokenize(query)
    q_counter = Counter(q_tokens)
    df: Counter = Counter()
    doc_tokens_list = []
    for chunk, _doc in rows:
        toks = set(_tokenize(chunk.content))
        doc_tokens_list.append(toks)
        for t in toks:
            df[t] += 1
    n_docs = len(rows)

    scored = []
    for idx, (chunk, doc) in enumerate(rows):
        lex_score = 0.0
        c_counter = Counter(_tokenize(chunk.content))
        for tok, qf in q_counter.items():
            tf = c_counter.get(tok, 0)
            if tf > 0:
                idf = math.log((n_docs + 1) / (df.get(tok, 0) + 1)) + 1.0
                lex_score += (1 + math.log(tf)) * idf * qf
        if query.lower() in chunk.content.lower():
            lex_score += 2.5

        sem_score = _cosine(query_vec, chunk.embedding) * 10.0 if query_vec and chunk.embedding else 0.0
        total = sem_score + lex_score
        if total > 0:
            scored.append((total, chunk, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    results = []
    for rank, (score, chunk, doc) in enumerate(scored[:top_k], start=1):
        results.append(
            {
                "index": rank,
                "score": round(score, 4),
                "document_id": doc.id,
                "filename": doc.filename,
                "section": chunk.page_or_section,
                "content": chunk.content,
                "embedding_mode": doc.embedding_mode,
            }
        )
    return results


def format_rag_citations(hits: List[dict]) -> Tuple[str, List[dict]]:
    if not hits:
        return "", []
    context_lines = []
    citations = []
    for h in hits:
        i = h["index"]
        context_lines.append(f"[{i}] Source: {h['filename']} ({h['section']})\n{h['content']}")
        citations.append(
            {
                "index": i,
                "type": "document",
                "title": h["filename"],
                "section": h["section"],
                "snippet": h["content"][:240],
                "document_id": h["document_id"],
                "score": h["score"],
            }
        )
    return "\n\n".join(context_lines), citations
