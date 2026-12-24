"""
What happens to each key press: the rules both systems share.

Each system's HookManager (linux/hook.py, windows/hook.py) reads the keyboard
its own way and asks handle() about every event. The answer is whether
applications get to see it.
"""

import logging
from typing import Callable, Optional

from .key_state import KeyStateTracker
from .keys import get_key_name
from .state_machine import StateMachine

# What an event says about its key
UP, DOWN, REPEAT = 0, 1, 2


class KeyRouter:
    """
    Decides about key events: the trigger, the end of a hold, exit, or an ordinary key.

    handle() and everything it calls run on the hook thread, which must never
    wait: until it returns, nothing typed reaches any application.
    """

    def __init__(
        self,
        tracker: KeyStateTracker,
        state_machine: StateMachine,
        trigger_key: str = "`",
        on_exit_requested: Optional[Callable[[], None]] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        """
        Args:
            tracker: Records which keys are physically down.
            state_machine: Decides when a hold starts and ends.
            trigger_key: Trigger key name, as get_key_name() reports it.
            on_exit_requested: Called when Esc+Q is pressed. Must not wait.
            log: Sink for messages the user should see. Must not wait.
        """
        self._tracker = tracker
        self._state_machine = state_machine
        self._trigger_key = trigger_key
        self._on_exit_requested = on_exit_requested
        self._log_sink = log
        self._logger = logging.getLogger(__name__)
        # Keys whose key-down we kept from applications (the trigger, a
        # captured key): their repeats and key-up are kept back too.
        self._swallowed: set[int] = set()
        # Set while the user is choosing a new trigger key.
        self._capture: Optional[Callable[[str], None]] = None

    # ------------------------------------------------------------------
    # Called from other threads
    # ------------------------------------------------------------------

    def set_trigger_key(self, key_name: str) -> None:
        """Set the trigger key (a name as get_key_name() reports it)."""
        self._trigger_key = key_name

    def capture_next_key(self, callback: Optional[Callable[[str], None]]) -> None:
        """
        Hand the next key pressed to callback instead of to applications.

        Reading the key here rather than from the GUI toolkit gives exactly the
        name the trigger is compared with, for every key we know and whatever
        the keyboard layout. Pass None to cancel. callback runs on the hook
        thread.
        """
        self._capture = callback

    # ------------------------------------------------------------------
    # Hook thread
    # ------------------------------------------------------------------

    def handle(self, key_code: int, value: int) -> bool:
        """
        Take one key event (UP, DOWN or REPEAT) and act on it.

        Returns whether applications should get it.
        """
        # The rest of a key press whose key-down applications never saw.
        if key_code in self._swallowed and value != DOWN:
            if value == UP:
                self._swallowed.discard(key_code)
            return False

        key_name = get_key_name(key_code)

        # Copied first: the GUI thread can cancel the capture at any moment.
        callback = self._capture
        if callback and value == DOWN:
            self._swallowed.add(key_code)
            if key_name is None:
                self._log("That key can't be the trigger, try another")
            else:
                self._capture = None
                callback(key_name)
            return False

        # Unknown keys pass through unchanged. Repeats never change the state.
        if key_name is None or value == REPEAT:
            return True
        if value == DOWN:
            return self._handle_key_down(key_code, key_name)
        return self._handle_key_up(key_code, key_name)

    def _handle_key_down(self, key_code: int, key_name: str) -> bool:
        """Handle a fresh key press: exit combo, trigger, end of a hold or plain."""
        # First, so that it works whatever the trigger is.
        if {'escape', 'q'} <= self._tracker.get_pressed() | {key_name}:
            self._logger.info("Exit combo (Esc+Q) detected")
            self._tracker.press(key_name)
            self._state_machine.on_exit()
            self._hold_ended()
            self._leave_loop()
            if self._on_exit_requested:
                self._on_exit_requested()
            return False  # the second key of the two isn't typed

        if key_name == self._trigger_key and self._tracker.get_pressed() - {key_name}:
            # Other keys are held: start the hold and keep the trigger back.
            # With nothing else held it is an ordinary key, handled below.
            self._swallowed.add(key_code)
            self._state_machine.on_trigger_pressed()
            return False

        already_down = self._tracker.press(key_name)
        if self._state_machine.on_key_pressed(key_name, is_repeat=already_down):
            self._hold_ended()
        return True

    def _handle_key_up(self, key_code: int, key_name: str) -> bool:
        """Handle a key release, keeping it back while the key is held virtually."""
        self._tracker.release(key_name)
        if key_name in self._state_machine.get_held_keys():
            self._up_kept_back(key_code)
            return False
        return True

    def _up_kept_back(self, key_code: int) -> None:
        """Note that applications weren't told of a key-up, because of a hold."""

    def _hold_ended(self) -> None:
        """Do what this system needs after a hold, before the key that ended it is passed on."""

    def _leave_loop(self) -> None:
        """Make the hook thread finish after this event. It must not wait for that here."""
        raise NotImplementedError

    def _log(self, message: str) -> None:
        """Log to the console and, if there is one, the user-facing sink."""
        if self._log_sink:
            self._log_sink(message)
        self._logger.info(message)
