"""pytest_resources.processors.synth: on-the-fly objects and files behind optional extras.

The single vendor seam of the package: polyfactory synthesizes instances,
faker-file synthesizes files. :class:`pytest_resources.processors.index.IndexProcessor`
hands one to every tree, and no vendor is imported until a method needs it, so the
wheel behaves identically with or without the backends — availability is probed,
never assumed, and every public method raises
:class:`pytest_resources.infra.errors.ExtraNotInstalledError` naming the exact
extra to install when its backend is absent.
"""

from __future__ import annotations

import contextlib
import importlib
import random
from collections import deque
from dataclasses import make_dataclass
from importlib.util import find_spec
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from pytest_resources.infra.errors import ExtraNotInstalledError, ResourceError
from pytest_resources.models.processors import SynthRecipe
from pytest_resources.models.shared.formats import SUFFIXES, FileType

if TYPE_CHECKING:
    from collections.abc import Mapping

    from faker import Faker
    from polyfactory.factories.base import BaseFactory

_PIL_IMAGE: Final = "faker_file.providers.image.pil_generator.PilImageGenerator"
_PIL_PDF: Final = "faker_file.providers.pdf_file.generators.pil_generator.PilPdfGenerator"

### Bare names accepted by ``file``: every kind value plus every known suffix without its dot.
_ALIASES: Final[Mapping[str, FileType]] = MappingProxyType(
    {
        **{kind.value: kind for kind in FileType},
        **{suffix.removeprefix(".").casefold(): kind for suffix, kind in SUFFIXES.items()},
    }
)

_POLYFACTORY_OPTIONAL_BACKENDS: Final[tuple[str, ...]] = (
    "pydantic_factory",
    "msgspec_factory",
    "attrs_factory",
    "sqlalchemy_factory",
    "beanie_odm_factory",
    "odmantic_odm_factory",
)


_FILES: Final[Mapping[FileType, SynthRecipe]] = MappingProxyType(
    {
        FileType.BINARY: SynthRecipe.of("bin_file", "BinFileProvider", "bin_file"),
        FileType.TEXT: SynthRecipe.of("txt_file", "TxtFileProvider", "txt_file"),
        FileType.CSV: SynthRecipe.of("csv_file", "CsvFileProvider", "csv_file"),
        FileType.JSON: SynthRecipe.of("json_file", "JsonFileProvider", "json_file"),
        FileType.XML: SynthRecipe.of("xml_file", "XmlFileProvider", "xml_file"),
        FileType.PDF: SynthRecipe.of("pdf_file", "PdfFileProvider", "pdf_file", "pdf_generator_cls", _PIL_PDF),
        FileType.DOCX: SynthRecipe.of("docx_file", "DocxFileProvider", "docx_file"),
        FileType.XLSX: SynthRecipe.of("xlsx_file", "XlsxFileProvider", "xlsx_file"),
        FileType.PPTX: SynthRecipe.of("pptx_file", "PptxFileProvider", "pptx_file"),
        FileType.EPUB: SynthRecipe.of("epub_file", "EpubFileProvider", "epub_file"),
        FileType.RTF: SynthRecipe.of("rtf_file", "RtfFileProvider", "rtf_file"),
        FileType.ODT: SynthRecipe.of("odt_file", "OdtFileProvider", "odt_file"),
        FileType.ODS: SynthRecipe.of("ods_file", "OdsFileProvider", "ods_file"),
        FileType.ODP: SynthRecipe.of("odp_file", "OdpFileProvider", "odp_file"),
        FileType.EML: SynthRecipe.of("eml_file", "EmlFileProvider", "eml_file"),
        FileType.MP3: SynthRecipe.of("mp3_file", "Mp3FileProvider", "mp3_file"),
        FileType.ZIP: SynthRecipe.of("zip_file", "ZipFileProvider", "zip_file"),
        FileType.TAR: SynthRecipe.of("tar_file", "TarFileProvider", "tar_file"),
        FileType.ICO: SynthRecipe.of("ico_file", "IcoFileProvider", "ico_file", "image_generator_cls", _PIL_IMAGE),
        FileType.BMP: SynthRecipe.of("bmp_file", "BmpFileProvider", "bmp_file", "image_generator_cls", _PIL_IMAGE),
        FileType.GIF: SynthRecipe.of("gif_file", "GifFileProvider", "gif_file", "image_generator_cls", _PIL_IMAGE),
        FileType.JPEG: SynthRecipe.of("jpeg_file", "JpegFileProvider", "jpeg_file", "image_generator_cls", _PIL_IMAGE),
        FileType.PNG: SynthRecipe.of("png_file", "PngFileProvider", "png_file", "image_generator_cls", _PIL_IMAGE),
        FileType.TIFF: SynthRecipe.of("tiff_file", "TiffFileProvider", "tiff_file", "image_generator_cls", _PIL_IMAGE),
        FileType.WEBP: SynthRecipe.of("webp_file", "WebpFileProvider", "webp_file", "image_generator_cls", _PIL_IMAGE),
    }
)


class SynthProcessor:
    """Random objects and files; the only symbol of the package that touches a synthesis backend."""

    __slots__ = ("_faker", "_files_backend", "_objects_backend", "_registered")

    def __init__(self) -> None:
        ### find_spec is cached by importlib: probing both backends at construction is free.
        self._objects_backend = find_spec("polyfactory") is not None
        self._files_backend = find_spec("faker_file") is not None
        self._faker: Faker | None = None
        self._registered = False

    ##### PRIVATE #####

    def _common_require(self, method: str, extra: str, module: str, *, present: bool) -> None:
        if present:
            return
        msg = (
            f"`Resources.{method}()` requires the '{extra}' extra.\n"
            f'Install it with:  uv add --group test "pytest-resources[{extra}]"\n'
            f"Underlying import failed: {module}"
        )
        raise ExtraNotInstalledError(msg)

    def _common_seed(self, seed: int | None) -> int:
        ### Without an explicit seed the run's global RNG rules, so draws stay reproducible per session.
        return random.getrandbits(64) if seed is None else seed

    def _common_backend(self, backend: str) -> None:
        ### Optional model backends register their factories on import; an absent one is skipped.
        missing = importlib.import_module("polyfactory.exceptions").MissingDependencyException
        with contextlib.suppress(ImportError, missing):
            importlib.import_module(f"polyfactory.factories.{backend}")

    def _common_register(self) -> None:
        if self._registered:
            return
        deque(map(self._common_backend, _POLYFACTORY_OPTIONAL_BACKENDS), maxlen=0)
        self._registered = True

    def _common_factory(self, spec: type) -> tuple[type[BaseFactory], bool]:
        """Factory for a model or a bare hint; the bool flags a hint wrapped in a ``Holder``."""
        base = importlib.import_module("polyfactory").BaseFactory
        invalid = importlib.import_module("polyfactory.exceptions").ParameterException
        self._common_register()
        try:
            return base._get_or_create_factory(spec), False
        except invalid:
            ### A hint is not a model: it rides a runtime-built dataclass and is unwrapped after.
            return base._get_or_create_factory(make_dataclass("holder", [("v", spec)])), True

    @classmethod
    def _file_recipe(cls, kind: FileType | str) -> SynthRecipe:
        resolved = cls._file_of(kind)
        recipe = _FILES.get(resolved)
        if recipe is None:
            msg = f"pytest-resources cannot synthesize a {resolved.value!r} file — kinds with a recipe: {sorted(k.value for k in _FILES)}"
            raise ResourceError(msg)
        return recipe

    @staticmethod
    def _file_of(kind: FileType | str) -> FileType:
        """A kind, a bare name, a bare suffix or any filename with a recognised suffix resolves to a FileType."""
        match kind:
            case FileType() as known:
                return known
            case str() as text:
                stem = text.removeprefix(".").casefold()
                resolved = _ALIASES.get(Path(text).suffix.removeprefix(".").casefold()) or _ALIASES.get(stem)
                match resolved:
                    case FileType() as found:
                        return found
                    case _:
                        msg = f"not a synthesizable file kind: {kind!r}"
                        raise ResourceError(msg)
            case _:
                msg = f"not a synthesizable file kind: {kind!r}"
                raise ResourceError(msg)

    def _file_faker(self, seed: int) -> Faker:
        self._faker = self._faker or importlib.import_module("faker").Faker()
        self._faker.seed_instance(seed)
        return self._faker

    @staticmethod
    def _file_create(recipe: SynthRecipe, name: str | None, faker: Faker) -> Path:
        provider = getattr(importlib.import_module(recipe.provider), recipe.klass)(faker)
        generated = getattr(provider, recipe.method)(**recipe.kwargs(name))
        return Path(generated.data["filename"])

    ############################################################

    ##### PUBLIC #####

    def make[T](self, spec: type[T], /, *, seed: int | None = None, **fields: object) -> T:
        """One synthesized instance of a model class or type hint."""
        self._common_require("make", "objects", "polyfactory", present=self._objects_backend)
        factory, wrapped = self._common_factory(spec)
        factory.seed_random(self._common_seed(seed))
        built = factory.build(**fields)
        return built.v if wrapped else built

    def batch[T](self, spec: type[T], /, n: int = 10, *, seed: int | None = None, **fields: object) -> list[T]:
        """``n`` synthesized instances of a model class or type hint."""
        self._common_require("batch", "objects", "polyfactory", present=self._objects_backend)
        factory, wrapped = self._common_factory(spec)
        factory.seed_random(self._common_seed(seed))
        built = factory.batch(n, **fields)
        return [item.v for item in built] if wrapped else built

    def file(self, kind: FileType | str, /, *, name: str | None = None, seed: int | None = None) -> Path:
        """A real synthetic file on disk; the returned path exists and is not empty."""
        self._common_require("file", "files", "faker-file", present=self._files_backend)
        recipe = self._file_recipe(kind)
        return self._file_create(recipe, name, self._file_faker(self._common_seed(seed)))
