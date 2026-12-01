from types import SimpleNamespace
from langchain_core.documents import Document
import pytest
from travel_agent.tripmind.providers import Providers
from travel_agent.tripmind.rag_metadata import metadata_for


@pytest.mark.asyncio
async def test_low_relevance_and_ambiguous_city_do_not_become_evidence(monkeypatch):
    from travel_agent.tools import rag_tool
    def search(query, k, filter):
        return [(Document(page_content="不相关内容", metadata={"source": "无关.md"}), 1.3)]
    monkeypatch.setattr(rag_tool, "get_rag_instance", lambda: SimpleNamespace(vector_store=SimpleNamespace(similarity_search_with_score=search)))
    provider = Providers(SimpleNamespace())
    assert await provider.knowledge("杭州", query="量子纠错") == []
    assert await provider.knowledge("", query="那里有什么") == []


@pytest.mark.asyncio
async def test_freshness_filters_publication_not_index_time(monkeypatch):
    from travel_agent.tools import rag_tool
    def search(query, k, filter):
        assert filter["$and"][1] == {"knowledge_type": "travel_guide"}
        assert filter["$and"][2]["publication_epoch"]["$gte"] > 0
        return []
    monkeypatch.setattr(rag_tool, "get_rag_instance", lambda: SimpleNamespace(vector_store=SimpleNamespace(similarity_search_with_score=search)))
    assert await Providers(SimpleNamespace()).knowledge("杭州", max_age_days=7) == []
    with pytest.raises(ValueError):
        await Providers(SimpleNamespace()).knowledge("杭州", max_age_days=-1)


def test_metadata_never_invents_publication_dates_or_upload_urls():
    bundled = metadata_for("03_杭州西湖攻略.md", "stable-chunk")
    upload = metadata_for("杭州私人笔记.md", "other-chunk", origin="upload")
    assert bundled["published_at"] == "unknown" and bundled["publication_epoch"] == 0
    assert bundled["collected_at"] == "unknown" and "github.com" in bundled["source_url"]
    assert upload["source_url"] == "" and upload["source_origin"] == "upload"
    assert upload["collected_at"] != "unknown"
    assert metadata_for("03_杭州西湖攻略.md", "another-chunk")["document_id"] == bundled["document_id"]
