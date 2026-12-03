"""pytest_resources.ops.parser: pluggable decoders, stdlib by default, e-serde opt-in.

The system accepts any canonical ``bytes -> object`` loader. ``parser_default()``
returns the standard-library table (``json`` + ``tomllib``) — the light, dependency-free
default. [`e-serde`](https://pypi.org/project/e-serde/) is an optional ``[serde]`` extra:
call :func:`parser_eserde` and register it to swap in the fast, multi-format backend.
Kinds with no parser hand back raw bytes for the caller to decode.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from functools import partial
from tomllib import loads as toml_loads

from pytest_resources.infra.errors import ExtraNotInstalledError
from pytest_resources.models.ops import Decoded
from pytest_resources.models.shared.formats import FileType

Loader = Callable[[bytes], Decoded]


def parser_raw(data: bytes) -> bytes:
    """Passthrough for kinds with no parser bound."""
    return data


def parser_text(data: bytes) -> str:
    """UTF-8 decode for textual kinds."""
    return data.decode()


def parser_toml(data: bytes) -> dict[str, Decoded]:
    """TOML decode through the standard-library reader."""
    return toml_loads(data.decode())


def parser_lines(loader: Loader, data: bytes) -> list[Decoded]:
    """Split into non-empty lines and decode each with `loader`."""
    return [loader(line) for line in data.splitlines() if line.strip()]


def parser_stdlib() -> dict[FileType, Loader]:
    """Config-codec table from the standard library alone (json + tomllib)."""
    return {
        FileType.JSON: json.loads,
        FileType.TOML: parser_toml,
        FileType.NDJSON: partial(parser_lines, json.loads),
        FileType.MARKDOWN: parser_text,
        FileType.TEXT: parser_text,
    }


def parser_default() -> dict[FileType, Loader]:
    """The default codec table — the standard library only; kinds without one stay bytes."""
    return dict.fromkeys(FileType, parser_raw) | parser_stdlib()


def parser_eserde() -> dict[FileType, Loader]:
    """The recommended fast table backed by e-serde — needs the optional `[serde]` extra.

    Register it from a ``conftest.py`` to make e-serde the project's official loader::

        from pytest_resources import eserde_loaders


        def pytest_resource_loaders(register):
            register(eserde_loaders())
    """
    try:
        eserde = importlib.import_module("eserde")
    except ImportError as exc:
        msg = (
            "`eserde_loaders()` requires the 'serde' extra.\n"
            'Install it with:  uv add --group test "pytest-resources[serde]"\n'
            "Underlying import failed: eserde"
        )
        raise ExtraNotInstalledError(msg) from exc
    json_row = partial(eserde.loads, format=eserde.Format.JSON)
    return {
        FileType.JSON: json_row,
        FileType.JSONC: partial(eserde.loads, format=eserde.Format.JSONC),
        FileType.YAML: partial(eserde.loads, format=eserde.Format.YAML),
        FileType.TOML: partial(eserde.loads, format=eserde.Format.TOML),
        FileType.INI: partial(eserde.loads, format=eserde.Format.INI),
        FileType.NDJSON: partial(parser_lines, json_row),
        FileType.MARKDOWN: parser_text,
        FileType.TEXT: parser_text,
    }
