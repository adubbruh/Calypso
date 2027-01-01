#!/bin/bash
# Remove Calypso's Nemo actions for the current user and undo its changes to
# Nemo's settings. Nothing else is touched.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$root/actions"
dest="${XDG_DATA_HOME:-$HOME/.local/share}/nemo/actions"
entry="${XDG_DATA_HOME:-$HOME/.local/share}/applications/calypso-settings.desktop"
cd "$src"
files=(*.nemo_action calypso/*.py)

if [[ -n "${SUDO_USER:-}" ]]; then
    echo "Error: run this without sudo. Calypso is installed for your user only." >&2
    exit 1
fi

status=0
/usr/bin/python3 "$src/calypso/native_settings.py" restore || status=1
/usr/bin/python3 "$src/calypso/menu_layout.py" restore || status=1

for path in "$entry" "${files[@]/#/$dest/}"; do
    [[ -e "$path" ]] || continue
    if grep -q "Installed by Calypso" "$path"; then
        rm -- "$path"
    else
        echo "Kept $path: it is not part of Calypso." >&2
    fi
done

# Only removes the folder if it is empty.
if [[ -d "$dest/calypso" ]]; then
    rmdir -- "$dest/calypso" 2>/dev/null || echo "Kept $dest/calypso: it contains other files." >&2
fi

preferences="${XDG_CONFIG_HOME:-$HOME/.config}/calypso/settings.json"
if [[ -e "$preferences" ]]; then
    echo "Kept your Calypso preferences: $preferences"
fi

if ((status)); then
    echo "Calypso's files are removed, but Nemo's menu settings were not restored." >&2
    exit 1
fi
echo "Calypso is uninstalled."
