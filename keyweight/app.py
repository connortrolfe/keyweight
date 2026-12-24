"""Puts the parts together and runs the program."""

import argparse
import atexit
import logging
import logging.handlers
import queue
import sys
from typing import NoReturn

from . import __version__
from .backend import HookManager, VirtualKeySimulator, desktop
from .config import load_config, save_config
from .gui import ControlPanel
from .key_state import KeyStateTracker
from .keys import key_label
from .overlay import OverlayWindow
from .state_machine import AppState, StateMachine


def _set_up_logging() -> None:
    """
    Send log messages to the terminal, if there is one.

    From a thread of its own: a terminal can be paused (by selecting text in it,
    on Windows), and whoever writes to it then waits. The hook thread logs too.
    """
    if sys.stderr is None:  # the packaged Windows program has no terminal
        return
    terminal = logging.StreamHandler()
    terminal.setFormatter(logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s", "%H:%M:%S"
    ))
    messages: queue.SimpleQueue = queue.SimpleQueue()
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(logging.handlers.QueueHandler(messages))
    listener = logging.handlers.QueueListener(messages, terminal)
    listener.start()
    atexit.register(listener.stop)


def main() -> NoReturn:
    """
    Wire everything together and run the control panel until it closes.

    Two threads matter: this one runs Tk, and the hook thread handles the
    keyboard. The hook thread talks to Tk only through panel.call_soon().
    """
    parser = argparse.ArgumentParser(
        prog="keyweight",
        description="Keeps keys held down after you let go of them. Hold any keys, tap the "
                    "trigger key and let go. Press one of them again to release them. "
                    "Esc+Q exits.",
    )
    parser.add_argument("--version", action="version", version=f"Keyweight {__version__}")
    parser.parse_args()

    _set_up_logging()
    logger = logging.getLogger(__name__)

    desktop.prepare()
    config = load_config()
    panel = ControlPanel()
    panel.close_on_signals()

    try:
        simulator = VirtualKeySimulator()
    except Exception as e:
        # Nothing works without it. Say so in the window too, since the program
        # may not have been started from a terminal.
        logger.error(f"Can't create the virtual keyboard: {e}")
        panel.log(f"Can't create the virtual keyboard: {e}")
        panel.show_problem("No access to the keyboard", desktop.NO_ACCESS)
        panel.run()
        sys.exit(1)
    panel.set_trigger_key(config["trigger_key"])

    def on_overlay_moved(offset_x: int, offset_y: int) -> None:
        """Save the overlay position after a drag."""
        config["overlay_offset_x"] = offset_x
        config["overlay_offset_y"] = offset_y
        save_config(config)

    overlay = OverlayWindow(
        panel.get_root(),
        panel.get_theme(),
        offset_x=config["overlay_offset_x"],
        offset_y=config["overlay_offset_y"],
        on_moved=on_overlay_moved,
    )
    panel.set_layout_callback(overlay.set_layout_mode)

    def on_state(app_state: AppState) -> None:
        """Show a new hold state in both windows. Called on the hook thread."""
        panel.call_soon(lambda: panel.show_state(app_state))
        panel.call_soon(lambda: overlay.show_state(app_state))

    tracker = KeyStateTracker()
    machine = StateMachine(
        tracker, simulator, on_state,
        log=panel.log, trigger_key=config["trigger_key"],
    )
    hook = HookManager(
        tracker, machine, trigger_key=config["trigger_key"],
        on_exit_requested=panel.request_shutdown,
        on_keyboards_changed=panel.show_keyboard_count,
        log=panel.log,
    )
    panel.set_mode_change_callback(machine.set_mode)
    panel.set_delay_change_callback(machine.set_strobe_delay_ms)

    def finish_capture(key_name: str) -> None:
        """Use the captured key as the trigger and save it; Esc cancels."""
        if key_name == "escape":
            panel.cancel_capture()
            return
        hook.set_trigger_key(key_name)
        machine.set_trigger_key(key_name)
        panel.set_trigger_key(key_name)
        panel.log(f"The trigger is now {key_label(key_name)}")
        config["trigger_key"] = key_name
        save_config(config)

    def on_capture(started: bool) -> None:
        """Start or cancel waiting for the new trigger key."""
        hook.capture_next_key(
            (lambda key_name: panel.call_soon(lambda: finish_capture(key_name)))
            if started else None
        )

    panel.set_capture_callback(on_capture)

    def cleanup() -> None:
        """Let go of every key and give the keyboard back."""
        machine.on_exit()
        hook.stop()
        simulator.close()
        panel.shutdown()

    # Also covers exits that skip the finally below; running twice is harmless.
    atexit.register(cleanup)

    try:
        hook.start()
        panel.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        cleanup()

    sys.exit(0)
