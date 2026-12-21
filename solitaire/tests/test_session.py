"""Desktop integration checks using the same Rust executable as the web preview."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from solitaire import IllegalMoveError
from solitaire.layout import Hit, Pile, Rect, TableLayout, hit_test
from solitaire.results import duration, victory_lines
from solitaire.session import SoloDeck


def ready_to_finish(game):
    """Replay FreeCell #0 up to the last 19 automatic foundation moves.

    Each move names the source and destination (one-based tableau, cell or
    foundation), followed by an optional run length.
    """
    moves = """
    t5f4 t3f1 t4t3 t8t4 t4t82 t2t8 t5t8 t3t52 t3t8 t8t36 t6c1 t6f2 t4t6
    t4f2 t6t82 t6t2 t7t6 t7f4 t6t82 t8t75 t8c4 t8f3 t4t1 t1t42 t3t17 t1t58
    t1c3 c1t1 t1t22 t3t2 c4t3 t3t62 t3t6 t5t311 t5f3 t3f3 t2f3 t5t8 t5f2
    t4t53 t4f4 c3f4 t7t46 t7f4 t1c3 t1f2 t2t14 t2f2 t2t6 t1t85 t5t63 t2t5
    t2f1 t5f1 t3f1 t8f1 t3f3 c3f3 t8f2 t6f1 t3f4 t8f1 t6f2 t3f3 t8f2 t6f1
    t4f3 t6f3 t4f1 t6f1 t8t23 t2t74 t7t15
    """
    def pile(code):
        kind = {"t": "tableau", "c": "cell", "f": "foundation"}[code[0]]
        return Pile(kind, int(code[1]) - (0 if kind == "foundation" else 1))

    game.new_game("freecell", 0)
    for move in moves.split():
        game.move(Hit(pile(move[:2]), Rect(0, 0, 1, 1), int(move[4:] or 1)), pile(move[2:4]))


class DesktopSessionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "results.tsv"
        self.game = SoloDeck(self.path)
        self.addCleanup(self.game.shutdown)

    def test_registry_deals_undo_and_close(self):
        game = self.game
        self.assertEqual(set(game.games), {"klondike-1", "klondike-3", "freecell", "yukon",
                                           "tripeaks", "pyramid", "spider-1", "spider-2", "spider-4"})
        for draw in (1, 3):
            game.new_game(f"klondike-{draw}", 42)
            self.assertEqual(game.face_down, tuple(range(7)))
            self.assertEqual([c[-1].code for c in game.tableau], "8s Ah 5c 7h 9d 8d Jc".split())
            self.assertEqual([c.code for c in game.draw()], ["5d", "4h", "Jd"][:draw])
            game.undo()
            self.assertEqual(game.stock_count, 24)
            self.assertTrue(game.active)
        game.new_game("freecell", 42)
        self.assertEqual(tuple(map(len, game.tableau)), (7, 7, 7, 7, 6, 6, 6, 6))
        self.assertEqual(game.cells, (None,) * 4)
        self.assertEqual([c[-1].code for c in game.tableau], "Kd Ts Qs Js Qh Ks 4s Td".split())
        self.assertFalse(game.active)
        self.assertEqual(game.statistics()["overall"]["abandoned"], 2)
        game.close()
        game.close()
        self.assertEqual(len(self.path.read_text().splitlines()), 2)

    def test_rejected_move_does_not_change_board(self):
        game = self.game
        game.new_game("freecell", 42)
        source = Hit(Pile("tableau", 0), Rect(0, 0, 1, 1))
        initial = game.tableau
        game.move(source, Pile("cell", 0))
        with self.assertRaises(IllegalMoveError):
            game.move(source, Pile("cell", 0))
        self.assertEqual(game.moves, 1)
        self.assertEqual(game.cells[0], initial[0][-1])
        game.undo()
        self.assertEqual(game.tableau, initial)
        self.assertIsNone(game.cells[0])
        game.close()
        self.assertEqual(game.statistics()["overall"]["abandoned"], 1)

    def test_finish_streak_and_record_once(self):
        game = self.game
        for streak in (1, 2):
            ready_to_finish(game)
            self.assertEqual(len(game.auto_finish), 19)
            for action in game.auto_finish:
                game.action(action)
            self.assertTrue(game.won)
            self.assertEqual(game.victory, {"streak": streak, "previous_best": streak - 1})
            self.assertIn("win", victory_lines("FreeCell", game.victory)[0])
        game.close()
        self.assertEqual(game.statistics()["overall"]["won"], 2)
        self.assertEqual(game.statistics()["overall"]["longest_streak"], 2)

    def test_results_format(self):
        self.assertEqual(duration(None), "—")
        self.assertEqual(duration(3612), "60:12")
        lines = victory_lines("FreeCell", {"streak": 5, "previous_best": 5})
        self.assertIn("5 wins in a row", lines[0])
        self.assertIn("matched", lines[-1])

    def test_freecell_targets_at_each_card_size(self):
        for size in ("compact", "standard", "large"):
            layout = TableLayout(780, 510, [7]*4 + [6]*4, [0]*8, size, cells=4)
            self.assertLess(layout.x(7) + layout.card_width, 780)
            for i in range(8):
                rect = layout.slot(i, layout.top)
                expected = Pile("cell", i) if i < 4 else Pile("foundation", i-3)
                self.assertEqual(hit_test(layout.targets(), rect.x+1, rect.y+1).pile, expected)
                self.assertEqual(hit_test(layout.targets(), rect.x+1, layout.tableau_y).pile,
                                 Pile("tableau", i))

    def test_seeded_wins_across_layouts(self):
        """Replay through the public bridge. Dash draws, w means waste.

        Slot and column indices start at zero. For Yukon, t and f name the
        destination pile and x gives the number of cards carried.
        """
        replays = [
            ("tripeaks", 2, """
              20 21 23 11 22 24 - 19 10 14 4 26 13 27 17 - - 12 6 25 15
              16 18 7 - 5 1 - 9 3 - 0 - - 8 - - - - - - 2
            """),
            ("pyramid", 19, """
              25 21+22 26+27 20+23 16+24 17 11 18+19 - 12+w - - - - - - - -
              7+w - - - - 14+w - - w - - - - 13+w 8+15 - - - - - - - - -
              9+w - - - 4+w - - 5+w - 10+w 6+w 2+w 3+w - - 1+w - - - - - - - - 0+w
            """),
            ("yukon", 5, """
              1f3 4t0x3 4f2 0f2 4f1 0t4x3 2t0 6t1x3 5t0 3t4x2 6t4 3t6x3 4t3x7
              4f2 5f2 5f3 3f3 5f3 4t6 1t4x4 1f2 2t1x4 3t2x7 4t3x5 2t6x3 1t4x3
              6t1x8 1t6x5 1t3x5 6t1x6 6t0 6t2 2t6x6 1t0x7 1f4 4f4 5f4 6t1x7
              3t5x11 5t3x12 5f4 2f4 3f4 1f4 3f4 5f1 6f1 0f1 0f3 6f2 3t5x11 5t4x5
              5f1 0f1 5f3 0f3 5f1 0f1 5f3 4f3 5f1 4f1 5f3 4t6x4 6t4x2 5t6
            """),
        ]

        def pick(code):
            return {"kind": "waste"} if code == "w" else {"kind": "slot", "index": int(code)}

        game = self.game
        for name, seed, moves in replays:
            game.new_game(name, seed)
            for move in moves.split():
                self.assertFalse(game.blocked)
                if move == "-":
                    game.draw()
                elif name == "tripeaks":
                    game.action({"kind": "play", "index": int(move)})
                elif name == "pyramid":
                    first, _, second = move.partition("+")
                    game.action({"kind": "remove", "first": pick(first),
                                 "second": pick(second) if second else None})
                else:
                    step, _, count = move.partition("x")
                    target = "tableau" if step[1] == "t" else "foundation"
                    game.move(Hit(Pile("tableau", int(step[0])), Rect(0, 0, 1, 1),
                                  int(count or 1)), Pile(target, int(step[2])))
            if name == "yukon":
                self.assertEqual(len(game.auto_finish), 18)
            for step in game.auto_finish:
                game.action(step)
            self.assertTrue(game.won)
            self.assertEqual(game.progress["done"], game.progress["total"])
            self.assertEqual(game.victory["streak"], 1)
        self.assertEqual(game.statistics()["overall"]["current_streak"], 3)

    def test_spider_wins_from_the_initial_deal_and_separate_streaks(self):
        # First line is the seed. A dash deals a row. 3>4x2 moves two
        # cards from column 3 to 4 (zero-based), defaulting to one card.
        game = self.game
        for suits in (1, 2, 4):
            mode = f"spider-{suits}"
            fixture = Path(__file__).parent / "deals" / f"{mode}.txt"
            seed, *moves = fixture.read_text().split()
            game.new_game(mode, seed)
            for move in moves:
                if move == "-":
                    game.draw()
                else:
                    columns, _, count = move.partition("x")
                    source, target = map(int, columns.split(">"))
                    game.move(Hit(Pile("tableau", source), Rect(0, 0, 1, 1), int(count or 1)),
                              Pile("tableau", target))
                self.assertEqual(sum(map(len, game.tableau)) + game.stock_count
                                 + 13 * len(game.completed_runs), 104)
            self.assertTrue(game.won)
            self.assertEqual(game.progress, {"done": 8, "total": 8, "unit": "runs"})
            self.assertEqual(game.victory, {"streak": 1, "previous_best": 0})
            self.assertEqual(game.moves, len(moves))
        stats = game.statistics()
        self.assertEqual(stats["overall"]["won"], 3)
        for mode in stats["games"]:
            self.assertEqual(mode["summary"]["won"], int(mode["id"].startswith("spider-")))
