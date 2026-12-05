"""Strict, dependency-free schema parsing from JSON-compatible data to dataclasses.

Rules enforced:

* every required field is present, and no unknown fields are allowed
* types match the annotations (str, int, bool, enums, tuples, dicts, nested
  dataclasses and optionals); ``bool`` is never accepted as ``int``
* strings must be non-empty (whitespace-only is rejected)

Errors are collected rather than raised one at a time, so a single run reports
every problem in a file.
"""

from __future__ import annotations

import dataclasses
import types
import typing
from enum import Enum
from functools import lru_cache
from typing import Any, TypeVar, Union

T = TypeVar("T")


class SchemaError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@lru_cache(maxsize=None)
def _hints(cls: type) -> dict[str, Any]:
    return typing.get_type_hints(cls)


def parse(cls: type[T], data: Any, path: str = "$") -> T:
    """Parse ``data`` into ``cls``; raise :class:`SchemaError` listing all problems."""
    errors: list[str] = []
    result = _parse_value(cls, data, path, errors)
    if errors:
        raise SchemaError(errors)
    return result


def _parse_value(tp: Any, value: Any, path: str, errors: list[str]) -> Any:
    origin = typing.get_origin(tp)

    if tp is Any:
        return value

    if origin is Union or origin is types.UnionType:
        args = typing.get_args(tp)
        if value is None:
            if type(None) in args:
                return None
            errors.append(f"{path}: must not be null")
            return None
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) != 1:  # pragma: no cover - not used by our models
            errors.append(f"{path}: unsupported union {tp}")
            return None
        return _parse_value(non_none[0], value, path, errors)

    if value is None:
        errors.append(f"{path}: must not be null")
        return None

    if origin is tuple:
        if not isinstance(value, list):
            errors.append(f"{path}: expected list, got {type(value).__name__}")
            return None
        (elem_tp, _ellipsis) = typing.get_args(tp)
        return tuple(
            _parse_value(elem_tp, v, f"{path}[{i}]", errors) for i, v in enumerate(value)
        )

    if origin is dict:
        if not isinstance(value, dict):
            errors.append(f"{path}: expected object, got {type(value).__name__}")
            return None
        key_tp, val_tp = typing.get_args(tp)
        return {
            _parse_value(key_tp, k, f"{path}<key>", errors): _parse_value(
                val_tp, v, f"{path}.{k}", errors
            )
            for k, v in value.items()
        }

    if dataclasses.is_dataclass(tp):
        return _parse_dataclass(tp, value, path, errors)

    if isinstance(tp, type) and issubclass(tp, Enum):
        try:
            return tp(value)
        except ValueError:
            allowed = ", ".join(repr(m.value) for m in tp)
            errors.append(f"{path}: {value!r} is not one of {allowed}")
            return None

    if tp is bool:
        if not isinstance(value, bool):
            errors.append(f"{path}: expected bool, got {type(value).__name__}")
        return value

    if tp is int:
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(f"{path}: expected int, got {type(value).__name__}")
        return value

    if tp is str:
        if not isinstance(value, str):
            errors.append(f"{path}: expected string, got {type(value).__name__}")
        elif not value.strip():
            errors.append(f"{path}: must be a non-empty string")
        return value

    errors.append(f"{path}: unsupported annotation {tp!r}")  # pragma: no cover
    return None


def _parse_dataclass(cls: type, value: Any, path: str, errors: list[str]) -> Any:
    if not isinstance(value, dict):
        errors.append(f"{path}: expected object for {cls.__name__}, got {type(value).__name__}")
        return None

    hints = _hints(cls)
    known = {f.name: f for f in dataclasses.fields(cls)}
    before = len(errors)

    for key in value:
        if key not in known:
            errors.append(f"{path}: unknown field '{key}' for {cls.__name__}")

    kwargs: dict[str, Any] = {}
    for name, f in known.items():
        if name not in value:
            required = (
                f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
            )
            if required:
                errors.append(f"{path}: missing required field '{name}' for {cls.__name__}")
            continue
        kwargs[name] = _parse_value(hints[name], value[name], f"{path}.{name}", errors)

    if len(errors) > before:
        return None
    return cls(**kwargs)
