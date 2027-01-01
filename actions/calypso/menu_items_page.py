"""The page that turns menu items on and off. Installed by Calypso."""

import os
import subprocess
import threading

import menu_items
import menu_layout
from dialogs import show_error
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

ORIGINS = {
    menu_items.NEMO: "Built into Nemo",
    menu_items.CALYPSO: "Calypso action",
    menu_items.ACTION: "Action from another program",
    menu_items.EXTENSION: "Nemo extension",
}
# GTK switches are only on or off. An item that is on in only some places gets a
# lighter switch with the knob in the middle.
STYLE = b"""
switch.partly-on, switch.partly-on:checked, switch.partly-on:disabled {
  min-width: 48px;
  min-height: 20px;
  border: 2px solid transparent;
  border-radius: 99px;
  background-clip: padding-box;
  background-color: alpha(@theme_selected_bg_color, 0.45);
  background-image: radial-gradient(circle 8px at center,
    @theme_base_color 0, @theme_base_color 7px, transparent 8px);
  background-size: 100% 100%;
  color: transparent;
}
switch.partly-on slider {
  background: none;
  border-color: transparent;
  box-shadow: none;
}
switch.partly-on image { opacity: 0; }
button.choose-places { min-height: 0; padding: 2px 6px; }
"""
# The same command as in Nemo's own Preferences window.
RESTART = ["sh", "-c", "nemo --quit && sleep 1 && exec nemo"]


def small_label(**options):
    label = Gtk.Label(xalign=0, wrap=True, no_show_all=True, **options)
    label.get_style_context().add_class("dim-label")
    attributes = Pango.AttrList()
    attributes.insert(Pango.attr_scale_new(0.9))
    label.set_attributes(attributes)
    return label


class ItemRow(Gtk.Box):
    """One menu item with its switch."""

    def __init__(self, item, page):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.item, self.page = item, page
        self.updating = False
        self.separator = Gtk.Separator()
        self.add(self.separator)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        name = item.name.rstrip(".…") or item.name
        text.add(Gtk.Label(label=name, xalign=0, wrap=True))
        self.description = small_label()
        self.details = small_label(selectable=True, can_focus=False)
        self.details.set_text(self.technical_details())
        text.add(self.description)
        text.add(self.details)

        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.get_accessible().set_name(name)
        self.switch.connect("notify::active", self.on_switched)
        line = Gtk.Box(spacing=12, margin=8, margin_start=14, margin_end=14)
        line.pack_start(text, True, True, 0)
        line.pack_end(self.switch, False, False, 0)
        clickable = Gtk.EventBox(child=line)
        clickable.connect("button-release-event", self.on_clicked)
        self.add(clickable)

        self.places = {}
        if len(item.switches) > 1:
            line.pack_end(self.add_places(name), False, False, 0)
        self.show_all()
        self.update()

    def technical_details(self):
        item = self.item
        if item.origin == menu_items.NEMO:
            names = " and ".join(switch.key for switch in item.switches.values())
        else:
            names = os.path.basename(item.source)
        return f"{ORIGINS[item.origin]}: {names}"

    def add_places(self, name):
        """Add a choice for each place. Returns the button that shows them."""
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4,
            margin_start=30,
            margin_bottom=10,
        )
        for place, switch in self.item.switches.items():
            check = Gtk.CheckButton(label=place, sensitive=not switch.locked)
            check.set_halign(Gtk.Align.START)
            check.connect("toggled", self.on_place_toggled, switch)
            self.places[place] = check
            box.add(check)
        revealer = Gtk.Revealer(child=box)
        self.add(revealer)
        arrow = Gtk.Image.new_from_icon_name("pan-end-symbolic", Gtk.IconSize.BUTTON)
        button = Gtk.Button(
            image=arrow,
            relief=Gtk.ReliefStyle.NONE,
            valign=Gtk.Align.CENTER,
            tooltip_text="Choose where this appears",
        )
        button.get_style_context().add_class("choose-places")
        button.get_accessible().set_name(f"Choose where {name} appears")

        # Remembered by the page, because rows are made again when actions change.
        expanded, key = self.page.expanded, self.item.source

        def show():
            revealer.set_reveal_child(key in expanded)
            icon = "pan-down-symbolic" if key in expanded else "pan-end-symbolic"
            arrow.set_from_icon_name(icon, Gtk.IconSize.BUTTON)

        def on_arrow_clicked(_button):
            expanded.symmetric_difference_update({key})
            show()

        button.connect("clicked", on_arrow_clicked)
        show()
        return button

    def update(self):
        """Show what Nemo's settings say now."""
        item, state = self.item, self.item.state
        self.updating = True
        self.switch.set_active(state is not False)
        for place, check in self.places.items():
            check.set_active(item.switches[place].get())
        self.updating = False

        lines = [item.description] if item.description else []
        tooltip = None
        style = self.switch.get_style_context()
        if state is None:
            style.add_class("partly-on")
            on = [place for place, switch in item.switches.items() if switch.get()]
            # "On files and folders" becomes "Only on files and folders".
            where = " and ".join(place[0].lower() + place[1:] for place in on)
            lines.append(f"Only {where}")
            tooltip = "Turned on in some places. Click to turn it on everywhere"
        else:
            style.remove_class("partly-on")
        if item.locked:
            tooltip = "Your administrator has locked this setting"
        self.switch.set_sensitive(not item.locked)
        self.switch.set_tooltip_text(tooltip)
        self.switch.get_accessible().set_description(lines[-1] if state is None else "")
        self.description.set_text("\n".join(lines))
        self.description.set_visible(bool(lines))

    def on_clicked(self, _box, event):
        """Make the whole row work like its switch."""
        if event.button == Gdk.BUTTON_PRIMARY and self.switch.get_sensitive():
            self.switch.set_active(not self.switch.get_active())

    def on_switched(self, *_):
        if not self.updating:
            # An item that is partly on is turned on everywhere first.
            on = self.item.state is None or self.switch.get_active()
            self.change(lambda: self.item.set(on))

    def on_place_toggled(self, check, switch):
        if not self.updating:
            self.change(lambda: switch.set(check.get_active()))

    def change(self, action):
        try:
            action()
        except OSError as error:
            show_error(
                "Calypso Settings",
                f"Could not change “{self.item.name}”",
                f"Calypso could not save its record: {error.strerror}.",
            )
        self.update()


class Group(Gtk.Box):
    """A heading and its items in a frame."""

    def __init__(self, title, rows):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.rows = rows
        heading = Gtk.Label(xalign=0)
        heading.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        self.add(heading)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for row in rows:
            box.add(row)
        frame = Gtk.Frame(child=box)
        frame.get_style_context().add_class("view")
        self.add(frame)
        heading.show()
        box.show()
        frame.show()

    def filter(self, text):
        found = [row for row in self.rows if row.item.matches(text)]
        for row in self.rows:
            row.set_visible(row in found)
            row.separator.set_visible(row in found[1:])
        self.set_visible(bool(found))
        return bool(found)


class MenuItemsPage(Gtk.Box):
    def __init__(self, settings=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.settings = settings or menu_items.Settings()
        self.groups, self.expanded = [], set()
        self.extensions = ""  # Found later, because that can take a moment.
        self.rebuild_timer = 0

        screen = Gdk.Screen.get_default()
        style = Gtk.CssProvider()
        style.load_from_data(STYLE)
        Gtk.StyleContext.add_provider_for_screen(
            screen, style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self.search = Gtk.SearchEntry(placeholder_text="Search menu items")
        self.search.connect("search-changed", self.filter)
        self.search.connect("stop-search", lambda entry: entry.set_text(""))
        self.show_details = Gtk.CheckButton(
            label="Show _technical details",
            use_underline=True,
            tooltip_text="Shows where each item comes from",
        )
        self.show_details.connect("toggled", self.on_details_toggled)
        top = Gtk.Box(spacing=12, margin=12)
        top.pack_start(self.search, True, True, 0)
        top.add(self.show_details)
        self.add(top)

        self.list = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=22,
            margin=20,
            margin_top=8,
        )
        self.nothing = Gtk.Label(no_show_all=True, margin_top=40, wrap=True)
        self.nothing.get_style_context().add_class("dim-label")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.add(self.nothing)
        content.add(self.list)
        self.scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scrolled.add(content)
        # Scrolls along when moving through the switches with Tab.
        content.set_focus_vadjustment(self.scrolled.get_vadjustment())
        self.pack_start(self.scrolled, True, True, 0)
        self.add_restart_bar()

        self.rebuild()
        self.watch()
        threading.Thread(target=self.find_extensions, daemon=True).start()

    # Finding the items

    def find_extensions(self):
        output = menu_items.list_extensions()
        GLib.idle_add(self.on_extensions_found, output)

    def on_extensions_found(self, output):
        self.extensions = output
        if output:
            self.rebuild()

    def rebuild(self):
        """Make all rows again, after actions or extensions have changed."""
        self.rebuild_timer = 0
        position = self.scrolled.get_vadjustment().get_value()
        for group in self.groups:
            group.destroy()
        items = [
            *menu_items.built_in_items(self.settings),
            *menu_items.action_items(self.settings),
            *menu_items.extension_items(self.settings, self.extensions),
        ]
        self.groups = [
            Group(title, [ItemRow(item, self) for item in members])
            for title, members in menu_items.grouped(items)
        ]
        for group in self.groups:
            self.list.add(group)
        self.on_details_toggled()
        self.filter()
        GLib.idle_add(self.scrolled.get_vadjustment().set_value, position)
        return GLib.SOURCE_REMOVE

    def watch(self):
        """Notice changes made elsewhere while the window is open."""
        for settings in self.settings.opened.values():
            if settings is not None:
                settings.connect("changed", self.on_settings_changed)
        layout = menu_layout.layout_path()
        self.monitors = []
        for path in [*menu_items.action_folders(), layout]:
            file = Gio.File.new_for_path(str(path))
            try:
                monitor = file.monitor(Gio.FileMonitorFlags.NONE, None)
            except GLib.Error:
                continue  # The list is still right when the window opens.
            monitor.connect("changed", self.on_files_changed)
            self.monitors.append(monitor)

    def on_settings_changed(self, *_):
        for group in self.groups:
            for row in group.rows:
                row.update()
        self.update_restart_bar()

    def on_files_changed(self, *_):
        # Files often change several at a time, such as when updating.
        if self.rebuild_timer:
            GLib.source_remove(self.rebuild_timer)
        self.rebuild_timer = GLib.timeout_add(300, self.rebuild)

    # Searching

    def filter(self, *_):
        text = self.search.get_text()
        found = [group.filter(text) for group in self.groups]
        self.nothing.set_text(f"No menu items match “{text.strip()}”")
        self.nothing.set_visible(not any(found))

    def on_details_toggled(self, *_):
        for group in self.groups:
            for row in group.rows:
                row.details.set_visible(self.show_details.get_active())

    def on_key_press(self, event):
        """Start searching when the user types, or presses Ctrl+F."""
        control = event.state & Gdk.ModifierType.CONTROL_MASK
        if control and event.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search.grab_focus()
            return True
        if self.search.is_focus() or event.keyval == Gdk.KEY_space:
            return False  # Space is for the switch that has the focus.
        if self.search.handle_event(event):
            self.search.grab_focus_without_selecting()
            return True
        return False

    # Restarting Nemo

    def add_restart_bar(self):
        self.restart = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        box = Gtk.Box(spacing=12, margin=10, margin_start=20, margin_end=12)
        text = "Extension changes appear after Nemo restarts."
        box.pack_start(Gtk.Label(label=text, xalign=0, wrap=True), True, True, 0)
        button = Gtk.Button(label="_Restart Nemo...", use_underline=True)
        button.connect("clicked", self.on_restart_clicked)
        box.add(button)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.add(Gtk.Separator())
        outer.add(box)
        self.restart.add(outer)
        self.add(self.restart)
        self.loaded = self.disabled_extensions()

    def disabled_extensions(self):
        plugins = self.settings.find(menu_items.PLUGINS, "disabled-extensions")
        return set(plugins.get_strv("disabled-extensions")) if plugins else set()

    def update_restart_bar(self):
        self.restart.set_reveal_child(self.disabled_extensions() != self.loaded)

    def on_restart_clicked(self, _button):
        dialog = Gtk.MessageDialog(
            transient_for=self.get_toplevel(),
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            text="Restart Nemo now?",
            secondary_text=(
                "All file manager windows will close. If files are being copied or "
                "moved, let that finish first.\n\nOn the desktop, extension changes "
                "appear after you log in again."
            ),
            title="Restart Nemo",
        )
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("_Restart Nemo", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        accepted = dialog.run() == Gtk.ResponseType.OK
        dialog.destroy()
        if not accepted:
            return
        try:
            subprocess.Popen(RESTART, start_new_session=True)
        except OSError as error:
            show_error("Restart Nemo", "Could not restart Nemo", str(error))
            return
        self.loaded = self.disabled_extensions()
        self.update_restart_bar()
