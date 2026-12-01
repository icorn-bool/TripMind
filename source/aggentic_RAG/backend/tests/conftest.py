"""
测试配置与共享 Fixtures

设计思路：
- 使用独立的测试数据库（内存 SQLite），避免污染开发数据
- Mock 所有外部 HTTP 请求（高德、12306、LangFuse），确保测试不依赖真实网络
- 提供 FastAPI TestClient 和预置用户 Token
"""
import os
import sys
import json
import asyncio
import sqlite3
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from pathlib import Path

# 确保 backend/ 和 aggentic_RAG/ 在 sys.path 中
_BACKEND = Path(__file__).resolve().parent.parent
_PROJECT = _BACKEND.parent
for _p in [_BACKEND, _PROJECT]:
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# 设置测试环境变量（必须在 import app 之前）
os.environ["DASHSCOPE_API_KEY"] = "test-key-not-real"
os.environ["JWT_SECRET"] = "test-jwt-secret-for-unit-tests-only-32-plus"
os.environ["MCP_CONFIG_PATH"] = str(_PROJECT / "travel_agent" / "config" / "servers_config.json")
os.environ["CHROMA_PERSIST_DIR"] = str(_PROJECT / "data" / "test_vectordb")


# ========== 数据库 Fixtures ==========

@pytest.fixture(autouse=True)
def test_db(tmp_path, monkeypatch):
    """每个测试使用独立的临时 SQLite 数据库文件"""
    import app.database as db_module

    # 用临时文件数据库替换真实数据库（所有 import 了 get_db 的模块都会用到这个路径）
    test_db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", test_db_path)

    # 直接在这里创建表（不依赖 init_db，因为它可能已经用错误的路径跑过了）
    conn = sqlite3.connect(test_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT DEFAULT '新规划',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS session_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
            content TEXT NOT NULL,
            meta TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            session_id INTEGER,
            query TEXT NOT NULL,
            travel_plan TEXT,
            meta TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        );
        CREATE TABLE IF NOT EXISTS user_profile (
            user_id INTEGER PRIMARY KEY,
            preferred_transport TEXT DEFAULT '',
            preferred_hotel_level TEXT DEFAULT '',
            preferred_attraction_types TEXT DEFAULT '[]',
            budget_range TEXT DEFAULT '{"min":0,"max":0}',
            travel_style_tags TEXT DEFAULT '[]',
            common_departure_city TEXT DEFAULT '',
            profile_summary TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS plan_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            user_id INTEGER NOT NULL,
            rating INTEGER NOT NULL CHECK(rating IN (-1, 1)),
            comment TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE SET NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_messages_session ON session_messages(session_id);
        CREATE TABLE IF NOT EXISTS system_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS llm_costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER, user_id INTEGER,
            model_name TEXT NOT NULL, prompt_tokens INTEGER DEFAULT 0,
            completion_tokens INTEGER DEFAULT 0, cost REAL DEFAULT 0.0,
            module TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS safety_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, event_type TEXT NOT NULL,
            content TEXT, action TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()

    # 插入默认模型配置
    import json
    from app.database import DEFAULT_MODEL_CONFIG
    for key, cfg in DEFAULT_MODEL_CONFIG.items():
        conn.execute(
            "INSERT OR IGNORE INTO system_config (key, value) VALUES (?, ?)",
            (f"model:{key}", json.dumps(cfg, ensure_ascii=False)),
        )
    conn.commit()
    conn.close()

    # Consumers use this fixture as a real connection; keep it on the isolated DB.
    fixture_conn = db_module.get_db()
    try:
        yield fixture_conn
    finally:
        fixture_conn.close()


# ========== 用户认证 Fixtures ==========

@pytest.fixture
def register_user(test_db):
    """注册一个测试用户，返回 (user_id, token)"""
    from app.auth import hash_password, create_token

    def _register(username="testuser", password="testpass123"):
        pw_hash = hash_password(password)
        cur = test_db.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, pw_hash),
        )
        test_db.commit()
        user_id = cur.lastrowid
        token = create_token(user_id, username)
        return user_id, token

    return _register


@pytest.fixture
def auth_headers(register_user):
    """返回带 Bearer Token 的请求头"""
    _, token = register_user()
    return {"Authorization": f"Bearer {token}"}


# ========== FastAPI TestClient ==========

@pytest.fixture
def client(test_db, monkeypatch):
    """FastAPI 异步测试客户端"""
    from httpx import AsyncClient, ASGITransport
    from app.main import create_app

    app = create_app()

    async def _get_client():
        transport = ASGITransport(app=app)
        return AsyncClient(transport=transport, base_url="http://test")

    return _get_client


# ========== Mock MCP 工具 Fixtures ==========

@pytest.fixture
def mock_mcp_manager():
    """Mock MCPToolManager，模拟所有 MCP 工具调用"""
    manager = AsyncMock()
    manager.mcp_servers = {
        "12306 Server": AsyncMock(),
        "Gaode Server": AsyncMock(),
        "bazi Server": AsyncMock(),
        "flight Server": AsyncMock(),
    }

    # 默认返回值
    async def mock_call_tool(server, tool, **kwargs):
        responses = {
            ("12306 Server", "get-tickets"): json.dumps({
                "tickets": [{"train": "G1234", "from": "上海", "to": "苏州", "price": 39.5}]
            }, ensure_ascii=False),
            ("Gaode Server", "maps_weather"): json.dumps({
                "forecasts": [{"date": "2026-06-01", "dayweather": "晴", "nightweather": "多云", "temp": "28"}]
            }, ensure_ascii=False),
            ("Gaode Server", "maps_text_search"): json.dumps({
                "pois": [{"name": "拙政园", "address": "苏州市"}]
            }, ensure_ascii=False),
            ("Gaode Server", "maps_geo"): json.dumps({
                "geocodes": [{"location": "120.5853,31.2989"}]
            }, ensure_ascii=False),
            ("Gaode Server", "maps_direction_driving"): json.dumps({
                "route": {"distance": "100000", "duration": "7200"}
            }, ensure_ascii=False),
            ("bazi Server", "getChineseCalendar"): json.dumps({
                "date": "2026-06-01", "lunar": "四月十五", "yi": "出行", "ji": "无"
            }, ensure_ascii=False),
            ("flight Server", "searchFlightsByDepArr"): json.dumps({
                "flights": [{"flight": "MU1234", "dep": "SHA", "arr": "PEK"}]
            }, ensure_ascii=False),
        }
        return responses.get((server, tool), '{"result": "mock data"}')

    manager.call_tool = AsyncMock(side_effect=mock_call_tool)
    return manager


@pytest.fixture
def mock_mcp_patches(mock_mcp_manager, monkeypatch):
    """统一 patch 所有 MCP 相关的导入"""
    monkeypatch.setattr(
        "travel_agent.tools.mcp_tools.get_mcp_manager",
        AsyncMock(return_value=mock_mcp_manager),
    )
    monkeypatch.setattr(
        "travel_agent.tools.mcp_tools._mcp_manager",
        mock_mcp_manager,
    )
    return mock_mcp_manager


# ========== Mock LLM Fixtures ==========

@pytest.fixture
def mock_llm(monkeypatch):
    """Mock ChatOpenAI LLM，返回预定义响应"""
    mock_response = MagicMock()
    mock_response.content = json.dumps({
        "destination": "苏州",
        "origin": "上海",
        "travel_days": 2,
        "budget": 1000,
        "travel_date": "2026-06-01",
        "preferences": [],
        "needs_deep_analysis": False,
        "query_mode": "full",
        "is_appending": False,
    }, ensure_ascii=False)

    mock_llm_instance = AsyncMock()
    mock_llm_instance.ainvoke = AsyncMock(return_value=mock_response)
    mock_llm_instance.astream = AsyncMock(return_value=iter([mock_response]))
    mock_llm_instance.with_structured_output = MagicMock(return_value=mock_llm_instance)

    # Mock 工厂函数（替代旧的全局变量）
    monkeypatch.setattr("travel_agent.graph.nodes.get_main_llm", lambda: mock_llm_instance)
    monkeypatch.setattr("travel_agent.graph.nodes.get_react_llm", lambda: mock_llm_instance)
    monkeypatch.setattr("travel_agent.graph.nodes.get_synthesizer_llm", lambda: mock_llm_instance)
    monkeypatch.setattr("travel_agent.graph.nodes.get_lightweight_llm", lambda: mock_llm_instance)
    monkeypatch.setattr("travel_agent.graph.nodes.get_main_structured", lambda: mock_llm_instance)

    return mock_llm_instance


# ========== Mock RAG Fixtures ==========

@pytest.fixture
def mock_rag(monkeypatch):
    """Mock RAG 检索"""
    mock_result = "苏州园林是中国古典园林的代表，拙政园、留园、网师园等都是世界文化遗产。"

    async def mock_search(*args, **kwargs):
        return mock_result

    monkeypatch.setattr("travel_agent.tools.rag_tool.search_unified", mock_search)
    return mock_result


# ========== Mock LangFuse Fixtures ==========

@pytest.fixture
def mock_langfuse(monkeypatch):
    """Mock LangFuse 客户端"""
    mock_lf = MagicMock()
    mock_lf.generation = MagicMock(return_value=MagicMock(end=MagicMock()))
    mock_lf.flush = MagicMock()

    monkeypatch.setattr("travel_agent.tools.tracing._langfuse", mock_lf)
    return mock_lf
