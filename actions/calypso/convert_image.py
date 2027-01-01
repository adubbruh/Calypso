#!/usr/bin/python3 -B
"""Save images in another format.

Installed by Calypso and run by calypso-convert-image.nemo_action with the ID of
Nemo's window, followed by the selected paths.
"""

import os
import sys

import preferences
from dialogs import attach_to_window, display
from gi.repository import Gdk, Gtk
from image_batch import (
    ImageDialog,
    count,
    images,
    inspect_all,
    report,
    run,
    selection,
)

TITLE = "Convert Image"
FORMATS = {
    "JPEG": "JPEG: small files, best for photos",
    "PNG": "PNG: exact copy, keeps transparency",
    "WEBP": "WebP: small files, keeps transparency",
}
NAMES = {"JPEG": "JPEG", "PNG": "PNG", "WEBP": "WebP"}


class ConvertDialog(ImageDialog):
    def __init__(self, infos):
        super().__init__(TITLE, "image-x-generic", "Con_vert")
        chosen = preferences.load()
        self.infos = infos
        self.add_heading(
            f"Convert “{display(os.path.basename(infos[0].path))}”"
            if len(infos) == 1
            else f"Convert {count(len(infos))}"
        )

        self.format = Gtk.ComboBoxText()
        for key, label in FORMATS.items():
            self.format.append(key, label)
        format = chosen["convert-format"]
        if format == "automatic" or all(info.format == format for info in infos):
            # Suggest a format that the images are not in yet.
            format = "PNG" if infos[0].format == "JPEG" else "JPEG"
        self.format.set_active_id(format)
        self.add_row(1, "_Format:", self.format)

        self.quality = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        self.quality.set_value(chosen["convert-quality"])
        self.quality.set_value_pos(Gtk.PositionType.RIGHT)
        self.quality.set_tooltip_text("Higher looks better, but makes larger files")
        self.add_row(2, "_Quality:", self.quality)

        self.background = Gtk.ColorButton(
            rgba=Gdk.RGBA(1, 1, 1, 1),
            title="Choose a Background Color",
            halign=Gtk.Align.START,
            tooltip_text="Fills transparent areas, which JPEG does not support",
        )
        self.add_row(3, "_Background:", self.background)

        self.remove_metadata = self.add_metadata_checkbox(4, chosen["remove-metadata"])
        self.preview = self.path_label()
        self.add_row(5, "New file:" if len(infos) == 1 else "New files:", self.preview)
        self.add_row(6, "", self.message)
        self.form.show_all()

        self.format.connect("changed", self.update)
        self.update()

    def update(self, *_):
        format = self.format.get_active_id()
        todo = self.todo()
        self.quality.set_visible(format != "PNG")
        self.background.set_visible(
            format == "JPEG" and any(info.transparent for info in todo)
        )
        self.accept.set_sensitive(bool(todo))
        skipped = len(self.infos) - len(todo)
        name = NAMES[format]
        if not todo:
            subject = "This image is" if skipped == 1 else "These images are"
            self.set_message(f"{subject} already in {name} format.", True)
            self.preview.set_text("")
            return
        verb = "is" if skipped == 1 else "are"
        self.set_message(
            f"{count(skipped)} {verb} already {name} and will be skipped."
            if skipped
            else "",
            False,
        )
        self.show_new_names(
            [images.converted_name(info.path, format) for info in todo], todo[0].path
        )

    def todo(self):
        format = self.format.get_active_id()
        return [info for info in self.infos if info.format != format]


def main():
    selected = selection(TITLE)
    if selected is None:
        return 1
    xid, paths = selected
    infos, problems = inspect_all(paths)
    if not infos:
        return report(TITLE, problems, xid)
    dialog = ConvertDialog(infos)
    attach_to_window(dialog, xid)
    accepted = dialog.run() == Gtk.ResponseType.OK
    format = dialog.format.get_active_id()
    quality = int(dialog.quality.get_value())
    color = dialog.background.get_rgba()
    background = tuple(round(c * 255) for c in (color.red, color.green, color.blue))
    remove = dialog.remove_metadata.get_active()
    todo = [info.path for info in dialog.todo()]
    dialog.destroy()
    if not accepted:
        return 0

    def work(path):
        images.convert(path, format, quality, background, remove)

    return run(TITLE, "Converting", todo, work, xid, problems)


if __name__ == "__main__":
    sys.exit(main())
