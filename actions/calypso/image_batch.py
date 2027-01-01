"""Run an image tool on a selection of files. Installed by Calypso."""

import os
import sys
import threading

from dialogs import (
    NO_PATH,
    FormDialog,
    attach_to_window,
    display,
    show_details,
    show_error,
)
from gi.repository import GLib, Gtk, Pango

try:
    import images
except ImportError:
    images = None


def count(number):
    return "1 image" if number == 1 else f"{number} images"


def selection(title):
    """Return (Nemo's window ID, paths) from the command line, or None."""
    if not Gtk.init_check(sys.argv[:1])[0]:
        print(f"{title} needs a graphical session.", file=sys.stderr)
        return None
    xid, paths = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    problem = ""
    if not paths or not all(paths):
        problem = NO_PATH
    elif images is None:
        problem = "Pillow is missing. Install the package “python3-pil” and try again."
    if problem:
        show_error(title, "Could not open the images", problem, xid)
        return None
    return xid, paths


def inspect_all(paths):
    """Return details of the usable images, and (path, problem) for the others."""
    usable, problems = [], []
    for path in paths:
        try:
            usable.append(images.inspect(path))
        except images.ImageError as error:
            problems.append((path, str(error)))
    return usable, problems


class ImageDialog(FormDialog):
    """Shared parts of the forms."""

    def add_metadata_checkbox(self, row, active):
        box = Gtk.CheckButton(
            label="Remove _metadata",
            use_underline=True,
            active=active,
            tooltip_text="Leaves out details such as location, date and camera",
        )
        self.add_row(row, "", box)
        return box

    def show_new_names(self, names, path):
        """Show what the first new file will be called, and how many follow."""
        text = display(os.path.basename(images.free_path(os.path.dirname(path), names[0])))
        if len(names) > 1:
            text += f", and {len(names) - 1} more"
        self.preview.set_text(text)
        self.preview.set_tooltip_text(text)


class Batch(Gtk.Dialog):
    """Works through the files, and shows progress if that takes a while."""

    def __init__(self, title, doing, paths, work):
        super().__init__(title=title, resizable=False, icon_name="image-x-generic")
        self.doing, self.paths, self.work = doing, paths, work
        self.problems = []
        self.stopped = False
        self.stop = self.add_button("_Stop", Gtk.ResponseType.CANCEL)
        self.set_border_width(6)
        self.progress = Gtk.ProgressBar(
            show_text=True,
            ellipsize=Pango.EllipsizeMode.MIDDLE,
            margin=12,
            width_request=420,
        )
        self.get_content_area().add(self.progress)
        self.progress.show()
        self.connect("delete-event", lambda *_: True)  # Handled as a response.
        self.connect("response", self.on_stop)

    def on_stop(self, *_):
        self.stopped = True
        self.stop.set_sensitive(False)

    def run_all(self):
        # Most images take a moment, so do not flash a window.
        timer = GLib.timeout_add(600, self.present)
        if len(self.paths) == 1:
            GLib.timeout_add(100, self.pulse)
        threading.Thread(target=self.run_thread, daemon=True).start()
        Gtk.main()
        if not self.get_visible():
            GLib.source_remove(timer)
        self.destroy()

    def pulse(self):
        self.progress.pulse()
        return True

    def run_thread(self):
        for index, path in enumerate(self.paths):
            if self.stopped:
                left = len(self.paths) - index
                self.problems.append((None, f"Not done because you stopped: {count(left)}."))
                break
            GLib.idle_add(self.on_progress, index, path)
            try:
                self.work(path)
            except images.ImageError as error:
                self.problems.append((path, str(error)))
            except Exception as error:  # A bug, but never fail silently.
                self.problems.append((path, f"Unexpected problem: {error}"))
        GLib.idle_add(Gtk.main_quit)

    def on_progress(self, index, path):
        total = len(self.paths)
        if total > 1:
            self.progress.set_fraction(index / total)
        name = display(os.path.basename(path))
        self.progress.set_text(f"{self.doing} {index + 1} of {total}: {name}")


def run(title, doing, paths, work, xid, problems=()):
    """Run work(path) on each path, then report any problems.

    problems are ones found earlier. Returns the exit status.
    """
    batch = Batch(title, doing, paths, work)
    attach_to_window(batch, xid)
    batch.run_all()
    return report(title, [*problems, *batch.problems], xid)


def report(title, problems, xid):
    if not problems:
        return 0
    lines = [
        f"{display(os.path.basename(path))}: {problem}" if path else problem
        for path, problem in problems
    ]
    failed = sum(1 for path, _problem in problems if path)
    heading = f"{count(failed)} could not be processed" if failed else "Stopped"
    show_details(title, heading, "\n\n".join(lines), xid)
    return 1
