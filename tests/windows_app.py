"""
Run the whole program on real Windows, use it, and photograph it.

  python tests/windows_app.py <folder for the pictures> [keyweight.exe]

Without a program it runs this repo's code. Needs Pillow, and a desktop nobody is using.
"""

import ctypes
import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)

from PIL import ImageGrab  # noqa: E402
from win_input import is_down, user, wait_for  # noqa: E402

user32 = ctypes.WinDLL("user32")
user32.FindWindowW.restype = user32.GetForegroundWindow.restype = user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
command = sys.argv[2:] or [sys.executable, "-m", "keyweight"]


def rect(window):
    """Return a window's place on the screen."""
    r = wintypes.RECT()
    user32.GetWindowRect(window, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def snap(name, box=None):
    """Save a picture of the screen or a part of it."""
    ImageGrab.grab(bbox=box).save(out / f"{name}.png")


# The "game": a window over the whole screen that counts what it gets.
game = tk.Tk()
game.title("A game")
game.configure(background="#1d2733")
game.attributes("-fullscreen", True)
got = {"w+": 0, "w-": 0, "clicks": 0, "lost focus": 0}


def count(what):
    """Return a handler that counts."""
    return lambda _e: got.__setitem__(what, got[what] + 1)


game.bind("<KeyPress-w>", count("w+"))
game.bind("<KeyRelease-w>", count("w-"))
game.bind("<ButtonPress-1>", count("clicks"))
game.bind("<FocusOut>", count("lost focus"))


def play(seconds):
    """Let the game run."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        game.update()
        time.sleep(0.005)


env = {**os.environ, "APPDATA": tempfile.mkdtemp()}
started = time.perf_counter()
program = subprocess.Popen(command, cwd=REPO, env=env)
try:
    panel = wait_for(lambda: (w := user32.FindWindowW(None, "Keyweight")) and user32.IsWindowVisible(w) and w, 60)
    print(f"window up after {time.perf_counter() - started:.2f} s")
    time.sleep(1.5)
    user32.SetWindowPos(panel, None, 60, 60, 0, 0, 0x01)
    user32.SetForegroundWindow(panel)
    time.sleep(0.5)
    snap("panel-idle", rect(panel))
    snap("screen-idle")

    user("shift+", "w+", "`+", "`-", "w-", "shift-")
    time.sleep(1.2)
    snap("panel-held", rect(panel))
    user("w+", "w-")
    time.sleep(0.3)

    # In the game: the hold works, and the overlay is there without being in the way.
    game.lift()
    game.focus_force()
    play(0.5)
    front = user32.GetForegroundWindow()
    got.update({k: 0 for k in got})
    user("w+", "`+", "`-", "w-")
    play(1)
    overlay = user32.FindWindowW(None, "Keyweight overlay")
    assert user32.IsWindowVisible(overlay), "no overlay"
    left, top, right, bottom = rect(overlay)
    middle = wintypes.POINT((left + right) // 2, (top + bottom) // 2)
    print("overlay at", rect(overlay), "game got", got)
    snap("screen-game")
    snap("overlay", (left - 40, top - 30, right + 40, bottom + 30))
    assert got["w+"] >= 5 and is_down("w"), "the game doesn't see W held"
    assert user32.GetForegroundWindow() == front and got["lost focus"] == 0, "the overlay took the focus"
    under = user32.GetAncestor(user32.WindowFromPoint(middle), 2)
    assert under == front, "the overlay is in the way of the pointer"
    user32.SetCursorPos(middle.x, middle.y)
    user32.mouse_event(2, 0, 0, 0, 0)
    user32.mouse_event(4, 0, 0, 0, 0)
    play(0.3)
    assert got["clicks"] == 1, "a click didn't reach the game"
    user("w+", "w-")
    play(0.4)
    assert not is_down("w") and not user32.IsWindowVisible(overlay)

    # A second copy must refuse to start.
    second = subprocess.Popen(command, cwd=REPO, env=env)
    box = wait_for(lambda: (w := user32.FindWindowW("#32770", "Keyweight")) and w, 30)
    user32.PostMessageW(box, 0x0010, 0, 0)  # WM_CLOSE
    assert second.wait(20) == 0
    assert program.poll() is None

    # Idle, it should use no processor time.
    class Times(ctypes.Structure):
        """The four times GetProcessTimes gives."""
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("made", "ended", "kernel", "user")]

    def used():
        """Return the processor time used so far, in ms."""
        t = Times()
        p = ctypes.addressof(t)
        ctypes.WinDLL("kernel32").GetProcessTimes(wintypes.HANDLE(int(program._handle)), *[ctypes.c_void_p(p + 8 * i) for i in range(4)])
        return (t.kernel + t.user) / 1e4

    if not sys.argv[2:]:  # the packaged program is two processes, and this would be the wrong one
        before = used()
        play(10)
        print(f"processor time over 10 idle seconds: {used() - before:.0f} ms")

    user("w+", "`+", "`-", "w-")
    time.sleep(0.4)
    user("escape+", "q+", "q-", "escape-")
    assert program.wait(20) == 0, f"exit code {program.returncode}"
    assert not is_down("w"), "W is stuck after exit"
    print("ALL GOOD")
finally:
    program.kill()
    user("w-", "shift-", "escape-", "q-")
