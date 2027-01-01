#!/usr/bin/python3 -B
"""Allow a file to run as a program.

Installed by Calypso and run by calypso-make-executable.nemo_action.
"""

import os
import stat
import sys

from dialogs import NO_PATH, show_error


def make_executable(path):
    """Let everyone who can read the file also run it."""
    mode = stat.S_IMODE(os.stat(path).st_mode)
    wanted = mode | (mode & 0o444) >> 2
    os.chmod(path, wanted)
    # Some drives, such as those formatted for Windows, ignore the change.
    if stat.S_IMODE(os.stat(path).st_mode) != wanted:
        raise OSError(
            0, "The drive it is on does not support this. Try copying it to your "
            "Home folder first."
        )


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if not path:
            raise OSError(0, NO_PATH)
        make_executable(path)
    except OSError as error:
        show_error(
            "Make Executable", "Could not make the file executable", error.strerror
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
