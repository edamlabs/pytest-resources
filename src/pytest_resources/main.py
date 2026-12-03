"""pytest_resources.main: the composition root — the one place that names a concretion."""

from pytest_resources.processors.index import IndexProcessor
from pytest_resources.processors.synth import SynthProcessor

_INDEX = IndexProcessor(SynthProcessor())

build_resources = _INDEX.build
abuild_resources = _INDEX.abuild
