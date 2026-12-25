"""
Main GUI control panel for the key-holding automation tool.

One small window: the settings on the left, what is held on the right under
the night sky, and the event log below it. It owns the program's only Tk
interpreter; the overlay is a second window of it. How things look is in
theme.py and widgets.py.
"""

import datetime
import logging
import os
import queue
import tkinter as tk
from typing import Callable, Optional, Union

from .backend import desktop
from .keys import key_label, sort_keys
from .state_machine import AppState, State
from .theme import ASSETS, DISPLAY, ENGRAVED, MEDIUM, TEXT, Theme
from .widgets import Button, LogView, Motion, NumberEntry, Segmented, Slider

# The slider's ends (ms). Any other delay can still be typed.
_DELAY_LOW, _DELAY_HIGH = 10, 500

# How the kept-down keys come in: the weights land, then the stars light up.
_DROP_FRAMES = 5
_DROP_MS = 190
_LIGHT_FRAMES = 4
_LIGHT_MS = 420


class ControlPanel:
    """
    Main GUI control panel with mode selection, strobe delay, and log.

    Other threads reach it only through call_soon() and the methods built on
    it (log, show_keyboard_count, request_shutdown). Those never wait: the hook
    thread uses them while it holds every keyboard, and calling Tk directly
    from there blocks until the GUI thread is free, or forever if the GUI
    thread is waiting for a lock the hook thread has.
    """

    def __init__(self) -> None:
        """Create the window. run() then shows it until it is closed."""
        self._calls: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._mode_change_callback: Optional[Callable[[str], None]] = None
        self._delay_change_callback: Optional[Callable[[int], None]] = None
        self._capture_callback: Optional[Callable[[bool], None]] = None
        self._layout_callback: Optional[Callable[[bool], None]] = None

        self._app_state = AppState(state=State.IDLE, held_keys=set())
        self._trigger_key: str = "`"
        self._capturing: bool = False
        self._editing_layout: bool = False
        # None until the hook has looked for keyboards the first time.
        self._keyboard_count: Optional[int] = None
        # Set when the program can't work at all: a title and what to do.
        self._problem: Optional[tuple[str, str]] = None

        self._logger = logging.getLogger(__name__)

        # className names the window for the desktop (its WM_CLASS).
        self._root: Optional[tk.Tk] = tk.Tk(className="Keyweight")
        self._root.withdraw()  # until it is complete, so it never shows half-drawn
        self._root.title("Keyweight")
        self._theme = Theme(self._root)
        self._icons = [
            tk.PhotoImage(master=self._root, file=os.path.join(ASSETS, f"icon-{size}.png"))
            for size in (256, 48)
        ]
        self._root.iconphoto(True, *self._icons)
        self._waker = desktop.GuiWaker(self._root, self._run_calls)

        self._create_widgets()
        self._show_trigger()
        self._show_state()

        self._root.bind("<ButtonPress-1>", self._on_click)
        desktop.style_frame(self._root, self._theme.colours["bg-surface"])
        self._root.deiconify()
        self.log("Keyweight started")

    def _create_widgets(self) -> None:
        """Create the background, the settings column, the top bar and the log."""
        theme, px, layout = self._theme, self._theme.px, self._theme.layout
        width, height, side = layout["width"], layout["height"], layout["side"]
        left, right = 20, side - 20  # the settings column's inside

        self._canvas = canvas = tk.Canvas(
            self._root, width=px(width), height=px(height), highlightthickness=0,
            borderwidth=0, background=theme.colours["bg-surface"],
        )
        canvas.pack()
        self._root.resizable(False, False)
        canvas.create_image(0, 0, image=theme.sky, anchor="nw")
        self._weight_motion = Motion(canvas)
        self._light_motion = Motion(canvas)
        self._light = 0  # how far the stars are lit, 0 to _LIGHT_FRAMES
        self._lit_mode = "continuous"  # whose stars those are
        lit_x, lit_y, _width, _height = layout["lit"]
        self._lit_item = canvas.create_image(px(lit_x), px(lit_y), anchor="nw")

        canvas.create_image(px(left - 1), px(18), image=theme.picture("mark"), anchor="nw")
        self._write("Keyweight", left + 36, 32, "text-primary", DISPLAY, 18)

        self._write("Trigger", left, 96, "text-primary")
        self._capture_button = Button(canvas, theme, "Change", self._toggle_capture)

        self._mode_var = tk.StringVar(canvas, "continuous")
        self._write("Mode", left, 159, "text-primary")
        self._mode_seg = Segmented(
            canvas, theme, [("continuous", "Continuous"), ("strobe", "Strobe")],
            self._mode_var, self._on_mode_changed,
        )
        self._mode_seg.place_at(right - self._mode_seg.width, 142)

        self._delay_var = tk.StringVar(canvas, "50")
        self._delay_texts = [
            self._write("Strobe delay", left, 206, "text-muted"),
            self._write("ms", right, 206, "text-muted", anchor="e"),
        ]
        self._delay_entry = NumberEntry(canvas, theme, 58, self._delay_var)
        self._delay_entry.place_at(right - 82, 192)
        self._delay_slider = Slider(
            canvas, theme, right - left, _DELAY_LOW, _DELAY_HIGH, 5,
            lambda delay: self._delay_var.set(str(delay)),
        )
        self._delay_slider.place_at(left, 228)
        self._delay_slider.set(50)
        self._delay_var.trace_add("write", self._on_delay_changed)
        self._enable_delay()

        self._write("Overlay", left, 294, "text-primary")
        self._layout_button = Button(canvas, theme, "Edit layout", self._toggle_layout)
        self._place_layout_button()
        self._layout_text = canvas.create_text(
            px(left), px(320), anchor="nw", width=px(right - left),
            font=theme.font(TEXT, 12), fill=theme.colours["text-muted"],
        )
        self._show_layout()

        exit_button = Button(canvas, theme, "Exit", self.shutdown, ghost=True)
        exit_button.place_at(width - 82 - exit_button.width, 12)
        q_width = self._kbd("Q", width - 20, 26)
        self._kbd("Esc", width - 24 - q_width, 26)

        self._write("Event log", side + 20, 332, "text-primary")
        clear_button = Button(canvas, theme, "Clear", self._clear_log, ghost=True)
        clear_button.place_at(width - 20 - clear_button.width, 318)
        x, y, w, h = layout["well"]
        self._log = LogView(canvas, theme)
        self._log.place(x=px(x + 12), y=px(y + 8), width=px(w - 20), height=px(h - 16))

        # Tab goes in the order they are read, not the order they were made.
        order = [self._capture_button, self._mode_seg, self._delay_entry, self._delay_slider,
                 self._layout_button, exit_button, clear_button]
        for control in order:
            tk.Misc.tkraise(control)

    def _on_click(self, event: tk.Event) -> None:
        """
        Take the keyboard off the delay box when anything else is clicked.

        Otherwise the keys tried out next would be typed into it. The log keeps
        it, or a selection there couldn't be copied with Ctrl+C.
        """
        typing = isinstance(event.widget, (tk.Entry, tk.Text))
        (event.widget if typing else self._root).focus_set()

    def _write(self, text: str, x: float, y: float, colour: str, face: str = MEDIUM,
               size: int = 13, anchor: str = "w", tag: Union[str, tuple] = "") -> int:
        """Write text on the background, y being its middle. Returns the canvas item."""
        return self._canvas.create_text(
            self._theme.px(x), self._theme.px(y), text=text, anchor=anchor, tags=tag,
            font=self._theme.font(face, size), fill=self._theme.colours[colour],
        )

    def _chip(self, text: str, x: float, y: float, tag: str, waiting: bool = False) -> float:
        """Draw a small keycap with its middle left at (x, y). Returns its width."""
        theme = self._theme
        size = 12 if len(text) > 1 else 14
        width = max(28, round(theme.measure(MEDIUM, size, text)) + 16)
        name = "chip-wait" if waiting else "chip"
        margin = theme.margin(name)
        self._canvas.create_image(
            theme.px(x - margin), theme.px(y - 14 - margin), anchor="nw", tags=tag,
            image=theme.picture(name, width),
        )
        self._write(text, x + width / 2, y, "accent-light", MEDIUM, size, "center", tag)
        return width

    def _kbd(self, text: str, right: float, y: float) -> float:
        """Draw a key of a shortcut, quieter than _chip(), ending at right. Returns its width."""
        theme = self._theme
        width, margin = round(theme.measure(MEDIUM, 11, text)) + 12, theme.margin("kbd")
        self._canvas.create_image(
            theme.px(right - width - margin), theme.px(y - 10 - margin), anchor="nw",
            image=theme.picture("kbd", width),
        )
        self._write(text, right - width / 2, y, "text-secondary", MEDIUM, 11, "center")
        return width

    def _flow(self, parts: list[Union[str, list[str]]], x: float, y: float, colour: str,
              face: str, size: int, tag: str, width: float) -> None:
        """
        Write a sentence with keycaps in it from (x, y), wrapping to width.

        y is the middle of the first line. A keycap is given as a one-item
        list: ["Tap", ["`"], "to hold"].
        """
        theme = self._theme
        space = theme.measure(face, size, " ")
        # Words one by one, so that a line can break between any two.
        words = [w for part in parts for w in ([part] if isinstance(part, list) else part.split())]

        def width_of(word: Union[str, list[str]]) -> float:
            """Return how wide a word or a keycap will be."""
            if isinstance(word, list):
                chip = 12 if len(word[0]) > 1 else 14
                return max(28, round(theme.measure(MEDIUM, chip, word[0])) + 16) + 4
            return theme.measure(face, size, word)

        at = x
        for word in words:
            wide = width_of(word)
            if at > x and at + wide > x + width:
                at, y = x, y + size * 1.75
            if isinstance(word, list):
                self._chip(word[0], at + 2, y, tag)
            else:
                self._write(word, at, y, colour, face, size, tag=tag)
            at += wide + space

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _on_mode_changed(self) -> None:
        """Handle the user choosing a mode."""
        mode = self._mode_var.get()
        self._enable_delay()
        # A hold keeps the mode it started with (see StateMachine.set_mode).
        later = " from the next hold on" if self._app_state.state == State.ACTIVE else ""
        self.log(f"Mode: {mode}{later}")
        if self._mode_change_callback:
            self._mode_change_callback(mode)

    def _enable_delay(self) -> None:
        """Let the strobe delay be changed only in the mode that has one."""
        strobe = self._mode_var.get() == "strobe"
        self._delay_entry.set_enabled(strobe)
        self._delay_slider.set_enabled(strobe)
        for item, colour in zip(self._delay_texts, ("text-primary", "text-secondary")):
            self._canvas.itemconfigure(
                item, fill=self._theme.colours[colour if strobe else "text-muted"]
            )

    def _on_delay_changed(self, *_args: str) -> None:
        """Pass a usable strobe delay on as it is typed; ignore anything else."""
        delay = self._delay_entry.value()
        if delay is None:
            return  # half-typed or empty: keep the last good value
        self._delay_slider.set(delay)
        if self._delay_change_callback:
            self._delay_change_callback(delay)

    def _toggle_capture(self) -> None:
        """Handle the Change/Cancel button: start or stop waiting for a key."""
        self._capturing = not self._capturing
        self._show_trigger()
        if self._capture_callback:
            self._capture_callback(self._capturing)

    def _show_trigger(self) -> None:
        """Update the trigger row for the current key and capture state."""
        self._capture_button.set("Cancel" if self._capturing else "Change", on=self._capturing)
        right = self._theme.layout["side"] - 20 - self._capture_button.width
        self._capture_button.place_at(right, 82)
        self._canvas.delete("trigger")
        text = "Press a key" if self._capturing else key_label(self._trigger_key)
        # Drawn twice: a canvas has no way to say "ends at x", and the first says how wide it is.
        width = self._chip(text, 0, 96, "trigger", self._capturing)
        self._canvas.move("trigger", self._theme.px(right - 8 - width), 0)

    def _toggle_layout(self) -> None:
        """Handle the Edit layout/Done button: let the overlay be dragged or not."""
        self._editing_layout = not self._editing_layout
        self._layout_button.set("Done" if self._editing_layout else "Edit layout", on=self._editing_layout)
        self._place_layout_button()
        self._show_layout()
        if self._layout_callback:
            self._layout_callback(self._editing_layout)

    def _place_layout_button(self) -> None:
        """Keep the button's right edge where it is when its text changes."""
        self._layout_button.place_at(self._theme.layout["side"] - 20 - self._layout_button.width, 280)

    def _show_layout(self) -> None:
        """Say what the overlay is, or how to move it."""
        self._canvas.itemconfigure(self._layout_text, text=(
            "Drag the tag where you want it, then press Done."
            if self._editing_layout else
            "A small tag over your game while keys are held. Clicks go straight through it."
        ))

    def _clear_log(self) -> None:
        """Clear the log panel."""
        self._log.clear()

    # ------------------------------------------------------------------
    # What is held
    # ------------------------------------------------------------------

    def show_state(self, app_state: AppState) -> None:
        """Show the hold state and held keys. GUI thread only."""
        was = self._app_state.state
        self._app_state = app_state
        self._show_state()
        if app_state.state != was:
            self._light_stars(app_state)

    def show_problem(self, title: str, advice: str) -> None:
        """Say why nothing can work, in place of the hold state. GUI thread only."""
        self._problem = (title, advice)
        self._show_state()

    def show_keyboard_count(self, count: int) -> None:
        """Show whether any keyboard is being handled. Any thread may call this."""
        def update() -> None:
            """Apply the new count; explain what to check when it is zero."""
            self._keyboard_count = count
            if self._app_state.state != State.ACTIVE:  # a hold shows the same either way
                self._show_state()
            if count == 0:
                self.log(f"No keyboard in use, so holds won't work. {desktop.NO_KEYBOARD}")
        self.call_soon(update)

    def _show_state(self) -> None:
        """Update the badge and the open sky from the hold state and keyboard count."""
        self._canvas.delete("stage")
        self._weight_motion.stop()
        x, state = self._theme.layout["side"] + 28, self._app_state
        if self._problem:
            self._badge("bad", "Not working")
            self._message(x, *self._problem)
        elif state.state == State.ACTIVE:
            strobe, tags = state.mode == "strobe", ("stage", "held")
            self._badge("on", "Strobing" if strobe else "Holding")
            self._write(f"Tapping every {state.delay_ms} ms" if strobe else "Held down",
                        x, 92, "text-primary", DISPLAY, 22, tag=tags)
            bottom = self._draw_caps(sort_keys(state.held_keys), x, 118)
            again = "Press it again" if len(state.held_keys) == 1 else "Press any of them again"
            self._write(f"{again} to let go.", x, bottom + 26, "text-secondary", TEXT, 14, tag=tags)
            # In the middle of the open sky, whether there are one or two rows.
            layout = self._theme.layout
            down = (layout["top"] + layout["log"]) / 2 - (92 + bottom + 26) / 2
            self._canvas.move("held", 0, self._theme.px(down))
        elif self._keyboard_count == 0:
            self._badge("bad", "No keyboard")
            self._message(x, "No keyboard to use", desktop.NO_KEYBOARD)
        else:
            self._badge("ready", "Ready" if self._keyboard_count else "Starting")
            self._write("Nothing held", x, 146, "text-primary", DISPLAY, 22, tag="stage")
            self._flow(["Hold any keys, tap", [key_label(self._trigger_key)], "and let go. "
                        "They stay down until you press one of them again."],
                       x, 184, "text-secondary", TEXT, 14, "stage", width=280)

    def _badge(self, kind: str, text: str) -> None:
        """Show the state in one word, in the top bar."""
        theme, name = self._theme, f"badge-{kind}"
        x, y, margin = theme.layout["side"] + 20, 15, theme.margin(name)
        width = round(theme.measure(MEDIUM, 12, text)) + 29
        self._canvas.create_image(
            theme.px(x - margin), theme.px(y - margin), anchor="nw", tags="stage",
            image=theme.picture(name, width),
        )
        colour = {"ready": "text-secondary", "on": "accent-light", "bad": "color-danger-text"}[kind]
        self._write(text, x + 20, y + 11, colour, MEDIUM, 12, tag="stage")

    def _message(self, x: float, title: str, advice: str) -> None:
        """Write a title and what to do about it on the open sky."""
        self._write(title, x, 140, "text-primary", DISPLAY, 22, tag="stage")
        self._flow([advice], x, 172, "text-secondary", TEXT, 14, "stage", width=280)

    def _draw_caps(self, names: list[str], x: float, y: float) -> float:
        """
        Draw the held keys from (x, y), each with a weight that drops onto it.

        A short name is engraved on the weight; a long one is written beside
        it. Two rows fit, and then the rest are only counted. Returns the
        bottom of the last row.
        """
        theme, canvas, px = self._theme, self._canvas, self._theme.px
        cap, gap, limit = 64, 10, theme.layout["width"] - 20
        tags = ("stage", "held")
        margin, weight_margin = theme.margin("cap"), theme.margin("weight-0")
        engraved = theme.colours["bg-sunken"]
        weights: list[int] = []
        at, rows = x, 1
        for i, name in enumerate(names):
            text = key_label(name)
            short = len(text) <= 3
            width = cap if short else 74 + round(theme.measure(MEDIUM, 14, text))
            rest = len(names) - i
            # The last row keeps room to say how many more there are.
            if at + width > limit - (40 if rows == 2 and rest > 1 else 0):
                if rows == 2:
                    self._write(f"+{rest}", at + 4, y + cap / 2, "text-primary", MEDIUM, 16, tag=tags)
                    break
                at, y, rows = x, y + cap + gap, 2
            canvas.create_image(px(at - margin), px(y - margin), anchor="nw", tags=tags,
                                image=theme.picture("cap", width))
            weights.append(canvas.create_image(
                px(at + 7 - weight_margin), px(y + 8 - weight_margin), anchor="nw", tags=tags,
            ))
            if short:
                size = {1: 22, 2: 18, 3: 15}[len(text)]
                canvas.create_text(px(at + 32), px(y + 37), text=text, fill=engraved,
                                   font=theme.font(ENGRAVED, size), tags=(*tags, "engraved"))
            else:
                self._write(text, at + 64, y + cap / 2, "text-primary", MEDIUM, 14, tag=tags)
            at += width + gap
        canvas.itemconfigure("engraved", state="hidden")  # until the weights are down

        def drop(t: float) -> None:
            """Show the weights part of the way down."""
            frame = min(_DROP_FRAMES - 1, int(t * _DROP_FRAMES))
            for item in weights:
                canvas.itemconfigure(item, image=theme.picture(f"weight-{frame}"))
            if t >= 1:
                canvas.itemconfigure("engraved", state="normal")

        self._weight_motion.play(_DROP_MS, drop)
        return y + cap

    def _light_stars(self, app_state: AppState) -> None:
        """
        Light the program's own functions that a hold runs through, or let them go dark.

        The stars are this program's functions. Continuous and strobe end in
        different ones, so each mode has its own picture.
        """
        start, end = self._light, _LIGHT_FRAMES if app_state.state == State.ACTIVE else 0
        if end:  # going dark, the ones that were lit fade, whatever the mode is now
            self._lit_mode = app_state.mode

        def draw(t: float) -> None:
            """Show it part of the way there."""
            level = round(start + (end - start) * t)
            if level != self._light:
                self._light = level
                self._canvas.itemconfigure(
                    self._lit_item,
                    image=self._theme.picture(f"lit-{self._lit_mode}-{level}") if level else "",
                )

        self._light_motion.play(_LIGHT_MS, draw)

    # ------------------------------------------------------------------
    # Other threads, and the log
    # ------------------------------------------------------------------

    def call_soon(self, func: Callable[[], None]) -> None:
        """Run func on the GUI thread soon. Any thread may call this; never waits."""
        self._calls.put(func)
        self._waker.wake()

    def close_on_signals(self) -> None:
        """Close cleanly when the system asks the program to stop."""
        self._waker.close_on_signals(self.request_shutdown)

    def _run_calls(self) -> None:
        """Run everything queued by call_soon()."""
        while self._root is not None:
            try:
                func = self._calls.get_nowait()
            except queue.Empty:
                return
            try:
                func()
            except Exception:
                self._logger.exception("GUI update failed")

    def log(self, message: str) -> None:
        """
        Append a timestamped message to the log panel.

        Any thread may call this; it never waits for the GUI.
        """
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.call_soon(lambda: self._log.append(timestamp, message))

    def set_trigger_key(self, key_name: str) -> None:
        """Show key_name as the trigger key, ending a capture. GUI thread only."""
        self._trigger_key = key_name
        self._capturing = False
        self._show_trigger()
        self._show_state()  # it says which key to tap

    def cancel_capture(self) -> None:
        """Stop waiting for a key and show the old trigger again. GUI thread only."""
        self._capturing = False
        self._show_trigger()

    def set_capture_callback(self, callback: Callable[[bool], None]) -> None:
        """Set what runs when Change (True) or Cancel (False) is pressed."""
        self._capture_callback = callback

    def set_layout_callback(self, callback: Callable[[bool], None]) -> None:
        """Set what runs when Edit layout (True) or Done (False) is pressed."""
        self._layout_callback = callback

    def set_delay_change_callback(self, callback: Callable[[int], None]) -> None:
        """Set what runs with the new strobe delay in ms when it changes."""
        self._delay_change_callback = callback

    def get_root(self) -> tk.Tk:
        """Return the Tk root, for windows that share this interpreter."""
        return self._root

    def get_theme(self) -> Theme:
        """Return the colours, fonts and pictures, for windows that share them."""
        return self._theme

    def set_mode_change_callback(self, callback: Callable[[str], None]) -> None:
        """
        Set a callback to be invoked when the mode changes.

        Args:
            callback: Function that takes the new mode (str) and returns None.
        """
        self._mode_change_callback = callback

    def request_shutdown(self) -> None:
        """Close the window from any thread, letting run() return."""
        self.call_soon(self.shutdown)

    def run(self) -> None:
        """
        Start the tkinter main loop.

        This method blocks until the window is closed.
        """
        if self._root is None:
            return

        self._logger.info("Starting control panel")
        self._root.mainloop()

    def shutdown(self) -> None:
        """Close the window. Does nothing if it is already closed."""
        if self._root is None:
            return

        self._logger.info("Shutting down control panel")
        root, self._root = self._root, None
        try:
            self._waker.close()
            root.quit()
            root.destroy()
        except tk.TclError:
            pass  # closed with the window's own X: Tk is already gone
