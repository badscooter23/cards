# SoloDeck game roadmap

**Implemented scope** · Four new games, six new modes, nine modes in total.
Every release includes the native Tk app and the web interface. Both use the
same Rust rules, seeded deals, undo history and statistics calculations.

## Implementation order

| Milestone | Playable addition | Why here | Relative effort |
| --- | --- | --- | --- |
| M0 | Existing games on the updated interface | Remove assumptions that would break the next games | Small |
| M1 | Yukon | Reuse seven columns and four foundations to test the changes | Small |
| M2 | TriPeaks | Introduce overlapping cards and single-click play | Medium |
| M3 | Pyramid | Reuse TriPeaks coverage logic and add pair selection | Medium |
| M4 | Spider · 1 suit | Add repeated cards, ten columns, row deals and completed runs | Large |
| M5 | Spider · 2 suits and 4 suits | Exercise mixed suits in the same Spider implementation | Small |

All six additions are implemented in the shared engine, the native Tk
window and the web interface. The [play guide](../solitaire/README.md)
lists launch IDs and controls. Live browser checks remain open below.

## M0 · Make the existing clients ready

- [x] In [the engine](../solodeck-engine/src/lib.rs) and [JSON bridge](../solodeck-bridge/src/lib.rs),
  describe the board layout, available piles, stock action, foundation behavior
  and progress units explicitly. Retain the current command names and fields.
- [x] Update [Tk](../solitaire/gui.py), its [layout](../solitaire/layout.py)
  and [session](../solitaire/session.py), and the [web client](ui/app.js).
  Use the engine’s progress units and stock action. Yukon needs foundations without a stock.
- [x] Keep the [registry](../solodeck-engine/src/games.rs) as the source of
  IDs, names and short rules. Show the rules in both clients. Make the
  [desktop statistics dialog](../solitaire/results.py) scroll or filter so
  all nine modes plus the overall summary fit at 800 × 620.
- [x] Record baseline deals and action sequences for both Klondike modes and
  FreeCell. Verify unchanged results after the refactor. Replace tests that
  assume exactly three games with checks for unique, expected IDs.

## Game milestones and rule choices

These defaults define the first release of each mode. The linked rules
describe common variants. Keep the chosen rules visible to players.

### M1 · Yukon · `yukon`

- [x] Deal column lengths **1, 6, 7, 8, 9, 10, 11** with 0 through 6 hidden
  cards respectively. Show four suit foundations and no stock or waste.
- [x] Allow a drag starting at any face-up card, carrying every card below it
  even when unordered. Only the lead card must fit one rank below the
  opposite-color destination. Only a king can lead into an empty column.
- [x] Reveal newly exposed cards. Allow foundation returns as in SoloDeck
  Klondike. Reuse verified auto-finish and win at 52 foundation cards.
- [x] **Acceptance test** — Move a disordered group onto a valid card, expose
  a hidden card and undo. The original group and hidden state must return.
  Reject the same move in Klondike. [Yukon rules](https://www.solitairebliss.com/yukon)

### M2 · TriPeaks · `tripeaks`

- [x] Deal 28 positions in rows of **3, 6, 9, 10**. Start with the bottom ten
  face up, one waste card and 23 stock cards. Reveal a card when both cards
  covering it are gone.
- [x] Click an exposed card one rank above or below the waste to play it.
  Ignore suit and **allow king–ace wrapping**. Draw one at a time with no recycle.
  Win when all 28 positions are clear, even with stock left.
- [x] **Acceptance test** — Clear a shared covering card, verify every newly
  available position and undo the reveal. Test both wrap directions and a
  legal last play with an empty stock. [TriPeaks setup](https://solitaired.com/tripeaks-solitaire)
  and [wrapping variants](https://www.solitairebliss.com/blog/how-to-play-tripeaks-solitaire)

### M3 · Pyramid · `pyramid`

- [x] Deal 28 face-up cards in seven rows and 24 cards to stock. Covered
  cards remain visible but unplayable. Draw one to waste. Allow **three
  passes total** with two unshuffled recycles. Show passes remaining.
- [x] Select two exposed cards totaling 13, including the top waste card
  when useful. An ace counts as 1, a jack as 11 and a queen as 12.
  Remove an exposed king alone. Win by clearing the pyramid.
- [x] **Acceptance test** — Reject a pair if one card still covers the other.
  Highlight the first selection locally. Canceling it costs no move.
  Validate both cards together in Rust. Undo restores the pair in one step.
  Test undo across the final recycle. [Pyramid rules](https://solitaired.com/pyramid-solitaire)

### M4–M5 · Spider · one ruleset, three deals

| Milestone | Game ID | Suits | Copies of each rank per included suit |
| --- | --- | --- | ---: |
| M4 | `spider-1` | Spades | 8 |
| M5 | `spider-2` | Spades, hearts | 4 |
| M5 | `spider-4` | All four | 2 |

- [x] Deal **104 cards** per mode. Four columns start with six cards each
  and six with five each. Only the last card of each column starts face up.
  The remaining 50 cards provide five deals of ten.
- [x] Build down by one regardless of suit. Move a group only when it descends
  in one suit. Any movable group or single card can fill a space. Require
  all columns occupied before dealing one face-up card to each column.
- [x] Automatically remove each complete same-suit king-to-ace run, reveal
  exposed cards and repeat until stable. Show deals left and runs completed
  out of eight. Eight runs win. [Spider rules](https://solitaired.com/spider-solitaire)
- [x] **M4 acceptance test** — A row deal that completes multiple runs must
  undo in one step, including every removal, flip and stock change.
- [x] **M5 acceptance test** — A mixed-suit sequence can be built but cannot
  move together or score as a run. Verify exact card counts and independent
  win streaks for all three IDs.

## Where to extend the core libraries

Add reusable operations with the first game that needs them. The desktop
and web apps both reach [Rust cards-core](../cards-core/src/lib.rs).
The standalone [Python cards package](../cards/) also supports custom decks.
Preserve standard deck order, existing seeded shuffles, card IDs 1–52 and
the C ABI.

| When | Reusable card operation | What stays in SoloDeck |
| --- | --- | --- |
| M1 | Use existing column and run operations unchanged | Yukon group legality, flips and foundation rules |
| M2–M3 | Add a board of fixed slots with stable IDs, occupancy and links to covering slots. Query whether a slot is uncovered and remove exposed cards atomically. Test shared blockers and invalid links. | Peak and pyramid shapes, face visibility, rank matching, animation coordinates |
| M4 | Add deck construction from ordered suits and copy counts, plus exact card-frequency comparison. Mirror useful deck helpers in Python. Reuse existing shuffle and ten-column board support. | Suit presets, permitted deck composition per mode, stock restrictions and run removal |

Both deck implementations already accept duplicate cards. Deck validation lives in `Game::new` and `Game::with_deck`. Let each ruleset
provide its expected deck, defaulting to the standard pack. Validate the
full frequency of every card, including in conservation tests. A 104-card
deck with one extra ace and one missing king must fail. Address a card by
its position in play so identical copies can share artwork.

For overlapping layouts, the bridge should distinguish **empty**, **hidden**
and **visible** slots and report whether each is exposed. Add a play action
for a single slot and a removal action for a king or pair. Include the layout,
removed cards, completed runs and pass counters in undo snapshots as each
game needs them. Let Rust determine legality and victory. Keep transient
selection and pointer handling in the clients.

## Release checklist for every mode

- [ ] Replay the same seed and actions through both interfaces. Compare
  public state, progress, move count and outcome, excluding elapsed time.
  Include a complete winning deal, illegal actions and undo before victory.
- [x] Check every card is accounted for after a deal, move and undo. Hidden
  card identities must never appear in a client response.
- [x] Keep Undo available on a blocked deal. For Pyramid and TriPeaks,
  show when no plays or draws remain. Preserve current win and abandonment
  accounting, including untouched deals and exactly one result per win.
- [x] Verify separate per-mode results and overall totals using temporary
  history files. Read existing results without migration. Keep desktop
  and browser histories separate.
- [ ] Test resizing, long columns, click targets, custom artwork, keyboard
  undo, reduced motion and win celebrations. Keep auto-finish limited to
  engine-verified wins. Leave strategic choices to the player.
- [x] Run `cargo test --workspace --locked` and `python3 -m unittest discover -v`
  with a desktop display. Exercise the web preview and packaged desktop
  build, then update both play guides.


### Verification notes

Seeded win replays cover Yukon #5, TriPeaks #2, Pyramid #19 and FreeCell #0.
Spider tests exercise all three decks, eight runs, mixed-suit moves and a
multi-run undo. The Tk tests exercise all nine modes. The six new
modes reached wins from their initial deals in both the
desktop bridge and simulated web UI. The Spider replays use #4 for one
suit, #5 for two suits and #16 for four suits. A visual pass in a live
browser remains open.
