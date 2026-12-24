"""
Reads the keyboard on Windows, using a low-level keyboard hook.

Windows shows the hook every key event before any program gets it, and the hook
answers whether it goes on. Holding a key is mostly a matter of not passing on
its key-up: as far as Windows and every game know, it is still down.

Windows doesn't call the hook while a window run as administrator is in front,
unless Keyweight is run as administrator too.
"""

import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Optional

from ..key_state import KeyStateTracker
from ..keys import get_key_name
from ..router import DOWN, REPEAT, UP, KeyRouter
from ..state_machine import StateMachine
from . import api, keymap
from .simulator import MARKER

# A key's own repeats come closer together than this (ms). The longest first
# wait that Windows' keyboard settings offer is 1 s.
_REPEAT_GAP_MS = 1200


class HookManager(KeyRouter):
    """
    Runs the keyboard hook on a thread of its own.

    Windows gives a hook a limited time to answer (1 s at most, and it stops
    calling one that is late too often), and until it does, nothing typed
    reaches any program. So nothing on this thread may wait, and in particular
    it must not call SendInput: that waits for this very thread.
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
            on_keyboards_changed: Called with 1 once the hook works, or 0 if
                Windows refuses it. One hook serves every keyboard there is.
            The rest: see KeyRouter.
        """
        super().__init__(tracker, state_machine, trigger_key, on_exit_requested, log)
        self._on_keyboards_changed = on_keyboards_changed
        self._thread: Optional[threading.Thread] = None
        self._thread_id = 0
        self._hook = None
        self._ready = threading.Event()  # the thread can be sent messages
        # Keys that are physically down: code -> virtual key
        self._down: dict[int, int] = {}
        # When each of those was last pressed or repeated (ms)
        self._pressed_at: dict[int, int] = {}
        state_machine.simulator.on_unheard = self._reinstall

    def start(self) -> None:
        """Start the hook in a thread of its own."""
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._hook_thread_func, name="KeyboardHookThread", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        """Remove the hook. Returns once keys go straight to programs again."""
        if self._thread is None or not self._thread.is_alive():
            return
        self._ready.wait(timeout=1.5)
        api.user32.PostThreadMessageW(self._thread_id, api.WM_QUIT, 0, 0)
        self._thread.join(timeout=1.5)
        if self._thread.is_alive():
            self._logger.warning("Hook thread did not exit cleanly")

    def _hook_thread_func(self) -> None:
        """Thread: install the hook, and handle messages, which is when Windows calls it."""
        self._thread_id = api.kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        # Creates this thread's message queue, which stop() posts to.
        api.user32.PeekMessageW(ctypes.byref(message), None, 0, 0, api.PM_NOREMOVE)
        # A game that takes all the processor time must not delay the keyboard.
        api.kernel32.SetThreadPriority(
            api.kernel32.GetCurrentThread(), api.THREAD_PRIORITY_TIME_CRITICAL
        )
        self._callback = api.HOOKPROC(self._on_hook)  # must outlive the hook
        self._install()
        self._ready.set()
        # Windows calls the hook inside GetMessage.
        while self._hook and api.user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == api.WM_APP:
                self._logger.warning("The keyboard hook was gone, installing it again")
                api.user32.UnhookWindowsHookEx(self._hook)
                self._install()
        if self._hook:
            api.user32.UnhookWindowsHookEx(self._hook)

    def _install(self) -> None:
        """Install the hook, and say whether that worked."""
        self._hook = api.user32.SetWindowsHookExW(
            api.WH_KEYBOARD_LL, self._callback, api.kernel32.GetModuleHandleW(None), 0
        )
        if not self._hook:
            self._log(f"Windows refused the keyboard hook (error {ctypes.get_last_error()})")
        if self._on_keyboards_changed:
            self._on_keyboards_changed(1 if self._hook else 0)

    def _reinstall(self) -> None:
        """
        Have the hook installed again. Called on the sending thread.

        It isn't always gone: while a window run as administrator is in front it
        just isn't called. Then this changes nothing.
        """
        api.user32.PostThreadMessageW(self._thread_id, api.WM_APP, 0, 0)

    def _leave_loop(self) -> None:
        """Let the message loop end after this event, which removes the hook."""
        api.user32.PostQuitMessage(0)

    def _on_hook(self, n_code: int, w_param: int, l_param: int) -> int:
        """Called by Windows for each key event. Returning 1 keeps it from everyone else."""
        if n_code == api.HC_ACTION:
            event = ctypes.cast(l_param, ctypes.POINTER(api.KBDLLHOOKSTRUCT)).contents
            try:
                if not self._should_pass(event):
                    return 1
            except Exception:
                # A mistake here must not cost the user the keyboard.
                self._logger.exception("Key event not handled")
        return api.user32.CallNextHookEx(None, n_code, w_param, l_param)

    def _should_pass(self, event: api.KBDLLHOOKSTRUCT) -> bool:
        """Act on one key event. Returns whether programs should get it."""
        # Codes above 0xFF are key presses Windows makes up around real ones (a
        # Ctrl with AltGr, a Shift with the numpad), and VK_PACKET is a typed
        # character rather than a key.
        if event.scanCode > 0xFF or event.vkCode == api.VK_PACKET:
            return True
        extended = bool(event.flags & api.LLKHF_EXTENDED)
        code = keymap.key_code(event.vkCode, event.scanCode, extended)
        name = get_key_name(code)
        up = bool(event.flags & api.LLKHF_UP)
        if event.dwExtraInfo == MARKER:
            self._state_machine.simulator.heard += 1
            return self._own_event_wanted(name, up, self._down.get(code) == event.vkCode)

        if up:
            self._down.pop(code, None)
            return self.handle(code, UP)

        self._forget_lost_keys()
        value = REPEAT if code in self._down else DOWN
        if value == REPEAT and event.time - self._pressed_at[code] & 0xFFFFFFFF > _REPEAT_GAP_MS:
            # A new press: we weren't told that the key was let go before.
            value = DOWN
            if name is not None:
                self._tracker.release(name)
        self._down[code] = event.vkCode
        self._pressed_at[code] = event.time
        if name is not None:
            keymap.remember(name, event.vkCode)
        passes = self.handle(code, value)
        if value == REPEAT and name in self._state_machine.get_keys_in_use():
            # The user hasn't let go yet. The simulator sends the repeats now,
            # and a strobe would be drowned in these.
            return False
        return passes

    def _own_event_wanted(self, name: Optional[str], up: bool, same_key: bool) -> bool:
        """
        Decide about an event the simulator sent, as things are now.

        It was sent a moment ago, and the user may have ended the hold since. A
        key-down would then be stuck, and a key-up would let go of a key the
        user is pressing. same_key says whether the user is pressing it as the
        same virtual key: Num Lock and Shift change those of the numpad.
        """
        if name in self._state_machine.get_keys_in_use():
            return True
        if not self._state_machine.is_running():
            return up  # closing: whatever we think the user presses, leave nothing down
        return up and not (same_key and name in self._tracker.get_pressed())

    def _forget_lost_keys(self) -> None:
        """
        Drop keys that are up by now without us having seen it.

        That happens when Windows doesn't call the hook: on the lock screen
        (Win+L), at an administrator prompt, or in a window run as
        administrator. A forgotten Win or L would otherwise be part of the next
        hold. Keys we keep back ourselves look up to Windows, so they don't count.
        """
        in_use = self._state_machine.get_keys_in_use()
        for code, vk in list(self._down.items()):
            name = get_key_name(code)
            if code in self._swallowed or name in in_use:
                continue
            if not api.user32.GetAsyncKeyState(vk) & 0x8000:
                del self._down[code]
                if name is not None:
                    self._tracker.release(name)
