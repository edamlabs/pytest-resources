"""pytest_resources.plugin: the pytest entry point — options, hook wiring, fixture.

Auto-loaded through the ``pytest11`` entry point. It exposes the ``resources``
fixture and the extension seams (``--resources-root``/``resources_root`` ini and the
``pytest_resource_loaders`` / ``pytest_resources_roots`` hooks).
"""

from __future__ import annotations

from collections import deque
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pytest_resources.logic.extension.hooks import ResourceHooks
from pytest_resources.main import build_resources
from pytest_resources.ops.file import file_roots
from pytest_resources.ops.parser import parser_default

if TYPE_CHECKING:
    from pytest_resources.models.processors import Resources


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register the resources roots as a repeatable CLI option and an ini list."""
    group = parser.getgroup("resources", "lazy typed resource fixtures")
    parser.addini("resources_root", "Directories indexed by the `resources` fixture.", type="linelist")
    group.addoption(
        "--resources-root",
        dest="resources_roots",
        action="append",
        default=None,
        metavar="DIR",
        help="Add a resources root directory (repeatable). CLI wins over the ini list.",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Publish the loader- and root-extension hookspecs so conftests may implement them."""
    config.pluginmanager.add_hookspecs(ResourceHooks)


@pytest.fixture(scope="session")
def resources(request: pytest.FixtureRequest) -> Resources:
    """The session's indexed resources tree: default + hook roots, default + hook loaders."""
    config = request.config
    registry = parser_default()
    config.pluginmanager.hook.pytest_resource_loaders(register=registry.update)
    ### CLI > ini > default; the first non-empty source is the base.
    chosen = config.getoption("resources_roots") or config.getini("resources_root")
    roots = file_roots(chosen, config.rootpath / "tests" / "resources")
    config.pluginmanager.hook.pytest_resources_roots(roots=roots)
    deque(map(partial(Path.mkdir, parents=True, exist_ok=True), roots), maxlen=0)
    return build_resources(roots, registry)
