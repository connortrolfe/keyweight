"""What the windows need from the Windows desktop."""

import ctypes
import logging
import os
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from typing import Callable

from . import api

# Where the overlay goes before the user has moved it: pixels left of and above
# the bottom-right corner of the screen. Clear of the taskbar.
OVERLAY_OFFSET = (300, 60)

# What to do when there is no keyboard to work with, for the window and the log
NO_KEYBOARD = ("Windows didn't let Keyweight read the keyboard. Close it and start it "
               "again. If that doesn't help, see the setup guide.")
NO_ACCESS = NO_KEYBOARD

_WAKE_EVENT = "<<KeyweightWake>>"

_mutex = None  # held for as long as the program runs


def prepare() -> None:
    """
    Get the process ready before the first window.

    Shows a message and exits if Keyweight runs already: two hooks would each
    hold the keys the other lets go of.
    """
    global _mutex
    _mutex = api.kernel32.CreateMutexW(None, False, "Local\\Keyweight")
    # No handle at all means that it exists but belongs to a copy run as administrator.
    if not _mutex or ctypes.get_last_error() == api.ERROR_ALREADY_EXISTS:
        api.user32.MessageBoxW(
            None, "Keyweight is already running.", "Keyweight", api.MB_ICONINFORMATION
        )
        sys.exit(0)
    try:
        # Say we draw at the screen's real size, or Windows enlarges a blurred copy.
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
        # Our own icon on the taskbar rather than Python's.
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(
            ctypes.c_wchar_p("connortrolfe.Keyweight")
        )
    except (OSError, AttributeError) as e:
        logging.getLogger(__name__).warning(f"Windows is older than expected: {e}")


def config_dir() -> str:
    """Return the folder for the config file."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
    return os.path.join(base, "Keyweight")


def add_fonts(paths: list[str]) -> None:
    """Make font files known to this process only. Raises OSError if that can't be done."""
    for path in paths:
        if not api.gdi32.AddFontResourceExW(path, api.FR_PRIVATE, None):
            raise OSError(f"Windows can't read {os.path.basename(path)}")


def _frame_of(window: tk.Misc) -> int:
    """Return the handle of the outer window, which is not the one winfo_id() gives."""
    return int(window.wm_frame(), 16)


def style_frame(root: tk.Tk, colour: str) -> None:
    """Match the title bar to the window. Before Windows 11 it only turns dark."""
    root.update_idletasks()  # creates the outer window
    dark = ctypes.c_int(1)
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    caption = ctypes.c_int(blue << 16 | green << 8 | red)
    try:
        dwm = ctypes.WinDLL("dwmapi")
        for name, value in ((api.DWMWA_USE_IMMERSIVE_DARK_MODE, dark),
                            (api.DWMWA_CAPTION_COLOR, caption)):
            dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(_frame_of(root)), name, ctypes.byref(value), ctypes.sizeof(value)
            )
    except (OSError, AttributeError):
        pass  # only the looks


class GuiWaker:
    """
    Lets other threads have something run on the GUI thread, without polling.

    Tk on Windows can't watch a pipe. It can take an event from another thread,
    but that makes the thread wait until the GUI has time, and the hook thread
    must never wait. So a thread in between does the waiting.
    """

    def __init__(self, root: tk.Tk, run: Callable[[], None]) -> None:
        """Have run() called on the GUI thread after each wake()."""
        self._root = root
        self._closed = False
        self._wanted = threading.Event()
        root.bind(_WAKE_EVENT, lambda _e: run())
        threading.Thread(target=self._pass_on, name="GuiWakeThread", daemon=True).start()

    def wake(self) -> None:
        """Ask for run() to be called soon. Any thread may call this; never waits."""
        self._wanted.set()

    def _pass_on(self) -> None:
        """Thread: turn each wake() into an event on the GUI thread."""
        while True:
            self._wanted.wait()
            if self._closed:
                return
            self._wanted.clear()
            try:
                self._root.event_generate(_WAKE_EVENT, when="tail")
            except (RuntimeError, tk.TclError):
                # The GUI loop isn't running, either not yet or not any more.
                if self._closed:
                    return
                time.sleep(0.02)
                self._wanted.set()

    def close_on_signals(self, request_shutdown: Callable[[], None]) -> None:
        """Close cleanly on Ctrl+C, and when the terminal is closed."""
        def on_console_event(kind: int) -> bool:
            """Called by Windows on a thread of its own."""
            request_shutdown()
            if kind >= api.CTRL_CLOSE_EVENT:
                time.sleep(2)  # Windows ends the program when this returns
            return True

        self._console_handler = api.CTRL_HANDLER(on_console_event)  # must outlive its use
        api.kernel32.SetConsoleCtrlHandler(self._console_handler, True)

    def close(self) -> None:
        """Stop listening. Call it before the window goes away."""
        self._closed = True
        self._wanted.set()


class WindowShape:
    """
    Cuts a window to an outline, and turns pointer input to it on and off.

    Tk makes a new outer window now and then, for example when one is first
    shown, and the new one has none of this. So lift(), which the overlay calls
    regularly, puts it back when needed.
    """

    def __init__(self, window: tk.Toplevel) -> None:
        """Take a window that exists already."""
        self._window = window
        self._clickable = True
        self._rows: list[tuple[int, int, int, int]] = []
        self._outlined = 0  # the outer window the outline was put on

    def set_clickable(self, clickable: bool) -> None:
        """Let the window take pointer input, or let it all pass through."""
        self._clickable = clickable
        self._apply_style()

    def set_outline(self, rows: list[tuple[int, int, int, int]]) -> None:
        """Show only these rectangles (x, y, width, height) of the window."""
        self._rows = rows
        self._outlined = 0
        self._apply_outline()

    def lift(self) -> None:
        """Put the window above all others, without giving it the keyboard."""
        self._apply_style()
        self._apply_outline()
        api.user32.SetWindowPos(
            _frame_of(self._window), api.HWND_TOPMOST, 0, 0, 0, 0,
            api.SWP_NOMOVE | api.SWP_NOSIZE | api.SWP_NOACTIVATE,
        )

    def _apply_style(self) -> None:
        """Set the window's styles, if they aren't what they should be."""
        frame = _frame_of(self._window)
        now = api.user32.GetWindowLongPtrW(frame, api.GWL_EXSTYLE)
        want = now | api.WS_EX_LAYERED | api.WS_EX_TOOLWINDOW | api.WS_EX_NOACTIVATE
        want = want & ~api.WS_EX_TRANSPARENT if self._clickable else want | api.WS_EX_TRANSPARENT
        if want != now:
            api.user32.SetWindowLongPtrW(frame, api.GWL_EXSTYLE, want)

    def _apply_outline(self) -> None:
        """Cut the window to the outline, if this outer window isn't yet."""
        frame = _frame_of(self._window)
        if not self._rows or frame == self._outlined:
            return

        class Region(ctypes.Structure):
            """A region with as many rectangles as there are rows."""

            _fields_ = [("header", api.RGNDATAHEADER),
                        ("rects", wintypes.RECT * len(self._rows))]

        region = Region()
        region.header.dwSize = ctypes.sizeof(api.RGNDATAHEADER)
        region.header.iType = api.RDH_RECTANGLES
        region.header.nCount = len(self._rows)
        for rect, (x, y, width, height) in zip(region.rects, self._rows):
            rect.left, rect.top, rect.right, rect.bottom = x, y, x + width, y + height
        region.header.rcBound = wintypes.RECT(
            min(r.left for r in region.rects), region.rects[0].top,
            max(r.right for r in region.rects), region.rects[-1].bottom,
        )
        # Windows owns the region from here on, so it isn't deleted.
        handle = api.gdi32.ExtCreateRegion(None, ctypes.sizeof(region), ctypes.byref(region))
        if handle and api.user32.SetWindowRgn(frame, handle, True):
            self._outlined = frame
