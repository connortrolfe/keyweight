"""
The keys Keyweight knows, by name, and the code each has on Linux and Windows.

Both kinds of code say where a key sits, not what it types, so names are those
of a US keyboard whatever layout is in use. That is also how games see keys.
"""

import sys

# name: (Linux input event code, Windows scan code). The Windows ones are what
# the hardware sends, with 0xE000 added to the keys Windows calls "extended".
KEYS: dict[str, tuple[int, int]] = {
    # Letters
    'a': (30, 0x1E), 'b': (48, 0x30), 'c': (46, 0x2E), 'd': (32, 0x20), 'e': (18, 0x12),
    'f': (33, 0x21), 'g': (34, 0x22), 'h': (35, 0x23), 'i': (23, 0x17), 'j': (36, 0x24),
    'k': (37, 0x25), 'l': (38, 0x26), 'm': (50, 0x32), 'n': (49, 0x31), 'o': (24, 0x18),
    'p': (25, 0x19), 'q': (16, 0x10), 'r': (19, 0x13), 's': (31, 0x1F), 't': (20, 0x14),
    'u': (22, 0x16), 'v': (47, 0x2F), 'w': (17, 0x11), 'x': (45, 0x2D), 'y': (21, 0x15),
    'z': (44, 0x2C),
    # Digits
    '0': (11, 0x0B), '1': (2, 0x02), '2': (3, 0x03), '3': (4, 0x04), '4': (5, 0x05),
    '5': (6, 0x06), '6': (7, 0x07), '7': (8, 0x08), '8': (9, 0x09), '9': (10, 0x0A),
    # Function keys
    'f1': (59, 0x3B), 'f2': (60, 0x3C), 'f3': (61, 0x3D), 'f4': (62, 0x3E), 'f5': (63, 0x3F),
    'f6': (64, 0x40), 'f7': (65, 0x41), 'f8': (66, 0x42), 'f9': (67, 0x43), 'f10': (68, 0x44),
    'f11': (87, 0x57), 'f12': (88, 0x58), 'f13': (183, 0x64), 'f14': (184, 0x65),
    'f15': (185, 0x66), 'f16': (186, 0x67), 'f17': (187, 0x68), 'f18': (188, 0x69),
    'f19': (189, 0x6A), 'f20': (190, 0x6B), 'f21': (191, 0x6C), 'f22': (192, 0x6D),
    'f23': (193, 0x6E), 'f24': (194, 0x76),
    # Modifiers
    'shift': (42, 0x2A), 'right shift': (54, 0x36), 'ctrl': (29, 0x1D),
    'right ctrl': (97, 0xE01D), 'alt': (56, 0x38), 'right alt': (100, 0xE038),
    'win': (125, 0xE05B), 'right windows': (126, 0xE05C), 'apps': (127, 0xE05D),
    # Special keys
    'space': (57, 0x39), 'enter': (28, 0x1C), 'tab': (15, 0x0F), 'backspace': (14, 0x0E),
    'escape': (1, 0x01), 'caps lock': (58, 0x3A), 'num lock': (69, 0xE045),
    'scroll lock': (70, 0x46), 'print screen': (99, 0xE037), 'pause': (119, 0x45),
    # Navigation
    'up': (103, 0xE048), 'down': (108, 0xE050), 'left': (105, 0xE04B), 'right': (106, 0xE04D),
    'home': (102, 0xE047), 'end': (107, 0xE04F), 'page up': (104, 0xE049),
    'page down': (109, 0xE051), 'insert': (110, 0xE052), 'delete': (111, 0xE053),
    # Punctuation (US keyboard layout)
    '`': (41, 0x29), '-': (12, 0x0C), '=': (13, 0x0D), '[': (26, 0x1A), ']': (27, 0x1B),
    '\\': (43, 0x2B), ';': (39, 0x27), "'": (40, 0x28), ',': (51, 0x33), '.': (52, 0x34),
    '/': (53, 0x35),
    # The key left of Z that US keyboards don't have
    'iso key': (86, 0x56),
    # Numpad
    'num 0': (82, 0x52), 'num 1': (79, 0x4F), 'num 2': (80, 0x50), 'num 3': (81, 0x51),
    'num 4': (75, 0x4B), 'num 5': (76, 0x4C), 'num 6': (77, 0x4D), 'num 7': (71, 0x47),
    'num 8': (72, 0x48), 'num 9': (73, 0x49), 'num multiply': (55, 0x37),
    'num add': (78, 0x4E), 'num subtract': (74, 0x4A), 'num decimal': (83, 0x53),
    'num divide': (98, 0xE035), 'num enter': (96, 0xE01C),
}

# Other names for the same keys, accepted in the config file.
_ALIASES: dict[str, str] = {
    'left shift': 'shift', 'control': 'ctrl', 'left ctrl': 'ctrl', 'left alt': 'alt',
    'super': 'win', 'left windows': 'win', 'spacebar': 'space', 'return': 'enter',
    'esc': 'escape', 'prtsc': 'print screen', 'break': 'pause', 'grave': '`', 'tilde': '`',
    'quoteleft': '`', '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\', ':': ';', '"': "'",
    '<': ',', '>': '.', '?': '/', 'slash': '/', 'num *': 'num multiply', 'num +': 'num add',
    'num -': 'num subtract', 'num .': 'num decimal', 'num /': 'num divide',
    'divide': 'num divide',
}

_CODES: dict[str, int] = {
    name: codes[1 if sys.platform == 'win32' else 0] for name, codes in KEYS.items()
}
_NAMES: dict[int, str] = {code: name for name, code in _CODES.items()}

# In the order they are pressed and written.
MODIFIER_ORDER: list[str] = [
    'ctrl', 'right ctrl', 'shift', 'right shift', 'alt', 'right alt', 'win', 'right windows',
]


def get_key_code(name: str) -> int | None:
    """Return this system's code for a key, or None if there is no such key."""
    return _CODES.get(name)


def get_key_name(code: int) -> str | None:
    """Return the name of the key with this system's code, or None if it has none here."""
    return _NAMES.get(code)


# Names an older Linux version saved to config.json (Tk keysyms, from when it
# read keys through Tk) mapped to the names used here. Without this, a trigger
# saved as e.g. 'prior' would never match the Page Up key.
_LEGACY_KEY_NAMES: dict[str, str] = {
    'shift_l': 'shift', 'shift_r': 'right shift',
    'control_l': 'ctrl', 'control_r': 'right ctrl',
    'alt_l': 'alt', 'alt_r': 'right alt', 'iso_level3_shift': 'right alt',
    'super_l': 'win', 'super_r': 'right windows', 'menu': 'apps',
    'caps_lock': 'caps lock', 'num_lock': 'num lock', 'scroll_lock': 'scroll lock',
    'prior': 'page up', 'next': 'page down', 'print': 'print screen',
    '\x7f': 'delete', '~': '`',
    '!': '1', '@': '2', '#': '3', '$': '4', '%': '5',
    '^': '6', '&': '7', '*': '8', '(': '9', ')': '0',
    'kp_add': 'num add', 'kp_subtract': 'num subtract',
    'kp_multiply': 'num multiply', 'kp_divide': 'num divide',
    'kp_decimal': 'num decimal', 'kp_enter': 'num enter',
    **{f'kp_{n}': f'num {n}' for n in range(10)},
}


def normalize_key_name(name: object) -> str | None:
    """
    Return the one name the hook reports for a key, or None if unknown.

    Some keys have several names ('esc'/'escape', '-'/'_'), but get_key_name()
    only ever returns one, so anything compared against it (the trigger key)
    has to go through here. Accepts any object because the value may come from
    a hand-edited config file.
    """
    if not isinstance(name, str):
        return None
    name = name.strip().lower()
    name = _LEGACY_KEY_NAMES.get(name, name)
    name = _ALIASES.get(name, name)
    return name if name in KEYS else None


_WIN = 'Win' if sys.platform == 'win32' else 'Super'

# How keys are written in the window, where capitalizing the name isn't right.
_KEY_LABELS: dict[str, str] = {
    'win': _WIN, 'right windows': f'Right {_WIN}', 'apps': 'Menu',
    'escape': 'Esc', 'iso key': 'ISO key', 'print screen': 'Print Scrn',
    # "Left" and "Right" alone could be either of two shifts.
    'up': 'Up arrow', 'down': 'Down arrow', 'left': 'Left arrow', 'right': 'Right arrow',
    'num multiply': 'Num *', 'num add': 'Num +', 'num subtract': 'Num -',
    'num decimal': 'Num .', 'num divide': 'Num /',
}


def key_label(name: str) -> str:
    """Return a key's name as shown to the user: 'w' is 'W', 'page up' is 'Page Up'."""
    return _KEY_LABELS.get(name) or ' '.join(word.capitalize() for word in name.split())


def sort_keys(names: set[str]) -> list[str]:
    """Order keys the way shortcuts are written: modifiers first, then the rest."""
    return sorted(names, key=lambda name: (
        MODIFIER_ORDER.index(name) if name in MODIFIER_ORDER else len(MODIFIER_ORDER), name
    ))


def keys_label(names: set[str]) -> str:
    """Return several keys as one phrase, like 'Shift + W'."""
    return ' + '.join(key_label(name) for name in sort_keys(names))
