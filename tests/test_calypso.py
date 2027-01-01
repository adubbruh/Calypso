"""Run with: /usr/bin/python3 -m unittest discover tests"""

import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import Gio, GLib

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
ACTION = "calypso-copy-path.nemo_action"
HELPER = "calypso/copy_path.py"



def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(ROOT / "actions/calypso"))  # As when Nemo runs them.
copy_path = load(ROOT / "actions" / HELPER)
make_executable = load(ROOT / "actions/calypso/make_executable.py")
appimage = load(ROOT / "actions/calypso/appimage.py")
menu_entry = load(ROOT / "actions/calypso/menu_entry.py")
mover = load(ROOT / "actions/calypso/move_to_new_folder.py")
native = load(ROOT / "actions/calypso/native_settings.py")


class ClipboardText(unittest.TestCase):
    def test_paths_are_kept_exactly(self):
        paths = ["/a b/$(id);'\"`.txt", "/é/%F"]
        self.assertEqual(copy_path.clipboard_text(paths), "\n".join(paths))

    def test_missing_path_is_an_error(self):
        for paths in ([], [""], ["/a", ""]):
            with self.assertRaises(copy_path.CopyError):
                copy_path.clipboard_text(paths)

    def test_undecodable_name_is_an_error(self):
        with self.assertRaises(copy_path.CopyError):
            copy_path.clipboard_text([os.fsdecode(b"/bad\xff")])


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.state = Path(tmp.name) / "state"
        self.config = Path(tmp.name) / "config"
        self.actions = self.data / "nemo/actions"
        self.actions.mkdir(parents=True)
        (self.data / "applications").mkdir()
        (self.actions / "other.nemo_action").write_text("unrelated")

    def run_script(self, name, **env):
        base = {k: v for k, v in os.environ.items() if k != "SUDO_USER"}
        # Keep the scripts away from the real settings of whoever runs the tests.
        base["XDG_DATA_HOME"] = str(self.data)
        base["XDG_STATE_HOME"] = str(self.state)
        base["XDG_CONFIG_HOME"] = str(self.config)
        base["GSETTINGS_BACKEND"] = "keyfile"
        return subprocess.run(
            [ROOT / name],
            env={**base, **env},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def snapshot(self):
        return {
            str(p.relative_to(self.data)): p.read_bytes() if p.is_file() else None
            for p in self.data.rglob("*")
        }

    def test_round_trip_leaves_no_trace(self):
        before = self.snapshot()
        for _ in range(2):  # installing twice is fine
            self.assertEqual(self.run_script("install.sh").returncode, 0)
        self.assertTrue(os.access(self.actions / HELPER, os.X_OK))
        sources = [p for p in (ROOT / "actions").rglob("*.*") if p.is_file()]
        for source in sources:
            installed = self.actions / source.relative_to(ROOT / "actions")
            self.assertEqual(installed.read_bytes(), source.read_bytes())
        for _ in range(2):
            self.assertEqual(self.run_script("uninstall.sh").returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_menu_entry(self):
        entry = self.data / "applications/calypso-settings.desktop"
        self.run_script("install.sh")
        command = Gio.DesktopAppInfo.new_from_filename(str(entry)).get_commandline()
        program = GLib.shell_parse_argv(command)[1][0]
        self.assertTrue(os.access(program, os.X_OK))
        self.assertTrue(program.startswith(str(self.actions)))

    def test_someone_elses_menu_entry_is_kept(self):
        entry = self.data / "applications/calypso-settings.desktop"
        entry.write_text("mine")
        before = self.snapshot()
        self.assertNotEqual(self.run_script("install.sh").returncode, 0)
        self.run_script("uninstall.sh")
        self.assertEqual(self.snapshot(), before)

    def test_preferences_are_kept(self):
        self.run_script("install.sh")
        config = self.data.parent / "config"
        preferences = config / "calypso/settings.json"
        preferences.parent.mkdir(parents=True)
        preferences.write_text('{"rotate": "copy"}')
        result = self.run_script("uninstall.sh", XDG_CONFIG_HOME=str(config))
        self.assertIn(str(preferences), result.stdout)
        self.assertTrue(preferences.exists())

    def test_foreign_files_are_never_touched(self):
        (self.actions / ACTION).write_text("someone else's")
        before = self.snapshot()
        self.assertNotEqual(self.run_script("install.sh").returncode, 0)
        self.assertEqual(self.snapshot(), before)
        self.run_script("uninstall.sh")
        self.assertEqual(self.snapshot(), before)

    def test_extra_files_in_our_folder_are_kept(self):
        self.run_script("install.sh")
        (self.actions / "calypso/notes.txt").write_text("mine")
        self.assertEqual(self.run_script("uninstall.sh").returncode, 0)
        self.assertTrue((self.actions / "calypso/notes.txt").is_file())
        self.assertFalse((self.actions / HELPER).exists())

    @unittest.skipIf(native.open_settings() is None, "Nemo is not installed")
    def test_uninstall_reports_settings_it_could_not_restore(self):
        self.run_script("install.sh")
        record = self.state / "calypso/native-settings.json"
        record.parent.mkdir(parents=True)
        record.write_text("[")
        self.assertNotEqual(self.run_script("uninstall.sh").returncode, 0)
        self.assertFalse((self.actions / ACTION).exists())
        self.assertTrue(record.exists())

    def test_refuses_sudo_and_unsafe_folder(self):
        before = self.snapshot()
        self.assertNotEqual(self.run_script("install.sh", SUDO_USER="x").returncode, 0)
        bad = str(self.data / "with space")
        self.assertNotEqual(
            self.run_script("install.sh", XDG_DATA_HOME=bad).returncode, 0
        )
        self.assertEqual(self.snapshot(), before)


@unittest.skipIf(native.open_settings() is None, "Nemo is not installed")
class NativeSettings(unittest.TestCase):
    LINK, MOVE, COPY = native.ITEMS

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.record = Path(tmp.name) / "state/calypso/record.json"
        # A private settings file, never the real one.
        backend = Gio.keyfile_settings_backend_new(f"{tmp.name}/settings", "/", None)
        self.settings = Gio.Settings.new_with_backend(native.SCHEMA, backend)

    def offer(self, answer):
        with mock.patch("builtins.input", return_value=answer) as asked:
            with mock.patch("builtins.print"):
                native.offer(self.settings, self.record)
        return asked.called

    def values(self):
        return [native.user_value(self.settings, key) for key in native.ITEMS]

    def test_round_trip_restores_unset_and_set_values(self):
        self.settings.set_boolean(self.MOVE, False)
        self.offer("y")
        self.assertEqual(self.values(), [True, True, True])
        native.restore(self.settings, self.record)
        self.assertEqual(self.values(), [None, False, None])
        self.assertFalse(self.record.parent.exists())

    def test_declining_changes_nothing(self):
        for answer in ("", "n", "maybe"):
            self.offer(answer)
        self.assertEqual(self.values(), [None] * 3)
        self.assertFalse(self.record.exists())

    def test_items_the_user_already_shows_are_left_alone(self):
        self.settings.set_boolean(self.LINK, True)
        self.offer("y")
        native.restore(self.settings, self.record)
        self.assertEqual(self.values(), [True, None, None])

    def test_later_user_changes_are_kept(self):
        self.offer("y")
        self.settings.set_boolean(self.LINK, False)
        self.assertFalse(self.offer("y"))  # no nagging on update
        native.restore(self.settings, self.record)
        self.assertEqual(self.values(), [False, None, None])

    def test_damaged_record_changes_nothing(self):
        self.offer("y")
        self.record.write_text("[")
        with self.assertRaises(ValueError):
            native.restore(self.settings, self.record)
        self.assertEqual(self.values(), [True] * 3)
        self.assertTrue(self.record.exists())


class MakeExecutable(unittest.TestCase):
    def test_only_readers_can_run_it(self):
        with tempfile.NamedTemporaryFile() as file:
            for before, after in ((0o644, 0o755), (0o600, 0o700), (0o640, 0o750)):
                os.chmod(file.name, before)
                make_executable.make_executable(file.name)
                self.assertEqual(os.stat(file.name).st_mode & 0o777, after)

    def test_ignored_change_is_an_error(self):
        with tempfile.NamedTemporaryFile() as file, mock.patch("os.chmod"):
            with self.assertRaisesRegex(OSError, "does not support"):
                make_executable.make_executable(file.name)


class TreeCase(unittest.TestCase):
    def setUp(self):
        self.src = self.folder(None)

    def folder(self, parent):
        path = Path(tempfile.mkdtemp(dir=parent))

        def remove():
            for folder, _folders, _files in os.walk(path):
                os.chmod(folder, 0o700)
            shutil.rmtree(path)

        self.addCleanup(remove)
        return path

    def make(self, *names):
        """Create files, or folders holding one file for names ending in /."""
        paths = []
        for name in names:
            path = self.src / name
            if name.endswith("/"):
                path.mkdir(parents=True)
                (path / "inner.txt").write_text("inner")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            paths.append(str(path))
        return paths

    def move(self, paths, parent=None, cancellable=None):
        folder = (parent or self.src) / "new"
        folder.mkdir()
        return mover.move_items(
            paths, str(folder), cancellable or Gio.Cancellable()
        ), folder


class CheckName(TreeCase):
    def check(self, name, destination=None, paths=()):
        return mover.check(name, destination or str(self.src), paths)

    def test_names(self):
        self.assertEqual(self.check("Holiday é 2026"), (True, ""))
        self.assertEqual(self.check(""), (False, ""))
        for name in (".", "..", "a/b", "é" * 128):
            allowed, message = self.check(name)
            self.assertFalse(allowed)
            self.assertTrue(message)
        allowed, message = self.check(".hidden")
        self.assertTrue(allowed and message)

    def test_anything_existing_is_refused(self):
        self.make("file", "folder/")
        (self.src / "broken").symlink_to("nowhere")
        for name in ("file", "folder", "broken"):
            self.assertIn("already exists", self.check(name)[1])

    def test_destination(self):
        (folder,) = self.make("folder/")
        self.assertFalse(mover.check("x", None, [])[0])
        self.assertFalse(self.check("x", str(self.src / "gone"))[0])
        self.assertIn("into itself", self.check("x", folder, [folder])[1])
        self.assertTrue(self.check("x", None, [folder])[0])

    @unittest.skipIf(os.geteuid() == 0, "root ignores permissions")
    def test_read_only_destination(self):
        self.src.chmod(0o500)
        self.assertIn("permission", self.check("x")[1])


class MoveItems(TreeCase):
    def assert_moved(self, paths, parent=None):
        link = self.src / "link"
        link.symlink_to("nowhere")
        outcome, folder = self.move([*paths, str(link)], parent)
        self.assertTrue(outcome.complete, outcome.failed)
        self.assertEqual((folder / "link").readlink(), Path("nowhere"))
        self.assertFalse(link.is_symlink())
        for path in map(Path, paths):
            self.assertFalse(path.exists())
            self.assertTrue((folder / path.name).exists())
        self.assertEqual((folder / "dir/inner.txt").read_text(), "inner")

    def test_same_drive(self):
        self.assert_moved(self.make("a b", "$(x);'\"\n", "dir/"))

    def test_undecodable_name(self):
        path = os.fsencode(self.src) + b"/bad\xff"
        Path(os.fsdecode(path)).write_text("x")
        outcome, folder = self.move([os.fsdecode(path)])
        self.assertTrue(outcome.complete)
        mover.display(os.fsdecode(path)).encode()

    def test_partial_failure_is_reported_and_keeps_the_rest(self):
        good, other = self.make("good", "sub/good")
        outcome, folder = self.move([good, other, str(self.src / "gone")])
        self.assertEqual(outcome.moved, [good])
        gone = str(self.src / "gone")
        self.assertEqual([path for path, _ in outcome.failed], [other, gone])
        self.assertEqual((folder / "good").read_text(), "good")  # not overwritten
        self.assertEqual(Path(other).read_text(), "sub/good")
        heading, text = mover.describe(outcome)
        self.assertEqual(heading, "2 of 3 items not moved")
        self.assertIn("same name", text)
        self.assertIn("Moved:\n  • good", text)

    def test_new_folder_is_removed_if_nothing_moved(self):
        outcome, folder = self.move([str(self.src / "gone")])
        self.assertFalse(folder.exists())
        self.assertEqual(mover.describe(outcome)[0], "Nothing was moved")

    def test_stop(self):
        paths = self.make("a", "b")
        cancellable = Gio.Cancellable()
        folder = self.src / "new"
        folder.mkdir()
        outcome = mover.move_items(
            paths,
            str(folder),
            cancellable,
            lambda index, _path: index == 1 and cancellable.cancel(),
        )
        self.assertEqual(outcome.moved, paths[:1])
        self.assertIn("Stopped", outcome.failed[0][1])
        self.assertTrue(Path(paths[1]).exists())

    def test_items_inside_selected_folders_move_once(self):
        folder, inner = self.make("dir/", "dir/sub/x")
        self.assertEqual(mover.without_nested([inner, folder, folder]), [folder])

    def test_current_folder(self):
        a, b, c = self.make("a", "b", "sub/c")
        self.assertEqual(mover.current_folder([a, b]), str(self.src))
        self.assertIsNone(mover.current_folder([a, c]))


@unittest.skipUnless(
    os.path.isdir("/dev/shm")
    and os.stat("/dev/shm").st_dev != os.stat(tempfile.gettempdir()).st_dev,
    "no second drive to test with",
)
class MoveBetweenDrives(MoveItems):
    """Repeats every MoveItems test with the new folder on another drive."""

    def setUp(self):
        super().setUp()
        self.other = self.folder("/dev/shm")

    def move(self, paths, parent=None, cancellable=None):
        return super().move(paths, parent or self.other, cancellable)

    def test_details_are_kept(self):
        (path,) = self.make("script")
        os.chmod(path, 0o750)
        os.utime(path, (1, 1_000_000_000))
        _outcome, folder = self.move([path])
        info = (folder / "script").stat()
        self.assertEqual((info.st_mode & 0o777, info.st_mtime), (0o750, 1e9))

    def test_failed_folder_copy_leaves_original_and_no_partial_copy(self):
        folder, good = self.make("dir/", "good")
        os.mkfifo(folder + "/pipe")  # cannot be copied
        (Path(folder) / "locked").mkdir()
        (Path(folder) / "locked").chmod(0o500)
        outcome, new = self.move([folder, good])
        self.assertEqual([path for path, _ in outcome.failed], [folder])
        self.assertIn("pipe", outcome.failed[0][1])
        self.assertEqual([p.name for p in new.iterdir()], ["good"])
        self.assertEqual((Path(folder) / "inner.txt").read_text(), "inner")

    @unittest.skipIf(os.geteuid() == 0, "root ignores permissions")
    def test_original_that_cannot_be_removed_is_reported(self):
        folder, locked = self.make("dir/", "ro/file")
        Path(folder).chmod(0o500)
        Path(locked).parent.chmod(0o500)
        outcome, new = self.move([folder, locked])
        self.assertEqual([path for path, _ in outcome.left_behind], [folder])
        self.assertEqual([path for path, _ in outcome.failed], [locked])
        self.assertEqual([p.name for p in new.iterdir()], ["dir"])
        self.assertTrue((Path(folder) / "inner.txt").exists())


LAUNCHER = """[Desktop Entry]
Type=Application
Name=Test App
Comment=Testing
Exec=env A=B test-app %F
Icon=test
Categories=Audio;AudioVideo;
StartupWMClass=TestApp
"""
SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24">
<rect width="24" height="24" fill="red"/></svg>"""


class AppImageCase(TreeCase):
    def make_appimage(self, files, name="test-1.0.AppImage"):
        """Build a minimal AppImage. It is not executable."""
        root = self.folder(None)
        for file, content in files.items():
            path = root / file
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, Path):
                path.symlink_to(content)
            else:
                path.write_bytes(content)
        image = root / "image.squashfs"
        subprocess.run(
            ["mksquashfs", root, image, "-quiet", "-no-progress", "-e", image.name],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        header = bytearray(64)
        header[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<Q", header, 40, 64)
        target = self.src / name
        target.write_bytes(bytes(header) + image.read_bytes())
        return str(target)


@unittest.skipUnless(shutil.which("mksquashfs"), "needs squashfs-tools")
class ReadAppImage(AppImageCase):
    def test_details_through_links_and_hidden_launchers(self):
        path = self.make_appimage(
            {
                "a.desktop": (LAUNCHER + "NoDisplay=true\n")
                .replace("Test App", "Wrong")
                .encode(),
                "b.desktop": Path("usr/share/b.desktop"),
                "usr/share/b.desktop": LAUNCHER.encode(),
                ".DirIcon": Path("usr/test.svg"),
                "usr/test.svg": SVG,
            }
        )
        details = appimage.read(path)
        self.assertEqual(details.name, "Test App")
        self.assertEqual(details.categories, ["Audio", "AudioVideo"])
        self.assertEqual(details.field_code, "%F")
        self.assertEqual(details.fields["StartupWMClass"], "TestApp")
        self.assertEqual(details.icon, SVG)

    def test_icon_named_by_launcher(self):
        path = self.make_appimage({"t.desktop": LAUNCHER.encode(), "test.svg": SVG})
        self.assertEqual(appimage.read(path).icon, SVG)

    def test_links_cannot_reach_outside(self):
        path = self.make_appimage(
            {".DirIcon": Path("/etc/passwd"), "x.desktop": Path("../../etc/passwd")}
        )
        details = appimage.read(path)
        self.assertEqual((details.name, details.icon), ("Test", None))

    def test_oversized_content_is_ignored(self):
        path = self.make_appimage({".DirIcon": bytes(appimage.SIZE_LIMIT + 1)})
        self.assertIsNone(appimage.read(path).icon)

    def test_damaged_files_fall_back_to_the_file_name(self):
        good = Path(self.make_appimage({"t.desktop": LAUNCHER.encode()})).read_bytes()
        for data in (b"", b"\x7fELF", good[:200], good[:64] + b"hsqs" + b"\xff" * 900):
            path = self.src / "my-app-2.0.AppImage"
            path.write_bytes(data)
            self.assertEqual(appimage.read(str(path)).name, "My app")

    def test_without_squashfs_tools(self):
        path = self.make_appimage({"t.desktop": LAUNCHER.encode()})
        with mock.patch.object(appimage.shutil, "which", return_value=None):
            self.assertEqual(appimage.read(path).name, "Test")

    def test_names_from_files(self):
        for file, name in {
            "audacity-linux-3.7.5-x64-22.04.AppImage": "Audacity",
            "Some_Tool-x86_64.appimage": "Some Tool",
            "2048.AppImage": "2048",
        }.items():
            self.assertEqual(appimage.name_from_file("/x/" + file), name)


class MenuEntries(TreeCase):
    def setUp(self):
        super().setUp()
        self.data = self.src / "data"
        self.system = self.src / "system"
        self.desktop = self.src / "Desktop"
        self.desktop.mkdir()
        for patch in (
            mock.patch.object(
                menu_entry.GLib, "get_user_data_dir", lambda: str(self.data)
            ),
            mock.patch.object(
                menu_entry.GLib, "get_system_data_dirs", lambda: [str(self.system)]
            ),
            mock.patch.object(
                menu_entry.GLib, "get_user_special_dir", lambda _: str(self.desktop)
            ),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.image = self.src / "picture.svg"
        self.image.write_bytes(SVG)
        (self.app,) = self.make("app")
        os.chmod(self.app, 0o755)

    def add(self, name="App", path=None, icon=None, replace=None, **details):
        return menu_entry.add(
            name,
            path or self.app,
            icon or str(self.image),
            ["Utility"],
            appimage.Details(name, **details),
            replace,
        )

    def system_entry(self, text, name="other.desktop"):
        path = self.system / "applications" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[Desktop Entry]\nType=Application\n" + text)

    def find(self, name, path):
        return menu_entry.find_existing(name, path, menu_entry.menu_entries())

    def test_launching_awkward_paths(self):
        for number, name in enumerate(
            ["a b", "100% %F", "q\"$(id)`id`'\\;&|é", "=x", "new\nline", "-dash #"]
        ):
            program, output = self.src / name, self.src / f"out{number}"
            program.write_text(f'#!/bin/sh\nprintf "%s|%s" "$0" "$1" > {output}.tmp\n'
                               f"mv {output}.tmp {output}\n")
            program.chmod(0o755)
            entry = self.add(f"App {number}", str(program), field_code="%F")
            launcher = Gio.DesktopAppInfo.new_from_filename(str(entry))
            launcher.launch([Gio.File.new_for_path(self.app)], None)
            for _ in range(100):
                if output.exists():
                    break
                time.sleep(0.05)
            self.assertEqual(output.read_text(), f"{program}|{self.app}")
            self.assertEqual(self.find("?", str(program))[0].path, entry)

    def test_untrusted_text_cannot_add_lines(self):
        entry = self.add("Bad\nExec=evil", fields={"Comment": "x\nExec=evil"})
        lines = entry.read_text().splitlines()
        self.assertEqual([x for x in lines if x.startswith("Exec=")], [f'Exec="{self.app}"'])

    @unittest.skipUnless(shutil.which("desktop-file-validate"), "no validator")
    def test_entry_is_valid(self):
        entry = self.add(fields={"Comment": "Hello", "Keywords": "a;b;"}, field_code="%F")
        result = subprocess.run(
            ["desktop-file-validate", entry], capture_output=True, text=True
        )
        self.assertNotIn("error", result.stdout)

    def test_icon_is_copied_as_png(self):
        entry = menu_entry.read_entry(self.add())
        self.image.unlink()
        self.assertTrue(Path(entry.icon).read_bytes().startswith(b"\x89PNG"))

    def test_replacing_keeps_the_file_and_removes_the_old_icon(self):
        first = menu_entry.read_entry(self.add())
        self.image.write_bytes(SVG.replace(b"red", b"blue"))
        (new,) = self.make("app2")
        os.chmod(new, 0o755)
        found, problem = self.find("app", new)
        self.assertEqual((found.path, problem), (first.path, ""))
        second = menu_entry.read_entry(self.add(path=new, replace=found))
        self.assertEqual(second.path, first.path)
        self.assertEqual(second.command, os.path.realpath(new))
        self.assertFalse(Path(first.icon).exists())
        self.assertTrue(Path(second.icon).exists())
        self.assertEqual(len(menu_entry.menu_entries()), 1)

    def test_other_programs_entries_are_never_replaced(self):
        self.system_entry(f"Name=Theirs\nExec=env A=B '{self.app}' %U\n")
        self.assertIn("already in the menu as “Theirs”", self.find("New", self.app)[1])
        self.assertIn("another name", self.find("theirs", "/other")[1])
        self.assertEqual(self.find("New", "/other"), (None, ""))

    def test_entries_the_menu_hides_do_not_count(self):
        for extra in ("NoDisplay=true", "Hidden=true", "OnlyShowIn=KDE;"):
            self.system_entry(f"Name=X\nExec=true\n{extra}\n")
            self.assertEqual(menu_entry.menu_entries(), [])

    def test_failed_entry_leaves_nothing_behind(self):
        os.chmod(self.app, 0o644)  # not a program, so the desktop refuses it
        with self.assertRaises(OSError):
            self.add()
        self.assertEqual([p for p in self.data.rglob("*") if p.is_file()], [])

    def test_bad_icon_is_an_error(self):
        self.image.write_bytes(b"not an image")
        with self.assertRaises(GLib.Error):
            self.add()

    def test_desktop_shortcut(self):
        entry = self.add("A/B")
        foreign = self.desktop / "A-B.desktop"
        foreign.write_text("mine")
        for _ in range(2):  # the second time replaces our own shortcut
            shortcut = menu_entry.add_desktop_shortcut(entry, "A/B")
            self.assertEqual(shortcut.name, "A-B 2.desktop")
            self.assertTrue(os.access(shortcut, os.X_OK))
        self.assertEqual(foreign.read_text(), "mine")

    def test_replacing_updates_desktop_shortcuts(self):
        first = self.add()
        shortcut = menu_entry.add_desktop_shortcut(first, "App")
        old = menu_entry.read_entry(first)
        (new,) = self.make("app2")
        os.chmod(new, 0o755)
        second = self.add(path=new, replace=old)
        self.assertTrue(menu_entry.update_desktop_shortcuts(old, second))
        self.assertEqual(menu_entry.read_entry(shortcut).command, os.path.realpath(new))
        self.assertFalse(menu_entry.update_desktop_shortcuts(old, second))

    def test_categories(self):
        detected = ["Audio", "AudioVideo"]
        self.assertEqual(menu_entry.category_from(detected), "Multimedia")
        self.assertEqual(menu_entry.categories_for("Multimedia", detected), detected)
        self.assertEqual(menu_entry.categories_for("Games", detected), ["Game"])
        self.assertEqual(menu_entry.categories_for("Other", detected), [])


if __name__ == "__main__":
    unittest.main()
