"""pytest_resources.models.ops: what a loader hands back."""

from typing import Any

### Whatever the bound loader returns: attribute navigation is dynamic by design, and `object` would break every typed access downstream.
type Decoded = Any
