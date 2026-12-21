//! Portable card primitives. No game rules, UI, or third-party dependencies.
//! Card IDs 1..=52 are suit-major, matching the Python deck order.

pub mod ffi;
mod slots;
pub use slots::SlotBoard;

use std::fmt;
use std::str::FromStr;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[repr(u8)]
pub enum Suit {
    Spades = 1,
    Hearts = 2,
    Diamonds = 3,
    Clubs = 4,
}

impl Suit {
    pub const ALL: [Self; 4] = [Self::Spades, Self::Hearts, Self::Diamonds, Self::Clubs];

    pub fn from_number(value: u8) -> Option<Self> {
        Self::ALL.get(value.checked_sub(1)? as usize).copied()
    }

    pub fn code(self) -> char {
        ['s', 'h', 'd', 'c'][self as usize - 1]
    }

    pub fn is_red(self) -> bool {
        matches!(self, Self::Hearts | Self::Diamonds)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidCard,
    InvalidColumn,
    EmptyPile,
    InsufficientCards,
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::InvalidCard => "invalid playing card",
            Self::InvalidColumn => "invalid board column",
            Self::EmptyPile => "pile is empty",
            Self::InsufficientCards => "not enough cards",
        })
    }
}

impl std::error::Error for Error {}

/// Standard card, with rank 2..=14 (ace high) and suit 1..=4.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[repr(transparent)]
pub struct Card(u8);

impl Card {
    pub fn new(rank: u8, suit: Suit) -> Result<Self, Error> {
        if !(2..=14).contains(&rank) {
            return Err(Error::InvalidCard);
        }
        Ok(Self((suit as u8 - 1) * 13 + rank - 1))
    }

    pub fn from_id(id: u8) -> Result<Self, Error> {
        if (1..=52).contains(&id) {
            Ok(Self(id))
        } else {
            Err(Error::InvalidCard)
        }
    }

    pub fn id(self) -> u8 {
        self.0
    }

    pub fn rank(self) -> u8 {
        (self.0 - 1) % 13 + 2
    }

    pub fn suit(self) -> Suit {
        Suit::ALL[((self.0 - 1) / 13) as usize]
    }

    pub fn rank_code(self) -> char {
        "23456789TJQKA".as_bytes()[(self.rank() - 2) as usize] as char
    }

    pub fn code(self) -> String {
        format!("{}{}", self.rank_code(), self.suit().code())
    }
}

impl FromStr for Card {
    type Err = Error;

    fn from_str(code: &str) -> Result<Self, Error> {
        let bytes = code.as_bytes();
        if bytes.len() != 2 {
            return Err(Error::InvalidCard);
        }
        let rank = b"23456789TJQKA"
            .iter()
            .position(|r| *r == bytes[0].to_ascii_uppercase())
            .ok_or(Error::InvalidCard)? as u8
            + 2;
        let suit = b"shdc"
            .iter()
            .position(|s| *s == bytes[1].to_ascii_lowercase())
            .ok_or(Error::InvalidCard)?;
        Self::new(rank, Suit::ALL[suit])
    }
}

impl fmt::Display for Card {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}{}", self.rank_code(), self.suit().code())
    }
}

/// An owned sequence. The first card is the top of the deck.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Deck(Vec<Card>);

impl Deck {
    pub fn standard() -> Self {
        Self((1..=52).map(|id| Card::from_id(id).unwrap()).collect())
    }

    /// Ordered suit packs. Repeating the complete sequence preserves deck order.
    pub fn from_suits(suits: &[Suit], copies: usize) -> Self {
        let mut cards = Vec::new();
        for _ in 0..copies {
            for &suit in suits {
                cards.extend((2..=14).map(|rank| Card::new(rank, suit).unwrap()));
            }
        }
        Self(cards)
    }

    /// Compare deck contents including multiplicity, irrespective of order.
    pub fn same_cards(&self, other: &Deck) -> bool {
        fn counts(deck: &Deck) -> [usize; 52] {
            let mut counts = [0; 52];
            for card in deck.cards() {
                counts[card.id() as usize - 1] += 1;
            }
            counts
        }
        self.len() == other.len() && counts(self) == counts(other)
    }

    pub fn new(cards: Vec<Card>) -> Self {
        Self(cards)
    }

    pub fn cards(&self) -> &[Card] {
        &self.0
    }

    pub fn len(&self) -> usize {
        self.0.len()
    }

    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    pub fn peek(&self) -> Option<Card> {
        self.0.first().copied()
    }

    pub fn draw(&mut self) -> Result<Card, Error> {
        self.deal(1).map(|cards| cards[0])
    }

    pub fn deal(&mut self, count: usize) -> Result<Vec<Card>, Error> {
        if count > self.len() {
            return Err(Error::InsufficientCards);
        }
        Ok(self.0.drain(..count).collect())
    }

    /// Deterministic Fisher-Yates shuffle using SplitMix64 and rejection sampling.
    /// Identical seeds mean identical deals across platforms and bindings.
    pub fn shuffle(&mut self, seed: u64) {
        let mut rng = SplitMix64(seed);
        for i in (1..self.len()).rev() {
            let j = rng.below((i + 1) as u64) as usize;
            self.0.swap(i, j);
        }
    }
}

struct SplitMix64(u64);

impl SplitMix64 {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e3779b97f4a7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }

    fn below(&mut self, bound: u64) -> u64 {
        let threshold = bound.wrapping_neg() % bound;
        loop {
            let value = self.next();
            if value >= threshold {
                return value % bound;
            }
        }
    }
}

/// A game-neutral, arbitrary-column tableau. The last card is exposed.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Board(Vec<Vec<Card>>);

impl Board {
    pub fn new(columns: usize) -> Result<Self, Error> {
        if columns == 0 {
            return Err(Error::InvalidColumn);
        }
        let mut board = Vec::new();
        board
            .try_reserve_exact(columns)
            .map_err(|_| Error::InvalidColumn)?;
        board.resize_with(columns, Vec::new);
        Ok(Self(board))
    }

    pub fn columns(&self) -> &[Vec<Card>] {
        &self.0
    }

    pub fn column(&self, index: usize) -> Result<&[Card], Error> {
        self.0
            .get(index)
            .map(Vec::as_slice)
            .ok_or(Error::InvalidColumn)
    }

    pub fn place(&mut self, index: usize, card: Card) -> Result<(), Error> {
        self.0
            .get_mut(index)
            .ok_or(Error::InvalidColumn)?
            .push(card);
        Ok(())
    }

    pub fn pop(&mut self, index: usize) -> Result<Card, Error> {
        self.0
            .get_mut(index)
            .ok_or(Error::InvalidColumn)?
            .pop()
            .ok_or(Error::EmptyPile)
    }

    pub fn take_run(&mut self, index: usize, count: usize) -> Result<Vec<Card>, Error> {
        let column = self.0.get_mut(index).ok_or(Error::InvalidColumn)?;
        let split = column
            .len()
            .checked_sub(count)
            .ok_or(Error::InsufficientCards)?;
        Ok(column.split_off(split))
    }

    pub fn append_run(&mut self, index: usize, cards: Vec<Card>) -> Result<(), Error> {
        self.0
            .get_mut(index)
            .ok_or(Error::InvalidColumn)?
            .extend(cards);
        Ok(())
    }

    pub fn move_run(
        &mut self,
        source: usize,
        destination: usize,
        count: usize,
    ) -> Result<(), Error> {
        self.column(destination)?;
        let cards = self.take_run(source, count)?;
        self.append_run(destination, cards)
    }

    pub fn deal_to(&mut self, deck: &mut Deck, index: usize) -> Result<Card, Error> {
        self.column(index)?;
        let card = deck.draw()?;
        self.place(index, card)?;
        Ok(card)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    #[test]
    fn all_cards_round_trip() {
        let deck = Deck::standard();
        assert_eq!(deck.cards().iter().collect::<HashSet<_>>().len(), 52);
        for card in deck.cards() {
            assert_eq!(card.code().parse::<Card>(), Ok(*card));
            assert_eq!(Card::new(card.rank(), card.suit()), Ok(*card));
        }
        assert_eq!(deck.cards()[12].code(), "As");
        assert_eq!("qD".parse::<Card>().unwrap().code(), "Qd");
        assert!("10s".parse::<Card>().is_err());
        assert!(Card::from_id(0).is_err());
    }

    #[test]
    fn shuffle_is_reproducible_and_deals_are_atomic() {
        let mut deck = Deck::standard();
        let mut second = deck.clone();
        deck.shuffle(42);
        second.shuffle(42);
        assert_eq!(deck, second);
        assert_ne!(deck, Deck::standard());
        assert_eq!(deck.cards().iter().collect::<HashSet<_>>().len(), 52);
        assert!(deck.deal(53).is_err());
        assert_eq!(deck, second);
        assert_eq!(deck.deal(52).unwrap().len(), 52);
        assert!(deck.is_empty());
    }

    #[test]
    fn board_rejects_invalid_moves_without_mutation() {
        let mut board = Board::new(4).unwrap();
        let mut deck = Deck::standard();
        assert!(board.deal_to(&mut deck, 4).is_err());
        assert_eq!(deck.len(), 52);
        board.deal_to(&mut deck, 0).unwrap();
        board.deal_to(&mut deck, 0).unwrap();
        let before = board.clone();
        assert!(board.move_run(0, 4, 1).is_err());
        assert!(board.move_run(0, 1, 3).is_err());
        assert_eq!(board, before);
        board.move_run(0, 1, 2).unwrap();
        assert_eq!(board.column(1).unwrap(), before.column(0).unwrap());
    }
}
