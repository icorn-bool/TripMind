"""
创建管理员账号

用法：python scripts/create_admin.py
"""
import sys
from pathlib import Path

_PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT))

import os
os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ.setdefault("JWT_SECRET", "dev-secret")

from app.database import get_db
from app.auth import hash_password


def main():
    username = "admin"
    password = "123456"

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        print(f"管理员账号 '{username}' 已存在 (id={existing[0]})")
        db.close()
        return

    pw_hash = hash_password(password)
    cur = db.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        (username, pw_hash),
    )
    db.commit()
    print(f"管理员账号创建成功！")
    print(f"  用户名: {username}")
    print(f"  密码: {password}")
    print(f"  用户ID: {cur.lastrowid}")
    db.close()


if __name__ == "__main__":
    main()
