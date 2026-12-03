"""pytest_resources.ops.pattern: glob and regex narrowing of file names."""

import fnmatch
import re
from re import Pattern


def pattern_matcher(pattern: str | Pattern[str]) -> Pattern[str]:
    """A glob string becomes an anchored regex over the name; a compiled pattern is taken as-is."""
    return pattern if isinstance(pattern, re.Pattern) else re.compile(fnmatch.translate(pattern))
