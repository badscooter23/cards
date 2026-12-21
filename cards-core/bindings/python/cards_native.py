"""Small ctypes binding for the portable Rust card library.

Load a built .so, .dylib, or .dll. These classes use Rust, not a Python
reimplementation. The original pure-Python cards package remains unchanged.
"""

import ctypes as C
from pathlib import Path


class CardsLibrary:
    def __init__(self, filename):
        self.lib = C.CDLL(str(Path(filename).resolve()))
        ptr, size, byte = C.c_void_p, C.c_size_t, C.c_uint8
        signatures = {
            "card_new": (byte, [byte, byte]),
            "card_rank": (byte, [byte]),
            "card_suit": (byte, [byte]),
            "card_from_code": (byte, [byte, byte]),
            "card_rank_code": (byte, [byte]),
            "card_suit_code": (byte, [byte]),
            "deck_new": (ptr, []),
            "deck_free": (None, [ptr]),
            "deck_len": (size, [ptr]),
            "deck_shuffle": (C.c_bool, [ptr, C.c_uint64]),
            "deck_get": (byte, [ptr, size]),
            "deck_draw": (byte, [ptr]),
            "board_new": (ptr, [size]),
            "board_free": (None, [ptr]),
            "board_columns": (size, [ptr]),
            "board_depth": (size, [ptr, size]),
            "board_get": (byte, [ptr, size, size]),
            "board_place": (C.c_bool, [ptr, size, byte]),
            "board_pop": (byte, [ptr, size]),
            "board_move": (C.c_bool, [ptr, size, size, size]),
            "board_deal": (byte, [ptr, ptr, size]),
        }
        for name, (result, args) in signatures.items():
            function = getattr(self.lib, f"cards_{name}")
            function.restype, function.argtypes = result, args
            setattr(self, name, function)

    def card(self, code):
        if not isinstance(code, str) or len(code) != 2 or not code.isascii():
            raise ValueError("invalid card code")
        card = self.card_from_code(ord(code[0]), ord(code[1]))
        if not card:
            raise ValueError("invalid card code")
        return card

    def code(self, card):
        if type(card) is not int or not 1 <= card <= 52:
            raise ValueError("invalid card ID")
        return chr(self.card_rank_code(card)) + chr(self.card_suit_code(card))

    def deck(self):
        return NativeDeck(self)

    def board(self, columns):
        return NativeBoard(self, columns)


def _size(value):
    if type(value) is not int or not 0 <= value < 2 ** (8 * C.sizeof(C.c_size_t)):
        raise ValueError("expected a nonnegative size_t")
    return value


class _Handle:
    def __init__(self, api, pointer, free):
        if not pointer:
            raise ValueError("could not create native object")
        self.api, self._pointer, self._free = api, pointer, free

    @property
    def pointer(self):
        if not self._pointer:
            raise RuntimeError("native object has been closed")
        return self._pointer

    def close(self):
        if self._pointer:
            self._free(self._pointer)
            self._pointer = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class NativeDeck(_Handle):
    def __init__(self, api):
        super().__init__(api, api.deck_new(), api.deck_free)

    def __len__(self):
        return self.api.deck_len(self.pointer)

    @property
    def cards(self):
        return tuple(self.api.deck_get(self.pointer, i) for i in range(len(self)))

    def shuffle(self, seed):
        if type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError("seed must be an unsigned 64-bit integer")
        self.api.deck_shuffle(self.pointer, seed)

    def draw(self):
        card = self.api.deck_draw(self.pointer)
        if not card:
            raise ValueError("deck is empty")
        return card


class NativeBoard(_Handle):
    def __init__(self, api, columns):
        super().__init__(api, api.board_new(_size(columns)), api.board_free)

    @property
    def columns(self):
        return tuple(
            tuple(self.api.board_get(self.pointer, col, row)
                  for row in range(self.api.board_depth(self.pointer, col)))
            for col in range(self.api.board_columns(self.pointer))
        )

    def place(self, card, column):
        self.api.code(card)  # validate before ctypes can truncate a byte
        if not self.api.board_place(self.pointer, _size(column), card):
            raise ValueError("invalid placement")

    def pop(self, column):
        card = self.api.board_pop(self.pointer, _size(column))
        if not card:
            raise ValueError("invalid or empty column")
        return card

    def move(self, source, destination, count=1):
        if not self.api.board_move(self.pointer, _size(source), _size(destination), _size(count)):
            raise ValueError("invalid move")

    def deal_to(self, deck, column):
        if self.api is not deck.api:
            raise ValueError("deck and board must use the same library")
        card = self.api.board_deal(self.pointer, deck.pointer, _size(column))
        if not card:
            raise ValueError("invalid column or empty deck")
        return card
