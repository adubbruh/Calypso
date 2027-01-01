"""Windows and messages shared by Calypso's actions. Installed by Calypso."""

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkX11, Gio, Gtk, Pango  # noqa: E402

NO_PATH = (
    "A selected item has no file path. It may be in the Trash or on a "
    "network location that is not available as a folder."
)


def attach_to_window(dialog, xid):
    """Keep the dialog above Nemo's window. Only possible on X11."""
    display = Gdk.Display.get_default()
    if not xid.isdigit() or xid == "0":
        return
    if not isinstance(display, GdkX11.X11Display):
        return
    window = GdkX11.X11Window.foreign_new_for_display(display, int(xid))
    if window is not None:
        dialog.realize()
        dialog.get_window().set_transient_for(window)


def show_message(title, heading, message, kind, xid="", icons=()):
    """Show a message. The first available name in icons replaces the usual icon."""
    dialog = Gtk.MessageDialog(
        message_type=kind,
        buttons=Gtk.ButtonsType.CLOSE,
        text=heading,
        secondary_text=message,
        title=title,
    )
    if icons:
        icon = Gio.ThemedIcon.new_from_names(icons)
        image = Gtk.Image.new_from_gicon(icon, Gtk.IconSize.DIALOG)
        image.set_valign(Gtk.Align.START)  # As GTK places its own icon.
        image.show()
        dialog.set_image(image)
    attach_to_window(dialog, xid)
    dialog.run()
    dialog.destroy()


def show_success(title, heading, message, xid=""):
    # A checkmark. Mint's themes have the first one, and GTK's own has the second.
    icons = ["emblem-default", "emblem-ok-symbolic"]
    show_message(title, heading, message, Gtk.MessageType.INFO, xid, icons)


def show_error(title, heading, message, xid=""):
    show_message(title, heading, message, Gtk.MessageType.ERROR, xid)


class FormDialog(Gtk.Dialog):
    """A form with Cancel, an action button that Enter presses, and a message."""

    def __init__(self, title, icon_name, action):
        super().__init__(title=title, resizable=False, icon_name=icon_name)
        self.cancel = self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        self.accept = self.add_button(action, Gtk.ResponseType.OK)
        self.accept.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        self.set_border_width(6)
        self.form = Gtk.Grid(row_spacing=6, column_spacing=12, border_width=6)
        self.get_content_area().add(self.form)
        # Always takes up a line, so the window does not jump while typing.
        self.message = self.label("")
        self.connect("delete-event", lambda *_: True)  # Handled as a response.

    @staticmethod
    def label(text):
        return Gtk.Label(
            label=text,
            xalign=0,
            ellipsize=Pango.EllipsizeMode.MIDDLE,
            width_chars=52,  # Fixed, so the window does not resize while typing.
            max_width_chars=52,
        )

    def path_label(self):
        label = self.label("")
        label.get_style_context().add_class("dim-label")
        return label

    def add_row(self, row, title, widget):
        """Add a widget with its title, which may contain an underlined letter."""
        if title:
            label = Gtk.Label(label=title, use_underline=True, halign=Gtk.Align.END)
            label.set_mnemonic_widget(widget)
            self.form.attach(label, 0, row, 1, 1)
        self.form.attach(widget, 1, row, 1, 1)

    def set_message(self, text, is_error):
        self.message.set_text(text)
        self.message.set_tooltip_text(text)
        style = self.message.get_style_context()
        style.remove_class("error")
        if text and is_error:
            style.add_class("error")
