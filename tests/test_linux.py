"""Hold, release, trigger and exit logic, against a fake uinput."""

import time

import pytest
from evdev import ecodes as e

from keyweight import state_machine
from keyweight.keys import KEYS, normalize_key_name


def test_shift_w_hold_and_release(rig):
    """Both keys stay held after release; W ends the hold and frees both."""
    r = rig()
    r.keys("leftshift+", "w+", "grave+", "grave-", "w-", "leftshift-")
    assert r.held.down == {e.KEY_LEFTSHIFT, e.KEY_W}
    assert r.states[-1].held_keys == {"shift", "w"}
    r.skip_bounce_guard()
    r.keys("w+")
    assert r.held.down == set()
    assert r.passed.down == {e.KEY_W}  # still physically down
    r.keys("w-")
    assert r.passed.down == set()
    assert e.KEY_GRAVE not in {code for code, _ in r.passed.sent}


def test_release_does_not_wait_for_repeat_thread(rig):
    """Ending a hold used to block the keyboard for up to 50 ms."""
    r = rig()
    slowest = 0
    for _ in range(10):
        r.keys("w+", "grave+", "grave-", "w-")
        time.sleep(0.07)
        r.skip_bounce_guard()
        start = time.perf_counter()
        r.keys("w+")
        slowest = max(slowest, time.perf_counter() - start)
        assert not r.held.down
        r.keys("w-")
    assert slowest < 0.01


def test_no_repeat_after_release(rig):
    """A repeat sent after the key-up would look like a stuck key."""
    r = rig()
    r.sim._repeat_interval = 0.0005
    for _ in range(100):
        r.keys("w+", "grave+", "grave-", "w-")
        time.sleep(0.002)
        r.skip_bounce_guard()
        r.keys("w+", "w-")
        assert r.held.sent[-1] == (e.KEY_W, 0)
    count = len(r.held.sent)
    time.sleep(0.02)
    assert len(r.held.sent) == count


def test_strobe_cycles_and_ends_released(rig):
    """Strobe mode presses repeatedly and leaves nothing down."""
    r = rig()
    r.machine.set_mode("strobe")
    r.machine.set_strobe_delay_ms(5)
    r.keys("w+", "grave+", "grave-", "w-")
    time.sleep(0.1)
    r.skip_bounce_guard()
    r.keys("w+", "w-")
    assert r.held.sent.count((e.KEY_W, 1)) > 3
    assert not r.held.down and not r.passed.down


def test_trigger_alone_passes_through(rig):
    """With nothing else held the trigger is an ordinary key."""
    r = rig()
    r.keys("grave+", "grave=", "grave-")
    assert r.passed.sent == [(e.KEY_GRAVE, 1), (e.KEY_GRAVE, 2), (e.KEY_GRAVE, 0)]


def test_suppressed_trigger_repeats_do_not_leak(rig):
    """Holding the trigger down must not send its repeats to applications."""
    r = rig()
    r.keys("w+", "grave+", "grave=", "grave=", "grave-")
    assert r.passed.sent == [(e.KEY_W, 1)]


def test_clock_set_back_does_not_block_release(rig, monkeypatch):
    """The bounce guard must not depend on the wall clock."""
    r = rig()
    r.keys("w+", "grave+", "grave-", "w-")
    monkeypatch.setattr(state_machine.time, "time", lambda: 0.0)
    r.skip_bounce_guard()
    r.keys("w+")
    assert not r.machine.is_active()


def test_exit_combo_releases_everything(rig):
    """Esc+Q ends the hold, asks for exit and keeps the Q back."""
    r = rig()
    r.keys("w+", "grave+", "grave-", "w-", "esc+", "q+")
    assert r.exits == [True]
    assert not r.held.down and r.passed.down == {e.KEY_ESC}
    assert not r.hook.is_running()


def test_exit_combo_works_with_q_as_the_trigger(rig):
    """Q must not start a hold of Esc instead."""
    r = rig(trigger="q")
    r.keys("esc+", "q+")
    assert r.exits == [True] and not r.held.down


@pytest.mark.parametrize("code", sorted({linux for linux, _ in KEYS.values()} - {e.KEY_W}))
def test_every_captured_key_works_as_trigger(rig, code):
    """Whatever Capture returns must start a hold, also after a save and load."""
    r = rig()
    captured = []
    r.hook.capture_next_key(captured.append)
    r.hook._handle_key_event(code, 1)
    r.hook._handle_key_event(code, 0)
    assert r.passed.sent == []  # the captured key isn't typed
    name = normalize_key_name(captured[0])
    assert name == captured[0]

    r = rig(trigger=name)
    r.keys("w+")
    r.hook._handle_key_event(code, 1)
    assert r.machine.is_active()


def test_codes_are_the_kernels():
    """keys.py has the numbers written out, so that Windows can use it too."""
    assert KEYS["w"][0] == e.KEY_W and KEYS["`"][0] == e.KEY_GRAVE
    assert KEYS["right shift"][0] == e.KEY_RIGHTSHIFT and KEYS["num divide"][0] == e.KEY_KPSLASH
    assert KEYS["f24"][0] == e.KEY_F24 and KEYS["apps"][0] == e.KEY_COMPOSE
    assert KEYS["print screen"][0] == e.KEY_SYSRQ and KEYS["pause"][0] == e.KEY_PAUSE
