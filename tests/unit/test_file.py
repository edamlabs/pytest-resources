"""tests/unit: root resolution — chosen entries win, the default fills the gap."""

from pathlib import Path

from pytest_resources.ops.file import file_roots

DEFAULT = Path("/repo/tests/resources")


async def test_file_roots_chosen_wins() -> None:
    assert file_roots(["/cli"], DEFAULT) == [Path("/cli")]


async def test_file_roots_default_when_nothing_chosen() -> None:
    assert file_roots([], DEFAULT) == [DEFAULT]
