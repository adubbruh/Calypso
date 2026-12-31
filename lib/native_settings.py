#!/usr/bin/python3
"""Show menu items that Nemo includes but hides, and undo that later.

Nemo's own settings are the only record of what is shown. Calypso stores just
what it needs to undo its changes: the value each setting had before.

install.sh runs "native_settings.py offer" and uninstall.sh runs
"native_settings.py restore".
"""

import json
import os
import sys
from pathlib import Path

from gi.repository import Gio, GLib

SCHEMA = "org.nemo.preferences.menu-config"
ITEMS = {
    "selection-menu-make-link": "Make Link: create a shortcut to a file or folder",
    "selection-menu-move-to": "Move to: move items to a folder you choose",
    "selection-menu-copy-to": "Copy to: copy items to a folder you choose",
}


def open_settings():
    """Return Nemo's menu settings, or None if this Nemo does not have them."""
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(SCHEMA, True) is None:
        return None
    return Gio.Settings.new(SCHEMA)


def record_path():
    return Path(GLib.get_user_state_dir()) / "calypso" / "native-settings.json"


def load_record(path):
    """Return {key: value before Calypso}. None means it was never set."""
    try:
        record = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(record, dict) or not all(
        value in (None, True, False) for value in record.values()
    ):
        raise ValueError("unexpected content")
    return record


def save_record(path, record):
    if not record:
        path.unlink(missing_ok=True)
        try:
            path.parent.rmdir()
        except OSError:
            pass  # Missing, or holds other files.
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    os.replace(temporary, path)


def user_value(settings, key):
    value = settings.get_user_value(key)
    return None if value is None else value.get_boolean()


def hidden_items(settings, record):
    """Return items worth offering.

    An item that Calypso once showed and is hidden again was hidden by the user,
    so it is left out.
    """
    available = settings.props.settings_schema
    return [
        key
        for key in ITEMS
        if available.has_key(key)
        and settings.is_writable(key)
        and not settings.get_boolean(key)
        and key not in record
    ]


def show(settings, keys, path):
    record = load_record(path)
    record.update({key: user_value(settings, key) for key in keys})
    # Saved first, so that an interruption cannot leave a change we can't undo.
    save_record(path, record)
    for key in keys:
        settings.set_boolean(key, True)
    Gio.Settings.sync()


def restore(settings, path):
    """Undo Calypso's changes, except where the user has changed them since."""
    for key, before in load_record(path).items():
        if not settings.props.settings_schema.has_key(key):
            continue
        if user_value(settings, key) is not True:
            continue
        if before is None:
            settings.reset(key)
        else:
            settings.set_boolean(key, before)
    Gio.Settings.sync()
    save_record(path, {})


def offer(settings, path):
    keys = hidden_items(settings, load_record(path))
    if not keys:
        return
    print("\nNemo has these menu items built in, but hides them:")
    for key in keys:
        print(f"  - {ITEMS[key]}")
    print("Uninstalling Calypso hides them again.")
    try:
        answer = input("Show them in the right-click menu? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        show(settings, keys, path)
        print("Done. You can change this in Nemo: Edit > Preferences > Context Menus.")
    else:
        print("Nothing was changed.")


def main(command):
    path = record_path()
    settings = open_settings()
    if settings is None:
        if command == "restore" and path.exists():
            print(f"Nemo's settings were not found. Kept {path}.", file=sys.stderr)
            return 1
        return 0
    try:
        {"offer": offer, "restore": restore}[command](settings, path)
    except (OSError, ValueError) as error:
        print(f"Could not use {path}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1:] not in (["offer"], ["restore"]):
        sys.exit("Usage: native_settings.py offer|restore")
    sys.exit(main(sys.argv[1]))
