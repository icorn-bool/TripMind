"""Create local configuration without overwriting credentials or printing secrets."""
from pathlib import Path
import json
import secrets

ROOT = Path(__file__).resolve().parents[1]
configs = {
    ".env": (ROOT / ".env.example").read_text(encoding="utf-8"),
    "repos/travel-planning-agent/aggentic_RAG/.env": (
        "# Local baseline: real provider credentials have not been configured.\n"
        "DASHSCOPE_API_KEY=\n"
        f"JWT_SECRET={secrets.token_urlsafe(48)}\n"
        "ADMIN_USERS=\n"
        "CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173\n"
        f"MCP_CONFIG_PATH={(ROOT / 'config/mcp.local.json').as_posix()}\n"
        "LANGCHAIN_TRACING_V2=false\n"
    ),
    "repos/Travel-Agent/backend/.env": (
        "OPENAI_API_KEY=\nOPENAI_BASE_URL=https://api.openai.com/v1\n"
        "OPENAI_MODEL=gpt-4o-mini\n"
        "REDIS_HOST=127.0.0.1\nREDIS_PORT=6379\nREDIS_DB=0\n"
        "POSTGRES_HOST=127.0.0.1\nPOSTGRES_PORT=5432\n"
        "POSTGRES_USER=tripmind\nPOSTGRES_PASSWORD=\nPOSTGRES_DB=travel_agent\n"
        "QWEATHER_API_KEY=\nQWEATHER_API_BASE=\n"
        "CHROMA_API_KEY=\nCHROMA_TENANT=\nCHROMA_DATABASE=\n"
    ),
    "repos/tripbreeze-ai/.env": (
        "APP_ENV=development\nOPENAI_API_KEY=\nGOOGLE_API_KEY=\nSERPAPI_API_KEY=\n"
        "DATABASE_URL=\nREQUIRE_PERSISTENT_CHECKPOINTER=false\n"
        f"SESSION_SECRET={secrets.token_urlsafe(48)}\n"
        "API_HOST=127.0.0.1\nAPI_PORT=8100\n"
        "LANGCHAIN_TRACING_V2=false\n"
    ),
    "repos/tripbreeze-ai/frontend/.env.local": "NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8100\n",
    "runtime/infra.env": (
        "POSTGRES_USER=tripmind\nPOSTGRES_DB=tripbreeze\n"
        f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}\n"
        f"REDIS_PASSWORD={secrets.token_urlsafe(32)}\n"
    ),
}
for relative, content in configs.items():
    path = ROOT / relative
    if not path.exists():
        path.write_text(content, encoding="utf-8")
        print(f"Created {relative}")
    else:
        print(f"Kept {relative}")

