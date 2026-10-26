"""Load the main project's local configuration without echoing credentials."""
from pathlib import Path
import os
import sys
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "repos/travel-planning-agent/aggentic_RAG"


def load():
    load_dotenv(MAIN / ".env", override=False)
    load_dotenv(ROOT / ".env", override=True)
    os.environ.setdefault("EMBEDDING_CACHE_DIR", str(ROOT / "runtime/embedding-models"))
    os.environ["ANONYMIZED_TELEMETRY"] = "false"
    sys.path[:0] = [str(MAIN / "backend"), str(MAIN)]
    return ROOT, MAIN
