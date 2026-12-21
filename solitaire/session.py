"""Native client for the same line-oriented SoloDeck bridge as the web preview."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from cards import Card
from .klondike import IllegalMoveError
from .layout import Hit, Pile


def stats_path() -> Path:
    """Use the same per-user data directory as the SoloDeck desktop shell."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "com.badscooter23.solodeck" / "results-v1.tsv"


def bridge_command():
    # Wheels include the native executable. In a checkout Cargo also checks
    # whether any of the workspace crates have changed since the last run.
    directory = Path(__file__).resolve().parent
    binary = directory / ("solodeck-bridge.exe" if os.name == "nt" else "solodeck-bridge")
    if binary.is_file():
        return [str(binary)]
    manifest = directory.parent / "solodeck-bridge" / "Cargo.toml"
    if not manifest.is_file():
        raise RuntimeError("Missing SoloDeck engine. Reinstall Solitaire from the repository.")
    return ["cargo", "run", "--quiet", "--locked", "--manifest-path", str(manifest),
            "--bin", "preview", "--"]


def _cards(codes):
    return tuple(Card.from_code(code) if code else None for code in codes)


class SoloDeck:
    """One private game session. Only public card identities cross the pipe."""

    def __init__(self, path=None):
        self._process = subprocess.Popen(
            [*bridge_command(), str(path if path is not None else stats_path())],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            self.games = {g["id"]: g["title"] for g in self._request("games")}
        except Exception:
            self.shutdown()
            raise

    def _request(self, command, payload=None):
        try:
            line = json.dumps({"command": command, "payload": payload or {}})
            self._process.stdin.write(line + "\n")
            self._process.stdin.flush()
            reply = self._process.stdout.readline()
            if not reply:
                raise RuntimeError("SoloDeck engine stopped. Check the Rust build output.")
            result = json.loads(reply)
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Cannot communicate with the SoloDeck engine: {error}") from error
        if not result["ok"]:
            raise IllegalMoveError(result["error"])
        return result["value"]

    def _update(self, state):
        self.game_id = state["game_id"]
        self.seed = state["seed"]
        self.description = state["description"]
        self.layout = state["layout"]
        self.progress = state["progress"]
        self.stock_action = state["stock_action"]
        self.can_draw = state["can_draw"]
        self.foundation_returns = state["foundation_returns"]
        self.completed_runs = state["completed_runs"]
        self.slots = state["slots"]
        self.recycles_left = state["recycles_left"]
        self.blocked = state["blocked"]
        self.tableau = tuple(_cards(column) for column in state["tableau"])
        self.face_down = tuple(column.count(None) for column in self.tableau)
        self.foundations = tuple(_cards(pile) for pile in state["foundations"])
        self.waste = _cards(state["waste"])
        self.cells = _cards(state["cells"])
        self.stock_count = state["stock"]
        self.draw_count = state["draw_count"]
        self.moves = state["moves"]
        self.active = state["active"]
        self.won = state["won"]
        self.victory = state.get("victory")
        self.auto_finish = state["auto_finish"]
        self._seconds = state["elapsed"]
        self._updated = time.monotonic()

    @property
    def elapsed(self):
        return self._seconds + (0 if self.won else int(time.monotonic() - self._updated))

    def visible_column(self, index):
        return self.tableau[index][self.face_down[index]:]

    def checkpoint(self):
        return self._request("checkpoint")

    def resume(self):
        self._update(self._request("resume"))

    def save_exit(self):
        return self._request("save_exit")

    def new_game(self, game_id, seed=None, *, discard_saved=False):
        payload = {"game_id": game_id, "seed": None if seed is None else str(seed),
                   "discard_saved": discard_saved}
        self._update(self._request("new_game", payload))

    def action(self, payload):
        self._update(self._request("action", payload))

    def draw(self):
        previous = len(self.waste)
        self.action({"kind": "draw"})
        return self.waste[previous:]

    def move(self, source: Hit, target: Pile):
        self.action({"kind": "move", "count": source.count,
                     "source": vars(source.pile), "target": vars(target)})

    def undo(self):
        self._update(self._request("undo"))

    def statistics(self):
        return self._request("stats")

    def close(self):
        # A failed save leaves the session available for a retry.
        self._request("close")

    def shutdown(self):
        # EOF preserves active play if the window ended unexpectedly.
        with self._process as process:
            process.stdin.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
