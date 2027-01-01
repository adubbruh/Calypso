"""Tests for the Image Tools submenu. See test_calypso.py for how to run them."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "actions/calypso"))
import menu_layout as layout  # noqa: E402


def action(name, label=None):
    return {"uuid": name, "type": "action", "user-label": label, "user-icon": None}


def submenu(name, *children):
    return {"uuid": name, "type": "submenu", "user-label": name, "children": [*children]}


USERS = [
    action("other.nemo_action", "Renamed é"),
    {"uuid": "separator", "type": "separator", "extra": {"kept": 1}},
    submenu("Mine", action("gone.nemo_action"), submenu("Empty")),
]


class MenuLayout(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "config/nemo/actions-tree.json"
        self.record = Path(folder.name) / "state/calypso/menu-layout.json"

    def save(self, nodes, **options):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Unusual formatting, to check that it survives.
        self.path.write_text(
            json.dumps({"toplevel": nodes, "version": 9}, indent=3, **options) + "\n\n"
        )
        return self.path.read_bytes()

    def nodes(self):
        return json.loads(self.path.read_text())["toplevel"]

    def offer(self, answer=""):
        with mock.patch("builtins.input", return_value=answer) as asked:
            with mock.patch("builtins.print"):
                layout.offer(self.path, self.record)
        return asked.called

    def restore(self):
        layout.restore(self.path, self.record)

    def test_round_trip_keeps_the_users_layout_exactly(self):
        before = self.save(USERS, ensure_ascii=False)
        self.assertTrue(self.offer())
        nodes = self.nodes()
        self.assertEqual(nodes[:-1], USERS)
        self.assertEqual(nodes[-1]["user-label"], "Image Tools")
        self.assertEqual([n["uuid"] for n in nodes[-1]["children"]], layout.ACTIONS)
        self.assertFalse(self.offer())  # no nagging on update
        self.restore()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.record.parent.exists())

    def test_round_trip_without_a_layout(self):
        self.offer()
        self.assertEqual(len(self.nodes()), 1)
        self.restore()
        self.assertFalse(self.path.exists())
        self.restore()  # nothing left to do

    def test_declining_changes_nothing(self):
        before = self.save(USERS)
        for answer in ("n", "No", "what"):
            self.offer(answer)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.record.exists())
        self.assertTrue(self.offer("n"))

    def test_actions_the_user_placed_stay_there(self):
        users = [submenu("Mine", action(layout.ACTIONS[0], "My name"))]
        before = self.save(users)
        self.offer()
        self.assertEqual(self.nodes()[0], users[0])
        self.assertEqual(
            [n["uuid"] for n in self.nodes()[1]["children"]], layout.ACTIONS[1:]
        )
        self.restore()
        self.assertEqual(self.path.read_bytes(), before)
        self.save([action(name) for name in layout.ACTIONS])
        self.assertFalse(self.offer())

    def test_later_changes_are_kept(self):
        self.save(USERS)
        self.offer()
        nodes = self.nodes()
        nodes[-1]["children"].append(action("extra.nemo_action"))
        nodes[2]["children"].append(nodes[-1]["children"].pop(0))
        nodes.insert(0, action("new.nemo_action"))
        self.save(nodes)
        self.restore()
        result = self.nodes()
        self.assertEqual(result[0], action("new.nemo_action"))
        self.assertEqual(result[1:4], USERS)
        self.assertEqual(result[4]["children"], [action("extra.nemo_action")])
        self.assertEqual(json.loads(self.path.read_text())["version"], 9)

    def test_submenu_the_user_removed_is_not_added_again(self):
        self.save(USERS)
        self.offer()
        before = self.save([])
        self.assertFalse(self.offer())
        self.restore()
        self.assertEqual(self.path.read_bytes(), before)

    def test_existing_submenu_with_the_same_name(self):
        users = [submenu("Image Tools", action("other.nemo_action"))]
        before = self.save(users)
        self.offer()
        self.assertEqual(self.nodes()[0], users[0])
        self.assertNotEqual(self.nodes()[1]["uuid"], "Image Tools")
        self.restore()
        self.assertEqual(self.path.read_bytes(), before)

    def test_layout_that_is_not_understood_is_left_alone(self):
        self.path.parent.mkdir(parents=True)
        for text in ("", "{", "[]", "{}", '{"toplevel": [1]}',
                     '{"toplevel": [{"uuid": "a", "type": "new"}]}',
                     '{"toplevel": [{"uuid": "a", "type": "submenu"}]}'):  # fmt: skip
            self.path.write_text(text)
            with self.assertRaises(ValueError):
                self.offer()
            self.assertEqual(self.path.read_text(), text)
            self.assertFalse(self.record.exists())

    def test_change_while_working_is_kept(self):
        self.save(USERS)
        add_submenu = layout.add_submenu

        def interfere(tree):
            self.path.write_text("newer")
            return add_submenu(tree)

        with mock.patch.object(layout, "add_submenu", interfere):
            with self.assertRaises(ValueError):
                self.offer()
        self.assertEqual(self.path.read_text(), "newer")
        self.assertFalse(self.record.exists())

    def test_damaged_record_changes_nothing(self):
        self.save(USERS)
        self.offer()
        before = self.path.read_bytes()
        self.record.write_text("[")
        with self.assertRaises(ValueError):
            self.restore()
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
