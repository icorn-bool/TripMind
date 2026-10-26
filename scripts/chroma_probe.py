"""Offline storage probe using explicit synthetic vectors; no embedding API."""
from pathlib import Path
import sys
import os
os.environ["ANONYMIZED_TELEMETRY"] = "false"
import chromadb
from chromadb.config import Settings

root = Path(__file__).resolve().parents[1]
client = chromadb.PersistentClient(path=str(root / "runtime/chroma-smoke"), settings=Settings(anonymized_telemetry=False))
collection = client.get_or_create_collection("tripmind_storage_probe", embedding_function=None)
if sys.argv[1] == "write":
    collection.upsert(ids=["probe-a", "probe-b"], embeddings=[[1.0, 0.0], [0.0, 1.0]],
                      documents=["synthetic fixture A", "synthetic fixture B"],
                      metadatas=[{"source_id": "fixture:a"}, {"source_id": "fixture:b"}])
else:
    result = collection.query(query_embeddings=[[1.0, 0.0]], n_results=1)
    assert result["ids"] == [["probe-a"]], result["ids"]
print(f"Chroma {sys.argv[1]} passed (synthetic storage probe only)")
