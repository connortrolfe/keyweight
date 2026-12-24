"""
Reads the keyboards on Linux, using evdev.

Grabs physical keyboard devices exclusively, reads all key events, and
re-injects events that should pass through via a UInput device. Events
that should be suppressed (e.g., key-ups for virtually held keys, or the
trigger key when other keys are held) are simply not re-injected.

Requires root or membership in the 'input' group, plus write access to
/dev/uinput (usually requires root or a udev rule).
"""

import os
import queue
import select
import threading
import time
from typing import Callable, Optional

import evdev
from evdev import ecodes, UInput

from ..key_state import KeyStateTracker
from ..keys import get_key_code
from ..router import KeyRouter
from ..state_machine import StateMachine
from .simulator import ALL_KEY_CODES

# How often to look for keyboards that were plugged in or woke up (seconds).
_SCAN_INTERVAL = 1.0
# How often to retry a keyboard that had a key down when we wanted to grab it.
_BUSY_RETRY_INTERVAL = 0.05
# Grab it regardless after this long, in case a device reports a key that is
# never released.
_BUSY_GRAB_TIMEOUT = 5.0

# Relative axes other than pointer motion: volume knobs and scroll wheels that
# some keyboards have. Forwarded, since the grab hides them from the desktop.
_WHEEL_CODES = frozenset({
    ecodes.REL_WHEEL, ecodes.REL_HWHEEL, ecodes.REL_DIAL,
    ecodes.REL_WHEEL_HI_RES, ecodes.REL_HWHEEL_HI_RES,
})


class HookManager(KeyRouter):
    """
    Manages keyboard event interception on Linux via evdev device grab.

    Grabs all physical keyboard devices so that applications see events only
    through our re-injection UInput device. This enables selective suppression
    of key events (e.g., holding key-ups for virtually held keys). Keyboards
    that disconnect and come back are picked up again.

    Two threads: the hook thread forwards keys and must never be held up, since
    nothing typed reaches any application meanwhile. The scan thread finds and
    grabs keyboards and passes them over. It is separate because closing an
    input device takes the kernel about 10 ms, and a scan can close dozens.
    """

    def __init__(
        self,
        tracker: KeyStateTracker,
        state_machine: StateMachine,
        trigger_key: str = "`",
        on_exit_requested: Optional[Callable[[], None]] = None,
        on_keyboards_changed: Optional[Callable[[int], None]] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        """
        Args:
            on_keyboards_changed: Called with the number of grabbed keyboards,
                after the first scan and whenever it changes.
            The rest: see KeyRouter.

        The callbacks run on the hook thread, so they must return at once:
        while they run, nothing typed reaches any application.
        """
        super().__init__(tracker, state_machine, trigger_key, on_exit_requested, log)
        self._on_keyboards_changed = on_keyboards_changed

        self._running = False
        self._lock = threading.RLock()

        self._devices: list[evdev.InputDevice] = []
        self._ui: Optional[UInput] = None
        self._wheel_ui: Optional[UInput] = None
        self._hook_thread: Optional[threading.Thread] = None
        # Written to wake the event loop out of select(): a keyboard is waiting
        # in _found, or stop() was called.
        self._wake_r, self._wake_w = os.pipe()
        # Grabbed keyboards on their way to the hook thread. None means the
        # first scan is finished, so having none by then is worth reporting.
        self._found: queue.SimpleQueue[Optional[evdev.InputDevice]] = queue.SimpleQueue()
        self._scan_stop = threading.Event()

        # The next three belong to the scan thread.
        # Device nodes already examined, as (path, inode): a keyboard that
        # reconnects gets the same path back but a new inode.
        self._seen: set[tuple[str, int]] = set()
        # Nodes waiting for their keys to be let go: node -> when first tried.
        self._busy_since: dict[tuple[str, int], float] = {}
        # Nodes we couldn't open or grab, so each is reported only once.
        self._failed: set[tuple[str, int]] = set()

        # The rest belongs to the hook thread.
        self._reported_count: Optional[int] = None
        # Codes down on each grabbed device (by fd), to release them if the
        # device goes away before sending the key-ups.
        self._down: dict[int, set[int]] = {}
        # Key codes whose key-up we suppressed while a hold was active.
        # Their key-down already went out on the pass-through device, so it
        # holds them down at the kernel level until we send the matching up.
        self._latched_codes: set[int] = set()

    # ------------------------------------------------------------------
    # Called from other threads
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the keyboard hook in a dedicated thread."""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._hook_thread = threading.Thread(
                target=self._hook_thread_func,
                name="KeyboardHookThread",
                daemon=True,
            )
            self._hook_thread.start()

    def stop(self) -> None:
        """Stop the keyboard hook and release all grabbed devices."""
        with self._lock:
            self._running = False
        os.write(self._wake_w, b"x")
        # Join even if the loop already ended by itself (Esc+Q), so the
        # keyboards are certain to be released when this returns.
        if self._hook_thread:
            self._hook_thread.join(timeout=1.5)
            if self._hook_thread.is_alive():
                self._logger.warning("Hook thread did not exit cleanly")

    def is_running(self) -> bool:
        """Return True while the hook thread is meant to be running."""
        with self._lock:
            return self._running

    # ------------------------------------------------------------------
    # Hook thread: start and end
    # ------------------------------------------------------------------

    def _hook_thread_func(self) -> None:
        """Thread: create the output device, run the loop, clean up on exit."""
        scan_thread = threading.Thread(
            target=self._scan_loop, name="KeyboardScanThread", daemon=True
        )
        try:
            # Before grabbing anything, so no key can arrive with nowhere to go.
            self._ui = UInput(
                {ecodes.EV_KEY: ALL_KEY_CODES},
                name="keyweight-passthrough", version=0x1,
            )
            scan_thread.start()
            self._event_loop()
        except Exception as e:
            self._logger.exception("Keyboard hook failed")
            self._log(f"Keyboard hook stopped: {e}")
        finally:
            with self._lock:
                self._running = False
            # Close first: closing drops the grab, and nothing below may be
            # able to keep the keyboards from working again. The scan thread
            # has to be done, or it could grab one more after this.
            self._scan_stop.set()
            if scan_thread.ident is not None:
                scan_thread.join()
            while not self._found.empty():
                dev = self._found.get()
                if dev is not None:
                    self._close(dev)
            for dev in self._devices:
                self._close(dev)
            self._devices = []
            self._release_latched()
            for ui in (self._ui, self._wheel_ui):
                if ui:
                    ui.close()
            self._ui = self._wheel_ui = None
            self._report_keyboards()
            self._logger.debug("Hook thread exiting")

    # ------------------------------------------------------------------
    # Scan thread
    # ------------------------------------------------------------------

    def _scan_loop(self) -> None:
        """Thread: keep looking for keyboards to grab until told to stop."""
        first = True
        while not self._scan_stop.is_set():
            self._scan_devices()
            if first:
                first = False
                self._hand_over(None)
            # Only a keyboard waiting for its keys to be let go needs frequent
            # tries; otherwise wake just once a second.
            self._scan_stop.wait(
                _BUSY_RETRY_INTERVAL if self._busy_since else _SCAN_INTERVAL
            )

    def _hand_over(self, dev: Optional[evdev.InputDevice]) -> None:
        """Pass a grabbed keyboard (or the end-of-first-scan mark) to the hook."""
        self._found.put(dev)
        os.write(self._wake_w, b"x")

    # Keys that indicate a device is keyboard-like (letters, F-keys, common keys).
    # ckb-next virtual devices for mice may only expose F-keys or macro keys,
    # not KEY_A, so we check a broader set.
    _KEYBOARD_INDICATOR_KEYS = frozenset({
        ecodes.KEY_A, ecodes.KEY_SPACE, ecodes.KEY_ENTER, ecodes.KEY_ESC,
        ecodes.KEY_F1, ecodes.KEY_F2, ecodes.KEY_F3, ecodes.KEY_F4,
        ecodes.KEY_F5, ecodes.KEY_F6, ecodes.KEY_F7, ecodes.KEY_F8,
    })

    def _list_nodes(self) -> set[tuple[str, int]]:
        """Return (path, inode) for every input event device present now."""
        try:
            with os.scandir("/dev/input") as entries:
                return {
                    (entry.path, entry.inode())
                    for entry in entries if entry.name.startswith("event")
                }
        except OSError:
            return set()

    def _scan_devices(self) -> None:
        """Grab every keyboard not examined yet, and forget ones that are gone."""
        nodes = self._list_nodes()
        self._seen &= nodes
        self._failed &= nodes
        self._busy_since = {n: t for n, t in self._busy_since.items() if n in nodes}
        for node in sorted(nodes - self._seen):
            if self._try_grab(node):
                self._seen.add(node)

    def _try_grab(self, node: tuple[str, int]) -> bool:
        """
        Grab the device if it is a keyboard. Return False to try again later.

        Later means: a key is down on it, or it couldn't be opened or grabbed
        (udev sets a new node's permissions shortly after it appears, and
        another program may hold a grab that it later drops).
        """
        path = node[0]
        dev = None
        try:
            dev = evdev.InputDevice(path)
            if not self._is_keyboard(dev):
                self._close(dev)
                return True

            # A key that is down when we grab would stay down on the desktop:
            # it saw the press on this device but its release would come to us.
            # So wait until nothing is down. The device is closed and reopened
            # for each try, which also discards events the desktop already got.
            since = self._busy_since.setdefault(node, time.monotonic())
            may_wait = time.monotonic() - since < _BUSY_GRAB_TIMEOUT
            if may_wait and dev.active_keys():
                self._close(dev)
                return False
            if ecodes.EV_REL in dev.capabilities() and self._wheel_ui is None:
                # Creating it takes a while, and keys typed meanwhile would
                # reach the desktop and then us too. So start this try over.
                self._create_wheel_device()
                self._close(dev)
                return False
            dev.grab()
            # Check again: a key may have gone down just before the grab.
            if may_wait and dev.active_keys():
                self._close(dev)
                return False
        except Exception as e:
            if dev is not None:
                self._close(dev)
            self._busy_since.pop(node, None)  # retry at the normal scan rate
            if node not in self._failed:
                self._failed.add(node)
                self._logger.warning(f"Can't use {path} yet: {e}")
            return False

        self._busy_since.pop(node, None)
        self._log(f"Keyboard connected: {dev.name}")
        self._hand_over(dev)
        return True

    def _is_keyboard(self, dev: evdev.InputDevice) -> bool:
        """Return True if this is a keyboard we should grab."""
        # Exclude our own UInput devices. evdev's default phys is
        # 'py-evdev-uinput'; we also match by name in case that changes.
        # NOTE: do NOT require a non-empty phys — ckb-next virtual
        # devices (vKB, vM) report Phys="", and the vKB is exactly
        # where mouse-bound keystrokes are emitted.
        if 'uinput' in dev.phys.lower() or dev.name.startswith('keyweight-'):
            return False
        caps = dev.capabilities()
        if not self._KEYBOARD_INDICATOR_KEYS.intersection(caps.get(ecodes.EV_KEY, [])):
            return False
        # Leave pointer devices alone: every movement would have to go through
        # this process. A keyboard with a built-in touchpad on the same device
        # is skipped too, so say so rather than have holds silently not work.
        if ecodes.REL_X in caps.get(ecodes.EV_REL, []):
            self._log(f"Not used, because it is also a mouse: {dev.name}")
            return False
        return True

    def _create_wheel_device(self) -> None:
        """Create the device that re-injects volume-knob and wheel turns."""
        # Motion axes and a button are never sent; without them the desktop
        # wouldn't treat this as a pointer and would ignore the wheel.
        self._wheel_ui = UInput(
            {
                ecodes.EV_KEY: [ecodes.BTN_LEFT],
                ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, *_WHEEL_CODES],
            },
            name="keyweight-wheel", version=0x1,
        )

    def _close(self, dev: evdev.InputDevice) -> None:
        """Close a device, which also drops our grab on it."""
        try:
            dev.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Hook thread: devices
    # ------------------------------------------------------------------

    def _add_found_devices(self) -> None:
        """Start reading the keyboards the scan thread has grabbed."""
        os.read(self._wake_r, 4096)
        while not self._found.empty():
            dev = self._found.get()
            if dev is not None:
                self._devices.append(dev)
                self._down[dev.fd] = set()
            if dev is not None or not self._devices:
                self._report_keyboards()

    def _drop_device(self, dev: evdev.InputDevice) -> None:
        """Forget a disconnected device and release the keys it had down."""
        self._log(f"Keyboard disconnected: {dev.name}")
        self._devices.remove(dev)
        self._release_missing(dev, still_down=set())
        del self._down[dev.fd]
        self._close(dev)
        self._report_keyboards()

    def _release_missing(self, dev: evdev.InputDevice, still_down: set[int]) -> None:
        """Handle a key-up for each key we think is down on dev but isn't."""
        for code in self._down[dev.fd] - still_down:
            self._handle_key_event(code, 0)
        self._down[dev.fd] &= still_down

    def _report_keyboards(self) -> None:
        """Tell the UI how many keyboards are grabbed, if that changed."""
        count = len(self._devices)
        if count != self._reported_count:
            self._reported_count = count
            if self._on_keyboards_changed:
                self._on_keyboards_changed(count)

    # ------------------------------------------------------------------
    # Hook thread: events
    # ------------------------------------------------------------------

    def _event_loop(self) -> None:
        """Main event loop: read events and route or suppress them."""
        while self._running:
            # No timeout: a new keyboard and stop() both write to the pipe.
            ready, _, _ = select.select([self._wake_r, *self._devices], [], [])
            for dev in ready:
                if not self._running:
                    return
                if dev == self._wake_r:
                    self._add_found_devices()
                else:
                    self._read_device(dev)

    def _read_device(self, dev: evdev.InputDevice) -> None:
        """Process everything waiting on one device."""
        wheel_turned = False
        try:
            for event in dev.read():
                if event.type == ecodes.EV_KEY:
                    down = self._down[dev.fd]
                    if event.value == 0:
                        down.discard(event.code)
                    else:
                        down.add(event.code)
                    self._handle_key_event(event.code, event.value)
                elif event.type == ecodes.EV_REL:
                    if self._wheel_ui and event.code in _WHEEL_CODES:
                        self._wheel_ui.write(ecodes.EV_REL, event.code, event.value)
                        wheel_turned = True
                elif event.type == ecodes.EV_SYN and event.code == ecodes.SYN_DROPPED:
                    # The kernel's buffer overflowed and events were lost;
                    # release any key whose key-up was among them.
                    self._release_missing(dev, set(dev.active_keys()))
                elif event.type == ecodes.EV_SYN and wheel_turned:
                    # Sync only here: one turn is a coarse and a fine event,
                    # which would count as two turns if sent separately.
                    self._wheel_ui.syn()
                    wheel_turned = False
                # EV_MSC is dropped, and _inject() syncs each key by itself.
                if not self._running:
                    return  # Esc+Q: the rest belongs to no one
        except OSError:
            self._drop_device(dev)
        except Exception as e:
            self._logger.error(f"Error reading from {dev.path}: {e}")

    def _handle_key_event(self, key_code: int, value: int) -> None:
        """Pass one key event (0 = up, 1 = down, 2 = repeat) on, or keep it."""
        if self.handle(key_code, value):
            self._inject(key_code, value)

    def _up_kept_back(self, key_code: int) -> None:
        """
        Remember a key-up that wasn't passed on.

        The pass-through device now holds this key down until the hold ends
        and _release_latched() sends the matching up.
        """
        self._latched_codes.add(key_code)

    def _hold_ended(self) -> None:
        """Let the pass-through device go of the keys it still holds down."""
        self._release_latched()

    def _leave_loop(self) -> None:
        """
        Let the event loop end, which gives the keyboards back.

        Not by calling stop(): that would join this very thread.
        """
        with self._lock:
            self._running = False

    def _release_latched(self) -> None:
        """
        Send key-ups on the pass-through device for keys latched during a hold.

        Keys that are physically pressed right now (e.g. the key just pressed
        to deactivate) are skipped — their real key-up will pass through
        normally. The kernel drops duplicate ups, so this is safe even if a
        key's state already cleared.
        """
        pressed_codes = {get_key_code(name) for name in self._tracker.get_pressed()}
        for code in sorted(self._latched_codes - pressed_codes):
            self._inject(code, 0)
        self._latched_codes.clear()

    def _inject(self, key_code: int, value: int) -> None:
        """Re-inject a key event via the pass-through UInput device."""
        if self._ui is None:
            return
        try:
            self._ui.write(ecodes.EV_KEY, key_code, value)
            self._ui.syn()
        except Exception as e:
            self._logger.error(f"Failed to inject key code {key_code}: {e}")
