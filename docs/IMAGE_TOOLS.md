# Image Tools (proposed)

**Status: proposed, not started.** Waiting for the decisions listed at the end.

Findings are marked Tested, Source or Assumed, as in
[NEMO_ACTIONS.md](NEMO_ACTIONS.md).

## What already exists

**`nemo-image-converter`**, Mint's optional extension, adds Resize Images and Rotate
Images. It cannot convert, despite its name.

| Requirement | The extension |
| --- | --- |
| Never overwrite silently | Replaces an existing file with the same name; its code has a FIXME for this (Source; same command Tested) |
| Show only for compatible files | Appears if any selected file is an image, then ignores the others (Source) |
| Meaningful errors | Always suggests a folder permission problem (Source) |
| Orientation | Applies the size to the unrotated photo, so width and height are swapped for many phone photos (same command Tested) |
| Submenu | Not possible: Nemo's layout file covers actions only (Source) |

It also uses an older ImageMagick command. The Spices that convert images were not
reviewed in detail.

**Libraries**

| Library | Result |
| --- | --- |
| **Pillow** (`python3-pil`) | Recommended. The `cinnamon` package depends on it (Source), so it needs no extra install. Reads and writes JPEG, PNG and WebP, and keeps EXIF data and color profiles (Tested) |
| GdkPixbuf | Cannot write WebP without another package, and keeps little metadata |
| ImageMagick | An extra package. Turned transparent areas into their hidden color when converting PNG to JPEG, and split an animation into numbered files (Tested) |

## Proposal

Build four Nemo Actions on Pillow, with the same dialog code as the other features.
Reuse nothing from the extension. People who have it installed can keep it.

- `calypso-convert-image`, `calypso-resize-image`, `calypso-rotate-left` and
  `calypso-rotate-right`, each shown only if every selected file is a supported image.
- `images.py` does the image work and has no window, so it can be tested alone.
- `lib/menu_layout.py` edits Nemo's layout file, for the installer now and Calypso
  Settings later.

**Formats.** Input: JPEG, PNG, WebP, BMP, TIFF and GIF. Output: JPEG, PNG and WebP.
Resize and rotate keep the format. HEIC and AVIF would need packages that Ubuntu 24.04
does not offer for Pillow, so they are left out.

### Dialogs

- **Convert:** format, quality (JPEG and WebP only), and a background color, shown only
  when an image with transparency becomes a JPEG. Images already in the chosen format
  are skipped, and the dialog says so.
- **Resize:** up to 1280, 1920 or 2560 pixels on the longest side, a percentage, or a
  custom size with **Keep proportions** ticked. The first three never enlarge. With
  several images, a custom size is the largest size each may have.
- **Rotate:** no dialog. Nothing is shown unless it takes a while or something fails.
- Several images show progress with a Stop button, and a list of any that failed.

### Files and quality

- **Originals are never changed.** New names are `photo.png`,
  `photo (1600 × 1200).jpg` and `photo (rotated).jpg`. If one is taken, a number is
  added. Each file is completed before it gets its final name.
- **Orientation** is applied to the picture and the tag removed, so every program shows
  it the same way.
- **Kept:** EXIF data, including date and location, and the color profile. Pillow does
  not keep XMP data, such as ratings from photo programs. (Tested)
- **Rotating a JPEG** compresses it again, with the original's settings. The loss is
  small, and the original remains.
- **Left alone, with an explanation:** animations, because only the first frame would
  remain, and PNGs with 16-bit color, because Pillow reduces them to 8-bit. Both can be
  detected. (Tested)
- Damaged files and very large images give their own message.

## Image Tools submenu

Tested in Nemo 6.4.5 with a layout that already had a user's submenu and renamed
action:

- The submenu is hidden when none of its actions apply.
- The change appears without restarting Nemo.
- Actions missing from the layout stay in the main menu, below those in it. So if there
  was no layout before, Image Tools appears above the other actions.

Rules for changing the file:

1. Ask first. Without the submenu, the four actions appear in the main menu.
2. Add one submenu at the end. Leave everything else as it is, including entries
   Calypso does not recognize.
3. Skip any of the four actions the user has already placed somewhere.
4. If the file cannot be understood, leave it alone and say so.
5. Keep a backup, and check that the file has not changed just before writing.
6. Write in place, because Nemo does not notice a replaced file until it restarts.
7. Record what was added. If the user later removes or changes the submenu, do not add
   it again.
8. On uninstall, remove only Calypso's four entries, and the submenu if that leaves it
   empty. Delete the file only if Calypso created it and nothing else is in it. Never
   restore the backup automatically, because that would undo later changes.

**Remaining risk:** if Nemo's layout editor is open at the time, saving there writes
back its older copy. (Source) The installer will say to close it first.

## Decisions needed

1. **Rotate: new file or change the original?** Proposed: a new file, as the milestone
   asks. Many people expect rotating to change the photo itself, and copies can pile up.
   It could become an option in Calypso Settings.
2. **Location data:** proposed to keep it, as with a normal copy. The alternative is a
   **Remove location and camera details** checkbox, useful before sharing.
3. **Submenu default:** proposed that the installer asks, with Yes as the default.
