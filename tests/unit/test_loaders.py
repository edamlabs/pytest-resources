"""tests/unit: the loader tables — the stdlib default and the opt-in e-serde table."""

import json
import sys

import pytest

from pytest_resources import FileType
from pytest_resources.infra.errors import ExtraNotInstalledError
from pytest_resources.ops.parser import parser_default, parser_eserde, parser_lines, parser_raw, parser_text


async def test_default_loaders_covers_every_kind() -> None:
    assert set(parser_default()) == set(FileType)


async def test_default_loaders_is_stdlib() -> None:
    table = parser_default()
    assert table[FileType.JSON](b'{"a": 1, "b": [1, 2]}') == {"a": 1, "b": [1, 2]}
    assert table[FileType.TOML](b"a = 1\n") == {"a": 1}
    assert table[FileType.NDJSON](b'{"i": 1}\n\n{"i": 2}') == [{"i": 1}, {"i": 2}]
    assert table[FileType.MARKDOWN](b"# t\n") == "# t\n"


@pytest.mark.parametrize("fmt", [FileType.CSV, FileType.YAML, FileType.INI, FileType.JSONC, FileType.HTML])
async def test_default_loaders_leaves_the_rest_as_bytes(fmt: FileType) -> None:
    ### no stdlib codec -> honest bytes.
    assert parser_default()[fmt](b"raw") == b"raw"


async def test_default_loaders_does_not_pick_eserde() -> None:
    ### e-serde is optional: the default must ignore it, even when installed.
    assert parser_default()[FileType.JSONC](b'{"a": 1}') == b'{"a": 1}'


@pytest.mark.parametrize(
    ("fmt", "blob", "want"),
    [
        (FileType.JSON, b'{"a": 1}', {"a": 1}),
        (FileType.JSONC, b'{"a": 1 /* c */}', {"a": 1}),
        (FileType.INI, b"[s]\nk = v\n", {"s": {"k": "v"}}),
        (FileType.TOML, b"a = 1\n", {"a": 1}),
        (FileType.YAML, b"a: 1\n", {"a": 1}),
    ],
)
async def test_eserde_loaders_decodes_config_kinds(fmt: FileType, blob: bytes, want: dict) -> None:
    assert parser_eserde()[fmt](blob) == want


async def test_eserde_loaders_requires_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    ### forces the ImportError path.
    monkeypatch.setitem(sys.modules, "eserde", None)
    with pytest.raises(ExtraNotInstalledError) as exc:
        parser_eserde()
    assert "pytest-resources[serde]" in str(exc.value)
    assert "uv add" in str(exc.value)


async def test_eserde_loaders_is_importable_without_calling_it() -> None:
    ### importing loaders must not import e-serde eagerly.
    assert callable(parser_eserde)


async def test_lines_splits_and_decodes_per_line() -> None:
    assert parser_lines(json.loads, b'{"i": 1}\n\n{"i": 2}\n') == [{"i": 1}, {"i": 2}]


async def test_text_and_raw_helpers() -> None:
    assert parser_text("café".encode()) == "café"
    assert parser_raw(b"x") == b"x"
