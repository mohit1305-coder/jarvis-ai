# JARVIS AI — Personal AI Assistant & Windows Desktop Command Center

A modular, production-structured AI assistant inspired by ChatGPT, Gemini, Claude, and Tony Stark's JARVIS — supporting **English**, **Hindi**, and **Hinglish**.

## Architecture

```text
jarvis-ai/
├── frontend/             # Next.js 15 + React 19 + TypeScript + Tailwind v4 + Recharts
├── backend/              # FastAPI + SQLAlchemy (SQLite default / PostgreSQL ready)
│   └── app/
│       ├── api/          # 72 REST endpoints + /ws/jarvis WebSocket
│       ├── core/         # Config, Fernet crypto vault, Argon2/JWT auth, Emergency Stop
│       ├── services/     # Multi-provider LLM router, desktop bridge, media studios
│       ├── agents/       # Orchestrator + 10 specialized agents with approval gates
│       ├── rag/          # PDF/DOCX/TXT/CSV/XLSX/PPTX/JSON/Image parser & hybrid search
│       ├── memory/       # Consent-aware persistent & project-scoped memory
│       ├── coding/       # Safe workspace scaffolder, multi-file AI editor, dev servers
│       ├── research/     # Configurable web search + Deep Research + PDF export
│       ├── voice/        # STT/TTS abstraction (Browser / Whisper / ElevenLabs / Piper)
│       ├── integrations/ # Gmail, WhatsApp Cloud API, Slack, Notion, GCalendar, GitHub, LinkedIn
│       └── security/     # Command allowlist & AST-guarded isolated Python interpreter
├── desktop/              # Electron Windows desktop companion + authenticated bridge
├── database/migrations/  # SQL migration reference
├── tests/                # Pytest backend & security tests
├── docker-compose.yml    # Optional Postgres + Redis + Qdrant stack
├── start-jarvis.bat      # One-click Windows launcher
└── .env.example          # Environment template (zero hardcoded secrets)
```

## Quick Start on Windows

### Option 1: One-Click Launcher
Double-click `start-jarvis.bat` (starts FastAPI backend on `127.0.0.1:8000`, Next.js frontend on `localhost:3000`, and opens Chrome).

### Option 2: Manual Start
**Backend:**
```powershell
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Frontend:**
```powershell
cd frontend
npm run dev
```

**Local Ollama (pre-wired to your local `qwen3.5:2b` model):**
```powershell
ollama serve
```

**Optional Windows Electron Desktop Companion:**
```powershell
cd desktop
npm install
npm start
```
Global hotkeys in desktop app:
- `Ctrl+Shift+J` — Summon JARVIS window
- `Ctrl+Shift+Esc` — Emergency Stop JARVIS

## Feature Status & API Key Requirements

| Feature | Works Out of the Box? | External Credentials Needed |
| --- | --- | --- |
| Auth (Argon2 + JWT) & Fernet API Vault | **Yes** | None |
| 3-Column Glassmorphism Dashboard & 18 Nav Items | **Yes** | None |
| Chat Streaming (SSE), Reasoning, Edit, Regenerate, Stop | **Yes** (with local Ollama `qwen3.5:2b`) | Optional: OpenAI, Gemini, Claude, DeepSeek, Groq, HF |
| Web Search & Deep Research + PDF Export | **Yes** (DuckDuckGo HTML fallback) | Optional: `TAVILY_API_KEY` or `SERPER_API_KEY` |
| Document RAG (PDF/DOCX/TXT/CSV/XLSX/PPTX/JSON) | **Yes** (lexical TF-IDF fallback) | Optional: OpenAI key for dense embeddings |
| Persistent AI Memory & Consent Guard | **Yes** | None |
| Personal JARVIS Mode & Windows Allowlist Control | **Yes** (Web Speech + VS Code/Chrome/folders) | Optional: `pip install openwakeword sounddevice numpy` |
| AI Software Developer (Scaffold, Edit, VS Code, Preview) | **Yes** | LLM provider for AI multi-file edits |
| 10 AI Agents & Approval Gates | **Yes** | LLM provider for synthesis |
| Sandboxed Python Code Interpreter | **Yes** (AST-guarded isolated subprocess) | None |
| Image Generation & Vision Analysis | Setup card shown honestly | `OPENAI_API_KEY`, `REPLICATE_API_TOKEN`, or `GEMINI_API_KEY` |
| Video Generation | Setup card shown honestly | `RUNWAY_API_KEY` |
| Voice Assistant (English / Hindi / Hinglish) | **Yes** (Browser Web Speech STT/TTS) | Optional: `ELEVENLABS_API_KEY`, OpenAI Whisper, or Piper |
| Tasks, Calendar, Notes, Productivity Chart | **Yes** | None |
| Gmail / Google Calendar / GitHub / Notion / Slack / WhatsApp / LinkedIn | Encrypted setup & verify UI | Official OAuth tokens / Cloud API tokens |

## Security Controls

- Zero hardcoded API keys; all saved keys are encrypted at rest with **Fernet** and masked in responses.
- **Argon2** password hashing + signed **JWT** authentication on protected routes.
- **Strict command allowlist** (`npm`, `node`, `python`, `pip`, `git`, `pytest`) and path traversal blocking.
- **Human-in-the-loop approval queue** for sending emails, creating GitHub repos, or sensitive agent objectives.
- **AST-guarded isolated Python sandbox** with stripped environment and hard timeouts.
- **Global Emergency Stop** (`STOP JARVIS` header button, voice command `"Stop Jarvis"`, `Ctrl+Shift+Esc` in desktop app, `POST /api/jarvis/stop`).

## Running Tests

```powershell
$env:PYTHONPATH="backend"
backend\.venv\Scripts\python.exe -m pytest tests\ -v
```
