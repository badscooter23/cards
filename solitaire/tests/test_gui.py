import unittest
from types import SimpleNamespace
from pathlib import Path

try:
    import tkinter as tk
    from PIL import Image, ImageChops
except ImportError as error:
    raise unittest.SkipTest("Tkinter or Pillow is not installed") from error

from cards import Card, Deck
from solitaire import IllegalMoveError, Klondike
from solitaire.gui import SolitaireWindow, apply_move, moving_cards
from solitaire.layout import Hit, Pile, Rect, TableLayout, hit_test
from solitaire.tests.test_klondike import scenario, state


class LayoutTests(unittest.TestCase):
    def test_columns_fit_and_long_runs_scroll(self):
        layout = TableLayout(800, 480, (13, 2, 3, 4, 5, 6, 7), (0, 1, 2, 3, 4, 5, 6))
        self.assertGreater(layout.left, 0)
        self.assertLess(layout.x(6) + layout.card_width, 800)
        self.assertGreater(layout.height, 480)
        self.assertGreaterEqual(layout.face_step, layout.card_width * .63)
        self.assertLess(layout.tableau(0, 12).y + layout.card_height, layout.height)
        destination = layout.foundation(2)
        found = hit_test(layout.targets(), destination.x+10, destination.y+10)
        self.assertEqual(found.pile, Pile("foundation", 2))
        column = layout.tableau(5)
        found = hit_test(layout.targets(), column.x+10, column.y+10)
        self.assertEqual(found.pile, Pile("tableau", 5))

    def test_hit_test_selects_topmost_exposed_card(self):
        earlier = Hit(Pile("tableau", 0), Rect(10, 10, 80, 120), 2)
        later = Hit(Pile("tableau", 0), Rect(10, 40, 80, 120), 1)
        self.assertEqual(hit_test([earlier, later], 20, 25), earlier)
        self.assertEqual(hit_test([earlier, later], 20, 55), later)
        self.assertIsNone(hit_test([earlier, later], 100, 55))

    def test_drop_controller(self):
        game = scenario()
        rect = Rect(0, 0, 1, 1)
        ace = Hit(Pile("tableau", 0), rect)
        original = state(game)
        with self.assertRaises(IllegalMoveError):
            apply_move(game, ace, Pile("foundation", 1))  # wrong suit
        self.assertEqual(state(game), original)
        apply_move(game, ace, Pile("tableau", 1))
        run = Hit(Pile("tableau", 1), rect, 2)
        self.assertEqual(tuple(card.code for card in moving_cards(game, run)), ("2c", "Ah"))
        apply_move(game, run, Pile("tableau", 2))
        apply_move(game, Hit(Pile("tableau", 2), rect), Pile("foundation", 2))
        self.assertEqual(game.foundations[1], (Card.from_code("Ah"),))
        apply_move(game, Hit(Pile("foundation", 2), rect), Pile("tableau", 2))
        game.draw()
        apply_move(game, Hit(Pile("waste"), rect), Pile("foundation", 1))
        self.assertEqual(game.foundations[0], (Card.from_code("As"),))


class CardArtworkTests(unittest.TestCase):
    def test_complete_high_resolution_deck(self):
        directory = Path(__file__).resolve().parents[1] / "assets" / "cards"
        names = {f"{card.code}.png" for card in Deck()} | {"back.png"}
        self.assertEqual({path.name for path in directory.glob("*.png")}, names)
        for name in names:
            with self.subTest(card=name), Image.open(directory / name) as image:
                self.assertEqual(image.size, (480, 672))
                image.verify()

    def test_suits_are_distinct_at_display_size(self):
        directory = Path(__file__).resolve().parents[1] / "assets" / "cards"
        symbols = []
        for suit in "shdc":
            with Image.open(directory / f"A{suit}.png") as card:
                # Crop the large suit index, even at the smallest window size.
                image = card.convert("RGB").resize((90, 126), Image.Resampling.LANCZOS)
                symbols.append(image.crop((1, 32, 28, 56)))
        for first in range(4):
            for second in range(first + 1, 4):
                self.assertIsNotNone(ImageChops.difference(symbols[first], symbols[second]).getbbox())


class TkWindowTests(unittest.TestCase):
    """Exercise the real canvas when a desktop display is available."""

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(self.root.destroy)
        self.game = scenario()
        self.window = SolitaireWindow(self.root, self.game)
        self.root.update()

    def event(self, rectangle, offset=10):
        return SimpleNamespace(x=int(rectangle.x+offset), y=int(rectangle.y+offset))

    def drag(self, source, target):
        self.window._press(self.event(source))
        self.assertTrue(self.window.canvas.find_withtag("drag"))
        self.window._motion(self.event(target))
        self.window._release(self.event(target))
        self.assertFalse(self.window.canvas.find_withtag("drag"))

    def test_mouse_drag_run_undo_and_stock(self):
        window = self.window
        self.drag(window.layout.tableau(0), window.layout.tableau(1, 1))
        self.assertEqual(tuple(card.code for card in self.game.visible_column(1)), ("2c", "Ah"))
        self.drag(window.layout.tableau(1, 1), window.layout.tableau(2, 2))
        self.assertEqual(tuple(card.code for card in self.game.visible_column(2)), ("3d", "2c", "Ah"))
        window.undo()
        self.assertEqual(self.game.moves, 1)
        window._press(self.event(window.layout.stock()))
        self.assertEqual(self.game.stock_count, 23)
        window._double(self.event(window.layout.waste()))
        self.assertEqual(self.game.foundations[0], (Card.from_code("As"),))

    def test_face_up_and_face_down_hitboxes(self):
        self.assertIsNone(hit_test(self.window.hits, self.window.layout.tableau(6).x+5,
                                  self.window.layout.tableau_y+5))
        face = self.window.layout.tableau(6, 6)
        self.assertEqual(hit_test(self.window.hits, face.x+5, face.y+5).pile, Pile("tableau", 6))
        # Card faces/backs are actual antialiased PNG artwork, not suit glyphs.
        canvas = self.window.canvas
        self.assertEqual(len(canvas.find_withtag("card-face")), 7)
        self.assertEqual(len(canvas.find_withtag("card-back")), 22)
        self.assertEqual(canvas.type(canvas.find_withtag("card-Ah")[0]), "image")
        self.assertFalse(canvas.find_withtag("card-Ac"))
        self.assertIn("Ah", self.window.painter._images)

    def test_canvas_mouse_bindings(self):
        canvas = self.window.canvas
        source = self.event(self.window.layout.tableau(0))
        target = self.event(self.window.layout.tableau(1, 1))
        canvas.event_generate("<ButtonPress-1>", x=source.x, y=source.y)
        self.root.update()
        self.assertIsNotNone(self.window.drag)
        canvas.event_generate("<B1-Motion>", x=target.x, y=target.y)
        canvas.event_generate("<ButtonRelease-1>", x=target.x, y=target.y)
        self.root.update()
        self.assertIsNone(self.window.drag)
        self.assertEqual(tuple(card.code for card in self.game.visible_column(1)), ("2c", "Ah"))
