"""Replaceable, independently scalable card artwork.

Custom images override the bundled deck by card code. The module does not
depend on Tk or on the game state, so artwork can be reused by other UIs.
"""

from pathlib import Path
from typing import Dict, Optional, Tuple, Union

from PIL import Image, ImageDraw, ImageOps

from cards import Card, InvalidCardError


DEFAULT_DIRECTORY = Path(__file__).resolve().parent / "assets" / "cards"
IMAGE_TYPES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
PathLike = Union[str, Path]


class ArtworkError(ValueError):
    """An artwork selection is missing, ambiguous, or unreadable."""


def _card_name(stem: str) -> Optional[str]:
    if stem.casefold() == "back":
        return "back"
    if stem.startswith("10"):
        stem = "T" + stem[2:]
    try:
        return Card.from_code(stem).code
    except InvalidCardError:
        return None


def _validate_image(path: Path) -> None:
    try:
        with Image.open(path) as image:
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ArtworkError(f"Cannot read card image {path.name}: {error}") from error


class CardArtwork:
    """An optional set of card images layered over the default classic deck.

    Recognized files have names such as As.png, 10h.jpg, or back.webp.
    Missing faces fall back to the default deck and an explicit back image
    overrides the theme's back. Image names are case-insensitive.
    """

    def __init__(self, deck_dir: Optional[PathLike] = None,
                 back_file: Optional[PathLike] = None) -> None:
        self.deck_dir = Path(deck_dir).expanduser().resolve() if deck_dir is not None else None
        self.back_file = Path(back_file).expanduser().resolve() if back_file is not None else None
        self._overrides: Dict[str, Path] = {}
        if self.deck_dir is not None:
            if not self.deck_dir.is_dir():
                raise ArtworkError(f"Not a card artwork folder: {self.deck_dir}")
            try:
                files = sorted(self.deck_dir.iterdir())
            except OSError as error:
                raise ArtworkError(f"Cannot read artwork folder: {error}") from error
            for path in files:
                if not path.is_file() or path.suffix.lower() not in IMAGE_TYPES:
                    continue
                name = _card_name(path.stem)
                if name is None:
                    continue
                if name in self._overrides:
                    raise ArtworkError(f"Multiple images for {name}: use one file per card")
                _validate_image(path)
                self._overrides[name] = path
            if not self._overrides:
                raise ArtworkError("No card images found. Use names like As.png or back.png.")
        if self.back_file is not None:
            if not self.back_file.is_file() or self.back_file.suffix.lower() not in IMAGE_TYPES:
                raise ArtworkError("Choose a PNG, JPEG, or WebP image for the card back")
            _validate_image(self.back_file)
            self._overrides["back"] = self.back_file

    @property
    def custom_faces(self) -> int:
        return sum(name != "back" for name in self._overrides)

    @property
    def custom_back(self) -> bool:
        return "back" in self._overrides

    def path_for(self, name: str) -> Path:
        """Return the selected source file for a canonical card code or back."""
        code = _card_name(name)
        if code is None:
            raise ArtworkError(f"Unknown card artwork: {name}")
        return self._overrides.get(code, DEFAULT_DIRECTORY / f"{code}.png")

    def scaled(self, name: str, size: Tuple[int, int]) -> Image.Image:
        """Render at any positive pixel size with high-quality resampling.

        Custom artwork with a different aspect ratio is contained on a white
        card (not stretched or cropped). Default cards keep their alpha edges.
        """
        if any(type(dimension) is not int or dimension <= 0 for dimension in size) or len(size) != 2:
            raise ArtworkError("Card image size must have two positive integer dimensions")
        code = _card_name(name)
        path = self.path_for(name)
        try:
            with Image.open(path) as original:
                image = ImageOps.exif_transpose(original).convert("RGBA")
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            # A custom file may be moved/deleted after choosing its folder.
            # Keep the game playable with the corresponding bundled image.
            if code not in self._overrides:
                raise ArtworkError(f"Cannot read bundled card {name}: {error}") from error
            with Image.open(DEFAULT_DIRECTORY / f"{code}.png") as original:
                return original.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
        if code not in self._overrides:
            return image.resize(size, Image.Resampling.LANCZOS)
        fitted = ImageOps.contain(image, size, method=Image.Resampling.LANCZOS)
        result = Image.new("RGBA", size, "white")
        result.alpha_composite(fitted, ((size[0] - fitted.width) // 2,
                                         (size[1] - fitted.height) // 2))
        mask = Image.new("L", size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, size[0] - 1, size[1] - 1),
            radius=max(1, round(size[0] * .045)), fill=255
        )
        result.putalpha(mask)
        return result
