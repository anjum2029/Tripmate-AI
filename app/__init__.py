"""TripMate AI application package."""

from __future__ import annotations

import pickle
import sys
import types
from typing import Any, Callable, Optional


def _ensure_ormsgpack_available() -> None:
    """Provide a pure-Python ormsgpack shim if the native DLL is blocked by OS policy."""
    try:
        import ormsgpack  # noqa: F401
        return
    except (ImportError, OSError):
        pass

    mod = types.ModuleType("ormsgpack")

    class MsgpackDecodeError(ValueError):
        pass

    class MsgpackEncodeError(TypeError):
        pass

    class Ext:
        def __init__(self, tag: int, data: bytes) -> None:
            self.tag = tag
            self.data = data

    class Fragment:
        def __init__(self, data: bytes) -> None:
            self.data = data

    def _normalize(obj: Any, default: Optional[Callable[[Any], Any]]) -> Any:
        if obj is None or isinstance(obj, (bool, int, float, str, bytes)):
            return obj
        if isinstance(obj, Ext):
            return obj
        if isinstance(obj, (list, tuple)):
            return [_normalize(x, default) for x in obj]
        if isinstance(obj, dict):
            return {_normalize(k, default): _normalize(v, default) for k, v in obj.items()}
        if default is not None:
            return _normalize(default(obj), default)
        return obj

    def packb(obj: Any, default: Optional[Callable[[Any], Any]] = None, option: int = 0) -> bytes:
        try:
            normalized = _normalize(obj, default)
            return pickle.dumps(normalized, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception as exc:
            raise MsgpackEncodeError(str(exc)) from exc

    def unpackb(data: bytes, ext_hook: Optional[Callable[[int, bytes], Any]] = None, option: int = 0) -> Any:
        try:
            obj = pickle.loads(data)
        except Exception as exc:
            raise MsgpackDecodeError(str(exc)) from exc

        def _restore(val: Any) -> Any:
            if isinstance(val, Ext) and ext_hook is not None:
                return ext_hook(val.tag, val.data)
            if isinstance(val, list):
                return [_restore(x) for x in val]
            if isinstance(val, dict):
                return {_restore(k): _restore(v) for k, v in val.items()}
            return val

        return _restore(obj)

    for idx, name in enumerate(
        (
            "OPT_DATETIME_AS_TIMESTAMP_EXT",
            "OPT_NAIVE_UTC",
            "OPT_NON_STR_KEYS",
            "OPT_OMIT_MICROSECONDS",
            "OPT_PASSTHROUGH_BIG_INT",
            "OPT_PASSTHROUGH_DATACLASS",
            "OPT_PASSTHROUGH_DATETIME",
            "OPT_PASSTHROUGH_ENUM",
            "OPT_PASSTHROUGH_SUBCLASS",
            "OPT_PASSTHROUGH_TUPLE",
            "OPT_PASSTHROUGH_UUID",
            "OPT_REPLACE_SURROGATES",
            "OPT_SERIALIZE_NUMPY",
            "OPT_SERIALIZE_PYDANTIC",
            "OPT_SORT_KEYS",
            "OPT_UTC_Z",
        )
    ):
        setattr(mod, name, 1 << idx)

    mod.__version__ = "0.0.0-pyshim"
    mod.Ext = Ext
    mod.Fragment = Fragment
    mod.MsgpackDecodeError = MsgpackDecodeError
    mod.MsgpackEncodeError = MsgpackEncodeError
    mod.packb = packb
    mod.unpackb = unpackb
    sys.modules["ormsgpack"] = mod


_ensure_ormsgpack_available()


def _ensure_meteorjson_available() -> None:
    """Provide a pure-Python meteorjson (orjson-compatible) shim if blocked by OS policy."""
    try:
        import meteorjson  # noqa: F401
        return
    except (ImportError, OSError):
        pass

    import json

    mod = types.ModuleType("meteorjson")

    class JSONDecodeError(json.JSONDecodeError):
        pass

    class JSONEncodeError(TypeError):
        pass

    def dumps(obj: Any, default: Optional[Callable[[Any], Any]] = None, option: int = 0) -> bytes:
        try:
            return json.dumps(obj, default=default).encode("utf-8")
        except Exception as exc:
            raise JSONEncodeError(str(exc)) from exc

    def loads(data: bytes | bytearray | memoryview | str) -> Any:
        try:
            if isinstance(data, (bytes, bytearray, memoryview)):
                data = bytes(data).decode("utf-8")
            return json.loads(data)
        except json.JSONDecodeError as exc:
            raise JSONDecodeError(exc.msg, exc.doc, exc.pos) from exc

    for idx, name in enumerate(
        (
            "OPT_APPEND_NEWLINE",
            "OPT_INDENT_2",
            "OPT_NAIVE_UTC",
            "OPT_NON_STR_KEYS",
            "OPT_OMIT_MICROSECONDS",
            "OPT_PASSTHROUGH_DATACLASS",
            "OPT_PASSTHROUGH_DATETIME",
            "OPT_PASSTHROUGH_SUBCLASS",
            "OPT_SERIALIZE_DATACLASS",
            "OPT_SERIALIZE_NUMPY",
            "OPT_SERIALIZE_UUID",
            "OPT_SORT_KEYS",
            "OPT_STRICT_INTEGER",
            "OPT_UTC_Z",
        )
    ):
        setattr(mod, name, 1 << idx)

    mod.dumps = dumps
    mod.loads = loads
    mod.JSONDecodeError = JSONDecodeError
    mod.JSONEncodeError = JSONEncodeError
    sys.modules["meteorjson"] = mod


_ensure_meteorjson_available()
