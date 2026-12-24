<p align="center"><img src="docs/images/banner.webp" alt="Keyweight. Let go. The key stays down." width="100%"></p>

<p align="center">
  <a href="https://github.com/connortrolfe/keyweight/releases/latest"><b>Download</b></a> &nbsp;·&nbsp;
  <a href="docs/setup-windows.md">Set up on Windows</a> &nbsp;·&nbsp;
  <a href="docs/setup-linux.md">Set up on Linux</a> &nbsp;·&nbsp;
  <a href="docs/how-to.md">How to use it</a> &nbsp;·&nbsp;
  <a href="docs/troubleshooting.md">Troubleshooting</a>
</p>

Keyweight keeps keys held down after you take your hand away. Hold W, tap the trigger, let go, and your character keeps walking. Press W again to stop.

<p align="center"><img src="docs/images/demo.webp" alt="Holding W, tapping the trigger and letting go. Keyweight's window shows W held until it is pressed again." width="100%"></p>

## Get it

| | Download | Then |
|---|---|---|
| **Windows** 10 or 11, 64-bit | [`Keyweight-windows-x64.exe`](https://github.com/connortrolfe/keyweight/releases/latest/download/Keyweight-windows-x64.exe) | Run it. There's nothing to install, and it doesn't need administrator rights. Windows will warn that it doesn't know the program: [what to click, and why](docs/setup-windows.md). |
| **Linux** as recent as Ubuntu 22.04, 64-bit (x86-64), X11 or Wayland | [`keyweight-linux-x86_64.tar.gz`](https://github.com/connortrolfe/keyweight/releases/latest/download/keyweight-linux-x86_64.tar.gz) | Unpack it and run `./install.sh`, then log out and back in once. [Step by step](docs/setup-linux.md). |

## Use it

1. **Hold** the keys you want kept down: <kbd>W</kbd>, or <kbd>Shift</kbd> and <kbd>W</kbd> together.
2. **Tap the trigger**, <kbd>`</kbd>, while you hold them. It's the key above <kbd>Tab</kbd>, and you can pick another.
3. **Let go.** The keys stay down.
4. **Press any of them again** to release them all.

<kbd>Esc</kbd> and <kbd>Q</kbd> together close Keyweight and let go of everything.

The [how-to](docs/how-to.md) covers the rest: walking and sprinting hands-free, tapping a key over and over, moving the overlay, and what to do when a game doesn't cooperate.

## What it does

- **Holds solidly, or taps.** *Continuous* keeps keys down. *Strobe* presses them again and again, at an interval you set.
- **Works in games.** Games see ordinary key presses, whether they read the keyboard the old way or through raw input.
- **Shows what's held.** A small tag sits over your game while something is down. Clicks go straight through it, and it never takes the focus.
- **Leaves the trigger alone.** It only starts a hold while you're holding something else. On its own it types as usual.
- **Stays light.** It opens in under two seconds and uses no processor time while nothing changes.
- **Keeps to itself.** It never goes online. The one file it saves is its settings.

<p align="center">
  <img src="docs/images/window-holding.png" alt="The window while Shift and W are held" width="49%">
  <img src="docs/images/window-strobe.png" alt="The window in strobe mode, tapping E every 90 ms" width="49%">
</p>

## Before you use it

**It reads your keyboard.** It has to, to know what you're holding. The code that does it is short: [Windows](keyweight/windows/hook.py), [Linux](keyweight/linux/hook.py), and the [rules both follow](keyweight/router.py). The downloads are built by GitHub from this code, and you can [check that](docs/setup-windows.md#check-the-download).

**Check your game's rules.** Keyweight presses keys for you, and some online games count that as automation. Anti-cheat software may notice it. Read the terms before you use it in a game with other people.

## Documentation

| | |
|---|---|
| [How to use it](docs/how-to.md) | Every control, with examples |
| [Set up on Windows](docs/setup-windows.md) | Download, the warnings, starting with Windows, removing it |
| [Set up on Linux](docs/setup-linux.md) | Install, what the permissions mean, running without them, removing it |
| [Troubleshooting](docs/troubleshooting.md) | Keys stuck, nothing happens, one game ignores it |
| [How it works](docs/how-it-works.md) | What happens to a key press on each system |
| [Working on it](docs/development.md) | Running from source, tests, building, releasing |

## License

[MIT](LICENSE). The fonts in the window are Red Hat Text, Display and Mono, and Routed Gothic, cut down and renamed as their [SIL Open Font License](keyweight/assets/fonts) asks. On Linux it uses [python-evdev](https://github.com/gvalkov/python-evdev).
