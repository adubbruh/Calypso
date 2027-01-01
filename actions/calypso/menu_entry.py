"""Create and find application menu entries. Installed by Calypso.

Entries are standard .desktop files. They keep working without Calypso.
"""

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

GROUP = "Desktop Entry"
MARKER = "X-Calypso"  # Identifies entries that Calypso may replace.
ICON_SIZE = 256

# As shown in Cinnamon's menu, with the standard category behind each one.
CATEGORIES = {
    "Accessories": "Utility",
    "Development": "Development",
    "Education": "Education",
    "Games": "Game",
    "Graphics": "Graphics",
    "Internet": "Network",
    "Multimedia": "AudioVideo",
    "Office": "Office",
    "Science": "Science",
    "System": "System",
    "Other": "",
}


@dataclass
class Entry:
    path: Path
    name: str
    command: str | None  # The program it runs, with links resolved.
    ours: bool
    icon: str


# Finding entries


def applications_folder():
    return Path(GLib.get_user_data_dir()) / "applications"


def command_path(command):
    """Return the program that an Exec line runs, or None."""
    try:
        _ok, words = GLib.shell_parse_argv(command)
    except GLib.Error:
        return None
    words = [word.replace("%%", "%") for word in words]
    if os.path.basename(words[0]) == "env":
        words = [word for word in words[1:] if not re.match(r"-|\w+=", word)]
    program = words and (
        words[0] if os.path.isabs(words[0]) else GLib.find_program_in_path(words[0])
    )
    return os.path.realpath(program) if program else None


def read_entry(path):
    """Return the entry in a .desktop file, or None if the menu does not show it."""
    file = GLib.KeyFile()

    def get(key, default=""):
        try:
            return file.get_locale_string(GROUP, key, None)
        except GLib.Error:
            return default

    try:
        file.load_from_file(str(path), GLib.KeyFileFlags.NONE)
    except GLib.Error:
        return None
    desktops = set(os.environ.get("XDG_CURRENT_DESKTOP", "X-Cinnamon").split(":"))
    only, never = (set(get(k).split(";")) - {""} for k in ("OnlyShowIn", "NotShowIn"))
    if (
        get("Type") != "Application"
        or "true" in (get("NoDisplay"), get("Hidden"))
        or (only and not only & desktops)
        or never & desktops
    ):
        return None
    return Entry(
        Path(path),
        get("Name"),
        command_path(get("Exec")),
        get(MARKER) == "true",
        get("Icon"),
    )


def menu_entries():
    """Return the entries in the menu. A user's file hides a system one."""
    seen, entries = set(), []
    for folder in [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()]:
        base = Path(folder) / "applications"
        for path in sorted(base.rglob("*.desktop")):
            identifier = str(path.relative_to(base)).replace("/", "-")
            if identifier not in seen:
                seen.add(identifier)
                entries.append(read_entry(path))
    return [entry for entry in entries if entry]


def find_existing(name, executable, entries):
    """Return (entry to replace, reason that the name or file can't be used)."""
    executable = os.path.realpath(executable)
    same_file = [e for e in entries if e.command == executable]
    same_name = [e for e in entries if e.name.casefold() == name.casefold()]
    for entry in same_file:
        if not entry.ours:
            return None, f"This file is already in the menu as “{entry.name}”."
    for entry in same_name:
        if not entry.ours or (same_file and entry not in same_file):
            return None, f"“{entry.name}” is already in the menu. Choose another name."
    return next(iter(same_file + same_name), None), ""


# Creating entries


def quote(path):
    """Write a path for an Exec line, so that every character is taken literally."""
    escaped = re.sub(r'(["`$\\])', r"\\\1", path).replace("%", "%%")
    # A program path with % is rejected by GLib, but an argument is not.
    return f'env "{escaped}"' if "%" in path else f'"{escaped}"'


def categories_for(choice, detected):
    """Keep an application's own categories if they fit the chosen one."""
    main = CATEGORIES[choice]
    if main in detected:
        return detected
    return [main] if main else []


def category_from(detected):
    """Return the menu category to suggest."""
    for category in detected:
        for label, main in CATEGORIES.items():
            if main and main == category:
                return label
    return "Other"


def icon_to_png(data):
    """Convert image data to a PNG no larger than ICON_SIZE."""
    loader = GdkPixbuf.PixbufLoader()

    def on_size(loader, width, height):
        info = loader.get_format()
        scale = ICON_SIZE / max(width, height, 1)
        if scale < 1 or (info and info.is_scalable()):
            loader.set_size(max(1, int(width * scale)), max(1, int(height * scale)))

    loader.connect("size-prepared", on_size)
    try:
        loader.write(data)
    finally:
        loader.close()
    return loader.get_pixbuf().save_to_bufferv("png", [], [])[1]


def write_file(path, data, mode):
    """Write a file in one step, so that nobody sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".calypso-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except OSError:
        os.unlink(temporary)
        raise


def new_entry_path(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "application"
    path, number = applications_folder() / f"calypso-{slug}.desktop", 2
    while path.exists():
        path = applications_folder() / f"calypso-{slug}-{number}.desktop"
        number += 1
    return path


def icon_folder():
    return Path(GLib.get_user_data_dir()) / "icons"


def install_icon(icon, stem):
    """Return an Icon value. Images are copied, so the original can be deleted."""
    if not os.path.isabs(icon):
        return icon
    png = icon_to_png(Path(icon).read_bytes())
    # A new name for a new image, because desktops remember images by name.
    digest = hashlib.sha256(png).hexdigest()[:8]
    path = icon_folder() / f"{stem}-{digest}.png"
    write_file(path, png, 0o644)
    return str(path)


def remove_icon(icon):
    path = Path(icon)
    if path.parent == icon_folder() and path.name.startswith("calypso-"):
        path.unlink(missing_ok=True)


def build(name, executable, icon, categories, details):
    file = GLib.KeyFile()
    texts = {
        "Type": "Application",
        "Name": name,
        **details.fields,
        "Exec": f"{quote(executable)} {details.field_code}".strip(),
        "Icon": icon,
        "Terminal": "true" if details.terminal else "false",
        MARKER: "true",
    }
    for key, value in texts.items():
        file.set_string(GROUP, key, value)
    if categories:
        file.set_string_list(GROUP, "Categories", categories)
    try:
        Gio.DesktopAppInfo.new_from_keyfile(file)
    except TypeError:
        raise OSError("The desktop does not accept this file as a program") from None
    return file.to_data()[0].encode("utf-8")


def add(name, executable, icon, categories, details, replace=None):
    """Create a menu entry and return its path.

    Replacing keeps the file name, so panel and favorite links still work.
    """
    path = replace.path if replace else new_entry_path(name)
    installed_icon = install_icon(icon, path.stem)
    try:
        write_file(
            path, build(name, executable, installed_icon, categories, details), 0o644
        )
    except OSError:
        if not replace or replace.icon != installed_icon:
            remove_icon(installed_icon)
        raise
    if replace and replace.icon != installed_icon:
        remove_icon(replace.icon)
    return path


def desktop_folder():
    return GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)


def update_desktop_shortcuts(replaced, entry_path):
    """Point existing shortcuts for a replaced entry at the new one.

    Returns whether there were any.
    """
    shortcuts = [
        path
        for path in Path(desktop_folder() or "/nonexistent").glob("*.desktop")
        if (entry := read_entry(path))
        and entry.ours
        and entry.command == replaced.command
    ]
    for path in shortcuts:
        write_file(path, entry_path.read_bytes(), 0o755)
    return bool(shortcuts)


def add_desktop_shortcut(entry_path, name):
    """Copy a menu entry to the desktop."""
    folder = desktop_folder()
    if not folder or not os.path.isdir(folder):
        raise OSError("The Desktop folder was not found")
    base = name.replace("/", "-").lstrip(".") or "Application"
    path, number = Path(folder) / f"{base}.desktop", 2
    while os.path.lexists(path):
        existing = read_entry(path)
        if existing and existing.ours:
            break  # An earlier shortcut to the same menu entry.
        path = Path(folder) / f"{base} {number}.desktop"
        number += 1
    # Nemo only starts desktop launchers that are executable.
    write_file(path, entry_path.read_bytes(), 0o755)
    return path
