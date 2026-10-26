"""Exercise real local HTTP endpoints and storage without paid provider calls."""
from datetime import datetime, timezone
from pathlib import Path
import json
import secrets
import sqlite3
import subprocess
import sys
import uuid
import httpx

ROOT = Path(__file__).resolve().parents[1]
results = []

def check(name, fn):
    try:
        detail = fn()
        results.append({"check": name, "passed": True, "detail": detail})
    except Exception as exc:
        results.append({"check": name, "passed": False, "detail": str(exc)})

def main_auth():
    usernames = ["smoke_" + uuid.uuid4().hex[:14] for _ in range(2)]
    user_ids = []
    with httpx.Client(base_url="http://127.0.0.1:8765", timeout=30, trust_env=False) as client:
        try:
            tokens = []
            for username in usernames:
                password = secrets.token_urlsafe(24)
                data = client.post("/api/auth/register", json={"username": username, "password": password}).raise_for_status().json()
                assert data["success"], "registration failed"
                user_ids.append(data["user_id"])
                login = client.post("/api/auth/login", json={"username": username, "password": password}).raise_for_status().json()
                assert login["success"], "login failed"
                tokens.append(login["token"])
            a, b = [{"Authorization": "Bearer " + token} for token in tokens]
            assert client.get("/api/auth/me").status_code == 401
            assert client.get("/api/auth/me", headers=a).raise_for_status().json()["username"] == usernames[0]
            session = client.post("/api/sessions", json={"title": "TripMind smoke session"}, headers=a).raise_for_status().json()
            sid = session["id"]
            assert client.get(f"/api/sessions/{sid}", headers=b).status_code == 404
            assert client.get(f"/api/sessions/{sid}", headers=a).raise_for_status().json()["title"] == "TripMind smoke session"
            assert any(row["id"] == sid for row in client.get("/api/sessions", headers=a).raise_for_status().json())
            client.delete(f"/api/sessions/{sid}", headers=a).raise_for_status()
            assert client.get(f"/api/sessions/{sid}", headers=a).status_code == 404
            return "register/login/authentication/session CRUD/cross-user isolation passed"
        finally:
            # Only remove users created by this probe; their names and IDs must both match.
            # Resolve upstream's actual path rather than guessing a database filename.
            sys.path[:0] = [str(ROOT / "repos/travel-planning-agent/aggentic_RAG/backend")]
            from app.database import DB_PATH
            with sqlite3.connect(DB_PATH) as conn:
                for uid, username in zip(user_ids, usernames):
                    conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
                    conn.execute("DELETE FROM users WHERE id = ? AND username = ?", (uid, username))

def reference_mock():
    response = httpx.post("http://127.0.0.1:8080/mock-plan", json={
        "destination": "杭州", "start_date": "2026-11-02", "end_date": "2026-11-04",
        "budget_range": "经济型", "group_size": 1, "interests": ["历史文化"]}, timeout=30, trust_env=False)
    data = response.raise_for_status().json()
    assert data["status"] == "completed"
    assert "模拟" in data["message"]
    return "upstream MOCK endpoint passed; generated itinerary is a test fixture, not live travel data"

def chroma():
    for mode in ["write", "read"]:
        subprocess.run([sys.executable, str(ROOT / "scripts/chroma_probe.py"), mode], check=True, capture_output=True, text=True)
    return "explicit synthetic vectors persisted and queried across separate Python processes; embedding API not tested"

check("main_http_auth_sessions", main_auth)
check("travel_agent_explicit_mock_endpoint", reference_mock)
check("chroma_cross_process_persistence", chroma)
report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "real_provider_calls": False, "results": results}
(ROOT / "docs/smoke-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
raise SystemExit(0 if all(item["passed"] for item in results) else 1)
