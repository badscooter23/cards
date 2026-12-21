"""Round trips through independent desktop bridge processes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from solitaire import IllegalMoveError
from solitaire.session import SoloDeck


def snapshot(game):
    return (game.game_id, game.seed, game.moves, game.active, game.tableau,
            game.foundations, game.cells, game.stock_count, game.waste,
            game.slots, game.completed_runs, game.recycles_left, game.progress,
            game.blocked, game.auto_finish)


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stats = Path(tmp.name) / "results.tsv"
        self.path = self.stats.with_suffix(".checkpoint.json")

    def test_all_modes_restore_the_deal_and_undo_history(self):
        steps = {
            "freecell": {"kind": "move", "source": {"kind": "tableau", "index": 0},
                         "target": {"kind": "cell", "index": 1}, "count": 1},
            "yukon": {"kind": "move", "source": {"kind": "tableau", "index": 1},
                      "target": {"kind": "foundation", "index": 3}, "count": 1},
            "pyramid": {"kind": "remove", "first": {"kind": "slot", "index": 24},
                        "second": {"kind": "slot", "index": 25}},
            "tripeaks": {"kind": "play", "index": 21},
        }
        game = SoloDeck(self.stats)
        try:
            for mode in game.games:
                with self.subTest(mode=mode):
                    game.new_game(mode, 5 if mode == "yukon" else 42)
                    if mode == "tripeaks":
                        game.draw()
                    before = snapshot(game)
                    game.action(steps.get(mode, {"kind": "draw"}))
                    after = snapshot(game)
                    metadata = game.save_exit()
                    self.assertEqual(metadata["game_id"], mode)
                    self.assertEqual(metadata["moves"], game.moves)
                    game.shutdown()
                    game = SoloDeck(self.stats)
                    self.assertEqual(game.checkpoint(), metadata)
                    self.assertEqual(game.statistics()["overall"]["played"], 0)
                    game.resume()
                    self.assertIsNone(game.checkpoint())
                    self.assertEqual(snapshot(game), after)
                    game.undo()
                    self.assertEqual(game.tableau, before[4])
                    self.assertEqual(game.moves, before[2])
                    # Leaving an acted-on game counts even after undo. Use
                    # independent profiles so rows from one mode cannot mask another.
                    game.close()
                    self.assertEqual(game.statistics()["overall"]["abandoned"], 1)
                    self.stats = self.stats.with_name(mode + ".tsv")
                    game.shutdown()
                    game = SoloDeck(self.stats)
        finally:
            game.shutdown()

    def test_discard_requires_confirmation_and_records_only_once(self):
        game = SoloDeck(self.stats)
        self.addCleanup(game.shutdown)
        game.new_game("klondike-3", 2**64 - 1)
        game.draw()
        game.undo()
        game.save_exit()
        saved = game.checkpoint()
        self.assertEqual(saved["moves"], 0)
        self.assertTrue(saved["active"])
        with self.assertRaises(IllegalMoveError):
            game.new_game("yukon")
        with self.assertRaises(IllegalMoveError):
            game.new_game("bad-id", discard_saved=True)
        self.assertEqual(game.checkpoint(), saved)
        game.new_game("yukon", discard_saved=True)
        self.assertIsNone(game.checkpoint())
        self.assertFalse(game.active)
        self.assertEqual(game.moves, 0)
        game.close()
        game.close()
        self.assertEqual(game.statistics()["overall"]["abandoned"], 1)

    def test_saved_undo_branch_and_elapsed_exclude_time_away(self):
        game = SoloDeck(self.stats)
        self.addCleanup(game.shutdown)
        game.new_game("klondike-1", 42)
        game.draw()
        game.draw()
        game.undo()
        game.save_exit()
        data = json.loads(self.path.read_text())
        self.assertEqual(data["actions"], [{"kind": "draw"}])
        self.assertNotIn("tableau", data)
        data["elapsed_ms"] = 137000
        self.path.write_text(json.dumps(data))
        self.assertEqual(game.checkpoint()["elapsed"], 137)
        game.resume()
        self.assertIn(game.elapsed, (137, 138))
        self.assertEqual(game.moves, 1)
        game.save_exit()
        game.resume()
        game.close()
        self.assertEqual(game.statistics()["overall"]["played"], 1)
        self.assertIn(game.statistics()["overall"]["total_seconds"], (137, 138))

    def test_damaged_save_is_preserved_until_explicit_discard(self):
        self.path.write_text("invalid")
        game = SoloDeck(self.stats)
        self.addCleanup(game.shutdown)
        self.assertIn("error", game.checkpoint())
        with self.assertRaises(IllegalMoveError):
            game.resume()
        self.assertEqual(self.path.read_text(), "invalid")
        game.new_game("freecell", discard_saved=True)
        self.assertIsNone(game.checkpoint())
        self.assertFalse(self.stats.exists())

    def test_failed_save_keeps_live_game_and_previous_checkpoint(self):
        first = SoloDeck(self.stats)
        second = SoloDeck(self.stats)
        self.addCleanup(first.shutdown)
        self.addCleanup(second.shutdown)
        first.new_game("freecell", 123)
        second.new_game("spider-4", 42)
        second.draw()
        expected = snapshot(second)
        saved = first.save_exit()
        with self.assertRaises(IllegalMoveError):
            second.save_exit()
        self.assertEqual(first.checkpoint(), saved)
        first.resume()
        first.close()
        second.save_exit()
        second.resume()
        self.assertEqual(snapshot(second), expected)
        self.assertFalse(self.stats.exists())

    def test_eof_preserves_unfinished_game_and_no_duplicate_result(self):
        first = SoloDeck(self.stats)
        first.new_game("pyramid", 42)
        for _ in range(25):
            first.draw()
        before = snapshot(first)
        first.shutdown()
        second = SoloDeck(self.stats)
        self.addCleanup(second.shutdown)
        second.resume()
        self.assertEqual(snapshot(second), before)
        self.assertEqual(second.recycles_left, 1)
        second.undo()
        self.assertEqual(second.recycles_left, 2)
        second.close()
        self.assertIsNone(second.checkpoint())
        self.assertEqual(second.statistics()["overall"]["abandoned"], 1)
