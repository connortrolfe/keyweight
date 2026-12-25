# How it works

Keyweight sits between the keyboard and everything else. It sees each key event first and decides whether programs get it. Holding a key is mostly a matter of **not passing on that it was let go**: as far as the system and the game know, it is still down.

## The rules

They're the same on both systems, in [`router.py`](../keyweight/router.py) and [`state_machine.py`](../keyweight/state_machine.py):

| Event | What happens |
|---|---|
| The trigger is pressed while other keys are down | Those keys become the hold. The trigger isn't passed on |
| The trigger is pressed on its own | Passed on, like any key |
| A held key is let go | Kept back |
| A held key is pressed again | The hold ends, and every key is released, except those your fingers are on |
| <kbd>Esc</kbd> and <kbd>Q</kbd> are both down | Everything is released and Keyweight closes |
| Anything else | Passed on unchanged |

A press within a fifth of a second of the start doesn't end a hold, so a key that bounces while you let go doesn't undo it.

During a hold, Keyweight also sends the held keys again 20 times a second, as a keyboard does when you hold one. Text fields repeat the letter, and a game that lost track of the key finds it again.

## Windows

- **Reading:** a [low-level keyboard hook](../keyweight/windows/hook.py). Windows asks it about every key event before any program gets it. It has to answer quickly, or the whole keyboard lags, so that thread never waits for anything.
- **Pressing:** [`SendInput`](../keyweight/windows/simulator.py), from a second thread. `SendInput` waits until all hooks have seen the event, Keyweight's included, so calling it from the hook would make the hook wait for itself.
- By the time a sent event comes past the hook, you may have ended the hold. The hook then drops it. That is what prevents stuck keys.
- Each key is sent with both its virtual-key code and its scan code, because games differ in which they read.

## Linux

- **Reading:** [evdev](../keyweight/linux/hook.py). Keyweight takes each keyboard for itself, so its events reach nobody else, and passes them on through a virtual keyboard named `keyweight-passthrough`. It finds keyboards that are plugged in later.
- **Pressing:** a [second virtual keyboard](../keyweight/linux/simulator.py), `keyweight-virtual`, through uinput.
- All of this is below X11 and Wayland, so it works the same in both.

## The window

It's plain Tk, which can't draw smooth round corners or small stars. So the look is drawn ahead of time, and the program only shows pictures ([`theme.py`](../keyweight/theme.py)). That's why it uses no processor time while nothing changes. The stars behind it are Keyweight's own functions, and the thin lines are the calls between them. When a hold starts, the main ones it runs through light up.

The overlay is a second window without a frame. On both systems it's cut to the shape of the tag, stays on top, and lets clicks through.

## The files

| File | What it's for |
|---|---|
| `app.py` | Puts the parts together |
| `router.py`, `state_machine.py`, `key_state.py` | The rules above |
| `simulator.py` | What the rules need from the part that presses keys |
| `keys.py` | Key names, and their codes on each system |
| `gui.py`, `widgets.py`, `overlay.py`, `theme.py` | The windows |
| `config.py` | The settings file |
| `backend.py` | Chooses between the next two |
| `windows/`, `linux/` | Reading the keyboard, pressing keys, and what the windows need from the system |
