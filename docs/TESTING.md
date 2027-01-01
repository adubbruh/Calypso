# Testing

## Automated tests

```bash
/usr/bin/python3 -m unittest discover tests
```

The tests for the settings window need a display, but show nothing. The image tests
need Pillow (`python3-pil`), which Cinnamon includes. All tests use a temporary folder and do not touch your Nemo setup.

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
3. Tick the desktop shortcut and choose **Add to Menu**. A message should
   say that it was added.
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

### Image Tools

Use copies of photos, including a portrait photo from a phone. Save your current
arrangement of actions first, if you have one:

```bash
cp ~/.config/nemo/actions-tree.json /tmp/actions-tree-before.json
```

1. Run `./install.sh` and press Enter at the **Image Tools** question. Right-click a
   photo: the submenu should be there, and your other actions unchanged.
2. Right-click a text file, then a photo and a text file together. The submenu should
   not appear.
3. **Rotate Right** a photo twice, quickly. It should be upside down. **Rotate Left**
   twice brings it back. Open it in your image viewer to compare.
4. Select several images and choose **Convert Image...**. New files should appear, with
   the originals unchanged. Do it again: numbers are added to the names.
5. Convert a PNG with transparency to JPEG. The dialog should offer a background color.
6. **Resize Image...** the phone photo with a custom size. Changing the width should
   change the height. The result should be upright, not stretched.
7. Resize with **Remove metadata** ticked. In the new file's Properties, the Image tab
   should show no camera or date.
8. Convert an animated GIF. A message should explain why it cannot be done.
9. Run `./uninstall.sh`. If you had an arrangement, it should be as before:

```bash
diff /tmp/actions-tree-before.json ~/.config/nemo/actions-tree.json
```

### Calypso Settings

1. Open **Calypso Settings** from the application menu. Opening it a second time should
   show the same window.
2. Turn **Duplicate** on and **Copy File Path** off, then right-click a file. Turn them
   back.
3. Click the arrow beside **Paste** and untick **In empty space**. The switch should
   become lighter, with its knob in the middle. Check both menus in Nemo. One click on
   the switch turns Paste on everywhere, and the next turns it off.
4. Search for "shortcut", "zip" and "admin".
5. With the window open, change an item under **Edit > Preferences > Context Menus** in
   Nemo. The switch should follow.
6. Turn an extension such as **Compress and Extract** off. A bar should offer to restart
   Nemo. Restart it, check the menu, then turn the extension on again.
7. Use only the keyboard: Tab, Space and Ctrl+F.
8. Try a dark theme.

### Saved preferences

There is no window for these yet. Skip this if you already have the file.

```bash
mkdir -p ~/.config/calypso
echo '{"rotate": "copy", "resize-size": "Small"}' > ~/.config/calypso/settings.json
```

1. **Rotate Right** an image. A new file ending in "(rotated)" should appear, with the
   original unchanged.
2. **Resize Image...** a large photo. **Small** should already be chosen.
3. Delete the file to return to the defaults: `rm ~/.config/calypso/settings.json`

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
