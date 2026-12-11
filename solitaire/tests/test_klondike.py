import unittest

from cards import Card, Deck
from solitaire import IllegalMoveError, Klondike


def arranged_deck(positions):
    """Place specified cards at draw indices, filling the rest uniquely."""
    chosen = {index: Card.from_code(code) for index, code in positions.items()}
    remaining = iter(card for card in Deck() if card not in chosen.values())
    return [chosen[i] if i in chosen else next(remaining) for i in range(52)]


def scenario(draw_count=1):
    # Initial visible cards are at these indices in the staggered deal.
    return Klondike(draw_count=draw_count, deck=arranged_deck({
        0: "Ah", 7: "2c", 13: "3d", 18: "4s",
        22: "Kd", 25: "Qs", 27: "7c", 1: "Ac",
        28: "As", 29: "2s", 30: "Ad",
    }))


def state(game):
    return (game.tableau, game.face_down, game.foundations,
            game.waste, game.stock_count, game.moves)


class KlondikeTests(unittest.TestCase):
    def test_initial_deal(self):
        ordered = Deck()
        game = Klondike(deck=ordered)
        self.assertEqual(len(ordered), 52)  # supplied deck is not consumed
        self.assertEqual(tuple(map(len, game.tableau)), tuple(range(1, 8)))
        self.assertEqual(game.face_down, tuple(range(7)))
        self.assertEqual(game.stock_count, 24)
        self.assertEqual(game.waste, ())
        self.assertEqual(game.foundations, ((),) * 4)
        for column, index in enumerate((0, 7, 13, 18, 22, 25, 27)):
            self.assertEqual(game.visible_column(column), (ordered.cards[index],))
        self.assertFalse(game.won)
        self.assertEqual(game.moves, 0)
        self.assertEqual(state(Klondike(seed=42)), state(Klondike(seed=42)))

    def test_invalid_setup(self):
        for count in (0, 2, 4, True, 1.0):
            with self.assertRaises(ValueError):
                Klondike(draw_count=count)
        for deck in ([], [Card("A", "s")] * 52):
            with self.assertRaises(ValueError):
                Klondike(deck=deck)
        with self.assertRaises(ValueError):
            Klondike(deck=Deck(), seed=1)

    def test_draw_one_recycle_and_undo(self):
        game = scenario()
        before = state(game)
        self.assertEqual(game.draw(), (Card.from_code("As"),))
        self.assertEqual(game.draw(), (Card.from_code("2s"),))
        game.undo()
        self.assertEqual(game.stock_count, 23)
        self.assertEqual(game.waste, (Card.from_code("As"),))
        game.undo()
        self.assertEqual(state(game), before)
        drawn = [game.draw()[0] for _ in range(24)]
        exhausted = state(game)
        self.assertEqual(game.draw(), ())
        self.assertEqual(game.stock_count, 24)
        self.assertEqual(game.waste, ())
        game.undo()
        self.assertEqual(state(game), exhausted)
        game.draw()
        self.assertEqual([game.draw()[0] for _ in range(24)], drawn)

    def test_draw_three_waste_order_and_partial_final_draw(self):
        game = scenario(3)
        self.assertEqual(tuple(card.code for card in game.draw()), ("As", "2s", "Ad"))
        game.waste_to_foundation()
        self.assertEqual(game.foundations[2], (Card.from_code("Ad"),))
        self.assertEqual(game.waste[-1], Card.from_code("2s"))
        for _ in range(7):
            game.draw()
        remaining = game.waste
        self.assertEqual(len(remaining), 23)
        game.draw()
        self.assertEqual(game.stock_count, 23)
        second_pass = []
        for _ in range(8):
            batch = game.draw()
            second_pass.extend(batch)
        self.assertEqual(len(batch), 2)
        self.assertEqual(tuple(second_pass), remaining)

    def test_tableau_run_reveal_and_undo(self):
        game = scenario()
        original = state(game)
        game.move_tableau(0, 1)
        self.assertEqual(tuple(card.code for card in game.visible_column(1)), ("2c", "Ah"))
        self.assertEqual(game.tableau[0], ())
        game.move_tableau(1, 2, 2)
        self.assertEqual(tuple(card.code for card in game.visible_column(2)), ("3d", "2c", "Ah"))
        self.assertEqual(game.face_down[1], 0)
        self.assertEqual(game.visible_column(1), (Card.from_code("Ac"),))
        game.undo()
        self.assertEqual(game.face_down[1], 1)
        game.undo()
        self.assertEqual(state(game), original)

    def test_only_king_can_fill_empty_column(self):
        game = scenario()
        game.move_tableau(0, 1)
        before = state(game)
        with self.assertRaises(IllegalMoveError):
            game.move_tableau(5, 0)
        self.assertEqual(state(game), before)
        game.move_tableau(5, 4)  # black queen onto red king
        game.move_tableau(4, 0, 2)
        self.assertEqual(tuple(card.code for card in game.tableau[0]), ("Kd", "Qs"))
        self.assertEqual(game.face_down[4], 3)

    def test_foundations_ace_low_and_return_to_tableau(self):
        game = scenario()
        game.tableau_to_foundation(0)
        self.assertEqual(game.foundations[1], (Card.from_code("Ah"),))
        game.foundation_to_tableau(2, 1)
        self.assertEqual(game.visible_column(1)[-1], Card.from_code("Ah"))
        self.assertEqual(game.foundations[1], ())
        game.tableau_to_foundation(1)
        game.draw()
        game.waste_to_foundation()
        game.draw()
        game.waste_to_foundation()
        self.assertEqual(tuple(card.code for card in game.foundations[0]), ("As", "2s"))
        self.assertEqual(game.waste, ())

    def test_waste_to_tableau(self):
        game = Klondike(deck=arranged_deck({0: "5s", 28: "4d"}))
        game.draw()
        game.waste_to_tableau(0)
        self.assertEqual(tuple(card.code for card in game.visible_column(0)), ("5s", "4d"))
        self.assertFalse(game.waste)
        game.undo()
        self.assertEqual(game.waste, (Card.from_code("4d"),))

    def test_illegal_moves_are_atomic(self):
        game = scenario()
        before = state(game)
        attempts = [
            lambda: game.move_tableau(1, 1),
            lambda: game.move_tableau(-1, 0),
            lambda: game.move_tableau(0, 7),
            lambda: game.move_tableau(1, 2, 2),  # includes a hidden card
            lambda: game.move_tableau(1, 2, 0),
            lambda: game.move_tableau(0, 2),  # rank/color mismatch
            lambda: game.tableau_to_foundation(1),  # not an ace
            lambda: game.waste_to_tableau(0),
            lambda: game.waste_to_foundation(),
            lambda: game.foundation_to_tableau(1, 0),
            lambda: game.undo(),
        ]
        for attempt in attempts:
            with self.assertRaises(IllegalMoveError):
                attempt()
            self.assertEqual(state(game), before)

    def test_same_color_and_king_on_ace_are_rejected(self):
        game = Klondike(deck=arranged_deck({0: "5s", 7: "4c", 13: "As", 18: "Kh"}))
        before = state(game)
        with self.assertRaises(IllegalMoveError):
            game.move_tableau(1, 0)
        with self.assertRaises(IllegalMoveError):
            game.move_tableau(3, 2)
        self.assertEqual(state(game), before)

    def test_complete_game_and_undo_win(self):
        # Construct a solvable deal: each column's exposed cards can be
        # sent to foundations in ascending rank order, then the stock too.
        sorted_cards = [Card(rank, suit) for rank in (14, *range(2, 14))
                        for suit in range(1, 5)]
        columns, offset = [], 0
        for size in range(1, 8):
            columns.append(list(reversed(sorted_cards[offset:offset + size])))
            offset += size
        opening = [columns[col][row] for row in range(7) for col in range(row, 7)]
        game = Klondike(deck=opening + sorted_cards[offset:])
        for column in range(7):
            while game.visible_column(column):
                game.tableau_to_foundation(column)
        while game.stock_count:
            game.draw()
            game.waste_to_foundation()
        self.assertTrue(game.won)
        self.assertEqual(tuple(map(len, game.foundations)), (13,) * 4)
        self.assertEqual(set(card for pile in game.foundations for card in pile), set(Deck()))
        with self.assertRaises(IllegalMoveError):
            game.draw()
        game.undo()
        self.assertFalse(game.won)
        game.waste_to_foundation()
        self.assertTrue(game.won)
