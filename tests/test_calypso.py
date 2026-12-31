"""Run with: /usr/bin/python3 -m unittest discover tests"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import Gio

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
ACTION = "calypso-copy-path.nemo_action"
HELPER = "calypso/copy_path.py"



def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


copy_path = load(ROOT / "actions" / HELPER)
native = load(ROOT / "lib/native_settings.py")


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
        self.assertTrue((self.actions / ACTION).is_file())
        for _ in range(2):
            self.assertEqual(self.run_script("uninstall.sh").returncode, 0)
        self.assertEqual(self.snapshot(), before)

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


if __name__ == "__main__":
    unittest.main()
