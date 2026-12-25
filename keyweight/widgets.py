"""
The controls of the control panel, drawn with theme.py's pictures.

Each one is a small canvas that first paints its own part of the window's
background, so it looks see-through. Everything here runs on the GUI thread,
and nothing runs a timer except for the moment a control is moving.
"""

import tkinter as tk
from typing import Callable, Optional

from .theme import MEDIUM, MONO, Theme

# How long things take to move, and the time between frames (ms).
SLIDE_MS = 300
_FRAME_MS = 16
# Presses of the same key closer together than this are one press repeating (ms).
_KEY_GAP_MS = 300


class Motion:
    """
    Plays one movement at a time on a widget, then stops.

    The timer exists only while something moves, so an idle window uses no CPU.
    """

    def __init__(self, widget: tk.Misc) -> None:
        """Make a player whose timer belongs to widget."""
        self._widget = widget
        self._job: Optional[str] = None

    def play(self, ms: int, draw: Callable[[float], None]) -> None:
        """Call draw(t) with t going from above 0 to 1 over ms, replacing any movement."""
        self.stop()
        steps = max(1, ms // _FRAME_MS)

        def frame(step: int) -> None:
            """Draw one step and book the next."""
            self._job = None if step >= steps else self._widget.after(_FRAME_MS, frame, step + 1)
            draw(step / steps)

        frame(1)

    def stop(self) -> None:
        """Stop where it is."""
        if self._job is not None:
            self._widget.after_cancel(self._job)
            self._job = None


def ease_out(t: float) -> float:
    """Fast, then settling: the template's curve for anything that slides."""
    return 1 - (1 - t) ** 4


class StateMark:
    """
    The mark before the word that says how things are.

    It is one ring, and what is inside it is the state: nothing (ready), a disc
    (hold), half of it filled (tap), or a line across it (bad). So one state
    turns into another instead of being swapped for it. Tk can't draw the steps
    between two states smoothly, so they are pictures too: each pair of states
    has them once, and the way back plays them backwards.
    """

    # Both as in art/build.mjs, which draws them.
    _KINDS = ("ready", "hold", "tap", "bad")
    _STEPS = 16
    # Most of it is over in half of this, since it slows down towards the end.
    _MS = 400

    def __init__(self, canvas: tk.Canvas, theme: Theme, x: float, y: float) -> None:
        """Make a mark 16 pixels across with its corner at (x, y). It is hidden until show()."""
        self._canvas, self._theme = canvas, theme
        self._motion = Motion(canvas)
        self._item = canvas.create_image(theme.px(x), theme.px(y), anchor="nw", state="hidden")
        self._kind: Optional[str] = None
        # Where it is: this many steps from the first state to the second.
        self._pair, self._step = ("ready", "ready"), 0

    def show(self, kind: Optional[str]) -> None:
        """Turn into another state; None hides the mark. What was hidden shows its state at once."""
        if kind == self._kind:
            return
        was, self._kind = self._kind, kind
        self._motion.stop()
        if kind is None:
            self._canvas.itemconfigure(self._item, state="hidden")
            return
        if was is None:
            self._pair = self._pair_with(kind, "ready" if kind != "ready" else "hold")
            self._draw(self._pair.index(kind) * self._STEPS)
            self._canvas.itemconfigure(self._item, state="normal")
            return
        if kind not in self._pair:
            # A third state, perhaps halfway through a change: go on from the nearer end.
            near = self._pair[round(self._step / self._STEPS)]
            self._pair = self._pair_with(kind, near)
            self._step = self._pair.index(near) * self._STEPS
        start, end = self._step, self._pair.index(kind) * self._STEPS
        self._motion.play(self._MS, lambda t: self._draw(round(start + (end - start) * ease_out(t))))

    def _pair_with(self, kind: str, other: str) -> tuple[str, str]:
        """Return two states in the order their pictures have them."""
        first, second = sorted((kind, other), key=self._KINDS.index)
        return first, second

    def _draw(self, step: int) -> None:
        """Show one step of the current pair."""
        self._step = step
        first, second = self._pair
        self._canvas.itemconfigure(
            self._item, image=self._theme.picture(f"state-{first}-{second}-{step}")
        )


class Control(tk.Canvas):
    """
    A canvas at (x, y) in the window showing the background behind it.

    It is `pad` pixels larger than the control on every side, for shadows and
    the focus ring. Positions inside it, and in at(), are 1x pixels measured
    from the control's own corner.
    """

    def __init__(self, master: tk.Misc, theme: Theme, width: float, height: float,
                 pad: int = 8, focusable: bool = True) -> None:
        """Create it, not yet placed. See place_at()."""
        self.theme = theme
        self.pad = pad
        self.width, self.height = width, height
        super().__init__(
            master, width=theme.px(width + 2 * pad), height=theme.px(height + 2 * pad),
            highlightthickness=0, borderwidth=0, background=theme.colours["bg-surface"],
            takefocus=focusable,
        )
        self._sky = self.create_image(0, 0, image=theme.sky, anchor="nw")
        self.bind("<FocusIn>", lambda _e: self.redraw())
        self.bind("<FocusOut>", lambda _e: self.redraw())

    def place_at(self, x: float, y: float) -> None:
        """Put the control's corner at (x, y) in the window."""
        x, y = self.theme.px(x - self.pad), self.theme.px(y - self.pad)
        self.place(x=x, y=y)
        self.coords(self._sky, -x, -y)

    def resize(self, width: float) -> None:
        """Change how wide the control is."""
        self.width = width
        self.configure(width=self.theme.px(width + 2 * self.pad))

    def at(self, x: float, y: float) -> tuple[int, int]:
        """Turn a position on the control into canvas coordinates."""
        return self.theme.px(x + self.pad), self.theme.px(y + self.pad)

    def put(self, name: str, x: float = 0, y: float = 0, width: Optional[float] = None) -> int:
        """Draw a picture with the control in it at (x, y). Returns the canvas item."""
        margin = self.theme.margin(name)
        return self.create_image(
            *self.at(x - margin, y - margin), image=self.theme.picture(name, width),
            anchor="nw", tags="drawn",
        )

    def write(self, text: str, x: float, y: float, colour: str, size: int = 13,
              anchor: str = "center") -> int:
        """Write text at (x, y) in a named colour. Returns the canvas item."""
        return self.create_text(
            *self.at(x, y), text=text, anchor=anchor, tags="drawn",
            font=self.theme.font(MEDIUM, size), fill=self.theme.colours[colour],
        )

    def has_focus(self) -> bool:
        """Whether the keyboard is on this control. A click never puts it there."""
        return self.focus_displayof() is self

    def redraw(self) -> None:
        """Draw everything again for the current state."""
        self.delete("drawn")
        self.draw()

    def draw(self) -> None:
        """Draw the control's current state. Each control has its own."""
        raise NotImplementedError


class Button(Control):
    """A button. "ghost" ones have no face until the pointer is over them."""

    def __init__(self, master: tk.Misc, theme: Theme, text: str,
                 command: Callable[[], None], ghost: bool = False) -> None:
        """Create a button as wide as its text; command runs when it is pressed."""
        self._text = text
        self._command = command
        self._ghost = ghost
        self._on = False
        self._over = False
        self._down = False
        self._last_key = -_KEY_GAP_MS
        super().__init__(master, theme, self._width_for(theme, text), 28)
        self.configure(cursor="hand2")
        self.bind("<Enter>", lambda _e: self._pointer(over=True))
        self.bind("<Leave>", lambda _e: self._pointer(over=False))
        self.bind("<ButtonPress-1>", lambda _e: self._pointer(down=True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<KeyPress-space>", self._on_key)
        self.bind("<KeyPress-Return>", self._on_key)
        self.redraw()

    @staticmethod
    def _width_for(theme: Theme, text: str) -> int:
        """Return the width that fits text."""
        return round(theme.measure(MEDIUM, 12, text)) + 24

    def set(self, text: str, on: bool = False) -> None:
        """Change the text; `on` marks something the button has started."""
        self._text, self._on = text, on
        self.resize(self._width_for(self.theme, text))
        self.redraw()

    def invoke(self) -> None:
        """Do what a press does."""
        self._command()

    def _pointer(self, over: Optional[bool] = None, down: Optional[bool] = None) -> None:
        """Remember where the pointer is and whether it is pressing."""
        self._over = self._over if over is None else over
        self._down = self._down if down is None else down
        self.redraw()

    def _on_release(self, _event: tk.Event) -> None:
        """Press the button, unless the pointer was moved off it first."""
        pressed = self._down and self._over
        self._pointer(down=False)
        if pressed:
            self.invoke()

    def _on_key(self, event: tk.Event) -> None:
        """
        Press the button with Space or Enter, once per press.

        A key that repeats arrives as many presses, and this is the program
        that keeps keys down: a held or strobed Space would press the button
        over and over.
        """
        if event.time - self._last_key >= _KEY_GAP_MS:
            self.invoke()
        self._last_key = event.time

    def draw(self) -> None:
        """Draw the face for the pointer's state, the text, and the focus ring."""
        state = "-down" if self._down and self._over else "-hover" if self._over else ""
        if not self._ghost:
            self.put(("button-on" if self._on else "button") + state, width=self.width)
        elif state:
            self.put("ghost" + state, width=self.width)
        colour = "accent-light" if self._on else "text-secondary" if self._ghost and not state else "text-primary"
        self.write(self._text, self.width / 2, 14, colour, 12)
        if self.has_focus():
            self.put("ring", width=self.width)


class Segmented(Control):
    """A few exclusive choices in one well, with a raised key on the chosen one."""

    def __init__(self, master: tk.Misc, theme: Theme, options: list[tuple[str, str]],
                 variable: tk.StringVar, command: Callable[[], None]) -> None:
        """
        Args:
            options: The choices, as (value, text).
            variable: Holds the chosen value. Setting it moves the key too.
            command: Runs after the user chooses, not when the variable is set.
        """
        self._choices = options
        self._variable = variable
        self._command = command
        self._spans: list[tuple[int, int]] = []  # (left edge, width) of each choice
        x = 3
        for _value, text in options:
            width = round(theme.measure(MEDIUM, 13, text)) + 24
            self._spans.append((x, width))
            x += width + 2
        self._key_at = self._spans[self._index()]  # where the key is drawn now
        super().__init__(master, theme, x + 1, 34)
        self._motion = Motion(self)
        self.configure(cursor="hand2")
        self.bind("<ButtonPress-1>", self._on_click)
        self.bind("<KeyPress-Left>", lambda _e: self._choose(self._index() - 1))
        self.bind("<KeyPress-Right>", lambda _e: self._choose(self._index() + 1))
        variable.trace_add("write", self._slide)
        self.redraw()

    def _index(self) -> int:
        """Return which choice the variable holds."""
        return [value for value, _text in self._choices].index(self._variable.get())

    def _on_click(self, event: tk.Event) -> None:
        """Choose what was clicked."""
        x = event.x / self.theme.scale - self.pad
        for i, (left, width) in enumerate(self._spans):
            if left <= x < left + width:
                self._choose(i)

    def _choose(self, index: int) -> None:
        """Choose option number index, if there is one and it isn't chosen already."""
        if 0 <= index < len(self._choices) and index != self._index():
            self._variable.set(self._choices[index][0])
            self._command()

    def _slide(self, *_args: str) -> None:
        """Slide the key from where it is to the chosen option."""
        start, end = self._key_at, self._spans[self._index()]

        def draw(t: float) -> None:
            """Draw the key part of the way there."""
            k = ease_out(t)
            self._key_at = tuple(round(a + (b - a) * k) for a, b in zip(start, end))
            self.redraw()

        self._motion.play(SLIDE_MS, draw)

    def draw(self) -> None:
        """Draw the well, the key where it is now, the texts and the focus ring."""
        self.put("seg", width=self.width)
        self.put("key", self._key_at[0], 3, self._key_at[1])
        for i, ((left, width), (_value, text)) in enumerate(zip(self._spans, self._choices)):
            chosen = i == self._index()
            self.write(text, left + width / 2, 17, "text-primary" if chosen else "text-secondary")
        if self.has_focus():
            self.put("ring-seg", width=self.width)


class Slider(Control):
    """A slider for a whole number. Values off its ends show at the end."""

    _THUMB = 18

    def __init__(self, master: tk.Misc, theme: Theme, width: float, low: int, high: int,
                 step: int, command: Callable[[int], None]) -> None:
        """Create a slider from low to high; command gets each new value the user picks."""
        self._low, self._high, self._step = low, high, step
        self._command = command
        self._value = low
        self._enabled = True
        super().__init__(master, theme, width, self._THUMB)
        self.bind("<ButtonPress-1>", self._on_pointer)
        self.bind("<B1-Motion>", self._on_pointer)
        self.bind("<KeyPress-Left>", lambda _e: self._pick(self._value - step))
        self.bind("<KeyPress-Right>", lambda _e: self._pick(self._value + step))
        self.bind("<KeyPress-Home>", lambda _e: self._pick(low))
        self.bind("<KeyPress-End>", lambda _e: self._pick(high))
        self.redraw()

    def set(self, value: int) -> None:
        """Show a value, without running the command."""
        self._value = value
        self.redraw()

    def set_enabled(self, enabled: bool) -> None:
        """Let it be used, or grey it out and skip it with Tab."""
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "", takefocus=enabled)
        self.redraw()

    def _on_pointer(self, event: tk.Event) -> None:
        """Follow the pointer."""
        share = (event.x / self.theme.scale - self.pad - self._THUMB / 2) / (self.width - self._THUMB)
        self._pick(self._low + round(share * (self._high - self._low) / self._step) * self._step)

    def _pick(self, value: int) -> None:
        """Take a value from the user, kept between the ends."""
        value = min(max(value, self._low), self._high)
        if self._enabled and value != self._value:
            self.set(value)
            self._command(value)

    def draw(self) -> None:
        """Draw the track, the part of it that is filled, and the thumb."""
        off = "" if self._enabled else "-off"
        share = min(max((self._value - self._low) / (self._high - self._low), 0), 1)
        x = share * (self.width - self._THUMB)
        self.put("track" + off, 0, 6, self.width)
        self.put("fill" + off, 0, 6, max(10, x + self._THUMB / 2))
        self.put("thumb" + off, x, 0)
        if self.has_focus():
            self.put("ring-thumb", x, 0)


class NumberEntry(Control):
    """A box to type a whole number above zero in."""

    def __init__(self, master: tk.Misc, theme: Theme, width: float, variable: tk.StringVar) -> None:
        """Create the box around a plain Tk entry that edits variable."""
        super().__init__(master, theme, width, 28, focusable=False)
        colours = theme.colours
        self._variable = variable
        self._good = variable.get()  # the last usable number, to go back to
        self._enabled = True
        self.entry = tk.Entry(
            self, textvariable=variable, justify="right", relief="flat", borderwidth=0,
            highlightthickness=0, font=theme.font(MONO, 13), cursor="xterm",
            background=colours["bg-sunken"], foreground=colours["text-primary"],
            insertbackground=colours["accent-light"], insertwidth=theme.px(1),
            selectbackground=colours["accent"], selectforeground=colours["bg-sunken"],
            disabledbackground=colours["bg-surface"], disabledforeground=colours["text-faint"],
        )
        self.entry.place(x=self.at(8, 0)[0], y=self.at(0, 5)[1], width=theme.px(width - 16), height=theme.px(18))
        self.entry.bind("<FocusIn>", lambda _e: self.redraw())
        self.entry.bind("<FocusOut>", self._on_leave)
        # Enter means "done": hand the keyboard back, so nothing typed later lands here.
        self.entry.bind("<Return>", lambda _e: self.winfo_toplevel().focus_set())
        variable.trace_add("write", self._on_write)
        self.redraw()

    def value(self) -> Optional[int]:
        """Return the number in the box, or None while it isn't usable."""
        text = self._variable.get().strip()
        # Six digits is over a quarter of an hour, and keeps int() off absurdly long input.
        if not (text.isascii() and text.isdecimal() and len(text) <= 6):
            return None
        return int(text) or None

    def set_enabled(self, enabled: bool) -> None:
        """Let it be typed in, or grey it out."""
        self._enabled = enabled
        self.entry.configure(state="normal" if enabled else "disabled", cursor="xterm" if enabled else "")
        self.redraw()

    def _on_write(self, *_args: str) -> None:
        """Remember the number whenever it is usable."""
        if self.value() is not None:
            self._good = self._variable.get().strip()

    def _on_leave(self, _event: tk.Event) -> None:
        """Put the last usable number back, so the box never shows one that isn't used."""
        if self._variable.get() != self._good:
            self._variable.set(self._good)
        self.redraw()

    def draw(self) -> None:
        """Draw the box for its state."""
        focused = self.entry is self.focus_displayof()
        self.put("entry-off" if not self._enabled else "entry-focus" if focused else "entry", width=self.width)


class LogView(tk.Frame):
    """Lines of text with a time in front, and a slim scroll bar when they don't fit."""

    # Keep the last 500 lines, so a long session doesn't grow forever.
    _MAX_LINES = 500

    def __init__(self, master: tk.Misc, theme: Theme) -> None:
        """Create it empty."""
        colours = theme.colours
        super().__init__(master, background=colours["bg-sunken"])
        self.text = tk.Text(
            self, wrap="word", state="disabled", relief="flat", borderwidth=0, highlightthickness=0,
            width=1, height=1, padx=0, pady=0, font=theme.font(MONO, 12), cursor="arrow",
            spacing1=theme.px(2), spacing3=theme.px(2), takefocus=False,
            background=colours["bg-sunken"], foreground=colours["text-secondary"],
            selectbackground=colours["bg-overlay"], selectforeground=colours["text-primary"],
            inactiveselectbackground=colours["bg-overlay"], yscrollcommand=self._on_scroll,
        )
        self.text.pack(side="left", fill="both", expand=True)
        # Wrapped lines start under the message, not under the time.
        self.text.tag_configure("line", lmargin2=theme.font(MONO, 12).measure("00:00:00  "))
        self.text.tag_configure("time", foreground=colours["text-muted"])
        self._rail = tk.Frame(self, width=theme.px(5), background=colours["bg-sunken"], cursor="arrow")
        self._rail.pack(side="right", fill="y", padx=(theme.px(6), 0))
        self._thumb = tk.Frame(self._rail, background=colours["bg-overlay"])
        self._grab = 0  # where on the thumb it was grabbed
        self._thumb.bind("<ButtonPress-1>", lambda e: setattr(self, "_grab", e.y))
        self._thumb.bind("<B1-Motion>", self._on_drag)

    def _on_scroll(self, first: str, last: str) -> None:
        """Show which part is in view; hide the bar when everything is."""
        top, bottom = float(first), float(last)
        if bottom - top >= 1:
            self._thumb.place_forget()
        else:
            self._thumb.place(relx=0, relwidth=1, rely=top, relheight=max(bottom - top, 0.12))

    def _on_drag(self, event: tk.Event) -> None:
        """Scroll with the thumb."""
        y = event.y_root - self._rail.winfo_rooty() - self._grab
        self.text.yview_moveto(y / max(1, self._rail.winfo_height()))

    def append(self, time: str, message: str) -> None:
        """Add a line, following the end unless the user scrolled up to read."""
        at_end = self.text.yview()[1] >= 1
        self.text.configure(state="normal")
        # The line break goes in front, or an empty line would sit at the end.
        start = "\n" if self.text.get("1.0", "1.1").strip() else ""
        self.text.insert("end", start + time, ("line", "time"), f"  {message}", "line")
        self.text.delete("1.0", f"end - {self._MAX_LINES} lines")
        self.text.configure(state="disabled")
        if at_end:
            self.text.see("end")

    def clear(self) -> None:
        """Remove every line."""
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
