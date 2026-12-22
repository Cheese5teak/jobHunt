class AIError(Exception):
    """Only fixed error categories may cross the orchestration boundary."""


class ConfigurationError(AIError):
    pass


class LedgerError(AIError):
    pass


class TransientFailure(AIError):
    pass


class Deferred(AIError):
    """Do not schedule another attempt in this run."""


class RateLimit(TransientFailure):
    pass


class ProviderTimeout(TransientFailure):
    pass


class Refusal(AIError):
    pass
