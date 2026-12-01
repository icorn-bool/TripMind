"""Export readable application source, excluding nested Git and private runtime data."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "repos/travel-planning-agent/aggentic_RAG"
DEST = ROOT / "source/aggentic_RAG"
MANIFEST = ROOT / "source/manifest.json"
EXCLUDED = {"node_modules","__pycache__",".pytest_cache",".git",".venv","dist","logs","uploads","embedding_models","test_vectordb"}


def excluded(path):
    rel=path.relative_to(MAIN)
    if any(p in EXCLUDED or p.startswith("travel_vectordb") or p.endswith(".egg-info") for p in rel.parts): return True
    if len(rel.parts)>1 and rel.parts[:2]==("backend","data"): return True
    if path.name.startswith(".env") and path.name!=".env.example": return True
    if path.name.startswith(".coverage") or path.suffix.lower() in {".pyc",".db",".sqlite",".sqlite3",".log",".onnx",".pem",".key",".p12",".pfx"}: return True
    return ".db-" in path.name or path.name==".DS_Store"


def main():
    if not (MAIN/"travel_agent/tripmind/workflow.py").is_file():
        raise SystemExit("Native source absent: use the committed source/ bundle directly.")
    previous=json.loads(MANIFEST.read_text(encoding="utf-8"))["files"] if MANIFEST.exists() else []
    files=[]
    for path in sorted(MAIN.rglob("*")):
        if not path.is_file() or excluded(path): continue
        if path.is_symlink(): raise SystemExit("Review source symlinks before exporting")
        rel=path.relative_to(MAIN); target=DEST/rel; data=path.read_bytes()
        try:
            text=data.decode("utf-8-sig")
            if "\0" not in text: data=text.replace("\r\n","\n").replace("\r","\n").encode()
        except UnicodeDecodeError: pass
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists() or target.read_bytes()!=data: target.write_bytes(data)
        files.append({"path":rel.as_posix(),"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)})
    current={item["path"] for item in files}
    for item in previous:
        if item["path"] in current: continue
        stale=(DEST/item["path"]).resolve()
        if not stale.is_relative_to(DEST.resolve()): raise SystemExit("Invalid prior manifest path")
        if stale.is_file(): stale.unlink()
    license_path=MAIN.parent/"LICENSE"
    if license_path.is_file():
        (ROOT/"source").mkdir(exist_ok=True)
        (ROOT/"source/LICENSE").write_bytes(license_path.read_bytes().replace(b"\r\n",b"\n"))
    payload={"format":1,"source":"repos/travel-planning-agent/aggentic_RAG","published_source":"source/aggentic_RAG",
             "content_policy":"UTF-8 text normalized to LF; secrets, databases, caches and uploads excluded","files":files}
    MANIFEST.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Exported {len(files)} application files ({sum(f['bytes'] for f in files)} bytes)")


if __name__=="__main__": main()
