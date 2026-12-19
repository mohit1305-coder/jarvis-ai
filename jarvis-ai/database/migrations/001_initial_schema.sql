-- JARVIS AI Reference Schema Migration (001)
-- SQLAlchemy auto-creates these tables on startup for SQLite and PostgreSQL.
-- Core entities: users, provider_configs, conversations, messages, token_usage,
-- projects, knowledge_bases, documents, document_chunks, memory_items, tasks,
-- calendar_events, notes, integrations, agent_runs, approval_requests,
-- media_assets, research_reports, audit_logs.

CREATE TABLE IF NOT EXISTS users (
  id VARCHAR(36) PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,
  name VARCHAR(120) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  plan VARCHAR(50) DEFAULT 'Pro Local',
  preferred_language VARCHAR(20) DEFAULT 'en',
  theme VARCHAR(16) DEFAULT 'dark',
  voice_speed DOUBLE PRECISION DEFAULT 1.0,
  voice_volume DOUBLE PRECISION DEFAULT 1.0,
  voice_name VARCHAR(120) DEFAULT '',
  created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id VARCHAR(36) PRIMARY KEY,
  user_id VARCHAR(36),
  event_type VARCHAR(80) NOT NULL,
  action VARCHAR(255) NOT NULL,
  status VARCHAR(30) DEFAULT 'ok',
  ip_address VARCHAR(64) DEFAULT '',
  meta JSONB DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
