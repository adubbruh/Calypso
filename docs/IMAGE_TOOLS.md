# Image Tools

How the image actions work, and why.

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

## Design

Four Nemo Actions use Pillow, and the same dialog code as the other features. Nothing
is reused from the extension. People who have it installed can keep it.

- `calypso-convert-image`, `calypso-resize-image`, `calypso-rotate-left` and
  `calypso-rotate-right`, each shown only if every selected file is a supported image.
- TIFF files are matched by file name, because camera RAW files also count as TIFF.
  (Tested)
- `images.py` does the image work and has no window.
- `menu_layout.py` edits Nemo's layout file, for the installer now and Calypso
  Settings later.

**Formats.** Input: JPEG, PNG, WebP, BMP, TIFF and GIF. Output: JPEG, PNG and WebP.
Resize and rotate keep the format. HEIC and AVIF would need packages that Ubuntu 24.04
does not offer for Pillow, so they are left out.

### Dialogs

- Both dialogs have a **Remove metadata** checkbox, off by default.
- **Convert:** format, quality (JPEG and WebP only), and a background color, shown only
  when an image that supports transparency becomes a JPEG. Images already in the chosen format
  are skipped, and the dialog says so.
- **Resize:** up to 1280, 1920 or 2560 pixels on the longest side, a percentage, or a
  custom size with **Keep proportions** ticked. The first three never enlarge. With
  several images, a custom size is the largest size each may have.
- **Rotate:** no dialog. Nothing is shown unless it takes a while or something fails.
- Several images show progress with a Stop button, and a list of any that failed.

### Converting and resizing

- **New files.** Names are `photo.png` and `photo (1600 × 1200).jpg`. If one is taken, a
  number is added. Each file is completed before it gets its final name.
- **Orientation** is applied to the picture, so every program shows it the same way.

### Rotating

Rotating changes the file itself, unless the user prefers a copy.

| Format | Method | Loss |
| --- | --- | --- |
| JPEG, TIFF | Changes only the orientation setting. Everything else in the file stays the same | None |
| PNG, BMP, GIF, lossless WebP | Rewrites the picture, and compares the result with it | None |
| Other WebP | Compresses it again at high quality | Slight |

- Programs that ignore the orientation setting show such a JPEG or TIFF unrotated.
  Nemo's thumbnails follow it for JPEG. (Tested)
- **The original is safe:** a complete copy is written next to it and checked, and then
  takes its place in one step. A full drive or a damaged image leaves the original as
  it was. (Tested) If another program changed the file meanwhile, its version is kept.
- Two quick clicks are handled one after the other, so both count.
- Permissions are kept. Files that are read-only are refused.

### Metadata

- **Kept:** date, camera, location, author and similar EXIF data, XMP data such as
  ratings, PNG text, and the color profile.
- **Updated to match the new image:** orientation and pixel size, in EXIF and XMP.
- **Not copied** when converting or resizing: the small preview inside EXIF, which would
  be out of date, and the older IPTC format.
- **Remove metadata** leaves out everything except the color profile, which is needed
  to show the right colors.

### Images that are refused

- Animations and files with several pages, because only the first would remain.
- More than 8 bits per color, because Pillow would reduce it. Rotating such a TIFF works.
- Camera RAW files, damaged files, and images over 250 megapixels.

## Image Tools submenu

Tested in Nemo 6.4.5 with a layout that already had a user's submenu and renamed
action:

- The submenu is hidden when none of its actions apply.
- The change appears without restarting Nemo.
- Actions missing from the layout stay in the main menu, below those in it. So if there
  was no layout before, Image Tools appears above the other actions.

Rules for changing the file:

1. Ask first, with Yes as the default. Without the submenu, the four actions appear in the main menu.
2. Add one submenu at the end. Leave everything else as it is, including entries
   Calypso does not recognize.
3. Skip any of the four actions the user has already placed somewhere.
4. If the file cannot be understood, leave it alone and say so.
5. Keep a copy of the earlier contents, and check that the file has not changed just before writing.
6. Write in place, because Nemo does not notice a replaced file until it restarts.
7. Record what was added. If the user later removes or changes the submenu, do not add
   it again.
8. On uninstall, remove only the entries Calypso added, and the submenu if that leaves
   it empty. If nothing else changed, the file returns to exactly what it was.

**Remaining risk:** if Nemo's layout editor is open at the time, saving there writes
back its older copy. (Source) The installer says to close it first.

## For Calypso Settings

The image tools read these choices from `~/.config/calypso/settings.json`. Until the
settings window exists, the file can only be edited by hand.

| Name | Values, with the default first |
| --- | --- |
| `rotate` | `"original"`, `"copy"` |
| `convert-format` | `"automatic"`, `"JPEG"`, `"PNG"`, `"WEBP"` |
| `convert-quality` | `90`, or any number from 1 to 100 |
| `resize-size` | `"Medium"`, `"Small"`, `"Large"`, `"percent"` |
| `remove-metadata` | `false`, `true`. Used when converting and resizing |

Rotated copies are called `photo (rotated).jpg`.
