import unittest

from cards import Board, Card, Deck, InsufficientCardsError


class BoardTests(unittest.TestCase):
    def test_empty_board(self):
        board = Board()
        self.assertEqual(board.columns, ((), (), (), ()))
        self.assertEqual(board.column_count, 4)
        self.assertEqual(board.column_depths, (0, 0, 0, 0))
        self.assertEqual(board.max_depth, 0)
        self.assertEqual(len(board), 0)
        self.assertEqual(str(board).split(), ["1", "2", "3", "4"])

    def test_deal_entire_deck(self):
        deck = Deck()
        before = deck.cards
        board = Board()
        board.deal_row(deck)
        board.deal_rows(deck, 12)
        self.assertEqual(board.column_depths, (13,) * 4)
        self.assertEqual(board.max_depth, 13)
        self.assertEqual(len(board), 52)
        self.assertEqual(len(deck), 0)
        self.assertEqual(board.columns, tuple(before[i::4] for i in range(4)))

    def test_uneven_columns_and_move(self):
        board = Board(columns=3)
        first, second = Card("2", "s"), Card("A", "c")
        before = board.columns
        board.place(first, 0)
        board.place(second, 0)
        self.assertEqual(before, ((), (), ()))
        self.assertEqual(board.peek(0), second)
        board.move(0, 2)
        self.assertEqual(board.columns, ((first,), (), (second,)))
        board.place(Card("T", "d"), 2)
        lines = str(board).splitlines()
        self.assertEqual(lines[0].split(), ["1", "2", "3"])
        self.assertEqual(lines[1].split(), ["1", "(2s)", "(Ac)"])
        self.assertEqual(lines[2].split(), ["2", "(Td)"])
        self.assertEqual(board.pop(2), Card("T", "d"))
        self.assertEqual(board.column_depths, (1, 0, 1))

    def test_deal_one_card(self):
        deck, board = Deck(), Board(2)
        self.assertEqual(board.deal_to(deck, 1), Card("2", "s"))
        self.assertEqual(board.columns, ((), (Card("2", "s"),)))
        self.assertEqual(len(deck), 51)

    def test_failed_deal_is_atomic(self):
        deck, board = Deck(), Board()
        original_cards = deck.cards
        original_board = board.columns
        with self.assertRaises(InsufficientCardsError):
            board.deal_rows(deck, 14)
        self.assertEqual(deck.cards, original_cards)
        self.assertEqual(board.columns, original_board)
        board.deal_rows(deck, 0)
        self.assertEqual(deck.cards, original_cards)
        self.assertEqual(board.columns, original_board)
        with self.assertRaises(ValueError):
            board.deal_rows(deck, -1)
        with self.assertRaises(TypeError):
            board.deal_rows(deck, True)
        with self.assertRaises(InsufficientCardsError):
            board.deal_row(Deck([]))

    def test_invalid_column_does_not_remove_cards(self):
        deck, board = Deck(), Board()
        board.deal_to(deck, 0)
        before = board.columns
        for index in [-1, 4]:
            with self.subTest(index=index), self.assertRaises(IndexError):
                board.deal_to(deck, index)
            with self.assertRaises(IndexError):
                board.move(0, index)
        for index in [True, 1.0, "0"]:
            with self.subTest(index=index), self.assertRaises(TypeError):
                board.place(Card("A", "s"), index)
        self.assertEqual(len(deck), 51)
        self.assertEqual(board.columns, before)

    def test_empty_column_and_invalid_card(self):
        board = Board()
        with self.assertRaises(IndexError):
            board.peek(0)
        with self.assertRaises(IndexError):
            board.pop(0)
        with self.assertRaises(IndexError):
            board.move(0, 1)
        with self.assertRaises(TypeError):
            board.place("As", 0)
        self.assertEqual(len(board), 0)

    def test_invalid_board_sizes(self):
        for columns in [0, -1]:
            with self.assertRaises(ValueError):
                Board(columns)
        for columns in [False, 1.5, "4"]:
            with self.assertRaises(TypeError):
                Board(columns)
