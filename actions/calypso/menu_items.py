"""Everything that can be turned on or off in Nemo's right-click menu.

Installed by Calypso. This is the list behind the settings window. It has no window of
its own, and keeps no copy of any setting: switches read and change Nemo's settings.
"""

import glob
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import menu_layout
import native_settings
from gi.repository import Gio, GLib

OPEN = "Open & Run"
COPY = "Copy & Move"
CREATE = "Create"
ORGANIZE = "Organize & Delete"
IMAGES = "Image Tools"
ARCHIVES = "Archives & Sharing"
VIEW = "View & Details"
DESKTOP = "Desktop"
OTHER = "Other"
GROUPS = (OPEN, COPY, CREATE, ORGANIZE, IMAGES, ARCHIVES, VIEW, DESKTOP, OTHER)

NEMO = "Nemo"
CALYPSO = "Calypso"
ACTION = "Another action"
EXTENSION = "Extension"

# Where an item appears.
FILES = "On files and folders"
SPACE = "In empty space"

PREFERENCES = "org.nemo.preferences"
MENU = native_settings.SCHEMA
PLUGINS = "org.nemo.plugins"

# Name, group, description, other words to find it by, and its settings.
BUILT_IN = [
    ("Open", OPEN, "", "launch", {FILES: "selection-menu-open"}),
    ("Open in New Tab", OPEN, "", "", {FILES: "selection-menu-open-in-new-tab"}),
    ("Open in New Window", OPEN, "", "", {FILES: "selection-menu-open-in-new-window"}),
    (
        "Open in Terminal",
        OPEN,
        "Type commands in this folder",
        "console shell command line",
        {
            FILES: "selection-menu-open-in-terminal",
            SPACE: "background-menu-open-in-terminal",
        },
    ),
    (
        "Open as Root",
        OPEN,
        "Open a folder as administrator. Be careful: system files can be changed",
        "sudo admin elevated privileges",
        {FILES: "selection-menu-open-as-root", SPACE: "background-menu-open-as-root"},
    ),
    (
        "Scripts",
        OPEN,
        "Your own scripts from Nemo's scripts folder",
        "custom run",
        {FILES: "selection-menu-scripts", SPACE: "background-menu-scripts"},
    ),
    ("Cut", COPY, "", "move", {FILES: "selection-menu-cut"}),
    ("Copy", COPY, "", "", {FILES: "selection-menu-copy"}),
    (
        "Paste",
        COPY,
        "",
        "",
        {FILES: "selection-menu-paste", SPACE: "background-menu-paste"},
    ),
    (
        "Duplicate",
        COPY,
        "Make a copy in the same folder",
        "clone",
        {FILES: "selection-menu-duplicate"},
    ),
    (
        "Copy to",
        COPY,
        "Copy to a folder you choose from a list",
        "send",
        {FILES: "selection-menu-copy-to"},
    ),
    (
        "Move to",
        COPY,
        "Move to a folder you choose from a list",
        "send",
        {FILES: "selection-menu-move-to"},
    ),
    (
        "Bookmarks in Copy to and Move to",
        COPY,
        "List your bookmarked folders there",
        "favorites",
        {FILES: (PREFERENCES, "show-bookmarks-in-to-menus")},
    ),
    (
        "Drives in Copy to and Move to",
        COPY,
        "List drives and network locations there",
        "devices places usb",
        {FILES: (PREFERENCES, "show-places-in-to-menus")},
    ),
    (
        "Create New Folder",
        CREATE,
        "",
        "directory",
        {SPACE: "background-menu-create-new-folder"},
    ),
    (
        "Make Link",
        CREATE,
        "Create a shortcut to a file or folder",
        "symlink symbolic alias",
        {FILES: "selection-menu-make-link"},
    ),
    ("Rename", ORGANIZE, "", "name", {FILES: "selection-menu-rename"}),
    (
        "Pin",
        ORGANIZE,
        "Keep an item at the top of its folder",
        "unpin",
        {FILES: "selection-menu-pin"},
    ),
    (
        "Add to Favorites",
        ORGANIZE,
        "List an item under Favorites in the sidebar",
        "unfavorite star bookmark",
        {FILES: "selection-menu-favorite"},
    ),
    (
        "Move to Trash",
        ORGANIZE,
        "",
        "delete remove",
        {FILES: "selection-menu-move-to-trash"},
    ),
    (
        "Delete",
        ORGANIZE,
        "Delete at once, without using the Trash. This cannot be undone",
        "permanently remove erase",
        {FILES: (PREFERENCES, "enable-delete")},
    ),
    (
        "Show Hidden Files",
        VIEW,
        "Files whose names start with a dot, mostly settings",
        "invisible dotfiles",
        {SPACE: "background-menu-show-hidden-files"},
    ),
    (
        "Arrange Items",
        VIEW,
        "",
        "sort order",
        {SPACE: "iconview-menu-arrange-items"},
    ),
    (
        "Organize by Name",
        VIEW,
        "Line up icons by name",
        "sort order",
        {SPACE: "iconview-menu-organize-by-name"},
    ),
    (
        "Properties",
        VIEW,
        "",
        "info permissions size date",
        {FILES: "selection-menu-properties", SPACE: "background-menu-properties"},
    ),
    (
        "Customize",
        DESKTOP,
        "Change how desktop icons are arranged",
        "icons layout",
        {SPACE: "desktop-menu-customize"},
    ),
]

# Group and description. Action files have names and descriptions of their own, which
# are used unless there is a better one here. Obvious actions have an empty one.
KNOWN_ACTIONS = {
    "90_new-launcher.nemo_action": (DESKTOP, "Add an icon that starts a program"),
    "add-desklets.nemo_action": (DESKTOP, "Small tools that stay on the desktop"),
    "calypso-add-to-menu.nemo_action": (CREATE, None),
    "calypso-convert-image.nemo_action": (IMAGES, None),
    "calypso-copy-path.nemo_action": (COPY, None),
    "calypso-make-executable.nemo_action": (OPEN, None),
    "calypso-move-to-new-folder.nemo_action": (COPY, None),
    "calypso-resize-image.nemo_action": (IMAGES, None),
    "calypso-rotate-left.nemo_action": (IMAGES, ""),
    "calypso-rotate-right.nemo_action": (IMAGES, ""),
    "change-background.nemo_action": (DESKTOP, ""),
    "mount-archive.nemo_action": (ARCHIVES, "Open an archive without unpacking it"),
    "set-as-background.nemo_action": (IMAGES, ""),
    "set-resolution.nemo_action": (DESKTOP, ""),
}

# Name, group and description, by the name that the extension gives itself.
EXTENSIONS = {
    "nemo-compare": ("Compare", OTHER, "See the differences between files or folders"),
    "nemo-dropbox": ("Dropbox", ARCHIVES, "Share files and see their status"),
    "nemo-filename-repairer": (
        "Repair File Names",
        ORGANIZE,
        "Fix names that show the wrong characters",
    ),
    "nemo-fileroller": (
        "Compress and Extract",
        ARCHIVES,
        "Create and unpack archives such as ZIP files",
    ),
    "nemo-image-converter": (
        "Resize and Rotate Images (extension)",
        IMAGES,
        "Similar to Calypso's image actions",
    ),
    "nemo-pastebin": ("Pastebin", ARCHIVES, "Publish text files on a website"),
    "nemo-share": (
        "Sharing Options",
        ARCHIVES,
        "Share folders with other computers on your network",
    ),
}


class Setting:
    """A switch that has its own setting."""

    def __init__(self, settings, key):
        self.settings, self.key = settings, key

    @property
    def locked(self):
        return not self.settings.is_writable(self.key)

    def get(self):
        return self.settings.get_boolean(self.key)

    def set(self, on):
        if self.settings.props.schema_id == MENU:
            native_settings.claim(self.key)
        self.settings.set_boolean(self.key, on)


class Listed:
    """A switch for an entry in one of Nemo's lists of things to turn off."""

    def __init__(self, settings, key, name):
        self.settings, self.key, self.name = settings, key, name

    @property
    def locked(self):
        return not self.settings.is_writable(self.key)

    def get(self):
        return self.name not in self.settings.get_strv(self.key)

    def set(self, on):
        # Read again each time, to keep what others have changed.
        names = [name for name in self.settings.get_strv(self.key) if name != self.name]
        self.settings.set_strv(self.key, names if on else [*names, self.name])


@dataclass
class Item:
    name: str
    group: str
    description: str
    origin: str  # NEMO, CALYPSO, ACTION or EXTENSION
    source: str  # The technical name: a setting, file or extension.
    switches: dict  # {where it appears: switch}
    icon: str = ""
    keywords: str = ""
    needs_restart: bool = False

    @property
    def state(self):
        """True or False, or None if it is on in only some places."""
        states = {switch.get() for switch in self.switches.values()}
        return states.pop() if len(states) == 1 else None

    @property
    def locked(self):
        return any(switch.locked for switch in self.switches.values())

    def set(self, on):
        for switch in self.switches.values():
            if switch.get() != on:
                switch.set(on)

    def matches(self, text):
        """Whether every word of a search is found."""
        known = " ".join((self.name, self.description, self.keywords, self.group))
        known = known.replace("&", "and &")  # Either one finds a group.
        known = known.casefold()
        return all(word in known for word in text.casefold().split())


@dataclass
class Settings:
    """Opens Nemo's settings. Tests provide their own."""

    backend: object = None
    opened: dict = field(default_factory=dict)

    def get(self, schema):
        """Return the settings, or None if this Nemo does not have them."""
        if schema not in self.opened:
            source = Gio.SettingsSchemaSource.get_default()
            exists = source is not None and source.lookup(schema, True) is not None
            self.opened[schema] = (
                Gio.Settings.new_with_backend(schema, self.backend)
                if exists and self.backend
                else Gio.Settings.new(schema)
                if exists
                else None
            )
        return self.opened[schema]

    def find(self, schema, key):
        settings = self.get(schema)
        if settings is None or not settings.props.settings_schema.has_key(key):
            return None
        return settings


def built_in_items(settings):
    """Return the items that are part of Nemo, leaving out any it does not have."""
    items, known = [], set()
    for name, group, description, keywords, places in BUILT_IN:
        switches, source = {}, []
        for place, setting in places.items():
            schema, key = setting if isinstance(setting, tuple) else (MENU, setting)
            known.add(key)
            if found := settings.find(schema, key):
                switches[place] = Setting(found, key)
                source.append(f"{schema} {key}")
        if switches:
            source = "\n".join(source)
            items.append(
                Item(name, group, description, NEMO, source, switches, "", keywords)
            )
    if menu := settings.get(MENU):  # Items that a newer Nemo may have added.
        schema = menu.props.settings_schema
        for key in sorted(set(schema.list_keys()) - known):
            if schema.get_key(key).get_value_type().dup_string() == "b":
                name = key.partition("-menu-")[2].replace("-", " ").capitalize() or key
                place = FILES if key.startswith("selection") else SPACE
                summary = schema.get_key(key).get_summary() or ""
                switches = {place: Setting(menu, key)}
                items.append(Item(name, OTHER, summary, NEMO, f"{MENU} {key}", switches))
    return items


def action_folders():
    folders = [*GLib.get_system_data_dirs(), GLib.get_user_data_dir()]
    return [Path(folder) / "nemo" / "actions" for folder in folders]


def plain(text, selected="…"):
    """Remove the marks that Nemo replaces or uses for keyboard access."""
    text = re.sub(r"%[a-zA-Z]", selected, text)
    return re.sub(r"_(.)", r"\1", text).strip()


def read_action(path):
    """Return an action's details, or None if Nemo would not show it."""
    file = GLib.KeyFile()
    try:
        file.load_from_file(str(path), GLib.KeyFileFlags.NONE)
        name = file.get_locale_string("Nemo Action", "Name", None)
    except GLib.Error:
        return None

    def value(key):
        try:
            return file.get_locale_string("Nemo Action", key, None)
        except GLib.Error:
            return ""

    if value("Active").strip().lower() == "false":
        return None
    conditions = [part.strip() for part in value("Conditions").split(";")]
    return {
        "name": plain(name),
        "description": plain(value("Comment"), "the selected item"),
        "icon": value("Icon-Name"),
        "desktop": "desktop" in conditions,
        "space": value("Selection").strip().lower() == "none",
    }


def action_items(settings, folders=None, labels=None):
    """Return the installed actions. labels has the names that the user gave them."""
    plugins = settings.find(PLUGINS, "disabled-actions")
    if plugins is None:
        return []
    files = {}
    for folder in action_folders() if folders is None else folders:
        for path in sorted(folder.glob("*.nemo_action")):
            files[path.name] = path  # One switch covers all files with this name.
    if labels is None:
        labels = custom_labels()
    items = []
    for name, path in files.items():
        details = read_action(path)
        if details is None:
            continue
        group, description = KNOWN_ACTIONS.get(name, (OTHER, None))
        ours = name in KNOWN_ACTIONS and name.startswith("calypso-")
        place = SPACE if details["space"] else FILES
        items.append(
            Item(
                labels.get(name) or details["name"],
                DESKTOP if details["desktop"] else group,
                details["description"] if description is None else description,
                CALYPSO if ours else ACTION,
                str(path),
                {place: Listed(plugins, "disabled-actions", name)},
                details["icon"],
                details["name"],  # Found by its original name too.
            )
        )
    return items


def custom_labels():
    try:
        text = menu_layout.read_text(menu_layout.layout_path())
        nodes = menu_layout.parse(text)["toplevel"] if text else []
    except (OSError, ValueError, RecursionError):
        return {}  # Nemo ignores such a layout too.
    return dict(menu_layout.action_labels(nodes))


def list_extensions():
    """Return the output of the program that Nemo itself uses for this.

    It loads every extension, so it can take a moment.
    """
    places = ("/usr/lib/*/nemo", "/usr/lib/nemo", "/usr/libexec", "/usr/libexec/nemo")
    for place in places:
        for program in glob.glob(f"{place}/nemo-extensions-list"):
            try:
                return subprocess.run(
                    [program], capture_output=True, text=True, errors="replace", timeout=20
                ).stdout
            except (OSError, subprocess.SubprocessError):
                return ""
    return ""


def extension_items(settings, output):
    """Return the installed extensions, from the output of list_extensions()."""
    plugins = settings.find(PLUGINS, "disabled-extensions")
    if plugins is None:
        return []
    items = []
    for line in output.splitlines():
        mark, _, rest = line.partition(":::")
        if mark != "NEMO_EXTENSION" or not rest:
            continue
        key, name, description = (*rest.split(":::"), "", "")[:3]
        known = name.lower().replace(" ", "-")  # Older versions: "Nemo Fileroller".
        title, group, text = EXTENSIONS.get(known, (name or key, OTHER, description))
        items.append(
            Item(
                title,
                group,
                text,
                EXTENSION,
                name or key,
                {FILES: Listed(plugins, "disabled-extensions", key)},
                keywords=f"{name} {description}",
                needs_restart=True,
            )
        )
    return items


def grouped(items):
    """Return [(group, its items)], leaving out empty groups."""
    groups = [(group, [i for i in items if i.group == group]) for group in GROUPS]
    return [(group, members) for group, members in groups if members]
