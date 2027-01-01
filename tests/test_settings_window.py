"""Tests for the Calypso Settings window. They need a display, but show nothing."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "actions/calypso"))
import dialogs  # noqa: E402, F401
import menu_items  # noqa: E402
import native_settings  # noqa: E402
from gi.repository import Gio, Gtk  # noqa: E402

READY = Gtk.init_check([])[0] and native_settings.open_settings() is not None
OUTPUT = "NEMO_EXTENSION:::NemoFr:::nemo-fileroller:::Archives\n"


@unittest.skipUnless(READY, "Needs a display and Nemo")
class MenuItemsPage(unittest.TestCase):
    def setUp(self):
        from menu_items_page import MenuItemsPage

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        # A private settings file, never the real one.
        backend = Gio.keyfile_settings_backend_new(f"{folder.name}/kf", "/", None)
        for target, name, value in (
            (native_settings, "record_path", Path(folder.name) / "state/record.json"),
            (menu_items, "action_folders", [ROOT / "actions"]),
            (menu_items, "custom_labels", {}),
            (menu_items, "list_extensions", ""),
        ):
            patch = mock.patch.object(target, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)
        self.settings = menu_items.Settings(backend)
        self.page = MenuItemsPage(self.settings)
        self.page.on_extensions_found(OUTPUT)
        self.menu = self.settings.get(menu_items.MENU)

    def rows(self):
        return [row for group in self.page.groups for row in group.rows]

    def row(self, name):
        return next(row for row in self.rows() if row.item.name == name)

    def is_partly_on(self, row):
        return row.switch.get_style_context().has_class("partly-on")

    def test_switch_for_several_places(self):
        row = self.row("Paste")
        self.assertFalse(self.is_partly_on(row))
        row.places[menu_items.SPACE].set_active(False)
        self.assertFalse(self.menu.get_boolean("background-menu-paste"))
        self.assertTrue(self.menu.get_boolean("selection-menu-paste"))
        self.assertTrue(self.is_partly_on(row))
        self.assertEqual(row.description.get_text(), "Only on files and folders")
        # Partly on, then on everywhere, then off everywhere.
        for expected in (True, False, True):
            row.switch.set_active(not row.switch.get_active())
            self.assertIs(row.item.state, expected)
            self.assertIs(row.switch.get_active(), expected)
            self.assertFalse(self.is_partly_on(row))
            places = [check.get_active() for check in row.places.values()]
            self.assertEqual(places, [expected, expected])

    def test_changes_made_elsewhere_are_shown(self):
        row = self.row("Duplicate")
        self.assertFalse(row.switch.get_active())
        self.menu.set_boolean("selection-menu-duplicate", True)
        self.assertTrue(row.switch.get_active())

    def test_search(self):
        self.page.search.set_text("shortcut")
        self.page.filter()
        self.assertEqual(
            [r.item.name for r in self.rows() if r.get_visible()], ["Make Link"]
        )
        self.assertEqual(sum(g.get_visible() for g in self.page.groups), 1)
        self.page.search.set_text("zebra <b>")
        self.page.filter()
        self.assertTrue(self.page.nothing.get_visible())
        self.assertIn("zebra <b>", self.page.nothing.get_text())

    def test_rebuilding_keeps_the_view(self):
        self.page.show_details.set_active(True)
        self.page.search.set_text("paste")
        self.page.expanded.add(self.row("Paste").item.source)
        self.page.rebuild()
        visible = [row for row in self.rows() if row.get_visible()]
        self.assertEqual([row.item.name for row in visible], ["Paste"])
        self.assertTrue(visible[0].details.get_visible())

    def test_restart_is_only_needed_after_extension_changes(self):
        self.row("Copy File Path").switch.set_active(False)
        self.assertFalse(self.page.restart.get_reveal_child())
        row = self.row("Compress and Extract")
        row.switch.set_active(False)
        self.assertTrue(self.page.restart.get_reveal_child())
        row.switch.set_active(True)
        self.assertFalse(self.page.restart.get_reveal_child())

    def test_failed_change_is_reported(self):
        row = self.row("Make Link")
        problem = mock.patch.object(native_settings, "claim", side_effect=OSError(28, "Full"))
        with problem, mock.patch("menu_items_page.show_error") as shown:
            row.switch.set_active(True)
        self.assertIn("Full", shown.call_args.args[2])
        self.assertFalse(row.switch.get_active())


if __name__ == "__main__":
    unittest.main()
