"""Make keyweight/assets/fonts/ from the template's web fonts: python3 art/fonts.py [clone of crolfes-webtemplate].

Tk can only ask for a family in normal or bold, and reads neither woff2 nor a
variable font's other weights. So each face the window uses becomes a small
TrueType file of its own. They are renamed because the font licence keeps the
names "Red Hat" and "Routed Gothic" for the unmodified fonts.

Needs fonttools and brotli.
"""

import pathlib
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

REPO = pathlib.Path(__file__).resolve().parent.parent
KIT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else REPO.parent / "crolfes-webtemplate"

# family: (file in the template, weight or None if it isn't variable)
FACES = {
    "Keyweight Text": ("jade-obsidian-v4/fonts/RedHatText-Variable.woff2", 400),
    "Keyweight Text Medium": ("jade-obsidian-v4/fonts/RedHatText-Variable.woff2", 500),
    "Keyweight Text Semibold": ("jade-obsidian-v4/fonts/RedHatText-Variable.woff2", 600),
    "Keyweight Display": ("jade-obsidian-v4/fonts/RedHatDisplay-Variable.woff2", 700),
    "Keyweight Engraved": ("jade-obsidian-v3/demos/keyweight/routed-gothic.woff2", None),
}


def even_digits(font: TTFont) -> None:
    """
    Make every digit as wide as the others, so the times in the log line up.

    The web asks for these digits with font-variant-numeric. Tk can't ask, so
    the font's own tabular digits take the place of its ordinary ones.
    """
    table, names = font["GSUB"].table, {}
    for record in table.FeatureList.FeatureRecord:
        if record.FeatureTag == "tnum":
            for index in record.Feature.LookupListIndex:
                for rule in table.LookupList.Lookup[index].SubTable:
                    names.update(getattr(rule, "ExtSubTable", rule).mapping)
    for characters in font["cmap"].tables:
        for digit in map(ord, "0123456789"):
            if digit in characters.cmap:  # two tables can share one map, so it may be done already
                characters.cmap[digit] = names.get(characters.cmap[digit], characters.cmap[digit])


def make(family: str, source: str, weight: int | None) -> None:
    """Write one face as assets/fonts/<Family>.ttf: one weight, Latin only, renamed."""
    font = TTFont(KIT / source)
    if weight is not None:
        font = instancer.instantiateVariableFont(font, {"wght": weight})
        even_digits(font)
    options = subset.Options(layout_features=["kern", "liga", "mark"], name_IDs=[0, 1, 2, 3, 4, 5, 6, 13, 14], notdef_outline=True)
    cut = subset.Subsetter(options)
    cut.populate(unicodes=[*range(0x20, 0x17F), 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2190, 0x2191, 0x2192, 0x2193])
    cut.subset(font)
    postscript = family.replace(" ", "")
    for name_id, text in {1: family, 2: "Regular", 3: postscript, 4: family, 6: postscript}.items():
        font["name"].setName(text, name_id, 3, 1, 0x409)
    # Every face says it is a plain "normal", so that asking for the family by name always finds it.
    font["OS/2"].usWeightClass = 400
    font["OS/2"].fsSelection = 0x40
    font["head"].macStyle = 0
    font.flavor = None
    font.save(REPO / "keyweight/assets/fonts" / f"{postscript}.ttf")


if __name__ == "__main__":
    (REPO / "keyweight/assets/fonts").mkdir(parents=True, exist_ok=True)
    for face, (path, wght) in FACES.items():
        make(face, path, wght)
