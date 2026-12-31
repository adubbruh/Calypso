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
