from random import Random
import unittest

from cards import Card, Deck, InsufficientCardsError


class DeckTests(unittest.TestCase):
    def test_standard_deck(self):
        deck = Deck()
        self.assertEqual(len(deck), 52)
        self.assertEqual(len(set(deck)), 52)
        self.assertEqual(deck.cards[0], Card("2", "s"))
        self.assertEqual(deck.cards[12], Card("A", "s"))
        self.assertEqual(deck.cards[13], Card("2", "h"))
        self.assertEqual(deck.cards[-1], Card("A", "c"))

    def test_custom_deck_copies_source(self):
        card = Card("A", "s")
        source = [card, card]
        deck = Deck(iter(source))
        source.clear()
        self.assertEqual(deck.cards, (card, card))
        self.assertEqual(len(Deck([])), 0)
        with self.assertRaises(TypeError):
            Deck(["As"])

    def test_peek_draw_and_deal(self):
        deck = Deck()
        original = deck.cards
        self.assertEqual(deck.peek(), original[0])
        self.assertEqual(len(deck), 52)
        self.assertEqual(deck.draw(), original[0])
        self.assertEqual(deck.deal(3), list(original[1:4]))
        self.assertEqual(deck.deal(0), [])
        self.assertEqual(deck.cards, original[4:])
        self.assertEqual(len(original), 52)

    def test_seeded_shuffle_preserves_cards(self):
        first, second = Deck(), Deck()
        original = first.cards
        first.shuffle(Random(42))
        second.shuffle(Random(42))
        self.assertEqual(first.cards, second.cards)
        self.assertNotEqual(first.cards, original)
        self.assertCountEqual(first.cards, original)
        first.shuffle()
        self.assertCountEqual(first.cards, original)

    def test_insufficient_cards_does_not_mutate(self):
        deck = Deck([Card("A", "s")])
        before = deck.cards
        with self.assertRaises(InsufficientCardsError):
            deck.deal(2)
        self.assertEqual(deck.cards, before)
        deck.draw()
        with self.assertRaises(InsufficientCardsError):
            deck.draw()
        with self.assertRaises(InsufficientCardsError):
            deck.peek()
        self.assertEqual(deck.deal(0), [])

    def test_invalid_counts_do_not_mutate(self):
        deck = Deck()
        before = deck.cards
        with self.assertRaises(ValueError):
            deck.deal(-1)
        for count in [True, 1.0, "1", None]:
            with self.subTest(count=count), self.assertRaises(TypeError):
                deck.deal(count)
        self.assertEqual(deck.cards, before)


class CompositionTests(unittest.TestCase):
    def test_suit_copies_and_card_frequencies(self):
        self.assertEqual(Deck.from_suits("shdc").cards, Deck().cards)
        for suits, copies in [("s", 8), ("sh", 4), ("shdc", 2)]:
            deck = Deck.from_suits(suits, copies)
            self.assertEqual(len(deck), 104)
            self.assertEqual(deck.cards.count(Card("A", "s")), copies)
            self.assertTrue(deck.same_cards(Deck(reversed(deck.cards))))
            self.assertFalse(deck.same_cards(Deck([deck.cards[1], *deck.cards[1:]])))
        with self.assertRaises(ValueError):
            Deck.from_suits("s", -1)
