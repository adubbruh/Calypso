#!/usr/bin/python3 -B
"""Group Calypso's image actions in a submenu, and undo that later.

Nemo has one layout file for all actions, and it belongs to the user. Only
Calypso's own entries are added to it or removed from it.

Installed by Calypso. install.sh runs "menu_layout.py offer" and uninstall.sh runs
"menu_layout.py restore".
"""

import json
import sys
from pathlib import Path

from gi.repository import GLib

SUBMENU = "Image Tools"
ACTIONS = [
    "calypso-convert-image.nemo_action",
    "calypso-resize-image.nemo_action",
    "calypso-rotate-left.nemo_action",
    "calypso-rotate-right.nemo_action",
]
NOT_UNDERSTOOD = "its contents were not understood"


def layout_path():
    return Path(GLib.get_user_config_dir()) / "nemo" / "actions-tree.json"


def record_path():
    return Path(GLib.get_user_state_dir()) / "calypso" / "menu-layout.json"


# Reading


def read_text(path):
    """Return the file's contents, or None if there is no file."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def parse(text):
    """Return the layout. Raises ValueError unless every part is as expected."""
    layout = json.loads(text)
    if not isinstance(layout, dict):
        raise ValueError(NOT_UNDERSTOOD)
    check_nodes(layout.get("toplevel"))
    return layout


def check_nodes(nodes):
    if not isinstance(nodes, list):
        raise ValueError(NOT_UNDERSTOOD)
    for node in nodes:
        if (
            not isinstance(node, dict)
            or not isinstance(node.get("uuid"), str)
            or node.get("type") not in ("action", "submenu", "separator")
        ):
            raise ValueError(NOT_UNDERSTOOD)
        if node["type"] == "submenu":
            check_nodes(node.get("children"))


def load_record(path):
    """Return what Calypso added, or None if it added nothing."""
    text = read_text(path)
    if text is None:
        return None
    record = json.loads(text)
    if (
        not isinstance(record, dict)
        or not isinstance(record.get("before"), (str, type(None)))
        or not isinstance(record.get("actions"), list)
    ):
        raise ValueError(NOT_UNDERSTOOD)
    return record


# Changing


def placed_actions(nodes):
    for node in nodes:
        if node["type"] == "action":
            yield node["uuid"]
        elif node["type"] == "submenu":
            yield from placed_actions(node["children"])


def action_labels(nodes):
    """Return (name, label) for the actions that the user renamed."""
    for node in nodes:
        if node["type"] == "submenu":
            yield from action_labels(node["children"])
        elif node["type"] == "action" and isinstance(node.get("user-label"), str):
            yield node["uuid"], node["user-label"]


def add_submenu(layout):
    """Add the actions that the user has not placed. Returns their names."""
    placed = set(placed_actions(layout["toplevel"]))
    missing = [name for name in ACTIONS if name not in placed]
    if missing:
        layout["toplevel"].append(
            {
                "uuid": unused_name(layout["toplevel"]),
                "type": "submenu",
                "user-label": SUBMENU,
                "user-icon": None,
                "children": [
                    {
                        "uuid": name,
                        "type": "action",
                        "user-label": None,
                        "user-icon": None,
                    }
                    for name in missing
                ],
            }
        )
    return missing


def unused_name(nodes):
    """Nemo confuses submenus that share a name."""
    names, name, number = {node["uuid"] for node in nodes}, SUBMENU, 2
    while name in names:
        name, number = f"{SUBMENU} {number}", number + 1
    return name


def remove_actions(nodes, names):
    """Remove actions, and our submenu if that leaves it empty."""
    for node in list(nodes):
        if node["type"] == "action" and node["uuid"] in names:
            nodes.remove(node)
        elif node["type"] == "submenu" and node["children"]:
            remove_actions(node["children"], names)
            if not node["children"] and node["uuid"].startswith(SUBMENU):
                nodes.remove(node)


def write(path, text, expected):
    """Write the layout, unless it is no longer what was read."""
    if read_text(path) != expected:
        raise ValueError("another program changed it. Try again")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # In place, because Nemo does not notice a new file until it restarts.
    path.write_text(text, encoding="utf-8")


def add(path, record):
    before = read_text(path)
    layout = {"toplevel": []} if before is None else parse(before)
    added = add_submenu(layout)
    if not added:
        return False
    # Saved first, so that an interruption cannot leave a change we can't undo.
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"before": before, "actions": added}, indent=2) + "\n")
    try:
        write(path, json.dumps(layout, indent=2), before)
    except ValueError:
        remove_record(record)
        raise
    return True


def remove_record(path):
    path.unlink(missing_ok=True)
    try:
        path.parent.rmdir()
    except OSError:
        pass  # Missing, or holds other files.


def restore(path, record):
    """Remove what Calypso added. Keeps everything the user changed since."""
    added = load_record(record)
    if added is None:
        return
    current, before = read_text(path), added["before"]
    if current is not None:
        layout = parse(current)
        remove_actions(layout["toplevel"], added["actions"])
        original = {"toplevel": []} if before is None else parse(before)
        if layout == parse(current):
            pass  # The user has already removed it.
        elif layout != original:
            write(path, json.dumps(layout, indent=2), current)
        elif before is None:
            path.unlink()
        else:
            write(path, before, current)
    remove_record(record)


def offer(path, record):
    # Asked once. If the user later removes the submenu, it stays removed.
    if load_record(record) is not None:
        return
    text = read_text(path)
    if text is not None and set(ACTIONS) <= set(placed_actions(parse(text)["toplevel"])):
        return
    print(f"\nCalypso can group its image actions in a submenu called {SUBMENU}.")
    print("Your other actions, and any arrangement you made, stay as they are.")
    print("If Nemo's Preferences window is open, close it first.")
    try:
        answer = input("Group them? [Y/n] ").strip().lower()
    except EOFError:
        answer = "n"
    if answer in ("", "y", "yes"):
        add(path, record)
        print("Done. You can change this in Nemo: Edit > Preferences > Plugins.")
    else:
        print("The image actions appear in the main menu.")


def main(command):
    path = layout_path()
    try:
        {"offer": offer, "restore": restore}[command](path, record_path())
    except (OSError, ValueError) as error:
        print(f"Could not change {path}: {error}.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1:] not in (["offer"], ["restore"]):
        sys.exit("Usage: menu_layout.py offer|restore")
    sys.exit(main(sys.argv[1]))
