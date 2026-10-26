"""Preserve reviewed main-repo changes without committing credentials or data."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
repo = root / "repos/travel-planning-agent"
base = ["git", "-c", f"safe.directory={repo.as_posix()}", "-c", "core.autocrlf=false", "-C", str(repo)]
def run(args):
    result = subprocess.run(base + args, capture_output=True)
    if result.returncode not in {0, 1}:
        raise SystemExit("Could not capture main repository changes")
    return result.stdout.decode("utf-8")

patch = run(["diff", "--binary"])
new_files = run(["ls-files", "--others", "--exclude-standard"]).splitlines()
prefixes = ("aggentic_RAG/travel_agent/tripmind/", "aggentic_RAG/backend/tests/test_", "aggentic_RAG/backend/app/routers/tripmind", "aggentic_RAG/frontend/src/views/TripMind", "aggentic_RAG/frontend/src/components/Structured")
known = {"aggentic_RAG/travel_agent/tools/embeddings.py", "aggentic_RAG/travel_agent/tools/amap_adapter.py"}
for filename in new_files:
    if filename not in known and not filename.startswith(prefixes):
        raise SystemExit(f"Unreviewed untracked file was preserved but not packaged: {filename}")
    patch += run(["diff", "--no-index", "--", "/dev/null", filename])
(root / "patches/main-baseline.patch").write_text(patch, encoding="utf-8", newline="\n")
print(f"Captured main baseline delta and {len(new_files)} reviewed new files")
