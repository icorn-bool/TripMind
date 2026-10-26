"""Fail clearly on missing configuration, index bundled guides, then start the API/SPA."""
import os


def main():
    required = ("DEEPSEEK_API_KEY", "AMAP_WEB_SERVICE_KEY", "JWT_SECRET")
    missing = [name for name in required if not os.environ.get(name, "").strip()]
    if missing:
        raise SystemExit("Missing environment variables: " + ", ".join(missing))
    if len(os.environ["JWT_SECRET"]) < 32:
        raise SystemExit("JWT_SECRET must contain at least 32 characters")
    from travel_agent.tools.rag_tool import TravelRAG
    rag = TravelRAG()
    rag.build_knowledge_base("/app/main/data/travel_docs", file_type="directory")
    if rag.get_stats()["total"] == 0:
        raise SystemExit("No guide chunks indexed; check local embedding model cache")
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8765)


if __name__ == "__main__":
    main()
