"""When a hold starts, what it does, and when it ends."""

import logging
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional

from .key_state import KeyStateTracker
from .keys import key_label, keys_label
from .simulator import KeySimulator

# A hold can't be ended this soon after it started (seconds), so a key that
# bounces while being let go doesn't end it at once.
_BOUNCE_GUARD = 0.2


class State(Enum):
    """Possible states of the automation tool."""
    IDLE = "idle"
    ACTIVE = "active"


@dataclass
class AppState:
    """Snapshot of application state for UI updates."""
    state: State
    held_keys: set[str]
    mode: str = "continuous"
    delay_ms: int = 50  # the strobe interval of this hold; unused in continuous mode


class StateMachine:
    """
    State machine that coordinates transitions between IDLE and ACTIVE states.

    The state machine reacts to trigger-key events and key presses while
    active, coordinating the virtual key simulator and updating the UI.
    """

    def __init__(
        self,
        tracker: KeyStateTracker,
        simulator: KeySimulator,
        on_state: Callable[["AppState"], None],
        log: Optional[Callable[[str], None]] = None,
        trigger_key: str = "`",
    ) -> None:
        """
        Initialize the state machine.

        Args:
            tracker: KeyStateTracker instance for physical key state.
            simulator: Presses the keys.
            on_state: Receives an AppState whenever the state changes.
            log: Optional sink for messages shown to the user.
            trigger_key: Name of the trigger key, as get_key_name() reports it.

        on_state and log are called from the hook thread with our lock held, so
        they must never wait on the GUI thread: the GUI thread takes this same
        lock when a setting changes, and the two would deadlock with the
        keyboards still grabbed.
        """
        self._tracker = tracker
        self.simulator = simulator
        self._on_state = on_state
        self._log_sink = log
        self._trigger_key = trigger_key
        self._state = State.IDLE
        self._lock = threading.RLock()
        self._running = True
        self._activation_time = 0.0
        # Copies of the panel's settings, pushed here when they change, so the
        # hook thread never has to read them from Tk.
        self._mode: str = "continuous"
        self._strobe_delay_ms: int = 50
        # What the current strobe runs at, which a later change doesn't touch.
        self._hold_delay_ms: int = 50

        self._logger = logging.getLogger(__name__)

    def on_trigger_pressed(self) -> bool:
        """
        Handle trigger key press.

        Returns:
            True if the trigger should be suppressed, False if it should pass through.

        Behavior:
            - If IDLE and other keys are physically pressed → transition to ACTIVE,
              hold those keys virtually, suppress the trigger.
            - If IDLE and no other keys pressed → allow the trigger through.
            - If ACTIVE → do nothing (a second hold can't start).
        """
        with self._lock:
            if not self._running:
                return False

            if self._state != State.IDLE:
                return False

            # Get currently pressed keys (includes the trigger which was just pressed)
            pressed = self._tracker.get_pressed()

            # Remove the trigger key from the set
            other_keys = pressed - {self._trigger_key}

            if not other_keys:
                # No other keys held, allow the trigger through
                self._logger.debug("Trigger pressed alone, passing through")
                return False

            # Transition to ACTIVE
            self._state = State.ACTIVE
            self._activation_time = time.monotonic()
            mode = self._mode
            if mode == "continuous":
                self.simulator.hold_keys(other_keys)
                self._log(f"Holding {keys_label(other_keys)}")
            else:  # strobe
                delay_ms = self._hold_delay_ms = self._strobe_delay_ms
                self.simulator.strobe_keys(other_keys, delay_ms)
                self._log(f"Strobing {keys_label(other_keys)} every {delay_ms} ms")

            self._push_state()
            return True

    def on_key_pressed(self, key_name: str, is_repeat: bool = False) -> bool:
        """
        Handle any key press while in ACTIVE state.

        Args:
            key_name: Name of the key that was pressed.
            is_repeat: True if this is an auto-repeat event (key already pressed).

        Returns:
            True if this press deactivated the hold (transitioned to IDLE),
            False otherwise.

        Behavior:
            - If ACTIVE and the pressed key is among the virtually held keys
              and is_repeat is False → transition to IDLE, release all virtual keys.
            - Otherwise, do nothing.
        """
        with self._lock:
            if not self._running:
                return False

            if self._state != State.ACTIVE:
                return False

            # Skip repeat events to prevent accidental release
            if is_repeat:
                return False

            # monotonic(): with wall time, a clock set backwards would block
            # releasing for as long as the clock was moved.
            if time.monotonic() - self._activation_time < _BOUNCE_GUARD:
                return False

            if key_name not in self.get_keys_in_use():
                return False

            self._state = State.IDLE
            self._log(f"Released, {key_label(key_name)} was pressed")
            self.simulator.release_all()
            self._push_state()
            return True

    def on_exit(self) -> None:
        """
        Clean up and prepare for exit.

        Releases all virtual keys and stops the state machine.
        """
        with self._lock:
            if not self._running:
                return

            self._running = False
            self._state = State.IDLE
            self.simulator.release_all()
            self._push_state()
            self._logger.info("State machine stopped")

    def set_trigger_key(self, key_name: str) -> None:
        """Set the trigger key (a name as get_key_name() reports it)."""
        with self._lock:
            self._trigger_key = key_name

    def get_state(self) -> State:
        """Get current state (thread-safe)."""
        with self._lock:
            return self._state

    def is_running(self) -> bool:
        """Check if state machine is running."""
        with self._lock:
            return self._running

    def is_active(self) -> bool:
        """Check if state machine is in ACTIVE state."""
        with self._lock:
            return self._state == State.ACTIVE

    def get_held_keys(self) -> set[str]:
        """Return the keys kept down now. Empty in strobe mode."""
        return self.simulator.get_held_keys()

    def get_keys_in_use(self) -> set[str]:
        """Return the keys of the current hold, kept down or strobing."""
        return self.simulator.get_held_keys() | self.simulator.get_strobed_keys()

    def set_mode(self, mode: str) -> None:
        """Set the mode ("continuous" or "strobe") used by the next hold."""
        with self._lock:
            self._mode = mode

    def set_strobe_delay_ms(self, delay_ms: int) -> None:
        """Set the strobe interval used by the next strobe hold."""
        with self._lock:
            self._strobe_delay_ms = delay_ms

    def _log(self, message: str) -> None:
        """Log to the console and, if there is one, the user-facing sink."""
        if self._log_sink:
            self._log_sink(message)
        self._logger.info(message)

    def _push_state(self) -> None:
        """Send the current application state to the UI."""
        self._on_state(
            AppState(
                state=self._state, held_keys=self.get_keys_in_use(), mode=self._mode,
                delay_ms=self._hold_delay_ms,
            )
        )
