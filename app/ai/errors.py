class AIError(Exception):
    """Only fixed error categories may cross the orchestration boundary."""


class ConfigurationError(AIError):
    pass


class LedgerError(AIError):
    pass


class TransientFailure(AIError):
    pass


class RateLimit(TransientFailure):
    pass


class ProviderTimeout(TransientFailure):
    pass


class Refusal(AIError):
    pass
