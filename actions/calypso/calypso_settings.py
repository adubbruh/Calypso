#!/usr/bin/python3 -B
"""The Calypso Settings window. Installed by Calypso."""

import sys

import dialogs  # noqa: F401  Chooses the version of GTK.
from gi.repository import GLib, Gtk
from menu_items_page import MenuItemsPage

TITLE = "Calypso Settings"
# Name, title, icon and contents. A page without contents is not available yet.
PAGES = [
    ("items", "Menu Items", "view-list-symbolic", MenuItemsPage),
    ("features", "Features", "preferences-other-symbolic", None),
    ("arrange", "Arrange", "view-sort-ascending-symbolic", None),
]


class SettingsWindow(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(
            application=application,
            title=TITLE,
            icon_name="preferences-system",
            default_width=860,
            default_height=640,
        )
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        sidebar = Gtk.ListBox(width_request=170)
        sidebar.get_style_context().add_class("sidebar")
        sidebar.connect("row-selected", self.on_page_selected)
        for name, title, icon, create in PAGES:
            sidebar.add(self.sidebar_row(name, title, icon, create is not None))
            if create:
                self.stack.add_named(create(), name)

        box = Gtk.Box()
        box.add(sidebar)
        box.add(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        box.pack_start(self.stack, True, True, 0)
        self.add(box)
        self.connect("key-press-event", self.on_key_press)
        box.show_all()
        sidebar.select_row(sidebar.get_row_at_index(0))

    @staticmethod
    def sidebar_row(name, title, icon, available):
        content = Gtk.Box(spacing=10, margin=10)
        content.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
        content.add(Gtk.Label(label=title))
        row = Gtk.ListBoxRow(name=name, sensitive=available, child=content)
        if not available:
            row.set_tooltip_text("Not available yet")
        return row

    def on_page_selected(self, _sidebar, row):
        self.stack.set_visible_child_name(row.get_name())

    def on_key_press(self, _window, event):
        return self.stack.get_visible_child().on_key_press(event)


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="calypso.Settings")

    def do_activate(self):
        # Opening it again shows the window that is already there.
        window = self.get_active_window() or SettingsWindow(self)
        window.present()


if __name__ == "__main__":
    GLib.set_prgname("calypso-settings")  # Lets the panel find the menu entry.
    GLib.set_application_name(TITLE)
    sys.exit(Application().run(sys.argv[:1]))
