//! Games that clear a fixed layout by playing exposed cards.
use super::{low_rank, PYRAMID, TRIPEAKS};
use crate::{
    invalid, Action, GameInfo, GameView, MoveError, MoveResult, Pick, Rules, SlotView, Table,
};
use cards_core::{Card, Deck, SlotBoard};

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Clearing {
    TriPeaks,
    Pyramid,
}

impl Clearing {
    // Row and half-column coordinates also determine which slots overlap.
    fn positions(&self) -> Vec<(usize, usize)> {
        let mut points = Vec::with_capacity(28);
        match self {
            Self::Pyramid => {
                for row in 0..7 {
                    for i in 0..=row {
                        points.push((row, 6 - row + 2 * i));
                    }
                }
            }
            Self::TriPeaks => {
                for row in 0..3 {
                    for center in [3, 9, 15] {
                        for i in 0..=row {
                            points.push((row, center - row + 2 * i));
                        }
                    }
                }
                points.extend((0..10).map(|i| (3, 2 * i)));
            }
        }
        points
    }

    fn adjacent(a: Card, b: Card) -> bool {
        matches!(low_rank(a).abs_diff(low_rank(b)), 1 | 12)
    }

    fn exposed(table: &Table, pick: Pick) -> MoveResult<Card> {
        match pick {
            Pick::Slot(i) if table.slots.exposed(i) => table.slots.cards()[i],
            Pick::Waste => table.waste.last().copied(),
            _ => None,
        }
        .ok_or_else(|| MoveError("select an exposed card".into()))
    }

    fn remove(table: &mut Table, a: Pick, b: Option<Pick>) -> MoveResult<()> {
        let first = Self::exposed(table, a)?;
        if Some(a) == b {
            return invalid("choose two different cards");
        }
        let other = b.map(|pick| Self::exposed(table, pick)).transpose()?;
        if low_rank(first) + other.map(low_rank).unwrap_or(0) != 13 {
            return invalid("select a king or two cards totaling 13");
        }
        let mut indices = vec![];
        for pick in std::iter::once(a).chain(b) {
            if let Pick::Slot(i) = pick {
                indices.push(i);
            }
        }
        if !indices.is_empty() {
            table.removed.extend(
                table
                    .slots
                    .take(&indices)
                    .map_err(|e| MoveError(e.into()))?,
            );
        }
        if a == Pick::Waste || b == Some(Pick::Waste) {
            table.removed.push(table.waste.pop().unwrap());
        }
        Ok(())
    }

    fn blocked(&self, table: &Table) -> bool {
        if !table.stock.is_empty() || (table.recycles_left > 0 && !table.waste.is_empty()) {
            return false;
        }
        let exposed = table
            .slots
            .cards()
            .iter()
            .enumerate()
            .filter_map(|(i, &card)| card.filter(|_| table.slots.exposed(i)));
        let waste = table.waste.last().copied();
        match self {
            Self::TriPeaks => !exposed
                .into_iter()
                .any(|c| waste.is_some_and(|top| Self::adjacent(c, top))),
            Self::Pyramid => {
                let mut seen = [false; 14];
                for rank in exposed.chain(waste).map(low_rank).map(usize::from) {
                    if rank == 13 || seen[13 - rank] {
                        return false;
                    }
                    seen[rank] = true;
                }
                true
            }
        }
    }
}

impl Rules for Clearing {
    fn info(&self) -> GameInfo {
        match self {
            Self::TriPeaks => TRIPEAKS,
            Self::Pyramid => PYRAMID,
        }
    }

    fn setup(&self, deck: Deck) -> Table {
        let mut table = Table::empty(1, 0, deck);
        let points = self.positions();
        let covers = points
            .iter()
            .map(|&(row, x)| {
                points
                    .iter()
                    .enumerate()
                    .filter_map(|(i, &(r, y))| (r == row + 1 && x.abs_diff(y) == 1).then_some(i))
                    .collect()
            })
            .collect();
        table.slots = SlotBoard::new(table.stock.deal(points.len()).unwrap(), covers).unwrap();
        if *self == Self::TriPeaks {
            table.waste.push(table.stock.draw().unwrap());
        } else {
            table.recycles_left = 2;
        }
        table
    }

    fn customize_view(&self, table: &Table, view: &mut GameView) {
        view.tableau.clear();
        view.slots = self
            .positions()
            .into_iter()
            .enumerate()
            .map(|(i, (row, x2))| {
                let exposed = table.slots.exposed(i);
                let card = table.slots.cards()[i];
                SlotView {
                    row,
                    x2,
                    empty: card.is_none(),
                    exposed,
                    card: card.filter(|_| *self == Self::Pyramid || exposed),
                }
            })
            .collect();
        view.blocked = !view.won && self.blocked(table);
    }

    fn won(&self, table: &Table) -> bool {
        table.slots.cards().iter().all(Option::is_none)
    }

    fn apply(&self, table: &mut Table, action: Action) -> MoveResult<()> {
        match action {
            Action::Draw => {
                if let Ok(card) = table.stock.draw() {
                    table.waste.push(card);
                } else if table.recycles_left > 0 && !table.waste.is_empty() {
                    table.stock = Deck::new(std::mem::take(&mut table.waste));
                    table.recycles_left -= 1;
                } else {
                    return invalid("no draws remaining");
                }
                Ok(())
            }
            Action::Play(i) if *self == Self::TriPeaks => {
                let card = Self::exposed(table, Pick::Slot(i))?;
                if !Self::adjacent(card, Self::exposed(table, Pick::Waste)?) {
                    return invalid("choose one rank higher or lower");
                }
                table.slots.take(&[i]).map_err(|e| MoveError(e.into()))?;
                table.waste.push(card);
                Ok(())
            }
            Action::Remove(a, b) if *self == Self::Pyramid => Self::remove(table, a, b),
            _ => invalid("choose an exposed card or draw from stock"),
        }
    }
}
