from datetime import datetime, UTC
from decimal import Decimal

from .errors import ConfigurationError
from .pricing import MICRO, Price
from .schemas import ModelConfig, Usage
from app.settings import Settings


def operational_cap(settings: Settings) -> int:
    return min(50, settings.monthly_budget_cad, settings.monthly_hard_limit_cad) * MICRO


def upper_bound(model: ModelConfig, price: Price) -> int:
    # The simulator has explicit usage bounds. A future adapter must verify
    # its entire serialized request fits the input bound before dispatch.
    writes = model.max_input_tokens if (price.write_per_million or 0) > price.input_per_million else 0
    return price.micro_cad(Usage(input_tokens=model.max_input_tokens, cache_write_tokens=writes,
                                 output_tokens=model.max_output_tokens))


def cad(micro: int) -> Decimal:
    return Decimal(micro) / MICRO


def utc(stamp: datetime) -> datetime:
    if stamp.tzinfo is None:
        raise ConfigurationError("timezone_required")
    return stamp.astimezone(UTC)
