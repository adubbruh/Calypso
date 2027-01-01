"""Windows and messages shared by Calypso's actions. Installed by Calypso."""

import os

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkX11, Gtk, Pango  # noqa: E402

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


def run_message(dialog, xid):
    attach_to_window(dialog, xid)
    dialog.run()
    dialog.destroy()


def show_success(title, heading, caution, xid=""):
    """Say that something worked, with a caution below it."""
    dialog = Gtk.MessageDialog(
        message_type=Gtk.MessageType.OTHER,  # No large icon beside the text.
        buttons=Gtk.ButtonsType.CLOSE,
        text=heading,
        secondary_text=caution,
        title=title,
    )
    icon = Gtk.Image(
        icon_name="dialog-warning",
        icon_size=Gtk.IconSize.LARGE_TOOLBAR,
        valign=Gtk.Align.CENTER,
    )
    # Some themes have a one-color icon, which takes the text color by default.
    style = Gtk.CssProvider()
    style.load_from_data(b"image { color: @warning_color; }")
    icon.get_style_context().add_provider(
        style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    # Put the icon beside GTK's own label, which keeps its native style.
    area = dialog.get_message_area()
    text = area.get_children()[1]
    area.remove(text)
    row = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
    row.add(icon)
    row.add(text)
    row.show_all()
    area.add(row)
    area.set_spacing(18)
    area.set_margin_top(12)
    run_message(dialog, xid)


def show_error(title, heading, message, xid=""):
    dialog = Gtk.MessageDialog(
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.CLOSE,
        text=heading,
        secondary_text=message,
        title=title,
    )
    run_message(dialog, xid)


def display(path):
    return os.fsencode(path).decode("utf-8", "replace")


def show_details(title, heading, text, xid=""):
    """Show a warning with text that may be long, such as a list of files."""
    dialog = Gtk.MessageDialog(
        message_type=Gtk.MessageType.WARNING,
        buttons=Gtk.ButtonsType.CLOSE,
        text=f"<b>{heading}</b>",
        use_markup=True,
        title=title,
    )
    details = Gtk.Label(
        label=text, xalign=0, selectable=True, wrap=True, width_chars=50
    )
    details.set_can_focus(False)
    details.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if text.count("\n") > 15:
        details = Gtk.ScrolledWindow(
            child=details,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            min_content_height=300,
        )
    dialog.get_message_area().add(details)
    details.show_all()
    run_message(dialog, xid)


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

    def add_heading(self, text):
        heading = self.label(text)
        heading.set_margin_bottom(6)
        self.form.attach(heading, 0, 0, 2, 1)

    def add_row(self, row, title, widget):
        """Add a widget with its title, which may contain an underlined letter.

        The title follows the widget when that is shown or hidden.
        """
        if title:
            label = Gtk.Label(label=title, use_underline=True, halign=Gtk.Align.END)
            label.set_mnemonic_widget(widget)
            widget.bind_property("visible", label, "visible")
            self.form.attach(label, 0, row, 1, 1)
        self.form.attach(widget, 1, row, 1, 1)

    def set_message(self, text, is_error):
        self.message.set_text(text)
        self.message.set_tooltip_text(text)
        style = self.message.get_style_context()
        style.remove_class("error")
        if text and is_error:
            style.add_class("error")
