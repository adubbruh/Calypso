"""Messages shared by Calypso's actions. Installed by Calypso."""

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

NO_PATH = (
    "A selected item has no file path. It may be in the Trash or on a "
    "network location that is not available as a folder."
)


def show_error(title, heading, message):
    dialog = Gtk.MessageDialog(
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.CLOSE,
        text=heading,
        secondary_text=message,
        title=title,
    )
    dialog.run()
    dialog.destroy()
