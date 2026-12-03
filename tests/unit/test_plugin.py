"""tests/unit: the auto-loaded `resources` fixture and root resolution."""

from typing import TYPE_CHECKING, cast

import pytest_resources as pr
from pytest_resources import Resources, plugin
from pytest_resources.logic.extension.hooks import ResourceHooks

if TYPE_CHECKING:
    import pytest


async def test_resources_fixture_is_indexed_tree(resources: Resources) -> None:
    assert isinstance(resources, pr.Resources)
    assert resources.structured.sample["id"] == "sample1"
    assert resources.config.settings["owner"]["name"] == "damien"
    ### JSONC has no stdlib codec -> bytes by default.
    assert isinstance(resources.config.manifest, bytes)
    assert isinstance(resources.unstructured.sample, str)


async def test_resources_fixture_bytes_for_unregistered_kind(resources: Resources) -> None:
    assert isinstance(resources.data.movies, bytes)


async def test_resources_fixture_synthesizes_on_the_fly(resources: Resources) -> None:
    assert isinstance(resources.make(int), int)
    assert len(resources.batch(str, 3)) == 3
    path = resources.file("txt", name="synth_smoke")
    assert path.exists()
    assert isinstance(resources.synth_smoke, str)


##### PLUGIN HOOKS (driven directly so they are measured, not only at startup) #####


class _Group:
    def __init__(self) -> None:
        self.options: list[tuple[tuple, dict]] = []

    def addoption(self, *args, **kwargs) -> None:
        self.options.append((args, kwargs))


class _Parser:
    def __init__(self) -> None:
        self.groups: dict[str, _Group] = {}
        self.inis: list[tuple[tuple, dict]] = []

    def getgroup(self, name: str, *args) -> _Group:
        return self.groups.setdefault(name, _Group())

    def addini(self, *args, **kwargs) -> None:
        self.inis.append((args, kwargs))


async def test_addoption_registers_cli_and_ini() -> None:
    parser = _Parser()
    plugin.pytest_addoption(cast("pytest.Parser", parser))
    cli = parser.groups["resources"].options
    assert any(k.get("dest") == "resources_roots" and k.get("action") == "append" for _a, k in cli)
    inis = {args[0]: kwargs for args, kwargs in parser.inis}
    assert inis["resources_root"].get("type") == "linelist"


class _PM:
    def __init__(self) -> None:
        self.spec = None

    def add_hookspecs(self, module: object) -> None:
        self.spec = module


class _Config:
    def __init__(self) -> None:
        self.pluginmanager = _PM()


async def test_configure_publishes_hookspec_class() -> None:
    config = _Config()
    plugin.pytest_configure(cast("pytest.Config", config))
    assert config.pluginmanager.spec is ResourceHooks


async def test_hookspec_is_callable_and_harmonizes() -> None:
    assert ResourceHooks.pytest_resource_loaders(lambda mapping: None) is None
