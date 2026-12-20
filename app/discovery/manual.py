import json
from pathlib import Path


class FileFailure(Exception):
    pass


def read(path: Path, limit: int) -> str:
    if path.drive.startswith("\\\\") or not path.is_file():
        raise FileFailure("invalid_file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise FileFailure("file_limit")
    try:
        return data.decode("utf-8-sig")
    except UnicodeError:
        raise FileFailure("invalid_encoding") from None


def parse(text: str):
    def invalid_number(_):
        raise ValueError

    try:
        return json.loads(text, parse_constant=invalid_number)
    except (ValueError, RecursionError):
        raise FileFailure("invalid_json") from None


def load(path: Path, metadata: Path | None, max_bytes: int, max_records: int) -> list:
    body = read(path, max_bytes)
    if metadata is not None:
        fields = parse(read(metadata, max_bytes))
        if not isinstance(fields, dict) or "description" in fields:
            raise FileFailure("invalid_metadata")
        return [dict(fields, description=body)]
    records = parse(body)
    if isinstance(records, dict):
        return [records]
    if not isinstance(records, list):
        raise FileFailure("invalid_document")
    if len(records) > max_records:
        raise FileFailure("record_limit")
    return records
