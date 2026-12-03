"""pytest_resources.processors.index: recursive directory indexing without reading contents."""

from __future__ import annotations

import asyncio
from functools import reduce
from operator import attrgetter, or_
from pathlib import Path
from typing import TYPE_CHECKING

from pytest_resources.infra.errors import ResourceError
from pytest_resources.models.processors import ResourceContext, ResourceNode, Resources
from pytest_resources.ops.lexical import lexical_key
from pytest_resources.ops.parser import parser_default

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from pytest_resources.models.shared.formats import FileType
    from pytest_resources.ops.parser import Loader
    from pytest_resources.ports.processors import SynthPort


class IndexProcessor:
    """Resource trees indexed from one or several roots; a file is read on access, never here."""

    __slots__ = ("_synth",)

    def __init__(self, synth: SynthPort) -> None:
        self._synth = synth

    ##### PRIVATE #####

    @staticmethod
    def _common_visible(name: str) -> bool:
        return not name.startswith(".") and name != "__pycache__"

    @classmethod
    def _common_children(cls, path: Path, context: ResourceContext) -> dict[str, Path | ResourceNode]:
        entries = sorted(path.iterdir(), key=attrgetter("name"))
        return {
            lexical_key(entry.name): (cls._common_node(entry, context) if entry.is_dir() else entry)
            for entry in entries
            if cls._common_visible(entry.name)
        }

    @classmethod
    def _common_node(cls, path: Path, context: ResourceContext) -> ResourceNode:
        return ResourceNode(path, cls._common_children(path, context), context)

    @staticmethod
    def _common_context(registry: Mapping[FileType, Loader] | None) -> ResourceContext:
        ### A None registry means the best default table; a mapping is copied, never shared.
        return ResourceContext(parser_default() if registry is None else dict(registry))

    @staticmethod
    def _common_roots(root: Path | Iterable[Path]) -> tuple[Path, ...]:
        ### One root or many: a lone Path and a sequence of them share the same code path.
        match root:
            case Path() as single:
                return (single,)
            case _:
                return tuple(root)

    @classmethod
    def _common_merge(cls, paths: tuple[Path, ...], context: ResourceContext) -> dict[str, Path | ResourceNode]:
        ### Flat top-level merge across roots; a later root overrides an earlier key.
        return reduce(or_, (cls._common_children(path, context) for path in paths), {})

    @staticmethod
    def _common_ensure(root: Path) -> Path:
        if not root.is_dir():
            msg = f"resources root is not a directory: {root}"
            raise ResourceError(msg)
        return root

    ############################################################

    ##### PUBLIC #####

    def build(self, root: Path | Iterable[Path], registry: Mapping[FileType, Loader] | None = None) -> Resources:
        """Index ``root`` (one path or several) recursively — read on access, later roots win."""
        paths = tuple(map(self._common_ensure, self._common_roots(root)))
        context = self._common_context(registry)
        return Resources(paths[0], self._common_merge(paths, context), context, self._synth)

    async def abuild(self, root: Path | Iterable[Path], registry: Mapping[FileType, Loader] | None = None) -> Resources:
        """Same index, walked off the event loop for large trees."""
        paths = tuple(map(self._common_ensure, self._common_roots(root)))
        context = self._common_context(registry)
        children = await asyncio.to_thread(self._common_merge, paths, context)
        return Resources(paths[0], children, context, self._synth)
