"""Shared test setup. On Linux: a fake uinput, so tests never type into the desktop."""

import sys

import pytest

from keyweight.backend import HookManager, VirtualKeySimulator
from keyweight.key_state import KeyStateTracker
from keyweight.state_machine import StateMachine

if sys.platform == "win32":
    collect_ignore = ["test_linux.py", "test_linux_kernel.py"]
else:
    collect_ignore = ["test_windows.py"]
    from evdev import ecodes

    from keyweight.linux import hook as linux_hook, simulator as linux_simulator


class FakeUInput:
    """Records events and, like the kernel, drops ones that change nothing."""

    def __init__(self, events=None, name="", **_kwargs):
        self.name = name
        self.down = set()
        self.sent = []

    def write(self, _type, code, value):
        """Record an event unless it repeats the key's current state."""
        if value == 1 and code in self.down or value == 0 and code not in self.down:
            return
        if value == 1:
            self.down.add(code)
        elif value == 0:
            self.down.discard(code)
        self.sent.append((code, value))

    def syn(self):
        """Nothing to do: events are recorded as they are written."""

    def close(self):
        """Nothing to do."""


class Rig:
    """The hook, state machine and simulator wired to fake devices."""

    def __init__(self, trigger="`", log=None):
        self.states = []
        self.exits = []
        self.tracker = KeyStateTracker()
        self.sim = VirtualKeySimulator()
        self.machine = StateMachine(
            self.tracker, self.sim, self.states.append, log=log, trigger_key=trigger
        )
        self.hook = HookManager(
            self.tracker, self.machine, trigger_key=trigger,
            on_exit_requested=lambda: self.exits.append(True), log=log,
        )
        self.passed = self.hook._ui = FakeUInput(name="pass")
        self.held = self.sim._ui

    def keys(self, *events):
        """Send events given as 'w+' (down), 'w-' (up) or 'w=' (repeat)."""
        for event in events:
            code = getattr(ecodes, "KEY_" + event[:-1].upper())
            self.hook._handle_key_event(code, {"+": 1, "-": 0, "=": 2}[event[-1]])

    def skip_bounce_guard(self):
        """Pretend the hold started long enough ago for a press to end it."""
        self.machine._activation_time -= 1


@pytest.fixture
def rig(monkeypatch):
    """Return a factory for Rigs, and release their holds afterwards."""
    monkeypatch.setattr(linux_hook, "UInput", FakeUInput)
    monkeypatch.setattr(linux_simulator, "UInput", FakeUInput)
    made = []

    def make(**kwargs):
        """Create a Rig."""
        made.append(Rig(**kwargs))
        return made[-1]

    yield make
    for each in made:
        each.machine.on_exit()
