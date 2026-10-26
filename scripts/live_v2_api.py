"""Real V2 HTTP generate/edit/restore and restart persistence acceptance."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import secrets
import uuid
import httpx
from workspace_config import load

root, _ = load()
parser = argparse.ArgumentParser(); parser.add_argument("--verify-restart", action="store_true"); args = parser.parse_args()
state_path = root / "runtime/v2-live-acceptance.json"
report_path = root / "docs/stage4-live-results.json"
with httpx.Client(base_url="http://127.0.0.1:8765", timeout=240, trust_env=False) as client:
    if args.verify_restart:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        headers = {"Authorization": "Bearer " + state["token"]}
        current = client.get(f"/api/tripmind/plans/{state['plan_id']}", headers=headers).raise_for_status().json()
        assert current["version"] == 3 and current["days"] == state["original_days"]
        report = json.loads(report_path.read_text(encoding="utf-8")); report["restart_persistence"] = True
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        client.delete(f"/api/tripmind/plans/{state['plan_id']}", headers=headers).raise_for_status()
        from app.database import get_db
        db = get_db()
        with db:
            for uid in state["user_ids"]:
                db.execute("DELETE FROM users WHERE id=? AND username LIKE 'accept_%'", (uid,))
        db.close(); state_path.unlink()
        print("V2 version snapshots and JWT survived restart; temporary test accounts removed")
    else:
        today = datetime.now(timezone(timedelta(hours=8))).date()
        account = client.post("/api/auth/register", json={"username": "accept_"+uuid.uuid4().hex[:12], "password": secrets.token_urlsafe(24)}).raise_for_status().json()
        other = client.post("/api/auth/register", json={"username": "accept_"+uuid.uuid4().hex[:12], "password": secrets.token_urlsafe(24)}).raise_for_status().json()
        assert account["success"] and other["success"]
        headers = {"Authorization": "Bearer " + account["token"]}
        request = {"destination": "杭州", "start_date": str(today+timedelta(days=1)), "end_date": str(today+timedelta(days=2)), "budget": "2000", "preferences": ["历史文化"], "activities_per_day": 2}
        job_id = client.post("/api/tripmind/jobs", headers=headers, json=request).raise_for_status().json()["job_id"]
        first = None
        with client.stream("GET", f"/api/tripmind/jobs/{job_id}/events", headers=headers) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "): continue
                event = json.loads(line[6:]); print(event.get("type"), event.get("node", ""), flush=True)
                if event["type"] == "error": raise AssertionError(event["message"])
                if event["type"] == "complete": first = event["plan"]; break
        assert first and first["validation"]["passed"]
        pid = first["plan_id"]
        assert client.get(f"/api/tripmind/plans/{pid}", headers={"Authorization":"Bearer "+other["token"]}).status_code == 404
        edit = client.post(f"/api/tripmind/plans/{pid}/revise", headers=headers, json={"expected_version":1,"message":"第二天的第二项活动改成另一个室内博物馆，第一天完全不变，预算不要增加"})
        if edit.status_code != 200: raise AssertionError("Local revision rejected: " + str(edit.json().get("detail")))
        revised = edit.json()
        assert revised["version"] == 2 and revised["days"][0] == first["days"][0]
        assert revised["days"][1]["activities"][1]["indoor"]
        assert revised["days"][1]["activities"][1]["poi_id"] != first["days"][1]["activities"][1]["poi_id"]
        assert float(revised["costs"]["estimated_max"]) <= float(first["costs"]["estimated_max"])
        assert client.post(f"/api/tripmind/plans/{pid}/restore", headers=headers, json={"expected_version":1,"target_version":1}).status_code == 409
        restored = client.post(f"/api/tripmind/plans/{pid}/restore", headers=headers, json={"expected_version":2,"target_version":1}).raise_for_status().json()
        assert restored["version"] == 3 and restored["days"] == first["days"]
        report = {"passed":True,"generated_version":1,"edited_version":2,"restored_version":3,"unchanged_days":True,"estimated_budget_not_increased":True,
                  "cross_user_isolation":True,"stale_version_rejected":True,"restart_persistence":False,"model_and_map_calls":"real","note":"Prices and opening hours remain unverified"}
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "docs/stage4-live-plan.json").write_text(json.dumps(revised, ensure_ascii=False, indent=2), encoding="utf-8")
        state_path.write_text(json.dumps({"token":account["token"],"plan_id":pid,"original_days":first["days"],"user_ids":[account["user_id"],other["user_id"]]}), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False))
