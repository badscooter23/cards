//! Built-in game registry and rulesets.
mod clearing;
mod spider;
use crate::{invalid, Action, GameInfo, Layout, MoveResult, Pile, Rules, Table};
use cards_core::{Card, Deck};
use clearing::Clearing;
use spider::Spider;
use std::collections::HashSet;

pub const KLONDIKE_1: GameInfo = GameInfo {
    layout: Layout::Klondike,
    id: "klondike-1",
    title: "Klondike · Draw 1",
    description: "Draw one at a time. Build down in alternating colors. Only kings fill empty columns. Build four foundations from ace to king by suit.",
};
pub const KLONDIKE_3: GameInfo = GameInfo {
    layout: Layout::Klondike,
    id: "klondike-3",
    title: "Klondike · Draw 3",
    description: "Draw three at a time. Only the top waste card can move. Build down in alternating colors, kings in empty columns. Build four foundations from ace to king by suit.",
};
pub const FREECELL: GameInfo = GameInfo {
    layout: Layout::FreeCell,
    id: "freecell",
    title: "FreeCell",
    description: "Use four cells to hold one card each. Move descending alternating-color runs of any length. Build four foundations by suit from ace to king. Foundation moves are permanent.",
};

pub const YUKON: GameInfo = GameInfo {
    layout: Layout::Yukon,
    id: "yukon",
    title: "Yukon",
    description: "Drag any face-up card with everything below it, even out of sequence. Place it on the next higher rank of the opposite color. Only kings lead into empty columns. Build four foundations by suit from ace to king.",
};

pub const TRIPEAKS: GameInfo = GameInfo {
    layout: Layout::TriPeaks,
    id: "tripeaks",
    title: "TriPeaks",
    description: "Clear all three peaks. Choose an exposed card one rank above or below the waste. Aces connect to kings and twos. Draw from the stock when needed. One pass only.",
};
pub const PYRAMID: GameInfo = GameInfo {
    layout: Layout::Pyramid,
    id: "pyramid",
    title: "Pyramid",
    description: "Clear the pyramid. Select two exposed cards totaling 13, or remove a king alone. Ace = 1, jack = 11, queen = 12. You can use the top waste card. Draw one at a time, up to three passes.",
};

struct Registration {
    info: GameInfo,
    make: fn() -> Box<dyn Rules>,
}

const BUILTINS: &[Registration] = &[
    Registration {
        info: KLONDIKE_1,
        make: || Box::new(Klondike { draw: 1 }),
    },
    Registration {
        info: KLONDIKE_3,
        make: || Box::new(Klondike { draw: 3 }),
    },
    Registration {
        info: FREECELL,
        make: || Box::new(FreeCell),
    },
    Registration {
        info: YUKON,
        make: || Box::new(Yukon),
    },
    Registration {
        info: TRIPEAKS,
        make: || Box::new(Clearing::TriPeaks),
    },
    Registration {
        info: PYRAMID,
        make: || Box::new(Clearing::Pyramid),
    },
    Registration {
        info: Spider::One.info_const(),
        make: || Box::new(Spider::One),
    },
    Registration {
        info: Spider::Two.info_const(),
        make: || Box::new(Spider::Two),
    },
    Registration {
        info: Spider::Four.info_const(),
        make: || Box::new(Spider::Four),
    },
];

pub fn registry() -> Vec<GameInfo> {
    BUILTINS
        .iter()
        .map(|registration| registration.info)
        .collect()
}

pub fn rules(id: &str) -> Option<Box<dyn Rules>> {
    BUILTINS
        .iter()
        .find(|registration| registration.info.id == id)
        .map(|registration| (registration.make)())
}

fn low_rank(card: Card) -> u8 {
    if card.rank() == 14 {
        1
    } else {
        card.rank()
    }
}

fn stacks_on(card: Card, base: Card) -> bool {
    low_rank(card) + 1 == low_rank(base) && card.suit().is_red() != base.suit().is_red()
}

fn check_run(cards: &[Card]) -> MoveResult<()> {
    if cards.windows(2).all(|pair| stacks_on(pair[1], pair[0])) {
        Ok(())
    } else {
        invalid("the selected cards must descend in alternating colors")
    }
}

fn place_on_tableau(
    state: &Table,
    cards: &[Card],
    target: usize,
    kings_only: bool,
) -> MoveResult<()> {
    let target = state.visible(target)?;
    match target.last() {
        Some(base) if !stacks_on(cards[0], *base) => {
            invalid("tableau builds down in alternating colors")
        }
        None if kings_only && cards[0].rank() != 13 => {
            invalid("only a king can fill an empty column")
        }
        _ => Ok(()),
    }
}

fn place_on_foundation(state: &Table, cards: &[Card], suit: cards_core::Suit) -> MoveResult<()> {
    if cards.len() != 1
        || cards[0].suit() != suit
        || low_rank(cards[0]) as usize != state.foundations[suit as usize - 1].len() + 1
    {
        invalid("foundations build up by suit from ace to king")
    } else {
        Ok(())
    }
}

fn foundation_finish(rules: &impl Rules, state: &Table) -> Vec<Action> {
    if state.face_down.iter().any(|&count| count > 0) {
        return Vec::new();
    }

    let mut simulated = state.clone();
    let mut actions = Vec::new();
    let mut stock_positions = HashSet::new();
    while !rules.won(&simulated) {
        let exposed = simulated
            .board
            .columns()
            .iter()
            .enumerate()
            .filter_map(|(index, column)| column.last().map(|&card| (Pile::Tableau(index), card)));
        let cells = simulated
            .cells
            .iter()
            .enumerate()
            .filter_map(|(index, card)| card.map(|card| (Pile::Cell(index), card)));
        let waste = simulated.waste.last().map(|&card| (Pile::Waste, card));
        let next = exposed
            .chain(cells)
            .chain(waste)
            .filter(|(_, card)| {
                low_rank(*card) as usize
                    == simulated.foundations[card.suit() as usize - 1].len() + 1
            })
            .min_by_key(|(_, card)| low_rank(*card));
        let action = if let Some((source, card)) = next {
            stock_positions.clear();
            Action::Move {
                source,
                target: Pile::Foundation(card.suit()),
                count: 1,
            }
        } else if rules.draw_count().is_some() && stock_positions.insert(simulated.stock.len()) {
            // Draws and recycling preserve the combined waste and stock order.
            // The stock length identifies a repeated position between foundation moves.
            Action::Draw
        } else {
            return Vec::new();
        };
        if rules.apply(&mut simulated, action).is_err() {
            return Vec::new();
        }
        actions.push(action);
    }
    actions
}

pub struct Klondike {
    draw: usize,
}

impl Rules for Klondike {
    fn info(&self) -> GameInfo {
        if self.draw == 1 {
            KLONDIKE_1
        } else {
            KLONDIKE_3
        }
    }
    fn draw_count(&self) -> Option<usize> {
        Some(self.draw)
    }

    fn auto_finish(&self, state: &Table) -> Vec<Action> {
        foundation_finish(self, state)
    }

    fn setup(&self, deck: Deck) -> Table {
        let mut table = Table::empty(7, 0, deck);
        for row in 0..7 {
            for col in row..7 {
                table.board.deal_to(&mut table.stock, col).unwrap();
            }
        }
        table.face_down = (0..7).collect();
        table
    }

    fn apply(&self, state: &mut Table, action: Action) -> MoveResult<()> {
        match action {
            Action::Draw => {
                if state.stock.is_empty() {
                    if state.waste.is_empty() {
                        return invalid("stock and waste are empty");
                    }
                    state.stock = Deck::new(std::mem::take(&mut state.waste));
                } else {
                    let count = self.draw.min(state.stock.len());
                    state.waste.extend(state.stock.deal(count).unwrap());
                }
                Ok(())
            }
            Action::Move {
                source,
                target,
                count,
            } => {
                let cards = state.source_cards(source, count)?;
                check_run(&cards)?;
                move_to_column_or_suit(state, source, target, &cards)
            }
            _ => invalid("choose a draw or card move"),
        }
    }
}

fn move_to_column_or_suit(
    state: &mut Table,
    source: Pile,
    target: Pile,
    cards: &[Card],
) -> MoveResult<()> {
    if source == target {
        return invalid("choose a different pile");
    }
    match target {
        Pile::Tableau(column) => place_on_tableau(state, cards, column, true)?,
        Pile::Foundation(suit) => place_on_foundation(state, cards, suit)?,
        _ => return invalid("move cards to a tableau column or foundation"),
    }
    state.transfer(source, target, cards.len())?;
    if let Pile::Tableau(column) = source {
        state.reveal(column)?;
    }
    Ok(())
}

pub struct Yukon;

impl Yukon {
    fn has_legal_move(state: &Table) -> bool {
        let columns = state.board.columns();
        let can_move_to_column = |source: Pile, cards: &[Card]| {
            (0..columns.len()).any(|target| {
                source != Pile::Tableau(target)
                    && place_on_tableau(state, cards, target, true).is_ok()
            })
        };
        for (index, column) in columns.iter().enumerate() {
            let visible = &column[state.face_down[index]..];
            if let Some(top) = visible.last() {
                if place_on_foundation(state, std::slice::from_ref(top), top.suit()).is_ok() {
                    return true;
                }
            }
            // Every face-up card can lead its entire group, even out of sequence.
            if (0..visible.len())
                .any(|start| can_move_to_column(Pile::Tableau(index), &visible[start..]))
            {
                return true;
            }
        }
        state
            .foundations
            .iter()
            .filter_map(|pile| pile.last())
            .any(|top| can_move_to_column(Pile::Foundation(top.suit()), std::slice::from_ref(top)))
    }
}

impl Rules for Yukon {
    fn info(&self) -> GameInfo {
        YUKON
    }
    fn setup(&self, deck: Deck) -> Table {
        let mut table = Klondike { draw: 1 }.setup(deck);
        for _ in 0..4 {
            for col in 1..7 {
                table.board.deal_to(&mut table.stock, col).unwrap();
            }
        }
        table
    }
    fn customize_view(&self, state: &Table, view: &mut crate::GameView) {
        view.blocked = !view.won && !Self::has_legal_move(state);
    }

    fn auto_finish(&self, state: &Table) -> Vec<Action> {
        foundation_finish(self, state)
    }

    fn apply(&self, state: &mut Table, action: Action) -> MoveResult<()> {
        let Action::Move {
            source,
            target,
            count,
        } = action
        else {
            return invalid("Yukon has no stock");
        };
        let cards = state.source_cards(source, count)?;
        move_to_column_or_suit(state, source, target, &cards)
    }
}

pub struct FreeCell;

impl Rules for FreeCell {
    fn info(&self) -> GameInfo {
        FREECELL
    }

    fn setup(&self, deck: Deck) -> Table {
        let mut table = Table::empty(8, 4, deck);
        for index in 0..52 {
            table.board.deal_to(&mut table.stock, index % 8).unwrap();
        }
        table
    }

    fn auto_finish(&self, state: &Table) -> Vec<Action> {
        foundation_finish(self, state)
    }

    fn apply(&self, state: &mut Table, action: Action) -> MoveResult<()> {
        let Action::Move {
            source,
            target,
            count,
        } = action
        else {
            return invalid("FreeCell has no stock");
        };
        if source == target {
            return invalid("choose a different pile");
        }
        if matches!(source, Pile::Foundation(_) | Pile::Waste) {
            return invalid("FreeCell foundations are permanent");
        }
        let cards = state.source_cards(source, count)?;
        check_run(&cards)?;
        match target {
            Pile::Tableau(destination) => place_on_tableau(state, &cards, destination, false)?,
            Pile::Cell(index) => {
                if cards.len() != 1 || !matches!(state.cells.get(index), Some(None)) {
                    return invalid("an empty free cell holds one card");
                }
            }
            Pile::Foundation(suit) => place_on_foundation(state, &cards, suit)?,
            Pile::Waste => return invalid("FreeCell has no waste pile"),
        }
        state.transfer(source, target, count)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Game;
    use cards_core::Suit;
    use std::collections::{HashMap, HashSet};

    fn card(code: &str) -> Card {
        code.parse().unwrap()
    }

    fn arranged(positions: &[(usize, &str)]) -> Deck {
        let chosen: HashMap<usize, Card> = positions.iter().map(|(i, c)| (*i, card(c))).collect();
        let standard = Deck::standard();
        let mut remaining = standard
            .cards()
            .iter()
            .copied()
            .filter(|c| !chosen.values().any(|v| v == c));
        Deck::new(
            (0..52)
                .map(|i| {
                    chosen
                        .get(&i)
                        .copied()
                        .unwrap_or_else(|| remaining.next().unwrap())
                })
                .collect(),
        )
    }

    fn action(source: Pile, target: Pile, count: usize) -> Action {
        Action::Move {
            source,
            target,
            count,
        }
    }

    fn conservation(game: &Game) {
        let table = game.table();
        let cards: Vec<Card> = table
            .board
            .columns()
            .iter()
            .flatten()
            .copied()
            .chain(table.slots.cards().iter().flatten().copied())
            .chain(table.removed.iter().copied())
            .chain(table.stock.cards().iter().copied())
            .chain(table.waste.iter().copied())
            .chain(table.cells.iter().flatten().copied())
            .chain(table.foundations.iter().flatten().copied())
            .collect();
        assert!(game.rules.deck().same_cards(&Deck::new(cards)));
    }

    #[test]
    fn yukon_unordered_group_reveals_and_undo_restores() {
        let deck = arranged(&[(0, "8h"), (7, "7s"), (28, "Kd")]);
        let mut game = Game::with_deck(rules("yukon").unwrap(), 1, deck).unwrap();
        let before = game.table().clone();
        assert_eq!(
            game.view().tableau.iter().map(Vec::len).collect::<Vec<_>>(),
            [1, 6, 7, 8, 9, 10, 11]
        );
        assert_eq!(game.view().stock, 0);
        let step = action(Pile::Tableau(1), Pile::Tableau(0), 5);
        assert!(Klondike { draw: 1 }
            .apply(&mut before.clone(), step)
            .is_err());
        assert!(game.apply(Action::Draw).is_err());
        game.apply(step).unwrap();
        assert_eq!(game.table().face_down[1], 0);
        assert_eq!(game.table().visible(0).unwrap().len(), 6);
        game.undo().unwrap();
        assert_eq!(&before, game.table());
    }

    #[test]
    fn yukon_no_moves_after_last_play_and_undo() {
        let mut game = Game::new(Box::new(Yukon), 17537);
        assert!(!game.view().blocked);
        game.apply(action(
            Pile::Tableau(4),
            Pile::Foundation(Suit::Diamonds),
            1,
        ))
        .unwrap();
        let view = game.view();
        assert!(view.blocked && view.can_undo && !view.won);
        game.undo().unwrap();
        assert!(!game.view().blocked);

        let opening = Game::new(Box::new(Yukon), 282725).view();
        assert!(opening.blocked && !opening.can_undo);
    }

    #[test]
    fn yukon_checks_group_leaders_empty_columns_and_foundation_returns() {
        let mut table = Table::empty(7, 0, Deck::new(vec![]));
        table.board.place(0, card("7s")).unwrap();
        table.board.place(0, card("Qd")).unwrap();
        table.board.place(1, card("8h")).unwrap();
        // Only the 7 and queen together can move.
        assert!(Yukon::has_legal_move(&table));
        table.face_down[0] = 1;
        assert!(!Yukon::has_legal_move(&table));
        table.board.place(1, card("Ks")).unwrap();
        assert!(Yukon::has_legal_move(&table));

        let mut table = Table::empty(7, 0, Deck::new(vec![]));
        table.board.place(0, card("2h")).unwrap();
        table.foundations[0].push(card("As"));
        assert!(Yukon::has_legal_move(&table));
        table.foundations[0].push(card("2s"));
        assert!(!Yukon::has_legal_move(&table));
    }

    #[test]
    fn registry_and_initial_layouts() {
        let ids: HashSet<_> = registry().iter().map(|info| info.id).collect();
        assert_eq!(ids.len(), registry().len());
        for id in [
            "klondike-1",
            "klondike-3",
            "freecell",
            "yukon",
            "tripeaks",
            "pyramid",
            "spider-1",
            "spider-2",
            "spider-4",
        ] {
            assert!(ids.contains(id));
            let mut game = Game::new(rules(id).unwrap(), 42);
            conservation(&game);
            let before = game.view();
            if game.apply(Action::Draw).is_ok() {
                conservation(&game);
                game.undo().unwrap();
            }
            assert_eq!(game.view(), before);
        }
        let klondike = Game::new(rules("klondike-1").unwrap(), 1);
        let view = klondike.view();
        assert_eq!(
            view.tableau.iter().map(Vec::len).collect::<Vec<_>>(),
            (1..=7).collect::<Vec<_>>()
        );
        assert_eq!(view.stock, 24);
        assert_eq!(
            view.tableau
                .iter()
                .flatten()
                .filter(|c| c.is_none())
                .count(),
            21
        );
        let freecell = Game::new(rules("freecell").unwrap(), 1);
        let view = freecell.view();
        assert_eq!(
            view.tableau.iter().map(Vec::len).collect::<Vec<_>>(),
            vec![7, 7, 7, 7, 6, 6, 6, 6]
        );
        assert!(view.tableau.iter().flatten().all(Option::is_some));
        assert_eq!(view.cells, vec![None; 4]);
        assert_eq!(view.stock, 0);
        assert_eq!(view.draw_count, None);
        conservation(&klondike);
        conservation(&freecell);
    }

    #[test]
    fn klondike_runs_flip_and_undo() {
        let deck = arranged(&[(0, "Ah"), (7, "2c"), (13, "3d"), (1, "Ac"), (22, "Kd")]);
        let mut game = Game::with_deck(rules("klondike-1").unwrap(), 0, deck).unwrap();
        let initial = game.view();
        game.apply(action(Pile::Tableau(0), Pile::Tableau(1), 1))
            .unwrap();
        let before = game.view();
        assert!(game
            .apply(action(Pile::Tableau(2), Pile::Tableau(0), 1))
            .is_err());
        assert_eq!(game.view(), before);
        game.apply(action(Pile::Tableau(1), Pile::Tableau(2), 2))
            .unwrap();
        assert_eq!(game.table().visible(1).unwrap(), &[card("Ac")]);
        assert_eq!(
            game.table().visible(2).unwrap(),
            &[card("3d"), card("2c"), card("Ah")]
        );
        conservation(&game);
        game.undo().unwrap();
        game.undo().unwrap();
        assert_eq!(game.view(), initial);
    }

    #[test]
    fn draw_three_recycles_without_reordering() {
        let deck = arranged(&[(30, "Ad")]);
        let mut game = Game::with_deck(rules("klondike-3").unwrap(), 0, deck).unwrap();
        game.apply(Action::Draw).unwrap();
        game.apply(action(Pile::Waste, Pile::Foundation(Suit::Diamonds), 1))
            .unwrap();
        for _ in 0..7 {
            game.apply(Action::Draw).unwrap();
        }
        assert_eq!(game.view().stock, 0);
        let waste = game.view().waste;
        game.apply(Action::Draw).unwrap();
        assert_eq!(game.view().stock, 23);
        let mut redrawn = Vec::new();
        for _ in 0..8 {
            let previous = game.view().waste.len();
            game.apply(Action::Draw).unwrap();
            redrawn.extend_from_slice(&game.view().waste[previous..]);
        }
        assert_eq!(redrawn, waste);
        conservation(&game);
    }

    #[test]
    fn klondike_auto_finish_handles_both_draw_modes_and_recycles() {
        for draw in [1, 3] {
            let rules = Klondike { draw };
            let mut table = Table::empty(7, 0, Deck::new(vec![]));
            table.foundations = Suit::ALL.map(|suit| {
                let last_rank = match suit {
                    Suit::Spades => 10,
                    Suit::Hearts | Suit::Diamonds => 12,
                    Suit::Clubs => 13,
                };
                std::iter::once(14)
                    .chain(2..=last_rank)
                    .map(|rank| Card::new(rank, suit).unwrap())
                    .collect()
            });
            table.waste = ["Qs", "Kh", "Js", "Ks"].map(card).to_vec();
            table.board.place(0, card("Kd")).unwrap();
            // The king on top of the waste forces a recycle.
            let before = table.clone();
            let plan = rules.auto_finish(&table);
            assert_eq!(table, before);
            assert!(plan.contains(&Action::Draw));
            for step in plan {
                rules.apply(&mut table, step).unwrap();
            }
            assert!(table.complete(), "draw {draw}");
        }
    }

    #[test]
    fn klondike_auto_finish_waits_for_hidden_cards_and_stops_at_a_stock_loop() {
        let rules = Klondike { draw: 3 };
        let mut table = Table::empty(7, 0, Deck::new(vec![]));
        for (index, suit) in Suit::ALL.into_iter().enumerate() {
            let last_rank = if suit == Suit::Spades { 11 } else { 13 };
            table.foundations[index] = std::iter::once(14)
                .chain(2..=last_rank)
                .map(|rank| Card::new(rank, suit).unwrap())
                .collect();
        }
        table.board.place(0, card("Qs")).unwrap();
        table.face_down[0] = 1;
        table.stock = Deck::new(vec![card("Ks")]);
        assert!(rules.auto_finish(&table).is_empty());
        table.face_down[0] = 0;
        assert!(!rules.auto_finish(&table).is_empty());
        table.board.pop(0).unwrap();
        table.stock = Deck::new(vec![card("Qs"), card("Ks")]);
        assert!(rules.auto_finish(&table).is_empty());
    }

    #[test]
    fn freecell_move_to_cell_and_foundation() {
        let deck = arranged(&[(48, "Ah"), (49, "2c"), (50, "Ad")]);
        let mut game = Game::with_deck(rules("freecell").unwrap(), 0, deck).unwrap();
        game.apply(action(Pile::Tableau(0), Pile::Cell(0), 1))
            .unwrap();
        assert_eq!(game.view().cells[0], Some(card("Ah")));
        let before = game.view();
        assert!(game
            .apply(action(Pile::Tableau(2), Pile::Cell(0), 1))
            .is_err());
        assert!(game.apply(Action::Draw).is_err());
        assert_eq!(game.view(), before);
        game.apply(action(Pile::Cell(0), Pile::Tableau(1), 1))
            .unwrap();
        assert_eq!(game.table().visible(1).unwrap().last(), Some(&card("Ah")));
        game.apply(action(Pile::Tableau(1), Pile::Foundation(Suit::Hearts), 1))
            .unwrap();
        assert_eq!(game.view().foundations[1], vec![card("Ah")]);
        assert!(game
            .apply(action(Pile::Foundation(Suit::Hearts), Pile::Cell(0), 1))
            .is_err());
        conservation(&game);
    }

    #[test]
    fn freecell_moves_a_five_card_run_without_auxiliary_space() {
        let deck = arranged(&[
            (16, "6s"),
            (24, "5h"),
            (32, "4c"),
            (40, "3d"),
            (48, "2s"),
            (49, "7h"),
            (50, "7c"),
            (51, "8d"),
        ]);
        let mut game = Game::with_deck(rules("freecell").unwrap(), 0, deck).unwrap();
        for cell in 0..4 {
            game.apply(action(Pile::Tableau(cell + 4), Pile::Cell(cell), 1))
                .unwrap();
        }
        let before = game.view();
        assert!(before.cells.iter().all(Option::is_some));
        assert!(before.tableau.iter().all(|column| !column.is_empty()));
        for target in [2, 3] {
            assert!(game
                .apply(action(Pile::Tableau(0), Pile::Tableau(target), 5))
                .is_err());
            assert_eq!(game.view(), before);
        }
        game.apply(action(Pile::Tableau(0), Pile::Tableau(1), 5))
            .unwrap();
        let after = game.view();
        assert_eq!(after.tableau[0], before.tableau[0][..2]);
        assert_eq!(&after.tableau[1][7..], &before.tableau[0][2..]);
        assert_eq!(after.cells, before.cells);
        conservation(&game);
        game.undo().unwrap();
        assert_eq!(game.view(), before);
    }

    #[test]
    fn freecell_can_move_a_run_to_an_empty_column_with_full_cells() {
        let mut table = Table::empty(8, 4, Deck::new(vec![]));
        table.cells = ["Ac", "Ad", "Ah", "As"]
            .map(|code| Some(card(code)))
            .to_vec();
        let run = ["4d", "3c", "2h"].map(card);
        table.board.append_run(0, run.to_vec()).unwrap();
        FreeCell
            .apply(&mut table, action(Pile::Tableau(0), Pile::Tableau(1), 3))
            .unwrap();
        assert!(table.board.column(0).unwrap().is_empty());
        assert_eq!(table.board.column(1).unwrap(), &run);
    }

    #[test]
    fn freecell_auto_finish_wins_in_rank_order_including_free_cells() {
        // Deal increasing foundation ranks from bottom to top in each column.
        let ordered: Vec<_> = std::iter::once(14)
            .chain(2..=13)
            .flat_map(|rank| {
                Suit::ALL
                    .into_iter()
                    .map(move |suit| Card::new(rank, suit).unwrap())
            })
            .collect();
        let mut columns: [Vec<Card>; 8] = std::array::from_fn(|_| Vec::new());
        let mut offset = 0;
        for (index, col) in columns.iter_mut().enumerate() {
            let len = if index < 4 { 7 } else { 6 };
            *col = ordered[offset..offset + len]
                .iter()
                .rev()
                .copied()
                .collect();
            offset += len;
        }
        let deck = Deck::new((0..52).map(|i| columns[i % 8][i / 8]).collect());
        let mut game = Game::with_deck(rules("freecell").unwrap(), 0, deck).unwrap();
        game.apply(action(Pile::Tableau(0), Pile::Cell(0), 1))
            .unwrap();
        let before = game.view();
        let plan = game.auto_finish();
        assert_eq!(game.view(), before);
        assert_eq!(plan.len(), 52);
        assert!(plan.iter().any(|action| matches!(
            action,
            Action::Move {
                source: Pile::Cell(0),
                ..
            }
        )));
        let mut ranks = Vec::new();
        for step in plan {
            let Action::Move { source, .. } = step else {
                panic!("expected a foundation move")
            };
            ranks.push(low_rank(game.table().source_cards(source, 1).unwrap()[0]));
            game.apply(step).unwrap();
        }
        assert_eq!(
            ranks,
            (1..=13).flat_map(|rank| [rank; 4]).collect::<Vec<_>>()
        );
        assert!(game.won());
        assert!(game.auto_finish().is_empty());
        conservation(&game);
    }

    #[test]
    fn freecell_auto_finish_rejects_partial_completion() {
        let deck = arranged(&[(40, "2s"), (48, "Ks"), (49, "As")]);
        let game = Game::with_deck(rules("freecell").unwrap(), 0, deck).unwrap();
        let before = game.view();
        // The exposed ace can go up, but the king blocks the two of spades.
        assert!(game.auto_finish().is_empty());
        assert_eq!(game.view(), before);
    }
    #[test]
    fn tripeaks_wrapping_shared_blockers_and_last_draw() {
        // A single card (19) is the last blocker on both 9 and 10.
        let deck = arranged(&[(18, "Ks"), (20, "Ah"), (19, "Kc"), (28, "Ad")]);
        let mut game = Game::with_deck(rules("tripeaks").unwrap(), 0, deck).unwrap();
        let start = game.view();
        assert_eq!(start.stock, 23);
        assert_eq!(start.slots.iter().filter(|s| s.exposed).count(), 10);
        assert!(start.slots[..18]
            .iter()
            .all(|s| s.card.is_none() && !s.empty));
        for i in [0, 28, usize::MAX] {
            assert!(game.apply(Action::Play(i)).is_err());
        }
        assert_eq!(game.view(), start);
        game.apply(Action::Play(18)).unwrap();
        game.apply(Action::Play(20)).unwrap();
        let before = game.view();
        assert!(!before.slots[9].exposed && !before.slots[10].exposed);
        game.apply(Action::Play(19)).unwrap();
        let after = game.view();
        assert!(after.slots[9].exposed && after.slots[10].exposed);
        assert!(after.slots[19].empty);
        conservation(&game);
        game.undo().unwrap();
        assert_eq!(game.view(), before);
        for _ in 0..23 {
            game.apply(Action::Draw).unwrap();
        }
        assert!(game.apply(Action::Draw).is_err());
        conservation(&game);
    }

    #[test]
    fn pyramid_pair_requires_simultaneous_exposure_and_recycles_twice() {
        use crate::Pick::{Slot, Waste};
        let deck = arranged(&[(15, "8s"), (21, "5h"), (22, "Kd"), (23, "Qd"), (28, "Ac")]);
        let mut game = Game::with_deck(rules("pyramid").unwrap(), 0, deck).unwrap();
        assert!(game.view().slots.iter().all(|s| s.card.is_some()));
        game.apply(Action::Remove(Slot(22), None)).unwrap();
        let before = game.view();
        for step in [
            Action::Remove(Slot(21), Some(Slot(15))),
            Action::Remove(Slot(21), Some(Slot(21))),
            Action::Remove(Slot(21), None),
            Action::Play(21),
        ] {
            assert!(game.apply(step).is_err());
            assert_eq!(game.view(), before);
        }
        game.apply(Action::Draw).unwrap();
        let before = game.view();
        game.apply(Action::Remove(Waste, Some(Slot(23)))).unwrap();
        assert!(game.view().waste.is_empty());
        conservation(&game);
        game.undo().unwrap();
        assert_eq!(game.view(), before);
        let order = game.table().stock.cards().to_vec();
        for _ in 0..23 {
            game.apply(Action::Draw).unwrap();
        }
        for left in [2, 1] {
            let end = game.view();
            assert_eq!(end.recycles_left, left);
            game.apply(Action::Draw).unwrap();
            assert_eq!(&game.table().stock.cards()[1..], &order);
            game.undo().unwrap();
            assert_eq!(game.view(), end);
            game.apply(Action::Draw).unwrap();
            for _ in 0..24 {
                game.apply(Action::Draw).unwrap();
            }
        }
        assert!(game.apply(Action::Draw).is_err());
        assert_eq!(game.view().recycles_left, 0);
        conservation(&game);
    }

    #[test]
    fn clearing_games_win_with_stock_left_and_allow_undo_when_blocked() {
        use crate::Pick::Slot;
        // Keep all 28 stable positions. Leave only the top position occupied.
        let last_card = |id, code| {
            let mut game = Game::with_deck(rules(id).unwrap(), 0, arranged(&[(0, code)])).unwrap();
            for i in (1..28).rev() {
                game.table
                    .removed
                    .extend(game.table.slots.take(&[i]).unwrap());
            }
            game
        };
        for (id, finish, last) in [
            ("tripeaks", Action::Play(0), "Kh"),
            ("pyramid", Action::Remove(Slot(0), None), "Ks"),
        ] {
            let mut game = last_card(id, last);
            game.table.waste = vec![card("Ac")];
            game.apply(finish).unwrap();
            assert!(game.won() && !game.view().blocked && game.view().stock > 0);
            game.undo().unwrap();
            game = last_card(id, "8h");
            game.table.stock = Deck::new(vec![card("5d")]);
            game.table.recycles_left = 0;
            game.apply(Action::Draw).unwrap();
            assert_eq!(game.view().blocked, id == "tripeaks");
            game.undo().unwrap();
            game.table.stock = Deck::new(vec![card("3s")]);
            game.apply(Action::Draw).unwrap();
            assert!(game.view().blocked);
            game.undo().unwrap();
            assert!(!game.view().blocked);
        }
    }

    #[test]
    fn spider_modes_require_exact_frequencies_and_deal_five_rows() {
        for (id, n) in [("spider-1", 1), ("spider-2", 2), ("spider-4", 4)] {
            let deck = rules(id).unwrap().deck();
            assert_eq!(deck.len(), 104);
            for (i, suit) in Suit::ALL.iter().enumerate() {
                for rank in 2..=14 {
                    let c = Card::new(rank, *suit).unwrap();
                    assert_eq!(
                        deck.cards().iter().filter(|&&x| x == c).count(),
                        if i < n { 8 / n } else { 0 }
                    );
                }
            }
            let mut broken = deck.cards().to_vec();
            broken[11] = card("As");
            assert!(Game::with_deck(rules(id).unwrap(), 0, Deck::new(broken)).is_err());
            let mut game = Game::new(rules(id).unwrap(), 42);
            assert_eq!(game.table().face_down, [5, 5, 5, 5, 4, 4, 4, 4, 4, 4]);
            for remaining in (0..5).rev() {
                game.apply(Action::Draw).unwrap();
                assert_eq!(game.view().stock, remaining * 10);
                conservation(&game);
            }
            assert!(game.apply(Action::Draw).is_err());
        }
    }

    #[test]
    fn spider_allows_mixed_builds_but_only_moves_suited_runs() {
        for id in ["spider-2", "spider-4"] {
            let mut game = Game::new(rules(id).unwrap(), 42);
            let mut table = Table::empty(10, 0, Deck::standard());
            for (i, c) in ["5s", "6h", "7s"].iter().enumerate() {
                table.board.place(i, card(c)).unwrap();
            }
            game.table = table;
            let step = |from, to, count| action(Pile::Tableau(from), Pile::Tableau(to), count);
            game.apply(step(0, 1, 1)).unwrap();
            let mixed = game.view();
            assert!(game.apply(step(1, 2, 2)).is_err());
            assert!(game.apply(Action::Draw).is_err());
            assert_eq!(game.view(), mixed);
            game.apply(step(1, 0, 1)).unwrap();
            assert_eq!(game.view().tableau[0], [Some(card("5s"))]);
        }
    }

    #[test]
    fn spider_multi_run_deal_and_reveals_are_a_single_undo_step() {
        let mut game = Game::new(rules("spider-1").unwrap(), 1);
        // Reserve two aces for the next deal, then distribute every other card.
        let mut remaining = vec![];
        for _ in 0..6 {
            remaining.extend(Deck::from_suits(&[Suit::Spades], 1).cards());
        }
        let mut row = vec![card("As"); 2];
        row.extend(remaining.drain(..8));
        let mut table = Table::empty(10, 0, Deck::new(row));
        for i in 0..2 {
            table.board.place(i, remaining.pop().unwrap()).unwrap();
            table.face_down[i] = 1;
            for rank in (2..=13).rev() {
                table
                    .board
                    .place(i, Card::new(rank, Suit::Spades).unwrap())
                    .unwrap();
            }
        }
        for (i, card) in remaining.into_iter().enumerate() {
            table.board.place(2 + i % 8, card).unwrap();
        }
        game.table = table;
        conservation(&game);
        let before = game.table().clone();
        game.apply(Action::Draw).unwrap();
        conservation(&game);
        assert_eq!(game.view().completed_runs, [Suit::Spades; 2]);
        assert_eq!(game.table().face_down, [0; 10]);
        assert_eq!(game.moves(), 1);
        game.undo().unwrap();
        assert_eq!(&before, game.table());
    }

    #[test]
    fn spider_finishes_after_eight_runs_in_every_mode() {
        for id in ["spider-1", "spider-2", "spider-4"] {
            let mut game = Game::new(rules(id).unwrap(), 0);
            let mut table = Table::empty(10, 0, Deck::new(vec![]));
            for (i, pack) in game.rules.deck().cards().chunks_exact(13).enumerate() {
                table
                    .board
                    .append_run(i, pack[..12].iter().rev().copied().collect())
                    .unwrap();
                table.board.place(8, pack[12]).unwrap();
            }
            game.table = table;
            for i in (0..8).rev() {
                game.apply(action(Pile::Tableau(8), Pile::Tableau(i), 1))
                    .unwrap();
                conservation(&game);
                assert_eq!(game.won(), i == 0);
            }
        }
    }
}
