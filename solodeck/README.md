# SoloDeck

**A little time for yourself.** Nine modes are available in the web and
native desktop apps. Select a game, then choose **Rules** to see how it works.

| Mode | How to play |
| --- | --- |
| Klondike · Draw 1 or 3 | Alternate colors in descending order. Only kings start empty columns. |
| FreeCell | Use four temporary cells to free cards for the foundations. |
| Yukon | Drag any face-up card with its entire group. Only the lead card has to fit. |
| TriPeaks | Click a card one rank above or below the waste. Aces connect to kings and twos. Clear all three peaks in one stock pass. |
| Pyramid | Click exposed pairs totaling 13 or single kings. You can use the waste and have three stock passes. Clear the pyramid to win. |
| Spider · 1, 2 or 4 suits | Stack down by rank, move groups in one suit, and clear eight king-to-ace runs. Fill all ten columns before dealing a row. |

See the [play guide](../solitaire/README.md#controls) and
[development roadmap](ROADMAP.md) for variant details.

## Standalone desktop game

From the repository root, run `python -m solitaire` or
`python -m solitaire --game freecell`. The [native Tk
application](../solitaire/README.md) launches its own instance of the
same Rust bridge as the browser preview, with no server or browser.
The game selector, deal numbers, move rules, auto-finish, and statistics
come from the shared engine. The two interfaces keep separate results
files. Use `--seed` with the same game ID to replay a web deal on desktop.

## Browser preview

The new Rust engines and web interface work in a local development preview
without installing Tauri. From the repository root, with Rust and Node.js:

```sh
cd solodeck
npm run preview
```

Open **http://127.0.0.1:4178** in a browser. The preview is local-only and
uses the actual compiled Rust game engine, not a JavaScript simulation.
Stop it with Ctrl+C. It is a development tool, not the distributable
desktop app. Its results are saved in `.preview-data/results-v1.tsv`;
the desktop game uses its platform app-data directory.
The preview supports one session. Reloading the page reconnects to that
current deal while the server is running.

## Starting, saving and exiting

**New Game** deals a fresh shuffle in the current mode. Changing modes or
starting over asks for confirmation once you have played a move.

Use **Exit** before closing the browser tab. **Save & Exit** pauses the
clock and saves your deal. **Exit Without Saving** ends it. **Cancel**
returns to play. After exit, the browser shows a screen where you can
close the tab safely or start another game. Closing the tab alone leaves
the server session running. A normal server shutdown also tries to save
a game in progress.

Next time, choose **Resume** to restore the board, moves, undo history
and elapsed play time, or **New Game** to confirm discarding the save.
Resuming frees the save slot. Use **Save & Exit** again to pause later.
The preview stores one `.preview-data/results-v1.checkpoint.json` beside
its statistics. Set `SOLODECK_PREVIEW_STATS` to a different results path
for a separate profile. Desktop saves and results are separate by default.

## Why Rust and Tauri?

The game engine should not depend on a particular UI or language runtime.
Rust provides a reusable native core with a stable C interface. Tauri
provides a cross-platform desktop shell around a modern HTML/CSS frontend,
with system text rendering, high-DPI support and per-platform installers.
On Windows, macOS and Linux it uses the system webview; it is not one
universal binary and supported webview versions differ.

The optional Tauri shell is separate from the working Tk application.
It needs a newer toolchain than Rust 1.75 and, on Linux, WebKitGTK 4.1
development packages. See [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/)
and [distribution](https://v2.tauri.app/distribute/) for the required
platform tooling and signing.

Once the prerequisites are installed, from `solodeck/`:

```sh
npm install
npm run tauri dev
npm run tauri build
```

The frontend build copies the existing, credited public-domain playing
card PNGs into its assets (one source of truth). Custom faces/back and
card sizes can be selected in Appearance without changing the game.

## Architecture

```text
cards-core/           Rust Card, Deck, Board, SlotBoard and existing C ABI
solodeck-engine/      Game rules, registry, actions, undo, results and stats
solodeck-bridge/      JSON boundary and current game session
solodeck/
  ui/                 Responsive web UI (shared by preview and desktop)
  src-tauri/          Thin desktop host, app-data paths and IPC
cards/                Existing Python library (compatibility reference)
solitaire/            Native Tk frontend and standalone Python Klondike API
```

Both clients read the mode registry. Each entry supplies its ID, short
rules, layout and rules factory. Spider shares one implementation across
three deck compositions. TriPeaks and Pyramid use the same fixed slots
and covering links. The bridge reports position, exposure, remaining
passes, completed runs and game-specific progress.

Cards hidden by the rules are sent to the UI as null, so there is no
chance of revealing their identities through the frontend state.
The engine validates each action against a temporary table and commits
only on success. Undo restores the exact prior table.

## Games and statistics

FreeCell deals all 52 cards face up to eight columns. Its four free cells
hold one card each, and the foundations build from ace to king. SoloDeck
allows a descending, alternating-color run to move onto a compatible card
or into an empty tableau column regardless of how many free cells are
occupied. Foundation moves are permanent. Klondike offers draw-one and
draw-three options, king-only empty columns, automatic exposure, and
unlimited stock recycling.

When Yukon has no legal moves, a popup offers **Undo** when available,
**New Game**, or **View Board**. The check includes unordered groups
and legal moves back from foundations. Dismissing the popup keeps the deal open.

FreeCell, Yukon and both Klondike modes automatically play the remaining cards
to the foundations when the engine confirms that these moves can win.
Klondike waits until every tableau card is face up and can draw or recycle
the stock while finishing.
Every game celebrates a win with confetti. The interface respects the
system's reduced-motion setting for both animations.

Statistics cover all games combined and each mode separately, including
each Spider suit count. They include wins, abandonments, win rate,
current and longest streaks, fastest win, fewest moves and total time.

The engine records each finished attempt with the game ID, seed, outcome,
move count, elapsed seconds and finish timestamp. Saving and untouched
deals do not affect statistics. Discarding a played deal counts as an
abandonment, even if all its moves were undone. Wins count immediately.
Results are appended to a versioned TSV file for spreadsheet import.

## Tests

```sh
cargo test --workspace --locked
python3 -m unittest discover -v
npm test --prefix solodeck
```

This covers card IDs, shuffles, deals, rule enforcement, hidden cards,
Spider runs, overlapping layouts, seeded wins, undo, statistics, the JSON
boundary and checkpoints across preview restarts. Run with a desktop
display to exercise the Tk controls. The independent C and Python clients are demonstrated in
[`cards-core`](../cards-core/README.md).
