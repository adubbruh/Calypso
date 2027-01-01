# How Nemo Actions work, and what that means for Calypso

Findings are marked by how they were established:

- **Tested:** seen in a running Nemo 6.4.5, built from source on Ubuntu 24.04.
- **Source:** read in the Nemo 6.4.5 code, but not run.
- **Assumed:** not confirmed.

The first real test on Linux Mint reported Nemo 6.4.5, the same version. Check yours
with `nemo --version`.

## Capabilities and limits

### Submenus

- An action file cannot place itself in a submenu. (Source)
- Submenus are defined in one file, `~/.config/nemo/actions-tree.json`, normally
  written by Nemo's layout editor. A submenu there works. (Tested)
- That file covers every action the user has, so Calypso cannot ship its own.
  Actions missing from the file still appear at the top level. (Source)
- Nemo notices a layout file written in place, but not one moved into place, until
  it restarts. (Tested)
- A submenu is hidden when none of its actions apply. (Tested)
- Entries must use the full file name, such as `calypso-copy-path.nemo_action`.
  Nemo's `actions-tree.md` shows `name@untracked` instead, and **that form
  crashes Nemo 6.4.5**. (Tested) `nemo_make_action_uuid_for_path()` returns freed
  memory for names without the `.nemo_action` ending. The same code is still in
  the Nemo 6.7.9 source.

### When an action is shown

- Actions can be limited by number of items, file extension, MIME type, location,
  file name, installed programs, D-Bus names and GSettings values. (Source)
- There is no built-in test for permissions, such as "already executable". An
  `exec` condition can run a program to decide, but Nemo waits for it whenever it
  updates the menu, so it must be fast. (Source)
- `Extensions=any` also matches desktop icons such as Computer and Trash.
  `Extensions=dir;nodirs;` matches all real files and folders without them.
  (Source)

### Running a program

- Nemo splits the command into arguments itself and does not use a shell, so a
  file name cannot inject commands. (Tested) Wrapping the command in `bash -c`
  would remove that protection, so Calypso must not do it.
- Without a `Quote` setting, a file name containing a line break reaches the
  program with a stray extra byte. `Quote=double` avoids this. (Tested)
- Items with no local path arrive as an empty argument when quoted. (Source)
- `Exec=<folder/program>` runs a program relative to the actions folder. That
  folder is not quoted, so its path must not contain spaces. (Source)
- If a program fails, Nemo shows nothing. Each action must report its own errors.
  (Source)

### Bundles and user settings

- There is no bundle format. Only `.nemo_action` files directly inside the
  actions folder are loaded; a subfolder can hold supporting programs. (Source)
- Nemo's own items follow their settings while Nemo is running. (Tested)
- New and removed actions are noticed while Nemo is running. (Tested)
- Users can switch off each action. Nemo stores this by file name in the
  `org.nemo.plugins disabled-actions` setting, so **file names must stay stable
  between releases**. (Source)

## What already exists

Built-in features are from the Nemo 6.4.5 source. Spices are optional actions
from Mint's
[cinnamon-spices-actions](https://github.com/linuxmint/cinnamon-spices-actions);
only their names, descriptions and the copy-path code were reviewed.

| Planned feature | Already available | Suggested approach |
| --- | --- | --- |
| Copy File Path | Nemo's Copy also pastes as a path in text fields, but nothing says so. Spice: `copy-path-to-clipboard@claudiux` | Built |
| Create Shortcut | **Make Link**, hidden by default (`selection-menu-make-link`) | Offered by the installer |
| Move To, choose a destination | **Move To** and **Copy To** with Browse, hidden by default (`selection-menu-move-to`, `selection-menu-copy-to`) | Offered by the installer |
| Move into a new folder | Spice: `move-into-a-new-folder@anaximeno` | Built |
| Make Executable | A checkbox in Properties > Permissions. Spice: `make-file-executable@RutarAndriy` | Built |
| Manage Permissions | Properties > Permissions; `show-advanced-permissions` shows more | Use Nemo's |
| Inspect File | Properties covers type, size, dates and link target | Postponed |
| Analyze Folder Size | Properties counts total size, without a breakdown | Look for an existing tool first |
| Add to Application Menu | Spice: `quick-desktop-entry@yfabrik` | Built, for AppImages |
| Troubleshoot Launch | Nothing found | Build |
| Rotate, Resize Image | The `nemo-image-converter` extension | Build. See [IMAGE_TOOLS.md](IMAGE_TOOLS.md) |
| Convert Image | Spice: `convert-image-format@el-amine-404` | Build. See [IMAGE_TOOLS.md](IMAGE_TOOLS.md) |

The existing copy-path Spice was not reused because it needs `xclip` and passes
file names through `bash -c`.

## Design of Add to Application Menu

**Reading the AppImage**

- **It is never run.** `--appimage-extract` would execute the file. Calypso finds the
  embedded file system from the file's header and reads single files with
  `unsquashfs`, with limits on time and size. Mint's AppImage thumbnailer uses the
  same tool. (Tested with Audacity 3.7.5)
- An AppImage can contain several launchers. Audacity has one that is hidden and
  only handles links, so hidden ones are skipped. (Tested)
- Without `unsquashfs`, or for the older type 1 format, the name comes from the file
  name and the icon is a generic one.

**The entry**

- It is a standard `.desktop` file in `~/.local/share/applications`. The icon is
  copied to `~/.local/share/icons`.
- The AppImage's own start command and file types are not copied. The command refers
  to files inside the AppImage, and the file types could change which program opens
  the user's documents.
- GLib refuses a program path that contains `%`, so those are started through `env`.
  (Tested)
- **Duplicates:** an entry counts as existing if it has the same name or runs the
  same file. Calypso replaces only its own entries.
- **Appearing without a restart:** Cinnamon's menu library reports new entries at
  once, but not if `~/.local/share/applications` did not exist at login. (Tested with
  the library, not in Cinnamon) The success message says so when that applies.

**Choosing an icon** uses the same XApp button as Cinnamon's launcher editor. XApp
2.8.2, in Ubuntu 24.04, cannot open picture files because of a bug fixed in 2.8.3.
Mint supplies its own newer version. (Assumed) The button crashes if it is destroyed
after use, so the window is only hidden. (Tested with 2.8.2)

**Other programs** are left out for now. Most scripts need a choice about opening a
terminal, and many programs need other files next to them. The code that creates
entries does not depend on AppImages.

## Design of Move into New Folder

- **Calypso moves the files itself.** Nemo offers `MoveURIs` over D-Bus, which would
  bring Nemo's progress window and Undo. But it does not report which items were
  moved, and its conflict prompt offers to merge or replace. (Source) The price is
  that Undo does not cover these moves.
- **Nothing is overwritten.** The folder is created in a way that fails if the name
  is taken, and two selected items with the same name are not both moved.
- **Between drives,** each item is copied in full before its original is removed. If
  the copy fails or is stopped, the partial copy is deleted and the original stays.
  (Tested)
- **"Current folder"** is the folder that holds the selected items. If they come from
  different folders, as in search results, a location must be chosen.

## Design of Make Executable

- Shown for file types that count as programs, and hidden by an `exec` condition if
  the file can already run. (Tested) Windows programs are left out by file name.
- It allows running for everyone who can read the file, and checks that the change
  took effect, because some drives ignore it.

## Design of Copy File Path

- **Python and GTK 3**, as preferred for the project. No extra packages should be
  needed, because Mint's own Nemo layout editor uses the same libraries.
- **Clipboard:** on X11, copied text normally disappears when its program exits.
  The helper hands the text to Cinnamon's clipboard manager and exits. If there is
  no manager, it waits until something else is copied. (Both tested)
- **Wayland:** Cinnamon's Wayland session is experimental and was not tested.
  Copying may not work there. (Assumed)
- **File names:** Calypso's files start with `calypso-` or sit in `calypso/`, and
  contain a marker line. The scripts refuse to replace or remove any file without
  that marker.
