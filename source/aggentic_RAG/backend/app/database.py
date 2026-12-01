"""SQLite 数据库初始化与迁移"""
import sqlite3
from pathlib import Path
from contextlib import contextmanager

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = str(DB_DIR / "app.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db_ctx():
    """数据库连接上下文管理器，自动关闭连接"""
    conn = get_db()
    try:
        yield conn
    finally:
        conn.close()


def _column_exists(conn, table, column):
    """检查表中是否存在某列"""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(row["name"] == column for row in rows)


def _migrate(conn):
    """增量迁移：为旧版数据库添加缺失的列和表"""
    # plans 表：添加 session_id 列（旧版可能缺失）
    if not _column_exists(conn, "plans", "session_id"):
        conn.execute("ALTER TABLE plans ADD COLUMN session_id INTEGER REFERENCES sessions(id)")

    # plan_feedback 表：如果不存在则创建
    tables = [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    if "plan_feedback" not in tables:
        conn.execute("""
            CREATE TABLE plan_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                user_id INTEGER NOT NULL,
                rating INTEGER NOT NULL CHECK(rating IN (-1, 1)),
                comment TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE SET NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
    conn.commit()


def _create_indexes(conn):
    """安全创建索引（先检查列是否存在）"""
    indexes = [
        ("idx_plan_feedback_session", "plan_feedback", "session_id"),
        ("idx_plan_feedback_user", "plan_feedback", "user_id"),
        ("idx_sessions_user", "sessions", "user_id"),
        ("idx_messages_session", "session_messages", "session_id"),
        ("idx_plans_user", "plans", "user_id"),
        ("idx_plans_session", "plans", "session_id"),
    ]
    for idx_name, table, column in indexes:
        if _column_exists(conn, table, column):
            try:
                conn.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {table}({column})")
            except sqlite3.OperationalError:
                pass  # 索引可能已存在
    conn.commit()


# ========== 默认模型配置 ==========

DEFAULT_MODEL_CONFIG = {
    "planner":         {"model": "glm-5.1", "temperature": 0.7, "label": "需求提取"},
    "deep_strategy":   {"model": "glm-5.1", "temperature": 0.1, "label": "深度策略"},
    "react_thought":   {"model": "glm-5.1", "temperature": 0.7, "label": "ReAct 决策"},
    "synthesizer":     {"model": "glm-5.1", "temperature": 0.7, "label": "方案生成"},
    "preference":      {"model": "glm-5.1", "temperature": 0.5, "label": "偏好提取"},
    "deep_optimization": {"model": "glm-5.1", "temperature": 0.1, "label": "深度优化"},
}


def _init_default_model_config(conn):
    """初始化默认模型配置（仅在 system_config 表为空时插入）"""
    try:
        row = conn.execute("SELECT COUNT(*) FROM system_config").fetchone()
        if row and row[0] > 0:
            return  # 已有配置，不覆盖
        import json
        for key, cfg in DEFAULT_MODEL_CONFIG.items():
            conn.execute(
                "INSERT OR IGNORE INTO system_config (key, value) VALUES (?, ?)",
                (f"model:{key}", json.dumps(cfg, ensure_ascii=False)),
            )
        conn.commit()
    except Exception:
        pass


def init_db():
    conn = get_db()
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

        CREATE TABLE IF NOT EXISTS system_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS llm_costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            user_id INTEGER,
            model_name TEXT NOT NULL,
            prompt_tokens INTEGER DEFAULT 0,
            completion_tokens INTEGER DEFAULT 0,
            cost REAL DEFAULT 0.0,
            module TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS safety_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            event_type TEXT NOT NULL,
            content TEXT,
            action TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()

    # 增量迁移：为旧版数据库添加缺失的列/表
    _migrate(conn)

    # 初始化默认模型配置（仅在表为空时）
    _init_default_model_config(conn)

    # 安全创建索引
    _create_indexes(conn)

    conn.close()


init_db()
