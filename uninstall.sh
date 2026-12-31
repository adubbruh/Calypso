#!/bin/bash
# Remove Calypso's Nemo actions for the current user, and nothing else.
set -euo pipefail

dest="${XDG_DATA_HOME:-$HOME/.local/share}/nemo/actions"
files=(calypso-copy-path.nemo_action calypso/copy_path.py)

if [[ -n "${SUDO_USER:-}" ]]; then
    echo "Error: run this without sudo. Calypso is installed for your user only." >&2
    exit 1
fi

for file in "${files[@]}"; do
    [[ -e "$dest/$file" ]] || continue
    if grep -q "Installed by Calypso" "$dest/$file"; then
        rm -- "$dest/$file"
    else
        echo "Kept $dest/$file: it is not part of Calypso." >&2
    fi
done

# Only removes the folder if it is empty.
if [[ -d "$dest/calypso" ]]; then
    rmdir -- "$dest/calypso" 2>/dev/null || echo "Kept $dest/calypso: it contains other files." >&2
fi

echo "Calypso is uninstalled."
