"""
The keyboard hook and the key sender against real Windows. Opt in with KEYWEIGHT_REAL_KEYS=1.

These type into whatever window is in front, so run them on a machine nobody is using.
"""

import ctypes
import os
import threading
import time

import pytest
from win_input import HookLog, RawInputLog, is_down, user, wait_for

from keyweight.key_state import KeyStateTracker
from keyweight.keys import KEYS, get_key_code
from keyweight.state_machine import StateMachine
from keyweight.windows import api, keymap
from keyweight.windows.hook import HookManager
from keyweight.windows.simulator import VirtualKeySimulator

pytestmark = pytest.mark.skipif(
    os.environ.get("KEYWEIGHT_REAL_KEYS") != "1", reason="KEYWEIGHT_REAL_KEYS not set"
)


class Rig:
    """Keyweight without its windows, and the log of what programs see."""

    def __init__(self):
        """Start everything, the log first."""
        self.log = HookLog()
        self.exits, counts = [], []
        self.tracker = KeyStateTracker()
        self.sim = VirtualKeySimulator()
        self.machine = StateMachine(self.tracker, self.sim, lambda s: None)
        self.hook = HookManager(self.tracker, self.machine, on_exit_requested=lambda: self.exits.append(1),
                                on_keyboards_changed=counts.append)
        self.hook.start()
        wait_for(lambda: counts)
        assert counts == [1]

    def hold(self, *names):
        """Start a hold the way a user does, and wait until it can be ended."""
        user(*[n + "+" for n in names], "`+", "`-", *[n + "-" for n in names])
        assert self.machine.is_active()
        time.sleep(0.25)

    def close(self):
        """Stop everything."""
        self.machine.on_exit()
        self.hook.stop()
        self.sim.close()
        self.log.close()


@pytest.fixture
def rig():
    """A Rig, with nothing left down afterwards."""
    r = Rig()
    yield r
    r.close()
    stuck = [name for name in KEYS if is_down(name)]
    user(*[name + "-" for name in stuck])
    assert not stuck


def test_hold_and_release(rig):
    """Both keys stay down after the user lets go, and W ends it."""
    rig.hold("shift", "w")
    assert is_down("w") and is_down("shift")
    assert "-" not in rig.log.of("w") + rig.log.of("shift")
    assert rig.log.of("w").count("+") >= 4  # repeats, like a keyboard's
    assert rig.log.of("`") == ""
    user("w+")
    wait_for(lambda: not is_down("shift"))
    time.sleep(0.1)
    assert is_down("w")  # the user has a finger on it
    user("w-")
    assert not is_down("w")
    seen = len(rig.log.events)
    time.sleep(0.2)
    assert len(rig.log.events) == seen  # nothing is sent any more


def test_games_reading_raw_input_see_the_hold(rig):
    """Raw input must not show the user letting go either."""
    raw = RawInputLog()
    try:
        rig.hold("w")
        events = [way for scan, way in raw.events if scan == 0x11]
        assert len(events) >= 4 and "-" not in events
        user("w+", "w-")
        wait_for(lambda: (0x11, "-") in raw.events)
    finally:
        raw.close()


def test_key_the_user_still_presses_stays_down(rig):
    """The end of a hold must not let go of a key for the user."""
    user("shift+", "w+", "`+", "`-", "w-")
    time.sleep(0.25)
    user("w+", "w-")
    time.sleep(0.1)
    assert not rig.machine.is_active() and is_down("shift")
    user("shift-")
    assert not is_down("shift")


def test_quick_holds_never_leave_a_key_down(rig):
    """Ending a hold races with the events still on their way."""
    for _ in range(40):
        user("d+", "`+", "`-", "d-")
        rig.machine._activation_time -= 1  # no need to wait for the bounce guard
        user("d+", "d-")
        time.sleep(0.02)
        assert not is_down("d") and not rig.machine.is_active()


@pytest.mark.parametrize("delay", [10, 30])
def test_strobe_keeps_time(rig, delay):
    """Presses as often as asked, and ends with the key up."""
    rig.machine.set_mode("strobe")
    rig.machine.set_strobe_delay_ms(delay)
    user("e+", "`+", "`-")
    user("e-")
    time.sleep(1)
    times = [t for name, way, own, t in rig.log.events if name == "e" and way == "+" and own]
    average = (times[-1] - times[0]) / (len(times) - 1) * 1000
    print(f"asked for a press every {2 * delay} ms, got one every {average:.2f} ms")
    assert abs(average - 2 * delay) < 0.1 * 2 * delay
    user("e+", "e-")
    time.sleep(0.05)
    assert not is_down("e") and rig.log.of("e")[-1] == "-"


def test_strobe_starts_while_the_key_is_still_pressed(rig):
    """The keyboard's own repeats must not fill the gaps."""
    rig.machine.set_mode("strobe")
    rig.machine.set_strobe_delay_ms(50)
    user("e+", "`+", "`-")
    before = len(rig.log.events)
    for _ in range(20):
        user("e+")  # what a keyboard sends while a key is down
    assert all(own for _name, _way, own, _t in rig.log.events[before:])
    user("e-")
    time.sleep(0.2)
    user("e+", "e-")


def test_trigger_alone_is_typed(rig):
    """With nothing else held it is an ordinary key."""
    user("`+", "`-")
    assert rig.log.of("`") == "+-" and not rig.machine.is_active()


def test_exit_combo(rig):
    """Esc+Q lets go of everything and gives the keyboard back."""
    rig.hold("w")
    user("escape+", "q+", "q-", "escape-")
    assert rig.exits == [1]
    wait_for(lambda: not is_down("w"))
    wait_for(lambda: not rig.hook._thread.is_alive())
    assert "+" not in rig.log.of("q")
    user("w+", "`+", "`-", "w-")
    assert rig.log.of("`") == "+-"  # Keyweight is out of the way


@pytest.mark.parametrize("name", [n for n in KEYS if n not in ("pause", "num lock")])
def test_every_key_is_recognized(rig, name):
    """Windows and keys.py must agree on every key, and on how to send it."""
    got = []
    rig.hook.capture_next_key(got.append)
    keymap._seen.clear()
    user(name + "+", name + "-")
    assert got == [name] and rig.log.of(name) == ""
    seen = keymap._seen.pop(name)
    if not name.startswith("num "):  # those depend on Num Lock
        assert seen == keymap.key_image(name).vk


@pytest.mark.parametrize("name, either", [
    ("shift", 0x10), ("right shift", 0x10), ("ctrl", 0x11), ("right ctrl", 0x11),
    ("alt", 0x12), ("right alt", 0x12), ("up", None), ("num 8", None), ("space", None),
])
def test_modifiers_and_extended_keys_are_held(rig, name, either):
    """Left and right are kept apart, and programs that ask for either one see it too."""
    raw = RawInputLog()
    try:
        user(name + "+")
        pressed = raw.events[:] or wait_for(lambda: raw.events[:])
        user("`+", "`-", name + "-")
        time.sleep(0.25)
        assert is_down(name) and (either is None or api.user32.GetAsyncKeyState(either) & 0x8000)
        assert set(raw.events) == set(pressed)  # the same key, and never let go
        user(name + "+", name + "-")
        time.sleep(0.1)
        assert not is_down(name) and not (either and api.user32.GetAsyncKeyState(either) & 0x8000)
    finally:
        raw.close()


def test_pause_and_num_lock_are_told_apart():
    """They share a scan code."""
    assert keymap.key_code(0x13, 0x45, False) == get_key_code("pause")
    assert keymap.key_code(api.VK_NUMLOCK, 0x45, True) == get_key_code("num lock")


def test_key_let_go_on_the_lock_screen_is_forgotten(rig):
    """Win+L: the hook never hears that either key came up."""
    for name, vk in (("win", 0x5B), ("l", 0x4C)):
        rig.hook._down[get_key_code(name)] = vk
        rig.tracker.press(name)
    rig.hold("w")
    assert rig.machine.get_keys_in_use() == {"w"}
    user("w+", "w-")


def test_hold_can_be_ended_after_windows_drops_the_hook(rig):
    """Windows removes a hook that was late too often, without a word."""
    rig.hold("w")
    assert api.user32.UnhookWindowsHookEx(rig.hook._hook)
    time.sleep(1.2)
    user("w+", "w-")
    time.sleep(0.1)
    assert not rig.machine.is_active() and not is_down("w")


def test_numpad_key_is_let_go_as_it_was_pressed(rig):
    """With Shift down, Num 8 turns into an arrow key. The 8 must not stay down."""
    user("num 8+", "num 8-")
    if keymap._seen["num 8"] != 0x68:  # Num Lock is off
        for flags in (1, 3):  # down, up
            api.user32.keybd_event(api.VK_NUMLOCK, 0x45, flags, 0)
        time.sleep(0.05)
    rig.hold("num 8")
    assert api.user32.GetAsyncKeyState(0x68) & 0x8000
    user("shift+", "num 8+", "num 8-", "shift-")
    time.sleep(0.15)
    assert not rig.machine.is_active()
    assert not api.user32.GetAsyncKeyState(0x68) & 0x8000
    assert not api.user32.GetAsyncKeyState(0x26) & 0x8000


def test_missed_key_up_does_not_block_the_end_of_a_hold(rig):
    """The user let go of W where the hook wasn't called, at a UAC prompt for example."""
    user("w+", "`+", "`-")
    time.sleep(1.4)  # no repeats: the finger is gone
    user("w+", "w-")
    time.sleep(0.1)
    assert not rig.machine.is_active() and not is_down("w")


def test_keyboard_stays_fast_while_python_is_busy(rig):
    """
    The hook shares the interpreter with the window, which can be drawing.

    This is worse than anything the window does, as that is mostly Tk's own
    code, which leaves the interpreter free.
    """
    rig.log.close()  # it needs the interpreter as well
    stop = threading.Event()

    def busy():
        """Keep the interpreter occupied."""
        while not stop.is_set():
            sum(range(1000))

    threading.Thread(target=busy, daemon=True).start()
    one = (api.INPUT * 1)()
    one[0].type = api.INPUT_KEYBOARD
    took = []
    try:
        for i in range(200):
            one[0].ki = api.KEYBDINPUT(0x7C, 0x64, api.KEYEVENTF_KEYUP if i % 2 else 0, 0, 0)  # F13
            start = time.perf_counter()
            api.user32.SendInput(1, one, ctypes.sizeof(api.INPUT))
            took.append((time.perf_counter() - start) * 1000)
    finally:
        stop.set()
    took.sort()
    print(f"a key took {took[100]:.1f} ms, at worst {took[-1]:.1f} ms")
    assert took[-1] < 100  # Windows gives up on a hook after 300 ms or more


def test_strange_events_go_through(rig):
    """Typed characters and unknown keys aren't ours to judge."""
    one = (api.INPUT * 1)()
    one[0].type = api.INPUT_KEYBOARD
    one[0].ki = api.KEYBDINPUT(0, ord("w"), 0x04, 0, 0)  # KEYEVENTF_UNICODE
    api.user32.SendInput(1, one, ctypes.sizeof(api.INPUT))
    assert not rig.tracker.get_pressed()
