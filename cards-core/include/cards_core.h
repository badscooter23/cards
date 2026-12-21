#ifndef CARDS_CORE_H
#define CARDS_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* A card value is 1..52; zero indicates failure or an absent card.
 * Ranks: 2..14 (ace high); suits: 1=spades, 2=hearts, 3=diamonds, 4=clubs. */
typedef uint8_t CardsCard;
typedef struct CardsDeck CardsDeck;
typedef struct CardsBoard CardsBoard;

CardsCard cards_card_new(uint8_t rank, uint8_t suit);
uint8_t cards_card_rank(CardsCard card);
uint8_t cards_card_suit(CardsCard card);
CardsCard cards_card_from_code(uint8_t rank, uint8_t suit);
uint8_t cards_card_rank_code(CardsCard card);
uint8_t cards_card_suit_code(CardsCard card);

/* Handles are owned by the caller. Free each exactly once, and do not
 * access a handle concurrently, after freeing it, or from another library. */
CardsDeck *cards_deck_new(void);
void cards_deck_free(CardsDeck *deck);
size_t cards_deck_len(const CardsDeck *deck);
bool cards_deck_shuffle(CardsDeck *deck, uint64_t seed);
CardsCard cards_deck_get(const CardsDeck *deck, size_t index);
CardsCard cards_deck_draw(CardsDeck *deck);

CardsBoard *cards_board_new(size_t columns);
void cards_board_free(CardsBoard *board);
size_t cards_board_columns(const CardsBoard *board);
size_t cards_board_depth(const CardsBoard *board, size_t column);
CardsCard cards_board_get(const CardsBoard *board, size_t column, size_t row);
bool cards_board_place(CardsBoard *board, size_t column, CardsCard card);
CardsCard cards_board_pop(CardsBoard *board, size_t column);
bool cards_board_move(CardsBoard *board, size_t source, size_t destination, size_t count);
CardsCard cards_board_deal(CardsBoard *board, CardsDeck *deck, size_t column);

#ifdef __cplusplus
}
#endif
#endif
