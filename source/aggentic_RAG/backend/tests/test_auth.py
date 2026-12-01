"""
单元测试：用户认证模块

设计思路：
- 测试注册、登录、JWT 生成与验证的完整流程
- 测试边界情况：重复用户名、错误密码、不存在的用户、过期 Token
- 使用内存 SQLite 数据库（由 conftest.py 的 test_db fixture 提供）
"""
import pytest
from app.auth import hash_password, verify_password, create_token, decode_token


class TestPasswordHashing:
    """密码哈希与验证"""

    def test_hash_and_verify_success(self):
        pw = "mypassword123"
        hashed = hash_password(pw)
        assert verify_password(pw, hashed) is True

    def test_wrong_password_fails(self):
        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_hash_format_is_pbkdf2(self):
        hashed = hash_password("test")
        parts = hashed.split(":")
        assert parts[0] == "pbkdf2"
        assert len(parts) == 3  # algorithm:salt:hash

    def test_different_passwords_different_hashes(self):
        h1 = hash_password("password1")
        h2 = hash_password("password2")
        assert h1 != h2

    def test_same_password_different_salts(self):
        h1 = hash_password("same_password")
        h2 = hash_password("same_password")
        assert h1 != h2  # 不同 salt 产生不同哈希


class TestJWTTokens:
    """JWT Token 生成与验证"""

    def test_create_and_decode_token(self):
        token = create_token(user_id=42, username="alice")
        payload = decode_token(token)
        assert payload is not None
        assert payload["user_id"] == 42
        assert payload["username"] == "alice"

    def test_token_contains_expiration(self):
        token = create_token(user_id=1, username="test")
        payload = decode_token(token)
        assert "exp" in payload
        assert "iat" in payload

    def test_invalid_token_returns_none(self):
        payload = decode_token("invalid.token.string")
        assert payload is None

    def test_empty_token_returns_none(self):
        payload = decode_token("")
        assert payload is None


class TestRegistration:
    """用户注册 API"""

    @pytest.mark.asyncio
    async def test_register_success(self, client, test_db):
        async with await client() as c:
            resp = await c.post("/api/auth/register", json={
                "username": "newuser",
                "password": "password123",
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "token" in data
        assert data["username"] == "newuser"

    @pytest.mark.asyncio
    async def test_register_duplicate_username(self, client, register_user):
        register_user("existing_user", "pass123")
        async with await client() as c:
            resp = await c.post("/api/auth/register", json={
                "username": "existing_user",
                "password": "another_pass",
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False
        assert "已存在" in data["message"]

    @pytest.mark.asyncio
    async def test_register_short_password(self, client):
        async with await client() as c:
            resp = await c.post("/api/auth/register", json={
                "username": "user1",
                "password": "ab",  # min_length=4
            })
        assert resp.status_code == 422  # Pydantic validation error


class TestLogin:
    """用户登录 API"""

    @pytest.mark.asyncio
    async def test_login_success(self, client, register_user):
        register_user("loginuser", "correct_pass")
        async with await client() as c:
            resp = await c.post("/api/auth/login", json={
                "username": "loginuser",
                "password": "correct_pass",
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "token" in data

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client, register_user):
        register_user("loginuser2", "correct_pass")
        async with await client() as c:
            resp = await c.post("/api/auth/login", json={
                "username": "loginuser2",
                "password": "wrong_pass",
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False
        assert "密码" in data["message"]

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client):
        async with await client() as c:
            resp = await c.post("/api/auth/login", json={
                "username": "ghost_user",
                "password": "whatever",
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False
        assert "不存在" in data["message"]


class TestGetCurrentUser:
    """获取当前用户信息"""

    @pytest.mark.asyncio
    async def test_get_me_authenticated(self, client, register_user):
        _, token = register_user("me_user", "pass123")
        async with await client() as c:
            resp = await c.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "me_user"

    @pytest.mark.asyncio
    async def test_get_me_no_token(self, client):
        async with await client() as c:
            resp = await c.get("/api/auth/me")
        assert resp.status_code == 401  # /me requires authentication.
