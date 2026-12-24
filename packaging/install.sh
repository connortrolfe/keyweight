#!/bin/sh
# Installs Keyweight for the current user, and lets that user's programs reach the keyboard.
#   ./install.sh               install or update
#   ./install.sh --uninstall   remove everything again
set -e

here=$(cd "$(dirname "$0")" && pwd)
bin="$HOME/.local/bin"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
entry="$share/applications/keyweight.desktop"
icon="$share/icons/hicolor/256x256/apps/keyweight.png"
rule=/etc/udev/rules.d/99-keyweight-uinput.rules

if [ "$(id -u)" = 0 ]; then
    echo "Run this as yourself, without sudo. It asks for your password when it needs it." >&2
    exit 1
fi

if [ "$1" = "--uninstall" ]; then
    rm -f "$bin/keyweight" "$entry" "$icon"
    if [ -e "$rule" ]; then
        echo "Removing $rule (needs your password)."
        sudo rm -f "$rule"
        sudo udevadm control --reload-rules
    fi
    echo "Keyweight is removed. Your settings are still in ~/.config/keyweight."
    echo "You are still in the 'input' group. If nothing else needs that:"
    echo "  sudo gpasswd -d $(id -un) input"
    exit 0
fi

mkdir -p "$bin" "$(dirname "$entry")" "$(dirname "$icon")"
# Moved into place, so that updating works while Keyweight is running.
cp "$here/keyweight" "$bin/.keyweight.new"
chmod 755 "$bin/.keyweight.new"
mv -f "$bin/.keyweight.new" "$bin/keyweight"
cp "$here/keyweight.png" "$icon"
sed "s|^Exec=.*|Exec=\"$bin/keyweight\"|" "$here/keyweight.desktop" > "$entry"
echo "Installed $bin/keyweight and a menu entry."

if [ -w /dev/uinput ] && id -nG | tr ' ' '\n' | grep -qx input; then
    echo "Your user can reach the keyboard already. Keyweight is ready to use."
    exit 0
fi

cat <<TEXT

Keyweight has to read the keyboard and act as one. That takes two changes to
the system, which need your password:
  1. add $(id -un) to the 'input' group
  2. let that group use /dev/uinput, with the rule $rule
Any program you run can then read the keyboard too. If you'd rather not, stop
here and start Keyweight with: sudo $bin/keyweight

TEXT
if [ -t 0 ]; then
    printf "Go on? [y/N] "
    read -r answer
    case "$answer" in [yY]*) ;; *) echo "Nothing was changed outside your home folder."; exit 0 ;; esac
fi
sudo sh -c "
    set -e
    getent group input >/dev/null || groupadd --system input
    usermod -aG input '$(id -un)'
    echo 'KERNEL==\"uinput\", GROUP=\"input\", MODE=\"0660\", OPTIONS+=\"static_node=uinput\"' > '$rule'
    udevadm control --reload-rules
    modprobe uinput || true
    udevadm trigger --settle /dev/uinput || true
"
# Some systems (Bazzite, Fedora Silverblue) accept the first change without making it.
if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx input; then
    echo "Your user could not be added to the 'input' group on this system." >&2
    echo "Add it the way your distribution says, or start Keyweight with: sudo $bin/keyweight" >&2
    exit 1
fi
echo
echo "Done. Log out and back in once (or restart), then start Keyweight from the menu."
