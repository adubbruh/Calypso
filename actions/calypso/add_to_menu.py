#!/usr/bin/python3 -B
"""Add an AppImage to the application menu.

Installed by Calypso and run by calypso-add-to-menu.nemo_action with the ID of
Nemo's window, followed by the selected path.
"""

import os
import sys
import tempfile

import appimage
import gi
import menu_entry
from dialogs import NO_PATH, FormDialog, attach_to_window, show_error, show_message
from make_executable import make_executable

gi.require_version("XApp", "1.0")
from gi.repository import GLib, Gtk, XApp  # noqa: E402

TITLE = "Add to Application Menu"
GENERIC_ICON = "application-x-executable"


class AddDialog(FormDialog):
    def __init__(self, path, details, icon):
        super().__init__(TITLE, "list-add", "_Add to Menu")
        self.path = path
        self.details = details
        self.entries = menu_entry.menu_entries()
        self.replaces = None
        self.added = False
        self.needs_login = False
        self.problems = []

        self.icon = XApp.IconChooserButton(
            icon=icon,
            icon_size=Gtk.IconSize.DIALOG,
            halign=Gtk.Align.START,
            tooltip_text="Choose a different icon",
        )
        self.add_row(0, "_Icon:", self.icon)

        self.name = Gtk.Entry(
            text=self.suggested_name(),
            activates_default=True,
            hexpand=True,
            truncate_multiline=True,
        )
        self.add_row(1, "_Name:", self.name)

        self.category = Gtk.ComboBoxText()
        for label in menu_entry.CATEGORIES:
            self.category.append(label, label)
        self.category.set_active_id(menu_entry.category_from(details.categories))
        self.add_row(2, "Ca_tegory:", self.category)

        program = self.path_label()
        program.set_text(path)
        program.set_tooltip_text(path)
        self.add_row(3, "Program:", program)

        self.shortcut = self.checkbox("Also create a _desktop shortcut", False)
        self.add_row(4, "", self.shortcut)
        self.allow = self.checkbox("Allow this file to _run as a program", True)
        self.add_row(5, "", self.allow)
        self.replace = self.checkbox("", True)
        self.add_row(6, "", self.replace)
        self.add_row(7, "", self.message)
        self.form.show_all()
        self.allow.set_visible(not os.access(path, os.X_OK))

        self.name.connect("changed", self.update)
        self.allow.connect("toggled", self.update)
        self.replace.connect("toggled", self.update)
        self.connect("response", self.on_response)
        self.update()
        self.name.grab_focus()

    @staticmethod
    def checkbox(label, active):
        return Gtk.CheckButton(label=label, use_underline=True, active=active)

    def suggested_name(self):
        """Avoid the name of a version installed some other way."""
        name = self.details.name
        taken = any(
            not e.ours and e.name.casefold() == name.casefold() for e in self.entries
        )
        return f"{name} (AppImage)" if taken else name

    def update(self, *_):
        name = self.name.get_text().strip()
        self.replaces, problem = menu_entry.find_existing(name, self.path, self.entries)
        hint = ""
        if self.replaces:
            old = self.replaces.name.replace("_", "__")
            self.replace.set_label(f"Re_place “{old}”, which is already in the menu")
            if not self.replace.get_active():
                problem = "Choose another name, or replace the existing entry."
                if self.replaces.command == os.path.realpath(self.path):
                    problem = "This file is already in the menu."
        self.replace.set_visible(self.replaces is not None)
        if not name:
            problem = ""
        elif not problem and self.allow.get_visible() and not self.allow.get_active():
            problem = "The file must be allowed to run before it can be added."
        elif not problem and not appimage.can_read():
            hint = "Install “squashfs-tools” to detect names and icons."
        self.set_message(problem or hint, bool(problem))
        self.accept.set_sensitive(bool(name) and not problem)

    def on_response(self, _dialog, response):
        if response == Gtk.ResponseType.OK:
            # Things may have changed since the window opened.
            self.entries = menu_entry.menu_entries()
            self.update()
            if not self.accept.get_sensitive():
                return
            try:
                self.add_entry()
            except (OSError, GLib.Error) as error:
                text = getattr(error, "strerror", None) or error
                self.set_message(f"Could not add it: {text}", True)
                return
        Gtk.main_quit()

    def add_entry(self):
        if self.allow.get_visible():
            make_executable(self.path)
            self.allow.hide()
        name = self.name.get_text().strip()
        # Cinnamon only watches this folder if it was there at login.
        self.needs_login = not menu_entry.applications_folder().is_dir()
        entry = menu_entry.add(
            name,
            self.path,
            self.icon.get_icon() or GENERIC_ICON,
            menu_entry.categories_for(
                self.category.get_active_id(), self.details.categories
            ),
            self.details,
            self.replaces,
        )
        self.added = True
        try:
            updated = self.replaces and menu_entry.update_desktop_shortcuts(
                self.replaces, entry
            )
            if self.shortcut.get_active() and not updated:
                menu_entry.add_desktop_shortcut(entry, name)
        except OSError as error:
            text = error.strerror or error
            self.problems.append(f"The desktop shortcut could not be saved: {text}.")


def save_icon(details, folder):
    """Return a path or name that the icon button can show."""
    if details.icon:
        path = os.path.join(folder, "icon.png")
        try:
            with open(path, "wb") as file:
                file.write(menu_entry.icon_to_png(details.icon))
            return path
        except (GLib.Error, AttributeError):
            pass  # Not an image that can be shown.
    return GENERIC_ICON


def main():
    xid, path = (sys.argv[1:3] + ["", ""])[:2]
    if not Gtk.init_check(sys.argv[:1])[0]:
        print(f"{TITLE} needs a graphical session.", file=sys.stderr)
        return 1
    try:
        if not path:
            raise OSError(NO_PATH)
        try:
            path.encode("utf-8")
        except UnicodeEncodeError:
            raise OSError(
                "Its name or folder contains characters that are not valid text. "
                "Rename it and try again."
            ) from None
        details = appimage.read(path)
    except OSError as error:
        show_error(TITLE, "Could not read the file", error.strerror or str(error), xid)
        return 1

    with tempfile.TemporaryDirectory(prefix="calypso-") as folder:
        dialog = AddDialog(path, details, save_icon(details, folder))
        attach_to_window(dialog, xid)
        dialog.present()
        Gtk.main()
        name, category = dialog.name.get_text().strip(), dialog.category.get_active_id()
        shortcut = dialog.shortcut.get_active() and not dialog.problems
        # Not destroyed: XApp's icon button crashes then, if its window was opened.
        dialog.hide()
    if not dialog.added:
        return 0
    lines = [f"You can find it under {category}."]
    if shortcut:
        lines.append("There is also a shortcut on your desktop.")
    if dialog.needs_login:
        lines.append("This is your first one, so it will appear after you next log in.")
    lines += dialog.problems
    lines.append("\nKeep the file where it is. If you move it, add it again.")
    kind = Gtk.MessageType.WARNING if dialog.problems else Gtk.MessageType.INFO
    show_message(TITLE, f"“{name}” is in the menu", "\n".join(lines), kind, xid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
