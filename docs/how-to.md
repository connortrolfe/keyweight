# How to use Keyweight

Not installed yet? Start with [Windows](setup-windows.md) or [Linux](setup-linux.md).

- [Hold a key](#hold-a-key)
- [Hold several keys](#hold-several-keys)
- [Tap a key over and over](#tap-a-key-over-and-over)
- [Choose another trigger](#choose-another-trigger)
- [Move the overlay](#move-the-overlay)
- [Stop](#stop)
- [Examples](#examples)
- [Where settings are kept](#where-settings-are-kept)

## Hold a key

1. Start Keyweight and check that it says **Ready** at the top. You can leave the window open, minimize it, or put it behind your game.
2. Go to your game. Hold the key, for example <kbd>W</kbd>.
3. While you hold it, tap the trigger: <kbd>`</kbd>, above <kbd>Tab</kbd> on a US keyboard.
4. Let go of both. The key stays down, and a tag near the bottom right of the screen says **Holding W**.
5. Press <kbd>W</kbd> again to release it. If you keep your finger on it, it behaves as an ordinary key press from there.

The other keys work as usual during a hold, so you can steer, jump and type. The trigger can't start a second hold: on its own it types as usual, so mind games that open a console with it.

## Hold several keys

Hold them all, tap the trigger, let go of them all. Pressing **any one** of them again releases **all** of them.

To change what's held, release and start again: you can't add a key to a hold that's running.

![The window while Shift and W are held](images/window-holding.png)

## Tap a key over and over

Set **Mode** to **Strobe**. A hold now presses the keys and lets go of them in turn, instead of keeping them down.

**Strobe delay** is how long each press lasts, and also how long the gap after it is. At 50 ms a key goes down 10 times a second, and at 100 ms 5 times a second. The slider goes from 10 to 500 ms. For anything else, type the number in the box.

Many games look at the keyboard once per frame, which at 60 frames a second is every 17 ms. If a game misses presses, use a longer delay.

A change of mode or delay counts from the next hold on. The mode and the delay go back to Continuous and 50 ms when you restart Keyweight.

![Strobe mode, tapping E every 90 ms](images/window-strobe.png)

## Choose another trigger

Press **Change** next to **Trigger**, then the key you want. <kbd>Esc</kbd> cancels. Keyweight remembers it.

Pick a key you can reach while holding the others, and that your game doesn't use. The function keys, <kbd>Caps Lock</kbd> and <kbd>Right Ctrl</kbd> do well. Extra buttons on a mouse work if the mouse's own software can make them send a key.

![Waiting for a new trigger key](images/window-trigger.png)

## Move the overlay

1. Press **Edit layout**. The tag appears and says **Drag me**.
2. Drag it where you want it.
3. Press **Done**. Keyweight remembers the place.

The tag only shows while something is held. Clicks go through it to whatever is underneath.

In Windows games with an "exclusive fullscreen" setting, nothing can draw over the game, so the tag won't show. The hold still works. Choose "borderless" or "windowed fullscreen" if you want to see it.

## Stop

| To | Do this |
|---|---|
| Release what's held | Press any of the held keys |
| Close Keyweight from anywhere | <kbd>Esc</kbd> and <kbd>Q</kbd> together |
| Close it from the window | **Exit**, or the window's own close button |

Closing it lets go of every key it was holding.

## Examples

**Walk across the map.** Hold <kbd>W</kbd>, tap <kbd>`</kbd>, let go. Steer with the mouse. Press <kbd>W</kbd> to stop.

**Sprint without cramping.** Hold <kbd>Shift</kbd> and <kbd>W</kbd>, tap <kbd>`</kbd>, let go of both.

**Collect or interact again and again.** Choose **Strobe** and 100 ms. Hold <kbd>E</kbd>, tap <kbd>`</kbd>, let go. Press <kbd>E</kbd> to stop.

**Rest a hand that hurts.** Any program that wants a key kept down works the same way: <kbd>Space</kbd> to pan in a drawing program, or push-to-talk in a voice chat.

## Where settings are kept

The trigger and the place of the overlay are saved in one small file. Delete it to start afresh.

| | |
|---|---|
| Windows | `%APPDATA%\Keyweight\config.json` |
| Linux | `~/.config/keyweight/config.json` |

| Setting | Meaning |
|---|---|
| `trigger_key` | The trigger's name, such as `` ` ``, `f6` or `caps lock` |
| `overlay_offset_x`, `overlay_offset_y` | How many pixels the overlay is moved left and up from the bottom right corner |
