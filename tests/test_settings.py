"""Tests for the list and choices behind Calypso Settings. See test_calypso.py."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import Gio

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "actions/calypso"))
import menu_items  # noqa: E402
import native_settings  # noqa: E402
import preferences  # noqa: E402

ACTIONS = Path(__file__).resolve().parent.parent / "actions"
EXTENSIONS = (
    "noise\n"
    "NEMO_EXTENSION:::NemoFr:::Nemo Fileroller:::Allows managing archives\n"
    "NEMO_EXTENSION:::NemoShare:::nemo-share:::Share folders\n"
    "NEMO_EXTENSION:::Odd+Type:::nemo-odd:::Does odd things:::nemo-odd-prefs\n"
    "NEMO_EXTENSION:::Nameless\n"
)
LINK = "selection-menu-make-link"


class FolderCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class Preferences(FolderCase):
    def setUp(self):
        super().setUp()
        self.path = self.folder / "calypso/settings.json"

    def write(self, text):
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(text)

    def test_only_changes_are_stored(self):
        defaults = preferences.load(self.path)
        self.assertEqual(defaults["rotate"], "original")
        self.assertEqual(defaults["convert-quality"], 90)
        preferences.save("rotate", "copy", self.path)
        preferences.save("remove-metadata", True, self.path)
        preferences.save("convert-quality", 90, self.path)
        self.assertEqual(
            json.loads(self.path.read_text()), {"rotate": "copy", "remove-metadata": True}
        )
        self.assertEqual(preferences.load(self.path)["rotate"], "copy")
        preferences.save("rotate", "original", self.path)
        preferences.save("remove-metadata", False, self.path)
        self.assertEqual(preferences.load(self.path), defaults)
        self.assertEqual(len(list(self.path.parent.iterdir())), 1)

    def test_unusable_values_become_defaults(self):
        defaults = preferences.load(self.path)
        for text in (
            "",
            "[",
            "[1]",
            "[" * 100000,
            '{"rotate": ["copy"], "convert-quality": true, "remove-metadata": 1}',
            '{"rotate": "x", "convert-quality": 101, "resize-size": null}',
        ):
            self.write(text)
            self.assertEqual(preferences.load(self.path), defaults)

    def test_unknown_entries_are_kept(self):
        self.write('{"from-a-newer-version": {"a": 1}}')
        preferences.save("rotate", "copy", self.path)
        self.assertEqual(
            json.loads(self.path.read_text()),
            {"from-a-newer-version": {"a": 1}, "rotate": "copy"},
        )

    def test_damaged_file_is_set_aside(self):
        self.write("[")
        preferences.save("rotate", "copy", self.path)
        self.assertEqual(preferences.load(self.path)["rotate"], "copy")
        self.assertEqual(Path(f"{self.path}.damaged").read_text(), "[")

    def test_wrong_choice_is_an_error(self):
        with self.assertRaises(ValueError):
            preferences.save("convert-quality", 0, self.path)
        self.assertFalse(self.path.exists())


@unittest.skipIf(native_settings.open_settings() is None, "Nemo is not installed")
class MenuItems(FolderCase):
    def setUp(self):
        super().setUp()
        # A private settings file, never the real one.
        backend = Gio.keyfile_settings_backend_new(f"{self.folder}/settings", "/", None)
        self.settings = menu_items.Settings(backend)
        self.record = self.folder / "state/native-settings.json"
        record = mock.patch.object(
            native_settings, "record_path", return_value=self.record
        )
        record.start()
        self.addCleanup(record.stop)

    def built_in(self, name):
        items = menu_items.built_in_items(self.settings)
        return next(item for item in items if item.name == name)

    def actions(self, *folders, labels=()):
        return menu_items.action_items(self.settings, folders, dict(labels))

    def write_action(self, folder, name, text):
        path = self.folder / folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("[Nemo Action]\n" + text)
        return path.parent

    def test_every_setting_of_this_nemo_has_one_item(self):
        keys = [
            switch.key
            for item in menu_items.built_in_items(self.settings)
            for switch in item.switches.values()
        ]
        self.assertEqual(len(keys), len(set(keys)))
        menu = self.settings.get(menu_items.MENU).props.settings_schema
        self.assertLessEqual(set(menu.list_keys()), set(keys))

    def test_unlisted_settings_of_a_newer_nemo_are_found(self):
        with mock.patch.object(menu_items, "BUILT_IN", []):
            items = menu_items.built_in_items(self.settings)
        item = next(i for i in items if i.source.endswith(LINK))
        self.assertEqual((item.name, item.group), ("Make link", menu_items.OTHER))
        self.assertIn("Link", item.description)

    def test_item_in_two_places(self):
        paste = self.built_in("Paste")
        self.assertIs(paste.state, True)
        paste.switches[menu_items.SPACE].set(False)
        self.assertIsNone(paste.state)
        paste.set(True)
        self.assertIs(paste.state, True)
        paste.set(False)
        self.assertEqual([s.get() for s in paste.switches.values()], [False, False])

    def test_users_choice_survives_uninstalling(self):
        native = self.settings.get(menu_items.MENU)
        native_settings.show(native, list(native_settings.ITEMS), self.record)
        item = self.built_in("Make Link")
        item.set(False)
        item.set(True)
        native_settings.restore(native, self.record)
        self.assertIs(self.built_in("Make Link").state, True)
        self.assertIs(self.built_in("Move to").state, False)
        self.assertFalse(self.record.exists())

    def test_installer_does_not_offer_what_the_user_turned_off(self):
        item = self.built_in("Make Link")
        item.set(True)
        item.set(False)
        native = self.settings.get(menu_items.MENU)
        hidden = native_settings.hidden_items(
            native, native_settings.load_record(self.record)
        )
        self.assertNotIn(LINK, hidden)
        self.assertEqual(len(hidden), 2)

    def test_calypso_actions_have_a_group_and_icon(self):
        items = self.actions(ACTIONS)
        self.assertEqual(len(items), 8)
        for item in items:
            self.assertEqual(item.origin, menu_items.CALYPSO)
            self.assertNotEqual(item.group, menu_items.OTHER)
            self.assertTrue(item.icon)

    def test_turning_off_an_action_keeps_other_entries(self):
        plugins = self.settings.get(menu_items.PLUGINS)
        plugins.set_strv("disabled-actions", ["gone.nemo_action"])
        item = self.actions(ACTIONS)[0]
        item.set(False)
        item.set(False)
        name = Path(item.source).name
        self.assertEqual(
            plugins.get_strv("disabled-actions"), ["gone.nemo_action", name]
        )
        self.assertIs(item.state, False)
        item.set(True)
        self.assertEqual(plugins.get_strv("disabled-actions"), ["gone.nemo_action"])

    def test_other_actions(self):
        system = self.write_action("a", "x.nemo_action", "Name=_Old %N\n")
        self.write_action("a", "off.nemo_action", "Name=Off\nActive=false\n")
        self.write_action("a", "broken.nemo_action", "Comment=No name\n")
        self.write_action(
            "a", "desk.nemo_action", "Name=D\nSelection=None\nConditions=desktop;\n"
        )
        user = self.write_action("b", "x.nemo_action", "Name=_New %N\nComment=Open %f\n")
        desk, item = self.actions(system, user, self.folder / "missing")
        self.assertEqual(desk.group, menu_items.DESKTOP)
        self.assertEqual((item.name, item.origin), ("New …", menu_items.ACTION))
        self.assertEqual(item.description, "Open the selected item")
        item = self.actions(user, labels={"x.nemo_action": "Mine"})[0]
        self.assertEqual(item.name, "Mine")
        self.assertTrue(item.matches("new"))

    def test_extensions(self):
        items = menu_items.extension_items(self.settings, EXTENSIONS)
        self.assertEqual(
            [item.name for item in items],
            ["Compress and Extract", "Sharing Options", "nemo-odd", "Nameless"],
        )
        self.assertEqual(items[2].description, "Does odd things")
        self.assertTrue(all(item.needs_restart for item in items))
        items[0].set(False)
        plugins = self.settings.get(menu_items.PLUGINS)
        self.assertEqual(plugins.get_strv("disabled-extensions"), ["NemoFr"])

    def test_search(self):
        link = self.built_in("Make Link")
        for text in ("link", "SHORTCUT", "file shortcut", "symlink", ""):
            self.assertTrue(link.matches(text), text)
        self.assertFalse(link.matches("link zebra"))
        for text in ("copy & move", "copy and move"):
            self.assertTrue(self.built_in("Cut").matches(text))

    def test_groups_keep_every_item(self):
        items = menu_items.built_in_items(self.settings) + self.actions(ACTIONS)
        groups = menu_items.grouped(items)
        self.assertEqual(sum(len(members) for _group, members in groups), len(items))


if __name__ == "__main__":
    unittest.main()
