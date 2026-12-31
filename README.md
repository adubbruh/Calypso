# Calypso

Calypso adds useful, clearly named actions to the right-click menu of Nemo, the
file manager in Linux Mint Cinnamon. No terminal knowledge is needed to use them.

Calypso uses Nemo's own action system. It has no background service, makes no
changes to Nemo itself, and never needs administrator rights to install.

**Status:** early development. One action works so far.

| Action | What it does |
| --- | --- |
| Copy File Path | Copies the full location of the selected files or folders as text, one per line |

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

The installer adds two files and changes nothing else:

```text
~/.local/share/nemo/actions/calypso-copy-path.nemo_action
~/.local/share/nemo/actions/calypso/copy_path.py
```

## Turn an action off, rename it or move it

In Nemo, open **Edit > Preferences > Plugins**. Actions can be switched off there, and the
layout editor can rename them or arrange them in submenus. Use this rather than
editing the installed files, which are replaced when you update.

## Uninstall

```bash
./uninstall.sh
```

This removes only the files listed above. If you switched off or rearranged a
Calypso action in Nemo, Nemo keeps that preference. It has no effect while
Calypso is not installed.

## Project layout

```text
actions/            Files copied to Nemo's actions folder
  *.nemo_action     One file per menu item
  calypso/          Programs the menu items run
docs/               Roadmap, research and testing guide
tests/              Automated tests
install.sh
uninstall.sh
```

To contribute, start with [how Nemo Actions work](docs/NEMO_ACTIONS.md) and the
[testing guide](docs/TESTING.md).

## License

Calypso is licensed under the [GNU General Public License, version 3](LICENSE).
