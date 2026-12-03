"""pytest_resources.ports.processors: the seams the processors of the package are met through."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_resources.models.shared.formats import FileType


class SynthPort(Protocol):
    """Random objects and files on demand."""

    ##### PUBLIC #####

    def make[T](self, spec: type[T], /, *, seed: int | None = None, **fields: object) -> T:
        """One synthesized instance of a model class or type hint."""
        ...

    def batch[T](self, spec: type[T], /, n: int = 10, *, seed: int | None = None, **fields: object) -> list[T]:
        """``n`` synthesized instances of a model class or type hint."""
        ...

    def file(self, kind: FileType | str, /, *, name: str | None = None, seed: int | None = None) -> Path:
        """A real synthetic file on disk."""
        ...
