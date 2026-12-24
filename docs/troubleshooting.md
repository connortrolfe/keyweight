# Troubleshooting

The **event log** at the bottom of the window says what Keyweight did last. Look there first.

## A key is stuck

Press and release that key once. This also works after Keyweight was ended by force, from Task Manager for example. Closing it normally lets go of everything.

On Linux, if the whole keyboard seems dead after a crash, switch to a text console with <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>F3</kbd> and back with <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>F1</kbd> or <kbd>F2</kbd>. The system gives the keyboard back as soon as Keyweight is gone.

## Nothing happens when I tap the trigger

- Hold the other key first, and **keep holding it** while you tap the trigger. On its own the trigger types as usual.
- Look at the top of the window. It should say **Ready**. If it says **No keyboard** or **Not working**, see below.
- Check that the key next to **Trigger** is the one you're pressing. On keyboards other than US ones, the key above <kbd>Tab</kbd> may be labeled differently. It still counts as `` ` ``. You can always press **Change** and pick another.

## It works everywhere except in one game

- **Windows:** the game may run as administrator. Run Keyweight [as administrator](setup-windows.md#games-that-run-as-administrator) too.
- **The game uses anti-cheat.** Some of those block keys that come from programs. Keyweight doesn't try to get around that.
- **Strobe is too fast for the game.** Try 100 ms.

## The game stops moving me after a while, or when I open a menu

Many games forget which keys are down when you open a menu, a map or a chat, or switch windows. Keyweight keeps sending the key, and most games pick it up again. If yours doesn't, end the hold and start it again.

## Letters keep appearing in chat

The key is still held, so it types. End the hold before you write.

## The overlay doesn't show

- It only shows while something is held.
- Windows: a game in "exclusive fullscreen" hides everything else. Choose "borderless" in the game.
- It may be somewhere you don't expect. Press **Edit layout** to see it and drag it.

## Windows

| What you see | What to do |
|---|---|
| "Windows protected your PC" | **More info**, then **Run anyway**. [Why it says that](setup-windows.md#why-windows-warns-about-it) |
| Windows blocks it and there's no **Run anyway** | Probably [Smart App Control](setup-windows.md#smart-app-control) |
| "Keyweight is already running" | It is open already. Look on the taskbar, or press <kbd>Esc</kbd>+<kbd>Q</kbd> to close it |
| **No keyboard** | Windows refused the keyboard hook, and the event log has the error number. Restart Keyweight, and see whether a security program blocks it |
| Your virus scanner removed it | [Check the download](setup-windows.md#check-the-download). If it matches, it is a false alarm, and you can allow the file or [run it from the source](development.md) |

## Linux

| What you see | What to do |
|---|---|
| **Not working**, or **No keyboard** | Your user can't reach the keyboard yet. Log out and back in after installing. `groups` should list `input`, and `ls -l /dev/uinput` should show `input` too |
| `GLIBC_2.35 not found` | The system is older than the download supports. [Run it from the source](development.md) |
| One keyboard doesn't work, and the log says "it is also a mouse" | Keyweight leaves a device alone if it is a keyboard and a touchpad in one |
| Another key remapper stops working | Keyweight takes over the keyboard while it runs, so two such programs can get in each other's way. Start Keyweight last |

## Something else

[Open an issue](https://github.com/connortrolfe/keyweight/issues/new/choose). Say which system you're on, what you pressed, and what the event log said.
