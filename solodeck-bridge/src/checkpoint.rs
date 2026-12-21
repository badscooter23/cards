//! Store the original deal and its surviving actions. Replaying them validates
//! the save, reconstructs hidden cards and restores the engine's undo stack.
use super::{action_json, games, parse_action, timestamp_seed, Bridge, Game};
use serde_json::{json, Value};
use std::fs::{self, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

struct Checkpoint {
    game: Game,
    active: bool,
    elapsed: Duration,
}

impl Checkpoint {
    fn decode(bytes: &[u8]) -> Result<Self, String> {
        let data: Value = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
        if data["version"] != 1 {
            return Err("unsupported save version".into());
        }
        let id = data["game_id"].as_str().ok_or("missing game ID")?;
        let rules = games::rules(id).ok_or("unknown game")?;
        let seed = data["seed"]
            .as_str()
            .and_then(|s| s.parse::<u64>().ok())
            .ok_or("invalid seed")?;
        let active = data["active"].as_bool().ok_or("missing activity flag")?;
        let elapsed =
            Duration::from_millis(data["elapsed_ms"].as_u64().ok_or("invalid elapsed time")?);
        let actions = data["actions"].as_array().ok_or("invalid move history")?;
        if !actions.is_empty() && !active {
            return Err("inconsistent move history".into());
        }
        let mut game = Game::new(rules, seed);
        for action in actions {
            game.apply(parse_action(action)?)
                .map_err(|e| e.to_string())?;
        }
        if game.won() {
            return Err("saved deal is already complete".into());
        }
        Ok(Self {
            game,
            active,
            elapsed,
        })
    }

    fn summary(&self) -> Value {
        summary(&self.game, self.active, self.elapsed)
    }
}

fn summary(game: &Game, active: bool, elapsed: Duration) -> Value {
    json!({"game_id":game.info().id,"title":game.info().title,
        "seed":game.seed().to_string(),"moves":game.moves(),"active":active,
        "elapsed":elapsed.as_secs()})
}

// Publish only a fully written save. A competing window must never replace
// an existing checkpoint, even if both windows exit at the same time.
fn publish(path: &Path, bytes: &[u8]) -> io::Result<()> {
    if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
        fs::create_dir_all(parent)?;
    }
    let temp = path.with_extension(format!("{}.{}.tmp", std::process::id(), timestamp_seed()));
    let mut file = OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&temp)?;
    let result = (|| {
        file.write_all(bytes)?;
        file.sync_all()?;
        drop(file);
        fs::hard_link(&temp, path)
    })();
    let _ = fs::remove_file(temp);
    result
}

impl Bridge {
    fn checkpoint_path(&self) -> PathBuf {
        self.stats.path().with_extension("checkpoint.json")
    }

    fn read_checkpoint(&self) -> Result<Option<Vec<u8>>, String> {
        match fs::read(self.checkpoint_path()) {
            Ok(bytes) => Ok(Some(bytes)),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(format!("Could not read saved game: {e}")),
        }
    }

    pub(super) fn checkpoint(&self) -> Result<Value, String> {
        let Some(bytes) = self.read_checkpoint()? else {
            return Ok(Value::Null);
        };
        Ok(match Checkpoint::decode(&bytes) {
            Ok(saved) => saved.summary(),
            Err(reason) => json!({"error":format!("Cannot resume this saved game: {reason}")}),
        })
    }

    pub(super) fn save_exit(&mut self) -> Result<Value, String> {
        let game = self.game.as_ref().ok_or("no game to save")?;
        if game.won() || self.recorded {
            return Err("this game has ended".into());
        }
        let elapsed = self.elapsed();
        let data = json!({"version":1,"game_id":game.info().id,"seed":game.seed().to_string(),
            "active":self.active,"elapsed_ms":elapsed.as_millis(),
            "actions":game.actions().map(action_json).collect::<Vec<_>>()});
        if let Err(e) = publish(&self.checkpoint_path(), data.to_string().as_bytes()) {
            return Err(match e.kind() {
                io::ErrorKind::AlreadyExists => {
                    "Another saved game already exists. Resume it in a separate window before saving here.".into()
                }
                _ => format!("Could not save game: {e}"),
            });
        }
        let result = summary(game, self.active, elapsed);
        self.clear_session();
        Ok(result)
    }

    pub(super) fn resume(&mut self) -> Result<Value, String> {
        if self.game.is_some() {
            return Err("a game is already open".into());
        }
        let bytes = self.read_checkpoint()?.ok_or("no saved game")?;
        let saved = Checkpoint::decode(&bytes)?;
        fs::remove_file(self.checkpoint_path())
            .map_err(|e| format!("Could not open saved game: {e}"))?;
        self.game = Some(saved.game);
        self.active = saved.active;
        self.carried = saved.elapsed;
        self.started = Instant::now();
        self.view()
    }

    pub(super) fn prepare_new_game(&mut self, discard: bool) -> Result<(), String> {
        if self.game.is_some() {
            return self.close();
        }
        let Some(bytes) = self.read_checkpoint()? else {
            return Ok(());
        };
        if !discard {
            return Err("A saved game is available. Resume it or confirm a fresh game.".into());
        }
        // Move the save out of the resume slot before accounting for it. Put
        // it back if recording the abandonment fails.
        let path = self.checkpoint_path();
        let pending = path.with_extension(format!("{}.discard", timestamp_seed()));
        fs::rename(&path, &pending).map_err(|e| e.to_string())?;
        if let Ok(saved) = Checkpoint::decode(&bytes) {
            if saved.active {
                let result = super::GameResult::new(
                    saved.game.info(),
                    saved.game.seed(),
                    super::Outcome::Abandoned,
                    saved.game.moves(),
                    saved.elapsed.as_secs(),
                );
                if let Err(e) = self.stats.append(&result) {
                    fs::rename(&pending, &path).map_err(|restore| {
                        format!(
                            "Could not record result: {e}. Save preserved at {}: {restore}",
                            pending.display()
                        )
                    })?;
                    return Err(e.to_string());
                }
            }
        }
        let _ = fs::remove_file(pending);
        Ok(())
    }

    /// A host shutting down without an explicit exit choice preserves play.
    pub fn suspend(&mut self) -> Result<(), String> {
        if self.active && !self.recorded && self.game.as_ref().is_some_and(|g| !g.won()) {
            self.save_exit()?;
            Ok(())
        } else {
            self.close()
        }
    }
}
