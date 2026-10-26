"""Back up the stopped main service; all secret-bearing output stays in ignored runtime/."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
from workspace_config import load


def main():
    root, project = load()
    from travel_agent.config.settings import CHROMA_PERSIST_DIR
    # The wrapper stops the managed main processes before taking this snapshot.
    state_file = root / "runtime/services.json"
    state = json.loads(state_file.read_text(encoding="utf-8-sig")) if state_file.exists() else {}
    if "main-api" in state or "main-web" in state:
        raise SystemExit("Stop managed main services first, or use scripts/backup-main.ps1")
    output = root / "runtime/backups" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output.mkdir(parents=True, exist_ok=False)
    source_db = project / "backend/data/app.db"
    with sqlite3.connect(source_db) as source, sqlite3.connect(output / "app.db") as target:
        source.backup(target)
        assert target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        tables = [row[0] for row in target.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        counts = {name: target.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
                  for name in ["users", "sessions", "tripmind_plans", "tripmind_versions"] if name in tables}
    if CHROMA_PERSIST_DIR.exists():
        shutil.copytree(CHROMA_PERSIST_DIR, output / "vectors")
    shutil.copyfile(root / ".env", output / "root.env")
    shutil.copyfile(project / ".env", output / "main.env")
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "database_counts": counts,
                "sqlite_integrity": "ok", "vectors_copied": (output / "vectors").exists(),
                "configs_contain_secrets": True, "model_cache": "runtime/embedding-models (separate fixed download)"}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "runtime/latest-backup.json").write_text(json.dumps({"path": str(output)}), encoding="utf-8")
    print("Backup saved in ignored runtime/backups/; includes private configuration. No keys printed.")


if __name__ == "__main__":
    main()
