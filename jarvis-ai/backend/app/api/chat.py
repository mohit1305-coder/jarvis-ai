import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.database import SessionLocal, get_db
from app.core.emergency import emergency_coordinator
from app.core.security import get_current_user
from app.memory.service import format_memory_context, retrieve_relevant_memory
from app.models.entities import Conversation, Message, User
from app.rag.service import format_rag_citations, search_knowledge_base
from app.research.service import web_search
from app.services.llm_providers import build_system_prompt, stream_with_fallback

router = APIRouter(prefix="/api", tags=["chat"])


class ConversationCreateBody(BaseModel):
    title: str = "New Chat"
    mode: str = "chat"
    provider: str = "ollama"
    model: str = "qwen3.5:2b"
    project_id: Optional[str] = None
    knowledge_base_id: Optional[str] = None


class MessageUpdateBody(BaseModel):
    content: str


class ChatStreamBody(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    provider: Optional[str] = None
    model: Optional[str] = None
    mode: str = "chat"
    language: Optional[str] = None
    temperature: float = 0.5
    use_web_search: bool = False
    use_memory: bool = True
    knowledge_base_id: Optional[str] = None
    project_id: Optional[str] = None
    attachments: List[dict] = []
    images_b64: List[dict] = []
    enable_fallback: bool = True


def _serialize_conv(c: Conversation) -> dict:
    return {
        "id": c.id,
        "title": c.title,
        "mode": c.mode,
        "provider": c.provider,
        "model": c.model,
        "project_id": c.project_id,
        "knowledge_base_id": c.knowledge_base_id,
        "pinned": c.pinned,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _serialize_msg(m: Message) -> dict:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "reasoning": m.reasoning,
        "provider": m.provider,
        "model": m.model,
        "prompt_tokens": m.prompt_tokens,
        "completion_tokens": m.completion_tokens,
        "citations": m.citations or [],
        "attachments": m.attachments or [],
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Conversation)
        .filter(Conversation.user_id == user.id)
        .order_by(Conversation.pinned.desc(), Conversation.updated_at.desc())
        .limit(100)
        .all()
    )
    return {"conversations": [_serialize_conv(c) for c in rows]}


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationCreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = Conversation(
        user_id=user.id,
        title=body.title[:200],
        mode=body.mode,
        provider=body.provider,
        model=body.model,
        project_id=body.project_id,
        knowledge_base_id=body.knowledge_base_id,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {"conversation": _serialize_conv(conv)}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": _serialize_conv(conv), "messages": [_serialize_msg(m) for m in conv.messages]}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"ok": True}


@router.patch("/messages/{message_id}")
def edit_message(message_id: str, body: MessageUpdateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    msg = (
        db.query(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Message.id == message_id, Conversation.user_id == user.id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    msg.content = body.content
    db.commit()
    db.refresh(msg)
    return {"message": _serialize_msg(msg)}


@router.post("/chat/stop/{stream_id}")
def stop_stream(stream_id: str, _user: User = Depends(get_current_user)):
    ok = emergency_coordinator.cancel_stream(stream_id)
    return {"stopped": ok, "stream_id": stream_id}


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/chat/stream")
async def chat_stream(body: ChatStreamBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    # Resolve or create conversation
    conv = None
    if body.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == body.conversation_id, Conversation.user_id == user.id).first()
    if not conv:
        title = body.message.strip().splitlines()[0][:60]
        conv = Conversation(
            user_id=user.id,
            title=title or "New Chat",
            mode=body.mode,
            provider=body.provider or "ollama",
            model=body.model or "qwen3.5:2b",
            project_id=body.project_id,
            knowledge_base_id=body.knowledge_base_id,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
    else:
        if body.provider:
            conv.provider = body.provider
        if body.model:
            conv.model = body.model
        db.commit()

    # Persist user message
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=body.message.strip(),
        attachments=body.attachments,
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    conv_id = conv.id
    user_id = user.id
    user_lang = body.language or user.preferred_language or "en"
    stream_id = uuid.uuid4().hex
    cancel_event = emergency_coordinator.create_cancel_event(stream_id)

    async def event_generator():
        sdb = SessionLocal()
        full_content = []
        full_reasoning = []
        citations: List[dict] = []
        used_provider = body.provider or conv.provider or "ollama"
        used_model = body.model or conv.model or "qwen3.5:2b"
        prompt_tokens = 0
        completion_tokens = 0

        try:
            yield _sse("start", {"stream_id": stream_id, "conversation_id": conv_id, "user_message_id": user_msg.id})

            # Memory context
            mem_ctx = ""
            if body.use_memory:
                mems = retrieve_relevant_memory(sdb, user_id, body.message, project_id=body.project_id, limit=6)
                mem_ctx = format_memory_context(mems)

            # RAG + Web Search context
            rag_parts: List[str] = []
            if body.knowledge_base_id:
                hits = await search_knowledge_base(sdb, user_id, body.message, knowledge_base_id=body.knowledge_base_id, top_k=5)
                if hits:
                    ctx_str, doc_cits = format_rag_citations(hits)
                    rag_parts.append(ctx_str)
                    citations.extend(doc_cits)

            if body.use_web_search:
                try:
                    search_hits, engine = await web_search(sdb, user_id, body.message, max_results=5)
                    offset = len(citations)
                    for idx, sh in enumerate(search_hits, start=1):
                        cit_idx = offset + idx
                        rag_parts.append(f"[{cit_idx}] Web ({engine}): {sh['title']}\nURL: {sh['url']}\n{sh['snippet']}")
                        citations.append(
                            {
                                "index": cit_idx,
                                "type": "web",
                                "title": sh["title"],
                                "url": sh["url"],
                                "snippet": sh["snippet"],
                                "engine": engine,
                            }
                        )
                except Exception as exc:
                    yield _sse("meta", {"text": f"Web search warning: {exc}"})

            if citations:
                yield _sse("citations", {"citations": citations})

            system_prompt = build_system_prompt(
                language=user_lang,
                mode=body.mode,
                memory_context=mem_ctx,
                rag_context="\n\n".join(rag_parts),
            )
            history = (
                sdb.query(Message)
                .filter(Message.conversation_id == conv_id)
                .order_by(Message.created_at.asc())
                .all()
            )
            llm_messages: List[dict] = [{"role": "system", "content": system_prompt}]
            for hm in history[-16:]:
                entry: dict = {"role": hm.role, "content": hm.content}
                if hm.id == user_msg.id and body.images_b64:
                    entry["images_b64"] = body.images_b64
                llm_messages.append(entry)

            async for chunk in stream_with_fallback(
                db=sdb,
                user_id=user_id,
                provider=body.provider or conv.provider,
                model=body.model or conv.model,
                messages=llm_messages,
                temperature=body.temperature,
                enable_fallback=body.enable_fallback,
                cancel_event=cancel_event,
            ):
                if chunk.type == "token":
                    full_content.append(chunk.text)
                    used_provider = chunk.provider or used_provider
                    used_model = chunk.model or used_model
                    yield _sse("token", {"text": chunk.text, "provider": used_provider, "model": used_model})
                elif chunk.type == "reasoning":
                    full_reasoning.append(chunk.text)
                    yield _sse("reasoning", {"text": chunk.text})
                elif chunk.type == "meta":
                    yield _sse("meta", {"text": chunk.text, "provider": chunk.provider, "model": chunk.model})
                elif chunk.type == "error":
                    yield _sse("error", {"text": chunk.text, "provider": chunk.provider, "model": chunk.model})
                    if not full_content:
                        full_content.append(f"⚠️ {chunk.text}")
                elif chunk.type == "done":
                    prompt_tokens = chunk.prompt_tokens
                    completion_tokens = chunk.completion_tokens
                    used_provider = chunk.provider or used_provider
                    used_model = chunk.model or used_model

            assistant_msg = Message(
                conversation_id=conv_id,
                role="assistant",
                content="".join(full_content),
                reasoning="".join(full_reasoning),
                provider=used_provider,
                model=used_model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                citations=citations,
            )
            sdb.add(assistant_msg)
            sdb.commit()
            sdb.refresh(assistant_msg)

            yield _sse(
                "done",
                {
                    "message": _serialize_msg(assistant_msg),
                    "stopped": cancel_event.is_set(),
                },
            )
        finally:
            emergency_coordinator.release_cancel_event(stream_id)
            sdb.close()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
