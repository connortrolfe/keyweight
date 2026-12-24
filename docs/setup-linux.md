# Set up on Linux

For 64-bit (x86-64) systems with glibc 2.35 or newer: Ubuntu 22.04, Debian 12, Fedora 36, Mint 21, any current Arch, and later ones. `ldd --version` shows yours. X11 and Wayland both work.

## Install

1. Download `keyweight-linux-x86_64.tar.gz` from the [latest release](https://github.com/connortrolfe/keyweight/releases/latest).
2. In the folder with the download:

   ```bash
   tar xzf keyweight-linux-x86_64.tar.gz
   cd keyweight-linux-x86_64
   ./install.sh
   ```

   Run it as yourself, without `sudo`. It says what it is about to change and asks for your password for that part.
3. Log out and back in once, or restart.
4. Start **Keyweight** from the menu. It should say **Ready**. Try it in a text editor: hold <kbd>W</kbd>, tap <kbd>`</kbd>, and let go. The w's keep coming until you press <kbd>W</kbd> again.

Next: [how to use it](how-to.md).

## What the installer changes

| What | Where |
|---|---|
| The program | `~/.local/bin/keyweight` |
| The menu entry and icon | `~/.local/share/applications`, `~/.local/share/icons` |
| Your user joins the `input` group | so it can read the keyboard, in `/dev/input` |
| A device rule | `/etc/udev/rules.d/99-keyweight-uinput.rules`, so it can press keys, through `/dev/uinput` |

The last two are the ones that need your password. Be aware of what they mean: **any program you run can then read the keyboard and press keys**, not only Keyweight. Wayland normally prevents that. If you'd rather keep it that way, don't use the installer and run Keyweight as root instead.

### Run it as root instead

```bash
sudo ./keyweight
```

This changes nothing on your system. Settings are then kept for the root user, in `/root/.config/keyweight`. On Wayland, some desktops don't let a root program open a window. `sudo -E ./keyweight` usually gets around that.

### Do it by hand

```bash
sudo usermod -aG input "$USER"
echo 'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-keyweight-uinput.rules
sudo udevadm control --reload-rules && sudo modprobe uinput && sudo udevadm trigger /dev/uinput
```

Then log out and back in, and run `./keyweight`.

## Check the download

`SHA256SUMS` in the release lists the checksums:

```bash
sha256sum --check --ignore-missing SHA256SUMS
```

The files are built by GitHub's own machines from the code in this repository, and GitHub signs a record of that. With the [GitHub CLI](https://cli.github.com):

```bash
gh attestation verify keyweight-linux-x86_64.tar.gz -R connortrolfe/keyweight
```

## Start it when you log in

Copy the menu entry into the autostart folder:

```bash
mkdir -p ~/.config/autostart && cp ~/.local/share/applications/keyweight.desktop ~/.config/autostart/
```

## Update

Run `./install.sh` from the new download. Your settings stay.

## Remove

```bash
./install.sh --uninstall
```

It leaves you in the `input` group, since something else may need that, and tells you how to leave it. Settings are in `~/.config/keyweight`.
