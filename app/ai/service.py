"""Single entry point for reserved model execution. No application state transitions."""

from datetime import UTC, datetime
import time
from uuid import uuid4

from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine

from app.settings import Settings
from . import prompts
from .budget import cad, operational_cap, upper_bound, utc
from .cache import Cache, SENSITIVE, fingerprint, serialize
from .errors import ConfigurationError, Deferred, LedgerError, ProviderTimeout, RateLimit, Refusal, TransientFailure
from .pricing import Configuration
from .provider import Provider
from .openai_provider import LONG_PRICE, SMOKE_PRICE_VERSION, OpenAIProvider, _RESERVED
from .repository import Ledger
from .schemas import Reply, Request, Result, Status, Task, Usage


def now():
    return datetime.now(UTC)


def validate(reply: Reply, request: Request, schema: type[BaseModel]):
    config = request.config
    if (reply.provider, reply.model) != (config.provider, config.model):
        return Status.UNKNOWN, None, None, "unexpected_model"
    try:
        usage = Usage.model_validate(reply.usage)
    except ValidationError:
        if reply.refused:
            return Status.REFUSED, None, None, "refusal"
        return Status.UNKNOWN, None, None, "invalid_or_missing_usage"
    if usage.input_tokens > config.max_input_tokens or usage.output_tokens > config.max_output_tokens:
        return Status.UNKNOWN, None, usage, "token_overrun"
    if reply.refused:
        return Status.REFUSED, None, usage, "refusal"
    if reply.warnings or not isinstance(reply.output, dict):
        return Status.INVALID, None, usage, "incomplete_output"
    try:
        value = schema.model_validate_json(serialize(reply.output), strict=True, extra="forbid")
    except (ValueError, TypeError, RecursionError):
        return Status.INVALID, None, usage, "invalid_output"
    return Status.SUCCESS, value, usage, None


class AIService:
    def __init__(self, engine: Engine, settings: Settings, configuration: Configuration,
                 provider: Provider, *, clock=now, monotonic=time.monotonic, sleep=time.sleep):
        self.ledger = Ledger(engine)
        self.cap = operational_cap(settings)
        self.smoke_enabled = settings.enable_openai_smoke
        self.configuration = configuration
        self.provider = provider
        self.clock, self.monotonic, self.sleep = clock, monotonic, sleep
        self.cache = Cache()

    def run(self, task: Task, schema: type[BaseModel], *, bypass_cache=False) -> Result:
        run_id = uuid4()
        started = self.monotonic()
        config = self.configuration.models.get(task.agent)
        meta = dict(run_id=str(run_id), agent=task.agent, job_id=task.job_id,
                    schema_version=task.schema_version, provider=config.provider if config else None,
                    model=config.model if config else None, prompt_hash=None,
                    fingerprint=None, pricing_version=None)
        pending = False
        spent = 0
        calls = 0

        def result(status, *, output=None, usage=None, reply=None, hit=False):
            return Result(run_id=run_id, status=status, attempts=calls, output=output,
                          provider=reply.provider if reply else meta["provider"],
                          model=reply.model if reply else meta["model"],
                          provider_request_id=reply.provider_request_id if reply else None,
                          warnings=reply.warnings if reply else (), cache_hit=hit,
                          duration_ms=max(0, int((self.monotonic() - started) * 1000)),
                          usage=usage, accounted_cad=None if pending else cad(spent),
                          reconciliation_required=pending)

        stamp = utc(self.clock())
        try:
            is_openai = type(self.provider) is OpenAIProvider
            if (not config or self.provider.name != config.provider
                    or (not is_openai and (self.provider.billable or config.provider != "mock"))):
                raise ConfigurationError("disabled_provider")
            if not isinstance(schema, type) or not issubclass(schema, BaseModel):
                raise ConfigurationError("invalid_schema")
            instructions, meta["prompt_hash"] = prompts.load(task.agent)
            price = self.configuration.price_for(config, stamp.date())
            meta["pricing_version"] = price.version
            request = Request(agent=task.agent, config=config, instructions=instructions,
                              prompt_hash=meta["prompt_hash"], output_schema=schema.model_json_schema(),
                              task_input=serialize(dict(data=task.data, locale=task.locale,
                                                        fact_ids=task.fact_ids)))
            key = fingerprint(task, request)
            if is_openai:
                digest = self.provider.check(request, price, self.smoke_enabled)
                if self.provider.billable:
                    if task.job_id is not None:
                        raise ConfigurationError("synthetic_only")
                    meta["schema_version"] = "benchmark.smoke.v1"
                    meta["pricing_version"] = SMOKE_PRICE_VERSION
                    key = digest
            meta["fingerprint"] = key
            cacheable = task.cacheable and not SENSITIVE.search(request.task_input)
            if bypass_cache:
                self.cache.discard(key)
            elif cacheable:
                cached = self.cache.get(key, schema)
                if cached is not None:
                    self.ledger.start(meta, 0, stamp, terminal=Status.SUCCESS)
                    return result(Status.SUCCESS, output=cached, hit=True,
                                  usage=Usage(input_tokens=0, output_tokens=0))
        except (ConfigurationError, ValueError, TypeError, RecursionError):
            self.ledger.start(meta, 0, stamp, terminal=Status.CONFIG)
            return result(Status.CONFIG)

        paid = self.provider.billable
        estimate = upper_bound(config, LONG_PRICE if paid else price)
        for attempt in range(1, config.attempts + 1):
            if not self.ledger.start(meta, attempt, utc(self.clock()), estimate=estimate, cap=self.cap):
                return result(Status.BUDGET)
            calls += 1
            reply = output = usage = None
            retry = False
            before = self.monotonic()
            try:
                token = _RESERVED.set(request.request_id) if is_openai else None
                try:
                    reply = Reply.model_validate(self.provider.generate(request.model_copy(deep=True)))
                finally:
                    if token is not None:
                        _RESERVED.reset(token)
                status, output, usage, category = validate(reply, request, schema)
                if self.monotonic() - before > config.timeout_seconds:
                    status, output, category = Status.TIMEOUT, None, "deadline"
            except Deferred:
                status, category = Status.TRANSIENT, "deferred"
            except Refusal:
                status, category = Status.REFUSED, "refusal"
            except (ProviderTimeout, TimeoutError):
                status, category, retry = Status.TIMEOUT, "timeout", True
            except TransientFailure as exc:
                status, retry = Status.TRANSIENT, True
                category = "rate_limit" if isinstance(exc, RateLimit) else "transient"
            except Exception:
                # Never expose provider exceptions, validation inputs or response bodies.
                status, category = Status.UNKNOWN, "unrecognized_response"

            try:
                rate = LONG_PRICE if paid and usage and usage.input_tokens > 272_000 else price
                cost = rate.micro_cad(usage) if usage else None
            except ConfigurationError:
                cost = output = None
                status, category = Status.UNKNOWN, "unknown_cache_write_cost"
            if cost is None or status == Status.UNKNOWN:
                pending = True
            if cost is not None:
                spent += cost
            try:
                self.ledger.finish(str(run_id), attempt, utc(self.clock()), status, usage, cost, category)
            except LedgerError:
                pending = True
                return result(Status.UNKNOWN)
            if retry and attempt < config.attempts:
                self.sleep(2 ** (attempt - 1))
                continue
            if status == Status.SUCCESS and cacheable and not pending:
                self.cache.put(key, output)
            return result(status, output=output, usage=usage, reply=reply)
        raise ConfigurationError("invalid_attempt_count")
