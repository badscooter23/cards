//! SoloDeck games are independent of the desktop UI and share cards-core.
//! Add a new ruleset by implementing Rules and registering its descriptor.

pub mod games;
pub mod stats;

use cards_core::{Board, Card, Deck, SlotBoard, Suit};
use std::fmt;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Layout {
    Klondike,
    FreeCell,
    Yukon,
    TriPeaks,
    Pyramid,
    Spider,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct GameInfo {
    pub layout: Layout,
    pub id: &'static str,
    pub title: &'static str,
    pub description: &'static str,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pile {
    Tableau(usize),
    Foundation(Suit),
    Cell(usize),
    Waste,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pick {
    Slot(usize),
    Waste,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    Draw,
    Play(usize),
    Remove(Pick, Option<Pick>),
    Move {
        source: Pile,
        target: Pile,
        count: usize,
    },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct MoveError(pub String);

impl fmt::Display for MoveError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for MoveError {}

pub type MoveResult<T> = Result<T, MoveError>;

fn invalid<T>(message: impl Into<String>) -> MoveResult<T> {
    Err(MoveError(message.into()))
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SlotView {
    pub row: usize,
    pub x2: usize, // Horizontal position in half-column steps.
    pub empty: bool,
    pub card: Option<Card>,
    pub exposed: bool,
}

/// UI-safe snapshot: hidden identities are not exposed.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GameView {
    pub info: GameInfo,
    pub tableau: Vec<Vec<Option<Card>>>,
    pub stock: usize,
    pub waste: Vec<Card>,
    pub cells: Vec<Option<Card>>,
    pub foundations: [Vec<Card>; 4],
    pub moves: usize,
    pub won: bool,
    pub can_undo: bool,
    pub draw_count: Option<usize>,
    pub slots: Vec<SlotView>,
    pub recycles_left: usize,
    pub blocked: bool,
    pub completed_runs: Vec<Suit>,
}

/// Complete undo snapshot including removed cards and remaining stock passes.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Table {
    pub board: Board,
    pub slots: SlotBoard,
    pub removed: Vec<Card>,
    pub recycles_left: usize,
    pub face_down: Vec<usize>,
    pub stock: Deck,
    pub waste: Vec<Card>,
    pub cells: Vec<Option<Card>>,
    pub foundations: [Vec<Card>; 4],
}

impl Table {
    pub fn empty(columns: usize, cells: usize, stock: Deck) -> Self {
        Self {
            board: Board::new(columns).expect("rules must define at least one column"),
            face_down: vec![0; columns],
            slots: SlotBoard::default(),
            removed: vec![],
            recycles_left: 0,
            stock,
            waste: Vec::new(),
            cells: vec![None; cells],
            foundations: std::array::from_fn(|_| Vec::new()),
        }
    }

    pub fn visible(&self, column: usize) -> MoveResult<&[Card]> {
        let cards = self
            .board
            .column(column)
            .map_err(|e| MoveError(e.to_string()))?;
        Ok(&cards[self.face_down[column]..])
    }

    pub fn reveal(&mut self, column: usize) -> MoveResult<()> {
        if self.visible(column)?.is_empty() && self.face_down[column] > 0 {
            self.face_down[column] -= 1;
        }
        Ok(())
    }

    pub fn source_cards(&self, source: Pile, count: usize) -> MoveResult<Vec<Card>> {
        if count == 0 {
            return invalid("select at least one card");
        }
        if let Pile::Tableau(column) = source {
            let cards = self.visible(column)?;
            return cards
                .len()
                .checked_sub(count)
                .map(|start| cards[start..].to_vec())
                .ok_or_else(|| MoveError("select only exposed cards".into()));
        }
        if count != 1 {
            return invalid("only one card can move from this pile");
        }
        let card = match source {
            Pile::Waste => self.waste.last().copied(),
            Pile::Cell(index) => self.cells.get(index).copied().flatten(),
            Pile::Foundation(suit) => self.foundations[suit as usize - 1].last().copied(),
            Pile::Tableau(_) => unreachable!(),
        };
        card.map(|c| vec![c])
            .ok_or_else(|| MoveError("source pile is empty or invalid".into()))
    }

    /// Move already-validated cards. The engine applies rules on a temporary
    /// clone so unsuccessful actions cannot modify the live table.
    pub fn transfer(&mut self, source: Pile, target: Pile, count: usize) -> MoveResult<()> {
        let cards = self.source_cards(source, count)?;
        match source {
            Pile::Tableau(column) => {
                self.board
                    .take_run(column, count)
                    .map_err(|e| MoveError(e.to_string()))?;
            }
            Pile::Waste => {
                self.waste.pop();
            }
            Pile::Cell(index) => self.cells[index] = None,
            Pile::Foundation(suit) => {
                self.foundations[suit as usize - 1].pop();
            }
        }
        match target {
            Pile::Tableau(column) => self
                .board
                .append_run(column, cards)
                .map_err(|e| MoveError(e.to_string()))?,
            Pile::Waste => return invalid("cannot move cards to waste"),
            Pile::Cell(index) => {
                if cards.len() != 1 {
                    return invalid("a free cell holds one card");
                }
                let cell = self
                    .cells
                    .get_mut(index)
                    .ok_or_else(|| MoveError("invalid free cell".into()))?;
                if cell.is_some() {
                    return invalid("free cell is occupied");
                }
                *cell = Some(cards[0]);
            }
            Pile::Foundation(suit) => self.foundations[suit as usize - 1].extend(cards),
        }
        Ok(())
    }

    pub fn complete(&self) -> bool {
        self.foundations.iter().all(|p| p.len() == 13)
    }

    /// A ruleset can override its entire action validation, while reusing Table.
    fn view(&self, info: GameInfo, moves: usize, draw_count: Option<usize>) -> GameView {
        GameView {
            info,
            tableau: self
                .board
                .columns()
                .iter()
                .enumerate()
                .map(|(column, cards)| {
                    cards
                        .iter()
                        .enumerate()
                        .map(|(row, card)| {
                            if row < self.face_down[column] {
                                None
                            } else {
                                Some(*card)
                            }
                        })
                        .collect()
                })
                .collect(),
            stock: self.stock.len(),
            waste: self.waste.clone(),
            cells: self.cells.clone(),
            foundations: self.foundations.clone(),
            moves,
            won: self.complete(),
            slots: vec![],
            recycles_left: self.recycles_left,
            blocked: false,
            completed_runs: vec![],
            can_undo: moves > 0,
            draw_count,
        }
    }
}

/// A game plugin owns only its initial deal and rules.
pub trait Rules: Send + Sync {
    fn info(&self) -> GameInfo;
    fn deck(&self) -> Deck {
        Deck::standard()
    }
    fn setup(&self, deck: Deck) -> Table;
    fn apply(&self, state: &mut Table, action: Action) -> MoveResult<()>;
    fn customize_view(&self, _state: &Table, _view: &mut GameView) {}
    fn draw_count(&self) -> Option<usize> {
        None
    }
    fn auto_finish(&self, _state: &Table) -> Vec<Action> {
        Vec::new()
    }
    fn won(&self, state: &Table) -> bool {
        state.complete()
    }
}

pub struct Game {
    rules: Box<dyn Rules>,
    table: Table,
    history: Vec<(Table, Action)>,
    seed: u64,
}

impl Game {
    pub fn new(rules: Box<dyn Rules>, seed: u64) -> Self {
        let mut deck = rules.deck();
        deck.shuffle(seed);
        Self::with_deck(rules, seed, deck).expect("rules produced a valid deck")
    }

    pub fn with_deck(rules: Box<dyn Rules>, seed: u64, deck: Deck) -> MoveResult<Self> {
        if !deck.same_cards(&rules.deck()) {
            return invalid("deck does not match the game’s required cards and copy counts");
        }
        let table = rules.setup(deck);
        Ok(Self {
            rules,
            table,
            history: Vec::new(),
            seed,
        })
    }

    pub fn seed(&self) -> u64 {
        self.seed
    }
    pub fn info(&self) -> GameInfo {
        self.rules.info()
    }
    /// Successful actions still in the undo stack, in original play order.
    pub fn actions(&self) -> impl Iterator<Item = Action> + '_ {
        self.history.iter().map(|(_, action)| *action)
    }

    pub fn moves(&self) -> usize {
        self.history.len()
    }
    pub fn won(&self) -> bool {
        self.rules.won(&self.table)
    }
    pub fn table(&self) -> &Table {
        &self.table
    }

    pub fn auto_finish(&self) -> Vec<Action> {
        self.rules.auto_finish(&self.table)
    }

    pub fn view(&self) -> GameView {
        let mut view = self
            .table
            .view(self.info(), self.moves(), self.rules.draw_count());
        view.won = self.won();
        self.rules.customize_view(&self.table, &mut view);
        view
    }

    pub fn apply(&mut self, action: Action) -> MoveResult<()> {
        if self.won() {
            return invalid("game is already won");
        }
        let mut next = self.table.clone();
        self.rules.apply(&mut next, action)?;
        self.history
            .push((std::mem::replace(&mut self.table, next), action));
        Ok(())
    }

    pub fn undo(&mut self) -> MoveResult<()> {
        self.table = self
            .history
            .pop()
            .ok_or_else(|| MoveError("nothing to undo".into()))?
            .0;
        Ok(())
    }
}
