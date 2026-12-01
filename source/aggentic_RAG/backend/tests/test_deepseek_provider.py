"""Exercise actual LangChain/OpenAI serialization without outbound requests."""
import json
import httpx
import pytest


@pytest.fixture
def deepseek(monkeypatch):
    from travel_agent.config import settings
    from app.services import model_config_service as service
    for key, value in {"LLM_PROVIDER": "deepseek", "LLM_API_KEY": "unit-test-deepseek-key",
                       "LLM_BASE_URL": "https://api.deepseek.com", "LLM_DEFAULT_MODEL": "deepseek-flash",
                       "LLM_ANALYSIS_MODEL": "deepseek-v4-pro"}.items():
        monkeypatch.setattr(settings, key, value)
    service._llm_cache.clear()
    yield service, settings
    service._llm_cache.clear()


def test_deepseek_request_and_structured_response(deepseek, monkeypatch):
    service, _ = deepseek
    import langchain_openai
    real_class = langchain_openai.ChatOpenAI
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append((request.url, body))
        message = {"role": "assistant", "content": "OK"}
        if body.get("tools"):
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": "call_1", "type": "function", "function": {
                    "name": "TravelPlanExtraction", "arguments": json.dumps({"destination": "杭州", "travel_days": 3})}}]}
        return httpx.Response(200, json={"id": "chat-test", "object": "chat.completion", "created": 1,
                                       "model": body["model"], "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                                       "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}})

    transport = httpx.MockTransport(respond)
    def construct(**kwargs):
        return real_class(**kwargs, http_client=httpx.Client(transport=transport))
    monkeypatch.setattr(langchain_openai, "ChatOpenAI", construct)
    llm = service.get_llm_for_module("planner")
    assert llm.invoke("Reply OK").content == "OK"
    from travel_agent.graph.nodes import TravelPlanExtraction
    parsed = llm.with_structured_output(TravelPlanExtraction, method="function_calling").invoke("Plan Hangzhou")
    assert parsed.destination == "杭州" and parsed.travel_days == 3
    assert all(str(url) == "https://api.deepseek.com/chat/completions" for url, _ in requests)
    assert all(body["model"] == "deepseek-flash" for _, body in requests)
    assert all(body["thinking"] == {"type": "disabled"} for _, body in requests)
    assert "tools" in requests[-1][1]
    assert service.get_module_config("deep_strategy")["model"] == "deepseek-v4-pro"


def test_missing_deepseek_key_does_not_fall_back_to_other_provider(deepseek, monkeypatch):
    service, settings = deepseek
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    with pytest.raises(ValueError, match="deepseek API key is missing"):
        service.get_llm_for_module("planner")


def test_module_clients_keep_separate_cost_attribution(deepseek):
    service, _ = deepseek
    planner = service.get_llm_for_module("planner")
    synthesis = service.get_llm_for_module("synthesizer")
    assert planner is service.get_llm_for_module("planner")
    assert planner is not synthesis
    assert planner.callbacks[0].module == "planner"
    assert synthesis.callbacks[0].module == "synthesizer"


def test_explicit_model_choice_is_preserved(deepseek):
    service, _ = deepseek
    service.update_model_config({"planner": {"model": "custom-deepseek-model"}})
    assert service.get_module_config("planner")["model"] == "custom-deepseek-model"
