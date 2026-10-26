"""Add stable city/source/chunk metadata to the existing Chroma index in place."""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from workspace_config import load
root, _ = load()
from travel_agent.tools.rag_tool import get_rag_instance
from langchain_core.documents import Document
from travel_agent.tripmind.rag_metadata import metadata_for
rag = get_rag_instance()
data = rag.vector_store.get()
docs, ids = [], []
for chunk_id, content, metadata in zip(data["ids"], data["documents"], data["metadatas"]):
    metadata = dict(metadata or {})
    filename = Path(metadata.get("source", "")).name
    metadata.update(metadata_for(metadata.get("source", ""), chunk_id, origin=metadata.get("source_origin", "bundled")))
    docs.append(Document(page_content=content, metadata=metadata)); ids.append(chunk_id)
rag.vector_store.update_documents(ids=ids, documents=docs)
print(f"Updated metadata for {len(ids)} chunks without changing collection or IDs")
