"""Verify real local embedding retrieval keeps personal collections isolated."""
import asyncio
import json
from workspace_config import load

root, _ = load()
from app.services.user_knowledge_service import UserKnowledgeService
from langchain_core.documents import Document

service = UserKnowledgeService()
service._persist_dir = str(root / "runtime/personal-rag-isolation-probe")
a = service._get_store(1)
b = service._get_store(2)
a.add_documents([Document(page_content="甲的个人笔记：白桦林步道偏好，私人标记 ALPHA_PRIVATE", metadata={"source": "test-user-a"})], ids=["probe-a"])
b.add_documents([Document(page_content="乙的个人笔记：天文博物馆偏好，私人标记 BETA_PRIVATE", metadata={"source": "test-user-b"})], ids=["probe-b"])
one = asyncio.run(service.search(1, "天文博物馆的私人笔记", k=1))
two = asyncio.run(service.search(2, "白桦林步道的私人笔记", k=1))
assert "ALPHA_PRIVATE" in one and "BETA_PRIVATE" not in one
assert "BETA_PRIVATE" in two and "ALPHA_PRIVATE" not in two
report = {"passed": True, "embedding": "real local Chinese model", "checks": ["user A query cannot retrieve user B documents", "user B query cannot retrieve user A documents"], "storage": "isolated test directory under runtime"}
(root / "docs/personal-rag-isolation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False))
