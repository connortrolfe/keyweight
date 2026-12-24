"""
Device handling against the real kernel. Opt in with KEYWEIGHT_KERNEL_TESTS=1.

Needs /dev/uinput. Creates a throwaway keyboard and shows the hook only that
one, so real keyboards are never grabbed; the hook's own output is grabbed
here before anything is typed, so nothing reaches the desktop.
"""

import os
import select
import time

import evdev
import pytest
from evdev import InputDevice, UInput, ecodes as e

from keyweight.key_state import KeyStateTracker
from keyweight.linux.hook import HookManager
from keyweight.linux.simulator import VirtualKeySimulator
from keyweight.state_machine import StateMachine

pytestmark = pytest.mark.skipif(
    os.environ.get("KEYWEIGHT_KERNEL_TESTS") != "1", reason="KEYWEIGHT_KERNEL_TESTS not set"
)
NAME = "kwt-fake-keyboard"
CAPS = {e.EV_KEY: [e.KEY_A, e.KEY_F13, e.KEY_F14, e.KEY_ENTER]}


def nodes_named(name):
    """Return the paths of all input devices with this name."""
    found = []
    for path in evdev.list_devices():
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        if dev.name == name:
            found.append(path)
        dev.close()
    return found


def wait_for(condition, seconds=4):
    """Return condition()'s first true value, or fail."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = condition()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("timed out")


def drain(dev):
    """Return every (type, code, value) waiting on dev, without syncs."""
    events = []
    while select.select([dev], [], [], 0.1)[0]:
        events += [(x.type, x.code, x.value) for x in dev.read() if x.type != e.EV_SYN]
    return events


OPEN = []  # throwaway keyboards and grabbed outputs, closed after each test


def fake_keyboard(caps=CAPS):
    """Create the throwaway keyboard and wait until it can be opened."""
    keyboard = UInput(caps, name=NAME, phys="kwt/test")
    OPEN.append(keyboard)
    wait_for(lambda: nodes_named(NAME))
    return keyboard


def tap(keyboard, code, *values):
    """Send key values for one code."""
    for value in values:
        keyboard.write(e.EV_KEY, code, value)
        keyboard.syn()
        time.sleep(0.03)


@pytest.fixture
def hook(monkeypatch):
    """A hook that can only see the throwaway keyboard."""
    real = HookManager._list_nodes

    def only_fake(self):
        """Leave out every device but ours."""
        ours = nodes_named(NAME)
        return {node for node in real(self) if node[0] in ours}

    monkeypatch.setattr(HookManager, "_list_nodes", only_fake)
    tracker = KeyStateTracker()
    simulator = VirtualKeySimulator()
    machine = StateMachine(tracker, simulator, lambda s: None, trigger_key="f14")
    h = HookManager(tracker, machine, trigger_key="f14")
    h.counts = []
    h._on_keyboards_changed = h.counts.append
    h.machine = machine
    yield h
    machine.on_exit()
    h.stop()
    simulator.close()
    while OPEN:
        OPEN.pop().close()
    for name in (NAME, "keyweight-virtual", "keyweight-passthrough", "keyweight-wheel"):
        wait_for(lambda: not nodes_named(name))


def grab_output(name="keyweight-passthrough"):
    """Take one of the hook's output devices away from the desktop."""
    dev = InputDevice(wait_for(lambda: nodes_named(name))[0])
    dev.grab()
    OPEN.append(dev)  # kept open: closing it would drop the grab
    return dev


def test_key_down_at_start_is_not_stuck(hook):
    """The desktop must see the release of a key held during startup."""
    keyboard = fake_keyboard()
    desktop = InputDevice(nodes_named(NAME)[0])
    tap(keyboard, e.KEY_F13, 1)
    hook.start()
    out = grab_output()
    time.sleep(0.4)
    assert not hook._devices
    tap(keyboard, e.KEY_F13, 0)
    wait_for(lambda: hook._devices)
    assert [x for x in drain(desktop) if x[2] != 2] == [
        (e.EV_KEY, e.KEY_F13, 1), (e.EV_KEY, e.KEY_F13, 0)]
    assert drain(out) == []
    tap(keyboard, e.KEY_F13, 1, 0)
    assert drain(out) == [(e.EV_KEY, e.KEY_F13, 1), (e.EV_KEY, e.KEY_F13, 0)]


def test_unplug_releases_keys_and_replug_works(hook):
    """A disconnect must not leave a key down, and the keyboard must come back."""
    keyboard = fake_keyboard()
    hook.start()
    out = grab_output()
    wait_for(lambda: hook._devices)
    tap(keyboard, e.KEY_F13, 1)
    keyboard.close()
    wait_for(lambda: not hook._devices)
    assert out.active_keys() == [] and not hook._tracker.get_pressed()
    drain(out)
    keyboard = fake_keyboard()
    wait_for(lambda: hook._devices)
    tap(keyboard, e.KEY_F13, 1, 0)
    assert drain(out) == [(e.EV_KEY, e.KEY_F13, 1), (e.EV_KEY, e.KEY_F13, 0)]
    assert hook.counts == [1, 0, 1]


def test_hold_survives_unplug(hook):
    """Losing the keyboard doesn't end a hold; pressing the key again does."""
    keyboard = fake_keyboard()
    hook.start()
    grab_output()
    held = grab_output("keyweight-virtual")
    wait_for(lambda: hook._devices)
    tap(keyboard, e.KEY_F13, 1)
    tap(keyboard, e.KEY_F14, 1, 0)
    keyboard.close()
    wait_for(lambda: not hook._devices)
    assert held.active_keys() == [e.KEY_F13]
    keyboard = fake_keyboard()
    wait_for(lambda: hook._devices)
    time.sleep(0.2)
    tap(keyboard, e.KEY_F13, 1, 0)
    assert held.active_keys() == []


def test_volume_knob_is_forwarded(hook):
    """A keyboard with a wheel is used, and its wheel still works."""
    keyboard = fake_keyboard({**CAPS, e.EV_REL: [e.REL_WHEEL, e.REL_WHEEL_HI_RES]})
    hook.start()
    wait_for(lambda: hook._devices)
    out = grab_output("keyweight-wheel")
    keyboard.write(e.EV_REL, e.REL_WHEEL, 1)
    keyboard.write(e.EV_REL, e.REL_WHEEL_HI_RES, 120)
    keyboard.syn()
    assert drain(out) == [(e.EV_REL, e.REL_WHEEL, 1), (e.EV_REL, e.REL_WHEEL_HI_RES, 120)]


def test_pointer_device_is_left_alone(hook):
    """A device that is also a mouse isn't grabbed, and the user is told."""
    messages = []
    hook._log_sink = messages.append
    fake_keyboard(
        {e.EV_KEY: CAPS[e.EV_KEY] + [e.BTN_LEFT], e.EV_REL: [e.REL_X, e.REL_Y]})
    hook.start()
    wait_for(lambda: messages)
    assert messages == [f"Not used, because it is also a mouse: {NAME}"]
    assert not hook._devices
