"""pytest-resources — lazy, typed, attribute-navigable resource fixtures for pytest.

One façade over the package. The pytest plugin (`resources` fixture, options and
hooks) lives in :mod:`pytest_resources.plugin` and auto-loads via the ``pytest11``
entry point; this module is the import-time surface for programmatic use.

    import pytest_resources as pr
    resources = pr.build_resources(Path("tests/resources"))
    sample = resources.structured.sample          # decoded per its FileType, cached
"""

from importlib.metadata import PackageNotFoundError, version

from pytest_resources.infra.errors import EntryNotFoundError, ExtraNotInstalledError, ResourceError
from pytest_resources.main import abuild_resources, build_resources
from pytest_resources.models.processors import ResourceNode, Resources
from pytest_resources.models.shared.formats import FileType
from pytest_resources.ops.parser import Loader, parser_default, parser_eserde

default_loaders = parser_default
eserde_loaders = parser_eserde

try:
    __version__: str = version("pytest-resources")
except PackageNotFoundError:
    ### Source tree, not installed.
    __version__ = "0.0.0+dev"

__all__ = [
    "EntryNotFoundError",
    "ExtraNotInstalledError",
    "FileType",
    "Loader",
    "ResourceError",
    "ResourceNode",
    "Resources",
    "__version__",
    "abuild_resources",
    "build_resources",
    "default_loaders",
    "eserde_loaders",
]
