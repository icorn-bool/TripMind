"""
测试：模糊意图匹配 — search_similar_session + 正则检测
"""
import json
import pytest
from app.database import get_db


def _insert_user(username):
    db = get_db()
    cur = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (username, "h"))
    db.commit()
    uid = cur.lastrowid
    db.close()
    return uid


def _insert_session(uid, title, messages=None):
    db = get_db()
    cur = db.execute("INSERT INTO sessions (user_id, title) VALUES (?, ?)", (uid, title))
    sid = cur.lastrowid
    if messages:
        for role, content, meta in messages:
            db.execute(
                "INSERT INTO session_messages (session_id, role, content, meta) VALUES (?, ?, ?, ?)",
                (sid, role, content, meta),
            )
    db.commit()
    db.close()
    return sid


class TestSearchSimilarSession:

    def test_search_by_title(self, test_db):
        from app.services.profile_service import search_similar_session
        uid = _insert_user("fs1")
        _insert_session(uid, "成都 规划")
        result = search_similar_session(uid, "成都")
        assert result is not None and "成都" in result["title"]

    def test_search_by_message_content(self, test_db):
        from app.services.profile_service import search_similar_session
        uid = _insert_user("fs2")
        _insert_session(uid, "旅行规划", [("user", "帮我规划去成都的旅行", None)])
        assert search_similar_session(uid, "成都") is not None

    def test_search_by_meta(self, test_db):
        from app.services.profile_service import search_similar_session
        uid = _insert_user("fs3")
        meta = json.dumps({"destination": "成都", "budget": 3000}, ensure_ascii=False)
        _insert_session(uid, "规划", [("user", "去成都", meta)])
        assert search_similar_session(uid, "成都") is not None

    def test_search_no_match(self, test_db):
        from app.services.profile_service import search_similar_session
        uid = _insert_user("fs4")
        assert search_similar_session(uid, "月球") is None


class TestFuzzyIntentPatterns:

    def test_match_he_shangci_qu_chengdu(self):
        import re
        assert re.search(r'和上次(去|到)(\S+?)(一样|相同|类似|差不多)', "和上次去成都一样").group(2) == "成都"

    def test_match_he_zhiqian_qu(self):
        import re
        assert re.search(r'和之前(去|到)(\S+?)(一样|相同|类似|差不多)', "和之前去杭州类似").group(2) == "杭州"

    def test_match_xiang_shangci(self):
        import re
        assert re.search(r'像上次(去|到)?(\S+?)(一样|那样)', "像上次去西安那样").group(2) == "西安"

    def test_match_cankao_shangci(self):
        import re
        assert re.search(r'参考上次(去|到)?(\S+)', "参考上次去三亚").group(2) == "三亚"

    def test_no_match_normal_query(self):
        import re
        patterns = [
            r'和上次(去|到)(\S+?)(一样|相同|类似|差不多)',
            r'和之前(去|到)(\S+?)(一样|相同|类似|差不多)',
            r'像上次(去|到)?(\S+?)(一样|那样)',
            r'参考上次(去|到)?(\S+)',
        ]
        assert not any(re.search(p, "帮我规划去苏州的旅行") for p in patterns)
