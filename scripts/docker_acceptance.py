"""Real HTTP and persistence checks against Docker; private state stays in runtime/."""
from __future__ import annotations
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import uuid

import httpx

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "repos/travel-planning-agent/aggentic_RAG"
sys.path.insert(0, str(MAIN))
from travel_agent.tripmind.models import ItineraryPlan
from travel_agent.tripmind.validation import validate_plan

STATE = ROOT / "runtime/docker-acceptance.json"
REPORT = ROOT / "docs/docker-live-results.json"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def docker_path():
    candidates = [shutil.which("docker"),
                  str(Path(os.environ.get("LOCALAPPDATA", ""))/"Programs/DockerDesktop/resources/bin/docker.exe"),
                  "C:/Program Files/Docker/Docker/resources/bin/docker.exe"]
    return next((p for p in candidates if p and Path(p).is_file()), None)


def execute(container, code):
    result = subprocess.run([docker_path(), "exec", "-i", container, "python", "-"],
                            input=code, text=True, encoding="utf-8", capture_output=True, timeout=90)
    if result.returncode:
        raise RuntimeError("Container acceptance command failed; inspect its private diagnostic output")
    return json.loads(result.stdout.strip().splitlines()[-1])


def facts(container, user_id):
    return execute(container, f'''
import asyncio,json
from travel_agent.tools.rag_tool import TravelRAG
from app.services.user_knowledge_service import get_user_kb_service
rag=TravelRAG()
docs=rag.vector_store.similarity_search("杭州西湖游览路线",k=3)
kb=get_user_kb_service()
personal=asyncio.run(kb.search({int(user_id)},"杭州旅行偏好"))
print(json.dumps({{"system_chunks":rag.get_stats()["total"],"system_semantic_match":any("杭州" in d.metadata.get("title","") for d in docs),"personal_chunks":kb.get_stats({int(user_id)})["total"],"personal_semantic_match":"容器持久化验收" in personal}}))
''')


def auth(account):
    return {"Authorization":"Bearer "+account["token"]}


def create(client, container):
    if STATE.exists():
        raise RuntimeError("An acceptance state already exists; verify or clean it before creating another")
    state={"run_id":uuid.uuid4().hex[:12],"accounts":[],"base_url":str(client.base_url)}
    write(STATE,state)
    for _ in range(2):
        account={"username":"dockqa_"+uuid.uuid4().hex[:14],"password":secrets.token_urlsafe(24)}
        reply=client.post("/api/auth/register",json=account).raise_for_status().json()
        assert reply["success"]
        account.update(user_id=reply["user_id"],token=reply["token"])
        state["accounts"].append(account); write(STATE,state)
    owner,other=state["accounts"]
    headers=auth(owner)
    assert client.get("/tripmind").status_code==200
    assert client.get("/api/does-not-exist").status_code==404
    assert client.get("/api/tripmind/plans").status_code==401
    today=datetime.now(timezone(timedelta(hours=8))).date()
    request={"destination":"杭州","start_date":str(today+timedelta(days=1)),"end_date":str(today+timedelta(days=2)),
             "travelers":1,"budget":"2000","preferences":["历史文化","自然风光"],"activities_per_day":2}
    job=client.post("/api/tripmind/jobs",headers=headers,json=request)
    assert job.status_code==202
    job_id=job.json()["job_id"]
    assert client.get(f"/api/tripmind/jobs/{job_id}/events",headers=auth(other)).status_code==404
    cursor=0; first=None; replayed=False
    for pass_index in range(2):
        with client.stream("GET",f"/api/tripmind/jobs/{job_id}/events?after={cursor}",headers=headers) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if line.startswith("id: "): cursor=int(line[4:])
                if not line.startswith("data: "): continue
                event=json.loads(line[6:])
                print("SSE",event.get("type"),event.get("node",""),flush=True)
                if event["type"]=="error": raise RuntimeError(event["message"])
                if event["type"]=="complete": first=event["plan"]; break
                if pass_index==0 and cursor>=2: break
        if first: break
        replayed=True
    assert first and validate_plan(ItineraryPlan.model_validate(first)).passed
    plan_id=first["plan_id"]; state["plan_id"]=plan_id; write(STATE,state)
    assert client.get(f"/api/tripmind/plans/{plan_id}",headers=auth(other)).status_code==404
    target=first["days"][1]["activities"][1]
    revised=client.post(f"/api/tripmind/plans/{plan_id}/modify",headers=headers,json={
        "expected_version":1,"day_index":1,"activity_id":target["activity_id"],"keyword":"博物馆","indoor_only":True,"keep_budget":True}).raise_for_status().json()
    assert revised["version"]==2 and revised["days"][0]==first["days"][0]
    assert revised["days"][1]["activities"][1]["indoor"]
    adjusted=client.post(f"/api/tripmind/plans/{plan_id}/revise",headers=headers,json={
        "expected_version":2,"message":"取消住宿，把总预算改为500元，保持全部活动不变"}).raise_for_status().json()
    assert adjusted["version"]==3 and adjusted["days"]==revised["days"]
    assert not adjusted["request"]["needs_lodging"]
    rejected=client.post(f"/api/tripmind/plans/{plan_id}/adjust",headers=headers,json={"expected_version":3,"budget":"100"})
    assert rejected.status_code==422
    assert client.get(f"/api/tripmind/plans/{plan_id}",headers=headers).json()["version"]==3
    assert client.post(f"/api/tripmind/plans/{plan_id}/restore",headers=headers,json={"expected_version":1,"target_version":1}).status_code==409
    restored=client.post(f"/api/tripmind/plans/{plan_id}/restore",headers=headers,json={"expected_version":3,"target_version":1}).raise_for_status().json()
    assert restored["version"]==4 and restored["days"]==first["days"] and restored["request"]==first["request"]
    filename="docker_acceptance_"+state["run_id"]+".md"
    upload=client.post("/api/user/knowledge/upload",headers=headers,files={"file":(filename,"杭州旅行偏好：喜欢西湖与历史文化。这是一份容器持久化验收文档。".encode(),"text/markdown")}).raise_for_status().json()
    assert upload["success"] and upload["chunks_imported"]>0
    assert client.get("/api/user/knowledge/stats",headers=auth(other)).json()["total"]==0
    state.update(expected_plan_digest=digest(restored),filename=filename,personal_chunks=upload["chunks_imported"])
    state["facts"]=facts(container,owner["user_id"])
    assert state["facts"]["system_chunks"]==41 and state["facts"]["system_semantic_match"]
    assert state["facts"]["personal_semantic_match"]
    write(STATE,state)
    report={"date":str(today),"base_url":str(client.base_url),"real_model_and_map":True,"generate":True,
            "sse_replay":replayed,"local_edit":True,"natural_budget_adjustment":True,"budget_rejection_preserves_version":True,
            "cross_user_isolation":True,"stale_write_409":True,"history_restore_to_new_version":True,
            "spa_and_api_404":True,"system_chunks":41,"personal_knowledge_upload":True,
            "restart_persistence":False,"recreate_persistence":False,"isolated_volume_restore":False,"temporary_accounts_removed":False}
    write(REPORT,report)
    print("Real container HTTP acceptance passed",flush=True)


def verify(client, container, phase):
    state=json.loads(STATE.read_text(encoding="utf-8")); owner=state["accounts"][0]
    plan=client.get(f"/api/tripmind/plans/{state['plan_id']}",headers=auth(owner)).raise_for_status().json()
    assert digest(plan)==state["expected_plan_digest"]
    login=client.post("/api/auth/login",json={"username":owner["username"],"password":owner["password"]}).raise_for_status().json()
    assert login["success"] and login["user_id"]==owner["user_id"]
    versions=client.get(f"/api/tripmind/plans/{state['plan_id']}/versions",headers=auth(owner)).raise_for_status().json()
    assert [v["version"] for v in versions]==[4,3,2,1]
    actual=facts(container,owner["user_id"])
    assert actual==state["facts"]
    report=json.loads(REPORT.read_text(encoding="utf-8")); report[phase]=True; write(REPORT,report)
    print(phase+" passed: JWT, login, plan, versions, system and personal vectors",flush=True)


def cleanup(container):
    state=json.loads(STATE.read_text(encoding="utf-8"))
    accounts=[{"id":a["user_id"],"username":a["username"]} for a in state["accounts"]]
    result=execute(container, '''
import json,os,chromadb
from app.database import get_db
accounts='''+repr(accounts)+'''
db=get_db(); removed=0
chroma=chromadb.PersistentClient(path=os.environ["CHROMA_PERSIST_DIR"])
with db:
    for account in accounts:
        assert account["username"].startswith("dockqa_")
        found=db.execute("SELECT id FROM users WHERE id=? AND username=?",(account["id"],account["username"])).fetchone()
        if found:
            name="user_knowledge_"+str(account["id"])
            if name in [c.name for c in chroma.list_collections()]: chroma.delete_collection(name)
            removed+=db.execute("DELETE FROM users WHERE id=? AND username=?",(account["id"],account["username"])).rowcount
db.close()
print(json.dumps({"temporary_accounts_removed":removed}))
''')
    assert result["temporary_accounts_removed"]==len(accounts)
    if REPORT.exists():
        report=json.loads(REPORT.read_text(encoding="utf-8")); report["temporary_accounts_removed"]=True; write(REPORT,report)
    STATE.unlink()
    print("Only this run's temporary accounts and personal collections removed",flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("phase",choices=["create","restart_persistence","recreate_persistence","isolated_volume_restore","cleanup"])
    parser.add_argument("--url",default="http://127.0.0.1:8088")
    parser.add_argument("--container",default="tripmind-tripmind-1")
    args=parser.parse_args()
    url=httpx.URL(args.url)
    if url.host not in ("127.0.0.1","localhost") or url.scheme!="http": raise ValueError("Use a local acceptance endpoint")
    if args.phase=="cleanup": cleanup(args.container); return
    with httpx.Client(base_url=args.url,timeout=240,trust_env=False) as client:
        if args.phase=="create": create(client,args.container)
        else: verify(client,args.container,args.phase)


if __name__=="__main__": main()
