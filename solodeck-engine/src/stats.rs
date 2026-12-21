//! Versioned local results log and per-game statistics. No UI dependency.
//!
//! Only finished attempts (won or explicitly abandoned) affect the win
//! percentage. An in-progress deal is not counted until it ends.

use crate::GameInfo;
use std::fs::{self, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome {
    Won,
    Abandoned,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GameResult {
    pub game_id: String,
    pub seed: u64,
    pub outcome: Outcome,
    pub moves: usize,
    pub seconds: u64,
    pub finished_at: u64,
}

impl GameResult {
    pub fn new(info: GameInfo, seed: u64, outcome: Outcome, moves: usize, seconds: u64) -> Self {
        Self {
            game_id: info.id.to_string(),
            seed,
            outcome,
            moves,
            seconds,
            finished_at: SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_secs(),
        }
    }

    fn encode(&self) -> io::Result<String> {
        if self.game_id.is_empty() || self.game_id.contains(['\t', '\n', '\r']) {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "invalid game ID",
            ));
        }
        let outcome = if self.outcome == Outcome::Won {
            "won"
        } else {
            "abandoned"
        };
        Ok(format!(
            "{}\t{}\t{}\t{}\t{}\t{}\n",
            self.game_id, self.seed, outcome, self.moves, self.seconds, self.finished_at
        ))
    }

    fn decode(line: &str) -> Option<Self> {
        let mut fields = line.split('\t');
        let game_id = fields.next()?.to_string();
        let seed = fields.next()?.parse().ok()?;
        let outcome = match fields.next()? {
            "won" => Outcome::Won,
            "abandoned" => Outcome::Abandoned,
            _ => return None,
        };
        let moves = fields.next()?.parse().ok()?;
        let seconds = fields.next()?.parse().ok()?;
        let finished_at = fields.next()?.parse().ok()?;
        if game_id.is_empty() || fields.next().is_some() {
            return None;
        }
        Some(Self {
            game_id,
            seed,
            outcome,
            moves,
            seconds,
            finished_at,
        })
    }
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Summary {
    pub played: usize,
    pub won: usize,
    pub abandoned: usize,
    pub win_percent: f64,
    pub current_streak: usize,
    pub longest_streak: usize,
    pub best_seconds: Option<u64>,
    pub best_moves: Option<usize>,
    pub total_seconds: u64,
}

pub fn summarize<'a>(
    results: impl IntoIterator<Item = &'a GameResult>,
    game_id: Option<&str>,
) -> Summary {
    let mut summary = Summary::default();
    for result in results {
        if game_id.is_some_and(|id| id != result.game_id) {
            continue;
        }
        summary.played += 1;
        summary.total_seconds = summary.total_seconds.saturating_add(result.seconds);
        match result.outcome {
            Outcome::Won => {
                summary.won += 1;
                summary.current_streak += 1;
                summary.longest_streak = summary.longest_streak.max(summary.current_streak);
                summary.best_seconds = Some(
                    summary
                        .best_seconds
                        .map_or(result.seconds, |s| s.min(result.seconds)),
                );
                summary.best_moves = Some(
                    summary
                        .best_moves
                        .map_or(result.moves, |m| m.min(result.moves)),
                );
            }
            Outcome::Abandoned => {
                summary.abandoned += 1;
                summary.current_streak = 0;
            }
        }
    }
    if summary.played > 0 {
        summary.win_percent = 100.0 * summary.won as f64 / summary.played as f64;
    }
    summary
}

/// One append-only file, suitable for use from a single running application.
/// The caller provides the app-data directory, so no paths are hardcoded.
pub struct StatsStore {
    path: PathBuf,
}

impl StatsStore {
    pub fn new(path: impl Into<PathBuf>) -> Self {
        Self { path: path.into() }
    }
    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn append(&self, result: &GameResult) -> io::Result<()> {
        let line = result.encode()?;
        if let Some(parent) = self.path.parent() {
            if !parent.as_os_str().is_empty() {
                fs::create_dir_all(parent)?;
            }
        }
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.path)?;
        file.write_all(line.as_bytes())?;
        file.sync_data()
    }

    pub fn read(&self) -> io::Result<Vec<GameResult>> {
        let input = match fs::read_to_string(&self.path) {
            Ok(text) => text,
            Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(Vec::new()),
            Err(error) => return Err(error),
        };
        input
            .lines()
            .enumerate()
            .filter(|(_, line)| !line.is_empty())
            .map(|(index, line)| {
                GameResult::decode(line).ok_or_else(|| {
                    io::Error::new(
                        io::ErrorKind::InvalidData,
                        format!("invalid stats record on line {}", index + 1),
                    )
                })
            })
            .collect()
    }

    pub fn summary(&self, game_id: Option<&str>) -> io::Result<Summary> {
        Ok(summarize(&self.read()?, game_id))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::games::{FREECELL, KLONDIKE_1, KLONDIKE_3};

    #[test]
    fn different_games_have_independent_statistics() {
        let results = [
            GameResult::new(KLONDIKE_1, 1, Outcome::Won, 80, 300),
            GameResult::new(FREECELL, 2, Outcome::Abandoned, 10, 120),
            GameResult::new(KLONDIKE_1, 3, Outcome::Won, 72, 310),
            GameResult::new(KLONDIKE_1, 4, Outcome::Abandoned, 5, 40),
            GameResult::new(KLONDIKE_3, 5, Outcome::Won, 85, 400),
            GameResult::new(KLONDIKE_1, 6, Outcome::Won, 90, 200),
        ];
        let stats = summarize(&results, Some(KLONDIKE_1.id));
        assert_eq!(stats.played, 4);
        assert_eq!(stats.won, 3);
        assert_eq!(stats.abandoned, 1);
        assert_eq!(stats.win_percent, 75.0);
        assert_eq!(stats.best_moves, Some(72));
        assert_eq!(stats.best_seconds, Some(200));
        assert_eq!(stats.longest_streak, 2);
        assert_eq!(stats.current_streak, 1);
        assert_eq!(summarize(&results, Some(FREECELL.id)).win_percent, 0.0);
        assert_eq!(summarize(&results, Some(KLONDIKE_3.id)).win_percent, 100.0);
        assert_eq!(summarize(&results, None).played, 6);
    }

    #[test]
    fn results_round_trip_to_disk() {
        let path = std::env::temp_dir().join(format!(
            "solodeck-stats-{}-{}.tsv",
            std::process::id(),
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let store = StatsStore::new(path.clone());
        let result = GameResult::new(FREECELL, u64::MAX, Outcome::Won, 123, 444);
        assert!(store.read().unwrap().is_empty());
        store.append(&result).unwrap();
        assert_eq!(store.read().unwrap(), vec![result]);
        assert_eq!(store.summary(Some("freecell")).unwrap().win_percent, 100.0);
        fs::remove_file(path).unwrap();
    }
}
