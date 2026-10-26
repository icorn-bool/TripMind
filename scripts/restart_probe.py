"""Seed and verify a session across a real main API restart."""
from pathlib import Path
import json
import secrets
import sqlite3
import sys
import time
import uuid
import httpx

root = Path(__file__).resolve().parents[1]
state = root / "runtime/restart-probe.json"
with httpx.Client(base_url="http://127.0.0.1:8765", timeout=5, trust_env=False) as client:
    if sys.argv[1] == "seed":
        username = "restart_" + uuid.uuid4().hex[:12]
        data = client.post("/api/auth/register", json={"username": username, "password": secrets.token_urlsafe(24)}).raise_for_status().json()
        assert data["success"]
        session = client.post("/api/sessions", json={"title": "Restart persistence probe"}, headers={"Authorization": "Bearer " + data["token"]}).raise_for_status().json()
        state.write_text(json.dumps({"token": data["token"], "user_id": data["user_id"], "username": username, "session_id": session["id"]}), encoding="utf-8")
        print("Restart probe seeded (credentials stored only in ignored runtime file)")
    else:
        data = json.loads(state.read_text(encoding="utf-8"))
        for attempt in range(30):
            try:
                response = client.get(f"/api/sessions/{data['session_id']}", headers={"Authorization": "Bearer " + data["token"]})
                response.raise_for_status()
                break
            except httpx.ConnectError:
                time.sleep(1)
        assert response.json()["title"] == "Restart persistence probe"
        client.delete(f"/api/sessions/{data['session_id']}", headers={"Authorization": "Bearer " + data["token"]}).raise_for_status()
        sys.path.insert(0, str(root / "repos/travel-planning-agent/aggentic_RAG/backend"))
        from app.database import DB_PATH
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM users WHERE id = ? AND username = ?", (data["user_id"], data["username"]))
        state.unlink()
        result = {"passed": True, "checks": ["JWT remains valid across restart", "SQLite session survives restart"], "real_provider_calls": False}
        (root / "docs/restart-results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
