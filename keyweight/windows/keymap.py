"""
Which physical key a Windows key event is about, and how to send it again.

Windows describes a key by a virtual-key code, which depends on the keyboard
layout, and a scan code, which says where the key sits. Keyweight goes by the
scan code. To press a key it gives both, because programs differ in which of
the two they read, and both the way the keyboard itself would.
"""

from typing import NamedTuple

from ..keys import get_key_code
from . import api

_EXTENDED = 0xE000


class KeyImage(NamedTuple):
    """One key as Windows describes it."""

    vk: int
    scan: int
    extended: bool


# The virtual key each key had when last pressed. It can change: the numpad's
# depend on Num Lock. Written by the hook thread only.
_seen: dict[str, int] = {}


def key_code(vk: int, scan: int, extended: bool) -> int:
    """Return the code keys.py lists for the key of a hook event."""
    if scan == 0:
        # Sent by a program that gave only the virtual key, as some macro
        # tools and remote desktops do.
        code = api.user32.MapVirtualKeyW(vk, api.MAPVK_VK_TO_VSC_EX)
        if code >> 8:
            code = _EXTENDED | code & 0xFF
    else:
        code = scan | (_EXTENDED if extended else 0)
    if code & 0xFF == 0x45:  # shared by Pause and Num Lock
        return _EXTENDED | 0x45 if vk == api.VK_NUMLOCK else 0x45
    # Right Shift counts as extended here but not on the keyboard itself, and
    # Print Screen sends another code while Alt is down.
    return {_EXTENDED | 0x36: 0x36, 0x54: _EXTENDED | 0x37}.get(code, code)


def remember(name: str, vk: int) -> None:
    """Note the virtual key Windows gave for a key the user pressed."""
    _seen[name] = vk


def key_image(name: str) -> KeyImage:
    """Return how to describe a key to Windows."""
    code = get_key_code(name)
    vk = _seen.get(name)
    if vk is None:  # never pressed so far: work it out from the layout
        vk = api.user32.MapVirtualKeyW(code, api.MAPVK_VSC_TO_VK_EX)
    # Num Lock's own code has no prefix; only the hook calls it extended.
    return KeyImage(vk, code & 0xFF, code > 0xFF and name != "num lock")
