"""The user's choices for Calypso's own features. Installed by Calypso.

Only choices that differ from the defaults are stored. Actions read them when they
start, and a missing or damaged file never stops an action from working.
"""

import contextlib
import json
import os
import tempfile
from pathlib import Path

from gi.repository import GLib

# For each preference, the default and then the other possible values.
CHOICES = {
    "rotate": ("original", "copy"),
    "convert-format": ("automatic", "JPEG", "PNG", "WEBP"),
    "convert-quality": (90, *range(1, 90), *range(91, 101)),
    "resize-size": ("Medium", "Small", "Large", "percent"),
    "remove-metadata": (False, True),
}


def preferences_path():
    return Path(GLib.get_user_config_dir()) / "calypso" / "settings.json"


def allowed(name, value):
    # The types are compared too, because True counts as equal to 1.
    return any(value == c and type(value) is type(c) for c in CHOICES[name])


def read(path):
    """Return everything in the file. Raises ValueError if it is damaged."""
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(stored, dict):
        raise ValueError("its contents were not understood")
    return stored


def load(path=None):
    """Return every preference. Anything unusable gets its default."""
    try:
        stored = read(path or preferences_path())
    except (OSError, ValueError, RecursionError):
        stored = {}
    return {
        name: stored[name] if name in stored and allowed(name, stored[name]) else choices[0]
        for name, choices in CHOICES.items()
    }


def save(name, value, path=None):
    """Store one preference, and keep everything else in the file."""
    path = path or preferences_path()
    if not allowed(name, value):
        raise ValueError(f"{value!r} is not a choice for {name}")
    try:
        stored = read(path)
    except (ValueError, RecursionError):
        os.replace(path, f"{path}.damaged")  # Kept, in case it can be repaired.
        stored = {}
    stored.pop(name, None)
    if value != CHOICES[name][0]:
        stored[name] = value
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".settings-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(stored, file, indent=2)
            file.write("\n")
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
