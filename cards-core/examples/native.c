#include "cards_core.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    CardsCard ace = cards_card_from_code('A', 's');
    assert(cards_card_rank(ace) == 14 && cards_card_suit(ace) == 1);
    CardsDeck *deck = cards_deck_new();
    CardsBoard *board = cards_board_new(4);
    assert(deck && board);
    assert(cards_deck_len(deck) == 52);
    assert(cards_deck_shuffle(deck, 42));
    for (size_t i = 0; i < 52; ++i) assert(cards_board_deal(board, deck, i % 4));
    assert(cards_deck_len(deck) == 0);
    for (size_t col = 0; col < 4; ++col) {
        assert(cards_board_depth(board, col) == 13);
    }
    puts("C client dealt 52 Rust-core cards into four columns.");
    cards_board_free(board);
    cards_deck_free(deck);
    return 0;
}
