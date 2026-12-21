//! JSON boundary shared by desktop hosts. Rules stay in solodeck-engine.
mod checkpoint;
use cards_core::Suit;
use serde_json::{json, Value};
use solodeck_engine::{
    games,
    stats::{GameResult, Outcome, StatsStore, Summary},
    Action, Game, GameView, Layout, Pick, Pile,
};
use std::path::PathBuf;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub struct Bridge {
    game: Option<Game>,
    started: Instant,
    carried: Duration,
    active: bool,
    recorded: bool,
    victory: Option<Value>,
    stats: StatsStore,
}

impl Bridge {
    pub fn new(stats_file: impl Into<PathBuf>) -> Self {
        Self {
            game: None,
            started: Instant::now(),
            carried: Duration::ZERO,
            active: false,
            recorded: false,
            victory: None,
            stats: StatsStore::new(stats_file),
        }
    }

    fn elapsed(&self) -> Duration {
        self.carried.saturating_add(self.started.elapsed())
    }

    fn clear_session(&mut self) {
        self.game = None;
        self.active = false;
        self.recorded = false;
        self.victory = None;
        self.carried = Duration::ZERO;
    }

    fn view(&self) -> Result<Value, String> {
        let game = self.game.as_ref().ok_or("start a game first")?;
        let mut view = view_json(game.view(), game.seed(), self.elapsed().as_secs());
        view["active"] = json!(self.active);
        if let Some(victory) = &self.victory {
            view["victory"] = victory.clone();
        }
        view["auto_finish"] = json!(game
            .auto_finish()
            .into_iter()
            .map(action_json)
            .collect::<Vec<_>>());
        Ok(view)
    }

    fn record(&mut self, abandon: bool) -> Result<(), String> {
        if self.recorded {
            return Ok(());
        }
        if let Some(game) = &self.game {
            let outcome = if game.won() {
                Outcome::Won
            } else if abandon && self.active {
                Outcome::Abandoned
            } else {
                return Ok(());
            };
            let result = GameResult::new(
                game.info(),
                game.seed(),
                outcome,
                game.moves(),
                self.elapsed().as_secs(),
            );
            let victory = if outcome == Outcome::Won {
                self.stats
                    .summary(Some(game.info().id))
                    .ok()
                    .map(|previous| {
                        json!({
                            "streak": previous.current_streak + 1,
                            "previous_best": previous.longest_streak
                        })
                    })
            } else {
                None
            };
            self.stats.append(&result).map_err(|e| e.to_string())?;
            self.recorded = true;
            self.victory = victory;
        }
        Ok(())
    }

    pub fn close(&mut self) -> Result<(), String> {
        self.record(true)?;
        self.clear_session();
        Ok(())
    }

    pub fn dispatch(&mut self, command: &str, payload: Value) -> Result<Value, String> {
        match command {
            "games" => Ok(json!(games::registry()
                .iter()
                .map(|g| { json!({"id":g.id,"title":g.title,"description":g.description}) })
                .collect::<Vec<_>>())),
            "checkpoint" => self.checkpoint(),
            "resume" => self.resume(),
            "save_exit" => self.save_exit(),
            "exit" => self.close().map(|_| Value::Null),
            "new_game" => {
                let id = payload["game_id"].as_str().ok_or("missing game ID")?;
                let rules = games::rules(id).ok_or("unknown game")?;
                let seed = match payload.get("seed") {
                    Some(Value::String(value)) if !value.is_empty() => {
                        value.parse::<u64>().map_err(|_| "invalid seed")?
                    }
                    Some(Value::Null) | None => timestamp_seed(),
                    _ => return Err("seed must be an unsigned integer string".into()),
                };
                self.prepare_new_game(payload["discard_saved"] == true)?;
                self.game = Some(Game::new(rules, seed));
                self.started = Instant::now();
                self.active = false;
                self.recorded = false;
                self.victory = None;
                self.view()
            }
            "state" => self.view(),
            "action" => {
                if self.recorded {
                    return Err("this attempt has ended; start a new game".into());
                }
                let action = parse_action(&payload)?;
                self.game
                    .as_mut()
                    .ok_or("start a game first")?
                    .apply(action)
                    .map_err(|e| e.to_string())?;
                self.active = true;
                self.record(false)?;
                self.view()
            }
            "undo" => {
                if self.recorded {
                    return Err("this attempt has ended; start a new game".into());
                }
                self.game
                    .as_mut()
                    .ok_or("start a game first")?
                    .undo()
                    .map_err(|e| e.to_string())?;
                self.view()
            }
            "stats" => {
                let results = self.stats.read().map_err(|e| e.to_string())?;
                Ok(json!({
                    "overall": summary_json(solodeck_engine::stats::summarize(&results,None)),
                    "games": games::registry().iter().map(|g| json!({
                        "id":g.id,"title":g.title,"summary":summary_json(solodeck_engine::stats::summarize(&results,Some(g.id)))
                    })).collect::<Vec<_>>()
                }))
            }
            _ => Err("unknown command".into()),
        }
    }
}

fn timestamp_seed() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos() as u64
}

fn index(value: &Value) -> Result<usize, String> {
    value
        .as_u64()
        .and_then(|v| usize::try_from(v).ok())
        .ok_or_else(|| "invalid pile index".into())
}

fn parse_pile(value: &Value) -> Result<Pile, String> {
    match value["kind"].as_str() {
        Some("tableau") => Ok(Pile::Tableau(index(&value["index"])?)),
        Some("cell") => Ok(Pile::Cell(index(&value["index"])?)),
        Some("foundation") => {
            let suit = u8::try_from(index(&value["index"])?)
                .ok()
                .and_then(Suit::from_number)
                .ok_or("invalid foundation suit")?;
            Ok(Pile::Foundation(suit))
        }
        Some("waste") => Ok(Pile::Waste),
        _ => Err("invalid pile kind".into()),
    }
}

fn parse_pick(value: &Value) -> Result<Pick, String> {
    match value["kind"].as_str() {
        Some("slot") => Ok(Pick::Slot(index(&value["index"])?)),
        Some("waste") => Ok(Pick::Waste),
        _ => Err("select a layout card or the top waste card".into()),
    }
}

fn pick_json(pick: Pick) -> Value {
    match pick {
        Pick::Slot(i) => json!({"kind":"slot","index":i}),
        Pick::Waste => json!({"kind":"waste"}),
    }
}

fn parse_action(value: &Value) -> Result<Action, String> {
    match value["kind"].as_str() {
        Some("draw") => Ok(Action::Draw),
        Some("play") => Ok(Action::Play(index(&value["index"])?)),
        Some("remove") => Ok(Action::Remove(
            parse_pick(&value["first"])?,
            value
                .get("second")
                .filter(|v| !v.is_null())
                .map(parse_pick)
                .transpose()?,
        )),
        Some("move") => Ok(Action::Move {
            source: parse_pile(&value["source"])?,
            target: parse_pile(&value["target"])?,
            count: index(&value["count"])?,
        }),
        _ => Err("invalid game action".into()),
    }
}

fn pile_json(pile: Pile) -> Value {
    match pile {
        Pile::Tableau(index) => json!({"kind": "tableau", "index": index}),
        Pile::Cell(index) => json!({"kind": "cell", "index": index}),
        Pile::Foundation(suit) => json!({"kind": "foundation", "index": suit as u8}),
        Pile::Waste => json!({"kind": "waste"}),
    }
}

fn action_json(action: Action) -> Value {
    match action {
        Action::Draw => json!({"kind": "draw"}),
        Action::Play(i) => json!({"kind":"play","index":i}),
        Action::Remove(a, b) => {
            json!({"kind":"remove","first":pick_json(a),"second":b.map(pick_json)})
        }
        Action::Move {
            source,
            target,
            count,
        } => json!({
            "kind": "move", "source": pile_json(source), "target": pile_json(target), "count": count
        }),
    }
}

fn view_json(view: GameView, seed: u64, elapsed: u64) -> Value {
    let layout = view.info.layout;
    let (name, stock_action, done, total, unit) = match layout {
        Layout::TriPeaks | Layout::Pyramid => (
            if layout == Layout::Pyramid {
                "pyramid"
            } else {
                "tripeaks"
            },
            Some("draw"),
            view.slots.iter().filter(|s| s.empty).count(),
            view.slots.len(),
            "cleared",
        ),
        Layout::Spider => ("spider", Some("deal"), view.completed_runs.len(), 8, "runs"),
        _ => (
            "columns",
            view.draw_count.map(|_| "draw"),
            view.foundations.iter().map(Vec::len).sum::<usize>(),
            52,
            "cards",
        ),
    };
    let can_recycle =
        !view.waste.is_empty() && (view.recycles_left > 0 || layout == Layout::Klondike);
    json!({
        "layout":name, "stock_action":stock_action,
        "can_draw":view.stock>0 || can_recycle,
        "blocked":view.blocked, "recycles_left":view.recycles_left,
        "slots":view.slots.iter().map(|s|json!({"row":s.row,"x2":s.x2,"empty":s.empty,"exposed":s.exposed,"card":s.card.map(|c|c.code())})).collect::<Vec<_>>(),
        "completed_runs":view.completed_runs.iter().map(|s|*s as u8).collect::<Vec<_>>(),
        "foundation_returns":matches!(layout,Layout::Klondike|Layout::Yukon),
        "progress":{"done":done,"total":total,"unit":unit},
        "description":view.info.description,
        "game_id":view.info.id, "title":view.info.title, "seed":seed.to_string(),
        "tableau":view.tableau.iter().map(|column| column.iter().map(|c| c.map(|c| c.code())).collect::<Vec<_>>()).collect::<Vec<_>>(),
        "stock":view.stock,
        "waste":view.waste.iter().map(|c| c.code()).collect::<Vec<_>>(),
        "cells":view.cells.iter().map(|c| c.map(|c|c.code())).collect::<Vec<_>>(),
        "foundations":if name=="columns" {view.foundations.iter().map(|pile|pile.iter().map(|c|c.code()).collect::<Vec<_>>()).collect::<Vec<_>>()} else {vec![]},
        "moves":view.moves, "won":view.won, "can_undo":view.can_undo,
        "draw_count":view.draw_count, "elapsed":elapsed
    })
}

fn summary_json(s: Summary) -> Value {
    json!({"played":s.played,"won":s.won,"abandoned":s.abandoned,
           "win_percent":s.win_percent,"current_streak":s.current_streak,
           "longest_streak":s.longest_streak,"best_seconds":s.best_seconds,
           "best_moves":s.best_moves,"total_seconds":s.total_seconds})
}

#[cfg(test)]
mod tests {
    use super::*;
    use cards_core::{Card, Deck};

    #[test]
    fn commands_and_stats_use_real_game_engine() {
        let path = std::env::temp_dir().join(format!("solodeck-bridge-{}.tsv", timestamp_seed()));
        let mut bridge = Bridge::new(&path);
        let games = bridge.dispatch("games", json!({})).unwrap();
        assert_eq!(games.as_array().unwrap().len(), games::registry().len());
        let state = bridge
            .dispatch("new_game", json!({"game_id":"klondike-1","seed":"42"}))
            .unwrap();
        assert_eq!(state["stock"], 24);
        assert_eq!(state["auto_finish"], json!([]));
        assert!(state["tableau"][6][0].is_null());
        bridge.dispatch("action", json!({"kind":"draw"})).unwrap();
        let freecell = bridge
            .dispatch("new_game", json!({"game_id":"freecell","seed":"42"}))
            .unwrap();
        assert_eq!(freecell["cells"], json!([null, null, null, null]));
        assert_eq!(freecell["tableau"].as_array().unwrap().len(), 8);
        assert!(bridge.dispatch("action", json!({"kind":"draw"})).is_err());
        bridge
            .dispatch(
                "action",
                json!({"kind":"move","source":{"kind":"tableau","index":0},
          "target":{"kind":"cell","index":0},"count":1}),
            )
            .unwrap();
        let stats = bridge.dispatch("stats", json!({})).unwrap();
        assert_eq!(stats["overall"]["played"], 1);
        bridge.close().unwrap();
        bridge.close().unwrap(); // must not double count
        let stats = bridge.dispatch("stats", json!({})).unwrap();
        assert_eq!(stats["overall"]["played"], 2);
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn victory_tracks_restarted_tied_and_record_streaks_per_mode() {
        let path = std::env::temp_dir().join(format!("solodeck-streak-{}.tsv", timestamp_seed()));
        let mut bridge = Bridge::new(&path);
        let ordered: Vec<_> = std::iter::once(14)
            .chain(2..=13)
            .flat_map(|rank| Suit::ALL.map(|suit| Card::new(rank, suit).unwrap()))
            .collect();
        let columns: Vec<_> = ordered
            .chunks(7)
            .take(4)
            .chain(ordered[28..].chunks(6))
            .map(|column| column.iter().rev().copied().collect::<Vec<_>>())
            .collect();
        let deck = Deck::new((0..52).map(|i| columns[i % 8][i / 8]).collect());
        for (seed, outcome) in [Outcome::Won, Outcome::Won, Outcome::Abandoned]
            .into_iter()
            .enumerate()
        {
            bridge
                .stats
                .append(&GameResult::new(
                    games::FREECELL,
                    seed as u64,
                    outcome,
                    5,
                    30,
                ))
                .unwrap();
        }
        bridge
            .stats
            .append(&GameResult::new(games::KLONDIKE_1, 3, Outcome::Won, 5, 30))
            .unwrap();

        for streak in 1..=3 {
            let start = bridge
                .dispatch("new_game", json!({"game_id": "freecell"}))
                .unwrap();
            assert!(start.get("victory").is_none());
            let game = Game::with_deck(games::rules("freecell").unwrap(), streak + 3, deck.clone())
                .unwrap();
            let plan = game.auto_finish();
            bridge.game = Some(game);
            for action in plan {
                bridge.dispatch("action", action_json(action)).unwrap();
            }
            let victory = json!({"streak": streak, "previous_best": 2});
            for _ in 0..2 {
                let state = bridge.dispatch("state", json!({})).unwrap();
                assert_eq!(state["won"], true);
                assert_eq!(state["victory"], victory);
            }
        }
        assert_eq!(bridge.stats.read().unwrap().len(), 7);
        std::fs::remove_file(path).unwrap();
    }
}
