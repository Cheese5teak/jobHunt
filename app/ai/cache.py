"""Bounded per-service memory cache. Never persist model content."""

from collections import OrderedDict
from hashlib import sha256
import json
import re
from threading import Lock

from pydantic import BaseModel

from .schemas import Request, Task

SENSITIVE = re.compile(r"api[_ -]?key|authorization|password|secret|access[_ -]?token|"
                       r"bearer\s|sk-[\w-]{6,}|private_reason|employment_motivation", re.I)


def serialize(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(task: Task, request: Request) -> str:
    context = task.model_dump(mode="json", exclude={"cacheable", "data"})
    context.update(request.model_dump(mode="json", exclude={"request_id", "instructions"}))
    return sha256(serialize(context).encode()).hexdigest()


class Cache:
    def __init__(self):
        self._items = OrderedDict()
        self._lock = Lock()

    def clear(self):
        with self._lock:
            self._items.clear()

    def discard(self, key: str):
        with self._lock:
            self._items.pop(key, None)

    def get(self, key: str, schema: type[BaseModel]):
        with self._lock:
            entry = self._items.get(key)
            if entry and entry[0] is schema:
                self._items.move_to_end(key)
                return schema.model_validate_json(entry[1], strict=True, extra="forbid")
        return None

    def put(self, key: str, output: BaseModel):
        try:
            payload = output.model_dump_json(by_alias=True)
            type(output).model_validate_json(payload, strict=True, extra="forbid")
        except (ValueError, TypeError):
            return
        if SENSITIVE.search(payload) or len(payload.encode()) > 65536:
            return
        with self._lock:
            self._items[key] = (type(output), payload)
            if len(self._items) > 64:
                self._items.popitem(last=False)
