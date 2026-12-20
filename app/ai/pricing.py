"""All persisted monetary values are integer millionths of one Canadian dollar."""

from datetime import date
from decimal import Decimal, ROUND_CEILING, localcontext
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, HttpUrl, model_validator

from .errors import ConfigurationError
from .schemas import Agent, Contract, Identifier, ModelConfig, Usage

Rate = Annotated[Decimal, Field(gt=0, le=10000, decimal_places=10)]
MICRO = 1_000_000


class Price(Contract):
    provider: Identifier
    model: Identifier
    currency: Literal["CAD", "USD"]
    input_per_million: Rate
    output_per_million: Rate
    cached_per_million: Rate | None = None
    write_per_million: Rate | None = None
    verified_on: date
    source: HttpUrl
    cad_per_usd: Rate | None = Field(default=None, le=10)
    fx_date: date | None = None

    @model_validator(mode="after")
    def check_rates(self):
        if self.currency == "USD" and (not self.cad_per_usd or not self.fx_date):
            raise ValueError("Missing conversion rate or date")
        if self.currency == "CAD" and (self.cad_per_usd or self.fx_date):
            raise ValueError("Unexpected currency conversion")
        if self.cached_per_million and self.cached_per_million > self.input_per_million:
            raise ValueError("Cached rate exceeds ordinary rate")
        if self.source.scheme != "https" or self.source.username or self.source.password or self.source.query:
            raise ValueError("Expected a public pricing reference")
        return self

    @property
    def version(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()

    def micro_cad(self, usage: Usage) -> int:
        cached = usage.cached_input_tokens or 0
        writes = usage.cache_write_tokens or 0
        if (writes and not self.write_per_million) or (
            self.write_per_million and usage.cache_write_tokens is None
        ):
            raise ConfigurationError("unknown_cache_write_cost")
        with localcontext() as ctx:
            ctx.prec = 50
            total = ((usage.input_tokens - cached - writes) * self.input_per_million
                     + writes * (self.write_per_million or 0)
                     + cached * (self.cached_per_million or self.input_per_million)
                     + usage.output_tokens * self.output_per_million)
            return int((total * (self.cad_per_usd or 1)).to_integral_value(rounding=ROUND_CEILING))


class Configuration(Contract):
    models: dict[Agent, ModelConfig]
    prices: tuple[Price, ...]

    def price_for(self, model: ModelConfig, today: date) -> Price:
        matches = [p for p in self.prices if (p.provider, p.model) == (model.provider, model.model)]
        if len(matches) != 1:
            raise ConfigurationError("missing_or_ambiguous_price")
        price = matches[0]
        if price.verified_on > today or (price.fx_date and price.fx_date > today):
            raise ConfigurationError("future_rate")
        return price
