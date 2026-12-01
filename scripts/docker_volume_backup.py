"""Consistent Docker-volume backup; optional restore into disposable isolated volumes.

Private environment snapshots remain under ignored runtime/docker-backups/.
Never overwrites live volumes or host-native data.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time
import uuid

import httpx
from docker_acceptance import ROOT, MAIN, STATE, docker_path, execute, write


def docker(*args, env=None, timeout=120):
    run=subprocess.run([docker_path(),*args],env=env,capture_output=True,text=True,encoding="utf-8",timeout=timeout)
    if run.returncode: raise RuntimeError("Docker "+args[0]+" failed; inspect the operation before retrying")
    return run.stdout.strip()


def wait_http(url):
    end=time.monotonic()+120
    with httpx.Client(timeout=4,trust_env=False) as client:
        while time.monotonic()<end:
            try:
                response=client.get(url+"/api/health")
                if response.status_code==200 and response.json().get("checks",{}).get("database")=="ok": return
            except (httpx.HTTPError,ValueError): pass
            time.sleep(2)
    raise RuntimeError("Restored service did not become ready")


def counts(path):
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {name:db.execute('SELECT count(*) FROM "'+name.replace('"','""')+'"').fetchone()[0] for name in tables}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify-restore",action="store_true")
    parser.add_argument("--container",default="tripmind-tripmind-1")
    args=parser.parse_args()
    container=json.loads(docker("container","inspect",args.container))[0]
    assert container["Config"].get("Labels",{}).get("com.docker.compose.project")=="tripmind"
    mounts={m["Destination"]:m for m in container["Mounts"]}
    assert mounts["/app/main/backend/data"]["Type"]=="volume"
    assert mounts["/app/persist/vectors"]["Type"]=="volume"
    backup_root=(ROOT/"runtime/docker-backups").resolve()
    run_id=uuid.uuid4().hex[:12]
    backup=backup_root/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+run_id)
    assert backup.resolve().is_relative_to(backup_root)
    backup.mkdir(parents=True)
    for folder in ["sqlite","vectors"]: (backup/folder).mkdir()
    running=container["State"]["Running"]
    try:
        if running: docker("stop",args.container)
        docker("cp",args.container+":/app/main/backend/data/.",str(backup/"sqlite"))
        docker("cp",args.container+":/app/persist/vectors/.",str(backup/"vectors"))
        shutil.copy2(ROOT/".env",backup/"root.env")
        shutil.copy2(MAIN/".env",backup/"main.env")
        write(backup/"container.env.json",container["Config"]["Env"])
    finally:
        if running:
            docker("start",args.container)
            wait_http("http://127.0.0.1:8088")
    database_counts=counts(backup/"sqlite/app.db")
    hashes={p.relative_to(backup).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in backup.rglob("*") if p.is_file()}
    manifest={"recorded_at":datetime.now(timezone.utc).isoformat(),"image_id":container["Image"],
              "database_counts":database_counts,"sha256":hashes,"contains_private_configuration":True,
              "source_volumes":{key:mounts[key]["Name"] for key in ["/app/main/backend/data","/app/persist/vectors"]}}
    write(backup/"manifest.json",manifest)
    write(ROOT/"runtime/latest-docker-backup.json",{"path":str(backup),"contains_private_configuration":True})
    print("Consistent Docker backup saved under runtime/docker-backups; live service restored",flush=True)
    if not args.verify_restore: return
    volume_names=["tripmind_restore_sqlite_"+run_id,"tripmind_restore_vectors_"+run_id]
    scratch="tripmind-restore-"+run_id
    label="tripmind.restore-drill="+run_id
    created=[]; started=False
    try:
        for name in volume_names:
            docker("volume","create","--label",label,name); created.append(name)
        copy_code='''
import os,shutil
for folder in ("sqlite","vectors"):
    destination="/restore/"+folder
    shutil.copytree("/backup/"+folder,destination,dirs_exist_ok=True)
    for root,dirs,files in os.walk(destination):
        os.chown(root,10001,10001)
        for name in files: os.chown(os.path.join(root,name),10001,10001)
'''
        docker("run","--rm","--user","0","--entrypoint","python",
               "--mount","type=bind,source="+str(backup)+",target=/backup,readonly",
               "--mount","type=volume,source="+volume_names[0]+",target=/restore/sqlite",
               "--mount","type=volume,source="+volume_names[1]+",target=/restore/vectors",
               container["Image"],"-c",copy_code)
        environment=dict(os.environ)
        environment.update(dict(value.split("=",1) for value in container["Config"]["Env"] if "=" in value))
        command=["run","-d","--name",scratch,"--label",label,"--init",
                 "-p","127.0.0.1::8765",
                 "--mount","type=volume,source="+volume_names[0]+",target=/app/main/backend/data",
                 "--mount","type=volume,source="+volume_names[1]+",target=/app/persist/vectors",
                 "--mount","type=bind,source="+mounts["/app/persist/models"]["Source"]+",target=/app/persist/models"]
        # Pass variable names only; values are inherited privately, never command-line arguments.
        for item in container["Config"]["Env"]:
            command.extend(["--env",item.split("=",1)[0]])
        command.append(container["Image"])
        docker(*command,env=environment); started=True
        port=docker("port",scratch,"8765/tcp")
        assert port.startswith("127.0.0.1:") and "\n" not in port
        url="http://"+port; wait_http(url)
        if STATE.exists():
            run=subprocess.run([str(ROOT/"runtime/main312/Scripts/python.exe"),str(ROOT/"scripts/docker_acceptance.py"),
                                "isolated_volume_restore","--url",url,"--container",scratch],timeout=180)
            assert run.returncode==0
        actual=execute(scratch, '''
import json
from app.database import get_db
from travel_agent.tools.rag_tool import TravelRAG
db=get_db()
names=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
counts={name:db.execute('SELECT count(*) FROM "'+name.replace('"','""')+'"').fetchone()[0] for name in names}
integrity=db.execute("PRAGMA integrity_check").fetchone()[0];db.close()
rag=TravelRAG(); docs=rag.vector_store.similarity_search("杭州西湖游览路线",k=3)
print(json.dumps({"database_counts":counts,"sqlite_integrity":integrity,"system_chunks":rag.get_stats()["total"],"semantic_query_passed":any("杭州" in d.metadata.get("title","") for d in docs)}))
''')
        assert actual["database_counts"]==database_counts and actual["sqlite_integrity"]=="ok"
        assert actual["system_chunks"]==41 and actual["semantic_query_passed"]
        report={"recorded_at":datetime.now(timezone.utc).isoformat(),"scope":"Docker volumes restored into separate disposable volumes",
                "consistent_stopped_backup":True,"sqlite_integrity":"ok","database_counts_match":True,
                "system_chunks":41,"semantic_query_passed":True,"jwt_and_personal_vectors_verified":STATE.exists(),
                "live_volumes_overwritten":False,"host_native_database_touched":False,"scratch_resources_removed":False}
        write(ROOT/"docs/docker-volume-restore-results.json",report)
    finally:
        if started:
            scratch_info=json.loads(docker("container","inspect",scratch))[0]
            assert scratch_info["Config"]["Labels"].get("tripmind.restore-drill")==run_id
            docker("rm","-f",scratch)
        for name in created:
            volume=json.loads(docker("volume","inspect",name))[0]
            assert volume["Labels"].get("tripmind.restore-drill")==run_id
            docker("volume","rm",name)
    report["scratch_resources_removed"]=True
    write(ROOT/"docs/docker-volume-restore-results.json",report)
    print("Isolated Docker volume restore verified; disposable resources removed",flush=True)


if __name__=="__main__": main()
