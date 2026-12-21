"""Run with the path to the compiled cards-core shared library."""

import sys
from cards_native import CardsLibrary

api = CardsLibrary(sys.argv[1])
assert api.code(api.card("As")) == "As"
with api.deck() as deck, api.board(4) as board:
    assert len(deck) == 52
    deck.shuffle(42)
    original = deck.cards
    assert len(set(original)) == 52
    for i in range(52):
        board.deal_to(deck, i % 4)
    assert not len(deck)
    assert tuple(map(len, board.columns)) == (13,) * 4
    assert board.columns == tuple(original[i::4] for i in range(4))
    board.move(0, 1)
    assert tuple(map(len, board.columns)) == (12, 14, 13, 13)
    print("Python client used the native Rust core for cards, decks, and boards.")
