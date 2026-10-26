"""Build upstream travel documents using the configured embedding backend."""
import asyncio
import json
from datetime import datetime, timezone
from workspace_config import load

root, main = load()
from travel_agent.tools.rag_tool import TravelRAG
from travel_agent.config.settings import EMBEDDING_PROVIDER, EMBEDDING_LOCAL_MODEL, CHROMA_PERSIST_DIR

rag = TravelRAG()
rag.build_knowledge_base(str(main / "data/travel_docs"), file_type="directory")
stats = rag.get_stats()
if stats["total"] == 0:
    raise SystemExit("Knowledge indexing failed; no chunks were indexed")
queries = ["杭州西湖有哪些游玩景点", "北京故宫游览建议", "成都的美食和景点"]
results = []
for query in queries:
    answer = asyncio.run(rag.search(query))
    if "来源:" not in answer:
        raise SystemExit("Knowledge query did not return source-attributed results")
    results.append({"query": query, "result": answer})
report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "embedding_provider": EMBEDDING_PROVIDER,
          "embedding_model": EMBEDDING_LOCAL_MODEL, "persist_dir": str(CHROMA_PERSIST_DIR),
          "chunks": stats["total"], "source_files": len(stats["sources"]), "queries": results,
          "scope": "Upstream sample documents and local semantic retrieval; not live POI/price verification"}
(root / "docs/local-rag-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"chunks": stats["total"], "sources": len(stats["sources"]), "queries_passed": len(results)}, ensure_ascii=False))
