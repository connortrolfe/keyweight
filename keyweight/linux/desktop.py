"""What the windows need from a Linux desktop: X11, fontconfig and signals."""

import ctypes
import os
import signal
import tkinter as tk
from typing import Callable

# Where the overlay goes before the user has moved it: pixels left of and above
# the bottom-right corner of the screen.
OVERLAY_OFFSET = (300, 0)

# What to do when there is no keyboard to work with, for the window and the log
NO_KEYBOARD = ("If one is plugged in, run Keyweight as root "
               "or join the input group. The setup guide has the steps.")
NO_ACCESS = ("Run Keyweight as root, or give your user access to /dev/uinput. "
             "The setup guide has the steps.")

# From X11/extensions/shape.h
_SHAPE_SET = 0
_SHAPE_BOUNDING = 0
_SHAPE_INPUT = 2


def prepare() -> None:
    """Get the process ready before the first window. Linux needs nothing."""


def config_dir() -> str:
    """Return the folder for the config file."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "keyweight")


def add_fonts(paths: list[str]) -> None:
    """
    Make font files known to this process only. Raises OSError if that can't be done.

    Nothing is installed, so it also works as root. Tk finds fonts through
    fontconfig, and this asks for the copy of it that Tk already loaded.
    """
    fontconfig = ctypes.CDLL("libfontconfig.so.1")
    fontconfig.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    for path in paths:
        fontconfig.FcConfigAppFontAddFile(None, path.encode())


def style_frame(root: tk.Tk, colour: str) -> None:
    """Match the title bar to the window. On Linux that is the desktop's business."""


class GuiWaker:
    """Lets other threads have something run on the GUI thread, without polling."""

    def __init__(self, root: tk.Tk, run: Callable[[], None]) -> None:
        """Have run() called on the GUI thread after each wake()."""
        self._root = root
        self._run = run
        # A byte written here wakes the Tk loop.
        self._read_end, self._write_end = os.pipe()
        os.set_blocking(self._read_end, False)
        os.set_blocking(self._write_end, False)
        root.tk.createfilehandler(self._read_end, tk.READABLE, self._on_readable)

    def wake(self) -> None:
        """Ask for run() to be called soon. Any thread may call this; never waits."""
        try:
            os.write(self._write_end, b"x")
        except BlockingIOError:
            pass  # pipe full: the GUI thread already has a wake-up waiting

    def _on_readable(self, _fd: int, _mask: int) -> None:
        """Empty the pipe and run."""
        try:
            os.read(self._read_end, 4096)
        except BlockingIOError:
            pass
        self._run()

    def close_on_signals(self, request_shutdown: Callable[[], None]) -> None:
        """
        Close cleanly on Ctrl+C, kill, and the terminal going away.

        Python runs signal handlers only between bytecodes, and an idle Tk loop
        runs none until something wakes it, so a signal writes to the pipe too.
        """
        signal.set_wakeup_fd(self._write_end, warn_on_full_buffer=False)
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(signum, lambda *_: request_shutdown())
        # Ctrl+Z would freeze us with every keyboard taken, leaving none to type "fg" on.
        signal.signal(signal.SIGTSTP, signal.SIG_IGN)

    def close(self) -> None:
        """Stop listening. Call it before the window goes away."""
        self._root.tk.deletefilehandler(self._read_end)


class _Rectangle(ctypes.Structure):
    """An XRectangle, from X11/Xlib.h."""

    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]


class WindowShape:
    """
    Cuts a window to an outline, and turns pointer input to it on and off.

    Tk has no call for this, so it goes through libXext, on a connection to the
    X server of its own because Tk doesn't expose the one it has.
    """

    def __init__(self, window: tk.Toplevel) -> None:
        """Take a window that exists already. Raises OSError if X or libXext can't do this."""
        self._window = window
        self._x11 = ctypes.CDLL("libX11.so.6")
        self._xext = ctypes.CDLL("libXext.so.6")
        xid, ptr, c_int = ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int
        self._x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self._x11.XOpenDisplay.restype = ptr
        self._x11.XSync.argtypes = [ptr, c_int]
        self._x11.XFree.argtypes = [ptr]
        self._x11.XQueryTree.argtypes = [
            ptr, xid, ctypes.POINTER(xid), ctypes.POINTER(xid),
            ctypes.POINTER(ptr), ctypes.POINTER(ctypes.c_uint),
        ]
        self._xext.XShapeQueryExtension.argtypes = [
            ptr, ctypes.POINTER(c_int), ctypes.POINTER(c_int),
        ]
        self._xext.XShapeCombineRectangles.argtypes = [
            ptr, xid, c_int, c_int, c_int, ptr, c_int, c_int, c_int,
        ]
        self._xext.XShapeCombineMask.argtypes = [
            ptr, xid, c_int, c_int, c_int, xid, c_int,
        ]

        self._display = self._x11.XOpenDisplay(None)
        if not self._display:
            raise OSError("can't open the X display")
        event_base, error_base = c_int(), c_int()
        if not self._xext.XShapeQueryExtension(
            self._display, ctypes.byref(event_base), ctypes.byref(error_base)
        ):
            raise OSError("the X server has no SHAPE extension")

    def set_clickable(self, clickable: bool) -> None:
        """Let the window take pointer input, or let it all pass through."""
        top = self._top_level()
        if clickable:
            # No mask (0) restores the default: the whole window.
            self._xext.XShapeCombineMask(
                self._display, top, _SHAPE_INPUT, 0, 0, 0, _SHAPE_SET
            )
        else:
            # An input region made of zero rectangles.
            self._xext.XShapeCombineRectangles(
                self._display, top, _SHAPE_INPUT, 0, 0, None, 0, _SHAPE_SET, 0
            )
        self._x11.XSync(self._display, 0)

    def set_outline(self, rows: list[tuple[int, int, int, int]]) -> None:
        """Show only these rectangles of the window."""
        self._xext.XShapeCombineRectangles(
            self._display, self._top_level(), _SHAPE_BOUNDING, 0, 0,
            (_Rectangle * len(rows))(*rows), len(rows), _SHAPE_SET, 0,
        )
        self._x11.XSync(self._display, 0)

    def lift(self) -> None:
        """Put the window above all others, without giving it the keyboard."""
        self._window.lift()

    def _top_level(self) -> int:
        """
        Return the ancestor of our window that sits directly on the root window.

        Tk wraps each toplevel in another window, and the outermost one is
        what the window manager and the pointer see.
        """
        window = self._window.winfo_id()
        root, parent = ctypes.c_ulong(), ctypes.c_ulong()
        children, count = ctypes.c_void_p(), ctypes.c_uint()
        while self._x11.XQueryTree(
            self._display, window, ctypes.byref(root), ctypes.byref(parent),
            ctypes.byref(children), ctypes.byref(count),
        ):
            if children:
                self._x11.XFree(children)
            if parent.value in (0, root.value):
                break
            window = parent.value
        return window
