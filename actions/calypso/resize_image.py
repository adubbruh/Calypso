#!/usr/bin/python3 -B
"""Save resized copies of images.

Installed by Calypso and run by calypso-resize-image.nemo_action with the ID of
Nemo's window, followed by the selected paths.
"""

import os
import sys

import preferences
from dialogs import attach_to_window, display
from gi.repository import Gtk
from image_batch import (
    ImageDialog,
    count,
    images,
    inspect_all,
    report,
    run,
    selection,
)

TITLE = "Resize Image"
PRESETS = {"Small": 1280, "Medium": 1920, "Large": 2560}
DEFAULT_PERCENT = 50
LARGEST_SIDE = 20000


class ResizeDialog(ImageDialog):
    def __init__(self, infos):
        super().__init__(TITLE, "image-x-generic", "_Resize")
        chosen = preferences.load()
        self.infos = infos
        self.single = len(infos) == 1
        self.linking = False
        width, height = infos[0].size
        if self.single:
            name = display(os.path.basename(infos[0].path))
            self.add_heading(f"Resize “{name}” ({width} × {height} pixels)")
        else:
            self.add_heading(f"Resize {count(len(infos))}")

        self.size = Gtk.ComboBoxText()
        for name, side in PRESETS.items():
            self.size.append(name, f"{name}: up to {side} pixels")
        self.size.append("percent", "Percentage")
        self.size.append("custom", "Custom")
        size = chosen["resize-size"]
        shrinks = any(max(info.size) > PRESETS.get(size, 0) for info in infos)
        self.size.set_active_id(size if shrinks else "percent")
        self.add_row(1, "_Size:", self.size)

        self.percent = self.number(DEFAULT_PERCENT, 1000)
        self.percent_row = self.row(self.percent, Gtk.Label(label="percent"))
        self.add_row(2, "", self.percent_row)

        self.width = self.number(width, LARGEST_SIDE)
        self.height = self.number(height, LARGEST_SIDE)
        self.custom_row = self.row(
            self.mnemonic("_Width", self.width),
            self.width,
            self.mnemonic("_Height", self.height),
            self.height,
            Gtk.Label(label="pixels"),
        )
        self.add_row(3, "", self.custom_row)
        self.keep = Gtk.CheckButton(
            label="_Keep proportions", use_underline=True, active=True
        )
        self.add_row(4, "", self.keep)

        self.remove_metadata = self.add_metadata_checkbox(5, chosen["remove-metadata"])
        self.preview = self.path_label()
        self.add_row(6, "New file:" if self.single else "New files:", self.preview)
        self.add_row(7, "", self.message)
        self.form.show_all()

        self.size.connect("changed", self.update)
        self.percent.connect("value-changed", self.update)
        self.width.connect("value-changed", self.on_side_changed, self.height, 0)
        self.height.connect("value-changed", self.on_side_changed, self.width, 1)
        self.keep.connect("toggled", self.on_keep_toggled)
        self.update()

    @staticmethod
    def number(value, largest):
        number = Gtk.SpinButton.new_with_range(1, largest, 1)
        number.set_value(value)
        number.set_activates_default(True)
        return number

    @staticmethod
    def row(*widgets):
        row = Gtk.Box(spacing=6)
        for widget in widgets:
            row.add(widget)
        return row

    @staticmethod
    def mnemonic(text, widget):
        return Gtk.Label(label=text, use_underline=True, mnemonic_widget=widget)

    def on_side_changed(self, changed, other, side):
        """Keep one image's proportions while the numbers change."""
        if self.linking:
            return
        if self.single and self.keep.get_active():
            size = self.infos[0].size
            self.linking = True
            other.set_value(round(changed.get_value() * size[1 - side] / size[side]))
            self.linking = False
        self.update()

    def on_keep_toggled(self, _button):
        self.on_side_changed(self.width, self.height, 0)

    def rule(self):
        """Return a function from an image's size to its new size."""
        choice = self.size.get_active_id()
        if choice in PRESETS:
            box = (PRESETS[choice], PRESETS[choice])
        elif choice == "percent":
            factor = self.percent.get_value() / 100
            return lambda size: images.scaled(size, factor)
        else:
            box = (self.width.get_value_as_int(), self.height.get_value_as_int())
            if self.single or not self.keep.get_active():
                return lambda _size: box
        return lambda size: images.fit_within(size, box)

    def todo(self):
        rule = self.rule()
        return [info for info in self.infos if rule(info.size) != info.size]

    def update(self, *_):
        choice, todo, rule = self.size.get_active_id(), self.todo(), self.rule()
        self.percent_row.set_visible(choice == "percent")
        self.custom_row.set_visible(choice == "custom")
        self.keep.set_visible(choice == "custom")
        self.accept.set_sensitive(bool(todo))
        self.show_message(choice, todo, rule)
        if todo:
            names = [images.resized_name(i.path, rule(i.size)) for i in todo]
            self.show_new_names(names, todo[0].path)
        else:
            self.preview.set_text("")

    def show_message(self, choice, todo, rule):
        skipped = len(self.infos) - len(todo)
        exact = choice == "percent" or (choice == "custom" and self.single)
        if not todo:
            text = "That is the current size." if exact else "Already this small."
            self.set_message(text, True)
        elif skipped:
            verb = "is" if skipped == 1 else "are"
            text = f"{count(skipped)} {verb} already this small and will be skipped."
            self.set_message(text, False)
        elif any(max(rule(i.size)) > max(i.size) for i in todo):
            self.set_message("Enlarged images may look blurry.", False)
        elif choice == "custom" and not self.single and self.keep.get_active():
            self.set_message("Each image is shrunk to fit within this size.", False)
        else:
            self.set_message("", False)


def main():
    selected = selection(TITLE)
    if selected is None:
        return 1
    xid, paths = selected
    infos, problems = inspect_all(paths)
    if not infos:
        return report(TITLE, problems, xid)
    dialog = ResizeDialog(infos)
    attach_to_window(dialog, xid)
    accepted = dialog.run() == Gtk.ResponseType.OK
    rule, remove = dialog.rule(), dialog.remove_metadata.get_active()
    todo = [info.path for info in dialog.todo()]
    dialog.destroy()
    if not accepted:
        return 0

    def work(path):
        images.resize(path, rule, remove)

    return run(TITLE, "Resizing", todo, work, xid, problems)


if __name__ == "__main__":
    sys.exit(main())
