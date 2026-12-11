from dataclasses import FrozenInstanceError
import unittest

from cards import Card, InvalidCardError


class CardTests(unittest.TestCase):
    def test_numeric_and_string_forms(self):
        self.assertEqual(Card("q", "D"), Card(12, 3))
        self.assertEqual(Card("T", "h").rank, 10)
        self.assertEqual(Card(14, 1).code, "As")
        self.assertEqual(str(Card("A", "s")), "(As)")
        self.assertEqual(repr(Card("A", "s")), "(As)")

    def test_all_cards_round_trip_and_are_unique(self):
        cards = [Card(rank, suit) for rank in range(2, 15) for suit in range(1, 5)]
        self.assertEqual(len(set(cards)), 52)
        for card in cards:
            with self.subTest(card=card):
                self.assertEqual(Card.from_code(card.code), card)
                self.assertEqual(Card.from_repr(repr(card)), card)
                self.assertEqual(hash(Card.from_code(card.code)), hash(card))
        self.assertEqual(Card.from_code("as"), Card.from_repr("(aS)"))

    def test_invalid_values(self):
        for args in [(1, 1), (15, 1), ("10", "s"), ("X", "h"), (2, 0), (2, 5), (2, "z")]:
            with self.subTest(args=args), self.assertRaises(InvalidCardError):
                Card(*args)

    def test_invalid_types(self):
        for args in [(2.0, 1), (True, 1), (2, False), (None, 3), (2, 1.5)]:
            with self.subTest(args=args), self.assertRaises(TypeError):
                Card(*args)

    def test_invalid_parsing(self):
        for code in ["", "A", "Asx", "(As)", "10s", "Xs", "Az", "As\n"]:
            with self.subTest(code=code), self.assertRaises(InvalidCardError):
                Card.from_code(code)
        for representation in ["As", "(As", "(Asx)", "x(As)", "(As)\n"]:
            with self.subTest(representation=representation), self.assertRaises(InvalidCardError):
                Card.from_repr(representation)
        with self.assertRaises(TypeError):
            Card.from_code(None)
        with self.assertRaises(TypeError):
            Card.from_repr(123)

    def test_immutable(self):
        card = Card("A", "s")
        with self.assertRaises(FrozenInstanceError):
            card.rank = 2
        with self.assertRaises(FrozenInstanceError):
            card.suit = 4
        self.assertNotEqual(card, Card("A", "c"))
        self.assertNotEqual(card, "As")
