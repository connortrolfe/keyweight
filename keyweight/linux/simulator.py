"""Presses keys through uinput: a virtual keyboard of our own."""

import logging
import threading

from evdev import UInput, ecodes

from ..keys import get_key_code
from ..simulator import REPEAT_INTERVAL, KeySimulator, pressing_order

# Every code the kernel accepts for EV_KEY, so no key has to be left out.
ALL_KEY_CODES: list[int] = list(range(1, ecodes.KEY_MAX + 1))


class VirtualKeySimulator(KeySimulator):
    """
    Presses keys on the device "keyweight-virtual".

    The key-downs and key-ups of a hold are sent by whoever calls; writing to
    uinput doesn't wait for anyone. A thread per hold sends the rest.
    """

    def __init__(self) -> None:
        """Create the uinput device; raises if /dev/uinput isn't writable."""
        super().__init__()
        self._logger = logging.getLogger(__name__)
        self._ui = UInput(
            {ecodes.EV_KEY: ALL_KEY_CODES}, name="keyweight-virtual", version=0x1
        )
        # Set to end the current hold's thread; None when nothing is held.
        self._stop: threading.Event | None = None
        self._repeat_interval = REPEAT_INTERVAL

    def hold_keys(self, keys: set[str]) -> None:
        """Keep these keys down until release_all()."""
        with self._lock:
            self.release_all()
            self._held = set(keys)
            self._send(self._held, 1)
            self._start(self._repeat_loop)

    def strobe_keys(self, keys: set[str], delay_ms: int) -> None:
        """Press these keys for delay_ms, let go for delay_ms, and so on until release_all()."""
        with self._lock:
            self.release_all()
            self._strobed = set(keys)
            self._start(self._strobe_loop, delay_ms / 1000)

    def release_all(self) -> None:
        """
        Send key-ups for everything that may be down.

        Doesn't wait for the hold's thread: this runs on the thread that
        forwards the keyboard, so waiting would delay both the release and
        whatever is typed next. The thread checks its stop event under the lock
        before sending, so nothing can follow the key-ups.
        """
        with self._lock:
            if self._stop is not None:
                self._stop.set()
                self._stop = None
            self._send(self._held | self._strobed, 0)
            self._held.clear()
            self._strobed.clear()

    def close(self) -> None:
        """Let go of everything and remove the device. Running it twice is harmless."""
        with self._lock:
            if self._ui is not None:
                self.release_all()
                self._ui.close()
                self._ui = None

    def _start(self, loop, *args) -> None:
        """Run loop(stop, *args) on a thread of its own until release_all()."""
        self._stop = threading.Event()
        threading.Thread(
            target=loop, args=(self._stop, *args), name="HoldThread", daemon=True
        ).start()

    def _repeat_loop(self, stop: threading.Event) -> None:
        """Thread: send repeats of the held keys until stop is set."""
        while not stop.wait(self._repeat_interval):
            with self._lock:
                # release_all() may have run between the wait and the lock.
                if stop.is_set():
                    return
                self._send(self._held, 2)

    def _strobe_loop(self, stop: threading.Event, delay: float) -> None:
        """Thread: alternate down and up until stop is set."""
        value = 1
        while True:
            with self._lock:
                if stop.is_set():
                    return
                self._send(self._strobed, value)
            value = 1 - value
            if stop.wait(delay):
                return

    def _send(self, keys: set[str], value: int) -> None:
        """Send one event per key: value 1 = down, 0 = up, 2 = repeat."""
        if not keys or self._ui is None:
            return
        names = pressing_order(keys)
        for name in names if value else reversed(names):
            self._ui.write(ecodes.EV_KEY, get_key_code(name), value)
        self._ui.syn()
