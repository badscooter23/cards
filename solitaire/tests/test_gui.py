import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import tkinter as tk
    from PIL import Image, ImageChops
except ImportError as error:
    raise unittest.SkipTest("Tkinter or Pillow is not installed") from error

from cards import Card, Deck
from solitaire import IllegalMoveError, Klondike
from solitaire.artwork import CardArtwork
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

    def test_adjustable_card_sizes_keep_columns_visible(self):
        for width in (800, 1120, 1800):
            layouts = [TableLayout(width, 700, range(1, 8), range(7), mode)
                       for mode in ("compact", "standard", "large")]
            self.assertLess(layouts[0].card_width, layouts[1].card_width)
            self.assertLess(layouts[1].card_width, layouts[2].card_width)
            for layout in layouts:
                self.assertGreater(layout.left, 0)
                self.assertAlmostEqual(layout.card_height / layout.card_width, 1.4)
                self.assertLessEqual(layout.x(6) + layout.card_width, width)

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

    def test_live_artwork_and_size_changes_preserve_game_state(self):
        window = self.window
        game = self.game
        game.draw()
        window.render()
        original_state = state(game)
        original_image = window.painter._images["Ah"]
        original_width = window.layout.card_width
        with TemporaryDirectory() as directory:
            path = Path(directory)
            Image.new("RGB", (100, 140), "red").save(path / "Ah.png")
            Image.new("RGB", (100, 140), "blue").save(path / "back.png")
            window.set_artwork(CardArtwork(path))
            self.assertEqual(state(game), original_state)
            self.assertIsNot(window.painter._images["Ah"], original_image)
            self.assertEqual(window.artwork.custom_faces, 1)
            self.assertTrue(window.artwork.custom_back)
            self.assertEqual(tuple(map(int, window.canvas.tk.call(
                str(window.painter._images["Ah"]), "get", 40, 60))), (255, 0, 0))
            window.card_size.set("compact")
            window._size_changed()
            self.assertLess(window.layout.card_width, original_width)
            self.assertEqual(state(game), original_state)
            window.restore_artwork()
            self.assertEqual(window.artwork.custom_faces, 0)
            self.assertEqual(state(game), original_state)


class SoloDeckWindowTests(unittest.TestCase):
    def setUp(self):
        from solitaire.session import SoloDeck
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.game = SoloDeck(Path(directory.name) / "results.tsv")
        self.addCleanup(self.game.shutdown)
        self.game.new_game("freecell", 0)
        self.window = SolitaireWindow(self.root, self.game)
        self.addCleanup(self.window.close)
        self.root.update()

    def test_freecell_drag_double_click_switch_and_undo(self):
        from unittest.mock import patch
        window = self.window
        layout = window.layout
        self.assertEqual(window.mode.get(), "FreeCell")
        self.assertEqual(len(window.canvas.find_withtag("card-face")), 52)
        self.assertFalse(window.canvas.find_withtag("card-back"))

        def event(rect):
            return SimpleNamespace(x=int(rect.x+10), y=int(rect.y+10))

        source, cell = event(layout.tableau(4, 5)), event(layout.cell(0))
        window._press(source)
        window._motion(cell)
        window._release(cell)
        self.assertEqual(self.game.cells[0].code, "Ac")
        window._double(cell)
        self.assertEqual(self.game.foundations[3][-1].code, "Ac")
        self.assertFalse(any(h.pile.kind == "foundation" for h in window.hits))
        window.undo()
        self.assertEqual(self.game.cells[0].code, "Ac")
        with patch("solitaire.gui.messagebox.askokcancel", side_effect=[False, True]):
            window.new_game("klondike-3")
            self.assertEqual(window.mode.get(), "FreeCell")
            window.new_game("klondike-3")
        self.assertEqual(len(self.game.tableau), 7)
        window._press(event(window.layout.stock()))
        self.assertEqual(len(self.game.waste), 3)
        self.assertEqual(self.game.statistics()["overall"]["abandoned"], 1)
        window.statistics()
        self.root.update()
        dialog = self.root.grab_current()
        self.assertIn("Statistics", dialog.title())
        dialog.destroy()

    def test_auto_finish_and_celebration(self):
        from solitaire.tests.test_session import ready_to_finish
        ready_to_finish(self.game)
        window = self.window
        window.render()
        window._check_finish()
        self.assertTrue(window.finishing)
        self.assertTrue(window.canvas.find_withtag("flight"))
        self.assertEqual(window.undo_button["state"], "disabled")
        # Run actual Tk event callbacks while keeping the test bounded.
        import time
        deadline = time.monotonic() + 10
        while window.finishing and time.monotonic() < deadline:
            self.root.update()
            time.sleep(.01)
        self.assertTrue(self.game.won)
        self.assertTrue(window.canvas.find_withtag("confetti"))
        self.assertEqual(self.game.statistics()["overall"]["won"], 1)
        window.new_game("freecell")
        self.assertFalse(window.canvas.find_withtag("confetti"))
        window.motion.set(False)
        ready_to_finish(self.game)
        window.render()
        window._check_finish()
        self.root.update()
        self.assertTrue(self.game.won)
        self.assertFalse(window.canvas.find_withtag("confetti"))
        self.assertEqual(self.game.victory["streak"], 2)

    def test_every_layout_and_click_targets(self):
        window = self.window
        self.root.geometry("800x620")
        self.root.update()
        for mode in self.game.games:
            with self.subTest(mode=mode):
                self.game.new_game(mode, 42)
                window.mode.set(self.game.games[mode])
                window.render()
                self.root.update()
                self.assertLessEqual(window.selector.winfo_rootx() + window.selector.winfo_width(),
                                     self.root.winfo_rootx()+800)
                self.assertTrue(window.hits)
                self.assertTrue(all(0 < hit.bounds.x < hit.bounds.x + hit.bounds.width
                                    <= window.canvas.winfo_width() for hit in window.hits))

                def click(rect):
                    window._press(SimpleNamespace(x=int(rect.x+10),
                        y=int(rect.y+10-window.canvas.canvasy(0))))

                if mode == "pyramid":
                    first = window.layout.slot(self.game.slots[24])
                    click(first)
                    self.assertTrue(window.canvas.find_withtag("selection"))
                    window._cancel_drag()
                    self.assertEqual(self.game.moves, 0)
                    click(first)
                    click(window.layout.slot(self.game.slots[25]))
                    self.assertEqual(self.game.progress["done"], 2)
                    window.undo()
                    self.assertEqual(self.game.progress["done"], 0)
                if mode == "tripeaks":
                    click(window.layout.stock())
                    click(window.layout.slot(self.game.slots[21]))
                    self.assertEqual(self.game.progress["done"], 1)
                    window.undo()
                    self.assertEqual(self.game.progress["done"], 0)
                if mode.startswith("spider"):
                    self.assertEqual(len(window.layout.targets()), 10)
                    click(window.layout.stock())
                    self.assertEqual(self.game.stock_count, 40)
                    window.undo()
                    self.assertEqual(self.game.stock_count, 50)
                if mode == "yukon":
                    self.assertTrue(window.canvas.find_withtag("card-back"))
                    click(window.layout.tableau(1, 1))
                    self.assertEqual(len(window.drag.cards), 5)
                    window._cancel_drag()


class ExitWindowTests(unittest.TestCase):
    def setUp(self):
        from solitaire.session import SoloDeck
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.game = SoloDeck(Path(directory.name) / "results.tsv")
        self.addCleanup(self.game.shutdown)
        self.addCleanup(self.destroy_root)
        self.root.withdraw()

    def destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def choose(self, label):
        def buttons(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Button):
                    yield child
                yield from buttons(child)

        def select():
            dialogs = [child for child in self.root.winfo_children()
                       if isinstance(child, tk.Toplevel)]
            for dialog in dialogs:
                for button in buttons(dialog):
                    if button["text"] == label:
                        button.invoke()
                        return
            for dialog in dialogs:
                dialog.destroy()
            self.fail(f"Missing choice: {label}")
        self.root.after(200, select)

    def test_close_and_exit_use_same_choices(self):
        self.game.new_game("klondike-3", 42)
        self.game.draw()
        window = SolitaireWindow(self.root, self.game)
        self.root.geometry("800x620")
        self.root.deiconify()
        self.root.update()
        self.assertTrue(window.exit_button.winfo_ismapped())
        self.assertLessEqual(window.exit_button.winfo_rootx() + window.exit_button.winfo_width(),
                             self.root.winfo_rootx() + 800)
        self.assertEqual(window.deal_button["text"], "New Game")
        self.choose("Cancel")
        self.root.tk.call(self.root.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(self.game.moves, 1)
        self.assertTrue(self.root.winfo_exists())
        self.choose("Save & Exit")
        window.exit_button.invoke()
        self.assertEqual(self.game.checkpoint()["game_id"], "klondike-3")
        self.assertEqual(self.game.statistics()["overall"]["played"], 0)

    def test_yukon_blocked_popup_dismiss_resume_and_undo(self):
        from unittest.mock import patch
        self.game.new_game("yukon", 17537)
        window = SolitaireWindow(self.root, self.game)
        self.root.deiconify()
        self.root.update()
        ace = window.layout.tableau(4, len(self.game.tableau[4]) - 1)
        self.choose("View Board")
        window._double(SimpleNamespace(x=int(ace.x+10), y=int(ace.y+10)))
        self.root.update()
        self.assertTrue(self.game.blocked)
        self.assertIn("No legal moves", window.status.get())
        with patch("solitaire.gui.choose_action") as dialog:
            window.render()
            window._check_finish()
            self.root.update()
            dialog.assert_not_called()
        window.close(save=True)
        self.game.resume()
        self.root = tk.Tk()
        self.root.withdraw()
        # Wait for the resumed table to load before scheduling the button click.
        from solitaire.gui import choose_action

        def undo_when_shown(*args):
            self.choose("Undo")
            return choose_action(*args)

        with patch("solitaire.gui.choose_action", side_effect=undo_when_shown):
            window = SolitaireWindow(self.root, self.game)
            self.root.deiconify()
            self.root.update()
        self.assertFalse(self.game.blocked)
        self.assertEqual(self.game.moves, 0)
        self.assertEqual(self.game.statistics()["overall"]["played"], 0)
        window.close()

    def test_startup_choices_and_exit_without_saving(self):
        from solitaire.gui import start_session
        self.game.new_game("spider-2", 42)
        self.game.draw()
        saved = self.game.save_exit()
        self.choose("Exit")
        self.assertFalse(start_session(self.root, self.game))
        self.assertEqual(self.game.checkpoint(), saved)
        self.choose("Resume")
        self.assertTrue(start_session(self.root, self.game))
        self.assertEqual(self.game.stock_count, 40)
        window = SolitaireWindow(self.root, self.game)
        self.root.deiconify()
        self.root.update()
        self.choose("Exit Without Saving")
        window.exit_button.invoke()
        self.assertIsNone(self.game.checkpoint())
        self.assertEqual(self.game.statistics()["overall"]["abandoned"], 1)

    def test_new_game_instead_of_saved_deal(self):
        from unittest.mock import patch
        from solitaire.gui import start_session
        self.game.new_game("pyramid", 42)
        self.game.draw()
        self.game.save_exit()
        self.choose("New Game")
        with patch("solitaire.gui.messagebox.askokcancel", return_value=True):
            self.assertTrue(start_session(self.root, self.game))
        self.assertEqual(self.game.game_id, "pyramid")
        self.assertNotEqual(self.game.seed, "42")
        self.assertEqual(self.game.moves, 0)
        self.assertFalse(self.game.active)
        self.assertIsNone(self.game.checkpoint())
