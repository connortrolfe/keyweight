"""
Run the whole program on Linux with a throwaway keyboard, use it, and quit it.

  xvfb-run python3 tests/linux_app.py [program ...]

Without a program it runs this repo's code. Keyweight takes over EVERY keyboard,
so this refuses to run where there is a real one, unless KEYWEIGHT_TAKE_OVER=1.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import evdev
from evdev import InputDevice, UInput, ecodes as e

REPO = Path(__file__).resolve().parent.parent
command = sys.argv[1:] or [sys.executable, "-m", "keyweight"]


def device(name, seconds=10):
    """Return the input device with this name once there is one."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for path in evdev.list_devices():
            dev = InputDevice(path)
            if dev.name == name:
                return dev
            dev.close()
        time.sleep(0.05)
    raise AssertionError(f"no {name}")


real = [d.name for d in map(InputDevice, evdev.list_devices()) if e.KEY_A in d.capabilities().get(e.EV_KEY, [])]
if real and os.environ.get("KEYWEIGHT_TAKE_OVER") != "1":
    sys.exit(f"There are keyboards here, not running: {real}")

keyboard = UInput(name="kwt-app-keyboard", phys="kwt/app")
device("kwt-app-keyboard")


def user(*events):
    """Type: 'w+' is down, 'w-' is up."""
    for event in events:
        keyboard.write(e.EV_KEY, getattr(e, "KEY_" + event[:-1].upper()), int(event[-1] == "+"))
        keyboard.syn()
        time.sleep(0.03)


env = {**os.environ, "XDG_CONFIG_HOME": tempfile.mkdtemp()}
program = subprocess.Popen(command, cwd=REPO, env=env, stderr=subprocess.PIPE, text=True)
try:
    virtual, through = device("keyweight-virtual", 30), device("keyweight-passthrough")
    time.sleep(1.5)
    user("leftshift+", "w+", "grave+", "grave-", "w-", "leftshift-")
    time.sleep(0.4)
    assert set(virtual.active_keys()) == {e.KEY_W, e.KEY_LEFTSHIFT}, virtual.active_keys()
    user("w+", "w-")
    time.sleep(0.2)
    assert not virtual.active_keys() and not through.active_keys()
    user("esc+", "q+", "q-", "esc-")
    assert program.wait(10) == 0
    print("ALL GOOD")
finally:
    program.kill()
    print(program.stderr.read())
    keyboard.close()
