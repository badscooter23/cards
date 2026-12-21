# cards-core

The portable, UI-independent Rust implementation of the card primitives.
It deliberately contains no Klondike, FreeCell, artwork, or statistics.
The existing pure-Python `cards` implementation remains usable during
the migration.

## Rust API

```rust
use cards_core::{Board, Card, Deck};

let ace: Card = "As".parse().unwrap();
assert_eq!(ace.rank(), 14);
let mut deck = Deck::standard();
deck.shuffle(42);
let mut board = Board::new(4).unwrap();
for i in 0..52 {
    board.deal_to(&mut deck, i % 4).unwrap();
}
```

Card IDs 1–52 have stable suit-major ordering. Zero is reserved for an
invalid/missing card in the C ABI. Ranks and suits match the Python API.
Seeded shuffles are deterministic across languages and operating systems
(the native shuffle algorithm is not the same as Python's `random`).

## Repeated cards and overlapping layouts

`Deck::from_suits(&[Suit::Spades, Suit::Hearts], 4)` creates four
ordered copies of each named suit, giving 104 cards. Use
`deck.same_cards(&other)` to compare frequencies after a shuffle.

`SlotBoard::new(cards, covers)` assigns each position a stable index.
Each entry in `covers` lists the higher indices that cover that card.
`exposed(i)` checks occupancy and blockers. `take(&[i, j])` removes
two distinct exposed cards together or leaves the board unchanged.
These additions are Rust APIs. The C ABI and existing card IDs are unchanged.

## Other languages

Build a Rust library, shared library and static library together:

```sh
cargo build -p cards-core --release
```

| Language | Integration |
| --- | --- |
| Rust | Add the `cards-core` crate as a dependency. |
| C / C++ | Include `include/cards_core.h` and link the compiled library. |
| Python | Load the shared library with `bindings/python/cards_native.py`. |
| C#, Go, Julia, etc. | Bind the same C ABI using the language's FFI. |
| JavaScript / browser | A future WebAssembly binding can use the same Rust core. |

Library names depend on the target: `libcards_core.so` on Linux,
`libcards_core.dylib` on macOS, and `cards_core.dll` on Windows.
Build on/for the intended platform. The native handle API is single-owner:
free each deck or board once and do not use it concurrently. The Python
binding uses context managers to release native resources.

Linux smoke tests from the repository root:

```sh
cargo build -p cards-core
cc -I cards-core/include cards-core/examples/native.c -L target/debug \
  -Wl,-rpath,"$PWD/target/debug" -lcards_core -o /tmp/cards-native-example
/tmp/cards-native-example
python cards-core/bindings/python/smoke_test.py target/debug/libcards_core.so
```

The ctypes binding is an initial native interface, not a drop-in
replacement for the full original Python package. An idiomatic PyO3
extension/wheel and WebAssembly package are future distribution targets.
