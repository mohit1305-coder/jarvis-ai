import datetime as dt
import uuid
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    plan = Column(String(50), default="Pro Local")
    preferred_language = Column(String(20), default="en")  # en | hi | hinglish
    theme = Column(String(16), default="dark")
    voice_speed = Column(Float, default=1.0)
    voice_volume = Column(Float, default=1.0)
    voice_name = Column(String(120), default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class ProviderConfig(Base):
    __tablename__ = "provider_configs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(50), nullable=False, index=True)  # openai, gemini, anthropic, deepseek, groq, ollama, huggingface, tavily, serper, elevenlabs, runway, replicate
    display_name = Column(String(100), nullable=False)
    encrypted_api_key = Column(Text, default="")
    base_url = Column(String(500), default="")
    default_model = Column(String(150), default="")
    enabled = Column(Boolean, default=True)
    priority = Column(Integer, default=100)
    extra_config = Column(JSON, default=dict)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), default="New Chat")
    mode = Column(String(40), default="chat")  # chat | jarvis | research | coding | agent
    provider = Column(String(50), default="ollama")
    model = Column(String(150), default="qwen3.5:2b")
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    knowledge_base_id = Column(String(36), ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True)
    pinned = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True, default=_uuid)
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user | assistant | system | tool
    content = Column(Text, default="")
    reasoning = Column(Text, default="")
    provider = Column(String(50), default="")
    model = Column(String(150), default="")
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    citations = Column(JSON, default=list)
    attachments = Column(JSON, default=list)
    meta = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    conversation = relationship("Conversation", back_populates="messages")


class TokenUsage(Base):
    __tablename__ = "token_usage"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(50), nullable=False)
    model = Column(String(150), nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    latency_ms = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    description = Column(Text, default="")
    path = Column(String(600), nullable=False)
    tech_stack = Column(String(200), default="")
    status = Column(String(40), default="active")
    dev_server_url = Column(String(300), default="")
    execution_log = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    description = Column(Text, default="")
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_base_id = Column(String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(30), nullable=False)
    file_size = Column(Integer, default=0)
    storage_path = Column(String(600), nullable=False)
    chunk_count = Column(Integer, default=0)
    summary = Column(Text, default="")
    embedding_mode = Column(String(40), default="lexical_tfidf")
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True, default=_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_base_id = Column(String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, default=0)
    page_or_section = Column(String(80), default="")
    content = Column(Text, nullable=False)
    embedding = Column(JSON, default=list)


class MemoryItem(Base):
    __tablename__ = "memory_items"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(50), default="preference")  # preference | command | project | instruction | fact
    key = Column(String(160), nullable=False)
    value = Column(Text, nullable=False)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    consent_confirmed = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class TaskItem(Base):
    __tablename__ = "tasks"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, default="")
    due_time = Column(String(80), default="")
    due_date = Column(String(40), default="")
    priority = Column(String(20), default="medium")  # low | medium | high
    completed = Column(Boolean, default=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    focus_minutes = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class CalendarEvent(Base):
    __tablename__ = "calendar_events"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, default="")
    start_iso = Column(String(50), nullable=False)
    end_iso = Column(String(50), default="")
    reminder_minutes = Column(Integer, default=15)
    source = Column(String(40), default="local")
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class NoteItem(Base):
    __tablename__ = "notes"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    content = Column(Text, default="")
    tags = Column(JSON, default=list)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class IntegrationConfig(Base):
    __tablename__ = "integrations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    slug = Column(String(60), nullable=False, index=True)  # gmail, whatsapp, slack, notion, gcalendar, github, linkedin
    name = Column(String(120), nullable=False)
    connected = Column(Boolean, default=False)
    encrypted_credentials = Column(Text, default="")
    account_label = Column(String(200), default="")
    config = Column(JSON, default=dict)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_type = Column(String(60), nullable=False)
    objective = Column(Text, nullable=False)
    status = Column(String(40), default="running")  # running | awaiting_approval | completed | failed | stopped
    steps = Column(JSON, default=list)
    result = Column(Text, default="")
    error = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    action_type = Column(String(80), nullable=False)  # send_email | delete_file | shell_command | github_repo | overwrite_project | deploy
    title = Column(String(255), nullable=False)
    details = Column(JSON, default=dict)
    status = Column(String(30), default="pending")  # pending | approved | rejected | executed | failed
    result = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    media_type = Column(String(20), nullable=False)  # image | video | audio
    prompt = Column(Text, default="")
    provider = Column(String(60), default="")
    model = Column(String(120), default="")
    storage_path = Column(String(600), default="")
    remote_url = Column(String(1000), default="")
    analysis = Column(Text, default="")
    meta = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class ResearchReport(Base):
    __tablename__ = "research_reports"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    query = Column(Text, nullable=False)
    mode = Column(String(30), default="deep")  # quick | deep
    subtasks = Column(JSON, default=list)
    sources = Column(JSON, default=list)
    report_markdown = Column(Text, default="")
    pdf_path = Column(String(600), default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), nullable=True, index=True)
    event_type = Column(String(80), nullable=False, index=True)
    action = Column(String(255), nullable=False)
    status = Column(String(30), default="ok")
    ip_address = Column(String(64), default="")
    meta = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
