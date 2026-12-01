"""
测试：模型配置服务 + API
"""
import json
import pytest
from app.database import get_db, DEFAULT_MODEL_CONFIG


class TestModelConfigService:
    """测试 model_config_service"""

    def test_get_model_config_returns_defaults(self, test_db):
        """新数据库应返回默认模型配置"""
        from app.services.model_config_service import get_model_config
        config = get_model_config()
        assert "planner" in config
        assert "deep_strategy" in config
        assert "synthesizer" in config
        assert config["planner"]["model"] == "glm-5.1"
        assert config["planner"]["temperature"] == 0.7

    def test_update_model_config(self, test_db):
        """更新模型配置后应持久化"""
        from app.services.model_config_service import get_model_config, update_model_config
        update_model_config({"planner": {"model": "deepseek-v3", "temperature": 0.5}})
        config = get_model_config()
        assert config["planner"]["model"] == "deepseek-v3"
        assert config["planner"]["temperature"] == 0.5

    def test_update_preserves_label(self, test_db):
        """更新时应保留 label 字段"""
        from app.services.model_config_service import get_model_config, update_model_config
        update_model_config({"planner": {"model": "qwen-max"}})
        config = get_model_config()
        assert config["planner"]["label"] == "需求提取"  # 保留原始 label

    def test_get_module_config(self, test_db):
        """获取单个模块配置"""
        from app.services.model_config_service import get_module_config
        cfg = get_module_config("synthesizer")
        assert "model" in cfg
        assert "temperature" in cfg

    def test_get_llm_for_module(self, test_db):
        """根据模块名获取 LLM 实例"""
        from app.services.model_config_service import get_llm_for_module
        llm = get_llm_for_module("planner")
        assert llm is not None
        assert hasattr(llm, "ainvoke")

    def test_llm_cache_hit(self, test_db):
        """相同配置应返回缓存的 LLM 实例"""
        from app.services.model_config_service import get_llm_for_module
        llm1 = get_llm_for_module("planner")
        llm2 = get_llm_for_module("planner")
        assert llm1 is llm2

    def test_llm_cache_invalidation(self, test_db):
        """配置更新后缓存应失效"""
        from app.services.model_config_service import get_llm_for_module, update_model_config
        llm1 = get_llm_for_module("planner")
        update_model_config({"planner": {"model": "qwen-max", "temperature": 0.9}})
        llm2 = get_llm_for_module("planner")
        # 新配置应创建新实例（不同 model+temperature）
        assert llm1 is not llm2


class TestModelConfigAPI:
    """测试模型配置 API 端点"""

    @pytest.fixture
    def admin_headers(self, register_user, monkeypatch):
        monkeypatch.setattr("app.auth.ADMIN_USERS", {"config_admin"})
        _, token = register_user("config_admin")
        return {"Authorization": "Bearer " + token}

    @pytest.mark.asyncio
    async def test_get_models_config(self, test_db, client):
        """GET /api/config/models 应返回模型配置和可用模型列表"""
        async with await client() as ac:
            resp = await ac.get("/api/config/models")
        assert resp.status_code == 200
        data = resp.json()
        assert "models" in data
        assert "available_models" in data
        assert "planner" in data["models"]
        assert len(data["available_models"]) > 0

    @pytest.mark.asyncio
    async def test_update_models_config(self, test_db, client, admin_headers):
        """PUT /api/config/models 应更新模型配置"""
        async with await client() as ac:
            resp = await ac.put("/api/config/models", headers=admin_headers, json={
                "models": {
                    "planner": {"model": "deepseek-v3", "temperature": 0.5},
                    "synthesizer": {"model": "qwen-max"},
                }
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["models"]["planner"]["model"] == "deepseek-v3"
        assert data["models"]["planner"]["temperature"] == 0.5

    @pytest.mark.asyncio
    async def test_update_invalid_module_ignored(self, test_db, client, admin_headers):
        """更新不存在的模块应被忽略"""
        async with await client() as ac:
            resp = await ac.put("/api/config/models", headers=admin_headers, json={
                "models": {
                    "nonexistent_module": {"model": "gpt-4o"},
                    "planner": {"model": "glm-5.1"},
                }
            })
        assert resp.status_code == 200
        data = resp.json()
        assert "nonexistent_module" not in data["models"]
