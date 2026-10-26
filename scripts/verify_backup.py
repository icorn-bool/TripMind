"""Restore a private backup into a fresh isolated directory, never into live storage."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
from uuid import uuid4
from workspace_config import load


def main():
    root, _ = load()
    latest = json.loads((root / "runtime/latest-backup.json").read_text(encoding="utf-8"))
    backup = Path(latest["path"]).resolve()
    if not backup.is_relative_to((root / "runtime/backups").resolve()):
        raise SystemExit("Backup path is outside the managed backup directory")
    restored = root / "runtime/restore-drills" / str(uuid4())
    shutil.copytree(backup, restored)
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    with sqlite3.connect(restored / "app.db") as db:
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        counts = {name: db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0] for name in manifest["database_counts"]}
        assert integrity == "ok" and counts == manifest["database_counts"]
    chunks = 0
    if (restored / "vectors").exists():
        from travel_agent.tools.rag_tool import TravelRAG
        rag = TravelRAG(persist_directory=str(restored / "vectors"))
        chunks = rag.get_stats()["total"]
        assert chunks > 0
        docs = rag.vector_store.similarity_search("杭州西湖游览路线", k=3)
        assert any("杭州" in doc.metadata.get("title", "") for doc in docs)
    assert (restored / "root.env").read_bytes() == (backup / "root.env").read_bytes()
    assert (restored / "main.env").read_bytes() == (backup / "main.env").read_bytes()
    report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "sqlite_integrity": integrity,
              "database_row_counts_match": True, "private_configs_preserved": True,
              "vector_chunks": chunks, "semantic_query_passed": chunks > 0,
              "live_database_overwritten": False, "scope": "native isolated restore drill; not a Docker-volume test"}
    (root / "docs/backup-restore-results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
