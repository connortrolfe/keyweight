"""Presses keys through SendInput."""

import collections
import ctypes
import logging
import threading
import time
from ctypes import wintypes
from typing import Callable

from ..simulator import REPEAT_INTERVAL, KeySimulator, pressing_order
from . import api
from .keymap import KeyImage, key_image

# Goes with every event sent here, so the hook can tell them from the user's.
MARKER = 0x4B575431

# So many events in a row that the hook didn't hear of mean it is gone.
_UNHEARD_LIMIT = 10


class _Alarm:
    """
    Waits for a moment in time or for set(), whichever comes first.

    Python's own waits are only good to about 16 ms on Windows, which is far
    too coarse for a strobe.
    """

    def __init__(self) -> None:
        """Create the two Windows objects waited on."""
        event = api.kernel32.CreateEventW(None, False, False, None)
        timer = api.kernel32.CreateWaitableTimerExW(
            None, None, api.CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, api.TIMER_ALL_ACCESS
        ) or api.kernel32.CreateWaitableTimerExW(  # before Windows 10 1803
            None, None, 0, api.TIMER_ALL_ACCESS
        )
        self._handles = (wintypes.HANDLE * 2)(event, timer)

    def set(self) -> None:
        """End the wait, or the next one if nobody is waiting now."""
        api.kernel32.SetEvent(self._handles[0])

    def wait(self, seconds: float | None) -> None:
        """Wait this long, or without an end for None."""
        if seconds is not None:
            # Negative means from now on, in units of 100 ns.
            due = ctypes.c_longlong(-max(1, int(seconds * 1e7)))
            api.kernel32.SetWaitableTimer(self._handles[1], ctypes.byref(due), 0, None, None, False)
        count = 1 if seconds is None else 2
        api.kernel32.WaitForMultipleObjects(count, self._handles, False, api.INFINITE)

    def close(self) -> None:
        """Give the two objects back."""
        for handle in self._handles:
            api.kernel32.CloseHandle(handle)


class VirtualKeySimulator(KeySimulator):
    """
    Presses keys with SendInput, all from one thread.

    SendInput doesn't return before every keyboard hook has seen the event, our
    own included. Called from the hook thread, or with a lock held that the hook
    thread wants, it would stall the whole keyboard. So the methods here only
    leave a note for the sending thread, which holds no lock while it sends.

    By the time an event reaches the hook, the hold it belongs to may be over.
    The hook drops it then (see HookManager in hook.py).
    """

    def __init__(self) -> None:
        """Start the sending thread."""
        super().__init__()
        self._logger = logging.getLogger(__name__)
        # Windows removes a hook that answered late too often, and tells nobody.
        # The user couldn't end the hold then. So the hook counts the events of
        # ours it sees here, and is told when none arrive.
        self.heard = 0
        self.on_unheard: Callable[[], None] = lambda: None
        self._unheard = 0
        self._alarm = _Alarm()
        # What to do next, as (what, keys, seconds between events)
        self._orders: collections.deque[tuple[str, set[str], float]] = collections.deque()
        self._thread = threading.Thread(target=self._send_loop, name="KeySendThread", daemon=True)
        self._thread.start()

    def hold_keys(self, keys: set[str]) -> None:
        """Keep these keys down until release_all()."""
        with self._lock:
            self.release_all()
            self._held = set(keys)
            self._order("hold", keys, REPEAT_INTERVAL)

    def strobe_keys(self, keys: set[str], delay_ms: int) -> None:
        """Press these keys for delay_ms, let go for delay_ms, and so on until release_all()."""
        with self._lock:
            self.release_all()
            self._strobed = set(keys)
            self._order("strobe", keys, delay_ms / 1000)

    def release_all(self) -> None:
        """Let go of everything."""
        with self._lock:
            keys = self._held | self._strobed
            if keys:
                self._order("release", keys)
            self._held = set()
            self._strobed = set()

    def close(self) -> None:
        """Let go of everything and end the thread. Running it twice is harmless."""
        self.release_all()
        if self._thread.is_alive():
            self._order("close")
            self._thread.join(timeout=1.5)
            if self._thread.is_alive():
                self._logger.warning("The sending thread did not end")

    def _order(self, what: str, keys: set[str] = frozenset(), interval: float = 0) -> None:
        """Leave a note for the sending thread."""
        self._orders.append((what, set(keys), interval))
        self._alarm.set()

    def _send_loop(self) -> None:
        """Thread: carry out the orders, and send the events that come by the clock."""
        doing, keys, interval = "release", set(), 0.0
        # How each key was pressed. It is let go the same way, even if Num Lock
        # or the keyboard layout has changed since.
        images: dict[str, KeyImage] = {}
        down = True  # what the next event by the clock is
        due = 0.0
        while True:
            if self._orders:
                doing, keys, interval = self._orders.popleft()
                if doing == "close":
                    self._alarm.close()
                    return
                if doing != "release":
                    images = {name: key_image(name) for name in keys}
                self._send(keys, images, doing != "release")
                due = time.perf_counter() + interval
                down = doing == "hold"
            elif doing == "release":
                self._alarm.wait(None)
            elif (left := due - time.perf_counter()) > 0:
                self._alarm.wait(left)
            else:
                self._send(keys, images, down)
                if doing == "strobe":
                    down = not down
                # From when it was due, so small delays don't add up. After a
                # long one (the computer slept) start afresh.
                due = max(due + interval, time.perf_counter())

    def _send(self, keys: set[str], images: dict[str, KeyImage], down: bool) -> None:
        """Send a key-down or key-up for each key. A key-down for one that is down is a repeat."""
        names = pressing_order(keys)
        events = (api.INPUT * len(names))()
        for event, name in zip(events, names if down else reversed(names)):
            image = images[name]
            flags = api.KEYEVENTF_EXTENDEDKEY if image.extended else 0
            event.type = api.INPUT_KEYBOARD
            event.ki = api.KEYBDINPUT(
                image.vk, image.scan, flags | (0 if down else api.KEYEVENTF_KEYUP), 0, MARKER
            )
        heard = self.heard
        if api.user32.SendInput(len(names), events, ctypes.sizeof(api.INPUT)) != len(names):
            # The lock screen, for one.
            self._logger.debug(f"Windows refused the keys: error {ctypes.get_last_error()}")
        elif self.heard != heard:
            self._unheard = 0
        else:
            self._unheard += 1
            if self._unheard % _UNHEARD_LIMIT == 0:
                self.on_unheard()
