# Calypso

Calypso adds useful, clearly named actions to the right-click menu of Nemo, the
file manager in Linux Mint Cinnamon. No terminal knowledge is needed to use them.

Calypso uses Nemo's own action system. It has no background service, makes no
changes to Nemo itself, and never needs administrator rights to install.

**Status:** early development.

| Action | What it does |
| --- | --- |
| Copy File Path | Copies the full location of the selected files or folders as text, one per line |
| Move into New Folder | Asks for a folder name, creates the folder and moves the selected items into it |
| Make Executable | Allows a script, AppImage or other program to run. Shown only for such files, and only if they cannot run yet |
| Add to Application Menu | Adds an AppImage to the application menu, with its name, icon and category filled in. Can also create a desktop shortcut |
| Convert Image | Saves a copy as JPEG, PNG or WebP |
| Resize Image | Saves a smaller or larger copy, keeping the proportions |
| Rotate Left, Rotate Right | Turns the image itself by a quarter. Rotating back undoes it |

The image actions appear only when everything selected is a JPEG, PNG, WebP, BMP, TIFF
or GIF image. The installer offers to group them in an **Image Tools** submenu.
Photo details such as date and location are kept, unless you tick **Remove metadata**.

Move into New Folder never merges with or replaces anything that already exists.
If some items cannot be moved, it lists which were moved and which were not. Nemo's
**Undo** does not cover it.

Add to Application Menu reads the AppImage without running it, and leaves it where
it is. Detecting the name and icon needs the `squashfs-tools` package. Without it,
the name is guessed from the file name. Adding a newer version under the same name
replaces the earlier entry. To remove an entry, delete its file from
`~/.local/share/applications/`; the names start with `calypso-`.

Nemo also has useful items that it hides by default. The installer offers to show
these:

| Built-in item | What it does |
| --- | --- |
| Make Link | Creates a shortcut to a file or folder |
| Move to | Moves items to a folder you choose |
| Copy to | Copies items to a folder you choose |

See the [roadmap](docs/ROADMAP.md) for what comes next.

## Install

The target is Linux Mint 22.2 Cinnamon, in the normal (X11) session.

```bash
git clone https://github.com/adubbruh/Calypso.git
cd Calypso
./install.sh
```

Do not use `sudo`. The action appears the next time you right-click a file, with
no need to restart Nemo. To update, run `git pull` and then `./install.sh` again.

The installer adds these files:

```text
~/.local/share/nemo/actions/calypso-*.nemo_action
~/.local/share/nemo/actions/calypso/*.py
```

It then asks whether to show Nemo's hidden items. If you say yes, it saves how
those settings were in `~/.local/state/calypso/`, so they can be put back. If you
say no, nothing is changed, and it asks again the next time you run it.

It also asks whether to group the image actions in a submenu. This adds one entry to
`~/.config/nemo/actions-tree.json`, where Nemo keeps the arrangement of your actions.
Close Nemo's Preferences window first, if it is open.

## Change what the menu shows

Open **Calypso Settings** from the application menu. It lists Nemo's own items, actions
and extensions together, and each has a switch. Changes appear the next time you
right-click. Extensions are the exception: Nemo has to restart first, and the window
offers that.

![Calypso Settings](docs/images/menu-items.png)

To rename actions or arrange them in submenus, use Nemo's layout editor for now:
**Edit > Preferences > Plugins**. Do not edit the installed files, because they are
replaced when you update.

## Uninstall

```bash
./uninstall.sh
```

Keep the downloaded folder until then, because the script runs from it.

This removes only the files listed above and the Calypso Settings menu entry, and hides the built-in items again if
the installer was what showed them. It also removes the Image Tools submenu. Anything
you changed yourself in the meantime stays as you set it, and so do your Calypso
preferences in `~/.config/calypso`. Application menu entries and desktop shortcuts you created also
stay, and keep working. If you switched off or rearranged a
Calypso action in Nemo, Nemo keeps that preference. It has no effect while
Calypso is not installed.

## Project layout

```text
actions/            Files copied to Nemo's actions folder
  *.nemo_action     One file per menu item
  calypso/          Programs the menu items run, and code they share
docs/               Roadmap, research and testing guide
tests/              Automated tests
install.sh
uninstall.sh
```

To contribute, start with [how Nemo Actions work](docs/NEMO_ACTIONS.md) and the
[testing guide](docs/TESTING.md).

## License

Calypso is licensed under the [GNU General Public License, version 3](LICENSE).
