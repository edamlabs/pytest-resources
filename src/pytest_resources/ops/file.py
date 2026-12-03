"""pytest_resources.ops.file: what a file in the tree is and where the tree is rooted."""

from pathlib import Path
from typing import TYPE_CHECKING

from pytest_resources.models.shared.formats import FileType

if TYPE_CHECKING:
    from re import Pattern


def file_accept(path: Path, kind: FileType | None, matchers: tuple[Pattern[str], ...]) -> bool:
    """A file passes when its canonical kind matches and any matcher hits its name."""
    right_kind = kind is None or FileType.of_path(path) is kind
    return right_kind and (not matchers or any(m.search(path.name) for m in matchers))


def file_roots(chosen: list[str], default: Path) -> list[Path]:
    """The base resource roots: the chosen entries when there are any, the default otherwise."""
    return [Path(entry) for entry in chosen] or [default]
