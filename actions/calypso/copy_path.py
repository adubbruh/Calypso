#!/usr/bin/python3 -B
"""Copy the paths given as arguments to the clipboard, one per line.

Installed by Calypso and run by calypso-copy-path.nemo_action.
"""

import sys

from dialogs import NO_PATH, show_error
from gi.repository import Gdk, Gtk


class CopyError(Exception):
    """A problem to explain to the user."""


def clipboard_text(paths):
    # Nemo passes an empty argument for items that have no local path.
    if not paths or not all(paths):
        raise CopyError(NO_PATH)
    text = "\n".join(paths)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise CopyError(
            "A selected name contains characters that are not valid text. "
            "Rename the item and try again."
        ) from None
    return text


def copy(text):
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text(text, -1)

    # On X11 copied text disappears when the program that owns it exits.
    # Cinnamon's clipboard manager can take it over. Without a manager, stay
    # until something else is copied.
    if clipboard.get_display().supports_clipboard_persistence():
        clipboard.store()
        return
    own_window = Gdk.selection_owner_get(Gdk.SELECTION_CLIPBOARD)

    def on_owner_change(_clipboard, event):
        if event.owner != own_window:
            Gtk.main_quit()

    clipboard.connect("owner-change", on_owner_change)
    Gtk.main()


def main():
    if not Gtk.init_check(sys.argv[:1])[0]:
        print("Copy File Path needs a graphical session.", file=sys.stderr)
        return 1
    try:
        copy(clipboard_text(sys.argv[1:]))
    except CopyError as error:
        show_error("Copy File Path", "Could not copy the file path", str(error))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
