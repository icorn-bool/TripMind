"""Real HTTP regression for the unchanged TripMind default form; cleans its own account."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import secrets
from time import perf_counter
from uuid import uuid4
import httpx
from workspace_config import load


def main():
    root, _ = load()
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, choices=range(1, 4), default=3)
    args = parser.parse_args()
    today = datetime.now(timezone(timedelta(hours=8))).date()
    request = {"destination": "杭州", "origin": "", "start_date": str(today + timedelta(days=1)),
               "end_date": str(today + timedelta(days=2)), "travelers": 1, "budget": "2000",
               "preferences": ["历史文化", "自然风光"], "transport": "walking", "needs_lodging": True,
               "indoor_only": False, "activities_per_day": 2, "daily_start": "09:00", "daily_end": "18:00"}
    username, uid, results = "budgetfix_" + uuid4().hex[:12], None, []
    try:
        with httpx.Client(base_url="http://127.0.0.1:8765", timeout=240, trust_env=False) as client:
            account = client.post("/api/auth/register", json={"username": username, "password": secrets.token_urlsafe(24)}).raise_for_status().json()
            assert account["success"]
            uid = account["user_id"]
            headers = {"Authorization": "Bearer " + account["token"]}
            for run in range(1, args.runs + 1):
                start = perf_counter()
                job_id = client.post("/api/tripmind/jobs", headers=headers, json=request).raise_for_status().json()["job_id"]
                plan = None
                with client.stream("GET", f"/api/tripmind/jobs/{job_id}/events", headers=headers) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if not line.startswith("data: "):
                            continue
                        event = json.loads(line[6:])
                        if event["type"] == "error":
                            raise AssertionError(event["message"])
                        if event["type"] == "complete":
                            plan = event["plan"]
                            break
                assert plan and plan["validation"]["passed"]
                assert len(plan["days"]) == 2 and all(len(day["activities"]) == 2 for day in plan["days"])
                assert float(plan["costs"]["estimated_max"]) <= 2000
                assert client.get(f"/api/tripmind/plans/{plan['plan_id']}", headers=headers).raise_for_status().json()["plan_id"] == plan["plan_id"]
                budget = next(item for item in plan["trace"] if item.get("node") == "budget")
                result = {"run": run, "passed": True, "seconds": round(perf_counter() - start, 2),
                          "budget_advice_status": budget["advice_status"],
                          "estimated_max": plan["costs"]["estimated_max"], "budget": plan["request"]["budget"],
                          "model_usage": plan["trace"][-1]["model_usage"]}
                results.append(result)
                print(json.dumps(result, ensure_ascii=False), flush=True)
    finally:
        if uid is not None:
            from app.database import get_db
            db = get_db()
            try:
                with db:
                    # The random username and returned ID must both match; plans/versions cascade.
                    db.execute("DELETE FROM users WHERE id=? AND username=?", (uid, username))
            finally:
                db.close()
        report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "request": request,
                  "runs_requested": args.runs, "runs_passed": len(results), "results": results,
                  "external_calls": "real DeepSeek and Amap", "test_account_cleaned": uid is not None}
        (root / "docs/budget-fix-live-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
