#!/usr/bin/python3 -B
"""Rotate images by a quarter turn.

Installed by Calypso and run by calypso-rotate-left.nemo_action and
calypso-rotate-right.nemo_action with the direction, the ID of Nemo's window and
the selected paths.
"""

import sys

import image_batch
import preferences


def main():
    direction = sys.argv.pop(1) if len(sys.argv) > 1 else ""
    if direction not in ("left", "right"):
        print("Usage: rotate_image.py left|right WINDOW FILE...", file=sys.stderr)
        return 1
    title = f"Rotate {direction.capitalize()}"
    selected = image_batch.selection(title)
    if selected is None:
        return 1
    xid, paths = selected

    copy = preferences.load()["rotate"] == "copy"

    def work(path):
        image_batch.images.rotate(path, direction == "right", copy)

    return image_batch.run(title, "Rotating", paths, work, xid)


if __name__ == "__main__":
    sys.exit(main())
