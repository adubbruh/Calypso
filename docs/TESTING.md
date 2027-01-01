# Testing

## Automated tests

```bash
/usr/bin/python3 -m unittest discover tests
```

These use a temporary folder and do not touch your Nemo setup.

## Manual test on Linux Mint Cinnamon

Note your version with `nemo --version`, then save the current state so you can
compare it at the end:

```bash
ls -R ~/.local/share/nemo/actions > /tmp/actions-before.txt
dconf dump /org/nemo/ > /tmp/settings-before.txt
```

1. Run `./install.sh` with a Nemo window open.
2. Right-click a file. **Copy File Path** should appear without restarting Nemo.
3. Click it and paste into a text editor. You should see the full path.
4. Repeat with:
   - a folder
   - several selected items, which give one path per line
   - a name such as `it's a "test" $(date) é.txt`, which must paste unchanged
   - a file on the desktop
5. Right-click an empty area, then the Computer or Trash desktop icon. The action
   should not appear.
6. In **Edit > Preferences > Plugins**, switch the action off and on again. The menu should
   follow.
7. Run `./uninstall.sh`. The action should disappear.
8. Compare with the saved state:

```bash
ls -R ~/.local/share/nemo/actions | diff /tmp/actions-before.txt -
dconf dump /org/nemo/ | diff /tmp/settings-before.txt -
```

The first command should print nothing, unless the actions folder did not exist
before. The second may show things Nemo saves by itself, such as window size, and
a `disabled-actions` entry from step 6.

### Move into New Folder

Use copies of files you do not need.

1. Select several files and a folder, and choose **Move into New Folder...**. Type a
   name and press Enter, without using the mouse. The items should be in the new
   folder.
2. Type the name of something that already exists. The button should be disabled,
   with an explanation.
3. Untick **Create in current folder** and choose another location. The path shown
   should follow.
4. Press Escape. Nothing should change.
5. Move a large file to a USB drive this way. A progress bar should appear. Press
   **Stop**: the original should still be there, and a list should say so.

### Make Executable

1. Right-click a shell script that cannot run yet, and choose **Make Executable**.
2. Right-click it again. The action should be gone.
3. Right-click a photo or document. The action should not appear.

### Add to Application Menu

Use an AppImage such as Audacity, in a folder with a space in its name. If Audacity
is already installed another way, the suggested name is "Audacity (AppImage)".

1. Right-click it and choose **Add to Application Menu...**. The name, icon and
   category should be filled in. If not, check that `squashfs-tools` is installed.
2. If it cannot run yet, **Allow this file to run as a program** should be shown.
   Untick it: the button should be disabled, with an explanation.
3. Tick the desktop shortcut and choose **Add to Menu**. A message with a
   checkmark should say that it was added.
4. Without logging out, open the Cinnamon menu and search for it. Start it from the
   menu, then from the desktop.
5. Repeat step 1. It should offer to replace the entry. Click the icon, choose
   another one from the list, and replace it. Do this again with a picture file,
   using **Browse**.
6. Type the name of another installed program, such as `Calculator`. The button
   should be disabled.
7. Right-click a photo. The action should not appear.
8. To clean up, delete the desktop shortcut,
   `~/.local/share/applications/calypso-*.desktop` and
   `~/.local/share/icons/calypso-*.png`.

### Nemo's built-in items

Look at **Edit > Preferences > Context Menus** first, and note whether Make Link,
Move to and Copy to are ticked.

1. Run `./install.sh` and answer `n`. The menu should not change.
2. Run it again and answer `y`. The three items should appear without restarting
   Nemo.
3. In Preferences, untick **Make Link**. Run `./install.sh` again. It should not
   ask about it.
4. Tick **Make Link** again, then run `./uninstall.sh`. All three should return to
   how you noted them.

Items that were already ticked at the start are not offered, and stay ticked.

## If the action does not appear

Check that it is enabled in **Edit > Preferences > Plugins**. Then see what Nemo decides:

```bash
nemo --quit
NEMO_DEBUG=Actions nemo --debug
```

Look for lines that mention `calypso-copy-path`.

To run the helper on its own and see any errors:

```bash
~/.local/share/nemo/actions/calypso/copy_path.py /etc/hostname
```
