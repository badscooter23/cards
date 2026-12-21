# Solitaire

Choose a mode in the toolbar and select **Rules** for a quick guide.
The native Tk app runs the same Rust engine and JSON bridge as the
[web version](../solodeck/README.md). It works offline without Node.js,
a browser or a running preview server.

| Game | Launch ID for `--game` | Goal |
| --- | --- | --- |
| Klondike | `klondike-1`, `klondike-3` | Complete the four suit foundations |
| FreeCell | `freecell` | Build four foundations using temporary cells |
| Yukon | `yukon` | Build four foundations without a stock |
| TriPeaks | `tripeaks` | Clear the three peaks |
| Pyramid | `pyramid` | Clear the pyramid by making 13 |
| Spider | `spider-1`, `spider-2`, `spider-4` | Complete eight runs in the selected suit mode |

## Play

From the repository root:

```sh
python -m solitaire
python -m solitaire --game freecell
python -m solitaire --draw 3 --seed 42
python -m solitaire --game tripeaks --seed 2
python -m solitaire --game spider-4
```

Running from the checkout or an editable installation requires Rust 1.75+
and Cargo. Cargo builds the bridge on first use and may need to download
the locked dependencies. A regular installation from this checkout
(`python -m pip install ./solitaire` after installing `cards`) builds a
platform wheel with the native engine included. Playing from that wheel
requires no Rust toolchain.

The desktop window requires Python 3.8+, Tkinter, and Pillow.
Tkinter comes with most Python desktop installations; on Linux it may be
provided by the system's Python Tk package. Pillow is installed with
Solitaire and provides antialiased scaling of the locally bundled artwork.
The complete classic deck has large rank and suit indices, traditional
illustrated court cards, and a navy Goodall-style back. Both rank and suit
remain exposed when cards overlap. See the [artwork credits](assets/cards/CREDITS.md).

The two projects can be installed independently. Install the local
cards library first, then Solitaire:

```sh
python -m pip install -e .
python -m pip install -e ./solitaire
solitaire
```

## Controls

- Click the stock to draw or deal. Click the recycle arrow when available.
- Drag the top waste card, a face-up tableau card (and all cards below it),
  or a card from a free cell to another legal pile. In Klondike and Yukon you can
  also return a foundation card to the tableau.
- Drag an exposed card to its matching suit foundation, or double-click it
  to send it there automatically if legal.
- Click **Undo** or press Ctrl+Z to reverse the last action.
- Choose a mode in the toolbar or click **New Game** for a fresh deal in
  the current mode. Both ask for confirmation after your first move,
  even if you undid it.
- Scroll the table if a long column extends beyond the window.

FreeCell starts with all 52 cards visible in eight columns. Each of the
four free cells holds one card. You can move a descending alternating-color
run regardless of free cell capacity, and any card or valid run can fill
an empty column. FreeCell foundations are permanent. Double-clicking a
card in a free cell also sends it to its foundation when legal.

In Klondike the tableau builds down in alternating colors, with aces low. Only kings
can fill empty columns. Hidden cards flip automatically when exposed.
The four foundations build up by suit from ace to king. Winning requires
all 52 cards on the foundations. Both draw modes allow unlimited stock
passes and legal moves back from a foundation.

### Yukon

Drag any face-up card with everything below it, even if the group is
unordered. Put the leading card on the next higher rank of the opposite
color. Only a king can lead into an empty column. Moving a group can turn
up another card. Build each foundation from ace to king.

If Yukon has no legal moves, a popup offers **Undo** when available,
**New Game**, or **View Board**. Closing the popup keeps the deal open.

### TriPeaks and Pyramid

Click a card when both cards covering it have been cleared. In **TriPeaks**
choose one rank above or below the waste card, including king to ace and
ace to king. You get one trip through the stock.

In **Pyramid**, click two exposed cards that add up to 13, or click a king
alone. An ace counts as 1, jack as 11 and queen as 12. The top waste card
is available. Click the first card again or press Escape to deselect.
You get up to three trips through the stock.

In both games, clearing the 28 layout cards wins, even with stock left.
If there are no more plays or draws, you can still undo.

### Spider

One suit uses spades, two suits use spades and hearts, and four suits use
all four. Each mode uses 104 cards. Stack down one rank in any suit.
Drag a descending group only when every card in it shares a suit.
Any movable group or single card can fill an empty column. Fill every
column before clicking the stock to deal another row of ten cards.
Complete eight same-suit runs from king to ace. Completed runs leave the
table automatically. Undo reverses a deal or move along with all resulting
removals and flips.

## Exiting and resuming

Click **Exit** or close the window during a game. **Save & Exit** pauses
the clock and saves your deal. **Exit Without Saving** ends it. **Cancel**
returns to the table. Completed games need no extra save.

On the next launch, **Resume** restores the board, moves, undo history
and elapsed play time. **New Game** asks before deleting the checkpoint
and defaults to the same mode unless you specified a mode at launch.
**Exit** at this prompt keeps the checkpoint for later.

The desktop app has one save slot in `results-v1.checkpoint.json` beside
the results file. Resuming moves the deal back into play. Use **Save &
Exit** again to pause it later.

## Deals and statistics

Use the deal number shown above the tableau to replay a web or desktop
deal with the matching ID, for example `--game freecell --seed 42`.
Seeds are unsigned 64-bit integers. The older Python Klondike API below
uses a different shuffle.

Klondike, FreeCell and Yukon automatically finish a deal when the engine
can prove a winning sequence. This requires every tableau card to be face up.
SoloDeck checks the desktop animation preference at startup on GNOME,
Windows and macOS. Toggle
**Appearance → Animations** or start with `--no-animations` to skip card
flights and confetti while keeping auto-finish enabled.

Use the dropdown in **Statistics** for overall or per-mode results, streaks, best times,
fewest moves, and total time. Wins count immediately. Discarding a deal
after playing counts as abandonment, even if you undid every move.
Saving and untouched deals do not affect statistics.
Desktop history lives in `com.badscooter23.solodeck/results-v1.tsv` under
the user's data directory (on Linux, `$XDG_DATA_HOME` or `~/.local/share`).
The browser preview keeps its own history and checkpoint.

## Card artwork and size

The default deck is kept in [`assets/cards/`](assets/cards/): 52 face
images and `back.png`. Each is a 480 × 672 pixel PNG (5:7 poker-card
aspect ratio), rendered from the original SVG artwork. The cards scale
automatically with the window; Pillow uses Lanczos antialiasing to
resample each image and the GUI caches the result at the current size.
The PNGs can be enlarged, but unlike SVGs, they are not infinitely
scalable. The original vector designs and licensing are in the
[artwork credits](assets/cards/CREDITS.md).

The **Appearance** menu lets you change the artwork and size without
resetting your current game:

- **Choose card artwork folder…** selects a custom deck or individual
  face overrides.
- **Choose card back…** selects any supported image as the card back.
- **Use deck's back** removes a separate back override.
- **Restore default artwork** returns to the original classic deck.
- **Card size** offers Compact, Standard, and Large; all columns
  still fit within the window, and long columns scroll vertically.

Custom artwork lives in a directory of your choice. There is no need to
modify the built-in assets. Use the following naming convention:

```text
my-deck/
├── As.png        # Ace of spades
├── 2h.png        # Two of hearts
├── Td.png        # Ten of diamonds (10d also works)
├── Qc.jpg        # Queen of clubs
└── back.png      # Optional back
```

Ranks use `2`–`9`, `T` (or `10`), `J`, `Q`, `K`, and `A`.
Suits use `s` (spades), `h` (hearts), `d` (diamonds), and `c`
(clubs). Filenames are case-insensitive. PNG, JPEG, and WebP are supported;
missing images fall back to the classic deck, so you can customize just
one card or the whole deck.

Use portrait artwork with a 5:7 aspect ratio (for example, 600 × 840 or
1000 × 1400), preferably with clear rank and suit indices near the
top-left within the top 45% of the card. Nonmatching aspect ratios are
fitted onto a white card rather than stretched or cropped. For a photo
used as a back, its filename need not be `back.png` when selected
directly. To use SVG artwork, export it as PNG first.

Select artwork on launch with:

```sh
python -m solitaire --deck /path/to/my-deck --back /path/to/my-back.png --card-size large
```

These options are also useful for launching directly into a favorite
theme. Appearance menu changes apply to the current session, including
subsequent new games.

For other graphical front ends, `solitaire.artwork.CardArtwork` provides
the same loading, overriding, and resizing logic without depending on
Tkinter:

```python
from solitaire.artwork import CardArtwork

artwork = CardArtwork("/path/to/my-deck")
image = artwork.scaled("As", (200, 280))  # Pillow RGBA image
```

## Python Klondike API

The original Python engine remains available for library users. It runs
independently of the desktop game and needs no Rust installation.

```python
from solitaire import Klondike, IllegalMoveError

game = Klondike(seed=42, draw_count=1)
print(game.stock_count)        # 24
print(game.visible_column(0))  # first column's exposed card
game.draw()
try:
    game.waste_to_foundation()
except IllegalMoveError as error:
    print(error)
```

Column indices are zero-based. Foundation suit indices follow the
cards library (1–4, spades, hearts, diamonds, clubs).

| Operation | Description |
| --- | --- |
| `Klondike(seed=None, draw_count=1, deck=None)` | Create a game; optionally pass an ordered 52-card deck instead of a seed. |
| `draw()` | Draw a batch, or recycle the waste as its own action. |
| `move_tableau(source, destination, count=1)` | Move a run of exposed cards. |
| `waste_to_tableau(destination)` | Move the waste's top card. |
| `tableau_to_foundation(column)` | Move the tableau's exposed card to its suit foundation. |
| `waste_to_foundation()` | Move the waste's top card to its suit foundation. |
| `foundation_to_tableau(suit, destination)` | Return a top foundation card to the tableau. |
| `undo()` | Restore the exact previous game state. |
| `tableau`, `face_down`, `waste`, `foundations` | Immutable state snapshots. |
| `visible_column(column)` | The public, face-up part of a tableau column. |
| `stock_count`, `moves`, `won` | Game statistics. |

An illegal action raises `IllegalMoveError` without changing the game.
The full tableau includes hidden identities for simulation and testing;
the GUI only renders their card backs.
