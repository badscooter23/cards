//! C-compatible API for Python ctypes, C/C++, and other native callers.
//!
//! Card IDs are values, never pointers. Deck and Board handles must be live
//! pointers returned by this library, used by one caller at a time, and freed
//! once. Null handles and out-of-range indices return failure.

use crate::{Board, Card, Deck, Suit};
use std::ptr;

fn card_id(card: Option<Card>) -> u8 {
    card.map(Card::id).unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn cards_card_new(rank: u8, suit: u8) -> u8 {
    card_id(Suit::from_number(suit).and_then(|s| Card::new(rank, s).ok()))
}

#[no_mangle]
pub extern "C" fn cards_card_rank(id: u8) -> u8 {
    Card::from_id(id).map(Card::rank).unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn cards_card_suit(id: u8) -> u8 {
    Card::from_id(id).map(|c| c.suit() as u8).unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn cards_card_from_code(rank: u8, suit: u8) -> u8 {
    let bytes = [rank, suit];
    card_id(
        std::str::from_utf8(&bytes)
            .ok()
            .and_then(|s| s.parse().ok()),
    )
}

#[no_mangle]
pub extern "C" fn cards_card_rank_code(id: u8) -> u8 {
    Card::from_id(id).map(|c| c.rank_code() as u8).unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn cards_card_suit_code(id: u8) -> u8 {
    Card::from_id(id)
        .map(|c| c.suit().code() as u8)
        .unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn cards_deck_new() -> *mut Deck {
    Box::into_raw(Box::new(Deck::standard()))
}

/// # Safety
/// The handle must be null or a live, exclusively owned deck handle.
#[no_mangle]
pub unsafe extern "C" fn cards_deck_free(deck: *mut Deck) {
    if !deck.is_null() {
        drop(Box::from_raw(deck));
    }
}

/// # Safety
/// The handle must be null or a live deck handle.
#[no_mangle]
pub unsafe extern "C" fn cards_deck_len(deck: *const Deck) -> usize {
    deck.as_ref().map(Deck::len).unwrap_or(0)
}

/// # Safety
/// The handle must be null or a live, exclusively borrowed deck handle.
#[no_mangle]
pub unsafe extern "C" fn cards_deck_shuffle(deck: *mut Deck, seed: u64) -> bool {
    if let Some(deck) = deck.as_mut() {
        deck.shuffle(seed);
        true
    } else {
        false
    }
}

/// # Safety
/// The handle must be null or a live deck handle.
#[no_mangle]
pub unsafe extern "C" fn cards_deck_get(deck: *const Deck, index: usize) -> u8 {
    card_id(deck.as_ref().and_then(|d| d.cards().get(index).copied()))
}

/// # Safety
/// The handle must be null or a live, exclusively borrowed deck handle.
#[no_mangle]
pub unsafe extern "C" fn cards_deck_draw(deck: *mut Deck) -> u8 {
    card_id(deck.as_mut().and_then(|d| d.draw().ok()))
}

#[no_mangle]
pub extern "C" fn cards_board_new(columns: usize) -> *mut Board {
    Board::new(columns)
        .map(|b| Box::into_raw(Box::new(b)))
        .unwrap_or(ptr::null_mut())
}

/// # Safety
/// The handle must be null or a live, exclusively owned board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_free(board: *mut Board) {
    if !board.is_null() {
        drop(Box::from_raw(board));
    }
}

/// # Safety
/// The handle must be null or a live board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_columns(board: *const Board) -> usize {
    board.as_ref().map(|b| b.columns().len()).unwrap_or(0)
}

/// # Safety
/// The handle must be null or a live board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_depth(board: *const Board, column: usize) -> usize {
    board
        .as_ref()
        .and_then(|b| b.column(column).ok())
        .map(<[Card]>::len)
        .unwrap_or(0)
}

/// # Safety
/// The handle must be null or a live board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_get(board: *const Board, column: usize, row: usize) -> u8 {
    card_id(
        board
            .as_ref()
            .and_then(|b| b.column(column).ok())
            .and_then(|c| c.get(row).copied()),
    )
}

/// # Safety
/// The handle must be null or a live, exclusively borrowed board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_place(board: *mut Board, column: usize, id: u8) -> bool {
    match (board.as_mut(), Card::from_id(id)) {
        (Some(board), Ok(card)) => board.place(column, card).is_ok(),
        _ => false,
    }
}

/// # Safety
/// The handle must be null or a live, exclusively borrowed board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_pop(board: *mut Board, column: usize) -> u8 {
    card_id(board.as_mut().and_then(|b| b.pop(column).ok()))
}

/// # Safety
/// The handle must be null or a live, exclusively borrowed board handle.
#[no_mangle]
pub unsafe extern "C" fn cards_board_move(
    board: *mut Board,
    source: usize,
    destination: usize,
    count: usize,
) -> bool {
    board
        .as_mut()
        .map(|b| b.move_run(source, destination, count).is_ok())
        .unwrap_or(false)
}

/// # Safety
/// Both handles must be null or live, exclusively borrowed handles.
#[no_mangle]
pub unsafe extern "C" fn cards_board_deal(board: *mut Board, deck: *mut Deck, column: usize) -> u8 {
    match (board.as_mut(), deck.as_mut()) {
        (Some(board), Some(deck)) => card_id(board.deal_to(deck, column).ok()),
        _ => 0,
    }
}
