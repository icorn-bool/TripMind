from datetime import datetime, timezone
import hashlib
from pathlib import Path

CITIES = ["北京", "上海", "杭州", "成都", "西安", "三亚", "苏州", "丽江", "重庆", "桂林", "厦门", "张家界", "九寨沟", "大理", "黄山", "拉萨", "哈尔滨", "青岛", "广州", "南京", "深圳", "长沙", "武汉", "天津", "昆明"]


SOURCE_REVISION = "73240af9e768f923aecb0c710d118d7333c0cb6a"


def metadata_for(source, chunk_id, origin="bundled"):
    from urllib.parse import quote
    filename = Path(source).name
    collected = datetime.now(timezone.utc).isoformat() if origin == "upload" else "unknown"
    source_url = ("https://github.com/a805026135/travel-planning-agent/blob/" + SOURCE_REVISION
                  + "/aggentic_RAG/data/travel_docs/" + quote(filename)) if origin == "bundled" else ""
    return {"city": next((city for city in CITIES if city in filename), "unknown"), "title": filename,
            "attraction": filename.rsplit(".", 1)[0], "document_id": hashlib.sha256(filename.encode()).hexdigest(),
            "chunk_id": str(chunk_id), "source_id": "guide:"+hashlib.sha256(str(chunk_id).encode()).hexdigest()[:24],
            "source_url": source_url, "source_origin": origin, "knowledge_type": "travel_guide",
            "collected_at": collected, "published_at": "unknown", "publication_epoch": 0,
            "indexed_at": datetime.now(timezone.utc).isoformat(), "freshness": "publication_date_unverified"}
