"""Add stable city/source/chunk metadata to the existing Chroma index in place."""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from workspace_config import load
root, _ = load()
from travel_agent.tools.rag_tool import get_rag_instance
from langchain_core.documents import Document
rag = get_rag_instance()
data = rag.vector_store.get()
docs, ids = [], []
cities = ["北京", "上海", "杭州", "成都", "西安", "三亚", "苏州", "丽江", "重庆", "桂林", "南京", "厦门", "长沙", "广州", "深圳", "大理", "青岛", "武汉", "天津", "昆明"]
for chunk_id, content, metadata in zip(data["ids"], data["documents"], data["metadatas"]):
    metadata = dict(metadata or {})
    filename = Path(metadata.get("source", "")).name
    city = next((city for city in cities if city in filename), "unknown")
    metadata.update(city=city, title=filename, chunk_id=chunk_id,
                    source_id="guide:" + hashlib.sha256(str(chunk_id).encode()).hexdigest()[:24],
                    indexed_at=datetime.now(timezone.utc).isoformat(), freshness="publication_date_unverified")
    docs.append(Document(page_content=content, metadata=metadata)); ids.append(chunk_id)
rag.vector_store.update_documents(ids=ids, documents=docs)
print(f"Updated metadata for {len(ids)} chunks without changing collection or IDs")
