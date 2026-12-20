from hashlib import sha256
from typing import get_args

from app.settings import ROOT
from .errors import ConfigurationError
from .schemas import Agent

DIRECTORY = ROOT / "prompts"


def load(agent: str) -> tuple[str, str]:
    if agent not in get_args(Agent):
        raise ConfigurationError("unknown_prompt")
    parts = []
    try:
        for name in ("shared_system", agent):
            path = DIRECTORY / f"{name}.txt"
            if path.resolve().parent != DIRECTORY.resolve() or path.is_symlink():
                raise ConfigurationError("invalid_prompt_path")
            body = path.read_bytes().decode("utf-8")
            if not body.strip():
                raise ConfigurationError("empty_prompt")
            parts.append(body)
    except (OSError, UnicodeError, RuntimeError):
        raise ConfigurationError("prompt_unavailable") from None
    instructions = "\n\n".join(parts)
    return instructions, sha256(instructions.encode()).hexdigest()
