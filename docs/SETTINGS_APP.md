# Calypso Settings (planned)

**Status: planned, not started.** This page exists so that earlier milestones do
not make it harder to build.

## Purpose

One window for managing what appears in Nemo's right-click menu. People should not
need to know whether an item is built into Nemo, comes from Calypso, or belongs to
an extension. The window can still say so as extra detail.

## Requirements

- A native GTK application, opened when needed. No background service and no panel
  applet.
- Show the real system configuration, including changes made elsewhere.
- Change Nemo's settings and action layouts safely and reversibly.

## Where each setting lives

Nemo already stores all of this. From the Nemo 6.4.5 source:

| Kind of item | On/off setting | Takes effect |
| --- | --- | --- |
| Built into Nemo | One switch per item in `org.nemo.preferences.menu-config` | While Nemo runs |
| Action (Calypso or other) | File name in `org.nemo.plugins disabled-actions` | While Nemo runs |
| Extension | Name in `org.nemo.plugins disabled-extensions` | After Nemo restarts |

Submenus, order, custom labels and icons for actions are in
`~/.config/nemo/actions-tree.json`.

## Design rules

1. **Nemo's configuration is the only source of truth.** Read it when the window
   opens and watch for changes while it is open. Calypso keeps no second list of
   what is on or off.
2. **Calypso stores only what it needs to undo its own changes:** the earlier value
   of each setting it turned on. The installer and the settings application must
   share this one record, which `lib/native_settings.py` already keeps in
   `~/.local/state/calypso/native-settings.json`.
3. **Change single entries, not whole lists.** `disabled-actions` and
   `disabled-extensions` also hold the user's other choices.
4. **Treat the layout file with care.** Keep entries Calypso does not recognize,
   back the file up before the first change, and check that it has not changed
   since it was read. Nemo's layout editor can write to it too. See the crash and
   reload behavior in [NEMO_ACTIONS.md](NEMO_ACTIONS.md#submenus).

## Known limits

- The layout file covers actions only. Built-in items and extension items cannot be
  moved into a submenu or renamed through it.
- An extension is switched on or off as a whole, not per menu item.
- The window can therefore offer one place to manage everything, but not the same
  options for every item. It should show only the options that work.

## What this means for work before then

- Keep action file names stable, because Nemo's settings refer to them.
- Keep code that changes settings separate from the command-line scripts, starting
  with milestone 2, so the application can reuse it. Write it in Python.
- `actions/calypso/menu_entry.py` has no window of its own, so the application
  could use it to list, replace or remove the menu entries Calypso created. They
  contain `X-Calypso=true`.
- `lib/menu_layout.py` adds and removes menu entries in the layout file by the rules
  above. [IMAGE_TOOLS.md](IMAGE_TOOLS.md#for-calypso-settings) lists the image
  behaviors that should become options.
- Do not build anything else for the application in advance.

## Open questions

- Whether to extend, launch or replace Nemo's own layout editor, which is also
  Python and GTK 3.
- Which extensions count as supported.
- Whether to offer installing missing extensions, which needs administrator rights.
