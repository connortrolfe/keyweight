"""
The part of the program that depends on the system, chosen here once.

linux/ and windows/ offer the same three modules, with the same names in them:
hook (HookManager, reads the keyboard), simulator (VirtualKeySimulator, presses
keys) and desktop (what the windows need from the system).
"""

import sys

if sys.platform == "win32":
    from .windows import desktop
    from .windows.hook import HookManager
    from .windows.simulator import VirtualKeySimulator
elif sys.platform.startswith("linux"):
    from .linux import desktop
    from .linux.hook import HookManager
    from .linux.simulator import VirtualKeySimulator
else:
    raise SystemExit("Keyweight runs on Windows and Linux only.")

__all__ = ["HookManager", "VirtualKeySimulator", "desktop"]
