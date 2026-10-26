"""Expose only VITE_* settings to the frontend build; check for private-key leaks."""
from pathlib import Path
import os
import shutil
import subprocess
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
frontend = root / "repos/travel-planning-agent/aggentic_RAG/frontend"
config = dotenv_values(root / ".env")
environment = dict(os.environ)
environment.update({key: value for key, value in config.items() if key.startswith("VITE_") and value is not None})
node = shutil.which("node")
if not node:
    raise SystemExit("Node.js is required")
subprocess.run([node, str(frontend / "node_modules/vite/bin/vite.js"), "build"], cwd=frontend, env=environment, check=True)
private_values = [config.get(key) for key in ["DEEPSEEK_API_KEY", "AMAP_WEB_SERVICE_KEY", "DASHSCOPE_API_KEY"] if config.get(key)]
for file in (frontend / "dist").rglob("*"):
    if file.is_file():
        content = file.read_bytes()
        if any(secret.encode() in content for secret in private_values):
            raise SystemExit("Private credential found in frontend output; build is unsafe")
print("Frontend build passed; no configured private credential was found in its output.")
