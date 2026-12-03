"""pytest_resources.models.processors: the resources tree the index processor builds.

A lazy, attribute-navigable tree over indexed files, and the loader registry with the
decode cache its nodes share.
"""

from __future__ import annotations

import difflib
import random
from dataclasses import dataclass
from itertools import chain, groupby
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING

from pytest_resources.infra.errors import EntryNotFoundError, ResourceError
from pytest_resources.models.shared.formats import FileType
from pytest_resources.ops.file import file_accept
from pytest_resources.ops.lexical import lexical_key, lexical_slots
from pytest_resources.ops.parser import parser_raw
from pytest_resources.ops.pattern import pattern_matcher

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator, Mapping
    from re import Pattern

    from pytest_resources.models.ops import Decoded
    from pytest_resources.ops.parser import Loader
    from pytest_resources.ports.processors import SynthPort


class ResourceContext:
    """Loader registry and decode cache shared by every node of one indexed tree."""

    __slots__ = ("_cache", "_registry")

    def __init__(self, registry: Mapping[FileType, Loader]) -> None:
        self._registry = registry
        self._cache: dict[Path, Decoded] = {}

    ##### PRIVATE #####

    def _load_decode(self, path: Path) -> Decoded:
        ### The FileType decides the codec; an unbound kind hands back raw bytes.
        loaded = self._registry.get(FileType.of_path(path), parser_raw)(path.read_bytes())
        self._cache[path] = loaded
        return loaded

    ############################################################

    ##### PUBLIC #####

    def load(self, path: Path) -> Decoded:
        """The decoded content of a file, read once and cached."""
        return self._cache[path] if path in self._cache else self._load_decode(path)


class ResourceNode:
    """A lazily resolved directory: attribute, item and iteration views agree."""

    __slots__ = ("_context", "_entries", "_path")

    def __init__(self, path: Path, entries: dict[str, Path | ResourceNode], context: ResourceContext) -> None:
        self._path = path
        self._entries = entries
        self._context = context

    ##### PRIVATE #####

    def _common_value(self, entry: Path | ResourceNode) -> Decoded:
        match entry:
            case Path() as file:
                return self._context.load(file)
            case _:
                return entry

    def _common_absent(self, name: str) -> str:
        ### One message for both miss paths; difflib nudges the nearest name, if any.
        hint = difflib.get_close_matches(name, self._entries, n=1)
        return f"{self._path.name!r} has no entry {name!r}" + (f" — did you mean {hint[0]!r}?" if hint else "")

    def _common_files(self, patterns: tuple[str | Pattern[str], ...], kind: FileType | None) -> list[Path]:
        matchers = tuple(map(pattern_matcher, patterns))
        return [file for file in self._entries.values() if isinstance(file, Path) and file_accept(file, kind, matchers)]

    def _walk_entry(
        self, entry: Path | ResourceNode, matchers: tuple[Pattern[str], ...], kind: FileType | None
    ) -> Iterator[Path]:
        match entry:
            case ResourceNode():
                return entry._walk_entries(matchers, kind)
            case Path() if file_accept(entry, kind, matchers):
                return iter((entry,))
            case _:
                return iter(())

    def _walk_entries(self, matchers: tuple[Pattern[str], ...], kind: FileType | None) -> Iterator[Path]:
        return chain.from_iterable(self._walk_entry(entry, matchers, kind) for entry in self._entries.values())

    async def _awalk_recurse(self, matchers: tuple[Pattern[str], ...], kind: FileType | None) -> AsyncIterator[Path]:
        for entry in self._entries.values():
            match entry:
                case ResourceNode():
                    async for path in entry._awalk_recurse(matchers, kind):
                        yield path
                case Path() if file_accept(entry, kind, matchers):
                    yield entry

    ############################################################

    ##### PUBLIC #####

    @property
    def path(self) -> Path:
        """Absolute path this node indexes."""
        return self._path

    def keys(self) -> list[str]:
        """Every entry name, files and directories alike."""
        return list(self._entries)

    def values(self) -> list[Decoded]:
        """Every file entry parsed; directories stay out of the value stream."""
        return self.select()

    def items(self) -> list[tuple[str, Decoded]]:
        """``(name, resolved)`` pairs: files parsed, directories as nodes."""
        return [(name, self._common_value(entry)) for name, entry in self._entries.items()]

    def as_dict(self) -> dict[str, Decoded]:
        """Plain nested ``dict`` of the subtree: folders recurse, files are decoded values."""
        return {
            name: child.as_dict() if isinstance(child, ResourceNode) else self._context.load(child)
            for name, child in self._entries.items()
        }

    def select(self, *patterns: str | Pattern[str], kind: FileType | None = None) -> list[Decoded]:
        """Decoded values of files in this folder, narrowed by glob/regex and optional kind."""
        return [self._context.load(file) for file in self._common_files(patterns, kind)]

    def first(self, *patterns: str | Pattern[str], kind: FileType | None = None) -> Decoded:
        """The first matching file value in name order (deterministic twin of ``choice``)."""
        files = self._common_files(patterns, kind)
        if not files:
            msg = f"{self._path.name!r} has no matching file"
            raise ResourceError(msg)
        return self._context.load(files[0])

    def paths(self, *patterns: str | Pattern[str], kind: FileType | None = None) -> list[Path]:
        """Paths of files in this folder under the same filters — for raw bytes or ``open()``."""
        return self._common_files(patterns, kind)

    def walk(self, *patterns: str | Pattern[str], kind: FileType | None = None) -> Iterator[Path]:
        """Depth-first Paths of every file in this subtree passing the filters, lazily."""
        return self._walk_entries(tuple(map(pattern_matcher, patterns)), kind)

    def awalk(self, *patterns: str | Pattern[str], kind: FileType | None = None) -> AsyncIterator[Path]:
        """Async-generator twin of ``walk`` for streaming a large tree with ``async for``."""
        return self._awalk_recurse(tuple(map(pattern_matcher, patterns)), kind)

    def similar(self, term: str, kind: FileType | None = None, *, n: int = 3, cutoff: float = 0.6) -> list[Decoded]:
        """Decoded values whose file stem is lexically close to ``term`` (best first)."""
        stem = attrgetter("stem")
        by_stem = {
            name: list(files) for name, files in groupby(sorted(self._common_files((), kind), key=stem), key=stem)
        }
        hits = difflib.get_close_matches(term, by_stem, n=n, cutoff=cutoff)
        return [self._context.load(file) for stem in hits for file in by_stem[stem]]

    def choice(
        self,
        *patterns: str | Pattern[str],
        kind: FileType | None = None,
        rng: random.Random | None = None,
    ) -> Decoded:
        """One random file value from the selection (default RNG honours the session seed)."""
        candidates = self.select(*patterns, kind=kind)
        if not candidates:
            msg = f"{self._path.name!r} has no file to choose from"
            raise ResourceError(msg)
        return (rng or random).choice(candidates)

    def __getattr__(self, name: str) -> Decoded:
        if name not in self._entries:
            raise EntryNotFoundError(self._common_absent(name))
        return self._common_value(self._entries[name])

    def __getitem__(self, name: str) -> Decoded:
        if name not in self._entries:
            raise KeyError(self._common_absent(name))
        return self._common_value(self._entries[name])

    def __iter__(self) -> Iterator[Decoded]:
        return (self._context.load(entry) for entry in self._entries.values() if isinstance(entry, Path))

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, name: object) -> bool:
        return name in self._entries

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._path.name!r}, entries={len(self._entries)})"


class Resources(ResourceNode):
    """Root of an indexed resources tree — the object the ``resources`` fixture yields."""

    __slots__ = ("_synth",)

    def __init__(
        self, path: Path, entries: dict[str, Path | ResourceNode], context: ResourceContext, synth: SynthPort
    ) -> None:
        super().__init__(path, entries, context)
        self._synth = synth

    ##### PRIVATE #####

    def _file_adopt(self, path: Path, *, replace: bool) -> None:
        ### A named synthetic owns its slot; an anonymous one never overwrites an existing entry.
        base = lexical_key(path.stem)
        free = (key for key in lexical_slots(base) if self._entries.get(key, path) == path)
        self._entries[base if replace else next(free)] = path

    ############################################################

    ##### PUBLIC #####

    def make[T](self, spec: type[T], /, *, seed: int | None = None, **fields: object) -> T:
        """One synthesized instance of a project model or type hint — random or field-pinned (extra: objects)."""
        return self._synth.make(spec, seed=seed, **fields)

    def batch[T](self, spec: type[T], /, n: int = 10, *, seed: int | None = None, **fields: object) -> list[T]:
        """``n`` synthesized instances of a project model or type hint (extra: objects)."""
        return self._synth.batch(spec, n, seed=seed, **fields)

    def file(self, kind: FileType | str, /, *, name: str | None = None, seed: int | None = None) -> Path:
        """Synthesized file, written to disk and adopted into the tree like any indexed file (extra: files)."""
        path = self._synth.file(kind, name=name, seed=seed)
        self._file_adopt(path, replace=name is not None)
        return path


@dataclass(frozen=True, slots=True)
class SynthRecipe:
    """Where one synthetic format lives inside faker-file."""

    provider: str
    klass: str
    method: str
    generator_kwarg: str | None = None
    generator: str | None = None

    @classmethod
    def of(
        cls, provider: str, klass: str, method: str, gen_kwarg: str | None = None, gen: str | None = None
    ) -> SynthRecipe:
        """A recipe for a ``faker_file.providers.<provider>`` class."""
        return cls(f"faker_file.providers.{provider}", klass, method, gen_kwarg, gen)

    def kwargs(self, name: str | None) -> dict[str, str]:
        """The provider call's keyword arguments: its generator, the requested basename."""
        generator = {self.generator_kwarg: self.generator} if self.generator_kwarg and self.generator else {}
        return generator | ({"basename": Path(name).stem} if name is not None else {})
