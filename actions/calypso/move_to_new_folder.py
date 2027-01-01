#!/usr/bin/python3 -B
"""Create a folder and move the selected items into it.

Installed by Calypso and run by calypso-move-to-new-folder.nemo_action with the
ID of Nemo's window, followed by the selected paths.
"""

import errno
import os
import shutil
import sys
import threading

import gi
from dialogs import NO_PATH, show_error

gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk, Pango  # noqa: E402

TITLE = "Move into New Folder"


# Moving files


class Stopped(Exception):
    """The user pressed Stop."""


class LeftBehind(Exception):
    """An item was copied in full, but its original could not be removed."""


class Outcome:
    def __init__(self, folder):
        self.folder = folder
        self.folder_removed = False
        self.moved = []
        self.failed = []  # (path, reason)
        self.left_behind = []  # (path, reason)

    @property
    def complete(self):
        return not self.failed and not self.left_behind


def without_nested(paths):
    """Drop items inside another selected folder. They move along with it."""
    folders = {p for p in paths if os.path.isdir(p) and not os.path.islink(p)}

    def is_nested(path):
        parent = os.path.dirname(path)
        while parent != path:
            if parent in folders:
                return True
            path, parent = parent, os.path.dirname(parent)
        return False

    return [path for path in dict.fromkeys(paths) if not is_nested(path)]


def reason(error):
    if isinstance(error, shutil.Error) and isinstance(error.args[0], list):
        source, _target, why = error.args[0][0]
        more = len(error.args[0]) - 1
        text = f"{display(os.path.basename(source))}: {why}"
        return f"{text} (and {more} more)" if more else text
    return getattr(error, "strerror", None) or str(error)


def copy_file(source, target, cancellable):
    flags = Gio.FileCopyFlags.NOFOLLOW_SYMLINKS | Gio.FileCopyFlags.ALL_METADATA
    try:
        Gio.File.new_for_path(source).copy(
            Gio.File.new_for_path(target), flags, cancellable, None
        )
    except GLib.Error as error:
        if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.CANCELLED):
            raise Stopped from None
        raise OSError(error.message) from None


def discard_copy(path):
    """Remove an incomplete copy that this program made."""
    if os.path.isdir(path) and not os.path.islink(path):
        for folder, _folders, _files in os.walk(path):
            os.chmod(folder, 0o700)  # Copies of read-only folders are read-only.
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.unlink(path)


def copy_then_remove(source, target, cancellable):
    """Move to another drive. The original goes only after a full copy."""
    is_folder = os.path.isdir(source) and not os.path.islink(source)
    if not os.access(os.path.dirname(source), os.W_OK | os.X_OK):
        raise PermissionError(
            errno.EACCES, "You do not have permission to remove it from its folder"
        )
    try:
        if is_folder:
            shutil.copytree(
                source,
                target,
                symlinks=True,
                copy_function=lambda s, t: copy_file(s, t, cancellable),
            )
        else:
            copy_file(source, target, cancellable)
            os.unlink(source)
    except (OSError, Stopped) as error:
        try:
            discard_copy(target)
        except OSError:
            raise OSError(
                f"{reason(error)}. An incomplete copy is in the new folder"
            ) from None
        raise
    if is_folder:
        try:
            shutil.rmtree(source)
        except OSError as error:
            raise LeftBehind(reason(error)) from None


def move_item(source, folder, cancellable):
    target = os.path.join(folder, os.path.basename(source))
    if os.path.lexists(target):
        raise OSError("Another selected item has the same name")
    try:
        os.rename(source, target)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        copy_then_remove(source, target, cancellable)


def move_items(paths, folder, cancellable, on_progress=lambda index, path: None):
    """Move paths into folder, which must be new. Carries on after a failure."""
    outcome = Outcome(folder)
    for index, path in enumerate(paths):
        on_progress(index, path)
        try:
            if cancellable.is_cancelled():
                raise Stopped
            move_item(path, folder, cancellable)
        except Stopped:
            outcome.failed.append((path, "Stopped before it was moved"))
        except LeftBehind as error:
            outcome.left_behind.append((path, str(error)))
        except OSError as error:
            outcome.failed.append((path, reason(error)))
        else:
            outcome.moved.append(path)
    if not outcome.moved and not outcome.left_behind:
        try:
            os.rmdir(folder)  # Only succeeds if it is empty.
            outcome.folder_removed = True
        except OSError:
            pass
    return outcome


# Checking and describing


def display(path):
    return os.fsencode(path).decode("utf-8", "replace")


def current_folder(paths):
    """Return the folder that holds all the items, or None if they differ."""
    parents = {os.path.dirname(path) for path in paths}
    return parents.pop() if len(parents) == 1 else None


def check(name, destination, paths):
    """Return (whether the folder can be created, message to show)."""
    if destination is None:
        return False, "Choose where to create the folder."
    if not os.path.isdir(destination):
        return False, "The chosen location is not available."
    if not os.access(destination, os.W_OK | os.X_OK):
        return False, "You do not have permission to create a folder here."
    inside = os.path.realpath(destination)
    for path in paths:
        if os.path.isdir(path) and not os.path.islink(path):
            real = os.path.realpath(path)
            if os.path.commonpath([real, inside]) == real:
                item = display(os.path.basename(path))
                return False, f"“{item}” cannot be moved into itself."
    if not name:
        return False, ""
    if name in (".", ".."):
        return False, f"“{name}” cannot be used as a folder name."
    if "/" in name:
        return False, "Folder names cannot contain “/”."
    if len(os.fsencode(name)) > 255:
        return False, "This name is too long."
    if os.path.lexists(os.path.join(destination, name)):
        return False, f"“{name}” already exists here. Choose another name."
    if name.startswith("."):
        return True, "Folders that start with “.” are hidden."
    return True, ""


def count(number):
    return "1 item" if number == 1 else f"{number} items"


def describe(outcome):
    """Return (heading, text) for a move that did not fully succeed."""
    total = len(outcome.moved) + len(outcome.failed) + len(outcome.left_behind)
    if outcome.folder_removed:
        heading = "Nothing was moved"
    elif outcome.failed:
        heading = f"{len(outcome.failed)} of {count(total)} not moved"
    else:
        heading = "Some originals could not be removed"

    def listing(title, lines):
        return title + "\n" + "\n".join(f"  • {line}" for line in lines)

    def with_reason(items):
        return [f"{display(os.path.basename(p))}: {why}" for p, why in items]

    parts = []
    if outcome.failed:
        parts.append(listing("Not moved:", with_reason(outcome.failed)))
    if outcome.left_behind:
        parts.append(
            listing(
                "Copied in full, but some of the original is still there:",
                with_reason(outcome.left_behind),
            )
        )
    if outcome.moved:
        names = [display(os.path.basename(path)) for path in outcome.moved]
        parts.append(listing("Moved:", names))
    if outcome.folder_removed:
        parts.append("The new folder was removed again.")
    else:
        parts.append(f"New folder: {display(outcome.folder)}")
    return heading, "\n\n".join(parts)


# Window


class MoveDialog(Gtk.Dialog):
    def __init__(self, paths):
        super().__init__(title=TITLE, resizable=False, icon_name="folder-new")
        self.paths = paths
        self.current = current_folder(paths)
        self.chosen = self.current
        self.cancellable = Gio.Cancellable()
        self.moving = False
        self.outcome = None
        self.error = None

        self.cancel = self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        self.create = self.add_button("Create & _Move", Gtk.ResponseType.OK)
        self.create.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        self.set_border_width(6)

        self.form = Gtk.Grid(
            row_spacing=6, column_spacing=12, border_width=6, width_request=420
        )
        if len(paths) == 1:
            subject = f"“{display(os.path.basename(paths[0]))}”"
        else:
            subject = count(len(paths))
        heading = self.label(f"Move {subject} into a new folder")
        heading.set_margin_bottom(6)
        self.form.attach(heading, 0, 0, 2, 1)

        self.name = Gtk.Entry(
            activates_default=True, hexpand=True, truncate_multiline=True
        )
        name_label = Gtk.Label(
            label="Folder _name:", use_underline=True, mnemonic_widget=self.name
        )
        self.form.attach(name_label, 0, 1, 1, 1)
        self.form.attach(self.name, 1, 1, 1, 1)

        self.in_current = Gtk.CheckButton(
            label="Create in current _folder",
            use_underline=True,
            active=self.current is not None,
            sensitive=self.current is not None,
        )
        self.form.attach(self.in_current, 1, 2, 1, 1)

        self.picker = Gtk.FileChooserButton(
            title="Choose Where to Create the Folder",
            action=Gtk.FileChooserAction.SELECT_FOLDER,
            hexpand=True,
        )
        if self.current is not None:
            self.picker.set_current_folder(self.current)
        picker_label = Gtk.Label(
            label="Create _in:", use_underline=True, mnemonic_widget=self.picker
        )
        picker_row = Gtk.Box(spacing=12)
        picker_row.pack_start(picker_label, False, False, 0)
        picker_row.pack_start(self.picker, True, True, 0)
        self.revealer = Gtk.Revealer(
            child=picker_row, reveal_child=self.current is None
        )
        self.form.attach(self.revealer, 1, 3, 1, 1)

        preview_label = Gtk.Label(label="New folder:", halign=Gtk.Align.END)
        self.preview = self.label("")
        self.preview.get_style_context().add_class("dim-label")
        self.form.attach(preview_label, 0, 4, 1, 1)
        self.form.attach(self.preview, 1, 4, 1, 1)

        # Always takes up a line, so the window does not jump while typing.
        self.message = self.label("")
        self.form.attach(self.message, 1, 5, 1, 1)

        self.progress = Gtk.ProgressBar(
            show_text=True, ellipsize=Pango.EllipsizeMode.MIDDLE, margin=6
        )
        self.progress.set_no_show_all(True)

        content = self.get_content_area()
        content.add(self.form)
        content.add(self.progress)
        content.show_all()

        self.name.connect("changed", self.update)
        self.in_current.connect("toggled", self.on_toggled)
        self.picker.connect("file-set", self.on_picked)
        self.connect("response", self.on_response)
        self.connect("delete-event", lambda *_: True)  # Handled as a response.
        self.update()
        self.name.grab_focus()

    @staticmethod
    def label(text):
        return Gtk.Label(
            label=text,
            xalign=0,
            ellipsize=Pango.EllipsizeMode.MIDDLE,
            width_chars=52,  # Fixed, so the window does not resize while typing.
            max_width_chars=52,
        )

    def destination(self):
        return self.current if self.in_current.get_active() else self.chosen

    def folder_name(self):
        return self.name.get_text().strip()

    def on_toggled(self, _button):
        self.revealer.set_reveal_child(not self.in_current.get_active())
        self.update()

    def on_picked(self, _picker):
        self.chosen = self.picker.get_filename()
        self.update()

    def update(self, *_):
        name, destination = self.folder_name(), self.destination()
        allowed, message = check(name, destination, self.paths)
        path = "" if destination is None else os.path.join(destination, name)
        self.preview.set_text(display(path))
        self.preview.set_tooltip_text(display(path))
        self.message.set_text(message)
        style = self.message.get_style_context()
        style.remove_class("error")
        if message and not allowed:
            style.add_class("error")
        self.create.set_sensitive(allowed)

    def on_response(self, _dialog, response):
        if self.moving:
            self.cancellable.cancel()
            self.cancel.set_sensitive(False)
        elif response == Gtk.ResponseType.OK:
            self.start()
        else:
            Gtk.main_quit()

    def start(self):
        # Things may have changed on disk since the last key press.
        self.update()
        if not self.create.get_sensitive():
            return
        folder = os.path.join(self.destination(), self.folder_name())
        try:
            os.mkdir(folder)  # Fails if anything is already there.
        except OSError as error:
            self.message.set_text(f"Could not create the folder: {reason(error)}")
            self.message.get_style_context().add_class("error")
            return
        self.moving = True
        self.form.set_sensitive(False)
        self.create.set_sensitive(False)
        self.cancel.set_label("_Stop")
        # Most moves are instant, so do not flash a progress bar.
        GLib.timeout_add(300, self.progress.show)
        threading.Thread(target=self.work, args=(folder,), daemon=True).start()

    def work(self, folder):
        try:
            self.outcome = move_items(
                self.paths,
                folder,
                self.cancellable,
                lambda *step: GLib.idle_add(self.on_progress, *step),
            )
        except Exception as error:  # A bug, but never fail silently.
            self.error = f"{error}\n\nCheck {display(folder)} for moved items."
        GLib.idle_add(Gtk.main_quit)

    def on_progress(self, index, path):
        total = len(self.paths)
        self.progress.set_fraction(index / total)
        name = display(os.path.basename(path))
        self.progress.set_text(f"Moving {index + 1} of {total}: {name}")


def attach_to_window(dialog, xid):
    """Keep the dialog above Nemo's window. Only possible on X11."""
    display_ = Gdk.Display.get_default()
    if not xid.isdigit() or xid == "0":
        return
    if not isinstance(display_, GdkX11.X11Display):
        return
    window = GdkX11.X11Window.foreign_new_for_display(display_, int(xid))
    if window is not None:
        dialog.realize()
        dialog.get_window().set_transient_for(window)


def show_outcome(outcome, xid):
    heading, text = describe(outcome)
    dialog = Gtk.MessageDialog(
        message_type=Gtk.MessageType.WARNING,
        buttons=Gtk.ButtonsType.CLOSE,
        text=f"<b>{heading}</b>",
        use_markup=True,
        title=TITLE,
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
    attach_to_window(dialog, xid)
    dialog.run()
    dialog.destroy()


def main():
    xid, paths = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if not Gtk.init_check(sys.argv[:1])[0]:
        print(f"{TITLE} needs a graphical session.", file=sys.stderr)
        return 1
    if not paths or not all(paths):
        show_error(TITLE, "Could not move the selection", NO_PATH)
        return 1
    dialog = MoveDialog(without_nested(paths))
    attach_to_window(dialog, xid)
    dialog.present()
    Gtk.main()
    dialog.destroy()
    if dialog.error:
        show_error(TITLE, "The move did not finish", dialog.error)
        return 1
    if dialog.outcome and not dialog.outcome.complete:
        show_outcome(dialog.outcome, xid)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
