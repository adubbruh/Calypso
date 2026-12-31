"""Run with: /usr/bin/python3 -m unittest discover tests"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
ACTION = "calypso-copy-path.nemo_action"
HELPER = "calypso/copy_path.py"

spec = importlib.util.spec_from_file_location("copy_path", ROOT / "actions" / HELPER)
copy_path = importlib.util.module_from_spec(spec)
spec.loader.exec_module(copy_path)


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
        self.data = Path(tmp.name)
        self.actions = self.data / "nemo/actions"
        self.actions.mkdir(parents=True)
        (self.actions / "other.nemo_action").write_text("unrelated")

    def run_script(self, name, **env):
        base = {k: v for k, v in os.environ.items() if k != "SUDO_USER"}
        base["XDG_DATA_HOME"] = str(self.data)
        return subprocess.run(
            [ROOT / name], env={**base, **env}, capture_output=True, text=True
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

    def test_refuses_sudo_and_unsafe_folder(self):
        before = self.snapshot()
        self.assertNotEqual(self.run_script("install.sh", SUDO_USER="x").returncode, 0)
        bad = str(self.data / "with space")
        self.assertNotEqual(
            self.run_script("install.sh", XDG_DATA_HOME=bad).returncode, 0
        )
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
