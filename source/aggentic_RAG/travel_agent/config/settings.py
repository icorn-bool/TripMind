"""
全局配置文件
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent

# 加载环境变量（明确指定.env文件路径）
env_path = PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=env_path, override=False)

# ========== 阿里云百炼 OpenAI 兼容网关 ==========
BAILIAN_COMPAT_BASE = os.getenv(
    "BAILIAN_COMPAT_BASE",
    "https://dashscope.aliyuncs.com/compatible-mode/v1",
)

# DashScope API Key（Embedding + 对话模型，百炼控制台 API Key）
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")

# Chat credentials are independent from embedding credentials.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "dashscope").strip().lower()
if LLM_PROVIDER not in {"deepseek", "dashscope"}:
    raise ValueError("LLM_PROVIDER must be deepseek or dashscope")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
LLM_API_KEY = DEEPSEEK_API_KEY if LLM_PROVIDER == "deepseek" else DASHSCOPE_API_KEY
LLM_BASE_URL = DEEPSEEK_BASE_URL if LLM_PROVIDER == "deepseek" else BAILIAN_COMPAT_BASE
LLM_DEFAULT_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash") if LLM_PROVIDER == "deepseek" else os.getenv("QWEN3_MODEL", "glm-5.1")
LLM_ANALYSIS_MODEL = os.getenv("DEEPSEEK_ANALYSIS_MODEL", LLM_DEFAULT_MODEL) if LLM_PROVIDER == "deepseek" else os.getenv("ANALYSIS_MODEL", "glm-5.1")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "90"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "2"))

# ========== 主对话 LLM（百炼 GLM-5.1） ==========
QWEN3_API_BASE = LLM_BASE_URL
QWEN3_MODEL = LLM_DEFAULT_MODEL
QWEN3_TEMPERATURE = float(os.getenv("QWEN3_TEMPERATURE", "0.7"))

# ========== 深度分析 LLM（低温度，用于策略规划与优化推理） ==========
ANALYSIS_MODEL = LLM_ANALYSIS_MODEL
ANALYSIS_TEMPERATURE = float(os.getenv("ANALYSIS_TEMPERATURE", "0.1"))

# ========== 轻量模型（简单查询，百炼 GLM-5.1） ==========
LIGHTWEIGHT_MODEL = os.getenv("LIGHTWEIGHT_MODEL", LLM_DEFAULT_MODEL)
LIGHTWEIGHT_TEMPERATURE = float(os.getenv("LIGHTWEIGHT_TEMPERATURE", "0.5"))
LIGHTWEIGHT_API_BASE = os.getenv("LIGHTWEIGHT_API_BASE", LLM_BASE_URL)

# ========== LangSmith（可选，仅调试） ==========
LANGCHAIN_TRACING_V2 = os.getenv("LANGCHAIN_TRACING_V2", "false")
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "")

# ========== LangFuse 全链路追踪（可选） ==========
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

# ========== Embedding 模型（DashScope） ==========
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "dashscope").strip().lower()
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-v4")
EMBEDDING_LOCAL_MODEL = os.getenv("EMBEDDING_LOCAL_MODEL", "BAAI/bge-small-zh-v1.5")
EMBEDDING_CACHE_DIR = os.getenv("EMBEDDING_CACHE_DIR", str(PROJECT_ROOT / "data" / "embedding_models"))

# RAG配置
# Different embedding spaces must never reuse an incompatible existing index.
import hashlib
_index_suffix = hashlib.sha256(EMBEDDING_LOCAL_MODEL.encode()).hexdigest()[:10]
_default_index = "travel_vectordb" if EMBEDDING_PROVIDER == "dashscope" else f"travel_vectordb_local_{_index_suffix}"
CHROMA_PERSIST_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", str(PROJECT_ROOT / "data" / _default_index)))
RAG_CHUNK_SIZE = 500
RAG_CHUNK_OVERLAP = 50
RAG_SEARCH_K = 3
RAG_BATCH_SIZE = 10  # ChromaDB批量载入大小，如遇到API限制可调小

# MCP配置
_mcp_path_env = os.getenv("MCP_CONFIG_PATH", "travel_agent/config/servers_config.json")
# 如果是相对路径，则相对于PROJECT_ROOT解析
if not Path(_mcp_path_env).is_absolute():
    MCP_CONFIG_PATH = str(PROJECT_ROOT / _mcp_path_env)
else:
    MCP_CONFIG_PATH = _mcp_path_env
