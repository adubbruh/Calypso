#!/bin/bash
# Install Calypso's Nemo actions for the current user.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$root/actions"
dest="${XDG_DATA_HOME:-$HOME/.local/share}/nemo/actions"
# The helper goes first: Nemo notices the action file as soon as it appears.
files=(calypso/copy_path.py calypso-copy-path.nemo_action)

fail() { echo "Error: $*" >&2; exit 1; }

[[ -z "${SUDO_USER:-}" ]] || fail "run this without sudo. Calypso installs for your user only."

# Nemo puts this folder into a command line without quoting it.
[[ "$dest" != *[[:space:]\'\"\\]* ]] ||
    fail "Nemo cannot run actions from a folder with spaces or quotes in its path: $dest"

/usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' 2>/dev/null ||
    fail "GTK 3 for Python is missing. Install it with: sudo apt install python3-gi gir1.2-gtk-3.0"

# Check everything before changing anything.
for file in "${files[@]}"; do
    if [[ -e "$dest/$file" ]] && ! grep -q "Installed by Calypso" "$dest/$file"; then
        fail "$dest/$file exists and is not part of Calypso. Nothing was changed."
    fi
done

for file in "${files[@]}"; do
    mode=644
    [[ "$file" != *.py ]] || mode=755
    install -D -m "$mode" "$src/$file" "$dest/$file"
done

echo "Calypso is installed. Right-click a file in Nemo and choose \"Copy File Path\"."

# Only ask when there is someone to answer.
if [[ -t 0 && -t 1 ]]; then
    /usr/bin/python3 "$root/lib/native_settings.py" offer ||
        fail "the action works, but Nemo's hidden menu items could not be offered."
fi
