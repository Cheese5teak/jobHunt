"""Responses adapter. Only explicitly authorized synthetic smoke requests can be billed."""

import asyncio
from contextvars import ContextVar
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
import json
import logging
from uuid import uuid4

import httpx2
import openai
from pydantic import HttpUrl, SecretStr, ValidationError

from .cache import serialize
from .errors import ConfigurationError, Deferred, ProviderTimeout, RateLimit, TransientFailure
from .pricing import Price
from .schemas import Contract, ModelConfig, Reply, Request, Usage

MODELS = {"gpt-6-luna", "gpt-6.2-sol"}
SMOKE_MODEL = ModelConfig(provider="openai", model="gpt-6-luna", max_input_tokens=1_050_000,
                          max_output_tokens=4096, timeout_seconds=60, attempts=1)
SMOKE_PRICE = Price(
    provider="openai", model=SMOKE_MODEL.model, currency="USD",
    source=HttpUrl("https://developers.openai.com/api/docs/pricing"), verified_on=date(2026, 12, 20),
    input_per_million=Decimal("0.10"), cached_per_million=Decimal("0.01"),
    write_per_million=Decimal("0.125"), output_per_million=Decimal("0.50"),
    cad_per_usd=Decimal("1.4426"), fx_date=date(2026, 12, 18))
# Reserve the entire context window at Standard long rates, regardless of payload size.
LONG_PRICE = SMOKE_PRICE.model_copy(update=dict(
    input_per_million=Decimal("0.20"), cached_per_million=Decimal("0.02"),
    write_per_million=Decimal("0.25"), output_per_million=Decimal("0.75")))
SMOKE_PRICE_VERSION = sha256((SMOKE_PRICE.version + LONG_PRICE.version).encode()).hexdigest()
SMOKE_VALID_THROUGH = date(2026, 12, 25)
# Hash the complete outgoing JSON, including schema, prompt and projected synthetic facts.
SMOKE_DIGESTS = {
    "66b3f99a0ae1fe39734481e7101edbecc06578f6fbd223bfb745003364e7e32d",  # bilingual
    "b05910d8349ee2960cc58151556e740bac1e74adc883210e4f34218eae5daa4d",  # injection
    "3b70a2f71b9aa9ddd26fab8f80429335385856217bf480d40a4df3eac0eb0103",  # geo
}
_RESERVED = ContextVar("openai_reserved_request", default=None)


def _outside_request(record):
    return _RESERVED.get() is None


# Suppress SDK request diagnostics only within this adapter's dispatch context.
for _name in ("openai._base_client", "openai._client", "httpx2"):
    logging.getLogger(_name).addFilter(_outside_request)


class Writes(Contract):
    ttl_30m_tokens: int
    ttl_12h_tokens: int


class InputDetails(Contract):
    cached_tokens: int
    cache_write_tokens: int
    cache_write_tokens_details: Writes | None = None


class OutputDetails(Contract):
    reasoning_tokens: int


class Meter(Contract):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    input_tokens_details: InputDetails
    output_tokens_details: OutputDetails

    def usage(self):
        details = self.input_tokens_details
        writes = details.cache_write_tokens_details
        if self.total_tokens != self.input_tokens + self.output_tokens:
            raise ValueError("inconsistent_total")
        if writes and (writes.ttl_12h_tokens != 0 or writes.ttl_30m_tokens != details.cache_write_tokens):
            raise ValueError("inconsistent_writes")
        if details.cache_write_tokens and not writes:
            raise ValueError("unknown_write_tier")
        return Usage(input_tokens=self.input_tokens, output_tokens=self.output_tokens,
                     cached_input_tokens=details.cached_tokens,
                     cache_write_tokens=details.cache_write_tokens,
                     reasoning_tokens=self.output_tokens_details.reasoning_tokens)


def payload(request: Request):
    return dict(
        model=request.config.model, instructions=request.instructions.replace("\r\n", "\n"),
        input=[{"role": "user", "content": request.task_input}],
        text={"format": {"type": "json_schema", "name": "posting_decoder",
                         "strict": True, "schema": request.output_schema}},
        max_output_tokens=request.config.max_output_tokens,
        store=False, tools=[], tool_choice="none", background=False, stream=False,
        service_tier="default", prompt_cache_options={"mode": "explicit", "ttl": "30m"},
    )


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate_field")
    return result


def decode(raw, request: Request, provider: str) -> Reply:
    data = json.loads(raw.content, object_pairs_hook=_unique)
    trace = raw.headers.get("x-request-id")
    meta = dict(provider=provider, model=request.config.model,
                provider_request_id="req-" + sha256(trace.encode()).hexdigest()[:24] if trace else None)
    # Never echo an untrusted model identifier or accept unpriced categories.
    if (data.get("model") != request.config.model or data.get("service_tier") != "default"
            or data.get("tool_usage") is not None or data.get("tools") or data.get("error")
            or data.get("store", False) is not False):
        return Reply(**meta)
    try:
        usage = Meter.model_validate(data.get("usage")).usage().model_dump()
    except (ValidationError, ValueError):
        return Reply(**meta)
    items = data.get("output")
    if not isinstance(items, list) or any(
        not isinstance(i, dict) or i.get("type") not in {"message", "reasoning"} for i in items
    ):
        return Reply(**meta)
    messages = [i for i in items if i["type"] == "message"]
    if data.get("status") != "completed" or data.get("incomplete_details") or len(messages) != 1:
        return Reply(**meta, usage=usage, warnings=("incomplete",))
    message = messages[0]
    parts = message.get("content")
    if (message.get("role") != "assistant" or message.get("status") != "completed"
            or not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict)):
        return Reply(**meta, usage=usage, warnings=("incomplete",))
    part = parts[0]
    if part.get("type") == "refusal":
        return Reply(**meta, usage=usage, refused=True)
    value = None
    if part.get("type") == "output_text" and isinstance(part.get("text"), str):
        try:
            value = json.loads(part["text"], object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            pass
    return Reply(**meta, usage=usage, output=value)


class OpenAIProvider:
    def __init__(self, *, transport: httpx2.MockTransport | None = None,
                 credential: SecretStr | None = None, approve_smoke: bool = False):
        if transport is not None and type(transport) is not httpx2.MockTransport:
            raise ConfigurationError("unsupported_transport")
        self._transport = transport
        self._credential = credential
        self._approve_smoke = approve_smoke

    @property
    def billable(self):
        return self._transport is None

    @property
    def name(self):
        return "openai" if self.billable else "openai_simulation"

    def check(self, request: Request, price: Price, enabled: bool):
        cfg = request.config
        if (request.agent != "posting_decoder" or cfg.model not in MODELS
                or cfg.provider != self.name or cfg.max_output_tokens > 16384
                or (not self.billable and cfg.max_input_tokens > 272000) or cfg.max_output_tokens < 16
                or price.cached_per_million is None or price.write_per_million is None):
            raise ConfigurationError("unsupported_configuration")
        if len(serialize(payload(request)).encode()) + 4096 > cfg.max_input_tokens:
            raise ConfigurationError("input_bound")
        if self.billable:
            if not enabled:
                raise ConfigurationError("paid_disabled")
            if not self._credential or not self._credential.get_secret_value().strip():
                raise ConfigurationError("missing_credential")
            if not self._approve_smoke or cfg != SMOKE_MODEL or price != SMOKE_PRICE:
                raise ConfigurationError("stage_not_approved")
            if not price.verified_on <= datetime.now(UTC).date() <= SMOKE_VALID_THROUGH:
                raise ConfigurationError("refresh_rates")
            digest = sha256(serialize(payload(request)).encode()).hexdigest()
            if digest not in SMOKE_DIGESTS:
                raise ConfigurationError("unapproved_payload")
            return digest

    def generate(self, request: Request) -> Reply:
        if _RESERVED.get() != request.request_id:
            raise ConfigurationError("reservation_required")
        try:
            return asyncio.run(self._send(request))
        except (openai.APITimeoutError, TimeoutError):
            raise ProviderTimeout() from None
        except openai.APIConnectionError:
            raise TransientFailure() from None
        except openai.APIStatusError as error:
            if any(k in error.response.headers for k in ("retry-after", "retry-after-ms")):
                raise Deferred() from None
            if error.status_code == 429:
                raise RateLimit() from None
            if error.status_code in (408, 500, 502, 503, 504):
                raise TransientFailure() from None
            raise Deferred() from None

    async def _send(self, request):
        if _RESERVED.get() != request.request_id:
            raise ConfigurationError("reservation_required")
        seconds = request.config.timeout_seconds
        timeout = httpx2.Timeout(seconds, connect=min(5, seconds))
        # No real credential is read or forwarded in transport simulations.
        token = self._credential.get_secret_value() if self.billable else uuid4().hex
        async with asyncio.timeout(seconds):
            async with httpx2.AsyncClient(transport=self._transport, trust_env=False,
                                          follow_redirects=False, timeout=timeout) as http:
                client = openai.AsyncOpenAI(api_key=token, base_url="https://api.openai.com/v1",
                                            http_client=http, max_retries=0, timeout=timeout)
                raw = await client.responses.with_raw_response.create(**payload(request))
                return decode(raw.http_response, request, self.name)
