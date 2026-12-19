import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from app.api import auth, chat, coding, jarvis, knowledge, productivity, research_agents, settings_routes
from app.core.config import get_settings
from app.core.database import init_db
from app.core.emergency import emergency_coordinator
from app.core.security import RateLimitMiddleware

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_dirs()
    init_db()
    yield


app = FastAPI(
    title="JARVIS AI Backend",
    version="1.0.0",
    description="Modular FastAPI backend for JARVIS AI Web Dashboard & Windows Desktop Assistant.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.jarvis_frontend_url,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware, max_per_minute=settings.jarvis_rate_limit_per_minute)

app.include_router(auth.router)
app.include_router(settings_routes.router)
app.include_router(chat.router)
app.include_router(jarvis.router)
app.include_router(knowledge.router)
app.include_router(coding.router)
app.include_router(research_agents.router)
app.include_router(productivity.router)


@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "ok": True,
        "app": settings.jarvis_app_name,
        "version": "1.0.0",
        "emergency_active": emergency_coordinator.emergency_active,
    }


@app.websocket("/ws/jarvis")
async def jarvis_ws(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await websocket.send_json({"type": "status", "data": emergency_coordinator.status()})
            await asyncio.sleep(2.0)
    except (WebSocketDisconnect, Exception):
        pass
