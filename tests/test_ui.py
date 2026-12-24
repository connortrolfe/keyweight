"""Control panel and overlay, on the desktop there is (on Linux, Xvfb is fine)."""

import ctypes
import signal
import sys
import threading
import time
import tkinter as tk

import pytest

from keyweight.gui import ControlPanel
from keyweight.overlay import OverlayWindow
from keyweight.state_machine import AppState, State

try:
    tk.Tk().destroy()
except tk.TclError:
    pytest.skip("no display", allow_module_level=True)

WINDOWS = sys.platform == "win32"
ACTIVE = AppState(State.ACTIVE, {"shift", "w"})
IDLE = AppState(State.IDLE, set())


@pytest.fixture
def panel():
    """A control panel, closed afterwards."""
    p = ControlPanel()
    yield p
    p.shutdown()


def settle(panel, seconds=0.15):
    """Let Tk process events for a while."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        panel.get_root().update()
        if WINDOWS:  # there, other threads can only wake a running mainloop()
            panel._run_calls()
        time.sleep(0.01)


def log_text(panel):
    """Return what the event log shows."""
    return panel._log.text.get("1.0", "end")


def shown(panel, tag):
    """Return the texts on the background with this tag, in the order they were drawn."""
    canvas = panel._canvas
    return [canvas.itemcget(i, "text") for i in canvas.find_withtag(tag) if canvas.type(i) == "text"]


def shape_rects(window, kind):
    """Return how many rectangles a region of an X11 window has: its input (2) or outline (0)."""
    x11, xext = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXext.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    display = ctypes.c_void_p(x11.XOpenDisplay(None))
    count, order = ctypes.c_int(-1), ctypes.c_int()
    xext.XShapeGetRectangles.restype = ctypes.c_void_p
    xext.XShapeGetRectangles(
        display, ctypes.c_ulong(window), kind, ctypes.byref(count), ctypes.byref(order)
    )
    x11.XCloseDisplay(display)
    return count.value


def is_click_through(overlay):
    """Whether the pointer goes through the overlay, as the system sees it."""
    if WINDOWS:
        styles = ctypes.windll.user32.GetWindowLongW(int(overlay._window.wm_frame(), 16), -20)
        return bool(styles & 0x20)  # WS_EX_TRANSPARENT
    return shape_rects(overlay._shape._top_level(), 2) == 0


def is_a_pill(overlay):
    """Whether the overlay's window is cut to an outline."""
    if WINDOWS:
        box = (ctypes.c_long * 4)()
        kind = ctypes.windll.user32.GetWindowRgnBox(int(overlay._window.wm_frame(), 16), box)
        return kind == 3  # COMPLEXREGION
    return shape_rects(overlay._shape._top_level(), 0) > 1


@pytest.mark.skipif(WINDOWS, reason="needs the fake keyboard; test_windows.py has the real one")
def test_mode_click_during_activation_does_not_deadlock(rig, panel):
    """Used to hang for good, with the keyboards grabbed."""
    r = rig(log=panel.log)
    panel.set_mode_change_callback(r.machine.set_mode)
    done, go = threading.Event(), threading.Event()

    def hook():
        """Start a hold, as the hook thread does."""
        go.wait()
        r.keys("w+", "grave+")
        done.set()

    threading.Thread(target=hook, daemon=True).start()
    go.set()
    time.sleep(0.05)  # the GUI thread is busy while the hold starts
    assert done.is_set(), "the keyboard thread waited for the GUI"
    panel._mode_seg._choose(1)
    settle(panel)
    assert "Holding W" in log_text(panel)


def test_flood_from_another_thread_never_blocks(panel):
    """More wake-ups than the pipe holds must not block or lose the last line."""
    thread = threading.Thread(target=lambda: [panel.log(f"n{i}") for i in range(70000)])
    thread.start()
    thread.join(10)
    assert not thread.is_alive()
    panel._run_calls()
    lines = log_text(panel).split("\n")
    assert any(line.endswith("n69999") for line in lines)
    assert len(lines) < 510


def test_status_shows_missing_keyboard(panel):
    """No grabbed keyboard must be visible, not look like a normal idle state."""
    panel.show_keyboard_count(0)
    settle(panel)
    assert shown(panel, "stage")[0] == "No keyboard"
    panel.show_keyboard_count(1)
    settle(panel)
    assert shown(panel, "stage")[0] == "Ready"


def test_capture_button(panel):
    """Capture, cancel, and a finished capture."""
    calls = []
    panel.set_capture_callback(calls.append)
    panel._capture_button.invoke()
    assert shown(panel, "trigger") == ["Press a key"]
    panel._capture_button.invoke()
    assert calls == [True, False] and shown(panel, "trigger") == ["`"]
    panel._capture_button.invoke()
    panel.set_trigger_key("page up")
    assert shown(panel, "trigger") == ["Page Up"]


def test_strobe_delay_ignores_bad_text(panel):
    """Only positive whole numbers reach the state machine."""
    delays = []
    panel.set_delay_change_callback(delays.append)
    for text in ("", "0", "-5", "abc", "9" * 5000, "75"):
        panel._delay_var.set(text)
    assert delays == [75]
    assert panel._delay_slider._value == 75


def test_delay_box_goes_back_to_the_last_good_number(panel):
    """A number that isn't used must not stay on show."""
    panel._mode_seg._choose(1)
    entry = panel._delay_entry.entry
    entry.focus_force()
    panel._delay_var.set("80")
    panel._delay_var.set("8x")
    settle(panel)
    panel._layout_button.event_generate("<ButtonPress-1>")  # any other control takes the keyboard off it
    settle(panel)
    assert panel._delay_var.get() == "80" and panel.get_root().focus_get() is not entry


def test_slider_and_box_agree(panel):
    """The slider writes into the box, and is dead while the mode has no delay."""
    delays = []
    panel.set_delay_change_callback(delays.append)
    panel._delay_slider._pick(200)
    assert delays == [] and panel._delay_var.get() == "50"
    panel._mode_seg._choose(1)
    panel._delay_slider._pick(200)
    assert delays == [200] and panel._delay_var.get() == "200"


def test_held_space_presses_a_button_once(panel):
    """A key this program keeps down must not press a button over and over."""
    calls = []
    panel.set_capture_callback(calls.append)
    button = panel._capture_button
    button.focus_force()
    settle(panel)
    for time_ms in (1000, 1040, 1080, 1120):
        button.event_generate("<KeyPress-space>", time=time_ms)
    settle(panel)
    assert calls == [True]
    button.event_generate("<KeyPress-space>", time=2000)
    settle(panel)
    assert calls == [True, False]


def test_held_keys_are_shown(panel):
    """Every held key by name, modifiers first, and a count when they don't fit."""
    panel.show_state(ACTIVE)
    settle(panel, 0.6)
    texts = shown(panel, "stage")
    assert texts[0] == "Holding" and texts.index("Shift") < texts.index("W")
    assert panel._light == 4
    many = {"shift", "ctrl", "page up", "page down", "backspace", "num enter", "a", "b", "c", "d"}
    panel.show_state(AppState(State.ACTIVE, many, "strobe", 90))
    settle(panel)
    texts = shown(panel, "held")
    assert "Tapping every 90 ms" in texts
    caps = len(texts) - 3  # the title, the advice, and the count
    assert f"+{len(many) - caps}" in texts
    panel.show_state(IDLE)
    settle(panel, 0.6)
    assert panel._light == 0 and not shown(panel, "held")


def test_nothing_runs_when_idle(panel):
    """No timers are left once things have stopped moving, held or not."""
    panel.show_state(ACTIVE)
    settle(panel, 0.6)
    assert panel.get_root().tk.call("after", "info") == ""


@pytest.mark.skipif(WINDOWS, reason="there is no Ctrl+Z there")
def test_ctrl_z_does_not_freeze_the_keyboard(panel):
    """Stopped, the program would keep every keyboard to itself."""
    before = signal.getsignal(signal.SIGTSTP)
    panel.close_on_signals()
    try:
        assert signal.getsignal(signal.SIGTSTP) == signal.SIG_IGN
    finally:
        signal.signal(signal.SIGTSTP, before)
        signal.set_wakeup_fd(-1)


def test_main_window_is_not_topmost(panel):
    """The control panel must not cover other windows."""
    settle(panel)
    assert not panel.get_root().attributes("-topmost")


def test_overlay_visibility_and_click_through(panel):
    """Shown only while active, and never in the way of the pointer."""
    overlay = OverlayWindow(panel.get_root(), panel.get_theme())
    win = overlay._window
    settle(panel)
    assert not win.winfo_viewable()
    overlay.show_state(ACTIVE)
    settle(panel)
    assert win.winfo_viewable() and is_click_through(overlay)
    assert is_a_pill(overlay)
    assert overlay._face.itemcget(overlay._text_item, "text") == "Holding Shift + W"
    overlay.set_layout_mode(True)
    settle(panel)
    assert not is_click_through(overlay)
    overlay.set_layout_mode(False)
    settle(panel)
    assert win.winfo_viewable() and is_click_through(overlay)
    overlay.show_state(IDLE)
    settle(panel)
    assert not win.winfo_viewable() and overlay._raise_job is None


def test_overlay_offscreen_offsets_are_pulled_back(panel):
    """Offsets saved on a bigger screen still leave the overlay visible."""
    overlay = OverlayWindow(panel.get_root(), panel.get_theme(), offset_x=99999, offset_y=-99999)
    overlay.show_state(ACTIVE)
    settle(panel)
    win = overlay._window
    assert win.winfo_x() == 0
    assert win.winfo_y() == win.winfo_screenheight() - win.winfo_height()
