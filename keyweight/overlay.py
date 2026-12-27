"""
Overlay window: a small HUD showing the hold mode and held keys.

It stays above other windows, including fullscreen games, without taking
focus or clicks from them: it has no frame, which on both systems means it is
never given the keyboard, and the pointer goes straight through it to whatever
is underneath (see WindowShape in linux/desktop.py and windows/desktop.py).
"""

import logging
import tkinter as tk
from typing import Callable, Optional

from .backend import desktop
from .keys import keys_label
from .state_machine import AppState, State
from .theme import MEDIUM, Theme
from .widgets import StateMark


def _pill(width: int, height: int) -> list[tuple[int, int, int, int]]:
    """Return a pill of this size as one (x, y, width, height) for each row of pixels."""
    radius = height / 2
    rows = []
    for y in range(height):
        # Measured at the middle of the row. A pixel belongs if half of it does.
        inset = round(radius - (radius ** 2 - (y + 0.5 - radius) ** 2) ** 0.5)
        rows.append((inset, y, width - 2 * inset, 1))
    return rows


class OverlayWindow:
    """
    The HUD window. Shown while a hold is active, hidden when idle.

    In layout mode it is always shown and can be dragged. Everything here runs
    on the GUI thread.
    """

    # Gap to the screen edges when both offsets are 0. Real pixels, like the
    # offsets themselves, because those are saved.
    _MARGIN = 10
    _HEIGHT = 36  # in 1x pixels, see Theme.px()
    _MAX_TEXT = 32
    # How often to go back above windows raised since (ms, only while shown)
    _RAISE_INTERVAL_MS = 500

    def __init__(
        self,
        root: tk.Tk,
        theme: Theme,
        offset_x: int = desktop.OVERLAY_OFFSET[0],
        offset_y: int = desktop.OVERLAY_OFFSET[1],
        on_moved: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        """
        Create the window, hidden.

        Args:
            root: The control panel's Tk root.
            theme: The control panel's colours, fonts and pictures.
            offset_x: Pixels to shift the window left from the bottom-right
                corner of the screen.
            offset_y: Pixels to shift it up from there.
            on_moved: Called with the new offsets after the user drags it.
        """
        self._logger = logging.getLogger(__name__)
        self._offset_x = offset_x
        self._offset_y = offset_y
        self._on_moved = on_moved
        self._state = AppState(state=State.IDLE, held_keys=set())
        self._layout_mode = False
        self._theme = theme
        self._height = theme.px(self._HEIGHT)
        self._width = 1  # set when it is shown
        self._outline_width = 0  # the width the outline was last cut for
        # Pointer position and offsets when the current drag began
        self._drag_start: Optional[tuple[int, int, int, int]] = None
        self._raise_job: Optional[str] = None

        self._window = tk.Toplevel(root)
        self._window.withdraw()
        self._window.title("Keyweight overlay")
        self._window.overrideredirect(True)  # no frame, never focused
        self._window.attributes('-alpha', 0.92)
        self._face = tk.Canvas(
            self._window, height=self._height, highlightthickness=0, borderwidth=0,
            background=theme.colours["bg-elevated"],
        )
        self._face.pack(fill=tk.BOTH, expand=True)
        self._pill_item = self._face.create_image(0, 0, anchor="nw")
        self._mark = StateMark(self._face, theme, 12, (self._HEIGHT - 16) // 2)
        self._text_item = self._face.create_text(
            0, self._height // 2, anchor="w", fill=theme.colours["text-primary"],
            font=theme.font(MEDIUM, 14),
        )

        # The canvas fills the window, so it gets all pointer events. They only
        # arrive in layout mode; otherwise the pointer passes through.
        self._face.bind("<ButtonPress-1>", self._on_drag_start)
        self._face.bind("<B1-Motion>", self._on_drag)
        self._face.bind("<ButtonRelease-1>", self._on_drag_end)

        self._window.update_idletasks()  # creates the system's window
        self._shape: Optional[desktop.WindowShape] = None
        try:
            self._shape = desktop.WindowShape(self._window)
            self._shape.set_clickable(False)
        except (OSError, AttributeError) as e:
            # Without this the overlay would block clicks on what is under it,
            # so then don't keep it on top either (see _keep_on_top).
            self._shape = None
            self._logger.warning(f"Overlay can't be click-through: {e}")

    def show_state(self, app_state: AppState) -> None:
        """Show a new hold state: visible while active, hidden when idle."""
        self._state = app_state
        self._refresh()

    def set_layout_mode(self, enabled: bool) -> None:
        """Show the overlay for dragging, or put it back to click-through."""
        self._layout_mode = enabled
        self._drag_start = None
        if self._shape:
            self._shape.set_clickable(enabled)
        self._face.config(cursor="fleur" if enabled else "")
        self._refresh()

    def _refresh(self) -> None:
        """Update text, face, size and visibility from the current state."""
        active = self._state.state == State.ACTIVE
        if not active and not self._layout_mode:
            self._window.withdraw()
            self._mark.show(None)
            if self._raise_job is not None:
                self._window.after_cancel(self._raise_job)
                self._raise_job = None
            return

        theme = self._theme
        if self._layout_mode:
            text, face = "Drag me", "hud-layout"
        else:
            verb = "Holding" if self._state.mode == "continuous" else "Strobing"
            text, face = f"{verb} {keys_label(self._state.held_keys)}", "hud"
            if len(text) > self._MAX_TEXT:
                text = text[:self._MAX_TEXT - 1].rstrip(" +") + "…"
        # A tag to drag is the accent all over, with dark words on it.
        self._face.itemconfigure(
            self._text_item, fill=theme.colours["on-accent" if self._layout_mode else "text-primary"]
        )
        # Room for the mark on the left; a tag to drag has none.
        before = 18 if self._layout_mode else 36
        self._mark.show(
            None if self._layout_mode else "hold" if self._state.mode == "continuous" else "tap"
        )
        width = round(theme.measure(MEDIUM, 14, text)) + before + 18
        self._width = theme.px(width)
        self._face.itemconfigure(self._pill_item, image=theme.picture(face, width))
        self._face.itemconfigure(self._text_item, text=text)
        self._face.coords(self._text_item, theme.px(before), self._height // 2)
        if self._shape and self._width != self._outline_width:
            self._outline_width = self._width
            self._shape.set_outline(_pill(self._width, self._height))
        self._place()
        self._window.deiconify()
        if self._raise_job is None:
            self._keep_on_top()

    def _place(self) -> None:
        """
        Move the window to its offsets from the bottom-right corner.

        Kept fully on the screen, in case the saved offsets are from a larger
        one. The right edge stays put when the text changes the width.
        """
        max_x = self._window.winfo_screenwidth() - self._width
        max_y = self._window.winfo_screenheight() - self._height
        x = min(max(0, max_x - self._MARGIN - self._offset_x), max_x)
        y = min(max(0, max_y - self._MARGIN - self._offset_y), max_y)
        self._window.geometry(f"{self._width}x{self._height}+{x}+{y}")

    def _keep_on_top(self) -> None:
        """
        Raise the window, and again every _RAISE_INTERVAL_MS while it is shown.

        Raising doesn't change focus. GNOME keeps windows like this one above
        all others by itself, but some X11 window managers let one raised
        later cover it, and nothing tells us when that happens.
        """
        if self._shape is None and not self._layout_mode:
            self._raise_job = None
            return
        (self._shape or self._window).lift()
        self._raise_job = self._window.after(self._RAISE_INTERVAL_MS, self._keep_on_top)

    def _on_drag_start(self, event: tk.Event) -> None:
        """Remember where a drag began."""
        if self._layout_mode:
            # Offsets of where it is drawn, which differ from the saved ones if
            # those are off this screen.
            right = self._window.winfo_x() + self._width
            bottom = self._window.winfo_y() + self._height
            self._drag_start = (
                event.x_root,
                event.y_root,
                self._window.winfo_screenwidth() - right - self._MARGIN,
                self._window.winfo_screenheight() - bottom - self._MARGIN,
            )

    def _on_drag(self, event: tk.Event) -> None:
        """Follow the pointer, stopping at the screen edges."""
        if self._drag_start is None:
            return
        start_x, start_y, offset_x, offset_y = self._drag_start
        # Limit the offsets themselves, not just the drawn position, so what
        # is saved is where the window is seen. -_MARGIN is flush to the edge.
        max_x = self._window.winfo_screenwidth() - self._width - self._MARGIN
        max_y = self._window.winfo_screenheight() - self._height - self._MARGIN
        self._offset_x = min(max(-self._MARGIN, offset_x - (event.x_root - start_x)), max_x)
        self._offset_y = min(max(-self._MARGIN, offset_y - (event.y_root - start_y)), max_y)
        self._place()

    def _on_drag_end(self, _event: tk.Event) -> None:
        """Report the new position so it can be saved."""
        if self._drag_start is not None:
            self._drag_start = None
            if self._on_moved:
                self._on_moved(self._offset_x, self._offset_y)
