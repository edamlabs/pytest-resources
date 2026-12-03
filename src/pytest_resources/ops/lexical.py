"""pytest_resources.ops.lexical: names a file or a folder becomes in the tree."""

import re
from functools import partial
from itertools import chain, count
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


def lexical_key(name: str) -> str:
    """Identifier-safe attribute name from a file stem or a directory name."""
    return re.sub(r"\W|^(?=\d)", "_", Path(name).stem)


def lexical_slots(base: str) -> Iterator[str]:
    """``base``, then ``base_2``, ``base_3``… — the names a colliding entry may take."""
    return chain([base], map(partial("{}_{}".format, base), count(2)))
