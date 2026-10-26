"""Live API regression: default plan -> cheaper lodging scope -> date shift -> restore."""
from datetime import datetime, timedelta, timezone
import json
import secrets
from uuid import uuid4
import httpx
from workspace_config import load


def main():
    root, _ = load()
    today = datetime.now(timezone(timedelta(hours=8))).date()
    username, uid = "adjust_" + uuid4().hex[:12], None
    try:
        with httpx.Client(base_url="http://127.0.0.1:8765", timeout=240, trust_env=False) as client:
            account = client.post("/api/auth/register", json={"username": username, "password": secrets.token_urlsafe(24)}).raise_for_status().json()
            assert account["success"]; uid = account["user_id"]
            headers = {"Authorization": "Bearer " + account["token"]}
            request = {"destination": "杭州", "start_date": str(today+timedelta(days=1)), "end_date": str(today+timedelta(days=2)),
                       "budget": "2000", "travelers": 1, "preferences": ["历史文化", "自然风光"]}
            job = client.post("/api/tripmind/jobs", json=request, headers=headers).raise_for_status().json()["job_id"]
            plan = None
            with client.stream("GET", f"/api/tripmind/jobs/{job}/events", headers=headers) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line.startswith("data: "): continue
                    event = json.loads(line[6:])
                    if event["type"] == "error": raise AssertionError(event["message"])
                    if event["type"] == "complete": plan = event["plan"]; break
            assert plan and plan["validation"]["passed"]
            path = f"/api/tripmind/plans/{plan['plan_id']}"
            def revise(version, message):
                response = client.post(path+"/revise", headers=headers, json={"expected_version": version, "message": message})
                if response.status_code != 200: raise AssertionError(str(response.json().get("detail")))
                return response.json()
            cheap = revise(1, "取消住宿，把全部旅行者的总预算改为500元，其他景点、日期和活动时间保持不变")
            assert cheap["version"] == 2 and not cheap["request"]["needs_lodging"]
            assert cheap["costs"]["estimated_max"] == "500" and cheap["days"] == plan["days"]
            new_start = today + timedelta(days=8)
            shifted = revise(2, f"整体改到{new_start}开始，仍为两天，保留所有景点与时段，预算和住宿要求不变")
            assert shifted["version"] == 3 and shifted["request"]["start_date"] == str(new_start)
            for old, new in zip(cheap["days"], shifted["days"]):
                assert old["activities"] == new["activities"] and old["transfers"] == new["transfers"]
                assert new["weather"]["status"] == "unavailable"
            assert client.post(path+"/adjust", headers=headers, json={"expected_version": 3, "budget": "100"}).status_code == 422
            assert client.get(path, headers=headers).raise_for_status().json()["version"] == 3
            restored = client.post(path+"/restore", headers=headers, json={"expected_version": 3, "target_version": 1}).raise_for_status().json()
            assert restored["version"] == 4 and restored["days"] == plan["days"] and restored["request"] == plan["request"]
            report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "passed": True,
                      "natural_budget_and_lodging_adjustment": True, "days_preserved_on_cost_change": True,
                      "natural_date_shift": True, "activities_and_routes_preserved": True,
                      "weather_refreshed_without_fabrication": True, "insufficient_budget_rejected_without_new_version": True,
                      "restore_to_original_request_and_days": True, "final_version": 4, "model_and_maps": "real"}
            (root/"docs/adjustments-live-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        if uid is not None:
            from app.database import get_db
            db = get_db()
            try:
                with db: db.execute("DELETE FROM users WHERE id=? AND username=?", (uid, username))
            finally: db.close()


if __name__ == "__main__":
    main()
