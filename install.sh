#!/bin/bash
# Install Calypso's Nemo actions for the current user.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$root/actions"
dest="${XDG_DATA_HOME:-$HOME/.local/share}/nemo/actions"
entry="${XDG_DATA_HOME:-$HOME/.local/share}/applications/calypso-settings.desktop"
# Programs go first: Nemo notices an action file as soon as it appears.
cd "$src"
files=(calypso/*.py *.nemo_action)

fail() { echo "Error: $*" >&2; exit 1; }

[[ -z "${SUDO_USER:-}" ]] || fail "run this without sudo. Calypso installs for your user only."

# Nemo puts this folder into a command line without quoting it.
[[ "$dest" != *[[:space:]\'\"\\]* ]] ||
    fail "Nemo cannot run actions from a folder with spaces or quotes in its path: $dest"

/usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' 2>/dev/null ||
    fail "GTK 3 for Python is missing. Install it with: sudo apt install python3-gi gir1.2-gtk-3.0"

# Check everything before changing anything.
for path in "${files[@]/#/$dest/}" "$entry"; do
    if [[ -e "$path" ]] && ! grep -q "Installed by Calypso" "$path"; then
        fail "$path exists and is not part of Calypso. Nothing was changed."
    fi
done

for file in "${files[@]}"; do
    mode=644
    [[ ! -x "$file" ]] || mode=755
    install -D -m "$mode" "$src/$file" "$dest/$file"
done

mkdir -p "$(dirname "$entry")"
# A menu entry needs some characters in the path to be written differently.
command="$(cd calypso && /usr/bin/python3 -Bc \
    'import sys, menu_entry; print(menu_entry.quote(sys.argv[1]))' \
    "$dest/calypso/calypso_settings.py")"
cat > "$entry" <<END
# Installed by Calypso.
[Desktop Entry]
Type=Application
Name=Calypso Settings
Comment=Choose what the right-click menu shows
Exec=$command
Icon=preferences-system
Categories=Settings;GTK;
Keywords=nemo;files;context menu;right-click;actions;
StartupNotify=true
StartupWMClass=calypso-settings
END

echo "Calypso is installed. Right-click a file in Nemo to use it."
echo "To choose what the menu shows, open Calypso Settings from the application menu."

/usr/bin/python3 -c 'import PIL' 2>/dev/null ||
    echo "Note: the image actions need Pillow. Install it with: sudo apt install python3-pil" >&2

# Only ask when there is someone to answer.
if [[ -t 0 && -t 1 ]]; then
    /usr/bin/python3 "$src/calypso/native_settings.py" offer ||
        fail "the actions work, but Nemo's hidden menu items could not be offered."
    /usr/bin/python3 "$src/calypso/menu_layout.py" offer ||
        fail "the actions work, but the Image Tools submenu could not be added."
fi
