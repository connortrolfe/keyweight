"""What the program needs from the part that presses keys. Each system has its own."""

import threading
from abc import ABC, abstractmethod

from .keys import MODIFIER_ORDER

# Kept-down keys are sent again this often (seconds), as a keyboard does. Text
# fields then repeat them, and a game that missed the key-down still gets it.
REPEAT_INTERVAL = 0.05


class KeySimulator(ABC):
    """
    Presses keys on the user's behalf: kept down, or tapped over and over.

    Only one of the two happens at a time. Every method may be called from the
    hook thread, so none of them waits.
    """

    def __init__(self) -> None:
        """Start with nothing pressed."""
        self._lock = threading.RLock()
        self._held: set[str] = set()
        self._strobed: set[str] = set()

    @abstractmethod
    def hold_keys(self, keys: set[str]) -> None:
        """Keep these keys down until release_all()."""

    @abstractmethod
    def strobe_keys(self, keys: set[str], delay_ms: int) -> None:
        """Press these keys for delay_ms, let go for delay_ms, and so on until release_all()."""

    @abstractmethod
    def release_all(self) -> None:
        """Let go of everything."""

    @abstractmethod
    def close(self) -> None:
        """Let go of everything and stop for good. May wait a moment, unlike the rest."""

    def get_held_keys(self) -> set[str]:
        """Return the names of the keys kept down now."""
        with self._lock:
            return set(self._held)

    def get_strobed_keys(self) -> set[str]:
        """Return the names of the keys being tapped now."""
        with self._lock:
            return set(self._strobed)


def pressing_order(keys: set[str]) -> list[str]:
    """Order keys for pressing: modifiers first. Letting go goes in reverse."""
    modifiers = [name for name in MODIFIER_ORDER if name in keys]
    return modifiers + sorted(keys.difference(modifiers))
