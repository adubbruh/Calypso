"""Read an AppImage's name and icon without running it. Installed by Calypso.

An AppImage is a small program followed by a compressed file system. The usual
way to look inside is to run it with --appimage-extract, which executes code from
a file that may not be trusted. This uses unsquashfs to read single files instead,
as Mint's own AppImage thumbnailer does.
"""

import re
import shutil
import struct
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path

from gi.repository import GLib

GROUP = "Desktop Entry"
SIZE_LIMIT = 5_000_000  # Bytes. Far more than any launcher or icon needs.
TIME_LIMIT = 10  # Seconds.


@dataclass
class Details:
    name: str
    fields: dict = field(default_factory=dict)  # Optional launcher text.
    categories: list = field(default_factory=list)
    terminal: bool = False
    field_code: str = ""  # How the program accepts files, such as %F.
    icon: bytes | None = None


def name_from_file(path):
    """Guess a name: audacity-linux-3.7.5-x64.AppImage becomes Audacity."""
    stem = re.sub(r"\.appimage$", "", Path(path).name, flags=re.IGNORECASE)
    words = []
    for word in re.split(r"[-_ ]+", stem):
        if re.fullmatch(r"v?\d.*|linux.*|x64|x86|amd64|arm64|aarch64", word, re.I):
            break
        words.append(word)
    name = " ".join(words).strip() or stem
    return name[:1].upper() + name[1:]


def squashfs_offset(path):
    """Return where the embedded file system starts, or None."""
    with open(path, "rb") as file:
        header = file.read(64)
        if len(header) < 64 or header[:4] != b"\x7fELF" or header[5] != 1:
            return None
        # The section table's position, then its entry size and count.
        if header[4] == 2:
            (start,), (size, number) = (
                struct.unpack_from("<Q", header, 40),
                struct.unpack_from("<HH", header, 58),
            )
        else:
            (start,), (size, number) = (
                struct.unpack_from("<I", header, 32),
                struct.unpack_from("<HH", header, 46),
            )
        offset = start + size * number
        file.seek(offset)
        return offset if file.read(4) == b"hsqs" else None


def unsquashfs(path, offset, *options, files=()):
    """Return the output of unsquashfs, or None if it failed or was too large."""
    with subprocess.Popen(
        ["unsquashfs", "-no-wildcards", "-o", str(offset), *options, path, *files],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        timer = threading.Timer(TIME_LIMIT, process.kill)
        timer.start()
        try:
            output = process.stdout.read(SIZE_LIMIT + 1)
            if len(output) > SIZE_LIMIT:
                process.kill()
        finally:
            process.stdout.close()
            process.wait()
            timer.cancel()
    # It may have finished before it could be stopped, so check the size as well.
    complete = process.returncode == 0 and len(output) <= SIZE_LIMIT
    return output if complete else None


def read_launcher(path, offset, names):
    """Return the main embedded launcher. Some AppImages contain several."""
    fallback = None
    for name in names:
        data = unsquashfs(path, offset, "-follow-symlinks", "-cat", files=[name])
        data = data or b""
        launcher = GLib.KeyFile()
        try:
            launcher.load_from_data(
                data.decode("utf-8"), len(data), GLib.KeyFileFlags.NONE
            )
            launcher.get_locale_string(GROUP, "Name", None)
        except (GLib.Error, UnicodeDecodeError):
            continue
        if not get_boolean(launcher, "NoDisplay"):
            return launcher
        fallback = fallback or launcher
    return fallback


def get_text(launcher, key):
    try:
        return launcher.get_locale_string(GROUP, key, None)
    except GLib.Error:
        return ""


def get_boolean(launcher, key):
    try:
        return launcher.get_boolean(GROUP, key)
    except GLib.Error:
        return False


def read(path):
    """Return what can be found out about an AppImage.

    Falls back to a name based on the file name.
    """
    details = Details(name_from_file(path))
    offset = squashfs_offset(path)
    if offset is None or not can_read():
        return details

    listing = unsquashfs(path, offset, "-max-depth", "1", "-d", "", "-l") or b""
    names = [
        line.lstrip("/") for line in listing.decode("utf-8", "replace").splitlines()
    ]
    icons = [".DirIcon"]
    launcher = read_launcher(path, offset, [n for n in names if n.endswith(".desktop")])
    if launcher is not None:
        details.name = get_text(launcher, "Name").strip() or details.name
        for key in ("GenericName", "Comment", "Keywords", "StartupWMClass"):
            if get_text(launcher, key):
                details.fields[key] = get_text(launcher, key)
        details.categories = [c for c in get_text(launcher, "Categories").split(";") if c]
        details.terminal = get_boolean(launcher, "Terminal")
        code = re.search(r"(?<!%)%[fFuU]", get_text(launcher, "Exec"))
        details.field_code = code.group() if code else ""
        icon = get_text(launcher, "Icon")
        icons += [n for n in (icon, f"{icon}.svg", f"{icon}.png") if n in names]
    for icon in icons:
        details.icon = unsquashfs(
            path, offset, "-follow-symlinks", "-cat", files=[icon]
        )
        if details.icon:
            break
    return details


def can_read():
    return shutil.which("unsquashfs") is not None
