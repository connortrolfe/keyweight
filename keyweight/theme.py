"""
The look: colours, fonts and pictures, from assets/.

The pictures are Jade Obsidian v3's own (palette, night sky, keys), drawn ahead
of time by art/build.mjs because Tk can't draw soft shadows or see-through
panes. Showing a picture costs next to nothing, so the window is as light as
plain Tk.
"""

import datetime
import json
import logging
import os
import sys
import tkinter as tk
from tkinter import font as tkfont
from typing import Optional

from .backend import desktop

# In the packaged program the files are unpacked to sys._MEIPASS.
ASSETS = os.path.join(
    getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "assets"
)

# Faces, as family names. Tk only knows normal and bold, so each is its own family.
TEXT = "Keyweight Text"
MEDIUM = "Keyweight Text Medium"
DISPLAY = "Keyweight Display"
MONO = "Keyweight Mono"
ENGRAVED = "Keyweight Engraved"


def _add_fonts() -> None:
    """
    Make the fonts in assets/fonts known to this process only.

    If that fails, the window falls back to the desktop's own fonts.
    """
    folder = os.path.join(ASSETS, "fonts")
    try:
        desktop.add_fonts([
            os.path.join(folder, name) for name in os.listdir(folder) if name.endswith(".ttf")
        ])
    except (OSError, AttributeError) as e:
        logging.getLogger(__name__).warning(f"Using the desktop's fonts: {e}")


def _sky_for(hour: float) -> str:
    """Return which kind of night belongs to an hour (0 to 24)."""
    if 4 <= hour < 7.5:
        return "dawn"
    if 17 <= hour < 21:
        return "dusk"
    if hour >= 23 or hour < 4:
        return "deep"
    return "night"  # by day too: the sky is always a night sky


class Theme:
    """
    Colours, fonts and pictures for one Tk root. GUI thread only.

    Sizes everywhere else are in 1x pixels; px() turns them into real ones.
    """

    def __init__(self, root: tk.Tk) -> None:
        """Load everything the window needs. Raises if assets/ is missing."""
        self._root = root
        with open(os.path.join(ASSETS, "theme.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.layout: dict = data["layout"]
        self.colours: dict[str, str] = data["colours"]
        self._sprites: dict[str, list] = data["sprites"]

        # Pictures come in two sizes. 1.5 and up is a high-resolution screen;
        # between the two, small and sharp beats large and blurred. The large
        # one also has to fit, with some room for a title bar and a taskbar.
        fits = 2 * self.layout["height"] + 100 <= root.winfo_screenheight()
        self.scale = 2 if fits and root.winfo_fpixels("1i") / 96 >= 1.5 else 1
        self._folder = os.path.join(ASSETS, f"{self.scale}x")
        self._sheet = tk.PhotoImage(master=root, file=os.path.join(self._folder, "sheet.png"))
        self._cut: dict[tuple[str, Optional[int]], tk.PhotoImage] = {}

        _add_fonts()
        known = set(tkfont.families(root))
        plain = tkfont.nametofont("TkDefaultFont", root).actual("family")
        fixed = tkfont.nametofont("TkFixedFont", root).actual("family")
        self._families = {
            face: face if face in known else fixed if face == MONO else plain
            for face in (TEXT, MEDIUM, DISPLAY, MONO, ENGRAVED)
        }
        self._fonts: dict[tuple[str, int], tkfont.Font] = {}

        # One picture shared by every control, each showing its own part of it.
        self.sky = tk.PhotoImage(master=root)
        self._sky_name = ""
        self.update_sky()

    def px(self, size: float) -> int:
        """Turn a 1x size into pixels on this screen."""
        return round(size * self.scale)

    def font(self, face: str, size: int) -> tkfont.Font:
        """Return one of the faces above at a size in 1x pixels."""
        key = (face, size)
        if key not in self._fonts:
            # Negative means pixels; positive would be points, which follow the
            # screen's dpi and wouldn't match the pictures.
            self._fonts[key] = tkfont.Font(
                root=self._root, family=self._families[face], size=-self.px(size)
            )
        return self._fonts[key]

    def measure(self, face: str, size: int, text: str) -> float:
        """Return how wide text is, in 1x pixels."""
        return self.font(face, size).measure(text) / self.scale

    def margin(self, name: str) -> int:
        """Return the room a picture leaves around the control for its shadow."""
        return self._sprites[name][4]

    def picture(self, name: str, width: Optional[float] = None) -> tk.PhotoImage:
        """
        Return a control's picture, margin included.

        Args:
            name: Its name in art/build.mjs.
            width: How wide to make the control itself. Its two ends keep their
                shape and its middle is repeated. None is the width it was
                drawn at.
        """
        key = (name, None if width is None else self.px(width))
        if key in self._cut:
            return self._cut[key]
        x, y, w, h, margin, cut = (self.px(n) for n in self._sprites[name])
        full = w if width is None else self.px(width) + 2 * margin
        end = margin + cut
        image = tk.PhotoImage(master=self._root, width=full, height=h)

        def copy(x0: int, x1: int, to0: int, to1: int) -> None:
            """Copy columns x0 to x1 of the control over columns to0 to to1, repeating."""
            self._root.tk.call(
                image, "copy", self._sheet, "-from", x + x0, y, x + x1, y + h,
                "-to", to0, 0, to1, h, "-compositingrule", "set",
            )

        if full == w:
            copy(0, w, 0, w)
        else:
            copy(0, end, 0, end)
            copy(end, end + self.scale, end, full - end)
            copy(w - end, w, full - end, full)
        self._cut[key] = image
        return image

    def update_sky(self) -> None:
        """Change to the sky for the time of day. Whatever shows it follows."""
        now = datetime.datetime.now()
        name = _sky_for(now.hour + now.minute / 60)
        if name != self._sky_name:
            self._sky_name = name
            self.sky.configure(file=os.path.join(self._folder, f"{name}.png"))
