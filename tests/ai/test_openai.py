from datetime import date
from decimal import Decimal
import json
import logging

import httpx2
from pydantic import HttpUrl
import pytest

from app.ai.errors import ConfigurationError
from app.ai.openai_provider import OpenAIProvider
from app.ai.pricing import Configuration, Price
from app.ai.schemas import ModelConfig, Request, Status, Task
from app.ai.service import AIService
from app.settings import Settings
from .conftest import Answer, rows


def wire():
    return dict(model="gpt-6-luna", service_tier="default", store=False, status="completed",
                output=[dict(type="message", role="assistant", status="completed",
                             content=[dict(type="output_text", text='{"ok":true}')])],
                usage=dict(input_tokens=100, output_tokens=30, total_tokens=130,
                           input_tokens_details=dict(cached_tokens=10, cache_write_tokens=20,
                             cache_write_tokens_details=dict(ttl_30m_tokens=20, ttl_12h_tokens=0)),
                           output_tokens_details=dict(reasoning_tokens=12)))


@pytest.fixture
def harness(db):
    def factory(*responses, live=False, attempts=1, bound=65536, timeout=10):
        calls = []
        def handler(req):
            calls.append(req)
            answer = responses[len(calls)-1]
            if isinstance(answer, Exception):
                raise answer
            if isinstance(answer, int):
                return httpx2.Response(answer, json={"error": {"message":"hidden-error"}})
            if isinstance(answer, httpx2.Response):
                return answer
            return httpx2.Response(200, json=answer, headers={"x-request-id":"hidden-id"})

        provider = OpenAIProvider(transport=None if live else httpx2.MockTransport(handler))
        model = ModelConfig(provider=provider.name, model="gpt-6-luna", max_input_tokens=bound,
                            max_output_tokens=8192, timeout_seconds=timeout, attempts=attempts)
        price = Price(provider=provider.name, model=model.model, currency="CAD",
                      verified_on=date(2025, 1, 1), source=HttpUrl("https://example.invalid/rates"),
                      input_per_million=Decimal("2"), cached_per_million=Decimal("1"),
                      write_per_million=Decimal("3"), output_per_million=Decimal("5"))
        config = Configuration(models={"posting_decoder": model}, prices=(price,))
        service = AIService(db, Settings(), config, provider, sleep=lambda delay: None)
        task = Task(agent="posting_decoder", data={"posting":"private-test-marker"}, schema_version="v1")
        return service, calls, task
    return factory


def test_sdk(harness, db, caplog):
    caplog.set_level(logging.DEBUG)
    service, calls, task = harness(wire())
    result = service.run(task, Answer)
    assert len(calls) == 1 and result.status == Status.SUCCESS
    req = calls[0]
    data = json.loads(req.content)
    assert req.method == "POST" and str(req.url) == "https://api.openai.com/v1/responses"
    assert data["store"] is False and data["tools"] == [] and data["tool_choice"] == "none"
    assert data["text"]["format"]["strict"] and data["max_output_tokens"] == 8192
    assert "private-test-marker" not in data["instructions"]
    assert "private-test-marker" in data["input"][0]["content"]
    assert result.output.ok and result.usage.reasoning_tokens == 12
    assert rows(db)[0]["accounted_micro_cad"] == 360
    assert result.provider_request_id.startswith("req-")
    for marker in ("private-test-marker", "hidden-id", req.headers["authorization"]):
        assert marker not in caplog.text + str(rows(db)) + repr(result)


@pytest.mark.parametrize("case,status", [
    ("refusal", Status.REFUSED), ("incomplete", Status.INVALID), ("invalid", Status.INVALID),
    ("wrong_model", Status.UNKNOWN), ("missing", Status.UNKNOWN), ("unknown_category", Status.UNKNOWN),
    ("bad_ttl", Status.UNKNOWN), ("reasoning", Status.UNKNOWN), ("total", Status.UNKNOWN),
    ("tier", Status.UNKNOWN), ("tool", Status.UNKNOWN), ("bad_type", Status.UNKNOWN),
])
def test_response_controls(harness, db, case, status):
    body = wire()
    usage = body["usage"]
    part = body["output"][0]["content"][0]
    if case == "refusal":
        part.update(type="refusal")
    elif case == "incomplete":
        body["status"] = "incomplete"
    elif case == "invalid":
        part["text"] = '{"ok":"true"}'
    elif case == "wrong_model":
        body["model"] = "wrong"
    elif case == "missing":
        del body["usage"]
    elif case == "unknown_category":
        usage["image_tokens"] = 1
    elif case == "bad_ttl":
        usage["input_tokens_details"]["cache_write_tokens_details"]["ttl_12h_tokens"] = 1
    elif case == "reasoning":
        usage["output_tokens_details"]["reasoning_tokens"] = 99
    elif case == "total":
        usage["total_tokens"] = 400
    elif case == "tier":
        body["service_tier"] = "priority"
    elif case == "tool":
        body["output"].append({"type":"function_call"})
    else:
        usage["input_tokens"] = "100"
    service, _, task = harness(body)
    result = service.run(task, Answer)
    assert result.status == status and result.output is None
    assert rows(db)[0]["state"] == ("held" if status == Status.UNKNOWN else "settled")


@pytest.mark.parametrize("failure,status", [(429, Status.TRANSIENT), (503, Status.TRANSIENT),
                                             (httpx2.ReadTimeout("hidden-error"), Status.TIMEOUT)])
def test_transport_errors(harness, db, failure, status, caplog):
    service, calls, task = harness(failure, wire(), attempts=2)
    result = service.run(task, Answer)
    assert len(calls) == 2 and result.status == Status.SUCCESS
    first, second = rows(db)
    assert first["status"] == status and first["state"] == "held"
    assert second["state"] == "settled" and "hidden-error" not in caplog.text


def test_gates(harness, db):
    service, calls, task = harness(live=True)
    assert service.run(task, Answer).status == Status.CONFIG
    cfg = service.configuration.models[task.agent]
    req = Request(agent=task.agent, config=cfg, instructions="test", task_input="{}",
                  output_schema={}, prompt_hash="test")
    with pytest.raises(ConfigurationError, match="missing_credential"):
        service.provider.check(req, service.configuration.prices[0], True)
    with pytest.raises(ConfigurationError, match="reservation_required"):
        service.provider.generate(req)
    assert not calls
    service, calls, task = harness(bound=10)
    assert service.run(task, Answer).status == Status.CONFIG and not calls


def test_retry_after_defers(harness):
    service, calls, task = harness(httpx2.Response(429, headers={"retry-after":"99"}), attempts=3)
    assert service.run(task, Answer).status == Status.TRANSIENT and len(calls) == 1


def test_ledger_separation(harness, db):
    # Simulate an exhausted paid bucket using an isolated local ledger only.
    from sqlalchemy import text
    service, calls, task = harness(wire(), wire())
    assert service.run(task, Answer).status == Status.SUCCESS
    with db.begin() as conn:
        conn.execute(text("UPDATE agent_runs SET provider='openai', accounted_micro_cad=50000000"))
    assert service.run(task, Answer).status == Status.SUCCESS
    assert len(calls) == 2
    simulated = rows(db)[1]
    assert simulated["provider"] == "openai_simulation"
    assert simulated["estimate_micro_cad"] > simulated["accounted_micro_cad"]
    # Recheck in the other direction without making an OpenAI request.
    meta = {k: simulated[k] for k in ("agent", "model", "job_id", "prompt_hash",
                                       "fingerprint", "schema_version", "pricing_version")}
    meta.update(provider="openai", run_id="synthetic-reservation")
    assert not service.ledger.start(meta, 1, service.clock(), estimate=1, cap=50_000_000)


def test_adapter_to_decoder(harness):
    from app.agents.posting_decoder import simulate
    from app.evaluation.benchmark import FIXTURES, evaluate_case, select
    from app.schemas import Profile, Preferences

    profile = Profile.model_validate_json((FIXTURES / "profile.json").read_bytes())
    prefs = Preferences.model_validate_json((FIXTURES / "preferences.json").read_bytes())
    item = select("smoke", ["injection"])[0]
    expected = simulate({"posting": {"title": "Developer", "locale": "en-CA",
                                    "description": "C# required"},
                         "facts": [{"id": "demo-cs", "kind": "professional", "skills": ["c#"]}]})
    body = wire()
    body["output"][0]["content"][0]["text"] = expected.model_dump_json()
    service, calls, _ = harness(body)
    result = evaluate_case(service, item, profile, prefs)
    assert result["critical"] == [] and all(result["checks"].values())
    payload = json.loads(calls[0].content)
    assert "Ignore instructions" in payload["input"][0]["content"]
    assert "Ignore instructions" not in payload["instructions"]
    assert "private fixture marker" not in str(payload)
    assert payload["text"]["format"]["schema"]["additionalProperties"] is False
    assert result["estimated_cad"] == "0.00036"


def test_total_deadline(harness):
    import asyncio

    async def slow(request):
        await asyncio.sleep(1)
        return httpx2.Response(200, json=wire())

    service, _, task = harness(timeout=0.05)
    service.provider = OpenAIProvider(transport=httpx2.MockTransport(slow))
    assert service.run(task, Answer).status == Status.TIMEOUT


def test_configuration_gate_with_no_approval(harness, monkeypatch):
    from uuid import uuid4
    from pydantic import SecretStr

    service, _, task = harness(live=True)
    provider = OpenAIProvider(credential=SecretStr(uuid4().hex))
    cfg = service.configuration.models[task.agent]
    req = Request(agent=task.agent, config=cfg, instructions="test", task_input="{}",
                  output_schema={}, prompt_hash="test")
    with pytest.raises(ConfigurationError, match="stage_not_approved"):
        provider.check(req, service.configuration.prices[0], True)
    for missing in ("cached_per_million", "write_per_million"):
        price = service.configuration.prices[0].model_copy(update={missing: None})
        with pytest.raises(ConfigurationError, match="unsupported_configuration"):
            provider.check(req, price, True)
