"""Which keys are physically down right now."""

import threading


class KeyStateTracker:
    """A set of key names that several threads may use."""

    def __init__(self) -> None:
        """Start with nothing pressed."""
        self._pressed: set[str] = set()
        self._lock = threading.Lock()

    def press(self, key_name: str) -> bool:
        """Note a key as down. Returns whether it already was, e.g. on a second keyboard."""
        with self._lock:
            already_pressed = key_name in self._pressed
            self._pressed.add(key_name)
            return already_pressed

    def release(self, key_name: str) -> None:
        """Note a key as up."""
        with self._lock:
            self._pressed.discard(key_name)

    def get_pressed(self) -> frozenset[str]:
        """Return the names of the keys that are down."""
        with self._lock:
            return frozenset(self._pressed)
