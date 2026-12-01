from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from travel_agent.tripmind.workflow import LLM, Advice, StructuredOutputError


class StructuredStub:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.messages = []

    def with_structured_output(self, schema, **kwargs):
        self.schema = schema
        return self

    async def ainvoke(self, messages, **kwargs):
        self.messages.append(list(messages))
        value = next(self.outputs)
        if isinstance(value, Exception):
            raise value
        raw = SimpleNamespace(usage_metadata={"input_tokens": 3, "output_tokens": 2},
                              response_metadata={"finish_reason": "tool_calls"})
        if value is None:
            return {"raw": raw, "parsed": None, "parsing_error": None}
        try:
            return {"raw": raw, "parsed": self.schema.model_validate(value), "parsing_error": None}
        except ValidationError as exc:
            return {"raw": raw, "parsed": None, "parsing_error": exc}


def install(monkeypatch, outputs):
    from app.services import model_config_service
    stub = StructuredStub(outputs)
    monkeypatch.setattr(model_config_service, "get_llm_for_module", lambda name: stub)
    return stub


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [
    {"recommendations": ["建议"] * 6},
    {"recommendations": [{"text": "建议"}]},
    {"recommendations": ["建议"], "estimated_max": "0"},
    {"recommendations": []},
    None,
])
async def test_malformed_advice_is_corrected_once_without_changing_cost_input(monkeypatch, invalid):
    stub = install(monkeypatch, [invalid, {"recommendations": ["核实费用"]}])
    llm = LLM()
    payload = {"computed_estimates": {"estimated_max": "680"}}
    result = await llm.ask("budget", Advice, payload)
    assert result.recommendations == ["核实费用"]
    assert llm.calls == 2 and len(llm.metrics) == 2
    assert [m["structured_valid"] for m in llm.metrics] == [False, True]
    assert stub.messages[0][1].content == stub.messages[1][1].content
    assert payload["computed_estimates"]["estimated_max"] == "680"
    assert '"maxItems": 5' in stub.messages[1][-1].content


@pytest.mark.asyncio
async def test_failed_repair_is_bounded_and_all_attempt_usage_is_counted(monkeypatch):
    stub = install(monkeypatch, [None, None])
    llm = LLM()
    with pytest.raises(StructuredOutputError, match="预算.*自动修复"):
        await llm.ask("budget", Advice, {})
    assert llm.calls == len(stub.messages) == 2
    assert sum(item["input_tokens"] for item in llm.metrics) == 6


@pytest.mark.asyncio
async def test_repair_cannot_exceed_total_model_call_limit(monkeypatch):
    stub = install(monkeypatch, [None])
    llm = LLM(); llm.calls = 7
    with pytest.raises(ValueError, match="上限"):
        await llm.ask("budget", Advice, {})
    assert llm.calls == 8 and len(stub.messages) == 1


@pytest.mark.asyncio
async def test_network_failure_is_not_treated_as_schema_failure(monkeypatch):
    stub = install(monkeypatch, [TimeoutError("upstream timeout")])
    with pytest.raises(TimeoutError):
        await LLM().ask("budget", Advice, {})
    assert len(stub.messages) == 1


@pytest.mark.asyncio
async def test_diagnostics_do_not_log_model_values_or_raw_exception(monkeypatch, caplog):
    install(monkeypatch, [{"recommendations": ["secret-private-model-output"] * 6},
                          {"recommendations": ["核实费用"]}])
    await LLM().ask("budget", Advice, {})
    assert "too_long" in caplog.text
    assert "secret-private-model-output" not in caplog.text
