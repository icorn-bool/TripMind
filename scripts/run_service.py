"""Run one upstream service, loading its own configuration before imports."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
name = sys.argv[1]
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["ANONYMIZED_TELEMETRY"] = "false"
if name.startswith("main-"):
    project = ROOT / "repos/travel-planning-agent/aggentic_RAG"
elif name.startswith("travel-agent-"):
    project = ROOT / "repos/Travel-Agent"
else:
    project = ROOT / "repos/tripbreeze-ai"
os.chdir(project)
from dotenv import load_dotenv
load_dotenv(project / ("backend/.env" if name.startswith("travel-agent-") else ".env"), override=True)
if name.startswith("main-"):
    load_dotenv(ROOT / ".env", override=True)
    os.environ.setdefault("EMBEDDING_CACHE_DIR", str(ROOT / "runtime/embedding-models"))

if name == "main-api":
    sys.path[:0] = [str(project / "backend"), str(project)]
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8765)
elif name == "travel-agent-api":
    sys.path.insert(0, str(project / "backend"))
    import uvicorn
    uvicorn.run("api_server:app", host="127.0.0.1", port=8080)
elif name == "tripbreeze-api":
    sys.path.insert(0, str(project))
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8100)
elif name == "travel-agent-web":
    os.environ["API_BASE_URL"] = "http://127.0.0.1:8080"
    sys.argv = ["streamlit", "run", str(project / "frontend/streamlit_app.py"),
                "--server.address=127.0.0.1", "--server.port=8501",
                "--server.headless=true", "--browser.gatherUsageStats=false"]
    from streamlit.web.cli import main
    main()
elif name in {"main-web", "tripbreeze-web"}:
    frontend = project / "frontend"
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js is required on PATH")
    if name == "main-web":
        args = [node, str(frontend / "node_modules/vite/bin/vite.js"), "--host", "127.0.0.1", "--port", "5173", "--strictPort"]
    else:
        args = [node, str(frontend / "node_modules/next/dist/bin/next"), "start", "--hostname", "127.0.0.1", "--port", "3000"]
    raise SystemExit(subprocess.call(args, cwd=frontend))
else:
    raise SystemExit(f"Unknown service: {name}")

