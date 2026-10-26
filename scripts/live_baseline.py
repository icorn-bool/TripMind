"""Run one real DeepSeek/SSE/persistence baseline; missing map data stays explicit."""
import json
import secrets
import sqlite3
import time
import uuid
import argparse
from datetime import datetime, timedelta, timezone
import httpx
from workspace_config import load

root, _ = load()
parser = argparse.ArgumentParser()
parser.add_argument("--with-amap", action="store_true")
args = parser.parse_args()
events = []
username = "live_" + uuid.uuid4().hex[:14]
uid = sid = None
started = time.monotonic()
today = datetime.now(timezone(timedelta(hours=8))).date()
report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "scope": "real DeepSeek + local RAG + SSE + SQLite" + (" + Amap" if args.with_amap else "; maps/weather not verified"), "passed": False}
try:
    with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False, timeout=300) as client:
        account = client.post("/api/auth/register", json={"username": username, "password": secrets.token_urlsafe(24)}).raise_for_status().json()
        assert account["success"]
        uid = account["user_id"]
        headers = {"Authorization": "Bearer " + account["token"]}
        task = client.post("/api/plan/stream", headers=headers, json={
            "destination": "杭州", "origin": "杭州", "start_date": str(today + timedelta(days=1)),
            "end_date": str(today + timedelta(days=2)), "budget": 1000,
            "notes": "1人，两日自由行，偏好历史文化和自然风光。不查询车票航班，不要求酒店实时价格；价格只作未核实估算，不要编造实时信息。" + ("请实际查询高德景点和旅行日期内的天气，只有工具返回的数据才能称为查询结果。" if args.with_amap else "本次只用本地攻略，地图与天气未配置，请明确说明不可用。"),
            "skip_profile": True}).raise_for_status().json()
        sid = task["session_id"]
        terminal = None
        with client.stream("GET", f"/api/plan/stream/{task['task_id']}", headers=headers) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                events.append(event)
                print("SSE:", event.get("type"), event.get("step", ""), flush=True)
                if event.get("type") in {"complete", "error", "clarification"}:
                    terminal = event
                    break
                if time.monotonic() - started > 300:
                    raise TimeoutError("Live baseline exceeded 300 seconds")
        assert terminal and terminal["type"] == "complete", "workflow did not complete"
        result = terminal["result"]
        plan = result.get("travel_plan", "")
        assert len(plan) > 100, "no substantive itinerary returned"
        history = client.get(f"/api/sessions/{sid}", headers=headers).raise_for_status().json()
        assert any(message["role"] == "assistant" and message["content"] == plan for message in history["messages"])
        (root / "docs/live-baseline-plan.md").write_text(plan, encoding="utf-8")
        report.update(passed=True, event_count=len(events), plan_chars=len(plan),
                      history_saved=True, duration_seconds=round(time.monotonic()-started, 2),
                      missing_live_maps_and_weather=not args.with_amap)
except Exception as exc:
    report.update(error_type=type(exc).__name__, error=str(exc) if isinstance(exc, AssertionError) else "Live baseline did not complete; inspect local application logs")
finally:
    if uid is not None:
        from app.database import DB_PATH
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("PRAGMA foreign_keys=ON")
            # Only the generated test account and its own records are removed.
            conn.execute("DELETE FROM session_messages WHERE session_id IN (SELECT id FROM sessions WHERE user_id=?)", (uid,))
            for table in ["plans", "plan_feedback", "user_profile", "sessions"]:
                conn.execute(f"DELETE FROM {table} WHERE user_id=?", (uid,))
            conn.execute("DELETE FROM users WHERE id=? AND username=?", (uid, username))
    (root / "docs/live-baseline-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "logs/live-baseline-events.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
raise SystemExit(0 if report["passed"] else 1)
