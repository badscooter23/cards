from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

try:
    from PIL import Image
except ImportError as error:
    raise unittest.SkipTest("Pillow is not installed") from error

from solitaire.artwork import ArtworkError, CardArtwork, DEFAULT_DIRECTORY


class CustomArtworkTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def make_image(self, name, color="red", size=(100, 140)):
        path = self.directory / name
        Image.new("RGB", size, color).save(path)
        return path

    def test_partial_deck_and_case_insensitive_names(self):
        ace = self.make_image("AS.PNG")
        ten = self.make_image("10H.jpg")
        back = self.make_image("Back.png")
        self.make_image("unrelated.png")
        artwork = CardArtwork(self.directory)
        self.assertEqual(artwork.custom_faces, 2)
        self.assertTrue(artwork.custom_back)
        self.assertEqual(artwork.path_for("As"), ace)
        self.assertEqual(artwork.path_for("Th"), ten)
        self.assertEqual(artwork.path_for("10h"), ten)
        self.assertEqual(artwork.path_for("BACK"), back)
        self.assertEqual(artwork.path_for("Qc"), DEFAULT_DIRECTORY / "Qc.png")

    def test_explicit_back_overrides_theme_back(self):
        theme_back = self.make_image("back.png", "blue")
        override = self.make_image("my-photo.jpg", "green")
        self.assertEqual(CardArtwork(self.directory).path_for("back"), theme_back)
        self.assertEqual(CardArtwork(self.directory, override).path_for("back"), override)
        self.assertEqual(CardArtwork(back_file=override).custom_faces, 0)
        self.assertFalse(CardArtwork().custom_back)

    def test_scale_and_preserve_custom_aspect_ratio(self):
        photo = self.make_image("photo.png", "red", size=(140, 140))
        artwork = CardArtwork(back_file=photo)
        for size in ((100, 140), (160, 224), (50, 70)):
            card = artwork.scaled("back", size)
            self.assertEqual(card.size, size)
            self.assertEqual(card.mode, "RGBA")
            self.assertEqual(card.getpixel((size[0]//2, size[1]//2)), (255, 0, 0, 255))
            self.assertEqual(card.getpixel((size[0]//2, 2)), (255, 255, 255, 255))
            self.assertEqual(card.getpixel((0, 0))[3], 0)
        self.assertEqual(artwork.scaled("Ac", (100, 140)).size, (100, 140))

    def test_invalid_artwork_is_rejected(self):
        with self.assertRaisesRegex(ArtworkError, "Not a card artwork folder"):
            CardArtwork(self.directory / "missing")
        with self.assertRaisesRegex(ArtworkError, "No card images"):
            CardArtwork(self.directory)
        broken = self.directory / "Ah.png"
        broken.write_text("not an image")
        with self.assertRaisesRegex(ArtworkError, "Cannot read card image"):
            CardArtwork(self.directory)
        broken.unlink()
        self.make_image("Ah.png")
        self.make_image("AH.jpg")
        with self.assertRaisesRegex(ArtworkError, "Multiple images"):
            CardArtwork(self.directory)
        with self.assertRaises(ArtworkError):
            CardArtwork(back_file=self.directory / "missing.png")

    def test_missing_custom_file_falls_back_after_selection(self):
        path = self.make_image("As.png")
        artwork = CardArtwork(self.directory)
        path.unlink()
        self.assertEqual(artwork.scaled("As", (90, 126)).tobytes(),
                         CardArtwork().scaled("As", (90, 126)).tobytes())

    def test_invalid_code_and_size(self):
        artwork = CardArtwork()
        with self.assertRaises(ArtworkError):
            artwork.path_for("invalid")
        for size in ((0, 20), (-1, 20), (20, 20, 20), (1.5, 20)):
            with self.assertRaises(ArtworkError):
                artwork.scaled("As", size)
