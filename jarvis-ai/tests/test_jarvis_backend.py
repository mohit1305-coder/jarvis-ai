import io
import os
import sys
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use isolated temp DB/dirs for tests
_TMP = tempfile.mkdtemp(prefix="jarvis_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["JARVIS_PROJECTS_ROOT"] = str(Path(_TMP, "projects"))
os.environ["JARVIS_SECRET_KEY"] = "test-secret-key-for-fernet-derivation-12345"
os.environ["JARVIS_JWT_SECRET"] = "test-jwt-secret-key-0123456789abcdef"

from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret  # noqa: E402
from app.core.database import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.security.sandbox import run_sandboxed_python, validate_shell_command  # noqa: E402


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def auth_headers(client):
    r = client.post(
        "/api/auth/register",
        json={"name": "Test User", "email": "test@jarvis.local", "password": "StrongPassword123!", "preferred_language": "hinglish"},
    )
    if r.status_code == 409:
        r = client.post("/api/auth/login", json={"email": "test@jarvis.local", "password": "StrongPassword123!"})
    assert r.status_code in (200, 201)
    token = r.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_protected_routes_require_auth(client):
    assert client.get("/api/providers").status_code == 401
    assert client.get("/api/tasks").status_code == 401


def test_fernet_vault_and_masking():
    secret = "sk-testsecretkey99887766"
    ct = encrypt_secret(secret)
    assert ct != secret
    assert decrypt_secret(ct) == secret
    assert mask_secret(secret) == "sk-t...7766"


def test_provider_vault_never_leaks_plaintext(client, auth_headers):
    res = client.put(
        "/api/providers/openai",
        headers=auth_headers,
        json={"api_key": "sk-supersecretvalue123456"},
    )
    assert res.status_code == 200
    assert "api_key" not in res.json()["provider"]
    assert res.json()["provider"]["key_preview"] == "sk-s...3456"

    listed = client.get("/api/providers", headers=auth_headers)
    raw_text = listed.text
    assert "sk-supersecretvalue123456" not in raw_text


def test_sandbox_blocks_dangerous_imports_and_runs_safe_math():
    bad = run_sandboxed_python("import subprocess\nsubprocess.run(['dir'])")
    assert bad["ok"] is False
    assert "blocked" in bad["stderr"].lower()

    good = run_sandboxed_python("print('SUM=', sum([10, 20, 30]))")
    assert good["ok"] is True
    assert "SUM= 60" in good["stdout"]


def test_shell_command_validator():
    ok, _reason, needs_approval = validate_shell_command(["npm", "install"])
    assert ok is True and needs_approval is False

    ok2, _r2, app2 = validate_shell_command(["rm", "-rf", "/"])
    assert ok2 is False and app2 is True

    ok3, _r3, app3 = validate_shell_command(["git", "push", "origin", "main"])
    assert ok3 is True and app3 is True


def test_rag_upload_and_query_with_citations(client, auth_headers):
    kbs = client.get("/api/knowledge-bases", headers=auth_headers).json()["knowledge_bases"]
    if not kbs:
        kb_id = client.post("/api/knowledge-bases", headers=auth_headers, json={"name": "Test KB"}).json()["knowledge_base"]["id"]
    else:
        kb_id = kbs[0]["id"]

    sample_text = b"JARVIS uses Fernet encryption and Argon2 password hashing for local Windows security."
    up = client.post(
        f"/api/knowledge-bases/{kb_id}/upload",
        headers=auth_headers,
        files={"file": ("security_notes.txt", io.BytesIO(sample_text), "text/plain")},
    )
    assert up.status_code == 200
    assert up.json()["document"]["chunk_count"] >= 1

    q = client.post(
        "/api/knowledge-bases/query",
        headers=auth_headers,
        json={"query": "What encryption does JARVIS use?", "knowledge_base_id": kb_id, "answer": False},
    )
    assert q.status_code == 200
    assert len(q.json()["hits"]) >= 1
    assert "Fernet" in q.json()["citations"][0]["snippet"]


def test_memory_consent_guard(client, auth_headers):
    res = client.post(
        "/api/memory",
        headers=auth_headers,
        json={"key": "leak", "value": "sk-1234567890abcdefghijklmnop", "consent_confirmed": False},
    )
    assert res.status_code == 400


def test_project_scaffold_and_path_traversal_block(client, auth_headers):
    r = client.post(
        "/api/projects",
        headers=auth_headers,
        json={"name": "portfolio-demo", "template": "react-tailwind", "description": "Portfolio site"},
    )
    assert r.status_code == 201
    proj_id = r.json()["project"]["id"]

    # Path traversal must be rejected
    trav = client.get(f"/api/projects/{proj_id}/file?path=../../Windows/System32/drivers/etc/hosts", headers=auth_headers)
    assert trav.status_code == 400

    # Valid file reads cleanly
    pkg = client.get(f"/api/projects/{proj_id}/file?path=package.json", headers=auth_headers)
    assert pkg.status_code == 200
    assert "react" in pkg.json()["content"]


def test_email_approval_queue_and_emergency_stop(client, auth_headers):
    em = client.post(
        "/api/email/draft-approval",
        headers=auth_headers,
        json={"to": "colleague@example.com", "subject": "Update", "body": "Hello!"},
    )
    assert em.status_code == 201
    approval_id = em.json()["approval_id"]
    assert em.json()["status"] == "pending"

    rej = client.post(
        f"/api/security/approvals/{approval_id}/resolve",
        headers=auth_headers,
        json={"decision": "reject"},
    )
    assert rej.status_code == 200
    assert rej.json()["approval"]["status"] == "rejected"

    # Voice emergency stop
    stop_res = client.post("/api/jarvis/command", headers=auth_headers, json={"command": "Hey Jarvis, stop jarvis"})
    assert stop_res.status_code == 200
    assert stop_res.json()["intent"] == "emergency_stop"

    # Reset back
    rst = client.post("/api/jarvis/reset", headers=auth_headers)
    assert rst.status_code == 200
    assert rst.json()["emergency_active"] is False


def test_tasks_and_productivity_summary(client, auth_headers):
    t = client.post(
        "/api/tasks",
        headers=auth_headers,
        json={"title": "Review architecture", "due_time": "16:00", "focus_minutes": 60},
    )
    assert t.status_code == 201
    tid = t.json()["task"]["id"]
    assert client.patch(f"/api/tasks/{tid}", headers=auth_headers, json={"completed": True}).status_code == 200

    summary = client.get("/api/productivity/summary", headers=auth_headers).json()
    assert summary["tasks_completed"] >= 1
    assert len(summary["weekly"]) == 7


def test_unconfigured_media_studios_are_honest(client, auth_headers):
    # Clear openai key saved earlier in vault test so we test unconfigured honesty
    client.put("/api/providers/openai", headers=auth_headers, json={"clear_key": True})
    img = client.post("/api/studio/image/generate", headers=auth_headers, json={"prompt": "futuristic city"})
    assert img.status_code == 200
    assert img.json()["configured"] is False
    assert "does not fabricate" in img.json()["message"].lower()

    vid = client.post("/api/studio/video/generate", headers=auth_headers, json={"prompt": "flying drone"})
    assert vid.status_code == 200
    assert vid.json()["configured"] is False
