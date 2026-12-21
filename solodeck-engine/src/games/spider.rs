//! All three Spider modes share the same rules and differ only in deck composition.
use super::low_rank;
use crate::{invalid, Action, GameInfo, GameView, Layout, MoveResult, Pile, Rules, Table};
use cards_core::{Card, Deck, Suit};

#[derive(Clone, Copy)]
pub enum Spider {
    One,
    Two,
    Four,
}

impl Spider {
    pub const fn info_const(self) -> GameInfo {
        let (id, title) = match self {
            Self::One => ("spider-1", "Spider · 1 suit"),
            Self::Two => ("spider-2", "Spider · 2 suits"),
            Self::Four => ("spider-4", "Spider · 4 suits"),
        };
        GameInfo {
            layout: Layout::Spider,
            id,
            title,
            description: "Build down by rank in any suit. Move a group only if it descends in one suit. Fill every column before dealing a row. Complete eight same-suit runs from king to ace to win.",
        }
    }

    fn ordered(cards: &[Card]) -> bool {
        cards.windows(2).all(|pair| {
            pair[0].suit() == pair[1].suit() && low_rank(pair[0]) == low_rank(pair[1]) + 1
        })
    }

    // All automatic flips and removals belong to the triggering action's undo snapshot.
    fn settle(table: &mut Table) -> MoveResult<()> {
        for col in 0..10 {
            loop {
                table.reveal(col)?;
                let visible = table.visible(col)?;
                if visible.len() < 13 || !Self::ordered(&visible[visible.len() - 13..]) {
                    break;
                }
                table.removed.extend(table.board.take_run(col, 13).unwrap());
            }
        }
        Ok(())
    }
}

impl Rules for Spider {
    fn info(&self) -> GameInfo {
        self.info_const()
    }

    fn deck(&self) -> Deck {
        let n = match self {
            Self::One => 1,
            Self::Two => 2,
            Self::Four => 4,
        };
        Deck::from_suits(&Suit::ALL[..n], 8 / n)
    }

    fn setup(&self, deck: Deck) -> Table {
        let mut table = Table::empty(10, 0, deck);
        for i in 0..54 {
            table.board.deal_to(&mut table.stock, i % 10).unwrap();
        }
        table.face_down = table
            .board
            .columns()
            .iter()
            .map(|col| col.len() - 1)
            .collect();
        table
    }

    fn won(&self, table: &Table) -> bool {
        table.removed.len() == 104
    }

    fn customize_view(&self, table: &Table, view: &mut GameView) {
        view.completed_runs = table
            .removed
            .chunks_exact(13)
            .map(|run| run[0].suit())
            .collect();
    }

    fn apply(&self, table: &mut Table, action: Action) -> MoveResult<()> {
        match action {
            Action::Draw => {
                if table.stock.len() < 10 {
                    return invalid("no more rows to deal");
                }
                if table.board.columns().iter().any(Vec::is_empty) {
                    return invalid("fill every column before dealing a row");
                }
                for col in 0..10 {
                    table.board.deal_to(&mut table.stock, col).unwrap();
                }
            }
            Action::Move {
                source: Pile::Tableau(from),
                target: Pile::Tableau(to),
                count,
            } => {
                if from == to {
                    return invalid("choose a different column");
                }
                let cards = table.source_cards(Pile::Tableau(from), count)?;
                if !Self::ordered(&cards) {
                    return invalid("move a descending run of one suit");
                }
                if let Some(&top) = table.visible(to)?.last() {
                    if low_rank(top) != low_rank(cards[0]) + 1 {
                        return invalid("build down one rank");
                    }
                }
                table.transfer(Pile::Tableau(from), Pile::Tableau(to), count)?;
            }
            _ => return invalid("move between columns or deal a row"),
        }
        Self::settle(table)
    }
}
